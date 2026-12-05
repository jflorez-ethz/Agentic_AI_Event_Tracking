"""R2 second round on the MEVA development cameras (r2_still_plan_2.json). Offline, no model call, nothing sent.

    .venv/bin/python experiments/cv_filter/r2_still_2.py        # -> r2_still_2.json (12 variants, chance test, choice)
    .venv/bin/python experiments/cv_filter/r2_still_2.py eye    # -> frames for the eye check in data/meva/audit/r2b/
    .venv/bin/python experiments/cv_filter/r2_still_2.py ghost  # -> r2_still_2_ghost.json (beyond the plan)

Development cameras only (meva_selection.json); the test cameras are never opened here.
"""
from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import meva_ceiling as mc  # noqa: E402
import r2_still as r1  # noqa: E402  (first round: cache, truth, box cells)

from security_augmented.incidents import process  # noqa: E402
from security_augmented.stillness import US, StillnessScorer, StillParams, reports, still_windows  # noqa: E402

PLAN = json.loads((HERE / "r2_still_plan_2.json").read_text())
DEV = mc.DEV
BUSY = [e["camera"] for e in DEV if e["stratum"] == "busy"]
assert not {e["camera"] for e in DEV} & {"G326", "G419", "G421", "G424", "G339"}
V = PLAN["variants"]
VARIANTS = [{"memory_s": m, "cell_threshold": t, "dwell_s": d}
            for m in V["memory_s"] for t in V["cell_threshold"] for d in V["dwell_s"]]
OFFSETS = list(range(300, 721, 10))  # 43 offsets, 5 to 12 min
SEED = 20261130
B = 2000
OUT = mc.meva_run.MEVA / "audit" / "r2b"


def shares_job(args):
    cam, memory_s = args
    frames, _, _, _ = r1.cache(cam)
    s = StillnessScorer(StillParams(memory_s=memory_s))
    sh = np.array([s(f) for f in frames], np.float32)
    return cam, memory_s, sh, s.light_changes


# ---------------------------------------------------------------- truth

def fall_proxy(entry, size, duration):
    """person_sits_down: cells of the person's box at the end; not eligible if a stand-up at the same place starts
    within 30 s, or if the end is less than 60 s before the end of the camera's 20 min."""
    tracks, acts = mc.load_annotations(entry)

    def person_box(a, last):
        best = None
        for x in a["actors"]:
            tr = tracks.get(tuple(x))
            if tr is None or tr["cls"] != "person":
                continue
            fr = [f for f in tr["frames"] if a["f0"] <= f <= a["f1"]]
            if fr:
                best = tr["frames"][max(fr) if last else min(fr)]
        return best

    ups = [(a["start_us"], person_box(a, last=False)) for a in acts if a["type"] == "person_stands_up"]
    out = []
    for i, a in enumerate(x for x in acts if x["type"] == "person_sits_down"):
        b = person_box(a, last=True)
        if b is None:
            continue
        up = any(ub is not None and 0 <= us - a["end_us"] < 30 * US and mc.iou(ub, b) >= 0.3 for us, ub in ups)
        out.append({"cluster": f"sit{i}", "te_us": a["end_us"], "lo_s": 0, "hi_s": 60,
                    "cells": sorted(r1.box_cells(b, size)), "eligible": (not up) and a["end_us"] + 60 * US <= duration,
                    "stood_up_within_30_s": up})
    return out


def truths(entry, size, duration):
    persons, objects, no_box, boxes = r1.truth(entry, size, duration)
    main = [{"cluster": "p" + "/".join(x["track"]), "te_us": x["te_us"], "lo_s": -30, "hi_s": 60, "cells": x["cells"],
             "kind": "person"} for x in persons]
    main += [{"cluster": f"o{i}", "te_us": o["te_us"], "lo_s": -30, "hi_s": 60, "cells": o["cells"], "kind": "object"}
             for i, o in enumerate(objects) if o["eligible"]]
    return main, fall_proxy(entry, size, duration), objects, no_box, boxes


# ---------------------------------------------------------------- chance test

def hit(x, cands, duration, shift_us=0):
    te = (x["te_us"] + shift_us) % duration
    return any(te + x["lo_s"] * US <= t <= te + x["hi_s"] * US and cells & set(x["cells"]) for t, cells in cands)


