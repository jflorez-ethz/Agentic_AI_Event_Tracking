"""The sample under screen/sample/: what it holds and what it must never hold."""
from __future__ import annotations

import json
import re

from screen.server.config import ROOT

SAMPLE = ROOT / "screen" / "sample"
BASE = "20261204-121359-r1"
NEVER_SEEN = "20261204-141838"

# The same patterns as the final scan of screen/tools/make_sample.py.
FORBIDDEN = [
    re.compile(r"/Users/|/var/|/private/|/home/|/tmp/"),
    re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]"),
    re.compile(r"data:image"),
    re.compile(r"[A-Za-z0-9+/=]{200,}"),
    re.compile(r"sk-ant|API_KEY"),
]


def _lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_no_file_of_the_sample_holds_a_path_an_image_or_a_key():
    files = [p for p in SAMPLE.rglob("*") if p.is_file()]
    assert files, "the sample is empty: run .venv/bin/python screen/tools/make_sample.py"
    for path in files:
        text = path.read_text()
        for pattern in FORBIDDEN:
            assert not pattern.search(text), f"{path.relative_to(ROOT)} matches {pattern.pattern}"


def test_each_run_has_its_text_files():
    for run in (BASE, NEVER_SEEN):
        for name in ("alerts.jsonl", "updates.jsonl", "audit.jsonl", "run_log.jsonl"):
            assert (SAMPLE / run / "run" / name).is_file(), (run, name)
        assert (SAMPLE / run / "index.json").is_file()


def test_the_base_run_counts():
    run = SAMPLE / BASE / "run"
    assert len(_lines(run / "alerts.jsonl")) == 11
    assert len(_lines(run / "run_log.jsonl")) == 8
    assert len(_lines(run / "updates.jsonl")) == 112


def test_the_never_seen_run_counts():
    run = SAMPLE / NEVER_SEEN / "run"
    assert len(_lines(run / "alerts.jsonl")) == 19
    assert len(_lines(run / "run_log.jsonl")) == 19


def test_the_indexes_have_no_labels_and_the_never_seen_files_are_names():
    for run in (BASE, NEVER_SEEN):
        index = json.loads((SAMPLE / run / "index.json").read_text())
        assert "labels" not in index and "context" not in index
    index = json.loads((SAMPLE / NEVER_SEEN / "index.json").read_text())
    assert index["cameras"]
    for camera in index["cameras"]:
        assert "/" not in camera["file"], camera["file"]


def test_the_sample_holds_no_image_or_video():
    for path in SAMPLE.rglob("*"):
        assert path.suffix.lower() not in {".jpg", ".png", ".mp4", ".avi"}, path
    for run in (BASE, NEVER_SEEN):
        assert not (SAMPLE / run / "run" / "evidence").exists()
        assert not (SAMPLE / run / "run" / "decisions.jsonl").exists()


def test_the_assistant_example_has_two_turns_and_no_messages():
    example = json.loads((SAMPLE / "assistant-example.json").read_text())
    assert len(example["turns"]) == 2
    assert "messages" not in example
    assert set(example) == {"started", "model", "requests", "cost_usd", "turns"}
    for turn in example["turns"]:
        assert set(turn) == {"person", "assistant"}
