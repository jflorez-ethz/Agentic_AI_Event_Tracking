"""Model-free chain (ARCHITECTURE.md, step I8, reduced): V3 filter -> rules and registry -> boards. No budget, no model,
no metrics. Local and deterministic: the same frames give the same windows, incidents, triage queue and board bytes.

    analysis frames (grey, 384 px, every 200 ms) --> SampleScorer (V3, I1) --> windows() / decide()
                                                 \\-> StillnessScorer (R2 signal) --> still_windows()
    windows + still reports --> incidents.process (R1, R2, registry, triage queue; I5)
    each sent window + native frames --> planche.compose (I7) --> JPEG

R2's mode comes from the camera's zone file (absent: triage), unless the caller forces one.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass

from .activity_filter import US, FilterParams, SampleScorer, windows
from .incidents import Zone, process
from .planche import compose, encode_jpeg
from .stillness import StillnessScorer, StillParams, still_windows


@dataclass(frozen=True)
class ChainConfig:
    camera: str
    filter: FilterParams
    still: StillParams = StillParams()
    zone: Zone | None = None
    r2_mode: str | None = None  # None: the zone's mode, else "triage"
    clock_start_s: float = 0.0
    source_size: tuple[int, int] | None = None
    jpeg_quality: int = 90


def run(frames, duration_us: int, frame_at, cfg: ChainConfig):
    """frames: iterable of (time_us, grey analysis frame) in display order; frame_at(t_us): native frame for boards.
    Returns (result dict, {board file name: JPEG bytes})."""
    scorer, still = SampleScorer(cfg.filter, cfg.source_size), StillnessScorer(cfg.still)
    samples, shares, times = [], [], []
    for t, grey in frames:
        samples.append(scorer(grey, source_time_us=int(t)))
        shares.append(still(grey))
        times.append(int(t))
    ws = windows(samples, duration_us, cfg.filter)
    reports = still_windows(shares, times, duration_us, cfg.still)
    mode = cfg.r2_mode or (cfg.zone.r2_mode if cfg.zone else "triage")
    reg, events = process(ws, cfg.camera, zone=cfg.zone, clock_start_s=cfg.clock_start_s, still=reports, r2_mode=mode)
    boards, sent = {}, []
    for w in ws:
        if not w.send:
            continue
        board, meta = compose(w, frame_at, camera=cfg.camera, change_threshold=cfg.filter.change_threshold)
        jpg = encode_jpeg(board, cfg.jpeg_quality)
        name = f"{meta['id']}.jpg"
        boards[name] = jpg
        sent.append({"window": w.index, "start_s": w.start_us / US, "end_s": w.end_us / US, "reasons": w.reasons,
                     "available_at_s": None if w.available_at_us is None else w.available_at_us / US,
                     "active_cells": w.active_cells, "board": name, "board_sha256": hashlib.sha256(jpg).hexdigest(),
                     "regions": meta["regions"], "fallback_peak_cells": meta["fallback_peak_cells"]})
    result = {"camera": cfg.camera, "duration_s": duration_us / US, "r2_mode": mode,
              "windows": len(ws), "windows_sent": sent,
              "incidents": [{**asdict(i), "rules": sorted({e["rule"] for e in i.evidence})} for i in reg.incidents],
              "triage": reg.triage,
              "events": [list(e) for e in events]}
    return result, boards
