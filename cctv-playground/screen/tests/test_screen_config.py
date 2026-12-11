"""The settings file: runs, sources, and the fall back to the sample."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from screen.server.config import DEFAULT_SETTINGS, ROOT, load_settings

TEST_SETTINGS = ROOT / "screen/tests/fixtures/settings.test.yaml"
RUN_IDS = ["20261204-121359-r1", "20261204-141838"]
STATION_RUN = "20261211-084027"  # the station demo site, added 11 Dec 2026; not in the sample-only fixture


def test_default_settings_load_with_two_runs_and_the_first_is_the_default():
    settings = load_settings(DEFAULT_SETTINGS)
    assert [r.id for r in settings.runs] == RUN_IDS + [STATION_RUN]
    assert [r.default for r in settings.runs] == [True, False, False]
    assert settings.run().id == RUN_IDS[0]
    assert settings.port == 8787
    assert settings.root == ROOT


def test_sample_only_uses_the_sample_for_every_run(settings):
    assert settings.port == 8791
    assert [r.id for r in settings.runs] == RUN_IDS + ["status-fixture"]
    for run in settings.runs[:2]:
        assert run.from_sample is True
        assert run.folder.as_posix().endswith(f"screen/sample/{run.id}/run")
        assert run.index.as_posix().endswith(f"screen/sample/{run.id}/index.json")
        assert run.live_folder.as_posix().endswith(f"runs/triage/{run.id}")
    # the third run, for the camera status, is the first run's sample with its own perception folder
    third = settings.runs[2]
    assert third.from_sample is True and third.default is False
    assert third.folder == settings.runs[0].folder and third.index == settings.runs[0].index
    assert third.perception.as_posix().endswith("screen/tests/fixtures/perception-status")


def test_without_live_folders_both_runs_fall_back_to_the_sample(tmp_path):
    for name in ("screen/sample", "context/real"):
        shutil.copytree(ROOT / name, tmp_path / name)
    (tmp_path / "screen").mkdir(exist_ok=True)
    shutil.copy(DEFAULT_SETTINGS, tmp_path / "screen/settings.yaml")
    for name in ("site_rules.real.yaml", "site_profile.real.yaml"):
        shutil.copy(ROOT / name, tmp_path / name)
    settings = load_settings(tmp_path / "screen/settings.yaml", root=tmp_path)
    assert settings.root == tmp_path
    for run in settings.runs:
        assert run.from_sample is True
        assert run.folder == tmp_path / "screen/sample" / run.id / "run"
        assert not run.live_folder.exists()
    assert settings.assistant_example == tmp_path / "screen/sample/assistant-example.json"
    assert settings.data_dir == tmp_path / "runs/screen"


def test_a_live_folder_with_alerts_and_an_index_is_used(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    (live / "alerts.jsonl").write_text("")
    (tmp_path / "index.json").write_text("{}")
    data = yaml.safe_load(DEFAULT_SETTINGS.read_text())
    data["runs"] = [{"id": "x", "name": "X", "folder": "live", "index": "index.json", "sample": "sample/x", "default": True}]
    (tmp_path / "s.yaml").write_text(yaml.safe_dump(data))
    run = load_settings(tmp_path / "s.yaml", root=tmp_path).run("x")
    assert run.from_sample is False
    assert run.folder == tmp_path / "live" and run.index == tmp_path / "index.json"
    # a missing index sends the run to the sample even when the folder is there
    (tmp_path / "index.json").unlink()
    run = load_settings(tmp_path / "s.yaml", root=tmp_path).run("x")
    assert run.from_sample is True and run.folder == tmp_path / "sample/x/run"


def test_every_camera_of_both_sample_indexes_has_a_source(settings):
    for run in settings.runs:
        index = json.loads(run.index.read_text())
        assert index["cameras"]
        for camera in index["cameras"]:
            assert settings.source_of(camera["id"]) is not None, camera["id"]


def test_sources_of_known_cameras(settings):
    assert settings.source_of("CAM-04").name == "caucafall"
    assert settings.source_of("NS-121").name == "aboda"
    assert settings.source_of("NS-140").name == "meva"
    assert settings.source_of("CAM-99") is None


def test_the_data_dir_can_be_overridden(tmp_path):
    settings = load_settings(TEST_SETTINGS, data_dir=tmp_path / "somewhere")
    assert settings.data_dir == tmp_path / "somewhere"


def _write(tmp_path: Path, mutate) -> Path:
    data = yaml.safe_load(DEFAULT_SETTINGS.read_text())
    mutate(data)
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


@pytest.mark.parametrize("mutate, words", [
    (lambda d: d["runs"][1].update(default=True), "default"),
    (lambda d: d["runs"][0].update(default=False), "default"),
    (lambda d: d.pop("runs"), "runs"),
    (lambda d: d["runs"][1].pop("id"), "id"),
    (lambda d: d["sources"]["meva"].update(colour="red"), "colour"),
])
def test_a_broken_settings_file_stops_with_a_plain_sentence(tmp_path, mutate, words):
    with pytest.raises(SystemExit) as stop:
        load_settings(_write(tmp_path, mutate))
    assert words in str(stop.value)


def test_an_unknown_run_is_a_key_error(settings):
    with pytest.raises(KeyError):
        settings.run("nope")
