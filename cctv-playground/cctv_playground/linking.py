"""One event, one card (design 2026-12-04, section 4). Plain code, before the agent.

Two perception alerts on the same camera that start within 60 s are linked when:
- they have the same type (perception class), and one is on a zoom and the other on the whole scene; or
- they have different urgent types, and their areas overlap or one is on the whole scene.

The first alert becomes the card; later ones are attached to it. Linking across cameras stays with the agent.
Known limit: two unrelated urgent events on one camera within 60 s can land on one card.
"""
from __future__ import annotations

from datetime import datetime

from .perception import URGENT, is_hint

LINK_WINDOW_S = 60
OPEN = ("pending", "approved")  # a card the guard still has; a closed card never takes a new alert

# Card titles, in the order they are listed when several kinds share a card.
CARD_TITLES = {
    "fight": "Fight",
    "person_down": "Person on the floor",
    "unattended_object": "Unattended object",
    "after_hours_person": "Person in a closed zone",
    "after_hours_activity": "Movement in a closed zone",
}


def boxes_overlap(a: list | None, b: list | None) -> bool:
    """True when two [x0, y0, x1, y1] boxes share an area larger than zero."""
    if not a or not b:
        return False
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def linked(a: dict, b: dict) -> bool:
    pa, pb = a.get("perception"), b.get("perception")
    if not pa or not pb or a["camera_id"] != b["camera_id"]:
        return False
    gap = abs((datetime.fromisoformat(a["first_seen"]) - datetime.fromisoformat(b["first_seen"])).total_seconds())
    if gap > LINK_WINDOW_S:
        return False
    if pa["cls"] == pb["cls"]:
        return pa["whole_scene"] != pb["whole_scene"]
    if a["kind"] in URGENT and b["kind"] in URGENT and a["kind"] != b["kind"]:
        return pa["whole_scene"] or pb["whole_scene"] or boxes_overlap(pa.get("box_px"), pb.get("box_px"))
    return False


def find_card(candidate: dict, alerts: list[dict]) -> str | None:
    """The first open card (in store order) that this new perception alert belongs to, or None. Follow-ups are
    never linked here: they already belong to their alert's card. A card the guard or the agent has closed
    never takes a new alert: it gets its own card, so nobody misses it. Object hints never link either way: a hint
    card goes through the agent first, and a fall next to it must still be shown first on its own card."""
    if candidate.get("follow_up_of") or is_hint(candidate):
        return None
    for alert in alerts:
        if alert.get("follows") or alert.get("status", "pending") not in OPEN or is_hint(alert["candidate"]):
            continue
        if any(linked(candidate, c) for c in [alert["candidate"], *alert.get("attached", [])]):
            return alert["id"]
    return None


def title(kinds: list[str]) -> str:
    """'Fight, person on the floor': the card's kinds in CARD_TITLES order, unknown kinds last."""
    distinct = list(dict.fromkeys(kinds))
    known = [k for k in CARD_TITLES if k in distinct]
    names = [CARD_TITLES[k] for k in known] + [k.replace("_", " ").capitalize() for k in distinct if k not in known]
    return ", ".join([names[0]] + [n[0].lower() + n[1:] for n in names[1:]]) if names else ""
