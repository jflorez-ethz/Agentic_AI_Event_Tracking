#!/usr/bin/env python3
"""The replay runner: the "live" side of the demo.

    python run_replay.py --reset            # start the night over (clears alerts)
    python run_replay.py --reset --play --speed 8
    python run_replay.py --reset --detector perception --perception-run perception_runs/dev-01

Every half second it reads the replay clock, asks the detector what is new up to "now",
and hands each candidate to triage, which calls the agent tools and writes an alert to
the inbox. The Streamlit screen (app.py) reads the same clock and the same inbox.

Play, pause, speed and jumps can be controlled from the screen or from here.

With --detector perception the alerts come from the perception chain's files: falls, fights and objects
are shown at once and the triage adds its findings after; zone alerts are triaged first; alerts of one
event share a card; later pieces arrive as updates and long alerts as follow-ups.
"""
from __future__ import annotations

import argparse
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from cctv_playground import routes
from cctv_playground.alerts import AlertStore
from cctv_playground.clock import ReplayClock
from cctv_playground.context import SiteContext
from cctv_playground.detector import OracleDetector
from cctv_playground.perception import PerceptionDetector
from cctv_playground.recorder import Recorder
from cctv_playground.site import load_site
from cctv_playground.tools import AgentTools
from cctv_playground.triage_stub import triage

ROOT = Path(__file__).resolve().parent


def tick(now: datetime, detector, store: AlertStore, make_tools: Callable[[], AgentTools],
         clock_now: Callable[[], datetime]) -> list[str]:
    """Everything the detector has by `now` goes to triage and the inbox. Returns the lines to print."""
    lines = []
    for item in detector.poll(now):
        if not isinstance(detector, PerceptionDetector):
            tools = make_tools()
            verdict = triage(item, tools, store.open_alerts())
            alert = store.add(item, verdict, tools.trace, created_site_time=clock_now())
            lines.append(f"[{now:%H:%M:%S}] {alert['id']} {item['camera_id']} {item['kind']}: "
                         f"{alert['verdict'].upper()} - {alert['reason']}")
            continue
        out = routes.handle(item, store, triage, make_tools, clock_now)
        aid = out["alert_id"]
        if out["action"] == "update":
            lines.append(f"[{now:%H:%M:%S}] {aid} {item['camera_id']}: update {item['update_id']}" if aid else
                         f"[{now:%H:%M:%S}] no card for {item['update_of']}: update {item['update_id']} skipped")
            continue
        alert = next(a for a in store.all() if a["id"] == aid)
        if out["action"] == "attach":
            lines.append(f"[{now:%H:%M:%S}] {aid} {item['camera_id']}: {item['candidate_id']} attached "
                         f"({alert['title']})")
        else:
            lines.append(f"[{now:%H:%M:%S}] {aid} {item['camera_id']} {alert['title']}: "
                         f"{alert['route'].replace('_', ' ')}, {alert['verdict'].upper()} - {alert['reason']}")
    return lines


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--index", default=str(ROOT / "site" / "index.json"))
    ap.add_argument("--runtime", default=str(ROOT / "runtime"))
    ap.add_argument("--reset", action="store_true", help="clock back to the site start, inbox and clip cache cleared")
    ap.add_argument("--play", action="store_true", help="start the clock")
    ap.add_argument("--speed", type=float, help="replay speed, e.g. 1, 4, 16")
    ap.add_argument("--delay", type=float, default=10.0, help="seconds of footage the detector needs before it fires")
    ap.add_argument("--detector", choices=["oracle", "perception"], default="oracle",
                    help="oracle: the stand-in that reads the labels; perception: the perception chain's files")
    ap.add_argument("--perception-run", help="a perception_runs/<run> folder, for --detector perception")
    args = ap.parse_args()
    if args.detector == "perception" and not args.perception_run:
        raise SystemExit("--detector perception needs --perception-run <folder>")

    runtime = Path(args.runtime)
    site = load_site(args.index)
    clock = ReplayClock(site.start, site.end, runtime / "clock.json")
    store = AlertStore(runtime)
    if args.reset:
        clock.reset()
        store.clear()
        shutil.rmtree(runtime / "clips", ignore_errors=True)
    if args.speed:
        clock.set_speed(args.speed)
    if args.play:
        clock.play()

    recorder = Recorder(site, clock, runtime / "clips")
    context = SiteContext(site, clock)
    if args.detector == "perception":
        detector = PerceptionDetector(site, args.perception_run, already_fired=store.handled_candidates())
    else:
        detector = OracleDetector(site, delay_s=args.delay, already_fired=store.handled_candidates())

    print(f"{site.name}: {len(site.cameras)} cameras, {site.start:%H:%M:%S} to {site.end:%H:%M:%S}.")
    print(f"Clock at {clock.now():%H:%M:%S}, {'paused' if clock.paused else f'playing at {clock.speed:g}x'}. "
          "Press Play on the screen (streamlit run app.py). Ctrl+C to stop.")
    last_report = 0.0
    try:
        while True:
            now = clock.now()
            for line in tick(now, detector, store, lambda: AgentTools(recorder, context), clock.now):
                print(line)
            if time.time() - last_report > 30:
                state = "paused" if clock.paused else f"{clock.speed:g}x"
                print(f"  site time {now:%H:%M:%S} ({state})")
                last_report = time.time()
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
