"""Hybrid path (ARCHITECTURE.md version 1, step 1): one call per window, composed question v3, findings matrix,
anchor merge, alert clock, failures and degraded mode. A fake client only: no network, no Gemini call."""
import json
from types import SimpleNamespace

import pytest

from security_augmented.activity_filter import US
from security_augmented.hybrid import (BASE_VERDICTS, CallJournal, AnswerError, HybridGemini, answer_schema,
                                       call_key, compose_question, focus, parse_answer, plan, replay, window_union)
from security_augmented.incidents import (FIGHT, INTRUSION, OBJECT_LEFT, PERSON_DOWN, Candidate, Registry, Zone,
                                          alert_delay_us, process, zone_anchor, zone_components)

CAM = "G509"
STAIRS = [9, 10]  # the G509 demo zone: cells 9 and 10, one component


def r1(cells, rejected=False, anchor=STAIRS):
    return {"role": "R1", "cells": cells, "anchor": anchor, "rejected": rejected,
            "note": {"person": not rejected, "confidence": 0.9 if not rejected else None}}


def piece(role, cells):
    return {"role": role, "cells": cells, "anchor": cells, "rejected": False, "note": {"person": role == "person"}}


def region(name, cell, why, cells):
    return {"name": name, "cell": cell, "why": why, "cells": cells}


def entry(k, reasons, pieces=(), regions=()):
    return {"window": k, "start_us": k * 10 * US, "end_us": (k + 1) * 10 * US, "ready_us": (k + 1) * 10 * US,
            "reasons": list(reasons), "v3_reasons": [], "pieces": list(pieces), "board": f"b{k}.jpg",
            "regions": list(regions)}


def calls_for(*entries, session="s0"):
    return plan({"camera": CAM, "hybrid": {"windows": list(entries)}}, session)


def answer(findings=(), latency_ms=4000, summary="A scene."):
    return {"text": json.dumps({"findings": list(findings), "summary": summary}), "latency_ms": latency_ms}


def f(verdict, region_name, reason="seen"):
    return {"verdict": verdict, "region": region_name, "reason": reason}


class Scripted:
    """Fake client: window index -> list of answers (one per attempt) or an exception; counts calls per key."""

    def __init__(self, by_window=None, default=None):
        self.by_window, self.default, self.asked = by_window or {}, default or answer(), []

    def __call__(self, call):
        self.asked.append(call.key)
        got = self.by_window.get(call.window, self.default)
        if isinstance(got, list):
            got = got[min(len(got), sum(k == call.key for k in self.asked)) - 1]
        if isinstance(got, Exception):
            raise got
        return got


# ---------- one call per window, composed question ----------

STAIRS_WINDOW = entry(18, ["V3", "R1", "person"], [r1([9]), piece("person", [14])],
                      [region("Z1", 9, "R1", [9, 13]), region("Z2", 14, "person", [14, 15]),
                       region("Z3", 2, "active", [2])])


def test_one_window_with_several_rules_gives_one_call_and_one_composed_question():
    (call,) = calls_for(STAIRS_WINDOW)
    assert call.key == call_key(CAM, "s0", 180 * US) == f"{CAM}|s0|{180 * US}|v3"
    assert call.reasons == ["V3", "R1", "person"] and call.priority == 0 and call.retry_allowed
    q = call.question
    assert "Z1 is a FORBIDDEN ZONE" in q and "In Z2, something has stayed still" in q
    assert "Z3" not in q.split("no zoom. ")[1].split("Judge only")[0].replace("Z1 to Z3", "")  # no clause for V3
    assert q.count("FORBIDDEN ZONE") == 1 and "report FIGHT" in q and "PERSON_DOWN" in q and "OBJECT_LEFT" in q
    assert call.verdicts == ["INTRUSION", *BASE_VERDICTS] and call.regions == ["Z1", "Z2", "Z3", "V"]
    assert "never" not in q.lower() or "happened" not in q.lower()


