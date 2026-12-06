"""The camera images of a card: the file of its still and of its clip, or the reason there is none.

A file is served only when its stored path is a plain relative path, its resolved form lies inside the
cctv-playground folder (settings.root) and it is a picture or a clip a browser can show. A file that is on the
machine but fails one of these is `unplayable`; a file that is not there is `missing`. Nothing here reads a
file's content, and no path leaves this module except as a Path for the route to serve.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .config import Settings
from .runfiles import RunFiles

REASONS = ("hidden", "source_off", "missing", "unplayable")
KINDS = ("still", "clip")
CAMERA = "camera"   # a camera's own recording, for the Cameras view
PICTURES = (".jpg", ".jpeg", ".png")
CLIPS = (".mp4",)
# formats of pictures and videos a browser cannot show here: a file of one of these is "unplayable", not "missing"
OTHER_PICTURES = (".bmp", ".tif", ".tiff", ".gif", ".webp", ".heic")
OTHER_CLIPS = (".avi", ".mov", ".mkv", ".m4v", ".webm", ".mpg", ".mpeg", ".wmv", ".flv", ".ts", ".3gp")

Found = Path | str   # the file, or "missing" or "unplayable"


def _look(settings: Settings, base: Path, stored: object, served: tuple[str, ...], other: tuple[str, ...]) -> Found | None:
    """The file `stored` names under `base` when it can be served; else why not. None: not a picture or clip at all."""
    if not isinstance(stored, str) or not stored:
        return None
    suffix = Path(stored).suffix.lower()
    if suffix not in served and suffix not in other:
        return None
    relative = Path(stored)
    candidate = relative if relative.is_absolute() else base / relative
    try:
        if not candidate.is_file():
            return "missing"
        found = candidate.resolve()
    except OSError:
        return "missing"
    plain = not relative.is_absolute() and ".." not in relative.parts
    if suffix not in served or not plain or not found.is_relative_to(settings.root.resolve()):
        return "unplayable"
    return found


def _first(choices: list[Found | None]) -> Found:
    """The first file that can be served; else "unplayable" when one was there, else "missing"."""
    for choice in choices:
        if isinstance(choice, Path):
            return choice
    return "unplayable" if "unplayable" in choices else "missing"


def _alerts_of(run: RunFiles, card_id: str) -> tuple[dict, list[dict]]:
    """The card's row of the run log and its alerts: its own first, then its follow-ups. KeyError when unknown."""
    row = next((r for r in run.cards if r["card"] == card_id), None)
    if row is None or card_id not in run.alerts:
        raise KeyError(card_id)
    follow_ups = [run.alerts[f["alert"]] for f in row.get("follow_ups") or [] if f.get("alert") in run.alerts]
    return row, [run.alerts[card_id], *follow_ups]


def _source_reason(settings: Settings, camera: str) -> str | None:
    source = settings.source_of(camera)
    return "source_off" if source is None or not source.used or not source.show_images else None


def _still(settings: Settings, alerts: list[dict]) -> Found:
    image = (((alerts[0].get("candidate") or {}).get("perception") or {}).get("image"))
    return _first([_look(settings, settings.root, image, PICTURES, OTHER_PICTURES)])


_INDEX: dict[tuple[str, int], dict] = {}


