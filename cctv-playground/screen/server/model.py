"""The run model: everything the browser needs to draw one recorded run (plan, "The run model").

build_model() joins one line of run_log.jsonl (a card) with its alerts and their update rows, and gives each
alert its outcome under the rules that were active when it arrived. Every time is a whole number of seconds
since the run start. Nothing here calls a model, reads a video or writes a file.

When a card is on screen (brief, section 6):

    shown   a fall or a fight, or an alert an always_alert rule matched: high at once, at the camera's time
    agent   a closed-zone alert: "Being checked" from the camera's time until the agent's result
    rule    a closed-zone alert an explain rule matched: explained at once, at the camera's time
    hint    an object hint: nothing until the agent's result, then medium, or "not confirmed by the agent"
"""
from __future__ import annotations

import math

from agentlab.actions import proposed_action
from cctv_playground.linking import title
from cctv_playground.perception import ZONE, is_hint
from cctv_playground.routes import RANK, UNKNOWN_FLOOR, PRIORITY_FLOOR
from cctv_playground.site_rules import cite, may_be_explained

from . import checks as ck
from . import media
from .cleaner import clean_sentence
from .config import Settings
from .rules import RuleBook
from .runfiles import RunFiles
from .status import read as read_status

# The numbers of context/real/procedures.md, by kind. A run without site records has no procedures.
PROCEDURE = {"after_hours_person": 2, "after_hours_activity": 2, "person_down": 3, "unattended_object": 7, "fight": 8}
RISK = ("person_down", "fight")
KIND_WORDS = {"person_down": "a fall", "fight": "a fight", "unattended_object": "an unattended object"}
AGENT_FAILED = "Agent could not finish"


def _sentence(perception: dict | None) -> str | None:
    """The camera's own sentence for a strip: the summary, else the sentence, cleaned. None when a code is left."""
    p = perception or {}
    return clean_sentence(p.get("summary")) or clean_sentence(p.get("sentence"))


def _saw(perception: dict | None) -> str | None:
    """What the camera saw in one piece: its sentence about that piece, else its summary of the scene."""
    p = perception or {}
    return clean_sentence(p.get("sentence")) or clean_sentence(p.get("summary"))


def _group(kinds: list[str]) -> str:
    if any(k in RISK or k not in PROCEDURE for k in kinds):
        return "risk"  # a kind this code does not know is treated as urgent
    return "zone" if kinds[0] in ZONE else "object"