def test_intrusion_is_permitted_only_when_an_r1_clause_is_present_and_regions_are_the_zooms_present():
    (call,) = calls_for(entry(3, ["V3"], [], [region("Z1", 5, "active", [5, 6])]))
    assert "INTRUSION" not in call.verdicts and call.regions == ["Z1", "V"]
    assert "FORBIDDEN" not in call.question and "stayed still" not in call.question
    schema = answer_schema(call.verdicts, call.regions)
    assert schema["properties"]["findings"]["maxItems"] == 3
    assert schema["properties"]["findings"]["items"]["properties"]["verdict"]["enum"] == list(BASE_VERDICTS)
    no_zoom = compose_question([])
    assert no_zoom[2] == ["V"] and "INTRUSION" not in no_zoom[1]


def test_answers_are_parsed_strictly():
    (call,) = calls_for(entry(3, ["V3"], [], [region("Z1", 5, "active", [5])]))
    ok = parse_answer(answer([f("FIGHT", "Z1"), f("FIGHT", "Z1"), f("PERSON_DOWN", "V")])["text"], call)
    assert [(x["verdict"], x["region"]) for x in ok] == [("FIGHT", "Z1"), ("PERSON_DOWN", "V")]  # repeat counted once
    assert parse_answer(answer([])["text"], call) == []
    bad = ["not json", json.dumps({"findings": []}), json.dumps({"verdict": "NOTHING", "region": "none", "reason": ""}),
           answer([f("INTRUSION", "Z1")])["text"],  # no R1 clause
           answer([f("FIGHT", "Z2")])["text"],  # no such zoom
           answer([f("FIGHT", "Z1"), f("PERSON_DOWN", "Z1"), f("OBJECT_LEFT", "Z1"), f("FIGHT", "V")])["text"]]
    for text in bad:
        with pytest.raises(ValueError):
            parse_answer(text, call)


def test_zoom_order_is_r1_then_person_then_object_then_v3_cells():
    pytest.importorskip("cv2")
    import numpy as np

    from security_augmented.planche import compose
    w = {"index": 0, "start_us": 0, "end_us": 10 * US, "first_active_us": US, "peak": {"source_time_us": 5 * US},
         "motion_cells": [0.0] * 16, "changed_cells": [0.0] * 16, "active_cells": [0], "reasons": ["activity"]}
    w["motion_cells"][0], w["motion_cells"][11] = 0.2, 0.01
    e = {"pieces": [r1([11, 10]), piece("person", [5]), piece("object", [15])]}
    assert focus(e, w) == [(11, "R1"), (5, "person"), (15, "object")]  # R1: its most moving cell
    img = np.full((1080, 1920, 3), 90, np.uint8)  # MEVA size: a zoom is one cell
    _, meta = compose(w, lambda t: img, camera=CAM, focus_cells=focus(e, w), zoom_prefix="Z")
    assert [(r["name"], r["why"], r["cell"]) for r in meta["regions"]] == [("Z1", "R1", 11), ("Z2", "person", 5),
                                                                            ("Z3", "object", 15)]
    assert all(r["cells"][0] == r["cell"] for r in meta["regions"])
    _, meta = compose(w, lambda t: img, camera=CAM, focus_cells=[(5, "person")], zoom_prefix="Z")
    assert [r["why"] for r in meta["regions"]] == ["person", "active"]  # then V3's own cells


