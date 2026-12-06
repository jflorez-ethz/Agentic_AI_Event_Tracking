"""Addition 1, item 6: the Cameras view. Each camera's own recording in the run model, and the media route for it.

Every file here is made under tmp_path; no video of the project is read.
"""
from __future__ import annotations

import json
from dataclasses import replace

from fastapi.testclient import TestClient

from screen.server.app import create_app

from .helpers import BASE, NEVER_SEEN, model_of
from .test_screen_media import make_root


def with_index(tmp_path, settings, cameras: list[dict], files: dict[str, bytes]):
    own, _folder = make_root(tmp_path, settings)
    index = own.root / "site" / "index.json"
    (own.root / "site" / "cams").mkdir(parents=True)
    for name, data in files.items():
        (own.root / "site" / name).write_bytes(data)
    index.write_text(json.dumps({"name": "x", "start": "2018-03-11T13:50:00", "duration_s": 840, "cameras": cameras}),
                     encoding="utf-8")
    return replace(own, runs=(replace(own.run(BASE), live_index=index), own.run(NEVER_SEEN)))


def entry(camera: str, file: str, start: str = "2018-03-11T13:50:00", duration: float = 840.0) -> dict:
    return {"id": camera, "zone": "x", "file": file, "start": start, "duration_s": duration}


def test_every_camera_of_the_sample_has_no_video_and_its_credit(settings):
    for run_id, count in ((BASE, 7), (NEVER_SEEN, 15)):
        cameras = model_of(settings, run_id)["cameras"]
        assert len(cameras) == count
        for camera in cameras:
            assert camera["video"] == {"ok": False, "reason": "missing", "start": None, "duration": None}, camera["id"]
            assert camera["credit"] and camera["credit"].startswith("Footage: "), camera["id"]


def test_a_camera_whose_recording_is_there_has_its_start_and_length(tmp_path, settings):
    own = with_index(tmp_path, settings, [entry("CAM-05", "cams/CAM-05.mp4", "2018-03-11T13:49:50", 73.04)],
                     {"cams/CAM-05.mp4": b"camera"})
    camera = next(c for c in model_of(own)["cameras"] if c["id"] == "CAM-05")
    assert camera["video"] == {"ok": True, "reason": None, "start": -10, "duration": 73.04}
    other = next(c for c in model_of(own)["cameras"] if c["id"] == "CAM-01")
    assert other["video"]["ok"] is False and other["video"]["reason"] == "missing"


def test_a_recording_in_another_format_or_outside_the_project_is_unplayable(tmp_path, settings):
    outside = tmp_path / "far"
    outside.mkdir()
    (outside / "v.mp4").write_bytes(b"v")
    own = with_index(tmp_path, settings, [entry("CAM-05", "cams/CAM-05.avi"), entry("CAM-01", str(outside / "v.mp4"))],
                     {"cams/CAM-05.avi": b"avi"})
    cameras = {c["id"]: c for c in model_of(own)["cameras"]}
    assert cameras["CAM-05"]["video"]["reason"] == "unplayable"
    assert cameras["CAM-01"]["video"]["reason"] == "unplayable"
    assert str(outside) not in json.dumps(model_of(own))


def test_a_source_whose_images_are_hidden_is_source_off(tmp_path, settings):
    own = with_index(tmp_path, settings, [entry("CAM-05", "cams/CAM-05.mp4")], {"cams/CAM-05.mp4": b"camera"})
    own = replace(own, sources={**own.sources, "meva": replace(own.sources["meva"], show_images=False)})
    camera = next(c for c in model_of(own)["cameras"] if c["id"] == "CAM-05")
    assert camera["video"]["ok"] is False and camera["video"]["reason"] == "source_off"


