"""How the guard's actions map to the existing code (brief, section 5.4), on a working copy of the sample run.

A close calls review.decide once per alert of the card, with the decision that the alert's stored verdict
allows. An alert that a rule explained gets one update row in the copy when it arrives, so that confirm and
reopen are valid for it. The recorded run folder is never written.
"""
from __future__ import annotations

import hashlib
import json

import pytest

from agentlab import audit, review
from cctv_playground.alerts import AlertStore

from screen.server import actions
from screen.server.errors import Refused
from screen.server.runfiles import read_lines
from screen.server.session import Session

from .helpers import BASE, DAY, NEVER_SEEN, rule, run_of

NAME = "Guard on duty"
SENT = "Guard sent, handled on site"


def session_at(settings, clock: str | None = None, run_id: str = BASE, rules: list[dict] = ()) -> Session:
    """A started session, with extra rules switched on at the run start, and the front at `clock`."""
    run = run_of(settings, run_id)
    session = Session(settings, run)
    session.start(NAME)
    for r in rules:
        session.append("rule_switched_on", run.iso(0), rule_id=r["id"], name=r["name"], rule=r)
    if clock:
        session.advance((DAY if run_id == BASE else "2026-01-01T") + clock)
    return session


def decisions(session) -> list[tuple[str, str, str]]:
    return [(e["alert_id"], e["decision"], e["reason"]) for e in audit.read(session.copy) if e["type"] == "decision"]


def actions_logged(session) -> list[str]:
    return [e["alert_id"] for e in audit.read(session.copy) if e["type"] == "action"]


def last(session) -> dict:
    return session.events()[-1]


def hashes(folder) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir()) if p.is_file()}


# --- the table of section 5.4 --------------------------------------------------------------------------------
def test_a_real_incident_approves_a_sent_alert_and_logs_the_action(settings):
    s = session_at(settings, "14:00:40")
    new = actions.close_card(s, "A-009", "real", SENT, "", DAY + "14:00:40")
    assert decisions(s) == [("A-009", "approve", SENT)]
    assert actions_logged(s) == ["A-009"]                      # the simulated action of review.decide
    line = last(s)
    assert new[-1] == line
    assert (line["type"], line["card"], line["alerts"], line["what"], line["reason"], line["note"], line["by"]) == \
        ("closed", "A-009", ["A-009"], "real", SENT, "", NAME)
    assert line["replay_time"] == DAY + "14:00:40"
    entry = next(e for e in audit.read(s.copy) if e["type"] == "decision")
    assert line["decisions"] == [{"alert": "A-009", "decision": "approve", "audit_ts": entry["ts"]}]
    assert entry["reviewer"] == NAME


def test_a_false_alarm_dismisses_a_sent_alert_with_its_reason(settings):
    s = session_at(settings, "14:00:40")
    actions.close_card(s, "A-009", "false_alarm", "Checked: authorised person or owner", "", DAY + "14:00:40")
    assert decisions(s) == [("A-009", "dismiss", "Checked: authorised person or owner")]
    assert actions_logged(s) == []
    assert (last(s)["type"], last(s)["what"]) == ("closed", "false_alarm")


def test_the_note_goes_with_the_reason(settings):
    s = session_at(settings, "14:00:40")
    actions.close_card(s, "A-009", "false_alarm", "Other, see the note", "A cleaner's bag.", DAY + "14:00:40")
    assert decisions(s) == [("A-009", "dismiss", "Other, see the note: A cleaner's bag.")]
    assert (last(s)["reason"], last(s)["note"]) == ("Other, see the note", "A cleaner's bag.")


def test_a_card_with_follow_ups_is_closed_as_one_in_order(settings):
    s = session_at(settings, "13:59:55")
    actions.close_card(s, "A-002", "real", "Passed to the supervisor", "", DAY + "13:59:55")
    assert decisions(s) == [("A-002", "approve", "Passed to the supervisor"), ("A-005", "approve", "Passed to the supervisor")]
    assert actions_logged(s) == ["A-002", "A-005"]
    assert last(s)["alerts"] == ["A-002", "A-005"]
    assert [d["decision"] for d in last(s)["decisions"]] == ["approve", "approve"]


