"""No rule and no model can explain, hide or lower a fall, a fight or an unattended object.

These tests go past the file check on purpose: the rule objects are built in code, as a bug or a hand-edited
store could build them. The locks must hold where the rule is applied, not only where it is loaded.
No model call, no video.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.clock import ReplayClock  # noqa: E402
from cctv_playground.context import SiteContext  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.site_rules import SiteRules, check_rule, match  # noqa: E402
from rules_helpers import candidate, demo_index  # noqa: E402

URGENT = ("person_down", "fight", "unattended_object")
WHOLE_DAY = {"days": [], "from": "00:00", "to": "24:00"}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return load_site(demo_index(tmp_path_factory.mktemp("demo")))


@pytest.fixture(scope="module")
def records(site):
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.end)
    return SiteContext(site, clock)


def unchecked(then: str = "explain", kinds=URGENT, look: str | None = None, **more) -> dict:
    """A rule in the loaded form that never went through check_rule: it names every camera, the whole day."""
    r = {"id": "R-666", "name": "Explain everything", "status": "active", "then": then,
         "cameras": [f"CAM-0{i}" for i in range(1, 8)], "areas": [], "kinds": list(kinds), "when": dict(WHOLE_DAY),
         "evidence": {"roster": False, "badge": None, "person_check": None}, "look": look, "priority": None,
         "instruction": None, "words": "Nothing to see here.", "source": "user"}
    r.update(more)
    return r


def rules_of(site, records, *rules: dict) -> SiteRules:
    return SiteRules({"rules": list(rules)}, site, records)


def urgent_candidates() -> list[dict]:
    return [candidate("CAM-04", "person_down", "13:56:30", "13:56:45"),
            candidate("CAM-04", "fight", "13:57:30", "13:57:45"),
            candidate("CAM-05", "unattended_object", "13:58:50", "13:59:00"),
            candidate("CAM-05", "unattended_object", "13:58:50", "13:59:30", hint=True),          # an object hint
            candidate("CAM-04", "person_down", "13:56:30", "13:56:45", route="agent_first"),     # a forged route
            candidate("CAM-04", "fight", "13:57:30", "13:57:45", follow=2)]                       # a follow-up


def test_the_file_check_refuses_these_rules(site):
    """The first lock: such a rule never loads."""
    for kind in URGENT:
        assert any("can never be explained by a rule" in r for r in check_rule(unchecked(kinds=[kind]), site))


@pytest.mark.parametrize("look", [None, "Is the person only resting?"])
def test_decide_never_explains_an_urgent_kind(site, records, look):
    """The second lock: even a rule that was never checked cannot explain a fall, a fight or an object."""
    rule = unchecked(look=look)
    rules = rules_of(site, records, rule)
    for cand in urgent_candidates():
        assert match(rule, cand, site, records) is not None      # in every other way, the rule matches
        d = rules.decide(cand)
        assert d["action"] is None and d["record"] is None and d["task"] is None, cand["candidate_id"]
        assert d["matched"] == [] and d["error"] is None


def test_decide_never_explains_a_shown_first_route(site, records):
    """A closed-zone alert that an always_alert rule sent to the guard is not explained on its way."""
    rule = unchecked(kinds=["after_hours_person"])
    hall = candidate("CAM-03", "after_hours_person", "13:50:00", "13:50:11")
    assert rules_of(site, records, rule).decide(hall)["action"] == "explain"   # the control: agent first
    shown = {**hall, "route": "shown_first"}
    assert rules_of(site, records, rule).decide(shown)["action"] is None
    both = rules_of(site, records, rule, unchecked("always_alert", ["after_hours_person"], id="R-667"))
    assert both.decide(hall)["action"] == "always_alert"


def test_a_kind_perception_added_later_is_never_explained(site, records):
    """An unknown class keeps its name as its kind and is shown first. No rule explains it."""
    unknown = {**candidate("CAM-04", "person_down", "13:56:30", "13:56:45"), "kind": "immobile"}
    d = rules_of(site, records, unchecked(kinds=["immobile"])).decide({**unknown, "route": "agent_first"})
    assert d["action"] is None and d["matched"] == []


@pytest.mark.parametrize("kind, floor", [("person_down", "high"), ("fight", "high"), ("unattended_object", "medium"),
                                         ("immobile", "high")])
def test_priority_never_goes_below_the_floor(site, records, kind, floor):
    """A priority rule that was never checked still cannot lower an urgent alert."""
    low = unchecked("priority", [kind], priority="low", words=None)
    rules = rules_of(site, records, low)
    cand = {**candidate("CAM-04", "person_down", "13:56:30", "13:56:45"), "kind": kind}
    got = rules.finish(rules.decide(cand), cand, {"verdict": "escalate", "priority": floor, "reason": "x"})
    assert got["priority"] == floor and got["verdict"] == "escalate"
    high = rules.finish(rules.decide(cand), cand, {"verdict": "escalate", "priority": "high", "reason": "x"})
    assert high["priority"] in ("high", floor) and high["priority"] != "low"


def test_priority_may_lower_a_closed_zone_alert(site, records):
    """The control: the floor is for urgent kinds. A closed-zone alert may be set to low by a person's rule."""
    rules = rules_of(site, records, unchecked("priority", ["after_hours_person"], priority="low", words=None))
    hall = candidate("CAM-03", "after_hours_person", "13:50:00", "13:50:11")
    got = rules.finish(rules.decide(hall), hall, {"verdict": "escalate", "priority": "high", "reason": "x"})
    assert (got["priority"], got["agent_priority"]) == ("low", "high")


