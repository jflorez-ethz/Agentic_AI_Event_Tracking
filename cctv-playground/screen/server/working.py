"""The working copy of the site rules (brief, section 5.5; plan, step 10).

The copy is one file under the data folder, made from the run's starter file the first time it is needed. Every
change is written there with site_rules.save_rules and adds one rule line to the session, so the rules in force at
any replay time can be read from the log alone (rules.py). The project's own starter file is only ever read.
Nothing here calls a model or reads a video: the tests run in code, on the recorded alerts.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

from agentlab.rules_tester import try_rules
from cctv_playground import site_rules
from cctv_playground.site_rules import (
    DAYS, EXPLAINABLE, KIND_WORDS, KNOWN_KINDS, PERSON_CHECKS, WISH_NEEDS, SiteRules, check_rule, describe, next_id,
    normalise, site_names)

from .config import Settings
from .errors import Refused
from .rules import active_of, listed, starter_rules
from .runfiles import RunFiles

OFF = ("Site rules are off for this run. A rule reads the roster, the badge log and the closed zones, "
       "and this run has none of them.")
STATUS_WORDS = {"active": "Active", "draft": "Draft", "off": "Off"}
NO_MATCH = "It matches no alert of this run."
VIDEO_WARNING = "It has a video question."
ALLOWED = {True: "It explains closed-zone alerts only.", False: "It cannot explain or hide any alert."}
REACH = "With this rule on, they reach the guard marked as explained, not as high alerts."
VIDEO = " It has a video question: the video decides at run time, and the agent is still called."
PLAIN_LINES = {"What it does": "does", "Alerts": "alerts", "Where": "where", "Only when": "only_when",
               "Question for the video": "look", "Words on the card": "words"}


def _n(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _and(words: list[str]) -> str:
    return ", ".join(words[:-1]) + (" and " if len(words) > 1 else "") + words[-1] if words else ""


def _need_rules(run: RunFiles) -> None:
    if run.records is None or run.config.rules is None:
        raise Refused(OFF, 409)


# ---- the file ---------------------------------------------------------------------------------------------------
def path(settings: Settings, run: RunFiles | None = None) -> Path:
    """The working copy of one run's rules; with None, the default run's, as Settings.run reads None. Each run has
    its own: two runs with site rules never share one file."""
    run_id = run.config.id if run is not None else settings.run().id
    return settings.data_dir / f"rules.working.{run_id}.yaml"


def shared_path(settings: Settings) -> Path:
    """The one working copy that every run shared before 11 Dec 2026. It is only read, never written or deleted."""
    return settings.data_dir / "rules.working.yaml"


def _carried_over(settings: Settings, run: RunFiles) -> bool:
    """A missing working copy starts from the shared one when that file is a rule file of this run's site, so the
    rules made before the change are not lost. Anything else in it (another site, a broken file) is left alone."""
    old = shared_path(settings)
    if not old.is_file():
        return False
    try:
        site_rules.load_rules(old, run.site)
    except SystemExit:
        return False
    _replace_with(settings, run, old)
    return True


def _reason(err: OSError) -> str:
    return err.strerror or str(err)


def _replace_with(settings: Settings, run: RunFiles, source: Path | None, data: dict | None = None) -> None:
    """Put a new file in place of the working copy in one step: the old file stays when anything fails. Either the
    bytes of `source` are copied, or `data` is written over a copy of the old file (its comment lines stay)."""
    target = path(settings, run)
    temp = target.with_name(target.name + ".tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if source is not None:
            shutil.copyfile(source, temp)
        else:
            shutil.copyfile(target, temp)
            site_rules.save_rules(temp, data)
        os.replace(temp, target)
    except OSError as err:
        temp.unlink(missing_ok=True)
        raise Refused(f"The rule file could not be written: {_reason(err)}. The rules in use have not changed.", 500) from None


def load(settings: Settings, run: RunFiles) -> dict:
    """The working copy, checked. It is made from the starter file when it is not there."""
    _need_rules(run)
    target = path(settings, run)
    if not target.is_file() and not _carried_over(settings, run):
        if not run.config.rules.is_file():
            raise Refused("The starter rule file is missing, so there are no rules to show.", 500)
        _replace_with(settings, run, run.config.rules)
    try:
        return site_rules.load_rules(target, run.site)
    except SystemExit as err:
        raise Refused("The working copy of the rules is not a rule file. " + str(err).replace(str(target), "It").replace("\n", " "), 500) from None


def active(settings: Settings, run: RunFiles) -> list[dict]:
    return active_of(load(settings, run))


def _starter(run: RunFiles) -> dict:
    try:
        return starter_rules(run) or {"rules": [], "wishes": []}
    except SystemExit:
        raise Refused("The starter rule file cannot be read.", 500) from None


# ---- plain words ------------------------------------------------------------------------------------------------
def plain(rule: dict) -> dict:
    """The rule in plain words, one field per line of the card (site_rules.describe)."""
    out: dict[str, str | None] = {key: None for key in PLAIN_LINES.values()}
    for line in describe(rule).splitlines()[1:]:
        label, _, words = line.strip().partition(": ")
        key = PLAIN_LINES.get(label)
        if key is None:
            continue
        if key in ("look", "words") and words.startswith('"') and words.endswith('"'):
            words = words[1:-1]
        out[key] = words[:1].upper() + words[1:]
    return out


def _ready(settings: Settings | None, run: RunFiles, rule: object, data: dict | None = None) -> dict:
    """The rule as a dict that has an id: the next free one of the working copy when it has none."""
    if not isinstance(rule, dict):
        raise Refused("A rule must be a set of fields.")
    rule = dict(rule)
    if rule.get("id") in (None, "") and (settings is not None or data is not None):
        rule["id"] = next_id(data if data is not None else load(settings, run))
    return rule


def check(run: RunFiles, rule: dict, settings: Settings | None = None) -> dict:
    """{"ok", "problems", "rule", "plain"}. With `settings` a rule without an id gets the next free id of the copy."""
    _need_rules(run)
    rule = _ready(settings, run, rule)
    problems = check_rule(rule, run.site)
    try:
        normal = normalise(rule, run.site)
    except Exception:  # noqa: BLE001 - a rule of the wrong shape: the problems say why
        normal = None
    ok = not problems
    return {"ok": ok, "problems": problems, "rule": normal, "plain": plain(normal) if ok and normal else None,
            "allowed": ALLOWED[normal["then"] == "explain"] if ok and normal else None}


# ---- the test ---------------------------------------------------------------------------------------------------
def _explained(run: RunFiles, rules: list[dict]) -> dict[str, list[str]]:
    """For each rule that would be in force, the alerts it explains (as SiteRules decides them, in order)."""
    out: dict[str, list[str]] = {r["id"]: [] for r in rules}
    book = SiteRules({"rules": [{**r, "status": "active"} for r in rules]}, run.site, run.records)
    for alert_id, row in run.recorded.items():
        decision = book.decide(row["candidate"])
        if decision.get("action") == "explain" and decision.get("rule"):
            out[decision["rule"]["id"]].append(alert_id)
    return out


def _source(run: RunFiles) -> str:
    return (f"Run {run.config.id}: {_n(len(run.recorded), 'recorded alert')}. "
            "Tested in code. No model call, no video read.")


def _summary(rule: dict, result: dict, explained: list[str], total: int) -> str:
    hit = [m["alert"] for m in result["matches"]]
    video = VIDEO if rule.get("look") else ""
    of = f"{total} alert{'' if total == 1 else 's'}"
    if not hit:
        return "Matches no alert of this run." + video
    if explained:
        saved = result["agent_calls_saved"]
        return (f"Explains {len(explained)} of {of}: {', '.join(explained)}."
                + (f" Saves {_n(saved, 'agent call')}." if saved else ""))
    return f"Matches {len(hit)} of {of}: {', '.join(hit)}." + video


def _sentence(rule: dict, result: dict, explained: list[str]) -> str:
    hit = result["matches"]
    if not hit:
        return f"{rule['id']} matches no alert of this run."
    if explained:
        return f"{rule['id']} explains {_n(len(explained), 'alert')} and changes no other."
    return f"{rule['id']} matches {_n(len(hit), 'alert')}." + (" The video decides at run time." if rule.get("look") else "")


def _others(rules: list[dict], explained: dict[str, list[str]], total: int) -> str:
    parts = [f"{r['id']} explains {_and(explained[r['id']])}." for r in rules if explained.get(r["id"])]
    if not parts:
        return "No rule explains an alert of this run."
    rest = total - sum(len(ids) for ids in explained.values())
    if rest:
        parts.append("The other alert does not change." if rest == 1 else f"The other {rest} alerts do not change.")
    return " ".join(parts)


def _one(run: RunFiles, rule: dict, report_row: dict) -> tuple[dict, list[str]]:
    """One rule's result in the shape of the answer, tested alone, and the alerts it explains alone."""
    explained = _explained(run, [rule])[rule["id"]]
    matches = [{"alert": m["alert"], "camera": m["camera"], "first_seen": m["first_seen"][11:19],
                "kind": KIND_WORDS.get(m["kind"], m["kind"]), "recorded": m["recorded"],
                "with_rule": f"explained by rule {rule['id']}" if m["alert"] in explained else m["recorded"],
                "cited": m["cited"]} for m in report_row["matches"]]
    return {"id": rule["id"], "name": rule["name"], "matches": matches,
            "agent_calls_saved": report_row["agent_calls_saved"], "warnings": report_row["warnings"]}, explained