def test_window_union_pools_v3_and_rule_reasons_and_counts_what_is_not_sent():
    zone = Zone(CAM, 4, tuple(c in STAIRS for c in range(16)), ((0, 24 * 3600),))
    ws = [SimpleNamespace(index=k, start_us=k * 10 * US, end_us=(k + 1) * 10 * US, send=k in (1, 2),
                          available_at_us=((k + 1) * 10 * US if k == 1 else None) if k in (1, 2) else None,
                          reasons=["activity"] if k in (1, 2) else [],
                          motion_cells=[0.05 if c == 9 and k in (2, 3) else 0.0 for c in range(16)],
                          active_cells=[9] if k in (2, 3) else []) for k in range(5)]
    seen = iter([{"person": False}, {"person": True}])  # window 3: R1 turned down by the detector

    def confirm(w, p):
        return {"person": w.index == 2 or (p.rule == "R2" and next(seen)["person"])}
    reg, _ = process(ws, CAM, zone=zone, still={4: [0], 1: [5]}, r2_mode="triage", r1_confirm=confirm,
                     r2_confirm=confirm)
    union, side = window_union(ws, reg, objects={0: [[12]]})
    got = {e["window"]: (e["reasons"], [(p["role"], p["rejected"]) for p in e["pieces"]]) for e in union}
    assert got == {0: (["object"], [("object", False)]), 1: (["V3"], []), 2: (["V3", "R1"], [("R1", False)]),
                   3: (["R1"], [("R1", True)]), 4: (["person"], [("person", False)])}
    assert side["object_pending"] == [{"window": 1, "cells": [5], "start_us": 10 * US, "end_us": 20 * US}]
    assert {e["window"]: e["ready_us"] for e in union}[3] == 40 * US  # a rule window is ready at its end


# ---------- what the findings do (4.4) ----------

def test_intrusion_and_fall_in_the_same_window_give_one_label_and_one_incident():
    calls = calls_for(STAIRS_WINDOW)
    reg, log = replay(calls, Scripted({18: answer([f("INTRUSION", "Z1"), f("PERSON_DOWN", "Z2")])}))
    intr, fall = reg.incidents
    assert intr.cls == INTRUSION and intr.verification == "confirmed" and intr.pre_alert_at_us == 190 * US
    assert fall.cls == PERSON_DOWN and fall.anchor == [14, 15] and fall.source == "model" and fall.pre_alert_at_us is None
    assert [n["kind"] for n in intr.notifications] == ["pre_alert", "label"]
    assert [n["kind"] for n in fall.notifications] == ["alert"]
    assert log["attempts"] == 1 and log["windows_with_findings"] == 1 and log["findings"] == 2


def test_the_pre_alert_comes_first_and_survives_an_empty_late_or_invalid_answer():
    for client, label in [(Scripted({18: answer([])}), "not_confirmed"),
                          (Scripted({18: answer([], latency_ms=16_000)}), None),  # over 15 s: a timeout, twice
                          (Scripted({18: {"text": "{oops", "latency_ms": 3000}}), None),
                          (Scripted({18: AnswerError("error: ResourceExhausted", 200)}), None)]:
        reg, log = replay(calls_for(STAIRS_WINDOW), client)
        (intr,) = [i for i in reg.incidents if i.cls == INTRUSION]
        assert intr.pre_alert_at_us == 190 * US and intr.state == "open" and intr.verification == label
        assert intr.notifications[0] == {"kind": "pre_alert", "at_us": 190 * US, "key": None}
        if label is None:
            assert len(client.asked) == 2 and log["not_judged"][0]["window"] == 18  # one retry: a rule window


def test_a_label_is_raised_to_confirmed_but_never_lowered():
    reg = Registry()
    _, inc = reg.add(Candidate(INTRUSION, CAM, [9], 0, 10 * US, "R1", 0), anchor=STAIRS)
    reg.label(inc.id, "not_confirmed")
    reg.label(inc.id, "confirmed")
    reg.label(inc.id, "not_confirmed")
    assert inc.verification == "confirmed" and [n.get("label") for n in inc.notifications[1:]] == ["not_confirmed",
                                                                                                  "confirmed"]


