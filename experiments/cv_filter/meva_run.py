"""Replay the frozen trigger on the MEVA shortlist (meva_selection.json). Offline: no model call, nothing sent.

    .venv/bin/python experiments/cv_filter/meva_run.py      # reads data/meva/{videos,repo}; writes meva_results.json

T2 = frozen C2 parameters (frozen_params.json over FilterParams defaults). T1 = T2 with the persistent-change check
off (change_threshold = inf). Each camera's 4 contiguous 5-minute files are one continuous stream: one SampleScorer
(one background model) across files, times on the camera's own clock from the file names. No retuning.
"""
from __future__ import annotations

import json
import re
import resource
import subprocess
import time
from bisect import bisect_left
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from security_augmented.activity_filter import US, FilterParams, SampleScorer, windows

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
MEVA = ROOT / "data/meva"
ANN = MEVA / "repo/annotation/DIVA-phase-2/MEVA/kitware"
SELECTION = json.loads((HERE / "meva_selection.json").read_text())
FROZEN = json.loads((HERE / "frozen_params.json").read_text())["params"]
EYE_USD_PER_WINDOW = 1.0828 / 44   # measured: CAVIAR dev first looks, launch rate (C2_RESULTS.md); simulated on traces here
OPERATOR_USD_PER_CAMERA_HOUR = 1.6  # assumption, master_analysis.md ($25/h, 16 screens)
OBJECT = {"person_puts_down_object", "person_picks_up_object"}


def sec(t):
    return int(t[:2]) * 3600 + int(t[3:5]) * 60 + int(t[6:8])


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:frame=best_effort_timestamp_time", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True)
    data = json.loads(out.stdout)
    st = data["streams"][0]
    num, den = map(int, st["r_frame_rate"].split("/"))
    fps = num / den
    times = [f.get("best_effort_timestamp_time") for f in data["frames"]]
    measured = all(t is not None for t in times)
    times_us = [int(float(t) * US) for t in times] if measured else [int(k / fps * US) for k in range(len(times))]
    t0 = times_us[0] if times_us else 0
    return st["width"], st["height"], fps, [t - t0 for t in times_us], measured


def activities(clip, offset_us, fps):
    out = []
    f = next(ANN.rglob(f"{clip}.activities.yml"))  # hour folders do not always match the start time
    for line in f.read_text().splitlines():
        m = re.search(r"act2'?\s*:\s*\{\s*'?([a-z_0-9]+)", line)
        spans = re.findall(r"tsr0'?\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*\]", line)
        if m and spans and not m.group(1).startswith("empty"):
            a, b = map(int, spans[-1])
            out.append({"type": m.group(1), "start_us": offset_us + int(a / fps * US),
                        "end_us": offset_us + int((b + 1) / fps * US), "clip": clip})
    return out


def camera(entry, params):
    wall, cpu = time.perf_counter(), time.process_time()
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    t_start = sec(entry["start"])
    scorer, samples, events, info = None, [], [], []
    for clip, key in zip(entry["clips"], entry["keys"]):
        path = MEVA / "videos" / Path(key).name
        w, h, fps, times, measured = probe(path)
        offset = (sec(clip.split(".")[1]) - t_start) * US
        info.append({"clip": clip, "size": [w, h], "fps": round(fps, 3), "frames": len(times), "pts_from_stream": measured})
        if scorer is None:
            scorer = SampleScorer(params, (w, h))
        wanted, t = set(), 0
        while t < (times[-1] if times else 0) + 1:
            i = bisect_left(times, t)
            if i < len(times):
                wanted.add(i)
            t += params.sample_step_ms * 1000
        sw = params.scale_width
        sh = max(2, round(h * sw / w / 2) * 2)
        proc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0",
                                 "-fps_mode", "passthrough", "-vf", f"scale={sw}:{sh}:flags=area,format=gray",
                                 "-f", "rawvideo", "pipe:1"], stdout=subprocess.PIPE)
        n = 0
        while len(chunk := proc.stdout.read(sw * sh)) == sw * sh:
            if n in wanted and n < len(times):
                samples.append(scorer(np.frombuffer(chunk, np.uint8).reshape(sh, sw), display_index=n,
                                      pts=n, source_time_us=offset + times[n]))
            n += 1
        proc.wait()
        info[-1]["decoded"] = n
        events += activities(clip, offset, fps)
    duration = (sec(entry["end"]) - t_start) * US
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    compute = {"wall_s": round(time.perf_counter() - wall, 1), "cpu_s_python": round(time.process_time() - cpu, 1),
               "cpu_s_ffmpeg": round(after.ru_utime + after.ru_stime - child.ru_utime - child.ru_stime, 1),
               "samples": len(samples)}
    return samples, events, duration, info, compute


def score(samples, events, duration, params):
    ws = [asdict(w) for w in windows(samples, duration, params)]
    sent = [w for w in ws if w["send"]]
    lost = [e for e in events
            if not any(w["send"] for w in ws if w["start_us"] < e["end_us"] and w["end_us"] > e["start_us"])]
    return ws, {"windows": len(ws), "sent": len(sent), "sent_share": round(len(sent) / len(ws), 4),
                "still_change_only": sum(w["reasons"] == ["still_change"] for w in ws),
                "reasons": dict(Counter(r for w in ws for r in w["reasons"])),
                "events": len(events), "lost": len(lost), "lost_by_type": dict(Counter(e["type"] for e in lost)),
                "object_events": sum(e["type"] in OBJECT for e in events),
                "object_lost": sum(e["type"] in OBJECT for e in lost),
                "eye_usd_per_camera_hour": round(len(sent) / len(ws) * 360 * EYE_USD_PER_WINDOW, 3),
                "lost_events": lost}


def main():
    t2 = replace(FilterParams(), **FROZEN)
    t1 = replace(t2, change_threshold=float("inf"))
    out = {"selection": "meva_selection.json", "params_T2": asdict(t2), "T1": "T2 with change_threshold = inf",
           "eye_usd_per_window": EYE_USD_PER_WINDOW, "operator_usd_per_camera_hour": OPERATOR_USD_PER_CAMERA_HOUR,
           "cameras": []}
    for entry in SELECTION["shortlist"]:
        samples, events, duration, info, compute = camera(entry, t2)
        hours = duration / US / 3600
        row = {"camera": entry["camera"], "stratum": entry["stratum"], "site": entry["site"], "date": entry["date"],
               "start": entry["start"], "minutes": duration / US / 60, "files": info,
               "compute": {**compute, "wall_s_per_camera_hour": round(compute["wall_s"] / hours, 1),
                           "cpu_s_per_camera_hour": round((compute["cpu_s_python"] + compute["cpu_s_ffmpeg"]) / hours, 1)}}
        for name, params in (("T1", t1), ("T2", t2)):
            ws, summary = score(samples, events, duration, params)
            row[name] = summary
            row[name + "_windows"] = [{k: w[k] for k in ("index", "start_us", "score", "changed", "send", "reasons")}
                                      for w in ws]
        out["cameras"].append(row)
        s1, s2 = row["T1"], row["T2"]
        print(f'{entry["stratum"]:5} {entry["camera"]}: T1 {s1["sent"]}/{s1["windows"]} lost {s1["lost"]}/{s1["events"]} | '
              f'T2 {s2["sent"]}/{s2["windows"]} lost {s2["lost"]} still-only {s2["still_change_only"]} | '
              f'{row["compute"]["wall_s_per_camera_hour"]} s wall/h {info[0]["size"]}@{info[0]["fps"]}', flush=True)
    (HERE / "meva_results.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
