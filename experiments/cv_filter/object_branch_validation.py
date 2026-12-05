"""Step 2 validation on long sequences (ARCHITECTURE.md 7.4), without any call: the left-object branch on 20 minutes
of each of G509, G301, G299 and G341 (development cameras, committed configuration: no forbidden zone).

    .venv/bin/python experiments/cv_filter/object_branch_validation.py G299     # one camera -> object_branch_<cam>.json
    .venv/bin/python experiments/cv_filter/object_branch_validation.py --summary  # -> object_branch_validation.json

Per camera:
  - pieces created, duplicates, how they end (asked, withdrawn, surrounded, ...), how many become eligible, object
    questions per hour at the 12/h cap, and the comparison of caps 6 / 12 / 24 / none from the eligibility times;
  - the MEVA truth: person_puts_down_object activities with an object box (MEVA has no "abandon" activity on these
    cameras); a put-down is "not picked up" when no person_picks_up_object box overlaps it (IoU >= 0.3) within 120 s;
  - reach: a put-down is reached when a piece whose anchor touches its cells is created within [end - 10 s,
    end + 180 s]; its fate and delays (eligibility and question minus the end of the put-down).
The boards of the object questions go to data/meva/chain/objects_<camera>/ (local) for the eye check.
MEVA annotates boxes only during activities: the owner's absence cannot be read from the annotations, so whether a
put-down was really abandoned for 60 s is not known from them.
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "3")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

T0, T1 = 0, 1200
CAMERAS = ["G509", "G301", "G299", "G341"]


def truth(cam, size):
    import meva_ceiling as mc
    import r2_still as r1
    from security_augmented.activity_filter import US
    entry = next(e for e in mc.DEV if e["camera"] == cam)
    tracks, acts = mc.load_annotations(entry)

    def obj_box(a, last):
        best = None
        for x in a["actors"]:
            tr = tracks.get(tuple(x))
            if tr is None or tr["cls"] == "person":
                continue
            fr = [f for f in tr["frames"] if a["f0"] <= f <= a["f1"]]
            if fr:
                best = tr["frames"][max(fr) if last else min(fr)]
        return best
    pickups = [(a["start_us"], obj_box(a, last=False)) for a in acts if a["type"] == "person_picks_up_object"]
    out, no_box = [], 0
    for a in acts:
        if a["type"] != "person_puts_down_object":
            continue
        b = obj_box(a, last=True)
        if b is None:
            no_box += 1
            continue
        picked = [ps for ps, pb in pickups if pb is not None and 0 <= ps - a["end_us"] < 120 * US and mc.iou(pb, b) >= 0.3]
        out.append({"start_s": a["start_us"] / US, "end_s": a["end_us"] / US, "cells": sorted(r1.box_cells(b, size)),
                    "box_h_px": round(b[3] - b[1]), "picked_up_within_120_s": bool(picked),
                    "picked_after_s": round((min(picked) - a["end_us"]) / US, 1) if picked else None})
    return out, no_box, {t: n for t, n in __import__("collections").Counter(a["type"] for a in acts).items()
                         if "object" in t or "package" in t or "abandon" in t}


def one(cam):
    import arch_chain as ac
    from security_augmented.activity_filter import US
    from security_augmented.chain import ChainConfig, run
    from security_augmented.objects import cap_comparison
    assert cam in CAMERAS and cam not in ac.TEST_CAMERAS
    entry, frames, frame_at, size, zone, clock = ac.clip_inputs(cam, T0, T1, demo_zone=False)
    cfg = ChainConfig(camera=cam, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size, hybrid=True)
    res, boards = run(frames, (T1 - T0) * US, frame_at, cfg)
    pieces = res["hybrid"]["object_branch"]["pieces"]
    hours = (T1 - T0) / 3600
    states = {}
    for p in pieces:
        states[p["state"]] = states.get(p["state"], 0) + 1
    eligible = [p for p in pieces if p["eligible_us"] is not None or p["state"] == "asked"]
    asked = [p for p in pieces if p["state"] == "asked"]
    d = HERE.parents[1] / "data/meva/chain" / f"objects_{cam}"
    d.mkdir(parents=True, exist_ok=True)
    qwin = {}
    for e in res["hybrid"]["windows"]:
        for p in e["pieces"]:
            if p["role"] == "object":
                qwin[p["object"]["piece"]] = e
                if e.get("board") in boards:
                    (d / f"{p['object']['piece']}_w{e['window']}.jpg").write_bytes(boards[e["board"]])
    puts, no_box, types = truth(cam, size)
    for t in puts:
        hits = [p for p in pieces if set(p["cells"]) & set(t["cells"])
                and t["end_s"] - 10 <= p["created_us"] / US <= t["end_s"] + 180]
        t["reached"] = bool(hits)
        if hits:
            p = hits[0]
            t.update({"piece": p["id"], "piece_state": p["state"],
                      "eligible_after_s": None if p["eligible_us"] is None else round(p["eligible_us"] / US - t["end_s"], 1),
                      "question_after_s": None if p["question_us"] is None else round(p["question_us"] / US - t["end_s"], 1)})
    row = {"camera": cam, "stratum": entry["stratum"], "windows": res["windows"],
           "v3_windows": res["hybrid"]["v3_windows"], "r2_pieces_without_person": len(res["hybrid"]["object_pending"]),
           "pieces": len(pieces), "duplicates": res["hybrid"]["object_branch"]["duplicates"], "states": states,
           "eligible": len(eligible), "questions": len(asked), "questions_per_hour": round(len(asked) / hours, 1),
           "extra_windows": sum("V3" not in qwin[p["id"]]["reasons"] for p in asked if p["id"] in qwin),
           "owner_unknown": sum(p["owner_unknown"] for p in pieces), "passers": sum(p["passers"] for p in pieces),
           "cap_comparison": cap_comparison([p["eligible_us"] for p in eligible if p["eligible_us"] is not None]),
           "asked": [{"piece": p["id"], "cells": p["cells"], "still_start_s": p["still_start_us"] / US,
                      "before_s": None if p["before_us"] is None else p["before_us"] / US,
                      "last_presence_s": None if p["last_presence_us"] is None else p["last_presence_us"] / US,
                      "eligible_s": p["eligible_us"] / US, "question_s": p["question_us"] / US,
                      "delayed_s": p["delayed_us"] / US, "passers": p["passers"],
                      "window": qwin[p["id"]]["window"] if p["id"] in qwin else None,
                      "window_reasons": qwin[p["id"]]["reasons"] if p["id"] in qwin else None} for p in asked],
           "pieces_detail": [{k: p[k] for k in ("id", "cells", "created_us", "still_start_us", "state", "observations",
                                                 "absent_observations", "unknown_observations", "passers",
                                                 "owner_unknown", "closed_us")} for p in pieces],
           "truth": {"object_activity_types": types, "puts_down_with_box": len(puts), "puts_down_without_box": no_box,
                     "not_picked_up_within_120_s": sum(not t["picked_up_within_120_s"] for t in puts),
                     "reached": sum(t["reached"] for t in puts),
                     "reached_not_picked_up": sum(t["reached"] and not t["picked_up_within_120_s"] for t in puts),
                     "asked_on_a_put_down": sum(t.get("piece_state") == "asked" for t in puts),
                     "puts": puts}}
    (HERE / f"object_branch_{cam}.json").write_text(json.dumps(row, indent=1) + "\n")
    print(cam, "| pieces", row["pieces"], states, "| eligible", row["eligible"], "| questions/h",
          row["questions_per_hour"], "| put-downs", len(puts), "reached", row["truth"]["reached"], flush=True)


def summary():
    rows = [json.loads((HERE / f"object_branch_{c}.json").read_text()) for c in CAMERAS]
    keep = ("camera", "stratum", "r2_pieces_without_person", "pieces", "duplicates", "states", "eligible",
            "questions", "questions_per_hour", "extra_windows", "owner_unknown", "passers", "cap_comparison")
    out = {"step": "ARCHITECTURE.md 7.4, validation on 20 min per development camera, no call",
           "cameras": [{k: r[k] for k in keep} | {"truth": {k: v for k, v in r["truth"].items() if k != "puts"},
                                                  "asked": r["asked"]} for r in rows]}
    (HERE / "object_branch_validation.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps([{k: r[k] for k in ("camera", "pieces", "eligible", "questions_per_hour")} for r in rows]))


if __name__ == "__main__":
    if "--summary" in sys.argv:
        summary()
    else:
        one(sys.argv[1])
