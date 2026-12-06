"""The camera images: which file a card's still and clip are, the reasons there may be none, and the route.

Every file here is made under tmp_path. No video or image of the project is read or copied.
"""
from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from screen.server import media
from screen.server.app import create_app
from screen.server.config import Settings

from .helpers import BASE, NEVER_SEEN, model_of, run_of

CLIP = "evidence/CAM-05-hint-0053/CAM-05_20180311-135845_135915.mp4"
JPG = "perception_runs/dev-01/CAM-05/data/boards/CAM-05/still.jpg"


def every_card(settings):
    for run_id in (BASE, NEVER_SEEN):
        for card in model_of(settings, run_id)["cards"]:
            yield run_id, card


# ---- the sample: no file on this machine ----------------------------------------------------------------

def test_with_the_sample_every_card_has_no_file(settings):
    count = 0
    for _run_id, card in every_card(settings):
        count += 1
        assert card["media"]["still"] == {"at": card["media"]["still"]["at"], "ok": False, "reason": "missing"}
        assert card["media"]["clip"]["ok"] is False and card["media"]["clip"]["reason"] == "missing"
    assert count == 8 + 19


def test_the_route_answers_missing_for_the_sample(client):
    answer = client.get("/api/media/CAM-05", params={"card": "A-009", "kind": "still"})
    assert answer.status_code == 404 and answer.json() == {"reason": "missing"}
    answer = client.get("/api/media/CAM-05", params={"card": "A-009", "kind": "clip"})
    assert answer.status_code == 404 and answer.json() == {"reason": "missing"}


def test_the_reasons_are_the_four_words():
    # addition 1, item 4: "unplayable" joined the three words of the build
    assert media.REASONS == ("hidden", "source_off", "missing", "unplayable")


# ---- a source that is switched off ----------------------------------------------------------------------

def test_a_source_that_hides_its_images_is_source_off_in_the_model_and_on_the_route(settings):
    hidden = replace(settings, sources={**settings.sources, "meva": replace(settings.sources["meva"], show_images=False)})
    model = model_of(hidden)
    for c in model["cards"]:
        want = "source_off" if c["camera"] != "CAM-04" else "missing"
        assert (c["media"]["still"]["reason"], c["media"]["clip"]["reason"]) == (want, want), c["id"]
    answer = TestClient(create_app(hidden)).get("/api/media/CAM-05", params={"card": "A-009", "kind": "still"})
    assert answer.status_code == 404 and answer.json() == {"reason": "source_off"}


def test_a_camera_with_no_source_is_source_off(settings):
    nobody = replace(settings, sources={n: replace(s, cameras=tuple(c for c in s.cameras if c != "CAM-05"))
                                        for n, s in settings.sources.items()})
    assert media.info(run_of(nobody), nobody, "A-009")["still"] == {"ok": False, "reason": "source_off"}


def test_images_off_is_hidden(client):
    answer = client.get("/api/media/CAM-05", params={"card": "A-009", "kind": "clip", "images": "off"})
    assert answer.status_code == 404 and answer.json() == {"reason": "hidden"}


# ---- requests that cannot be answered -------------------------------------------------------------------

@pytest.mark.parametrize("camera, params, words", [
    ("CAM-99", {"card": "A-009", "kind": "still"}, "CAM-99"),
    ("CAM-05", {"card": "A-999", "kind": "still"}, "A-999"),
    ("CAM-04", {"card": "A-009", "kind": "still"}, "A-009"),       # a card of another camera
    ("CAM-05", {"card": "A-009", "kind": "sound"}, "still"),
    ("CAM-05", {"card": "A-009"}, "still"),
    ("CAM-05", {"kind": "still"}, "card"),
    ("CAM-05", {"card": "A-009", "kind": "still", "run": "nope"}, "nope"),
])
def test_a_bad_request_is_a_plain_error(client, camera, params, words):
    answer = client.get(f"/api/media/{camera}", params=params)
    assert answer.status_code == 404
    body = answer.json()
    assert list(body) == ["error"] and words in body["error"] and body["error"].endswith(".")


