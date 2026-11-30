"""Share of person-frames that look 'lying': anomalous frames vs normal-only videos, per camera. Restricted unpickler.

    .venv/bin/python -I experiments/cv_filter/chad_base.py data/chad/meta

CHAD stores keypoints as (y, x, confidence), not (x, y, confidence) as its README says: flat() swaps them.
"""
import math, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from chad_safe import load  # noqa: E402


def flat(box, kp):
    kp = np.asarray(kp, float).reshape(-1, 3)[:, [1, 0, 2]]  # CHAD stores (y, x, conf): swap to (x, y, conf)
    sh = [kp[i, :2] for i in (5, 6) if kp[i, 2] >= 0.3]
    hp = [kp[i, :2] for i in (11, 12) if kp[i, 2] >= 0.3]
    if sh and hp:
        d = np.mean(sh, 0) - np.mean(hp, 0)
        return math.degrees(math.atan2(abs(d[0]), abs(d[1]))) >= 60, "torso"
    return box[2] >= 1.3 * box[3], "box"



def main():
    meta = Path(sys.argv[1])
    stat = defaultdict(lambda: [0, 0])
    src = defaultdict(int)
    for lab in sorted((meta / "anomaly_labels").glob("*.npy")):
        y = np.load(lab, allow_pickle=False)
        normal_video = not y.any()
        cam = lab.stem.split("_")[0]
        if normal_video and int(lab.stem.split("_")[1]) % 4:  # a quarter of the normal videos is enough
            continue
        for f, persons in load(meta / "annotations" / (lab.stem + ".pkl")).items():
            fi = int(f)
            if not normal_video and not (fi < len(y) and y[fi]):
                continue
            key = ("normal video" if normal_video else "anomalous frame", cam)
            for v in persons.values():
                fl, how = flat(np.asarray(v[0], float).ravel(), v[1])
                stat[key][0] += 1
                stat[key][1] += fl
                src[how] += 1
    for k in sorted(stat):
        n, f = stat[k]
        print(k, "person-frames", n, "look lying", f, f"({f / n:.1%})")
    print("decided by", dict(src))


if __name__ == "__main__":
    main()
