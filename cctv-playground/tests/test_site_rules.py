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


# === rules task 2: when a rule matches an alert (design section 3) ==========================================
from datetime import timedelta  # noqa: E402

from cctv_playground.clock import ReplayClock  # noqa: E402
from cctv_playground.context import SiteContext  # noqa: E402
from cctv_playground.site_rules import cite, in_window, match  # noqa: E402
from rules_helpers import candidate  # noqa: E402


@pytest.fixture(scope="module")
def records(site):
    """The demo site's roster and badge log, readable up to the site end (as a tester reads them)."""
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.end)
    return SiteContext(site, clock)


class Records:
    """Records given by the test. Rows are handed out as the site context hands them out."""

    def __init__(self, site, roster=(), badges=()):
        self.site, self._roster, self._badges = site, list(roster), list(badges)

    def roster(self, at):
        return [dict(r) for r in self._roster
                if self.site.parse_time(r["start"]) <= at <= self.site.parse_time(r["end"])]

    def access_log(self, start, end, door=None):
        rows = [dict(b) for b in self._badges if start <= self.site.parse_time(b["time"]) <= end]
        return [b for b in rows if door is None or b["door"].lower() == door.lower()]


def full(site, **changes) -> dict:
    """A normalised rule (every key present), as load_rules gives it."""
    assert check_rule(rule(**changes), site) == [], check_rule(rule(**changes), site)
    return normalise(rule(**changes), site)


def hall(first_seen: str = "13:50:00", detected_at: str = "13:50:11", **extra) -> dict:
    return candidate("CAM-03", "after_hours_person", first_seen, detected_at, verification="confirmed", **extra)


def at_time(text: str) -> datetime:
    return datetime.fromisoformat(text)


def test_kind_and_place(site, records):
    assert match(full(site), hall(), site, records) is not None
    assert match(full(site, kinds=["after_hours_activity"]), hall(), site, records) is None        # another kind
    assert match(full(site, cameras=["CAM-07"]), hall(), site, records) is None                    # another camera
    assert match(full(site, cameras=[], areas=["Hall"]), hall(), site, records) is not None       # by its area
    assert match(full(site, cameras=["CAM-07"], areas=["Hall"]), hall(), site, records) is not None  # either one
    assert match(full(site, cameras=[], areas=["Lobby"]), hall(), site, records) is None


def test_window():
    sunday = {"days": ["sun"], "from": "13:00", "to": "15:00"}
    assert in_window(sunday, at_time("2018-03-11T13:00:00"))       # from is inside
    assert in_window(sunday, at_time("2018-03-11T14:59:59"))
    assert not in_window(sunday, at_time("2018-03-11T15:00:00"))   # to is outside
    assert not in_window(sunday, at_time("2018-03-11T12:59:59"))
    assert not in_window(sunday, at_time("2018-03-12T13:30:00"))   # a Monday
    assert in_window({"days": [], "from": "13:00", "to": "15:00"}, at_time("2018-03-12T13:30:00"))  # any day
    whole_day = {"days": ["sun"], "from": "00:00", "to": "24:00"}
    assert in_window(whole_day, at_time("2018-03-11T23:59:59")) and in_window(whole_day, at_time("2018-03-11T00:00:00"))
    assert not in_window(whole_day, at_time("2018-03-12T00:00:00"))


def test_window_across_midnight_belongs_to_the_day_it_starts():
    night = {"days": ["sat"], "from": "22:00", "to": "06:00"}
    assert in_window(night, at_time("2018-03-10T22:00:00"))        # Saturday evening
    assert in_window(night, at_time("2018-03-11T02:00:00"))        # Sunday 02:00: Saturday's night
    assert not in_window(night, at_time("2018-03-10T02:00:00"))    # Saturday 02:00: Friday's night
    assert not in_window(night, at_time("2018-03-11T06:00:00"))    # to is outside
    assert not in_window(night, at_time("2018-03-11T12:00:00"))
    assert not in_window(night, at_time("2018-03-11T23:00:00"))    # Sunday evening


def test_window_as_a_condition(site, records):
    sunday = full(site, evidence=None, when={"days": ["sun"], "from": "13:00", "to": "15:00"})
    found = match(sunday, hall(), site, records)
    assert found is not None and "Sunday" in found["when"] and "13:50" in found["when"]
    assert match(full(site, evidence=None, when={"from": "14:00", "to": "15:00"}), hall(), site, records) is None
    assert match(full(site, evidence=None, when={"days": ["mon"], "from": "13:00", "to": "15:00"}),
                 hall(), site, records) is None


