"""The cleaner for camera sentences (brief, section 6), on its listed examples and on every real sentence."""
from __future__ import annotations

import re

import pytest

from screen.server.cleaner import clean_sentence
from screen.server.runfiles import read_lines

from .helpers import BASE, NEVER_SEEN

CODE = re.compile(r"\bt\d\b|\bZ\d\b|\bV\b|time ?stamps?|time ?frames?|time ?steps?|time ?points?", re.I)


@pytest.mark.parametrize("raw, cleaned", [
    ("Intrusion detected in Z1 at timestamp t3 where individuals are present near parked cars.",
     "Intrusion detected in the closed zone where individuals are present near parked cars."),
    ("A bag is left unattended on the floor behind the central seating area at t3 as a person walks away.",
     "A bag is left unattended on the floor behind the central seating area as a person walks away."),
    ("In an indoor lobby area, two individuals interact and one appears to strike or push the other at t3.",
     "In an indoor lobby area, two individuals interact and one appears to strike or push the other."),
    ("People are present inside the forbidden zone Z1.", "People are present inside the closed zone."),
    ("People are visible inside zone Z1 at all timestamps.", "People are visible inside the closed zone."),
    ("A dark bag or backpack is left on the floor unattended near the mat in t2 and t3 after a person walks away.",
     "A dark bag or backpack is left on the floor unattended near the mat after a person walks away."),
    ("A black bag sits unattended on top of a classroom desk across all three timeframes.",
     "A black bag sits unattended on top of a classroom desk."),
    ("A dark bag is left unattended on the pavement across all three time frames while pedestrians walk away.",
     "A dark bag is left unattended on the pavement while pedestrians walk away."),
    ("People are present inside forbidden zone Z1 across all three time steps.", "People are present inside the closed zone."),
    ("Multiple individuals are observed present inside the designated forbidden zone Z1 during all three time points.",
     "Multiple individuals are observed present inside the closed zone."),
    ("A small white box or bag is left unattended on the steps across all frames.",
     "A small white box or bag is left unattended on the steps."),
    ("At t3, one person pushes or strikes another person standing near them.",
     "One person pushes or strikes another person standing near them."),
    ("A person is observed entering the restricted stairwell zone Z1.", "A person is observed entering the closed zone."),
    (" No intrusions, fights, collapsed individuals, or unattended objects are observed across the timestamps.",
     "No intrusions, fights, collapsed individuals, or unattended objects are observed."),
    ("A person is detected walking in the restricted area of the parking lot.",
     "A person is detected walking in the restricted area of the parking lot."),
])
def test_listed_sentences(raw, cleaned):
    assert clean_sentence(raw) == cleaned


@pytest.mark.parametrize("raw", ["A person is lying on the floor in Z1 t1.", "A person is lying on the floor in V t1.",
                                 "Something moved at t9 near Z2 t1 again", "", "   ", None])
def test_no_sentence_when_a_code_is_left_or_nothing_was_said(raw):
    assert clean_sentence(raw) is None


def _sentences(settings, run_id):
    folder = settings.run(run_id).folder
    out = []
    for a in read_lines(folder / "alerts.jsonl"):
        p = a["candidate"].get("perception") or {}
        out += [p.get("summary"), p.get("sentence")]
    for u in read_lines(folder / "updates.jsonl"):
        if u["kind"] == "attach":
            p = u["candidate"].get("perception") or {}
            out += [p.get("summary"), p.get("sentence")]
        for answer in (u.get("perception") or {}).get("answers") or []:
            out += [answer.get("summary"), answer.get("sentence")]
    return sorted({s for s in out if s})


@pytest.mark.parametrize("run_id", [BASE, NEVER_SEEN])
def test_no_real_sentence_keeps_a_code(settings, run_id):
    sentences = _sentences(settings, run_id)
    assert len(sentences) > 20
    cleaned = [clean_sentence(s) for s in sentences]
    assert [c for c in cleaned if c and CODE.search(c)] == []
    assert [c for c in cleaned if c and ("the the" in c or "  " in c or not c[0].isupper())] == []
    assert sum(1 for c in cleaned if c is None) <= 2  # the two sentences that are only codes