def test_confirm_and_close_confirms_every_alert_a_rule_explained(settings):
    s = session_at(settings, "13:59:55")
    actions.close_card(s, "A-001", "confirm", "", "", DAY + "13:59:55")
    assert decisions(s) == [("A-001", "confirm", "Explanation confirmed"), ("A-004", "confirm", "Explanation confirmed"),
                            ("A-006", "confirm", "Explanation confirmed")]
    assert (last(s)["type"], last(s)["what"], last(s)["reason"], last(s)["alerts"]) == \
        ("closed", "confirm", "Explanation confirmed", ["A-001", "A-004", "A-006"])


def test_not_right_reopens_and_the_later_close_calls_nothing(settings):
    s = session_at(settings, "13:59:55")
    actions.close_card(s, "A-001", "not_right", "Nobody booked the hall today", "", DAY + "13:59:55")
    assert decisions(s) == [(a, "reopen", "Nobody booked the hall today") for a in ("A-001", "A-004", "A-006")]
    line = last(s)
    assert (line["type"], line["card"], line["alerts"], line["reason"], line["by"]) == \
        ("reopened", "A-001", ["A-001", "A-004", "A-006"], "Nobody booked the hall today", NAME)
    assert "what" not in line
    before = len(audit.read(s.copy))
    actions.close_card(s, "A-001", "real", "Passed to the supervisor", "", DAY + "13:59:58")
    assert len(audit.read(s.copy)) == before                    # decide refuses a second decision: it is not called
    line = last(s)
    assert (line["type"], line["what"], line["reason"], line["by"]) == ("closed", "real", "Passed to the supervisor", NAME)
    assert line["decisions"] == [{"alert": a, "decision": None, "why": "already decided (reopen)"} for a in ("A-001", "A-004", "A-006")]


def test_an_explained_alert_whose_recorded_verdict_was_escalate_can_be_confirmed_and_reopened(settings):
    run = run_of(settings)
    s = session_at(settings, "13:59:55", rules=[rule(run)])     # R-004: the car park, from the start
    actions.close_card(s, "A-003", "confirm", "", "", DAY + "13:59:55")
    actions.close_card(s, "A-007", "not_right", "Too late in the day for visitors", "", DAY + "13:59:56")
    assert decisions(s) == [("A-003", "confirm", "Explanation confirmed"), ("A-007", "reopen", "Too late in the day for visitors")]


def test_a_follow_up_takes_the_decision_its_own_verdict_allows(settings):
    """An always_alert rule shows the hall alerts as high, but the copy still holds the agent's dismissal."""
    run = run_of(settings)
    always = rule(run, id="R-009", name="Hall: always tell the guard", then="always_alert", areas=None,
                  cameras=["CAM-03"], when=None, words=None)
    s = session_at(settings, "13:59:55", rules=[always])
    actions.close_card(s, "A-001", "real", "Passed to the supervisor", "", DAY + "13:59:55")
    assert decisions(s) == [(a, "reopen", "Passed to the supervisor") for a in ("A-001", "A-004", "A-006")]
    s2 = session_at(settings.__class__(**{**settings.__dict__, "data_dir": settings.data_dir / "second"}), "13:59:55",
                    rules=[always])
    actions.close_card(s2, "A-001", "false_alarm", "Checked: nothing there", "", DAY + "13:59:55")
    assert decisions(s2) == [(a, "confirm", "Checked: nothing there") for a in ("A-001", "A-004", "A-006")]


def test_a_hint_the_agent_did_not_confirm_is_closed_by_a_person(settings):
    s = session_at(settings, "12:03:30", NEVER_SEEN)
    actions.close_card(s, "A-011", "confirm", "", "", "2026-01-01T12:03:30")
    assert decisions(s) == [("A-011", "confirm", "Explanation confirmed")]


# --- the update row of an alert a rule explained -----------------------------------------------------------
def test_an_alert_a_rule_explains_gets_one_update_row_when_it_arrives(settings):
    s = session_at(settings)
    recorded = len(read_lines(s.run.config.folder / "updates.jsonl"))
    s.advance(DAY + "13:52:00")                                  # A-001 arrived at 13:50:11
    rows = read_lines(s.copy / "updates.jsonl")[recorded:]
    assert [(r["alert_id"], r["kind"], r["site_time"]) for r in rows] == [("A-001", "agent", DAY + "13:50:11")]
    row = rows[0]
    assert (row["verdict"], row["priority"], row["state"], row["explained_by"], row["rule_id"], row["by_screen"]) == \
        ("dismiss", "low", "explained", "rule", "R-001", True)
    assert row["rule_words"] == "People in the Hall during a booked event are expected."
    assert row["reason"].startswith("People in the Hall during a booked event are expected. [Site rule R-001")
    assert "Roster: Hall booking" in row["reason"]
    s.advance(DAY + "13:52:00"); s.advance(DAY + "13:59:55"); s.advance(DAY + "13:59:55")
    rows = read_lines(s.copy / "updates.jsonl")[recorded:]
    assert [r["alert_id"] for r in rows] == ["A-001", "A-004", "A-006"]   # once per alert
    stored = {a["id"]: a for a in AlertStore(s.copy).all()}
    assert stored["A-001"]["explained_by"] == "rule" and stored["A-001"]["verdict"] == "dismiss"


