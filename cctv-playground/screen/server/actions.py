"""How the guard's actions map to the existing code (brief, section 5.4).

A close is one decision per alert of the card, written with agentlab.review.decide on the session's copy of the
run folder, as it is. review.decide allows approve or dismiss for an alert the copy holds as escalated, and
confirm or reopen for one it holds as dismissed. So the decision follows the alert's stored verdict:

    on screen                       stored verdict escalate    stored verdict dismiss
    a real incident                 approve                    reopen
    a false alarm                   dismiss                    confirm
    confirm and close               dismiss                    confirm
    not right, treat as an alert    (it already is one)        reopen

Acknowledging is not a decision: it calls nothing here. An alert that already has a decision (after "Not
right", decide refuses a second one) is listed in the session line with no decision. Nothing is written when a
close is refused.
"""
from __future__ import annotations

from datetime import datetime

from agentlab import review
from cctv_playground.alerts import AlertStore

from .errors import Refused
from .session import Session

OTHER = "Other, see the note"
CONFIRMED = "Explanation confirmed"
REASONS = {
    "real": ["Guard sent, handled on site", "Emergency services called", "Passed to the supervisor", OTHER],
    "false_alarm": ["Checked: nothing there", "Checked: authorised person or owner", "Camera mistake", OTHER],
}
WHAT = ("real", "false_alarm", "confirm", "not_right")
WHAT_WORDS = {"real": "a real incident", "false_alarm": "a false alarm"}
DECISION = {("real", "escalate"): "approve", ("real", "dismiss"): "reopen",
            ("false_alarm", "escalate"): "dismiss", ("false_alarm", "dismiss"): "confirm",
            ("confirm", "escalate"): "dismiss", ("confirm", "dismiss"): "confirm",
            ("not_right", "dismiss"): "reopen"}
RANK = {"high": 3, "medium": 2, "low": 1, "explained": 0, "not_confirmed": 0}
SENT = ("high", "medium", "low")
NOT_AN_ALERT = {"explained": "explained by records", "not_confirmed": "not confirmed by the agent"}


def arrives_at(alert: dict) -> int:
    """When an alert is first on screen: an object hint once the agent has looked, any other at the camera's time."""
    return alert["resolved_at"] if alert["path"] == "hint" else alert["detected_at"]


def card_state(model: dict, events: list[dict], card_id: str, t: int) -> dict:
    """A card at replay second t, by the rules of the state function (screen/web/src/state/stateAt.ts):
    {"arrived", "open", "pending", "resolved" (alert ids), "standing" (high, medium, low, explained,
    not_confirmed, checking, or None when closed), "acknowledged", "reopened", "closed"}. KeyError: no such card."""
    card = next((c for c in model["cards"] if c["id"] == card_id), None)
    if card is None:
        raise KeyError(card_id)
    start = datetime.fromisoformat(model["run"]["start"])

    def at(event: dict) -> int:
        return int((datetime.fromisoformat(event["replay_time"][:19]) - start).total_seconds())

    mine = [(n, e) for n, e in enumerate(events) if e.get("card") == card_id and at(e) <= t]
    arrived = [a for a in card["alerts"] if arrives_at(a) <= t]
    closed_ids: set[str] = set()
    reopened_ids: set[str] = set()
    last_turn = -1
    for n, e in mine:
        if e["type"] == "closed":
            closed_ids.update(e.get("alerts") or [a["id"] for a in card["alerts"] if arrives_at(a) <= at(e)])
            last_turn = n
        elif e["type"] == "reopened":
            reopened_ids.update(e.get("alerts") or [])
            last_turn = n
    still_open = [a for a in arrived if a["id"] not in closed_ids]
    resolved, pending, standings = [], [], []
    for a in still_open:
        if a["id"] in reopened_ids and RANK[a["standing"]] == 0:  # "Not right": an alert at its kind's priority
            resolved.append(a["id"])
            standings.append("medium" if a["kind"] == "unattended_object" else "high")
        elif a["resolved_at"] <= t:
            resolved.append(a["id"])
            standings.append(a["standing"])
        else:
            pending.append(a["id"])
    if not still_open:
        standing = None
    elif not standings:
        standing = "checking"
    else:
        standing = max(standings, key=lambda s: RANK[s])
    # An acknowledge is for a sent alert or a pre-alert being checked. A card that is explained, or not confirmed,
    # is never "acknowledged": it waits in the first bay until a person answers it.
    can_ack = standing == "checking" or standing in SENT
    return {"arrived": [a["id"] for a in arrived], "open": [a["id"] for a in still_open], "pending": pending,
            "resolved": resolved, "standing": standing,
            "acknowledged": can_ack and any(e["type"] == "acknowledged" and n > last_turn for n, e in mine),
            "reopened": any(a["id"] in reopened_ids for a in still_open),
            "closed": bool(arrived) and not still_open}


