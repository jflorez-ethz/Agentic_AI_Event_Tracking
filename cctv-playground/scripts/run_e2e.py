"""Run the perception, triage and guard screen on local footage."""

import argparse
from datetime import datetime, timedelta
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

PLAYGROUND = Path(__file__).resolve().parents[1]
ROOT = PLAYGROUND.parent
RUNS = PLAYGROUND / "runs"
PYTHON = PLAYGROUND / ".venv/bin/python"
WEB = PLAYGROUND / "screen/web"
SCENARIO = ROOT / "rehearsal/g509"

sys.path.insert(0, str(PLAYGROUND))
from cctv_playground.site import load_site  # noqa: E402
from screen.server.runfiles import RECORD_FILES, read_lines  # noqa: E402


def write_json(path, content):
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
    return path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def index_for_video(video, work_dir):
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,avg_frame_rate,duration:format=duration", "-of", "json", video,
    ], text=True, stdout=subprocess.PIPE, check=True)
    info = json.loads(probe.stdout)
    try:
        stream = info["streams"][0]
        # Containers such as Matroska may report duration only at the format level.
        duration = stream.get("duration")
        if duration in (None, "N/A"):
            duration = info["format"]["duration"]
        duration = float(duration)
        fps = float(Fraction(stream["avg_frame_rate"]))
        if not math.isfinite(duration) or min(duration, fps, stream["width"], stream["height"]) <= 0:
            raise ValueError("invalid duration, rate or frame size")
    except (KeyError, IndexError, ValueError, ZeroDivisionError) as error:
        raise RuntimeError(f"Cannot read video duration, frame rate or size from {video}") from error
    start = "2000-01-01T00:00:00"
    return write_json(work_dir / "index.json", {
        "name": video.name, "start": start, "duration_s": math.ceil(duration),
        "cameras": [{
            "id": "CAM-01", "zone": "Local camera", "file": str(video),
            "start": start, "duration_s": duration, "fps": fps,
            "width": stream["width"], "height": stream["height"],
        }],
    })


def index_for_g509(video, work_dir):
    source = SCENARIO / "index.json"
    index = read_json(source)
    index["cameras"][0]["file"] = str(video)
    index["context"] = {
        name: str((source.parent / path).resolve()) for name, path in index["context"].items()
    }
    return write_json(work_dir / "index.json", index)


def validate_site(site):
    if not 0 < site.duration_s < 86400:
        raise ValueError("The replay must have a positive duration shorter than 24 hours.")
    ids = [camera.id for camera in site.cameras]
    if not ids or len(set(ids)) != len(ids) or any(not re.fullmatch(r"[A-Za-z0-9_-]+", id_) for id_ in ids):
        raise ValueError("Use unique camera IDs with letters, numbers, hyphens or underscores.")
    for camera in site.cameras:
        if not camera.path.is_file():
            raise FileNotFoundError(f"{camera.id} footage: {camera.path}")
        if camera.start != site.start or not 0 < camera.duration_s <= site.duration_s:
            raise ValueError(f"{camera.id} must start at the site start and fit within the replay duration.")
    for name, path in site.context.items():
        if not path.is_file():
            raise FileNotFoundError(f"Site context {name}: {path}")


def check_perception(perception, site):
    for camera in site.cameras:
        path = perception / camera.id / "run.json"
        if not path.is_file():
            raise RuntimeError(f"No perception result for {camera.id}. The agent was not started.")
        stats = read_json(path)
        if (stats["calls"] and not stats["asked_now"]) or any(
            stats[key] for key in ("not_judged", "invalid_answers", "refused_by_ceiling")
        ):
            raise RuntimeError(f"Perception did not complete for {camera.id}. The agent was not started.")


def run_agent(index, perception, work_dir, args):
    run_dir = work_dir / "agent"
    result = work_dir / "evaluation.json"
    command = [
        PYTHON, "evaluate.py", "--index", index, "--detector", "perception", "--perception-run",
        perception, "--triage", "agent", "--provider", args.provider, "--budget-usd",
        str(args.agent_budget), "--run-dir", run_dir, "--json", result,
    ]
    if args.site_profile:
        command.extend(["--site-profile", args.site_profile])
    if args.site_rules:
        command.extend(["--site-rules", args.site_rules])
    subprocess.run(command, cwd=PLAYGROUND, check=True)
    evaluation = read_json(result)
    incomplete = [
        name for name in ("cameras_without_perception_output", "agent_budget_stops")
        if evaluation["summary"].get(name)
    ]
    if evaluation.get("rule_errors"):
        incomplete.append("rule_errors")
    if incomplete:
        raise RuntimeError(f"Agent replay is incomplete ({', '.join(incomplete)}). See {result}")
    return run_dir