def chance_test(items, cands, duration):
    """r2_still_plan_2.json: (a) real recall > 97.5th percentile of the 43 shifted recalls; (b) cluster bootstrap
    2.5th percentile of mean(h) - mean(s) >= 0.10. Fewer than 5 truths cannot pass."""
    if not items:
        return {"truths": 0, "passes": False, "reason": "no truth"}
    h = np.array([hit(x, cands, duration) for x in items], float)
    sh = np.array([[hit(x, cands, duration, d * US) for d in OFFSETS] for x in items], float)
    s = sh.mean(1)
    shifted_recalls = sh.mean(0)
    p975 = float(np.percentile(shifted_recalls, 97.5))
    clusters = sorted({x["cluster"] for x in items})
    idx = {c: [i for i, x in enumerate(items) if x["cluster"] == c] for c in clusters}
    rng = np.random.default_rng(SEED)
    diffs = []
    for _ in range(B):
        pick = [i for c in rng.choice(clusters, len(clusters), replace=True) for i in idx[c]]
        diffs.append(h[pick].mean() - s[pick].mean())
    lo = float(np.percentile(diffs, 2.5))
    a, b = bool(h.mean() > p975), bool(lo >= 0.10)
    return {"truths": len(items), "clusters": len(clusters), "real_recall": round(float(h.mean()), 4),
            "shifted_recall_mean": round(float(shifted_recalls.mean()), 4), "shifted_recall_p975": round(p975, 4),
            "diff": round(float(h.mean() - s.mean()), 4), "diff_ci95": [round(lo, 4), round(float(np.percentile(diffs, 97.5)), 4)],
            "a_above_p975": a, "b_lower_bound_ge_0.10": b, "passes": a and b and len(items) >= 5}


# ---------------------------------------------------------------- one camera, one variant

