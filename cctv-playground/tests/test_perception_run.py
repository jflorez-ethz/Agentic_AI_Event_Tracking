"""--detector perception in evaluate.py and run_replay.py, end to end on the pilot fixtures. No API call.

The site is built from generated colour clips (as conftest.site_dir): CAM-A gets Fight_OneManDown, CAM-B
Rest_FallOnFloor and CAM-C G509. The site lasts 1200 s, so G509's last alert (due at 1203.7 s) is never released.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from pydantic_ai import models

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import evaluate  # noqa: E402
import run_replay  # noqa: E402
from agentlab import audit, run_log  # noqa: E402
from agentlab.triage_agent import AgentTriage  # noqa: E402
from cctv_playground.alerts import AlertStore  # noqa: E402
from cctv_playground.clock import ReplayClock  # noqa: E402
from cctv_playground.context import SiteContext  # noqa: E402
from cctv_playground.perception import PerceptionDetector  # noqa: E402
from cctv_playground.recorder import Recorder  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.tools import AgentTools  # noqa: E402
from perception_helpers import FIXTURES, handoff  # noqa: E402
from test_triage_agent import FakeChecker, scripted  # noqa: E402

models.ALLOW_MODEL_REQUESTS = False

START = datetime(2026, 1, 10, 2, 0, 0)
PERCEPTION_KEYS = {"perception_cost_usd", "total_cost_usd", "perception_alerts_not_released",
                   "cameras_without_perception_output"}
TASK_8_KEYS = {"perception_alerts", "candidates", "cards", "follow_ups", "updates", "alerts_sent_to_a_person",
               "alerts_reduction_pct", "cards_reaching_a_person", "reduction_vs_perception_pct",
               "real_events_kept_pct", "urgent_events_kept_pct", "missed_urgent_events", "median_time_to_alert_s",
               "unmatched_cards", "agent_cost_usd", "explained_by_rule", "explained_by_agent", "agent_calls_saved"}


@pytest.fixture(scope="module")
def perception_site(tmp_path_factory) -> tuple[Path, Path]:
    """(site index, perception run folder)."""
    d = tmp_path_factory.mktemp("perception_site")
    for name, colour, seconds in (("a", "blue", 20), ("b", "green", 420), ("c", "gray", 20)):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"color=c={colour}:s=320x180:r=5:d={seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        str(d / f"{name}.mp4")], check=True)
    first = json.loads((FIXTURES / "incidents_Fight_OneManDown.json").read_text())[0]["evidence"][0]
    fight_start, fight_end = first["start_us"] / 1e6 + 2, first["end_us"] / 1e6 - 2
    (d / "access.csv").write_text("time,door,badge,holder,result\n01:00:00,Door 9,B-9,Cleaner,granted\n")
    (d / "roster.csv").write_text("start,end,who,role,zones,note\n22:00,03:00,Cleaner,Cleaning,Offices,\n")
    (d / "procedures.md").write_text("Test procedures.\n")
    (d / "site.yaml").write_text(textwrap.dedent(f"""
        site: {{name: Perception test site, start: "2026-01-10T02:00:00", duration_s: 1200, fps: 5, size: [320, 180]}}
        context: {{access_log: access.csv, roster: roster.csv, procedures: procedures.md}}
        cameras:
          - id: CAM-A
            zone: Staff room
            source: a.mp4
            labels: [{{type: fight, start: {fight_start}, end: {fight_end}, real: true, note: LABEL NOTE fight}}]
          - id: CAM-B
            zone: Lobby
            source: b.mp4
            labels: [{{type: person_down, start: 400, end: 405, real: false, note: LABEL NOTE look-alike}}]
          - id: CAM-C
            zone: Stairs
            source: c.mp4
    """))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py"), str(d / "site.yaml")], check=True,
                   capture_output=True, env={**os.environ, "CCTV_PLAYGROUND_NO_TEXT": "1"})
    run = handoff(d, {"CAM-A": "Fight_OneManDown", "CAM-B": "Rest_FallOnFloor", "CAM-C": "G509"})
    return d / "site" / "index.json", run


def test_stub_perception_run_end_to_end(perception_site, tmp_path):
    index, run = perception_site
    result = evaluate.run_perception(str(index), run)
    cards = result["cards"]
    assert {c["camera"] for c in cards} == {"CAM-A", "CAM-B", "CAM-C"}
    for c in cards:
        if c["kind"] in ("fight", "person_down"):
            assert c["verdict"] == "escalate" and c["guard_visible"] == c["perception_time"], c["card"]
    fight = next(c for c in cards if c["camera"] == "CAM-A")
    assert fight["title"] == "Fight, person on the floor" and len(fight["perception_ids"]) == 4
    assert set(result["summary"]) == TASK_8_KEYS | PERCEPTION_KEYS

    events = {e["event"]: e for e in result["events"]}
    site = load_site(index)
    fight_label = next(l for l in site.labels if l.type == "fight")
    assert events[fight_label.id]["reached_a_person"]
    assert events[fight_label.id]["time_to_alert_s"] == \
        (datetime.fromisoformat(fight["perception_time"]) - fight_label.start).total_seconds()
    look_alike = next(l for l in site.labels if not l.real)
    assert events[look_alike.id]["correct"] and not events[look_alike.id]["reached_a_person"]
    assert {u["card"] for u in result["unmatched"]} == {c["card"] for c in cards if c["camera"] != "CAM-A"}


def test_run_without_incidents_writes_empty_alert_log(perception_site, tmp_path):
    index, _ = perception_site
    perception = tmp_path / "quiet"
    for camera in load_site(index).cameras:
        folder = perception / camera.id
        folder.mkdir(parents=True)
        (folder / "incidents.json").write_text("[]")
    triage = AgentTriage(run_dir=tmp_path / "agent", checker_factory=lambda kind, tag: FakeChecker())

    result = evaluate.run_perception(str(index), perception, triage_fn=triage, keep_run=True)

    assert result["cards"] == []
    assert (triage.run_dir / "alerts.jsonl").read_text() == ""


def test_no_label_reaches_the_alert_path(perception_site, tmp_path):
    index, run = perception_site
    triage = AgentTriage(run_dir=tmp_path / "agent", checker_factory=lambda kind, tag: FakeChecker())
    out = scripted(("OUTPUT", {"verdict": "escalate", "priority": "high", "reason": "Checked the site records."}))
    with triage.agent.override(model=out), triage.perception_agent.override(model=out):
        evaluate.run_perception(str(index), run, triage_fn=triage, keep_run=True)
    text = "".join((tmp_path / "agent" / f).read_text() for f in ("alerts.jsonl", "updates.jsonl"))
    text += "".join(p.read_text() for p in (tmp_path / "agent").glob("CAM-*.json"))  # tasks and messages
    for label in load_site(index).labels:
        assert label.id not in text and label.note not in text
    assert '"real"' not in text


def test_deliveries_after_the_site_end_are_counted(perception_site):
    index, run = perception_site
    s = evaluate.run_perception(str(index), run)["summary"]
    assert s["perception_alerts_not_released"] == 1
    assert s["perception_cost_usd"] == 0.0 and s["total_cost_usd"] == 0.0


def test_agent_perception_run_keeps_the_run_log(perception_site, tmp_path):
    index, run = perception_site
    triage = AgentTriage(run_dir=tmp_path / "agent", checker_factory=lambda kind, tag: FakeChecker())
    out = scripted(("OUTPUT", {"verdict": "escalate", "priority": "high", "reason": "Checked the site records."}))
    with triage.agent.override(model=out), triage.perception_agent.override(model=out):
        result = evaluate.run_perception(str(index), run, triage_fn=triage, keep_run=True)
    rows = run_log.read(tmp_path / "agent" / "run_log.jsonl")
    assert len(rows) == len(result["cards"]) == result["summary"]["cards"]
    verdicts = [e for e in audit.read(tmp_path / "agent") if e["type"] == "verdict"]
    assert len(verdicts) == len(rows) + sum(len(r["follow_ups"]) for r in rows)
    again = run_log.score(rows, load_site(index).labels)["summary"]
    assert again == {k: v for k, v in result["summary"].items() if k not in PERCEPTION_KEYS}
    assert result["summary"]["agent_cost_usd"] is not None
    with pytest.raises(SystemExit, match="already holds a run"):
        evaluate.run_perception(str(index), run, triage_fn=triage, keep_run=True)


def test_main_needs_perception_run(perception_site, monkeypatch):
    index, _ = perception_site
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--index", str(index), "--detector", "perception"])
    with pytest.raises(SystemExit) as err:
        evaluate.main()
    assert str(err.value) == "--detector perception needs --perception-run <folder>"


def test_main_perception_prints_cards_and_writes_json(perception_site, tmp_path, monkeypatch, capsys):
    index, run = perception_site
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--index", str(index), "--detector", "perception",
                                      "--perception-run", str(run), "--json", str(tmp_path / "out.json")])
    evaluate.main()
    printed = capsys.readouterr().out
    assert "Fight, person on the floor" in printed and "Not matched to a label (check by eye):" in printed
    assert set(json.loads((tmp_path / "out.json").read_text())) == {"summary", "events", "cards", "unmatched"}


def test_run_replay_tick_with_perception(perception_site, tmp_path):
    index, run = perception_site
    site = load_site(index)
    clock = ReplayClock(site.start, site.end)
    store = AlertStore(tmp_path / "runtime")
    detector = PerceptionDetector(site, run, already_fired=store.handled_candidates())
    recorder, context = Recorder(site, clock, tmp_path / "clips"), SiteContext(site, clock)
    make_tools = lambda: AgentTools(recorder, context)  # noqa: E731
    clock.jump(START + timedelta(seconds=17))
    lines = run_replay.tick(clock.now(), detector, store, make_tools, clock.now)
    assert len(lines) == 4
    assert lines[0].startswith("[02:00:17] A-001 CAM-B Person on the floor: shown first, ESCALATE - ")
    assert lines[1] == "[02:00:17] A-001 CAM-B: CAM-B-Rest_FallOnFloor-0002 attached (Person on the floor)"
    assert lines[2].startswith("[02:00:17] A-002 CAM-A Fight: shown first, ESCALATE - ")
    assert run_replay.tick(clock.now(), detector, store, make_tools, clock.now) == []
    clock.jump(START + timedelta(seconds=27))
    later = run_replay.tick(clock.now(), detector, store, make_tools, clock.now)
    assert "[02:00:27] A-001 CAM-B: update CAM-B-Rest_FallOnFloor-0001@26860000" in later
    restarted = PerceptionDetector(site, run, already_fired=store.handled_candidates())
    assert run_replay.tick(clock.now(), restarted, store, make_tools, clock.now) == []


def test_oracle_default_unchanged(site_dir, tmp_path, monkeypatch):
    index = str(site_dir / "site" / "index.json")
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--index", index, "--json", str(tmp_path / "o.json")])
    evaluate.main()
    assert json.loads((tmp_path / "o.json").read_text())["summary"] == evaluate.run(index)["summary"]


def test_site_cameras_without_perception_output_are_named(perception_site, tmp_path):
    index, _ = perception_site
    partial = handoff(tmp_path, {"CAM-A": "Fight_OneManDown", "CAM-B": "Rest_FallOnFloor"})
    s = evaluate.run_perception(str(index), partial)["summary"]
    assert s["cameras_without_perception_output"] == ["CAM-C"]


def test_main_site_profile_must_match_the_site(perception_site, monkeypatch):
    index, run = perception_site
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--index", str(index), "--detector", "perception",
                                      "--perception-run", str(run), "--site-profile",
                                      str(ROOT / "site_profile.real.yaml")])
    with pytest.raises(SystemExit) as err:
        evaluate.main()
    assert str(err.value).startswith("The site profile names cameras that are not in Perception test site: CAM-01")


# --- session 2, item 5: --repeats with perception, time to alert per event ------------------------
def _hashes(folder: Path) -> dict:
    import hashlib
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def test_repeats_with_perception_reuse_its_output(perception_site):
    index, run = perception_site
    before = _hashes(run)
    out = evaluate.run_repeats(str(index), 2, lambda i: None, perception_run=run)
    assert len(out["runs"]) == 2 and out["aggregate"]["repeats"] == 2
    assert out["runs"][0]["summary"] == out["runs"][1]["summary"]
    assert set(out["runs"][0]) == {"summary", "events", "cards", "unmatched"}
    assert _hashes(run) == before


class _PerceptionScripted:
    """An AgentTriage whose perception brain always escalates."""

    def __init__(self, run_dir: Path):
        self.inner = AgentTriage(run_dir=run_dir, checker_factory=lambda kind, tag: FakeChecker())
        self.model = scripted(("OUTPUT", {"verdict": "escalate", "priority": "high", "reason": "Checked the records."}))
        self.stats, self.run_dir, self.model_id = self.inner.stats, run_dir, self.inner.model_id

    def __call__(self, candidate, tools, open_alerts):
        with self.inner.perception_agent.override(model=self.model):
            return self.inner(candidate, tools, open_alerts)


def test_agent_repeats_with_perception_keep_separate_run_logs(perception_site, tmp_path):
    index, run = perception_site
    made = []

    def make_triage(i):
        made.append(_PerceptionScripted(tmp_path / f"stamp-r{i}"))
        return made[-1]

    out = evaluate.run_repeats(str(index), 2, make_triage, keep_run=True, perception_run=run)
    for i, t in enumerate(made, start=1):
        rows = run_log.read(tmp_path / f"stamp-r{i}" / "run_log.jsonl")
        assert len(rows) == out["runs"][i - 1]["summary"]["cards"]
    assert made[0].stats is not made[1].stats and set(made[0].stats) == set(made[1].stats)


def test_main_perception_repeats(perception_site, tmp_path, monkeypatch, capsys):
    index, run = perception_site
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--index", str(index), "--detector", "perception",
                                      "--perception-run", str(run), "--repeats", "2", "--json",
                                      str(tmp_path / "rep.json")])
    evaluate.main()
    printed = capsys.readouterr().out
    assert set(json.loads((tmp_path / "rep.json").read_text())) == {"runs", "aggregate"}
    assert "=== run 2/2 ===" in printed and "Across 2 runs" in printed and "Not matched to a label" in printed


def test_print_table_shows_time_to_alert(perception_site, capsys):
    index, run = perception_site
    result = evaluate.run_perception(str(index), run)
    evaluate.print_table(result)
    lines = capsys.readouterr().out.splitlines()
    assert "to alert s" in lines[0]
    fight = next(e for e in result["events"] if e["type"] == "fight")
    line = next(l for l in lines if l.startswith(fight["event"]))
    assert f"{fight['time_to_alert_s']:.1f}" in line.split()


def test_print_aggregate_lists_times(capsys):
    ev = {"event": "E", "camera": "C", "type": "unattended_object", "first_seen": "13:58:57", "real": True,
          "verdict": "escalate", "correct": True}
    runs = [{"summary": {}, "events": [{**ev, "time_to_alert_s": 35.0}]},
            {"summary": {}, "events": [{**ev, "time_to_alert_s": None, "verdict": "dismiss", "correct": False}]}]
    agg = evaluate.aggregate(runs)
    assert agg["events"][0]["times_to_alert_s"] == [35.0, None]
    evaluate.print_aggregate(agg)
    out = capsys.readouterr().out
    assert "to alert s" in out and "35.0, -" in out
