"""Site rules: the rule file and its checks, matching, and the decision for one candidate
(design 2026-12-04-site-rules, sections 1 to 4). Plain code: no model call, no video.
"""
from __future__ import annotations

import json
import sys
import textwrap
from datetime import datetime
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground import site_rules  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.site_rules import (  # noqa: E402
    check_rule, describe, load_rules, next_id, normalise, save_rules, trait_words,
)
from rules_helpers import demo_index  # noqa: E402

DESIGN_EXAMPLE = textwrap.dedent("""
    version: 1
    site: Demo site (real clips)
    rules:
      - id: R-001
        name: "Hall: people during a booked event"
        status: active              # draft, active or off
        then: explain               # explain, always_alert, priority or instruction
        cameras: [CAM-03]           # cameras, areas, or both; a rule applies when either matches
        areas: []                   # a camera's area name, as in the site index ("Hall")
        kinds: [after_hours_person, after_hours_activity]
        when: {days: [sun], from: "13:00", to: "15:00"}     # optional; days are optional
        evidence:
          roster: true                                      # a roster row covers the camera's area at first seen
          badge: {doors: [Hall door], within_min: 10}       # a granted badge at one of these doors, in the N minutes before first seen
          person_check: confirmed                           # perception's label on the alert
        look: null                  # an optional yes/no question for the video
        priority: null              # for then: priority
        instruction: null           # for then: instruction; words shown to the guard
        words: "People in the Hall during a booked event are expected."
        source: starter             # starter, user or assistant
    wishes:
      - {text: "Detect smoke in the hall", needs: perception}   # perception or zones
""")
ALL_KEYS = {"id", "name", "status", "then", "cameras", "areas", "kinds", "when", "evidence", "look", "priority",
            "instruction", "words", "source"}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return load_site(demo_index(tmp_path_factory.mktemp("demo")))


def rule(**changes) -> dict:
    """A rule the checks allow: explain people in the hall when the roster covers it. Pass None to drop a key."""
    r = {"id": "R-001", "name": "Hall: people during a booked event", "status": "active", "then": "explain",
         "cameras": ["CAM-03"], "kinds": ["after_hours_person"], "evidence": {"roster": True},
         "words": "People in the Hall during a booked event are expected.", "source": "user"}
    r.update(changes)
    return {k: v for k, v in r.items() if v is not None}


def reasons(site, **changes) -> str:
    return " | ".join(check_rule(rule(**changes), site))


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "site_rules.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def refused(path: Path, site) -> str:
    with pytest.raises(SystemExit) as err:
        load_rules(path, site)
    return str(err.value)


# --- the file ------------------------------------------------------------------------------------------
def test_design_example_loads(site, tmp_path):
    data = load_rules(write(tmp_path, DESIGN_EXAMPLE), site)
    assert (data["version"], data["site"]) == (1, "Demo site (real clips)")
    [r] = data["rules"]
    assert set(r) == ALL_KEYS
    assert (r["id"], r["status"], r["then"], r["source"]) == ("R-001", "active", "explain", "starter")
    assert r["when"] == {"days": ["sun"], "from": "13:00", "to": "15:00"}
    assert r["evidence"] == {"roster": True, "badge": {"doors": ["Hall door"], "within_min": 10},
                             "person_check": "confirmed"}
    assert (r["look"], r["priority"], r["instruction"], r["areas"]) == (None, None, None, [])
    assert data["wishes"] == [{"text": "Detect smoke in the hall", "needs": "perception"}]


def test_the_allowed_rule_is_allowed(site):
    assert check_rule(rule(), site) == []
    n = normalise(rule(), site)
    assert set(n) == ALL_KEYS and n["evidence"] == {"roster": True, "badge": None, "person_check": None}
    assert n["when"] is None and n["areas"] == []


def test_file_form(site, tmp_path):
    assert "version must be 1" in refused(write(tmp_path, "site: Demo site (real clips)\nrules: []\n"), site)
    assert "rules must be a list" in refused(write(tmp_path, "version: 1\nrules: {id: R-001}\n"), site)
    assert "not a rule file" in refused(write(tmp_path, "- just\n- a list\n"), site)
    assert "Unknown field 'rule'" in refused(write(tmp_path, "version: 1\nrule: []\n"), site)
    assert "not found" in refused(tmp_path / "missing.yaml", site)
    assert "needs must be perception or zones" in refused(
        write(tmp_path, "version: 1\nrules: []\nwishes: [{text: Read number plates, needs: magic}]\n"), site)
    empty = load_rules(write(tmp_path, "version: 1\nrules: []\n"), site)
    assert empty == {"version": 1, "site": "Demo site (real clips)", "rules": [], "wishes": []}


