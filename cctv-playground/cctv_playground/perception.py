"""The perception chain's alerts, as the playground receives them (design 2026-12-04, sections 2 and 3).

The perception chain writes its alerts in the alert format version 3 (`registry.to_json()`): one dict per
incident, in its final state. Everything here is timed in microseconds of video from frame 0; site time is
origin + that time. The playground must only see what was known at each moment, so an incident is cut into
deliveries:

- the release: everything known at the release time (for a zone alert, perception's first label);
- updates: later pieces, answers and labels, each delivered at its own time on the same card;
- follow-ups: a new piece 120 s or more after the last candidate of that alert, or a label that turns
  "confirmed", gives a new candidate that the agent triages again.

Object hints (session 2): perception logs an unattended-object sighting outside its object rule as a hint in
status.json ("secondary", kind "object_hint"). Hints on one camera whose pieces start at most 60 s apart (chained)
are one candidate, released 30 s after the first hint's piece ends, so the agent's second look sees those 30 s. A
later hint of the group is an update, or a follow-up when it comes 120 s or more after the last candidate.

No label (ground truth) is read here: labels are for scoring only.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .site import Site
from .wording import neutral

US = 1_000_000
FOLLOW_UP_S = 120  # the chain's own silence period after an acknowledgement
ZONE_WAIT_S = 15   # the chain's request limit: a zone alert waits this long for perception's first label

HINT_CLASS = "object_hint"
HINT_WAIT_S = 30   # a hint is released 30 s after its piece ends: the second look covers those 30 s
HINT_GROUP_S = 60  # hints whose pieces start at most 60 s apart (chained) are one candidate
_HINT_ID = re.compile(r"-hint-\d{4}(#\d+)?$")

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


def is_hint(candidate: dict) -> bool:
    """A candidate made from perception's object hints (not from one of its alerts)."""
    return (candidate.get("perception") or {}).get("cls") == HINT_CLASS


def is_hint_id(candidate_id: str) -> bool:
    """A hint candidate's id: <camera>-hint-<window, 4 digits>, with #n for a follow-up."""
    return bool(_HINT_ID.search(candidate_id))


def object_hints(status: dict, calls: list[dict]) -> list[dict]:
    """The object hints of status.json, each with its piece span and frame size from the call of the same key,
    sorted by piece start. A hint holds no span of its own, so a hint with no call cannot be timed."""
    by_key = {c.get("key"): c for c in calls}
    out = []
    for h in status.get("secondary") or []:
        if h.get("kind") != HINT_CLASS:
            continue
        call = by_key.get(h.get("key"))
        if call is None:
            raise ValueError(f"object hint {h.get('key')} has no call in calls.json")
        out.append({**h, "start_us": call["start_us"], "end_us": call["end_us"], "frame_size": call.get("frame_size")})
    return sorted(out, key=lambda h: (h["start_us"], h["t_us"]))


def hint_groups(hints: list[dict]) -> list[list[dict]]:
    """Hints (sorted by piece start) cut where two consecutive pieces start more than HINT_GROUP_S apart."""
    groups: list[list[dict]] = []
    for h in hints:
        if groups and h["start_us"] - groups[-1][-1]["start_us"] <= HINT_GROUP_S * US:
            groups[-1].append(h)
        else:
            groups.append([h])
    return groups


def hint_deliveries(group: list[dict]) -> list[dict]:
    """A hint group cut into its release, updates and follow-ups, in time order:
    {"type", "n", "at_us", "hints"}. A hint is known at its t_us."""
    def due(h: dict) -> int:  # never before the hint is known
        return max(h["end_us"] + HINT_WAIT_S * US, h["t_us"])

    release = due(group[0])
    out = [{"type": "release", "n": 1, "at_us": release, "hints": [h for h in group if h["t_us"] <= release]}]
    rest = sorted((h for h in group if h["t_us"] > release), key=lambda h: h["t_us"])
    n, last, i = 1, release, 0
    while i < len(rest):
        h = rest[i]
        if h["t_us"] - last >= FOLLOW_UP_S * US:
            at = due(h)
            held = [x for x in rest[i:] if x["t_us"] <= at]
            n, last = n + 1, at
            out.append({"type": "follow_up", "n": n, "at_us": at, "hints": held})
            i += len(held)
        else:
            out.append({"type": "update", "n": n, "at_us": h["t_us"], "hints": [h]})
            i += 1
    return out


