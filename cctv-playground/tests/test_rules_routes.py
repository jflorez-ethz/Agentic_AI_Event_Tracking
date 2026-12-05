"""Site rules at run time (design 2026-12-04-site-rules, section 4): the check in the routes, after linking and
before the agent, and what the agent's task gains for a rule with a video question.

Fake triage functions and the demo site without its videos. No model call.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
from pydantic_ai import models

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentlab import triage_agent  # noqa: E402
from agentlab.triage_agent import rule_lines, task_message  # noqa: E402
from cctv_playground import routes  # noqa: E402
from cctv_playground.alerts import AlertStore  # noqa: E402
from cctv_playground.routes import handle  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from rules_helpers import DAY, candidate, checked, demo_index, demo_records, other, rules_for  # noqa: E402

models.ALLOW_MODEL_REQUESTS = False

RULE_FIELDS = {"explained_by", "rule_id", "rule_name", "rule_words", "rule_evidence", "rules", "always_alert",
               "agent_priority", "priority_rule", "instruction", "instruction_rule"}
LOOK = "Are the people sitting in the stands?"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return load_site(demo_index(tmp_path_factory.mktemp("demo")))


class Tools:
    def __init__(self):
        self.trace = []


class FakeTriage:
    """Returns a fixed verdict, leaves the given tool steps in the trace, and keeps what it was handed."""

    def __init__(self, verdict="escalate", priority="high", steps=("roster",), raises=None, on_call=None):
        self.out = {"verdict": verdict, "priority": priority, "reason": f"The agent says {verdict}.",
                    "evidence": [], "linked_to": None}
        self.steps, self.raises, self.on_call, self.seen = steps, raises, on_call, []

    def __call__(self, cand, tools, open_alerts):
        self.seen.append(cand)
        for tool in self.steps:
            tools.trace.append({"site_time": "13:50:12", "tool": tool, "args": {}, "ok": True, "result": {"rows": []}})
        if self.on_call:
            self.on_call()
        if self.raises:
            raise self.raises
        return dict(self.out)


def run(store, item, triage, rules=None, errors=None) -> dict:
    when = datetime.fromisoformat(item.get("detected_at") or item["at"])
    note = (lambda cid, message: errors.append((cid, message))) if errors is not None else None
    return handle(item, store, triage, Tools, lambda: when, rules=rules, on_rule_error=note)


def hall(first_seen="13:50:00", detected_at="13:50:11", **extra) -> dict:
    return candidate("CAM-03", "after_hours_person", first_seen, detected_at, verification="confirmed", **extra)


def stairs() -> dict:
    return candidate("CAM-07", "after_hours_person", "14:02:20", "14:02:33", verification="confirmed")


# --- 2. an explain rule with no question: no agent call -----------------------------------------------------
def test_explained_by_a_rule_with_no_agent_call(site, tmp_path):
    store, triage = AlertStore(tmp_path), FakeTriage()
    rules = rules_for(site, checked(site))
    assert run(store, hall(), triage, rules) == {"action": "rule", "alert_id": "A-001"}
    assert triage.seen == []                                                       # the agent was never called
    [alert] = store.all()
    assert (alert["verdict"], alert["priority"], alert["state"], alert["route"]) == \
        ("dismiss", "low", "explained", "agent_first")
    assert (alert["explained_by"], alert["rule_id"], alert["rule_name"]) == \
        ("rule", "R-001", "Hall: people during a booked event")
    assert alert["rule_words"] == "People in the Hall during a booked event are expected."
    assert alert["rule_evidence"]["roster"]["who"] == "Hall booking (event of about 20 people)"
    assert alert["reason"].startswith("People in the Hall during a booked event are expected.")
    assert "Site rule R-001" in alert["reason"] and "Roster: Hall booking" in alert["reason"]
    assert alert["trace"] == [] and alert["evidence"] == [] and alert["title"] == "Person in a closed zone"
    assert alert["rules"] == [{"id": "R-001", "name": "Hall: people during a booked event", "then": "explain"}]
    assert alert["candidate"] == hall()                                            # the candidate is untouched


def test_an_explained_alert_is_not_hidden(site, tmp_path):
    """It keeps the verdict name `dismiss` and stays in the store with its reason, for a person to close."""
    store = AlertStore(tmp_path)
    run(store, hall(), FakeTriage(), rules_for(site, checked(site)))
    [alert] = store.all()
    assert alert["verdict"] == "dismiss" and alert["status"] == "closed by agent" and alert["reason"]
    assert store.open_alerts() == []


def test_a_follow_up_is_explained_too_and_follows_its_card(site, tmp_path):
    store, triage = AlertStore(tmp_path), FakeTriage()
    rules = rules_for(site, checked(site))
    run(store, hall(), triage, rules)
    follow = hall("13:52:10", "13:52:24", follow=2)
    assert run(store, follow, triage, rules) == {"action": "rule", "alert_id": "A-002"}
    card, row = store.all()
    assert row["follows"] == card["id"] and row["explained_by"] == "rule" and triage.seen == []


def test_a_rule_that_no_longer_matches_sends_the_follow_up_to_the_agent(site, tmp_path):
    """The organiser's badge of 13:41:05 explains 13:50 within 10 minutes, and not 13:54."""
    store, triage = AlertStore(tmp_path), FakeTriage()
    rules = rules_for(site, checked(site, evidence={"badge": {"doors": ["Hall door"], "within_min": 10}}))
    run(store, hall(), triage, rules)
    assert run(store, hall("13:54:20", "13:54:31", follow=3), triage, rules)["action"] == "agent_first"
    explained, by_agent = store.all()
    assert explained["explained_by"] == "rule" and "explained_by" not in by_agent
    assert by_agent["verdict"] == "escalate" and [c["candidate_id"] for c in triage.seen] == [by_agent["candidate"]["candidate_id"]]