def test_the_detector_delays_an_intrusion_but_never_removes_it():
    turned_down = entry(18, ["V3", "R1"], [r1([9], rejected=True)], [region("Z1", 9, "R1", [9, 13])])
    reg, _ = replay(calls_for(turned_down), Scripted({18: answer([f("INTRUSION", "Z1")], latency_ms=4000)}))
    (inc,) = reg.incidents
    assert inc.cls == INTRUSION and inc.verification == "confirmed" and inc.source == "model"
    assert inc.pre_alert_at_us is None and inc.notifications[0] == {"kind": "alert", "at_us": 194 * US,
                                                                    "key": f"{CAM}|s0|{180 * US}|v3"}
    assert inc.anchor == STAIRS
    # Gemini sees nobody either: no incident.
    reg, _ = replay(calls_for(turned_down), Scripted({18: answer([])}))
    assert reg.incidents == []
    # No valid answer, or the piece got no zoom: never judged, so the intrusion opens, labelled unverified.
    reg, _ = replay(calls_for(turned_down), Scripted({18: AnswerError("error: Unavailable")}))
    assert [(i.cls, i.verification, i.source) for i in reg.incidents] == [(INTRUSION, "unverified", "failed_judgement")]
    hidden = entry(18, ["V3", "R1"], [r1([9], rejected=True)], [region("Z1", 3, "active", [3])])
    reg, log = replay(calls_for(hidden), Scripted({18: answer([])}))
    assert [(i.cls, i.verification) for i in reg.incidents] == [(INTRUSION, "unverified")]
    assert log["not_shown"] == [{"window": 18, "role": "R1", "cells": [9]}]


def test_intrusion_outside_a_forbidden_zoom_is_only_logged():
    reg, log = replay(calls_for(STAIRS_WINDOW), Scripted({18: answer([f("INTRUSION", "Z1"), f("INTRUSION", "V")])}))
    assert [i.cls for i in reg.incidents] == [INTRUSION] and log["outside_zone"][0]["region"] == "V"


def test_object_left_alerts_only_on_an_object_candidate():
    v3_only = entry(5, ["V3"], [], [region("Z1", 6, "active", [6, 7])])
    reg, log = replay(calls_for(v3_only), Scripted({5: answer([f("OBJECT_LEFT", "Z1")])}))
    assert reg.incidents == [] and log["object_hints"] == [{"window": 5, "region": "Z1", "cells": [6, 7],
                                                            "reason": "seen"}]
    obj = entry(9, ["object"], [piece("object", [12])], [region("Z1", 12, "object", [12, 13])])
    reg, log = replay(calls_for(obj), Scripted({9: answer([f("OBJECT_LEFT", "Z1")])}))
    assert [(i.cls, i.anchor) for i in reg.incidents] == [(OBJECT_LEFT, [12])]  # the piece's anchor, not the zoom's
    reg, log = replay(calls_for(obj), Scripted({9: answer([])}))
    assert reg.incidents == [] and log["judged_no_object"] == [{"window": 9, "cells": [12]}]


def test_a_finding_on_v_or_on_a_board_without_zooms_is_a_full_frame_incident():
    calls = calls_for(entry(4, ["V3"], [], []), entry(5, ["V3"], [], [region("Z1", 6, "active", [6])]))
    reg, _ = replay(calls, Scripted({4: answer([f("FIGHT", "V")]), 5: answer([f("FIGHT", "Z1")])}))
    full, local = reg.incidents
    assert full.full_frame and full.anchor == [] and not local.full_frame and local.anchor == [6]


def test_the_anchor_of_a_zoom_covering_more_than_a_block_is_a_2x2_block_around_its_own_cell():
    """Pilot bug (ARCHITECTURE.md 5.1, 'bloc de 2x2'): on a small frame (CAVIAR 384x288) a zoom covers all 16
    cells; the anchor took the first four ([10, 4, 5, 6], three columns wide) instead of a 2x2 block. The anchor keeps
    the zoom's own cell and the most covered cells that stay inside one 2x2 block."""
    whole = [10, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15, 0, 1, 2, 3]  # as planche.covered_cells gives it
    calls = calls_for(entry(0, ["V3"], [], [region("Z1", 10, "active", whole)]))
    reg, _ = replay(calls, Scripted({0: answer([f("PERSON_DOWN", "Z1")])}))
    (inc,) = reg.incidents
    assert inc.anchor == [5, 6, 9, 10]
    calls = calls_for(entry(0, ["V3"], [], [region("Z1", 9, "active", [9, 13])]))  # within a block: unchanged
    reg, _ = replay(calls, Scripted({0: answer([f("PERSON_DOWN", "Z1")])}))
    assert reg.incidents[0].anchor == [9, 13]


