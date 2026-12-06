"""The three check cells and the rows of "What was checked", on the alerts of both sample runs."""
from __future__ import annotations

from .helpers import BASE, NEVER_SEEN, alert, model_of, rule, run_of, start, starter, words


def test_agent_checks_of_the_base_run(settings):
    m = model_of(settings)
    assert words(alert(m, "A-002")) == [("nothing", "No entry"), ("nothing", "No badge"), ("found", "Vehicle")]
    assert words(alert(m, "A-003")) == [("nothing", "No entry"), ("none", "No door"), ("found", "Vehicle")]
    assert words(alert(m, "A-007")) == [("nothing", "No entry"), ("none", "No door"), ("not_checked", "Not checked")]
    assert words(alert(m, "A-009")) == [("not_checked", "Not checked"), ("none", "No door"), ("found", "Object there")]
    assert words(alert(m, "A-010")) == [("not_checked", "Not checked"), ("none", "No door"), ("not_checked", "Not checked")]
    assert [c["label"] for c in alert(m, "A-002")["checks"]] == ["Roster", "Badge log", "Video"]


def test_notes_say_what_was_read(settings):
    m = model_of(settings)
    roster, badge, video = alert(m, "A-002")["checks"]
    assert roster["note"] == "Nobody is listed for the Drop-off loop at 13:51:10."
    assert badge["note"] == "Main gate: no badge from 13:41:10 to 13:51:23."
    assert video["note"].startswith("The agent asked the clip, 13:50:50 to 13:51:23: a vehicle appears")
    assert alert(m, "A-002")["video"]["tool"] == "ask_video" and alert(m, "A-002")["video"]["from"] == 50
    a9 = alert(m, "A-009")
    assert a9["checks"][0]["note"] == "The agent did not read the roster."
    assert a9["checks"][1]["note"] == "Nothing to check: this camera has no door."
    assert a9["checks"][2]["note"].startswith("Second look at the clip, 13:58:45 to 13:59:15: a person in a blue jacket")
    assert a9["checks"][2]["note"].endswith("it is still there at the end.")
    assert alert(m, "A-010")["checks"][2]["note"] == "The agent did not look at the clip again."
    assert alert(m, "A-010")["checked_intro"] == ("Shown at once, before any check. The agent added this 2.8 s later. "
                                                  "No model can lower or close a fall.")


def test_an_alert_explained_by_a_rule_shows_what_the_rule_read(settings):
    m = model_of(settings)
    a1 = alert(m, "A-001")
    assert words(a1) == [("found", "Listed"), ("not_checked", "Not checked"), ("not_checked", "Not checked")]
    assert a1["checks"][0]["note"] == "Hall booking (event of about 20 people), Event booking, 13:00 to 15:00, for Hall."
    assert a1["checks"][1]["note"] == "Rule R-001 does not read the badge log."
    assert a1["checks"][2]["note"] == "No rule and no agent looked at the clip."
    assert a1["checked_intro"] == "By rule R-001, without an agent call. The rule reads the roster only."
    assert a1["extra_checks"] == []


def test_a_time_rule_adds_its_own_row(settings):
    run = run_of(settings)
    m = model_of(settings, events=[start(run, starter(run) + [rule(run)])])
    a3 = alert(m, "A-003")
    assert a3["extra_checks"] == [{"label": "Time", "mark": "found", "word": "In the window",
                                   "note": "First seen Sunday 13:51:20, inside the window on Sunday, from 13:00 to 15:00."}]
    assert words(a3) == [("not_checked", "Not checked"), ("none", "No door"), ("not_checked", "Not checked")]
    assert a3["checks"][0]["note"] == "Rule R-004 does not read the roster."
    assert a3["checked_intro"] == "By rule R-004, without an agent call. The rule reads the time only."


def test_the_agents_own_explanation_shows_the_roster_and_the_badge(settings):
    run = run_of(settings)
    m = model_of(settings, events=[start(run, [r for r in starter(run) if r["id"] != "R-001"])])
    a1 = alert(m, "A-001")
    assert words(a1) == [("found", "Listed"), ("found", "B-1107"), ("not_checked", "Not checked")]
    assert a1["checks"][1]["note"] == "Hall door, 13:41:05, Event organiser, granted."
    assert a1["checks"][2]["note"] == "The agent did not look at the clip."
    assert a1["checked_intro"] == "By the agent, in 5 s. No rule applied."


def test_a_run_without_site_records_has_no_roster_and_no_door(settings):
    m = model_of(settings, NEVER_SEEN)
    assert words(alert(m, "A-002")) == [("none", "No roster"), ("none", "No door"), ("found", "Object there")]
    assert alert(m, "A-002")["checks"][0]["note"] == "Nothing to check: this run has no site records."
    assert words(alert(m, "A-011")) == [("none", "No roster"), ("none", "No door"), ("nothing", "Object gone")]
    assert words(alert(m, "A-015"))[2] == ("found", "Object there")  # sent to the guard: the object is still there
    assert words(alert(m, "A-001")) == [("none", "No roster"), ("none", "No door"), ("not_checked", "Not checked")]
