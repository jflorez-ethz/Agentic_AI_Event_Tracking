"""Stillness signal for rule R2 (experiments/cv_filter/r2_still_plan.json). Local, no model call, no identity.

Why not V3's `changed`: V3's MOG2 uses the default learning rate 1/history (history = 600 samples = 120 s), and a new
value joins the background as soon as the old one's weight drops below backgroundRatio 0.9, so a still object stops
being foreground after history x ln(1/0.9) = 12.6 s; V3 also reads it at the window's last sample only. V3 is frozen
and keeps that behaviour. This module runs next to it, on the same grey frames, and does not touch its decisions.

Per sample (one grey frame every `step_ms`):
  long-memory MOG2 with an explicit learning rate alpha = 1 - backgroundRatio^(1 / n), n = memory_s / step, so that
  a still object stays foreground for about memory_s real seconds (the first `warmup_s` use 1 / (2 x frames) so the
  model initialises); a motion guard removes pixels that changed in the last 200 ms or 1 s; the remaining still
  foreground is opened 3 x 3, blobs >= min_blob_px are kept, and its share is taken per cell of the grid.
Per cell: a run starts when the share reaches cell_threshold and survives gaps <= gap_s. When it has lasted dwell_s
the cell is reported, then every heartbeat_s while the run lasts. More than global_cells cells at once is a global
change (lighting, camera moved): all runs reset, nothing is reported.
Per window: the cells reported at any sample of the window (`still_windows`).
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np

US = 1_000_000


@dataclass(frozen=True)
class StillParams:
    # Chosen on the development cameras by the frozen rule of r2_still_plan.json (r2_still.json, R2_STILL.md).
    memory_s: float = 60.0
    cell_threshold: float = 0.004
    dwell_s: float = 15.0
    step_ms: int = 200
    grid: int = 4
    blur_px: int = 5
    diff_threshold: int = 12
    min_blob_px: int = 12
    var_threshold: float = 16.0
    background_ratio: float = 0.9
    guard_s: float = 1.0
    warmup_s: float = 10.0
    gap_s: float = 2.0
    heartbeat_s: float = 60.0
    global_cells: int = 12
    window_us: int = 10 * US

    @property
    def alpha(self) -> float:
        n = self.memory_s * 1000 / self.step_ms
        return 1 - self.background_ratio ** (1 / n)


def cell_shares(mask, min_px, grid):
    """Share of each cell of a grid x grid partition covered by blobs of at least min_px pixels, row-major."""
    import cv2

    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros(count, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_px
    kept = keep[labels].astype(np.float32)
    return tuple(float(v) for v in cv2.resize(kept, (grid, grid), interpolation=cv2.INTER_AREA).ravel())


class StillnessScorer:
    """Stateful: feed grey frames in display order on the sample grid. Returns the per-cell still share."""

    def __init__(self, params: StillParams = StillParams()):
        import cv2

        self.p = params
        self.mog = cv2.createBackgroundSubtractorMOG2(history=max(1, round(1 / params.alpha)),
                                                      varThreshold=params.var_threshold, detectShadows=False)
        self.mog.setBackgroundRatio(params.background_ratio)
        self.kernel = np.ones((3, 3), np.uint8)
        self.past = deque(maxlen=max(1, round(params.guard_s * 1000 / params.step_ms)))  # past[0] = t - 1 s
        self.frames = 0

    def __call__(self, grey: np.ndarray) -> tuple[float, ...]:
        import cv2

        p = self.p
        g = cv2.GaussianBlur(grey, (p.blur_px, p.blur_px), 0)
        self.frames += 1
        warm = self.frames * p.step_ms / 1000 < p.warmup_s
        fg = self.mog.apply(g, learningRate=1 / (2 * self.frames) if warm else p.alpha) == 255
        moving = np.zeros(g.shape, bool)
        if self.past:
            moving |= cv2.absdiff(g, self.past[-1]) > p.diff_threshold
            moving |= cv2.absdiff(g, self.past[0]) > p.diff_threshold
        self.past.append(g)
        mask = cv2.morphologyEx((fg & ~moving).astype(np.uint8) * 255, cv2.MORPH_OPEN, self.kernel)
        return cell_shares(mask, p.min_blob_px, p.grid)


def reports(shares, times_us, params: StillParams = StillParams()) -> list[tuple[int, list[int]]]:
    """Per-cell dwell on a sequence of per-cell shares. Returns [(time_us, cells reported at that sample)]."""
    p = params
    n = p.grid * p.grid
    run_start, last_on, last_report = [None] * n, [None] * n, [None] * n
    out = []
    for sh, t in zip(shares, times_us):
        on = [v >= p.cell_threshold for v in sh]
        if sum(on) > p.global_cells:
            run_start, last_on, last_report = [None] * n, [None] * n, [None] * n
            continue
        cells = []
        for c in range(n):
            if on[c]:
                if run_start[c] is None or t - last_on[c] > p.gap_s * US:
                    run_start[c], last_report[c] = t, None
                last_on[c] = t
            elif run_start[c] is not None and t - last_on[c] > p.gap_s * US:
                run_start[c] = last_report[c] = None
            if run_start[c] is not None and on[c] and t - run_start[c] >= p.dwell_s * US:
                if last_report[c] is None or t - last_report[c] >= p.heartbeat_s * US:
                    last_report[c] = t
                    cells.append(c)
        if cells:
            out.append((t, cells))
    return out


def still_windows(shares, times_us, duration_us: int, params: StillParams = StillParams()) -> dict[int, list[int]]:
    """Window index -> cells reported at any sample inside that window (read over the whole window)."""
    out: dict[int, set] = {}
    for t, cells in reports(shares, times_us, params):
        k = int(t // params.window_us)
        if t < duration_us:
            out.setdefault(k, set()).update(cells)
    return {k: sorted(v) for k, v in sorted(out.items())}