def test_the_route_serves_a_cameras_recording_in_ranges(tmp_path, settings):
    own = with_index(tmp_path, settings, [entry("CAM-05", "cams/CAM-05.mp4")], {"cams/CAM-05.mp4": b"0123456789"})
    client = TestClient(create_app(own))
    whole = client.get("/api/media/CAM-05", params={"kind": "camera"})
    assert whole.status_code == 200 and whole.content == b"0123456789"
    assert whole.headers["content-type"] == "video/mp4" and whole.headers.get("accept-ranges") == "bytes"
    part = client.get("/api/media/CAM-05", params={"kind": "camera"}, headers={"Range": "bytes=3-6"})
    assert part.status_code == 206 and part.content == b"3456"
    assert str(own.root) not in str(part.headers)


def test_the_route_answers_a_reason_when_there_is_no_recording(tmp_path, settings, client):
    answer = client.get("/api/media/CAM-05", params={"kind": "camera"})
    assert answer.status_code == 404 and answer.json() == {"reason": "missing"}
    answer = client.get("/api/media/CAM-05", params={"kind": "camera", "images": "off"})
    assert answer.status_code == 404 and answer.json() == {"reason": "hidden"}
    answer = client.get("/api/media/CAM-99", params={"kind": "camera"})
    assert answer.status_code == 404 and "CAM-99" in answer.json()["error"]


def test_a_card_is_not_needed_for_a_cameras_recording_and_is_still_checked_for_a_card_image(client):
    answer = client.get("/api/media/CAM-05", params={"kind": "still"})
    assert answer.status_code == 404 and "card" in answer.json()["error"]


def test_an_open_range_is_answered_in_pieces_so_many_videos_can_load_at_once(tmp_path, settings, monkeypatch):
    # a browser opens at most six connections to one server, and a video holds its connection for as long as its answer
    # lasts: an open range ("bytes=N-") is answered with one piece at most, and the video asks again for the next
    from screen.server import app as app_module
    monkeypatch.setattr(app_module, "PIECE", 4)
    own = with_index(tmp_path, settings, [entry("CAM-05", "cams/CAM-05.mp4")], {"cams/CAM-05.mp4": b"0123456789"})
    client = TestClient(create_app(own))
    first = client.get("/api/media/CAM-05", params={"kind": "camera"}, headers={"Range": "bytes=0-"})
    assert first.status_code == 206 and first.content == b"0123"
    assert first.headers["content-range"] == "bytes 0-3/10" and first.headers["content-length"] == "4"
    assert first.headers["content-type"] == "video/mp4" and first.headers["accept-ranges"] == "bytes"
    last = client.get("/api/media/CAM-05", params={"kind": "camera"}, headers={"Range": "bytes=8-"})
    assert last.status_code == 206 and last.content == b"89" and last.headers["content-range"] == "bytes 8-9/10"
    beyond = client.get("/api/media/CAM-05", params={"kind": "camera"}, headers={"Range": "bytes=10-"})
    assert beyond.status_code == 416
    # a closed range and a whole file are answered as asked
    assert client.get("/api/media/CAM-05", params={"kind": "camera"}, headers={"Range": "bytes=2-8"}).content == b"2345678"
    assert client.get("/api/media/CAM-05", params={"kind": "camera"}).content == b"0123456789"


def test_a_cards_clip_is_answered_in_pieces_too(tmp_path, settings, monkeypatch):
    from screen.server import app as app_module
    from .test_screen_media import CLIP, add_evidence
    monkeypatch.setattr(app_module, "PIECE", 3)
    own, folder = make_root(tmp_path, settings)
    (folder / CLIP).parent.mkdir(parents=True)
    (folder / CLIP).write_bytes(b"abcdefgh")
    add_evidence(folder, "A-009", CLIP)
    answer = TestClient(create_app(own)).get("/api/media/CAM-05", params={"card": "A-009", "kind": "clip"}, headers={"Range": "bytes=0-"})
    assert answer.status_code == 206 and answer.content == b"abc" and answer.headers["content-range"] == "bytes 0-2/8"
