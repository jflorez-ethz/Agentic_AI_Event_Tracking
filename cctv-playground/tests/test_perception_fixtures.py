"""The perception pilot fixtures (design, Appendix A): 15 real alerts replayed from archived answers.

Written by scripts/dump_pilot_fixtures.py, outside the tests. No API call, no perception import here.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "perception"
EXPECTED = {
    "G509": {"intrusion": 6},
    "G299": {},
    "Rest_FallOnFloor": {"person_down": 2},
    "Rest_SlumpOnFloor": {"person_down": 1},
    "Rest_WiggleOnFloor": {"person_down": 2},
    "Fight_OneManDown": {"fight": 2, "person_down": 2},
}


def incidents(source: str) -> list[dict]:
    return json.loads((FIXTURES / f"incidents_{source}.json").read_text(encoding="utf-8"))


def test_pilot_fixture_counts():
    counts = {source: dict(Counter(i["cls"] for i in incidents(source))) for source in EXPECTED}
    assert counts == EXPECTED
    assert sum(sum(c.values()) for c in counts.values()) == 15
    for source in EXPECTED:
        assert (FIXTURES / f"status_{source}.json").is_file()


def test_fixtures_hold_no_local_paths():
    files = sorted(FIXTURES.glob("*.json"))
    assert len(files) == 2 * len(EXPECTED)
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert "/Users/" not in text and "/home/" not in text, f.name
    for source in EXPECTED:
        for inc in incidents(source):
            boards = [inc["board"]] + [e.get("board") for e in inc["evidence"]] + [a.get("board") for a in inc["answers"]]
            for b in boards:
                if b and b.get("path") is not None:
                    assert b["path"].startswith("data/boards/") and "\\" not in b["path"], b["path"]