def _test(run: RunFiles, data: dict, rule: dict | None = None, only: str | None = None) -> dict:
    alerts = list(run.recorded.values())
    total = len(alerts)

    def tried(rules: list[dict], which: str | None = None) -> dict:
        return try_rules({"version": 1, "site": run.site.name, "rules": rules, "wishes": []}, run.site, alerts,
                         run.records, only=which)

    now = [r for r in data["rules"] if r["status"] == "active"]
    answer: dict = {"alerts": total, "rule": None, "saves": None, "source": _source(run)}
    if only is not None or rule is not None:
        if rule is None:
            rule = next((r for r in data["rules"] if r["id"] == only), None)
            if rule is None:
                raise Refused(f"There is no rule {only}.", 404)
        alone = tried([{**rule, "status": "active"}], rule["id"])
        result, explained = _one(run, rule, alone["rules"][0])
        answer.update(rule=result, sentence=_sentence(rule, result, explained),
                      summary=_summary(rule, result, explained, total))
        saved = result["agent_calls_saved"]
        answer["saves"] = f"It would save {_n(saved, 'agent call')}." if saved else None
        if only is not None:
            together_rules, report = [{**rule, "status": "active"}], alone
        else:
            together_rules = [r for r in now if r["id"] != rule["id"]]
            ids = [r["id"] for r in now]
            if rule["id"] in ids:                                     # the same id replaces the copy's own
                together_rules = [{**rule, "status": "active"} if r["id"] == rule["id"] else r for r in now]
            else:
                together_rules.append({**rule, "status": "active"})
            report = tried(together_rules)
    else:
        together_rules, report = now, tried(now)
        answer.update(sentence=None, summary=None)
    after = {k: v for k, v in report["after"].items() if k != "not_recorded"}   # said in the warnings when it is not 0
    # the two warnings that the screen shows as a box of their own ("matches nothing", "has a video question") are
    # flagged here and kept out of the list; they stay in the rule's own warnings
    own = answer["rule"]["warnings"] if answer["rule"] else []
    warnings = [w for w in own if w != NO_MATCH and not w.startswith(VIDEO_WARNING)] + report["warnings"] + report["errors"]
    answer.update(before=report["before"], after=after, others=_others(together_rules, _explained(run, together_rules), total),
                  no_match=bool(answer["rule"]) and not answer["rule"]["matches"], video=bool(rule and rule.get("look")),
                  warnings=warnings, after_warning={w: REACH for w in warnings if w.startswith("It explains") and "sent to the guard" in w})
    return answer


