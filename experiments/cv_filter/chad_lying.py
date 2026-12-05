"""Candidate falls and sleeping people in CHAD, from CHAD's own boxes and keypoints inside anomalous segments.
Restricted unpickler (NumPy types only). Candidates, not labels: to be confirmed by eye on the videos.

    .venv/bin/python -I experiments/cv_filter/chad_lying.py data/chad/meta data/chad/lying_candidates.json
"""
import json, math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from chad_safe import load  # noqa: E402  (restricted unpickler)

FPS = 30
meta, out = Path(sys.argv[1]), Path(sys.argv[2])


def torso_angle(kp):
    kp = np.asarray(kp, float).reshape(-1, 3)[:, [1, 0, 2]]  # CHAD stores (y, x, conf): swap to (x, y, conf)
    if len(kp) < 13:
        return None
    sh = [kp[i, :2] for i in (5, 6) if kp[i, 2] >= 0.3]
    hp = [kp[i, :2] for i in (11, 12) if kp[i, 2] >= 0.3]
    if not sh or not hp:
        return None
    d = np.mean(sh, 0) - np.mean(hp, 0)
    return math.degrees(math.atan2(abs(d[0]), abs(d[1])))


rows, kp_shapes = [], set()
for lab in sorted((meta / "anomaly_labels").glob("*.npy")):
    y = np.load(lab, allow_pickle=False)
    if not y.any():
        continue
    ann = load(meta / "annotations" / (lab.stem + ".pkl"))
    lying = {}  # person -> list of frames lying-like inside anomalous frames
    upright_before = {}
    for f, persons in ann.items():
        fi = int(f)
        for pid, v in persons.items():
            box, kp = np.asarray(v[0], float).ravel(), v[1]
            kp_shapes.add(np.asarray(kp).shape)
            w, h = box[2], box[3]
            ang = torso_angle(kp)
            flat = (ang is not None and ang >= 60) or (ang is None and h > 0 and w >= 1.3 * h)
            if fi < len(y) and y[fi] and flat:
                lying.setdefault(pid, []).append(fi)
            elif not flat:
                upright_before.setdefault(pid, []).append(fi)
    for pid, fr in lying.items():
        fr = sorted(fr)
        runs, start, prev = [], fr[0], fr[0]
        for x in fr[1:]:
            if x - prev > FPS:  # gap > 1 s ends a run
                runs.append((start, prev)); start = x
            prev = x
        runs.append((start, prev))
        for a, b in runs:
            if (b - a) / FPS < 2:
                continue
            ups = [u for u in upright_before.get(pid, []) if a - 3 * FPS <= u < a]
            rows.append({"video": lab.stem, "camera": lab.stem.split("_")[0], "person": str(pid), "start_s": round(a / FPS, 1),
                         "end_s": round(b / FPS, 1), "dur_s": round((b - a) / FPS, 1),
                         "upright_in_3_s_before": bool(ups),
                         "kind_guess": "fall?" if ups and (b - a) / FPS < 30 else ("sleeping?" if (b - a) / FPS >= 10 else "lying?")})
out.write_text(json.dumps({"keypoint_shapes": [list(s) for s in kp_shapes], "candidates": rows}, indent=1))
vids = sorted({r["video"] for r in rows})
print("keypoint shapes", kp_shapes)
print("candidate lying runs >= 2 s in anomalous frames:", len(rows), "in", len(vids), "videos")
from collections import Counter
print("by guess", Counter(r["kind_guess"] for r in rows), "by camera", Counter(r["camera"] for r in rows))
for r in rows[:40]:
    print(r)
