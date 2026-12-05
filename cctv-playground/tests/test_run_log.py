"""Scoring what the guard was shown, when it was shown, and run_log.jsonl (design section 9). No API call.

The alerts are made by routes.handle with fixed verdicts, so the scorer reads what the store really holds."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentlab import run_log  # noqa: E402
from cctv_playground.alerts import AlertStore  # noqa: E402
from cctv_playground.routes import handle  # noqa: E402
from cctv_playground.site import Label  # noqa: E402

T0 = datetime(2026, 1, 10, 2, 0, 0)
CLS = {"person_down": "person_down", "fight": "fight", "unattended_object": "object_left",
       "after_hours_person": "intrusion", "after_hours_activity": "intrusion"}
ZONE = ("after_hours_person", "after_hours_activity")


def at(s: float) -> str:
    return (T0 + timedelta(seconds=s)).isoformat(timespec="seconds")


def spans(pieces) -> list[list[str]]:
    return [[at(a), at(b)] for a, b in pieces]


def cand(cid: str, kind: str, release_s: float, pieces=((0, 10),), camera: str = "CAM-A", **extra) -> dict:
    c = {"candidate_id": cid, "camera_id": camera, "zone": "Yard", "kind": kind,
         "route": "agent_first" if kind in ZONE else "shown_first",
         "first_seen": at(pieces[0][0]), "detected_at": at(release_s),
         "perception": {"id": cid.split("#")[0].removeprefix(f"{camera}-"), "cls": CLS[kind], "verification": None,
                        "verdict": None, "zoom": "Z1", "sentence": "Seen.", "summary": None, "image": None,
                        "box_px": [0, 0, 9, 9], "frame_size": [384, 288], "whole_scene": False,
                        "pieces": spans(pieces)}}
    c.update(extra)
    return c


def update(of: str, at_s: float, pieces, camera: str = "CAM-A") -> dict:
    return {"update_id": f"{of}@{int(at_s * 1e6)}", "update_of": of, "camera_id": camera, "at": at(at_s),
            "perception": {"id": of, "pieces": spans(pieces), "answers": [], "verification": None}}


def fixed(verdict: str = "escalate", priority: str = "high", linked_to=None):
    def triage(candidate, tools, open_alerts):
        tools.trace.append({"site_time": "x", "tool": "roster", "args": {}, "ok": True, "result": {"rows": []}})
        return {"verdict": verdict, "priority": priority, "reason": f"{verdict} by the agent.", "evidence": [],
                "linked_to": linked_to}
    return triage


class Tools:
    def __init__(self):
        self.trace = []


class Run:
    """A store fed through routes.handle, each item at its own delivery time."""

    def __init__(self, tmp_path: Path):
        self.store = AlertStore(tmp_path / "store")
        self.stats: dict[str, dict] = {}

    def add(self, item: dict, triage=None, agent_s: float | None = None, cost: float = 0.01) -> "Run":
        when = datetime.fromisoformat(item.get("detected_at") or item["at"])
        handle(item, self.store, triage or fixed(), Tools, lambda: when)
        if agent_s is not None:
            self.stats[item["candidate_id"]] = {"seconds": agent_s, "cost_usd": cost}
        return self

    def rows(self, stats: bool = True) -> list[dict]:
        return run_log.card_rows(self.store.all(), self.stats if stats else None)


def label(lid: str, kind: str, start: float, end: float, camera: str = "CAM-A", real: bool = True) -> Label:
    return Label(lid, camera, kind, T0 + timedelta(seconds=start), T0 + timedelta(seconds=end), real, "note")


def event(result: dict, lid: str) -> dict:
    return next(e for e in result["events"] if e["event"] == lid)


def test_label_found_within_10_s(tmp_path):
    rows = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12)).rows()
    result = run_log.score(rows, [label("L1", "fight", 19, 25), label("L2", "fight", 21, 25)])
    near, far = event(result, "L1"), event(result, "L2")
    assert near["reached_a_person"] and near["time_to_alert_s"] == -7.0 and near["cards"] == ["A-001"]
    assert not far["reached_a_person"] and far["verdict"] == "missed by perception" and far["cards"] == []


def test_kind_and_camera_must_match(tmp_path):
    rows = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12)).rows()
    result = run_log.score(rows, [label("L1", "person_down", 0, 10), label("L2", "fight", 0, 10, camera="CAM-B")])
    assert not event(result, "L1")["cards"] and not event(result, "L2")["cards"]


def test_zone_cards_find_vehicle_and_person_labels(tmp_path):
    rows = Run(tmp_path).add(cand("CAM-A-Z1", "after_hours_activity", 30, ((20, 30),)), agent_s=0).rows()
    result = run_log.score(rows, [label("V", "after_hours_vehicle", 22, 28), label("P", "after_hours_person", 24, 29)])
    assert event(result, "V")["reached_a_person"] and event(result, "P")["reached_a_person"]
    assert rows[0]["matched_labels"] == ["V", "P"]


def test_time_to_alert_shown_first_vs_agent_first(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12), agent_s=9.0)
    run.add(cand("CAM-B-Z1", "after_hours_activity", 30, ((20, 30),), camera="CAM-B"), agent_s=12.5)
    result = run_log.score(run.rows(), [label("F", "fight", 5, 9), label("Z", "after_hours_vehicle", 25, 28, "CAM-B")])
    assert event(result, "F")["time_to_alert_s"] == 7.0  # shown first: the agent's seconds do not delay it
    assert event(result, "Z")["time_to_alert_s"] == 17.5  # agent first: 30 + 12.5 - 25


def test_label_found_through_an_update_takes_the_update_time(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12))
    run.add(update("CAM-A-F1", 70, ((60, 70),)))
    rows = run.rows()
    assert [s["row"] for s in rows[0]["shown"]] == ["release", "update"]
    result = run_log.score(rows, [label("L", "fight", 65, 68)])
    assert event(result, "L")["time_to_alert_s"] == 5.0


def test_label_found_through_a_follow_up_takes_its_visible_time(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-Z1", "after_hours_activity", 30, ((20, 30),)), fixed("dismiss", "low"), agent_s=8)
    run.add(cand("CAM-A-Z1#2", "after_hours_person", 200, ((190, 200),), follow_up_of="CAM-A-Z1"), agent_s=10)
    rows = run.rows()
    assert len(rows) == 1 and [f["alert"] for f in rows[0]["follow_ups"]] == ["A-002"]
    result = run_log.score(rows, [label("L", "after_hours_person", 192, 199)])
    assert event(result, "L")["time_to_alert_s"] == 18.0 and event(result, "L")["verdict"] == "escalate"


def test_updates_on_a_dismissed_card_are_not_shown(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-Z1", "after_hours_activity", 30, ((20, 30),)), fixed("dismiss", "low"))
    run.add(update("CAM-A-Z1", 60, ((50, 60),)))
    run.add(cand("CAM-A-Z1#2", "after_hours_activity", 200, ((190, 200),), follow_up_of="CAM-A-Z1"))
    run.add(update("CAM-A-Z1", 230, ((220, 230),)))
    rows = run.rows(stats=False)
    assert [(s["row"], s["visible"]) for s in rows[0]["shown"]] == [
        ("release", None), ("update", None), ("follow_up", at(200)), ("update", at(230))]
    result = run_log.score(rows, [label("A", "after_hours_vehicle", 52, 58), label("B", "after_hours_vehicle", 222, 228)])
    a, b = event(result, "A"), event(result, "B")
    assert a["cards"] == ["A-001"] and not a["reached_a_person"] and a["time_to_alert_s"] is None
    assert a["verdict"] == "dismiss"
    assert b["reached_a_person"] and b["time_to_alert_s"] == 8.0


def test_unmatched_cards_listed_apart(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12)).add(cand("CAM-B-D1", "person_down", 40, camera="CAM-B"))
    result = run_log.score(run.rows(), [label("L", "fight", 0, 10)])
    assert [u["card"] for u in result["unmatched"]] == ["A-002"]
    assert result["summary"]["unmatched_cards"] == 1
    assert not [k for k in result["summary"] if "false" in k]


def test_urgent_kept_and_missed(tmp_path):
    rows = Run(tmp_path).add(cand("CAM-A-D1", "person_down", 12)).rows()
    labels = [label("D", "person_down", 3, 8), label("F", "fight", 3, 8, camera="CAM-B"),
              label("X", "person_down", 300, 310, real=False)]
    s = run_log.score(rows, labels)["summary"]
    assert (s["urgent_events_kept_pct"], s["missed_urgent_events"], s["real_events_kept_pct"]) == (50.0, 1, 50.0)


def test_cards_reaching_a_person_and_reduction_vs_perception(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-Z1", "after_hours_activity", 30, ((20, 30),)), fixed("dismiss", "low"))
    run.add(cand("CAM-A-Z1#2", "after_hours_activity", 200, ((190, 200),), follow_up_of="CAM-A-Z1"))
    run.add(cand("CAM-B-Z1", "after_hours_activity", 40, ((30, 40),), camera="CAM-B"), fixed("dismiss", "low"))
    s = run_log.score(run.rows(), [])["summary"]
    assert (s["perception_alerts"], s["candidates"], s["cards"], s["follow_ups"]) == (2, 3, 2, 1)
    assert (s["alerts_sent_to_a_person"], s["alerts_reduction_pct"]) == (1, 66.7)
    assert (s["cards_reaching_a_person"], s["reduction_vs_perception_pct"]) == (1, 50.0)


def test_attached_alert_counts_and_is_shown_with_its_card(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12))
    down = cand("CAM-A-D1", "person_down", 20, ((5, 15),))
    down["perception"]["whole_scene"] = True
    run.add(down)
    rows = run.rows()
    assert rows[0]["perception_ids"] == ["CAM-A-F1", "CAM-A-D1"] and rows[0]["kinds"] == ["fight", "person_down"]
    assert [(s["row"], s["visible"]) for s in rows[0]["shown"]] == [("release", at(12)), ("attach", at(20))]
    assert run_log.score(rows, [])["summary"]["perception_alerts"] == 2


def test_card_row_keys(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-Z1", "after_hours_activity", 30, ((20, 30),)), fixed("dismiss", "low"), agent_s=8)
    run.add(cand("CAM-A-Z1#2", "after_hours_activity", 200, ((190, 200),), follow_up_of="CAM-A-Z1"), agent_s=10,
            cost=0.02)
    [row] = run.rows()
    assert set(row) == {"card", "perception_ids", "camera", "kind", "kinds", "title", "route", "perception_time",
                        "guard_visible", "agent_s", "verdict", "priority", "dismissed_by", "reason", "tools",
                        "cost_usd", "follow_ups", "shown", "matched_labels",
                        "perception_alert_ids", "perception_hint_keys", "perception_time_us", "guard_visible_us",
                        "explained_by", "rule_id"}
    assert set(row["follow_ups"][0]) == {"alert", "candidate_id", "perception_time", "guard_visible", "agent_s",
                                         "verdict", "priority", "dismissed_by", "reason", "tools", "cost_usd",
                                         "perception_alert_ids", "perception_hint_keys", "perception_time_us",
                                         "guard_visible_us", "explained_by", "rule_id"}
    assert (row["dismissed_by"], row["guard_visible"], row["tools"], row["cost_usd"]) == ("agent", None, ["roster"], 0.03)
    assert row["follow_ups"][0]["guard_visible"] == "2026-01-10T02:03:30"
    assert run_log.score([row], [])["summary"]["agent_cost_usd"] == 0.03
    assert run.rows(stats=False)[0]["cost_usd"] is None


def test_run_log_round_trip_gives_the_same_kpis(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12), agent_s=9)
    run.add(update("CAM-A-F1", 70, ((60, 70),)))
    labels = [label("F", "fight", 5, 9), label("G", "fight", 64, 66)]
    rows = run.rows()
    result = run_log.score(rows, labels)
    run_log.write(tmp_path / "run_log.jsonl", rows)
    again = run_log.read(tmp_path / "run_log.jsonl")
    assert again == rows and run_log.score(again, labels) == result
    assert again[0]["matched_labels"] == ["F", "G"]


def test_write_refuses_an_existing_log(tmp_path):
    path = tmp_path / "run_log.jsonl"
    path.write_text("")
    with pytest.raises(SystemExit) as err:
        run_log.write(path, [])
    assert str(err.value) == f"{path} already exists."


# --- session 2: object hints are not perception alerts ----------------------------------------------
def test_hint_cards_are_not_perception_alerts(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-F1", "person_down", 12))
    hint = cand("CAM-A-hint-0033", "unattended_object", 370, ((330, 340),), route="agent_first")
    hint["perception"]["cls"] = "object_hint"
    run.add(hint)
    s = run_log.score(run.rows(), [])["summary"]
    assert s["perception_alerts"] == 1
    assert (s["cards_reaching_a_person"], s["cards"], s["candidates"]) == (2, 2, 2)
    assert s["reduction_vs_perception_pct"] == -100.0


# --- session 2: "no alert" and "absorbed" ----------------------------------------------------------
def test_lookalike_with_no_alert_says_no_alert(tmp_path):
    rows = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12)).rows()
    e = event(run_log.score(rows, [label("X", "fight", 300, 310, real=False)]), "X")
    assert (e["verdict"], e["correct"], e["reached_a_person"], e["cards"]) == ("no alert", True, False, [])


def test_real_event_with_no_alert_is_missed_by_perception(tmp_path):
    rows = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12)).rows()
    e = event(run_log.score(rows, [label("R", "fight", 300, 310)]), "R")
    assert (e["verdict"], e["correct"], e["reached_a_person"]) == ("missed by perception", False, False)


def updated_fight(tmp_path) -> list[dict]:
    """A fight card escalated at release (piece 0-10 s), then an update at 205 s showing the piece 195-205 s."""
    run = Run(tmp_path).add(cand("CAM-A-F1", "fight", 12))
    run.add(update("CAM-A-F1", 205, ((195, 205),)))
    return run.rows()


def test_lookalike_found_only_through_updates_is_absorbed(tmp_path):
    result = run_log.score(updated_fight(tmp_path), [label("L1", "fight", 0, 10),
                                                     label("L2", "fight", 200, 205, real=False)])
    e = event(result, "L2")
    assert (e["verdict"], e["correct"], e["reached_a_person"], e["cards"]) == ("absorbed", None, True, ["A-001"])
    assert event(result, "L1")["verdict"] == "escalate" and event(result, "L1")["correct"] is True


def test_lookalike_found_by_a_follow_up_is_not_absorbed(tmp_path):
    run = Run(tmp_path).add(cand("CAM-A-Z1", "after_hours_activity", 30, ((20, 30),)))
    run.add(cand("CAM-A-Z1#2", "after_hours_person", 200, ((190, 200),), follow_up_of="CAM-A-Z1"))
    e = event(run_log.score(run.rows(), [label("L", "after_hours_person", 192, 198, real=False)]), "L")
    assert (e["verdict"], e["correct"], e["reached_a_person"]) == ("escalate", False, True)


def test_real_event_found_only_through_updates_is_never_absorbed(tmp_path):
    result = run_log.score(updated_fight(tmp_path), [label("R", "fight", 200, 205)])
    e = event(result, "R")
    assert (e["verdict"], e["correct"], e["reached_a_person"]) == ("escalate", True, True)
    assert result["summary"]["real_events_kept_pct"] == 100.0


def _ev(eid: str, correct, verdict: str = "escalate") -> dict:
    return {"event": eid, "camera": "CAM-A", "type": "after_hours_vehicle", "first_seen": "13:54:19", "real": False,
            "verdict": verdict, "reached_a_person": True, "correct": correct, "time_to_alert_s": 5.0}


def test_aggregate_counts_absorbed_apart(capsys):
    import evaluate
    runs = [{"summary": {}, "events": [_ev("E", c, v)]}
            for c, v in ((True, "dismiss"), (None, "absorbed"), (False, "escalate"))]
    agg = evaluate.aggregate(runs)
    [e] = agg["events"]
    assert (e["correct"], e["of"], e["absorbed"]) == (1, 2, 1)
    evaluate.print_aggregate(agg)
    assert "1/2 (+1 absorbed)" in capsys.readouterr().out


def test_print_table_marks_absorbed_with_a_dash(capsys):
    import evaluate
    evaluate.print_table({"summary": {}, "events": [_ev("E", None, "absorbed")]})
    lines = capsys.readouterr().out.splitlines()
    assert "absorbed" in lines[1] and lines[1].split()[-1] == "-"


def test_absorbed_event_prints_no_time_to_alert(capsys):
    import evaluate
    absorbed = _ev("E", None, "absorbed")  # reached a person at 5.0 s, but only through another event's card
    evaluate.print_table({"summary": {}, "events": [absorbed]})
    line = capsys.readouterr().out.splitlines()[1]
    assert "5.0" not in line.split() and line.split()[-2:] == ["-", "-"]
    agg = evaluate.aggregate([{"summary": {}, "events": [absorbed]},
                              {"summary": {}, "events": [{**_ev("E", True), "time_to_alert_s": 7.0}]}])
    assert agg["events"][0]["times_to_alert_s"] == [None, 7.0]
    evaluate.print_aggregate(agg)
    assert "-, 7.0" in capsys.readouterr().out