def proposal_test(run: RunFiles, rule: dict, report: dict) -> dict:
    """{"summary", "warnings"} of one proposed rule, as `test` makes them for a rule of the copy tested alone.
    `report` is the tester's report of that rule alone (rules_tester.try_rules with only=its id)."""
    result, explained = _one(run, rule, report["rules"][0])
    warnings = [w for w in result["warnings"] if w != NO_MATCH and not w.startswith(VIDEO_WARNING)]
    return {"summary": _summary(rule, result, explained, len(run.recorded)),
            "warnings": warnings + report["warnings"] + report["errors"]}


def test(settings: Settings, run: RunFiles, rule: dict | None = None, only: str | None = None) -> dict:
    """The rules on the recorded alerts, in code: a rule of the copy alone (`only`), a rule not yet saved with the
    active rules of the copy (`rule`), or the active rules together."""
    data = load(settings, run)
    if rule is not None:
        rule = _ready(settings, run, rule, data)
        problems = check_rule(rule, run.site)
        if problems:
            raise Refused("This rule is not allowed. " + " ".join(problems))
        rule = normalise(rule, run.site)
    return _test(run, data, rule, only)


# ---- the overview -----------------------------------------------------------------------------------------------
def _names(run: RunFiles) -> dict:
    names = site_names(run.site)
    words = {kind: (KIND_WORDS[kind][:1].upper() + KIND_WORDS[kind][1:]) for kind in KNOWN_KINDS}
    return {**names, "kinds": [{"id": k, "words": words[k], "explainable": k in EXPLAINABLE} for k in KNOWN_KINDS],
            "days": list(DAYS), "person_checks": list(PERSON_CHECKS)}


