"""R2 stillness signal on the MEVA development cameras (r2_still_plan.json). Offline, no model call, nothing sent.

    .venv/bin/python experiments/cv_filter/r2_still.py        # -> r2_still.json (12 variants, selection)
    .venv/bin/python experiments/cv_filter/r2_still.py eye    # -> frames for the eye check in data/meva/audit/r2/
    .venv/bin/python experiments/cv_filter/r2_still.py chance # -> r2_still_chance.json (beyond the plan)

Development cameras only (meva_selection.json); the test cameras are never opened here.
"""
from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import meva_ceiling as mc  # noqa: E402

from security_augmented.incidents import process  # noqa: E402
from security_augmented.stillness import US, StillnessScorer, StillParams, reports, still_windows  # noqa: E402

PLAN = json.loads((HERE / "r2_still_plan.json").read_text())
DEV = mc.DEV
assert not {e["camera"] for e in DEV} & {"G326", "G419", "G421", "G424", "G339"}
V = PLAN["variants"]
VARIANTS = [{"memory_s": m, "cell_threshold": t, "dwell_s": d}
            for m in V["memory_s"] for t in V["cell_threshold"] for d in V["dwell_s"]]
SEED = 20261128
STEP = 200_000
OUT = mc.meva_run.MEVA / "audit" / "r2"


def cache(cam):
    z = np.load(mc.meva_run.MEVA / "cache" / f"{cam}.npz")
    return z["frames"], z["times_us"].tolist(), int(z["duration_us"]), tuple(z["source_size"].tolist())


def shares_job(args):
    cam, memory_s = args
    frames, times, _, _ = cache(cam)
    s = StillnessScorer(StillParams(memory_s=memory_s))
    return cam, memory_s, np.array([s(f) for f in frames], np.float32)


# ---------------------------------------------------------------- truth