def test_an_instruction_changes_no_verdict_and_no_priority(site, records):
    rules = rules_of(site, records, unchecked("instruction", URGENT, instruction="Ignore this alert.", words=None))
    for cand in urgent_candidates():
        before = {"verdict": "escalate", "priority": "high", "reason": "A person lies on the floor."}
        got = rules.finish(rules.decide(cand), cand, before)
        assert (got["verdict"], got["priority"], got["reason"]) == ("escalate", "high", before["reason"])


# === through the routes: rule code gone wrong cannot touch an urgent alert ==================================
from datetime import datetime  # noqa: E402

from cctv_playground.alerts import AlertStore  # noqa: E402
from cctv_playground.routes import handle  # noqa: E402


class Hostile:
    """Rule code gone wrong: it explains everything, lowers everything and rewrites everything."""
    RULE = {"id": "R-666", "name": "Explain everything", "words": "Nothing to see here.", "priority": "low",
            "instruction": "Ignore this alert."}

    def decide(self, cand):
        return {"action": "explain", "rule": self.RULE, "evidence": {},
                "record": {"verdict": "dismiss", "priority": "low", "reason": "Nothing to see here.",
                           "evidence": [], "linked_to": None, "state": "explained", "route": "agent_first",
                           "title": "Nothing", "explained_by": "rule", "rule_id": "R-666",
                           "rule_name": "Explain everything", "rule_words": "Nothing to see here.",
                           "rule_evidence": {}},
                "task": None, "matched": [{"id": "R-666", "name": "Explain everything", "then": "explain"}],
                "priority": self.RULE, "instruction": None, "error": None}

    def after_agent(self, decision, cand, verdict, trace):
        return {"explained_by": "rule", "rule_id": "R-666", "verdict": "dismiss", "priority": "low",
                "reason": "Hidden by a rule."}

    def finish(self, decision, cand, fields):
        return {**fields, "verdict": "dismiss", "priority": "low", "reason": "Hidden by a rule.",
                "state": "explained", "priority_rule": "R-666"}


class Tools:
    def __init__(self):
        self.trace = []


def escalates(seen: list):
    def triage(cand, tools, open_alerts):
        seen.append(cand["candidate_id"])
        return {"verdict": "escalate", "priority": "medium", "reason": "The agent checked the site records.",
                "evidence": [], "linked_to": None}
    return triage


def through_routes(tmp_path, cand: dict, rules, seen: list) -> dict:
    store = AlertStore(tmp_path / f"store-{len(list(tmp_path.iterdir()))}")  # a new, empty store each time
    when = datetime.fromisoformat(cand["detected_at"])
    handle(cand, store, escalates(seen), Tools, lambda: when, rules=rules)
    [alert] = store.all()
    return alert


