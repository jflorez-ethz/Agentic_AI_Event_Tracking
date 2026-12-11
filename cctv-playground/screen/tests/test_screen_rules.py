"""The working copy of the site rules on the server, and what it does to the session (step 10, part A).

The working copy is one file under the data folder, made from the run's starter file. Every change goes there and adds
one rule line to the session. The starter file of the project (site_rules.real.yaml) is never written.
"""
from __future__ import annotations

import hashlib
import json

import pytest

from cctv_playground import site_rules

from screen.server import working
from screen.server.errors import Refused
from screen.server.session import Session

from .helpers import BASE, DAY, NEVER_SEEN, R004, alert, model_of, run_of

NAME = "Guard on duty"
OFF = ("Site rules are off for this run. A rule reads the roster, the badge log and the closed zones, "
       "and this run has none of them.")
WHY_OFF = ("Site rules are off for this run. A rule reads the roster, the badge log and the closed zones. "
           "Run 20261204-141838, never-seen footage, has none of them.")


def started(settings, clock: str | None = None, run_id: str = BASE) -> Session:
    session = Session(settings, run_of(settings, run_id))
    session.start(NAME)
    if clock:
        session.advance(DAY + clock)
    return session


def car_park(**fields) -> dict:
    """The car-park rule as a form sends it: no id, no status."""
    raw = {k: v for k, v in R004.items() if k not in ("id", "status")}
    return {**raw, **fields}


def real_hash(settings) -> str:
    return hashlib.sha256((settings.root / "site_rules.real.yaml").read_bytes()).hexdigest()


def types(session) -> list[str]:
    return [e["type"] for e in session.events()]


# ---- plain words ----------------------------------------------------------------------------------------------
def test_plain_words_of_the_three_starter_rules(settings):
    run = run_of(settings)
    by_id = {r["id"]: working.plain(r) for r in working.load(settings, run)["rules"]}
    does = ("Explains the alert: it is marked as explained by this rule, with the records cited, and the agent is "
            "not called. A person can still reopen it.")
    assert by_id["R-001"] == {
        "does": does, "alerts": "Person in a closed zone and movement in a closed zone.", "where": "Camera CAM-03.",
        "only_when": "The roster lists the camera's area at that time.", "look": None,
        "words": "People in the Hall during a booked event are expected."}
    assert by_id["R-002"]["where"] == "Area Lobby and area Waiting area."
    assert by_id["R-002"]["only_when"] == "On Sunday, from 13:00 to 15:00."
    assert by_id["R-002"]["look"] is None
    assert by_id["R-003"]["only_when"] == "A granted badge at Main gate in the 2 minutes before."
    assert by_id["R-003"]["look"] == "Is the moving object a vehicle?"
    assert by_id["R-003"]["does"].startswith("Sends the alert to the agent with a question about the video.")


# ---- the overview ---------------------------------------------------------------------------------------------
def test_overview_of_the_base_run(settings):
    session = started(settings)
    view = working.overview(session)
    assert view["rules_on"] is True and view["why_off"] is None
    assert [(r["rule"]["id"], r["status_word"]) for r in view["rules"]] == [("R-001", "Active"), ("R-002", "Active"), ("R-003", "Active")]
    assert [r["summary"] for r in view["rules"]] == [
        "Explains 3 of 11 alerts: A-001, A-004, A-006. Saves 3 agent calls.",
        "Matches no alert of this run.",
        "Matches no alert of this run. It has a video question: the video decides at run time, and the agent is still called."]
    assert view["rules"][0]["plain"]["words"] == "People in the Hall during a booked event are expected."
    assert view["table"]["before"] == {"sent_to_the_guard": 8, "explained": 3, "explained_by_rule": 0, "explained_by_agent": 3}
    assert view["table"]["after"] == {"sent_to_the_guard": 8, "explained": 3, "explained_by_rule": 3, "explained_by_agent": 0,
                                      "agent_calls_saved": 3}
    assert view["source"] == "Run 20261204-121359-r1: 11 recorded alerts. Tested in code. No model call, no video read."
    assert view["alerts"] == 11 and view["starter"] is True and view["wishes"] == [] and view["starter_ids"] == ["R-001", "R-002", "R-003"]
    names = view["names"]
    assert names["cameras"][:2] == ["CAM-01", "CAM-02"] and "Hall" in names["areas"] and "Main gate" in names["doors"]
    assert {k["id"]: (k["words"], k["explainable"]) for k in names["kinds"]} == {
        "after_hours_person": ("Person in a closed zone", True), "after_hours_activity": ("Movement in a closed zone", True),
        "person_down": ("Person on the floor", False), "fight": ("Fight", False), "unattended_object": ("Unattended object", False)}
    assert names["days"] == ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    assert names["person_checks"] == ["confirmed", "not_confirmed", "unverified"]


