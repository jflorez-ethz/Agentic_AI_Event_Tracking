"""Activity filter (brief C1): signals, causal decisions, provenance. Offline, synthetic frames only."""
import subprocess

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from security_augmented.activity_filter import US, FilterParams, SampleScorer, Window, decide, run, windows  # noqa: E402

P = FilterParams()


def scene(square_at=None, size=(144, 192), value=200):
    g = np.full(size, 90, np.uint8)
    if square_at is not None:
        x, y = square_at
        g[y:y + 20, x:x + 12] = value
    return g


def w(index, score=0.0, first=None, changed=0.0, params=P):
    start = index * params.window_us
    return Window(index, start, start + params.window_us, 50, score,
                  None if first is None else start + first, changed, None, None)


def test_still_scene_has_no_motion_and_a_moving_square_has():
    s = SampleScorer(P, (384, 288))
    assert [s(scene()).motion for _ in range(5)] == [0.0] * 5
    a = s(scene((20, 40)))
    b = s(scene((40, 40)))
    assert a.motion > P.motion_threshold and b.motion > P.motion_threshold
    # The box is in source pixels (x2 here: 192 -> 384) and covers the moved square's old and new place.
    x0, y0, x1, y1 = b.box
    assert 30 <= x0 <= 42 and 70 <= y0 <= 82 and x1 >= 100 and y1 >= 118


def test_one_noisy_sample_cannot_open_a_window():
    s = SampleScorer(P)
    samples = []
    for k in range(50):
        g = scene((60, 60)) if k == 20 else scene()  # appears for one sample only
        samples.append(s(g, display_index=k, pts=k, source_time_us=k * 200_000))
    motion = [x.motion for x in samples]
    assert motion[20] > 0 and motion[21] > 0  # on and off: two motion samples, but each is a single event
    ws = windows(samples, 10 * US, FilterParams(min_consecutive=3))
    assert not ws[0].send


def test_tiny_blobs_are_ignored():
    s = SampleScorer(P)
    s(scene())
    g = scene(); g[60, 100] = 255; g[20, 150] = 255  # one-pixel specks: removed by blur and opening
    assert s(g).motion == 0.0
    g = scene(); g[10:12, 10:12] = 255  # a bright 2x2 speck at 192 px (4x4 source px) is kept: 16 px >= 12
    assert s(g).motion > 0


def test_quiet_windows_are_not_sent():
    ws = decide([w(k) for k in range(4)], P)
    assert [x.send for x in ws] == [False] * 4


def test_activity_then_post_buffer_then_quiet():
    ws = decide([w(0), w(1, 0.01, first=5 * US), w(2), w(3)], P)
    assert [(x.send, x.reasons) for x in ws] == [(False, []), (True, ["activity"]), (True, ["post_buffer"]), (False, [])]
    assert ws[2].available_at_us == ws[2].end_us


def test_pre_buffer_sends_the_previous_window_late():
    ws = decide([w(0), w(1, 0.01, first=1 * US)], P)
    assert ws[0].send and ws[0].reasons == ["pre_buffer"]
    assert ws[0].available_at_us == ws[1].end_us  # known only when window 1 ends: a 10 s delay
    late = decide([w(0), w(1, 0.01, first=3 * US)], P)
    assert not late[0].send


def test_still_change_is_sent_once_then_on_heartbeat_and_reset_by_activity():
    params = FilterParams(post_windows=0, change_heartbeat_windows=3)
    seq = [w(0, 0.01, first=5 * US, params=params)] + [w(k, changed=0.01, params=params) for k in range(1, 8)]
    ws = decide(seq, params)
    assert [x.index for x in ws if "still_change" in x.reasons] == [1, 4, 7]
    seq = [w(0, changed=0.01, params=params), w(1, 0.01, first=5 * US, params=params), w(2, changed=0.01, params=params)]
    ws = decide(seq, params)
    assert ws[0].reasons == ["still_change"] and ws[2].reasons == ["still_change"]


def test_change_test_is_off_during_warmup():
    s = SampleScorer(P)
    samples = [s(scene((50, 50)) if k > 2 else scene(), display_index=k, pts=k, source_time_us=k * 200_000)
               for k in range(20)]  # 4 s < warmup
    assert windows(samples, 4 * US, P)[0].changed == 0.0


def test_params_are_validated():
    with pytest.raises(ValueError):
        FilterParams(sample_step_ms=300).validate()  # 10 s is not a whole number of 300 ms steps
    with pytest.raises(ValueError):
        FilterParams(blur_px=4).validate()