def test_the_update_row_turns_a_recorded_escalation_into_an_explained_alert(settings):
    run = run_of(settings)
    s = session_at(settings, "13:59:55", rules=[rule(run)])
    stored = {a["id"]: a for a in AlertStore(s.copy).all()}
    assert (stored["A-003"]["verdict"], stored["A-003"]["explained_by"], stored["A-003"]["rule_id"]) == ("dismiss", "rule", "R-004")
    assert (stored["A-002"]["verdict"], stored["A-002"].get("explained_by")) == ("escalate", None)   # no rule: as recorded
    assert review.decide(s.copy, "A-007", "confirm", "", NAME)["decision"] == "confirm"


def test_a_rule_switched_on_later_writes_no_row_for_an_alert_already_in_the_inbox(settings):
    run = run_of(settings)
    s = session_at(settings, "13:53:00")
    r4 = rule(run)
    s.append("rule_switched_on", DAY + "13:53:00", rule_id=r4["id"], name=r4["name"], rule=r4)
    s.advance(DAY + "13:59:55")
    stored = {a["id"]: a for a in AlertStore(s.copy).all()}
    assert stored["A-003"]["verdict"] == "escalate" and stored["A-007"]["explained_by"] == "rule"


# --- what is refused ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("card, what, reason, note, sentence", [
    ("A-009", "real", "", "", "Choose a reason to close this alert."),
    ("A-009", "real", "   ", "", "Choose a reason to close this alert."),
    ("A-009", "false_alarm", "Other, see the note", " ", "Write a note for the reason “Other, see the note”."),
    ("A-009", "real", "Checked: nothing there", "", "That reason is not on the list for a real incident."),
    ("A-009", "false_alarm", "Because", "", "That reason is not on the list for a false alarm."),
    ("A-001", "not_right", "", "", "Say in your own words why this is not right."),
    ("A-009", "confirm", "", "", "A-009 is an alert: close it as a real incident or as a false alarm."),
    ("A-009", "not_right", "It is real", "", "A-009 is an alert: close it as a real incident or as a false alarm."),
    ("A-001", "real", SENT, "", "A-001 is explained by records: confirm it, or say it is not right."),
    ("A-009", "maybe", SENT, "", "The screen does not know the answer “maybe”."),
    ("A-099", "real", SENT, "", "There is no card A-099 in this run."),
])
def test_a_close_that_is_refused_writes_nothing(settings, card, what, reason, note, sentence):
    s = session_at(settings, "14:00:40")
    lines, entries = len(s.events()), len(audit.read(s.copy))
    with pytest.raises(Refused) as err:
        actions.close_card(s, card, what, reason, note, DAY + "14:00:40")
    assert err.value.sentence == sentence
    assert (len(s.events()), len(audit.read(s.copy))) == (lines, entries)


def test_close_is_off_until_the_agents_result_is_in(settings):
    s = session_at(settings, "13:51:30")                         # A-002: a pre-alert, High at 13:51:40
    with pytest.raises(Refused) as err:
        actions.close_card(s, "A-002", "real", SENT, "", DAY + "13:51:30")
    assert (err.value.sentence, err.value.status) == ("Close is off until the agent's result is in.", 409)
    s.advance(DAY + "13:53:05")                                  # the follow-up A-005 is being checked until 13:53:09
    with pytest.raises(Refused):
        actions.close_card(s, "A-002", "real", SENT, "", DAY + "13:53:05")
    actions.close_card(s, "A-002", "real", SENT, "", DAY + "13:53:09")
    assert [d[0] for d in decisions(s)] == ["A-002", "A-005"]


