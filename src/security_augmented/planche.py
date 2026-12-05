"""Board ("planche") composer for the triage stage (ARCHITECTURE.md, step E4 / I7). Local, deterministic, no model.

One image of exactly 1440 x 1080 for one sent filter Window:

    columns  three instants: first active sample, motion peak, last sample of the window
    rows 1-3 up to three regions of 480 x 270 source pixels each, cut at native resolution (no downscaling)
    row 4    the whole frame, downscaled to fit 480 x 270, at the same three instants

Regions, in order, without duplicates:
  0. the caller's focus cells (`focus_cells`: the cells of a rule candidate, R1 or R2, as cell numbers, or as
     (cell, reason) pairs, e.g. the hybrid path's roles "R1", "person", "object"), in the given order; a window
     V3 did not send (a person who stopped, an object left) has no motion of its own, and these cells are then the
     only regions;
  1. cells of a persistent change (the window's `changed_cells` >= change_threshold), largest first, when the window
     carries `still_change`;
  2. the window's `active_cells`, by per-cell score, largest first;
  3. fallback when the window has no active cell (motion moving from cell to cell, a pre_buffer window): the cells of
     the motion peak (`peak["motion_cells"]` > 0), largest first;
  then at most 3. A region that shares more than MAX_OVERLAP (30 %) of its area with a region already chosen is
skipped, so that the three zooms show different places. Each region is centred on the
moving pixels near its cell (difference between the peak frame and the first or last frame, inside the cell grown by
half a cell), else on the cell's centre, and clipped to the frame. When no cell qualifies, rows 1-3 stay empty and
the overview still shows the scene.

The caller provides `frame_at(t_us)`, returning the native frame (H x W x 3 uint8, or H x W grey) nearest t_us; the
composer reads nothing else, so the same window and frames always give the same pixels and the same JPEG bytes.
The board carries an opaque id (no camera name); the mapping stays in the metadata returned beside it.

Zoom rows are labelled R1-R3 by default (the boards of the first two Gemini batches); the hybrid path names them
Z1-Z3 (`zoom_prefix="Z"`), since R1 and R2 also name rules. Each region's metadata lists the grid cells the zoom
covers (`cells`: cells with at least COVER_MIN of their area inside the zoom, the region's own cell always included,
most covered first), so that a finding on a zoom can be placed on the grid.
"""
from __future__ import annotations

import hashlib

import numpy as np

TILE_W, TILE_H = 480, 270
COLS, ROWS = 3, 4
BOARD_W, BOARD_H = TILE_W * COLS, TILE_H * ROWS  # 1440 x 1080
MAX_REGIONS = 3
MAX_OVERLAP = 0.30  # a region sharing more than this share of its area with a chosen one is skipped
EMPTY = 64  # grey level of an empty tile and of padding
DIFF = 12  # V3's diff_threshold, for centring a region on moving pixels
STEP_US = 200_000
COVER_MIN = 0.25  # a zoom covers a cell when it holds at least this share of the cell's area


def _get(w, name, default=None):
    return w.get(name, default) if isinstance(w, dict) else getattr(w, name, default)


def instants(w) -> list[int]:
    """First active sample (window start if none), motion peak (middle if none), last sample of the window."""
    start, end = _get(w, "start_us"), _get(w, "end_us")
    first = _get(w, "first_active_us")
    peak = (_get(w, "peak") or {}).get("source_time_us")
    return [first if first is not None else start,
            peak if peak is not None else (start + end) // 2,
            max(start, end - STEP_US)]


def candidate_cells(w, change_threshold: float = 0.032, focus_cells=()) -> list[tuple[int, str]]:
    """Cells in the order regions are chosen, with the reason: 'candidate' (focus), 'still_change', 'active' or
    'peak' (fallback)."""
    out, seen = [], set()

    def add(cells, why):
        for c in cells:
            if c not in seen:
                seen.add(c)
                out.append((c, why))

    for f in focus_cells:
        if isinstance(f, (tuple, list)):
            add([f[0]], f[1])
        else:
            add([f], "candidate")
    changed = _get(w, "changed_cells") or []
    if "still_change" in (_get(w, "reasons") or []):
        add(sorted((c for c, v in enumerate(changed) if v >= change_threshold), key=lambda c: (-changed[c], c)),
            "still_change")
    scores = _get(w, "motion_cells") or []
    active = list(_get(w, "active_cells") or [])
    add(sorted(active, key=lambda c: (-(scores[c] if c < len(scores) else 0), c)), "active")
    if not active:
        peak_cells = (_get(w, "peak") or {}).get("motion_cells") or []
        add(sorted((c for c, v in enumerate(peak_cells) if v > 0), key=lambda c: (-peak_cells[c], c)), "peak")
    return out


def _grey(img):
    return img if img.ndim == 2 else img.mean(axis=2)


def _cell_box(c, size, grid):
    W, H = size
    r, q = divmod(c, grid)
    return q * W / grid, r * H / grid, (q + 1) * W / grid, (r + 1) * H / grid