def _index_entry(index: Path, camera: str) -> dict | None:
    """The camera's entry in a site index file, read once per file date; None when there is none."""
    try:
        key = (str(index), index.stat().st_mtime_ns)
    except OSError:
        return None
    if key not in _INDEX:
        try:
            _INDEX[key] = json.loads(index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _INDEX[key] = {}
    cameras = _INDEX[key].get("cameras") if isinstance(_INDEX[key], dict) else None
    return next((c for c in cameras or [] if isinstance(c, dict) and c.get("id") == camera), None)


def _own_entry(run: RunFiles, camera: str) -> tuple[Path, dict] | None:
    """The index that names the camera's own recording, and the camera's entry in it. From the index of the converted
    videos when the run has one on this machine (screen/tools/convert_videos.py writes it); else from the live index:
    the camera's entry there, else its entry in the index in use (the sample's index keeps the file names)."""
    videos = run.config.videos
    if videos is not None and videos.is_file():
        entry = _index_entry(videos, camera)
        if entry is not None:
            return videos, entry
    live = run.config.live_index
    if not live.is_file():
        return None
    entry = _index_entry(live, camera) or _index_entry(run.config.index, camera)
    return (live, entry) if entry is not None else None


def _own_clip(run: RunFiles, settings: Settings, camera: str) -> tuple[Found, float | None]:
    """The camera's own recording, and where it starts on the run's clock. No index is no file."""
    found = _own_entry(run, camera)
    if found is None:
        return "missing", None
    index, entry = found
    return _first([_look(settings, index.parent, entry.get("file"), CLIPS, OTHER_CLIPS)]), _seconds(run, entry.get("start"))


def camera_video(run: RunFiles, settings: Settings, camera: str) -> tuple[Found, float | None, float | None]:
    """For the Cameras view: the camera's own recording, or why there is none; its start on the run's clock and its
    length in seconds (None when there is no file). A run read from the sample has no footage (decision 24)."""
    reason = _source_reason(settings, camera)
    if reason:
        return reason, None, None
    if run.config.from_sample:
        return "missing", None, None
    found, start = _own_clip(run, settings, camera)
    if not isinstance(found, Path):
        return found, None, None
    _index, entry = _own_entry(run, camera)  # type: ignore[misc]
    try:
        duration = round(float(entry.get("duration_s")), 3)
    except (TypeError, ValueError):
        duration = None
    return found, start, duration


# the recorder names a clip CAM-05_20180311-135845_135915.mp4: the camera, the day and time it starts, the time it ends
_NAMED = re.compile(r"_(\d{8}-\d{6})_\d{6}\.[A-Za-z0-9]+$")


def _seconds(run: RunFiles, iso: object) -> float | None:
    """Seconds since the run start of a site time, to the millisecond; None when it is not a time."""
    try:
        return round(run.at(str(iso)), 3) if iso else None
    except ValueError:
        return None


def _named_start(run: RunFiles, path: Path) -> float | None:
    match = _NAMED.search(path.name)
    if not match:
        return None
    return _seconds(run, datetime.strptime(match[1], "%Y%m%d-%H%M%S").isoformat())


def _clip(run: RunFiles, settings: Settings, camera: str, alerts: list[dict]) -> tuple[Found, float | None, bool]:
    folder = run.config.live_folder
    agent_rows = {u.get("alert_id"): u for u in run.updates if u.get("kind") == "agent"}
    choices: list[Found | None] = []
    for alert in alerts:
        for holder in (alert, agent_rows.get(alert["id"]) or {}):
            for stored in holder.get("evidence") or []:
                choices.append(_look(settings, folder, stored, CLIPS, OTHER_CLIPS))
    found = _first(choices)
    if isinstance(found, Path):
        return found, _named_start(run, found), False
    own, start = _own_clip(run, settings, camera)
    if isinstance(own, Path):
        return own, start, True
    return ("unplayable" if "unplayable" in (found, own) else "missing"), None, False


def _clip_of_card(run: RunFiles, settings: Settings, card_id: str) -> tuple[Found, float | None, bool]:
    row, alerts = _alerts_of(run, card_id)
    reason = _source_reason(settings, row["camera"])
    if reason:
        return reason, None, False
    if run.config.from_sample:
        return "missing", None, False
    return _clip(run, settings, row["camera"], alerts)


def clip_and_start(run: RunFiles, settings: Settings, card_id: str) -> tuple[Found, float | None]:
    """The card's clip, or why there is none, and the second of the run its first picture shows (None: not known)."""
    found, start, _own = _clip_of_card(run, settings, card_id)
    return found, start


def clip_facts(run: RunFiles, settings: Settings, card_id: str) -> dict:
    """For the run model: where the clip starts on the run's clock, and whether it is the camera's own recording
    (no clip was made for the alert, so the screen shows the camera's recording at the alert's time)."""
    _found, start, own = _clip_of_card(run, settings, card_id)
    return {"start": start, "own": own}


def find(run: RunFiles, settings: Settings, card_id: str, kind: str) -> Found:
    """The file of a card's still or clip, or the reason there is none. An unknown card is a KeyError."""
    row, alerts = _alerts_of(run, card_id)
    if kind not in KINDS:
        raise ValueError(kind)
    if kind == "clip":
        return clip_and_start(run, settings, card_id)[0]
    reason = _source_reason(settings, row["camera"])
    if reason:
        return reason
    # A run read from the sample stands in for a run that is not on this machine: it has no footage.
    if run.config.from_sample:
        return "missing"
    return _still(settings, alerts)


def info(run: RunFiles, settings: Settings, card_id: str) -> dict:
    """{"still": {"ok", "reason"}, "clip": {"ok", "reason"}} for the run model."""
    answer = {}
    for kind in KINDS:
        found = find(run, settings, card_id, kind)
        answer[kind] = {"ok": True, "reason": None} if isinstance(found, Path) else {"ok": False, "reason": found}
    return answer