def test_the_working_copy_is_made_from_the_starter_file_and_the_starter_is_not_touched(settings):
    run = run_of(settings)
    assert not working.path(settings, run).exists()
    working.load(settings, run)
    assert working.path(settings, run).read_bytes() == run.config.rules.read_bytes()
    assert working.path(settings, run) == settings.data_dir / f"rules.working.{BASE}.yaml"
    assert [r["id"] for r in working.active(settings, run)] == ["R-001", "R-002", "R-003"]


# ---- the check and the test -----------------------------------------------------------------------------------
def test_test_of_one_rule_of_the_working_copy(settings):
    run = run_of(settings)
    answer = working.test(settings, run, only="R-001")
    assert answer["alerts"] == 11
    one = answer["rule"]
    assert (one["id"], one["name"], one["agent_calls_saved"]) == ("R-001", "Hall: people during a booked event", 3)
    cited = "Roster: Hall booking (event of about 20 people), Event booking, 13:00 to 15:00, for Hall."
    assert one["matches"] == [
        {"alert": a, "camera": "CAM-03", "first_seen": t, "kind": "person in a closed zone", "recorded": "explained by the agent",
         "with_rule": "explained by rule R-001", "cited": cited}
        for a, t in (("A-001", "13:50:00"), ("A-004", "13:52:10"), ("A-006", "13:54:20"))]
    assert answer["sentence"] == "R-001 explains 3 alerts and changes no other."
    assert answer["saves"] == "It would save 3 agent calls."
    assert answer["summary"] == "Explains 3 of 11 alerts: A-001, A-004, A-006. Saves 3 agent calls."
    assert answer["source"].startswith("Run 20261204-121359-r1: 11 recorded alerts.")
    assert answer["after"]["explained_by_rule"] == 3 and answer["warnings"] == []


def test_test_of_a_rule_that_matches_nothing_and_of_a_video_question(settings):
    run = run_of(settings)
    none = working.test(settings, run, only="R-002")
    assert none["sentence"] == "R-002 matches no alert of this run." and none["saves"] is None
    assert none["summary"] == "Matches no alert of this run." and none["rule"]["matches"] == []
    assert (none["no_match"], none["video"], none["warnings"]) == (True, False, [])
    assert "It matches no alert of this run." in none["rule"]["warnings"]
    video = working.test(settings, run, only="R-003")
    assert video["summary"].endswith("It has a video question: the video decides at run time, and the agent is still called.")
    assert (video["video"], video["no_match"]) == (True, True) and video["warnings"] == []


def test_a_car_park_rule_without_an_id_is_checked_and_tested(settings):
    run = run_of(settings)
    checked = working.check(run, car_park(), settings)
    assert checked["ok"] is True and checked["problems"] == []
    assert checked["rule"]["id"] == "R-004" and checked["rule"]["status"] == "draft"
    assert checked["plain"]["where"] == "Area Car park." and checked["plain"]["only_when"] == "On Sunday, from 13:00 to 15:00."
    answer = working.test(settings, run, rule=car_park())
    assert [(m["alert"], m["recorded"]) for m in answer["rule"]["matches"]] == [("A-003", "sent to the guard"), ("A-007", "sent to the guard")]
    assert [m["with_rule"] for m in answer["rule"]["matches"]] == ["explained by rule R-004"] * 2
    assert "It explains 2 alerts that the recorded run sent to the guard: A-003, A-007." in answer["rule"]["warnings"]
    assert "It explains 2 alerts that the recorded run sent to the guard: A-003, A-007." in answer["warnings"]
    assert answer["before"] == {"sent_to_the_guard": 8, "explained": 3, "explained_by_rule": 0, "explained_by_agent": 3}
    assert answer["after"] == {"sent_to_the_guard": 6, "explained": 5, "explained_by_rule": 5, "explained_by_agent": 0,
                               "agent_calls_saved": 5}
    assert answer["others"] == ("R-001 explains A-001, A-004 and A-006. R-004 explains A-003 and A-007. "
                                "The other 6 alerts do not change.")
    assert answer["sentence"] == "R-004 explains 2 alerts and changes no other."


def test_test_of_the_active_rules_together(settings):
    answer = working.test(settings, run_of(settings))
    assert answer["rule"] is None and answer["sentence"] is None
    assert answer["after"]["explained_by_rule"] == 3
    assert answer["others"] == "R-001 explains A-001, A-004 and A-006. The other 8 alerts do not change."


