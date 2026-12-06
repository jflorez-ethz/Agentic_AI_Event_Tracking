"""Camera status: the periods a camera was degraded or not judged, read from its status.json."""
from __future__ import annotations

import dataclasses
import json
from datetime import timedelta

from screen.server import status

from .helpers import BASE, NEVER_SEEN, model_of, run_of

FIXTURE = "status-fixture"


def _cameras(model: dict) -> dict[str, dict]:
    return {c["id"]: c for c in model["cameras"]}


def _with_perception(run, folder, **camera_changes):
    """The base run with another perception folder, and (optionally) a camera that started later."""
    site = run.site
    if camera_changes:
        site = dataclasses.replace(site, cameras=[
            dataclasses.replace(c, **camera_changes) if c.id == "CAM-06" else c for c in site.cameras])
    return dataclasses.replace(run, config=dataclasses.replace(run.config, perception=folder), site=site)


def _write(folder, camera: str, text: str) -> None:
    (folder / camera).mkdir(parents=True, exist_ok=True)
    (folder / camera / "status.json").write_text(text, encoding="utf-8")


def _lists(**lists) -> str:
    return json.dumps({"degraded": [], "technical": [], "not_judged": [], "not_shown": [], "secondary": [], **lists})


def test_the_fixture_run_holds_the_two_periods(settings):
    cams = _cameras(model_of(settings, FIXTURE))
    assert cams["CAM-06"]["degraded"] == [[437, 840]] and cams["CAM-06"]["not_judged"] == []
    assert cams["CAM-07"]["not_judged"] == [[538, 840]] and cams["CAM-07"]["degraded"] == []
    for cam_id, cam in cams.items():
        if cam_id not in ("CAM-06", "CAM-07"):
            assert (cam["degraded"], cam["not_judged"]) == ([], []), cam_id


def test_the_base_run_has_no_period_in_the_real_files(settings):
    cams = _cameras(model_of(settings, BASE))
    assert len(cams) == 7
    assert all(c["degraded"] == [] and c["not_judged"] == [] for c in cams.values())


def test_a_run_without_perception_has_empty_lists(settings):
    assert run_of(settings, NEVER_SEEN).config.perception is None
    cams = _cameras(model_of(settings, NEVER_SEEN))
    assert len(cams) == 15 and all(c["degraded"] == [] and c["not_judged"] == [] for c in cams.values())


def test_read_gives_every_camera_of_the_run(settings):
    found = status.read(run_of(settings, FIXTURE))
    assert set(found) == {c["id"] for c in model_of(settings, FIXTURE)["cameras"]}
    assert found["CAM-01"] == {"degraded": [], "not_judged": []}


def test_a_missing_empty_or_broken_file_gives_no_period_and_no_error(settings, tmp_path):
    run = run_of(settings)
    for text in (None, "", "[]", "not json {", '"text"', "null", '{"degraded": 5, "not_judged": {"a": 1}}',
                 _lists(degraded=[5, "x", None, []])):
        folder = tmp_path / f"p{abs(hash(text))}"
        if text is not None:
            _write(folder, "CAM-06", text)
        else:
            folder.mkdir()
        found = status.read(_with_perception(run, folder))
        assert found["CAM-06"] == {"degraded": [], "not_judged": []}, text
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "CAM-06").mkdir()
    (tmp_path / "bad" / "CAM-06" / "status.json").write_bytes(b"\xff\xfe\x00")   # not text at all
    assert status.read(_with_perception(run, tmp_path / "bad"))["CAM-06"] == {"degraded": [], "not_judged": []}
    assert status.read(_with_perception(run, tmp_path / "no-such-folder"))["CAM-06"]["degraded"] == []


def test_an_entry_without_an_end_runs_to_the_end_of_the_run(settings, tmp_path):
    run = run_of(settings)
    _write(tmp_path, "CAM-06", _lists(degraded=[{"from_us": 600_000_000}], not_judged=[{"start_us": 700_000_000, "end_us": None}]))
    found = status.read(_with_perception(run, tmp_path))["CAM-06"]
    assert found == {"degraded": [[600, 840]], "not_judged": [[700, 840]]}


