"""The camera images of a card: the file of its still and of its clip, or the reason there is none.

A file is used only when its stored path is a plain relative path and its resolved form lies inside the
cctv-playground folder (settings.root). Nothing here reads a file's content, and no path leaves this module
except as a Path for the route to serve.
"""
from __future__ import annotations

from pathlib import Path

from .config import Settings
from .runfiles import RunFiles

REASONS = ("hidden", "source_off", "missing")
KINDS = ("still", "clip")
PICTURES = (".jpg", ".jpeg", ".png")


def _inside(settings: Settings, base: Path, stored: object, suffixes: tuple[str, ...]) -> Path | None:
    """The file `stored` names under `base`, when there is one and it is inside the root; else None."""
    if not isinstance(stored, str) or not stored or Path(stored).suffix.lower() not in suffixes:
        return None
    relative = Path(stored)
    if relative.is_absolute() or ".." in relative.parts:
        return None
    try:
        found = (base / relative).resolve()
        if not found.is_relative_to(settings.root.resolve()) or not found.is_file():
            return None
    except OSError:
        return None
    return found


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


def _still(settings: Settings, alerts: list[dict]) -> Path | None:
    image = (((alerts[0].get("candidate") or {}).get("perception") or {}).get("image"))
    return _inside(settings, settings.root, image, PICTURES)


def _clip(run: RunFiles, settings: Settings, camera: str, alerts: list[dict]) -> Path | None:
    folder = run.config.live_folder
    agent_rows = {u.get("alert_id"): u for u in run.updates if u.get("kind") == "agent"}
    for alert in alerts:
        for holder in (alert, agent_rows.get(alert["id"]) or {}):
            for stored in holder.get("evidence") or []:
                found = _inside(settings, folder, stored, (".mp4",))
                if found:
                    return found
    index = run.config.live_index
    if not index.is_file():
        return None
    try:
        own = run.site.camera(camera).path.relative_to(run.config.index.resolve().parent)
    except ValueError:  # an unknown camera, or a file outside the index folder (a stored absolute path)
        return None
    return _inside(settings, index.parent, str(own), (".mp4",))


def find(run: RunFiles, settings: Settings, card_id: str, kind: str) -> Path | str:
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
    found = _still(settings, alerts) if kind == "still" else _clip(run, settings, row["camera"], alerts)
    return found or "missing"


def info(run: RunFiles, settings: Settings, card_id: str) -> dict:
    """{"still": {"ok", "reason"}, "clip": {"ok", "reason"}} for the run model."""
    answer = {}
    for kind in KINDS:
        found = find(run, settings, card_id, kind)
        answer[kind] = {"ok": True, "reason": None} if isinstance(found, Path) else {"ok": False, "reason": found}
    return answer