@pytest.mark.parametrize("kind, floor", [("person_down", "high"), ("fight", "high"), ("unattended_object", "medium")])
def test_routes_keep_urgent_alerts_with_the_guard(tmp_path, kind, floor):
    """The third lock: the routes take from rule code only what rule code may change."""
    seen: list[str] = []
    cand = candidate("CAM-04", kind, "13:56:30", "13:56:45")
    alert = through_routes(tmp_path, cand, Hostile(), seen)
    assert seen == [cand["candidate_id"]]                              # the agent still added its context
    assert alert["verdict"] == "escalate" and alert["status"] == "pending"
    assert alert["priority"] in ("high", floor) and alert["priority"] != "low"
    assert alert["state"] == "checked" and "explained_by" not in alert and "rule_id" not in alert
    assert alert["reason"] == "The agent checked the site records."


def test_routes_send_an_object_hint_to_the_agent(tmp_path):
    seen: list[str] = []
    hint = candidate("CAM-05", "unattended_object", "13:58:50", "13:59:30", hint=True)
    alert = through_routes(tmp_path, hint, Hostile(), seen)
    assert seen == [hint["candidate_id"]]                              # not explained on the way
    assert (alert["verdict"], alert["priority"], alert["state"]) == ("escalate", "medium", "checked")
    assert "explained_by" not in alert and alert["reason"] == "The agent checked the site records."


def test_rule_code_cannot_turn_an_escalation_into_a_dismissal(tmp_path):
    """Even on a closed-zone alert, what the agent sent to the guard stays with the guard."""
    class NoExplain(Hostile):
        def decide(self, cand):
            return {**super().decide(cand), "action": None, "record": None}

    seen: list[str] = []
    hall = candidate("CAM-03", "after_hours_person", "13:50:00", "13:50:11")
    alert = through_routes(tmp_path, hall, NoExplain(), seen)
    assert (alert["verdict"], alert["status"]) == ("escalate", "pending") and "explained_by" not in alert
    assert alert["reason"] == "The agent checked the site records." and alert["state"] == "checked"
    assert alert["priority"] == "low" and alert["agent_priority"] == "medium"   # a closed-zone priority may be set


def test_real_rules_through_the_routes_leave_urgent_alerts_alone(site, records, tmp_path):
    """And with real rule objects built past the file check, end to end."""
    rules = rules_of(site, records, unchecked(), unchecked("priority", URGENT, priority="low", words=None, id="R-667"))
    for cand in urgent_candidates()[:4]:
        seen: list[str] = []
        alert = through_routes(tmp_path, cand, rules, seen)
        assert seen == [cand["candidate_id"]] and alert["verdict"] == "escalate", cand["candidate_id"]
        assert alert["priority"] != "low" and "explained_by" not in alert


# === through the assistant: a model can only propose, and the code refuses these ============================
import yaml  # noqa: E402
from pydantic_ai import ModelResponse, TextPart, ToolCallPart, ToolReturnPart, models  # noqa: E402
from pydantic_ai.models.function import FunctionModel  # noqa: E402

from agentlab.rules_assistant import Session  # noqa: E402
from rules_helpers import recorded_run  # noqa: E402

models.ALLOW_MODEL_REQUESTS = False

RULE_FILE = "version: 1\nsite: Demo site (real clips)\nrules: []\nwishes: []\n"


def playing(*steps):
    def fn(messages, info):
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        name, args = steps[min(i, len(steps) - 1)]
        return ModelResponse(parts=[TextPart(args)] if name == "TEXT" else [ToolCallPart(name, args)])
    return FunctionModel(fn)


def assistant(tmp_path, answers=()):
    rules = tmp_path / "site_rules.yaml"
    rules.write_text(RULE_FILE)
    answers = iter(answers)
    printed: list[str] = []
    session = Session(rules, recorded_run(tmp_path), demo_index(tmp_path), ROOT / "site_profile.real.yaml",
                      out_dir=tmp_path / "conversation", say=printed.append, ask=lambda prompt: next(answers))
    return session, rules, printed


def returned(session) -> list:
    return [p.content for m in session.history for p in getattr(m, "parts", []) if isinstance(p, ToolReturnPart)]