def test_a_rule_that_explains_a_fall_is_not_ok_and_is_not_saved(settings):
    session = started(settings, "13:55:00")
    run = session.run
    fall = car_park(kinds=["person_down"], areas=["Staff room"])
    checked = working.check(run, fall, settings)
    assert checked["ok"] is False and checked["rule"] is not None and checked["plain"] is None
    assert any(p.startswith("A fall, a fight and an unattended object can never be explained by a rule.") for p in checked["problems"])
    before, lines = working.path(settings).read_bytes() if working.path(settings).exists() else None, session.events()
    with pytest.raises(Refused) as caught:
        working.save(session, fall, DAY + "13:55:00")
    assert caught.value.status == 400
    assert caught.value.sentence.startswith("This rule is not allowed. A fall, a fight and an unattended object can never be explained by a rule.")
    after = working.path(settings).read_bytes() if working.path(settings).exists() else None
    assert (before, session.events()) == (after, lines)


# ---- save, switch on and off, drop, reset ---------------------------------------------------------------------
def test_every_change_writes_the_working_copy_and_one_line_by_the_name_on_shift(settings):
    session = started(settings, "13:55:00")
    run, at = session.run, DAY + "13:55:00"
    real = real_hash(settings)

    # a new draft, from an alert
    working.save(session, car_park(), at, "A-003")
    line = session.events()[-1]
    assert (line["type"], line["rule_id"], line["name"], line["from_alert"], line["by"]) == ("rule_created", "R-004", R004["name"], "A-003", NAME)
    assert line["rule"]["status"] == "draft" and line["rule"]["id"] == "R-004"
    assert [r["id"] for r in working.load(settings, run)["rules"]] == ["R-001", "R-002", "R-003", "R-004"]
    assert [r["id"] for r in working.active(settings, run)] == ["R-001", "R-002", "R-003"]

    # switch it on: the whole rule travels in the line
    on = {**working.load(settings, run)["rules"][3], "status": "active"}
    working.save(session, on, at)
    line = session.events()[-1]
    assert (line["type"], line["rule_id"], line["by"]) == ("rule_switched_on", "R-004", NAME)
    assert line["rule"] == site_rules.normalise(on, run.site) and "from_alert" not in line

    # edit the words of an active rule
    edited = {**on, "words": "The car park is open to visitors on Sunday afternoon."}
    working.save(session, edited, at)
    line = session.events()[-1]
    assert (line["type"], line["rule"]["words"]) == ("rule_edited", "The car park is open to visitors on Sunday afternoon.")

    # nothing changed: no line and no write
    stamp, count = working.path(settings).stat().st_mtime_ns, len(session.events())
    assert working.save(session, edited, at) == []
    assert (working.path(settings).stat().st_mtime_ns, len(session.events())) == (stamp, count)

    # switch off
    working.save(session, {**edited, "status": "off"}, at)
    assert session.events()[-1]["type"] == "rule_switched_off" and session.events()[-1]["rule_id"] == "R-004"
    assert [r["id"] for r in working.active(settings, run)] == ["R-001", "R-002", "R-003"]

    # drop
    working.drop(session, "R-004", at)
    line = session.events()[-1]
    assert (line["type"], line["rule_id"], line["name"]) == ("rule_dropped", "R-004", R004["name"])
    assert [r["id"] for r in working.load(settings, run)["rules"]] == ["R-001", "R-002", "R-003"]

    # reset: the starter's bytes are back
    working.save(session, car_park(status="active"), at)
    assert types(session)[-2:] == ["rule_created", "rule_switched_on"]
    working.reset(session, at)
    line = session.events()[-1]
    assert line["type"] == "rules_reset" and [r["id"] for r in line["rules"]] == ["R-001", "R-002", "R-003"]
    assert working.path(settings).read_bytes() == run.config.rules.read_bytes()
    assert all(e["by"] == NAME for e in session.events() if e["type"].startswith("rule"))
    assert real_hash(settings) == real                  # acceptance 11: the starter file is the same


def test_a_new_active_rule_writes_created_then_switched_on(settings):
    session = started(settings, "13:55:00")
    working.save(session, car_park(status="active"), DAY + "13:55:00")
    assert types(session)[-2:] == ["rule_created", "rule_switched_on"]


def test_a_rule_with_a_known_id_is_replaced_in_place(settings):
    session = started(settings, "13:55:00")
    r2 = next(r for r in working.load(settings, session.run)["rules"] if r["id"] == "R-002")
    working.save(session, {**r2, "words": "Visitors are welcome on Sunday afternoon."}, DAY + "13:55:00")
    rules = working.load(settings, session.run)["rules"]
    assert [r["id"] for r in rules] == ["R-001", "R-002", "R-003"] and rules[1]["words"] == "Visitors are welcome on Sunday afternoon."
    assert types(session)[-1] == "rule_edited"