def evaluate(entry, sh, times, duration, size, p, tr):
    cam = entry["camera"]
    main, falls, objects, no_box, boxes = tr
    shares = sh.tolist()
    onset_w = still_windows(shares, times, duration, p, onset_only=True)
    all_w = still_windows(shares, times, duration, p)
    cands = [((k + 1) * p.window_us, set(c)) for k, c in onset_w.items()]
    n_win = -(-duration // p.window_us)
    ws = [{"index": k, "start_us": k * p.window_us, "end_us": min((k + 1) * p.window_us, duration), "reasons": []}
          for k in range(n_win)]
    reg, _ = process(ws, cam, still=all_w, r2_mode="alert")
    treg, _ = process(ws, cam, still=all_w, r2_mode="triage")
    unexplained = []
    for inc in reg.incidents:
        lo, hi = inc.opened_us - 30 * US, inc.opened_us + p.window_us
        if not any(lo <= t <= hi and bc & set(inc.cells) for t, bc in boxes):
            unexplained.append(inc)
    persons = [x for x in main if x["kind"] == "person"]
    objs = [x for x in main if x["kind"] == "object"]
    elig_falls = [x for x in falls if x["eligible"]]
    hours = duration / US / 3600
    return {"camera": cam, "stratum": entry["stratum"], "hours": hours,
            "persons": len(persons), "persons_hit": sum(hit(x, cands, duration) for x in persons),
            "objects_eligible": len(objs), "objects_hit": sum(hit(x, cands, duration) for x in objs),
            "objects_put_down": len(objects) + no_box,
            "sit_downs": len(falls), "sit_downs_eligible": len(elig_falls),
            "sit_downs_hit": sum(hit(x, cands, duration) for x in elig_falls),
            "reported_windows": len(onset_w), "all_report_windows": len(all_w),
            "incidents": len(reg.incidents), "max_incident_cells": max((len(i.cells) for i in reg.incidents), default=0),
            "triage_items": len(treg.triage), "unexplained": len(unexplained),
            "unexplained_ids": [{"id": i.id, "opened_us": i.opened_us, "cells": i.cells,
                                 "first_window": i.evidence[0]["window"]} for i in unexplained],
            "chance": chance_test(main, cands, duration),
            "chance_fall_proxy": chance_test(elig_falls, cands, duration)}


def pooled(rows):
    h = sum(r["hours"] for r in rows)
    g = lambda k: sum(r[k] for r in rows)  # noqa: E731
    per, ob, fa = g("persons"), g("objects_eligible"), g("sit_downs_eligible")
    rate = lambda k: round(g(k) / h, 2)  # noqa: E731
    return {"cameras": len(rows), "hours": round(h, 3),
            "persons": per, "persons_hit": g("persons_hit"), "objects_eligible": ob, "objects_hit": g("objects_hit"),
            "sit_downs_eligible": fa, "sit_downs_hit": g("sit_downs_hit"),
            "recall_all": round((g("persons_hit") + g("objects_hit")) / (per + ob), 4) if per + ob else None,
            "reported_windows_per_h": rate("reported_windows"), "all_report_windows_per_h": rate("all_report_windows"),
            "incidents_per_h": rate("incidents"), "triage_items_per_h": rate("triage_items"),
            "unexplained_per_h": rate("unexplained")}


def select(summary):
    lim = lambda v: v["quiet"]["reported_windows_per_h"] <= 10 and v["busy"]["reported_windows_per_h"] <= 30  # noqa: E731
    busy_pass = lambda v: sum(r["chance"]["passes"] for r in v["per_camera"] if r["camera"] in BUSY)  # noqa: E731
    busy_lo = lambda v: float(np.mean([r["chance"].get("diff_ci95", [-1])[0] for r in v["per_camera"]  # noqa: E731
                                       if r["camera"] in BUSY]))
    ok = [v for v in summary if lim(v)]
    full = [v for v in ok if busy_pass(v) == len(BUSY)]
    if full:
        best = sorted(full, key=lambda v: (-v["all"]["recall_all"], v["all"]["reported_windows_per_h"],
                                           v["variant"]["memory_s"]))[0]
        return best, "limits met and chance test passed on all busy cameras"
    if ok:
        best = sorted(ok, key=lambda v: (-busy_pass(v), -busy_lo(v), v["all"]["reported_windows_per_h"]))[0]
        return best, f"no variant passes the chance test on all busy cameras; best has {busy_pass(best)}/{len(BUSY)}"
    return sorted(summary, key=lambda v: v["busy"]["reported_windows_per_h"])[0], "no variant meets the rate limits"


def decide(best):
    modes = {}
    for r in best["per_camera"]:
        if r["chance"]["passes"]:
            modes[r["camera"]] = ("alert", "beats chance")
        elif r["stratum"] == "quiet" and r["chance"]["truths"] == 0 and r["unexplained"] / r["hours"] <= 3:
            modes[r["camera"]] = ("alert", "unvalidated: no truth on this camera, unexplained <= 3/h")
        else:
            modes[r["camera"]] = ("triage", "does not beat chance" if r["chance"]["truths"] >= 5
                                  else f"too few truths ({r['chance']['truths']}) to show it beats chance")
    return modes


def main():
    jobs = [(e["camera"], m) for e in DEV for m in V["memory_s"]]
    with ProcessPoolExecutor(max_workers=4) as ex:
        res = list(ex.map(shares_job, jobs))
    sh = {(c, m): s for c, m, s, _ in res}
    light = {f"{c}@{m}s": n for c, m, _, n in res}
    rows = {}
    for e in DEV:
        cam = e["camera"]
        _, times, duration, size = r1.cache(cam)
        tr = truths(e, size, duration)
        print(cam, "truths", len(tr[0]), "sit-downs", len(tr[1]), "eligible", sum(x["eligible"] for x in tr[1]), flush=True)
        for i, v in enumerate(VARIANTS):
            rows.setdefault(i, []).append(evaluate(e, sh[(cam, v["memory_s"])], times, duration, size, StillParams(**v), tr))
    summary = []
    for i, v in enumerate(VARIANTS):
        r = rows[i]
        summary.append({"variant": v, "quiet": pooled([x for x in r if x["stratum"] == "quiet"]),
                        "busy": pooled([x for x in r if x["stratum"] == "busy"]), "all": pooled(r), "per_camera": r})
        s = summary[-1]
        print(v, "windows/h quiet", s["quiet"]["reported_windows_per_h"], "busy", s["busy"]["reported_windows_per_h"],
              "recall", s["all"]["recall_all"], "chance",
              {x["camera"]: (x["chance"].get("real_recall"), x["chance"].get("shifted_recall_mean"),
                             x["chance"].get("diff_ci95"), x["chance"]["passes"]) for x in r if x["camera"] in BUSY},
              flush=True)
    best, how = select(summary)
    out = {"plan": "r2_still_plan_2.json", "light_changes": light, "variants": summary, "chosen": best["variant"],
           "selection": how, "r2_mode": decide(best)}
    (HERE / "r2_still_2.json").write_text(json.dumps(out, indent=1) + "\n")
    print("chosen", best["variant"], how)
    print("modes", out["r2_mode"])


def eye():
    import cv2
    res = json.loads((HERE / "r2_still_2.json").read_text())
    chosen = next(v for v in res["variants"] if v["variant"] == res["chosen"])
    pool = sorted((r["camera"], u["id"], u["opened_us"], tuple(u["cells"]), u["first_window"])
                  for r in chosen["per_camera"] for u in r["unexplained_ids"])
    items = random.Random(SEED).sample(pool, min(20, len(pool)))
    OUT.mkdir(parents=True, exist_ok=True)
    p = StillParams(**res["chosen"])
    key, cache_sh = [], {}
    for n, (cam, iid, opened, cells, k) in enumerate(items, 1):
        frames, times, duration, size = r1.cache(cam)
        if cam not in cache_sh:
            s = StillnessScorer(p)
            cache_sh[cam] = [s(f) for f in frames]
        rep = [t for t, c, *_ in reports(cache_sh[cam], times, p)
               if k * p.window_us <= t < (k + 1) * p.window_us and set(c) & set(cells)]
        t_rep = rep[0] if rep else (k + 1) * p.window_us
        tiles = []
        for t in (t_rep - int(p.dwell_s * US), t_rep):
            i = int(np.argmin(np.abs(np.array(times) - t)))
            img = cv2.cvtColor(frames[i], cv2.COLOR_GRAY2BGR)
            h, w = img.shape[:2]
            for c in cells:
                rr, q = divmod(c, 4)
                cv2.rectangle(img, (q * w // 4, rr * h // 4), ((q + 1) * w // 4 - 1, (rr + 1) * h // 4 - 1), (0, 0, 255), 1)
            cv2.putText(img, f"F{n:02d} {cam} t={t / US:.0f}s", (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
            tiles.append(img)
        cv2.imwrite(str(OUT / f"F{n:02d}.jpg"), np.hstack(tiles))
        key.append({"item": f"F{n:02d}", "camera": cam, "incident": iid, "cells": list(cells), "report_us": t_rep})
    (OUT / "key.json").write_text(json.dumps(key, indent=1) + "\n")
    print(len(key), "items of", len(pool), "unexplained")


def ghost():
    """Beyond the plan: where onsets fall, on the cells of annotated still-person runs, relative to the run: in the
    60 s before the person stops, while the person is still, or in the 60 s after the person leaves."""
    res = json.loads((HERE / "r2_still_2.json").read_text())
    p = StillParams(**res["chosen"])
    out = {}
    for e in DEV:
        if e["stratum"] != "busy":
            continue
        frames, times, duration, size = r1.cache(e["camera"])
        persons = r1.truth(e, size, duration)[0]
        s = StillnessScorer(p)
        sh = [s(f) for f in frames]
        on = [((k + 1) * p.window_us, set(c)) for k, c in still_windows(sh, times, duration, p, onset_only=True).items()]
        n = {"before": 0, "during": 0, "after": 0}
        for x in persons:
            start = x["te_us"] - 30 * US
            for t, c in on:
                if c & set(x["cells"]):
                    if start - 60 * US <= t < start:
                        n["before"] += 1
                    elif start <= t <= x["end_us"] + 10 * US:
                        n["during"] += 1
                    elif x["end_us"] + 10 * US < t <= x["end_us"] + 70 * US:
                        n["after"] += 1
        out[e["camera"]] = {"person_runs": len(persons), "onsets_on_their_cells": n}
        print(e["camera"], out[e["camera"]], flush=True)
    (HERE / "r2_still_2_ghost.json").write_text(json.dumps({"beyond_plan": True, "variant": res["chosen"],
                                                            "cameras": out}, indent=1) + "\n")


if __name__ == "__main__":
    {"eye": eye, "ghost": ghost}.get(sys.argv[1] if sys.argv[1:] else "", main)()