# --- 1. always_alert: the existing shown-first route --------------------------------------------------------
def test_always_alert_takes_the_shown_first_route(site, tmp_path):
    store, seen = AlertStore(tmp_path), []
    triage = FakeTriage("dismiss", "low", on_call=lambda: seen.append(store.all()[0]["state"]))
    rules = rules_for(site, checked(site), other(site, "always_alert", "R-002"))
    assert run(store, hall(), triage, rules) == {"action": "shown_first", "alert_id": "A-001"}
    assert seen == ["checking"]                               # written at once, before the agent ran
    [alert] = store.all()
    assert (alert["verdict"], alert["agent_verdict"], alert["state"]) == ("escalate", "dismiss", "checked")
    assert alert["overrides"] == ["shown first"] and alert["reason"].endswith(routes.SHOWN_FIRST_NOTE)
    assert alert["priority"] == "high" and alert["route"] == "shown_first" and alert["always_alert"] == "R-002"
    assert "explained_by" not in alert                        # not explained, though the hall rule matched too
    assert [r["id"] for r in alert["rules"]] == ["R-001", "R-002"]
    assert triage.seen[0]["route"] == "shown_first"           # the agent is told the guard already has it
    assert alert["candidate"]["route"] == "shown_first" and store.open_alerts()[0]["id"] == "A-001"


def test_always_alert_on_an_alert_that_is_shown_first_anyway(site, tmp_path):
    store = AlertStore(tmp_path)
    fall = candidate("CAM-04", "person_down", "13:56:30", "13:56:45")
    rules = rules_for(site, other(site, "always_alert", "R-002", cameras=["CAM-04"], kinds=["person_down"]))
    run(store, fall, FakeTriage(), rules)
    [alert] = store.all()
    assert (alert["verdict"], alert["priority"], alert["always_alert"]) == ("escalate", "high", "R-002")
    assert alert["candidate"] == fall