def test_a_card_cannot_be_closed_twice_or_before_it_is_on_screen_or_behind_the_front(settings):
    s = session_at(settings, "13:59:00")
    with pytest.raises(Refused) as err:
        actions.close_card(s, "A-009", "real", SENT, "", DAY + "13:59:00")    # on screen at 13:59:42
    assert err.value.sentence == "A-009 is not on the screen yet at 13:59:00."
    actions.close_card(s, "A-009", "real", SENT, "", DAY + "14:00:00")
    with pytest.raises(Refused) as err:
        actions.close_card(s, "A-009", "real", SENT, "", DAY + "14:00:05")
    assert (err.value.sentence, err.value.status) == ("A-009 is already closed.", 409)
    before = (len(s.events()), len(audit.read(s.copy)))
    with pytest.raises(Refused) as err:
        actions.close_card(s, "A-008", "real", SENT, "", DAY + "13:58:00")    # behind the front
    assert err.value.sentence == "This is before the front (14:00:05). Nothing was logged." or \
        err.value.sentence == "This is before the front (14:00:00). Nothing was logged."
    assert (len(s.events()), len(audit.read(s.copy))) == before


# --- a follow-up that arrives after a close (Review focus 1) ------------------------------------------------
def test_a_follow_up_after_a_close_is_decided_by_the_next_close(settings):
    s = session_at(settings, "13:51:00")
    actions.close_card(s, "A-001", "confirm", "", "", DAY + "13:51:00")
    assert last(s)["alerts"] == ["A-001"] and decisions(s) == [("A-001", "confirm", "Explanation confirmed")]
    state = actions.card_state(s.model(), s.events(), "A-001", s.run.s(DAY + "13:52:00"))
    assert (state["closed"], state["open"]) == (True, [])
    actions.close_card(s, "A-001", "confirm", "", "", DAY + "13:53:00")       # A-004 arrived at 13:52:24
    assert last(s)["alerts"] == ["A-004"]
    assert [d["alert"] for d in last(s)["decisions"]] == ["A-004"]            # the closed alert is not asked again
    assert [d[0] for d in decisions(s)] == ["A-001", "A-004"]
    state = actions.card_state(s.model(), s.events(), "A-001", s.run.s(DAY + "13:54:31"))
    assert (state["closed"], state["open"], state["standing"]) == (False, ["A-006"], "explained")


def test_an_acknowledge_from_before_a_close_does_not_carry_over(settings):
    s = session_at(settings, "13:50:30")
    s.append("acknowledged", DAY + "13:50:30", card="A-001")
    actions.close_card(s, "A-001", "confirm", "", "", DAY + "13:51:00")
    state = actions.card_state(s.model(), s.events(), "A-001", s.run.s(DAY + "13:52:30"))
    assert (state["open"], state["acknowledged"]) == (["A-004"], False)


def test_a_confirmed_explanation_dismisses_an_alert_the_copy_still_holds_as_escalated(settings):
    """It cannot happen while the update rows are written, but the mapping must not depend on that."""
    run = run_of(settings)
    s = session_at(settings, "13:59:55", rules=[rule(run)])
    updates = s.copy / "updates.jsonl"
    kept = [line for line in updates.read_text().splitlines() if '"by_screen"' not in line or '"A-003"' not in line]
    updates.write_text("\n".join(kept) + "\n")
    assert {a["id"]: a for a in AlertStore(s.copy).all()}["A-003"]["verdict"] == "escalate"
    actions.close_card(s, "A-003", "confirm", "", "", DAY + "13:59:55")
    assert decisions(s) == [("A-003", "dismiss", "Explanation confirmed")]


def test_an_alert_decided_outside_the_screen_is_reported_not_decided_again(settings):
    s = session_at(settings, "13:59:55")
    review.decide(s.copy, "A-005", "approve", "", "Somebody else")
    actions.close_card(s, "A-002", "real", SENT, "", DAY + "13:59:55")
    assert [d["decision"] for d in last(s)["decisions"]] == ["approve", None]
    assert last(s)["decisions"][1] == {"alert": "A-005", "decision": None, "why": "already decided (approve)"}


