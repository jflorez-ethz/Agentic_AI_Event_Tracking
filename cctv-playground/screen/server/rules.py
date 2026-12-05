"""Site rules on the replay (brief, section 5.5).

Which rules were active at a replay time is read from the lines of session.jsonl alone:

    session_start, rules_reset   set the list of active rules
    rule_switched_on             adds a rule, or replaces the one with its id
    rule_edited                  replaces a rule that is active
    rule_switched_off, rule_dropped   remove a rule

A change at replay time T applies to alerts whose camera time is after T. An alert is asked once, at its camera
time, with the rules that were active then, through the existing SiteRules as it is. Alerts already in the
inbox never change.
"""
from __future__ import annotations

from datetime import datetime

from cctv_playground.site_rules import NO_RULE, SiteRules, load_rules

from .runfiles import RunFiles

SETS = ("session_start", "rules_reset")
ADDS = ("rule_switched_on",)
REPLACES = ("rule_edited",)
REMOVES = ("rule_switched_off", "rule_dropped")


def starter_rules(run: RunFiles) -> dict | None:
    """The run's starter rule file, loaded and checked. None for a run without site records."""
    if run.records is None or run.config.rules is None:
        return None
    return load_rules(run.config.rules, run.site)


def listed(rules: list[dict]) -> list[dict]:
    """Rules as a session line carries them: id, name, and the whole rule."""
    return [{"id": r["id"], "name": r["name"], "rule": r} for r in rules]


def active_of(data: dict | None) -> list[dict]:
    return [r for r in (data or {}).get("rules") or [] if r.get("status") == "active"]


def starter_events(run: RunFiles) -> list[dict]:
    """What the screen shows before a session exists: the starter rules, active from the start."""
    return [{"type": "session_start", "replay_time": run.iso(0), "wall_time": None, "by": None,
             "run": run.config.id, "rules": listed(active_of(starter_rules(run)))}]


def rules_over_time(events: list[dict]) -> list[tuple[str | None, dict[str, dict]]]:
    """[(replay time of the change, or None for "from the start", the active rules by id)], in order."""
    steps: list[tuple[str | None, dict[str, dict]]] = [(None, {})]
    for event in events:
        kind = event.get("type")
        now = dict(steps[-1][1])
        if kind in SETS:
            now = {r["id"]: r["rule"] for r in event.get("rules") or []}
        elif kind in ADDS and event.get("rule"):
            now[event["rule_id"]] = event["rule"]
        elif kind in REPLACES and event.get("rule") and event.get("rule_id") in now \
                and event["rule"].get("status") == "active":
            now[event["rule_id"]] = event["rule"]
        elif kind in REMOVES:
            now.pop(event.get("rule_id"), None)
        else:
            continue
        steps.append((None if kind == "session_start" else event.get("replay_time"), now))
    return steps


class RuleBook:
    """The rules of one session, asked per alert with the rules that were active at its camera time."""

    def __init__(self, run: RunFiles, events: list[dict]):
        self.run = run
        self.steps = rules_over_time(events) if run.records is not None else [(None, {})]

    def active_at(self, at: str | datetime) -> list[dict]:
        """The rules in force for an alert whose camera time is `at`: every change strictly before it."""
        at = at.isoformat(timespec="seconds") if isinstance(at, datetime) else str(at)[:19]
        rules: dict[str, dict] = {}
        for when, now in self.steps:
            if when is None or when[:19] < at:
                rules = now
        return [{**r, "status": "active"} for r in rules.values()]

    def _book(self, candidate: dict) -> SiteRules | None:
        rules = self.active_at(candidate["detected_at"])
        if not rules or self.run.records is None:
            return None
        return SiteRules({"rules": rules}, self.run.site, self.run.records)

    def decide(self, candidate: dict) -> dict:
        """SiteRules.decide for this candidate, or "no rule" when none is active or the run has no records."""
        book = self._book(candidate)
        return book.decide(candidate) if book else {**NO_RULE, "matched": []}

    def finish(self, decision: dict, candidate: dict, fields: dict) -> dict:
        """SiteRules.finish: the priority rule and the instruction rule on the alert's fields."""
        book = self._book(candidate)
        if book is None or decision.get("error"):
            return dict(fields)
        try:
            return book.finish(decision, candidate, fields)
        except Exception:  # noqa: BLE001 - an error in the rule code changes nothing
            return dict(fields)
