"""The rules assistant (design 2026-12-04-site-rules, section 7): help a site manager write rules, starting
from what the cameras recorded.

- A tool-using agent (Claude Haiku 5.5, as the triage agent) in a terminal conversation.
- Its tools read the site, the recorded alerts and the current rules, propose a rule and note a wish.
- A model can only propose. Every proposal is checked and tested here, in code, with no labels. The program,
  not the model, then prints the rule in plain words with its test result and asks the person: save as a
  draft, activate, or drop. Only the person's own answer makes a rule active.
- No tool takes a status, a source or an id, and no tool writes the rule file. A proposed rule and a noted
  wish wait until the model's turn is over; then the program saves, after asking the person.
- A save adds to the rule file as it is on disk at that moment. What a person changed in the file while the
  conversation was open is kept, and a file that can no longer be read is left alone.
- Text from the model is printed without control characters.
- The site is loaded without its labels, so nothing here can show them.
- The opening is built in code: it is free and the same every time.
- form() asks for the fields of one rule with no model at all.

No sampling settings are set anywhere: claude-haiku-5-5 rejects non-default values.
"""
from __future__ import annotations

import csv
import json
import re
import threading
import time
from collections import Counter
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Callable

import pydantic_ai
from pydantic_ai import Agent, ModelMessagesTypeAdapter, ModelResponse, RunContext, UsageLimits, capture_run_messages

from agentlab.rules_tester import recorded, recorded_words, try_rules
from agentlab.usage import log_call
from cctv_playground.clock import ReplayClock
from cctv_playground.context import SiteContext
from cctv_playground.site import load_site
from cctv_playground.site_profile import check_profile, closed_zones, load_profile
from cctv_playground.site_rules import (
    DAYS, KIND_WORDS, KNOWN_KINDS, PERSON_CHECKS, THEN, WISH_NEEDS, check_rule, describe, empty_rules, load_rules,
    next_id, normalise, save_rules, site_names, trait_words,
)

pydantic_ai.BANNER_ENABLED = False

ASSISTANT_MODEL = "anthropic:claude-haiku-5-5"
REQUEST_LIMIT = 12  # model requests per turn
REASON_CHARS = 200  # how much of a recorded reason a tool shows
CHOICES = {"d": "draft", "draft": "draft", "a": "activate", "activate": "activate", "x": "drop", "drop": "drop"}
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")  # everything a terminal would act on; \n and \t stay

ASSISTANT_INSTRUCTIONS = """\
You help the manager of a site write rules for its CCTV alerts. A rule says what is normal on the site, so
that an expected alert is marked as explained and the guard is not disturbed for nothing.

What a rule is:
- A rule is about a place (cameras or areas), a time, and records that code can check: a roster entry for the
  camera's area, a granted badge at a door in the minutes before, the perception chain's person check, and an
  optional yes/no question about the video.
- A rule does one thing: explain (mark the alert as explained), always_alert (send it to the guard at once),
  priority (set the priority of an alert sent to the guard) or instruction (add words for the guard).
- An explain rule needs a time window, a roster entry or a badge. A video question alone is not enough.

How to work:
- Start from what the cameras recorded. Use recorded_alerts and site_info before you propose anything.
- Say what was recorded: what the perception chain said and what the run decided. You never say an alert was
  real or false, because you do not know.
- Ask one question at a time, in plain words and short sentences.
- When you understand a rule, call propose_rule. The code checks it and tests it on the recorded alerts, and
  tells you the result. Tell the person in one or two sentences what the test showed.
- You cannot activate a rule and you cannot save one. After your answer the program shows each proposal to the
  person, who decides: save as a draft, activate, or drop. Never say that a rule is active or saved.
- If the code refuses a rule, give the person the reason in plain words. Do not try another way around it.

What you refuse:
- A rule about who a person is: gender, age, skin colour, origin, religion or disability. The system cannot
  tell who a person is and must not try. Say so, and offer a rule about the place, the time and the records.
- A rule that would explain, hide or lower a fall, a fight or an unattended object. These always go to the
  guard. For them you may only propose always_alert, a priority at or above the floor, or an instruction.

What is not a rule:
- Anything that needs the perception chain: a new kind of detection, a zone drawn on the image, reading a
  number plate or a face. Call note_wish (needs "perception", or "zones" for a zone on the image) and tell
  the person it was noted as a wish, not built.
"""