# ---- what a change does to the screen -------------------------------------------------------------------------
def test_a_switch_on_changes_only_later_alerts_and_a_reset_lists_it_first(settings):
    session = started(settings, "13:53:00")
    working.save(session, car_park(status="active"), DAY + "13:53:00")
    m = session.model()
    assert (alert(m, "A-003")["path"], alert(m, "A-003")["standing"]) == ("agent", "high")          # arrived 13:51:32
    assert (alert(m, "A-007")["path"], alert(m, "A-007")["rule"]["id"]) == ("rule", "R-004")         # arrives 13:54:43
    session.reset()
    first = session.events()[0]
    assert first["type"] == "session_start" and [r["id"] for r in first["rules"]] == ["R-001", "R-002", "R-003", "R-004"]
    m = session.model()
    assert [(alert(m, a)["path"], alert(m, a)["rule"]["id"]) for a in ("A-003", "A-007")] == [("rule", "R-004")] * 2


def test_the_cards_and_alerts_are_the_same_after_any_change(settings):
    session = started(settings, "13:55:00")
    at, seen = DAY + "13:55:00", []

    def count() -> tuple[int, int]:
        m = session.model()
        return len(m["cards"]), sum(len(c["alerts"]) for c in m["cards"])

    seen.append(count())
    working.save(session, car_park(status="active"), at); seen.append(count())
    r4 = working.load(settings, session.run)["rules"][3]
    working.save(session, {**r4, "words": "Open on Sunday afternoon."}, at); seen.append(count())
    working.save(session, {**r4, "status": "off"}, at); seen.append(count())
    working.drop(session, "R-004", at); seen.append(count())
    working.reset(session, at); seen.append(count())
    session.reset(); seen.append(count())
    assert set(seen) == {(8, 11)}


def test_a_change_behind_the_front_is_refused_and_writes_nothing(settings):
    session = started(settings, "13:55:00")
    run = session.run
    working.load(settings, run)
    stamp, lines = working.path(settings).stat().st_mtime_ns, session.events()
    behind = DAY + "13:50:00"
    for change in (lambda: working.save(session, car_park(), behind), lambda: working.drop(session, "R-001", behind),
                   lambda: working.reset(session, behind)):
        with pytest.raises(Refused) as caught:
            change()
        assert caught.value.status == 409
        assert caught.value.sentence == "This is before the front (13:55:00). Nothing was logged."
    assert (working.path(settings).stat().st_mtime_ns, session.events()) == (stamp, lines)


def test_a_change_before_the_shift_starts_is_refused(settings):
    session = Session(settings, run_of(settings))
    with pytest.raises(Refused) as caught:
        working.save(session, car_park(), DAY + "13:55:00")
    assert (caught.value.status, caught.value.sentence) == (409, "Start the shift first.")


def test_a_file_that_cannot_be_written_changes_nothing(settings, monkeypatch):
    session = started(settings, "13:55:00")
    working.load(settings, session.run)
    before, lines = working.path(settings).read_bytes(), session.events()

    def broken(path, data):
        raise OSError("the disk is full")

    monkeypatch.setattr(site_rules, "save_rules", broken)
    with pytest.raises(Refused) as caught:
        working.save(session, car_park(), DAY + "13:55:00")
    assert caught.value.status == 500
    assert caught.value.sentence == "The rule file could not be written: the disk is full. The rules in use have not changed."
    assert (working.path(settings).read_bytes(), session.events()) == (before, lines)


def test_dropping_an_unknown_rule_is_a_404(settings):
    session = started(settings, "13:55:00")
    with pytest.raises(Refused) as caught:
        working.drop(session, "R-009", DAY + "13:55:00")
    assert (caught.value.status, caught.value.sentence) == (404, "There is no rule R-009.")


# ---- wishes ---------------------------------------------------------------------------------------------------
def test_a_wish_is_kept_in_the_working_copy_and_listed(settings):
    session = started(settings)
    working.add_wish(session, "  Detect smoke in the hall  ", "perception")
    view = working.overview(session)
    assert view["wishes"] == [{"text": "Detect smoke in the hall", "needs": "perception"}]
    assert working.load(settings, session.run)["wishes"] == view["wishes"]
    assert types(session) == ["session_start"]                       # a wish is not a session line
    for text, needs in (("", "perception"), ("   ", "zones"), ("two\nlines", "zones"), ("fine", "walls")):
        with pytest.raises(Refused):
            working.add_wish(session, text, needs)
    assert len(working.overview(session)["wishes"]) == 1