def hint_field(pid: str, hints: list[dict], origin: datetime, camera_dir: Path) -> dict:
    """The `perception` field of a hint candidate: the same keys as perception_field, from its latest hint."""
    last = max(hints, key=lambda h: h["t_us"])
    board = last.get("board") or {}
    return {
        "id": pid,
        "cls": HINT_CLASS,
        "verification": None,
        "verdict": last.get("verdict"),
        "zoom": last.get("region"),
        "sentence": neutral(last["reason"]) if last.get("reason") else None,
        "summary": neutral(last["summary"]) if last.get("summary") else None,
        "image": str(Path(camera_dir) / board["path"]) if board.get("path") else None,
        "box_px": None,
        "frame_size": last.get("frame_size"),
        "whole_scene": last.get("region") == "V",
        "pieces": _pieces(origin, sorted(hints, key=lambda h: h["start_us"])),
    }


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
    times = sorted({t for t, _, _ in later})
    i = 0
    while i < len(times):
        at, j = times[i], i + 1
        d = delivery("update", n, at, [x for x in later if x[0] == at])
        new_piece = d["evidence"] and at - last >= FOLLOW_UP_S * US
        if new_piece and incident["cls"] == "intrusion":
            # Like the release: a zone follow-up waits for perception's answer about its own piece.
            due = _answer_due_us(incident, d["evidence"], at)
            while j < len(times) and times[j] <= due:
                j += 1
            d = delivery("update", n, due, [x for x in later if at <= x[0] <= due])
        if d["label"] == label:
            d["label"] = None  # not a change
        if new_piece or d["label"] == "confirmed":
            n, last = n + 1, d["at_us"]
            d.update(type="follow_up", n=n)
        if d["label"]:
            label = d["label"]
        out.append(d)
        i = j
    return out


def _answer_due_us(incident: dict, pieces: list[dict], at: int) -> int:
    """When perception's answer about these pieces (same window) arrives, at most ZONE_WAIT_S after `at`."""
    windows = {e.get("window") for e in pieces}
    arrivals = [t for a in incident["answers"] if a.get("window") in windows
                and (t := answer_time_us(a, incident["evidence"])) is not None and t >= at]
    limit = at + ZONE_WAIT_S * US
    return min(min(arrivals, default=limit), limit)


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
        "pieces": _pieces(origin, pieces),
    }


