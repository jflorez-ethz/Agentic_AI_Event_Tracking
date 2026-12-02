"""Model-free chain (ARCHITECTURE.md, step I8, reduced): V3 filter -> rules and registry -> boards. No budget, no model,
no metrics. Local and deterministic: the same frames give the same windows, incidents, triage queue and board bytes.

    analysis frames (grey, 384 px, every 200 ms) --> SampleScorer (V3, I1) --> windows() / decide()
                                                 \\-> StillnessScorer (R2 signal) --> still_windows()
    windows + still reports --> incidents.process (R1, R2, registry, triage queue; I5)
    each sent window + native frames --> planche.compose (I7) --> JPEG

R2's mode comes from the camera's zone file (absent: triage), unless the caller forces one.
Optional R1 confirmation (cfg.r1_confirm, off by default): an R1 piece raises its pre-alert only if a pretrained
detector (RF-DETR Nano unless another detector is given) finds a person whose box centre lies in the piece's
forbidden cells, at the motion peak, else the first or the last instant of the window (native crop of the cells with
half a cell of margin). Otherwise it is kept in the registry's `rejected` list.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass

from .activity_filter import US, FilterParams, SampleScorer, windows
from .incidents import Zone, process
from .person_check import PERSON, crop_rect, keep, piece_rect
from .planche import compose, encode_jpeg, instants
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
    r1_confirm: bool = False  # off: the validated behaviour (R1 alerts on motion in a forbidden cell)
    r1_threshold: float = 0.3
    r2_confirm: bool = False  # off by default; on: an R2 piece needs a detected person, else it is dropped
    compose_boards: bool = True  # False: windows, incidents and queues only (counting calls without decoding frames)


def make_person_confirm(frame_at, detector, threshold: float = 0.3):
    """(window, piece) -> {"person", "t_us", "confidence", "detector", "checked_us"}."""
    def confirm(w, piece):
        first, peak, last = instants(w)
        checked = []
        for t in (peak, first, last):
            img = frame_at(t)
            H, W = img.shape[:2]
            x0, y0, x1, y1 = crop_rect(piece.cells, (W, H))
            boxes = [(b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0, b[4], b[5])
                     for b in detector(img[y0:y1, x0:x1].copy())]
            checked.append(t)
            rect = piece_rect(piece.cells, (W, H))
            if keep(boxes, rect, classes=PERSON, thr=threshold):
                best = max(b[4] for b in boxes if b[5] == "person" and b[4] >= threshold
                           and rect[0] <= (b[0] + b[2]) / 2 < rect[2] and rect[1] <= (b[1] + b[3]) / 2 < rect[3])
                return {"person": True, "t_us": t, "confidence": round(best, 3),
                        "detector": getattr(detector, "name", "detector"), "checked_us": checked}
        return {"person": False, "t_us": None, "confidence": None,
                "detector": getattr(detector, "name", "detector"), "checked_us": checked}
    return confirm


make_r1_confirm = make_person_confirm  # the name used before R2 had the same check


def run(frames, duration_us: int, frame_at, cfg: ChainConfig, detector=None):
    """frames: iterable of (time_us, grey analysis frame) in display order; frame_at(t_us): native frame for boards.
    detector: used only with cfg.r1_confirm (default RF-DETR Nano). Returns (result dict, {board name: JPEG bytes})."""
    scorer, still = SampleScorer(cfg.filter, cfg.source_size), StillnessScorer(cfg.still)
    samples, shares, times = [], [], []
    for t, grey in frames:
        samples.append(scorer(grey, source_time_us=int(t)))
        shares.append(still(grey))
        times.append(int(t))
    ws = windows(samples, duration_us, cfg.filter)
    reports = still_windows(shares, times, duration_us, cfg.still)
    mode = cfg.r2_mode or (cfg.zone.r2_mode if cfg.zone else "triage")
    confirm = None
    if cfg.r1_confirm or cfg.r2_confirm:
        if detector is None:
            from .person_detect import NanoDetector
            detector = NanoDetector()
        confirm = make_person_confirm(frame_at, detector, cfg.r1_threshold)
    reg, events = process(ws, cfg.camera, zone=cfg.zone, clock_start_s=cfg.clock_start_s, still=reports, r2_mode=mode,
                          r1_confirm=confirm if cfg.r1_confirm else None,
                          r2_confirm=confirm if cfg.r2_confirm else None)
    # Boards: every window V3 sent, and every window that carries a rule candidate (R2 triage item, R1 or R2
    # incident evidence). A candidate can sit in a window V3 did not send: a person who stopped makes no motion, which
    # is exactly what R2 is for. Its board is centred on the candidate's cells (focus), so the triage path always has
    # a board to send for each candidate.
    focus: dict[int, list] = {}
    for item in reg.triage:
        focus.setdefault(item["window"], []).extend(item["cells"])
    for inc in reg.incidents:
        for ev in inc.evidence:
            focus.setdefault(ev["window"], []).extend(ev["cells"])
    focus = {k: list(dict.fromkeys(v)) for k, v in focus.items()}
    boards, sent, by_window = {}, [], {}
    for w in ws:
        if not (w.send or w.index in focus):
            continue
        why = "+".join(x for x, on in (("sent", w.send), ("candidate", w.index in focus)) if on)
        entry = {"window": w.index, "start_s": w.start_us / US, "end_s": w.end_us / US, "reasons": w.reasons,
                 "available_at_s": None if w.available_at_us is None else w.available_at_us / US,
                 "active_cells": w.active_cells, "board": None}
        if cfg.compose_boards:
            board, meta = compose(w, frame_at, camera=cfg.camera, change_threshold=cfg.filter.change_threshold,
                                  focus_cells=focus.get(w.index, ()))
            jpg = encode_jpeg(board, cfg.jpeg_quality)
            name = f"{meta['id']}.jpg"
            boards[name] = jpg
            entry.update({"board": name, "board_sha256": hashlib.sha256(jpg).hexdigest(), "regions": meta["regions"],
                          "fallback_peak_cells": meta["fallback_peak_cells"]})
        if w.send:
            sent.append(entry)
        by_window[w.index] = {"board": entry["board"], "why": why, "regions": entry.get("regions", []),
                              "board_sha256": entry.get("board_sha256")}
    result = {"camera": cfg.camera, "duration_s": duration_us / US, "r2_mode": mode,
              "windows": len(ws), "windows_sent": sent, "boards_by_window": by_window,
              "incidents": [{**asdict(i), "rules": sorted({e["rule"] for e in i.evidence})} for i in reg.incidents],
              "triage": reg.triage,
              "r1_confirm": cfg.r1_confirm, "r2_confirm": cfg.r2_confirm, "rejected": reg.rejected,
              "events": [list(e) for e in events]}
    return result, boards
