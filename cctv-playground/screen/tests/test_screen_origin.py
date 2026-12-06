"""Requests from other websites (fix 12).

The server binds to 127.0.0.1, but a page of another site can still send it a request through the guard's own
browser: a POST with content-type text/plain needs no permission from the server, and a name that points at
127.0.0.1 reaches it with a foreign Host. So before any route runs the server refuses, in this order:
  a Host that is not 127.0.0.1:<port> or localhost:<port>             400
  an Origin that is present and not http://127.0.0.1:<port> or http://localhost:<port>   403
  a POST or DELETE whose content type is not application/json        415

No test here calls a model: the paid routes get a fake that counts its calls.
"""
from __future__ import annotations

import dataclasses
import json

import pytest
from fastapi.testclient import TestClient

from agentlab import usage

from screen.server import __main__ as server_main
from screen.server import report
from screen.server.app import create_app
from screen.server.session import Session

from .conftest import ROOT
from .helpers import BASE, DAY, run_of
from .test_screen_actions import NAME
from .test_screen_assistant import PEOPLE, hall_model
from .test_screen_report import Fake

HOST = {"error": "This screen answers only at 127.0.0.1 or localhost on its own port."}
ORIGIN = {"error": "This screen answers only its own page."}
JSON_ONLY = {"error": "Send the request as JSON."}
EVIL = "http://evil.example"


def lines(settings) -> list[dict]:
    return Session(settings, run_of(settings)).events()


@pytest.fixture
def busy(client, settings):
    """A started session with the front at 14:00:40, so that a reset would change its log."""
    assert client.post("/api/session/start", json={"run": BASE, "name": NAME}).status_code == 200
    assert client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + "14:00:40"}).status_code == 200
    assert len(lines(settings)) > 1
    return client


def reset(client, **options):
    return client.post("/api/session/reset", json={"run": BASE}, **options)


# --- Origin ------------------------------------------------------------------------------------------------------
def test_a_reset_from_another_site_is_refused_and_the_session_is_unchanged(busy, settings):
    before = lines(settings)
    answer = reset(busy, headers={"origin": EVIL})
    assert (answer.status_code, answer.json()) == (403, ORIGIN)
    assert lines(settings) == before


def test_an_origin_of_another_port_or_scheme_is_refused(busy, settings):
    before = lines(settings)
    for origin in (f"http://127.0.0.1:{settings.port + 1}", f"https://127.0.0.1:{settings.port}",
                   f"http://127.0.0.1:{settings.port}.evil.example", "null"):
        answer = reset(busy, headers={"origin": origin})
        assert (answer.status_code, answer.json()) == (403, ORIGIN), origin
    assert lines(settings) == before


def test_a_get_from_another_site_is_refused_too(client):
    answer = client.get("/api/session", params={"run": BASE}, headers={"origin": EVIL})
    assert (answer.status_code, answer.json()) == (403, ORIGIN)


@pytest.mark.parametrize("name", ["127.0.0.1", "localhost"])
def test_the_screen_own_origin_is_accepted(busy, settings, name):
    answer = reset(busy, headers={"origin": f"http://{name}:{settings.port}"})
    assert answer.status_code == 200
    assert [e["type"] for e in lines(settings)] == ["session_start"]


def test_no_origin_is_accepted(busy, settings):
    assert reset(busy).status_code == 200
    assert [e["type"] for e in lines(settings)] == ["session_start"]


# --- content type ------------------------------------------------------------------------------------------------
def test_a_reset_sent_as_plain_text_is_refused_and_the_session_is_unchanged(busy, settings):
    before = lines(settings)
    answer = busy.post("/api/session/reset", content=json.dumps({"run": BASE}), headers={"content-type": "text/plain"})
    assert (answer.status_code, answer.json()) == (415, JSON_ONLY)
    assert lines(settings) == before


@pytest.mark.parametrize("kind", ["application/x-www-form-urlencoded", "multipart/form-data; boundary=x",
                                  "application/jsonp", "text/json", None])
def test_a_post_that_is_not_json_is_refused(busy, settings, kind):
    before = lines(settings)
    headers = {} if kind is None else {"content-type": kind}
    answer = busy.post("/api/session/reset", content=json.dumps({"run": BASE}), headers=headers)
    assert (answer.status_code, answer.json()) == (415, JSON_ONLY)
    assert lines(settings) == before


@pytest.mark.parametrize("kind", ["application/json; charset=utf-8", "Application/JSON", "application/json;charset=UTF-8"])
def test_json_with_parameters_is_accepted(busy, settings, kind):
    answer = busy.post("/api/session/reset", content=json.dumps({"run": BASE}), headers={"content-type": kind})
    assert answer.status_code == 200
    assert [e["type"] for e in lines(settings)] == ["session_start"]


def test_a_delete_without_the_header_is_refused_and_with_it_the_rule_is_dropped(busy, settings):
    params = {"run": BASE, "replay_time": DAY + "14:00:40"}
    before = lines(settings)
    bare = busy.delete("/api/rules/R-003", params=params)
    assert (bare.status_code, bare.json()) == (415, JSON_ONLY)
    assert lines(settings) == before
    dropped = busy.delete("/api/rules/R-003", params=params, headers={"content-type": "application/json"})
    assert dropped.status_code == 200
    assert lines(settings)[-1]["type"] == "rule_dropped"


def test_a_get_needs_no_content_type(client):
    assert client.get("/api/session", params={"run": BASE}).status_code == 200


# --- Host --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("host", ["evil.example:8787", "evil.example", "127.0.0.1", "localhost", "0.0.0.0:{port}",
                                  "127.0.0.1:{other}", "localhost:{other}", "127.0.0.1.evil.example:{port}"])
