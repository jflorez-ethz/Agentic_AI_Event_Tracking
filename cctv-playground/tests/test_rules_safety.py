"""No rule and no model can explain, hide or lower a fall, a fight or an unattended object.

These tests go past the file check on purpose: the rule objects are built in code, as a bug or a hand-edited
store could build them. The locks must hold where the rule is applied, not only where it is loaded.
No model call, no video.
"""
from __future__ import annotations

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
