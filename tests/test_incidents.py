"""Local rules and incident registry (ARCHITECTURE.md, step I5; R2 on its own stillness signal,
r2_still_plan.json). Offline, synthetic windows and frames only."""
import json
import socket
from pathlib import Path

import numpy as np
import pytest

from security_augmented.activity_filter import US, FilterParams, Window, decide
from security_augmented.incidents import (IMMOBILE, INTRUSION, MAX_CELLS, Candidate, Registry, Zone, load_zone, pieces,
                                          process, rules)

V3 = FilterParams(scale_width=384, grid=4, motion_threshold=0.004, change_threshold=0.032, post_windows=0)
ROOT = Path(__file__).resolve().parents[1]


def cells(*on, value=0.05):
    return [value if c in on else 0.0 for c in range(16)]


def w(index, *, motion=(), changed=(), score=None):
    start = index * V3.window_us
    mc, cc = cells(*motion), cells(*changed)
    s = max(mc) if score is None else score
    return Window(index, start, start + V3.window_us, 50, s, start + 5 * US if s else None, max(cc), None, None,
                  motion_cells=mc, changed_cells=cc,
                  active_cells=[c for c, v in enumerate(mc) if v >= V3.motion_threshold])


NIGHT = Zone("CAM", 4, tuple(c == 5 for c in range(16)), ((22 * 3600, 6 * 3600),))


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a rule tried to open a network connection")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# ---------- acceptance tests (ARCHITECTURE.md, I5) ----------

def test_a_still_report_opens_an_incident_that_stays_open_without_acknowledgement():
    ws = decide([w(0, motion=(9,))] + [w(k) for k in range(1, 40)], V3)  # 6.5 min, nothing moves
    still = {k: [9] for k in (4, 10, 16, 22, 28, 34, 39)}  # reported after the dwell, then every 60 s
    reg, events = process(ws, "CAM", still=still, r2_mode="alert")
    assert [e[1] for e in events] == ["opened"] + ["merged"] * 6  # heartbeats every 60 s join the same incident
    (inc,) = reg.incidents
    assert inc.cls == IMMOBILE and inc.cells == [9] and inc.state == "open"
    # Quiet windows, time, and a model saying "not confirmed" do not close it.
    process([w(k) for k in range(40, 400)], "CAM", r2_mode="alert", registry=reg)
    reg.label(inc.id, "not_confirmed")
    assert reg.open() == [inc] and inc.verification == "not_confirmed"
    with pytest.raises(ValueError):
        reg.acknowledge(inc.id, "", 400 * 10 * US)
    reg.acknowledge(inc.id, "operator-1", 401 * 10 * US)
    assert reg.open() == [] and inc.acknowledged_by == "operator-1" and inc.acknowledged_at_us == 4010 * US


def test_two_windows_of_one_intrusion_less_than_60_s_apart_merge():
    """R1: the forbidden zone is the overlap, so an intruder crossing cells gives one incident and one pre-alert."""
    zone = Zone("CAM", 4, (True,) * 16, ((0, 24 * 3600),))
    reg = Registry()
    seq = [w(0, motion=(5,)), w(5, motion=(15,))]  # other cells; window 5 starts 40 s after window 0 ends
    _, events = process(seq, "CAM", zone=zone, registry=reg)
    assert [e[1] for e in events] == ["opened", "merged"] and len(reg.incidents) == 1
    assert reg.incidents[0].cells == [5] and [e["cells"] for e in reg.incidents[0].evidence] == [[5], [15]]
    # Not merged: 60 s or more after the last window, or another camera.
    for later, cam in [(w(12, motion=(6,)), "CAM"), (w(13, motion=(6,)), "OTHER")]:
        kind = process([later], cam, zone=Zone(cam, 4, (True,) * 16, ((0, 24 * 3600),)), registry=reg)[1][0][1]
        assert kind == "opened"
    assert len(reg.incidents) == 3


