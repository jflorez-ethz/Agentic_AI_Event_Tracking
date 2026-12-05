"""Rules on the replay (brief, section 5.5): an alert meets the rules that were active when it arrived."""
from __future__ import annotations

from screen.server.rules import RuleBook, rules_over_time

from .helpers import DAY, ZONE_KINDS, alert, clock, model_of, rule, run_of, start, starter, switched_off, switched_on


def test_the_starter_rules_explain_the_three_hall_alerts(settings):
    m = model_of(settings)
    assert [(a, alert(m, a)["path"], alert(m, a)["rule"]["id"]) for a in ("A-001", "A-004", "A-006")] == \
        [("A-001", "rule", "R-001"), ("A-004", "rule", "R-001"), ("A-006", "rule", "R-001")]
    assert [clock(m, alert(m, a)["resolved_at"]) for a in ("A-001", "A-004", "A-006")] == ["13:50:11", "13:52:24", "13:54:31"]
    assert all(alert(m, a)["rule"] is None for a in ("A-002", "A-003", "A-005", "A-007", "A-008", "A-009", "A-010", "A-011"))


def test_r004_from_the_start_explains_both_car_park_alerts_at_the_cameras_time(settings):
    run = run_of(settings)
    m = model_of(settings, events=[start(run, starter(run) + [rule(run)])])
    a3, a7 = alert(m, "A-003"), alert(m, "A-007")
    assert (a3["path"], a3["standing"], a3["rule"]["id"], clock(m, a3["resolved_at"])) == ("rule", "explained", "R-004", "13:51:32")
    assert (a7["path"], a7["standing"], a7["rule"]["id"], clock(m, a7["resolved_at"])) == ("rule", "explained", "R-004", "13:54:43")
    assert a3["rule"]["words"] == "The car park is open on Sunday from 13:00 to 15:00."
    assert a3["rule"]["cited"] == "Time: first seen Sunday 13:51:20, inside the window on Sunday, from 13:00 to 15:00."
    assert a3["agent"] is None and a3["video"] is None       # the agent's recorded findings are not shown


def test_a_rule_switched_on_mid_run_changes_only_later_alerts(settings):
    run = run_of(settings)
    r4 = rule(run)
    m = model_of(settings, events=[start(run, starter(run)), switched_on(r4, "13:53:00")])
    assert (alert(m, "A-003")["path"], alert(m, "A-003")["standing"]) == ("agent", "high")   # arrived 13:51:32
    assert (alert(m, "A-007")["path"], alert(m, "A-007")["rule"]["id"]) == ("rule", "R-004")  # arrived 13:54:43


def test_a_change_at_the_cameras_own_second_does_not_reach_that_alert(settings):
    run = run_of(settings)
    m = model_of(settings, events=[start(run, starter(run)), switched_on(rule(run), "13:54:43")])
    assert alert(m, "A-007")["path"] == "agent"
    m = model_of(settings, events=[start(run, starter(run)), switched_on(rule(run), "13:54:42")])
    assert alert(m, "A-007")["path"] == "rule"


def test_a_rule_switched_off_stops_applying_to_later_alerts(settings):
    run = run_of(settings)
    r1 = next(r for r in starter(run) if r["id"] == "R-001")
    m = model_of(settings, events=[start(run, starter(run)), switched_off(r1, "13:51:00")])
    assert alert(m, "A-001")["path"] == "rule"
    assert [(alert(m, a)["path"], alert(m, a)["standing"]) for a in ("A-004", "A-006")] == [("agent", "explained")] * 2


def test_rules_over_time_reads_the_session_lines(settings):
    run = run_of(settings)
    r4 = rule(run)
    events = [start(run, starter(run)), switched_on(r4, "13:53:00"),
              {"type": "rule_dropped", "replay_time": DAY + "13:56:00", "rule_id": "R-004", "name": r4["name"]},
              {"type": "rules_reset", "replay_time": DAY + "13:58:00", "rules": [{"id": "R-004", "name": r4["name"], "rule": r4}]},
              {"type": "opened", "replay_time": DAY + "13:58:30", "card": "A-001"}]
    assert [(when, sorted(rules)) for when, rules in rules_over_time(events)] == [
        (None, []), (None, ["R-001", "R-002", "R-003"]), (DAY + "13:53:00", ["R-001", "R-002", "R-003", "R-004"]),
        (DAY + "13:56:00", ["R-001", "R-002", "R-003"]), (DAY + "13:58:00", ["R-004"])]
    book = RuleBook(run, events)
    assert sorted(r["id"] for r in book.active_at(DAY + "13:53:00")) == ["R-001", "R-002", "R-003"]
    assert sorted(r["id"] for r in book.active_at(DAY + "13:53:01")) == ["R-001", "R-002", "R-003", "R-004"]
    assert [r["id"] for r in book.active_at(DAY + "13:59:00")] == ["R-004"]