# ---- a run without site records -------------------------------------------------------------------------------
def test_the_never_seen_run_has_no_rules(settings):
    session = started(settings, None, NEVER_SEEN)
    view = working.overview(session)
    assert view["rules_on"] is False and view["why_off"] == WHY_OFF
    assert view["rules"] == [] and view["wishes"] == [] and view["names"]["cameras"] == []
    run = session.run
    calls = [lambda: working.load(settings, run), lambda: working.active(settings, run), lambda: working.check(run, car_park(), settings),
             lambda: working.test(settings, run), lambda: working.save(session, car_park(), "2026-01-01T12:03:00"),
             lambda: working.drop(session, "R-001", "2026-01-01T12:03:00"), lambda: working.reset(session, "2026-01-01T12:03:00"),
             lambda: working.add_wish(session, "a wish", "zones")]
    for call in calls:
        with pytest.raises(Refused) as caught:
            call()
        assert (caught.value.status, caught.value.sentence) == (409, OFF)
    assert session.events()[0]["rules"] == []


# ---- the routes -----------------------------------------------------------------------------------------------
def test_the_routes_answer_as_the_brief_says_and_never_show_a_path(settings, client):
    answers, before = [], real_hash(settings)

    def post(url, **body):
        answer = client.post(url, json={"run": BASE, **body})
        answers.append(answer.text)
        return answer

    answers.append(client.post("/api/session/start", json={"run": BASE, "name": NAME}).text)
    got = client.get("/api/rules", params={"run": BASE})
    answers.append(got.text)
    assert got.status_code == 200 and got.json()["rules_on"] is True and len(got.json()["rules"]) == 3
    checked = post("/api/rules/check", rule=car_park())
    assert checked.status_code == 200 and checked.json()["rule"]["id"] == "R-004"
    tried = post("/api/rules/test", rule=car_park())
    assert tried.json()["others"].endswith("The other 6 alerts do not change.")
    assert post("/api/rules/test", only="R-001").json()["sentence"] == "R-001 explains 3 alerts and changes no other."
    saved = post("/api/rules/save", rule=car_park(status="active"), replay_time=DAY + "13:55:00", from_alert="A-003")
    assert saved.status_code == 200
    assert [e["type"] for e in saved.json()["events"] if e["type"].startswith("rule")] == ["rule_created", "rule_switched_on"]
    assert len(saved.json()["rules"]["rules"]) == 4 and saved.json()["rules"]["starter"] is False
    refused = post("/api/rules/save", rule=car_park(kinds=["fight"]), replay_time=DAY + "13:55:00")
    assert refused.status_code == 400 and refused.json()["error"].startswith("This rule is not allowed.")
    behind = client.delete("/api/rules/R-004", params={"run": BASE, "replay_time": DAY + "13:50:00"}, headers={"content-type": "application/json"})
    answers.append(behind.text)
    assert behind.status_code == 409
    dropped = client.delete("/api/rules/R-004", params={"run": BASE, "replay_time": DAY + "13:56:00"}, headers={"content-type": "application/json"})
    answers.append(dropped.text)
    assert dropped.status_code == 200 and dropped.json()["events"][-1]["type"] == "rule_dropped"
    assert client.delete("/api/rules/R-009", params={"run": BASE, "replay_time": DAY + "13:56:00"}, headers={"content-type": "application/json"}).status_code == 404
    reset = post("/api/rules/reset", replay_time=DAY + "13:57:00")
    assert reset.json()["events"][-1]["type"] == "rules_reset" and reset.json()["rules"]["starter"] is True
    wish = post("/api/rules/wish", text="Detect smoke", needs="perception")
    assert wish.json()["rules"]["wishes"] == [{"text": "Detect smoke", "needs": "perception"}]
    assert post("/api/rules/wish", text="", needs="perception").status_code == 400
    off = client.get("/api/rules", params={"run": NEVER_SEEN})
    assert off.json()["rules_on"] is False
    for url, body in (("/api/rules/check", {"rule": car_park()}), ("/api/rules/test", {}), ("/api/rules/reset", {"replay_time": "2026-01-01T12:03:00"}),
                      ("/api/rules/wish", {"text": "x", "needs": "zones"})):
        answer = client.post(url, json={"run": NEVER_SEEN, **body})
        answers.append(answer.text)
        assert (answer.status_code, answer.json()["error"]) == (409, OFF)
    for text in answers:                                              # acceptance 14: never a path
        assert str(settings.root) not in text and str(settings.data_dir) not in text
    assert real_hash(settings) == before


# ---- "Suggest a rule" from an alert (step 10, part B) ---------------------------------------------------------
NOT_ZONE = ("A rule can be suggested from a closed-zone alert only. "
            "A fall, a fight and an unattended object can never be explained by a rule.")


