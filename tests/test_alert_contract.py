"""The alert contract between the chain and the operator screen (experiments/cv_filter/ALERT_FORMAT.md): one test per
field added on 2 December 2026. Fake client only: no network, no Gemini call."""
import datetime
import hashlib
import inspect
import json

import pytest

from security_augmented import hybrid
from security_augmented.activity_filter import US
from security_augmented.hybrid import board_path, plan, replay, store_boards
from security_augmented.incidents import (CLASS_LABELS_FR, DEADLINES_S, INTRUSION, PERSON_DOWN, ActionLog, Candidate,
                                          IncidentIds, Registry, cells_box)

CAM = "G509"
STAIRS = [9, 10]
ORIGIN = datetime.datetime(2018, 3, 11, 16, 10, 0)  # MEVA G509: 2018-03-11 16:10:00, site local time
SHA = "ab" * 32


def r1(cells, rejected=False):
    return {"role": "R1", "cells": cells, "anchor": STAIRS, "rejected": rejected, "note": {"person": not rejected}}


def window(k, reasons, pieces, regions, sha=SHA):
    return {"window": k, "start_us": k * 10 * US, "end_us": (k + 1) * 10 * US, "ready_us": (k + 1) * 10 * US,
            "reasons": reasons, "v3_reasons": [], "pieces": pieces, "board": f"b{k}.jpg", "board_sha256": sha,
            "regions": regions}


STAIRS_W = window(18, ["V3", "R1", "person"], [r1([9]), {"role": "person", "cells": [14], "anchor": [14],
                                                         "rejected": False, "note": {"person": True}}],
                  [{"name": "Z1", "cell": 9, "why": "R1", "cells": [9, 13]},
                   {"name": "Z2", "cell": 14, "why": "person", "cells": [14, 15]}])


def calls_for(*ws, frame_size=(1920, 1080)):
    return plan({"camera": CAM, "hybrid": {"windows": list(ws), "frame_size": list(frame_size)}}, "s0")


def said(*findings, summary="A man walks down the stairs.", latency_ms=4200):
    return lambda call: {"text": json.dumps({"findings": [{"verdict": v, "region": r, "reason": t}
                                                          for v, r, t in findings], "summary": summary}),
                         "latency_ms": latency_ms}


def registry(tmp_path=None, **kw):
    return Registry(origin=ORIGIN, ids=IncidentIds(tmp_path / "ids.json" if tmp_path else None), session="s0", **kw)


# ---------- 1. Gemini's sentence, class, zoom and time on every incident, R1 included ----------

def test_an_r1_intrusion_keeps_geminis_sentence_class_zoom_and_time():
    reg, _ = replay(calls_for(STAIRS_W), said(("INTRUSION", "Z1", "A man with a backpack walks down the stairs.")),
                    registry=registry())
    intr = next(i for i in reg.incidents if i.cls == INTRUSION)
    (a,) = intr.answers
    assert (a["verdict"], a["region"], a["reason"]) == ("INTRUSION", "Z1", "A man with a backpack walks down the stairs.")
    assert a["summary"] == "A man walks down the stairs." and a["sent_us"] == 190 * US and a["response_us"] == 194_200_000
    assert intr.verification == "confirmed" and (intr.clock["sent_us"], intr.clock["response_us"]) == (190 * US,
                                                                                                         194_200_000)
    assert reg.to_json()[0]["answers"][0]["response_wall"] == "2018-03-11T16:13:14.200"


def test_an_answer_that_finds_nothing_is_kept_with_its_summary():
    reg, _ = replay(calls_for(STAIRS_W), said(summary="Empty stairs."), registry=registry())
    (intr,) = reg.incidents
    (a,) = intr.answers
    assert intr.verification == "not_confirmed" and a["verdict"] is None and a["reason"] is None
    assert a["summary"] == "Empty stairs." and a["response_us"] == 194_200_000
    assert a["board"]["zoom"] == "Z1"  # the zoom that showed the R1 piece


def test_an_incident_opened_by_gemini_keeps_the_finding_that_opened_it():
    reg, _ = replay(calls_for(STAIRS_W), said(("PERSON_DOWN", "Z2", "A person lies by the table.")),
                    registry=registry())
    fall = next(i for i in reg.incidents if i.cls == PERSON_DOWN)
    assert [(a["verdict"], a["region"], a["reason"]) for a in fall.answers] == [
        ("PERSON_DOWN", "Z2", "A person lies by the table.")]


def test_a_turned_down_r1_piece_confirmed_by_gemini_keeps_the_answer():
    w = window(18, ["V3", "R1"], [r1([9], rejected=True)], [{"name": "Z1", "cell": 9, "why": "R1", "cells": [9]}])
    reg, _ = replay(calls_for(w), said(("INTRUSION", "Z1", "A person on the stairs.")), registry=registry())
    (intr,) = reg.incidents
    assert intr.source == "model" and intr.answers[0]["reason"] == "A person on the stairs."


# ---------- 2. a closed state, distinct from acknowledged; only the operator closes ----------

