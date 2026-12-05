"""How many important events never reach Gemini because no rule flags them, on the videos whose events are all known:
the 16 CAVIAR KPI videos (9 development, 7 held-out; truth in experiments/kpi/kpi.json and heldout_truth.json, checked
on images, every clip reviewed at 1 frame/s), plus the fight of Fight_OneManDown (XML 'fighting' group, 7.68-14.72 s).
Offline; nothing is sent.

    .venv/bin/python experiments/cv_filter/caviar_reach.py      # -> experiments/cv_filter/caviar_reach.json

The demo path is replayed: V3 (frozen), the stillness signal, the rules and the registry, no forbidden zone (none is
defined on CAVIAR, so R1 cannot fire), R2 in triage mode, with and without the R2 person confirmation (RF-DETR Nano).
An event 'reaches Gemini' when a planned call (triage_gemini.plan_calls) is on a window that ends within
[t - 10 s, t + 60 s] of the event time t: a generous criterion, time only (no check that the call shows the event).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import arch_chain as ac  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.stillness import StillParams  # noqa: E402
from security_augmented.triage_gemini import plan_calls  # noqa: E402

FIGHT = {"video": "Fight_OneManDown.mpg", "category": "fight", "t": 7.68, "label": "XML group 'fighting', 7.68-14.72 s"}


def videos():
    kpi = json.loads((ROOT / "experiments/kpi/kpi.json").read_text())["videos"]
    held = json.loads((ROOT / "experiments/kpi/heldout_truth.json").read_text())["videos"]
    out = []
    for name, v in kpi.items():
        out.append({"video": name, "split": "development", "events": [
            {"category": e["category"], "t": e["t"]} for e in v["main"]["events"]]})
    for name, v in held.items():
        evs = [{"category": e["category"], "t": e["t"]} for e in v.get("events", [])]
        if name.startswith("Fight_OneManDown"):
            evs.append({"category": FIGHT["category"], "t": FIGHT["t"]})
        out.append({"video": name, "split": "held-out", "events": evs})
    return out


def decode(path):
    """RGB frames at 200 ms (5 fps) at native size, and the size."""
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                       "stream=width,height", "-of", "json", str(path)],
                                      capture_output=True, text=True, check=True).stdout)["streams"][0]
    W, H = probe["width"], probe["height"]
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vf", "fps=5", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    return frames, (W, H)


def chain_calls(frames, size, r2_confirm):
    import cv2
    W, H = size
    times = [k * 200_000 for k in range(len(frames))]
    grey = [(t, cv2.resize(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), (384, round(H * 384 / W / 2) * 2),
                           interpolation=cv2.INTER_AREA)) for t, f in zip(times, frames)]

    def frame_at(t_us):
        return frames[min(len(frames) - 1, max(0, round(t_us / 200_000)))]

    duration = len(frames) * 200_000
    cfg = ChainConfig(camera="CAVIAR", filter=ac.V3, source_size=size, r2_confirm=r2_confirm, compose_boards=False)
    res, _ = run(grey, duration, frame_at, cfg)
    return res, plan_calls(res), duration


def main():
    dwell = StillParams().dwell_s
    rows = []
    for v in videos():
        frames, size = decode(ROOT / "data/raw" / v["video"])
        per = {}
        for confirm in (False, True):
            res, calls, duration = chain_calls(frames, size, confirm)
            per[confirm] = (res, calls, duration)
        for e in v["events"]:
            t = e["t"]
            row = {"video": v["video"], "split": v["split"], "category": e["category"], "t": t,
                   "clip_s": round(per[False][2] / US, 1),
                   "time_after_event_s": round(per[False][2] / US - t, 1),
                   "v3_sent_window_near": any(t - 10 <= w["end_s"] <= t + 60 for w in per[False][0]["windows_sent"]),
                   "r2_could_fire": per[False][2] / US - t >= dwell}
            for confirm, key in ((False, "reaches_gemini"), (True, "reaches_gemini_r2_confirm")):
                row[key] = any(t - 10 <= (c.window + 1) * 10 <= t + 60 for c in per[confirm][1])
            row["calls"] = len(per[False][1])
            rows.append(row)
            print(row, flush=True)
    n = len(rows)
    summary = {"events": n,
               "reach_gemini": sum(r["reaches_gemini"] for r in rows),
               "reach_gemini_with_r2_confirm": sum(r["reaches_gemini_r2_confirm"] for r in rows),
               "v3_sent_a_window_near": sum(r["v3_sent_window_near"] for r in rows),
               "clip_too_short_for_r2_dwell": sum(not r["r2_could_fire"] for r in rows),
               "r2_dwell_s": dwell}
    (HERE / "caviar_reach.json").write_text(json.dumps({"criterion": "a planned call on a window ending within "
                                                        "[t - 10 s, t + 60 s]", "summary": summary, "events": rows},
                                                       indent=1) + "\n")
    print(summary)


if __name__ == "__main__":
    main()
