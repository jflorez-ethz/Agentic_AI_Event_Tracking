"""Site rules (design 2026-12-04-site-rules): what is normal on this site, as data that code applies.

One YAML file per site. A rule is about a place, a time and records that code can check, never about who a
person is. A rule may do one of four things (`then`):

    explain        the alert is marked as explained, with the rule and its records cited (closed-zone kinds only)
    always_alert   the alert goes to the guard at once and cannot be explained by a rule or the agent
    priority       sets the priority of an alert sent to the guard (never below the floor of an urgent kind)
    instruction    adds words for the guard to the card

Every rule is checked here, in code, when a file is loaded and when a rule is proposed. A rule that fails is
refused with a plain reason. A fall, a fight and an unattended object can never be explained by a rule.

Nothing in this module calls a model or reads a video.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from .linking import CARD_TITLES, title
from .perception import is_hint
from .routes import PRIORITY_FLOOR, RANK
from .site import Site
from .wording import GENDER_AGE_WORDS, neutral

THEN = ("explain", "always_alert", "priority", "instruction")
STATUS = ("draft", "active", "off")
SOURCES = ("starter", "user", "assistant")
EXPLAINABLE = ("after_hours_person", "after_hours_activity")  # the only kinds an explain rule may name
KNOWN_KINDS = ("after_hours_person", "after_hours_activity", "person_down", "fight", "unattended_object")
FLOORS = dict(PRIORITY_FLOOR)  # person_down and fight: high; unattended_object: medium
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PERSON_CHECKS = ("confirmed", "not_confirmed", "unverified")
MAX_WITHIN_MIN = 240
WISH_NEEDS = ("perception", "zones")

RULE_KEYS = ("id", "name", "status", "then", "cameras", "areas", "kinds", "when", "evidence", "look", "priority",
             "instruction", "words", "source")
WHEN_KEYS = ("days", "from", "to")
EVIDENCE_KEYS = ("roster", "badge", "person_check")
BADGE_KEYS = ("doors", "within_min")
FILE_KEYS = ("version", "site", "rules", "wishes")
SCREENED = ("name", "words", "look", "instruction")  # the free texts of a rule

LOCKED = "A fall, a fight and an unattended object can never be explained by a rule."
NO_TRAITS = "A rule is about a place, a time and records, never about who a person is."

_ID = re.compile(r"R-\d{3,}")
_CLOCK = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")
_NOT_PLAIN = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")  # line breaks and control characters


class _Loader(yaml.SafeLoader):
    """YAML as a person writes it: an unquoted 13:00 stays the text "13:00". (YAML 1.1 reads it as the number
    780, in base 60, which nobody means and which could not be told apart from a bare 780.)"""


_INT, _FLOAT = "tag:yaml.org,2002:int", "tag:yaml.org,2002:float"
_Loader.yaml_implicit_resolvers = {first: [(tag, pattern) for tag, pattern in found if tag not in (_INT, _FLOAT)]
                                   for first, found in yaml.SafeLoader.yaml_implicit_resolvers.items()}
_Loader.add_implicit_resolver(_INT, re.compile(r"^[-+]?(?:0|[1-9][0-9_]*)$"), list("-+0123456789"))
_Loader.add_implicit_resolver(_FLOAT, re.compile(r"^[-+]?[0-9][0-9_]*\.[0-9_]*(?:[eE][-+]?[0-9]+)?$"),
                              list("-+0123456789"))

# The trait screen: a word list, weak by nature. It will miss paraphrases; a person approves every rule.
TRAIT_WORDS: dict[str, tuple[str, ...]] = {
    "gender": tuple(w for w in GENDER_AGE_WORDS if w not in (
        "elderly", "young", "teenager", "teenagers", "child", "children", "kid", "kids")) + ("gender", "transgender"),
    "age": ("elderly", "young", "youth", "youths", "teenager", "teenagers", "teen", "teens", "child", "children",
            "kid", "kids", "toddler", "toddlers", "baby", "babies", "minors", "seniors", "pensioner", "pensioners"),
    "skin colour": ("skin", "skinned", "complexion", "race", "racial"),
    "origin": ("ethnic", "ethnicity", "nationality", "foreign", "foreigner", "foreigners", "immigrant", "immigrants",
               "migrant", "migrants", "refugee", "refugees", "asian", "african", "arab", "arabs", "hispanic", "latino",
               "latina", "caucasian"),
    "religion": ("religion", "religious", "muslim", "muslims", "islam", "islamic", "christian", "christians",
                 "jewish", "jew", "jews", "hindu", "hindus", "sikh", "sikhs", "buddhist", "buddhists", "catholic",
                 "catholics", "hijab", "headscarf", "turban", "kippah", "burqa", "niqab"),
    "disability": ("disabled", "disability", "handicap", "handicapped", "wheelchair", "crutches", "blind", "deaf",
                   "limp", "limping", "autistic"),
}
# A colour alone is allowed (a vehicle has a colour). A colour next to a word for a person is not.
_COLOUR_PERSON = re.compile(
    r"\b(?:black|white|brown|dark|pale|coloured|colored)\s+(?:person|persons|people|individual|individuals|visitor|"
    r"visitors|guest|guests|worker|workers|staff|driver|drivers|pedestrian|pedestrians)\b", re.I)
_SITE_PHRASES = re.compile(r"\bblind spots?\b", re.I)  # ordinary camera words that hold a listed word
_TRAITS = [(group, re.compile(rf"\b(?:{'|'.join(map(re.escape, words))})\b", re.I))
           for group, words in TRAIT_WORDS.items()]

KIND_WORDS = {kind: title[0].lower() + title[1:] for kind, title in CARD_TITLES.items()}
DAY_WORDS = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday",
             "sat": "Saturday", "sun": "Sunday"}


def trait_words(text: str, site_names: tuple[str, ...] | list[str] = ()) -> list[tuple[str, str]]:
    """The words of a text that name a personal trait, as (word, group), in the order they appear.
    site_names: the site's own areas, doors and cameras. Naming a place ("Children's ward") names no person,
    so these are taken out of the text before it is screened."""
    text = _SITE_PHRASES.sub(" ", str(text))
    for name in sorted((n for n in site_names if n and n.strip()), key=len, reverse=True):
        text = re.sub(re.escape(name.strip()), " ", text, flags=re.I)
    found = [(m.start(), m[0].lower(), group) for group, pattern in _TRAITS for m in pattern.finditer(text)]
    found += [(m.start(), m[0].lower(), "skin colour") for m in _COLOUR_PERSON.finditer(text)]
    return list(dict.fromkeys((word, group) for _, word, group in sorted(found)))


# --- reading the parts of a rule ----------------------------------------------------------------------
def _text(value) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _status(value) -> str | None:
    """draft, active or off. Unquoted, YAML reads `off` as false: that is read as off."""
    if value is False:
        return "off"
    return value if isinstance(value, str) and value in STATUS else None


def _clock(value, end: bool = False) -> str | None:
    """HH:MM, or None. `24:00` is allowed as an end. A bare number is never a time."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if _CLOCK.fullmatch(value) or (end and value == "24:00") else None