def test_only_the_operator_closes_with_a_name_a_time_and_a_reason():
    reg = registry()
    _, inc = reg.add(Candidate(INTRUSION, CAM, [9], 180 * US, 190 * US, "R1", 18), anchor=STAIRS)
    for by, reason in (("", "false alarm"), ("operator-1", ""), ("operator-1", "   ")):
        with pytest.raises(ValueError):
            reg.close(inc.id, by, 200 * US, reason)
    reg.acknowledge(inc.id, "operator-1", 195 * US)
    assert inc.state == "acknowledged" and inc.closed_at_us is None
    reg.close(inc.id, "operator-1", 230 * US, "Person escorted out of the stairs")
    assert (inc.state, inc.closed_by, inc.closed_at_us, inc.close_reason) == (
        "closed", "operator-1", 230 * US, "Person escorted out of the stairs")
    assert inc.clock["closed_us"] == 230 * US and reg.to_json()[0]["closed_at_wall"] == "2018-03-11T16:13:50.000"
    with pytest.raises(ValueError):
        reg.close(inc.id, "operator-1", 240 * US, "again")
    with pytest.raises(ValueError):
        reg.acknowledge(inc.id, "operator-1", 240 * US)
    _, direct = reg.add(Candidate(INTRUSION, CAM, [0], 500 * US, 510 * US, "R1", 50), anchor=[0])
    reg.close(direct.id, "operator-2", 520 * US, "Maintenance crew, expected")  # open -> closed is allowed
    assert direct.state == "closed" and direct.acknowledged_at_us is None


def test_no_model_answer_changes_or_closes_the_state():
    assert ".close(" not in inspect.getsource(hybrid) and ".acknowledge(" not in inspect.getsource(hybrid)
    reg = registry()
    reg, _ = replay(calls_for(STAIRS_W), said(), registry=reg)
    (intr,) = reg.incidents
    assert intr.state == "open"
    reg.label(intr.id, "confirmed")
    reg.record_answer(intr.id, {"key": "k", "verdict": None, "response_us": 300 * US})
    assert intr.state == "open"


def test_a_signal_after_closing_follows_the_closed_incident():
    reg = registry()
    _, inc = reg.add(Candidate(PERSON_DOWN, CAM, [5], 0, 10 * US, "model", 0), source="model")
    reg.close(inc.id, "operator-1", 30 * US, "Person helped up")
    assert reg.add(Candidate(PERSON_DOWN, CAM, [5], 100 * US, 110 * US, "model", 10), source="model")[0] == "persistent"
    kind, new = reg.add(Candidate(PERSON_DOWN, CAM, [5], 150 * US, 160 * US, "model", 15), source="model")
    assert kind == "opened" and new.follows == inc.id and inc.state == "closed"


# ---------- 3. stable ids, wall-clock times ----------

def test_ids_are_stable_across_restarts_and_never_restart_at_1(tmp_path):
    calls = calls_for(STAIRS_W)
    reg1, _ = replay(calls, said(), registry=registry(tmp_path))
    first = reg1.incidents[0].id
    assert first == "G509-20180311-0001"
    reg2, _ = replay(calls_for(STAIRS_W), said(), registry=registry(tmp_path))  # a restart: same opening, same id
    assert reg2.incidents[0].id == first
    later = window(40, ["V3", "R1"], [r1([10])], [{"name": "Z1", "cell": 10, "why": "R1", "cells": [10]}])
    reg3, _ = replay(calls_for(later), said(), registry=registry(tmp_path))  # a new registry, a new opening
    assert reg3.incidents[0].id == "G509-20180311-0002"
    assert json.loads((tmp_path / "ids.json").read_text())["counters"] == {"G509|20180311": 2}
    assert Registry().add(Candidate(INTRUSION, CAM, [9], 0, 10 * US, "R1", 0))[1].id == "G509-0001"  # legacy


def test_every_time_has_its_wall_clock_twin():
    reg, _ = replay(calls_for(STAIRS_W), said(("INTRUSION", "Z1", "A man.")), registry=registry())
    reg.displayed(reg.incidents[0].id, 191 * US)
    d = reg.to_json()[0]
    assert d["opened_wall"] == "2018-03-11T16:13:00.000" and d["pre_alert_at_wall"] == "2018-03-11T16:13:10.000"
    assert d["clock_wall"]["window_end_wall"] == "2018-03-11T16:13:10.000"
    assert d["clock_wall"]["displayed_wall"] == "2018-03-11T16:13:11.000"
    assert d["clock_wall"]["closed_wall"] is None
    assert [n["at_wall"] for n in d["notifications"]][:2] == ["2018-03-11T16:13:10.000", "2018-03-11T16:13:14.200"]
    assert registry().video_us(ORIGIN + datetime.timedelta(seconds=191)) == 191 * US
    assert Registry().to_json() == [] and Registry().wall(5) is None


# ---------- 4. the board on the incident, independent of the script ----------

def test_the_incident_carries_its_board_path_and_zoom():
    reg, _ = replay(calls_for(STAIRS_W), said(("INTRUSION", "Z1", "A man."), ("PERSON_DOWN", "Z2", "Lying.")),
                    registry=registry())
    intr, fall = reg.incidents
    assert intr.board == {"path": f"data/boards/{CAM}/{SHA}.jpg", "sha256": SHA, "window": 18, "zoom": "Z1"}
    assert fall.board["zoom"] == "Z2" and intr.evidence[0]["board"]["path"] == board_path(CAM, SHA)
    assert intr.answers[0]["board"]["zoom"] == "Z1"


