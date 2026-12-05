"""Every field the agent layer reads from a perception run folder, and a check of a folder against that list.

The adapter (cctv_playground/perception.py) reads perception_runs/<run>/<camera>/. This module is the one list
of what it reads there. docs/perception-fields.md shows the same list to people, and a test keeps the two the
same. check_run() tells whether a folder holds every field in a form the adapter can use.

Nothing here imports the perception code or reads a video or an image.

A field path uses `.` to go into an object and `[]` for every item of a list. `[kind=label]` means only the
items whose "kind" is "label".
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

HINT = "object_hint"


def _f(file: str, field: str, kind: str, needed: str, use: str) -> dict:
    return {"file": file, "field": field, "type": kind, "needed": needed, "use": use}


FIELDS: list[dict] = [
    # incidents.json: a list, one item per alert, in the alert format version 3
    _f("incidents.json", "id", "text", "always", "The alert's id. The candidate id is `<camera>-<id>`, and the run log repeats it in `perception_alert_ids`."),
    _f("incidents.json", "cls", "text", "always", "The class: `person_down`, `fight`, `object_left` or `intrusion`. It gives the kind and the route."),
    _f("incidents.json", "clock.incident_us", "whole number", "always", "When the alert exists in the registry. No candidate is released before it."),
    _f("incidents.json", "evidence", "list", "always", "The 10-second pieces of the alert."),
    _f("incidents.json", "evidence[].clock.incident_us", "whole number", "always", "When the piece is known. A later piece is an update or a follow-up."),
    _f("incidents.json", "evidence[].start_us", "whole number", "always", "Start of the piece: first seen, and the span used for scoring."),
    _f("incidents.json", "evidence[].end_us", "whole number", "always", "End of the piece."),
    _f("incidents.json", "evidence[].key", "text", "optional", "Ties the piece to the answer of the same call, so the answer is known with the piece."),
    _f("incidents.json", "evidence[].window", "whole number", "optional", "Ties a follow-up piece to the answer about it."),
    _f("incidents.json", "answers", "list", "always", "The model's answers. The list may be empty."),
    _f("incidents.json", "answers[].key", "text", "optional", "See `evidence[].key`."),
    _f("incidents.json", "answers[].response_us", "whole number", "optional", "When the answer arrived. Needed unless a piece shares the answer's key."),
    _f("incidents.json", "answers[].verdict", "text", "optional", "The model's verdict, shown to the agent."),
    _f("incidents.json", "answers[].region", "text", "optional", "The zoom the answer is about (Z1 to Z3, or V), in an update."),
    _f("incidents.json", "answers[].reason", "text", "optional", "The sentence about the event. Gender words are replaced before anyone reads it."),
    _f("incidents.json", "answers[].summary", "text", "optional", "The summary of the scene."),
    _f("incidents.json", "answers[].window", "whole number", "optional", "See `evidence[].window`."),
    _f("incidents.json", "notifications", "list", "optional", "What the chain announced about the alert."),
    _f("incidents.json", "notifications[].kind", "text", "optional", "Only the items of kind `label` are read."),
    _f("incidents.json", "notifications[kind=label].at_us", "whole number", "always", "When the person check was known. A closed-zone alert waits up to 15 s for the first one."),
    _f("incidents.json", "notifications[kind=label].label", "text", "always", "The person check: `confirmed`, `not_confirmed` or `unverified`."),
    _f("incidents.json", "board.path", "text", "optional", "The alert's image, relative to the camera folder."),
    _f("incidents.json", "board.zoom", "text", "optional", "The zoom of that image."),
    _f("incidents.json", "anchor_box_px", "four numbers", "optional", "Where the alert is in the frame. Used to link two alerts of one event."),
    _f("incidents.json", "frame_size", "two whole numbers", "optional", "Width and height of the frame."),
    _f("incidents.json", "full_frame", "true or false", "optional", "Whether the alert is about the whole scene."),
    # run.json: optional
    _f("run.json", "origin", "date and time", "optional", "The clock time of video second 0. Without it the camera's start in the site index is used."),
    _f("run.json", "cost_usd", "number", "optional", "The perception cost of this camera, for the run's total."),
    # status.json: optional; only its object hints are read
    _f("status.json", "secondary", "list", "optional", "Sightings outside the chain's alert rules."),
    _f("status.json", "secondary[].kind", "text", "optional", "Only the items of kind `object_hint` are read."),
    _f("status.json", "secondary[kind=object_hint].key", "text", "always", "Finds the hint's call in `calls.json`. The run log repeats it in `perception_hint_keys`."),
    _f("status.json", "secondary[kind=object_hint].t_us", "whole number", "always", "When the hint is known."),
    _f("status.json", "secondary[kind=object_hint].verdict", "text", "optional", "The model's verdict."),
    _f("status.json", "secondary[kind=object_hint].region", "text", "optional", "The zoom, or V for the whole scene."),
    _f("status.json", "secondary[kind=object_hint].reason", "text", "optional", "The sentence about the object."),
    _f("status.json", "secondary[kind=object_hint].summary", "text", "optional", "The summary of the scene."),
    _f("status.json", "secondary[kind=object_hint].board.path", "text", "optional", "The hint's image, relative to the camera folder."),
    _f("status.json", "secondary[kind=object_hint].window", "whole number", "optional", "Names the hint card. Without it the piece's start is used."),
    # calls.json: read only for the calls of object hints
    _f("calls.json", "calls[].key", "text", "always", "The call of a hint has the hint's key."),
    _f("calls.json", "calls[].start_us", "whole number", "always", "Start of the hint's piece. A hint holds no span of its own."),
    _f("calls.json", "calls[].end_us", "whole number", "always", "End of the hint's piece. The hint is released 30 s later."),
    _f("calls.json", "calls[].frame_size", "two whole numbers", "optional", "Width and height of the frame."),
]


def table() -> str:
    """The list as a Markdown table, as docs/perception-fields.md shows it."""
    lines = ["| File | Field | Type | Needed | Used for |", "|---|---|---|---|---|"]
    lines += [f"| `{f['file']}` | `{f['field']}` | {f['type']} | {f['needed']} | {f['use']} |" for f in FIELDS]
    return "\n".join(lines)


# --- the check ------------------------------------------------------------------------------------
def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_time(v) -> bool:
    try:
        datetime.fromisoformat(v)
        return isinstance(v, str)
    except (TypeError, ValueError):
        return False


_TYPES = {
    "text": lambda v: isinstance(v, str),
    "whole number": _is_int,
    "number": _is_number,
    "true or false": lambda v: isinstance(v, bool),
    "list": lambda v: isinstance(v, list),
    "date and time": _is_time,
    "four numbers": lambda v: isinstance(v, list) and len(v) == 4 and all(map(_is_number, v)),
    "two whole numbers": lambda v: isinstance(v, list) and len(v) == 2 and all(map(_is_int, v)),
}


def _reach(obj, segments: list[str]):
    """Every place a field path reaches in obj, as (found, value). A list step fans out over its items (a
    missing list reaches nothing: the list has its own line in FIELDS). A missing object step means the field
    itself is missing."""
    if not segments:
        yield (obj is not None), obj
        return
    head, rest = segments[0], segments[1:]
    name, bracket, inside = head.partition("[")
    if not isinstance(obj, dict):
        yield False, None
        return
    value = obj.get(name)
    if not bracket:
        if value is None:
            yield False, None
        else:
            yield from _reach(value, rest)
        return
    if not isinstance(value, list):
        return
    only = inside.rstrip("]")
    key, _, wanted = only.partition("=")
    for item in value:
        if only and not (isinstance(item, dict) and item.get(key) == wanted):
            continue
        yield from _reach(item, rest)


def _check_fields(file: str, obj, where: str) -> list[str]:
    """The problems of one object (an alert, run.json, status.json or a call) against the lines of its file."""
    problems = []
    for f in FIELDS:
        if f["file"] != file:
            continue
        for found, value in _reach(obj, f["field"].split(".")):
            if not found:
                if f["needed"] == "always":
                    problems.append(f"{where}{f['field']} is missing")
            elif not _TYPES[f["type"]](value):
                problems.append(f"{where}{f['field']} should be {f['type']}, not {json.dumps(value)[:60]}")
    return problems


def _load(path: Path):
    """(data, problem): the JSON of a file, or why it cannot be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except ValueError as err:
        return None, f"not valid JSON ({err})"


