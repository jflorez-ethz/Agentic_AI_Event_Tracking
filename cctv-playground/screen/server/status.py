"""Camera status: when a camera's picture was degraded, or the camera was not judged at all.

The perception run keeps one status.json per camera (RunConfig.perception / <camera id> / status.json). Its
`degraded` entries hold `from_us` and `to_us`, its `not_judged` entries `start_us` and `end_us`: microseconds from the
start of the camera's own recording. Here they become whole seconds since the run start, the form of the run model.

A run without a perception folder, a missing or broken file, and an entry that lacks its numbers give no period for
that camera. They are never an error: the screen then shows no camera status.
"""
from __future__ import annotations

import json
import math
from datetime import timedelta
from pathlib import Path

from .runfiles import RunFiles

US = 1_000_000
# list name -> the two keys of one entry
KEYS = {"degraded": ("from_us", "to_us"), "not_judged": ("start_us", "end_us")}


def _number(value) -> int | None:
    """A whole number of microseconds, or None when the value is not a usable number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return math.floor(value)


def _periods(entries, begin: str, end: str, offset_us: int, duration_s: int) -> list[list[int]]:
    """The entries as [from_s, to_s] on the run clock: cut to the run, joined where they touch, in time order."""
    found: list[list[int]] = []
    if not isinstance(entries, list):
        return found
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        start = _number(entry.get(begin))
        stop = entry.get(end)
        stop = None if stop is None else _number(stop)
        if start is None or (stop is None and entry.get(end) is not None):
            continue                                                  # a number is missing, or is text
        first = (offset_us + start) // US                             # cut down to the second
        last = duration_s if stop is None else -(-(offset_us + stop) // US)   # rounded up; no end: to the end of the run
        first, last = max(first, 0), min(last, duration_s)
        if last > first:
            found.append([first, last])
    found.sort()
    joined: list[list[int]] = []
    for first, last in found:
        if joined and first <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], last)
        else:
            joined.append([first, last])
    return joined


def _file(folder: Path | None, camera_id: str) -> dict:
    """The content of a camera's status.json, or {} when there is none or it cannot be read."""
    if folder is None or "/" in camera_id or "\\" in camera_id:
        return {}
    try:
        data = json.loads((folder / camera_id / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):                     # ValueError covers bad JSON and bad text
        return {}
    return data if isinstance(data, dict) else {}


def read(run: RunFiles) -> dict[str, dict]:
    """{camera id: {"degraded": [[from_s, to_s], ...], "not_judged": [[from_s, to_s], ...]}} for the run's cameras."""
    out: dict[str, dict] = {}
    for camera in run.site.cameras:
        data = _file(run.config.perception, camera.id)
        offset_us = (camera.start - run.start) // timedelta(microseconds=1)   # the camera's recording starts this much later
        out[camera.id] = {name: _periods(data.get(name), *keys, offset_us, run.duration_s) for name, keys in KEYS.items()}
    return out
