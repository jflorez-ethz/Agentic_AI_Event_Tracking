"""Board composer (ARCHITECTURE.md, I7). Offline, synthetic frames only."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from security_augmented.activity_filter import US, FilterParams, SampleScorer, Window, windows  # noqa: E402
from security_augmented.planche import (BOARD_H, BOARD_W, EMPTY, MAX_OVERLAP, TILE_H, TILE_W, candidate_cells,  # noqa: E402
                                        compose, encode_jpeg, instants, overlap)

V3 = FilterParams(scale_width=384, grid=4, motion_threshold=0.004, change_threshold=0.032, post_windows=0)
W, H = 1920, 1080


def scene(t_us, mover=None, seed=0):
    """A textured 1080p frame (deterministic); `mover(t_us)` -> (x, y) of a 40 x 120 bright person, or None."""
    rng = np.random.default_rng(seed)
    img = (rng.integers(40, 90, (H, W, 3))).astype(np.uint8)
    if mover is not None and (p := mover(t_us)) is not None:
        x, y = p
        img[y:y + 120, x:x + 40] = 230
    return img


def cells(*on, value=0.05):
    return [value if c in on else 0.0 for c in range(16)]


def win(active=(), scores=None, changed=(), reasons=("activity",), peak_cells=None, first=2 * US, peak=5 * US):
    mc = cells(*active) if scores is None else scores
    return Window(3, 0, 10 * US, 50, max(mc), first, max(cells(*changed)),
                  {"display_index": 0, "pts": 0, "source_time_us": peak, "motion": 0.0,
                   "motion_cells": peak_cells}, None, send=True, reasons=list(reasons),
                  motion_cells=mc, changed_cells=cells(*changed, value=0.1), active_cells=list(active))


def walker(t_us):  # walks right inside cell 5 (x 480-960, y 270-540)
    return 520 + int(t_us / US * 30), 330


# ---------- acceptance (ARCHITECTURE.md, I7) ----------

def test_board_is_exactly_1440_by_1080_and_identical_on_every_run():
    frames = lambda t: scene(t, walker)  # noqa: E731
    a, meta_a = compose(win(active=(5,)), frames, camera="G301")
    b, meta_b = compose(win(active=(5,)), frames, camera="G301")
    assert a.shape == (BOARD_H, BOARD_W, 3) == (1080, 1440, 3) and a.dtype == np.uint8
    assert np.array_equal(a, b) and meta_a == meta_b
    assert encode_jpeg(a) == encode_jpeg(b)
    jpg = cv2.imdecode(np.frombuffer(encode_jpeg(a), np.uint8), cv2.IMREAD_COLOR)
    assert jpg.shape == (1080, 1440, 3)


def test_window_without_active_cell_uses_the_peak_cells():
    """Motion crossing cells can open a window with no active cell (2 of 111 on G424): regions come from the peak."""
    w = win(active=(), scores=cells(5, 6, value=0.002), peak_cells=cells(6, 9, value=0.01) )
    w.peak["motion_cells"][9] = 0.02  # cell 9 is the strongest at the peak
    assert candidate_cells(w) == [(9, "peak"), (6, "peak")]
    board, meta = compose(w, lambda t: scene(t, walker), camera="G424")
    # Both peak cells' regions centre on the same walker: the second shares > 30 % of its area and is skipped.
    assert meta["fallback_peak_cells"] and [r["cell"] for r in meta["regions"]] == [9]
    assert board[:TILE_H].std() > 0 and (board[TILE_H:2 * TILE_H] == EMPTY).all()  # R1 filled, R2 empty


# ---------- composition details ----------

def test_regions_are_native_pixels_centred_on_the_mover():
    frames = lambda t: scene(t, walker)  # noqa: E731
    board, meta = compose(win(active=(5,)), frames, camera="C")
    (r,) = meta["regions"]
    x0, y0, x1, y1 = r["box_source_px"]
    assert (x1 - x0, y1 - y0) == (TILE_W, TILE_H)
    peak_frame = frames(meta["instants_us"][1])
    assert np.array_equal(board[0:TILE_H, TILE_W:2 * TILE_W][30:], peak_frame[y0:y1, x0:x1][30:])  # below the label
    mx, my = walker(meta["instants_us"][1])
    assert x0 <= mx and mx + 40 <= x1 and y0 <= my and my + 120 <= y1  # the whole mover is in the region


def test_still_change_first_then_active_and_no_overlapping_regions():
    w = win(active=(0, 1, 15), scores=cells(0, 1, 15), changed=(10,), reasons=("still_change",))
    w.motion_cells[15] = 0.09
    assert [c for c, _ in candidate_cells(w)] == [10, 15, 0, 1]
    _, meta = compose(w, lambda t: scene(t), camera="C")
    assert [r["cell"] for r in meta["regions"]] == [10, 15, 0]
    assert [r["why"] for r in meta["regions"]] == ["still_change", "active", "active"]


def test_no_cell_leaves_three_empty_rows_and_the_overview():
    w = win(active=(), scores=cells(), reasons=("pre_buffer",), peak_cells=cells())
    board, meta = compose(w, lambda t: scene(t), camera="C")
    assert meta["regions"] == [] and (board[:3 * TILE_H] == EMPTY).all()
    assert board[3 * TILE_H:].std() > 0


def test_instants_and_a_small_frame():
    assert instants(win(first=None, peak=None)) == [0, 5 * US, 10 * US - 200_000]
    small = lambda t: np.full((288, 384, 3), 120, np.uint8)  # noqa: E731  CAVIAR size: regions clipped, padded
    board, meta = compose(win(active=(5,)), small, camera="C")
    x0, y0, x1, y1 = meta["regions"][0]["box_source_px"]
    assert (x1 - x0, y1 - y0) == (384, 270) and board.shape == (1080, 1440, 3)


def test_opaque_id_hides_the_camera():
    _, meta = compose(win(active=(5,)), lambda t: scene(t), camera="G301")
    assert "G301" not in meta["id"] and len(meta["id"]) == 16
    _, other = compose(win(active=(5,)), lambda t: scene(t), camera="G301", salt="x")
    assert other["id"] != meta["id"]


def test_end_to_end_with_the_real_filter():
    """V3 on 384 px grey frames of the same scene; the board's region covers the walker in native pixels."""
    s, samples = SampleScorer(V3, (W, H)), []
    for k in range(50):
        t = k * 200_000
        g = cv2.cvtColor(cv2.resize(scene(t, walker if k >= 10 else None), (384, 216), interpolation=cv2.INTER_AREA),
                         cv2.COLOR_RGB2GRAY)
        samples.append(s(g, display_index=k, pts=k, source_time_us=t))
    (w,) = windows(samples, 10 * US, V3)
    assert w.send and 5 in w.active_cells and w.peak["motion_cells"] is not None
    _, meta = compose(w, lambda t: scene(t, walker if t >= 2 * US else None), camera="C")
    x0, y0, x1, y1 = meta["regions"][0]["box_source_px"]
    mx, my = walker(meta["instants_us"][1])
    assert x0 <= mx < x1 and y0 <= my < y1


def test_regions_overlapping_more_than_30_percent_are_skipped():
    """A person on the border of cells 5 and 6: both regions would centre on the same person. The second is skipped,
    and the third zoom goes to another place (cell 15)."""
    def border(t_us):  # x 950-990: across the border of cells 5 (x 480-960) and 6 (x 960-1440), y 330
        return 950, 330 + int(t_us / US * 4)
    w = win(active=(5, 6, 15), scores=cells(5, 6, 15))
    w.motion_cells[5], w.motion_cells[6] = 0.09, 0.08
    _, meta = compose(w, lambda t: scene(t, border), camera="C")
    boxes = [r["box_source_px"] for r in meta["regions"]]
    assert [r["cell"] for r in meta["regions"]] == [5, 15]
    assert all(overlap(a, b) <= MAX_OVERLAP for i, a in enumerate(boxes) for b in boxes[i + 1:])
    assert overlap((0, 0, 480, 270), (240, 0, 720, 270)) == 0.5 and overlap((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