def test_a_bad_entry_is_dropped_and_a_good_one_beside_it_is_kept(settings, tmp_path):
    run = run_of(settings)
    _write(tmp_path, "CAM-06", _lists(
        degraded=[{"from_us": "soon", "to_us": 5_000_000}, {"from_us": 10_000_000, "to_us": "late"},
                  {"to_us": 5_000_000}, {"from_us": 20_000_000, "to_us": 30_000_000}],
        not_judged=[{"start_us": True, "end_us": 9_000_000}, {"start_us": 40_000_000, "end_us": 50_000_000}]))
    found = status.read(_with_perception(run, tmp_path))["CAM-06"]
    assert found == {"degraded": [[20, 30]], "not_judged": [[40, 50]]}


def test_the_start_is_cut_down_and_the_end_rounded_up(settings, tmp_path):
    run = run_of(settings)
    _write(tmp_path, "CAM-06", _lists(degraded=[{"from_us": 12_900_000, "to_us": 20_100_000}]))
    assert status.read(_with_perception(run, tmp_path))["CAM-06"]["degraded"] == [[12, 21]]


def test_periods_that_touch_or_overlap_are_joined_and_listed_in_time_order(settings, tmp_path):
    run = run_of(settings)
    _write(tmp_path, "CAM-06", _lists(degraded=[
        {"from_us": 300_000_000, "to_us": 400_000_000},
        {"from_us": 10_000_000, "to_us": 50_000_000},
        {"from_us": 40_000_000, "to_us": 60_000_000},      # overlaps the one above
        {"from_us": 60_000_000, "to_us": 70_000_000},      # touches it
        {"from_us": 100_000_000, "to_us": 110_000_000}]))
    assert status.read(_with_perception(run, tmp_path))["CAM-06"]["degraded"] == [[10, 70], [100, 110], [300, 400]]


def test_a_period_outside_the_run_is_dropped_and_one_across_the_edge_is_cut(settings, tmp_path):
    run = run_of(settings)
    assert run.duration_s == 840
    _write(tmp_path, "CAM-06", _lists(
        degraded=[{"from_us": -50_000_000, "to_us": -10_000_000}, {"from_us": 900_000_000, "to_us": 950_000_000},
                  {"from_us": 100_000_000, "to_us": 100_000_000}],
        not_judged=[{"start_us": -20_000_000, "end_us": 30_000_000}, {"start_us": 800_000_000, "end_us": 2_000_000_000}]))
    found = status.read(_with_perception(run, tmp_path))["CAM-06"]
    assert found == {"degraded": [], "not_judged": [[0, 30], [800, 840]]}


def test_a_camera_that_starts_later_has_its_periods_moved(settings, tmp_path):
    run = run_of(settings)
    _write(tmp_path, "CAM-06", _lists(degraded=[{"from_us": 5_500_000, "to_us": 20_000_000}]))
    late = run.site.cameras[0].start + timedelta(seconds=10)
    moved = _with_perception(run, tmp_path, start=late)
    assert status.read(moved)["CAM-06"]["degraded"] == [[15, 30]]


def test_the_queue_is_the_same_with_and_without_the_fixture(settings):
    plain, with_status = model_of(settings, BASE), model_of(settings, FIXTURE)
    assert [c["id"] for c in with_status["cards"]] == [c["id"] for c in plain["cards"]]
    assert [[a["id"] for a in c["alerts"]] for c in with_status["cards"]] == [[a["id"] for a in c["alerts"]] for c in plain["cards"]]
    assert with_status["cards"] == plain["cards"]
    assert with_status["run"]["id"] == FIXTURE and plain["run"]["id"] == BASE    # the cache does not mix the two runs up


def test_no_path_is_in_the_model(settings):
    text = json.dumps(model_of(settings, FIXTURE))
    assert "perception-status" not in text and "status.json" not in text
    assert str(settings.root) not in text and "/Users/" not in text