def test_roster(site, records):
    found = match(full(site), hall(), site, records)
    assert found["roster"]["who"] == "Hall booking (event of about 20 people)" and found["roster"]["zones"] == "Hall"
    # the same rule on the stairwell door: the roster has no row for that area
    stairs = candidate("CAM-07", "after_hours_person", "14:02:20", "14:02:33", verification="confirmed")
    assert match(full(site, cameras=["CAM-07"]), stairs, site, records) is None
    # a row that lists several areas covers each of them
    loop = candidate("CAM-01", "after_hours_person", "13:55:00", "13:55:10")
    assert match(full(site, cameras=["CAM-01"]), loop, site, records)["roster"]["who"] == "Weekend guard"
    early = candidate("CAM-01", "after_hours_person", "13:51:10", "13:51:23")
    assert match(full(site, cameras=["CAM-01"]), early, site, records) is None  # the guard's shift starts at 13:54


def test_roster_spelt_another_way_matches_nothing(site):
    """Review focus 3: roster areas are free text. Another spelling fails silently; the tester warns."""
    row = {"start": "13:00", "end": "15:00", "who": "Hall booking", "role": "Event booking", "note": ""}
    for zones, covered in (("Hall", True), (" hall ;Lobby", True), ("Main Hall", False), ("Hallway", False),
                           ("Halls", False), ("", False)):
        found = match(full(site), hall(), site, Records(site, roster=[{**row, "zones": zones}]))
        assert (found is not None) == covered, zones


def badge_rule(site, doors=("Hall door",), within_min=10, **changes) -> dict:
    return full(site, evidence={"badge": {"doors": list(doors), "within_min": within_min}}, **changes)


def test_badge(site, records):
    found = match(badge_rule(site), hall(), site, records)       # badge 13:41:05, first seen 13:50:00
    assert found["badge"] == {"time": "13:41:05", "door": "Hall door", "badge": "B-1107",
                              "holder": "Event organiser", "result": "granted"}
    assert match(badge_rule(site, within_min=5), hall(), site, records) is None
    assert match(badge_rule(site, within_min=9), hall("13:50:05"), site, records) is not None  # 9 min exactly
    assert match(badge_rule(site, doors=["Main gate"]), hall(), site, records) is None        # another door


def test_badge_must_be_granted_and_the_latest_is_kept(site):
    def swipe(time: str, result: str = "granted", door: str = "Hall door") -> dict:
        return {"time": time, "door": door, "badge": f"B-{time[-2:]}", "holder": "Organiser", "result": result}

    denied = Records(site, badges=[swipe("13:45:00", "denied")])
    assert match(badge_rule(site), hall(), site, denied) is None
    several = Records(site, badges=[swipe("13:44:01"), swipe("13:48:02"), swipe("13:46:03"),
                                    swipe("13:49:04", "denied"), swipe("13:49:30", door="Main gate")])
    assert match(badge_rule(site), hall(), site, several)["badge"]["time"] == "13:48:02"
    shouted = Records(site, badges=[swipe("13:45:00", " Granted ", door="HALL DOOR")])
    assert match(badge_rule(site), hall(), site, shouted) is not None


def test_badge_after_detection_never_matches(site, records):
    """Review focus 2: the guard's badge at 13:54:22 cannot explain an alert that was detected at 13:54:21,
    even when the log is read later (here the clock is at the site end)."""
    gate = badge_rule(site, doors=["Main gate"], within_min=2, cameras=["CAM-01"])
    before = candidate("CAM-01", "after_hours_person", "13:54:20", "13:54:21")
    assert match(gate, before, site, records) is None
    after = candidate("CAM-01", "after_hours_person", "13:54:20", "13:54:23")
    assert match(gate, after, site, records)["badge"]["badge"] == "B-0412"


def test_person_check(site, records):
    confirmed = full(site, evidence={"roster": True, "person_check": "confirmed"})
    assert match(confirmed, hall(), site, records)["person_check"] == "confirmed"
    unsure = candidate("CAM-03", "after_hours_person", "13:50:00", "13:50:11", verification="not_confirmed")
    none_yet = candidate("CAM-03", "after_hours_person", "13:50:00", "13:50:11", verification=None)
    assert match(confirmed, unsure, site, records) is None and match(confirmed, none_yet, site, records) is None
    assert match(full(site), none_yet, site, records)["person_check"] is None  # not asked for: not checked


