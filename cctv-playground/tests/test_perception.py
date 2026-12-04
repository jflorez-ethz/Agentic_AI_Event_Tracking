"""One perception incident as it was delivered: release, updates, follow-ups. No API call.

Hand-made incidents follow the perception alert format (version 3); the fixture tests use the 15 pilot alerts.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.perception import (  # noqa: E402
    FOLLOW_UP_S, US, deliveries, kind_of, perception_field, release_us, route_of, state_at,
)

FIXTURES = ROOT / "tests" / "fixtures" / "perception"
SOURCES = ("G509", "G299", "Rest_FallOnFloor", "Rest_SlumpOnFloor", "Rest_WiggleOnFloor", "Fight_OneManDown")
ORIGIN = datetime(2026, 1, 10, 2, 0, 0)
BOARD = {"path": "data/boards/X/abc.jpg", "sha256": "abc", "window": 0, "zoom": "Z1"}


def us(seconds: float) -> int:
    return round(seconds * US)


def piece(t: float, start: float | None = None, key: str | None = None) -> dict:
    """An evidence item delivered at t s, for the 10 s window starting at `start` (default t - 10)."""
    start = t - 10 if start is None else start
    e = {"window": int(start // 10), "rule": "model", "start_us": us(start), "end_us": us(start + 10), "cells": [],
         "source": "model", "clock": {"incident_us": us(t)}}
    if key:
        e["key"] = key
    return e


def answer(t: float, key: str, reason: str | None = "A person lies on the floor.", verdict: str = "PERSON_DOWN",
           summary: str = "A room with a table.") -> dict:
    return {"key": key, "window": 0, "verdict": verdict, "region": "Z1", "reason": reason, "summary": summary,
            "sent_us": us(t - 4), "response_us": us(t), "board": dict(BOARD)}


def incident(cls: str, evidence: list[dict], answers: list[dict] = (), labels: list[tuple] = (),
             incident_s: float | None = None, **extra) -> dict:
    t0 = evidence[0]["clock"]["incident_us"] if incident_s is None else us(incident_s)
    notes = [{"kind": "pre_alert" if cls == "intrusion" else "alert", "at_us": t0, "key": None}]
    notes += [{"kind": "label", "at_us": us(t), "key": f"k{t}", "label": lab} for t, lab in labels]
    inc = {"id": "X-0001", "cls": cls, "camera": "X", "cells": [9], "opened_us": evidence[0]["start_us"],
           "last_end_us": evidence[-1]["end_us"], "state": "open", "evidence": list(evidence),
           "verification": labels[-1][1] if labels else None, "anchor": [9], "full_frame": False, "source": "rule",
           "clock": {"window_end_us": t0, "incident_us": t0}, "notifications": notes, "answers": list(answers),
           "board": dict(BOARD), "frame_size": [384, 288], "anchor_box_px": [96, 72, 288, 216], "object": None}
    inc.update(extra)
    return inc


def fixture_incidents(source: str) -> list[dict]:
    return json.loads((FIXTURES / f"incidents_{source}.json").read_text(encoding="utf-8"))


def all_fixture_incidents() -> list[dict]:
    return [i for s in SOURCES for i in fixture_incidents(s)]


# --- kinds and routes (design section 2) ------------------------------------------------------
@pytest.mark.parametrize("cls, verification, kind, route", [
    ("person_down", None, "person_down", "shown_first"),
    ("fight", None, "fight", "shown_first"),
    ("object_left", "unverified", "unattended_object", "shown_first"),
    ("intrusion", "confirmed", "after_hours_person", "agent_first"),
    ("intrusion", "not_confirmed", "after_hours_activity", "agent_first"),
    ("intrusion", "unverified", "after_hours_activity", "agent_first"),
    ("intrusion", None, "after_hours_activity", "agent_first"),
    ("immobile", None, "immobile", "shown_first"),  # unknown to the playground: still shown to the guard
])
def test_kind_and_route_per_class(cls, verification, kind, route):
    assert kind_of(cls, verification) == kind
    assert route_of(kind) == route


# --- the snapshot -------------------------------------------------------------------------------
def test_state_at_cuts_the_future():
    inc = incident("intrusion", [piece(190), piece(200)],
                   [answer(194, "k194"), answer(204, "k204")], labels=[(194, "not_confirmed")])
    at_190 = state_at(inc, us(190))
    assert len(at_190["evidence"]) == 1 and at_190["answers"] == [] and at_190["verification"] is None
    at_195 = state_at(inc, us(195))
    assert len(at_195["evidence"]) == 1 and [a["key"] for a in at_195["answers"]] == ["k194"]
    assert at_195["verification"] == "not_confirmed"


def test_answer_known_with_its_evidence():
    late = answer(13, "call-0")
    late["response_us"] = us(13) + 1  # one microsecond after the evidence it opened
    inc = incident("person_down", [piece(13, key="call-0")], [late])
    assert [a["key"] for a in state_at(inc, us(13))["answers"]] == ["call-0"]


# --- deliveries (design section 3, updates and follow-ups) ---------------------------------------
def test_deliveries_release_updates_follow_ups():
    inc = incident("person_down", [piece(10), piece(20), piece(135), piece(140)])
    got = [(d["type"], d["n"], d["at_us"]) for d in deliveries(inc)]
    assert got == [("release", 1, us(10)), ("update", 1, us(20)), ("follow_up", 2, us(135)), ("update", 2, us(140))]
    assert FOLLOW_UP_S == 120
    exactly = incident("person_down", [piece(10), piece(130)])
    assert [d["type"] for d in deliveries(exactly)] == ["release", "follow_up"]
    just_under = incident("person_down", [piece(10), piece(129.9)])
    assert [d["type"] for d in deliveries(just_under)] == ["release", "update"]


def test_each_delivery_holds_only_its_new_items():
    inc = incident("person_down", [piece(10, key="a"), piece(20, key="b")], [answer(10, "a"), answer(20, "b")])
    first, second = deliveries(inc)
    assert [e["key"] for e in first["evidence"]] == ["a"] and [a["key"] for a in first["answers"]] == ["a"]
    assert [e["key"] for e in second["evidence"]] == ["b"] and [a["key"] for a in second["answers"]] == ["b"]


def test_zone_release_waits_for_the_first_label():
    with_label = incident("intrusion", [piece(190)], [answer(194, "k194")], labels=[(194, "confirmed")])
    assert release_us(with_label) == us(194)
    first = deliveries(with_label)[0]
    assert first["at_us"] == us(194) and first["label"] == "confirmed"
    assert [a["key"] for a in first["answers"]] == ["k194"]

    no_label = incident("intrusion", [piece(190)])
    assert release_us(no_label) == us(205)

    late_label = incident("intrusion", [piece(190)], [answer(207, "k207")], labels=[(207, "not_confirmed")])
    assert release_us(late_label) == us(205)
    got = [(d["type"], d["at_us"], d["label"]) for d in deliveries(late_label)]
    assert got == [("release", us(205), None), ("update", us(207), "not_confirmed")]


def test_other_classes_are_released_at_once():
    inc = incident("fight", [piece(16)], [answer(16, "k16")])
    assert release_us(inc) == us(16)


def test_label_confirmed_after_release_makes_a_follow_up():
    inc = incident("intrusion", [piece(190)], [answer(194, "k194"), answer(224, "k224")],
                   labels=[(194, "not_confirmed"), (224, "confirmed")])
    got = [(d["type"], d["n"], d["at_us"], d["label"]) for d in deliveries(inc)]
    assert got == [("release", 1, us(194), "not_confirmed"), ("follow_up", 2, us(224), "confirmed")]


def test_answer_or_non_confirming_label_alone_never_makes_a_follow_up():
    inc = incident("intrusion", [piece(190)], [answer(194, "k194"), answer(400, "k400")],
                   labels=[(194, "unverified"), (400, "not_confirmed")])
    assert [d["type"] for d in deliveries(inc)] == ["release", "update"]


def test_deliveries_lose_nothing_on_the_fixtures():
    def dump(items):
        return sorted(json.dumps(x, sort_keys=True) for x in items)

    incidents = all_fixture_incidents()
    assert len(incidents) == 15
    for inc in incidents:
        ds = deliveries(inc)
        assert ds[0]["type"] == "release" and ds[0]["at_us"] == release_us(inc)
        times = [d["at_us"] for d in ds]
        assert times == sorted(times)
        assert dump(e for d in ds for e in d["evidence"]) == dump(inc["evidence"])
        assert dump(a for d in ds for a in d["answers"]) == dump(inc["answers"])
        labels = [d["label"] for d in ds if d["label"]]
        assert (labels[-1] if labels else None) == inc["verification"]


def test_g509_releases_carry_label_and_sentence():
    incidents = fixture_incidents("G509")
    assert len(incidents) == 6
    for inc in incidents:
        field = perception_field(inc, release_us(inc), ORIGIN, Path("/run/CAM-C"), deliveries(inc)[0]["evidence"])
        assert field["verification"] is not None, inc["id"]
        assert field["sentence"], inc["id"]


def test_fall_and_fight_fixtures_have_their_sentence_at_release():
    urgent = [i for i in all_fixture_incidents() if i["cls"] in ("person_down", "fight")]
    assert len(urgent) == 9
    for inc in urgent:
        field = perception_field(inc, release_us(inc), ORIGIN, Path("/run/CAM-A"), deliveries(inc)[0]["evidence"])
        assert field["sentence"], inc["id"]


# --- the perception field -----------------------------------------------------------------------
def test_perception_field_keys_and_image():
    inc = incident("person_down", [piece(13, key="k13"), piece(30, key="k30")],
                   [answer(13, "k13", reason="First sentence."), answer(30, "k30", reason="Later sentence.")],
                   full_frame=True, anchor_box_px=None)
    camera_dir = Path("/run/CAM-A")
    field = perception_field(inc, us(13), ORIGIN, camera_dir, [inc["evidence"][0]])
    assert set(field) == {"id", "cls", "verification", "verdict", "zoom", "sentence", "summary", "image", "box_px",
                          "frame_size", "whole_scene", "pieces"}
    assert field["image"] == str(camera_dir / "data/boards/X/abc.jpg")
    assert field["box_px"] is None and field["whole_scene"] is True and field["frame_size"] == [384, 288]
    assert field["zoom"] == "Z1" and field["verdict"] == "PERSON_DOWN"
    assert field["sentence"] == "First sentence."  # the later answer is not known yet
    assert field["pieces"] == [["2026-01-10T02:00:03", "2026-01-10T02:00:13"]]


def test_perception_field_without_answer_or_board():
    inc = incident("intrusion", [piece(190)], board={"path": None, "sha256": None, "window": 18, "zoom": None})
    field = perception_field(inc, us(190), ORIGIN, Path("/run/CAM-C"), inc["evidence"])
    assert field["verdict"] is None and field["sentence"] is None and field["summary"] is None
    assert field["image"] is None and field["zoom"] is None


def test_sentences_are_neutral():
    inc = incident("fight", [piece(16, key="k16")],
                   [answer(16, "k16", reason="A man pushes a woman to the floor.", summary="Two men argue.")])
    field = perception_field(inc, us(16), ORIGIN, Path("/run/CAM-A"), inc["evidence"])
    assert field["sentence"] == "A person pushes a person to the floor."
    assert field["summary"] == "Two people argue."
