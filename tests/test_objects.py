"""Left-object branch (ARCHITECTURE.md version 1, section 7; step 2). Offline: synthetic observations, synthetic
frames, stub detectors, fake client. No network, no Gemini call."""
import json

import numpy as np
import pytest

from security_augmented.activity_filter import US
from security_augmented.objects import (ObjectBudget, ObjectPiece, ObjectTracker, Observation, cap_comparison,
                                        neighbours, questions)

S = US


def piece(still_start=20 * S, created=60 * S, before=10 * S):
    p = ObjectPiece("C-obj-001", "C", [5], created, still_start, before)
    p.state = "watching"
    return p


def feed(p, seq, start=0, persistent=True):
    """seq: one character per 5 s observation from `start`: P person, . nobody, ? unknown, x nobody but the
    object is gone (persistence miss)."""
    for k, ch in enumerate(seq):
        t = start + k * 5 * S
        if ch == "P":
            p.feed(Observation(t, True))
        elif ch == "?":
            p.feed(Observation(t, None))
        else:
            p.feed(Observation(t, False, None if t < p.still_start_us else (ch != "x" and persistent)))


# ---------- the automaton ----------

def test_eligible_60_s_after_the_owner_was_last_seen_and_not_at_59_s():
    p = piece()
    feed(p, "PP" + "." * 11)  # owner at 0 and 5 s (putting the object down), then nobody until 60 s; still from 20 s
    assert p.last_presence_us == 5 * S and p.state == "watching"  # at 60 s: 55 s of absence, not yet
    feed(p, ".", start=65 * S)
    assert p.state == "eligible" and p.eligible_us == 65 * S  # 60 s after the last presence, not 30 + 60


def test_without_a_seen_owner_the_clock_starts_at_the_stillness():
    p = piece(still_start=20 * S)
    feed(p, "." * 17)  # 0..80 s
    assert p.last_presence_us is None and p.eligible_us == 80 * S


def test_a_passer_by_does_not_reset_the_clock_but_the_owner_returning_does():
    p = piece()
    feed(p, "PP" + "...." + "P" + "......" + ".." )  # one person at 30 s, then gone
    assert p.passers == 1 and p.last_presence_us == 5 * S and p.state == "eligible" and p.eligible_us == 65 * S
    feed(p, "PP", start=70 * S)  # the owner comes back: eligible -> watching, clock restarts
    assert p.state == "watching" and p.eligible_us is None and p.last_presence_us == 75 * S


def test_unknown_observations_block_eligibility_beyond_15_s():
    ok = piece()
    feed(ok, "PP" + "......???...." )  # 3 unknown in a row: allowed
    assert ok.state == "eligible"
    blocked = piece()
    feed(blocked, "PP" + ".....????....")  # 4 in a row (20 s): owner unknown, waits
    assert blocked.state == "watching" and blocked.owner_unknown
    few = piece()
    feed(few, "PP" + "..??.??.??.??")  # fewer than 8 "nobody" in the last 12
    assert few.state == "watching" and few.owner_unknown


def test_an_object_that_is_taken_away_closes_the_piece():
    p = piece()
    feed(p, "PP" + "....." + "xx")
    assert p.state == "withdrawn" and p.closed_us == 40 * S
    one = piece()
    feed(one, "PP" + "....." + "x." + "......")  # one miss is not enough
    assert one.state == "eligible"


def test_someone_staying_next_to_it_for_5_minutes_makes_the_branch_blind():
    p = piece()
    feed(p, "P" * 61)  # 0 .. 300 s
    assert p.state == "surrounded" and p.closed_us == 300 * S
    q = piece()
    feed(q, "P" * 30 + "?" + "P" * 29)  # an unknown does not break the presence
    assert q.state == "watching"


# ---------- the hourly cap ----------

