"""GET /api/session before a session exists: the run model under the starter rules, and nothing else."""
from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from screen.server.app import create_app

from .helpers import BASE, NEVER_SEEN


def test_the_default_run_with_its_model(client):
    answer = client.get("/api/session")
    assert answer.status_code == 200
    body = answer.json()
    assert (body["run"], body["started"], body["on_shift"], body["front"], body["events"]) == (BASE, False, None, None, [])
    assert len(body["model"]["cards"]) == 8 and body["model"]["run"]["id"] == BASE
    explained = [a["id"] for c in body["model"]["cards"] for a in c["alerts"] if a["rule"]]
    assert explained == ["A-001", "A-004", "A-006"]     # the starter rules apply from the start


def test_another_run_by_its_id(client):
    body = client.get("/api/session", params={"run": NEVER_SEEN}).json()
    assert body["run"] == NEVER_SEEN and len(body["model"]["cards"]) == 19 and body["model"]["run"]["rules_on"] is False


def test_an_unknown_run_is_a_plain_error(client):
    answer = client.get("/api/session", params={"run": "nope"})
    assert answer.status_code == 404
    assert answer.json() == {"error": "There is no run nope in the settings file."}


def test_the_answer_holds_no_path(client, settings):
    text = client.get("/api/session").text
    assert str(settings.root) not in text and "/Users/" not in text and "sample/" not in text


def test_a_camera_without_a_source_is_still_shown(settings):
    """Leaving a camera out of the sources must never make its alerts disappear."""
    fewer = replace(settings.sources["caucafall"], cameras=())
    client = TestClient(create_app(replace(settings, sources={**settings.sources, "caucafall": fewer})))
    run = client.get("/api/settings").json()["runs"][0]
    assert (run["cameras"], run["cards"]) == (7, 8)
    model = client.get("/api/session").json()["model"]
    assert len(model["cards"]) == 8
    assert next(c for c in model["cards"] if c["camera"] == "CAM-04")["media"]["credit"] is None
