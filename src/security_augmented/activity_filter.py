"""Local activity filter in front of the first look (brief C1). FFmpeg + OpenCV, no model call, no identity.

For each 10 s first-look window it computes an activity score and decides whether the window is sent to the VLM.
It is a gate, not a detector: it only has to notice that something moves, not what it is. It is not wired into
the pipeline; experiments/cv_filter/replay.py replays it on the frozen KPI runs (C2).

Per sample (a 200 ms grid on the source clock, first frame at or after each tick, as the first look selects):
  motion  = share of the image in connected moving blobs: |grey(t) - grey(t - 200 ms)| > diff_threshold,
            opened 3x3, blobs >= min_blob_px (frame differencing; a person who stands still does not count).
  changed = share of the image in blobs that differ from a long-history MOG2 background (shadows off: the
            stationary-object trials showed a dark bag labelled shadow and a short history absorbing it).
Per window: score = max over the window of the minimum of `min_consecutive` consecutive motion values (one noisy
sample cannot open a window); `changed` is read at the window's last sample.

Per cell (ARCHITECTURE.md, step I1): every sample also keeps the grid x grid shares behind `motion` and `changed`
(`motion_cells`, `changed_cells`, row-major; one value when grid = 1), with motion == max(motion_cells) and
changed == max(changed_cells) exactly. Every window keeps the same rule applied cell by cell (`motion_cells`), the
last sample's `changed_cells`, `active_cells`, the cells whose own score reaches motion_threshold, and the peak
sample's own per-cell shares (`peak["motion_cells"]`). A cell's score
can only be lower than or equal to the window score (motion moving from cell to cell can open a window that no single
cell opens), so `active_cells` may be empty in an active window. The cells are recorded; no decision uses them.

Decision for window k, made when window k ends and only from frames up to that instant (causal):
  activity      score >= motion_threshold;
  post_buffer   one of the `post_windows` windows after an active one (the "after" state: a person who left a
                bag, a person lying still after a fall);
  still_change  quiet, but the still scene differs from the background (a left object, a person lying still),
                sent once and again every `change_heartbeat_windows` while it lasts; a new activity resets it;
  pre_buffer    window k-1 was not sent and activity in k starts less than `pre_s` after k's start: k-1 is sent
                late, when k ends (available_at_us records the delay).
The first window has no previous sample for its first frame and no warmed-up background; it is judged like any
other (no forced send), and the change test is off during `warmup_s`.

Provenance: every sample keeps display_index, PTS and source_time_us; every window keeps its peak sample and the
union box of its moving blobs in source pixels with the samples it came from. The box is recorded, never used to
crop: a crop policy would be a separate change to the first look.
"""
from __future__ import annotations

import resource
import subprocess
import time
from bisect import bisect_left
from dataclasses import asdict, dataclass, field
from fractions import Fraction

import numpy as np

US = 1_000_000


@dataclass(frozen=True)
class FilterParams:
    sample_step_ms: int = 200
    scale_width: int = 192
    blur_px: int = 5
    diff_threshold: int = 12
    min_blob_px: int = 12
    motion_threshold: float = 0.002
    min_consecutive: int = 2
    window_us: int = 10 * US
    pre_s: float = 2.0
    post_windows: int = 1
    mog2_history_s: float = 120.0
    mog2_var_threshold: float = 16.0
    change_threshold: float = 0.002
    change_heartbeat_windows: int = 6
    warmup_s: float = 5.0
    # Per-region score (MEVA_THRESHOLD.md): 1 = share of the whole image (the C2 frozen behaviour); G > 1 = the
    # largest share within any cell of a G x G grid, for motion and for the persistent change. With G > 1,
    # motion_threshold and change_threshold are shares of a cell.
    grid: int = 1

    def validate(self):
        if self.sample_step_ms <= 0 or self.window_us % (self.sample_step_ms * 1000):
            raise ValueError("the window must be a whole number of sample steps")
        if self.grid < 1:
            raise ValueError("grid must be >= 1")
        if self.min_consecutive < 1 or self.post_windows < 0 or self.change_heartbeat_windows < 1:
            raise ValueError("min_consecutive >= 1, post_windows >= 0, change_heartbeat_windows >= 1")
        if self.blur_px % 2 == 0:
            raise ValueError("blur_px must be odd")
        return self


@dataclass
class Sample:
    display_index: int
    pts: int
    source_time_us: int
    motion: float
    changed: float
    box: tuple[int, int, int, int] | None  # x0, y0, x1, y1 in source pixels, union of moving blobs
    motion_cells: tuple[float, ...] | None = None  # grid x grid shares, row-major; motion == max(motion_cells)
    changed_cells: tuple[float, ...] | None = None  # same for the persistent change