def test_always_alert_wins_over_an_explanation(settings):
    run = run_of(settings)
    always = rule(run, id="R-009", name="Hall: always tell the guard", then="always_alert", areas=None,
                  cameras=["CAM-03"], when=None, words=None)
    m = model_of(settings, events=[start(run, starter(run) + [always])])
    a1 = alert(m, "A-001")
    assert (a1["path"], a1["standing"], a1["rule"], clock(m, a1["resolved_at"])) == ("shown", "high", None, "13:50:11")
    assert a1["marks"]["always_alert"] == {"id": "R-009", "name": "Hall: always tell the guard"}


def test_a_priority_rule_sets_the_mark_and_never_goes_below_the_floor(settings):
    run = run_of(settings)
    medium = rule(run, id="R-010", name="Drop-off loop: medium", then="priority", priority="medium", areas=None,
                  cameras=["CAM-01"], when=None, words=None)
    m = model_of(settings, events=[start(run, starter(run) + [medium])])
    assert alert(m, "A-002")["standing"] == "medium"
    assert alert(m, "A-002")["marks"]["priority"] == {"id": "R-010", "from": "high", "to": "medium"}
    # a rule that would lower a fall is refused by check_rule; even written by hand, it changes nothing
    low = {**medium, "id": "R-011", "cameras": ["CAM-04"], "kinds": ["person_down"], "priority": "low"}
    m = model_of(settings, events=[start(run, starter(run) + [low])])
    assert alert(m, "A-008")["standing"] == "high" and alert(m, "A-010")["standing"] == "high"


def test_an_instruction_is_carried_and_a_video_question_is_only_noted(settings):
    run = run_of(settings)
    say = rule(run, id="R-012", name="Staff room: check the chair", then="instruction", areas=None, cameras=["CAM-04"],
               kinds=["person_down"], when=None, words=None, instruction="Check the chair by the window first.")
    look = rule(run, id="R-013", name="Car park: a vehicle", look="Is the moving object a vehicle?")
    m = model_of(settings, events=[start(run, starter(run) + [say, look])])
    assert alert(m, "A-008")["marks"]["instruction"] == {"id": "R-012", "text": "Check the chair by the window first."}
    a3 = alert(m, "A-003")
    assert a3["marks"]["look"] == {"id": "R-013", "name": "Car park: a vehicle"}
    assert (a3["path"], a3["standing"], clock(m, a3["resolved_at"])) == ("agent", "high", "13:51:43")  # as recorded


def test_no_rule_set_changes_the_number_of_cards(settings):
    run = run_of(settings)
    explain_all = rule(run, id="R-020", name="Everywhere", areas=["Car park", "Drop-off loop", "Hall", "Stairwell door"],
                       when={"days": [], "from": "00:00", "to": "24:00"})
    for rules in ([], starter(run), starter(run) + [rule(run)], [explain_all]):
        m = model_of(settings, events=[start(run, rules)])
        assert len(m["cards"]) == 8 and sum(len(c["alerts"]) for c in m["cards"]) == 11
    m = model_of(settings, events=[start(run, [explain_all])])
    assert {alert(m, a)["standing"] for a in ("A-008", "A-009", "A-010")} == {"high", "medium"}  # never explained


def test_a_run_without_site_records_ignores_rules(settings):
    from .helpers import NEVER_SEEN
    run = run_of(settings, NEVER_SEEN)
    m = model_of(settings, NEVER_SEEN, events=[{"type": "session_start", "replay_time": run.iso(0), "rules": []}])
    assert all(a["rule"] is None for c in m["cards"] for a in c["alerts"]) and ZONE_KINDS
