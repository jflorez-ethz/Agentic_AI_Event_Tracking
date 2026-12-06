"""The acceptance checks of the guard screen that only the server can answer (brief, section 10).

Check 18: no answer holds the key or a path. Check 16: with every source off the screen still works. Checks 10 and 11:
the recorded run and the starter rule file are the same after a long session. Check 14: the log is in replay-time
order. Check 2: no close without a name and a reason. Check 5: `displayed` once for each card, `opened` once for
each opening. Checks 17 and 20 are walked by the browser tests (offline.spec.ts, contrast.spec.ts).

The app is built with models=False and every test sets a made-up key: no model can be reached.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from screen.server.app import create_app

from .helpers import BASE, DAY, NEVER_SEEN, R004, run_of

KEY = "sk-ant-api03-MADE-UP-0123456789-abcdefghijklmnopqrstuvwxyz"
NAME = "Guard on duty"
SENT = "Guard sent, handled on site"
RUNS = (BASE, NEVER_SEEN)
WINDOWS_DRIVE = re.compile(r"\b[A-Za-z]:[\\/]")


@pytest.fixture(autouse=True)
def a_made_up_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)


def forbidden(settings) -> list[str]:
    return [KEY, str(settings.root), str(settings.data_dir), "/Users/", "/var/", "/private/"]


def leaks(settings, label: str, answer) -> list[str]:
    """What this answer holds that it must not: the key, a folder of the machine or a Windows drive path."""
    body = answer.content.decode("utf-8", errors="replace")
    found = [f"{label}: {text}" for text in forbidden(settings) if text in body]
    found += [f"{label}: a Windows drive path {m.group(0)!r}" for m in WINDOWS_DRIVE.finditer(body)]
    return found


def cards_of(client, run: str) -> list[dict]:
    return client.get("/api/session", params={"run": run}).json()["model"]["cards"]


def get_routes(client, run: str) -> list[tuple[str, str]]:
    """Every GET route of the app for one run, with every card and both media kinds."""
    routes = [("/api/health", ""), ("/api/settings", ""), (f"/api/session?run={run}", ""), (f"/api/rules?run={run}", ""),
              ("/api/assistant/example", "")]
    for card in cards_of(client, run):
        routes.append((f"/api/cards/{card['id']}/report-facts?run={run}", ""))
        for kind in ("still", "clip"):
            routes.append((f"/api/media/{card['camera']}?run={run}&card={card['id']}&kind={kind}", ""))
    return [(url, "") for url, _ in routes]


def walk(client, settings, run: str) -> dict[str, tuple[int, bytes]]:
    answers, found = {}, []
    for url, _ in get_routes(client, run):
        answer = client.get(url)
        answers[url] = (answer.status_code, answer.content)
        found += leaks(settings, url, answer)
    assert found == []
    return answers


def end_of(settings, run_id: str) -> str:
    run = run_of(settings, run_id)
    return run.iso(run.duration_s)


@pytest.fixture
def app_client(settings):
    return TestClient(create_app(settings, models=False))


# --- check 18: no key and no path in any answer --------------------------------------------------------------
def test_no_get_route_holds_the_key_or_a_path(app_client, settings):
    for run in RUNS:
        answers = walk(app_client, settings, run)             # before the shift starts
        assert answers[f"/api/session?run={run}"][0] == 200
        assert app_client.post("/api/session/start", json={"run": run, "name": NAME}).status_code == 200
        answers = walk(app_client, settings, run)             # with a session at its start: no card is on screen yet
        assert all(answers[url][0] == 409 for url in answers if "report-facts" in url)
        files = run_of(settings, run)
        end = app_client.post("/api/session/front", json={"run": run, "replay_time": files.iso(files.duration_s)})
        assert end.status_code == 200
        answers = walk(app_client, settings, run)             # and at the end of the run: every card is on screen
        assert all(answers[url][0] == 200 for url in answers if "report-facts" in url or "/api/session" in url)


def test_no_error_answer_holds_the_key_or_a_path(app_client, settings):
    calls = [("get", "/api/session?run=no-such-run", None), ("get", "/api/cards/A-999/report-facts", None),
             ("get", f"/api/media/CAM-99?run={BASE}&card=A-001&kind=still", None),
             ("get", f"/api/media/CAM-03?run={BASE}&card=A-001&kind=../../etc/passwd", None),
             ("get", "/api/rules?run=no-such-run", None),
             ("post", "/api/session/start", {"run": BASE}), ("post", "/api/events", {"run": BASE}),
             ("post", "/api/cards/A-001/close", {"run": BASE, "what": "real", "replay_time": DAY + "13:59:55"})]
    found = []
    for method, url, body in calls:
        answer = getattr(app_client, method)(url, **({"json": body} if body is not None else {}))
        assert answer.status_code >= 400, url
        found += leaks(settings, url, answer)
    assert found == []


def test_no_answer_of_a_whole_session_holds_the_key_or_a_path(app_client, settings):
    client, found = app_client, []

    def post(url: str, **body):
        answer = client.post(url, json=body)
        found.extend(leaks(settings, f"{url} {sorted(body)}", answer))
        return answer

    for run in RUNS:
        end = end_of(settings, run)
        assert post("/api/session/start", run=run, name=NAME).status_code == 200
        assert post("/api/session/start", run=run, name=NAME).status_code == 409          # a second start is refused
        assert post("/api/session/front", run=run, replay_time=end).status_code == 200
        cards = cards_of(client, run)
        assert post("/api/events", run=run, type="opened", card=cards[0]["id"], replay_time=end).status_code == 200
        assert post("/api/events", run=run, type="opened", card="A-999", replay_time=end).status_code == 404
        assert post(f"/api/cards/{cards[0]['id']}/close", run=run, what="real", reason="", replay_time=end).status_code == 400   # refused close
        assert post("/api/cards/A-001/report-draft", run=run).status_code == 400                                     # refused draft: nothing confirmed
        assert post("/api/cards/A-001/report-draft", run=run, confirm_paid=True).status_code == 502                  # refused: --no-model
        assert post("/api/assistant/turn", run=run, text="hello").status_code == 400                                 # refused turn
        assert post("/api/assistant/turn", run=run, text="hello", confirm_paid=True).status_code in (400, 409, 502)
        rule = {k: v for k, v in R004.items() if k != "id"}
        post("/api/rules/check", run=run, rule=rule)
        post("/api/rules/test", run=run, rule=rule)
        post("/api/rules/save", run=run, rule=rule, replay_time=end)
        for card in cards:                                                                # a close of every card that can be closed
            post(f"/api/cards/{card['id']}/close", run=run, what="real", reason=SENT, replay_time=end)
        assert post("/api/session/reset", run=run).status_code == 200
        found += leaks(settings, "after the reset", client.get("/api/session", params={"run": run}))
    assert found == []


# --- check 16: with every source off ----------------------------------------------------------------------------
def without_media(model: dict) -> dict:
    cards = [{k: v for k, v in c.items() if k != "media"} for c in model["cards"]]
    # addition 1, item 6: a camera's own recording (the Cameras view) is an image too
    cameras = [{k: v for k, v in c.items() if k != "video"} for c in model["cameras"]]
    return {**model, "cards": cards, "cameras": cameras}


def test_with_every_source_off_the_screen_answers_as_before_except_for_the_images(settings, tmp_path):
    off = replace(settings, data_dir=tmp_path / "off",
                  sources={name: replace(s, show_images=False) for name, s in settings.sources.items()})
    on_client, off_client = TestClient(create_app(settings, models=False)), TestClient(create_app(off, models=False))
    for run in RUNS:
        for client in (on_client, off_client):
            assert client.post("/api/session/start", json={"run": run, "name": NAME}).status_code == 200
        before, after = on_client.get("/api/session", params={"run": run}).json(), off_client.get("/api/session", params={"run": run}).json()
        assert [c["id"] for c in after["model"]["cards"]] == [c["id"] for c in before["model"]["cards"]]
        assert without_media(after["model"]) == without_media(before["model"])
        for card in after["model"]["cards"]:                                      # the sample holds no video: missing; a source off: off
            assert card["media"]["still"]["reason"] in ("source_off", "missing"), card["id"]
            assert card["media"]["clip"]["reason"] in ("source_off", "missing"), card["id"]
            assert card["media"]["still"]["ok"] is False and card["media"]["clip"]["ok"] is False
        for url, _ in get_routes(on_client, run):
            if url.startswith("/api/media/"):
                answer = off_client.get(url)
                assert answer.status_code == 404 and answer.json()["reason"] in ("source_off", "missing"), url
                assert leaks(off, url, answer) == []
                continue
            if url.startswith("/api/session"):
                continue                                                              # compared above, minus the images
            first, second = on_client.get(url), off_client.get(url)
            assert second.status_code == first.status_code, url
            if url == "/api/settings":
                second_json, first_json = second.json(), first.json()
                assert all(s["show_images"] is False for s in second_json["sources"].values())
                second_json.pop("sources"), first_json.pop("sources")
                assert second_json == first_json
            else:
                assert second.json() == first.json(), url
        assert off_client.get("/api/health").json() == {"ok": True}


# --- checks 10, 11 and 14: a long session ---------------------------------------------------------------------------
def tree(folder) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}


def long_session(client, settings, run: str = BASE) -> None:
    end = end_of(settings, run)
    assert client.post("/api/session/start", json={"run": run, "name": NAME}).status_code == 200
    assert client.post("/api/session/front", json={"run": run, "replay_time": end}).status_code == 200
    closes = [("A-001", "confirm", ""), ("A-009", "real", SENT), ("A-002", "real", SENT), ("A-003", "false_alarm", "Checked: authorised person or owner")]
    for card, what, reason in closes:
        answer = client.post(f"/api/cards/{card}/close", json={"run": run, "what": what, "reason": reason, "note": "", "replay_time": end})
        assert answer.status_code == 200, (card, answer.text)
    rule = {k: v for k, v in R004.items() if k != "id"}
    assert client.post("/api/rules/save", json={"run": run, "rule": rule, "replay_time": end}).status_code == 200


def test_the_recorded_run_and_the_starter_rules_are_the_same_after_a_long_session(app_client, settings):
    run = run_of(settings)
    recorded, starter = tree(run.config.folder), hashlib.sha256((settings.root / "site_rules.real.yaml").read_bytes()).hexdigest()
    long_session(app_client, settings)
    assert tree(run.config.folder) == recorded                                        # check 10: after the closes and the rule
    assert hashlib.sha256((settings.root / "site_rules.real.yaml").read_bytes()).hexdigest() == starter   # check 11
    assert app_client.post("/api/session/reset", json={"run": BASE}).status_code == 200
    assert tree(run.config.folder) == recorded
    assert hashlib.sha256((settings.root / "site_rules.real.yaml").read_bytes()).hexdigest() == starter


def test_the_session_log_is_in_replay_time_order(app_client, settings):
    long_session(app_client, settings)
    lines = [json.loads(line) for line in (settings.data_dir / "sessions" / BASE / "session.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(lines) > 10
    times = [line["replay_time"] for line in lines]
    assert times == sorted(times)
    assert lines[0]["type"] == "session_start"


# --- check 2: no close without a name and a reason ---------------------------------------------------------------------
def test_a_session_cannot_start_without_a_name(app_client, settings):
    for body in ({"run": BASE}, {"run": BASE, "name": ""}, {"run": BASE, "name": "   "}, {"run": BASE, "name": None}, {"run": BASE, "name": "x" * 81}):
        assert app_client.post("/api/session/start", json=body).status_code == 400, body
    assert app_client.get("/api/session", params={"run": BASE}).json()["started"] is False
    assert not (settings.data_dir / "sessions" / BASE / "session.jsonl").exists()


def test_a_close_without_a_reason_is_refused_and_writes_nothing(app_client, settings):
    end = end_of(settings, BASE)
    app_client.post("/api/session/start", json={"run": BASE, "name": NAME})
    app_client.post("/api/session/front", json={"run": BASE, "replay_time": end})
    log = settings.data_dir / "sessions" / BASE / "session.jsonl"
    before = log.read_bytes()
    for reason, note in (("", ""), ("   ", ""), ("", "a note alone is no reason"), ("Other, see the note", "")):
        answer = app_client.post("/api/cards/A-009/close", json={"run": BASE, "what": "real", "reason": reason, "note": note, "replay_time": end})
        assert answer.status_code == 400, (reason, note)
        assert "error" in answer.json()
    assert log.read_bytes() == before
    missing = app_client.post("/api/cards/A-009/close", json={"run": BASE, "what": "real", "replay_time": end})
    assert missing.status_code == 400 and log.read_bytes() == before
    # and a close that is allowed has a name and a reason on its line
    ok = app_client.post("/api/cards/A-009/close", json={"run": BASE, "what": "real", "reason": SENT, "note": "", "replay_time": end})
    assert ok.status_code == 200
    closed = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if '"closed"' in l][-1]
    assert closed["by"] == NAME and closed["reason"] == SENT


# --- check 5: displayed once for each card, opened once for each opening -------------------------------------------------------
def test_displayed_is_written_once_for_each_card_and_opened_once_for_each_opening(app_client, settings):
    log = settings.data_dir / "sessions" / BASE / "session.jsonl"
    lines = lambda: [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines()]
    app_client.post("/api/session/start", json={"run": BASE, "name": NAME})
    for at in ("13:55:00", "13:55:00", "13:58:00", "13:59:55", "13:59:55", "14:03:59"):         # the same front twice, and later ones
        assert app_client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + at}).status_code == 200
    cards = [c["id"] for c in cards_of(app_client, BASE)]
    shown = [l["card"] for l in lines() if l["type"] == "displayed"]
    assert sorted(shown) == sorted(cards) and len(shown) == len(set(shown))
    end = end_of(settings, BASE)
    for card, at in (("A-009", "14:03:59"), ("A-009", "14:03:59"), ("A-010", "14:04:00")):      # two openings of one card, one of another
        assert app_client.post("/api/events", json={"run": BASE, "type": "opened", "card": card, "replay_time": DAY + at}).status_code == 200
    app_client.post("/api/session/front", json={"run": BASE, "replay_time": end})
    opened = [l["card"] for l in lines() if l["type"] == "opened"]
    assert opened == ["A-009", "A-009", "A-010"]
    assert [l["card"] for l in lines() if l["type"] == "displayed"] == shown      # nothing more was shown
