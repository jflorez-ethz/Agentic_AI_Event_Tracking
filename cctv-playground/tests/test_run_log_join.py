"""The run log can be joined with the perception registry (site rules design, section 9, job 1). No API call.

Each card and follow-up row carries the perception chain's incident ids as written (a hint card carries its hint
keys instead) and, next to each wall-clock time, the exact video time in microseconds. The wall-clock strings are
cut to the second, so the exact times come from the adapter's side table, PerceptionDetector.join_index().
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import evaluate  # noqa: E402
from agentlab import run_log  # noqa: E402
from cctv_playground.alerts import AlertStore  # noqa: E402
from cctv_playground.perception import (  # noqa: E402
    PerceptionDetector, deliveries, hint_deliveries, hint_groups, object_hints, release_us,
)
from cctv_playground.routes import handle  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from golden_helpers import build_site  # noqa: E402
from perception_helpers import FIXTURES, handoff, hint_files, memory_site  # noqa: E402

T0 = datetime(2026, 1, 10, 2, 0, 0)
FAR = T0 + timedelta(hours=2)
S = 1_000_000
NEW_ROW = {"perception_alert_ids", "perception_hint_keys", "perception_time_us", "guard_visible_us"}
NEW_SHOWN = {"at_us", "visible_us", "spans_us"}


def at(s: float) -> str:
    return (T0 + timedelta(seconds=s)).isoformat(timespec="seconds")


def item_id(item: dict) -> str:
    return item.get("candidate_id") or item["update_id"]


# --- the adapter's side table -----------------------------------------------------------------------
def test_join_index_holds_exact_times(tmp_path):
    site = memory_site({"CAM-B": 60})
    run = handoff(tmp_path, {"CAM-B": "Rest_FallOnFloor"})
    inc = json.loads((FIXTURES / "incidents_Rest_FallOnFloor.json").read_text())[0]
    det = PerceptionDetector(site, run)
    join = det.join_index()
    release = join["CAM-B-Rest_FallOnFloor-0001"]
    assert release["at_us"] == release_us(inc) and release["at_us"] % S != 0  # exact, not cut to the second
    assert release["alert_id"] == "Rest_FallOnFloor-0001" == inc["id"] and release["hint_keys"] == []
    assert release["pieces_us"] == [[e["start_us"], e["end_us"]] for e in deliveries(inc)[0]["evidence"]]
    update = join["CAM-B-Rest_FallOnFloor-0001@26860000"]
    assert update == {"at_us": 26_860_000, "pieces_us": [[10 * S, 20 * S]], "alert_id": "Rest_FallOnFloor-0001",
                      "hint_keys": []}
    assert set(join) == {item_id(i) for i in det.poll(FAR)}  # one entry per delivery


def test_hint_entries_carry_their_keys(tmp_path):
    site = memory_site({"CAM-X": 1200})
    run = handoff(tmp_path, {"CAM-X": []})
    hint_files(run / "CAM-X")
    status = json.loads((run / "CAM-X" / "status.json").read_text())
    calls = json.loads((run / "CAM-X" / "calls.json").read_text())["calls"]
    first = hint_deliveries(hint_groups(object_hints(status, calls))[0])[0]
    join = PerceptionDetector(site, run).join_index()
    release = join["CAM-X-hint-0033"]
    assert release["alert_id"] is None
    assert release["hint_keys"] == [h["key"] for h in first["hints"]] and release["hint_keys"]
    assert release["at_us"] == first["at_us"] == 370 * S and release["pieces_us"] == [[330 * S, 340 * S]]
    update = join["CAM-X-hint-0084@893723000"]
    assert update["at_us"] == 893_723_000 and len(update["hint_keys"]) == 1
    assert update["hint_keys"][0] not in release["hint_keys"]


def test_candidates_keep_their_keys(tmp_path):
    site = memory_site({"CAM-A": 60, "CAM-B": 60})
    run = handoff(tmp_path, {"CAM-A": "Fight_OneManDown", "CAM-B": "Rest_FallOnFloor"})
    plain = PerceptionDetector(site, run).poll(FAR)
    det = PerceptionDetector(site, run)
    det.join_index()["CAM-B-Rest_FallOnFloor-0001"]["at_us"] = 0  # a copy: changing it changes nothing
    assert det.poll(FAR) == plain
    assert det.join_index()["CAM-B-Rest_FallOnFloor-0001"]["at_us"] != 0
    assert all("at_us" not in json.dumps(i) for i in plain)


# --- rows built from the store and the side table ------------------------------------------------------
CLS = {"person_down": "person_down", "fight": "fight", "unattended_object": "object_left",
       "after_hours_person": "intrusion", "after_hours_activity": "intrusion"}
ZONE = ("after_hours_person", "after_hours_activity")


def cand(cid: str, kind: str, release_s: float, pieces=((0, 10),), camera: str = "CAM-A", cls: str | None = None,
         **extra) -> dict:
    c = {"candidate_id": cid, "camera_id": camera, "zone": "Yard", "kind": kind,
         "route": "agent_first" if kind in ZONE or cls == "object_hint" else "shown_first",
         "first_seen": at(pieces[0][0]), "detected_at": at(release_s),
         "perception": {"id": cid.split("#")[0].removeprefix(f"{camera}-"), "cls": cls or CLS[kind],
                        "verification": None, "verdict": None, "zoom": "Z1", "sentence": "Seen.", "summary": None,
                        "image": None, "box_px": [0, 0, 9, 9], "frame_size": [384, 288], "whole_scene": False,
                        "pieces": [[at(a), at(b)] for a, b in pieces]}}
    c.update(extra)
    return c


def update(of: str, at_us: int, pieces, camera: str = "CAM-A") -> dict:
    return {"update_id": f"{of}@{at_us}", "update_of": of, "camera_id": camera, "at": at(at_us // S),
            "perception": {"id": of, "pieces": [[at(a), at(b)] for a, b in pieces], "answers": [],
                           "verification": None}}


def entry(at_us: int, pieces=((0, 10),), alert_id: str | None = None, hint_keys=()) -> dict:
    return {"at_us": at_us, "pieces_us": [[a * S, b * S] for a, b in pieces], "alert_id": alert_id,
            "hint_keys": list(hint_keys)}


def fixed(verdict: str = "escalate", priority: str = "high"):
    def triage(candidate, tools, open_alerts):
        return {"verdict": verdict, "priority": priority, "reason": f"{verdict} by the agent.", "evidence": [],
                "linked_to": None}
    return triage


class Tools:
    def __init__(self):
        self.trace = []


def store_of(tmp_path: Path, items: list[tuple[dict, object]]) -> AlertStore:
    store = AlertStore(tmp_path / "store")
    for item, triage in items:
        when = datetime.fromisoformat(item.get("detected_at") or item["at"])
        handle(item, store, triage or fixed(), Tools, lambda: when)
    return store


def test_rows_carry_ids_and_video_times(tmp_path):
    down = cand("CAM-A-D1", "person_down", 20, ((5, 15),))
    down["perception"]["whole_scene"] = True  # the same event seen on the whole scene: attached to the card
    store = store_of(tmp_path, [(cand("CAM-A-F1", "fight", 12), None), (down, None),
                                (update("CAM-A-F1", 70_500_000, ((60, 70),)), None)])
    join = {"CAM-A-F1": entry(12_300_000, alert_id="F1"), "CAM-A-D1": entry(20_400_000, ((5, 15),), "D1"),
            "CAM-A-F1@70500000": entry(70_500_000, ((60, 70),), "F1")}
    [row] = run_log.card_rows(store.all(), None, join=join)
    assert row["perception_ids"] == ["CAM-A-F1", "CAM-A-D1"]         # the playground's ids, as before
    assert row["perception_alert_ids"] == ["F1", "D1"]               # the chain's ids, as written
    assert row["perception_hint_keys"] == []
    assert (row["perception_time"], row["perception_time_us"]) == (at(12), 12_300_000)
    assert (row["guard_visible"], row["guard_visible_us"]) == (at(12), 12_300_000)  # shown first: at once
    assert [(s["row"], s["at_us"], s["visible_us"], s["spans_us"]) for s in row["shown"]] == [
        ("release", 12_300_000, 12_300_000, [[0, 10 * S]]),
        ("attach", 20_400_000, 20_400_000, [[5 * S, 15 * S]]),
        ("update", 70_500_000, 70_500_000, [[60 * S, 70 * S]])]
    assert all(set(s) == {"row", "at", "visible", "verdict", "spans"} | NEW_SHOWN for s in row["shown"])


def test_agent_first_rows_add_the_agents_seconds(tmp_path):
    first = cand("CAM-A-Z1", "after_hours_activity", 30, ((20, 30),))
    follow = cand("CAM-A-Z1#2", "after_hours_person", 200, ((190, 200),), follow_up_of="CAM-A-Z1")
    store = store_of(tmp_path, [(first, fixed("dismiss", "low")), (update("CAM-A-Z1", 60_250_000, ((50, 60),)), None),
                                (follow, None), (update("CAM-A-Z1", 230_750_000, ((220, 230),)), None)])
    join = {"CAM-A-Z1": entry(30_100_000, ((20, 30),), "Z1"), "CAM-A-Z1#2": entry(200_900_000, ((190, 200),), "Z1"),
            "CAM-A-Z1@60250000": entry(60_250_000, ((50, 60),), "Z1"),
            "CAM-A-Z1@230750000": entry(230_750_000, ((220, 230),), "Z1")}
    stats = {"CAM-A-Z1": {"seconds": 8.0, "cost_usd": 0.01}, "CAM-A-Z1#2": {"seconds": 10.25, "cost_usd": 0.01}}
    [row] = run_log.card_rows(store.all(), stats, join=join)
    assert (row["perception_time_us"], row["guard_visible"], row["guard_visible_us"]) == (30_100_000, None, None)
    [f] = row["follow_ups"]
    assert set(f) >= NEW_ROW and f["perception_alert_ids"] == ["Z1"]
    assert f["perception_time_us"] == 200_900_000 and f["guard_visible_us"] == 200_900_000 + 10_250_000
    assert [(s["row"], s["at_us"], s["visible_us"]) for s in row["shown"]] == [
        ("release", 30_100_000, None), ("update", 60_250_000, None),   # hidden: the card was dismissed
        ("follow_up", 200_900_000, 211_150_000), ("update", 230_750_000, 230_750_000)]
    assert row["shown"][2]["spans_us"] == [[190 * S, 200 * S]]


def test_hint_card_carries_hint_keys_instead(tmp_path):
    hint = cand("CAM-A-hint-0033", "unattended_object", 370, ((330, 340),), cls="object_hint")
    late = update("CAM-A-hint-0033", 395_000_000, ((380, 390),))
    store = store_of(tmp_path, [(hint, None), (late, None)])
    join = {"CAM-A-hint-0033": entry(370 * S, ((330, 340),), None, ["CAM-A|run|330000000|v3"]),
            "CAM-A-hint-0033@395000000": entry(395 * S, ((380, 390),), None, ["CAM-A|run|380000000|v3"])}
    [row] = run_log.card_rows(store.all(), None, join=join)
    assert row["perception_alert_ids"] == []
    assert row["perception_hint_keys"] == ["CAM-A|run|330000000|v3", "CAM-A|run|380000000|v3"]
    assert row["perception_ids"] == ["CAM-A-hint-0033"]


def test_rows_without_the_side_table(tmp_path):
    first = cand("CAM-A-Z1", "after_hours_activity", 30, ((20, 30),))
    follow = cand("CAM-A-Z1#2", "after_hours_person", 200, ((190, 200),), follow_up_of="CAM-A-Z1")
    store = store_of(tmp_path, [(first, None), (follow, None)])
    [row] = run_log.card_rows(store.all(), None)
    assert set(row) >= NEW_ROW and set(row["follow_ups"][0]) >= NEW_ROW
    assert row["perception_alert_ids"] == ["Z1"] and row["perception_hint_keys"] == []
    assert row["perception_time_us"] is None and row["guard_visible_us"] is None
    assert all((s["at_us"], s["visible_us"], s["spans_us"]) == (None, None, None) for s in row["shown"])
    assert row["guard_visible"] == at(30)  # the wall-clock fields are as before


# --- end to end: the replay's run log against the hand-off files ---------------------------------------
@pytest.fixture(scope="module")
def replayed(tmp_path_factory):
    index, run = build_site(tmp_path_factory.mktemp("join_site"))
    return index, run, evaluate.run_perception(str(index), run)


def test_every_row_joins_with_the_hand_off_files(replayed):
    index, run, result = replayed
    incident_ids = {cam.name: {i["id"] for i in json.loads((cam / "incidents.json").read_text())}
                    for cam in run.iterdir() if cam.is_dir()}
    hint_keys = {h["key"] for h in json.loads((run / "CAM-D" / "status.json").read_text())["secondary"]
                 if h.get("kind") == "object_hint"}
    assert len(result["cards"]) > 5
    for row in result["cards"]:
        for r in [row, *row["follow_ups"]]:
            assert set(r["perception_alert_ids"]) <= incident_ids[row["camera"]]
            assert set(r["perception_hint_keys"]) <= hint_keys
            assert bool(r["perception_alert_ids"]) != bool(r["perception_hint_keys"])  # one or the other
    fall = next(r for r in result["cards"] if r["camera"] == "CAM-B")
    first = json.loads((run / "CAM-B" / "incidents.json").read_text())[0]
    assert fall["perception_time_us"] == first["clock"]["incident_us"] == fall["guard_visible_us"]
    assert 26_860_000 in [s["at_us"] for s in fall["shown"] if s["row"] == "update"]


def test_video_times_agree_with_the_wall_clock(replayed):
    index, _, result = replayed
    start = load_site(index).start

    def wall(us: int) -> str:
        return (start + timedelta(microseconds=us)).isoformat(timespec="seconds")

    for row in result["cards"]:
        for r in [row, *row["follow_ups"]]:
            assert wall(r["perception_time_us"]) == r["perception_time"]
        for s in row["shown"]:
            assert wall(s["at_us"]) == s["at"], (row["card"], s)
            assert [[wall(a), wall(b)] for a, b in s["spans_us"]] == s["spans"]
            assert (s["visible_us"] is None) == (s["visible"] is None)