def _check_camera(cam: Path) -> list[str]:
    problems: list[str] = []
    name = cam.name

    path = cam / "incidents.json"
    if not path.is_file():
        problems.append(f"{name}/incidents.json: missing. The paid step of the perception run writes it.")
    else:
        incidents, bad = _load(path)
        if bad or not isinstance(incidents, list):
            problems.append(f"{name}/incidents.json: {bad or 'should be a list of alerts'}")
        else:
            for n, inc in enumerate(incidents, start=1):
                label = inc.get("id") if isinstance(inc, dict) and isinstance(inc.get("id"), str) else None
                where = f"{name}/incidents.json: alert {n}" + (f" ({label})" if label else "") + ": "
                problems += _check_fields("incidents.json", inc, where)
                if not isinstance(inc, dict):
                    continue
                keys = {e.get("key") for e in inc.get("evidence") or [] if isinstance(e, dict) and e.get("key")}
                for a in inc.get("answers") or []:
                    if isinstance(a, dict) and a.get("response_us") is None and a.get("key") not in keys:
                        problems.append(f"{where}answers[].response_us is empty and no piece shares the answer's "
                                        "key: the answer cannot be timed, so it is never shown")

    path = cam / "run.json"
    if path.is_file():
        info, bad = _load(path)
        if bad or not isinstance(info, dict):
            problems.append(f"{name}/run.json: {bad or 'should be an object'}")
        else:
            problems += _check_fields("run.json", info, f"{name}/run.json: ")

    path = cam / "status.json"
    if path.is_file():
        status, bad = _load(path)
        if bad or not isinstance(status, dict):
            problems.append(f"{name}/status.json: {bad or 'should be an object'}")
        else:
            problems += _check_fields("status.json", status, f"{name}/status.json: ")
            hints = [h for h in status.get("secondary") or [] if isinstance(h, dict) and h.get("kind") == HINT]
            if hints:
                problems += _check_calls(cam, hints)
    return problems