def test_all_conditions_must_hold_and_the_evidence_is_kept(site, records):
    everything = full(site, when={"days": ["sun"], "from": "13:00", "to": "15:00"},
                      evidence={"roster": True, "badge": {"doors": ["Hall door"], "within_min": 10},
                                "person_check": "confirmed"})
    found = match(everything, hall(), site, records)
    assert set(found) == {"when", "roster", "badge", "person_check"} and all(found.values())
    json.dumps(found)  # plain data: it is stored with the alert
    text = cite(found)
    for part in ("Hall booking (event of about 20 people)", "13:00 to 15:00", "B-1107", "Hall door", "13:41:05",
                 "Sunday", "confirmed"):
        assert part in text, part
    assert "{" not in text and "None" not in text
    # 13:54:20: the badge is now 13 minutes old, so one condition fails and the rule does not match
    assert match(everything, hall("13:54:20", "13:54:31"), site, records) is None


def test_cited_records_lose_gender_words(site):
    row = {"start": "13:00", "end": "15:00", "who": "Cleaning lady", "role": "Cleaning", "zones": "Hall", "note": ""}
    found = match(full(site), hall(), site, Records(site, roster=[row]))
    assert "Cleaning person" in cite(found) and "lady" not in cite(found)


def test_a_camera_the_site_does_not_have_matches_nothing(site, records):
    stray = {**hall(), "camera_id": "CAM-99"}
    assert match(full(site), stray, site, records) is None


# === rules task 3: the decision for one candidate (design section 4), and the starter rules ================
from cctv_playground.site_rules import SiteRules  # noqa: E402

WHOLE_DAY = {"from": "00:00", "to": "24:00"}


def book(site, records, *rules: dict) -> SiteRules:
    return SiteRules({"version": 1, "site": site.name, "rules": list(rules), "wishes": []}, site, records)


def plain(site, rid: str, **changes) -> dict:
    """An explain rule with no video question, matching the hall alerts by the roster."""
    return full(site, id=rid, **changes)


def asks(site, rid: str, **changes) -> dict:
    return full(site, id=rid, look="Are the people sitting in the stands?", **changes)


def always(site, rid: str, **changes) -> dict:
    return full(site, id=rid, then="always_alert", evidence=None, words=None, **changes)


def sets_priority(site, rid: str, priority: str = "medium", **changes) -> dict:
    return full(site, id=rid, then="priority", priority=priority, evidence=None, words=None, **changes)


def instructs(site, rid: str, text: str = "Call the event organiser first.", **changes) -> dict:
    return full(site, id=rid, then="instruction", instruction=text, evidence=None, words=None, **changes)


def test_no_rule_matches(site, records):
    stairs = candidate("CAM-07", "after_hours_person", "14:02:20", "14:02:33", verification="confirmed")
    d = book(site, records, plain(site, "R-001")).decide(stairs)
    assert d == {"action": None, "rule": None, "evidence": None, "record": None, "task": None, "matched": [],
                 "priority": None, "instruction": None, "error": None}


def test_order(site, records):
    look, explain, alert = asks(site, "R-001"), plain(site, "R-002"), always(site, "R-003")
    d = book(site, records, look, explain, alert).decide(hall())
    assert (d["action"], d["rule"]["id"]) == ("always_alert", "R-003")           # always_alert wins
    assert [m["id"] for m in d["matched"]] == ["R-001", "R-002", "R-003"]        # every match is recorded
    assert d["matched"][0] == {"id": "R-001", "name": look["name"], "then": "explain"}
    assert d["record"] is None and d["task"] is None
    d = book(site, records, look, explain).decide(hall())
    assert (d["action"], d["rule"]["id"]) == ("explain", "R-002")                # no question beats a question
    d = book(site, records, plain(site, "R-005", name="Second"), plain(site, "R-004", name="First")).decide(hall())
    assert d["rule"]["id"] == "R-005"                                            # file order, not id order
    d = book(site, records, look).decide(hall())
    assert (d["action"], d["rule"]["id"]) == ("look", "R-001")