def _n(count: int, word: str = "alert") -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _hms(iso: str) -> str:
    return iso[11:19] if len(iso) >= 19 else iso


_ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[ -/]*[0-~])")  # terminal sequences


def _plain(text: str) -> str:
    """Model text for the terminal: no escape sequences and no control characters, so it cannot hide or redraw
    what the program prints."""
    return _CONTROL.sub("", _ESCAPES.sub("", str(text)))


def _csv(path) -> list[dict]:
    if not path or not Path(path).is_file():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return [dict(row) for row in csv.DictReader(f)]


def build_assistant(model: str = ASSISTANT_MODEL) -> Agent:
    """The assistant agent. Its deps is the Session. The model (and its key) is resolved at the first run."""
    agent = Agent(model, deps_type=Session, instructions=ASSISTANT_INSTRUCTIONS, retries=2, defer_model_check=True)
    tool = agent.tool(sequential=True)  # the session is not thread-safe

    @tool
    def site_info(ctx: RunContext[Session]) -> dict:
        """The site: its cameras with their area, doors, neighbours and closed zones, the names a rule may use,
        the roster, the badge log and the written procedures."""
        with ctx.deps.lock:
            return ctx.deps.site_info()

    @tool
    def recorded_alerts(ctx: RunContext[Session], camera_id: str | None = None) -> list[dict]:
        """The alerts of the recorded shift, for one camera or for all: what the perception chain said and what
        the run decided. This is what was recorded, not whether an alert was real."""
        with ctx.deps.lock:
            return ctx.deps.recorded_alerts(camera_id)

    @tool
    def current_rules(ctx: RunContext[Session]) -> dict:
        """The rules in the site's rule file, each in plain words, and the wish list."""
        with ctx.deps.lock:
            return ctx.deps.current_rules()

    @tool
    def propose_rule(ctx: RunContext[Session], name: str, then: str, kinds: list[str],
                     cameras: list[str] | None = None, areas: list[str] | None = None,
                     days: list[str] | None = None, time_from: str | None = None, time_to: str | None = None,
                     roster: bool = False, badge_doors: list[str] | None = None,
                     badge_within_min: float | None = None, person_check: str | None = None,
                     look: str | None = None, priority: str | None = None, instruction: str | None = None,
                     words: str | None = None) -> dict:
        """Propose one rule. The code checks it and tests it on the recorded alerts, then the program shows it
        to the person, who decides. A proposal is always a draft.

        name: a short title, "Place: what is normal". then: explain, always_alert, priority or instruction.
        kinds: after_hours_person, after_hours_activity, person_down, fight, unattended_object.
        cameras, areas: where (a rule applies when either matches). days: mon to sun (empty: every day).
        time_from, time_to: a window as HH:MM (to 24:00 for the end of the day).
        roster: true when a roster entry must list the camera's area at that time.
        badge_doors, badge_within_min: a granted badge at one of these doors in the minutes before first seen.
        person_check: confirmed, not_confirmed or unverified. look: a yes/no question about the video.
        priority: low, medium or high (then: priority). instruction: words for the guard (then: instruction).
        words: the sentence shown on the card (needed for explain)."""
        with ctx.deps.lock:
            return ctx.deps.propose(name=name, then=then, kinds=kinds, cameras=cameras, areas=areas, days=days,
                                    time_from=time_from, time_to=time_to, roster=roster, badge_doors=badge_doors,
                                    badge_within_min=badge_within_min, person_check=person_check, look=look,
                                    priority=priority, instruction=instruction, words=words)

    @tool
    def note_wish(ctx: RunContext[Session], text: str, needs: str) -> dict:
        """Note something that cannot be a rule because it needs the perception chain. needs: "perception" (a
        new kind of detection) or "zones" (a zone drawn on the image). The program asks the person before it
        is written down."""
        with ctx.deps.lock:
            return ctx.deps.note_wish(text, needs)

    return agent


