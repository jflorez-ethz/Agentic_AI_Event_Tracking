"""Addition 1, item 5: screen/tools/convert_videos.py makes the never-seen videos playable, and the screen uses them.

Every file is made under tmp_path. ffmpeg is a stand-in in most tests; one test converts a tiny clip it makes itself
(skipped without ffmpeg). No video of the project is read.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from screen.server import media
from screen.server.config import load_settings

from .helpers import NEVER_SEEN, model_of, run_of

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("convert_videos", ROOT / "screen" / "tools" / "convert_videos.py")
convert = importlib.util.module_from_spec(spec)
spec.loader.exec_module(convert)


def make_project(tmp_path: Path, *, cameras: int = 2, outside: bool = True) -> tuple[Path, Path, Path]:
    """A small project: a settings file naming the never-seen run with `videos`, its index, and the source videos
    (outside the project, as on the owner's machine). Returns the root, the settings file and the sources folder."""
    root = tmp_path / "project"
    sources = (tmp_path / "elsewhere") if outside else (root / "videos-in")
    sources.mkdir(parents=True)
    entries = []
    for i in range(1, cameras + 1):
        (sources / f"video{i}.avi").write_bytes(b"avi")
        entries.append({"id": f"NS-12{i}", "zone": "Public area", "file": str(sources / f"video{i}.avi"),
                        "start": "2026-01-01T12:00:00", "duration_s": 60.0, "fps": 29.97, "width": 720, "height": 480})
    index = root / "never_seen" / "objects" / "index.json"
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({"name": "Never-seen footage", "start": "2026-01-01T12:00:00", "duration_s": 600,
                                 "cameras": entries, "labels": [{"id": "secret", "real": True}]}), encoding="utf-8")
    settings = root / "screen" / "settings.yaml"
    settings.parent.mkdir(parents=True)
    settings.write_text(yaml.safe_dump({
        "port": 8787, "data_dir": "runs/screen",
        "runs": [{"id": "ns", "name": "Never-seen footage", "folder": "runs/triage/ns", "index": "never_seen/objects/index.json",
                  "videos": "never_seen/videos/index.json", "default": True}],
        "sources": {}, "targets_s": {}, "nearby_window_s": 600}), encoding="utf-8")
    return root, settings, sources


class FakeFfmpeg:
    """Stands in for ffmpeg: notes each command and writes a few bytes where the output goes."""

    def __init__(self, fail_on: str | None = None):
        self.commands: list[list[str]] = []
        self.fail_on = fail_on

    def __call__(self, command, **kwargs):
        self.commands.append(list(command))
        if self.fail_on and any(self.fail_on in part for part in command):
            return subprocess.CompletedProcess(command, 1, "", "Invalid data found when processing input")
        Path(command[-1]).write_bytes(b"mp4")
        return subprocess.CompletedProcess(command, 0, "", "")


def run_tool(root, settings, *args, answer="", ffmpeg=None, which="/usr/bin/ffmpeg"):
    lines: list[str] = []
    asked: list[str] = []
    fake = ffmpeg or FakeFfmpeg()

    def ask(question):
        asked.append(question)
        return answer

    code = convert.main(list(args), root=root, settings_path=settings, ask=ask, run=fake, say=lines.append,
                        which=lambda name: which)
    return code, lines, asked, fake