def test_r2_merges_by_real_overlap_and_never_chains_across_the_grid():
    """r2_still_plan_2.json: cells reported one after another, each touching the previous one, used to grow one
    incident over the whole grid. Now a piece joins only an incident whose anchor it overlaps."""
    ws = [w(k) for k in range(8)]
    still = {0: [0], 1: [1], 2: [2], 3: [3], 4: [7], 5: [0, 1]}  # a chain along the top row, then back
    reg, events = process(ws, "CAM", still=still, r2_mode="alert")
    assert [e[1] for e in events] == ["opened"] * 5 + ["merged"]
    assert [i.cells for i in reg.incidents] == [[0], [1], [2], [3], [7]]
    assert all(len(i.cells) <= MAX_CELLS for i in reg.incidents)
    # [0, 1] overlaps two anchors; it joins the most recent open one it overlaps, and no anchor grows.
    assert reg.incidents[1].evidence[-1]["cells"] == [0, 1]


def test_a_large_candidate_is_split_into_pieces_of_at_most_4_cells():
    assert pieces([0, 1, 4, 5]) == [[0, 1, 4, 5]]  # a 2 x 2 block stays whole
    assert pieces([5, 6, 9, 10]) == [[5, 6, 9, 10]]  # not aligned, but fits in 2 x 2
    nine = [0, 1, 2, 4, 5, 6, 8, 9, 10]  # a 3 x 3 block
    assert pieces(nine) == [[0, 1, 4, 5], [2, 6], [8, 9], [10]]
    assert pieces([0, 15]) == [[0], [15]]  # two separate components
    reg, events = process([w(0)], "CAM", still={0: nine}, r2_mode="alert")
    assert len(reg.incidents) == 4 and all(len(i.cells) <= MAX_CELLS for i in reg.incidents)
    with pytest.raises(ValueError):
        Registry().add(Candidate(IMMOBILE, "CAM", nine, 0, 10 * US, "R2", 0))


def test_triage_mode_queues_r2_and_r1_still_alerts():
    zone = Zone("CAM", 4, tuple(c == 5 for c in range(16)), ((0, 24 * 3600),), "triage")
    reg, events = process([w(0, motion=(5,))], "CAM", zone=zone, still={0: [9, 10]})
    assert [(e[1], e[3]) for e in events] == [("opened", INTRUSION), ("triage", IMMOBILE)]
    assert [i.cls for i in reg.incidents] == [INTRUSION]
    assert reg.triage == [{"camera": "CAM", "cls": IMMOBILE, "cells": [9, 10], "window": 0, "start_us": 0,
                           "end_us": 10 * US, "rule": "R2"}]
    # No zone and no mode: triage, the safe default until a camera is shown to beat chance.
    reg, events = process([w(0)], "CAM", still={0: [3]})
    assert reg.incidents == [] and len(reg.triage) == 1
    with pytest.raises(ValueError):
        process([w(0)], "CAM", still={0: [3]}, r2_mode="maybe")


def test_r1_gives_a_pre_alert_without_any_call(no_network):
    reg, events = process([w(0, motion=(5,))], "CAM", zone=NIGHT, clock_start_s=23 * 3600)
    (inc,) = reg.incidents
    assert events == [(0, "opened", inc.id, INTRUSION)]
    assert inc.pre_alert_at_us == 10 * US and inc.verification is None  # at the window's end, no model involved
    # A merged window does not raise a second pre-alert.
    _, events = process([w(1, motion=(5,))], "CAM", zone=NIGHT, clock_start_s=23 * 3600, registry=reg)
    assert events[0][1] == "merged" and len(reg.incidents) == 1


# ---------- rule details ----------

def test_r1_needs_a_forbidden_cell_and_a_forbidden_hour():
    day = rules(w(0, motion=(5,)), "CAM", zone=NIGHT, clock_start_s=12 * 3600)
    other_cell = rules(w(0, motion=(4,)), "CAM", zone=NIGHT, clock_start_s=23 * 3600)
    after_midnight = rules(w(0, motion=(5,)), "CAM", zone=NIGHT, clock_start_s=3 * 3600)
    assert day == [] and other_cell == [] and [c.rule for c in after_midnight] == ["R1"]
    assert NIGHT.armed(22 * 3600) and not NIGHT.armed(6 * 3600)