def _on_screen(session: Session, card_id: str, replay_time: str) -> tuple[str, dict]:
    """The time, to the second, and the card's state then. Refused when the session, the time or the card is not
    one the guard can act on."""
    if not session.started:
        raise Refused("Start the shift first.", 409)
    at = session.time_of(replay_time)
    if at < (session.front or ""):
        raise Refused(f"This is before the front ({session.front[11:19]}). Nothing was logged.", 409)
    try:
        state = card_state(session.model(), session.events(), card_id, session.run.s(at))
    except KeyError:
        raise Refused(f"There is no card {card_id} in this run.", 404) from None
    if not state["arrived"]:
        raise Refused(f"{card_id} is not on the screen yet at {at[11:19]}.", 409)
    if state["closed"]:
        raise Refused(f"{card_id} is already closed.", 409)
    return at, state


def require_on_screen(session: Session, card_id: str, replay_time: str | None = None) -> None:
    """Refuse a request about a card that does not exist or has not arrived at that time (the front, when none
    is given). A card that is closed is still on screen for this: its report can be read."""
    if not session.started:
        raise Refused("Start the shift first.", 409)
    at = session.time_of(replay_time if replay_time is not None else session.front)
    try:
        state = card_state(session.model(), session.events(), card_id, session.run.s(at))
    except KeyError:
        raise Refused(f"There is no card {card_id} in this run.", 404) from None
    if not state["arrived"]:
        raise Refused(f"{card_id} is not on the screen yet at {at[11:19]}.", 409)


def check_acknowledge(session: Session, card_id: str, replay_time: str) -> None:
    """Acknowledge is for a sent alert, or a pre-alert being checked, that is open and not acknowledged yet."""
    _, state = _on_screen(session, card_id, replay_time)
    if state["standing"] in NOT_AN_ALERT:
        raise Refused(f"{card_id} is {NOT_AN_ALERT[state['standing']]}: confirm it, or say it is not right.", 409)
    if state["acknowledged"]:
        raise Refused(f"{card_id} is already acknowledged.", 409)


def close_card(session: Session, card_id: str, what: str, reason: str, note: str, replay_time: str) -> list[dict]:
    """Close a card (or, with "not_right", turn an explained card into an alert). Returns the new session lines.
    The whole close holds the session's lock, so no other request can move the front between the decisions on
    the copy and the line that records them."""
    with session._lock:
        if what not in WHAT:
            raise Refused(f"The screen does not know the answer “{what}”.")
        at, state = _on_screen(session, card_id, replay_time)
        if state["standing"] == "checking" or state["pending"]:
            raise Refused("Close is off until the agent's result is in.", 409)
        if state["standing"] in SENT and what not in ("real", "false_alarm"):
            raise Refused(f"{card_id} is an alert: close it as a real incident or as a false alarm.")
        if state["standing"] in NOT_AN_ALERT and what not in ("confirm", "not_right"):
            raise Refused(f"{card_id} is {NOT_AN_ALERT[state['standing']]}: confirm it, or say it is not right.")

        reason, note = str(reason or "").strip(), str(note or "").strip()
        if what == "confirm":
            reason, note = CONFIRMED, ""
        elif what == "not_right":
            if not reason:
                raise Refused("Say in your own words why this is not right.")
            note = ""
        else:
            if not reason:
                raise Refused("Choose a reason to close this alert.")
            if reason not in REASONS[what]:
                raise Refused(f"That reason is not on the list for {WHAT_WORDS[what]}.")
            if reason == OTHER and not note:
                raise Refused(f"Write a note for the reason “{OTHER}”.")

        new = session.advance(at)  # the lines that are due first, and the update row of any alert a rule explained
        stored = {a["id"]: a for a in AlertStore(session.copy).all()}
        decided = review.decisions(session.copy)
        said = f"{reason}: {note}" if note else reason
        decisions = []
        for alert_id in state["resolved"]:
            verdict = "escalate" if stored[alert_id]["verdict"] == "escalate" else "dismiss"
            decision = DECISION.get((what, verdict))
            if alert_id in decided:
                decisions.append({"alert": alert_id, "decision": None,
                                  "why": f"already decided ({decided[alert_id]['decision']})"})
            elif decision is None:
                decisions.append({"alert": alert_id, "decision": None, "why": "it is already an alert"})
            else:
                try:
                    entry = review.decide(session.copy, alert_id, decision, said, session.on_shift or "")
                    decisions.append({"alert": alert_id, "decision": decision, "audit_ts": entry["ts"]})
                except Exception as err:  # noqa: BLE001 - what happened is written down, and the close goes on
                    decisions.append({"alert": alert_id, "decision": None, "why": str(err)})
        if what == "not_right":
            return new + session.append("reopened", at, card=card_id, alerts=state["resolved"], reason=reason,
                                        decisions=decisions)
        return new + session.append("closed", at, card=card_id, alerts=state["resolved"], what=what, reason=reason,
                                    note=note, decisions=decisions)
