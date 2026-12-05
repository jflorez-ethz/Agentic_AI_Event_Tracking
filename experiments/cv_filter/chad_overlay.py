"""Labelling helper: one CHAD frame with CHAD's own person boxes and ids drawn, so the labeller can fill person_id.
Local only; the image goes to data/chad/overlays/ (gitignored).

    .venv/bin/python -I experiments/cv_filter/chad_overlay.py data/chad 1_084_1 9.5

Uses CHAD's annotations (restricted unpickler) at the frame nearest the time; frame numbers are the video's frames.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from chad_safe import load  # noqa: E402


def main(root, video, t):
    import cv2
    path = root / "videos" / f"{video}.mp4"
    meta = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                      "stream=avg_frame_rate,width,height", "-of", "json", str(path)],
                                     capture_output=True, text=True, check=True).stdout)["streams"][0]
    num, den = meta["avg_frame_rate"].split("/")
    fps, W, H = float(num) / float(den), meta["width"], meta["height"]
    frame_no = round(t * fps)
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vf", f"select=eq(n\\,{frame_no})",
                          "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"],
                         capture_output=True, check=True).stdout
    img = np.frombuffer(raw, np.uint8).reshape(H, W, 3).copy()
    ann = load(root / "meta" / "annotations" / f"{video}.pkl")
    persons = ann.get(frame_no, ann.get(str(frame_no), {}))
    for pid, v in persons.items():
        x, y, w, h = np.asarray(v[0], float).ravel()[:4]
        cv2.rectangle(img, (int(x), int(y)), (int(x + w), int(y + h)), (0, 0, 255), 2)
        cv2.putText(img, str(pid), (int(x), max(20, int(y) - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
    out = root / "overlays"
    out.mkdir(exist_ok=True)
    dest = out / f"{video}_{t:.1f}s.jpg"
    cv2.imwrite(str(dest), img)
    print(dest, f"frame {frame_no}", f"{len(persons)} annotated people")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]))