class Session:
    """One sitting with the assistant: the site (without labels), the recorded alerts, the rule file, and the
    person at the terminal (`say` prints, `ask` reads a line)."""

    def __init__(self, rules_path: str | Path, run_dir: str | Path, index: str | Path, profile_path: str | Path,
                 model: str = ASSISTANT_MODEL, out_dir: str | Path | None = None,
                 say: Callable[[str], None] = print, ask: Callable[[str], str] = input):
        site = load_site(index)
        self.site = replace(site, labels=[])  # labels (ground truth) never reach the assistant
        self.profile = load_profile(profile_path)
        check_profile(self.profile, self.site)
        self.rules_path = Path(rules_path)
        self.data = load_rules(self.rules_path, self.site) if self.rules_path.is_file() else empty_rules(self.site)
        self.run_dir, self.index = str(run_dir), str(index)
        self.alerts = recorded(run_dir)
        clock = ReplayClock(self.site.start, self.site.end)
        clock.jump(self.site.end)
        self.records = SiteContext(self.site, clock)
        self.model = model
        self.model_id = model.split(":", 1)[1] if ":" in model else model
        self.agent = build_assistant(model)
        self.out_dir = Path(out_dir) if out_dir else None
        self.say, self.ask = say, ask
        self.lock = threading.RLock()
        self.started = datetime.now().isoformat(timespec="seconds")
        self.history: list = []          # the model messages of the whole conversation
        self.pending: list[dict] = []    # proposals of the current turn, waiting for the person
        self.wishes: list[dict] = []     # wishes of the current turn, waiting for the person
        self.notes: list[str] = []       # what the person did since the last turn, told to the model next
        self.turns: list[dict] = []
        self.saved_rules: list[str] = []
        self.cost_usd, self.requests = 0.0, 0

    # --- what the tools read ---------------------------------------------------------------------------
    def site_info(self) -> dict:
        names = site_names(self.site)
        return {"site": self.site.name,
                "cameras": [{"id": c.id, "area": c.zone, "doors": list(c.doors), "neighbors": list(c.neighbors),
                             "closed_zones": closed_zones(self.profile, c.id)} for c in self.site.cameras],
                "areas": names["areas"], "doors": names["doors"], "kinds": list(KNOWN_KINDS),
                "roster": _csv(self.site.context.get("roster")),
                "badge_log": _csv(self.site.context.get("access_log")),
                "procedures": self.records.procedures()}

    def recorded_alerts(self, camera_id: str | None = None) -> list[dict]:
        wanted = camera_id.strip().lower() if camera_id else None
        out = []
        for a in self.alerts:
            if wanted and a["camera"].lower() != wanted:
                continue
            p = a["candidate"].get("perception") or {}
            out.append({"alert": a["alert"], "camera": a["camera"], "area": a["area"], "kind": a["kind"],
                        "first_seen": _hms(a["first_seen"]), "detected_at": _hms(a["detected_at"]),
                        "perception": {"class": p.get("cls"), "person_check": p.get("verification"),
                                       "verdict": p.get("verdict"), "sentence": p.get("sentence")},
                        "the_run_decided": recorded_words(a),
                        "reason": " ".join(str(a.get("reason") or "").split())[:REASON_CHARS]})
        return out

    def current_rules(self) -> dict:
        if self.rules_path.is_file():
            try:
                self.data = load_rules(self.rules_path, self.site)  # as the file is now
            except SystemExit:
                pass  # the file was broken since: show the last copy that loaded; a save will refuse
        return {"rules": [{"id": r["id"], "name": r["name"], "status": r["status"], "then": r["then"],
                           "in_plain_words": describe(r)} for r in self.data["rules"]],
                "wishes": list(self.data["wishes"])}

    # --- proposals ---------------------------------------------------------------------------------------
    def _test(self, rule: dict) -> dict:
        """The rule alone on the recorded alerts. No labels: they are not even loaded."""
        return try_rules({"rules": [rule]}, self.site, self.alerts, self.records, only=rule["id"], labels=None)

    def propose(self, *, name, then, kinds, cameras=None, areas=None, days=None, time_from=None, time_to=None,
                roster=False, badge_doors=None, badge_within_min=None, person_check=None, look=None,
                priority=None, instruction=None, words=None, source: str = "assistant") -> dict:
        """Check and test a proposed rule. It is a draft, with a new id; it is not saved here."""
        taken = {"rules": self.data["rules"] + [p["rule"] for p in self.pending]}
        rule = {"id": next_id(taken), "name": name, "status": "draft", "then": then, "cameras": cameras or [],
                "areas": areas or [], "kinds": kinds or [], "source": source}
        if days or time_from is not None or time_to is not None:
            rule["when"] = {"days": days or [], "from": time_from, "to": time_to}
        evidence = {}
        if roster:
            evidence["roster"] = True
        if badge_doors or badge_within_min is not None:
            evidence["badge"] = {"doors": badge_doors or [], "within_min": badge_within_min}
        if person_check:
            evidence["person_check"] = person_check
        if evidence:
            rule["evidence"] = evidence
        for key, value in (("look", look), ("priority", priority), ("instruction", instruction), ("words", words)):
            if value not in (None, ""):
                rule[key] = value

        problems = check_rule(rule, self.site)
        if problems:
            return {"saved": False, "refused": problems,
                    "note": "The code refused this rule. Tell the person why, in plain words. Do not try another "
                            "way around a refusal."}
        rule = normalise(rule, self.site)
        report = self._test(rule)
        self.pending.append({"rule": rule, "report": report})
        tested = report["rules"][0]
        return {"proposed": rule["id"], "status": "draft", "saved": False,
                "test": {"matches": len(tested["matches"]), "agent_calls_saved": tested["agent_calls_saved"],
                         "alerts": [{"alert": m["alert"], "camera": m["camera"], "first_seen": _hms(m["first_seen"]),
                                     "kind": m["kind"], "the_run_decided": m["recorded"]} for m in tested["matches"]],
                         "warnings": tested["warnings"]},
                "note": "Not saved. After your answer the program shows this rule to the person, who decides: "
                        "save as a draft, activate, or drop."}

    def note_wish(self, text: str, needs: str) -> dict:
        """Check a wish and keep it for the person. Nothing is written here."""
        text = str(text).strip()
        problems = []
        if not text:
            problems.append("A wish needs text.")
        if _CONTROL.search(text) or "\n" in text:
            problems.append("A wish must be one line of plain text: no line breaks and no control characters.")
        if needs not in WISH_NEEDS:
            problems.append(f"needs must be perception or zones, not '{needs}'.")
        names = site_names(self.site)
        found = trait_words(text, names["cameras"] + names["areas"] + names["doors"])
        if found:
            listed = "; ".join(f'"{word}": {group}' for word, group in found)
            problems.append(f"The wish mentions a personal trait ({listed}). The system never tells who a person is.")
        if problems:
            return {"saved": False, "refused": problems}
        wish = {"text": text, "needs": needs}
        if wish not in self.wishes:
            self.wishes.append(wish)
        return {"wish": text, "needs": needs, "saved": False,
                "note": "Not written down yet. After your answer the program asks the person whether to note it."}

    def _store(self, rule: dict | None = None, wish: dict | None = None) -> tuple[bool, str]:
        """Add one rule or one wish to the rule file as it is on disk now. So nothing a person changed in the
        file since this conversation began is undone, and a rule never comes back to a status it had before.
        Returns (saved, the id the rule got) or (not saved, why)."""
        try:
            fresh = load_rules(self.rules_path, self.site) if self.rules_path.is_file() else empty_rules(self.site)
        except SystemExit as err:
            return False, f"The rule file can no longer be read, so nothing was saved.\n{err}"
        if rule is not None:
            if rule["id"] in {r["id"] for r in fresh["rules"]}:  # the id was taken in the meantime
                rule = {**rule, "id": next_id(fresh)}
            fresh["rules"].append(rule)
        if wish is not None and wish not in fresh["wishes"]:
            fresh["wishes"].append(wish)
        save_rules(self.rules_path, fresh)
        self.data = fresh
        return True, rule["id"] if rule is not None else ""

    def keep_wish(self, wish: dict) -> bool:
        """Write a wish down, once the person (or a scripted run) said so."""
        saved, why = self._store(wish=wish)
        self.say(f"Noted as a wish (needs {wish['needs']}): {wish['text']}" if saved else why)
        if saved:
            self.notes.append(f"[The wish was noted: {wish['text']}]")
        return saved

    def show(self, proposal: dict) -> None:
        """The program, not the model, prints the rule in plain words with its test result."""
        rule, tested = proposal["rule"], proposal["report"]["rules"][0]
        self.say("")
        self.say("--- Proposed rule (not saved yet) ---")
        self.say(describe(rule))
        count = len(tested["matches"])
        if not count:
            self.say("Test on the recorded run: it matches no alert.")
        elif rule["then"] == "explain" and not rule.get("look"):
            self.say(f"Test on the recorded run: it matches {_n(count)} and would save "
                     f"{_n(tested['agent_calls_saved'], 'agent call')}.")
        else:
            self.say(f"Test on the recorded run: it matches {_n(count)}.")
        for m in tested["matches"]:
            self.say(f"  {m['alert']}  {m['camera']}  {_hms(m['first_seen'])}  {KIND_WORDS.get(m['kind'], m['kind']):<26} "
                     f"recorded: {m['recorded']}")
        for warning in tested["warnings"]:
            self.say(f"  Warning: {warning}")

    def settle(self, proposal: dict, choice: str) -> bool:
        """What the person chose for a proposal: "draft", "activate" or "drop". Only this saves a rule.
        Returns whether the rule is now in the file."""
        rule = dict(proposal["rule"])
        proposal["decision"] = choice
        if choice == "drop":
            self.say("Dropped. Nothing was saved.")
            self.notes.append(f"[The person dropped the proposed rule {rule['id']}.]")
            return False
        rule["status"] = "active" if choice == "activate" else "draft"
        problems = check_rule(rule, self.site)  # checked again at the moment it is saved
        if problems:
            proposal["decision"] = "refused"
            self.say("This rule is refused:\n" + "\n".join(f"- {p}" for p in problems) + "\nNothing was saved.")
            return False
        saved, got = self._store(rule=rule)
        if not saved:
            proposal["decision"] = "not saved"
            self.say(got)
            return False
        proposal["saved_as"] = got  # the id may have moved on if the file gained rules in the meantime
        self.saved_rules.append(got)
        if choice == "activate":
            self.say(f"{got} is active. It is in {self.rules_path}.")
            self.notes.append(f"[The person activated the proposed rule, as {got}.]" if got != rule["id"]
                              else f"[The person activated the proposed rule {got}.]")
        else:
            self.say(f"{got} is saved as a draft. It is in {self.rules_path}.")
            self.notes.append(f"[The proposed rule was saved as a draft, as {got}.]" if got != rule["id"]
                              else f"[The person saved the proposed rule {got} as a draft.]")
        return True

    def choose(self, proposal: dict) -> str:
        """Ask the person until the answer is one of the three. No answer at all drops the rule."""
        while True:
            try:
                answer = self.ask("Save as draft, activate, or drop? [d/a/x] ").strip().lower()
            except EOFError:
                return "drop"
            if answer in CHOICES:
                return CHOICES[answer]
            self.say("Please answer d (draft), a (activate) or x (drop).")

    def agrees(self, wish: dict) -> bool:
        """Ask the person whether to note a wish. Anything but yes is no."""
        self.say(f"\nThe assistant asks to note a wish (needs {wish['needs']}): {wish['text']}")
        try:
            return self.ask("Note this wish? [y/n] ").strip().lower() in ("y", "yes")
        except EOFError:
            return False

    # --- the conversation -------------------------------------------------------------------------------
    def opening(self) -> str:
        """The recorded shift: where the alerts came from, and one question about the largest group."""
        if not self.alerts:
            return (f"Recorded shift on {self.site.name}: no alert in {self.run_dir}.\n"
                    "What is normal on this site that the cameras should not raise?")
        groups: dict[str, list[dict]] = {}
        for a in self.alerts:
            groups.setdefault(a["camera"], []).append(a)
        ordered = sorted(groups.items(), key=lambda item: -len(item[1]))  # stable: the first camera wins a tie

        def decided(rows: list[dict], everything: bool = False) -> str:
            sent = sum(1 for r in rows if r["sent_to_the_guard"])
            explained = sum(1 for r in rows if r["verdict"] == "dismiss")
            parts = []
            if sent:
                parts.append(f"sent {'all ' if everything and sent == len(rows) else ''}{sent} to the guard")
            if explained:
                parts.append(f"explained {'all ' if everything and explained == len(rows) else ''}{explained}")
            return "The run " + (" and ".join(parts) if parts else "sent none to the guard") + "."

        lines = [f"Recorded shift on {self.site.name}: {_n(len(self.alerts))} (first candidates and follow-ups)."]
        for camera, rows in ordered:
            kinds = ", ".join(KIND_WORDS.get(k, k) for k in Counter(r["kind"] for r in rows))
            lines.append(f"  {camera} {rows[0]['area']}: {_n(len(rows))} ({kinds}). {decided(rows)}")
        camera, rows = ordered[0]
        lines.append(f"The largest group is {_n(len(rows))} on {camera} ({rows[0]['area']}), first seen from "
                     f"{_hms(rows[0]['first_seen'])} to {_hms(rows[-1]['first_seen'])}. {decided(rows, True)}")
        lines.append("Is this activity expected there at that time, and if it is, what shows it: a booking on the "
                     "roster, a badge at a door, or the time of day?")
        return "\n".join(lines)

    def turn(self, text: str, scripted: bool = False) -> str:
        """One message from the person, one answer from the assistant. Proposals made on the way wait in
        `pending` for the person; a failed turn leaves none."""
        parts = []
        if not self.turns:
            parts += ["[The program showed the person this opening.]", self.opening(), ""]
        parts += self.notes
        if scripted:
            parts.append("[Scripted run: nobody can answer a question. Propose what the message asks for, or say "
                         "why not.]")
        parts += ["[The person says:]", text]
        self.notes, self.pending, self.wishes = [], [], []
        t0, reply, earlier = time.perf_counter(), None, len(self.history)
        with capture_run_messages() as messages:
            try:
                result = self.agent.run_sync("\n".join(parts), deps=self, message_history=self.history,
                                             usage_limits=UsageLimits(request_limit=REQUEST_LIMIT))
                reply = _plain(result.output)
                self.history = list(result.all_messages())
            except Exception as err:  # noqa: BLE001 - a failed turn saves nothing
                self.pending, self.wishes = [], []
                reply = (f"The assistant could not answer ({type(err).__name__}: {err}). "[:300]
                         + "Nothing was saved in this turn.")
        # The captured list starts with the earlier turns (message_history): count only this turn's answers.
        responses = [m for m in messages[earlier:] if isinstance(m, ModelResponse)]
        row = log_call(provider="anthropic", model=self.model_id,
                       input_tokens=sum(m.usage.input_tokens or 0 for m in responses),
                       output_tokens=sum(m.usage.output_tokens or 0 for m in responses),
                       seconds=time.perf_counter() - t0, tag="rules_assistant", extra={"requests": len(responses)})
        self.cost_usd = round(self.cost_usd + (row["cost_usd"] or 0.0), 6)
        self.requests += len(responses)
        self.turns.append({"person": text, "assistant": reply, "proposals": self.pending})
        return reply

    def scripted(self, messages: list[str]) -> None:
        """Scripted turns, for tests and demos: no question to the person, proposals saved as drafts only."""
        self.say(self.opening())
        for text in messages:
            self.say("")
            self.say(f"> {text}")
            self.say(self.turn(text, scripted=True))
            for wish in list(self.wishes):
                self.keep_wish(wish)
            for proposal in list(self.pending):
                self.show(proposal)
                if self.settle(proposal, "draft"):
                    self.say("Saved as a draft. Nobody was asked: this is a scripted run.")
        self.save()

    def talk(self) -> None:
        """The conversation at the terminal. An empty line, "quit" or the end of input stops it."""
        self.say(self.opening())
        while True:
            try:
                text = self.ask("> ").strip()
            except EOFError:
                break
            if text.lower() in ("", "q", "quit", "exit"):
                break
            self.say(self.turn(text))
            for wish in list(self.wishes):
                if self.agrees(wish):
                    self.keep_wish(wish)
            for proposal in list(self.pending):
                self.show(proposal)
                self.settle(proposal, self.choose(proposal))
        self.save()

    def save(self) -> None:
        """Keep the conversation (runs/rules/<stamp>/conversation.json). Its cost is in runs/usage.jsonl too."""
        if self.out_dir is None:
            return
        self.out_dir.mkdir(parents=True, exist_ok=True)
        turns = [{"person": t["person"], "assistant": t["assistant"],
                  "proposals": [{"id": p.get("saved_as") or p["rule"]["id"], "name": p["rule"]["name"],
                                 "matches": len(p["report"]["rules"][0]["matches"]),
                                 "decision": p.get("decision")} for p in t["proposals"]]} for t in self.turns]
        record = {"started": self.started, "rules_file": str(self.rules_path), "run": self.run_dir,
                  "index": self.index, "model": self.model_id, "opening": self.opening(), "turns": turns,
                  "saved_rules": self.saved_rules, "requests": self.requests, "cost_usd": self.cost_usd,
                  "messages": ModelMessagesTypeAdapter.dump_python(self.history, mode="json")}
        path = self.out_dir / "conversation.json"
        path.write_text(json.dumps(record, indent=1, default=str), encoding="utf-8")
        self.say(f"\nThe conversation is saved in {path}. Cost: ${self.cost_usd:.4f}.")