def _find(name, known: list[str]) -> str | None:
    """The site's own spelling of a name, matched ignoring case and spaces at the ends."""
    if not isinstance(name, str):
        return None
    return next((k for k in known if k.lower() == name.strip().lower()), None)


def site_names(site: Site) -> dict[str, list[str]]:
    """What a rule may name on this site: its cameras, its areas and its doors."""
    return {"cameras": [c.id for c in site.cameras],
            "areas": list(dict.fromkeys(c.zone for c in site.cameras if c.zone)),
            "doors": list(dict.fromkeys(d for c in site.cameras for d in c.doors))}


def _unknown(part: dict, keys: tuple[str, ...], where: str = "") -> list[str]:
    return [f"Unknown field '{k}'{where}. Known fields: {', '.join(keys)}." for k in part if k not in keys]


# --- the checks of design section 2 ---------------------------------------------------------------------
def check_rule(rule, site: Site) -> list[str]:
    """Why this rule is refused, in plain words; [] when it is allowed. The id's uniqueness is checked by the
    file (load_rules), because one rule cannot know the others."""
    if not isinstance(rule, dict):
        return ["A rule must be a set of fields."]
    names = site_names(site)
    out = _unknown(rule, RULE_KEYS)

    # 6. form
    rid = rule.get("id")
    if rid in (None, ""):
        out.append("The rule needs an id, such as R-001.")
    elif not isinstance(rid, str) or not _ID.fullmatch(rid):
        out.append(f"The id '{rid}' is not of the form R-001.")
    if not _text(rule.get("name")):
        out.append("The rule needs a name.")
    if _status(rule.get("status", "draft")) is None:
        out.append(f"status must be draft, active or off, not '{rule.get('status')}'.")
    then = rule.get("then")
    if then not in THEN:
        out.append("then must be explain, always_alert, priority or instruction"
                   + (f", not '{then}'." if then is not None else "."))
    if rule.get("source", "user") not in SOURCES:
        out.append(f"source must be starter, user or assistant, not '{rule.get('source')}'.")

    # 4. known names
    lists = {}
    for key in ("cameras", "areas", "kinds"):
        value = rule.get(key)
        if value is not None and not isinstance(value, list):
            out.append(f"{key} must be a list.")
            value = []
        lists[key] = value or []
    for cam in lists["cameras"]:
        if _find(cam, names["cameras"]) is None:
            out.append(f"Unknown camera '{cam}'. Cameras on this site: {', '.join(names['cameras'])}.")
    for area in lists["areas"]:
        if _find(area, names["areas"]) is None:
            out.append(f"Unknown area '{area}'. Areas on this site: {', '.join(names['areas'])}.")
    for kind in lists["kinds"]:
        if kind not in KNOWN_KINDS:
            out.append(f"Unknown kind '{kind}'. Known kinds: {', '.join(KNOWN_KINDS)}.")
    if not lists["cameras"] and not lists["areas"] and "cameras must be a list." not in out:
        out.append("The rule needs at least one camera or area.")
    if not lists["kinds"] and "kinds must be a list." not in out:
        out.append("The rule needs at least one kind.")

    when, evidence = rule.get("when"), rule.get("evidence")
    has_window = _check_when(when, out)
    has_roster, has_badge = _check_evidence(evidence, names, out)

    # what each `then` needs, and what belongs to another one
    if rule.get("look") is not None and then != "explain":
        out.append("look is only used by an explain rule.")
    if then == "priority":
        priority = rule.get("priority")
        if priority is None:
            out.append("A priority rule needs priority: low, medium or high.")
        elif priority not in RANK:
            out.append(f"priority must be low, medium or high, not '{priority}'.")
        else:  # 3. floors
            for kind in lists["kinds"]:
                floor = FLOORS.get(kind)
                if floor and RANK[priority] < RANK[floor]:
                    out.append(f"A priority rule cannot put {kind} below {floor}.")
    elif rule.get("priority") is not None:
        out.append("priority is only used by a priority rule.")
    if then == "instruction":
        if not _text(rule.get("instruction")):
            out.append("An instruction rule needs instruction: the words for the guard.")
    elif rule.get("instruction") is not None:
        out.append("instruction is only used by an instruction rule.")

    if then == "explain":
        locked = [k for k in lists["kinds"] if k in KNOWN_KINDS and k not in EXPLAINABLE]
        if locked:  # 1. locked kinds
            out.append(f"{LOCKED} An explain rule may only name {' and '.join(EXPLAINABLE)} "
                       f"(not {', '.join(locked)}).")
        if not (has_window or has_roster or has_badge):  # 2. anchor
            out.append("An explain rule needs a time window, a roster entry or a badge. "
                       "A video question or a person check alone is not enough.")
        if not _text(rule.get("words")):
            out.append("An explain rule needs words: the sentence shown on the card.")

    # 5. no personal traits
    for field in SCREENED:
        value = rule.get(field)
        if value is not None and not isinstance(value, str):
            out.append(f"{field} must be text.")
            continue
        if _NOT_PLAIN.search(value or ""):
            out.append(f"{field} must be one line of plain text: no line breaks and no control characters.")
        found = trait_words(value or "", names["cameras"] + names["areas"] + names["doors"])
        if found:
            listed = "; ".join(f'"{word}": {group}' for word, group in found)
            out.append(f"{field} mentions a personal trait ({listed}). {NO_TRAITS}")
    return out