def test_it_converts_every_camera_to_h264_inside_the_project_and_writes_an_index(tmp_path):
    root, settings, _ = make_project(tmp_path)
    code, lines, asked, fake = run_tool(root, settings)
    assert code == 0 and asked == []
    out = root / "never_seen" / "videos"
    assert sorted(p.name for p in out.iterdir()) == ["NS-121.mp4", "NS-122.mp4", "index.json"]
    command = fake.commands[0]
    assert command[0] == "/usr/bin/ffmpeg"
    for part in (["-c:v", "libx264"], ["-pix_fmt", "yuv420p"], ["-an"], ["-movflags", "+faststart"]):
        assert any(command[i:i + len(part)] == part for i in range(len(command))), part
    assert command[-1].startswith(str(out)) and command[-1].endswith(".mp4")
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert [c["file"] for c in index["cameras"]] == ["NS-121.mp4", "NS-122.mp4"]
    assert index["start"] == "2026-01-01T12:00:00" and index["cameras"][0]["start"] == "2026-01-01T12:00:00"
    assert "labels" not in index                           # the answers of the test set stay out
    assert str(tmp_path) not in (out / "index.json").read_text(encoding="utf-8")   # no absolute path
    assert index["cameras"][0]["converted_from"] == "video1.avi"
    # it says what it wrote
    said = "\n".join(lines)
    assert "never_seen/videos/NS-121.mp4" in said and "never_seen/videos/NS-122.mp4" in said
    assert "never_seen/videos/index.json" in said


def test_it_asks_before_it_overwrites_and_stops_on_no(tmp_path):
    root, settings, _ = make_project(tmp_path)
    run_tool(root, settings)
    out = root / "never_seen" / "videos"
    (out / "NS-121.mp4").write_bytes(b"kept")
    code, lines, asked, fake = run_tool(root, settings, answer="n")
    assert len(asked) == 1 and "overwrite" in asked[0].lower() and "3 files" in asked[0]
    assert code == 1 and fake.commands == []
    assert (out / "NS-121.mp4").read_bytes() == b"kept"
    assert any("Nothing was written" in line for line in lines)


def test_it_overwrites_on_yes_or_with_the_switch(tmp_path):
    root, settings, _ = make_project(tmp_path)
    run_tool(root, settings)
    code, _, asked, fake = run_tool(root, settings, answer="yes")
    assert code == 0 and len(asked) == 1 and len(fake.commands) == 2
    code, _, asked, fake = run_tool(root, settings, "--yes")
    assert code == 0 and asked == [] and len(fake.commands) == 2


def test_without_ffmpeg_it_stops_and_says_what_is_needed(tmp_path):
    root, settings, _ = make_project(tmp_path)
    code, lines, _, fake = run_tool(root, settings, which=None)
    assert code == 2 and fake.commands == []
    assert any("ffmpeg" in line and "brew install ffmpeg" in line for line in lines)
    assert not (root / "never_seen" / "videos").exists()


def test_a_source_that_is_not_on_this_machine_is_skipped_and_said(tmp_path):
    root, settings, sources = make_project(tmp_path)
    (sources / "video2.avi").unlink()
    code, lines, _, fake = run_tool(root, settings)
    assert code == 0 and len(fake.commands) == 1
    index = json.loads((root / "never_seen" / "videos" / "index.json").read_text(encoding="utf-8"))
    assert [c["id"] for c in index["cameras"]] == ["NS-121"]
    assert any("NS-122" in line and "not on this machine" in line for line in lines)


def test_a_failed_conversion_leaves_no_half_file_and_is_said(tmp_path):
    root, settings, _ = make_project(tmp_path)
    code, lines, _, _ = run_tool(root, settings, ffmpeg=FakeFfmpeg(fail_on="video2.avi"))
    out = root / "never_seen" / "videos"
    assert code == 1
    assert sorted(p.name for p in out.iterdir()) == ["NS-121.mp4", "index.json"]
    assert any("NS-122" in line and "could not be converted" in line for line in lines)


def test_an_output_folder_outside_the_project_is_refused(tmp_path):
    root, settings, _ = make_project(tmp_path)
    data = yaml.safe_load(settings.read_text(encoding="utf-8"))
    data["runs"][0]["videos"] = "../outside/index.json"
    settings.write_text(yaml.safe_dump(data), encoding="utf-8")
    code, lines, _, fake = run_tool(root, settings)
    assert code == 2 and fake.commands == []
    assert any("inside the project folder" in line for line in lines)