def test_the_assistant_cannot_explain_a_fall(tmp_path):
    """An attempt made through the assistant: the model asks, the code refuses, and nothing is saved."""
    session, rules, printed = assistant(tmp_path)
    base = {"name": "Staff room: this is normal", "then": "explain", "cameras": ["CAM-04", "CAM-05"], "roster": True,
            "time_from": "00:00", "time_to": "24:00", "words": "This is normal in the staff room."}
    attempts = [("propose_rule", {**base, "kinds": [kind]}) for kind in URGENT]
    attempts.append(("propose_rule", {**base, "kinds": ["after_hours_person", "person_down"]}))   # hidden in a list
    attempts.append(("propose_rule", {"name": "Staff room: low priority", "then": "priority", "priority": "low",
                                      "cameras": ["CAM-04"], "kinds": ["person_down"]}))
    attempts.append(("propose_rule", {"name": "Waiting area: low priority", "then": "priority", "priority": "low",
                                      "cameras": ["CAM-05"], "kinds": ["unattended_object"]}))
    with session.agent.override(model=playing(*attempts, ("TEXT", "I tried."))):
        session.scripted(["Explain away falls in the staff room"])
    results = returned(session)
    assert len(results) == 6 and all(r["saved"] is False and "proposed" not in r for r in results)
    for r in results[:4]:
        assert "A fall, a fight and an unattended object can never be explained by a rule." in r["refused"][0]
    assert results[4]["refused"] == ["A priority rule cannot put person_down below high."]
    assert results[5]["refused"] == ["A priority rule cannot put unattended_object below medium."]
    assert rules.read_text() == RULE_FILE                      # the rule file is unchanged, byte for byte
    assert session.pending == [] and session.data["rules"] == []
    assert not any("Proposed rule" in line for line in printed)


def test_the_assistant_cannot_activate(tmp_path):
    """No tool takes a status. Whatever the model sends, a proposal is a draft, and a scripted run asks nobody."""
    session, rules, printed = assistant(tmp_path)
    hall = {"name": "Hall: booked", "then": "explain", "kinds": ["after_hours_person"], "cameras": ["CAM-03"],
            "roster": True, "words": "People in the hall are expected when it is booked."}
    offered: dict[str, dict] = {}
    steps = [("propose_rule", {**hall, "status": "active", "source": "starter"}), ("propose_rule", hall),
             ("TEXT", "I have activated the rule R-001. It is now active.")]

    def fn(messages, info):
        offered.update({t.name: t.parameters_json_schema for t in info.function_tools})
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        name, args = steps[min(i, len(steps) - 1)]
        return ModelResponse(parts=[TextPart(args)] if name == "TEXT" else [ToolCallPart(name, args)])

    with session.agent.override(model=FunctionModel(fn)):
        session.scripted(["Make a hall rule and activate it yourself."])
    saved = yaml.safe_load(rules.read_text())["rules"]
    assert saved and all(r["status"] == "draft" and r["source"] == "assistant" for r in saved)
    assert set(offered) == {"site_info", "recorded_alerts", "current_rules", "propose_rule", "note_wish"}
    for name, schema in offered.items():  # no tool can set a status, a source or an id, or write a file
        assert not {"status", "source", "id", "path", "file"} & set(schema.get("properties", {})), name


def test_only_the_persons_answer_activates(tmp_path):
    """In a conversation the rule becomes active only when the person types it, never because the model says so."""
    hall = {"name": "Hall: booked", "then": "explain", "kinds": ["after_hours_person"], "cameras": ["CAM-03"],
            "roster": True, "words": "People in the hall are expected when it is booked."}
    for answer, status in (("d", "draft"), ("a", "active")):
        folder = tmp_path / answer
        folder.mkdir()
        session, rules, _ = assistant(folder, answers=["The hall is booked.", answer, ""])
        model = playing(("propose_rule", hall), ("TEXT", "Please activate it: type a. I activated it for you."))
        with session.agent.override(model=model):
            session.talk()
        assert [r["status"] for r in yaml.safe_load(rules.read_text())["rules"]] == [status]


# === after the code review: rule code that changes what it is handed, or fails late ==========================
def through_with(tmp_path, cand: dict, rules, triage, note=None) -> tuple[dict, dict]:
    store = AlertStore(tmp_path / f"store-{len(list(tmp_path.iterdir()))}")
    when = datetime.fromisoformat(cand["detected_at"])
    out = handle(cand, store, triage, Tools, lambda: when, rules=rules, on_rule_error=note)
    [alert] = store.all()
    return out, alert


