"""Addition 1, items 1 to 3: where a card's clip starts on the run's clock, so the screen can show the frame of the
alert's moment. Every file here is made under tmp_path; no video or image of the project is read.
"""
from __future__ import annotations

import json
from dataclasses import replace

from screen.server import media

from .helpers import BASE, NEVER_SEEN, model_of, run_of
from .test_screen_media import make_root, set_evidence


def clip_of(settings, card_id: str, run_id: str = BASE) -> dict:
    return next(c for c in model_of(settings, run_id)["cards"] if c["id"] == card_id)["media"]["clip"]


def test_a_clip_named_by_the_recorder_starts_at_the_time_in_its_name(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    name = "evidence/CAM-05-hint-0053/CAM-05_20180311-135845_135915.mp4"
    (folder / name).parent.mkdir(parents=True)
    (folder / name).write_bytes(b"clip")
    set_evidence(folder, "A-009", [name])
    clip = clip_of(own, "A-009")
    assert clip["ok"] is True
    assert clip["start"] == 8 * 60 + 45          # 13:58:45 is 525 s after the run start, 13:50:00


def test_the_cameras_own_recording_starts_at_the_cameras_start_in_the_index(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    index = own.root / "site" / "index.json"
    (own.root / "site" / "cams").mkdir(parents=True)
    (own.root / "site" / "cams" / "CAM-05.mp4").write_bytes(b"camera")
    index.write_text(json.dumps({"name": "x", "start": "2018-03-11T13:50:00", "duration_s": 840, "cameras": [
        {"id": "CAM-05", "zone": "Waiting area", "file": "cams/CAM-05.mp4", "start": "2018-03-11T13:49:50", "duration_s": 850}]}),
        encoding="utf-8")
    own = replace(own, runs=(replace(own.run(BASE), live_index=index), own.run(NEVER_SEEN)))
    set_evidence(folder, "A-009", [])
    clip = clip_of(own, "A-009")
    assert clip["ok"] is True and clip["start"] == -10     # it started ten seconds before the run


def test_a_clip_with_another_name_has_no_known_start(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    (folder / "evidence").mkdir()
    (folder / "evidence" / "clip.mp4").write_bytes(b"clip")
    set_evidence(folder, "A-009", ["evidence/clip.mp4"])
    clip = clip_of(own, "A-009")
    assert clip["ok"] is True and clip["start"] is None


def test_no_file_means_no_start(settings):
    for run_id in (BASE, NEVER_SEEN):
        for card in model_of(settings, run_id)["cards"]:
            assert card["media"]["clip"]["start"] is None, card["id"]


def test_the_start_is_given_beside_the_file(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    name = "evidence/x/CAM-05_20180311-135845_135915.mp4"
    (folder / name).parent.mkdir(parents=True)
    (folder / name).write_bytes(b"clip")
    set_evidence(folder, "A-009", [name])
    found, start = media.clip_and_start(run_of(own), own, "A-009")
    assert found == (folder / name).resolve() and start == 525


# ---- item 3: a card with neither still nor clip uses the camera's own recording ---------------------------------

def test_a_clip_says_whether_it_is_the_cameras_own_recording(tmp_path, settings):
    own, folder = make_root(tmp_path, settings)
    name = "evidence/x/CAM-05_20180311-135845_135915.mp4"
    (folder / name).parent.mkdir(parents=True)
    (folder / name).write_bytes(b"clip")
    set_evidence(folder, "A-009", [name])
    assert clip_of(own, "A-009")["own"] is False
    # no clip of its own: the camera's recording, at the camera's start
    index = own.root / "site" / "index.json"
    (own.root / "site" / "cams").mkdir(parents=True)
    (own.root / "site" / "cams" / "CAM-05.mp4").write_bytes(b"camera")
    index.write_text(json.dumps({"name": "x", "start": "2018-03-11T13:50:00", "duration_s": 840, "cameras": [
        {"id": "CAM-05", "zone": "Waiting area", "file": "cams/CAM-05.mp4", "start": "2018-03-11T13:50:00", "duration_s": 840}]}),
        encoding="utf-8")
    own = replace(own, runs=(replace(own.run(BASE), live_index=index), own.run(NEVER_SEEN)))
    set_evidence(folder, "A-009", [])
    clip = clip_of(own, "A-009")
    assert clip["ok"] is True and clip["own"] is True and clip["start"] == 0


def test_with_no_file_the_clip_is_not_the_cameras_own(settings):
    for run_id in (BASE, NEVER_SEEN):
        for card in model_of(settings, run_id)["cards"]:
            assert card["media"]["clip"]["own"] is False, card["id"]