def test_file_for_another_site(site, tmp_path):
    message = refused(write(tmp_path, "version: 1\nsite: Another site\nrules: []\n"), site)
    assert "is for the site 'Another site', not 'Demo site (real clips)'" in message


def test_every_refused_rule_is_named(site, tmp_path):
    text = yaml.safe_dump({"version": 1, "rules": [rule(), rule(id="R-002", kinds=["person_down"]),
                                                    rule(id="R-003", cameras=["CAM-99"]), rule(id="R-002")]})
    message = refused(write(tmp_path, text), site)
    assert "R-002: A fall, a fight and an unattended object can never be explained by a rule" in message
    assert "R-003: Unknown camera 'CAM-99'" in message
    assert "R-002: This id is used twice" in message
    assert "R-001:" not in message


# --- 1. locked kinds -------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["person_down", "fight", "unattended_object"])
def test_locked_kinds(site, kind):
    text = reasons(site, kinds=["after_hours_person", kind])
    assert "A fall, a fight and an unattended object can never be explained by a rule." in text
    assert kind in text
    assert check_rule(rule(then="always_alert", kinds=[kind], evidence=None, words=None), site) == []


# --- 2. anchor -------------------------------------------------------------------------------------------
def test_anchor(site):
    message = "An explain rule needs a time window, a roster entry or a badge."
    assert message in reasons(site, evidence=None)
    assert message in reasons(site, evidence={"person_check": "confirmed"})
    assert message in reasons(site, evidence=None, look="Is the moving object a vehicle?")
    assert message in reasons(site, evidence={"roster": False})
    assert check_rule(rule(evidence=None, when={"from": "13:00", "to": "15:00"}), site) == []
    assert check_rule(rule(evidence={"badge": {"doors": ["Hall door"], "within_min": 10}}), site) == []
    assert check_rule(rule(evidence={"roster": True}), site) == []
    assert message not in reasons(site, then="always_alert", evidence=None)  # only explain needs an anchor


# --- 3. floors -------------------------------------------------------------------------------------------
def priority_rule(kind: str, priority) -> dict:
    return rule(then="priority", kinds=[kind], priority=priority, evidence=None, words=None)


@pytest.mark.parametrize("kind, priority, allowed", [
    ("person_down", "low", False), ("person_down", "medium", False), ("person_down", "high", True),
    ("fight", "low", False), ("fight", "medium", False), ("fight", "high", True),
    ("unattended_object", "low", False), ("unattended_object", "medium", True), ("unattended_object", "high", True),
    ("after_hours_person", "low", True), ("after_hours_activity", "low", True),
])
def test_floors(site, kind, priority, allowed):
    found = check_rule(priority_rule(kind, priority), site)
    if allowed:
        assert found == []
    else:
        floor = "medium" if kind == "unattended_object" else "high"
        assert found == [f"A priority rule cannot put {kind} below {floor}."]


def test_priority_rule_needs_a_priority(site):
    assert "A priority rule needs priority: low, medium or high." in " ".join(
        check_rule(priority_rule("after_hours_person", None), site))
    assert "priority must be low, medium or high" in " ".join(
        check_rule(priority_rule("after_hours_person", "urgent"), site))


# --- 4. known names ----------------------------------------------------------------------------------------
def test_known_names(site):
    assert "Unknown camera 'CAM-99'. Cameras on this site: CAM-01, " in reasons(site, cameras=["CAM-99"])
    assert "Unknown area 'Roof'. Areas on this site: " in reasons(site, areas=["Roof"])
    assert "Unknown door 'Back door'. Doors on this site: Main gate, Hall door, Stairwell door." in reasons(
        site, evidence={"badge": {"doors": ["Back door"], "within_min": 5}})
    assert "Unknown kind 'loitering'. Known kinds: " in reasons(site, kinds=["loitering"])
    assert "The rule needs at least one camera or area." in reasons(site, cameras=[])
    assert "The rule needs at least one kind." in reasons(site, kinds=[])