def test_store_boards_writes_each_board_at_its_fixed_path(tmp_path):
    jpg = b"\xff\xd8 a board"
    sha = hashlib.sha256(jpg).hexdigest()
    result = {"camera": CAM, "hybrid": {"windows": [{"window": 18, "board": "x.jpg", "board_sha256": sha}]}}
    (path,) = store_boards(result, {"x.jpg": jpg}, tmp_path)
    assert path == tmp_path / board_path(CAM, sha) and path.read_bytes() == jpg
    result["hybrid"]["windows"][0]["board_sha256"] = SHA
    with pytest.raises(ValueError):
        store_boards(result, {"x.jpg": jpg}, tmp_path)


# ---------- the other gaps: zone in pixels, deadline, display name, camera status, secondary, persistence ----------

def test_the_anchor_box_deadline_and_display_name():
    reg, _ = replay(calls_for(STAIRS_W), said(("PERSON_DOWN", "Z2", "Lying.")), registry=registry())
    intr, fall = reg.incidents
    assert intr.frame_size == [1920, 1080] and intr.anchor_box_px == [480, 540, 1440, 810] == cells_box(STAIRS,
                                                                                                         (1920, 1080))
    assert fall.anchor_box_px == [960, 810, 1920, 1080]
    assert (intr.deadline_s, fall.deadline_s) == (DEADLINES_S[INTRUSION], DEADLINES_S[PERSON_DOWN]) == (15, 60)
    assert intr.cls_label == CLASS_LABELS_FR[INTRUSION] == "Intrusion en zone interdite"
    assert cells_box([], (1920, 1080)) is None and cells_box([5], None) is None


def test_camera_status_and_secondary_findings_live_in_the_registry():
    v3 = [window(k, ["V3"], [], [{"name": "Z1", "cell": 6, "why": "active", "cells": [6]}]) for k in range(3)]
    shown = window(4, ["V3", "R1"], [r1([9])], [{"name": "Z1", "cell": 9, "why": "R1", "cells": [9]}])
    hidden = window(5, ["V3", "R1"], [r1([9])], [{"name": "Z1", "cell": 3, "why": "active", "cells": [3]}])

    def answer(call):
        if call.window < 3:
            raise hybrid.AnswerError("error: Unavailable", 1000)
        if call.window == 4:  # an R1 clause: INTRUSION is permitted, here on V, outside the forbidden zoom
            return said(("INTRUSION", "V", "Someone near the road."), ("OBJECT_LEFT", "Z1", "A bag."))(call)
        return said()(call)  # window 5: its R1 piece got no zoom, so no R1 clause and no INTRUSION permitted
    reg, _ = replay(calls_for(*v3, shown, hidden), answer, registry=registry())
    st = reg.status_json()
    assert [x["window"] for x in st["not_judged"]] == [0, 1, 2] and st["technical"][0]["kind"] == "analysis_unavailable"
    assert st["degraded"][0]["from_wall"] == "2018-03-11T16:10:31.000"
    assert st["not_shown"] == [{"window": 5, "role": "R1", "cells": [9], "start_us": 50 * US, "end_us": 60 * US,
                                "start_wall": "2018-03-11T16:10:50.000", "end_wall": "2018-03-11T16:11:00.000"}]
    kinds = [(s["kind"], s["region"], s["reason"]) for s in st["secondary"]]
    assert kinds == [("intrusion_outside_zone", "V", "Someone near the road."), ("object_hint", "Z1", "A bag.")]
    assert st["secondary"][1]["board"]["zoom"] == "Z1" and st["secondary"][1]["response_wall"]


def test_operator_actions_survive_a_restart(tmp_path):
    actions = tmp_path / "actions.jsonl"
    ids = tmp_path / "ids.json"
    calls = calls_for(STAIRS_W)
    reg = Registry(origin=ORIGIN, ids=IncidentIds(ids), actions=ActionLog(actions))
    reg, _ = replay(calls, said(), registry=reg)
    inc = reg.incidents[0]
    reg.displayed(inc.id, 191 * US)
    reg.acknowledge(inc.id, "operator-1", 200 * US)
    reg.close(inc.id, "operator-1", 260 * US, "Staff member, authorised")
    assert len(actions.read_text().splitlines()) == 3
    # Restart: a new registry from the same files, rebuilt by the replay, finds the same incident in the same state.
    again, log = replay(calls_for(STAIRS_W), said(), registry=Registry(origin=ORIGIN, ids=IncidentIds(ids),
                                                                       actions=ActionLog(actions)))
    (back,) = again.incidents
    assert (back.id, back.state, back.close_reason, back.clock["displayed_us"]) == (
        inc.id, "closed", "Staff member, authorised", 191 * US)
    assert log["actions_unknown"] == [] and len(actions.read_text().splitlines()) == 3  # replayed, not logged again