# ---------- anchor merge (section 5) ----------

def add(reg, cls, cells, k, *, anchor=None, full=False, start=None):
    start = k * 10 * US if start is None else start
    return reg.add(Candidate(cls, CAM, cells, start, start + 10 * US, "model", k), anchor=anchor, full_frame=full)


def test_two_simultaneous_falls_in_two_blocks_are_two_incidents():
    reg = Registry()
    assert add(reg, PERSON_DOWN, [0, 1], 3)[0] == add(reg, PERSON_DOWN, [10, 11], 3)[0] == "opened"
    assert len(reg.incidents) == 2


def test_the_anchor_never_grows_so_merges_never_chain():
    reg = Registry()
    add(reg, PERSON_DOWN, [0, 1], 0)
    assert add(reg, PERSON_DOWN, [1, 2], 1)[0] == "merged"  # touches the anchor
    kind, inc = add(reg, PERSON_DOWN, [2, 3], 2)  # touches the merged piece, not the anchor
    assert kind == "opened" and reg.incidents[0].anchor == [0, 1] and inc.anchor == [2, 3]


def test_the_gap_is_strictly_below_60_s():
    reg = Registry()
    add(reg, FIGHT, [5], 0)  # ends at 10 s
    assert add(reg, FIGHT, [5], 0, start=10 * US + 59_900_000)[0] == "merged"
    assert reg.incidents[0].last_end_us == 79_900_000
    assert add(reg, FIGHT, [5], 0, start=79_900_000 + 60 * US)[0] == "opened"
    assert add(reg, PERSON_DOWN, [5], 0)[0] == "opened"  # another class never merges


def test_an_intrusion_anchor_is_its_forbidden_zone():
    two = Zone(CAM, 4, tuple(c in (0, 1, 14, 15) for c in range(16)), ((0, 24 * 3600),))
    assert zone_components(two) == [[0, 1], [14, 15]] and zone_anchor(two, [15]) == [14, 15]
    from security_augmented.activity_filter import FilterParams, Window
    V3 = FilterParams(scale_width=384, grid=4, motion_threshold=0.004, change_threshold=0.032, post_windows=0)

    def w(k, *on):
        mc = [0.05 if c in on else 0.0 for c in range(16)]
        return Window(k, k * V3.window_us, (k + 1) * V3.window_us, 50, max(mc), None, 0.0, None, None,
                      motion_cells=mc, changed_cells=[0.0] * 16, active_cells=list(on))
    reg, events = process([w(0, 0, 15)], CAM, zone=two)  # two zones in one window
    assert [e[1] for e in events] == ["opened", "opened"] and [i.pre_alert_at_us for i in reg.incidents] == [10 * US] * 2
    stairs = Zone(CAM, 4, tuple(c in STAIRS for c in range(16)), ((0, 24 * 3600),))
    reg, events = process([w(18, 9), w(19, 10), w(20, 9, 10)], CAM, zone=stairs)  # down the whole stairs
    assert [e[1] for e in events] == ["opened", "merged", "merged"] and reg.incidents[0].anchor == STAIRS


def test_a_full_frame_signal_merges_only_with_a_full_frame_incident():
    reg = Registry()
    add(reg, FIGHT, [], 0, full=True)
    assert add(reg, FIGHT, [5], 1)[0] == "opened"
    assert add(reg, FIGHT, [], 2, full=True)[0] == "merged"
    with pytest.raises(ValueError):
        add(reg, FIGHT, [5], 3, full=True)