class PerceptionDetector:
    """Same interface as OracleDetector: poll(now) gives what is due by `now`, once, in time order.

    Reads perception_runs/<run>/<camera>/incidents.json (and run.json for "origin" and "cost_usd"). It gives
    candidates (a release, or a follow-up "<id>#n") and updates (later pieces, answers and labels of a
    released alert). It never reads the site's labels."""

    def __init__(self, site: Site, run_dir: str | Path, already_fired: set[str] | None = None):
        self.site = site
        self.run_dir = Path(run_dir)
        self.fired: set[str] = set(already_fired or ())
        self.cost_usd = 0.0
        self.cameras: list[str] = []  # the site cameras that have a folder in this run
        self._items: list[tuple] = []  # (due, camera, perception id, n, item id, item)
        self._join: dict[str, dict] = {}  # item id -> exact video times and the chain's own ids (join_index)
        known = {c.id for c in site.cameras}
        for cam_dir in sorted(p for p in self.run_dir.iterdir() if p.is_dir()):
            if cam_dir.name not in known:
                raise SystemExit(f"perception_runs folder {cam_dir.name} is not a camera of {site.name}: "
                                 f"{', '.join(c.id for c in site.cameras)}")
            if not (cam_dir / "incidents.json").is_file():
                raise SystemExit(f"{cam_dir.name} has no incidents.json in {self.run_dir}: the paid step of the "
                                 "perception run has not written it.")
            info = json.loads((cam_dir / "run.json").read_text(encoding="utf-8")) \
                if (cam_dir / "run.json").is_file() else {}
            self.cameras.append(cam_dir.name)
            self.cost_usd += float(info.get("cost_usd") or 0.0)
            origin = datetime.fromisoformat(info["origin"]) if info.get("origin") else site.camera(cam_dir.name).start
            for inc in json.loads((cam_dir / "incidents.json").read_text(encoding="utf-8")):
                self._add_incident(site.camera(cam_dir.name), cam_dir, origin, inc)
            for group in hint_groups(self._read_hints(cam_dir)):
                self._add_hint_group(site.camera(cam_dir.name), cam_dir, origin, group)
        self._items.sort(key=lambda x: x[:4])

    @staticmethod
    def _read_hints(cam_dir: Path) -> list[dict]:
        """The camera's object hints (status.json), timed by calls.json. No status.json: no hints."""
        if not (cam_dir / "status.json").is_file():
            return []
        status = json.loads((cam_dir / "status.json").read_text(encoding="utf-8"))
        calls = json.loads((cam_dir / "calls.json").read_text(encoding="utf-8")) \
            if (cam_dir / "calls.json").is_file() else []
        calls = calls.get("calls") or [] if isinstance(calls, dict) else calls
        try:
            return object_hints(status, calls)
        except ValueError as err:
            raise SystemExit(f"{cam_dir.name}: {err}; it cannot be timed.") from None

    def _add_hint_group(self, camera, cam_dir: Path, origin: datetime, group: list[dict]) -> None:
        first = group[0]
        pid = f"hint-{first.get('window', first['start_us'] // (10 * US)):04d}"
        first_id = f"{camera.id}-{pid}"
        for d in hint_deliveries(group):
            due = origin + timedelta(microseconds=d["at_us"])
            if d["type"] == "update":
                item_id = f"{first_id}@{d['at_us']}"
                item = {"update_id": item_id, "update_of": first_id, "camera_id": camera.id,
                        "at": due.isoformat(timespec="seconds"),
                        "perception": {"id": pid, "pieces": _pieces(origin, d["hints"]),
                                       "answers": [{"verdict": h.get("verdict"), "zoom": h.get("region"),
                                                    "sentence": neutral(h["reason"]) if h.get("reason") else None,
                                                    "summary": neutral(h["summary"]) if h.get("summary") else None}
                                                   for h in d["hints"]],
                                       "verification": None}}
            else:
                item_id = first_id if d["n"] == 1 else f"{first_id}#{d['n']}"
                item = {"candidate_id": item_id, "camera_id": camera.id, "zone": camera.zone,
                        "kind": "unattended_object", "route": "agent_first",
                        "first_seen": _site_time(origin, min(h["start_us"] for h in d["hints"])),
                        "detected_at": due.isoformat(timespec="seconds"),
                        "perception": hint_field(pid, d["hints"], origin, cam_dir)}
                if d["n"] > 1:
                    item["follow_up_of"] = first_id
            shown = d["hints"] if d["type"] == "update" else sorted(d["hints"], key=lambda h: h["start_us"])
            self._join[item_id] = {"at_us": d["at_us"], "pieces_us": [[h["start_us"], h["end_us"]] for h in shown],
                                   "alert_id": None, "hint_keys": [h["key"] for h in d["hints"]]}
            self._items.append((due, camera.id, pid, d["n"], item_id, item))

    def _add_incident(self, camera, cam_dir: Path, origin: datetime, inc: dict) -> None:
        first_id = f"{camera.id}-{inc['id']}"
        for d in deliveries(inc):
            due = origin + timedelta(microseconds=d["at_us"])
            if d["type"] == "update":
                item_id = f"{first_id}@{d['at_us']}"
                item = {"update_id": item_id, "update_of": first_id, "camera_id": camera.id,
                        "at": due.isoformat(timespec="seconds"),
                        "perception": {"id": inc["id"], "pieces": _pieces(origin, d["evidence"]),
                                       "answers": [{"verdict": a.get("verdict"), "zoom": a.get("region"),
                                                    "sentence": neutral(a["reason"]) if a.get("reason") else None,
                                                    "summary": neutral(a["summary"]) if a.get("summary") else None}
                                                   for a in d["answers"]],
                                       "verification": d["label"]}}
                pieces = d["evidence"]
            else:
                item_id = first_id if d["n"] == 1 else f"{first_id}#{d['n']}"
                pieces = d["evidence"]
                if not pieces:  # a follow-up made by a label alone: the latest piece known then
                    known = state_at(inc, d["at_us"])["evidence"]
                    pieces = sorted(known, key=lambda e: e["clock"]["incident_us"])[-1:]
                field = perception_field(inc, d["at_us"], origin, cam_dir, pieces)
                kind = kind_of(inc["cls"], field["verification"])
                item = {"candidate_id": item_id, "camera_id": camera.id, "zone": camera.zone, "kind": kind,
                        "route": route_of(kind),
                        "first_seen": _site_time(origin, min(e["start_us"] for e in pieces)) if pieces
                        else due.isoformat(timespec="seconds"),
                        "detected_at": due.isoformat(timespec="seconds"), "perception": field}
                if d["n"] > 1:
                    item["follow_up_of"] = first_id
            self._join[item_id] = {"at_us": d["at_us"], "pieces_us": [[e["start_us"], e["end_us"]] for e in pieces],
                                   "alert_id": inc["id"], "hint_keys": []}
            self._items.append((due, camera.id, inc["id"], d["n"], item_id, item))

    def join_index(self) -> dict[str, dict]:
        """What joins the run log with the perception registry, per delivery (candidate id or update id):
        {"at_us": the delivery's exact video time, "pieces_us": its pieces as [start_us, end_us], in the order of
        the delivery's `pieces`, "alert_id": the incident id as written in incidents.json (None for a hint),
        "hint_keys": the keys of its hints in status.json}. A copy: the candidates themselves are unchanged,
        and their wall-clock strings stay cut to the second."""
        return json.loads(json.dumps(self._join))

    def due_times(self) -> list[datetime]:
        return sorted({due for due, *_ in self._items})

    def poll(self, now: datetime) -> list[dict]:
        """Candidates and updates due by `now` and not given yet, in time order."""
        out = []
        for due, _, _, _, item_id, item in self._items:
            if due > now:
                break
            if item_id in self.fired:
                continue
            self.fired.add(item_id)
            out.append(item)
        return out

    def not_released(self) -> list[str]:
        """The perception alerts whose first candidate was never given (updates and follow-ups not counted)."""
        return [item_id for *_, n, item_id, item in self._items
                if n == 1 and "candidate_id" in item and item_id not in self.fired]


def _pieces(origin: datetime, evidence: list[dict]) -> list[list[str]]:
    return [[_site_time(origin, e["start_us"]), _site_time(origin, e["end_us"])] for e in evidence]
