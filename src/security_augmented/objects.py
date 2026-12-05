"""Left-object branch (ARCHITECTURE.md version 1, section 7; step 2 of the plan). Local, no model call; RF-DETR Nano
is the only detector.

Four observations are kept apart: the deposit, the object staying still, the owner's absence, and abandonment as the
site means it. The branch measures the first three locally and leaves Gemini one question: is an object there that
was not there before? (hybrid.py, clause "object").

One piece per plausible object (ObjectPiece), anchored on <= 4 cells. It lives even while V3 closes the windows.
  creation        an R2 stillness onset whose piece the detector turned down (no person in it), or a Gemini
                  OBJECT_LEFT outside an object candidate (a hint, `hints`). A report that touches the anchor of a
                  piece still alive, or already asked, creates nothing (counted as a duplicate).
  still start     the R2 onset time minus the dwell (30 s): when the object became still.
  before image    the last buffered instant (every 5 s, kept 120 s) at least BEFORE_MARGIN (5 s) before the still
                  start, pinned at creation. The margin [E] is there because the still start is estimated (onset minus
                  dwell) and comes late: the stillness signal's motion guard delays a run by at least 1 s, so the
                  instant just before the estimate can already show the object (found on a synthetic box that
                  appears at 20 s: estimated start 21 s).
  observation     every 5 s, RF-DETR Nano on the anchor and its neighbouring cells: a person, nobody, or unknown
                  (no frame, detector error, the stillness light guard active within 1 s). At creation the buffered
                  instants of the last 120 s are observed too, so that the owner seen putting the object down counts.
  owner present   a person on 2 consecutive observations; a person on a single observation is a passer-by: counted,
                  and it does not reset the clock.
  absence clock   from the last "owner present" observation, even one before the still start; else from the still
                  start. 30 s of stillness and 60 s of absence are not added up.
  persistence     the anchor's grey crop now must be closer to its crop at the still start than to its crop on the
                  before image, by PERSIST_MARGIN grey levels [E]. Two misses in a row (nobody in front): "withdrawn".
  eligible        60 s since the last presence, the object persists, at least 8 "nobody" among the last 12
                  observations, no more than 15 s of "unknown" in a row. Otherwise the piece waits; when only the
                  observations are missing it is marked "owner unknown".
  owner returns   the clock restarts (an eligible piece not yet asked goes back to watching).
  surrounded      someone stays next to it for 5 minutes: closed "surrounded, not evaluated", counted. The branch is
                  blind to a bag left in the middle of a dense crowd.
  light check     at eligibility, before any question, the before image and the current image are compared on a grey
                  copy of the whole frame (change_features). The piece is closed "light_change", without a question,
                  when the change looks like light rather than an object: diffuse (fewer than LIGHT_CONCENTRATION_MIN of
                  the changed pixels change strongly) or not localised (the anchor changes less than LIGHT_LOCALITY_MIN
                  times the median of its neighbouring cells). An object adds a sharp, local change; a light change
                  shifts many pixels a little, the neighbours as much as the anchor. At eligibility nobody has been seen
                  near the anchor for 60 s, so the neighbouring cells are quiet unless the light changed. Thresholds
                  [E] set on the development cameras (G509, G301, G299, G341) and on synthetic scenes only: G509's three
                  questions of step 2, which showed no object, have concentration <= 0.001 and locality <= 1.28; a
                  real local change (G301's garage door) 0.80 and 13.9. Without a frame, no check (never a silent
                  drop). Limit: an object of low contrast with its background (< 25 grey levels) is taken for light.
  active pieces   at most 4 per camera; a newer piece waits for a free slot (its before image is already pinned).
Questions (7.3): one per piece, at eligibility, through an hourly cap per camera (ObjectBudget: sliding 3,600 s,
persistent when given a path). The 12th question goes, the 13th waits: the piece stays eligible, marked "not sent",
and goes as soon as a debit expires if the object still persists; the delay is counted. The question rides on the
window that holds its time (a new paid window only if V3 or R1 did not send it already: `extra_window`). After its
question a piece is no longer observed, and later reports on its anchor create nothing (limit of version 1).
"""
from __future__ import annotations

