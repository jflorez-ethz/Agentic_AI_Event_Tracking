"""Site rules in a whole replay (design 2026-12-04-site-rules, sections 4 and 5): --site-rules on evaluate.py
and run_replay.py, the run-log fields, the summary counts and the audit log. No model call.

The site is the snapshot test site (tests/golden_helpers.py): CAM-C holds six closed-zone alerts, and the roster
books its area (Stairs) until 02:08, which covers the first three.
"""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from datetime import timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import evaluate  # noqa: E402
import run_replay  # noqa: E402
from agentlab import audit, run_log  # noqa: E402
from cctv_playground.alerts import AlertStore  # noqa: E402
from cctv_playground.clock import ReplayClock  # noqa: E402
from cctv_playground.context import SiteContext  # noqa: E402
from cctv_playground.perception import PerceptionDetector  # noqa: E402
from cctv_playground.recorder import Recorder  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.tools import AgentTools  # noqa: E402
from golden_helpers import FixedTriage, build_site  # noqa: E402

RULES = textwrap.dedent("""
    # Rules of the snapshot test site.
    version: 1
    site: Snapshot test site
    rules:
      - id: R-001
        name: "Stairs: the booked repair"
        status: active
        then: explain
        cameras: [CAM-C]
        kinds: [after_hours_person, after_hours_activity]
        evidence: {roster: true}
        words: "People on the stairs during the booked repair are expected."
      - id: R-002
        name: "Loading bay: a person is always shown"
        status: active
        then: always_alert
        areas: [Loading bay]
        kinds: [after_hours_person]
      - id: R-003
        name: "Waiting area: objects"
        status: active
        then: instruction
        cameras: [CAM-D]
        kinds: [unattended_object]
        instruction: "Ask at the desk before touching the object."
      - id: R-004
        name: "Lobby: a draft that must do nothing"
        status: draft
        then: always_alert
        cameras: [CAM-B]
        kinds: [person_down]
""")
SUMMARY_KEYS = {"explained_by_rule", "explained_by_agent", "agent_calls_saved"}


@pytest.fixture(scope="module")
def replay_site(tmp_path_factory):
    """(site index, perception run folder, rule file)."""
    d = tmp_path_factory.mktemp("rules_site")
    index, run = build_site(d)
    rules = d / "site_rules.yaml"
    rules.write_text(RULES, encoding="utf-8")
    return index, run, rules


@pytest.fixture(scope="module")
def plain(replay_site):
    index, run, _ = replay_site
    return evaluate.run_perception(str(index), run)


@pytest.fixture(scope="module")
def ruled(replay_site):
    index, run, rules = replay_site
    return evaluate.run_perception(str(index), run, site_rules=rules)


def triaged(result: dict) -> list[dict]:
    return [r for card in result["cards"] for r in [card, *card["follow_ups"]]]


def test_rows_and_summary_with_rules(ruled):
    stairs = [c for c in ruled["cards"] if c["camera"] == "CAM-C"]
    assert [(c["explained_by"], c["rule_id"], c["dismissed_by"], c["verdict"]) for c in stairs] == [
        ("rule", "R-001", "rule", "dismiss")] * 3 + [(None, None, None, "escalate")] * 2
    for card in stairs[:3]:
        assert card["tools"] == [] and card["guard_visible"] is None and card["agent_s"] is None
        assert card["reason"].startswith("People on the stairs during the booked repair are expected.")
        assert "Site rule R-001" in card["reason"] and "Roster: Stair repair" in card["reason"]
    s = ruled["summary"]
    assert (s["explained_by_rule"], s["explained_by_agent"], s["agent_calls_saved"]) == (3, 0, 3)
    assert ruled["rule_errors"] == []


def test_always_alert_in_a_replay(ruled, plain):
    bay = next(c for c in ruled["cards"] if c["camera"] == "CAM-E")
    person = next(f for f in bay["follow_ups"] if f["candidate_id"].endswith("#3"))   # the confirmed person
    assert person["verdict"] == "escalate" and person["guard_visible"] == person["perception_time"]  # shown at once
    assert person["explained_by"] is None and person["rule_id"] is None
    before = next(c for c in plain["cards"] if c["camera"] == "CAM-E")
    assert bay["verdict"] == before["verdict"]            # the first candidate (no person confirmed) is as before