def overview(session) -> dict:
    """The answer of GET /api/rules."""
    run, settings = session.run, session.settings
    if run.records is None or run.config.rules is None:
        name = run.config.name
        why = ("Site rules are off for this run. A rule reads the roster, the badge log and the closed zones. "
               f"Run {run.config.id}, {name[:1].lower() + name[1:]}, has none of them.")
        return {"rules_on": False, "why_off": why, "run": run.config.id, "rules": [], "wishes": [], "table": None, "source": None, "alerts": 0,
                "names": {"cameras": [], "areas": [], "doors": [], "kinds": [], "days": [], "person_checks": []},
                "starter": False, "starter_ids": []}
    data = load(settings, run)
    together = _test(run, data)
    rules = []
    for rule in data["rules"]:
        row = _test(run, data, only=rule["id"])
        rules.append({"rule": rule, "plain": plain(rule), "summary": row["summary"], "status_word": STATUS_WORDS[rule["status"]]})
    starter = _starter(run)
    return {"rules_on": True, "why_off": None, "run": run.config.id, "alerts": len(run.recorded), "rules": rules, "wishes": data["wishes"],
            "table": {"before": together["before"], "after": together["after"]}, "source": together["source"],
            "names": _names(run), "starter": data["rules"] == starter["rules"],
            "starter_ids": [r["id"] for r in starter["rules"]]}


# ---- changes ----------------------------------------------------------------------------------------------------
def _can_change(session, replay_time: str) -> str:
    """The checks that session.append makes, made first so that nothing is written when they fail."""
    _need_rules(session.run)
    if not session.started:
        raise Refused("Start the shift first.", 409)
    at = session.time_of(replay_time)
    if at < (session.front or ""):
        raise Refused(f"This is before the front ({session.front[11:19]}). Nothing was logged.", 409)
    return at


def _kept(data: dict, rules: list[dict]) -> dict:
    return {"version": 1, "site": data["site"], "rules": rules, "wishes": data["wishes"]}


def _lines(session, replay_time: str, kinds: list[str], rule: dict, from_alert: str | None) -> list[dict]:
    new: list[dict] = []
    for kind in kinds:
        fields = {"rule_id": rule["id"], "name": rule["name"]}
        if kind in ("rule_created", "rule_edited", "rule_switched_on"):
            fields["rule"] = rule
            if from_alert and kind == "rule_created":
                fields["from_alert"] = from_alert
        new += session.append(kind, replay_time, **fields)
    return new


def save(session, rule: dict, replay_time: str, from_alert: str | None = None) -> list[dict]:
    """Write a rule into the copy and log what changed. Answers the new session lines ([] when nothing changed)."""
    run, settings = session.run, session.settings
    with session._lock:
        _can_change(session, replay_time)
        data = load(settings, run)
        raw = _ready(settings, run, rule, data)
        problems = check_rule(raw, run.site)
        if problems:
            raise Refused("This rule is not allowed. " + " ".join(problems))
        new = normalise(raw, run.site)
        old = next((r for r in data["rules"] if r["id"] == new["id"]), None)
        if old == new:
            return []
        rules = [new if r["id"] == new["id"] else r for r in data["rules"]] if old else data["rules"] + [new]
        _replace_with(settings, run, None, _kept(data, rules))
        if old is None:
            kinds = ["rule_created"] + (["rule_switched_on"] if new["status"] == "active" else [])
        elif old["status"] != "active" and new["status"] == "active":
            kinds = ["rule_switched_on"]
        elif old["status"] == "active" and new["status"] != "active":
            kinds = ["rule_switched_off"]
        else:
            kinds = ["rule_edited"]
        return _lines(session, replay_time, kinds, new, from_alert)


# ---- a draft from an alert ---------------------------------------------------------------------------------------
NOT_ZONE = ("A rule can be suggested from a closed-zone alert only. "
            "A fall, a fight and an unattended object can never be explained by a rule.")
ZONE_KINDS = ["after_hours_person", "after_hours_activity"]
SAME = ("then", "kinds", "areas", "cameras", "when", "name", "words")      # what makes a draft "the one suggested"


def window_around(hour: int) -> tuple[str, str]:
    """From the hour before to two hours after, inside the day (24:00 is the end of it)."""
    return f"{max(hour - 1, 0):02d}:00", f"{min(hour + 2, 24):02d}:00"