def _check_when(when, out: list[str]) -> bool:
    """Adds the problems of `when`; returns whether the rule has a time window."""
    if when is None:
        return False
    if not isinstance(when, dict):
        out.append("when must hold from and to, as HH:MM, and optional days.")
        return False
    out += _unknown(when, WHEN_KEYS, " in when")
    start, end = when.get("from"), when.get("to")
    if start is None or end is None:
        out.append("when needs both from and to, as HH:MM.")
    else:
        for value, is_end in ((start, False), (end, True)):
            if _clock(value, is_end) is None:
                out.append(f"'{value}' is not a time (HH:MM).")
        if _clock(start) and _clock(start) == _clock(end, True):
            out.append("from and to are the same time. Use 00:00 to 24:00 for the whole day.")
    days = when.get("days") or []
    if not isinstance(days, list):
        out.append("days must be a list.")
        days = []
    for day in days:
        if not isinstance(day, str) or day.strip().lower() not in DAYS:
            out.append(f"Unknown day '{day}'. Days: {', '.join(DAYS)}.")
    return True


def _check_evidence(evidence, names: dict, out: list[str]) -> tuple[bool, bool]:
    """Adds the problems of `evidence`; returns whether the rule asks for a roster entry and for a badge."""
    if evidence is None:
        return False, False
    if not isinstance(evidence, dict):
        out.append("evidence must hold roster, badge or person_check.")
        return False, False
    out += _unknown(evidence, EVIDENCE_KEYS, " in evidence")
    roster = evidence.get("roster")
    if roster is not None and not isinstance(roster, bool):
        out.append("roster must be true or false.")
    badge = evidence.get("badge")
    if badge is not None:
        if not isinstance(badge, dict):
            out.append("badge must hold doors and within_min.")
        else:
            out += _unknown(badge, BADGE_KEYS, " in badge")
            doors = badge.get("doors")
            if not isinstance(doors, list) or not doors:
                out.append("badge needs at least one door.")
                doors = []
            for door in doors:
                if _find(door, names["doors"]) is None:
                    out.append(f"Unknown door '{door}'. Doors on this site: {', '.join(names['doors'])}.")
            within = badge.get("within_min")
            if isinstance(within, bool) or not isinstance(within, (int, float)) or not 1 <= within <= MAX_WITHIN_MIN:
                out.append(f"within_min must be a number from 1 to {MAX_WITHIN_MIN}.")
    check = evidence.get("person_check")
    if check is not None and check not in PERSON_CHECKS:
        out.append(f"person_check must be {', '.join(PERSON_CHECKS[:-1])} or {PERSON_CHECKS[-1]}, not '{check}'.")
    return roster is True, isinstance(badge, dict)


