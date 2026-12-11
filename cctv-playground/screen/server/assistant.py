"""The rules assistant's conversation on the guard screen (step 11).

One Desk keeps one conversation with the assistant (agentlab.rules_assistant.Session) for one screen session. The
assistant is a model, so a turn is the one paid call of the rules: about half a cent for a conversation. The route
asks for confirm_paid first, and a server started with --no-model refuses before a key is loaded.

The assistant only proposes. A proposal is checked and tested in code, and it is shown here as a draft. Nothing in
this module writes the rule file or a session line: a person's press on "Use this draft" saves it, through the
routes of step 10, and a wish is noted through POST /api/rules/wish.
"""
from __future__ import annotations

import json
import threading

from agentlab import rules_assistant

from . import report, working
from .config import Settings
from .errors import Refused
from .session import Session

COST = "about half a cent for a conversation"
NOT_ANSWERED = "The assistant did not answer."
BAD_TEXT = "Write what is normal on this site, in up to 2000 characters."
LONGEST = 2000
FAILED = "The assistant could not answer ("          # how rules_assistant.Session.turn words a failed turn


class Desk:
    """One conversation with the rules assistant, kept for one screen session.

    `model` is a pydantic-ai model for tests (a FunctionModel). With None the key is loaded at the moment of a
    turn, as report.py does, and the real model answers."""

    def __init__(self, session: Session, model=None):
        run, settings = session.run, session.settings
        working.load(settings, run)                  # the working copy exists and is a rule file; else a plain refusal
        config = run.config
        if run.records is None or config.site_profile is None:
            raise Refused(working.OFF, 409)
        self.session, self.model = session, model
        self.said: list[str] = []
        self._lock = threading.Lock()

        def ask(_prompt: str) -> str:                # nobody can answer a question here: the screen asks in its own way
            raise EOFError

        self.inner = rules_assistant.Session(
            rules_path=working.path(settings, run), run_dir=config.folder, index=config.index,
            profile_path=config.site_profile, out_dir=None, say=self.said.append, ask=ask)
        self.inner.site, self.inner.records = run.site, run.records     # the screen's own site has the roster's path

    # ---- one turn ---------------------------------------------------------------------------------------
    def turn(self, text: str) -> dict:
        words = text.strip() if isinstance(text, str) else ""
        if not words or len(words) > LONGEST:
            raise Refused(BAD_TEXT)
        session, inner = self.session, self.inner
        with self._lock:
            if self.model is None:
                report._load_key(session, NOT_ANSWERED)
            # the assistant reads the rules as they are now: a draft the person saved since is not proposed again
            inner.data = working.load(session.settings, session.run)
            count = len(inner.turns)
            if self.model is not None:
                with inner.agent.override(model=self.model):
                    reply = inner.turn(words)
            else:
                reply = inner.turn(words)
            if reply.startswith(FAILED):
                del inner.turns[count:]              # a failed turn is not part of the conversation
                raise Refused(f"{NOT_ANSWERED} {self._reason(reply)}".rstrip(), 502)
            return self._answer(reply)

    def _reason(self, reply: str) -> str:
        """The failure the turn put in its reply, with no path and no key."""
        cause = reply[len(FAILED):]
        cause = cause[:cause.rindex(")")] if ")" in cause else cause
        return report.tidy(cause, self.session)

    def _answer(self, reply: str) -> dict:
        inner, run = self.inner, self.session.run
        proposals = []
        for pending in inner.pending:
            rule = pending["rule"]
            proposals.append({"rule": rule, "plain": working.plain(rule),
                              **working.proposal_test(run, rule, pending["report"])})
        return {"reply": reply, "proposals": proposals, "wishes": list(inner.wishes),
                "cost_usd": inner.cost_usd, "requests": inner.requests,
                "turns": [{"person": t["person"], "assistant": t["assistant"]} for t in inner.turns]}


# ---- the recorded example --------------------------------------------------------------------------------------
def example(settings: Settings) -> dict:
    """The recorded conversation of settings.assistant_example, with the two turns and what they cost. It calls
    nothing. A file that is missing or is not a conversation gives no turns."""
    try:
        data = json.loads(settings.assistant_example.read_text(encoding="utf-8"))
        turns = [{"person": str(t["person"]), "assistant": str(t["assistant"])} for t in data["turns"]]
    except (OSError, ValueError, KeyError, TypeError):
        return {"turns": []}
    return {"started": data.get("started"), "model": data.get("model"), "requests": data.get("requests"),
            "cost_usd": data.get("cost_usd"), "turns": turns}
