"""Decode MEVA cameras once into grey frames on the 200 ms sample grid (local cache for tuning on development cameras).

    .venv/bin/python experiments/cv_filter/meva_cache.py dev     # development cameras of meva_selection.json
    .venv/bin/python experiments/cv_filter/meva_cache.py test    # test cameras of meva_threshold_rules.json (final run only)

Writes data/meva/cache/<camera>.npz: frames (n, H, W) uint8 at CACHE_WIDTH, times_us (camera clock), plus the
annotated events. Local only (data/meva is ignored by git). No model call.
"""
import json
import sys
from bisect import bisect_left
from pathlib import Path

import numpy as np
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meva_run  # noqa: E402

CACHE_WIDTH = 384
STEP_US = 200_000
HERE = Path(__file__).resolve().parent
CACHE = meva_run.MEVA / "cache"


def build(entry):
    t_start = meva_run.sec(entry["start"])
    frames, times, events = [], [], []
    for clip, key in zip(entry["clips"], entry["keys"]):
        path = meva_run.MEVA / "videos" / Path(key).name
        w, h, fps, ftimes, _ = meva_run.probe(path)
        offset = (meva_run.sec(clip.split(".")[1]) - t_start) * meva_run.US
        wanted, t = set(), 0
        while t < ftimes[-1] + 1:
            i = bisect_left(ftimes, t)
            if i < len(ftimes):
                wanted.add(i)
            t += STEP_US
        sh = max(2, round(h * CACHE_WIDTH / w / 2) * 2)
        proc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0",
                                 "-fps_mode", "passthrough", "-vf", f"scale={CACHE_WIDTH}:{sh}:flags=area,format=gray",
                                 "-f", "rawvideo", "pipe:1"], stdout=subprocess.PIPE)
        n = 0
        while len(chunk := proc.stdout.read(CACHE_WIDTH * sh)) == CACHE_WIDTH * sh:
            if n in wanted:
                frames.append(np.frombuffer(chunk, np.uint8).reshape(sh, CACHE_WIDTH))
                times.append(offset + ftimes[n])
            n += 1
        proc.wait()
        events += meva_run.activities(clip, offset, fps)
    duration = (meva_run.sec(entry["end"]) - t_start) * meva_run.US
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(CACHE / f"{entry['camera']}.npz", frames=np.stack(frames), times_us=np.array(times),
             duration_us=duration, source_size=np.array([w, h]), events=json.dumps(events),
             stratum=entry["stratum"])
    print(entry["camera"], len(frames), "samples", flush=True)


def main():
    split = sys.argv[1]
    spec = json.loads((HERE / ("meva_selection.json" if split == "dev" else "meva_threshold_rules.json")).read_text())
    for entry in spec["shortlist"]:
        if not (CACHE / f"{entry['camera']}.npz").exists():
            build(entry)


if __name__ == "__main__":
    main()