def test_new_fields_in_both_modes(plain, ruled):
    for result in (plain, ruled):
        assert SUMMARY_KEYS <= set(result["summary"])
        for row in triaged(result):
            assert {"explained_by", "rule_id"} <= set(row)
    s = plain["summary"]                                   # without rules: the stub dismissed the same three
    assert (s["explained_by_rule"], s["explained_by_agent"], s["agent_calls_saved"]) == (0, 3, 0)
    dismissed = [r for r in triaged(plain) if r["verdict"] == "dismiss"]
    assert len(dismissed) == 3 and all((r["explained_by"], r["rule_id"], r["dismissed_by"]) == ("agent", None, "agent")
                                       for r in dismissed)
    assert all(r["explained_by"] is None for r in triaged(plain) if r["verdict"] != "dismiss")
    assert "rule_errors" not in plain                      # the result keeps its shape without rules


def test_alerts_no_rule_touches_are_as_without_rules(plain, ruled):
    """Every row the rules did not act on is the same row as in the run without rules."""
    touched = {"CAM-C", "CAM-D", "CAM-E"}
    assert [c for c in ruled["cards"] if c["camera"] not in touched] == \
        [c for c in plain["cards"] if c["camera"] not in touched]
    same = ("verdict", "priority", "perception_time", "guard_visible", "kinds", "perception_ids")
    for a, b in zip(ruled["cards"], plain["cards"]):
        if a["camera"] in ("CAM-C", "CAM-D"):              # explained by a rule the stub agreed with; an instruction
            assert {k: a[k] for k in same} == {k: b[k] for k in same}, a["card"]
    assert [e["verdict"] for e in ruled["events"]] == [e["verdict"] for e in plain["events"]]
    assert {k: v for k, v in ruled["summary"].items() if k not in SUMMARY_KEYS | {"alerts_sent_to_a_person"}} == \
        {k: v for k, v in plain["summary"].items() if k not in SUMMARY_KEYS | {"alerts_sent_to_a_person"}}


def test_old_run_log_scores_again(plain):
    """A run log written before these fields existed (as the kept runs under runs/) is still scored."""
    old = json.loads(json.dumps(plain["cards"]))
    for row in old:
        for r in [row, *row["follow_ups"]]:
            del r["explained_by"], r["rule_id"]
    s = run_log.score(old, [])["summary"]
    assert (s["explained_by_rule"], s["explained_by_agent"], s["agent_calls_saved"]) == (0, 3, 0)


def test_a_run_log_with_rules_scores_again_from_its_rows(ruled, replay_site):
    index, _, _ = replay_site
    again = run_log.score(json.loads(json.dumps(ruled["cards"])), load_site(index).labels)["summary"]
    assert {k: again[k] for k in SUMMARY_KEYS} == {k: ruled["summary"][k] for k in SUMMARY_KEYS}


def test_rule_plus_agent_is_counted_as_a_rule_but_saves_no_call():
    row = {"card": "A-001", "perception_ids": ["X-1"], "camera": "X", "kinds": ["after_hours_person"],
           "title": "Person in a closed zone", "route": "agent_first", "perception_time": "2026-01-10T02:00:10",
           "reason": "x", "verdict": "dismiss", "guard_visible": None, "cost_usd": None, "shown": [],
           "matched_labels": [],
           "explained_by": "rule+agent", "rule_id": "R-003",
           "follow_ups": [{"verdict": "dismiss", "guard_visible": None, "explained_by": "agent", "rule_id": None},
                          {"verdict": "dismiss", "guard_visible": None, "explained_by": "rule", "rule_id": "R-001"}]}
    s = run_log.score([row], [])["summary"]
    assert (s["explained_by_rule"], s["explained_by_agent"], s["agent_calls_saved"]) == (2, 1, 1)


# --- no rule code runs without the flag --------------------------------------------------------------
SCRIPT = textwrap.dedent("""
    import sys
    from pathlib import Path
    root, site_dir, work, rules = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
    sys.path[:0] = [root, root + "/tests"]
    import evaluate
    from golden_helpers import snapshot
    index, run = site_dir / "site" / "index.json", site_dir / "run"
    options = {"site_rules": rules} if rules != "-" else {}
    snapshot(index, run, work, **options)        # the stub run, a kept run and the replay ticks
    sys.argv = ["evaluate.py", "--index", str(index), "--detector", "perception", "--perception-run", str(run)]
    evaluate.main()
    print("RULE CODE LOADED" if "cctv_playground.site_rules" in sys.modules else "NO RULE CODE")
""")


def in_a_fresh_process(replay_site, tmp_path, rules: str) -> str:
    index, run, _ = replay_site
    out = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT), str(index.parent.parent), str(tmp_path), rules],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip().splitlines()[-1]