def test_an_unknown_card_is_a_key_error(settings):
    with pytest.raises(KeyError):
        media.info(run_of(settings), settings, "A-999")
    with pytest.raises(KeyError):
        media.find(run_of(settings), settings, "A-999", "still")


# ---- a file on this machine -----------------------------------------------------------------------------

def make_root(tmp_path: Path, settings: Settings) -> tuple[Settings, Path]:
    """A small root under tmp_path: the base sample run copied to runs/x, and a settings file that reads it."""
    root = tmp_path / "root"
    folder = root / "runs" / "x"
    shutil.copytree(settings.run(BASE).folder, folder)
    # the live index is under the small root too (and not there), so no test reaches the real site_real/
    config = replace(settings.run(BASE), folder=folder, live_folder=folder, from_sample=False,
                     live_index=root / "site_real" / "index.json")
    return replace(settings, root=root, runs=(config, settings.run(NEVER_SEEN))), folder


def add_evidence(folder: Path, alert_id: str, relative: str) -> None:
    path = folder / "alerts.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        if row["id"] == alert_id:
            row["evidence"] = [*row["evidence"], relative]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def set_evidence(folder: Path, alert_id: str, stored: list[str]) -> None:
    path = folder / "alerts.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        if row["id"] == alert_id:
            row["evidence"] = stored
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def set_image(folder: Path, alert_id: str, stored: str) -> None:
    path = folder / "alerts.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        if row["id"] == alert_id:
            row["candidate"]["perception"]["image"] = stored
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_a_clip_in_the_run_folder_is_served(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (folder / CLIP).parent.mkdir(parents=True)
    (folder / CLIP).write_bytes(b"clip-bytes")
    add_evidence(folder, "A-009", CLIP)
    assert media.info(run_of(own), own, "A-009")["clip"] == {"ok": True, "reason": None}
    assert media.find(run_of(own), own, "A-009", "clip") == (folder / CLIP).resolve()
    assert model_of(own)["cards"][0]["media"]["credit"]
    card = next(c for c in model_of(own)["cards"] if c["id"] == "A-009")
    assert card["media"]["clip"]["ok"] is True and card["media"]["clip"]["reason"] is None
    assert card["media"]["still"]["ok"] is False and card["media"]["still"]["reason"] == "missing"

    answer = TestClient(create_app(own)).get("/api/media/CAM-05", params={"card": "A-009", "kind": "clip"})
    assert answer.status_code == 200 and answer.content == b"clip-bytes"
    assert answer.headers["content-type"] == "video/mp4"
    assert str(own.root) not in answer.text and str(own.root) not in str(answer.headers)


def test_a_clip_can_be_asked_for_in_a_range(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (folder / CLIP).parent.mkdir(parents=True)
    (folder / CLIP).write_bytes(b"0123456789")
    add_evidence(folder, "A-009", CLIP)
    answer = TestClient(create_app(own)).get("/api/media/CAM-05", params={"card": "A-009", "kind": "clip"},
                                             headers={"Range": "bytes=2-5"})
    assert answer.status_code == 206 and answer.content == b"2345"


def test_a_still_under_the_root_is_served(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (own.root / JPG).parent.mkdir(parents=True)
    (own.root / JPG).write_bytes(b"jpg-bytes")
    set_image(folder, "A-009", JPG)
    answer = TestClient(create_app(own)).get("/api/media/CAM-05", params={"card": "A-009", "kind": "still"})
    assert answer.status_code == 200 and answer.content == b"jpg-bytes"
    assert answer.headers["content-type"] == "image/jpeg"


def test_a_clip_of_a_follow_up_or_of_the_agent_row_is_found(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (folder / CLIP).parent.mkdir(parents=True)
    (folder / CLIP).write_bytes(b"x")
    # A-005 is the follow-up of A-002; the camera's own recording of it is on the same card
    add_evidence(folder, "A-005", CLIP)
    assert media.find(run_of(own), own, "A-002", "clip") == (folder / CLIP).resolve()
    # and the agent's update row of the card's own alert
    own2, folder2 = make_root(tmp_path / "two", settings)
    (folder2 / CLIP).parent.mkdir(parents=True)
    (folder2 / CLIP).write_bytes(b"x")
    rows = [json.loads(line) for line in (folder2 / "updates.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    agent = next(r for r in rows if r.get("kind") == "agent" and r["alert_id"] == "A-010")
    agent["evidence"] = [CLIP]
    (folder2 / "updates.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert media.find(run_of(own2), own2, "A-010", "clip") == (folder2 / CLIP).resolve()


def test_the_cameras_own_file_is_the_last_choice(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    cams = own.root / "site_real" / "cams"
    cams.mkdir(parents=True)
    (cams / "CAM-05.mp4").write_bytes(b"camera")
    index = own.root / "site_real" / "index.json"
    index.write_text("{}", encoding="utf-8")
    config = replace(own.run(BASE), live_index=index)
    own = replace(own, runs=(config, own.run(NEVER_SEEN)))
    assert media.find(run_of(own), own, "A-009", "clip") == (cams / "CAM-05.mp4").resolve()
    # the index not being there is the same as no file
    gone = replace(config, live_index=own.root / "nowhere" / "index.json")
    gone_settings = replace(own, runs=(gone, own.run(NEVER_SEEN)))
    assert media.find(run_of(gone_settings), gone_settings, "A-009", "clip") == "missing"


def test_a_file_that_is_not_a_clip_or_a_picture_is_not_served(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (own.root / "secret.txt").write_text("not for the browser", encoding="utf-8")
    (folder / "evidence").mkdir()
    (folder / "evidence" / "notes.txt").write_text("text", encoding="utf-8")
    add_evidence(folder, "A-009", "evidence/notes.txt")
    set_image(folder, "A-009", "secret.txt")
    assert media.find(run_of(own), own, "A-009", "clip") == "missing"
    assert media.find(run_of(own), own, "A-009", "still") == "missing"


# ---- a stored path that must not be followed -------------------------------------------------------------

def test_a_stored_path_with_dots_an_absolute_path_and_a_symlink_are_never_served(tmp_path, settings):
    # addition 1, item 4: a file that is there but outside the project answers "unplayable"; one that is not there, "missing"
    own, folder = make_root(tmp_path, settings)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "stolen.mp4").write_bytes(b"outside-bytes")
    (outside / "stolen.jpg").write_bytes(b"outside-image")
    (folder / "evidence").mkdir()
    (folder / "evidence" / "link.mp4").symlink_to(outside / "stolen.mp4")
    (own.root / "link.jpg").symlink_to(outside / "stolen.jpg")
    app = TestClient(create_app(own))

    attempts = [
        ("clip", "evidence/../../../../outside/stolen.mp4", "unplayable"),
        ("clip", str(outside / "stolen.mp4"), "unplayable"),
        ("clip", "/outside/stolen.mp4", "missing"),
        ("clip", "evidence/link.mp4", "unplayable"),
        ("still", "../outside/stolen.jpg", "unplayable"),
        ("still", str(outside / "stolen.jpg"), "unplayable"),
        ("still", "link.jpg", "unplayable"),
    ]
    for kind, stored, reason in attempts:
        if kind == "clip":
            set_evidence(folder, "A-009", [stored])
        else:
            set_image(folder, "A-009", stored)
        assert media.find(run_of(own), own, "A-009", kind) == reason, (kind, stored)
        answer = app.get("/api/media/CAM-05", params={"card": "A-009", "kind": kind})
        assert answer.status_code == 404 and answer.json() == {"reason": reason}, (kind, stored)
        assert b"outside" not in answer.content


# ---- no path leaves the server --------------------------------------------------------------------------

def test_no_answer_of_the_route_holds_the_root(client, settings):
    root = str(settings.root)
    asks = [
        {"card": "A-009", "kind": "still"}, {"card": "A-009", "kind": "clip", "images": "off"},
        {"card": "A-999", "kind": "still"}, {"card": "A-009", "kind": "tape"}, {"card": "A-009", "kind": "still", "run": "x"},
    ]
    for params in asks:
        answer = client.get("/api/media/CAM-05", params=params)
        assert root not in answer.text and root not in str(answer.headers), params
    assert root not in client.get("/api/session").text