def test_names_are_stored_in_the_sites_spelling(site):
    raw = rule(cameras=["cam-03"], areas=["hall", " LOBBY "],
               evidence={"badge": {"doors": ["hall DOOR"], "within_min": 10}})
    assert check_rule(raw, site) == []
    n = normalise(raw, site)
    assert (n["cameras"], n["areas"]) == (["CAM-03"], ["Hall", "Lobby"])
    assert n["evidence"]["badge"]["doors"] == ["Hall door"]


# --- 5. no personal traits -----------------------------------------------------------------------------------
@pytest.mark.parametrize("field", ["name", "words", "look", "instruction"])
def test_traits_are_screened_in_every_text(site, field):
    base = rule(then="instruction", instruction="Call the supervisor.", evidence=None) if field == "instruction" \
        else rule()
    found = " ".join(check_rule({**base, field: "Stop any young woman at the door."}, site))
    assert f'{field} mentions a personal trait ("young": age; "woman": gender)' in found
    assert "A rule is about a place, a time and records, never about who a person is." in found


@pytest.mark.parametrize("text, group", [
    ("Only men work here", "gender"), ("An elderly visitor", "age"), ("a dark-skinned person", "skin colour"),
    ("Watch for a white person near the gate", "skin colour"), ("foreign workers", "origin"),
    ("people in a hijab", "religion"), ("a person in a wheelchair", "disability"),
])
def test_one_word_per_group_is_refused(text, group):
    assert group in {g for _, g in trait_words(text)}


@pytest.mark.parametrize("text", [
    "Is the moving object a white van?", "A black car parked by the brown door.",
    "People in the Hall during a booked event are expected.", "The camera has a blind spot by the stairs.",
    "The guard arrives by car at the start of the shift.", "Staff may be in the staff room.",
])
def test_plain_site_words_pass(text):
    assert trait_words(text) == []


# --- 6. form -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("changes, expected", [
    ({"id": "R1"}, "The id 'R1' is not of the form R-001."),
    ({"id": None}, "The rule needs an id, such as R-001."),
    ({"name": None}, "The rule needs a name."),
    ({"name": "  "}, "The rule needs a name."),
    ({"words": None}, "An explain rule needs words: the sentence shown on the card."),
    ({"then": "hide"}, "then must be explain, always_alert, priority or instruction, not 'hide'."),
    ({"then": None}, "then must be explain, always_alert, priority or instruction"),
    ({"status": "live"}, "status must be draft, active or off, not 'live'."),
    ({"status": True}, "status must be draft, active or off"),
    ({"source": "internet"}, "source must be starter, user or assistant, not 'internet'."),
    ({"when": {"from": "25:00", "to": "15:00"}}, "'25:00' is not a time (HH:MM)."),
    ({"when": {"from": "9am", "to": "15:00"}}, "'9am' is not a time (HH:MM)."),
    ({"when": {"from": "24:00", "to": "15:00"}}, "'24:00' is not a time (HH:MM)."),
    ({"when": {"from": "13:00"}}, "when needs both from and to, as HH:MM."),
    ({"when": {"days": ["sun"]}}, "when needs both from and to, as HH:MM."),
    ({"when": {"from": "13:00", "to": "13:00"}}, "from and to are the same time. Use 00:00 to 24:00 for the whole day."),
    ({"when": {"days": ["sunday"], "from": "13:00", "to": "15:00"}}, "Unknown day 'sunday'. Days: mon, tue, wed, thu, fri, sat, sun."),
    ({"evidence": {"person_check": "maybe"}}, "person_check must be confirmed, not_confirmed or unverified, not 'maybe'."),
    ({"evidence": {"roster": "yes"}}, "roster must be true or false."),
    ({"evidence": {"badge": {"doors": ["Hall door"], "within_min": 0}}}, "within_min must be a number from 1 to 240."),
    ({"evidence": {"badge": {"doors": ["Hall door"], "within_min": 241}}}, "within_min must be a number from 1 to 240."),
    ({"evidence": {"badge": {"doors": [], "within_min": 5}}}, "badge needs at least one door."),
    ({"evidence": {"badge": {"within_min": 5}}}, "badge needs at least one door."),
    ({"then": "always_alert", "look": "Is it a van?"}, "look is only used by an explain rule."),
    ({"priority": "high"}, "priority is only used by a priority rule."),
    ({"instruction": "Call the supervisor."}, "instruction is only used by an instruction rule."),
    ({"then": "instruction", "evidence": None}, "An instruction rule needs instruction: the words for the guard."),
    ({"kinds": "after_hours_person"}, "kinds must be a list."),
    ({"cameras": "CAM-03"}, "cameras must be a list."),
])
def test_form(site, changes, expected):
    assert expected in reasons(site, **changes)