import json
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from pathlib import Path

US = 1_000_000
OBS_STEP_US = 5 * US
BUFFER_US = 120 * US
ABSENCE_US = 60 * US
SURROUNDED_US = 300 * US
LAST_OBS = 12
MIN_ABSENT = 8
MAX_UNKNOWN_RUN = 3  # 15 s at one observation every 5 s
MAX_ACTIVE = 4
CAP_PER_HOUR = 12
CAP_WINDOW_US = 3600 * US
PERSIST_MARGIN = 2.0  # grey levels [E]
WITHDRAW_AFTER = 2  # persistence misses in a row [E]
LIGHT_GUARD_US = 1 * US
BEFORE_MARGIN_US = 5 * US  # [E], see the module docstring
LIGHT_CONCENTRATION_MIN = 0.10  # [E] strong / mild changed pixels below this: diffuse change, light
LIGHT_LOCALITY_MIN = 2.0  # [E] strong share of the anchor / of its neighbours below this: not localised, light
LIGHT_EDGE_PX_MIN = 12  # [E] fewer sharp-edged changed pixels than this in the anchor: no contour, light
EDGE_GREY = 12.0  # gradient of the difference image, grey levels per pixel at CHECK_WIDTH, counted as a sharp edge
STRONG_GREY, MILD_GREY = 25, 6  # grey-level changes counted as strong and as mild
CHECK_WIDTH = 192  # width of the grey copy of the frame used by the light check
ALIVE = ("waiting_slot", "watching", "eligible")


def neighbours(cells, grid: int = 4) -> list[int]:
    """The cells and their 8-neighbours."""
    out = set()
    for c in cells:
        r, q = divmod(c, grid)
        for dr in (-1, 0, 1):
            for dq in (-1, 0, 1):
                if 0 <= r + dr < grid and 0 <= q + dq < grid:
                    out.add((r + dr) * grid + q + dq)
    return sorted(out)


