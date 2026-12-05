"""Never-seen footage: replay the perception chain's general-evaluation run through this layer.

    python scripts/never_seen.py import <eval run folder> <out folder> [--videos DIR]
    python scripts/never_seen.py summary <out folder>

import   results/ and manifest.json of the evaluation run (text only) become a perception run (<out>/run) and a
         site index (<out>/index.json) that evaluate.py can replay. One video unit is one camera. No perception
         code runs and no model is called: the chain's answers are already recorded.
         Camera ids are neutral (NS-001, ...) and every zone is "Public area": a dataset name would tell the
         agent what to expect (ABODA is the Abandoned Objects Dataset). <out>/cameras.json keeps the mapping,
         for people and for the summary only; nothing reads it during a replay.
         With --videos, only the units whose video is in DIR are kept and the cameras point at those files,
         so the agent's video tools work (needed for --triage agent).
summary  a free replay with the stand-in triage: cards against perception alerts, events found by class.
         Falls and fights are shown first, so the stand-in gives the same cards as the agent. Object hints are
         agent first: the stand-in cannot judge them, so the summary only counts their cards.

The labels in index.json come from the evaluation's ground truth and are for scoring only.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = datetime(2026, 1, 1, 12, 0, 0)  # site time of video time 0 of every unit
TYPES = {"fight": "fight", "person_down": "person_down", "object_left": "unattended_object"}
DEADLINE_S = {"fight": 30, "person_down": 60, "unattended_object": 60}  # the chain's proposed deadlines
MARGIN_S = 300  # answers, hint releases and follow-ups come after the last frame
ZONE = "Public area"
_CUT = re.compile(r"__(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\.[A-Za-z0-9]+$")


def cut_offset_s(unit_file: str) -> float:
    """A unit cut from a longer video ("video2__10.00-94.03.mp4") starts this many seconds into the original."""
    m = _CUT.search(unit_file)
    return float(m.group(1)) if m else 0.0


def video_name(unit: dict) -> str:
    """The original video's file name: the middle part of the unit id ("ABODA|video2.avi|0")."""
    parts = unit["id"].split("|")
    return parts[1] if len(parts) > 1 else Path(unit["file"]).name