# --- 3. an explain rule with a question: the agent runs ------------------------------------------------------
def test_look_rule_reaches_the_agent(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = rules_for(site, checked(site, look=LOOK))
    triage = FakeTriage("dismiss", "low", steps=("roster", "get_clip", "ask_video"))
    assert run(store, hall(), triage, rules) == {"action": "agent_first", "alert_id": "A-001"}
    handed = triage.seen[0]
    assert handed["site_rule"] == {"id": "R-001", "name": "Hall: people during a booked event",
                                   "words": "People in the Hall during a booked event are expected.", "look": LOOK,
                                   "cited": handed["site_rule"]["cited"]}
    assert {k: v for k, v in handed.items() if k != "site_rule"} == hall()
    [alert] = store.all()
    assert (alert["verdict"], alert["explained_by"], alert["rule_id"]) == ("dismiss", "rule+agent", "R-001")
    assert alert["rule_evidence"]["roster"] and alert["reason"] == "The agent says dismiss."
    assert [s["tool"] for s in alert["trace"]] == ["roster", "get_clip", "ask_video"]


def test_look_rule_without_a_video_answer_is_the_agents_own(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = rules_for(site, checked(site, look=LOOK))
    run(store, hall(), FakeTriage("dismiss", "low", steps=("roster",)), rules)
    [alert] = store.all()
    assert alert["explained_by"] == "agent" and "rule_id" not in alert
    assert alert["rules"] == [{"id": "R-001", "name": "Hall: people during a booked event", "then": "explain"}]


def test_look_rule_and_the_agent_escalates_or_fails(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = rules_for(site, checked(site, look=LOOK))
    run(store, hall(), FakeTriage("escalate", "high", steps=("ask_video",)), rules)
    run(store, hall("13:52:10", "13:52:24", n=2), FakeTriage(raises=RuntimeError("video model down")), rules)
    escalated, failed = store.all()
    assert escalated["verdict"] == "escalate" and "explained_by" not in escalated
    assert (failed["verdict"], failed["priority"]) == ("escalate", "medium") and "explained_by" not in failed
    assert failed["reason"] == "Agent could not finish: RuntimeError: video model down. Passed to a person."


# --- 4. no rule matches: the agent decides as today ----------------------------------------------------------
def test_agent_dismissal_records_agent(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = rules_for(site, checked(site))                    # a hall rule; the alerts are at the stairwell door
    run(store, stairs(), FakeTriage("dismiss", "low"), rules)
    run(store, {**stairs(), "candidate_id": "CAM-07-other"}, FakeTriage("escalate", "high"), rules)
    dismissed, escalated = store.all()
    assert dismissed["explained_by"] == "agent" and not RULE_FIELDS & (set(dismissed) - {"explained_by"})
    assert not RULE_FIELDS & set(escalated)                   # nothing matched: nothing is added


# --- then: priority and instruction ----------------------------------------------------------------------------
def test_priority_and_instruction_are_applied(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = rules_for(site, other(site, "priority", "R-002", priority="medium", cameras=["CAM-07"]),
                      other(site, "instruction", "R-003", instruction="Check the stairwell door by hand.",
                            cameras=["CAM-07"]))
    run(store, stairs(), FakeTriage("escalate", "high"), rules)
    [alert] = store.all()
    assert (alert["priority"], alert["agent_priority"], alert["priority_rule"]) == ("medium", "high", "R-002")
    assert (alert["instruction"], alert["instruction_rule"]) == ("Check the stairwell door by hand.", "R-003")
    assert [r["then"] for r in alert["rules"]] == ["priority", "instruction"]


def test_priority_rule_leaves_a_dismissal_alone(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = rules_for(site, other(site, "priority", "R-002", priority="high", cameras=["CAM-07"]))
    run(store, stairs(), FakeTriage("dismiss", "low"), rules)
    [alert] = store.all()
    assert alert["priority"] == "low" and "priority_rule" not in alert and alert["explained_by"] == "agent"


def test_instruction_on_a_fall_is_there_at_once_and_stays(site, tmp_path):
    store, seen = AlertStore(tmp_path), []
    fall = candidate("CAM-04", "person_down", "13:56:30", "13:56:45")
    rules = rules_for(site, other(site, "instruction", "R-004", instruction="Send the first-aider.",
                                  cameras=["CAM-04"], kinds=["person_down"]))
    run(store, fall, FakeTriage(on_call=lambda: seen.append(store.all()[0].get("instruction"))), rules)
    assert seen == ["Send the first-aider."]                  # on the card before the agent has looked
    [alert] = store.all()
    assert (alert["instruction"], alert["verdict"], alert["priority"]) == ("Send the first-aider.", "escalate", "high")


def test_instruction_on_an_explained_alert(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = rules_for(site, checked(site), other(site, "instruction", "R-003", instruction="Check the booking."))
    run(store, hall(), FakeTriage(), rules)
    [alert] = store.all()
    assert alert["explained_by"] == "rule" and alert["instruction"] == "Check the booking."


# --- linking comes first; updates are never checked ----------------------------------------------------------------
class Counting:
    """The real rules, counting how often they are asked."""

    def __init__(self, rules):
        self.rules, self.asked = rules, []

    def decide(self, cand):
        self.asked.append(cand["candidate_id"])
        return self.rules.decide(cand)

    def after_agent(self, *args):
        return self.rules.after_agent(*args)

    def finish(self, *args):
        return self.rules.finish(*args)


def test_linking_comes_first(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = Counting(rules_for(site, other(site, "instruction", "R-003", instruction="Send the first-aider.",
                                           cameras=["CAM-04"], kinds=["person_down"])))
    zoom = candidate("CAM-04", "person_down", "13:56:30", "13:56:45")
    scene = candidate("CAM-04", "person_down", "13:56:30", "13:56:45", n=2)
    scene["perception"]["whole_scene"] = True                 # the same fall on the whole scene: same card
    run(store, zoom, FakeTriage(), rules)
    assert run(store, scene, FakeTriage(), rules) == {"action": "attach", "alert_id": "A-001"}
    assert rules.asked == [zoom["candidate_id"]]              # the attached alert was never checked


def test_updates_are_never_checked(site, tmp_path):
    store = AlertStore(tmp_path)
    rules = Counting(rules_for(site, checked(site)))
    run(store, hall(), FakeTriage(), rules)
    update = {"update_id": f"{hall()['candidate_id']}@20000000", "update_of": hall()["candidate_id"],
              "camera_id": "CAM-03", "at": DAY + "13:50:20",
              "perception": {"id": "CAM-03-20180311-0001", "pieces": [], "answers": [], "verification": None}}
    assert run(store, update, FakeTriage(), rules) == {"action": "update", "alert_id": "A-001"}
    assert rules.asked == [hall()["candidate_id"]]


# --- an error in the rule code never explains an alert --------------------------------------------------------------
class Exploding:
    def decide(self, cand):
        raise RuntimeError("the rule code broke")


class BrokenRecords:
    def roster(self, at):
        raise RuntimeError("the roster file is gone")

    def access_log(self, start, end, door=None):
        return []


@pytest.mark.parametrize("make", [lambda site: Exploding(),
                                  lambda site: rules_for(site, checked(site), records=BrokenRecords())])
def test_a_rule_error_goes_on_to_the_agent(site, tmp_path, make):
    store, triage, errors = AlertStore(tmp_path), FakeTriage("escalate", "high"), []
    assert run(store, hall(), triage, make(site), errors) == {"action": "agent_first", "alert_id": "A-001"}
    assert [c["candidate_id"] for c in triage.seen] == [hall()["candidate_id"]] and triage.seen[0] == hall()
    [alert] = store.all()
    assert alert["verdict"] == "escalate" and not RULE_FIELDS & set(alert)
    [(cid, message)] = errors
    assert cid == hall()["candidate_id"] and message.startswith("RuntimeError: the r")


def test_an_error_after_the_decision_drops_the_rules_too(site, tmp_path):
    class BreaksLater(Counting):
        def finish(self, *args):
            raise ValueError("cannot finish")

    store, errors = AlertStore(tmp_path), []
    rules = BreaksLater(rules_for(site, other(site, "priority", "R-002", priority="low", cameras=["CAM-07"])))
    run(store, stairs(), FakeTriage("escalate", "high"), rules, errors)
    [alert] = store.all()
    assert (alert["verdict"], alert["priority"]) == ("escalate", "high") and "priority_rule" not in alert
    assert errors == [(stairs()["candidate_id"], "ValueError: cannot finish")]


def test_a_rule_error_without_a_listener_is_still_safe(site, tmp_path):
    store = AlertStore(tmp_path)
    assert run(store, hall(), FakeTriage(), Exploding())["action"] == "agent_first"


# --- without rules: nothing is added ---------------------------------------------------------------------------------
def test_without_rules_nothing_is_added(site, tmp_path):
    store = AlertStore(tmp_path)
    fall = candidate("CAM-04", "person_down", "13:56:30", "13:56:45")
    run(store, hall(), FakeTriage("dismiss", "low"))
    run(store, stairs(), FakeTriage("escalate", "high"))
    run(store, fall, FakeTriage())
    text = (tmp_path / "alerts.jsonl").read_text() + (tmp_path / "updates.jsonl").read_text()
    for field in RULE_FIELDS | {"site_rule", "explained"}:
        assert f'"{field}"' not in text, field
    assert [a["candidate"] for a in store.all()] == [hall(), stairs(), fall]


# --- the agent's task ------------------------------------------------------------------------------------------------
def test_task_gains_the_rule(site):
    rule = {"id": "R-003", "name": "Drop-off loop: the guard arriving by car",
            "words": "The weekend guard arrives by car and badges at the main gate.",
            "look": "Is the moving object a vehicle?",
            "cited": "Badge: B-0412 (Weekend guard) at Main gate, 13:54:22, granted."}
    cand = {**candidate("CAM-01", "after_hours_activity", "13:54:20", "13:54:33"), "site_rule": rule}
    task = task_message(cand, "13:54:33", site.camera("CAM-01"), [], ["Loop and access road"])
    for part in ("Site rule R-003", "Drop-off loop: the guard arriving by car", rule["words"], rule["cited"],
                 '"Is the moving object a vehicle?"', "ask_video"):
        assert part in task, part
    assert rule_lines(cand) == [line for line in task.splitlines() if "ite rule" in line or "The rule asks" in line]
    lines = task.splitlines()
    assert lines.index(rule_lines(cand)[0]) < lines.index("- Site time now: 13:54:33")


def test_task_is_unchanged_without_a_rule(site):
    cand = candidate("CAM-01", "after_hours_activity", "13:54:20", "13:54:33")
    task = task_message(cand, "13:54:33", site.camera("CAM-01"), [], ["Loop and access road"])
    assert "rule" not in task.lower().replace("its object rule", "")
    ruled = task_message({**cand, "site_rule": {"id": "R-9", "name": "n", "words": "w", "look": "q", "cited": "c"}},
                         "13:54:33", site.camera("CAM-01"), [], ["Loop and access road"])
    assert [line for line in ruled.splitlines() if line not in task.splitlines()] == \
        rule_lines({"site_rule": {"id": "R-9", "name": "n", "words": "w", "look": "q", "cited": "c"}})


AT_AGENT_V1 = {  # SHA-256 of each text at the frozen tag agent-v1
    "INSTRUCTIONS": "20f47892b04f151be86643b3b1282085f79b61d1a6ddbe02632f841021844b9c",
    "PERCEPTION_INSTRUCTIONS": "71f8d035339aedb06be78fdf2815f7fe1916d4d6080807806c041b0a8e696296",
    "SAFETY_NOTE": "8ade43e6c432b6cbd69290528c68eaefd7663051f844b8532b0b1df030251f99",
    "SAFETY_NOTES": "0c423db2d120f7f882d03f28a8b62b987f1c9c8f5ac47466f2df1614272c4482",
    "BAD_LINK_NOTE": "696b15d09db6539fbbdf627131e2edab053483f19256d976c01b5f6c8b97ec43",
    "UNCITED_NOTE": "3f3ebbd5bdc39e8eef167b8a94acd389be43a6ed2a90b6a029fac6e2ec013017",
    "HINT_NOTE": "bc0afd69f1c21612537303da390e90bdd1d1296ccf71fb1e9b8e20eabedf783b",
    "HINT_LINK_NOTE": "4c1b8795b1a04be16a2a949b1668e169f5fc97210a34e4aafb808d098ba951fc",
    "SHOWN_FIRST_NOTE": "90675fb6856e2f62f1c5522731335eb9b90ecef7fc2052975abd020df8961f46",
}


def test_prompts_and_notes_are_untouched():
    """The agent's instructions and the guardrail notes keep the text they had at the frozen tag."""
    for name, expected in AT_AGENT_V1.items():
        value = getattr(routes if name == "SHOWN_FIRST_NOTE" else triage_agent, name)
        text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
        assert hashlib.sha256(text.encode()).hexdigest() == expected, name


# === after the code review ==================================================================================
def test_an_error_in_finish_never_explains(site, tmp_path):
    """The rule matched and would explain, then the rule code fails while the alert is built: nothing is
    explained, the agent decides, and the error is noted once."""
    class FinishBreaks(Counting):
        def finish(self, *args):
            raise ValueError("cannot finish")

    store, triage, errors = AlertStore(tmp_path), FakeTriage("escalate", "high"), []
    assert run(store, hall(), triage, FinishBreaks(rules_for(site, checked(site))), errors) == \
        {"action": "agent_first", "alert_id": "A-001"}
    [alert] = store.all()
    assert [c["candidate_id"] for c in triage.seen] == [hall()["candidate_id"]]
    assert alert["verdict"] == "escalate" and alert["state"] == "checked" and not RULE_FIELDS & set(alert)
    assert errors == [(hall()["candidate_id"], "ValueError: cannot finish")]
