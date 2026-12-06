"""The three check cells of a strip and the rows of "What was checked" (brief, section 6).

Each check is {"label", "mark", "word", "note"}. The mark is one of four, and the strip and the panel always
show the same mark and word:

    found        a tick    the record or the video shows it
    nothing      a cross   it was checked and nothing was found
    not_checked  a ring    nobody looked
    none         a dash    there is nothing to check (no roster on this run, no door on this camera)

Everything comes from the alert's trace (what the agent's tools returned) or from the records a rule matched.
"""
from __future__ import annotations

import re
from datetime import datetime

from cctv_playground.wording import neutral

FOUND, NOTHING, NOT_CHECKED, NONE = "found", "nothing", "not_checked", "none"
VIDEO_TOOLS = ("ask_video", "second_look")
SEEN_WORDS = {"after_hours_vehicle": "Vehicle", "after_hours_person": "Person", "person_down": "Person",
              "fight": "Person", "unattended_object": "Object there"}
_CLIP_NAME = re.compile(r"_(\d{8})-(\d{6})_(\d{6})\.mp4$")
_TAIL = re.compile(r'[\s{}\[\]",]+$')


def check(label: str, mark: str, word: str, note: str) -> dict:
    return {"label": label, "mark": mark, "word": word, "note": note}


def clock(value) -> str | None:
    """HH:MM:SS from a site time as the tools take it: 13:58, 13:58:57 or an ISO timestamp."""
    text = str(value).strip().split("T")[-1][:8]
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(text, fmt).strftime("%H:%M:%S")
        except ValueError:
            continue
    return None


def tenths(seconds: float) -> str:
    """17.34 -> "17.3 s", 5.04 -> "5 s": how long the agent took."""
    text = f"{seconds:.1f}"
    return f"{text[:-2] if text.endswith('.0') else text} s"


def _steps(trace: list[dict] | None, *tools: str) -> list[dict]:
    return [s for s in trace or [] if s.get("ok") and s.get("tool") in tools and isinstance(s.get("result"), dict)]


def _sentence(text: str) -> str:
    """One recorded sentence, tidied at its end and with gender words replaced, as everywhere."""
    text = _TAIL.sub("", neutral(" ".join(str(text or "").split())))
    return text if not text or text[-1] in ".!?" else text + "."


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def roster_words(row: dict) -> str:
    return (f"{row.get('who', 'Entry')}, {row.get('role', '')}, {row.get('start')} to {row.get('end')}, "
            f"for {row.get('zones')}.")


def badge_words(row: dict) -> str:
    return (f"{row.get('door')}, {clock(row.get('time')) or row.get('time')}, {row.get('holder', 'unknown')}, "
            f"{str(row.get('result', '')).strip().lower()}.")


def _lists(row: dict, area: str) -> bool:
    return area.strip().lower() in [z.strip().lower() for z in str(row.get("zones", "")).split(";")]


# --- the video ----------------------------------------------------------------------------------------------
def video_of(trace: list[dict] | None, hint: bool, sent: bool = True) -> dict | None:
    """What the video check found: {"tool", "from", "to" (clock times or None), "text", "mark", "word"}.
    None when no video check succeeded. For an object hint the word follows the agent's verdict: it may dismiss
    a hint only when the object is gone or its owner is back, so a hint sent to the guard is an object still
    there (`sent`), and a hint it did not confirm is an object gone."""
    steps = _steps(trace, *VIDEO_TOOLS)
    if not steps:
        return None
    step = steps[-1] if hint else steps[0]
    result, tool = step["result"], step["tool"]
    events = [e for e in result.get("events") or [] if isinstance(e, dict)]
    if hint:
        objects = [e for e in events if e.get("event_type") == "unattended_object"]
        chosen = next((e for e in objects if bool(e.get("real")) == sent), objects[0] if objects else None)
        mark, word = (FOUND, "Object there") if sent else (NOTHING, "Object gone")
    else:
        chosen = next((e for e in events if e.get("real")), None)
        if chosen:
            mark, word = FOUND, SEEN_WORDS.get(chosen.get("event_type"), "Something seen")
        else:
            mark, word = NOTHING, "Nothing seen"
    if chosen is None and events:
        chosen = events[0]
    if tool == "second_look":
        start, end = clock(result.get("start")), clock(result.get("end"))
    else:
        name = _CLIP_NAME.search(str(step.get("args", {}).get("clip_path", "")))
        start = clock(f"{name[2][:2]}:{name[2][2:4]}:{name[2][4:]}") if name else None
        end = clock(f"{name[3][:2]}:{name[3][2:4]}:{name[3][4:]}") if name else None
    return {"tool": tool, "from": start, "to": end, "text": _sentence(chosen.get("reason") if chosen else ""),
            "mark": mark, "word": word}


