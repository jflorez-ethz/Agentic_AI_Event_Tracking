"""Addition 1, item 4: each reason a camera image is not shown has its own word.

`missing`: no file on this machine. `unplayable`: the file is there, but outside the project folder or in a
format a browser cannot play. Every file here is made under tmp_path; no video or image of the project is read.
"""
from __future__ import annotations

import json
from dataclasses import replace

from fastapi.testclient import TestClient

from screen.server import media
from screen.server.app import create_app

from .helpers import BASE, NEVER_SEEN, model_of, run_of
from .test_screen_media import make_root, set_evidence, set_image


def test_a_clip_in_a_format_a_browser_cannot_play_is_unplayable(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (folder / "evidence").mkdir()
    (folder / "evidence" / "CAM-05_20180311-135845_135915.avi").write_bytes(b"avi")
    set_evidence(folder, "A-009", ["evidence/CAM-05_20180311-135845_135915.avi"])
    assert media.find(run_of(own), own, "A-009", "clip") == "unplayable"
    card = next(c for c in model_of(own)["cards"] if c["id"] == "A-009")
    assert card["media"]["clip"]["ok"] is False and card["media"]["clip"]["reason"] == "unplayable"
    answer = TestClient(create_app(own)).get("/api/media/CAM-05", params={"card": "A-009", "kind": "clip"})
    assert answer.status_code == 404 and answer.json() == {"reason": "unplayable"}


def test_a_still_in_a_format_a_browser_cannot_show_is_unplayable(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (own.root / "boards").mkdir(parents=True)
    (own.root / "boards" / "still.bmp").write_bytes(b"bmp")
    set_image(folder, "A-009", "boards/still.bmp")
    assert media.find(run_of(own), own, "A-009", "still") == "unplayable"


def test_a_file_that_is_not_there_is_missing_whatever_its_format(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    set_evidence(folder, "A-009", ["evidence/gone.avi", "evidence/gone.mp4"])
    set_image(folder, "A-009", "boards/gone.bmp")
    assert media.find(run_of(own), own, "A-009", "clip") == "missing"
    assert media.find(run_of(own), own, "A-009", "still") == "missing"


def test_a_file_outside_the_project_folder_is_unplayable_and_never_served(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "clip.mp4").write_bytes(b"outside-bytes")
    set_evidence(folder, "A-009", [str(outside / "clip.mp4")])
    assert media.find(run_of(own), own, "A-009", "clip") == "unplayable"
    answer = TestClient(create_app(own)).get("/api/media/CAM-05", params={"card": "A-009", "kind": "clip"})
    assert answer.status_code == 404 and answer.json() == {"reason": "unplayable"}
    assert b"outside" not in answer.content and str(outside) not in answer.text


def test_a_clip_that_plays_wins_over_one_that_does_not(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (folder / "evidence").mkdir()
    (folder / "evidence" / "a.avi").write_bytes(b"avi")
    (folder / "evidence" / "b.mp4").write_bytes(b"mp4")
    set_evidence(folder, "A-009", ["evidence/a.avi", "evidence/b.mp4"])
    assert media.find(run_of(own), own, "A-009", "clip") == (folder / "evidence" / "b.mp4").resolve()


def test_a_picture_in_the_evidence_list_is_not_a_clip(tmp_path, settings):
    # a fall lists the camera's picture as evidence; that does not make the clip "unplayable"
    own, folder = make_root(tmp_path, settings)
    (own.root / "boards").mkdir(parents=True)
    (own.root / "boards" / "board.jpg").write_bytes(b"jpg")
    set_evidence(folder, "A-009", ["../../boards/board.jpg"])
    assert media.find(run_of(own), own, "A-009", "clip") == "missing"


def write_index(path, cameras: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": "x", "start": "2018-03-11T13:50:00", "duration_s": 840, "cameras": cameras}),
                    encoding="utf-8")


def test_the_cameras_own_recording_outside_the_project_is_unplayable(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    outside = tmp_path / "videos"
    outside.mkdir()
    (outside / "video1.avi").write_bytes(b"avi")
    index = own.root / "site" / "index.json"
    write_index(index, [{"id": "CAM-05", "zone": "Waiting area", "file": str(outside / "video1.avi"),
                         "start": "2018-03-11T13:50:00", "duration_s": 840}])
    config = replace(own.run(BASE), live_index=index)
    own = replace(own, runs=(config, own.run(NEVER_SEEN)))
    set_evidence(folder, "A-009", [])
    assert media.find(run_of(own), own, "A-009", "clip") == "unplayable"
    # the same entry, with the file gone, is missing
    (outside / "video1.avi").unlink()
    assert media.find(run_of(own), own, "A-009", "clip") == "missing"


def test_the_sample_still_answers_missing(settings):
    for run_id in (BASE, NEVER_SEEN):
        for card in model_of(settings, run_id)["cards"]:
            assert card["media"]["still"]["reason"] == "missing"
            assert card["media"]["clip"]["reason"] == "missing"