def change_features(before, now, cells, grid: int = 4) -> dict:
    """Change between two grey frames of the same size (H x W arrays, CHECK_WIDTH wide), seen from the anchor `cells`.
      concentration  share of anchor pixels changed by more than STRONG_GREY / share changed by more than MILD_GREY
                     (0 when nothing changed): low when many pixels change a little, as with light;
      locality       (strong share in the anchor + 0.001) / (median strong share of the neighbouring cells + 0.001):
                     about 1 when the neighbours change as much as the anchor;
      edge_px        anchor pixels where the change itself has a sharp edge (gradient of the difference image >=
                     EDGE_GREY per pixel): an object has a contour, a light spot or a brightness shift has none.
    light_like when any of the three says light. Strong shares, not means, so that a small object (a few pixels of a
    cell) still counts as local."""
    import cv2
    import numpy as np
    before, now = np.asarray(before, np.float32), np.asarray(now, np.float32)
    H, W = before.shape
    diff = now - before
    d = np.abs(diff)
    grad = np.hypot(cv2.Sobel(diff, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(diff, cv2.CV_32F, 0, 1, ksize=3)) / 8.0

    def cell(a, c):
        r, q = divmod(c, grid)
        return a[r * H // grid:(r + 1) * H // grid, q * W // grid:(q + 1) * W // grid]
    anchor = np.concatenate([cell(d, c).ravel() for c in cells])
    anchor_grad = np.concatenate([cell(grad, c).ravel() for c in cells])
    ring = [c for c in neighbours(cells, grid) if c not in cells]
    strong = float((anchor > STRONG_GREY).mean())
    mild = float((anchor > MILD_GREY).mean())
    ring_strong = float(np.median([(cell(d, c) > STRONG_GREY).mean() for c in ring])) if ring else 0.0
    concentration = strong / mild if mild > 0 else 0.0
    locality = (strong + 0.001) / (ring_strong + 0.001)
    edge_px = int((anchor_grad >= EDGE_GREY).sum())
    return {"strong_share": round(strong, 4), "ring_strong_share": round(ring_strong, 4),
            "concentration": round(concentration, 4), "locality": round(locality, 3), "edge_px": edge_px,
            "light_like": (concentration < LIGHT_CONCENTRATION_MIN or locality < LIGHT_LOCALITY_MIN
                           or edge_px < LIGHT_EDGE_PX_MIN)}


@dataclass
class Observation:
    t_us: int
    person: bool | None  # None: unknown
    persistent: bool | None = None  # None: not evaluated (before the still start, someone in front, unknown)
    why_unknown: str | None = None


@dataclass
class ObjectPiece:
    id: str
    camera: str
    cells: list  # the anchor, fixed
    created_us: int
    still_start_us: int
    before_us: int | None
    source: str = "r2"  # "r2" or "hint"
    window: int | None = None  # the window that created it
    state: str = "waiting_slot"  # waiting_slot, watching, eligible, asked, withdrawn, surrounded, ended
    activated_us: int | None = None
    observations: list = field(default_factory=list)
    last_presence_us: int | None = None
    eligible_us: int | None = None
    question_us: int | None = None
    question_window: int | None = None
    delayed_us: int = 0  # how long the cap held the question back
    not_sent: bool = False  # eligible, held back by the cap
    owner_unknown: bool = False
    passers: int = 0
    duplicates: int = 0
    closed_us: int | None = None
    light: dict | None = None  # the light check at eligibility (change_features), None when not made
    _person_run: int = 0
    _presence_since: int | None = None
    _misses: int = 0
    _persistent: bool | None = None

    @property
    def clock_from_us(self) -> int:
        return self.last_presence_us if self.last_presence_us is not None else self.still_start_us

    def feed(self, o: Observation) -> None:
        """One observation, in time order (the automaton; no image here)."""
        if self.state not in ("watching", "eligible"):
            return
        self.observations.append(o)
        if o.person is True:
            self._person_run += 1
            if self._presence_since is None:
                self._presence_since = o.t_us
            if self._person_run >= 2:  # the owner (or someone) stays: the clock restarts
                self.last_presence_us = o.t_us
                if self.state == "eligible":
                    self.state, self.eligible_us, self.not_sent = "watching", None, False
            if o.t_us - self._presence_since >= SURROUNDED_US:
                self.state, self.closed_us = "surrounded", o.t_us
                return
        elif o.person is False:
            if self._person_run == 1:
                self.passers += 1
            self._person_run, self._presence_since = 0, None
            if o.persistent is not None:
                self._persistent = o.persistent
                self._misses = 0 if o.persistent else self._misses + 1
                if self._misses >= WITHDRAW_AFTER:
                    self.state, self.closed_us = "withdrawn", o.t_us
                    return
        if self.state == "watching" and o.t_us >= self.created_us:
            self._check_eligible(o.t_us)

    def _check_eligible(self, t: int) -> None:
        if t - self.clock_from_us < ABSENCE_US or self._persistent is not True:
            return
        last = [x for x in self.observations if x.t_us <= t][-LAST_OBS:]
        absent = sum(x.person is False for x in last)
        run = longest = 0
        for x in last:
            run = run + 1 if x.person is None else 0
            longest = max(longest, run)
        if len(last) >= LAST_OBS and absent >= MIN_ABSENT and longest <= MAX_UNKNOWN_RUN:
            self.state, self.eligible_us, self.owner_unknown = "eligible", t, False
        else:
            self.owner_unknown = True

    def to_json(self) -> dict:
        d = {k: v for k, v in asdict(self).items() if not k.startswith("_")}
        d["observations"] = len(self.observations)
        d["absent_observations"] = sum(o.person is False for o in self.observations)
        d["unknown_observations"] = sum(o.person is None for o in self.observations)
        return d


class ObjectBudget:
    """At most `cap` object questions per camera in any 3,600 s (None: no cap). Debits are kept in a JSON file when
    a path is given, so that a restart does not reset the count."""

    def __init__(self, cap: int | None = CAP_PER_HOUR, path=None):
        self.cap, self.path = cap, (Path(path) if path else None)
        self.debits: dict[str, list[int]] = {}
        if self.path and self.path.exists():
            self.debits = json.loads(self.path.read_text())

    def _live(self, camera: str, t_us: int) -> list[int]:
        return [d for d in self.debits.get(camera, []) if t_us - d < CAP_WINDOW_US]

    def allows(self, camera: str, t_us: int) -> bool:
        return self.cap is None or len(self._live(camera, t_us)) < self.cap

    def debit(self, camera: str, t_us: int) -> None:
        self.debits[camera] = self._live(camera, t_us) + [t_us]
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.debits) + "\n")


