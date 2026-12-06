"""The report of a card: its facts, the optional draft of its text, and the final markdown (step 6).

- facts: read from the session's copy of the run folder with report_writer.collect_facts, laid out as
  context/report_template.md. No model is involved.
- draft: the one paid call, behind confirm_paid in the route. It runs report_writer.write_report on the copy
  through a writer that keeps what the model returned, and stores the draft and the checker's flags.
- final: at a close as a real incident, the stored draft is rendered again with the decision and the action.
  No second call.

The recorded run folder is never written, and no answer holds a path or the key.
"""
from __future__ import annotations

import json
import os

from agentlab import audit, report_writer
from cctv_playground.alerts import AlertStore
from cctv_playground.linking import title as kind_title

from .errors import Refused
from .session import Session

COST = "about 1 cent"
CHECKS_OK = "All times and cameras match the evidence."
NOT_DRAFTED = "The report text was not drafted."
NO_NOTE = "No note."
NO_CHECK ="Nothing was checked before the alert was shown."
DECIDED = {"approve": "A real incident, closed by {by}", "dismiss": "A false alarm, closed by {by}",
           "confirm": "Explanation confirmed by {by}", "reopen": "Not right, treated as an alert by {by}"}


def _card_of(session: Session, card_id: str) -> tuple[dict, dict]:
    """The card and its own alert (the alert whose id is the card id)."""
    if not session.started:
        raise Refused("Start the shift first.", 409)
    for card in session.model()["cards"]:
        if card["id"] == card_id:
            alert = next((a for a in card["alerts"] if a["id"] == card_id), None)
            if alert:
                return card, alert
    raise Refused(f"There is no card {card_id} in this run.", 404)


def _on_screen(session: Session, card_id: str) -> None:
    from . import actions  # here, not at the top: actions and this module both hang on the session
    actions.require_on_screen(session, card_id)


def _clock(session: Session, seconds: int) -> str:
    return session.run.iso(seconds)[11:19]


def _verdict(facts: dict, alert: dict, session: Session) -> str:
    if facts["verdict"] == "escalate":
        return "Sent to the guard"
    stored = next((a for a in AlertStore(session.copy).all() if a["id"] == alert["id"]), {})
    if stored.get("explained_by") == "rule" and stored.get("rule_id"):
        return f"Explained by rule {stored['rule_id']}"
    return "Not confirmed by the agent" if alert["hint"] else "Explained by the agent"


def _timeline(session: Session, card_id: str, alert: dict) -> list[list[str]]:
    rows = [(alert["first_seen"], "Camera first saw it.")]
    if alert["hint"]:
        rows += [(alert["detected_at"], "Sent to the agent."), (alert["resolved_at"], "Shown to the guard.")]
    else:
        rows.append((alert["detected_at"], "Shown to the guard."))
        if alert["path"] == "agent":
            rows.append((alert["resolved_at"], "The agent's result came in."))
    out = [[_clock(session, at), what] for at, what in rows]
    for e in session.events():
        if e.get("card") != card_id:
            continue
        when, by = e["replay_time"][11:19], e.get("by") or ""
        if e["type"] == "acknowledged":
            out.append([when, f"Acknowledged by {by}."])
        elif e["type"] == "reopened":
            out.append([when, f"Not right: treated as an alert by {by}. Reason: {e.get('reason', '')}."])
        elif e["type"] == "closed":
            note = (e.get("note") or "").strip().rstrip(".")
            out.append([when, f"Closed by {by}: {e.get('reason', '')}" + (f" ({note})." if note else ".")])
    return sorted(out, key=lambda row: row[0])        # a stable sort: a tie keeps the order above


def _guards_note(session: Session, card_id: str) -> str | None:
    """None until the card is closed; then the note of its latest closed line, or "No note." when it had none."""
    closed = [e for e in session.events() if e["type"] == "closed" and e.get("card") == card_id]
    if not closed:
        return None
    return (closed[-1].get("note") or "").strip() or NO_NOTE


def _context(alert: dict) -> list[str]:
    said = []
    for check in alert["checks"]:
        if check["mark"] not in ("found", "nothing"):
            continue
        note = check["note"]
        said.append(note.split(": ", 1)[0] + "." if check["label"] == "Video" else note)
    return said or [NO_CHECK]


def _stored(session: Session, card_id: str) -> dict | None:
    path = session.folder / "drafts" / f"{card_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and "draft" in data else None


def _answer(draft: dict, flags: list[str]) -> dict:
    return {**{k: draft[k] for k in ("title", "summary", "timeline", "context_checked", "open_points")},
            "flags": flags, "checks": " ".join(flags) if flags else CHECKS_OK}