def _alert(run: RunFiles, book: RuleBook, stored: dict, timing: dict, agent_row: dict | None,
           follow_up: bool) -> dict:
    """One alert of a card (its own, or a follow-up) with its outcome under the rules active on arrival."""
    cand = run.recorded[stored["id"]]["candidate"]
    kind, hint = cand["kind"], is_hint(cand)
    camera = run.site.camera(cand["camera_id"])
    doors, has_records = list(camera.doors), run.records is not None
    detected, agent_s = run.s(cand["detected_at"]), float(timing.get("agent_s") or 0.0)
    verdict, priority = timing.get("verdict") or stored["verdict"], timing.get("priority") or stored["priority"]
    shown_first = cand["route"] == "shown_first"
    trace = (agent_row or {}).get("trace") if shown_first else stored.get("trace")
    failed = (agent_row or {}).get("state") == "agent failed" if shown_first \
        else str(stored.get("reason") or "").startswith(AGENT_FAILED)

    decision = book.decide(cand)
    action, rule, extra, intro, video = decision.get("action"), None, [], None, None
    marks = {"always_alert": None, "priority": None, "instruction": None, "look": None}

    if action == "always_alert":
        named = decision["rule"]
        path, fields, agent = "shown", {"verdict": "escalate", "priority": PRIORITY_FLOOR.get(kind, UNKNOWN_FLOOR)}, None
        marks["always_alert"] = {"id": named["id"], "name": named["name"]}
        rows = ck.always_alert_checks(named["id"], doors, has_records)
        intro = f"Shown at once by rule {named['id']}, before any check."
    elif action == "explain" and may_be_explained(cand):
        named, evidence = decision["rule"], decision["evidence"]
        path, fields, agent = "rule", {"verdict": "dismiss", "priority": "low"}, None
        rows, extra = ck.rule_checks(named, evidence, doors)
        reads = ck.rule_reads(named)
        rule = {"id": named["id"], "name": named["name"], "words": named["words"], "cited": cite(evidence),
                "reads": reads}
        intro = f"By rule {named['id']}, without an agent call. The rule reads {reads} only."
    else:
        path = "shown" if shown_first else "hint" if hint else "agent"
        fields = {"verdict": verdict, "priority": priority}
        if shown_first:
            # A fall, a fight, or a kind this code does not know: never dismissed and never below its floor,
            # whatever the recorded run says. The pipeline enforces this too; the screen does not rely on it.
            floor = PRIORITY_FLOOR.get(kind, UNKNOWN_FLOOR)
            verdict = "escalate"
            fields = {"verdict": "escalate",
                      "priority": max(priority if priority in RANK else floor, floor, key=RANK.get)}
        rows, video = ck.agent_checks(trace, camera.zone, doors, has_records, hint=hint, shown_first=shown_first,
                                      sent=verdict != "dismiss")
        agent = {"s": agent_s, "tools": list(timing.get("tools") or []), "failed": bool(failed),
                 "context_at": math.ceil(run.at(cand["detected_at"]) + agent_s) if shown_first else None}
        if action == "look":
            marks["look"] = {"id": decision["rule"]["id"], "name": decision["rule"]["name"]}
        if shown_first:
            intro = "Shown at once, before any check. " + (
                "The agent did not answer." if failed else f"The agent added this {ck.tenths(agent_s)} later.") \
                + f" No model can lower or close {KIND_WORDS.get(kind, 'this alert')}."
        elif verdict == "dismiss":
            intro = f"By the agent, in {ck.tenths(agent_s)}. No rule applied."

    done = book.finish(decision, cand, fields)
    if done.get("priority_rule"):
        marks["priority"] = {"id": done["priority_rule"], "from": done.get("agent_priority"), "to": done["priority"]}
    if done.get("instruction"):
        marks["instruction"] = {"id": done.get("instruction_rule"), "text": done["instruction"]}

    if fields["verdict"] == "dismiss":
        standing = "not_confirmed" if hint else "explained"
    else:  # sent to the guard; a verdict this code does not know is never hidden
        standing = done.get("priority") if done.get("priority") in RANK else "high"

    if path in ("shown", "rule"):
        resolved = detected
    elif fields["verdict"] == "escalate" and timing.get("guard_visible"):
        resolved = run.s(timing["guard_visible"])
    else:
        resolved = math.floor(run.at(timing.get("perception_time") or cand["detected_at"]) + agent_s)

    if video:
        video = {"tool": video["tool"], "text": video["text"],
                 "from": run.clock_s(video["from"]) if video["from"] else None,
                 "to": run.clock_s(video["to"]) if video["to"] else None}
    perception = cand.get("perception") or {}
    pieces = perception.get("pieces") or []
    piece_s = round(run.at(pieces[0][1]) - run.at(pieces[0][0])) if pieces and len(pieces[0]) == 2 else None
    return {"id": stored["id"], "follow_up": follow_up, "kind": kind, "title": title([kind]), "hint": hint,
            "first_seen": run.s(cand["first_seen"]), "detected_at": detected, "piece_s": piece_s,
            "person_check": perception.get("verification"), "sentence": _sentence(perception),
            "saw": _saw(perception),
            "path": path, "standing": standing, "resolved_at": max(resolved, detected),
            "agent": agent, "rule": rule, "marks": marks, "checks": rows, "extra_checks": extra,
            "checked_intro": intro, "video": video}