def test_first_priority_and_first_instruction(site, records):
    d = book(site, records, sets_priority(site, "R-001", "medium"), sets_priority(site, "R-002", "low"),
             instructs(site, "R-003", "Call the organiser."), instructs(site, "R-004", "Call the supervisor.")
             ).decide(hall())
    assert d["action"] is None and (d["priority"]["id"], d["instruction"]["id"]) == ("R-001", "R-003")
    assert [m["then"] for m in d["matched"]] == ["priority", "priority", "instruction", "instruction"]


def test_draft_and_off_rules_do_nothing(site, records):
    d = book(site, records, plain(site, "R-001", status="draft"), always(site, "R-002", status="off"),
             instructs(site, "R-003", status="draft")).decide(hall())
    assert d["action"] is None and d["matched"] == [] and d["instruction"] is None


def test_explain_record(site, records):
    d = book(site, records, plain(site, "R-001")).decide(hall())
    record = d["record"]
    assert (record["verdict"], record["priority"], record["state"], record["route"]) == \
        ("dismiss", "low", "explained", "agent_first")
    assert (record["explained_by"], record["rule_id"], record["rule_name"]) == \
        ("rule", "R-001", "Hall: people during a booked event")
    assert record["rule_words"] == "People in the Hall during a booked event are expected."
    assert record["rule_evidence"]["roster"]["who"] == "Hall booking (event of about 20 people)"
    assert record["title"] == "Person in a closed zone" and record["evidence"] == [] and record["linked_to"] is None
    assert record["reason"].startswith("People in the Hall during a booked event are expected.")
    assert "Site rule R-001" in record["reason"] and "Roster: Hall booking" in record["reason"]
    assert "13:00 to 15:00" in record["reason"]
    json.dumps(d)  # plain data all the way down


def test_follow_ups_are_decided_like_first_candidates(site, records):
    follow = hall("13:52:10", "13:52:24", follow=2)
    d = book(site, records, plain(site, "R-001")).decide(follow)
    assert d["action"] == "explain" and d["record"]["rule_id"] == "R-001"


def test_look_task(site, records):
    d = book(site, records, asks(site, "R-001")).decide(hall())
    assert d["action"] == "look" and d["record"] is None
    assert d["task"] == {"id": "R-001", "name": "Hall: people during a booked event",
                         "words": "People in the Hall during a booked event are expected.",
                         "look": "Are the people sitting in the stands?", "cited": d["task"]["cited"]}
    assert d["task"]["cited"].startswith("Roster: Hall booking")


def step(tool: str, ok: bool = True) -> dict:
    return {"site_time": "13:50:12", "tool": tool, "args": {}, "ok": ok, "result": {}}


def test_after_agent(site, records):
    rules = book(site, records, asks(site, "R-001"))
    look = rules.decide(hall())
    dismiss = {"verdict": "dismiss", "priority": "low", "reason": "People sit in the stands.", "evidence": [],
               "linked_to": None}
    got = rules.after_agent(look, hall(), dismiss, [step("roster"), step("get_clip"), step("ask_video")])
    assert (got["explained_by"], got["rule_id"], got["rule_name"]) == ("rule+agent", "R-001", look["rule"]["name"])
    assert got["rule_words"] and got["rule_evidence"]["roster"]
    assert rules.after_agent(look, hall(), dismiss, [step("second_look")])["explained_by"] == "rule+agent"
    # no video answer: the agent explained it by itself
    assert rules.after_agent(look, hall(), dismiss, [step("roster"), step("ask_video", ok=False)]) == \
        {"explained_by": "agent"}
    assert rules.after_agent(look, hall(), {**dismiss, "verdict": "escalate"}, [step("ask_video")]) == {}
    assert rules.after_agent(look, hall(), {**dismiss, "verdict": "linked"}, [step("ask_video")]) == {}
    # no rule involved: an agent dismissal is still recorded as explained by the agent
    nothing = book(site, records).decide(hall())
    assert book(site, records).after_agent(nothing, hall(), dismiss, [step("ask_video")]) == {"explained_by": "agent"}


