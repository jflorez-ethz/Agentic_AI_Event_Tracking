"""Linking: alerts of one event on one camera become one card (design section 4). Plain code, no API call."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.linking import CARD_TITLES, boxes_overlap, find_card, linked, title  # noqa: E402

T0 = datetime(2026, 1, 10, 2, 0, 0)
CLS = {"person_down": "person_down", "fight": "fight", "unattended_object": "object_left",
       "after_hours_person": "intrusion", "after_hours_activity": "intrusion"}


def cand(cid: str, kind: str, at_s: float = 0, whole: bool = False, box=(96, 72, 288, 216), camera: str = "CAM-A",
         **extra) -> dict:
    c = {"candidate_id": cid, "camera_id": camera, "zone": "Yard", "kind": kind,
         "route": "agent_first" if CLS[kind] == "intrusion" else "shown_first",
         "first_seen": (T0 + timedelta(seconds=at_s)).isoformat(timespec="seconds"),
         "detected_at": (T0 + timedelta(seconds=at_s + 10)).isoformat(timespec="seconds"),
         "perception": {"id": cid, "cls": CLS[kind], "whole_scene": whole, "box_px": None if whole else list(box)}}
    c.update(extra)
    return c


def card(aid: str, candidate: dict, attached: list[dict] = (), **extra) -> dict:
    return {"id": aid, "candidate": candidate, "attached": list(attached), "verdict": "escalate", **extra}


def test_zoom_and_whole_scene_of_one_type_link():
    assert linked(cand("a", "person_down"), cand("b", "person_down", at_s=20, whole=True))
    assert linked(cand("a", "person_down", whole=True), cand("b", "person_down", at_s=5))


def test_two_zooms_or_two_whole_scenes_of_one_type_do_not_link():
    assert not linked(cand("a", "person_down"), cand("b", "person_down", at_s=5))
    assert not linked(cand("a", "person_down", whole=True), cand("b", "person_down", at_s=5, whole=True))


def test_one_perception_class_counts_as_one_type():
    assert linked(cand("a", "after_hours_activity", whole=True), cand("b", "after_hours_person", at_s=3))


def test_fight_and_person_down_link_on_overlap_or_whole_scene():
    assert linked(cand("a", "fight", box=(96, 144, 288, 288)), cand("b", "person_down", at_s=6, box=(96, 0, 288, 160)))
    assert linked(cand("a", "fight", box=(0, 0, 96, 96)), cand("b", "person_down", at_s=6, whole=True))
    assert not linked(cand("a", "fight", box=(0, 0, 96, 96)), cand("b", "person_down", at_s=6, box=(200, 200, 288, 288)))


def test_touching_boxes_do_not_overlap():
    assert not boxes_overlap([0, 0, 10, 10], [10, 0, 20, 10])
    assert boxes_overlap([0, 0, 10, 10], [9, 9, 20, 20])
    assert not boxes_overlap(None, [0, 0, 10, 10])


def test_zone_and_urgent_never_link():
    assert not linked(cand("a", "after_hours_activity", whole=True), cand("b", "person_down", at_s=5))
    assert not linked(cand("a", "after_hours_person"), cand("b", "fight", at_s=5, whole=True))


def test_60_s_links_61_s_does_not():
    assert linked(cand("a", "fight"), cand("b", "person_down", at_s=60))
    assert not linked(cand("a", "fight"), cand("b", "person_down", at_s=61))
    assert linked(cand("a", "fight", at_s=60), cand("b", "person_down"))  # order does not matter


def test_other_camera_never_links():
    assert not linked(cand("a", "fight"), cand("b", "person_down", at_s=5, camera="CAM-B"))


def test_candidates_without_perception_never_link():
    oracle = {k: v for k, v in cand("a", "person_down").items() if k not in ("perception", "route")}
    assert not linked(oracle, cand("b", "person_down", whole=True))


def test_find_card_checks_attached_and_takes_the_first_card():
    fight_zoom = cand("CAM-A-1", "fight")
    down_whole = cand("CAM-A-2", "person_down", at_s=5, whole=True)
    cards = [card("A-001", cand("CAM-A-0", "after_hours_activity")),
             card("A-002", fight_zoom, attached=[down_whole]),
             card("A-003", cand("CAM-A-3", "fight", at_s=8, whole=True))]
    # a second person_down on a zoom links to the attached whole-scene person_down of A-002, which comes first
    assert find_card(cand("CAM-A-4", "person_down", at_s=20, box=(0, 0, 50, 50)), cards) == "A-002"
    assert find_card(cand("CAM-B-1", "fight", camera="CAM-B"), cards) is None


def test_find_card_skips_follow_ups():
    cards = [card("A-001", cand("CAM-A-1#2", "fight", follow_up_of="CAM-A-1"), follows="A-000")]
    assert find_card(cand("CAM-A-2", "person_down", at_s=5, whole=True), cards) is None
    follow = cand("CAM-A-1#3", "person_down", at_s=5, whole=True, follow_up_of="CAM-A-1")
    assert find_card(follow, [card("A-002", cand("CAM-A-1", "fight"))]) is None


def test_title_fight_person_on_the_floor():
    assert title(["person_down", "fight"]) == "Fight, person on the floor"
    assert title(["fight"]) == "Fight"
    assert title(["fight", "fight", "person_down"]) == "Fight, person on the floor"
    assert title(["immobile", "person_down"]) == "Person on the floor, immobile"
    assert list(CARD_TITLES) == ["fight", "person_down", "unattended_object", "after_hours_person",
                                 "after_hours_activity"]


def test_find_card_skips_closed_cards():
    down = cand("CAM-A-1", "person_down")
    fight = cand("CAM-A-2", "fight", at_s=45, box=(0, 0, 200, 200))
    for status in ("dismissed by guard", "closed by agent"):
        assert find_card(fight, [card("A-001", down, status=status)]) is None, status
    assert find_card(fight, [card("A-001", down, status="approved")]) == "A-001"
    assert find_card(fight, [card("A-001", down, status="pending")]) == "A-001"