def test_the_same_answer_applied_twice_changes_nothing():
    calls = calls_for(STAIRS_WINDOW)
    client = Scripted({18: answer([f("INTRUSION", "Z1"), f("PERSON_DOWN", "Z2")])})
    reg, _ = replay(calls, client)
    before = reg.to_json()
    from security_augmented.hybrid import apply_outcome
    journal_rec = {"key": calls[0].key, "status": "judged", "at_us": 194 * US,
                   "findings": [f("PERSON_DOWN", "Z2")], "sent_us": 190 * US, "response_us": 194 * US}
    apply_outcome(reg, calls[0], journal_rec, {}, {"windows_with_findings": 0, "findings": 0})
    assert reg.to_json() == before


def test_after_acknowledgement_late_and_persistent_signals_are_silent_then_a_new_incident_follows():
    reg = Registry()
    _, inc = add(reg, PERSON_DOWN, [5], 0)  # window 0-10 s
    reg.acknowledge(inc.id, "operator-1", 30 * US)
    assert add(reg, PERSON_DOWN, [5], 1)[0] == "late"  # window ended at 20 s, before the acknowledgement
    assert add(reg, PERSON_DOWN, [5], 0, start=30 * US + 119 * US)[0] == "persistent"
    assert len(reg.incidents) == 1 and inc.state == "acknowledged" and len(inc.notifications) == 1
    kind, new = add(reg, PERSON_DOWN, [5], 0, start=30 * US + 120 * US)
    assert kind == "opened" and new.follows == inc.id and new.state == "open"
    assert [e.get("after_acknowledgement") for e in inc.evidence] == [None, "late", "persistent"]


# ---------- clock (section 6) ----------

def test_every_incident_keeps_its_clock_and_the_alert_delay_runs_to_the_display():
    calls = calls_for(STAIRS_WINDOW)
    reg, _ = replay(calls, Scripted({18: answer([f("INTRUSION", "Z1"), f("PERSON_DOWN", "Z2")], latency_ms=4200)}))
    intr, fall = reg.incidents
    # The rule opened the intrusion at 190 s; Gemini's answer fills its sending and answer times.
    assert intr.clock == {"window_end_us": 190 * US, "local_decision_us": 190 * US, "sent_us": 190 * US,
                          "response_us": 194_200_000, "incident_us": 190 * US, "displayed_us": None,
                          "card_opened_us": None, "acknowledged_us": None, "closed_us": None}
    assert (fall.clock["window_end_us"], fall.clock["sent_us"], fall.clock["response_us"], fall.clock["incident_us"]) \
        == (190 * US, 190 * US, 194_200_000, 194_200_000)
    assert alert_delay_us(fall, 183 * US) is None  # not displayed yet: no delay
    reg.displayed(fall.id, 195 * US)
    reg.displayed(fall.id, 199 * US)  # the first display counts
    reg.card_opened(fall.id, 210 * US)
    reg.acknowledge(fall.id, "operator-1", 230 * US)
    assert alert_delay_us(fall, 183 * US) == 12 * US
    assert (fall.clock["card_opened_us"], fall.clock["acknowledged_us"]) == (210 * US, 230 * US)


# ---------- failures, journal, degraded mode (4.5) ----------

def v3_window(k):
    return entry(k, ["V3"], [], [region("Z1", 6, "active", [6])])


def test_no_retry_for_a_v3_window_and_stale_windows_are_not_judged():
    reg, log = replay(calls_for(v3_window(1)), Scripted({1: AnswerError("error: Internal", 500)}))
    assert log["attempts"] == 1 and log["not_judged"] == [{"window": 1, "reason": "error: Internal"}]
    # One worker, 14 s answers, one window every 10 s: each waits 4 s more than the last; window 6 would be sent
    # 24 s after its end, so it is dropped unsent (window 5, at exactly 20 s, still goes).
    slow = Scripted(default=answer([], latency_ms=14_000))
    reg, log = replay(calls_for(*[v3_window(k) for k in range(7)]), slow)
    assert len(slow.asked) == 6 and log["not_judged"] == [{"window": 6, "reason": "stale"}]
    assert log["uncovered_us"] == [[60 * US, 70 * US]] and log["max_wait_us"] == 24 * US