def box_cells(b, size, grid=4):
    W, H = size
    cw, ch = W / grid, H / grid
    c0, c1 = int(max(0, b[0]) // cw), int(min(W - 1, max(b[0], b[2] - 1)) // cw)
    r0, r1 = int(max(0, b[1]) // ch), int(min(H - 1, max(b[1], b[3] - 1)) // ch)
    return {r * grid + c for r in range(max(0, r0), min(grid - 1, r1) + 1) for c in range(max(0, c0), min(grid - 1, c1) + 1)}


def dwell_runs(tr):
    """O5 rule: at sample t the box centre stayed within 0.5 x box height of its position at t for the previous
    30 s. Returns maximal runs [(first t, last t, box at first t)]."""
    first = mc.t_of(tr, tr["f_first"])
    ok_times = []
    for t in mc.sample_times(tr):
        if t - 30 * US < first:
            continue
        b = mc.box_at(tr, t)
        if not b:
            continue
        cx, cy, h = mc.centre_h(b)
        if all((q := mc.box_at(tr, u)) is not None and np.hypot(mc.centre_h(q)[0] - cx, mc.centre_h(q)[1] - cy) <= 0.5 * h
               for u in range(t - 30 * US, t, STEP)):
            ok_times.append(t)
    runs = []
    for t in ok_times:
        if runs and t - runs[-1][1] <= STEP:
            runs[-1][1] = t
        else:
            runs.append([t, t, mc.box_at(tr, t)])
    return [tuple(r) for r in runs]


def truth(entry, size, duration):
    tracks, acts = mc.load_annotations(entry)
    persons = []
    for tid, tr in tracks.items():
        if tr["cls"] == "person":
            for t0, t1, b in dwell_runs(tr):
                persons.append({"track": list(tid), "te_us": t0, "end_us": t1, "cells": sorted(box_cells(b, size))})

    def obj_box(a, last):
        best = None
        for x in a["actors"]:
            tr = tracks.get(tuple(x))
            if tr is None or tr["cls"] == "person":
                continue
            fr = [f for f in tr["frames"] if a["f0"] <= f <= a["f1"]]
            if fr:
                f = max(fr) if last else min(fr)
                best = tr["frames"][f]
        return best

    pickups = [(a["start_us"], obj_box(a, last=False)) for a in acts if a["type"] == "person_picks_up_object"]
    objects, no_box = [], 0
    for a in acts:
        if a["type"] != "person_puts_down_object":
            continue
        b = obj_box(a, last=True)
        if b is None:
            no_box += 1
            continue
        te = a["end_us"] + 30 * US
        picked = any(pb is not None and 0 <= ps - a["end_us"] < 30 * US and mc.iou(pb, b) >= 0.3 for ps, pb in pickups)
        objects.append({"end_us": a["end_us"], "te_us": te, "cells": sorted(box_cells(b, size)),
                        "eligible": (not picked) and te <= duration, "picked_up_within_30_s": picked})
    # every annotated box at 1 s steps, for "explained"
    boxes = []
    for tr in tracks.values():
        for f, b in tr["frames"].items():
            if f % 30 == 0:
                boxes.append((mc.t_of(tr, f), box_cells(b, size)))
    return persons, objects, no_box, boxes


# ---------------------------------------------------------------- scoring

def evaluate(cam, shares, times, duration, size, p, tr):
    persons, objects, no_box, boxes = tr
    still = still_windows(shares, times, duration, p)
    n_win = -(-duration // p.window_us)
    ws = [{"index": k, "start_us": k * p.window_us, "end_us": min((k + 1) * p.window_us, duration), "reasons": []}
          for k in range(n_win)]
    reg, events = process(ws, cam, still=still)
    cands = [((k + 1) * p.window_us, set(c)) for k, c in still.items()]

    def hit(x):
        return any(x["te_us"] - 30 * US <= t <= x["te_us"] + 60 * US and cells & set(x["cells"]) for t, cells in cands)

    opened = reg.incidents
    unexplained = []
    for inc in opened:
        lo, hi = inc.opened_us - 30 * US, inc.opened_us + p.window_us
        if not any(lo <= t <= hi and bc & set(inc.cells) for t, bc in boxes):
            unexplained.append(inc)
    elig_obj = [o for o in objects if o["eligible"]]
    hours = duration / US / 3600
    return {"camera": cam, "hours": hours,
            "persons": len(persons), "persons_hit": sum(hit(x) for x in persons),
            "objects_put_down": len(objects) + no_box, "objects_no_box": no_box, "objects_eligible": len(elig_obj),
            "objects_picked_up_within_30_s": sum(o["picked_up_within_30_s"] for o in objects),
            "objects_hit": sum(hit(o) for o in elig_obj),
            "candidates": len(cands), "incidents": len(opened), "unexplained": len(unexplained),
            "unexplained_ids": [{"id": i.id, "opened_us": i.opened_us, "cells": i.cells,
                                 "first_window": i.evidence[0]["window"]} for i in unexplained]}


def pooled(rows):
    h = sum(r["hours"] for r in rows)
    per, ph = sum(r["persons"] for r in rows), sum(r["persons_hit"] for r in rows)
    ob, oh = sum(r["objects_eligible"] for r in rows), sum(r["objects_hit"] for r in rows)
    return {"cameras": len(rows), "hours": round(h, 3),
            "persons": per, "persons_hit": ph, "person_recall": round(ph / per, 4) if per else None,
            "objects_eligible": ob, "objects_hit": oh, "object_recall": round(oh / ob, 4) if ob else None,
            "recall_all": round((ph + oh) / (per + ob), 4) if per + ob else None,
            "incidents_per_h": round(sum(r["incidents"] for r in rows) / h, 2),
            "unexplained_per_h": round(sum(r["unexplained"] for r in rows) / h, 2)}


def select(summary):
    q = lambda v: v["quiet"]["incidents_per_h"]  # noqa: E731
    b = lambda v: v["busy"]["incidents_per_h"]  # noqa: E731
    allr = lambda v: v["all"]["incidents_per_h"]  # noqa: E731
    adm = [v for v in summary if q(v) <= 10 and b(v) <= 30]
    if adm:
        best = sorted(adm, key=lambda v: (-v["all"]["recall_all"], allr(v), v["variant"]["memory_s"]))[0]
        return best, "admissible", len(adm)
    quiet_ok = [v for v in summary if q(v) <= 10]
    if quiet_ok:
        return sorted(quiet_ok, key=lambda v: (b(v), -v["all"]["recall_all"]))[0], "none admissible: quiet <= 10, fewest busy", 0
    return sorted(summary, key=allr)[0], "none admissible: fewest overall", 0


def main():
    jobs = [(e["camera"], m) for e in DEV for m in V["memory_s"]]
    with ProcessPoolExecutor(max_workers=4) as ex:
        sh = {(c, m): s for c, m, s in ex.map(shares_job, jobs)}
    rows = {}
    for e in DEV:
        cam = e["camera"]
        _, times, duration, size = cache(cam)
        tr = truth(e, size, duration)
        for i, v in enumerate(VARIANTS):
            p = StillParams(**v)
            rows.setdefault(i, []).append({**evaluate(cam, sh[(cam, v["memory_s"])].tolist(), times, duration, size, p, tr),
                                           "stratum": e["stratum"]})
        print(cam, "persons", len(tr[0]), "objects", len(tr[1]), flush=True)
    summary = []
    for i, v in enumerate(VARIANTS):
        r = rows[i]
        summary.append({"variant": v, "quiet": pooled([x for x in r if x["stratum"] == "quiet"]),
                        "busy": pooled([x for x in r if x["stratum"] == "busy"]), "all": pooled(r), "per_camera": r})
        s = summary[-1]
        print(v, "quiet", s["quiet"]["incidents_per_h"], "/h busy", s["busy"]["incidents_per_h"], "/h recall",
              s["all"]["recall_all"], "persons", s["all"]["persons_hit"], "/", s["all"]["persons"], "objects",
              s["all"]["objects_hit"], "/", s["all"]["objects_eligible"], flush=True)
    best, how, n_adm = select(summary)
    out = {"plan": "r2_still_plan.json", "variants": summary, "chosen": best["variant"], "selection": how,
           "admissible": n_adm}
    (HERE / "r2_still.json").write_text(json.dumps(out, indent=1) + "\n")
    print("chosen", best["variant"], how)


def eye():
    import cv2
    res = json.loads((HERE / "r2_still.json").read_text())
    chosen = next(v for v in res["variants"] if v["variant"] == res["chosen"])
    pool = sorted((r["camera"], u["id"], u["opened_us"], tuple(u["cells"]), u["first_window"])
                  for r in chosen["per_camera"] for u in r["unexplained_ids"])
    items = random.Random(SEED).sample(pool, min(20, len(pool)))
    OUT.mkdir(parents=True, exist_ok=True)
    p = StillParams(**res["chosen"])
    key = []
    for n, (cam, iid, opened, cells, k) in enumerate(items, 1):
        frames, times, duration, size = cache(cam)
        s = StillnessScorer(p)
        shares = [s(f) for f in frames]
        rep = [t for t, c, *_ in reports(shares, times, p) if k * p.window_us <= t < (k + 1) * p.window_us and set(c) & set(cells)]
        t_rep = rep[0] if rep else (k + 1) * p.window_us
        tiles = []
        for t in (t_rep - int(p.dwell_s * US), t_rep):
            i = int(np.argmin(np.abs(np.array(times) - t)))
            img = cv2.cvtColor(frames[i], cv2.COLOR_GRAY2BGR)
            h, w = img.shape[:2]
            for c in cells:
                r, q = divmod(c, 4)
                cv2.rectangle(img, (q * w // 4, r * h // 4), ((q + 1) * w // 4 - 1, (r + 1) * h // 4 - 1), (0, 0, 255), 1)
            cv2.putText(img, f"E{n:02d} {cam} t={t / US:.0f}s", (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
            tiles.append(img)
        cv2.imwrite(str(OUT / f"E{n:02d}.jpg"), np.hstack(tiles))
        key.append({"item": f"E{n:02d}", "camera": cam, "incident": iid, "cells": list(cells), "report_us": t_rep})
    (OUT / "key.json").write_text(json.dumps(key, indent=1) + "\n")
    print(len(key), "items of", len(pool), "unexplained")


def chance():
    """Beyond the plan: hits expected by chance. Same candidates (chosen variant), truth times shifted circularly by
    300, 500 and 700 s; a hit rate close to the unshifted one means the recall is not evidence."""
    res = json.loads((HERE / "r2_still.json").read_text())
    p = StillParams(**res["chosen"])
    out = {}
    for e in DEV:
        cam = e["camera"]
        frames, times, duration, size = cache(cam)
        persons, objects, _, _ = truth(e, size, duration)
        truths = persons + [o for o in objects if o["eligible"]]
        s = StillnessScorer(p)
        sh = [s(f) for f in frames]
        cands = [((k + 1) * p.window_us, set(c)) for k, c in still_windows(sh, times, duration, p).items()]

        def hits(shift):
            return sum(any((te := (x["te_us"] + shift) % duration) - 30 * US <= t <= te + 60 * US and c & set(x["cells"])
                           for t, c in cands) for x in truths)
        out[cam] = {"stratum": e["stratum"], "truths": len(truths), "hits": hits(0),
                    "hits_shifted_300_500_700_s": [hits(d * US) for d in (300, 500, 700)],
                    "windows_with_a_candidate": len(cands), "windows": -(-duration // p.window_us)}
        print(cam, out[cam], flush=True)
    (HERE / "r2_still_chance.json").write_text(json.dumps({"beyond_plan": True, "variant": res["chosen"],
                                                           "cameras": out}, indent=1) + "\n")


if __name__ == "__main__":
    {"eye": eye, "chance": chance}.get(sys.argv[1] if sys.argv[1:] else "", main)()
