"""The rule tester (design 2026-12-04-site-rules, section 6): what a rule would do on a recorded run, before it
is switched on. No model call, no video read; labels only when asked.

The recorded run is rebuilt by code (tests/rules_helpers.py): the 11 alerts of the kept run 20261204-121359-r1.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentlab.rules_tester import recorded, render, try_rules  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.site_rules import load_rules  # noqa: E402
from rules_helpers import DEMO_LABELS, checked, demo_index, demo_records, other, recorded_run  # noqa: E402

SCRIPT = ROOT / "rules_test.py"
STARTER = ROOT / "site_rules.real.yaml"
WHOLE_DAY = {"from": "00:00", "to": "24:00"}


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    """(site index, site, recorded run folder)."""
    d = tmp_path_factory.mktemp("tester")
    index = demo_index(d)
    return index, load_site(index), recorded_run(d)


def report(demo, *rules: dict, only: str | None = None, labels: bool = False, run: Path | None = None) -> dict:
    _, site, run_dir = demo
    data = {"version": 1, "site": site.name, "rules": list(rules), "wishes": []}
    return try_rules(data, site, recorded(run or run_dir), demo_records(site), only=only,
                     labels=site.labels if labels else None)


def starter(demo) -> dict:
    _, site, run_dir = demo
    return try_rules(load_rules(STARTER, site), site, recorded(run_dir), demo_records(site))


def by_id(rep: dict, rid: str) -> dict:
    return next(r for r in rep["rules"] if r["id"] == rid)


def test_recorded_gives_first_candidates_and_follow_ups(demo):
    alerts = recorded(demo[2])
    assert len(alerts) == 11
    assert [a["alert"] for a in alerts][:4] == ["A-001", "A-002", "A-003", "A-004"]
    first = alerts[0]
    assert (first["camera"], first["area"], first["kind"], first["first_seen"], first["verdict"]) == \
        ("CAM-03", "Hall", "after_hours_person", "2018-03-11T13:50:00", "dismiss")
    assert first["explained_by"] == "agent" and first["agent_call"] is True and first["sent_to_the_guard"] is False
    assert alerts[3]["candidate"]["follow_up_of"] and alerts[1]["sent_to_the_guard"] is True


def test_section_8_table(demo):
    """The starter rules on the recorded run give the table of design section 8."""
    rep = starter(demo)
    assert [(r["id"], len(r["matches"]), r["agent_calls_saved"]) for r in rep["rules"]] == [
        ("R-001", 3, 3), ("R-002", 0, 0), ("R-003", 0, 0)]
    hall = by_id(rep, "R-001")
    assert [(m["camera"], m["first_seen"][11:], m["kind"], m["recorded"]) for m in hall["matches"]] == [
        ("CAM-03", "13:50:00", "after_hours_person", "explained by the agent"),
        ("CAM-03", "13:52:10", "after_hours_person", "explained by the agent"),
        ("CAM-03", "13:54:20", "after_hours_person", "explained by the agent")]
    assert all("Roster: Hall booking" in m["cited"] for m in hall["matches"]) and hall["warnings"] == []
    assert by_id(rep, "R-002")["warnings"] == ["It matches no alert of this run."]
    look = by_id(rep, "R-003")["warnings"]
    assert "It matches no alert of this run." in look
    assert any("video question" in w and "0 alerts" in w and "the video decides at run time" in w for w in look)
    text = render(rep)
    for part in ("R-001", "Hall: people during a booked event", "13:50:00", "13:52:10", "13:54:20",
                 "explained by the agent", "R-002", "R-003", "Is the moving object a vehicle?",
                 "Would save 3 agent calls", "No model call, no video read"):
        assert part in text, part


def test_before_and_after(demo):
    rep = starter(demo)
    assert rep["alerts"] == 11
    assert rep["before"] == {"sent_to_the_guard": 8, "explained": 3, "explained_by_rule": 0,
                             "explained_by_agent": 3}
    assert rep["after"] == {"sent_to_the_guard": 8, "explained": 3, "explained_by_rule": 3,
                            "explained_by_agent": 0, "not_recorded": 0, "agent_calls_saved": 3}
    text = render(rep)
    assert "sent to the guard" in text and "agent calls saved" in text


def test_a_rule_that_explains_what_the_run_sent_to_the_guard(demo):
    _, site, _ = demo
    broad = checked(site, id="R-005", name="Drop-off loop: always normal", cameras=["CAM-01"], evidence=None,
                    when=WHOLE_DAY, words="Movement on the drop-off loop is normal.")
    rep = report(demo, broad)
    rule = by_id(rep, "R-005")
    assert [m["alert"] for m in rule["matches"]] == ["A-002", "A-005"] and rule["agent_calls_saved"] == 2
    assert [m["recorded"] for m in rule["matches"]] == ["sent to the guard", "sent to the guard"]
    assert rule["warnings"] == ["It explains 2 alerts that the recorded run sent to the guard: A-002, A-005."]
    assert (rep["before"]["sent_to_the_guard"], rep["after"]["sent_to_the_guard"]) == (8, 6)
    assert (rep["after"]["explained"], rep["after"]["explained_by_rule"], rep["after"]["explained_by_agent"]) == (5, 2, 3)
    assert "Warning: It explains 2 alerts that the recorded run sent to the guard: A-002, A-005." in render(rep)


def test_a_roster_spelt_another_way_gives_the_matches_nothing_warning(demo, tmp_path):
    """Review focus 3: the rule fails silently at run time; here it is said."""
    roster = tmp_path / "roster.csv"
    roster.write_text("start,end,who,role,zones,note\n13:00,15:00,Hall booking,Event booking,Main Hall,\n")
    index = json.loads(demo[0].read_text())
    index["context"]["roster"] = str(roster)
    (tmp_path / "index.json").write_text(json.dumps(index))
    site = load_site(tmp_path / "index.json")
    rep = try_rules({"rules": [checked(site)]}, site, recorded(demo[2]), demo_records(site))
    assert rep["rules"][0]["matches"] == []
    assert rep["rules"][0]["warnings"] == [
        "It matches no alert of this run.",
        "It asks for a roster entry: check that the roster spells the area as the site does (Hall)."]


def test_explain_and_always_alert_on_the_same_alert(demo):
    _, site, _ = demo
    rep = report(demo, checked(site), other(site, "always_alert", "R-002", name="Hall: always show a person"))
    hall, always = by_id(rep, "R-001"), by_id(rep, "R-002")
    assert len(hall["matches"]) == len(always["matches"]) == 3
    assert hall["agent_calls_saved"] == 0                    # always_alert wins: nothing is explained
    assert hall["warnings"] == ["A-001, A-004 and A-006 are also matched by the always_alert rule R-002: "
                                "always_alert wins, so this rule does not explain them."]
    assert always["warnings"] == ["It sends to the guard 3 alerts that the recorded run explained: A-001, A-004, A-006."]
    assert rep["after"] == {"sent_to_the_guard": 11, "explained": 0, "explained_by_rule": 0,
                            "explained_by_agent": 0, "not_recorded": 0, "agent_calls_saved": 0}


def test_look_rule_changes_nothing_in_the_numbers(demo):
    _, site, _ = demo
    look = checked(site, look="Are the people sitting in the stands?")
    rep = report(demo, look)
    rule = rep["rules"][0]
    assert len(rule["matches"]) == 3 and rule["agent_calls_saved"] == 0
    assert rule["warnings"] == ["It has a video question. Its other conditions match 3 alerts; the video decides "
                                "at run time, and the agent is still called."]
    assert rep["after"] == {**rep["before"], "not_recorded": 0, "agent_calls_saved": 0}


def test_drafts_are_tested_and_off_rules_are_not(demo):
    _, site, _ = demo
    rep = report(demo, checked(site, status="draft"), checked(site, id="R-002", status="off"))
    assert [(r["id"], r["status"], len(r["matches"])) for r in rep["rules"]] == [("R-001", "draft", 3)]
    assert rep["after"]["explained_by_rule"] == 3            # a draft is tested as if it were active
    assert "R-001  draft" in render(rep)


def test_one_rule(demo):
    _, site, _ = demo
    hall = checked(site, status="off")                       # --rule tests that rule alone, whatever its status
    always = other(site, "always_alert", "R-002")
    rep = report(demo, hall, always, only="R-001")
    assert [r["id"] for r in rep["rules"]] == ["R-001"] and rep["rules"][0]["agent_calls_saved"] == 3
    assert rep["after"]["explained_by_rule"] == 3 and rep["rules"][0]["warnings"] == []
    with pytest.raises(SystemExit) as err:
        report(demo, hall, always, only="R-009")
    assert str(err.value) == "No rule R-009 in the file. Its rules: R-001, R-002."


def test_other_kinds_of_rule(demo):
    _, site, _ = demo
    rep = report(demo, other(site, "priority", "R-002", priority="medium", cameras=["CAM-07"]),
                 other(site, "instruction", "R-003", instruction="Send the first-aider.", cameras=["CAM-04"],
                       kinds=["person_down"]))
    assert [(r["id"], [m["alert"] for m in r["matches"]], r["agent_calls_saved"]) for r in rep["rules"]] == [
        ("R-002", ["A-011"], 0), ("R-003", ["A-008", "A-010"], 0)]
    assert rep["after"] == {**rep["before"], "not_recorded": 0, "agent_calls_saved": 0}


def test_with_labels(demo):
    _, site, _ = demo
    broad = checked(site, id="R-005", name="Drop-off loop: always normal", cameras=["CAM-01"], evidence=None,
                    when=WHOLE_DAY, words="Movement on the drop-off loop is normal.")
    rep = report(demo, checked(site), broad, labels=True)
    hall, loop = by_id(rep, "R-001"), by_id(rep, "R-005")
    assert [m["labels"] for m in hall["matches"]] == [[{"event": "CAM-03-1", "real": False}]] * 3
    assert not [w for w in hall["warnings"] if "Too broad" in w]
    assert [m["labels"] for m in loop["matches"]] == [[{"event": "CAM-01-1", "real": True}],
                                                      [{"event": "CAM-01-2", "real": True}]]
    assert "Too broad: it explains 2 alerts that overlap a labelled real event (CAM-01-1, CAM-01-2)." in loop["warnings"]
    text = render(rep)
    assert "look-alike CAM-03-1" in text and "real event CAM-01-1" in text and "Too broad" in text


def test_without_the_flag_no_label_is_shown(demo):
    _, site, _ = demo
    broad = checked(site, id="R-005", name="Drop-off loop: always normal", cameras=["CAM-01"], evidence=None,
                    when=WHOLE_DAY, words="Movement on the drop-off loop is normal.")
    rep = report(demo, checked(site), broad)
    text = render(rep) + json.dumps(rep)
    for label_id, *_rest, note in DEMO_LABELS:  # a whole id: "CAM-01-2" is also the start of a candidate id
        assert not re.search(rf"\b{re.escape(label_id)}\b", text) and note not in text
    assert '"real"' not in text and "look-alike" not in text and "Too broad" not in text
    assert all("labels" not in m for r in rep["rules"] for m in r["matches"])


def test_run_made_with_rules(demo, tmp_path):
    """Review focus 5: a row a rule already explained had no agent call, so explaining it again saves none."""
    _, site, _ = demo

    def already(aid: str, fields: dict) -> None:
        if aid == "A-001":
            fields.update(explained_by="rule", rule_id="R-001", state="explained")
        if aid == "A-004":
            fields.update(explained_by="rule+agent", rule_id="R-003")

    rep = report(demo, checked(site), run=recorded_run(tmp_path, already))
    rule = rep["rules"][0]
    assert [m["recorded"] for m in rule["matches"]] == [
        "explained by rule R-001", "explained by rule R-003 and the agent", "explained by the agent"]
    assert rule["agent_calls_saved"] == 2                    # A-004 and A-006 had an agent call; A-001 had none
    assert rep["before"] == {"sent_to_the_guard": 8, "explained": 3, "explained_by_rule": 2, "explained_by_agent": 1}
    assert rep["after"]["agent_calls_saved"] == 2 and rep["after"]["explained_by_rule"] == 3


def test_a_run_made_with_always_alert_is_tested_as_perception_delivered_it(demo, tmp_path):
    """A stored candidate may carry what a rule added (a shown-first route, a question). The tester takes it off."""
    _, site, _ = demo
    run = recorded_run(tmp_path)
    lines = [json.loads(line) for line in (run / "alerts.jsonl").read_text().splitlines()]
    lines[0]["candidate"].update(route="shown_first", site_rule={"id": "R-9"})
    (run / "alerts.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    alerts = recorded(run)
    assert alerts[0]["candidate"]["route"] == "agent_first" and "site_rule" not in alerts[0]["candidate"]
    assert len(report(demo, checked(site), run=run)["rules"][0]["matches"]) == 3


# --- the command -------------------------------------------------------------------------------------------------
def command(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def test_command_prints_the_table(demo):
    index, _, run = demo
    out = command("--rules", str(STARTER), "--run", str(run), "--index", str(index))
    assert out.returncode == 0, out.stderr
    for part in ("R-001", "13:50:00", "13:52:10", "13:54:20", "Would save 3 agent calls",
                 "It matches no alert of this run.", "sent to the guard"):
        assert part in out.stdout, part
    assert "CAM-03-1" not in out.stdout and "look-alike" not in out.stdout   # no labels unless asked


def test_command_with_labels_and_json(demo, tmp_path):
    index, _, run = demo
    out = command("--rules", str(STARTER), "--run", str(run), "--index", str(index), "--with-labels",
                  "--rule", "R-001", "--json", str(tmp_path / "report.json"))
    assert out.returncode == 0, out.stderr
    assert "look-alike CAM-03-1" in out.stdout and "R-002" not in out.stdout
    rep = json.loads((tmp_path / "report.json").read_text())
    assert [r["id"] for r in rep["rules"]] == ["R-001"] and rep["with_labels"] is True
    assert rep["after"]["agent_calls_saved"] == 3


NO_MODEL = """
import runpy, sys
sys.argv = ["rules_test.py", *sys.argv[1:]]
try:
    runpy.run_path(sys.argv.pop(1), run_name="__main__")