def test_r1_falls_back_to_moving_cells_when_no_single_cell_holds_the_score():
    """Motion moving across a border can open a window with no active cell (2 of 111 on G424)."""
    x = w(0, motion=(5,))
    x.motion_cells, x.active_cells = cells(5, value=0.002), []
    x = decide([x], V3)[0]
    x.score = 0.01  # the whole-window score is above threshold, so the window opened on activity
    x = decide([x], V3)[0]
    assert "activity" in x.reasons and x.active_cells == []
    (c,) = rules(x, "CAM", zone=NIGHT, clock_start_s=23 * 3600)
    assert c.cells == [5]


def test_rules_accept_asdict_windows():
    from dataclasses import asdict
    x = decide([w(0), w(1)], V3)[1]
    (c,) = rules(asdict(x), "CAM", still_cells=[3])
    assert c.rule == "R2" and c.cells == [3]


def test_v3_still_change_alone_no_longer_raises_r2():
    """R2 reads the stillness signal; V3's still_change still opens the window (V3 unchanged) but is not R2."""
    x = decide([w(0), w(1, changed=(3,))], V3)[1]
    assert x.reasons == ["still_change"] and rules(x, "CAM") == []


def _run(kind, n=5 * 60 * 5):
    """Synthetic 384 px frames, 200 ms apart, sensor noise 5.5 grey levels (measured on CAVIAR, STEP1.md), through
    both scorers on the same frames: V3's windows and the stillness signal's reports."""
    from security_augmented.activity_filter import SampleScorer, windows
    from security_augmented.stillness import StillnessScorer, still_windows

    rng, s, st, samples, shares = np.random.default_rng(20261128), SampleScorer(V3), StillnessScorer(), [], []
    for k in range(n):
        g = np.full((288, 384), 90.0)
        if kind == "walk_in_and_stop" and 300 <= k < 330:
            g[150:190, 40 + 6 * (k - 300):56 + 6 * (k - 300)] = 220
        elif (kind == "walk_in_and_stop" and k >= 330) or (kind == "appears" and k >= 350):
            g[150:190, 220:236] = 220
        g = np.clip(g + rng.normal(0, 5.5, g.shape), 0, 255).astype(np.uint8)
        samples.append(s(g, display_index=k, pts=k, source_time_us=k * 200_000))
        shares.append(st(g))
    times = [k * 200_000 for k in range(n)]
    return windows(samples, n * 200_000, V3), still_windows(shares, times, n * 200_000)


def test_end_to_end_an_object_that_appears_becomes_a_locked_incident():
    """An object appears between two samples at 70 s. R2 reports it once it has stayed still for the dwell, and the
    incident stays open until acknowledged."""
    pytest.importorskip("cv2")
    ws, still = _run("appears")
    reg, _ = process(ws, "CAM", still=still, r2_mode="alert")
    (inc,) = reg.incidents
    assert inc.cls == IMMOBILE and inc.state == "open" and all(c // 4 == 2 for c in inc.cells)  # y 150-190 -> row 2
    assert 70 * US < inc.last_end_us and inc.opened_us <= 70 * US + 30 * US + 10 * US  # within the dwell + a window


def test_end_to_end_a_person_who_walks_in_and_stops_becomes_an_incident():
    """V3's own still_change misses this (its background absorbs the square in about 13 s); R2's signal does not."""
    pytest.importorskip("cv2")
    ws, still = _run("walk_in_and_stop")
    reg, _ = process(ws, "CAM", still=still, r2_mode="alert")
    assert [i.cls for i in reg.incidents] == [IMMOBILE]
    assert not any("still_change" in x.reasons for x in ws)  # V3 itself still never flags it
    assert reg.incidents[0].opened_us >= 66 * US  # nothing while walking: the square stops at 66 s


def test_demo_zone_files_are_marked_and_unvalidated():
    demos = sorted((ROOT / "experiments/cv_filter/zones").glob("*_demo.json"))
    for path in demos:
        d = json.loads(path.read_text())
        assert d["demo"] is True and d["validated_by"] is None and "NOT VALIDATED" in d["note"]
        load_zone(path)  # well formed


def test_placeholder_zone_file_never_fires():
    for path in (ROOT / "experiments/cv_filter/zones").glob("*.json"):
        if path.stem.endswith("_demo"):
            continue
        z = load_zone(path)
        assert json.loads(path.read_text())["validated_by"] is None
        assert not any(z.forbidden) and not any(z.armed(h * 3600) for h in range(24))
        assert z.r2_mode in ("alert", "triage")
