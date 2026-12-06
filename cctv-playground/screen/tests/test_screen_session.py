"""The session: a working copy of the run, an append-only log, the name on shift and the front (step 5)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from .helpers import BASE, NEVER_SEEN, run_of

NAME = "Guard on duty"
DAY, DAY2 = "2018-03-11T", "2026-01-01T"


def folder_of(settings, run_id: str = BASE) -> Path:
    return settings.data_dir / "sessions" / run_id


def log_of(settings, run_id: str = BASE) -> list[dict]:
    path = folder_of(settings, run_id) / "session.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def start(client, run: str = BASE, name: str = NAME):
    return client.post("/api/session/start", json={"run": run, "name": name})


def front(client, at: str, run: str = BASE):
    return client.post("/api/session/front", json={"run": run, "replay_time": at})


def event(client, kind: str, card: str, at: str, run: str = BASE):
    return client.post("/api/events", json={"run": run, "type": kind, "card": card, "replay_time": at})


def hashes(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}


def end_of(settings, run_id: str = BASE) -> str:
    run = run_of(settings, run_id)
    return run.iso(run.duration_s)


def displayed(settings, run_id: str = BASE) -> dict[str, str]:
    return {line["card"]: line["replay_time"] for line in log_of(settings, run_id) if line["type"] == "displayed"}


def test_starting_copies_the_run_and_writes_the_first_line(client, settings):
    run = run_of(settings)
    answer = start(client)
    assert answer.status_code == 200
    body = answer.json()
    assert (body["started"], body["on_shift"], body["front"]) == (True, NAME, run.iso(0))
    copy = folder_of(settings) / "run"
    for source in run.config.folder.rglob("*"):
        if source.is_file():
            assert (copy / source.relative_to(run.config.folder)).read_bytes() == source.read_bytes()
    lines = log_of(settings)
    assert len(lines) == 1
    first = lines[0]
    assert (first["type"], first["by"], first["run"], first["replay_time"]) == ("session_start", NAME, BASE, run.iso(0))
    assert first["wall_time"]
    assert [r["id"] for r in first["rules"]] == ["R-001", "R-002", "R-003"]
    for r in first["rules"]:
        assert r["name"] and r["rule"]["id"] == r["id"] and r["rule"]["status"] == "active" and r["rule"]["words"]
    again = client.get("/api/session").json()
    assert (again["started"], again["on_shift"], again["front"]) == (True, NAME, run.iso(0))
    assert [e["type"] for e in again["events"]] == ["session_start"]


def test_a_run_without_site_records_starts_with_no_rules(client, settings):
    assert start(client, NEVER_SEEN).status_code == 200
    assert log_of(settings, NEVER_SEEN)[0]["rules"] == []


@pytest.mark.parametrize("name", ["", "   ", "x" * 81])
def test_a_bad_name_is_refused(client, settings, name):
    answer = start(client, name=name)
    assert answer.status_code == 400
    assert answer.json() == {"error": "Give a name of 1 to 80 characters to start the shift."}
    assert not folder_of(settings).exists()


def test_the_name_is_stripped_and_80_characters_are_allowed(client):
    assert start(client, name="  " + "y" * 80 + "  ").json()["on_shift"] == "y" * 80


def test_a_second_start_is_a_409(client, settings):
    start(client)
    answer = start(client, name="Someone else")
    assert answer.status_code == 409 and answer.json() == {"error": "This session has already started."}
    assert client.get("/api/session").json()["on_shift"] == NAME
    assert len(log_of(settings)) == 1


@pytest.mark.parametrize("run_id,day", [(BASE, DAY), (NEVER_SEEN, DAY2)])
def test_one_displayed_line_per_card_at_the_time_it_appears(client, settings, run_id, day):
    start(client, run_id)
    run = run_of(settings, run_id)
    answer = front(client, end_of(settings, run_id), run_id)
    assert answer.status_code == 200
    assert [e["type"] for e in answer.json()["events"]] == ["displayed"] * len(run.cards)
    lines = [line for line in log_of(settings, run_id) if line["type"] == "displayed"]
    assert sorted(line["card"] for line in lines) == sorted(r["card"] for r in run.cards)
    assert all(line["by"] is None and line["wall_time"] for line in lines)
    times = {line["card"]: line["replay_time"] for line in lines}
    for row in run.cards:
        first = run.alerts[row["card"]]["candidate"]
        if first["kind"] in ("person_down", "fight", "after_hours_person", "after_hours_activity"):
            expected = first["detected_at"]       # whatever perception.verification says
        elif row["guard_visible"]:
            expected = row["guard_visible"]
        else:                                     # a hint the agent did not confirm
            expected = (datetime.fromisoformat(row["perception_time"]) + timedelta(seconds=row["agent_s"])).isoformat()
        assert times[row["card"]] == expected[:19], row["card"]
    if run_id == BASE:
        assert {c: t[len(day):] for c, t in times.items()} == {
            "A-001": "13:50:11", "A-002": "13:51:23", "A-003": "13:51:32", "A-007": "13:54:43",
            "A-008": "13:56:45", "A-009": "13:59:42", "A-010": "13:59:53", "A-011": "14:02:33"}
    else:
        assert all(t.startswith(day) for t in times.values())


def test_small_steps_give_the_same_lines_as_one_jump(client, settings):
    run = run_of(settings)
    start(client)
    for second in range(0, run.duration_s + 7, 7):
        assert front(client, run.iso(min(second, run.duration_s))).status_code == 200
    stepped = displayed(settings)
    assert len(stepped) == len(run.cards)
    start_lines = len(log_of(settings))
    assert front(client, end_of(settings)).json() == {"front": end_of(settings), "events": []}
    assert len(log_of(settings)) == start_lines
    client.post("/api/session/reset", json={"run": BASE})
    front(client, end_of(settings))
    assert displayed(settings) == stepped


def test_advancing_twice_or_backwards_adds_nothing(client, settings):
    run = run_of(settings)
    start(client)
    first = front(client, DAY + "13:59:55").json()
    assert first["front"] == DAY + "13:59:55" and len(first["events"]) == 7
    count = len(log_of(settings))
    assert front(client, DAY + "13:59:55").json() == {"front": DAY + "13:59:55", "events": []}
    assert front(client, DAY + "13:55:00").json() == {"front": DAY + "13:59:55", "events": []}
    assert front(client, run.iso(0)).json()["events"] == []
    assert len(log_of(settings)) == count
    assert client.get("/api/session").json()["front"] == DAY + "13:59:55"


def test_a_time_is_cut_to_the_second_and_to_the_end_of_the_run(client, settings):
    start(client)
    assert front(client, DAY + "13:50:11.900000").json()["front"] == DAY + "13:50:11"
    assert front(client, "2018-03-12T09:00:00").json()["front"] == end_of(settings)


def test_a_time_that_cannot_be_read_is_refused(client):
    start(client)
    answer = front(client, "tomorrow")
    assert answer.status_code == 400 and answer.json() == {"error": "That is not a time the screen can read."}
    assert event(client, "opened", "A-001", "13:59").status_code == 400


def test_the_front_needs_a_started_shift(client, settings):
    answer = front(client, DAY + "13:59:55")
    assert answer.status_code == 409 and answer.json() == {"error": "Start the shift first."}
    assert not folder_of(settings).exists()
    assert event(client, "opened", "A-001", DAY + "13:59:55").status_code == 409


def test_the_log_only_grows_and_stays_in_replay_order(client, settings):
    start(client)
    path = folder_of(settings) / "session.jsonl"
    steps = [
        lambda: front(client, DAY + "13:52:00"),
        lambda: event(client, "opened", "A-001", DAY + "13:52:30"),
        lambda: event(client, "acknowledged", "A-002", DAY + "13:55:00"),
        lambda: front(client, DAY + "13:54:00"),            # behind the front: nothing
        lambda: event(client, "opened", "A-002", DAY + "13:54:00"),   # refused: nothing
        lambda: front(client, DAY + "13:59:55"),
        lambda: event(client, "opened", "A-009", DAY + "14:03:00"),
        lambda: client.post("/api/session/on-shift", json={"run": BASE, "name": "Second guard", "replay_time": DAY + "14:03:10"}),
        lambda: front(client, end_of(settings)),
    ]
    for step in steps:
        before = path.read_bytes()
        step()
        after = path.read_bytes()
        assert after.startswith(before)
    lines = log_of(settings)
    stamps = [line["replay_time"] for line in lines]
    assert stamps == sorted(stamps)
    assert all(len(s) == 19 for s in stamps)


def test_an_event_before_the_front_is_refused_and_logs_nothing(client, settings):
    start(client)
    front(client, DAY + "13:59:55")
    before = (folder_of(settings) / "session.jsonl").read_bytes()
    answer = event(client, "acknowledged", "A-001", DAY + "13:59:50")
    assert answer.status_code == 409
    assert answer.json() == {"error": "This is before the front (13:59:55). Nothing was logged."}
    assert (folder_of(settings) / "session.jsonl").read_bytes() == before
    assert client.get("/api/session").json()["front"] == DAY + "13:59:55"


def test_opened_is_written_once_per_call_and_acknowledged_carries_the_name(client, settings):
    start(client)
    front(client, DAY + "13:59:55")
    one = event(client, "opened", "A-009", DAY + "13:59:55")
    assert one.status_code == 200 and one.json()["front"] == DAY + "13:59:55"
    assert [(e["type"], e["card"], e["by"], e["replay_time"]) for e in one.json()["events"]] == [("opened", "A-009", NAME, DAY + "13:59:55")]
    event(client, "opened", "A-009", DAY + "13:59:56")
    ack = event(client, "acknowledged", "A-009", DAY + "13:59:57").json()["events"][0]
    assert (ack["type"], ack["card"], ack["by"], ack["replay_time"]) == ("acknowledged", "A-009", NAME, DAY + "13:59:57")
    assert ack["wall_time"]
    assert [line["type"] for line in log_of(settings)[-3:]] == ["opened", "opened", "acknowledged"]
    assert [line["replay_time"] for line in log_of(settings) if line["type"] == "opened"] == [DAY + "13:59:55", DAY + "13:59:56"]
    assert [e["type"] for e in client.get("/api/session").json()["events"]].count("opened") == 2


def test_an_event_ahead_of_the_front_writes_the_due_lines_first(client, settings):
    start(client)
    front(client, DAY + "13:59:55")
    answer = event(client, "opened", "A-009", DAY + "14:02:40").json()
    assert [(e["type"], e.get("card")) for e in answer["events"]] == [("displayed", "A-011"), ("opened", "A-009")]
    assert answer["front"] == DAY + "14:02:40"
    assert [e["replay_time"] for e in answer["events"]] == [DAY + "14:02:33", DAY + "14:02:40"]


def test_a_displayed_line_is_not_written_twice(client, settings):
    start(client)
    event(client, "opened", "A-001", DAY + "13:50:30")
    event(client, "opened", "A-001", DAY + "13:50:40")
    assert [line["card"] for line in log_of(settings) if line["type"] == "displayed"] == ["A-001"]


def test_unknown_things_are_plain_errors(client, settings):
    start(client)
    front(client, DAY + "13:59:55")
    lines = len(log_of(settings))
    unknown = event(client, "opened", "A-999", DAY + "13:59:55")
    assert unknown.status_code == 404 and unknown.json() == {"error": "There is no card A-999 in this run."}
    early = event(client, "opened", "A-011", DAY + "13:59:55")
    assert early.status_code == 409 and early.json() == {"error": "A-011 is not on the screen yet at 13:59:55."}
    for kind in ("displayed", "closed", "nonsense"):
        wrong = event(client, kind, "A-001", DAY + "13:59:55")
        assert wrong.status_code == 400 and wrong.json() == {"error": "The screen logs only opened and acknowledged here."}
    nowhere = event(client, "opened", "A-001", DAY + "13:59:55", run="nope")
    assert nowhere.status_code == 404 and nowhere.json() == {"error": "There is no run nope in the settings file."}
    assert len(log_of(settings)) == lines


def test_a_card_of_another_run_is_not_known(client):
    start(client)
    assert event(client, "opened", "A-019", DAY + "13:59:55").status_code == 404


def test_a_body_that_is_wrong_is_a_400_naming_the_field(client, settings):
    start(client)
    cases = [
        ("/api/session/start", {"run": BASE}, "name"),
        ("/api/session/start", {"name": NAME}, "run"),
        ("/api/session/front", {"run": BASE}, "replay_time"),
        ("/api/session/on-shift", {"run": BASE, "replay_time": DAY + "13:59:55"}, "name"),
        ("/api/session/on-shift", {"run": BASE, "name": "X"}, "replay_time"),
        ("/api/events", {"run": BASE, "card": "A-001", "replay_time": DAY + "13:59:55"}, "type"),
        ("/api/events", {"run": BASE, "type": "opened", "replay_time": DAY + "13:59:55"}, "card"),
        ("/api/events", {"run": BASE, "type": "opened", "card": "A-001"}, "replay_time"),
        ("/api/session/reset", {}, "run"),
    ]
    for path, body, field in cases:
        answer = client.post(path, json=body)
        assert answer.status_code == 400, (path, body)
        assert field in answer.json()["error"] and list(answer.json()) == ["error"], (path, body)
    for text in ("[]", "7", "null", "not json"):
        answer = client.post("/api/events", content=text, headers={"content-type": "application/json"})
        assert answer.status_code == 400 and list(answer.json()) == ["error"], text
    answer = client.post("/api/session/front", json={"run": BASE, "replay_time": 12})
    assert answer.status_code == 400 and "replay_time" in answer.json()["error"]
    assert len(log_of(settings)) == 1


def test_the_name_on_shift_changes_and_later_lines_carry_it(client, settings):
    start(client)
    front(client, DAY + "13:59:55")
    answer = client.post("/api/session/on-shift", json={"run": BASE, "name": " Second guard ", "replay_time": DAY + "13:59:56"})
    assert answer.status_code == 200
    body = answer.json()
    assert (body["on_shift"], body["front"]) == ("Second guard", DAY + "13:59:56")
    assert [(e["type"], e["name"], e["was"], e["by"], e["replay_time"]) for e in body["events"]] == [
        ("on_shift_changed", "Second guard", NAME, "Second guard", DAY + "13:59:56")]
    ack = event(client, "acknowledged", "A-009", DAY + "13:59:57").json()["events"][0]  # a sent alert
    assert ack["by"] == "Second guard"
    assert client.get("/api/session").json()["on_shift"] == "Second guard"
    bad = client.post("/api/session/on-shift", json={"run": BASE, "name": "", "replay_time": DAY + "13:59:58"})
    assert bad.status_code == 400 and bad.json() == {"error": "Give a name of 1 to 80 characters to start the shift."}
    behind = client.post("/api/session/on-shift", json={"run": BASE, "name": "Third", "replay_time": DAY + "13:50:00"})
    assert behind.status_code == 409 and behind.json() == {"error": "This is before the front (13:59:57). Nothing was logged."}
    assert client.get("/api/session").json()["on_shift"] == "Second guard"


def test_reset_makes_a_new_session_and_leaves_the_other_run_alone(client, settings):
    start(client)
    start(client, NEVER_SEEN, "Other guard")
    front(client, DAY + "13:59:55")
    front(client, DAY2 + "12:02:00", NEVER_SEEN)
    event(client, "acknowledged", "A-009", DAY + "13:59:55")
    (folder_of(settings) / "run" / "stray.txt").write_text("left over")
    other = (folder_of(settings, NEVER_SEEN) / "session.jsonl").read_bytes()
    answer = client.post("/api/session/reset", json={"run": BASE})
    assert answer.status_code == 200
    body = answer.json()
    assert (body["started"], body["on_shift"], body["front"]) == (True, NAME, run_of(settings).iso(0))
    assert [e["type"] for e in body["events"]] == ["session_start"]
    assert [line["type"] for line in log_of(settings)] == ["session_start"]
    assert not (folder_of(settings) / "run" / "stray.txt").exists()
    assert (folder_of(settings) / "run" / "alerts.jsonl").is_file()
    assert (folder_of(settings, NEVER_SEEN) / "session.jsonl").read_bytes() == other
    assert client.get("/api/session", params={"run": NEVER_SEEN}).json()["on_shift"] == "Other guard"


def test_a_reset_gives_a_fresh_copy_without_the_decision_written_before_it(client, settings):
    from agentlab import audit
    start(client)
    front(client, DAY + "14:00:40")
    event(client, "acknowledged", "A-009", DAY + "14:00:40")
    closed = client.post("/api/cards/A-009/close", json={"run": BASE, "what": "real", "reason": "Guard sent, handled on site",
                                                         "note": "", "replay_time": DAY + "14:00:41"})
    assert closed.status_code == 200
    copy = folder_of(settings) / "run"
    assert [e["decision"] for e in audit.read(copy) if e["type"] == "decision"] == ["approve"]
    client.post("/api/session/reset", json={"run": BASE})
    assert [e for e in audit.read(copy) if e["type"] == "decision"] == []          # the decision is gone with the old copy
    assert [e["type"] for e in log_of(settings)] == ["session_start"]
    front(client, DAY + "14:00:40")
    event(client, "acknowledged", "A-009", DAY + "14:00:40")
    again = client.post("/api/cards/A-009/close", json={"run": BASE, "what": "false_alarm", "reason": "Checked: nothing there",
                                                        "note": "", "replay_time": DAY + "14:00:41"})
    assert again.status_code == 200                                                # a card closed before the reset can be closed again


def test_reset_with_a_name_and_reset_with_nothing_to_reset(client, settings):
    assert client.post("/api/session/reset", json={"run": BASE}).json()["started"] is False   # nothing to keep
    assert not folder_of(settings).exists()
    start(client)
    named = client.post("/api/session/reset", json={"run": BASE, "name": "Night guard"}).json()
    assert (named["started"], named["on_shift"]) == (True, "Night guard")
    assert log_of(settings)[0]["by"] == "Night guard"
    refused = client.post("/api/session/reset", json={"run": BASE, "name": "  "})
    assert refused.status_code == 400
    assert client.get("/api/session").json()["on_shift"] == "Night guard"     # a refused reset keeps the session


def test_reset_with_a_null_name_leaves_the_session_not_started(client, settings):
    """The way a test (or a person's script) gets back to the name prompt: the name is null, not left out."""
    start(client)
    front(client, DAY + "13:59:55")
    answer = client.post("/api/session/reset", json={"run": BASE, "name": None}).json()
    assert (answer["started"], answer["on_shift"], answer["front"], answer["events"]) == (False, None, None, [])
    assert not folder_of(settings).exists()
    assert len(answer["model"]["cards"]) == 8
    assert start(client, name="Next guard").status_code == 200


def test_reset_of_a_session_without_a_name_is_not_started(client, settings):
    start(client)
    (folder_of(settings) / "state.json").write_text("{}")      # a session that lost its name
    answer = client.post("/api/session/reset", json={"run": BASE}).json()
    assert (answer["started"], answer["on_shift"], answer["front"], answer["events"]) == (False, None, None, [])
    assert not folder_of(settings).exists()


def test_the_recorded_run_is_never_written(client, settings):
    run = run_of(settings)
    before = hashes(run.config.folder)
    start(client)
    front(client, DAY + "13:59:55")
    event(client, "opened", "A-009", DAY + "13:59:56")
    event(client, "acknowledged", "A-009", DAY + "13:59:57")
    client.post("/api/session/on-shift", json={"run": BASE, "name": "Second guard", "replay_time": DAY + "13:59:58"})
    front(client, end_of(settings))
    client.post("/api/session/reset", json={"run": BASE})
    start_other = client.post("/api/session/reset", json={"run": NEVER_SEEN, "name": "x"})
    assert start_other.status_code == 200
    assert hashes(run.config.folder) == before
    # everything written is under the data folder
    assert (folder_of(settings) / "session.jsonl").is_file()


def test_the_answers_hold_no_path(client, settings):
    texts = [start(client).text, front(client, DAY + "13:59:55").text,
             event(client, "opened", "A-009", DAY + "13:59:56").text,
             client.post("/api/session/on-shift", json={"run": BASE, "name": "B", "replay_time": DAY + "13:59:57"}).text,
             event(client, "opened", "A-999", DAY + "13:59:58").text,
             client.post("/api/session/reset", json={"run": BASE}).text,
             client.get("/api/session").text]
    for text in texts:
        assert str(settings.root) not in text and str(settings.data_dir) not in text and "/Users/" not in text


def test_the_model_of_a_started_session_is_built_from_its_lines(client, settings):
    start(client)
    model = client.get("/api/session").json()["model"]
    assert len(model["cards"]) == 8
    explained = [a["id"] for c in model["cards"] for a in c["alerts"] if a["rule"]]
    assert explained == ["A-001", "A-004", "A-006"]


def test_every_line_has_its_four_keys_first(client, settings):
    start(client)
    front(client, DAY + "13:59:55")
    event(client, "opened", "A-009", DAY + "13:59:55")
    for line in log_of(settings):
        assert list(line)[:4] == ["type", "replay_time", "wall_time", "by"]
        datetime.fromisoformat(line["wall_time"])


# ---- the second run (step 12) -----------------------------------------------------------------------------------
def test_two_runs_have_their_own_folders_logs_names_and_fronts(client, settings):
    start(client, BASE, "First guard")
    start(client, NEVER_SEEN, "Second guard")
    assert folder_of(settings) != folder_of(settings, NEVER_SEEN)
    assert (folder_of(settings) / "session.jsonl").is_file() and (folder_of(settings, NEVER_SEEN) / "session.jsonl").is_file()
    front(client, DAY + "13:59:55")
    front(client, DAY2 + "12:03:30", NEVER_SEEN)
    one = client.get("/api/session", params={"run": BASE}).json()
    two = client.get("/api/session", params={"run": NEVER_SEEN}).json()
    assert (one["on_shift"], one["front"]) == ("First guard", DAY + "13:59:55")
    assert (two["on_shift"], two["front"]) == ("Second guard", DAY2 + "12:03:30")
    assert {line["run"] for line in log_of(settings) if "run" in line} == {BASE}
    assert {line["run"] for line in log_of(settings, NEVER_SEEN) if "run" in line} == {NEVER_SEEN}
    assert {line["by"] for line in log_of(settings) if line["by"]} == {"First guard"}
    assert {line["by"] for line in log_of(settings, NEVER_SEEN) if line["by"]} == {"Second guard"}


def test_a_start_an_event_and_a_reset_in_one_run_leave_the_other_run_as_it_was(client, settings):
    start(client, NEVER_SEEN, "Second guard")
    front(client, DAY2 + "12:03:30", NEVER_SEEN)
    kept = hashes(folder_of(settings, NEVER_SEEN))
    assert start(client, BASE, "First guard").status_code == 200
    assert hashes(folder_of(settings, NEVER_SEEN)) == kept
    front(client, DAY + "13:59:55")
    assert event(client, "acknowledged", "A-009", DAY + "13:59:55").status_code == 200
    assert hashes(folder_of(settings, NEVER_SEEN)) == kept
    assert client.post("/api/session/reset", json={"run": BASE}).status_code == 200
    assert hashes(folder_of(settings, NEVER_SEEN)) == kept
    assert client.get("/api/session", params={"run": NEVER_SEEN}).json()["on_shift"] == "Second guard"


def test_the_settings_of_one_run_list_one_run(settings):
    import dataclasses
    from fastapi.testclient import TestClient
    from screen.server.app import create_app
    one = dataclasses.replace(settings, runs=settings.runs[:1])
    runs = TestClient(create_app(one)).get("/api/settings").json()["runs"]
    assert [r["id"] for r in runs] == [BASE]
    assert (runs[0]["name"], runs[0]["cameras"], runs[0]["cards"], runs[0]["minutes"], runs[0]["rules_on"]) == ("Demo site (real clips)", 7, 8, 14, True)


def test_the_never_seen_run_has_site_rules_off_and_every_changing_rule_route_is_a_409(client, settings):
    start(client, NEVER_SEEN)
    got = client.get("/api/rules", params={"run": NEVER_SEEN})
    assert got.status_code == 200 and got.json()["rules_on"] is False and got.json()["rules"] == [] and got.json()["why_off"]
    before = hashes(folder_of(settings, NEVER_SEEN))
    at = DAY2 + "12:03:30"
    rule = {"name": "Car park: quiet", "status": "draft", "then": "explain", "kinds": ["after_hours_person"], "areas": ["Car park"],
            "when": {"days": ["sun"], "from": "13:00", "to": "15:00"}, "words": "The car park is open.", "source": "user"}
    calls = [
        client.post("/api/rules/check", json={"run": NEVER_SEEN, "rule": rule}),
        client.post("/api/rules/test", json={"run": NEVER_SEEN, "rule": rule}),
        client.post("/api/rules/save", json={"run": NEVER_SEEN, "rule": rule, "replay_time": at}),
        client.post("/api/rules/suggest", json={"run": NEVER_SEEN, "card": "A-003", "replay_time": at}),
        client.delete("/api/rules/R-001", params={"run": NEVER_SEEN, "replay_time": at}, headers={"content-type": "application/json"}),
        client.post("/api/rules/reset", json={"run": NEVER_SEEN, "replay_time": at}),
        client.post("/api/rules/wish", json={"run": NEVER_SEEN, "text": "Detect smoke", "needs": "perception"}),
    ]
    assert [c.status_code for c in calls] == [409] * len(calls)
    assert all(c.json()["error"].startswith("Site rules are off for this run.") for c in calls)
    assert hashes(folder_of(settings, NEVER_SEEN)) == before


def test_a_name_with_a_line_break_or_a_control_character_is_refused(client):
    for name in ("Guard\non duty", "Guard\x07", "Guard\u2028on duty"):
        answer = client.post("/api/session/start", json={"run": BASE, "name": name})
        assert (answer.status_code, answer.json()) == (400, {"error": "A name is one line of plain text, 1 to 80 characters."})
    assert client.get("/api/session", params={"run": BASE}).json()["started"] is False