@dataclass
class Window:
    index: int
    start_us: int
    end_us: int
    samples: int
    score: float
    first_active_us: int | None
    changed: float
    peak: dict | None
    roi: dict | None
    send: bool = False
    reasons: list = field(default_factory=list)
    available_at_us: int | None = None
    motion_cells: list | None = None  # per-cell score, same rule as `score`, row-major
    changed_cells: list | None = None  # per-cell `changed`, at the last sample (zeros during warm-up)
    active_cells: list = field(default_factory=list)  # indices of cells whose own score >= motion_threshold


# ---------- per-sample signals ----------

def _blobs(mask, min_px):
    import cv2

    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = [s for s in stats[1:count] if s[cv2.CC_STAT_AREA] >= min_px]
    area = sum(int(s[cv2.CC_STAT_AREA]) for s in keep)
    if not keep:
        return area, None
    x0 = min(int(s[0]) for s in keep); y0 = min(int(s[1]) for s in keep)
    x1 = max(int(s[0] + s[2]) for s in keep); y1 = max(int(s[1] + s[3]) for s in keep)
    return area, (x0, y0, x1, y1)


def _cell_shares(mask, min_px, grid):
    """Share of each cell of a grid x grid partition covered by blobs of at least min_px pixels, row-major."""
    import cv2

    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros(count, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_px
    kept = keep[labels].astype(np.float32)
    return tuple(float(v) for v in cv2.resize(kept, (grid, grid), interpolation=cv2.INTER_AREA).ravel())


def _max_cell_share(mask, min_px, grid):
    """Largest share of any cell of a grid x grid partition covered by blobs of at least min_px pixels."""
    return max(_cell_shares(mask, min_px, grid))


class SampleScorer:
    """Stateful: feed grey frames in display order on the sample grid."""

    def __init__(self, params: FilterParams, source_size=None):
        import cv2

        self.p = params.validate()
        self.prev = None
        history = max(1, round(params.mog2_history_s * 1000 / params.sample_step_ms))
        self.mog = cv2.createBackgroundSubtractorMOG2(history=history, varThreshold=params.mog2_var_threshold,
                                                      detectShadows=False)
        self.kernel = np.ones((3, 3), np.uint8)
        self.source_size = source_size

    def __call__(self, grey: np.ndarray, *, display_index=0, pts=0, source_time_us=0) -> Sample:
        import cv2

        g = cv2.GaussianBlur(grey, (self.p.blur_px, self.p.blur_px), 0)
        total = g.shape[0] * g.shape[1]
        G = self.p.grid
        motion, box, motion_cells = 0.0, None, (0.0,) * (G * G)
        if self.prev is not None:
            mask = (cv2.absdiff(g, self.prev) > self.p.diff_threshold).astype(np.uint8) * 255
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)
            area, box = _blobs(mask, self.p.min_blob_px)
            if G == 1:
                motion = area / total
                motion_cells = (motion,)
            else:
                motion_cells = _cell_shares(mask, self.p.min_blob_px, G)
                motion = max(motion_cells)
        fg = (cv2.morphologyEx(self.mog.apply(g), cv2.MORPH_OPEN, self.kernel) == 255).astype(np.uint8) * 255
        if G == 1:
            changed = _blobs(fg, self.p.min_blob_px)[0] / total
            changed_cells = (changed,)
        else:
            changed_cells = _cell_shares(fg, self.p.min_blob_px, G)
            changed = max(changed_cells)
        self.prev = g
        if box is not None and self.source_size:
            sx, sy = self.source_size[0] / g.shape[1], self.source_size[1] / g.shape[0]
            box = (int(box[0] * sx), int(box[1] * sy), int(np.ceil(box[2] * sx)), int(np.ceil(box[3] * sy)))
        return Sample(display_index, pts, source_time_us, motion, changed, box, motion_cells, changed_cells)


# ---------- windows and decisions ----------