def test_three_not_judged_windows_in_a_row_start_degraded_mode_which_ends_with_a_valid_answer():
    down = Scripted({k: AnswerError("error: Unavailable", 1000) for k in range(3)})
    reg, log = replay(calls_for(*[v3_window(k) for k in range(5)]), down)
    assert log["technical"] == [{"kind": "analysis_unavailable", "at_us": 31 * US}]
    assert log["degraded"] == [[31 * US, 44 * US]] and log["degraded_s"] == 13.0  # window 3 answered at 44 s
    assert len(log["not_judged"]) == 3 and len(log["uncovered_us"]) == 3


def test_a_journalled_key_is_never_asked_again_even_after_a_restart(tmp_path):
    path = tmp_path / "calls.jsonl"
    calls = calls_for(STAIRS_WINDOW, v3_window(19))
    first = Scripted({18: answer([f("INTRUSION", "Z1")])})
    reg1, _ = replay(calls, first, journal=CallJournal(path))
    assert len(first.asked) == 2 and len(path.read_text().splitlines()) == 2
    again = Scripted()
    reg2, log = replay(calls_for(STAIRS_WINDOW, v3_window(19)), again, journal=CallJournal(path))  # a restart
    assert again.asked == [] and log["journal_hits"] == 2 and reg2.to_json() == reg1.to_json()
    with pytest.raises(ValueError):
        CallJournal(path).record({"key": calls[0].key, "status": "judged", "at_us": 0})


def test_requests_are_served_r1_first_and_late_answers_apply_to_their_own_window():
    calls = calls_for(v3_window(17), STAIRS_WINDOW)  # both ready at 180 s and 190 s
    order = Scripted(default=answer([], latency_ms=12_000))
    replay(calls, order)
    assert order.asked == [calls[0].key, calls[1].key]  # V3 window 17 is alone when the worker is free
    both = [entry(18, ["V3"], [], [region("Z1", 6, "active", [6])]), entry(18, ["R1"], [r1([9])], [])]
    both[1]["window"], both[1]["start_us"] = 30, 300 * US
    both[1]["end_us"] = both[1]["ready_us"] = 190 * US  # same readiness, R1 served first
    sched = Scripted(default=answer([]))
    replay(calls_for(*both), sched)
    assert sched.asked[0].split("|")[2] == str(300 * US)
    # Two workers: window 19's answer arrives before window 18's, and each lands on its own window.
    calls = calls_for(entry(18, ["V3"], [], [region("Z1", 5, "active", [5])]),
                      entry(19, ["V3"], [], [region("Z1", 5, "active", [5])]))
    reg, _ = replay(calls, Scripted({18: answer([f("FIGHT", "Z1")], latency_ms=12_000),
                                     19: answer([f("FIGHT", "Z1")], latency_ms=1000)}), concurrency=2)
    (inc,) = reg.incidents
    assert [e["window"] for e in inc.evidence] == [19, 18] and inc.opened_us == 190 * US


# ---------- the adapter (never used without authorization) ----------

def test_the_adapter_needs_authorization_and_sends_the_call_schema(monkeypatch):
    with pytest.raises(PermissionError):
        HybridGemini.from_env(authorized=False)
    sent = []
    client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: sent.append(kw) or SimpleNamespace(
        text=answer([])["text"], usage_metadata=None)))
    (call,) = calls_for(STAIRS_WINDOW)
    got = HybridGemini(client).answer_fn({"b18.jpg": b"jpeg"})(call)
    assert json.loads(got["text"])["findings"] == []
    (req,) = sent
    assert req["contents"][0]["parts"][0]["text"] == call.question
    assert req["config"]["response_json_schema"] == answer_schema(call.verdicts, call.regions)
    assert req["config"]["thinking_config"] == {"thinking_level": "LOW"}
