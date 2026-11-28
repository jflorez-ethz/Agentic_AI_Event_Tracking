"""Non-regression check for the V3 filter, to rerun after every ARCHITECTURE.md step. Offline, local MEVA caches only.

    .venv/bin/python experiments/cv_filter/i1_check.py              # G326 G421 G424
    .venv/bin/python experiments/cv_filter/i1_check.py G301 G424    # any cached cameras

Runs SampleScorer and windows() with the frozen V3 parameters (meva_threshold_frozen.json) on each camera's 384 px
cache, and compares the windows sent with meva_ceiling.json (V3 @ 0.004). Also checks that max(motion_cells) ==
motion and max(changed_cells) == changed on every sample (step I1). Exits 1 on any difference.
"""
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import meva_tune as mt  # noqa: E402

from security_augmented.activity_filter import SampleScorer, windows  # noqa: E402

V3 = json.loads((HERE / "meva_threshold_frozen.json").read_text())["params"]
P = replace(mt.FROZEN, **V3)


def check(cam, ref):
    z = np.load(ROOT / "data/meva/cache" / f"{cam}.npz")
    s = SampleScorer(P, tuple(z["source_size"].tolist()))
    samples = [s(f, source_time_us=int(t)) for f, t in zip(z["frames"], z["times_us"])]
    bad = sum(max(x.motion_cells) != x.motion or max(x.changed_cells) != x.changed for x in samples)
    ws = windows(samples, int(z["duration_us"]), P)
    r = ref[cam]["gates"]["V3"]["0.004"]["windows_detail"]
    mine, theirs = [w.send for w in ws[:len(r)]], [w["send"] for w in r]
    act = [w for w in ws[:len(r)] if "activity" in w.reasons]
    ok = bad == 0 and mine == theirs
    print(f"{cam}: samples {len(samples)}, cell mismatches {bad}, sent {sum(mine)} (reference {sum(theirs)}), "
          f"identical {mine == theirs}, active windows with no active cell {sum(not w.active_cells for w in act)}"
          f"/{len(act)} -> {'OK' if ok else 'DIFFERENT'}", flush=True)
    return ok


def main(cams):
    ref = {c["camera"]: c for c in json.loads((HERE / "meva_ceiling.json").read_text())["cameras"]}
    results = [check(c, ref) for c in cams or ["G326", "G421", "G424"]]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