def test_a_window_may_cross_midnight_and_end_at_2400(site):
    assert check_rule(rule(when={"from": "22:00", "to": "06:00"}), site) == []
    assert check_rule(rule(when={"from": "00:00", "to": "24:00"}), site) == []


def test_a_rule_that_is_not_a_set_of_fields(site):
    assert check_rule("explain everything", site) == ["A rule must be a set of fields."]


def test_unknown_key_is_refused(site):
    """Review focus 1: a typing mistake in a condition must never load as a broader rule."""
    assert "Unknown field 'rooster' in evidence. Known fields: roster, badge, person_check." in reasons(
        site, evidence={"rooster": True, "roster": True})
    assert "Unknown field 'camera'. Known fields: " in " ".join(check_rule({**rule(), "camera": "CAM-03"}, site))
    assert "Unknown field 'day' in when. Known fields: days, from, to." in reasons(
        site, when={"day": ["sun"], "from": "13:00", "to": "15:00"})
    assert "Unknown field 'door' in badge. Known fields: doors, within_min." in reasons(
        site, evidence={"badge": {"door": "Hall door", "doors": ["Hall door"], "within_min": 5}})


def test_yaml_surprises_are_read_as_meant(site, tmp_path):
    """Unquoted, YAML reads `off` as false and `13:00` as the number 780. Both are read as the person meant."""
    text = textwrap.dedent("""
        version: 1
        rules:
          - id: R-001
            name: Hall booking
            status: off
            then: explain
            cameras: [CAM-03]
            kinds: [after_hours_person]
            when: {from: 13:00, to: 15:30}
            words: People are expected in the hall.
    """)
    [r] = load_rules(write(tmp_path, text), site)["rules"]
    assert r["status"] == "off" and r["when"] == {"days": [], "from": "13:00", "to": "15:30"}


# --- saving, ids, plain words ----------------------------------------------------------------------------------
def test_save_round_trip_keeps_the_top_comments(site, tmp_path):
    path = write(tmp_path, "# Rules of the demo site.\n# Edited by the site manager.\n" + DESIGN_EXAMPLE)
    data = load_rules(path, site)
    data["rules"].append(normalise(rule(id=next_id(data), status="off"), site))
    save_rules(path, data)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Rules of the demo site.\n# Edited by the site manager.\n")
    again = load_rules(path, site)
    assert again == data and [r["id"] for r in again["rules"]] == ["R-001", "R-002"]
    assert again["rules"][1]["status"] == "off"
    save_rules(path, again)
    assert path.read_text(encoding="utf-8") == text  # saving twice changes nothing


def test_next_id():
    assert next_id({"rules": []}) == "R-001"
    assert next_id({"rules": [{"id": "R-001"}, {"id": "R-007"}, {"id": "R-003"}]}) == "R-008"


def test_describe_is_plain(site):
    r = normalise(rule(when={"days": ["sun"], "from": "13:00", "to": "15:00"},
                       evidence={"roster": True, "badge": {"doors": ["Hall door"], "within_min": 10},
                                 "person_check": "confirmed"}, look="Are the people sitting in the stands?"), site)
    text = describe(r)
    for part in ("R-001", "active", "Hall: people during a booked event", "CAM-03", "person in a closed zone", "Sunday",
                 "13:00", "15:00", "roster", "Hall door", "10 minutes", "confirmed",
                 "Are the people sitting in the stands?", "People in the Hall during a booked event are expected."):
        assert part in text, part
    for not_plain in ("{", "}", "None", "after_hours", "[", "explained_by"):
        assert not_plain not in text, not_plain
    always = describe(normalise(rule(then="always_alert", kinds=["after_hours_person", "fight"], evidence=None,
                                     words=None, status="draft"), site))
    assert "Always sends the alert to the guard" in always and "(draft)" in always and "fight" in always