def facts(session: Session, card_id: str) -> dict:
    """The facts of the card's own alert, as the template lays them out."""
    _card, alert = _card_of(session, card_id)
    _on_screen(session, card_id)
    found = report_writer.collect_facts(session.copy, card_id)
    decision = found["decision"]
    decided = DECIDED[decision["decision"]].format(by=decision["reviewer"]) if decision else None
    stored = _stored(session, card_id)
    return {
        "card": card_id,
        "title": f"Incident report {card_id}: {kind_title([found['kind']])}",
        "fields": [["Incident id", found["candidate_id"]], ["Site", found["site"] or session.run.config.name],
                   ["Camera and zone", f"{found['camera']}, {found['zone']}"],
                   ["Event type", kind_title([found["kind"]])], ["First seen (site time)", found["first_seen"]],
                   ["Priority", found["priority"].capitalize()],
                   ["Agent verdict", _verdict(found, alert, session)], ["Decision", decided],
                   ["Guard's note", _guards_note(session, card_id)]],
        "timeline": _timeline(session, card_id, alert),
        "context_checked": _context(alert),
        "action": found["action"],
        "draft": _answer(stored["draft"], stored.get("flags") or []) if stored else None,
        "reviewed_by": session.on_shift,
    }


# ---- the draft: the one paid call -------------------------------------------------------------------------

class _Keeper:
    """Wraps the writer and keeps what the model returned, so that the draft can be stored."""

    def __init__(self, inner):
        self.inner, self.output = inner, None

    def run_sync(self, *args, **kwargs):
        result = self.inner.run_sync(*args, **kwargs)
        self.output = result.output
        return result


def _load_key(session: Session, failed: str = NOT_DRAFTED) -> None:
    """As report.py does: the key of the root's .env, with stray whitespace cut. Only when a paid call is asked for;
    `failed` is the sentence that opens the refusal when there is no key."""
    from dotenv import load_dotenv

    load_dotenv(session.settings.root / ".env", override=True)
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise Refused(f"{failed} Set ANTHROPIC_API_KEY in .env first.", 400)
    os.environ["ANTHROPIC_API_KEY"] = key


def _reason(err: Exception, session: Session) -> str:
    """The error's type and message, with no path and no key, cut to 200 characters."""
    return tidy(f"{type(err).__name__}: {err}", session)


def tidy(text: str, session: Session) -> str:
    """Words that may be shown: no path, no key, cut to 200 characters, ending in a full stop."""
    private = [str(session.settings.root), str(session.settings.data_dir), os.environ.get("ANTHROPIC_API_KEY", "")]
    for secret in filter(None, private):
        text = text.replace(secret, "")
    text = " ".join(w for w in text.split() if "/" not in w and "\\" not in w)[:200].strip()
    return text if not text or text[-1] in ".!?" else text + "."


def draft(session: Session, card_id: str, writer=None) -> dict:
    """Draft the report text with one model call, check it against the facts, store it and log it."""
    _card, _alert = _card_of(session, card_id)
    _on_screen(session, card_id)
    if report_writer.collect_facts(session.copy, card_id)["verdict"] != "escalate":
        raise Refused("A report is drafted only for a real incident.", 409)
    if writer is None:
        _load_key(session)
        writer = report_writer.build_writer()
    keeper = _Keeper(writer)
    # The model writes outside the session's lock: it takes seconds, and the rest of the screen goes on meanwhile.
    try:
        report_writer.write_report(session.copy, card_id, writer=keeper, force=True)
        if keeper.output is None:
            raise RuntimeError("The model returned no text.")
        entry = [e for e in audit.read(session.copy) if e["type"] == "report" and e["alert_id"] == card_id][-1]
        kept = {"draft": keeper.output.model_dump(), "flags": list(entry["flags"])}
    except Exception as err:  # noqa: BLE001 - the provider's error is the reason; it is cut and cleaned
        raise Refused(f"{NOT_DRAFTED} {_reason(err, session)}".rstrip(), 502) from None
    with session._lock:
        folder = session.folder / "drafts"
        folder.mkdir(exist_ok=True)
        (folder / f"{card_id}.json").write_text(json.dumps(kept), encoding="utf-8")
        session.append("report_drafted", session.front, card=card_id, flags=len(kept["flags"]))
    return _answer(kept["draft"], kept["flags"])


def final(session: Session, card_id: str) -> str | None:
    """The report with the decision and the action, from the stored draft. No model call."""
    stored = _stored(session, card_id)
    if stored is None:
        return None
    _card_of(session, card_id)
    text = report_writer.render_markdown(report_writer.collect_facts(session.copy, card_id),
                                         report_writer.ReportDraft(**stored["draft"]), stored.get("flags") or [], None)
    folder = session.folder / "reports"
    folder.mkdir(exist_ok=True)
    (folder / f"{card_id}.md").write_text(text, encoding="utf-8")
    return text