def browser_case(run_dir, g509):
    log = run_dir / "run_log.jsonl"
    if not log.is_file():
        raise RuntimeError(f"The agent did not write {log}")
    cards = read_lines(log)
    if g509:
        case = next((row for row in cards
                     if row["camera"] == "G509" and row["kind"] == "after_hours_person"
                     and row["priority"] == "high" and row["verdict"] == "escalate"), None)
        if (not case or not case["guard_visible"] or not case.get("agent_models")
                or "roster" not in case.get("tools", [])):
            raise RuntimeError("Expected a high-priority G509 closed-zone alert with a roster check.")
    else:
        case = next((row for row in cards if row["guard_visible"]), cards[0] if cards else None)
    if case is None:
        return None

    # Use the alert and update evidence in the same order as the screen's media endpoint.
    alerts = {row["id"]: row for row in read_lines(run_dir / "alerts.jsonl")}
    agent_updates = {row.get("alert_id"): row for row in read_lines(run_dir / "updates.jsonl")
                     if row.get("kind") == "agent"}
    alert_ids = [case["card"], *(row["alert"] for row in case.get("follow_ups", []) if row.get("alert"))]
    for alert_id in alert_ids:
        for holder in (alerts[alert_id], agent_updates.get(alert_id, {})):
            for stored in holder.get("evidence") or []:
                path = (run_dir / stored).resolve()
                if path.is_relative_to(run_dir) and path.suffix.lower() == ".mp4" and path.is_file():
                    return {**case, "clip": str(path)}
    if case["guard_visible"]:
        raise RuntimeError(f"{case['card']} has no playable evidence clip in the new run.")
    return case


def wait_for_server(process, log_path: Path) -> str:
    deadline = time.monotonic() + 15
    while process.poll() is None and time.monotonic() < deadline:
        for line in log_path.read_text().splitlines():
            if line.startswith("Guard screen: http://127.0.0.1:"):
                origin = line.removeprefix("Guard screen: ").strip()
                try:
                    with urlopen(f"{origin}/api/health", timeout=1) as response:
                        if response.status == 200:
                            return origin
                except (URLError, TimeoutError):
                    pass
        time.sleep(0.2)
    raise RuntimeError(f"The guard screen did not start. See {log_path}")


def verify_run(run_dir, index, site, work_dir, *, g509=False, profile=None, rules=None, perception=None):
    case = browser_case(run_dir, g509)
    camera_ids = [cam.id for cam in site.cameras]
    entry = {
        "id": work_dir.name, "name": site.name, "folder": str(run_dir),
        "index": str(index), "default": True,
    }
    if set(site.context) & RECORD_FILES.keys():
        context = work_dir / "context"
        context.mkdir()
        for name, filename in RECORD_FILES.items():
            if name in site.context:
                shutil.copyfile(site.context[name], context / filename)
        entry["site_records"] = str(context)
    for key, path in (("rules", rules), ("site_profile", profile), ("perception", perception)):
        if path is not None:
            entry[key] = str(path)

    sources = {}
    for camera in site.cameras:
        credit = "MEVA dataset, Kitware Inc. and IARPA, CC BY 4.0" if g509 else camera.source or "Local footage"
        source = sources.setdefault(credit, {"cameras": [], "used": True, "show_images": True, "credit": credit})
        source["cameras"].append(camera.id)
    config = write_json(work_dir / "screen.json", {
        "data_dir": str(work_dir / "screen-test"), "runs": [entry], "sources": sources,
    })
    query_values = {"run": entry["id"]}
    # The screen replays whole seconds. Open after the card is available, at most at the end of the recording.
    open_at = site.start + timedelta(seconds=int(site.duration_s))
    if case:
        visible = case["guard_visible"] or case["perception_time"]
        open_at = min(open_at, datetime.fromisoformat(visible) + timedelta(seconds=3))
        query_values["open"] = case["card"]
    query_values["t"] = open_at.strftime("%H:%M:%S")
    page = f"/?{urlencode(query_values)}#/inbox"
    checks = write_json(work_dir / "browser-check.json", {"cameras": camera_ids, "case": case})
    log_path = work_dir / "server.log"
    command = [PYTHON, "-m", "screen.server", "--settings", config, "--no-model"]
    with log_path.open("w") as log:
        with subprocess.Popen(command, cwd=PLAYGROUND, stdout=log, stderr=subprocess.STDOUT) as server:
            try:
                origin = wait_for_server(server, log_path)
                subprocess.run([
                    "node", PLAYGROUND / "scripts/verify_e2e_screen.cjs", f"{origin}{page}", checks,
                ], cwd=WEB, check=True, timeout=60)
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        server.kill()
    print(f"Passed. Output folder: {work_dir}")
    print("To open the same run with a separate guard session:")
    launch = [*command, "--data-dir", work_dir / "screen"]
    print(f"  cd {shlex.quote(str(PLAYGROUND))} && {shlex.join(map(str, launch))}")
    print(f"  {origin}{page} (use the port the server prints)")


