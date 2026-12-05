"""Routes and the alert record (design 2026-12-04, sections 2 and 5), for perception deliveries only.

- An update (a later piece, answer or label) is added to its card as a "perception" update row.
- A first candidate that belongs to an existing card (linking.find_card) is attached to it, with no agent run.
- Shown first (falls, fights, objects): the alert is written at once with the state "checking"; the agent then
  adds its findings as an "agent" update row. The verdict stays "escalate", enforced here in code.
- Agent first (zone alerts): the agent runs, then the alert is written as escalated, dismissed or linked.
- A follow-up ("<id>#n") is triaged again on its own route and its row follows the card.

Any failure of the triage keeps the alert with the guard. The oracle path does not come through here.

Evidence clip (5 December 2026): every alert gets a clip. When the triage gives none (it raised, the model
failed, the run's agent budget was reached, or the agent finished without cutting one, as in the G509 rehearsal
with Gemini), the alert gets the clip the stand-in triage cuts: from 20 s before first seen to detection. It is
cut by the recorder directly, so the agent's trace is unchanged. A clip the triage cut itself is kept as it is.

Site rules (design 2026-12-04-site-rules, section 4) are asked here, once per candidate, after linking and
before the agent, and only when a rules object is given (`rules=`, from --site-rules). Without one, nothing
below touches a rule and every alert is written as before.
- An always_alert rule: the candidate takes the shown-first route.
- An explain rule with no video question: the alert is written as explained, with no agent call.
- An explain rule with a video question: the agent runs, and its task gains the rule and the question.
- Then the priority rule and the instruction rule are applied.
The rule code is never trusted with an urgent alert: only a closed-zone alert on the agent-first route can be
explained, only the listed fields are taken from what the rule code answers, and a priority never goes below
the floor. Any error in the rule code sends the candidate on as if no rule matched, and is noted.
"""
from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from .alerts import AlertStore
from .linking import find_card, title
from .perception import ZONE, is_hint

PRIORITY_FLOOR = {"person_down": "high", "fight": "high", "unattended_object": "medium"}
UNKNOWN_FLOOR = "high"  # a perception class the playground does not know is still urgent
RANK = {"low": 0, "medium": 1, "high": 2}
SHOWN_FIRST_NOTE = " [Rule: shown-first alerts stay with the guard; the agent adds context only.]"
CONTEXT_TOOLS = ("access_log", "roster", "procedures", "ask_video", "second_look")
FALLBACK_CLIP_BEFORE_S = 20  # as the stand-in triage (triage_stub.triage)
FALLBACK_CLIP_MAX_S = 600    # the recorder's limit


def fallback_clip(item: dict, tools) -> list[str]:
    """The clip for an alert the triage left without one, or [] when it cannot be cut. Never raises."""
    try:
        end = datetime.fromisoformat(item["detected_at"])
        start = datetime.fromisoformat(item["first_seen"]) - timedelta(seconds=FALLBACK_CLIP_BEFORE_S)
        start = max(start, end - timedelta(seconds=FALLBACK_CLIP_MAX_S))
        return [str(tools.recorder.cut_clip(item["camera_id"], start, end))]
    except Exception:  # noqa: BLE001 - a missing clip must not stop the alert
        return []


def with_clip(item: dict, verdict: dict, tools) -> dict:
    """The verdict, with the fallback clip when it holds no evidence."""
    if verdict.get("evidence"):
        return verdict
    return {**verdict, "evidence": fallback_clip(item, tools)}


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


# --- site rules: what rule code may change on an alert, and nothing else ------------------------------------
RULE_MARKS = ("rules", "always_alert", "instruction", "instruction_rule")
EXPLAINED_KEYS = ("rule_id", "rule_name", "rule_words", "rule_evidence")


def may_be_explained(item: dict) -> bool:
    """Only a closed-zone alert on the agent-first route can be explained by a rule: never a fall, a fight or
    an unattended object, never an alert that is shown first, never an object hint."""
    return item.get("kind") in ZONE and item.get("route") == "agent_first" and not is_hint(item)