def test_suggest_from_a_closed_zone_alert_makes_the_draft(settings):
    session = started(settings, "13:59:55")
    run, at = session.run, DAY + "13:59:55"
    lines = working.suggest(session, "A-003", at)
    draft = working.load(settings, run)["rules"][3]
    assert draft["id"] == "R-004" and draft["status"] == "draft" and draft["source"] == "user"
    assert draft["then"] == "explain" and draft["kinds"] == ["after_hours_person", "after_hours_activity"]
    assert draft["areas"] == ["Car park"] and draft["cameras"] == []
    assert draft["when"] == {"days": ["sun"], "from": "12:00", "to": "15:00"}
    assert draft["name"] == "Car park: activity on Sunday around 13:00"
    assert draft["words"] == "Activity in the Car park on Sunday from 12:00 to 15:00 is expected."
    created = [e for e in lines if e["type"] == "rule_created"]
    assert len(created) == 1 and [e["type"] for e in lines if e["type"].startswith("rule")] == ["rule_created"]
    assert (created[0]["rule_id"], created[0]["from_alert"], created[0]["by"]) == ("R-004", "A-003", NAME)
    assert [r["id"] for r in working.load(settings, run)["rules"]] == ["R-001", "R-002", "R-003", "R-004"]
    assert working.check(run, draft, settings)["ok"] is True
    assert working.draft_from(session, "A-003")["id"] == "R-004"
    assert working.draft_from(session, "A-002") is None


def test_a_second_suggest_from_the_same_alert_answers_the_same_draft(settings):
    session = started(settings, "13:59:55")
    at = DAY + "13:59:55"
    working.suggest(session, "A-003", at)
    count = len(session.events())
    assert working.suggest(session, "A-003", at) == []
    assert len(session.events()) == count
    assert [r["id"] for r in working.load(settings, session.run)["rules"]][-1] == "R-004"
    assert len(working.load(settings, session.run)["rules"]) == 4
    # still the same draft after the person changed it, and after the session was reset
    draft = working.load(settings, session.run)["rules"][3]
    working.save(session, {**draft, "words": "My own words."}, at)
    assert working.suggest(session, "A-003", at) == []
    assert working.draft_from(session, "A-003")["words"] == "My own words."
    assert len(working.load(settings, session.run)["rules"]) == 4


def test_a_window_near_midnight_stays_inside_the_day():
    assert working.window_around(0) == ("00:00", "02:00")
    assert working.window_around(13) == ("12:00", "15:00")
    assert working.window_around(23) == ("22:00", "24:00")


def test_suggest_is_refused_for_a_fall_an_object_and_an_explained_alert(settings, client):
    client.post("/api/session/start", json={"run": BASE, "name": NAME})
    body = {"run": BASE, "replay_time": DAY + "13:59:55"}
    for card in ("A-008", "A-009"):
        answer = client.post("/api/rules/suggest", json={**body, "card": card})
        assert (answer.status_code, answer.json()["error"]) == (409, NOT_ZONE)
    answer = client.post("/api/rules/suggest", json={**body, "card": "A-001"})
    assert (answer.status_code, answer.json()["error"]) == (409, "A-001 is already explained by rule R-001.")
    answer = client.post("/api/rules/suggest", json={**body, "card": "A-099"})
    assert (answer.status_code, answer.json()["error"]) == (404, "There is no card A-099 in this run.")
    assert len(client.get("/api/rules", params={"run": BASE}).json()["rules"]) == 3        # nothing was made
    assert [e["type"] for e in client.get("/api/session", params={"run": BASE}).json()["events"] if e["type"].startswith("rule")] == []


def test_suggest_route_answers_the_draft_the_lines_and_the_rules(settings, client):
    client.post("/api/session/start", json={"run": BASE, "name": NAME})
    body = {"run": BASE, "card": "A-003", "replay_time": DAY + "13:59:55"}
    first = client.post("/api/rules/suggest", json=body)
    assert first.status_code == 200
    answer = first.json()
    assert answer["rule"]["id"] == "R-004" and answer["rule"]["status"] == "draft"
    assert [e["type"] for e in answer["events"] if e["type"].startswith("rule")] == ["rule_created"]
    assert [r["rule"]["id"] for r in answer["rules"]["rules"]] == ["R-001", "R-002", "R-003", "R-004"]
    again = client.post("/api/rules/suggest", json=body).json()
    assert again["rule"] == answer["rule"] and again["events"] == []
    assert str(settings.root) not in first.text and str(settings.data_dir) not in first.text
    # before the shift starts, and behind the front, nothing is made
    behind = client.post("/api/rules/suggest", json={**body, "card": "A-002", "replay_time": DAY + "13:50:00"})
    assert behind.status_code == 409 and behind.json()["error"] == "This is before the front (13:59:55). Nothing was logged."