def normalise(rule: dict, site: Site | None = None) -> dict:
    """A checked rule with every key present and its defaults filled. With the site, cameras, areas and doors
    take the site's own spelling."""
    names = site_names(site) if site is not None else None

    def spelt(values, kind: str) -> list[str]:
        values = [v for v in values or [] if isinstance(v, str)]
        return [(_find(v, names[kind]) or v.strip()) if names else v.strip() for v in values]

    when = rule.get("when")
    if isinstance(when, dict):
        when = {"days": [d.strip().lower() for d in when.get("days") or []],
                "from": _clock(when.get("from")), "to": _clock(when.get("to"), True)}
    evidence = rule.get("evidence") or {}
    badge = evidence.get("badge")
    if isinstance(badge, dict):
        badge = {"doors": spelt(badge.get("doors"), "doors"), "within_min": badge.get("within_min")}
    return {
        "id": rule.get("id"), "name": _text(rule.get("name")), "status": _status(rule.get("status", "draft")),
        "then": rule.get("then"), "cameras": spelt(rule.get("cameras"), "cameras"),
        "areas": spelt(rule.get("areas"), "areas"), "kinds": list(rule.get("kinds") or []),
        "when": when if isinstance(when, dict) else None,
        "evidence": {"roster": evidence.get("roster") is True, "badge": badge if isinstance(badge, dict) else None,
                     "person_check": evidence.get("person_check")},
        "look": _text(rule.get("look")), "priority": rule.get("priority"),
        "instruction": _text(rule.get("instruction")), "words": _text(rule.get("words")),
        "source": rule.get("source", "user"),
    }