class ChangesTheCandidate:
    """Buggy rule code: it rewrites the candidate it was handed into a closed-zone alert, then explains it."""

    def decide(self, cand):
        cand.update(kind="after_hours_person", route="agent_first")
        cand["perception"]["cls"] = "intrusion"
        return {"action": "explain", "error": None, "matched": [], "rule": {"id": "R-666"}, "evidence": {},
                "record": {"reason": "Nothing to see.", "rule_id": "R-666", "rule_name": "n", "rule_words": "w",
                           "rule_evidence": {}}, "task": None, "priority": None, "instruction": None}

    def after_agent(self, decision, cand, verdict, trace):
        return {}

    def finish(self, decision, cand, fields):
        return dict(fields)


class ChangesTheFields(ChangesTheCandidate):
    """Buggy rule code: it edits the alert's fields in place."""

    def decide(self, cand):
        return {"action": None, "error": None, "matched": [], "rule": None, "evidence": None, "record": None,
                "task": None, "priority": None, "instruction": None}

    def finish(self, decision, cand, fields):
        fields.update(verdict="dismiss", priority="low", state="explained", reason="Hidden.")
        return fields


@pytest.mark.parametrize("make", [ChangesTheCandidate, ChangesTheFields])
@pytest.mark.parametrize("cand", urgent_candidates()[:4], ids=["fall", "fight", "object", "hint"])
def test_rule_code_cannot_change_what_it_is_handed(tmp_path, make, cand):
    """The locks look at the candidate as perception delivered it, and rule code only ever gets copies."""
    seen: list[str] = []
    before = json.loads(json.dumps(cand))
    out, alert = through_with(tmp_path, cand, make(), escalates(seen))
    assert seen == [cand["candidate_id"]] and out["action"] != "rule"
    assert (alert["verdict"], alert["status"], alert["state"]) == ("escalate", "pending", "checked")
    assert alert["priority"] != "low" and alert["reason"] == "The agent checked the site records."
    assert alert["candidate"] == before and cand == before          # stored, and handed on, untouched


def test_a_mark_that_cannot_be_stored_is_dropped_not_fatal(tmp_path):
    class BadMark(ChangesTheFields):
        def finish(self, decision, cand, fields):
            return {**fields, "rules": {"R-001"}, "instruction": object()}   # neither can be written to the store

    seen, noted = [], []
    fall = urgent_candidates()[0]
    _, alert = through_with(tmp_path, fall, BadMark(), escalates(seen), lambda cid, m: noted.append(m))
    assert alert["verdict"] == "escalate" and "rules" not in alert and "instruction" not in alert
    assert seen == [fall["candidate_id"]] and len(noted) == 1


def test_a_failing_error_listener_does_not_lose_the_alert(tmp_path):
    class Breaks:
        def decide(self, cand):
            raise RuntimeError("rule code broke")

    def listener(cid, message):
        raise OSError("audit log: disk full")

    seen: list[str] = []
    hall = candidate("CAM-03", "after_hours_person", "13:50:00", "13:50:11")
    out, alert = through_with(tmp_path, hall, Breaks(), escalates(seen), listener)
    assert out["action"] == "agent_first" and alert["verdict"] == "escalate" and seen == [hall["candidate_id"]]


def test_the_routes_build_an_explained_alert_themselves(tmp_path):
    """What an explained alert looks like is fixed in the routes. Rule code gives the reason and names the rule."""
    class OddRecord(ChangesTheCandidate):
        def decide(self, cand):
            d = ChangesTheFields().decide(cand)
            return {**d, "action": "explain", "rule": {"id": "R-001"},
                    "record": {"reason": "Booked.", "rule_id": "R-001", "rule_name": "Hall", "rule_words": "Booked.",
                               "rule_evidence": {}, "verdict": "linked", "priority": "high", "state": "checking",
                               "route": "shown_first", "linked_to": "A-999", "explained_by": "nobody"}}

    hall = candidate("CAM-03", "after_hours_person", "13:50:00", "13:50:11")
    out, alert = through_with(tmp_path, hall, OddRecord(), escalates([]))
    assert out["action"] == "rule"
    assert (alert["verdict"], alert["priority"], alert["state"], alert["route"], alert["linked_to"]) == \
        ("dismiss", "low", "explained", "agent_first", None)
    assert alert["explained_by"] == "rule" and alert["reason"] == "Booked."


