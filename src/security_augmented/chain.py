"""Model-free chain (ARCHITECTURE.md, step I8, reduced): V3 filter -> rules and registry -> boards. No budget, no model,
no metrics. Local and deterministic: the same frames give the same windows, incidents, triage queue and board bytes.

    analysis frames (grey, 384 px, every 200 ms) --> SampleScorer (V3, I1) --> windows() / decide()
                                                 \\-> StillnessScorer (R2 signal) --> still_windows()
    windows + still reports --> incidents.process (R1, R2, registry, triage queue; I5)
    each sent window + native frames --> planche.compose (I7) --> JPEG

R2's mode comes from the camera's zone file (absent: triage), unless the caller forces one.

Hybrid path (cfg.hybrid, ARCHITECTURE.md version 1, step 1; hybrid.py): R2 is in triage mode and every R2 piece is
routed by the person detector (a person: "person still" candidate; nobody: waiting for the object automaton of step
2). The windows to send are the union of V3's sent windows and the windows claimed by a rule (hybrid.window_union);
each gets one board whose zooms are named Z1-Z3 and ordered R1, person, object, then V3's own cells. The result gains
"hybrid": the windows with their reasons, pieces, board and regions; hybrid.plan turns it into calls.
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
from .stillness import StillnessScorer, StillParams, reports as still_reports, still_windows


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
    hybrid: bool = False  # the hybrid path: union of reasons per window, Z1-Z3 zooms, R2 routed by the detector
    objects: bool = True  # hybrid only: the left-object branch (objects.py) on R2 pieces without a person
    object_cap: int | None = 12  # object questions per camera-hour (None: no cap)
    object_budget_path: str | None = None  # where the cap's debits persist across restarts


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


def run(frames, duration_us: int, frame_at, cfg: ChainConfig, detector=None, objects: dict | None = None,
        object_hints=()):
    """frames: iterable of (time_us, grey analysis frame) in display order; frame_at(t_us): native frame for boards.
    detector: used with cfg.r1_confirm, cfg.r2_confirm or cfg.hybrid (default RF-DETR Nano). objects (hybrid only):
    window index -> list of cell lists or {"cells", "object"}, object candidates given by the caller; with
    cfg.objects the left-object branch adds its own. object_hints: [{"t_us", "cells"}], Gemini's OBJECT_LEFT outside
    an object candidate (hybrid registry.secondary), each creating a piece. Returns (result dict,
    {board name: JPEG bytes})."""
    scorer, still = SampleScorer(cfg.filter, cfg.source_size), StillnessScorer(cfg.still)
    samples, shares, times = [], [], []
    for t, grey in frames:
        samples.append(scorer(grey, source_time_us=int(t)))
        shares.append(still(grey))
        times.append(int(t))
    ws = windows(samples, duration_us, cfg.filter)
    reports = still_windows(shares, times, duration_us, cfg.still)
    mode = "triage" if cfg.hybrid else cfg.r2_mode or (cfg.zone.r2_mode if cfg.zone else "triage")
    r2_check = cfg.r2_confirm or cfg.hybrid
    confirm = None
    if cfg.r1_confirm or r2_check:
        if detector is None:
            from .person_detect import NanoDetector
            detector = NanoDetector()
        confirm = make_person_confirm(frame_at, detector, cfg.r1_threshold)
    reg, events = process(ws, cfg.camera, zone=cfg.zone, clock_start_s=cfg.clock_start_s, still=reports, r2_mode=mode,
                          r1_confirm=confirm if cfg.r1_confirm else None,
                          r2_confirm=confirm if r2_check else None)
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
    prefix, union, side, tracker, row_instants = "R", None, None, None, {}
    if cfg.hybrid:
        from .hybrid import focus as hybrid_focus, window_union
        objects = {int(k): list(v) for k, v in (objects or {}).items()}
        if cfg.objects:
            tracker = _object_branch(reg, shares, times, duration_us, frame_at, detector, cfg, object_hints)
            from .objects import questions
            for k, v in questions(tracker.pieces).items():
                objects.setdefault(k, []).extend(v)
        union, side = window_union(ws, reg, objects)
        by_index = {x.index: x for x in ws}
        focus = {e["window"]: hybrid_focus(e, by_index[e["window"]]) for e in union}
        prefix = "Z"
        for e in union:  # the object row: before the deposit, the start of the stillness, the window's last instant
            for p, (rep_cell, role) in zip(e["pieces"], focus[e["window"]]):
                o = p.get("object")
                if role == "object" and o and o.get("before_us") is not None:
                    last = instants(by_index[e["window"]])[2]
                    row_instants.setdefault(e["window"], {})[rep_cell] = [o["before_us"], o["still_start_us"], last]
    elif objects:
        raise ValueError("object candidates need the hybrid path")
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
                                  focus_cells=focus.get(w.index, ()), zoom_prefix=prefix,
                                  row_instants=row_instants.get(w.index))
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
              "events": [list(e) for e in events], "hybrid_path": cfg.hybrid}
    if cfg.hybrid:
        for e in union:
            b = by_window[e["window"]]
            e["board"] = b["board"]
            if cfg.compose_boards:
                e["board_sha256"], e["regions"] = b["board_sha256"], b["regions"]
        result["clock_start_s"] = cfg.clock_start_s
        result["hybrid"] = {"windows": union, **side, "v3_windows": sum("V3" in e["reasons"] for e in union),
                            "frame_size": list(cfg.source_size) if cfg.source_size else None,
                            "object_branch": None if tracker is None else {
                                "pieces": [p.to_json() for p in tracker.pieces], "duplicates": tracker.duplicates,
                                "cap": cfg.object_cap},
                            "rule_only_windows": sum("V3" not in e["reasons"] for e in union)}
    return result, boards


def _object_branch(reg, shares, times, duration_us, frame_at, detector, cfg, hints):
    """The left-object branch on this run: a piece for every R2 piece the detector turned down (and every hint),
    observed every 5 s by the person detector; returns the tracker (objects.py)."""
    from .objects import ObjectBudget, ObjectTracker, light_guard_times, onset_times
    onsets = onset_times(still_reports(shares, times, cfg.still))
    dwell = int(cfg.still.dwell_s * US)
    creations = []
    for r in reg.rejected:
        if r["rule"] != "R2":
            continue
        ts = [t for c in r["cells"] for t in onsets.get(c, []) if t <= r["end_us"]]
        onset = max(ts) if ts else r["start_us"]
        creations.append((r["end_us"], r["cells"], max(0, onset - dwell), "r2", r["window"]))
    for h in hints:
        t = int(h["t_us"])
        creations.append((t, sorted(h["cells"]), max(0, t - 10 * US), "hint", int(t // (10 * US))))
    if not creations and detector is None:
        from .objects import ObjectTracker as T
        return T(cfg.camera, lambda t, c: None, lambda t, c: None, duration_us=duration_us)
    if detector is None:
        from .person_detect import NanoDetector
        detector = NanoDetector()
    size = cfg.source_size
    tracker = ObjectTracker.from_frames(cfg.camera, frame_at, detector, size, threshold=cfg.r1_threshold,
                                        duration_us=duration_us, dwell_us=dwell,
                                        light_times=light_guard_times(shares, times),
                                        budget=ObjectBudget(cfg.object_cap, cfg.object_budget_path))
    tracker.run(creations)
    return tracker