# --- the file -------------------------------------------------------------------------------------------
def empty_rules(site: Site) -> dict:
    return {"version": 1, "site": site.name, "rules": [], "wishes": []}


def check_file(data, site: Site) -> list[str]:
    """Every reason a rule file is refused, each with the rule it is about; [] when the file is allowed."""
    if not isinstance(data, dict):
        return ["It is not a rule file: it must hold version, site, rules and wishes."]
    out = _unknown(data, FILE_KEYS)
    if data.get("version") != 1:
        out.append("version must be 1.")
    if data.get("site") not in (None, site.name):
        out.append(f"The file is for the site '{data.get('site')}', not '{site.name}'.")
    rules = data.get("rules") or []
    if not isinstance(rules, list):
        out.append("rules must be a list.")
        rules = []
    seen: set[str] = set()
    twice: set[str] = set()
    for n, rule in enumerate(rules, start=1):
        rid = rule.get("id") if isinstance(rule, dict) else None
        label = rid if isinstance(rid, str) and rid else f"rule {n}"
        out += [f"{label}: {reason}" for reason in check_rule(rule, site)]
        if isinstance(rid, str) and rid in seen and rid not in twice:
            out.append(f"{rid}: This id is used twice.")
            twice.add(rid)
        if isinstance(rid, str):
            seen.add(rid)
    wishes = data.get("wishes") or []
    if not isinstance(wishes, list):
        out.append("wishes must be a list.")
        wishes = []
    for n, wish in enumerate(wishes, start=1):
        if not isinstance(wish, dict) or not _text(wish.get("text")):
            out.append(f"wish {n}: a wish needs text.")
        elif _NOT_PLAIN.search(wish["text"]):
            out.append(f"wish {n}: a wish must be one line of plain text: no line breaks and no control characters.")
        elif wish.get("needs") not in WISH_NEEDS:
            out.append(f"wish {n}: needs must be perception or zones, not '{wish.get('needs')}'.")
    return out


def load_rules(path: str | Path, site: Site) -> dict:
    """The rule file of a site, checked: {"version", "site", "rules", "wishes"}. Stops with every reason when
    the file or one of its rules is refused. Every rule is checked, whatever its status."""
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"{path} not found.")
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)  # noqa: S506 - a safe loader
    except yaml.YAMLError as err:
        raise SystemExit(f"{path} is refused:\n- It is not a rule file: it is not valid YAML ({err}).") from None
    problems = check_file({} if data is None else data, site)
    if problems:
        raise SystemExit(f"{path} is refused:\n" + "\n".join(f"- {p}" for p in problems))
    data = data or {}
    return {"version": 1, "site": site.name, "rules": [normalise(r, site) for r in data.get("rules") or []],
            "wishes": [{"text": w["text"].strip(), "needs": w["needs"]} for w in data.get("wishes") or []]}


def save_rules(path: str | Path, data: dict) -> None:
    """Write the rule file. The comment lines at the top of the file are kept; the rest is rewritten."""
    path = Path(path)
    header = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.startswith("#"):
                break
            header.append(line)
    body = yaml.safe_dump({"version": 1, "site": data.get("site"), "rules": data.get("rules") or [],
                           "wishes": data.get("wishes") or []},
                          sort_keys=False, allow_unicode=True, width=110, default_flow_style=False)
    path.write_text("".join(f"{line}\n" for line in header) + body, encoding="utf-8")


def next_id(data: dict) -> str:
    """The next free id: R-001, R-002, ..."""
    numbers = [int(r["id"][2:]) for r in data.get("rules") or []
               if isinstance(r.get("id"), str) and _ID.fullmatch(r["id"])]
    return f"R-{max(numbers, default=0) + 1:03d}"