def _card_of(session, card_id: str) -> dict:
    card = next((c for c in session.model()["cards"] if c["id"] == card_id), None)
    if card is None:
        raise Refused(f"There is no card {card_id} in this run.", 404)
    return card


def _suggested(session, card: dict) -> dict:
    """The rule a closed-zone alert asks for (no id, a draft): its own area, day and the hours around it."""
    first = card["alerts"][0]
    if first["kind"] not in ZONE_KINDS:
        raise Refused(NOT_ZONE, 409)
    if first["path"] == "rule" and first["rule"]:
        raise Refused(f"{card['id']} is already explained by rule {first['rule']['id']}.", 409)
    seen = datetime.fromisoformat(session.run.iso(first["first_seen"]))
    weekday, area = f"{seen:%A}", card["area"]
    start, end = window_around(seen.hour)
    return {"name": f"{area}: activity on {weekday} around {seen.hour:02d}:00", "status": "draft", "then": "explain",
            "kinds": list(ZONE_KINDS), "areas": [area], "cameras": [],
            "when": {"days": [weekday[:3].lower()], "from": start, "to": end},
            "words": f"Activity in the {area} on {weekday} from {start} to {end} is expected.", "source": "user"}


def _draft_of(session, card_id: str, made: dict | None) -> dict | None:
    data = load(session.settings, session.run)
    drafts = {r["id"]: r for r in data["rules"] if r["status"] == "draft"}
    for line in session.events():                     # the draft the log says was made from this alert, as the person left it
        if line["type"] == "rule_created" and line.get("from_alert") == card_id and line["rule_id"] in drafts:
            return drafts[line["rule_id"]]
    if made is not None:                              # the same draft after the session was reset
        wanted = normalise({**made, "id": "R-000"}, session.run.site)
        return next((r for r in drafts.values() if all(r[k] == wanted[k] for k in SAME)), None)
    return None


def draft_from(session, card_id: str) -> dict | None:
    """The draft that was made from this alert, or None."""
    _need_rules(session.run)
    card = _card_of(session, card_id)
    try:
        made = _suggested(session, card)
    except Refused:
        made = None
    return _draft_of(session, card_id, made)


def suggest(session, card_id: str, replay_time: str) -> list[dict]:
    """Make a draft from the card's own alert (one `rule_created` line, with `from_alert`). When a draft from that
    alert exists it is the answer and nothing is written. Answers the new session lines."""
    _need_rules(session.run)
    with session._lock:
        card = _card_of(session, card_id)
        _can_change(session, replay_time)  # first: behind the front nothing is looked up and nothing is written
        from . import actions  # here, not at the top: actions imports the session, which imports this module
        actions.require_on_screen(session, card_id, replay_time)
        try:
            made = _suggested(session, card)
        except Refused:
            if _draft_of(session, card_id, None) is not None:       # a draft the log links to this alert stays the answer
                return []
            raise
        if _draft_of(session, card_id, made) is not None:
            return []
        return save(session, made, replay_time, card_id)


def drop(session, rule_id: str, replay_time: str) -> list[dict]:
    run, settings = session.run, session.settings
    with session._lock:
        _can_change(session, replay_time)
        data = load(settings, run)
        old = next((r for r in data["rules"] if r["id"] == rule_id), None)
        if old is None:
            raise Refused(f"There is no rule {rule_id}.", 404)
        _replace_with(settings, run, None, _kept(data, [r for r in data["rules"] if r["id"] != rule_id]))
        return session.append("rule_dropped", replay_time, rule_id=old["id"], name=old["name"])


def reset(session, replay_time: str) -> list[dict]:
    """Put the starter rules back: the starter file's bytes replace the working copy."""
    run, settings = session.run, session.settings
    with session._lock:
        _can_change(session, replay_time)
        load(settings, run)
        _replace_with(settings, run, run.config.rules)
        return session.append("rules_reset", replay_time, rules=listed(active_of(_starter(run))))


def add_wish(session, text: str, needs: str) -> None:
    """Keep a wish (something no rule can do yet) in the working copy. It is not a session line."""
    run, settings = session.run, session.settings
    _need_rules(run)
    words = text.strip() if isinstance(text, str) else ""
    if not words:
        raise Refused("Write the wish in a few words.")
    if site_rules._NOT_PLAIN.search(words):
        raise Refused("A wish must be one line of plain text: no line breaks and no control characters.")
    if needs not in WISH_NEEDS:
        raise Refused("Say what the wish needs: perception or zones.")
    with session._lock:
        data = load(settings, run)
        _replace_with(settings, run, None, {**_kept(data, data["rules"]), "wishes": data["wishes"] + [{"text": words, "needs": needs}]})