def region_for(cell, frames, size, grid: int = 4) -> tuple[int, int, int, int]:
    """A TILE_W x TILE_H box (clipped to the frame) centred on moving pixels near the cell, else on its centre."""
    W, H = size
    x0, y0, x1, y1 = _cell_box(cell, size, grid)
    mx, my = (x1 - x0) / 2, (y1 - y0) / 2
    gx0, gy0, gx1, gy1 = int(max(0, x0 - mx)), int(max(0, y0 - my)), int(min(W, x1 + mx)), int(min(H, y1 + my))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    first, peak, last = (_grey(f[gy0:gy1, gx0:gx1]).astype(np.int16) for f in frames)
    moving = (np.abs(peak - first) > DIFF) | (np.abs(peak - last) > DIFF)
    if moving.any():
        ys, xs = np.nonzero(moving)
        cx, cy = gx0 + float(xs.mean()), gy0 + float(ys.mean())
    w, h = min(TILE_W, W), min(TILE_H, H)
    rx = int(round(min(max(cx - w / 2, 0), W - w)))
    ry = int(round(min(max(cy - h / 2, 0), H - h)))
    return rx, ry, rx + w, ry + h


def covered_cells(box, cell, size, grid: int = 4) -> list[int]:
    """Cells holding at least COVER_MIN of their area inside box, most covered first; `cell` (the region's own) is
    always first."""
    cover = []
    for c in range(grid * grid):
        x0, y0, x1, y1 = _cell_box(c, size, grid)
        ix = max(0.0, min(box[2], x1) - max(box[0], x0))
        iy = max(0.0, min(box[3], y1) - max(box[1], y0))
        share = ix * iy / ((x1 - x0) * (y1 - y0))
        if share >= COVER_MIN or c == cell:
            cover.append((c != cell, -round(share, 6), c))
    return [c for _, _, c in sorted(cover)]


def overlap(a, b) -> float:
    """Shared area of boxes a and b as a share of the smaller box's area."""
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return ix * iy / smaller if smaller > 0 else 0.0


def _rgb(img):
    return np.repeat(img[:, :, None], 3, axis=2) if img.ndim == 2 else img


def _fit(img, w, h):
    """Paste img centred on a w x h grey tile (downscale only when larger, aspect kept)."""
    import cv2
    tile = np.full((h, w, 3), EMPTY, np.uint8)
    ih, iw = img.shape[:2]
    k = min(1.0, w / iw, h / ih)
    if k < 1.0:
        img = cv2.resize(img, (max(1, round(iw * k)), max(1, round(ih * k))), interpolation=cv2.INTER_AREA)
        ih, iw = img.shape[:2]
    oy, ox = (h - ih) // 2, (w - iw) // 2
    tile[oy:oy + ih, ox:ox + iw] = img
    return tile


def _label(tile, text):
    import cv2
    cv2.putText(tile, text, (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(tile, text, (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 1, cv2.LINE_AA)


def opaque_id(camera: str, window_start_us: int, salt: str = "") -> str:
    return hashlib.sha256(f"{salt}|{camera}|{window_start_us}".encode()).hexdigest()[:16]


def compose(w, frame_at, *, camera: str, change_threshold: float = 0.032, grid: int = 4, salt: str = "",
            focus_cells=(), zoom_prefix: str = "R", row_instants: dict | None = None):
    """Returns (board: 1080 x 1440 x 3 uint8 RGB, metadata dict). See the module docstring. row_instants: focus
    cell -> three instants for the row of the zoom chosen for that cell (the left-object row shows the instant before
    the deposit, the start of the stillness and the window's last instant, ARCHITECTURE.md 4.2); every other row and
    the overview keep the window's three instants."""
    times = instants(w)
    frames = [_rgb(np.asarray(frame_at(t))) for t in times]
    H, W = frames[0].shape[:2]
    if any(f.shape[:2] != (H, W) for f in frames):
        raise ValueError("the three frames must have the same size")
    regions = []
    for c, why in candidate_cells(w, change_threshold, focus_cells):
        if len(regions) == MAX_REGIONS:
            break
        box = region_for(c, frames, (W, H), grid)
        if any(overlap(box, r) > MAX_OVERLAP for r, _, _ in regions):
            continue
        regions.append((box, c, why))
    row_instants = row_instants or {}
    own = {i: [int(t) for t in row_instants[c]] for i, (_, c, _) in enumerate(regions) if c in row_instants}
    own_frames = {i: [_rgb(np.asarray(frame_at(t))) for t in ts] for i, ts in own.items()}
    board = np.full((BOARD_H, BOARD_W, 3), EMPTY, np.uint8)
    for row in range(ROWS):
        for col, f in enumerate(frames):
            if row < MAX_REGIONS:
                if row >= len(regions):
                    continue
                f = own_frames[row][col] if row in own_frames else f
                x0, y0, x1, y1 = regions[row][0]
                tile = _fit(f[y0:y1, x0:x1], TILE_W, TILE_H)
                name = f"{zoom_prefix}{row + 1}"
            else:
                tile = _fit(f, TILE_W, TILE_H)
                name = "V"
            _label(tile, f"{name} t{col + 1}")
            board[row * TILE_H:(row + 1) * TILE_H, col * TILE_W:(col + 1) * TILE_W] = tile
    meta = {"id": opaque_id(camera, _get(w, "start_us"), salt), "camera": camera, "window": _get(w, "index"),
            "instants_us": times, "frame_size": [W, H],
            "regions": [{"name": f"{zoom_prefix}{i + 1}", "box_source_px": list(b), "cell": c, "why": why,
                         "cells": covered_cells(b, c, (W, H), grid), "instants_us": own.get(i, list(times))}
                        for i, (b, c, why) in enumerate(regions)],
            "fallback_peak_cells": any(why == "peak" for _, _, why in regions)}
    return board, meta


def encode_jpeg(board, quality: int = 90) -> bytes:
    import cv2
    ok, buf = cv2.imencode(".jpg", board[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buf.tobytes()
