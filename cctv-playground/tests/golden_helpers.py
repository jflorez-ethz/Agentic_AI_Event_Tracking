"""A snapshot of what a replay gives without site rules, for tests/test_unchanged_without_rules.py.

The snapshot file (tests/fixtures/golden/replay.json) was written at commit 4b95763, before the site rules and
the new run-log fields were built. The test builds the same site again and compares: a replay without
--site-rules must give the same alerts, updates, run log, audit log, numbers and replay lines.

Everything here is free: fixture alerts, generated colour clips, fixed triage answers. No model call.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import evaluate  # noqa: E402
import run_replay  # noqa: E402
from cctv_playground.alerts import AlertStore  # noqa: E402
from cctv_playground.clock import ReplayClock  # noqa: E402
from cctv_playground.context import SiteContext  # noqa: E402
from cctv_playground.perception import ZONE, PerceptionDetector  # noqa: E402
from cctv_playground.recorder import Recorder  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.tools import AgentTools  # noqa: E402
from perception_helpers import FIXTURES, answer, handoff, hint_files, incident, piece  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "golden" / "replay.json"
_WORK = re.compile(r"[^\s\"']*cctv-playground-eval-[A-Za-z0-9_]+")


def long_zone_incident() -> dict:
    """A closed-zone alert that stays active: released at 33 s, a later piece at 40 s (an update) and a new
    piece at 200 s with a confirmed person (a follow-up)."""
    return incident("intrusion",
                    [piece(30, key="k30"), piece(40, key="k40"), piece(200, key="k200")],
                    [answer(33, "k30", reason="Something moves in the forbidden zone.", verdict="INTRUSION", window=2),
                     answer(203, "k200", reason="A person walks in the forbidden zone.", verdict="INTRUSION", window=19)],
                    labels=[(33, "not_confirmed"), (203, "confirmed")], id="E-0001", camera="CAM-E")


def build_site(d: Path) -> tuple[Path, Path]:
    """(site index, perception run folder): five cameras, 1200 s.

    CAM-A a fight with a person on the floor (four alerts, one card), CAM-B a fall (two alerts and updates),
    CAM-C six closed-zone alerts with a roster entry for the first eight minutes, CAM-D object hints,
    CAM-E a long closed-zone alert with an update and a follow-up."""
    d = Path(d)
    for name, colour in (("a", "blue"), ("b", "green"), ("c", "gray"), ("d", "white"), ("e", "red")):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"color=c={colour}:s=160x90:r=1:d=1200", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        str(d / f"{name}.mp4")], check=True)
    (d / "access.csv").write_text("time,door,badge,holder,result\n01:00:00,Door 9,B-9,Cleaner,granted\n")
    (d / "roster.csv").write_text("start,end,who,role,zones,note\n"
                                  "02:00,02:08,Stair repair,Contractor,Stairs,Booked until 02:08\n")
    (d / "procedures.md").write_text("Test procedures.\n")
    (d / "site.yaml").write_text(textwrap.dedent("""
        site: {name: Snapshot test site, start: "2026-01-10T02:00:00", duration_s: 1200, fps: 1, size: [160, 90]}
        context: {access_log: access.csv, roster: roster.csv, procedures: procedures.md}
        cameras:
          - id: CAM-A
            zone: Staff room
            source: a.mp4
            labels: [{type: fight, start: 2, end: 8, real: true, note: LABEL NOTE fight}]
          - id: CAM-B
            zone: Lobby
            source: b.mp4
            labels: [{type: person_down, start: 400, end: 405, real: false, note: LABEL NOTE look-alike}]
          - id: CAM-C
            zone: Stairs
            source: c.mp4
            labels:
              - {type: after_hours_person, start: 185, end: 195, real: false, note: LABEL NOTE contractor}
              - {type: after_hours_person, start: 690, end: 700, real: true, note: LABEL NOTE intruder}
          - id: CAM-D
            zone: Waiting area
            source: d.mp4
            labels: [{type: unattended_object, start: 335, end: 345, real: true, note: LABEL NOTE bag}]
          - id: CAM-E
            zone: Loading bay
            source: e.mp4
            doors: [Door 9]
            labels: [{type: after_hours_vehicle, start: 192, end: 199, real: true, note: LABEL NOTE van}]
    """))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py"), str(d / "site.yaml")], check=True,
                   capture_output=True, env={**os.environ, "CCTV_PLAYGROUND_NO_TEXT": "1"})
    run = handoff(d, {"CAM-A": "Fight_OneManDown", "CAM-B": "Rest_FallOnFloor", "CAM-C": "G509", "CAM-D": [],
                      "CAM-E": [long_zone_incident()]})
    hint_files(run / "CAM-D")
    return d / "site" / "index.json", run


class FixedTriage:
    """A triage with fixed answers and fixed stats, so a kept run is the same every time: the first candidate
    of a closed-zone alert is dismissed, everything else goes to a person."""
    model_id = "fixed"

    def __init__(self, run_dir: Path):
        self.run_dir = Path(run_dir)
        self.stats: dict[str, dict] = {}

    def __call__(self, candidate: dict, tools, open_alerts: list[dict]) -> dict:
        tools.roster(candidate["first_seen"][11:19])
        self.stats[candidate["candidate_id"]] = {"seconds": 4.0, "cost_usd": 0.001, "requests": 1, "tool_calls": 1,
                                                 "tool_errors": 0, "overrides": [], "video": None}
        if candidate["kind"] in ZONE and not candidate.get("follow_up_of"):
            return {"verdict": "dismiss", "priority": "low", "reason": "Fixed answer: the roster explains it.",
                    "evidence": [], "linked_to": None}
        return {"verdict": "escalate", "priority": "high", "reason": "Fixed answer: sent to a person.",
                "evidence": [], "linked_to": None}


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] \
        if path.exists() else []


def _clean(value, swaps: list[tuple[str, str]]):
    """The value with every temporary path replaced by a fixed word and wall-clock stamps removed."""
    if isinstance(value, dict):
        return {k: _clean(v, swaps) for k, v in value.items() if k != "ts"}
    if isinstance(value, list):
        return [_clean(v, swaps) for v in value]
    if isinstance(value, str):
        for old, new in swaps:
            value = value.replace(old, new)
        return _WORK.sub("<work>", value)
    return value


def snapshot(index: Path, run: Path, work: Path, **replay_options) -> dict:
    """What a replay gives today, in three parts: the free stub run, a kept run with fixed triage answers, and
    the lines of run_replay.tick. `replay_options` are passed on to evaluate.run_perception (none today)."""
    work = Path(work)
    kept_dir = work / "kept"
    swaps = [(str(p), word) for path, word in ((run, "<run>"), (kept_dir, "<kept>"))
             for p in dict.fromkeys((Path(path).resolve(), Path(path)))]

    stub = evaluate.run_perception(str(index), run, **replay_options)
    kept = evaluate.run_perception(str(index), run, triage_fn=FixedTriage(kept_dir), keep_run=True, **replay_options)

    site = load_site(index)
    clock = ReplayClock(site.start, site.end)
    store = AlertStore(work / "runtime")
    detector = PerceptionDetector(site, run)
    recorder, context = Recorder(site, clock, work / "clips"), SiteContext(site, clock)
    lines = []
    for seconds in (60, 400, 1200):  # three ticks, as a live replay would poll
        clock.jump(site.start + timedelta(seconds=seconds))
        lines += run_replay.tick(clock.now(), detector, store, lambda: AgentTools(recorder, context), clock.now)

    out = {
        "stub": stub,
        "kept": {"result": kept, "alerts": _jsonl(kept_dir / "alerts.jsonl"),
                 "updates": _jsonl(kept_dir / "updates.jsonl"), "run_log": _jsonl(kept_dir / "run_log.jsonl"),
                 "audit": _jsonl(kept_dir / "audit.jsonl")},
        "replay": {"lines": lines, "alerts": _jsonl(work / "runtime" / "alerts.jsonl"),
                   "updates": _jsonl(work / "runtime" / "updates.jsonl")},
    }
    swaps.append((str(work.resolve()), "<work>"))
    swaps.append((str(work), "<work>"))
    return json.loads(json.dumps(_clean(out, swaps)))