def test_no_rule_code_runs_without_the_flag(replay_site, tmp_path):
    """A stub replay, a kept run, the replay ticks and evaluate.main: the rule module is never even loaded."""
    assert in_a_fresh_process(replay_site, tmp_path, "-") == "NO RULE CODE"


def test_the_flag_is_what_loads_the_rule_code(replay_site, tmp_path):
    """The control: the same process with the rules does load it, so the test above can tell."""
    assert in_a_fresh_process(replay_site, tmp_path, str(replay_site[2])) == "RULE CODE LOADED"


# --- the commands ---------------------------------------------------------------------------------------
def main_args(index, run, *more: str) -> list[str]:
    return ["evaluate.py", "--index", str(index), "--detector", "perception", "--perception-run", str(run), *more]


def test_main_site_rules(replay_site, tmp_path, monkeypatch, capsys):
    index, run, rules = replay_site
    monkeypatch.setattr(sys, "argv", main_args(index, run, "--site-rules", str(rules), "--json",
                                               str(tmp_path / "out.json")))
    evaluate.main()
    printed = capsys.readouterr().out
    assert "explained by rule R-001, no agent call" in printed
    assert "3 explained by a rule, 0 by the agent, 3 agent calls saved" in printed
    result = json.loads((tmp_path / "out.json").read_text())
    assert result["summary"]["agent_calls_saved"] == 3 and result["rule_errors"] == []


def test_main_prints_no_rule_lines_without_the_flag(replay_site, monkeypatch, capsys):
    index, run, _ = replay_site
    monkeypatch.setattr(sys, "argv", main_args(index, run))
    evaluate.main()
    printed = capsys.readouterr().out
    assert "explained by rule R-" not in printed and "Site rules (" not in printed
    assert "explained by rule            0" in printed   # the three counts are in the summary in both modes


def test_site_rules_need_the_perception_detector(replay_site, monkeypatch):
    index, _, rules = replay_site
    for module, name in ((evaluate, "evaluate.py"), (run_replay, "run_replay.py")):
        monkeypatch.setattr(sys, "argv", [name, "--index", str(index), "--site-rules", str(rules)])
        with pytest.raises(SystemExit) as err:
            module.main()
        assert str(err.value) == ("--site-rules works with --detector perception only: "
                                  "the rules are for perception alerts.")


def test_a_refused_rule_file_stops_before_the_replay(replay_site, tmp_path, monkeypatch):
    index, run, _ = replay_site
    bad = tmp_path / "bad.yaml"
    bad.write_text(RULES.replace("kinds: [after_hours_person, after_hours_activity]", "kinds: [person_down]"))
    monkeypatch.setattr(evaluate, "run_perception", lambda *a, **k: pytest.fail("the replay started"))
    monkeypatch.setattr(sys, "argv", main_args(index, run, "--site-rules", str(bad)))
    with pytest.raises(SystemExit) as err:
        evaluate.main()
    assert "is refused" in str(err.value) and "can never be explained by a rule" in str(err.value)


def test_repeats_pass_the_rules_on(replay_site):
    index, run, rules = replay_site
    out = evaluate.run_repeats(str(index), 2, lambda i: None, perception_run=run, site_rules=rules)
    assert [r["summary"]["agent_calls_saved"] for r in out["runs"]] == [3, 3]
    assert out["aggregate"]["summary"]["explained_by_rule"] == {"mean": 3, "min": 3, "max": 3}
    plain = evaluate.run_repeats(str(index), 1, lambda i: None, perception_run=run)
    assert plain["runs"][0]["summary"]["agent_calls_saved"] == 0


# --- a kept run: the audit log --------------------------------------------------------------------------
def test_audit_holds_the_rules_and_the_explained_alerts(replay_site, tmp_path):
    index, run, rules = replay_site
    triage = FixedTriage(tmp_path / "kept")
    result = evaluate.run_perception(str(index), run, triage_fn=triage, keep_run=True, site_rules=rules)
    entries = audit.read(tmp_path / "kept")
    first = entries[0]
    assert first["type"] == "site_rules" and first["file"] == str(rules) and len(first["sha256"]) == 64
    assert first["active"] == ["R-001", "R-002", "R-003"]
    by_rule = [e for e in entries if e["type"] == "verdict" and e.get("explained_by") == "rule"]
    assert len(by_rule) == 3 and all(e["rule_id"] == "R-001" and e["verdict"] == "dismiss" for e in by_rule)
    assert all(e["run_file"] is None and "model" not in e and "cost_usd" not in e for e in by_rule)
    assert not [e for e in entries if e["type"] == "rule_error"]
    assert not {e["candidate_id"] for e in by_rule} & set(triage.stats)        # no agent call for those three
    assert result["summary"]["agent_calls_saved"] == 3
    rows = run_log.read(tmp_path / "kept" / "run_log.jsonl")
    assert sum(1 for r in rows if r["explained_by"] == "rule") == 3
    hints = [a for a in AlertStore(tmp_path / "kept").all() if a["candidate"]["camera_id"] == "CAM-D"]
    assert hints and all(a["instruction"] == "Ask at the desk before touching the object." for a in hints)
    assert all(a["verdict"] == "escalate" for a in hints)                      # an instruction changes no verdict