def test_the_12th_question_goes_the_13th_waits_for_a_debit_to_expire(tmp_path):
    b = ObjectBudget(12, tmp_path / "budget.json")
    for k in range(12):
        assert b.allows("C", k * S)
        b.debit("C", k * S)
    assert not b.allows("C", 100 * S) and not b.allows("C", 3599 * S)
    assert b.allows("C", 3600 * S) and b.allows("OTHER", 100 * S)
    again = ObjectBudget(12, tmp_path / "budget.json")  # a restart keeps the debits
    assert not again.allows("C", 100 * S)
    assert ObjectBudget(None).allows("C", 0)
    cmp = cap_comparison([k * 60 * S for k in range(30)])
    assert cmp["12"]["sent"] == 12 and cmp["12"]["held_back"] == 18 and cmp["None"]["sent"] == 30
    assert cmp["6"]["sent"] == 6 and cmp["24"]["sent"] == 24


# ---------- the driver ----------

def scene(objects, persons=()):
    """observe and crop for a synthetic camera: `objects` maps cell -> (appear_s, gone_s); `persons` lists
    (cell, from_s, to_s) where someone stands."""
    def observe(t, cells):
        return any(c in neighbours(cells) and a * S <= t < b * S for c, a, b in persons)

    def crop(t, cells):
        on = any(c in cells and a * S <= t < b * S for c, (a, b) in objects.items())
        return np.full((36, 64), 200.0 if on else 90.0, np.float32)
    return observe, crop


def test_tracker_observes_every_5_s_from_the_buffer_and_asks_once():
    observe, crop = scene({5: (20, 10_000)}, persons=[(5, 0, 18)])  # the owner leaves at 18 s
    tr = ObjectTracker("C", observe, crop, duration_us=200 * S)
    (p,) = tr.run([(60 * S, [5], 20 * S, "r2", 5)])
    assert p.before_us == 10 * S and p.activated_us == 60 * S  # 5 s of margin before the still start (20 s)
    assert p.observations[0].t_us == 0 and p.last_presence_us == 15 * S  # seen in the buffer, before creation
    assert (p.eligible_us, p.question_us, p.question_window, p.state) == (75 * S, 75 * S, 7, "asked")
    assert questions(tr.pieces) == {7: [{"cells": [5], "object": {
        "piece": "C-obj-001", "source": "r2", "created_us": 60 * S, "still_start_us": 20 * S, "before_us": 10 * S,
        "last_presence_us": 15 * S, "eligible_us": 75 * S, "question_us": 75 * S, "delayed_us": 0, "passers": 0}}]}
    n = len(p.observations)
    assert all(o.t_us <= 75 * S for o in p.observations) and n == 16  # no observation after the question


def test_reports_on_a_live_piece_are_duplicates_and_at_most_4_pieces_are_watched():
    observe, crop = scene({c: (0, 10_000) for c in (0, 3, 12, 15, 6)})
    tr = ObjectTracker("C", observe, crop, duration_us=40 * S)
    tr.run([(30 * S, [0], 0, "r2", 2), (30 * S, [3], 0, "r2", 2), (30 * S, [12], 0, "r2", 2),
            (30 * S, [15], 0, "r2", 2), (30 * S, [6], 0, "r2", 2), (35 * S, [0, 1], 0, "r2", 3)])
    states = [p.state for p in tr.pieces]
    assert len(tr.pieces) == 5 and tr.duplicates == 1 and tr.pieces[0].duplicates == 1
    assert tr.pieces[4].activated_us is None and states[4] == "ended"  # the fifth waited for a slot


def test_a_before_image_older_than_the_buffer_is_lost_and_light_guard_is_unknown():
    observe, crop = scene({5: (20, 10_000)})
    tr = ObjectTracker("C", observe, crop, duration_us=300 * S, light_times=[100 * S])
    late = tr.create([5], 200 * S, 20 * S)
    assert late.before_us is None  # 10 s is more than 120 s before the creation
    tr2 = ObjectTracker("C", observe, crop, duration_us=120 * S, light_times=[70 * S + 500_000])
    (p,) = tr2.run([(60 * S, [5], 20 * S, "r2", 5)])
    assert [o.why_unknown for o in p.observations if o.person is None] == ["light_guard"]