def test_the_overview_names_the_run_and_the_number_of_recorded_alerts(settings):
    view = working.overview(started(settings))
    assert (view["run"], view["alerts"]) == (BASE, 11)
    assert view["source"].startswith(f"Run {BASE}: 11 recorded alerts.")


def test_the_whole_path_from_an_alert_to_a_rule_that_explains_it(settings):
    """Acceptance 12: after the switch-on the alerts in the inbox stay, and after a reset both arrive explained."""
    session = started(settings, "13:53:00")
    at = DAY + "13:53:00"
    working.suggest(session, "A-003", at)
    draft = working.load(settings, session.run)["rules"][3]
    working.save(session, {**draft, "status": "active"}, at)                  # nothing narrowed: switched on as it was suggested
    assert [t for t in types(session) if t.startswith("rule")] == ["rule_created", "rule_switched_on"]
    m = session.model()
    assert (alert(m, "A-003")["path"], alert(m, "A-003")["standing"]) == ("agent", "high")              # arrived 13:51:32: recorded
    assert (alert(m, "A-007")["path"], alert(m, "A-007")["rule"]["id"]) == ("rule", "R-004")             # arrives 13:54:43
    cards = len(m["cards"]), sum(len(c["alerts"]) for c in m["cards"])
    session.reset()
    assert [r["id"] for r in session.events()[0]["rules"]] == ["R-001", "R-002", "R-003", "R-004"]
    m = session.model()
    assert [(alert(m, a)["path"], alert(m, a)["rule"]["id"]) for a in ("A-003", "A-007")] == [("rule", "R-004")] * 2
    assert (len(m["cards"]), sum(len(c["alerts"]) for c in m["cards"])) == cards == (8, 11)


def test_a_draft_is_never_applied_to_an_alert(settings):
    session = started(settings, "13:59:55")
    working.suggest(session, "A-003", DAY + "13:59:55")
    assert [r["status"] for r in working.load(settings, session.run)["rules"]][-1] == "draft"
    with_draft = session.model()
    plain = model_of(settings)                                      # the starter rules only
    assert [(a["id"], a["path"], a["standing"], a["rule"]) for c in with_draft["cards"] for a in c["alerts"]] == \
           [(a["id"], a["path"], a["standing"], a["rule"]) for c in plain["cards"] for a in c["alerts"]]
    session.reset()
    assert [r["id"] for r in session.events()[0]["rules"]] == ["R-001", "R-002", "R-003"]


# ---- the sentences that the four steps show, from the server -------------------------------------------------
SENT = "It explains 2 alerts that the recorded run sent to the guard: A-003, A-007."
REACH = "With this rule on, they reach the guard marked as explained, not as high alerts."


def test_the_check_says_what_an_allowed_rule_can_do(settings):
    run = run_of(settings)
    assert working.check(run, car_park(), settings)["allowed"] == "It explains closed-zone alerts only."
    always = {"name": "Stairwell: always tell the guard", "then": "always_alert", "areas": ["Stairwell door"], "kinds": ["person_down"],
              "words": "Anything at the stairwell door goes to the guard."}
    checked = working.check(run, always, settings)
    assert checked["ok"] is True and checked["allowed"] == "It cannot explain or hide any alert."
    refused = working.check(run, car_park(kinds=["fight"]), settings)
    assert refused["ok"] is False and refused["allowed"] is None


def test_the_test_adds_the_sentence_that_follows_the_warning_about_alerts_sent_to_the_guard(settings):
    run = run_of(settings)
    assert working.test(settings, run, rule=car_park())["after_warning"] == {SENT: REACH}
    assert working.test(settings, run, only="R-001")["after_warning"] == {}
    assert working.test(settings, run)["after_warning"] == {}


def test_a_rule_cannot_be_suggested_from_a_card_that_is_not_on_screen_yet(settings):
    from .test_screen_actions import session_at
    s = session_at(settings, "13:51:00")                      # A-003 arrives at 13:51:32
    lines = len(s.events())
    with pytest.raises(Refused) as err:
        working.suggest(s, "A-003", DAY + "13:51:00")
    assert (err.value.sentence, err.value.status) == ("A-003 is not on the screen yet at 13:51:00.", 409)
    assert len(s.events()) == lines


def test_dropping_a_rule_without_a_time_is_a_plain_sentence(client):
    client.post("/api/session/start", json={"run": BASE, "name": "Guard on duty"})
    answer = client.delete("/api/rules/R-003", params={"run": BASE}, headers={"content-type": "application/json"})
    assert (answer.status_code, answer.json()) == (400, {"error": "The request lacks the field replay_time."})


