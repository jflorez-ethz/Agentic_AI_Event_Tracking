"""The perception chain's alerts, as the playground receives them (design 2026-12-04, sections 2 and 3).

The perception chain writes its alerts in the alert format version 3 (`registry.to_json()`): one dict per
incident, in its final state. Everything here is timed in microseconds of video from frame 0; site time is
origin + that time. The playground must only see what was known at each moment, so an incident is cut into
deliveries:

- the release: everything known at the release time (for a zone alert, perception's first label);
- updates: later pieces, answers and labels, each delivered at its own time on the same card;
- follow-ups: a new piece 120 s or more after the last candidate of that alert, or a label that turns
  "confirmed", gives a new candidate that the agent triages again.

No label (ground truth) is read here: labels are for scoring only.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from .wording import neutral

US = 1_000_000
FOLLOW_UP_S = 120  # the chain's own silence period after an acknowledgement
ZONE_WAIT_S = 15   # the chain's request limit: a zone alert waits this long for perception's first label

URGENT = frozenset({"person_down", "fight", "unattended_object"})
ZONE = frozenset({"after_hours_person", "after_hours_activity"})
_KINDS = {"person_down": "person_down", "fight": "fight", "object_left": "unattended_object"}


def kind_of(cls: str, verification: str | None) -> str:
    """The playground kind of a perception class. An unknown class keeps its name (and is shown first)."""
    if cls == "intrusion":
        return "after_hours_person" if verification == "confirmed" else "after_hours_activity"
    return _KINDS.get(cls, cls)


def route_of(kind: str) -> str:
    """Zone alerts go through the agent first; every other kind is shown to the guard at once."""
    return "agent_first" if kind in ZONE else "shown_first"


def answer_time_us(answer: dict, evidence: list[dict]) -> int | None:
    """When an answer is known: its arrival, or earlier if it came with a piece of the same call."""
    times = [e["clock"]["incident_us"] for e in evidence if answer.get("key") and e.get("key") == answer["key"]]
    if answer.get("response_us") is not None:
        times.append(answer["response_us"])
    return min(times) if times else None


def _labels(incident: dict) -> list[tuple[int, str]]:
    return [(n["at_us"], n["label"]) for n in incident.get("notifications") or [] if n.get("kind") == "label"]


def release_us(incident: dict) -> int:
    """When the first candidate is released. A zone alert waits for the first label, at most ZONE_WAIT_S."""
    t0 = incident["clock"]["incident_us"]
    if incident["cls"] != "intrusion":
        return t0
    limit = t0 + ZONE_WAIT_S * US
    first = min((t for t, _ in _labels(incident)), default=None)
    return first if first is not None and first <= limit else limit


def state_at(incident: dict, t_us: int) -> dict:
    """The incident as known at t_us: evidence, answers and the person-check label up to that time."""
    evidence = [e for e in incident["evidence"] if e["clock"]["incident_us"] <= t_us]
    answers = [a for a in incident["answers"]
               if (t := answer_time_us(a, incident["evidence"])) is not None and t <= t_us]
    labels = [lab for t, lab in sorted(_labels(incident), key=lambda x: x[0]) if t <= t_us]
    return {"evidence": evidence, "answers": answers, "verification": labels[-1] if labels else None}


def deliveries(incident: dict) -> list[dict]:
    """The incident cut into its release, updates and follow-ups, in time order. Each delivery holds only its
    own new items: {"type", "n" (candidate number), "at_us", "evidence", "answers", "label" (new label or None)}."""
    items: list[tuple[int, str, object]] = []
    for e in incident["evidence"]:
        items.append((e["clock"]["incident_us"], "evidence", e))
    for a in incident["answers"]:
        t = answer_time_us(a, incident["evidence"])
        if t is not None:
            items.append((t, "answers", a))
    for t, lab in _labels(incident):
        items.append((t, "label", lab))
    items.sort(key=lambda x: x[0])

    def delivery(kind: str, n: int, at: int, group: list) -> dict:
        labels = [x for _, what, x in group if what == "label"]
        return {"type": kind, "n": n, "at_us": at,
                "evidence": [x for _, what, x in group if what == "evidence"],
                "answers": [x for _, what, x in group if what == "answers"],
                "label": labels[-1] if labels else None}

    release = release_us(incident)
    out = [delivery("release", 1, release, [i for i in items if i[0] <= release])]
    label, n, last = out[0]["label"], 1, release
    later = [i for i in items if i[0] > release]
    for at in sorted({t for t, _, _ in later}):
        d = delivery("update", n, at, [i for i in later if i[0] == at])
        if d["label"] == label:
            d["label"] = None  # not a change
        confirms = d["label"] == "confirmed"
        if (d["evidence"] and at - last >= FOLLOW_UP_S * US) or confirms:
            n, last = n + 1, at
            d.update(type="follow_up", n=n)
        if d["label"]:
            label = d["label"]
        out.append(d)
    return out


def _site_time(origin: datetime, t_us: int) -> str:
    return (origin + timedelta(microseconds=t_us)).isoformat(timespec="seconds")


def perception_field(incident: dict, t_us: int, origin: datetime, camera_dir: Path, pieces: list[dict]) -> dict:
    """The `perception` field of a candidate released at t_us, with the given pieces (evidence items)."""
    state = state_at(incident, t_us)
    answers = sorted(state["answers"], key=lambda a: answer_time_us(a, incident["evidence"]))
    last = answers[-1] if answers else {}
    board = incident.get("board") or {}
    return {
        "id": incident["id"],
        "cls": incident["cls"],
        "verification": state["verification"],
        "verdict": last.get("verdict"),
        "zoom": board.get("zoom"),
        "sentence": neutral(last["reason"]) if last.get("reason") else None,
        "summary": neutral(last["summary"]) if last.get("summary") else None,
        "image": str(Path(camera_dir) / board["path"]) if board.get("path") else None,
        "box_px": incident.get("anchor_box_px"),
        "frame_size": incident.get("frame_size"),
        "whole_scene": bool(incident.get("full_frame")),
        "pieces": [[_site_time(origin, e["start_us"]), _site_time(origin, e["end_us"])] for e in pieces],
    }