# --- the card's state, as the server reads it ---------------------------------------------------------------
def test_card_state_follows_the_rules_of_the_state_function(settings):
    s = session_at(settings, "13:59:50")
    model, at = s.model(), lambda clock: s.run.s(DAY + clock)
    assert actions.card_state(model, s.events(), "A-009", at("13:59:41"))["arrived"] == []
    state = actions.card_state(model, s.events(), "A-009", at("13:59:50"))
    assert (state["arrived"], state["open"], state["pending"], state["standing"], state["acknowledged"], state["closed"]) == \
        (["A-009"], ["A-009"], [], "medium", False, False)
    assert actions.card_state(model, s.events(), "A-002", at("13:51:30"))["standing"] == "checking"
    assert actions.card_state(model, s.events(), "A-002", at("13:53:05"))["pending"] == ["A-005"]
    assert actions.card_state(model, s.events(), "A-001", at("13:59:50"))["standing"] == "explained"
    s.append("acknowledged", DAY + "13:59:50", card="A-009")
    assert actions.card_state(s.model(), s.events(), "A-009", at("13:59:55"))["acknowledged"] is True
    actions.close_card(s, "A-001", "not_right", "Not booked", "", DAY + "13:59:52")
    state = actions.card_state(s.model(), s.events(), "A-001", at("13:59:55"))
    assert (state["standing"], state["reopened"]) == ("high", True)


def test_an_acknowledged_pre_alert_that_the_agent_then_explains_is_in_the_first_bay_again(settings):
    """Every explained alert is in the first bay until a person answers it (acceptance check 8)."""
    run = run_of(settings)
    s = session_at(settings)
    r1 = next(r for r in s.events()[0]["rules"] if r["id"] == "R-001")
    s.append("rule_switched_off", run.iso(0), rule_id="R-001", name=r1["name"])   # so the agent explains A-001
    s.advance(DAY + "13:50:12")
    actions.check_acknowledge(s, "A-001", DAY + "13:50:12")                        # a pre-alert may be acknowledged
    s.append("acknowledged", DAY + "13:50:12", card="A-001")
    at = lambda clock: s.run.s(DAY + clock)                                        # noqa: E731
    during = actions.card_state(s.model(), s.events(), "A-001", at("13:50:14"))
    assert (during["standing"], during["acknowledged"]) == ("checking", True)
    after = actions.card_state(s.model(), s.events(), "A-001", at("13:59:55"))
    assert (after["standing"], after["acknowledged"]) == ("explained", False)
    actions.close_card(s, "A-001", "confirm", "", "", DAY + "13:59:55")            # and a person still answers it
    # a pre-alert that becomes High keeps its acknowledge
    s2 = session_at(dataclass_with(settings, "second"), "13:51:30")
    s2.append("acknowledged", DAY + "13:51:30", card="A-002")
    kept = actions.card_state(s2.model(), s2.events(), "A-002", s2.run.s(DAY + "13:59:55"))
    assert (kept["standing"], kept["acknowledged"]) == ("high", True)


def dataclass_with(settings, name: str):
    import dataclasses
    return dataclasses.replace(settings, data_dir=settings.data_dir / name)


def test_a_decide_that_fails_part_way_is_written_down_and_the_card_is_closed(settings, monkeypatch):
    s = session_at(settings, "13:59:55")
    real = review.decide

    def flaky(run_dir, ref, *args, **kwargs):
        if ref == "A-005":
            raise RuntimeError("disk full")
        return real(run_dir, ref, *args, **kwargs)

    monkeypatch.setattr(actions.review, "decide", flaky)
    actions.close_card(s, "A-002", "real", SENT, "", DAY + "13:59:55")
    assert (last(s)["type"], last(s)["alerts"]) == ("closed", ["A-002", "A-005"])
    assert [d["decision"] for d in last(s)["decisions"]] == ["approve", None]
    assert "disk full" in last(s)["decisions"][1]["why"]
    assert decisions(s) == [("A-002", "approve", SENT)]          # what was decided is what the line says


def test_acknowledging_is_not_a_decision(settings):
    s = session_at(settings, "13:59:50")
    s.append("acknowledged", DAY + "13:59:50", card="A-009")
    assert audit.read(s.copy) == audit.read(s.run.config.folder)   # nothing was decided
    assert not (s.copy / "decisions.jsonl").exists()


# --- the recorded run is never changed -----------------------------------------------------------------------
def test_the_recorded_run_folder_is_the_same_after_decisions(settings):
    run = run_of(settings)
    before = hashes(run.config.folder)
    s = session_at(settings, "13:59:55", rules=[rule(run)])
    actions.close_card(s, "A-001", "confirm", "", "", DAY + "13:59:55")
    actions.close_card(s, "A-002", "real", SENT, "", DAY + "13:59:56")
    actions.close_card(s, "A-003", "not_right", "Not open today", "", DAY + "13:59:57")
    assert hashes(run.config.folder) == before
    assert json.dumps(s.events())                                # every line is plain JSON


