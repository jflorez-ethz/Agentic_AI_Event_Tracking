"""Without --site-rules, a replay gives what it gave before the site rules were built. No API call.

tests/fixtures/golden/replay.json was written at commit 4b95763, before any of that code existed. This test
builds the same site and compares every alert, update, run-log row, audit entry, number and replay line.
Fields added since then are allowed only when they are listed below, and then they must all be there.

Changed on 5 December 2026 (integration branch, G509 rehearsal): every alert now gets a clip, so the 13 alerts,
15 audit entries and 2 updates whose "evidence" was [] (FixedTriage finishes without one) now hold the default
clip (20 s before first seen to detection). Nothing else in the file changed. Written from without_new_fields(),
not with WRITE_GOLDEN, which would also store the fields listed below.

To write the file again (only when the snapshot site itself changes):
    WRITE_GOLDEN=1 .venv/bin/python -m pytest tests/test_unchanged_without_rules.py -q
"""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from golden_helpers import GOLDEN, build_site, snapshot  # noqa: E402

# Fields added after the snapshot was taken. Every one of them must be present, and no other.
JOIN_KEYS = {"perception_alert_ids", "perception_hint_keys", "perception_time_us", "guard_visible_us"}
RULE_KEYS = {"explained_by", "rule_id"}
NEW_ROW_KEYS: set[str] = JOIN_KEYS | RULE_KEYS
NEW_FOLLOW_UP_KEYS: set[str] = JOIN_KEYS | RULE_KEYS
NEW_SHOWN_KEYS: set[str] = {"at_us", "visible_us", "spans_us"}
NEW_SUMMARY_KEYS: set[str] = {"explained_by_rule", "explained_by_agent", "agent_calls_saved"}


@pytest.fixture(scope="module")
def now(tmp_path_factory) -> dict:
    index, run = build_site(tmp_path_factory.mktemp("snapshot_site"))
    snap = snapshot(index, run, tmp_path_factory.mktemp("snapshot_work"))
    if os.environ.get("WRITE_GOLDEN"):
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(snap, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return snap


def _take(row: dict, new: set[str], where: str) -> None:
    """Remove the listed new keys from a row; every one of them must be there."""
    missing = new - set(row)
    assert not missing, f"{where}: new fields missing: {sorted(missing)}"
    for key in new:
        del row[key]


def without_new_fields(snap: dict) -> dict:
    """The snapshot with the listed new fields taken out of its run-log rows and summaries."""
    snap = copy.deepcopy(snap)
    for where, rows in (("stub cards", snap["stub"]["cards"]), ("kept cards", snap["kept"]["result"]["cards"]),
                        ("run_log.jsonl", snap["kept"]["run_log"])):
        for row in rows:
            _take(row, NEW_ROW_KEYS, f"{where} {row['card']}")
            for follow in row["follow_ups"]:
                _take(follow, NEW_FOLLOW_UP_KEYS, f"{where} {row['card']} follow-up")
            for shown in row["shown"]:
                _take(shown, NEW_SHOWN_KEYS, f"{where} {row['card']} shown")
    _take(snap["stub"]["summary"], NEW_SUMMARY_KEYS, "stub summary")
    _take(snap["kept"]["result"]["summary"], NEW_SUMMARY_KEYS, "kept summary")
    return snap


def test_replay_without_rules_is_unchanged(now):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    got = without_new_fields(now)
    for part in ("stub", "kept", "replay"):
        for name in golden[part]:
            assert got[part][name] == golden[part][name], f"{part}.{name} changed"
    assert got == golden


def test_snapshot_holds_the_cases():
    """The snapshot is only worth something if it covers every kind of row."""
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    alerts, updates = golden["kept"]["alerts"], golden["kept"]["updates"]
    assert any(a["verdict"] == "dismiss" for a in alerts)
    assert any(a.get("follows") for a in alerts)
    assert any(a.get("state") == "checking" for a in alerts)                 # shown first
    assert any("-hint-" in a["candidate"]["candidate_id"] for a in alerts)   # an object hint
    assert {u["kind"] for u in updates} == {"agent", "attach", "perception"}
    assert any(a["verdict"] == "dismiss" for a in golden["replay"]["alerts"])  # the stub, from the roster
    cards = golden["kept"]["run_log"]
    assert any(c["follow_ups"] for c in cards) and any(len(c["perception_ids"]) > 1 for c in cards)
    assert any(e["verdict"] == "absorbed" or e["reached_a_person"] for e in golden["kept"]["result"]["events"])
    assert len(golden["replay"]["lines"]) > 10
    text = GOLDEN.read_text(encoding="utf-8")
    assert "/var/" not in text and "/Users/" not in text and "/tmp/" not in text