def _card(run: RunFiles, book: RuleBook, row: dict, settings: Settings) -> dict:
    cid = row["card"]
    rows_of = [u for u in run.updates if u.get("alert_id") == cid]
    agent_rows = {u["alert_id"]: u for u in run.updates if u.get("kind") == "agent"}
    alerts = [_alert(run, book, run.alerts[cid], row, agent_rows.get(cid), False)]
    for follow in row.get("follow_ups") or []:
        if follow.get("alert") in run.alerts:
            alerts.append(_alert(run, book, run.alerts[follow["alert"]], follow, agent_rows.get(follow["alert"]), True))
    alerts.sort(key=lambda a: (a["follow_up"], a["detected_at"]))
    first, camera = alerts[0], run.site.camera(row["camera"])
    attached = [{"at": run.s(u["site_time"]), "kind": u["candidate"].get("kind"),
                 "sentence": _saw(u["candidate"].get("perception"))}
                for u in rows_of if u.get("kind") == "attach"]
    updates = []
    for u in rows_of:
        if u.get("kind") != "perception":
            continue
        # A row is a later piece (no answer yet) or the chain's answer about one. An answer is a report of the
        # camera. Only an answer with a verdict says something about the alert; without one it describes the scene.
        answers = (u.get("perception") or {}).get("answers") or []
        said = next((clean_sentence(a.get("sentence")) for a in answers if a.get("verdict")), None)
        updates.append({"at": run.s(u["site_time"]), "sentence": said, "report": bool(answers)})
    kinds = [a["kind"] for a in alerts] + [a["kind"] for a in attached if a["kind"]]
    targets = [settings.targets_s[k] for k in kinds if k in settings.targets_s]
    number = PROCEDURE.get(first["kind"]) if run.records is not None else None
    source = settings.source_of(camera.id)
    clip = first["video"] or {}
    found = media.info(run, settings, cid)
    return {
        "id": cid, "camera": camera.id, "area": camera.zone, "group": _group(kinds),
        # on screen from the first of its alerts: an object hint once the agent has looked, any other at once
        "appears_at": min(a["resolved_at"] if a["path"] == "hint" else a["detected_at"] for a in alerts),
        "target_s": min(targets) if targets else None,
        "procedure": {"lead": f"Procedure {number}." if number else "What to do.",
                      "text": proposed_action(first["kind"], camera.zone)},
        "alerts": alerts, "attached": attached, "updates": updates,
        "media": {"still": {"at": first["first_seen"], **found["still"]},
                  "clip": {"from": clip.get("from") if clip.get("from") is not None else first["first_seen"],
                           "to": clip.get("to"), **found["clip"],
                           # start: the second of the run the clip's first picture shows (None: not known);
                           # own: it is the camera's own recording, as no clip was made for the alert
                           **media.clip_facts(run, settings, cid)},
                  "credit": source.credit if source else None},
    }


def _camera_video(run: RunFiles, settings: Settings, camera: str) -> dict:
    """The camera's own recording for the Cameras view, and the credit line of its footage source."""
    found, start, duration = media.camera_video(run, settings, camera)
    ok = not isinstance(found, str)
    source = settings.source_of(camera)
    return {"video": {"ok": ok, "reason": None if ok else found, "start": start, "duration": duration},
            "credit": source.credit if source else None}


def run_line(run: RunFiles) -> str:
    """The line under the site name: the date and whether the site is closed, or why site rules are off."""
    if run.records is None:
        return "No site records: site rules are off for this run"
    line = f"{run.start:%A} {run.start.day} {run.start:%B %Y}"
    profile = run.config.site_profile
    if profile is not None and profile.is_file():
        import yaml
        closed = ((yaml.safe_load(profile.read_text(encoding="utf-8")) or {}).get("site") or {}).get("closed")
        if closed == [["00:00", "24:00"]]:
            line += ", closed all day"
    return line


def build_model(run: RunFiles, events: list[dict], settings: Settings) -> dict:
    """The run model for one session: the cards with their alerts, each under the rules active on arrival."""
    book = RuleBook(run, events)
    camera_status = read_status(run)
    cards = sorted((_card(run, book, row, settings) for row in run.cards), key=lambda c: (c["appears_at"], c["id"]))
    return {
        "run": {"id": run.config.id, "name": run.config.name, "line": run_line(run),
                "start": run.start.isoformat(timespec="seconds"), "duration_s": run.duration_s,
                "site_records": run.records is not None, "rules_on": run.records is not None},
        "targets_s": dict(settings.targets_s), "nearby_window_s": settings.nearby_window_s,
        "cameras": [{"id": c.id, "area": c.zone, "doors": list(c.doors), "neighbors": list(c.neighbors),
                     **camera_status[c.id], **_camera_video(run, settings, c.id)} for c in run.site.cameras],
        "cards": cards,
    }
