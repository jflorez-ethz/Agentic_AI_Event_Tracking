"""Blind labelling sheet for the 134 anomalous CHAD videos (chad_eval_plan.json). Local output only.

    .venv/bin/python -I experiments/cv_filter/chad_label_sheet.py data/chad

Writes data/chad/labels/chad_label_sheet.csv (gitignored: CHAD stays off git) and INSTRUCTIONS.txt. Rows are in a
random order (random.Random(20261130)); the sheet shows the video, its camera, length, frame rate and anomalous
segments, and nothing about which videos the keypoint heuristic flagged. The heuristic's outputs (per_video.json,
lying_candidates.json) are moved to data/chad/hidden/ so the labeller does not open them by accident.
"""
import csv
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

SEED = 20261130
COLUMNS = ["order", "video", "camera", "duration_s", "fps", "anomalous_segments_s",
           "anomaly_type", "start_s", "on_ground_s", "person_id", "same_event", "notes"]
INSTRUCTIONS = """CHAD labelling sheet (chad_eval_plan.json). Research use only; do not copy frames anywhere.

One row per video is given. Watch each anomalous segment (times in seconds from the start of the video).
For each anomalous event, fill:
  anomaly_type  one of: chute, sommeil, bagarre, autre
  start_s       chute: first moment the person starts to fall; sommeil: first moment the person lies down (or the
                segment start if already lying); bagarre/autre: start of the action
  on_ground_s   chute and sommeil only: first moment the person's body is on the ground; empty otherwise
  person_id     chute and sommeil only: CHAD's person id of that person, read on an overlay
                (chad_overlay.py <video> <time>)
  same_event    optional free tag: give the same tag to rows that show the same event from different cameras
  notes         anything unclear (occlusion, two people falling, event cut by the video's end)
If a video holds several events, copy the row (same order and video) once per event.
If a segment shows nothing you can name, write autre and say why in notes.
Times to 0.1 s are enough. Do not open data/chad/hidden/.
"""


def segments(y, fps):
    d = np.diff(np.r_[0, y.astype(int), 0])
    s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return "; ".join(f"{a / fps:.1f}-{b / fps:.1f}" for a, b in zip(s, e))


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=avg_frame_rate,nb_frames:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    num, den = d["streams"][0]["avg_frame_rate"].split("/")
    return float(num) / float(den), float(d["format"]["duration"])


def main(root):
    labels = sorted(p for p in (root / "meta" / "anomaly_labels").glob("*.npy") if np.load(p, allow_pickle=False).any())
    rows = []
    for p in labels:
        video = root / "videos" / f"{p.stem}.mp4"
        if not video.exists():
            raise SystemExit(f"{video} missing: run chad_download.py first")
        fps, dur = probe(video)
        y = np.load(p, allow_pickle=False)
        rows.append({"video": p.stem, "camera": p.stem.split("_")[0], "duration_s": f"{dur:.1f}", "fps": f"{fps:.3f}",
                     "anomalous_segments_s": segments(y, fps)})
    random.Random(SEED).shuffle(rows)
    out = root / "labels"
    out.mkdir(exist_ok=True)
    with open(out / "chad_label_sheet.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for i, r in enumerate(rows, 1):
            w.writerow({**{c: "" for c in COLUMNS}, **r, "order": i})
    (out / "INSTRUCTIONS.txt").write_text(INSTRUCTIONS)
    hidden = root / "hidden"
    hidden.mkdir(exist_ok=True)
    for name in ("per_video.json", "lying_candidates.json"):
        if (root / name).exists():
            shutil.move(str(root / name), str(hidden / name))
    print(f"{len(rows)} rows -> {out / 'chad_label_sheet.csv'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