# --- acknowledge, and the routes ---------------------------------------------------------------------------
def test_acknowledge_is_refused_where_it_means_nothing(settings):
    s = session_at(settings, "13:59:50")
    actions.check_acknowledge(s, "A-009", DAY + "13:59:50")          # a sent alert: fine
    actions.check_acknowledge(s, "A-002", DAY + "13:59:50")
    with pytest.raises(Refused) as err:
        actions.check_acknowledge(s, "A-001", DAY + "13:59:50")
    assert (err.value.sentence, err.value.status) == ("A-001 is explained by records: confirm it, or say it is not right.", 409)
    s.append("acknowledged", DAY + "13:59:50", card="A-009")
    with pytest.raises(Refused) as err:
        actions.check_acknowledge(s, "A-009", DAY + "13:59:51")
    assert err.value.sentence == "A-009 is already acknowledged."
    actions.close_card(s, "A-009", "real", SENT, "", DAY + "13:59:52")
    with pytest.raises(Refused) as err:
        actions.check_acknowledge(s, "A-009", DAY + "13:59:53")
    assert err.value.sentence == "A-009 is already closed."


def test_a_pre_alert_being_checked_can_be_acknowledged(settings):
    s = session_at(settings, "13:51:30")
    actions.check_acknowledge(s, "A-002", DAY + "13:51:30")


def start(client, clock: str) -> None:
    assert client.post("/api/session/start", json={"run": BASE, "name": NAME}).status_code == 200
    assert client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + clock}).status_code == 200


def test_the_close_route_answers_with_the_new_lines(client):
    start(client, "14:00:40")
    answer = client.post("/api/cards/A-009/close", json={"run": BASE, "what": "real", "reason": SENT, "note": "",
                                                         "replay_time": DAY + "14:00:40"})
    assert answer.status_code == 200
    body = answer.json()
    assert body["front"] == DAY + "14:00:40" and body["report"] is None
    assert [(e["type"], e["card"], e["what"]) for e in body["events"]] == [("closed", "A-009", "real")]
    again = client.post("/api/cards/A-009/close", json={"run": BASE, "what": "real", "reason": SENT,
                                                        "replay_time": DAY + "14:00:41"})
    assert (again.status_code, again.json()) == (409, {"error": "A-009 is already closed."})


def test_the_close_route_names_what_is_missing_or_wrong(client):
    start(client, "14:00:40")
    assert client.post("/api/cards/A-009/close", json={"run": BASE, "reason": SENT, "replay_time": DAY + "14:00:40"}).json() == \
        {"error": "The request lacks the field what."}
    answer = client.post("/api/cards/A-009/close", json={"run": BASE, "what": "real", "replay_time": DAY + "14:00:40"})
    assert (answer.status_code, answer.json()) == (400, {"error": "Choose a reason to close this alert."})
    answer = client.post("/api/cards/A-099/close", json={"run": BASE, "what": "real", "reason": SENT, "replay_time": DAY + "14:00:40"})
    assert (answer.status_code, answer.json()) == (404, {"error": "There is no card A-099 in this run."})


def test_the_events_route_refuses_an_acknowledge_of_an_explained_card(client):
    start(client, "13:59:55")
    answer = client.post("/api/events", json={"run": BASE, "type": "acknowledged", "card": "A-001", "replay_time": DAY + "13:59:55"})
    assert (answer.status_code, answer.json()) == (409, {"error": "A-001 is explained by records: confirm it, or say it is not right."})
    assert client.post("/api/events", json={"run": BASE, "type": "opened", "card": "A-001", "replay_time": DAY + "13:59:55"}).status_code == 200


def test_the_settings_give_the_reasons_to_the_browser(client):
    body = client.get("/api/settings").json()
    assert body["reasons"] == {
        "real": ["Guard sent, handled on site", "Emergency services called", "Passed to the supervisor", "Other, see the note"],
        "false_alarm": ["Checked: nothing there", "Checked: authorised person or owner", "Camera mistake", "Other, see the note"]}
    assert body["reason_other"] == "Other, see the note"