def test_rule_errors_are_noted_in_the_audit_log(replay_site, tmp_path, monkeypatch):
    from cctv_playground import site_rules
    index, run, rules = replay_site
    real = site_rules.match

    def breaks_on_one(rule, cand, site, records):
        if cand["candidate_id"] == "CAM-C-G509-0002":
            raise RuntimeError("the rule code broke")
        return real(rule, cand, site, records)

    monkeypatch.setattr(site_rules, "match", breaks_on_one)
    triage = FixedTriage(tmp_path / "kept")
    result = evaluate.run_perception(str(index), run, triage_fn=triage, keep_run=True, site_rules=rules)
    [error] = [e for e in audit.read(tmp_path / "kept") if e["type"] == "rule_error"]
    assert error["candidate_id"] == "CAM-C-G509-0002" and error["error"] == "RuntimeError: the rule code broke"
    assert "as if no rule matched" in error["note"]
    assert result["rule_errors"] == [{"candidate_id": "CAM-C-G509-0002", "error": "RuntimeError: the rule code broke"}]
    assert "CAM-C-G509-0002" in triage.stats                                   # it went on to the agent
    row = next(c for c in result["cards"] if "CAM-C-G509-0002" in c["perception_ids"])
    assert row["explained_by"] == "agent" and row["rule_id"] is None            # the agent's own dismissal
    assert result["summary"]["agent_calls_saved"] == 2


# --- the live replay ------------------------------------------------------------------------------------
def test_run_replay_tick_with_rules(replay_site, tmp_path):
    from cctv_playground.site_rules import SiteRules, load_rules
    index, run, rules_file = replay_site
    site = load_site(index)
    clock = ReplayClock(site.start, site.end)
    store = AlertStore(tmp_path / "runtime")
    detector = PerceptionDetector(site, run)
    recorder, context = Recorder(site, clock, tmp_path / "clips"), SiteContext(site, clock)
    rules = SiteRules(load_rules(rules_file, site), site, context)
    clock.jump(site.start + timedelta(seconds=400))
    lines = run_replay.tick(clock.now(), detector, store, lambda: AgentTools(recorder, context), clock.now,
                            rules=rules)
    explained = [line for line in lines if "explained by rule R-001, no agent call" in line]
    assert len(explained) == 3 and all(" CAM-C Person in a closed zone: " in line for line in explained)
    assert all("People on the stairs during the booked repair are expected." in line for line in explained)
    stored = [a for a in store.all() if a.get("explained_by") == "rule"]
    assert len(stored) == 3 and all(a["trace"] == [] for a in stored)


# --- the terminal review of a run made with rules -------------------------------------------------------
def test_review_says_who_explained_an_alert(replay_site, tmp_path):
    """An explained alert is not hidden: it is in the review's list of closed alerts, and the screen says a rule
    explained it, not the agent."""
    from agentlab import review
    index, run, rules = replay_site
    evaluate.run_perception(str(index), run, triage_fn=FixedTriage(tmp_path / "kept"), keep_run=True, site_rules=rules)
    closed = review.closed(tmp_path / "kept")
    by_rule = [a for a in closed if a.get("explained_by") == "rule"]
    assert len(by_rule) == 3
    lines = review.render_alert(by_rule[0], color=False).splitlines()
    assert lines[1].startswith("Rule R-001: explained, no agent call. People on the stairs during the booked repair")
    by_agent = next(a for a in closed if a.get("explained_by") == "agent")
    assert review.render_alert(by_agent, color=False).splitlines()[1].startswith("Agent: dismiss. ")
    both = {**by_rule[0], "explained_by": "rule+agent"}
    assert review.render_alert(both, color=False).splitlines()[1].startswith("Rule R-001 and the agent: explained. ")
    # and a person can still close or reopen it, as any closed alert
    entry = review.decide(tmp_path / "kept", by_rule[0]["id"], "reopen", "Nobody booked the stairs today.")
    assert entry["decision"] == "reopen" and entry["agreed"] is False