def probe(path: Path) -> dict | None:
    """Duration, frame rate and size of a video, or None when ffprobe cannot read it."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
                             capture_output=True, text=True, check=True).stdout
        data = json.loads(out)
        stream = data["streams"][0]
        num, den = stream["r_frame_rate"].split("/")
        return {"duration_s": float(data["format"]["duration"]), "fps": round(float(num) / float(den), 3),
                "width": int(stream["width"]), "height": int(stream["height"])}
    except Exception:  # noqa: BLE001 - no ffprobe, or not a video: the manifest's values are used
        return None


def import_run(src: str | Path, out: str | Path, videos: str | Path | None = None) -> dict:
    src_dir, out_dir = Path(src), Path(out)
    if (out_dir / "index.json").exists():
        raise SystemExit(f"{out_dir} already holds an import. Use a new folder.")
    units = json.loads((src_dir / "manifest.json").read_text(encoding="utf-8"))["units"]
    found = {p.name: p for p in sorted(Path(videos).rglob("*")) if p.is_file()} if videos else {}
    cameras, labels, mapping = [], [], {"cameras": {}, "labels": {}}
    for n, u in enumerate(units, 1):
        cam, ns = u["camera"], f"NS-{n:03d}"  # numbered over all units, so an id means the same video in every import
        video = found.get(video_name(u))
        if videos and video is None:
            continue
        result = (src_dir / "results" / f"{cam}.json").read_text(encoding="utf-8")
        result = json.loads(result.replace(cam, ns))  # ids, keys and image paths carry the unit's name
        cam_dir = out_dir / "run" / ns
        cam_dir.mkdir(parents=True, exist_ok=True)
        (cam_dir / "incidents.json").write_text(json.dumps(result["incidents"]), encoding="utf-8")
        (cam_dir / "status.json").write_text(json.dumps(result["status"]), encoding="utf-8")
        calls = [{"key": c["key"].replace(cam, ns), "window": c.get("window"), "start_us": c["start_us"],
                  "end_us": c["end_us"]} for c in u["calls"]]
        (cam_dir / "calls.json").write_text(json.dumps(calls), encoding="utf-8")
        (cam_dir / "run.json").write_text(json.dumps({"origin": ORIGIN.isoformat()}), encoding="utf-8")

        offset = cut_offset_s(u["file"])
        info = (probe(video) if video else None) or {"duration_s": offset + u["duration_s"], "fps": 30.0,
                                                    "width": 0, "height": 0}
        cameras.append({"id": ns, "zone": ZONE,
                        "file": str(video.resolve()) if video else f"no-video/{ns}.mp4",
                        "start": (ORIGIN - timedelta(seconds=offset)).isoformat(), **info})
        mapping["cameras"][ns] = {"source": u["source"], "set": u["set"], "unit": u["id"], "file": u["file"],
                                  "cut_offset_s": offset, "unit_duration_s": u["duration_s"]}
        for k, e in enumerate(u["events"], 1):
            if e["class"] not in TYPES:
                continue
            label_id = f"{ns}-{k}"
            labels.append({"id": label_id, "camera_id": ns, "type": TYPES[e["class"]],
                           "start": (ORIGIN + timedelta(seconds=e["start_s"])).isoformat(),
                           "end": (ORIGIN + timedelta(seconds=e["end_s"])).isoformat(), "real": True})
            mapping["labels"][label_id] = {"source": u["source"], "in_quota": bool(e.get("in_quota")),
                                           "origin": e.get("origin")}
    if not cameras:
        raise SystemExit(f"No unit of {src_dir} has its video in {videos}.")
    longest = max(m["unit_duration_s"] for m in mapping["cameras"].values())
    index = {"name": "Never-seen footage", "start": ORIGIN.isoformat(), "duration_s": longest + MARGIN_S,
             "cameras": cameras, "labels": labels}
    (out_dir / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    (out_dir / "cameras.json").write_text(json.dumps(mapping, indent=1), encoding="utf-8")
    return {"cameras": len(cameras), "labels": len(labels), "units": len(units)}


def summarise(out: str | Path) -> dict:
    """Replay <out> with the stand-in triage and count cards and found events. No model call."""
    sys.path.insert(0, str(ROOT))
    import evaluate
    from cctv_playground.perception import is_hint_id

    out_dir = Path(out)
    mapping = json.loads((out_dir / "cameras.json").read_text(encoding="utf-8"))
    result = evaluate.run_perception(str(out_dir / "index.json"), out_dir / "run")
    source = {cam: m["source"] for cam, m in mapping["cameras"].items()}

    by_source: dict[str, dict] = {}
    for cam, m in mapping["cameras"].items():
        row = by_source.setdefault(m["source"], {"videos": 0, "perception_alerts": 0, "cards": 0, "hint_cards": 0})
        row["videos"] += 1
        row["perception_alerts"] += len(json.loads((out_dir / "run" / cam / "incidents.json").read_text()))
    for card in result["cards"]:
        hint = all(is_hint_id(pid) for pid in card["perception_ids"])
        by_source[source[card["camera"]]]["hint_cards" if hint else "cards"] += 1

    classes: dict[str, dict] = {}
    for e in result["events"]:
        meta = mapping["labels"][e["event"]]
        row = classes.setdefault(e["type"], {"quota": 0, "found": 0, "in_time": 0, "times": [],
                                             "outside_quota": 0, "outside_quota_found": 0})
        if not meta["in_quota"]:
            row["outside_quota"] += 1
            row["outside_quota_found"] += bool(e["reached_a_person"])
            continue
        row["quota"] += 1
        if e["reached_a_person"]:
            row["found"] += 1
            row["times"].append(e["time_to_alert_s"])
            row["in_time"] += e["time_to_alert_s"] <= DEADLINE_S[e["type"]]
    for row in classes.values():
        row["median_s"] = round(statistics.median(row["times"]), 1) if row["times"] else None
        del row["times"]
    totals = {k: sum(r[k] for r in by_source.values()) for k in ("videos", "perception_alerts", "cards", "hint_cards")}
    return {"by_source": by_source, "totals": totals, "classes": classes, "summary": result["summary"]}


def print_summary(s: dict) -> None:
    print("Never-seen footage through the agent layer (stand-in triage, no model call)")
    print()
    print(f"{'source':<26} {'videos':>6} {'perception alerts':>18} {'cards':>6} {'hint cards':>11}")
    for name, r in sorted(s["by_source"].items()):
        print(f"{name:<26} {r['videos']:>6} {r['perception_alerts']:>18} {r['cards']:>6} {r['hint_cards']:>11}")
    t = s["totals"]
    print(f"{'all':<26} {t['videos']:>6} {t['perception_alerts']:>18} {t['cards']:>6} {t['hint_cards']:>11}")
    print()
    print(f"{'class':<20} {'events':>6} {'found':>6} {'in time':>8} {'limit s':>8} {'median s':>9}   outside the quota")
    for name, r in sorted(s["classes"].items()):
        median = "-" if r["median_s"] is None else f"{r['median_s']:.1f}"
        extra = f"{r['outside_quota_found']}/{r['outside_quota']}" if r["outside_quota"] else "-"
        print(f"{name:<20} {r['quota']:>6} {r['found']:>6} {r['in_time']:>8} {DEADLINE_S[name]:>8} {median:>9}   {extra}")
    print()
    print("cards: the perception alerts after linking (falls and fights are shown first and never dismissed).")
    print("hint cards: object hints as agent-first candidates. The stand-in triage sends every one of them to a")
    print("person, so the unattended_object row counts events that have a hint card, not the agent's verdicts:")
    print("run evaluate.py --triage agent on an import made with --videos for those.")
    print("found: within 10 s of the labelled span, on what the guard was shown. in time: within the class limit.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("import", help="an evaluation run folder becomes a perception run and a site index")
    imp.add_argument("src", help="the evaluation run folder (manifest.json, results/)")
    imp.add_argument("out", help="a new folder for the import")
    imp.add_argument("--videos", help="a folder with the original videos: keep only the units found in it")
    summ = sub.add_parser("summary", help="free replay with the stand-in triage")
    summ.add_argument("out", help="a folder written by import")
    summ.add_argument("--json", help="also write the numbers to this file")
    args = ap.parse_args()
    if args.cmd == "import":
        done = import_run(args.src, args.out, args.videos)
        print(f"{done['cameras']} of {done['units']} units imported, {done['labels']} labels -> {args.out}")
    else:
        s = summarise(args.out)
        print_summary(s)
        if args.json:
            Path(args.json).write_text(json.dumps(s, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
