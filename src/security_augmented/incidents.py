"""Local rules and incident registry (ARCHITECTURE.md, step I5). No model call, no network, no identity.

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

Registry:
  merge          a candidate joins an open incident of the same camera and class when one of its cells is equal or
                 adjacent (8-neighbourhood on the grid) to one of the incident's cells and it starts less than
                 `merge_gap_us` (60 s) after the incident's last window ended. One incident = one verification
                 request later (step I6).
  lock           an incident stays open until a human acknowledges it. Nothing else closes it: neither time, nor the
                 background absorbing the object, nor a model label ("not_confirmed" is recorded, never a closure).
Every incident keeps the windows and reasons it came from.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

US = 1_000_000
DAY_S = 24 * 3600

INTRUSION, IMMOBILE = "intrusion", "immobile"
CRITICAL = frozenset({INTRUSION, IMMOBILE, "fall", "assault"})
VERIFICATION_LABELS = ("confirmed", "not_confirmed")


# ---------- zones ----------

@dataclass(frozen=True)
class Zone:
    """Forbidden cells and hours for one camera. Hours are [start, end) pairs of seconds since midnight; an end
    lower than its start wraps past midnight. No forbidden hour means the mask is never armed."""
    camera: str
    grid: int
    forbidden: tuple[bool, ...]
    hours: tuple[tuple[int, int], ...]

    def armed(self, clock_s: float) -> bool:
        t = clock_s % DAY_S
        return any(a <= t < b if a <= b else (t >= a or t < b) for a, b in self.hours)


def _hhmm(s: str) -> int:
    h, m = s.split(":")
    if not (0 <= int(h) <= 24 and 0 <= int(m) < 60):
        raise ValueError(f"bad time {s!r}")
    return int(h) * 3600 + int(m) * 60


def load_zone(path) -> Zone:
    """Read a zones/<camera>.json file: {"camera", "grid", "forbidden_cells": [16 booleans, row-major],
    "forbidden_hours": [["22:00", "06:00"], ...]}. Other keys (validated_by, note) are kept by the file only."""
    d = json.loads(Path(path).read_text())
    grid, cells = int(d["grid"]), d["forbidden_cells"]
    if len(cells) != grid * grid or not all(isinstance(c, bool) for c in cells):
        raise ValueError(f"{path}: forbidden_cells must hold {grid * grid} booleans")
    return Zone(d["camera"], grid, tuple(cells), tuple((_hhmm(a), _hhmm(b)) for a, b in d["forbidden_hours"]))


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
    verification: str | None = None  # "confirmed" / "not_confirmed", label only
    acknowledged_by: str | None = None
    acknowledged_at_us: int | None = None


def adjacent(a: int, b: int, grid: int) -> bool:
    return abs(a // grid - b // grid) <= 1 and abs(a % grid - b % grid) <= 1


class Registry:
    def __init__(self, grid: int = 4, merge_gap_us: int = 60 * US):
        self.grid, self.merge_gap_us = grid, merge_gap_us
        self.incidents: list[Incident] = []

    def _match(self, c: Candidate) -> Incident | None:
        for inc in reversed(self.incidents):
            if (inc.state == "open" and inc.camera == c.camera and inc.cls == c.cls
                    and c.start_us - inc.last_end_us < self.merge_gap_us
                    and any(adjacent(a, b, self.grid) for a in inc.cells for b in c.cells)):
                return inc
        return None

    def add(self, c: Candidate) -> tuple[str, Incident]:
        """Returns ("opened" | "merged", incident). Only an opened intrusion carries a pre-alert."""
        ev = {"window": c.window, "rule": c.rule, "start_us": c.start_us, "end_us": c.end_us}
        inc = self._match(c)
        if inc is not None:
            inc.cells = sorted(set(inc.cells) | set(c.cells))
            inc.last_end_us = max(inc.last_end_us, c.end_us)
            inc.evidence.append(ev)
            return "merged", inc
        inc = Incident(f"{c.camera}-{len(self.incidents) + 1:04d}", c.cls, c.camera, sorted(set(c.cells)),
                       c.start_us, c.end_us, evidence=[ev],
                       pre_alert_at_us=c.end_us if c.cls == INTRUSION else None)
        self.incidents.append(inc)
        return "opened", inc

    def label(self, incident_id: str, verification: str) -> Incident:
        """Record a model's verification. It never changes the state."""
        if verification not in VERIFICATION_LABELS:
            raise ValueError(f"verification must be one of {VERIFICATION_LABELS}")
        inc = self.get(incident_id)
        inc.verification = verification
        return inc

    def acknowledge(self, incident_id: str, by: str, at_us: int) -> Incident:
        """The only way an incident is closed: a named human, timestamped."""
        if not by:
            raise ValueError("an acknowledgement needs the operator who made it")
        inc = self.get(incident_id)
        inc.state, inc.acknowledged_by, inc.acknowledged_at_us = "acknowledged", by, at_us
        return inc

    def get(self, incident_id: str) -> Incident:
        return next(i for i in self.incidents if i.id == incident_id)

    def open(self) -> list[Incident]:
        return [i for i in self.incidents if i.state == "open"]

    def to_json(self) -> list[dict]:
        return [asdict(i) for i in self.incidents]


def process(ws, camera: str, *, zone: Zone | None = None, clock_start_s: float = 0.0, still: dict | None = None,
            registry: Registry | None = None) -> tuple[Registry, list[tuple]]:
    """Feed windows in order through R1, R2 and the registry. still: window index -> cells from
    stillness.still_windows. Returns the registry and the events [(window index, "opened" | "merged", incident id,
    class)]."""
    reg = registry or Registry(grid=zone.grid if zone else 4)
    still = still or {}
    events = []
    for w in ws:
        for c in rules(w, camera, zone=zone, clock_start_s=clock_start_s, still_cells=still.get(_get(w, "index"), ())):
            kind, inc = reg.add(c)
            events.append((c.window, kind, inc.id, inc.cls))
    return reg, events
