"""Per anomalous video: person-frames that look lying inside anomalous frames, longest run per person (frames,
gaps <= 1 s), and the number of anomalous frames. Restricted unpickler.

    .venv/bin/python -I experiments/cv_filter/chad_pervideo.py data/chad/meta data/chad/per_video.json
"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from chad_safe import load  # noqa: E402
from chad_base import flat  # noqa: E402

FPS = 30
meta, out = Path(sys.argv[1]), Path(sys.argv[2])
rows = []
for lab in sorted((meta / "anomaly_labels").glob("*.npy")):
    y = np.load(lab, allow_pickle=False)
    if not y.any():
        continue
    per = {}
    for f, persons in load(meta / "annotations" / (lab.stem + ".pkl")).items():
        fi = int(f)
        if fi < len(y) and y[fi]:
            for pid, v in persons.items():
                if flat(np.asarray(v[0], float).ravel(), v[1])[0]:
                    per.setdefault(pid, []).append(fi)
    best, total = 0, sum(len(v) for v in per.values())
    for fr in per.values():
        fr = sorted(fr); run = 1; start = prev = fr[0]
        for x in fr[1:]:
            if x - prev > FPS:
                best = max(best, prev - start); start = x
            prev = x
        best = max(best, prev - start)
    rows.append({"video": lab.stem, "anomalous_s": round(float(y.sum()) / FPS, 1), "frames": int(len(y)),
                 "lying_person_frames": total, "longest_lying_run_s": round(best / FPS, 1)})
out.write_text(json.dumps(rows, indent=1))
rows.sort(key=lambda r: -r["longest_lying_run_s"])
import collections
print("videos with any lying-looking person in anomalous frames:", sum(r["lying_person_frames"] > 0 for r in rows), "of", len(rows))
print("longest run >= 1 s:", sum(r["longest_lying_run_s"] >= 1 for r in rows), ">= 0.5 s:", sum(r["longest_lying_run_s"] >= 0.5 for r in rows))
for r in rows[:30]:
    print(r)
