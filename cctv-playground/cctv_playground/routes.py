"""Routes and the alert record (design 2026-12-04, sections 2 and 5), for perception deliveries only.

- An update (a later piece, answer or label) is added to its card as a "perception" update row.
- A first candidate that belongs to an existing card (linking.find_card) is attached to it, with no agent run.
- Shown first (falls, fights, objects): the alert is written at once with the state "checking"; the agent then
  adds its findings as an "agent" update row. The verdict stays "escalate", enforced here in code.
- Agent first (zone alerts): the agent runs, then the alert is written as escalated, dismissed or linked.
- A follow-up ("<id>#n") is triaged again on its own route and its row follows the card.

Any failure of the triage keeps the alert with the guard. The oracle path does not come through here.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable

from .alerts import AlertStore
from .linking import find_card, title

PRIORITY_FLOOR = {"person_down": "high", "fight": "high", "unattended_object": "medium"}
UNKNOWN_FLOOR = "high"  # a perception class the playground does not know is still urgent
RANK = {"low": 0, "medium": 1, "high": 2}
SHOWN_FIRST_NOTE = " [Rule: shown-first alerts stay with the guard; the agent adds context only.]"
CONTEXT_TOOLS = ("access_log", "roster", "procedures", "ask_video", "second_look")


def _floor(kind: str) -> str:
    return PRIORITY_FLOOR.get(kind, UNKNOWN_FLOOR)


def checking_record(candidate: dict) -> dict:
    """The alert as the guard sees it at once, before the agent has looked."""
    p = candidate.get("perception") or {}
    image = p.get("image")
    said = f"Perception: {p['sentence']}" if p.get("sentence") else "Perception alert, no sentence yet."
    return {"verdict": "escalate", "priority": _floor(candidate["kind"]), "state": "checking",
            "route": "shown_first", "title": title([candidate["kind"]]), "linked_to": None,
            "evidence": [image] if image and Path(image).is_file() else [],
            "reason": f"{said} The agent is checking the site context."}


def enforce_shown_first(candidate: dict, verdict: dict) -> tuple[dict, list[str]]:
    """The agent's findings on a shown-first alert, as update fields: never dismissed, never below the floor."""
    agent_verdict = verdict.get("verdict")
    priority = max(verdict.get("priority") or "low", _floor(candidate["kind"]), key=lambda p: RANK.get(p, 0))
    reason, overrides = verdict.get("reason") or "", []
    if agent_verdict != "escalate":
        reason += SHOWN_FIRST_NOTE
        overrides.append("shown first")
    fields = {"state": "checked", "verdict": "escalate", "priority": priority, "reason": reason,
              "evidence": list(verdict.get("evidence") or []), "linked_to": None,
              "links": [verdict["linked_to"]] if verdict.get("linked_to") else [], "agent_verdict": agent_verdict}
    return fields, overrides


def context_of(trace: list[dict]) -> list[dict]:
    """The records and video checks the agent actually got, for the card."""
    return [s for s in trace if s.get("tool") in CONTEXT_TOOLS and s.get("ok")]


def _failure(err: Exception) -> str:
    return f"Agent could not finish: {f'{type(err).__name__}: {err}'[:300]}."


def handle(item: dict, store: AlertStore, triage_fn: Callable, make_tools: Callable, now: Callable[[], datetime],
           keep: Callable[[str, dict], dict] | None = None) -> dict:
    """One perception delivery (candidate or update) through linking and its route. Returns {action, alert_id}."""
    if "update_of" in item:
        card = store.card_of(item["update_of"])
        if card is not None:
            store.update(card, "perception", dict(item), now())
        return {"action": "update", "alert_id": card}

    extra = {}
    if item.get("follow_up_of"):
        follows = store.card_of(item["follow_up_of"])
        if follows:
            extra["follows"] = follows
    else:
        alerts = store.all()
        card = find_card(item, alerts)
        if card:
            alert = next(a for a in alerts if a["id"] == card)
            kinds = [alert["candidate"]["kind"], *(c["kind"] for c in alert.get("attached", [])), item["kind"]]
            fields = {"candidate": item, "title": title(kinds)}
            if item["route"] == "shown_first":  # a fight on an object card makes the card high
                fields["priority"] = max(alert["priority"], _floor(item["kind"]), key=lambda p: RANK.get(p, 0))
            store.update(card, "attach", fields, now())
            return {"action": "attach", "alert_id": card}

    tools = make_tools()
    if item["route"] == "shown_first":
        alert = store.add(item, {**checking_record(item), **extra}, [], now())
        try:
            verdict = triage_fn(item, tools, [a for a in store.open_alerts() if a["id"] != alert["id"]])
            if keep:
                verdict = keep(item["candidate_id"], verdict)
            fields, overrides = enforce_shown_first(item, verdict)
            fields["evidence"] = list(dict.fromkeys(alert["evidence"] + fields["evidence"]))
            fields.update(trace=tools.trace, context=context_of(tools.trace), overrides=overrides)
        except Exception as err:  # noqa: BLE001 - the alert is already with the guard and stays there
            fields = {"state": "agent failed", "reason": f"{_failure(err)} The alert stays with the guard.",
                      "trace": tools.trace}
        store.update(alert["id"], "agent", fields, now())
        return {"action": "shown_first", "alert_id": alert["id"]}

    try:
        verdict = triage_fn(item, tools, store.open_alerts())
        if keep:
            verdict = keep(item["candidate_id"], verdict)
    except Exception as err:  # noqa: BLE001 - any failure sends the alert to a person
        verdict = {"verdict": "escalate", "priority": "medium", "reason": f"{_failure(err)} Passed to a person.",
                   "evidence": [], "linked_to": None}
    alert = store.add(item, {**verdict, "state": "checked", "route": "agent_first", "title": title([item["kind"]]),
                             **extra}, tools.trace, now())
    return {"action": "agent_first", "alert_id": alert["id"]}
