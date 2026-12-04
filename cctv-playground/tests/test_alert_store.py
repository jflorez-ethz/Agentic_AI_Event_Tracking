"""AlertStore update rows: append-only, merged in file order by all(). No API call."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.alerts import AlertStore  # noqa: E402

T0 = datetime(2026, 1, 10, 2, 0, 16)
T1 = datetime(2026, 1, 10, 2, 0, 30)
T2 = datetime(2026, 1, 10, 2, 0, 45)


def cand(cid: str, kind: str = "fight", camera: str = "CAM-A") -> dict:
    return {"candidate_id": cid, "camera_id": camera, "zone": "Yard", "kind": kind,
            "first_seen": "2026-01-10T02:00:00", "detected_at": "2026-01-10T02:00:16"}


def checking() -> dict:
    return {"verdict": "escalate", "priority": "high", "reason": "Perception: a fight.", "evidence": [],
            "linked_to": None, "state": "checking", "route": "shown_first", "title": "Fight"}


def lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_store_without_updates_reads_as_before(tmp_path):
    store = AlertStore(tmp_path)
    store.add(cand("CAM-A-1"), {"verdict": "dismiss", "priority": "low", "reason": "Badge at Door 1.",
                                "evidence": [], "linked_to": None}, [], T0)
    [alert] = store.all()
    assert alert == {"id": "A-001", "created": "2026-01-10T02:00:16", "candidate": cand("CAM-A-1"),
                     "verdict": "dismiss", "priority": "low", "reason": "Badge at Door 1.", "evidence": [],
                     "linked_to": None, "trace": [], "status": "closed by agent"}
    assert not (tmp_path / "updates.jsonl").exists()


def test_agent_update_merges_and_later_rows_win(tmp_path):
    store = AlertStore(tmp_path)
    store.add(cand("CAM-A-1"), checking(), [], T0)
    store.update("A-001", "agent", {"state": "checked", "priority": "medium", "reason": "first"}, T1)
    row = store.update("A-001", "agent", {"priority": "high", "reason": "second", "links": ["A-007"]}, T2)
    assert row == {"alert_id": "A-001", "kind": "agent", "site_time": "2026-01-10T02:00:45", "priority": "high",
                   "reason": "second", "links": ["A-007"]}
    [alert] = store.all()
    assert (alert["state"], alert["priority"], alert["reason"], alert["links"]) == ("checked", "high", "second",
                                                                                     ["A-007"])
    assert alert["updated"] == "2026-01-10T02:00:45" and alert["status"] == "pending"
    assert len(lines(tmp_path / "alerts.jsonl")) == 1 and lines(tmp_path / "alerts.jsonl")[0]["state"] == "checking"
    assert len(lines(tmp_path / "updates.jsonl")) == 2


def test_attach_lists_candidates_and_marks_them_handled(tmp_path):
    store = AlertStore(tmp_path)
    store.add(cand("CAM-A-1"), checking(), [], T0)
    store.update("A-001", "attach", {"candidate": cand("CAM-A-2", "person_down"),
                                     "title": "Fight, person on the floor"}, T1)
    [alert] = store.all()
    assert [c["candidate_id"] for c in alert["attached"]] == ["CAM-A-2"]
    assert alert["title"] == "Fight, person on the floor"
    assert store.handled_candidates() == {"CAM-A-1", "CAM-A-2"}


def test_perception_updates_listed_in_order(tmp_path):
    store = AlertStore(tmp_path)
    store.add(cand("CAM-A-1"), checking(), [], T0)
    for at, uid in ((T1, "CAM-A-1@30000000"), (T2, "CAM-A-1@45000000")):
        store.update("A-001", "perception", {"update_id": uid, "update_of": "CAM-A-1", "perception": {"pieces": []}}, at)
    [alert] = store.all()
    assert [(u["site_time"], u["update_id"]) for u in alert["updates"]] == [
        ("2026-01-10T02:00:30", "CAM-A-1@30000000"), ("2026-01-10T02:00:45", "CAM-A-1@45000000")]
    assert store.handled_candidates() == {"CAM-A-1", "CAM-A-1@30000000", "CAM-A-1@45000000"}


def test_checking_alert_is_open(tmp_path):
    store = AlertStore(tmp_path)
    store.add(cand("CAM-A-1"), checking(), [], T0)
    assert [a["id"] for a in store.open_alerts()] == ["A-001"]


def test_update_of_unknown_alert_or_kind_raises(tmp_path):
    store = AlertStore(tmp_path)
    store.add(cand("CAM-A-1"), checking(), [], T0)
    with pytest.raises(ValueError, match="A-009"):
        store.update("A-009", "agent", {"state": "checked"}, T1)
    with pytest.raises(ValueError, match="rewrite"):
        store.update("A-001", "rewrite", {}, T1)
    with pytest.raises(ValueError, match="site_time"):
        store.update("A-001", "agent", {"site_time": "x"}, T1)
    assert not (tmp_path / "updates.jsonl").exists()


def test_card_of_finds_own_and_attached(tmp_path):
    store = AlertStore(tmp_path)
    store.add(cand("CAM-A-1"), checking(), [], T0)
    store.update("A-001", "attach", {"candidate": cand("CAM-A-2", "person_down"), "title": "x"}, T1)
    store.add(cand("CAM-A-1#2"), {**checking(), "follows": "A-001"}, [], T2)
    assert store.card_of("CAM-A-1") == "A-001"
    assert store.card_of("CAM-A-2") == "A-001"
    assert store.card_of("CAM-A-1#2") is None  # a follow-up is not a card
    assert store.card_of("CAM-B-9") is None


def test_clear_removes_updates(tmp_path):
    store = AlertStore(tmp_path)
    store.add(cand("CAM-A-1"), checking(), [], T0)
    store.update("A-001", "agent", {"state": "checked"}, T1)
    store.clear()
    assert store.all() == [] and not (tmp_path / "updates.jsonl").exists()
