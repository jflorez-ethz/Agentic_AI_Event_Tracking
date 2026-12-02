"""Local rules and incident registry (ARCHITECTURE.md, step I5; r2_still_plan_2.json). No model call, no network,
no identity.

Rules, applied to each filter Window when it ends (causal):
  R1 intrusion   a cell of the window is in the camera's forbidden mask, at a forbidden hour. The cells used are
                 `active_cells`; when the window opened on activity but no single cell holds the score (motion moving
                 from cell to cell, 2 of 111 active windows on G424), every cell with a non-zero per-cell score is
                 used instead, so that a person crossing a cell border still counts. The hour is that of the
                 window's start on the camera's wall clock. An intrusion is a pre-alert at the window's end, before
                 and without any model.
  R2 immobile    the stillness signal (stillness.py) reported cells during the window: something has stayed still
                 and different from the long-memory background for dwell_s (a left object, a person lying still or
                 standing). It replaces V3's `still_change`, whose background absorbs a still object in about 13 s
                 (r2_still_plan.json); V3 still uses still_change to open windows, unchanged.
  R2 mode        per camera (zones/<camera>.json "r2_mode"): "alert", R2 opens incidents; "triage", R2 pieces go to
                 the registry's triage queue with their cells, for the local triage stage (I9) to confirm, and open no
                 incident. Absent means "triage": R2 alerts directly only where it has been shown to beat chance
                 (r2_still_plan_2.json). R1 always alerts, unless the optional person confirmation (process's
                 r1_confirm, off by default) finds nobody in the forbidden cells; the hybrid path (hybrid.py) then
                 still sends the window with its R1 clause, so that the detector can delay an intrusion but never
                 remove it.

Registry (r2_still_plan_2.json; the first round's merge by neighbouring cells chained across a crowded grid):
  split          a candidate's cells are cut into 8-connected components; a component that fits in a 2 x 2 block
                 stays whole, a larger one is cut along the grid's aligned 2 x 2 blocks. Each piece has <= 4 cells.
  merge          (ARCHITECTURE.md section 5, rules F1-F4) a signal (a rule piece or a model finding) joins an open
                 incident only if: same camera and same class (F1); it starts less than `merge_gap_us` (60 s) after the
                 incident's last piece ended, 60.0 s exactly opens a new one (F2); one of its cells is in the
                 incident's ANCHOR (F3); the incident is open (F4). The anchor is fixed at opening and never grows: the
                 cells of the first signal (<= 4), or, for an intrusion, the 8-connected component of the forbidden
                 mask that holds it, so that one person crossing one zone is one incident and two separate zones are
                 two. A signal on the whole scene (full frame) only joins a full-frame incident of its class, and the
                 other way round. Later pieces are kept as evidence and never used for matching: no chain across the
                 grid (r2_still_plan_2.json).
  acknowledged   (section 5.3) a signal of the same class on the anchor of an acknowledged incident: if its window
                 ended before the acknowledgement, it is added silently ("late"); if it starts less than 120 s after
                 the acknowledgement, it is added silently ("persistent"); later, it opens a new incident that `follows`
                 the old one. An acknowledged incident is never reopened.
  lock           an incident stays open until a human acknowledges it. Nothing else closes it: neither time, nor the
                 background absorbing the object, nor a model label ("not_confirmed" is recorded, never a closure).
  clock          (section 6.2) every incident keeps, on the video's time axis: the end of its first window, the local
                 decision, the request's sending and answer (model findings), its registration, its display, the
                 opening of its card and its acknowledgement; and the list of notifications (pre-alert, alert, update,
                 label). Display and card opening are recorded by the operator screen (`displayed`, `card_opened`).
Every incident keeps the windows and reasons it came from.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

US = 1_000_000
DAY_S = 24 * 3600

INTRUSION, IMMOBILE = "intrusion", "immobile"
PERSON_DOWN, FIGHT, OBJECT_LEFT = "person_down", "fight", "object_left"  # classes opened by the model's findings
CRITICAL = frozenset({INTRUSION, IMMOBILE, PERSON_DOWN, FIGHT, OBJECT_LEFT, "fall", "assault"})
# unverified: opened without any valid model answer (the detector had turned the piece down, then the request failed)
VERIFICATION_LABELS = ("confirmed", "not_confirmed", "unverified")
FOLLOW_SILENCE_US = 120 * 1_000_000  # section 5.3: a signal this soon after an acknowledgement adds no notification
R2_MODES = ("alert", "triage")
MAX_CELLS = 4


# ---------- zones ----------

@dataclass(frozen=True)
class Zone:
    """Forbidden cells and hours for one camera. Hours are [start, end) pairs of seconds since midnight; an end
    lower than its start wraps past midnight. No forbidden hour means the mask is never armed."""
    camera: str
    grid: int
    forbidden: tuple[bool, ...]
    hours: tuple[tuple[int, int], ...]
    r2_mode: str = "triage"

    def armed(self, clock_s: float) -> bool:
        t = clock_s % DAY_S
        return any(a <= t < b if a <= b else (t >= a or t < b) for a, b in self.hours)


def _hhmm(s: str) -> int:
    h, m = s.split(":")
    if not (0 <= int(h) <= 24 and 0 <= int(m) < 60):
        raise ValueError(f"bad time {s!r}")
    return int(h) * 3600 + int(m) * 60


def zone_components(zone: Zone) -> list[list[int]]:
    """The 8-connected components of the forbidden mask, each sorted, in order of their first cell."""
    left, out = {c for c, on in enumerate(zone.forbidden) if on}, []
    while left:
        comp, stack = set(), [min(left)]
        while stack:
            c = stack.pop()
            if c in left:
                left.discard(c)
                comp.add(c)
                stack.extend(d for d in left if adjacent(c, d, zone.grid))
        out.append(sorted(comp))
    return out


def zone_anchor(zone: Zone, cells) -> list[int]:
    """An intrusion's anchor: the forbidden component that holds its cells (a piece is 8-connected, so it lies in
    exactly one)."""
    for comp in zone_components(zone):
        if set(cells) & set(comp):
            return comp
    raise ValueError(f"cells {list(cells)} are not in the forbidden mask")


def load_zone(path) -> Zone:
    """Read a zones/<camera>.json file: {"camera", "grid", "forbidden_cells": [16 booleans, row-major],
    "forbidden_hours": [["22:00", "06:00"], ...], "r2_mode": "alert" | "triage"}. Other keys (validated_by, note) are
    kept by the file only."""
    d = json.loads(Path(path).read_text())
    grid, cells = int(d["grid"]), d["forbidden_cells"]
    if len(cells) != grid * grid or not all(isinstance(c, bool) for c in cells):
        raise ValueError(f"{path}: forbidden_cells must hold {grid * grid} booleans")
    mode = d.get("r2_mode", "triage")
    if mode not in R2_MODES:
        raise ValueError(f"{path}: r2_mode must be one of {R2_MODES}")
    return Zone(d["camera"], grid, tuple(cells), tuple((_hhmm(a), _hhmm(b)) for a, b in d["forbidden_hours"]), mode)


# ---------- rules ----------

@dataclass
class Candidate:
    cls: str
    camera: str
    cells: list
    start_us: int
    end_us: int
    rule: str
    window: int


def _get(w, name, default=None):
    return w.get(name, default) if isinstance(w, dict) else getattr(w, name, default)


def r1_cells(w) -> list:
    active = list(_get(w, "active_cells") or [])
    if not active and "activity" in (_get(w, "reasons") or []):
        active = [c for c, v in enumerate(_get(w, "motion_cells") or []) if v > 0]
    return active


def rules(w, camera: str, *, zone: Zone | None = None, clock_start_s: float = 0.0,
          still_cells=()) -> list[Candidate]:
    """R1 and R2 candidates for one ended Window (a filter Window or its asdict form). still_cells: the cells the
    stillness signal reported during this window (stillness.still_windows)."""
    out = []
    idx, start, end = _get(w, "index"), _get(w, "start_us"), _get(w, "end_us")
    if zone is not None and zone.armed(clock_start_s + start / US):
        cells = [c for c in r1_cells(w) if c < len(zone.forbidden) and zone.forbidden[c]]
        if cells:
            out.append(Candidate(INTRUSION, camera, cells, start, end, "R1", idx))
    if still_cells:
        out.append(Candidate(IMMOBILE, camera, sorted(still_cells), start, end, "R2", idx))
    return out


# ---------- registry ----------

@dataclass
class Incident:
    id: str
    cls: str
    camera: str
    cells: list
    opened_us: int
    last_end_us: int
    state: str = "open"  # open -> acknowledged (human only)
    evidence: list = field(default_factory=list)  # [{"window", "rule", "start_us", "end_us"}]
    pre_alert_at_us: int | None = None  # intrusion: sent to the operator when its first window ended, no model
    verification: str | None = None  # "confirmed" / "not_confirmed" / "unverified", label only
    acknowledged_by: str | None = None
    acknowledged_at_us: int | None = None
    anchor: list = field(default_factory=list)  # fixed at opening; [] with full_frame
    full_frame: bool = False
    source: str = "rule"  # "rule", "model" (a finding), "failed_judgement" (no valid answer)
    follows: str | None = None  # the acknowledged incident this one follows (section 5.3)
    clock: dict = field(default_factory=dict)  # section 6.2, video time axis, microseconds
    notifications: list = field(default_factory=list)  # [{"kind", "at_us", "key"}]


CLOCK_KEYS = ("window_end_us", "local_decision_us", "sent_us", "response_us", "incident_us", "displayed_us",
              "card_opened_us", "acknowledged_us")


def adjacent(a: int, b: int, grid: int) -> bool:
    return abs(a // grid - b // grid) <= 1 and abs(a % grid - b % grid) <= 1


def pieces(cells, grid: int = 4) -> list[list[int]]:
    """Cut cells into 8-connected components; a component wider or taller than 2 cells is cut along the grid's
    aligned 2 x 2 blocks. Every piece has at most MAX_CELLS (4) cells."""
    left, out = set(cells), []
    while left:
        comp, stack = set(), [min(left)]
        while stack:
            c = stack.pop()
            if c in left:
                left.discard(c)
                comp.add(c)
                stack.extend(d for d in left if adjacent(c, d, grid))
        rows, cols = {c // grid for c in comp}, {c % grid for c in comp}
        if max(rows) - min(rows) <= 1 and max(cols) - min(cols) <= 1:
            out.append(sorted(comp))
        else:
            blocks: dict[tuple, list] = {}
            for c in comp:
                blocks.setdefault((c // grid // 2, c % grid // 2), []).append(c)
            out.extend(sorted(b) for _, b in sorted(blocks.items()))
    return sorted(out)


class Registry:
    def __init__(self, grid: int = 4, merge_gap_us: int = 60 * US):
        self.grid, self.merge_gap_us = grid, merge_gap_us
        self.incidents: list[Incident] = []
        self.triage: list[dict] = []  # R2 pieces of a camera in triage mode, for I9 to confirm
        self.rejected: list[dict] = []  # pieces the optional detector check turned down (no incident, no pre-alert)
        self.applied_keys: set[str] = set()  # model answers already applied (hybrid.apply_outcome)

    @staticmethod
    def _space(inc: Incident, cells, full_frame: bool) -> bool:
        if inc.full_frame or full_frame:
            return inc.full_frame and full_frame
        return bool(set(inc.anchor) & set(cells))

    def _match(self, c: Candidate, full_frame: bool = False) -> Incident | None:
        """F1-F4 on open incidents, the most recent first."""
        for inc in reversed(self.incidents):
            if (inc.state == "open" and inc.camera == c.camera and inc.cls == c.cls
                    and c.start_us - inc.last_end_us < self.merge_gap_us and self._space(inc, c.cells, full_frame)):
                return inc
        return None

    def _acknowledged(self, c: Candidate, full_frame: bool = False) -> Incident | None:
        for inc in reversed(self.incidents):
            if (inc.state == "acknowledged" and inc.camera == c.camera and inc.cls == c.cls
                    and self._space(inc, c.cells, full_frame)):
                return inc
        return None

    def queue(self, c: Candidate, note: dict | None = None) -> dict:
        """Triage mode: keep the R2 piece with its cells and window (and the detector's note); no incident."""
        item = {"camera": c.camera, "cls": c.cls, "cells": list(c.cells), "window": c.window,
                "start_us": c.start_us, "end_us": c.end_us, "rule": c.rule}
        if note:
            item["confirmation"] = note
        self.triage.append(item)
        return item

    def add(self, c: Candidate, note: dict | None = None, *, anchor=None, full_frame: bool = False,
            at_us: int | None = None, times: dict | None = None, source: str = "rule",
            key: str | None = None) -> tuple[str, Incident]:
        """Register one signal (<= MAX_CELLS cells; [] with full_frame). Returns (kind, incident), kind one of
        "opened", "merged", "late", "persistent" (see the module docstring); a new incident that follows an
        acknowledged one is "opened" with `follows` set. anchor: the anchor if this signal opens an incident (an
        intrusion's forbidden component), else its own cells. at_us: when the registry receives it (default: the
        window's end, the local decision). times: the signal's clock (window_end_us, local_decision_us, sent_us,
        response_us). Only an intrusion opened by the rule carries a pre-alert."""
        if len(c.cells) > MAX_CELLS:
            raise ValueError("split the candidate with pieces() first")
        if full_frame and c.cells:
            raise ValueError("a full-frame signal has no cells")
        at = c.end_us if at_us is None else at_us
        clock = {"window_end_us": c.end_us, "local_decision_us": c.end_us, **(times or {}), "incident_us": at}
        ev = {"window": c.window, "rule": c.rule, "start_us": c.start_us, "end_us": c.end_us, "cells": list(c.cells),
              "source": source, "clock": clock}
        if full_frame:
            ev["full_frame"] = True
        if key:
            ev["key"] = key
        if note:
            ev["confirmation"] = note
        inc = self._match(c, full_frame)
        if inc is not None:
            inc.last_end_us = max(inc.last_end_us, c.end_us)
            inc.evidence.append(ev)
            inc.notifications.append({"kind": "update", "at_us": at, "key": key})
            return "merged", inc
        follows = self._acknowledged(c, full_frame)
        if follows is not None:
            ack = follows.acknowledged_at_us
            kind = "late" if c.end_us <= ack else "persistent" if c.start_us < ack + FOLLOW_SILENCE_US else None
            if kind:
                follows.evidence.append({**ev, "after_acknowledgement": kind})
                return kind, follows
        pre = c.cls == INTRUSION and source == "rule"
        inc = Incident(f"{c.camera}-{len(self.incidents) + 1:04d}", c.cls, c.camera, sorted(set(c.cells)),
                       c.start_us, c.end_us, evidence=[ev], pre_alert_at_us=at if pre else None,
                       anchor=[] if full_frame else sorted(set(anchor if anchor is not None else c.cells)),
                       full_frame=full_frame, source=source, follows=follows.id if follows else None,
                       clock={k: clock.get(k) for k in CLOCK_KEYS})
        inc.notifications.append({"kind": "pre_alert" if pre else "alert", "at_us": at, "key": key})
        self.incidents.append(inc)
        return "opened", inc

    def label(self, incident_id: str, verification: str, *, at_us: int | None = None,
              key: str | None = None) -> Incident:
        """Record a model's verification. It never changes the state. The first label is kept unless a later one
        raises it to "confirmed"; "confirmed" is never lowered (ARCHITECTURE.md 4.4)."""
        if verification not in VERIFICATION_LABELS:
            raise ValueError(f"verification must be one of {VERIFICATION_LABELS}")
        inc = self.get(incident_id)
        if inc.verification == "confirmed" or inc.verification == verification:
            return inc
        if inc.verification == "not_confirmed" and verification != "confirmed":
            return inc
        inc.verification = verification
        inc.notifications.append({"kind": "label", "at_us": at_us, "key": key, "label": verification})
        return inc

    def displayed(self, incident_id: str, at_us: int) -> Incident:
        """The operator screen showed the incident (T_aff). The first display is kept."""
        inc = self.get(incident_id)
        if inc.clock.get("displayed_us") is None:
            inc.clock["displayed_us"] = at_us
        return inc

    def card_opened(self, incident_id: str, at_us: int) -> Incident:
        inc = self.get(incident_id)
        if inc.clock.get("card_opened_us") is None:
            inc.clock["card_opened_us"] = at_us
        return inc

    def acknowledge(self, incident_id: str, by: str, at_us: int) -> Incident:
        """The only way an incident is closed: a named human, timestamped."""
        if not by:
            raise ValueError("an acknowledgement needs the operator who made it")
        inc = self.get(incident_id)
        inc.state, inc.acknowledged_by, inc.acknowledged_at_us = "acknowledged", by, at_us
        inc.clock["acknowledged_us"] = at_us
        return inc

    def get(self, incident_id: str) -> Incident:
        return next(i for i in self.incidents if i.id == incident_id)

    def open(self) -> list[Incident]:
        return [i for i in self.incidents if i.state == "open"]

    def to_json(self) -> list[dict]:
        return [asdict(i) for i in self.incidents]


def alert_delay_us(inc: Incident, event_us: int) -> int | None:
    """ARCHITECTURE.md 6.1: from the observable start of the event (T0, from the annotation) to the display of the
    incident (T_aff). None while it has not been displayed."""
    shown = inc.clock.get("displayed_us")
    return None if shown is None else shown - event_us


def process(ws, camera: str, *, zone: Zone | None = None, clock_start_s: float = 0.0, still: dict | None = None,
            r2_mode: str | None = None, registry: Registry | None = None,
            r1_confirm=None, r2_confirm=None) -> tuple[Registry, list[tuple]]:
    """Feed windows in order through R1, R2 and the registry. still: window index -> cells from
    stillness.still_windows. r2_mode: "alert" or "triage"; None takes the zone's mode, and "triage" without a zone.
    Every candidate is split into pieces of <= 4 cells. r1_confirm (optional, default None = no confirmation, the
    validated behaviour): a callable (window, piece) -> dict with a boolean "person"; an R1 piece without a person
    opens no incident and raises no pre-alert, it is kept in registry.rejected. r2_confirm (optional, default None):
    the same check for R2 pieces, before they are queued or open an incident (a still object without a person is then
    dropped too). An R1 incident's anchor is its forbidden component (zone_anchor). Returns the registry and the events
    [(window index, "opened" | "merged" | "triage" | "rejected", incident id or None, class)]."""
    reg = registry or Registry(grid=zone.grid if zone else 4)
    mode = r2_mode or (zone.r2_mode if zone else "triage")
    if mode not in R2_MODES:
        raise ValueError(f"r2_mode must be one of {R2_MODES}")
    still = still or {}
    events = []
    for w in ws:
        for c in rules(w, camera, zone=zone, clock_start_s=clock_start_s, still_cells=still.get(_get(w, "index"), ())):
            for cells in pieces(c.cells, reg.grid):
                piece = Candidate(c.cls, c.camera, cells, c.start_us, c.end_us, c.rule, c.window)
                confirm = r1_confirm if c.rule == "R1" else r2_confirm if c.rule == "R2" else None
                note = None
                anchor = zone_anchor(zone, cells) if c.rule == "R1" else None
                if confirm is not None:
                    note = confirm(w, piece)
                    if not note.get("person"):
                        item = {"camera": piece.camera, "cls": piece.cls, "cells": list(piece.cells),
                                "window": piece.window, "start_us": piece.start_us, "end_us": piece.end_us,
                                "rule": piece.rule, "confirmation": note}
                        if anchor is not None:
                            item["anchor"] = anchor
                        reg.rejected.append(item)
                        events.append((c.window, "rejected", None, c.cls))
                        continue
                if c.rule == "R2" and mode == "triage":
                    reg.queue(piece, note)
                    events.append((c.window, "triage", None, c.cls))
                    continue
                kind, inc = reg.add(piece, note, anchor=anchor)
                events.append((c.window, kind, inc.id, inc.cls))
    return reg, events