def windows(samples: list[Sample], duration_us: int, params: FilterParams) -> list[Window]:
    p, out = params, []
    n = -(-duration_us // p.window_us)
    for k in range(n):
        start, end = k * p.window_us, min((k + 1) * p.window_us, duration_us)
        inside = [s for s in samples if start <= s.source_time_us < end]
        runs = [min(x.motion for x in inside[i:i + p.min_consecutive])
                for i in range(len(inside) - p.min_consecutive + 1)] if inside else []
        score = max(runs, default=0.0)
        first = next((inside[i].source_time_us for i, v in enumerate(runs) if v >= p.motion_threshold), None)
        peak = max(inside, key=lambda s: s.motion, default=None)
        moving = [s for s in inside if s.box is not None and s.motion >= p.motion_threshold]
        roi = None
        if moving:
            roi = {"box_source_px": [min(s.box[0] for s in moving), min(s.box[1] for s in moving),
                                     max(s.box[2] for s in moving), max(s.box[3] for s in moving)],
                   "from_samples": [{"display_index": s.display_index, "pts": s.pts,
                                     "source_time_us": s.source_time_us} for s in moving]}
        last = inside[-1] if inside else None
        warm = last is not None and last.source_time_us >= p.warmup_s * US
        changed = last.changed if warm else 0.0
        motion_cells = changed_cells = None
        active_cells = []
        if inside and all(s.motion_cells is not None for s in inside):
            n_cells = len(inside[0].motion_cells)
            motion_cells = [round(max((min(x.motion_cells[c] for x in inside[i:i + p.min_consecutive])
                                       for i in range(len(inside) - p.min_consecutive + 1)), default=0.0), 6)
                            for c in range(n_cells)]
            active_cells = [c for c, v in enumerate(motion_cells) if v >= p.motion_threshold]
        if last is not None and last.changed_cells is not None:
            changed_cells = [round(v, 6) if warm else 0.0 for v in last.changed_cells]
        out.append(Window(k, start, end, len(inside), round(score, 6), first, round(changed, 6),
                          None if peak is None else {"display_index": peak.display_index, "pts": peak.pts,
                                                     "source_time_us": peak.source_time_us,
                                                     "motion": round(peak.motion, 6),
                                                     "motion_cells": None if peak.motion_cells is None
                                                     else [round(v, 6) for v in peak.motion_cells]}, roi,
                          motion_cells=motion_cells, changed_cells=changed_cells, active_cells=active_cells))
    return decide(out, params)


def decide(ws: list[Window], params: FilterParams) -> list[Window]:
    """Causal send / do-not-send decisions (module docstring). Mutates and returns the windows."""
    p = params
    last_active, last_change = None, None
    for w in ws:
        w.send, w.reasons, w.available_at_us = False, [], None
        active = w.score >= p.motion_threshold
        if active:
            w.reasons.append("activity")
            last_change = None
        elif last_active is not None and w.index - last_active <= p.post_windows:
            w.reasons.append("post_buffer")
        elif w.changed >= p.change_threshold and (last_change is None
                                                 or w.index - last_change >= p.change_heartbeat_windows):
            w.reasons.append("still_change")
            last_change = w.index
        if w.reasons:
            w.send, w.available_at_us = True, w.end_us
        if active:
            if (w.index > 0 and not ws[w.index - 1].send and w.first_active_us is not None
                    and w.first_active_us - w.start_us < p.pre_s * US):
                prev = ws[w.index - 1]
                prev.send, prev.available_at_us = True, w.end_us
                prev.reasons.append("pre_buffer")
            last_active = w.index
    return ws


# ---------- video ----------

def sample_video(video, params: FilterParams = FilterParams()):
    """Decode one ingested security_augmented Video on the sample grid. Returns (samples, measured compute)."""
    p = params.validate()
    wall, cpu = time.perf_counter(), time.process_time()
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    tb = Fraction(video.time_base_num, video.time_base_den)
    times = [int((pts - video.first_display_pts) * tb * US) for pts in video.frame_pts]
    wanted, t = set(), 0
    while t < video.duration_us:
        i = bisect_left(times, t)
        if i < len(times):
            wanted.add(i)
        t += p.sample_step_ms * 1000
    w = p.scale_width
    h = max(2, round(video.height * w / video.width / 2) * 2)
    proc = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", video.source_path, "-map", f"0:{video.stream_index}",
         "-fps_mode", "passthrough", "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "pipe:1"],
        stdout=subprocess.PIPE)
    scorer, samples, n = SampleScorer(p, (video.width, video.height)), [], 0
    while len(chunk := proc.stdout.read(w * h)) == w * h:
        if n in wanted:
            samples.append(scorer(np.frombuffer(chunk, np.uint8).reshape(h, w), display_index=n,
                                  pts=video.frame_pts[n], source_time_us=times[n]))
        n += 1
    if proc.wait() != 0 or n != len(video.frame_pts):
        raise RuntimeError(f"decoded {n} frames, PTS index has {len(video.frame_pts)}")
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    compute = {"wall_s": round(time.perf_counter() - wall, 3), "cpu_s_python": round(time.process_time() - cpu, 3),
               "cpu_s_ffmpeg": round(after.ru_utime + after.ru_stime - child.ru_utime - child.ru_stime, 3),
               "frames_decoded": n, "samples": len(samples)}
    return samples, compute


def run(video, params: FilterParams = FilterParams()) -> dict:
    """Filter one ingested Video: windows with decisions and provenance, and the measured compute time."""
    samples, compute = sample_video(video, params)
    ws = windows(samples, video.duration_us, params)
    return {
        "video": {"source_path": video.source_path, "sha256": video.sha256, "duration_us": video.duration_us,
                  "frames": compute["frames_decoded"], "size": [video.width, video.height]},
        "params": asdict(params),
        "windows": [asdict(x) for x in ws],
        "samples": len(samples),
        "compute": compute,
    }
