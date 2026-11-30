"""CHAD annotation archive: label values, anomalous videos, one annotation file's layout, the splits (CHAD_CHECK.md).

    .venv/bin/python -I experiments/cv_filter/chad_inspect.py data/chad/meta
"""
import collections
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from chad_safe import load  # noqa: E402

meta = Path(sys.argv[1])
labels = sorted((meta / "anomaly_labels").glob("*.npy"))
vals = collections.Counter()
for p in labels:
    a = np.load(p, allow_pickle=False)
    vals.update(np.unique(a).tolist())
print("label values over all files:", dict(vals), "| dtype", np.load(labels[0], allow_pickle=False).dtype)
anom = [p for p in labels if np.load(p, allow_pickle=False).any()]
print("videos with anomalous frames:", len(anom), "of", len(labels))
p = sorted((meta / "annotations").glob("*.pkl"))[0]
d = load(p)
k = next(iter(d))
print("annotation", p.name, "frames", len(d), "first key", repr(k), "->", {pk: [type(x).__name__ + str(getattr(x, "shape", "")) for x in v] for pk, v in list(d[k].items())[:2]})
for s in sorted((meta / "splits").glob("*.txt")):
    print(s.name, s.read_text().split()[:3])