def _check_calls(cam: Path, hints: list[dict]) -> list[str]:
    """Each object hint needs its call: a hint holds no span of its own."""
    name, path = cam.name, cam / "calls.json"
    calls, bad = _load(path) if path.is_file() else ([], None)
    if isinstance(calls, dict):
        calls = calls.get("calls") or []
    if bad or not isinstance(calls, list):
        return [f"{name}/calls.json: {bad or 'should be a list of calls, or an object with a calls list'}"]
    by_key = {c.get("key"): c for c in calls if isinstance(c, dict)}
    problems = []
    for h in hints:
        key = h.get("key")
        if key not in by_key:
            problems.append(f"{name}/calls.json: hint {key}: no call with this key, so the hint cannot be timed")
        else:
            problems += _check_fields("calls.json", {"calls": [by_key[key]]}, f"{name}/calls.json: call {key}: ")
    return problems


def check_run(run_dir: str | Path, cameras: list[str] | None = None) -> list[str]:
    """The problems of a perception run folder, in plain words; [] when the adapter can read all of it.
    cameras: the site's camera ids, to check the folder names too."""
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        return [f"{run_dir}: folder not found"]
    folders = sorted(p for p in run_dir.iterdir() if p.is_dir())
    if not folders:
        return [f"{run_dir}: no camera folder in it"]
    problems = []
    for cam in folders:
        if cameras is not None and cam.name not in cameras:
            problems.append(f"{cam.name}: not a camera of the site ({', '.join(cameras)})")
        problems += _check_camera(cam)
    return problems


def counts(run_dir: str | Path) -> dict[str, dict]:
    """Per camera folder: how many alerts and object hints it holds (0 when a file is missing or unreadable)."""
    out = {}
    for cam in sorted(p for p in Path(run_dir).iterdir() if p.is_dir()):
        incidents, _ = _load(cam / "incidents.json") if (cam / "incidents.json").is_file() else ([], None)
        status, _ = _load(cam / "status.json") if (cam / "status.json").is_file() else ({}, None)
        secondary = status.get("secondary") or [] if isinstance(status, dict) else []
        out[cam.name] = {"alerts": len(incidents) if isinstance(incidents, list) else 0,
                         "hints": sum(1 for h in secondary if isinstance(h, dict) and h.get("kind") == HINT)}
    return out
