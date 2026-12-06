"""Rebuild the guard screen's sample from the live run folders.

Run it from the root:  .venv/bin/python screen/tools/make_sample.py

The sample keeps the text files of each run (no pictures, no video, no evidence folder), cuts every
absolute path to its file name, and leaves out the labels of the site index. It ends by scanning
what it wrote, and exits with code 1 when anything that must not be shared is left.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from screen.server.config import load_settings  # noqa: E402

SAMPLE = ROOT / "screen" / "sample"
ASSISTANT_SOURCE = ROOT / "runs/rules/20261204-185059/conversation.json"
JSONL_FILES = ("alerts.jsonl", "updates.jsonl", "audit.jsonl", "run_log.jsonl")

# What the final scan looks for: (name, pattern).
FORBIDDEN = [
    ("an absolute path", re.compile(r"/Users/|/var/|/private/|/home/|/tmp/")),
    ("a drive letter path", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]")),
    ("image data", re.compile(r"data:image")),
    ("a long base64 run", re.compile(r"[A-Za-z0-9+/=]{200,}")),
    ("a key", re.compile(r"sk-ant|API_KEY")),
]
_ABSOLUTE = re.compile(r"^(?:/|[A-Za-z]:[\\/])[^\0]*[^/\\\0]$")


_EMBEDDED = re.compile(r"(?<![\w.])(?:[A-Za-z]:[\\/]|/)(?:[^/\\\s\"'<>]+[\\/])+([^/\\\s\"'<>]+)")
_BLOB = re.compile(r"^[A-Za-z0-9+/=]{200,}$")


def cut_path(value):
    """An absolute path becomes its file name; anything else stays."""
    if isinstance(value, str) and _ABSOLUTE.match(value) and "\n" not in value:
        return re.split(r"[\\/]", value)[-1]
    return value


def cut_text(value: str) -> str:
    """A string: a whole path, JSON kept inside a string (the arguments of a tool call), or text with a path in it."""
    if value[:1] in "{[":
        try:
            return json.dumps(walk(json.loads(value)))
        except ValueError:
            pass
    whole = cut_path(value)
    if whole != value:
        return whole
    return _EMBEDDED.sub(r"\1", value)


def walk(obj):
    """Cut every absolute path in parsed JSON, whatever its depth. An opaque long blob (a model's
    thinking signature) is left out: nothing reads it."""
    if isinstance(obj, dict):
        return {k: (None if k == "signature" and isinstance(v, str) and _BLOB.match(v) else walk(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [walk(v) for v in obj]
    return cut_text(obj) if isinstance(obj, str) else obj


def copy_jsonl(src: Path, dst: Path) -> None:
    lines = [json.dumps(walk(json.loads(line))) for line in src.read_text().splitlines() if line.strip()]
    dst.write_text("\n".join(lines) + "\n")


def copy_json(src: Path, dst: Path) -> None:
    dst.write_text(json.dumps(walk(json.loads(src.read_text())), indent=1) + "\n")


def build_run(run) -> None:
    target = SAMPLE / run.id
    if target.exists():
        shutil.rmtree(target)
    (target / "run").mkdir(parents=True)
    for name in JSONL_FILES:
        copy_jsonl(run.live_folder / name, target / "run" / name)
    for path in sorted(run.live_folder.glob("*.json")):
        copy_json(path, target / "run" / path.name)
    index = json.loads(run.live_index.read_text())
    index.pop("labels", None)
    index.pop("context", None)
    index = walk(index)
    if run.id == "20261204-141838":
        for camera in index.get("cameras", []):
            if "file" in camera:
                camera["file"] = re.split(r"[\\/]", camera["file"])[-1]
    (target / "index.json").write_text(json.dumps(index, indent=1) + "\n")


def build_assistant_example() -> None:
    source = json.loads(ASSISTANT_SOURCE.read_text())
    example = {
        "started": source["started"], "model": source["model"], "requests": source["requests"],
        "cost_usd": source["cost_usd"],
        "turns": [{"person": t["person"], "assistant": t["assistant"]} for t in source["turns"]],
    }
    (SAMPLE / "assistant-example.json").write_text(json.dumps(walk(example), indent=1) + "\n")


def scan() -> list[str]:
    """The files of the sample that hold something that must not be shared."""
    found = []
    for path in sorted(p for p in SAMPLE.rglob("*") if p.is_file()):
        text = path.read_text(errors="replace")
        for what, pattern in FORBIDDEN:
            if pattern.search(text):
                found.append(f"{path.relative_to(ROOT)}: {what}")
    return found


def main() -> int:
    settings = load_settings()
    SAMPLE.mkdir(parents=True, exist_ok=True)
    for run in settings.runs:
        if not run.live_folder.is_dir():
            print(f"The live folder of run {run.id} is missing, so the sample cannot be rebuilt.")
            return 1
        build_run(run)
        print(f"Sample written for {run.id}")
    build_assistant_example()
    print("Sample written for the assistant example")
    problems = scan()
    for problem in problems:
        print("NOT SHAREABLE", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