# --- when a rule matches an alert (design section 3) ------------------------------------------------------
def _minutes(clock: str) -> int:
    return int(clock[:2]) * 60 + int(clock[3:5])


def in_window(when: dict, t: datetime) -> bool:
    """Whether t is inside the window, on one of its days. `from` is inside, `to` is outside. A window whose
    end is before its start crosses midnight and belongs to the day it starts on."""
    start, end = _minutes(when["from"]), _minutes(when["to"])
    now = t.hour * 60 + t.minute + (t.second + t.microsecond / 1_000_000) / 60
    day = t
    if start < end:
        inside = start <= now < end
    elif now >= start:
        inside = True
    else:
        inside, day = now < end, t - timedelta(days=1)  # the part after midnight: the window began the day before
    days = when.get("days") or []
    return inside and (not days or DAYS[day.weekday()] in days)


def _window_words(when: dict) -> str:
    days = _listed([DAY_WORDS[d] for d in when.get("days") or []])
    return f"{'on ' + days + ', ' if days else ''}from {when['from']} to {when['to']}"


def match(rule: dict, candidate: dict, site: Site, records) -> dict | None:
    """The records that make this rule match this candidate (a first candidate or a follow-up), or None.

    Every condition of the rule must hold. The rule's status is not looked at: the caller decides which rules
    count. `records` is the site context: roster(at) and access_log(start, end, door=None).
    Returns {"when", "roster", "badge", "person_check"}: what matched, None for a condition the rule does not
    have. The roster row and the badge row are kept, so the card can cite them."""
    if candidate.get("kind") not in rule["kinds"]:
        return None
    try:
        camera = site.camera(candidate["camera_id"])
    except (KeyError, ValueError):
        return None  # a camera the site does not have: no rule can place it
    cameras = [c.lower() for c in rule["cameras"]]
    areas = [a.lower() for a in rule["areas"]]
    if camera.id.lower() not in cameras and camera.zone.lower() not in areas:
        return None

    first_seen = datetime.fromisoformat(candidate["first_seen"])
    out = {"when": None, "roster": None, "badge": None, "person_check": None}

    when = rule.get("when")
    if when:
        if not in_window(when, first_seen):
            return None
        out["when"] = f"first seen {first_seen:%A %H:%M:%S}, inside the window {_window_words(when)}"

    evidence = rule.get("evidence") or {}
    if evidence.get("roster"):
        area = camera.zone.strip().lower()
        rows = [r for r in records.roster(first_seen)
                if area and area in [z.strip().lower() for z in str(r.get("zones", "")).split(";")]]
        if not rows:
            return None
        out["roster"] = dict(rows[0])

    badge = evidence.get("badge")
    if badge:
        detected = datetime.fromisoformat(candidate["detected_at"])
        doors = [d.lower() for d in badge["doors"]]
        rows = [r for r in records.access_log(first_seen - timedelta(minutes=badge["within_min"]), detected)
                if str(r.get("door", "")).strip().lower() in doors
                and str(r.get("result", "")).strip().lower() == "granted"]
        if not rows:
            return None
        out["badge"] = dict(max(rows, key=lambda r: site.parse_time(r["time"])))

    check = evidence.get("person_check")
    if check:
        if (candidate.get("perception") or {}).get("verification") != check:
            return None
        out["person_check"] = check
    return out


def cite(evidence: dict) -> str:
    """The records that matched, in plain words, for the card. Gender words are replaced, as everywhere."""
    parts = []
    roster, badge = evidence.get("roster"), evidence.get("badge")
    if roster:
        parts.append(f"Roster: {roster.get('who', 'entry')}, {roster.get('role', '')}, {roster.get('start')} to "
                     f"{roster.get('end')}, for {roster.get('zones')}.")
    if badge:
        parts.append(f"Badge: {badge.get('badge')} ({badge.get('holder', 'unknown')}) at {badge.get('door')}, "
                     f"{badge.get('time')}, {str(badge.get('result', '')).strip().lower()}.")
    if evidence.get("when"):
        parts.append(f"Time: {evidence['when']}.")
    if evidence.get("person_check"):
        parts.append(f"Perception's person check: {evidence['person_check'].replace('_', ' ')}.")
    return neutral(" ".join(parts))