def _rule_floor(kind: str) -> str | None:
    """The lowest priority a rule may give an alert sent to the guard. A closed-zone kind has no floor."""
    return None if kind in ZONE else _floor(kind)


class _Ruled:
    """The site rules for one candidate. Every call into the rule code goes through here.

    - The locks look at the candidate as perception delivered it: its kind and route are read once, before
      the rule code is called, and the rule code only ever gets copies of the candidate and of the fields.
    - Only the fields rule code may set are taken from its answers, and only if they can be stored.
    - Any error drops the rules for this candidate ("as if no rule matched") and is noted. A failing note
      never loses the alert."""

    def __init__(self, rules, item: dict, note: Callable[[str, str], None] | None):
        self.rules, self.note, self.cid, self.decision = rules, note, item["candidate_id"], None
        self.kind, self.explainable = item.get("kind"), may_be_explained(item)
        try:
            decision = rules.decide(copy.deepcopy(item))
            if decision.get("error"):
                self._drop(decision["error"])
            else:
                self.decision = decision
        except Exception as err:  # noqa: BLE001 - an error in the rule code never explains an alert
            self._drop(err)

    def _drop(self, err) -> None:
        """As if no rule matched, from here on."""
        self.decision = None
        if self.note:
            try:
                self.note(self.cid, err if isinstance(err, str) else f"{type(err).__name__}: {err}"[:300])
            except Exception:  # noqa: BLE001 - the note is lost; the alert must not be
                pass

    @property
    def action(self) -> str | None:
        return self.decision.get("action") if self.decision else None

    def explained(self, item: dict, extra: dict) -> dict | None:
        """The alert fields of a candidate that a rule explains with no agent call, or None. What an explained
        alert looks like is fixed here: rule code gives only the reason and names the rule."""
        if self.action != "explain" or not self.explainable:
            return None
        try:
            record = self.decision["record"]
            named = json.loads(json.dumps({k: record[k] for k in EXPLAINED_KEYS}))
            fields = {"verdict": "dismiss", "priority": "low", "reason": str(record["reason"]), "evidence": [],
                      "linked_to": None, "state": "explained", "route": "agent_first",
                      "title": title([item["kind"]]), "explained_by": "rule", **named, **extra}
        except Exception as err:  # noqa: BLE001
            self._drop(err)
            return None
        fields = self.marks(item, fields)
        return fields if self.decision is not None else None  # an error on the way: the agent decides

    def task(self, item: dict) -> dict | None:
        """What the agent's task gains when an explain rule with a video question matched."""
        if self.action != "look" or not self.explainable:
            return None
        try:
            return {k: str(self.decision["task"][k]) for k in ("id", "name", "words", "look", "cited")}
        except Exception as err:  # noqa: BLE001
            self._drop(err)
            return None

    def after(self, item: dict, record: dict, trace: list[dict]) -> dict:
        """An agent-first record with who explained it (a dismissal only), then the marks."""
        if self.decision is None:
            return record
        out = dict(record)
        if record.get("verdict") == "dismiss":
            try:
                got = self.rules.after_agent(self.decision, copy.deepcopy(item), copy.deepcopy(record),
                                             copy.deepcopy(trace))
                named = None
                if got.get("explained_by") == "rule+agent" and self.explainable:
                    named = json.loads(json.dumps({k: got[k] for k in EXPLAINED_KEYS}))
            except Exception as err:  # noqa: BLE001
                self._drop(err)
                return record
            if named is not None:
                out.update(explained_by="rule+agent", **named)
            else:
                out["explained_by"] = "agent"
        return self.marks(item, out)

    def marks(self, item: dict, fields: dict) -> dict:
        """The fields with what the priority rule, the instruction rule and the record of matches may add.
        The verdict, the reason and the state are never taken from rule code. A priority rule only touches an
        alert sent to the guard; for a kind with a floor it can only raise the priority, never lower it."""
        if self.decision is None:
            return fields
        try:
            got = self.rules.finish(self.decision, copy.deepcopy(item), copy.deepcopy(fields))
            taken = json.loads(json.dumps({k: got[k] for k in RULE_MARKS if k in got}))
            out = {**fields, **taken}
            current = fields.get("priority")
            if "priority_rule" in got and fields.get("verdict") == "escalate" and got.get("priority") in RANK:
                wanted, floor = got["priority"], _rule_floor(self.kind)
                if floor:  # a fall, a fight, an object, or a kind this code does not know
                    wanted = max(wanted, floor, current if current in RANK else floor, key=RANK.get)
                if wanted != current:
                    out.update(priority=wanted, agent_priority=current, priority_rule=str(got["priority_rule"]))
            return out
        except Exception as err:  # noqa: BLE001
            self._drop(err)
            return fields