except SystemExit as stop:
    assert not stop.code, stop.code
loaded = [m for m in ("pydantic_ai", "anthropic", "google.genai", "agentlab.triage_agent", "agentlab.rules_assistant",
                      "agentlab.video_check", "agentlab.event_check") if m in sys.modules]
print("LOADED:", loaded)
"""


def test_no_model_and_no_video(demo, tmp_path):
    """In a fresh process: no model library is even loaded, and the site's video files do not exist."""
    index, site, run = demo
    assert not any(cam.path.exists() for cam in site.cameras)
    out = subprocess.run([sys.executable, "-c", NO_MODEL, str(SCRIPT), "--rules", str(STARTER), "--run", str(run),
                          "--index", str(index)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().splitlines()[-1] == "LOADED: []" and "Would save 3 agent calls" in out.stdout
    assert not (tmp_path / "usage.jsonl").exists()


def test_command_stops_on_a_missing_run_or_a_refused_file(demo, tmp_path):
    index, _, run = demo
    out = command("--rules", str(STARTER), "--run", str(tmp_path / "nowhere"), "--index", str(index))
    assert out.returncode != 0 and "No run folder at" in out.stderr and not (tmp_path / "nowhere").exists()
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump({"version": 1, "rules": [{"id": "R-001", "name": "Falls", "then": "explain",
                                                             "cameras": ["CAM-04"], "kinds": ["person_down"],
                                                             "evidence": {"roster": True}, "words": "Fine."}]}))
    out = command("--rules", str(bad), "--run", str(run), "--index", str(index))
    assert out.returncode != 0 and "can never be explained by a rule" in out.stderr
    out = command("--rules", str(STARTER), "--run", str(run), "--index", str(index), "--rule", "R-042")
    assert out.returncode != 0 and "No rule R-042" in out.stderr


def test_with_labels_needs_a_site_with_labels(demo, tmp_path):
    _, _, run = demo
    bare = demo_index(tmp_path, labels=False)
    out = command("--rules", str(STARTER), "--run", str(run), "--index", str(bare), "--with-labels")
    assert out.returncode != 0 and "holds no labels" in out.stderr


# === after the code review: a recorded run that was itself made with rules ====================================
def made_with_rules(aid: str, fields: dict) -> None:
    if aid in ("A-001", "A-004", "A-006"):                     # the hall rows: explained by R-001, no agent call
        fields.update(state="explained", explained_by="rule", rule_id="R-001")
    if aid == "A-011":                                         # the stairwell row: an always_alert rule showed it
        fields.update(always_alert="R-009", agent_verdict="dismiss", route="shown_first")


def test_rows_the_agent_never_decided_on_are_counted_apart(demo, tmp_path):
    """Narrow a rule after a run with rules, then test again: the rows the rule no longer explains have no agent
    verdict in the recorded run. They are not counted as explained, and the report says so."""
    _, site, _ = demo
    narrowed = checked(site, when={"days": ["mon"], "from": "08:00", "to": "12:00"})   # no longer a Sunday rule
    rep = report(demo, narrowed, run=recorded_run(tmp_path, made_with_rules))
    assert rep["rules"][0]["matches"] == []
    assert rep["before"] == {"sent_to_the_guard": 8, "explained": 3, "explained_by_rule": 3, "explained_by_agent": 0}
    assert rep["after"] == {"sent_to_the_guard": 7, "explained": 1, "explained_by_rule": 0, "explained_by_agent": 1,
                            "not_recorded": 3, "agent_calls_saved": 0}
    assert rep["warnings"] == [
        "3 alerts were explained by a rule in the recorded run and are not explained by these rules: A-001, A-004, "
        "A-006. The agent never decided on them, so what it would do is not recorded.",
        "1 alert was sent to the guard by an always_alert rule in the recorded run and is not by these rules: "
        "A-011. It is counted as the agent decided then."]
    text = render(rep)
    assert "to the agent, not recorded" in text and "Warning: 3 alerts were explained by a rule" in text


def test_the_same_rules_on_their_own_run_change_nothing(demo, tmp_path):
    _, site, _ = demo
    always = other(site, "always_alert", "R-009", cameras=["CAM-07"], kinds=["after_hours_person"])
    rep = report(demo, checked(site), always, run=recorded_run(tmp_path, made_with_rules))
    assert rep["warnings"] == [] and rep["after"] == {**rep["before"], "not_recorded": 0, "agent_calls_saved": 0}