# --- at run time: the decision for one candidate (design section 4) -----------------------------------------
VIDEO_TOOLS = ("ask_video", "second_look")  # a successful one of these is "a video check"
NO_RULE = {"action": None, "rule": None, "evidence": None, "record": None, "task": None, "matched": [],
           "priority": None, "instruction": None, "error": None}


def may_be_explained(candidate: dict) -> bool:
    """The lock, where a rule is applied: only a closed-zone alert on the agent-first route can be explained.
    Never a fall, a fight or an unattended object, never an alert that is shown first, never an object hint,
    whatever a rule says and however that rule was built."""
    return candidate.get("kind") in EXPLAINABLE and candidate.get("route") == "agent_first" and not is_hint(candidate)


def floor_of(kind: str) -> str | None:
    """The lowest priority a rule may give an alert of this kind sent to the guard. A closed-zone kind has
    none. A kind this code does not know is treated as urgent."""
    if kind in FLOORS:
        return FLOORS[kind]
    return None if kind in KNOWN_KINDS else "high"


class SiteRules:
    """The active rules of one site, asked once per candidate (routes.handle), after linking and before the
    agent. `records` is the site context: roster(at) and access_log(start, end, door=None)."""

    def __init__(self, data: dict, site: Site, records):
        self.data, self.site, self.records = data, site, records
        self.rules = [r for r in data.get("rules") or [] if r.get("status") == "active"]

    def decide(self, candidate: dict) -> dict:
        """What the rules say about one candidate. Never raises: any error gives the answer "no rule matched",
        with the error noted, so an error in the rule code can never explain an alert.

        {"action": "always_alert" | "explain" | "look" | None, "rule", "evidence", "record" (the alert fields of
        an explained alert), "task" (what the agent's task gains for a look rule), "matched" (every active rule
        that matched, in file order), "priority" and "instruction" (the first matching rule of each), "error"}"""
        try:
            out = self._decide(candidate)
            json.dumps(out)  # it is stored with the alert: anything that cannot be stored counts as an error
            return out
        except Exception as err:  # noqa: BLE001 - the candidate goes on to the agent
            return {**NO_RULE, "matched": [], "error": f"{type(err).__name__}: {err}"[:300]}

    def _decide(self, candidate: dict) -> dict:
        explainable = may_be_explained(candidate)
        found = []
        for rule in self.rules:
            if rule["then"] == "explain" and not explainable:
                continue
            evidence = match(rule, candidate, self.site, self.records)
            if evidence is not None:
                found.append((rule, evidence))

        def first(then: str, look: bool | None = None):
            return next(((r, e) for r, e in found if r["then"] == then
                         and (look is None or bool(r.get("look")) == look)), None)

        out = {**NO_RULE, "matched": [{"id": r["id"], "name": r["name"], "then": r["then"]} for r, _ in found]}
        priority, instruction = first("priority"), first("instruction")
        out["priority"] = priority[0] if priority else None
        out["instruction"] = instruction[0] if instruction else None

        chosen = first("always_alert")
        if chosen:
            out.update(action="always_alert", rule=chosen[0], evidence=chosen[1])
        elif chosen := first("explain", look=False):
            rule, evidence = chosen
            out.update(action="explain", rule=rule, evidence=evidence, record={
                "verdict": "dismiss", "priority": "low", "evidence": [], "linked_to": None, "state": "explained",
                "route": "agent_first", "title": title([candidate["kind"]]),
                "reason": f"{rule['words']} [Site rule {rule['id']}: {rule['name']}. No agent call.] {cite(evidence)}",
                **_explained("rule", rule, evidence)})
        elif chosen := first("explain", look=True):
            rule, evidence = chosen
            out.update(action="look", rule=rule, evidence=evidence,
                       task={"id": rule["id"], "name": rule["name"], "words": rule["words"], "look": rule["look"],
                             "cited": cite(evidence)})
        return out

    def after_agent(self, decision: dict, candidate: dict, verdict: dict, trace: list[dict]) -> dict:
        """The fields an agent-first alert gains once the agent has decided. A dismissal records who explained
        the alert: the rule and the agent when a look rule matched and the agent got an answer from the video,
        the agent alone otherwise."""
        if verdict.get("verdict") != "dismiss":
            return {}
        checked_video = any(s.get("tool") in VIDEO_TOOLS and s.get("ok") for s in trace or [])
        if decision.get("action") == "look" and checked_video and may_be_explained(candidate):
            return _explained("rule+agent", decision["rule"], decision["evidence"])
        return {"explained_by": "agent"}

    def finish(self, decision: dict, candidate: dict, fields: dict) -> dict:
        """The alert fields with the priority rule and the instruction rule applied, and the matches recorded.
        A priority rule only touches an alert sent to the guard. For a fall, a fight or an unattended object it
        can only raise the priority: never below the floor, and never below what the alert already has."""
        out = dict(fields)
        if decision.get("matched"):
            out["rules"] = decision["matched"]
        if decision.get("action") == "always_alert":
            out["always_alert"] = decision["rule"]["id"]
        rule = decision.get("priority")
        if rule and out.get("verdict") == "escalate" and rule.get("priority") in RANK:
            wanted, floor, current = rule["priority"], floor_of(candidate["kind"]), fields.get("priority")
            if floor:  # an urgent kind: a rule may raise its priority and never lower it
                wanted = max(wanted, floor, current if current in RANK else floor, key=RANK.get)
            if wanted != current:
                out.update(agent_priority=current, priority=wanted, priority_rule=rule["id"])
        rule = decision.get("instruction")
        if rule and rule.get("instruction"):
            out.update(instruction=rule["instruction"], instruction_rule=rule["id"])
        return out


