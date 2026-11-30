"""Stillness signal for R2 (r2_still_plan.json). Offline, synthetic frames and share sequences only."""
import numpy as np
import pytest

from security_augmented.stillness import US, StillParams, reports, still_windows

cv2 = pytest.importorskip("cv2")

from security_augmented.stillness import StillnessScorer  # noqa: E402


def frames(n, *, obj_from=None, mover=False, seed=0):
    rng = np.random.default_rng(seed)
    for k in range(n):
        g = np.full((216, 384), 90.0)
        if obj_from is not None and k >= obj_from:
            g[80:120, 200:216] = 220
        if mover:
            x = (7 * k) % 360
            g[20:50, x:x + 16] = 220
        yield np.clip(g + rng.normal(0, 5.5, g.shape), 0, 255).astype(np.uint8)


@pytest.mark.parametrize("memory_s", [60, 120])
def test_a_still_object_stays_foreground_for_about_memory_s(memory_s):
    """The fix for the 13 s: the explicit learning rate makes the object last memory_s real seconds."""
    p = StillParams(memory_s=memory_s)
    s, obj_cell = StillnessScorer(p), 1 * 4 + 2  # y 80-120 of 216 -> row 1; x 200-216 of 384 -> column 2
    n_before = 100
    last = None
    for k, g in enumerate(frames(n_before + int(2 * memory_s * 5), obj_from=n_before)):
        if s(g)[obj_cell] >= p.cell_threshold:
            last = k
    held_s = (last - n_before) * 0.2
    assert 0.8 * memory_s <= held_s <= 1.25 * memory_s


def test_motion_guard_keeps_a_mover_out_of_the_still_mask():
    s = StillnessScorer(StillParams())
    shares = [s(g) for g in frames(300, mover=True)]
    assert max(max(sh) for sh in shares[60:]) < StillParams().cell_threshold


def series(on, n=1000, cell=5, value=0.05):
    """Per-cell shares at 200 ms: `cell` is on at the sample indices in `on`."""
    return [tuple(value if (c == cell and k in on) else 0.0 for c in range(16)) for k in range(n)], \
        [k * 200_000 for k in range(n)]


def test_dwell_report_and_heartbeat():
    sh, t = series(set(range(100, 1000)))  # on from 20 s
    rep = reports(sh, t, StillParams(dwell_s=30, heartbeat_s=60))
    assert [r[0] / US for r in rep] == [50.0, 110.0, 170.0] and all(r[1] == [5] for r in rep)


def test_short_gaps_are_tolerated_and_long_gaps_reset():
    on = set(range(100, 1000)) - set(range(200, 208))  # a 1.6 s gap at 40 s: tolerated
    assert reports(*series(on), StillParams(dwell_s=30))[0][0] == 50 * US
    on = set(range(100, 1000)) - set(range(200, 220))  # a 4 s gap at 40 s: the run restarts at 44 s
    assert reports(*series(on), StillParams(dwell_s=30))[0][0] == 74 * US


def test_a_uniform_light_change_reports_nothing():
    """r2_still_plan_2.json: the whole image brightens by 25 grey levels at once. The light guard resets and relearns;
    nothing is reported, although every cell differs from the old background."""
    p = StillParams(memory_s=60, dwell_s=15)
    s, rng, shares = StillnessScorer(p), np.random.default_rng(1), []
    for k in range(600):  # 2 min; the light changes at 40 s
        g = np.full((216, 384), 90.0 + (25 if k >= 200 else 0))
        shares.append(s(np.clip(g + rng.normal(0, 5.5, g.shape), 0, 255).astype(np.uint8)))
    # At the frozen relearn rate (0.05 for 5 s) the background image is not fully at the new level after one
    # relearn, so the guard fires a second time: 10 s blind instead of 5, and still nothing reported.
    assert 1 <= s.light_changes <= 2
    assert reports(shares, [k * 200_000 for k in range(600)], p) == []


def test_a_crowd_standing_still_is_not_erased():
    """14 people standing still in 14 different cells (the first round's 12-cell guard erased them all)."""
    p = StillParams(memory_s=60, dwell_s=15)
    s, rng, shares = StillnessScorer(p), np.random.default_rng(2), []
    spots = [(r, c) for r in range(4) for c in range(4)][:14]
    for k in range(400):  # people arrive at 20 s and stand
        g = np.full((216, 384), 90.0)
        if k >= 100:
            for r, c in spots:
                y, x = r * 54 + 10, c * 96 + 40
                g[y:y + 30, x:x + 12] = 200 if (r + c) % 2 else 30  # light and dark clothes
        shares.append(s(np.clip(g + rng.normal(0, 5.5, g.shape), 0, 255).astype(np.uint8)))
    assert s.light_changes == 0
    rep = reports(shares, [k * 200_000 for k in range(400)], p)
    onsets = {c for _, _, o in rep for c in o}
    assert onsets == {r * 4 + c for r, c in spots}


def test_onsets_are_the_first_report_of_a_run():
    sh, t = series(set(range(100, 1000)))
    p = StillParams(dwell_s=30, heartbeat_s=60)
    assert [(r[0] / US, r[2]) for r in reports(sh, t, p)] == [(50.0, [5]), (110.0, []), (170.0, [])]
    assert still_windows(sh, t, 200 * US, p, onset_only=True) == {5: [5]}


def test_nan_shares_reset_every_run():
    sh, t = series(set(range(100, 1000)))
    sh[200] = (float("nan"),) * 16  # a light change at 40 s: the run restarts after it
    assert reports(sh, t, StillParams(dwell_s=30))[0][0] == 70.2 * US


def test_still_windows_reads_the_whole_window():
    sh, t = series(set(range(100, 1000)))
    assert still_windows(sh, t, 200 * US, StillParams(dwell_s=30, heartbeat_s=60)) == {5: [5], 11: [5], 17: [5]}