def positive_budget(value):
    amount = float(value)
    if not math.isfinite(amount) or amount <= 0:
        raise argparse.ArgumentTypeError("Use a positive finite USD amount.")
    return amount


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--video", type=Path, help="one local recording with no site configuration required")
    inputs.add_argument("--site", type=Path, help="a built index.json referencing synchronized local recordings")
    inputs.add_argument("--g509-video", type=Path, help="original five-minute G509 rehearsal footage")
    parser.add_argument("--zones", type=Path, help="optional directory of perception zones keyed by camera ID")
    parser.add_argument("--site-profile", type=Path)
    parser.add_argument("--site-rules", type=Path)
    parser.add_argument("--provider", choices=["gemini", "claude", "auto"], default="gemini", help="triage provider")
    parser.add_argument("--perception-budget", type=positive_budget, default=0.10)
    parser.add_argument("--agent-budget", type=positive_budget, default=0.30)
    args = parser.parse_args()
    for name in ("video", "site", "g509_video", "zones", "site_profile", "site_rules"):
        path = getattr(args, name)
        if path is not None:
            if not (path.is_dir() if name == "zones" else path.is_file()):
                parser.error(f"Cannot find --{name.replace('_', '-')} at {path}")
            setattr(args, name, path.resolve())
    if not sys.stdin.isatty():
        parser.error("Use an interactive terminal so you can confirm the paid calls with send.")
    if not (WEB / "dist/index.html").is_file():
        parser.error("Build the guard screen first. See the README quickstart.")

    RUNS.mkdir(exist_ok=True)
    work_dir = Path(tempfile.mkdtemp(prefix="e2e-", dir=RUNS))
    print(f"Run directory: {work_dir}", flush=True)
    zones = args.zones
    if args.video:
        index = index_for_video(args.video, work_dir)
    elif args.g509_video:
        index = index_for_g509(args.g509_video, work_dir)
        zones = zones or SCENARIO / "zones"
        args.site_profile = args.site_profile or SCENARIO / "site_profile.yaml"
    else:
        index = args.site
    site = load_site(index)
    validate_site(site)
    if zones is None:
        zones = work_dir / "zones"
        zones.mkdir()
    if args.site_profile:
        from cctv_playground.site_profile import check_profile, load_profile
        check_profile(load_profile(args.site_profile), site)
    if args.site_rules:
        from cctv_playground.site_rules import load_rules
        load_rules(args.site_rules, site)

    subprocess.run([
        "node", "-e",
        "const {chromium}=require('playwright');"
        "if (!require('node:fs').existsSync(chromium.executablePath())) "
        "throw Error('Install Chromium with npx playwright install chromium')",
    ], cwd=WEB, check=True)
    for provider in dict.fromkeys(["gemini", args.provider]):
        subprocess.run([PYTHON, "scripts/check_provider.py", "--provider", provider], cwd=PLAYGROUND, check=True)

    perception = work_dir / "perception"
    print(f"Perception ceiling: USD {args.perception_budget:.2f}. Agent budget: USD {args.agent_budget:.2f}.", flush=True)
    subprocess.run([
        ROOT / ".venv/bin/python", "scripts/run_perception.py", "--run", "perception",
        "--out", work_dir, "--site", index, "--zones", zones,
        "--perception", ROOT, "--frozen-tag", "v1.1", "--ceiling", str(args.perception_budget), "--send",
    ], cwd=PLAYGROUND, check=True)
    check_perception(perception, site)
    subprocess.run([PYTHON, "scripts/check_perception_run.py", perception, "--index", index],
                   cwd=PLAYGROUND, check=True)
    run_dir = run_agent(index, perception, work_dir, args)
    verify_run(run_dir, index, site, work_dir, g509=bool(args.g509_video),
               profile=args.site_profile, rules=args.site_rules, perception=perception)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"End-to-end check failed: {error}")