def test_finish(site, records):
    rules = book(site, records, sets_priority(site, "R-001", "medium"), sets_priority(site, "R-002", "low"),
                 instructs(site, "R-003", "Call the organiser."), instructs(site, "R-004", "Call the supervisor."))
    d = rules.decide(hall())
    escalated = {"verdict": "escalate", "priority": "high", "reason": "Nothing explains it."}
    got = rules.finish(d, hall(), escalated)
    assert (got["priority"], got["agent_priority"], got["priority_rule"]) == ("medium", "high", "R-001")
    assert (got["instruction"], got["instruction_rule"]) == ("Call the organiser.", "R-003")
    assert [m["id"] for m in got["rules"]] == ["R-001", "R-002", "R-003", "R-004"]
    assert escalated == {"verdict": "escalate", "priority": "high", "reason": "Nothing explains it."}  # a copy
    dismissed = rules.finish(d, hall(), {"verdict": "dismiss", "priority": "low", "reason": "Roster."})
    assert dismissed["priority"] == "low" and "priority_rule" not in dismissed       # only alerts sent to the guard
    assert dismissed["instruction"] == "Call the organiser."                         # words go on any alert
    untouched = rules.finish(book(site, records).decide(hall()), hall(), escalated)
    assert untouched == escalated                                                    # no rule matched: nothing added


def test_finish_marks_an_always_alert(site, records):
    rules = book(site, records, always(site, "R-009"))
    got = rules.finish(rules.decide(hall()), hall(), {"verdict": "escalate", "priority": "high", "reason": "x"})
    assert got["always_alert"] == "R-009" and got["rules"] == [
        {"id": "R-009", "name": "Hall: people during a booked event", "then": "always_alert"}]


def test_candidate_the_rules_cannot_place(site, records):
    """Review focus 4: no rule, and no crash."""
    rules = book(site, records, plain(site, "R-001"), always(site, "R-002"))
    stray = rules.decide({**hall(), "camera_id": "CAM-99"})
    assert stray["action"] is None and stray["matched"] == [] and stray["error"] is None
    oracle = {"candidate_id": "CAM-03-1", "camera_id": "CAM-03", "zone": "Hall", "kind": "after_hours_person",
              "first_seen": "2018-03-11T13:50:00", "detected_at": "2018-03-11T13:50:10"}  # no route, no perception
    assert rules.decide(oracle)["action"] == "always_alert"      # an always_alert rule needs neither
    assert book(site, records, plain(site, "R-001")).decide(oracle)["action"] is None  # but nothing explains it
    broken = rules.decide({"candidate_id": "x", "camera_id": "CAM-03", "kind": "after_hours_person",
                           "route": "agent_first"})                # no times at all
    assert broken["action"] is None and broken["matched"] == [] and broken["error"].startswith("KeyError")


def test_an_error_never_explains(site):
    class Broken:
        def roster(self, at):
            raise RuntimeError("the roster file is gone")

        def access_log(self, start, end, door=None):
            return []

    rules = SiteRules({"rules": [always(site, "R-001"), instructs(site, "R-002"), sets_priority(site, "R-003"),
                                 plain(site, "R-004")]}, site, Broken())
    d = rules.decide(hall())
    assert d == {"action": None, "rule": None, "evidence": None, "record": None, "task": None, "matched": [],
                 "priority": None, "instruction": None, "error": "RuntimeError: the roster file is gone"}
    assert rules.finish(d, hall(), {"verdict": "escalate", "priority": "high"}) == \
        {"verdict": "escalate", "priority": "high"}


