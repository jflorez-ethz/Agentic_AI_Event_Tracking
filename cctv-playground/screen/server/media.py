"""The camera images of a card: the file of its still and of its clip, or the reason there is none.

A file is served only when its stored path is a plain relative path, its resolved form lies inside the
cctv-playground folder (settings.root) and it is a picture or a clip a browser can show. A file that is on the
machine but fails one of these is `unplayable`; a file that is not there is `missing`. Nothing here reads a
file's content, and no path leaves this module except as a Path for the route to serve.
"""
from __future__ import annotations

import json
from pathlib import Path

from .config import Settings
from .runfiles import RunFiles

REASONS = ("hidden", "source_off", "missing", "unplayable")
KINDS = ("still", "clip")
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


def own_recording(settings: Settings, index: Path, camera: str) -> Found:
    """The camera's own recording, as the `file` of its entry in the site index names it (relative to the index)."""
    entry = _index_entry(index, camera)
    if entry is None:
        return "missing"
    return _first([_look(settings, index.parent, entry.get("file"), CLIPS, OTHER_CLIPS)])


def _own_clip(run: RunFiles, settings: Settings, camera: str) -> Found:
    """The camera's own recording, under the live index. Its entry there, else its entry in the index in use
    (the sample's index keeps the file names). No live index is the same as no file."""
    live = run.config.live_index
    if not live.is_file():
        return "missing"
    entry = _index_entry(live, camera) or _index_entry(run.config.index, camera)
    if entry is None:
        return "missing"
    return _first([_look(settings, live.parent, entry.get("file"), CLIPS, OTHER_CLIPS)])


def _clip(run: RunFiles, settings: Settings, camera: str, alerts: list[dict]) -> Found:
    folder = run.config.live_folder
    agent_rows = {u.get("alert_id"): u for u in run.updates if u.get("kind") == "agent"}
    choices: list[Found | None] = []
    for alert in alerts:
        for holder in (alert, agent_rows.get(alert["id"]) or {}):
            for stored in holder.get("evidence") or []:
                choices.append(_look(settings, folder, stored, CLIPS, OTHER_CLIPS))
    if not any(isinstance(c, Path) for c in choices):
        choices.append(_own_clip(run, settings, camera))
    return _first(choices)


def find(run: RunFiles, settings: Settings, card_id: str, kind: str) -> Found:
    """The file of a card's still or clip, or the reason there is none. An unknown card is a KeyError."""
    row, alerts = _alerts_of(run, card_id)
    if kind not in KINDS:
        raise ValueError(kind)
    reason = _source_reason(settings, row["camera"])
    if reason:
        return reason
    # A run read from the sample stands in for a run that is not on this machine: it has no footage.
    if run.config.from_sample:
        return "missing"
    return _still(settings, alerts) if kind == "still" else _clip(run, settings, row["camera"], alerts)


def info(run: RunFiles, settings: Settings, card_id: str) -> dict:
    """{"still": {"ok", "reason"}, "clip": {"ok", "reason"}} for the run model."""
    answer = {}
    for kind in KINDS:
        found = find(run, settings, card_id, kind)
        answer[kind] = {"ok": True, "reason": None} if isinstance(found, Path) else {"ok": False, "reason": found}
    return answer
