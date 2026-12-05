"""send_common, gemini_pilot and general_eval on synthetic calls and incidents: no video, no model, nothing sent."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/cv_filter"))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"experiments/cv_filter/{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sc, ge, gp = _load("send_common"), _load("general_eval"), _load("gemini_pilot")
from security_augmented.hybrid import AnswerError, HybridCall  # noqa: E402

US = 1_000_000


def _call(key="k1", reasons=("V3",)):
    return HybridCall(key=key, camera="cam", session="s", window=0, start_us=0, end_us=10 * US, ready_us=10 * US,
                      reasons=list(reasons), board="b.jpg", zooms=[], pieces=[], question="q",
                      verdicts=["PERSON_DOWN", "FIGHT", "OBJECT_LEFT"], regions=["V"])


USAGE = {"prompt_token_count": 1400, "candidates_token_count": 40, "thoughts_token_count": 200}


def test_sender_archives_every_attempt_resumes_without_paying_and_respects_the_ceiling(tmp_path):
    asked = []

    def ask(c):
        asked.append(c.key)
        if c.key == "bad":
            return {"text": "{", "latency_ms": 3000, "usage": USAGE}
        return {"text": json.dumps({"findings": [], "summary": "s"}), "latency_ms": 16000, "usage": USAGE}
    arch = tmp_path / "a.jsonl"
    s = sc.Sender(ask, arch, 1.0, lambda c: 0.005, "gemini-3.6-flash")
    s(_call("k1"))
    s(_call("bad"))
    recs = {r["key"]: r for r in s.records.values()}
    assert recs["k1"]["over_15s"] and recs["k1"]["valid_schema"] and recs["k1"]["usd"] > 0
    assert recs["bad"]["valid_schema"] is False and recs["bad"]["schema_error"]
    again = sc.Sender(ask, arch, 1.0, lambda c: 0.005, "gemini-3.6-flash")  # restart: read back, not asked
    again(_call("k1"))
    assert asked == ["k1", "bad"]
    poor = sc.Sender(ask, tmp_path / "b.jsonl", 0.004, lambda c: 0.005, "gemini-3.6-flash")
    with pytest.raises(AnswerError, match="budget"):
        poor(_call("k2"))
    assert poor.refused == 1 and "k2" not in asked


def test_latency_rule_of_11_3():
    ok = [{"valid_schema": True, "latency_ms": 5000}] * 99 + [{"valid_schema": True, "latency_ms": 16000}]
    assert sc.latency_stats(ok)["rule_11_3"] == "limit stays at 15 s"
    slow = [{"valid_schema": True, "latency_ms": 5000}] * 90 + [{"valid_schema": True, "latency_ms": 21500}] * 10
    assert sc.latency_stats(slow)["rule_11_3"].startswith("limit becomes 22 s")
    cap = [{"valid_schema": True, "latency_ms": 40000}] * 10
    assert "becomes 30 s" in sc.latency_stats(cap)["rule_11_3"]


def _inc(cls, received_s, evidence_end_s):
    return {"cls": cls, "opened_us": int(received_s * US), "last_end_us": int(evidence_end_s * US),
            "notifications": [{"kind": "alert", "at_us": int(received_s * US)}]}


def test_matching_deadline_one_incident_per_event_and_object_eligibility():
    events = [{"class": "fight", "start_s": 20.0, "end_s": 40.0},
              {"class": "fight", "start_s": 25.0, "end_s": 30.0},
              {"class": "person_down", "start_s": 10.0, "end_s": 50.0},
              {"class": "object_left", "start_s": 5.0, "end_s": 300.0, "last_owner_s": 10.0}]
    incs = [_inc("fight", 45, 40),          # 25 s after the first fight: in time (30 s)
            _inc("person_down", 80, 80),    # 70 s after: past the 60 s deadline
            _inc("object_left", 120, 120),  # eligible at 70 s, received 50 s later: in time (60 s)
            _inc("fight", 400, 400)]        # far too late for the second fight
    rows, used = ge.match_unit(events, incs)
    got = {(r["class"], r["start_s"]): (r["matched"], r["delay_s"]) for r in rows}
    assert got[("fight", 20.0)] == (True, 25.0) and got[("fight", 25.0)] == (False, None)
    assert got[("person_down", 10.0)] == (False, None)
    assert got[("object_left", 5.0)] == (True, 50.0)
    assert used == {0, 2}
    early = [_inc("fight", 5, 6)]  # evidence over more than 10 s before the event: not about it
    assert ge.match_unit([{"class": "fight", "start_s": 30.0, "end_s": 40.0}], early)[0][0]["matched"] is False


def test_verdicts_and_bootstrap():
    assert ge.verdict_recall(4, 4, None) == "not evaluated"
    assert ge.verdict_recall(60, 58, [0.9, 1.0]) == "success"
    assert ge.verdict_recall(60, 40, [0.55, 0.8]) == "failure"
    assert ge.verdict_recall(60, 52, [0.78, 0.93]) == "undetermined"
    units = [{"x": 1, "n": 1}] * 20
    assert ge.bootstrap(units, lambda u: u["x"], lambda u: u["n"], n=200) == [1.0, 1.0]
    assert ge.bootstrap(units[:3], lambda u: u["x"], lambda u: u["n"]) is None
    assert ge.verdict_rate([0.5, 1.9], 2) == "success" and ge.verdict_rate([2.5, 4.0], 2) == "failure"
    assert ge.verdict_rate([1.0, 1.4], 1.56) == "success" and ge.verdict_rate([1.0, 2.0], 1.56) == "undetermined"


def _unit(uid, set_, source, minutes, n_calls):
    calls = [{**{k: v for k, v in _call(f"{uid}{i}").__dict__.items()}} for i in range(n_calls)]
    return {"id": uid, "set": set_, "source": source, "duration_s": minutes * 60, "calls": calls}


def test_selection_reduces_the_normal_base_only_keeping_10_minutes_per_source_or_refuses(tmp_path):
    prepared = [_unit("r", "recall", "UCF", 5, 1000)] + [_unit(f"n{i}", "normal", "MEVA G300", 5, 200)
                                                          for i in range(4)]
    sel = ge.select(prepared, ceiling=7.0, out=tmp_path / "s.json")  # 5.00 + 4.00 USD before reduction
    assert not sel["refused"] and "r" in sel["kept"] and len(sel["dropped_normal_units"]) == 2
    assert sel["guaranteed_usd"] <= 7.0 and sel["by_source"]["MEVA G300"]["minutes"] == 10
    sel = ge.select(prepared, ceiling=5.5, out=tmp_path / "s.json")  # the 10-minute floor cannot go lower
    assert sel["refused"] and "Refusal" in sel["refusal"] and "r" in sel["kept"]


def test_the_evaluation_refuses_off_the_frozen_commit(monkeypatch):
    monkeypatch.setattr(ge, "freeze_state", lambda: {"head": "abc", "tag": None, "on_tag": False, "clean": True,
                                                     "ok": False})
    with pytest.raises(SystemExit, match="Refusal"):
        ge.require_frozen(dry_run=False)
    assert ge.require_frozen(dry_run=True)["ok"] is False  # a dry run goes on, with a fake client only


def test_pilot_flags_incidents_that_should_have_merged():
    class I:
        def __init__(self, id_, cls, anchor, opened, last):
            self.id, self.cls, self.anchor, self.full_frame, self.follows = id_, cls, anchor, False, None
            self.opened_us, self.last_end_us = opened * US, last * US

    class R:
        incidents = [I("a", "fight", [5], 0, 10), I("b", "fight", [5, 6], 30, 40), I("c", "fight", [9], 30, 40),
                     I("d", "fight", [5], 200, 210)]
    assert gp.duplicates(R()) == [["a", "b", 20.0]]


def test_send_refuses_without_typing_send(monkeypatch, capsys):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert sc.confirm_send(3, 0.01, 1.0) is False


def test_send_refuses_a_selection_not_prepared_on_the_frozen_commit(tmp_path, monkeypatch):
    (tmp_path / "manifest.json").write_text(json.dumps({"units": []}))
    sel = {"refused": False, "kept": [], "freeze": {"ok": True, "head": "old"}}
    (tmp_path / "selection.json").write_text(json.dumps(sel))
    monkeypatch.setattr(ge, "freeze_state", lambda: {"head": "new", "ok": True})
    with pytest.raises(SystemExit, match="prepared on old"):
        ge.send(tmp_path, tmp_path / "selection.json")
    sel["freeze"] = {"ok": False, "head": "new"}  # prepared off the freeze (a dry run)
    (tmp_path / "selection.json").write_text(json.dumps(sel))
    with pytest.raises(SystemExit, match="Refusal"):
        ge.send(tmp_path, tmp_path / "selection.json")