def test_starter_rules_load(site, records, tmp_path):
    data = load_rules(ROOT / "site_rules.real.yaml", site)
    assert [(r["id"], r["status"], r["then"], r["source"]) for r in data["rules"]] == [
        ("R-001", "active", "explain", "starter"), ("R-002", "active", "explain", "starter"),
        ("R-003", "active", "explain", "starter")]
    r1, r2, r3 = data["rules"]
    assert r1["cameras"] == ["CAM-03"] and r1["evidence"]["roster"] is True and r1["look"] is None
    assert r2["areas"] == ["Lobby", "Waiting area"] and r2["when"] == {"days": ["sun"], "from": "13:00", "to": "15:00"}
    assert r3["cameras"] == ["CAM-01"] and r3["evidence"]["badge"] == {"doors": ["Main gate"], "within_min": 2}
    assert r3["look"] == "Is the moving object a vehicle?"
    assert all(set(r["kinds"]) == {"after_hours_person", "after_hours_activity"} for r in data["rules"])
    rules = SiteRules(data, site, records)
    assert rules.decide(hall())["record"]["rule_id"] == "R-001"
    # the file is already in the form save_rules writes, so a later save only changes what was changed
    copy = tmp_path / "copy.yaml"
    copy.write_text((ROOT / "site_rules.real.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    save_rules(copy, data)
    assert copy.read_text(encoding="utf-8") == (ROOT / "site_rules.real.yaml").read_text(encoding="utf-8")


# === after the code review ==================================================================================
@pytest.mark.parametrize("field", ["name", "words", "look", "instruction"])
@pytest.mark.parametrize("bad", ["Hall: booked\n  What it does: Nothing.", "Hall\x1b[8m booked", "Hall\rbooked",
                                 "Hall\x00booked"])
def test_free_texts_are_one_line_of_plain_text(site, field, bad):
    """A text with a line break or a terminal code could draw a false screen in front of the person who approves."""
    base = rule(then="instruction", instruction="Call the supervisor.", evidence=None) if field == "instruction" \
        else rule()
    found = check_rule({**base, field: bad}, site)
    assert f"{field} must be one line of plain text: no line breaks and no control characters." in found


def test_a_bare_number_is_not_a_time(site, tmp_path):
    """`from: 800` must not load as 13:20 (800 minutes). Only HH:MM is a time."""
    assert "'800' is not a time (HH:MM)." in reasons(site, when={"from": 800, "to": 1200})
    assert "'780' is not a time (HH:MM)." in reasons(site, when={"from": 780, "to": "15:00"})
    text = textwrap.dedent("""
        version: 1
        rules:
          - {id: R-001, name: Hall booking, status: active, then: explain, cameras: [CAM-03],
             kinds: [after_hours_person], when: {from: 800, to: 1200}, words: People are expected.}
    """)
    assert "'800' is not a time (HH:MM)." in refused(write(tmp_path, text), site)
    short = text.replace("from: 800, to: 1200", "from: 9:00, to: 15:00")
    assert "'9:00' is not a time (HH:MM)." in refused(write(tmp_path, short), site)
    fine = text.replace("from: 800, to: 1200", "from: 09:00, to: 15:00")   # unquoted HH:MM stays what was typed
    assert load_rules(write(tmp_path, fine), site)["rules"][0]["when"] == {"days": [], "from": "09:00", "to": "15:00"}


def test_the_sites_own_names_are_not_screened(site):
    """A site may have a children's ward or a wheelchair ramp. Naming the place is not naming a person."""
    from dataclasses import replace
    ward = replace(site, cameras=[replace(site.cameras[0], zone="Children's ward", doors=("Wheelchair ramp",)),
                                  *site.cameras[1:]])
    named = rule(name="Children's ward: visiting hours", cameras=["CAM-01"], areas=["Children's ward"],
                 evidence={"badge": {"doors": ["Wheelchair ramp"], "within_min": 10}},
                 words="Visitors badge in at the wheelchair ramp during visiting hours.")
    assert check_rule(named, ward) == []
    assert any("personal trait" in r for r in check_rule(named, site))              # on a site without those places
    still = check_rule({**named, "words": "Children with their parents are expected in the children's ward."}, ward)
    assert any('"children": age' in r for r in still)                                # outside the place name, it counts


def test_describe_says_only_what_happens_today(site):
    text = describe(normalise(rule(), site))
    assert "Explains the alert" in text and "marked as explained by this rule" in text
    assert "stays in the queue" not in text          # the screen that shows explained alerts in the queue is not built


def test_a_priority_rule_only_raises_an_urgent_kind(site, records):
    obj = candidate("CAM-05", "unattended_object", "13:58:50", "13:59:00")
    medium = sets_priority(site, "R-002", "medium", cameras=["CAM-05"], kinds=["unattended_object"])
    rules = book(site, records, medium)
    high = {"verdict": "escalate", "priority": "high", "reason": "The owner left the building."}
    got = rules.finish(rules.decide(obj), obj, high)
    assert got["priority"] == "high" and "priority_rule" not in got       # nothing to raise: the rule changes nothing
    raised = book(site, records, sets_priority(site, "R-003", "high", cameras=["CAM-05"], kinds=["unattended_object"]))
    got = raised.finish(raised.decide(obj), obj, {**high, "priority": "medium"})
    assert (got["priority"], got["agent_priority"], got["priority_rule"]) == ("high", "medium", "R-003")