def test_a_get_at_another_host_is_refused(client, settings, host):
    named = host.format(port=settings.port, other=settings.port + 1)
    answer = client.get("/api/session", params={"run": BASE}, headers={"host": named})
    assert (answer.status_code, answer.json()) == (400, HOST)


def test_a_reset_at_another_host_is_refused_and_the_session_is_unchanged(busy, settings):
    before = lines(settings)
    answer = reset(busy, headers={"host": "evil.example:8787"})
    assert (answer.status_code, answer.json()) == (400, HOST)
    assert lines(settings) == before


@pytest.mark.parametrize("name", ["127.0.0.1", "localhost"])
def test_the_screen_own_host_is_accepted(settings, name):
    client = TestClient(create_app(settings), base_url=f"http://{name}:{settings.port}")
    assert client.get("/api/session", params={"run": BASE}).status_code == 200
    assert client.get("/api/health").json() == {"ok": True}


def test_a_host_name_in_capitals_is_the_same_host(client, settings):
    """A Host header is not case-sensitive. (httpx lowers the host of a URL, so the header is set by hand.)"""
    assert client.get("/api/health", headers={"host": f"LOCALHOST:{settings.port}"}).status_code == 200


def test_the_checks_go_host_then_origin_then_content_type(busy, settings):
    before = lines(settings)
    body = {"content": json.dumps({"run": BASE})}
    all_three = busy.post("/api/session/reset", headers={"host": "evil.example", "origin": EVIL, "content-type": "text/plain"}, **body)
    assert (all_three.status_code, all_three.json()) == (400, HOST)
    two = busy.post("/api/session/reset", headers={"origin": EVIL, "content-type": "text/plain"}, **body)
    assert (two.status_code, two.json()) == (403, ORIGIN)
    assert lines(settings) == before


# --- the port: the app answers at the port it was given, and the start gives it the port it really took ----------
def test_the_app_answers_at_the_port_it_was_given(settings):
    app = create_app(settings, port=8795)
    assert TestClient(app, base_url="http://127.0.0.1:8795").get("/api/health").status_code == 200
    answer = TestClient(app, base_url=f"http://127.0.0.1:{settings.port}").get("/api/health")
    assert (answer.status_code, answer.json()) == (400, HOST)


def test_the_start_builds_the_app_with_the_port_it_took(settings, monkeypatch):
    """8791 is busy, so the start takes the next free port, and the app must answer there and only there."""
    inside = dataclasses.replace(settings, data_dir=ROOT / "screen" / "web" / ".test-data")
    monkeypatch.setattr(server_main, "load_settings", lambda *a, **k: inside)
    monkeypatch.setattr(server_main, "free_port", lambda start: start + 1)
    started = {}
    monkeypatch.setattr(server_main.uvicorn, "run", lambda app, **kw: started.update(app=app, **kw))
    assert server_main.main(["--no-model"]) == 0
    assert started["port"] == settings.port + 1 and started["host"] == "127.0.0.1"
    app = started["app"]
    assert TestClient(app, base_url=f"http://127.0.0.1:{settings.port + 1}").get("/api/health").status_code == 200
    answer = TestClient(app, base_url=f"http://127.0.0.1:{settings.port}").get("/api/health")
    assert (answer.status_code, answer.json()) == (400, HOST)


# --- the paid routes: a refused request loads no key and reaches no model -----------------------------------------
FOREIGN = {
    "origin": {"headers": {"origin": EVIL}},
    "text/plain": {"headers": {"content-type": "text/plain"}},
    "host": {"headers": {"host": "evil.example:8787"}},
}
REFUSED = {"origin": (403, ORIGIN), "text/plain": (415, JSON_ONLY), "host": (400, HOST)}


@pytest.fixture
def keys(monkeypatch):
    """Records every look for the key. The assistant looks for it through report._load_key too."""
    looked = []
    monkeypatch.setattr(report, "_load_key", lambda *a, **k: looked.append("key"))
    return looked


def paid_draft(settings):
    fake = Fake()
    client = TestClient(create_app(settings, report_writer=fake, models=True))
    assert client.post("/api/session/start", json={"run": BASE, "name": NAME}).status_code == 200
    assert client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + "14:00:40"}).status_code == 200
    return client, fake, "/api/cards/A-009/report-draft", {"run": BASE, "confirm_paid": True}


def paid_turn(settings):
    fake = hall_model()
    client = TestClient(create_app(settings, assistant_model=fake.model, models=True))
    assert client.post("/api/session/start", json={"run": BASE, "name": NAME}).status_code == 200
    return client, fake, "/api/assistant/turn", {"run": BASE, "text": PEOPLE, "confirm_paid": True}


@pytest.mark.parametrize("make", [paid_draft, paid_turn], ids=["report draft", "assistant turn"])
@pytest.mark.parametrize("kind", list(FOREIGN))
def test_a_refused_request_to_a_paid_route_loads_no_key_and_reaches_no_model(settings, keys, make, kind):
    client, fake, url, body = make(settings)
    before = lines(settings)
    answer = client.post(url, content=json.dumps(body), **FOREIGN[kind])
    assert (answer.status_code, answer.json()) == REFUSED[kind]
    assert fake.calls == 0
    assert keys == []
    assert not usage.USAGE_LOG.exists()
    assert lines(settings) == before


@pytest.mark.parametrize("make", [paid_draft, paid_turn], ids=["report draft", "assistant turn"])
def test_the_same_paid_request_from_the_screen_own_page_reaches_the_fake(settings, keys, make):
    """The control of the test above: the setup is right, so it is the check that stopped the model."""
    client, fake, url, body = make(settings)
    answer = client.post(url, json=body, headers={"origin": f"http://127.0.0.1:{settings.port}"})
    assert answer.status_code == 200, answer.text
    assert fake.calls >= 1