# --- the form: one rule, no model -----------------------------------------------------------------------
def _list(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


def form(session: Session) -> None:
    """Ask for the fields of one rule at the terminal, check it, test it, and ask what to do with it.
    No model is called. An empty answer leaves a field out."""
    names = site_names(session.site)
    ask = lambda prompt: session.ask(prompt).strip()  # noqa: E731
    name = ask("Name of the rule (\"Place: what is normal\"): ")
    then = ask(f"What it does ({', '.join(THEN)}): ").lower()
    cameras = _list(ask(f"Cameras, with commas ({', '.join(names['cameras'])}): "))
    areas = _list(ask(f"Areas, with commas ({', '.join(names['areas'])}): "))
    kinds = _list(ask(f"Kinds of alert, with commas ({', '.join(KNOWN_KINDS)}): "))
    days = [d.lower() for d in _list(ask(f"Days, with commas ({', '.join(DAYS)}; empty: every day): "))]
    time_from = ask("Window from (HH:MM; empty: no window): ") or None
    time_to = ask("Window to (HH:MM, or 24:00): ") or None
    roster = ask("Must the roster list the camera's area at that time? (y/n): ").lower() in ("y", "yes")
    doors = _list(ask(f"Badge at one of these doors, with commas ({', '.join(names['doors']) or 'none'}; empty: no badge): "))
    within = None
    if doors:
        answer = ask("In how many minutes before first seen? ")
        try:
            within = float(answer)
        except ValueError:
            within = answer  # the check says what is wrong with it
    person_check = ask(f"Perception's person check ({', '.join(PERSON_CHECKS)}; empty: any): ") or None
    look = priority = instruction = None
    if then == "explain":
        look = ask("A yes/no question about the video (empty: none): ") or None
    elif then == "priority":
        priority = ask("Priority (low, medium, high): ").lower() or None
    elif then == "instruction":
        instruction = ask("Words for the guard: ") or None
    words = ask("Words on the card" + ("" if then == "explain" else " (empty: none)") + ": ") or None

    result = session.propose(name=name, then=then, kinds=kinds, cameras=cameras, areas=areas, days=days,
                             time_from=time_from, time_to=time_to, roster=roster, badge_doors=doors,
                             badge_within_min=within, person_check=person_check, look=look, priority=priority,
                             instruction=instruction, words=words, source="user")
    if "refused" in result:
        session.say("This rule is refused:\n" + "\n".join(f"- {p}" for p in result["refused"]) + "\nNothing was saved.")
        return
    proposal = session.pending.pop()
    session.show(proposal)
    session.settle(proposal, session.choose(proposal))