# ---- one working copy per run (11 Dec 2026) ---------------------------------------------------------------------
# Two runs with site rules once shared one working copy: the run opened second was refused, because the file was
# for the other site. The station demo site is the second run with site rules; its sample is in screen/sample/.
STATION = "20261211-084027"
STATION_DAY = "2018-03-15T"
UNDERPASS = {"name": "Underpass: open to passengers again from 15:15", "status": "active", "then": "explain",
             "areas": ["Underpass stairs", "Underpass tunnel"], "kinds": ["after_hours_person", "after_hours_activity"],
             "when": {"days": ["thu"], "from": "15:15", "to": "16:00"},
             "words": "The cleaning finished early; passengers are expected in the underpass from 15:15.", "source": "user"}


@pytest.fixture
def two_sites(tmp_path):
    """The screen's own settings (three runs, two of them with site rules), read from the sample only."""
    from screen.server.config import load_settings
    from .conftest import ROOT
    text = (ROOT / "screen/settings.yaml").read_text() + "\nsample_only: true\n"
    (tmp_path / "settings.yaml").write_text(text)
    return load_settings(tmp_path / "settings.yaml", data_dir=tmp_path / "data")


def _site_of(path) -> str:
    import yaml
    return yaml.safe_load(path.read_text())["site"]


@pytest.mark.parametrize("order", [(BASE, STATION), (STATION, BASE)])
def test_two_runs_with_site_rules_open_in_either_order(two_sites, order):
    from fastapi.testclient import TestClient
    from screen.server.app import create_app
    client = TestClient(create_app(two_sites))
    for run_id in order:
        answer = client.get("/api/rules", params={"run": run_id})
        assert answer.status_code == 200, answer.json()
        assert answer.json()["rules_on"] is True
    sites = {run_id: _site_of(working.path(two_sites, run_of(two_sites, run_id))) for run_id in order}
    assert sites == {BASE: "Demo site (real clips)", STATION: "Station (demo site)"}
    assert not working.shared_path(two_sites).exists()


def test_resetting_the_rules_of_one_run_leaves_the_other_run_alone(two_sites):
    base, station = run_of(two_sites, BASE), run_of(two_sites, STATION)
    on_base, on_station = Session(two_sites, base), Session(two_sites, station)
    on_base.start(NAME)
    on_station.start(NAME)
    working.save(on_station, UNDERPASS, STATION_DAY + "15:15:00")
    working.save(on_base, R004, DAY + "13:50:00")
    assert [r["id"] for r in working.active(two_sites, station)] == ["R-001"]
    assert [r["id"] for r in working.active(two_sites, base)] == ["R-001", "R-002", "R-003", "R-004"]

    working.reset(on_station, STATION_DAY + "15:15:00")
    assert working.active(two_sites, station) == []
    assert working.path(two_sites, station).read_bytes() == station.config.rules.read_bytes()
    assert [r["id"] for r in working.active(two_sites, base)] == ["R-001", "R-002", "R-003", "R-004"]

    working.reset(on_base, DAY + "13:50:00")
    assert [r["id"] for r in working.active(two_sites, base)] == ["R-001", "R-002", "R-003"]
    assert working.active(two_sites, station) == []


def test_the_shared_working_copy_of_before_is_carried_over_to_the_run_of_its_site_and_kept(two_sites):
    base, station = run_of(two_sites, BASE), run_of(two_sites, STATION)
    old = working.shared_path(two_sites)
    old.parent.mkdir(parents=True)
    data = site_rules.load_rules(base.config.rules, base.site)
    data["rules"].append(site_rules.normalise(R004, base.site))  # R-004, made on screen before the change
    site_rules.save_rules(old, data)
    before = old.read_bytes()

    working.load(two_sites, station)                           # another site: it starts from its own starter file
    assert working.path(two_sites, station).read_bytes() == station.config.rules.read_bytes()
    working.load(two_sites, base)                              # the same site: the old file goes on
    assert working.path(two_sites, base).read_bytes() == before
    assert [r["id"] for r in working.active(two_sites, base)] == ["R-001", "R-002", "R-003", "R-004"]
    assert old.read_bytes() == before                          # never written, never deleted

    on_base = Session(two_sites, base)
    on_base.start(NAME)
    working.reset(on_base, DAY + "13:50:00")                   # a reset goes back to the starter file, not to the old copy
    assert [r["id"] for r in working.active(two_sites, base)] == ["R-001", "R-002", "R-003"]
    assert old.read_bytes() == before