def handle(item: dict, store: AlertStore, triage_fn: Callable, make_tools: Callable, now: Callable[[], datetime],
           keep: Callable[[str, dict], dict] | None = None, rules=None,
           on_rule_error: Callable[[str, str], None] | None = None) -> dict:
    """One perception delivery (candidate or update) through linking and its route. Returns {action, alert_id}.

    rules: the site's rules (cctv_playground.site_rules.SiteRules), or None for no rules at all.
    on_rule_error(candidate id, message) is told when the rule code failed for a candidate."""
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

    ruled = None
    if rules is not None:  # the only door into the rule code
        ruled = _Ruled(rules, item, on_rule_error)
        explained = ruled.explained(item, extra)
        if explained is not None:
            alert = store.add(item, explained, [], now())
            return {"action": "rule", "alert_id": alert["id"]}
        if ruled.action == "always_alert" and item["route"] != "shown_first":
            item = {**item, "route": "shown_first"}  # the existing shown-first route, as it is
        else:
            task = ruled.task(item)
            if task is not None:
                item = {**item, "site_rule": task}

    tools = make_tools()
    if item["route"] == "shown_first":
        first = {**checking_record(item), **extra}
        if ruled is not None:
            first = ruled.marks(item, first)
        alert = store.add(item, first, [], now())
        try:
            verdict = triage_fn(item, tools, [a for a in store.open_alerts() if a["id"] != alert["id"]])
            verdict = with_clip(item, verdict, tools)
            if keep:
                verdict = keep(item["candidate_id"], verdict)
            fields, overrides = enforce_shown_first(item, verdict)
            fields["evidence"] = list(dict.fromkeys(alert["evidence"] + fields["evidence"]))
            fields.update(trace=tools.trace, context=context_of(tools.trace), overrides=overrides)
            if ruled is not None:
                fields = ruled.marks(item, fields)
        except Exception as err:  # noqa: BLE001 - the alert is already with the guard and stays there
            fields = {"state": "agent failed", "reason": f"{_failure(err)} The alert stays with the guard.",
                      "trace": tools.trace}
            if not alert["evidence"]:
                clip = with_clip(item, {"evidence": []}, tools)
                if keep and clip["evidence"]:
                    clip = keep(item["candidate_id"], clip)
                fields["evidence"] = clip["evidence"]
        store.update(alert["id"], "agent", fields, now())
        return {"action": "shown_first", "alert_id": alert["id"]}

    try:
        verdict = triage_fn(item, tools, store.open_alerts())
        verdict = with_clip(item, verdict, tools)
        if keep:
            verdict = keep(item["candidate_id"], verdict)
    except Exception as err:  # noqa: BLE001 - any failure sends the alert to a person
        verdict = {"verdict": "escalate", "priority": "medium", "reason": f"{_failure(err)} Passed to a person.",
                   "evidence": [], "linked_to": None}
        verdict = with_clip(item, verdict, tools)
        if keep and verdict["evidence"]:
            try:
                verdict = keep(item["candidate_id"], verdict)
            except Exception:  # noqa: BLE001 - the alert goes to a person even without its clip copy
                pass
    record = {**verdict, "state": "checked", "route": "agent_first", "title": title([item["kind"]]), **extra}
    if ruled is not None:
        record = ruled.after(item, record, tools.trace)
    alert = store.add(item, record, tools.trace, now())
    return {"action": "agent_first", "alert_id": alert["id"]}