def _video_check(video: dict | None, not_checked: str) -> dict:
    if video is None:
        return check("Video", NOT_CHECKED, "Not checked", not_checked)
    lead = "Second look at the clip" if video["tool"] == "second_look" else "The agent asked the clip"
    window = f", {video['from']} to {video['to']}" if video["from"] and video["to"] else ""
    said = _lower_first(video["text"]) if video["text"] else "nothing was described."
    return check("Video", video["mark"], video["word"], f"{lead}{window}: {said}")


# --- what the agent read ------------------------------------------------------------------------------------
def agent_checks(trace: list[dict] | None, area: str, doors: list[str], has_records: bool, *, hint: bool,
                 shown_first: bool, sent: bool = True) -> tuple[list[dict], dict | None]:
    """The Roster, Badge log and Video checks of an alert the agent looked at, and its video finding."""
    if not has_records:
        roster = check("Roster", NONE, "No roster", "Nothing to check: this run has no site records.")
    else:
        asked = _steps(trace, "roster")
        rows = [r for s in asked for r in s["result"].get("rows") or [] if _lists(r, area)]
        if not asked:
            roster = check("Roster", NOT_CHECKED, "Not checked", "The agent did not read the roster.")
        elif rows:
            roster = check("Roster", FOUND, "Listed", roster_words(rows[0]))
        else:
            times = list(dict.fromkeys(t for t in (clock(s.get("args", {}).get("at")) for s in asked) if t))
            when = f" at {' or at '.join(times)}" if times else ""
            roster = check("Roster", NOTHING, "No entry", f"Nobody is listed for the {area}{when}.")

    if not doors:
        badge = check("Badge log", NONE, "No door", "Nothing to check: this camera has no door.")
    else:
        asked = _steps(trace, "access_log")
        rows = [r for s in asked for r in s["result"].get("rows") or []
                if str(r.get("result", "")).strip().lower() == "granted"]
        if not asked:
            badge = check("Badge log", NOT_CHECKED, "Not checked", "The agent did not read the badge log.")
        elif rows:
            badge = check("Badge log", FOUND, str(rows[0].get("badge") or "Badge"), badge_words(rows[0]))
        else:
            args = asked[0].get("args", {})
            start, end = clock(args.get("start")), clock(asked[-1].get("args", {}).get("end"))
            window = f" from {start} to {end}" if start and end else ""
            badge = check("Badge log", NOTHING, "No badge", f"{args.get('door') or 'Any door'}: no badge{window}.")

    video = video_of(trace, hint, sent)
    again = " again" if shown_first else ""
    return [roster, badge, _video_check(video, f"The agent did not look at the clip{again}.")], video


# --- what a rule read ---------------------------------------------------------------------------------------
def rule_reads(rule: dict) -> str:
    """The records an explain rule reads, in words: "the roster", "the time and the badge log"."""
    evidence = rule.get("evidence") or {}
    parts = (["the time"] if rule.get("when") else []) + (["the roster"] if evidence.get("roster") else []) \
        + (["the badge log"] if evidence.get("badge") else []) \
        + (["the camera's person check"] if evidence.get("person_check") else [])
    return ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1] if parts else "no record"


def rule_checks(rule: dict, evidence: dict, doors: list[str]) -> tuple[list[dict], list[dict]]:
    """The checks of an alert that a rule explained: what the rule read, and its own rows (time, person check)."""
    rid = rule["id"]
    extra = []
    if evidence.get("when"):
        said = evidence["when"]
        extra.append(check("Time", FOUND, "In the window", said[:1].upper() + said[1:] + "."))
    if evidence.get("person_check"):
        word = str(evidence["person_check"]).replace("_", " ").capitalize()
        extra.append(check("Camera's person check", FOUND, word, f"Rule {rid} asks for this label."))
    if evidence.get("roster"):
        roster = check("Roster", FOUND, "Listed", roster_words(evidence["roster"]))
    else:
        roster = check("Roster", NOT_CHECKED, "Not checked", f"Rule {rid} does not read the roster.")
    if evidence.get("badge"):
        row = evidence["badge"]
        badge = check("Badge log", FOUND, str(row.get("badge") or "Badge"), badge_words(row))
    elif not doors:
        badge = check("Badge log", NONE, "No door", "Nothing to check: this camera has no door.")
    else:
        badge = check("Badge log", NOT_CHECKED, "Not checked", f"Rule {rid} does not read the badge log.")
    video = check("Video", NOT_CHECKED, "Not checked", "No rule and no agent looked at the clip.")
    return [roster, badge, video], extra


def always_alert_checks(rule_id: str, doors: list[str], has_records: bool) -> list[dict]:
    """An alert a rule sent to the guard at once: nothing was read first."""
    note = f"Rule {rule_id} sent this alert to the guard at once, before any check."
    roster = check("Roster", NOT_CHECKED, "Not checked", note) if has_records else \
        check("Roster", NONE, "No roster", "Nothing to check: this run has no site records.")
    badge = check("Badge log", NOT_CHECKED, "Not checked", note) if doors else \
        check("Badge log", NONE, "No door", "Nothing to check: this camera has no door.")
    return [roster, badge, check("Video", NOT_CHECKED, "Not checked", note)]
