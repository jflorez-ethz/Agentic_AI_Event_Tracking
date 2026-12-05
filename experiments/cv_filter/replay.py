"""C2: replay the activity filter on the frozen KPI runs (rules: c2_rules.json). No VLM call, no network.

    .venv/bin/python experiments/cv_filter/replay.py dev          # grid on the 9 development videos -> dev_grid.json
    .venv/bin/python experiments/cv_filter/replay.py test         # frozen_params.json on the 7 test videos -> test.json

The frozen runs and KPI tables are only read.
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "experiments/kpi"))
import kpi  # noqa: E402

from security_augmented.activity_filter import US, FilterParams, sample_video, windows  # noqa: E402
from security_augmented.annotations import parse_annotations  # noqa: E402
from security_augmented.video import ingest  # noqa: E402

RULES = json.loads((HERE / "c2_rules.json").read_text())
PRICES = kpi.RULES["prices_usd_per_million_tokens"]["gemini-3.6-flash"]
LENIENT = kpi.RULES["matching"]["lenient_categories"]
TOL = 2.0
MOVING = {"walking", "active", "movement", "running"}


def usd(usage, tier):
    i, o, _ = kpi.tokens(usage)
    return (i * PRICES[tier]["input"] + o * PRICES[tier]["output"]) / 1e6


def load(split):
    listing = ROOT / "experiments/kpi" / ("runs.txt" if split == "dev" else "runs_heldout.txt")
    dev = kpi.RULES["videos"]
    held = json.loads((ROOT / "experiments/kpi/heldout_truth.json").read_text())["videos"]
    out = []
    for line in listing.read_text().split():
        run_dir = ROOT / line
        result = json.loads((run_dir / "run/analysis.json").read_text())
        an = result["analysis"]
        name = Path(an["video"]["source_path"]).name
        if split == "dev":
            xml = ROOT / "data/annotations" / dev[name]["xml"]
            events, cut = kpi.xml_events(xml, an["video"]), None
        else:
            xml = ROOT / "data/annotations" / held[name]["xml"]
            events = [{"category": e["category"], "t": e["t"]} for e in held[name]["events"]]
            cut = held[name].get("unscorable_after_s")
        out.append({"name": run_dir.name, "file": name, "result": result, "events": events, "xml": xml, "cut": cut})
    return out


def first_look(an):
    """Initial windows of the frozen run: interval, measured usage, observations (category, possible, start, end)."""
    rows = []
    for e in an["evidence"]:
        if e["phase"] != "initial":
            continue
        obs = [(f["observation"]["category"], f["observation"].get("possible_category"),
                f["citation"]["interval"]["start_us"] / US, f["citation"]["interval"]["end_us"] / US)
               for f in e["findings"]]
        rows.append({"start_us": e["interval"]["start_us"], "end_us": e["interval"]["end_us"],
                     "usage": dict(e["inference"]["usage"]) if e.get("inference") else {},
                     "frames_sent": len(e["inspection"]["frames"]), "observations": obs})
    return sorted(rows, key=lambda r: r["start_us"])


def scene_labels(xml, video, ws):
    """Per window: share of XML frames with a moving person (c2_rules.json scene_types)."""
    at = kpi.video_clock(video)
    frames = parse_annotations(xml).frames
    moving = {}
    for f in frames:
        if f.number >= len(video["frame_pts"]):
            continue
        any_moving = False
        for o in f.objects:
            fields = {tag: text.strip() for h in o.hypotheses for tag, text, _ in h.fields}
            if "object" not in fields.get("role", "") and fields.get("movement") in MOVING:
                any_moving = True
        moving[float(at(f.number))] = any_moving
    labels = []
    for w in ws:
        inside = [m for t, m in moving.items() if w["start_us"] / US <= t < w["end_us"] / US]
        if not inside:
            labels.append(("unlabelled", None))
            continue
        share = sum(inside) / len(inside)
        labels.append(("calm" if share < 0.1 else "active" if share >= 0.9 else "mixed", round(share, 3)))
    return labels


def matches(obs, event):
    cats = LENIENT[event["category"]]
    return any((c in cats or p in cats) and kpi.distance({"start": s, "end": e}, event["t"]) <= TOL
               for c, p, s, e in obs)


def evaluate(video, fl, ws, labels):
    assert [(w["start_us"], w["end_us"]) for w in ws] == [(r["start_us"], r["end_us"]) for r in fl], video["name"]
    win_rows = []
    for w, r, (label, share) in zip(ws, fl, labels):
        win_rows.append({"index": w["index"], "start_s": w["start_us"] / US, "end_s": w["end_us"] / US,
                         "score": w["score"], "changed": w["changed"], "send": w["send"], "reasons": w["reasons"],
                         "available_at_s": None if w["available_at_us"] is None else w["available_at_us"] / US,
                         "scene": label, "moving_share": share,
                         "usd_launch": usd(r["usage"], "launch"), "usd_standard": usd(r["usage"], "standard"),
                         "tokens": sum(kpi.tokens(r["usage"])[:2])})
    incidents = []
    for ev in video["events"]:
        t = ev["t"]
        ev_windows = [w for w in win_rows if w["start_s"] < t + TOL and w["end_s"] > t - TOL]
        seen = [k for k, r in enumerate(fl) if matches(r["observations"], ev)]
        row = {"category": ev["category"], "t": round(t, 2),
               "evidence_windows": [w["index"] for w in ev_windows],
               "evidence_windows_sent": [w["index"] for w in ev_windows if w["send"]],
               "lost_entirely": not any(w["send"] for w in ev_windows),
               "first_look_windows_with_evidence": seen}
        if not seen:
            row.update(first_look_status="not_seen_by_A", delay_s=None)
        else:
            w0 = win_rows[seen[0]]
            sent = [win_rows[k] for k in seen if win_rows[k]["send"]]
            if not sent:
                row.update(first_look_status="lost", delay_s=None)
            else:
                first = min(sent, key=lambda w: w["available_at_s"])
                delay = round(first["available_at_s"] - w0["end_s"], 3)
                row.update(first_look_status="delayed" if delay > 0 else "on_time", delay_s=delay)
        incidents.append(row)
    return win_rows, incidents


def summarise(per_video):
    wins = [w for v in per_video for w in v["windows"]]
    inc = [i for v in per_video for i in v["incidents"]]
    by_scene = {}
    for label in ("calm", "mixed", "active", "unlabelled"):
        ws = [w for w in wins if w["scene"] == label]
        if ws:
            by_scene[label] = {"windows": len(ws), "removed": sum(not w["send"] for w in ws)}
    removed = [w for w in wins if not w["send"]]
    seconds = sum(w["end_s"] - w["start_s"] for w in wins)
    return {
        "windows": len(wins), "removed": len(removed), "removed_share": round(len(removed) / len(wins), 4),
        "first_look_usd_launch": round(sum(w["usd_launch"] for w in wins), 4),
        "avoided_usd_launch": round(sum(w["usd_launch"] for w in removed), 4),
        "avoided_usd_standard": round(sum(w["usd_standard"] for w in removed), 4),
        "video_s": round(seconds, 1),
        "by_scene": by_scene,
        "reasons": {r: sum(r in w["reasons"] for w in wins) for r in ("activity", "post_buffer", "still_change", "pre_buffer")},
        "incidents": len(inc),
        "lost_entirely": [f'{v["name"]} {i["category"]} {i["t"]}' for v in per_video for i in v["incidents"] if i["lost_entirely"]],
        "first_look_lost": [f'{v["name"]} {i["category"]} {i["t"]}' for v in per_video for i in v["incidents"]
                            if i["first_look_status"] == "lost"],
        "delayed": [f'{v["name"]} {i["category"]} {i["t"]} +{i["delay_s"]} s' for v in per_video for i in v["incidents"]
                    if i["first_look_status"] == "delayed"],
        "not_seen_by_A": [f'{v["name"]} {i["category"]} {i["t"]}' for v in per_video for i in v["incidents"]
                          if i["first_look_status"] == "not_seen_by_A"],
    }


def prepare(videos):
    """Decode and score every video once (signal parameters are fixed; only decisions vary over the grid)."""
    base = FilterParams()
    for v in videos:
        an = v["result"]["analysis"]
        video = ingest(Path(an["video"]["source_path"]))
        if video.sha256 != an["video"]["sha256"]:
            raise SystemExit(f"{v['name']}: source hash differs from the frozen run")
        v["video"] = video
        v["samples"], v["compute"] = sample_video(video, base)
        v["first_look"] = first_look(an)
        v["labels"] = scene_labels(v["xml"], an["video"], [{"start_us": r["start_us"], "end_us": r["end_us"]}
                                                           for r in v["first_look"]])
    return base


def apply(videos, params):
    per_video = []
    for v in videos:
        ws = [asdict(w) for w in windows(v["samples"], v["video"].duration_us, params)]
        win_rows, incidents = evaluate(v, v["first_look"], ws, v["labels"])
        per_video.append({"name": v["name"], "windows": win_rows, "incidents": incidents})
    return per_video


def compute_table(videos):
    rows = [{"name": v["name"], "video_s": round(v["video"].duration_us / US, 2), **v["compute"]} for v in videos]
    total_s = sum(r["video_s"] for r in rows)
    cpu = sum(r["cpu_s_python"] + r["cpu_s_ffmpeg"] for r in rows)
    wall = sum(r["wall_s"] for r in rows)
    return {"per_video": rows, "video_s": round(total_s, 1), "wall_s": round(wall, 2), "cpu_s": round(cpu, 2),
            "cpu_s_per_video_hour_derived": round(cpu / total_s * 3600, 1),
            "wall_s_per_video_hour_derived": round(wall / total_s * 3600, 1)}


def host():
    import os
    import platform
    import cv2
    import numpy

    cpu = next((line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")), None)
    mem = next((int(line.split()[1]) // 1024 // 1024 for line in open("/proc/meminfo") if line.startswith("MemTotal")), None)
    return {"cpu": cpu, "logical_cpus": os.cpu_count(), "ram_gib": mem, "os": platform.platform(),
            "python": platform.python_version(), "opencv": cv2.__version__, "numpy": numpy.__version__, "gpu": None}


def main(argv=None):
    split = (argv or sys.argv[1:] or ["dev"])[0]
    videos = load(split)
    base = prepare(videos)
    if split == "dev":
        grid = []
        for post in RULES["grid"]["post_windows"]:
            for thr in RULES["grid"]["motion_threshold"]:
                params = replace(base, motion_threshold=thr, post_windows=post)
                per_video = apply(videos, params)
                grid.append({"motion_threshold": thr, "post_windows": post, "summary": summarise(per_video),
                             "per_video": per_video})
        out = {"split": "dev", "rules": "c2_rules.json", "base_params": asdict(base), "host": host(),
               "compute": compute_table(videos), "grid": grid}
        (HERE / "dev_grid.json").write_text(json.dumps(out, indent=1) + "\n")
        for g in grid:
            s = g["summary"]
            print(f'thr {g["motion_threshold"]:<7} post {g["post_windows"]}: removed {s["removed"]}/{s["windows"]}'
                  f' ${s["avoided_usd_launch"]:.3f} lost {len(s["lost_entirely"])} fl_lost {len(s["first_look_lost"])}'
                  f' delayed {len(s["delayed"])} scenes {s["by_scene"]}')
    else:
        frozen = json.loads((HERE / "frozen_params.json").read_text())
        params = replace(base, **frozen["params"])
        per_video = apply(videos, params)
        out = {"split": "test", "frozen_params": frozen, "host": host(), "compute": compute_table(videos),
               "summary": summarise(per_video), "per_video": per_video}
        (HERE / "test.json").write_text(json.dumps(out, indent=1) + "\n")
        print(json.dumps(out["summary"], indent=1))
    print(json.dumps(out["compute"] if split == "dev" else {}, indent=1)[:2000])


if __name__ == "__main__":
    main()