def test_a_run_with_no_videos_entry_is_named_and_nothing_is_done(tmp_path):
    root, settings, _ = make_project(tmp_path)
    data = yaml.safe_load(settings.read_text(encoding="utf-8"))
    del data["runs"][0]["videos"]
    settings.write_text(yaml.safe_dump(data), encoding="utf-8")
    code, lines, _, fake = run_tool(root, settings)
    assert code == 2 and fake.commands == []
    assert any("videos" in line for line in lines)


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="needs ffmpeg")
def test_a_real_conversion_gives_h264_in_yuv420p(tmp_path):
    root, settings, sources = make_project(tmp_path, cameras=1)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x240:r=10:d=2",
                    "-c:v", "mpeg4", str(sources / "video1.avi")], check=True)
    code = convert.main(["--yes"], root=root, settings_path=settings, say=lambda line: None)
    assert code == 0
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,pix_fmt",
                            "-of", "csv=p=0", str(root / "never_seen" / "videos" / "NS-121.mp4")],
                           capture_output=True, text=True, check=True)
    assert probe.stdout.strip() == "h264,yuv420p"


# ---- the screen uses the index of the converted videos ----------------------------------------------------

def test_the_settings_name_the_videos_index_of_a_run(tmp_path):
    root, settings_file, _ = make_project(tmp_path)
    settings = load_settings(settings_file, root=root)
    assert settings.run("ns").videos == root / "never_seen" / "videos" / "index.json"
    assert load_settings(ROOT / "screen" / "settings.yaml").run(NEVER_SEEN).videos == ROOT / "never_seen" / "videos" / "index.json"
    assert load_settings(ROOT / "screen" / "settings.yaml").run("20261204-121359-r1").videos is None


def test_the_cameras_own_recording_comes_from_the_videos_index_when_it_is_there(tmp_path, settings):
    # the never-seen sample run, read as if live, with a videos index under a small root
    root = tmp_path / "root"
    folder = root / "runs" / "ns"
    shutil.copytree(settings.run(NEVER_SEEN).folder, folder)
    videos = root / "never_seen" / "videos"
    videos.mkdir(parents=True)
    (videos / "NS-125.mp4").write_bytes(b"mp4")
    (videos / "index.json").write_text(json.dumps({"name": "x", "start": "2026-01-01T12:00:00", "duration_s": 600, "cameras": [
        {"id": "NS-125", "zone": "Public area", "file": "NS-125.mp4", "start": "2026-01-01T12:00:00", "duration_s": 110}]}),
        encoding="utf-8")
    original = root / "never_seen" / "objects" / "index.json"
    original.parent.mkdir(parents=True)
    (tmp_path / "far").mkdir()
    (tmp_path / "far" / "video5.avi").write_bytes(b"avi")
    original.write_text(json.dumps({"name": "x", "start": "2026-01-01T12:00:00", "duration_s": 600, "cameras": [
        {"id": "NS-125", "zone": "Public area", "file": str(tmp_path / "far" / "video5.avi"),
         "start": "2026-01-01T12:00:00", "duration_s": 110}]}), encoding="utf-8")
    config = replace(settings.run(NEVER_SEEN), folder=folder, live_folder=folder, from_sample=False, live_index=original)
    own = replace(settings, root=root, runs=(settings.run("20261204-121359-r1"), config))
    # without the videos index: the avi outside the project
    assert media.find(run_of(own, NEVER_SEEN), own, "A-001", "clip") == "unplayable"
    # with it: the converted copy, which starts at the camera's start
    own = replace(own, runs=(settings.run("20261204-121359-r1"), replace(config, videos=videos / "index.json")))
    assert media.find(run_of(own, NEVER_SEEN), own, "A-001", "clip") == (videos / "NS-125.mp4").resolve()
    card = next(c for c in model_of(own, NEVER_SEEN)["cards"] if c["id"] == "A-001")
    assert card["media"]["clip"]["ok"] is True and card["media"]["clip"]["start"] == 0
    # a videos index that is not there (not converted yet) falls back to the run's own index
    own = replace(own, runs=(settings.run("20261204-121359-r1"), replace(config, videos=root / "nowhere.json")))
    assert media.find(run_of(own, NEVER_SEEN), own, "A-001", "clip") == "unplayable"
