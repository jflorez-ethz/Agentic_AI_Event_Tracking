"""Camera sentences, made readable for a guard (brief, section 6).

The perception chain writes its sentences with its own codes: Z1 for the closed zone it watched, t1 to t3 for
the three pictures of a 10-second piece. A guard never saw those codes. clean_sentence() puts "the closed
zone" in their place and takes the picture numbers out. If a code is still there afterwards, it returns None
and the screen shows no sentence: a half-cleaned sentence is worse than none.
"""
from __future__ import annotations

import re

ZONE = "the closed zone"
_I = re.IGNORECASE

_PICTURES = r"t\d(?:\s*,\s*t\d)*(?:\s*,?\s*(?:and|&)\s*t\d)?"          # t3 | t2 and t3 | t1, t2, and t3
_TIME_WORDS = r"time\s?stamps?|time\s?frames?|time\s?steps?|time\s?points?|time\s+instants?|time\s+sequence"
_SPANS = rf"(?:{_TIME_WORDS}|frames?|instants?|sequence)"
_WORDS_BEFORE = r"(?:(?:all|the|three|multiple|observed|recorded|captured|several|different)\s+)*"

# The place: every way the chain names its zone becomes "the closed zone".
_ZONE_RULES = [
    # the designated forbidden zone Z1, restricted stairwell zone Z1, marked as restricted zone Z1
    (re.compile(r"(?:\bthe\s+)?(?:\bdesignated\s+)?\b(?:forbidden|restricted)\s+(?:[a-z-]+\s+){0,2}(?:zone|area|region)\s+Z\d\b", _I), ZONE),
    # the forbidden Z1 gymnasium area, the Z1 forbidden area
    (re.compile(r"(?:\bthe\s+)?\b(?:designated|forbidden|restricted)\s+Z\d\s+[a-z-]+\s+(?:zone|area|region)\b", _I), ZONE),
    (re.compile(r"(?:\bthe\s+)?\bZ\d\s+(?:designated|forbidden|restricted)\s+(?:zone|area|region)\b", _I), ZONE),
    # the restricted Z1 area, the designated Z1 zone
    (re.compile(r"(?:\bthe\s+)?\b(?:designated|forbidden|restricted)\s+Z\d\s+(?:zone|area|region)\b", _I), ZONE),
    # the forbidden Z1, the restricted Z1
    (re.compile(r"(?:\bthe\s+)?\b(?:designated|forbidden|restricted)\s+Z\d\b", _I), ZONE),
    # the Z1 region, Z1 area
    (re.compile(r"(?:\bthe\s+)?\bZ\d\s+(?:zone|area|region)\b", _I), ZONE),
]
# in the gymnasium zone Z1, in the auditorium hall zone Z1: keep the word before the place, drop the rest
_NAMED_ZONE = re.compile(
    r"\b(in|inside|within|through|into|of|at|as|for|near|to|on|from|across|around|entering|enters|enter)\s+"
    r"(?:[a-z-]+\s+){0,3}?(?:zone|area|region)\s+Z\d\b", _I)
_LEFT_ZONE = [
    (re.compile(r"\b(?:zone|area|region)\s+Z\d\b", _I), ZONE),
    (re.compile(r"\bthe\s+Z\d\b", _I), ZONE),
    (re.compile(r"\bZ\d\b"), ZONE),
]

# The pictures: at t3, in t2 and t3, across all three timeframes, at timestamp t1, across timestamps t1, t2, and t3
_TIME_RULES = [
    re.compile(rf"^\s*(?:at|in)\s+{_PICTURES}\s*,\s*", _I),
    re.compile(rf"\s+(?:at|in|across|during|throughout|over)\s+{_WORDS_BEFORE}{_SPANS}(?:\s+{_PICTURES})?", _I),
    re.compile(rf"\s+(?:visible\s+)?(?:at|in|across|during)\s+{_PICTURES}\b", _I),
]
_CODE_LEFT = re.compile(rf"\bt\d\b|\bZ\d\b|\bV\b|{_TIME_WORDS}", _I)  # "frames" alone is an ordinary word


def clean_sentence(text: str | None) -> str | None:
    """The sentence without the chain's codes, or None when there is none or a code is left."""
    if not text or not str(text).strip():
        return None
    out = " ".join(str(text).split())
    for pattern, word in _ZONE_RULES:
        out = pattern.sub(word, out)
    out = _NAMED_ZONE.sub(lambda m: f"{m.group(1)} {ZONE}", out)
    for pattern, word in _LEFT_ZONE:
        out = pattern.sub(word, out)
    for pattern in _TIME_RULES:
        out = pattern.sub("", out)
    out = re.sub(r"\bthe\s+the\b", "the", out, flags=_I)
    out = re.sub(r"\s+([.,;])", r"\1", out)
    out = " ".join(out.split()).strip()
    if not out or _CODE_LEFT.search(out):
        return None
    out = out[0].upper() + out[1:]
    return out if out[-1] in ".!?" else out + "."