def test_the_cap_holds_a_question_back_and_sends_it_when_a_debit_expires():
    observe, crop = scene({5: (20, 10_000)})
    budget = ObjectBudget(1)
    budget.debit("C", 0)
    tr = ObjectTracker("C", observe, crop, duration_us=3700 * S, budget=budget)
    (p,) = tr.run([(60 * S, [5], 20 * S, "r2", 5)])
    assert p.state == "asked" and p.eligible_us == 80 * S and p.question_us == 3600 * S
    assert p.delayed_us == 3520 * S and p.question_window == 360


# ---------- the chain and the replay, end to end on synthetic frames ----------

cv2 = pytest.importorskip("cv2")
W, H = 384, 216


def native(t_us):
    rng = np.random.default_rng(int(t_us // 200_000))
    img = np.clip(np.full((H, W, 3), 90.0) + rng.normal(0, 5.5, (H, W, 3)), 0, 255).astype(np.uint8)
    if t_us >= 20 * S:  # a box appears at 20 s in cell 5 (x 96-192, y 54-108) and stays
        img[64:96, 120:160] = 160
    return img


def analysis(duration):
    for k in range(duration // 200_000):
        t = k * 200_000
        yield t, cv2.cvtColor(native(t), cv2.COLOR_RGB2GRAY)


class Nobody:
    name = "nobody"

    def __call__(self, image):
        return []


def test_chain_turns_an_unattended_box_into_one_object_question_with_a_before_image():
    from security_augmented.activity_filter import FilterParams
    from security_augmented.chain import ChainConfig, run
    from security_augmented.hybrid import plan, replay
    V3 = FilterParams(scale_width=384, grid=4, motion_threshold=0.004, change_threshold=0.032, post_windows=0)
    dur = 120 * S
    cfg = ChainConfig(camera="CAM", filter=V3, source_size=(W, H), hybrid=True)
    res, boards = run(analysis(dur), dur, native, cfg, detector=Nobody())
    branch = res["hybrid"]["object_branch"]
    (p,) = [x for x in branch["pieces"] if x["state"] == "asked"]
    assert p["before_us"] < 20 * S <= p["still_start_us"] + 5 * S and p["question_us"] - p["still_start_us"] >= 60 * S
    (e,) = [e for e in res["hybrid"]["windows"] if "object" in e["reasons"]]
    zoom = next(r for r in e["regions"] if r["why"] == "object")
    assert zoom["instants_us"][:2] == [p["before_us"], p["still_start_us"]]  # before, still start, last instant
    calls = plan(res)
    (call,) = [c for c in calls if "object" in c.reasons]
    assert f"In {zoom['name']}, the first instant was taken before" in call.question

    def said(*findings):
        return lambda c: {"text": json.dumps({"findings": [{"verdict": v, "region": r, "reason": "x"}
                                                           for v, r in findings], "summary": "s"}), "latency_ms": 3000}
    reg, _ = replay(calls, lambda c: said(("OBJECT_LEFT", zoom["name"]))(c) if c.key == call.key else said()(c))
    (inc,) = reg.incidents
    assert inc.cls == "object_left" and inc.object["before_us"] == p["before_us"] and inc.object["piece"] == p["id"]
    reg, log = replay(plan(res), said())
    assert reg.incidents == [] and log["judged_no_object"]
    # A Gemini hint (OBJECT_LEFT outside an object candidate) creates a piece on a second pass.
    res2, _ = run(analysis(dur), dur, native, cfg, detector=Nobody(), object_hints=[{"t_us": 100 * S, "cells": [15]}])
    assert any(x["source"] == "hint" for x in res2["hybrid"]["object_branch"]["pieces"])


def test_an_object_question_waiting_10_minutes_is_shown_unverified():
    from security_augmented.hybrid import plan, replay
    ws = [{"window": k, "start_us": 0 + k, "end_us": 10 * S, "ready_us": 10 * S, "reasons": ["object"],
           "v3_reasons": [], "pieces": [{"role": "object", "cells": [5], "anchor": [5], "rejected": False,
                                         "note": None, "object": {"piece": f"C-obj-{k}", "before_us": 0}}],
           "board": None, "regions": [{"name": "Z1", "cell": 5, "why": "object", "cells": [5]}]} for k in range(46)]
    calls = plan({"camera": "C", "hybrid": {"windows": ws}})
    slow = lambda c: {"text": json.dumps({"findings": [], "summary": "s"}), "latency_ms": 14_000}  # noqa: E731
    reg, log = replay(calls, slow)
    late = [i for i in reg.incidents if i.verification == "unverified"]
    assert late and all(i.cls == "object_left" and i.source == "failed_judgement" and i.object for i in late)
    assert log["not_judged"] == []  # objects wait instead of being dropped as stale


# ---------- the light check (step 2 bis) ----------

def _grey_frame(img):
    from security_augmented.objects import CHECK_WIDTH
    g = img.mean(axis=2) if img.ndim == 3 else img
    return cv2.resize(np.asarray(g, np.float32), (CHECK_WIDTH, round(g.shape[0] * CHECK_WIDTH / g.shape[1])),
                      interpolation=cv2.INTER_AREA)


def test_change_features_tell_an_object_from_a_light_change():
    from security_augmented.objects import change_features
    b = _grey_frame(native(10 * S))
    yy, xx = np.mgrid[0:b.shape[0], 0:b.shape[1]]
    small, dark = b.copy(), b.copy()
    small[40:44, 60:64] = 160  # a bag of 4 x 4 pixels at 192 px wide
    dark[40:52, 60:76] = 30
    objects = {"box": _grey_frame(native(80 * S)), "small": small, "dark bag": dark}
    lights = {"uniform +8": b + 8, "uniform -40": b - 40,
              "lamp +30": b + 30 * np.exp(-((xx - 72) ** 2 + (yy - 40) ** 2) / (2 * 30 ** 2)),
              "lamp +60 narrow": b + 60 * np.exp(-((xx - 72) ** 2 + (yy - 40) ** 2) / (2 * 12 ** 2))}
    for name, after in objects.items():
        f = change_features(b, np.clip(after, 0, 255), [5])
        assert not f["light_like"], (name, f)
    for name, after in lights.items():
        f = change_features(b, np.clip(after, 0, 255), [5])
        assert f["light_like"], (name, f)
    # each criterion on its own: diffuse, not local, no contour
    assert change_features(b, b + 8, [5])["concentration"] == 0.0
    assert change_features(b, np.clip(b - 40, 0, 255), [5])["locality"] < 2.0
    assert change_features(b, b + 30 * np.exp(-((xx - 72) ** 2 + (yy - 40) ** 2) / (2 * 30 ** 2)), [5])["edge_px"] == 0


def test_a_light_change_closes_the_piece_without_a_question_and_an_object_is_still_asked():
    def frames(shift_from=None, box_from=None):
        def grey(t):
            g = np.full((108, 192), 90.0, np.float32)
            if shift_from is not None and t >= shift_from * S:
                g += 9.0  # the whole image a little brighter, as at G509 around 124 s
            if box_from is not None and t >= box_from * S:
                g[30:50, 55:80] = 170.0  # a box in cell 5
            return g
        return grey
    observe, crop = scene({5: (20, 10_000)})  # persistence holds in both cases (the crop sees "something")
    light = ObjectTracker("C", observe, crop, duration_us=120 * S, frame_grey=frames(shift_from=20))
    (p,) = light.run([(60 * S, [5], 20 * S, "r2", 5)])
    assert p.state == "light_change" and p.question_us is None and p.light["light_like"] and p.closed_us == 80 * S
    assert questions(light.pieces) == {}
    obj = ObjectTracker("C", observe, crop, duration_us=120 * S, frame_grey=frames(box_from=20))
    (q,) = obj.run([(60 * S, [5], 20 * S, "r2", 5)])
    assert q.state == "asked" and not q.light["light_like"]
    blind = ObjectTracker("C", observe, crop, duration_us=120 * S)  # no frame: no check, never a silent drop
    (r,) = blind.run([(60 * S, [5], 20 * S, "r2", 5)])
    assert r.state == "asked" and r.light is None