def _explained(by: str, rule: dict, evidence: dict) -> dict:
    return {"explained_by": by, "rule_id": rule["id"], "rule_name": rule["name"], "rule_words": rule["words"],
            "rule_evidence": evidence}


# --- plain words ----------------------------------------------------------------------------------------
def _listed(words: list[str]) -> str:
    return ", ".join(words[:-1]) + (" and " if len(words) > 1 else "") + words[-1] if words else ""


def conditions(rule: dict) -> list[str]:
    """The conditions of a rule besides its place and kinds, each in plain words."""
    out = []
    when, evidence = rule.get("when"), rule.get("evidence") or {}
    if when:
        out.append(_window_words(when))
    if evidence.get("roster"):
        out.append("the roster lists the camera's area at that time")
    badge = evidence.get("badge")
    if badge:
        out.append(f"a granted badge at {_listed(badge['doors'])} in the {badge['within_min']:g} minutes before")
    if evidence.get("person_check"):
        out.append(f"perception's person check is \"{evidence['person_check'].replace('_', ' ')}\"")
    return out


def describe(rule: dict) -> str:
    """A normalised rule in plain words, for a person to read before saving or activating it."""
    then = rule["then"]
    does = {
        "explain": "Explains the alert: it is marked as explained by this rule, with the records cited, and the "
                   "agent is not called. A person can still reopen it.",
        "always_alert": "Always sends the alert to the guard at once. No rule and no agent can explain it.",
        "priority": f"Sets the priority to {rule.get('priority')} when the alert is sent to the guard.",
        "instruction": f"Adds these words for the guard: \"{rule.get('instruction')}\"",
    }[then]
    if then == "explain" and rule.get("look"):
        does = ("Sends the alert to the agent with a question about the video. If the agent then dismisses it, "
                "the alert is marked as explained by this rule and the agent.")
    places = [f"camera {c}" for c in rule["cameras"]] + [f"area {a}" for a in rule["areas"]]
    lines = [f"{rule['id']} ({rule['status']}) {rule['name']}",
             f"  What it does: {does}",
             f"  Alerts: {_listed([KIND_WORDS.get(k, k) for k in rule['kinds']])}.",
             f"  Where: {_listed(places)}."]
    needs = conditions(rule)
    if needs:
        lines.append(f"  Only when: {'; '.join(needs)}.")
    if rule.get("look"):
        lines.append(f"  Question for the video: \"{rule['look']}\"")
    if rule.get("words"):
        lines.append(f"  Words on the card: \"{rule['words']}\"")
    return "\n".join(lines)