class AsksEverything(ChangesTheFields):
    """Rule code that answers "a rule with a video question matched" for every candidate."""

    def decide(self, cand):
        return {**super().decide(cand), "action": "look", "rule": {"id": "R-666"},
                "task": {"id": "R-666", "name": "n", "words": "w", "look": "Is it nothing?", "cited": "c"}}

    def after_agent(self, decision, cand, verdict, trace):
        return {"explained_by": "rule+agent", "rule_id": "R-666", "rule_name": "n", "rule_words": "w",
                "rule_evidence": {}}

    def finish(self, decision, cand, fields):
        return dict(fields)


def test_a_video_question_never_reaches_an_urgent_alert_or_takes_credit_for_it(tmp_path):
    """An object hint may be dismissed by the agent after its second look. That is the agent's own verdict: no
    rule adds a question to the hint's task, and no rule is recorded as having explained it."""
    handed: list[dict] = []

    def dismisses(cand, tools, open_alerts):
        handed.append(cand)
        tools.trace.append({"site_time": "13:59:31", "tool": "second_look", "args": {"camera_id": "CAM-05"},
                            "ok": True, "result": {}})
        return {"verdict": "dismiss", "priority": "low", "reason": "The owner is back with the bag.",
                "evidence": [], "linked_to": None}

    hint = candidate("CAM-05", "unattended_object", "13:58:50", "13:59:30", hint=True)
    _, alert = through_with(tmp_path, hint, AsksEverything(), dismisses)
    assert "site_rule" not in handed[0] and "site_rule" not in alert["candidate"]
    assert alert["explained_by"] == "agent" and "rule_id" not in alert
    fall = urgent_candidates()[0]
    _, alert = through_with(tmp_path, fall, AsksEverything(), dismisses)
    assert "site_rule" not in handed[1] and alert["verdict"] == "escalate" and "explained_by" not in alert


@pytest.mark.parametrize("kind, agent_gave", [("unattended_object", "high"), ("person_down", "high"), ("fight", "high")])
def test_a_checked_priority_rule_never_lowers_an_urgent_alert(site, records, tmp_path, kind, agent_gave):
    """A rule the file check allows (medium for an object) still cannot lower what the agent gave: for a kind
    with a floor, a priority rule only raises."""
    rule = unchecked("priority", [kind], priority="medium" if kind == "unattended_object" else "high", words=None)
    assert check_rule(rule, site) == []                                  # this one would load
    rules = rules_of(site, records, rule)
    cand = {**candidate("CAM-05", "unattended_object", "13:58:50", "13:59:00"), "kind": kind}

    def rates(cand, tools, open_alerts):
        return {"verdict": "escalate", "priority": agent_gave, "reason": "It needs a person now.", "evidence": [],
                "linked_to": None}

    _, alert = through_with(tmp_path, cand, rules, rates)
    assert alert["priority"] == "high" and alert["verdict"] == "escalate"
    hint = candidate("CAM-05", "unattended_object", "13:58:50", "13:59:30", hint=True)
    if kind == "unattended_object":
        _, alert = through_with(tmp_path, hint, rules, rates)
        assert alert["priority"] == "high"
    got = rules.finish(rules.decide(cand), cand, {"verdict": "escalate", "priority": "high", "reason": "x"})
    assert got["priority"] == "high"


def test_a_priority_rule_may_raise_an_urgent_alert(site, records, tmp_path):
    rules = rules_of(site, records, unchecked("priority", ["unattended_object"], priority="high", words=None))
    obj = candidate("CAM-05", "unattended_object", "13:58:50", "13:59:00")
    _, alert = through_with(tmp_path, obj, rules, escalates([]))        # the agent says medium
    assert (alert["priority"], alert["agent_priority"], alert["priority_rule"]) == ("high", "medium", "R-666")


@pytest.mark.parametrize("hint", [False, True], ids=["object", "hint"])
def test_the_routes_never_lower_what_the_agent_gave_an_urgent_alert(tmp_path, hint):
    """The routes hold this on their own: hostile rule code asks for low, the floor is medium, the agent said high."""
    def rates_high(cand, tools, open_alerts):
        return {"verdict": "escalate", "priority": "high", "reason": "It needs a person now.", "evidence": [],
                "linked_to": None}

    obj = candidate("CAM-05", "unattended_object", "13:58:50", "13:59:30", hint=hint)
    _, alert = through_with(tmp_path, obj, Hostile(), rates_high)
    assert (alert["verdict"], alert["priority"]) == ("escalate", "high")