def onset_times(reports) -> dict[int, list[int]]:
    """cell -> onset times (stillness.reports: (t, cells, onsets))."""
    out: dict[int, list[int]] = {}
    for t, _, onsets in reports:
        for c in onsets:
            out.setdefault(c, []).append(int(t))
    return out


def light_guard_times(shares, times_us) -> list[int]:
    """Sample times where the stillness light guard fired (NaN shares)."""
    import math
    return [int(t) for s, t in zip(shares, times_us) if any(isinstance(v, float) and math.isnan(v) for v in s)]


class ObjectTracker:
    """Drives the pieces over a camera's video: creations, slots, observations every 5 s, the cap.

    observe(t_us, cells) -> True (a person), False (nobody) or None (unknown) on the anchor and its neighbours;
    crop(t_us, cells) -> a small grey array of the anchor (for persistence), or None. Both default to RF-DETR Nano
    and the native frames when built with `from_frames`."""

    def __init__(self, camera: str, observe, crop, *, duration_us: int, dwell_us: int = 30 * US, grid: int = 4,
                 light_times=(), budget: ObjectBudget | None = None, max_active: int = MAX_ACTIVE, frame_grey=None):
        """frame_grey(t_us) -> grey copy of the whole frame (CHECK_WIDTH wide) for the light check, or None."""
        self.camera, self.observe, self.crop, self.frame_grey = camera, observe, crop, frame_grey
        self.duration_us, self.dwell_us, self.grid = duration_us, dwell_us, grid
        self.light = sorted(light_times)
        self.budget = budget if budget is not None else ObjectBudget()
        self.max_active = max_active
        self.pieces: list[ObjectPiece] = []
        self.duplicates = 0
        self._refs: dict[str, tuple] = {}

    @classmethod
    def from_frames(cls, camera, frame_at, detector, size, *, threshold: float = 0.3, **kw):
        import cv2
        import numpy as np

        from .person_check import PERSON, crop_rect, keep, piece_rect
        cache: OrderedDict = OrderedDict()

        def frame(t):
            if t not in cache:
                cache[t] = frame_at(t)
                if len(cache) > 64:
                    cache.popitem(last=False)
            return cache[t]

        def observe(t, cells):
            try:
                img = frame(t)
                H, W = img.shape[:2]
                region = neighbours(cells, kw.get("grid", 4))
                x0, y0, x1, y1 = crop_rect(region, (W, H), kw.get("grid", 4), margin=0.0)
                boxes = [(b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0, b[4], b[5])
                         for b in detector(img[y0:y1, x0:x1].copy())]
                return keep(boxes, piece_rect(region, (W, H), kw.get("grid", 4)), classes=PERSON, thr=threshold)
            except Exception:  # no frame, detector error: unknown, never "nobody"
                return None

        def crop(t, cells):
            try:
                img = frame(t)
                H, W = img.shape[:2]
                x0, y0, x1, y1 = crop_rect(cells, (W, H), kw.get("grid", 4), margin=0.0)
                g = img[y0:y1, x0:x1]
                g = g.mean(axis=2) if g.ndim == 3 else g
                return cv2.resize(np.asarray(g, np.float32), (64, 36), interpolation=cv2.INTER_AREA)
            except Exception:
                return None

        def frame_grey(t):
            try:
                img = frame(t)
                g = img.mean(axis=2) if img.ndim == 3 else img
                h = max(1, round(g.shape[0] * CHECK_WIDTH / g.shape[1]))
                return cv2.resize(np.asarray(g, np.float32), (CHECK_WIDTH, h), interpolation=cv2.INTER_AREA)
            except Exception:
                return None
        return cls(camera, observe, crop, frame_grey=frame_grey, **kw)

    # ----- helpers -----
    def _light(self, t: int) -> bool:
        import bisect
        i = bisect.bisect_left(self.light, t - LIGHT_GUARD_US)
        return i < len(self.light) and self.light[i] <= t + LIGHT_GUARD_US

    def _persistent(self, p: ObjectPiece, t: int):
        import numpy as np
        if t < p.still_start_us or p.before_us is None:
            return None
        if p.id not in self._refs:
            self._refs[p.id] = (self.crop(p.still_start_us, p.cells), self.crop(p.before_us, p.cells))
        start, before = self._refs[p.id]
        now = self.crop(t, p.cells)
        if start is None or before is None or now is None:
            return None
        return float(np.abs(now - start).mean()) + PERSIST_MARGIN <= float(np.abs(now - before).mean())

    def _observe(self, p: ObjectPiece, t: int) -> None:
        if self._light(t):
            p.feed(Observation(t, None, None, "light_guard"))
            return
        person = self.observe(t, p.cells)
        if person is None:
            p.feed(Observation(t, None, None, "no_frame_or_detector"))
            return
        p.feed(Observation(t, bool(person), None if person else self._persistent(p, t)))

    def _activate(self, p: ObjectPiece, t: int) -> None:
        p.state, p.activated_us = "watching", t
        first = max(0, (t - BUFFER_US) // OBS_STEP_US * OBS_STEP_US)
        for tb in range(first, t, OBS_STEP_US):  # the buffered instants: the owner seen putting it down counts
            self._observe(p, tb)

    # ----- creation -----
    def _alive_on(self, cells) -> ObjectPiece | None:
        for p in self.pieces:
            if (p.state in ALIVE or p.state == "asked") and set(p.cells) & set(cells):
                return p
        return None

    def create(self, cells, created_us: int, still_start_us: int, *, source="r2", window=None) -> ObjectPiece | None:
        cells = sorted(cells)
        dup = self._alive_on(cells)
        if dup is not None:
            dup.duplicates += 1
            self.duplicates += 1
            return None
        before = (still_start_us - BEFORE_MARGIN_US - 1) // OBS_STEP_US * OBS_STEP_US
        before = before if before >= 0 and before >= created_us - BUFFER_US else None  # out of the buffer: lost
        p = ObjectPiece(f"{self.camera}-obj-{len(self.pieces) + 1:03d}", self.camera, cells, created_us,
                        still_start_us, before, source, window)
        self.pieces.append(p)
        return p

    def run(self, creations) -> list[ObjectPiece]:
        """creations: [(created_us, cells, still_start_us, source, window)], any order. Walks the video in 5 s
        steps: creations, slot activations, observations, eligibility, questions."""
        pending = sorted(creations, key=lambda c: (c[0], tuple(c[1])))
        i = 0
        for t in range(0, self.duration_us + 1, OBS_STEP_US):
            while i < len(pending) and pending[i][0] <= t:
                created, cells, start, source, window = pending[i]
                self.create(cells, created, start, source=source, window=window)
                i += 1
            for p in self.pieces:  # free slots go to the oldest waiting pieces
                if p.state == "waiting_slot" and sum(q.state in ("watching", "eligible") for q in self.pieces) \
                        < self.max_active:
                    self._activate(p, t)
            for p in self.pieces:
                if p.state in ("watching", "eligible") and p.activated_us is not None:
                    self._observe(p, t)
                if p.state == "eligible" and p.light is None and self._light_change(p, t):
                    continue
                if p.state == "eligible":
                    self._ask(p, t)
        for p in self.pieces:
            if p.state in ALIVE:
                p.state, p.closed_us = "ended" if p.state != "eligible" else "eligible_at_end", self.duration_us
        return self.pieces

    def _light_change(self, p: ObjectPiece, t: int) -> bool:
        """The light check, once, at the first eligibility: closes the piece "light_change" when light-like."""
        if self.frame_grey is None or p.before_us is None:
            return False
        before, now = self.frame_grey(p.before_us), self.frame_grey(t)
        if before is None or now is None or before.shape != now.shape:
            return False
        p.light = {**change_features(before, now, p.cells, self.grid), "t_us": t}
        if p.light["light_like"]:
            p.state, p.closed_us = "light_change", t
            return True
        return False

    def _ask(self, p: ObjectPiece, t: int) -> None:
        if not self.budget.allows(self.camera, t):
            p.not_sent = True
            return
        self.budget.debit(self.camera, t)
        p.state, p.question_us, p.not_sent = "asked", t, False
        p.delayed_us = t - p.eligible_us
        p.question_window = int(min(t, self.duration_us - 1) // (10 * US))


def questions(pieces) -> dict[int, list[dict]]:
    """window -> object candidates for hybrid.window_union: cells and the piece's metadata."""
    out: dict[int, list[dict]] = {}
    for p in pieces:
        if p.state == "asked":
            out.setdefault(p.question_window, []).append({"cells": p.cells, "object": meta(p)})
    return out


def meta(p: ObjectPiece) -> dict:
    """What the alert and the board need of a piece."""
    return {"piece": p.id, "source": p.source, "created_us": p.created_us, "still_start_us": p.still_start_us,
            "before_us": p.before_us, "last_presence_us": p.last_presence_us, "eligible_us": p.eligible_us,
            "question_us": p.question_us, "delayed_us": p.delayed_us, "passers": p.passers}


def summary(pieces, *, hours: float, duplicates: int = 0) -> dict:
    states: dict[str, int] = {}
    for p in pieces:
        states[p.state] = states.get(p.state, 0) + 1
    asked = [p for p in pieces if p.state == "asked"]
    return {"pieces": len(pieces), "duplicates": duplicates, "states": states,
            "eligible": sum(p.eligible_us is not None or p.state == "asked" for p in pieces),
            "questions": len(asked), "questions_per_hour": round(len(asked) / hours, 2) if hours else None,
            "delayed_questions": sum(p.delayed_us > 0 for p in asked),
            "owner_unknown": sum(p.owner_unknown for p in pieces), "passers": sum(p.passers for p in pieces)}


def cap_comparison(eligible_times_us, caps=(6, 12, 24, None)) -> dict:
    """Questions sent within the run for each cap, from eligibility times alone (each question taken as soon as
    the cap allows, the object assumed to persist): an upper bound for the comparison of 7.3."""
    out = {}
    for cap in caps:
        b, sent, delays = ObjectBudget(cap), 0, []
        waiting = []
        for t in sorted(eligible_times_us):
            waiting.append(t)
            still = []
            for w in waiting:
                if b.allows("c", t):
                    b.debit("c", t)
                    sent += 1
                    delays.append(t - w)
                else:
                    still.append(w)
            waiting = still
        out[str(cap)] = {"sent": sent, "held_back": len(waiting), "max_delay_s": max(delays, default=0) / US}
    return out