def test_run_on_a_synthetic_video_keeps_source_pts(tmp_path):
    """16 s at 25 fps: still for 13 s, then a square moves. Window 0 quiet, window 1 active, provenance to PTS."""
    from security_augmented.video import ingest

    frames = []
    for n in range(400):
        g = np.full((288, 384), 90, np.uint8)
        if n >= 325:
            x = 40 + 3 * (n - 325)
            g[100:140, x:x + 24] = 220
        frames.append(np.dstack([g] * 3))
    path = tmp_path / "synthetic.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "384x288", "-r", "25",
                    "-i", "pipe:0", "-c:v", "ffv1", str(path)], input=b"".join(f.tobytes() for f in frames), check=True)
    video = ingest(path)
    out = run(video, FilterParams())
    ws = out["windows"]
    assert [x["send"] for x in ws] == [False, True] and ws[1]["reasons"] == ["activity"]
    assert 13 * US <= ws[1]["first_active_us"] < 13.6 * US
    peak = ws[1]["peak"]
    assert video.frame_pts[peak["display_index"]] == peak["pts"]
    for s in ws[1]["roi"]["from_samples"]:
        assert video.frame_pts[s["display_index"]] == s["pts"]
    x0, y0, x1, y1 = ws[1]["roi"]["box_source_px"]
    assert y0 <= 100 and y1 >= 140 and x0 <= 40 + 24
    assert out["video"]["frames"] == 400 and out["compute"]["wall_s"] > 0


def test_per_cell_score_scales_with_the_region():
    """grid=4: a small mover in one cell scores about 16x its whole-image share; grid=1 is the frozen score."""
    whole, cells = SampleScorer(P), SampleScorer(FilterParams(grid=4))
    for s in (whole, cells):
        s(scene())
    a, b = whole(scene((10, 10))), cells(scene((10, 10)))
    assert a.motion > 0 and 12 * a.motion <= b.motion <= 16.5 * a.motion
    with pytest.raises(ValueError):
        FilterParams(grid=0).validate()


# ---------- per-cell signals (ARCHITECTURE.md, step I1) ----------

def moving_sequence(params, n=60, seed=20261128):
    """A still scene, then two squares wandering at random, then a square left in place (a persistent change)."""
    rng = np.random.default_rng(seed)
    s, out = SampleScorer(params, (384, 288)), []
    for k in range(n):
        g = scene()
        if 5 <= k < 40:
            for _ in range(2):
                x, y = int(rng.integers(0, 180)), int(rng.integers(0, 124))
                g[y:y + 20, x:x + 12] = 200
        if k >= 30:
            g[100:120, 150:162] = 230
        out.append(s(g, display_index=k, pts=k, source_time_us=k * 200_000))
    return out


def test_cell_maximum_is_exactly_the_sample_score_on_a_4x4_grid():
    """I1 acceptance test: for grid 4, max(motion_cells) == motion on every sample (and the same for changed)."""
    samples = moving_sequence(FilterParams(grid=4))
    assert sum(x.motion > 0 for x in samples) > 20 and sum(x.changed > 0 for x in samples) > 20
    for x in samples:
        assert len(x.motion_cells) == 16 and len(x.changed_cells) == 16
        assert max(x.motion_cells) == x.motion
        assert max(x.changed_cells) == x.changed


def test_grid_1_keeps_the_frozen_whole_image_score():
    for x in moving_sequence(P):
        assert x.motion_cells == (x.motion,) and x.changed_cells == (x.changed,)


def test_cells_are_row_major_and_cover_the_mover():
    s = SampleScorer(FilterParams(grid=4))
    s(scene())
    x = s(scene((150, 80)))  # 192 x 144 image: cells of 48 x 36 px; x 150-162 -> column 3, y 80-100 -> row 2
    assert {c for c, v in enumerate(x.motion_cells) if v > 0} == {2 * 4 + 3}


def test_window_active_cells_follow_the_window_rule():
    params = FilterParams(grid=4)
    s, samples = SampleScorer(params), []
    for k in range(50):
        g = scene((10 + (k % 2) * 4, 10)) if k >= 20 else scene()  # jitters inside cell 0 from 4 s
        samples.append(s(g, display_index=k, pts=k, source_time_us=k * 200_000))
    ws = windows(samples, 10 * US, params)
    assert ws[0].send and ws[0].active_cells == [0]
    assert max(ws[0].motion_cells) == ws[0].score  # the mover never leaves cell 0
    assert len(ws[0].changed_cells) == 16


def test_windows_without_cells_still_work():
    """Experiment scripts build Sample positionally from cached signals: no cells, same decisions as before."""
    from security_augmented.activity_filter import Sample

    samples = [Sample(0, 0, k * 200_000, 0.01 if k > 10 else 0.0, 0.0, None) for k in range(50)]
    ws = windows(samples, 10 * US, P)
    assert ws[0].send and ws[0].motion_cells is None and ws[0].active_cells == []
