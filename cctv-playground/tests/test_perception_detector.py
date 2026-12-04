"""PerceptionDetector: the hand-off folder as a timed stream of candidates and updates. No API call, no video."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.perception import PerceptionDetector, deliveries, perception_field, release_us  # noqa: E402
from cctv_playground.site import Label  # noqa: E402
from perception_helpers import FIXTURES, answer, handoff, incident, memory_site, piece, us  # noqa: E402

START = datetime(2026, 1, 10, 2, 0, 0)
FAR = START + timedelta(hours=2)


def fixture(source: str) -> list[dict]:
    return json.loads((FIXTURES / f"incidents_{source}.json").read_text(encoding="utf-8"))


def three_cameras(tmp_path: Path) -> tuple:
    site = memory_site({"CAM-A": 60, "CAM-B": 60, "CAM-C": 1300})
    run = handoff(tmp_path, {"CAM-A": "Fight_OneManDown", "CAM-B": "Rest_FallOnFloor", "CAM-C": "G509"})
    return site, run


def item_id(item: dict) -> str:
    return item.get("candidate_id") or item["update_id"]


def test_release_never_early(tmp_path):
    site = memory_site({"CAM-A": 60})
    run = handoff(tmp_path, {"CAM-A": "Fight_OneManDown"})
    first = fixture("Fight_OneManDown")[0]
    at = START + timedelta(microseconds=release_us(first))
    det = PerceptionDetector(site, run)
    assert det.poll(at - timedelta(microseconds=1)) == []
    ids = [c["candidate_id"] for c in det.poll(at)]
    assert "CAM-A-Fight_OneManDown-0001" in ids


def test_poll_returns_each_delivery_once_in_time_order(tmp_path):
    site, run = three_cameras(tmp_path)
    det = PerceptionDetector(site, run)
    items = det.poll(FAR)
    expected = sum(len(deliveries(i)) for s in ("Fight_OneManDown", "Rest_FallOnFloor", "G509") for i in fixture(s))
    assert len(items) == expected
    assert any("update_id" in i for i in items) and any("candidate_id" in i for i in items)
    times = [i.get("detected_at") or i["at"] for i in items]
    assert times == sorted(times)
    assert det.poll(FAR) == []
    restarted = PerceptionDetector(site, run, already_fired={item_id(i) for i in items})
    assert restarted.poll(FAR) == []


def test_due_times_are_the_delivery_times(tmp_path):
    site, run = three_cameras(tmp_path)
    det = PerceptionDetector(site, run)
    times = det.due_times()
    assert times == sorted(set(times))
    for t in times:
        assert det.poll(t), t  # something is due at each of them


def test_candidate_shape(tmp_path):
    site = memory_site({"CAM-A": 60})
    run = handoff(tmp_path, {"CAM-A": "Fight_OneManDown"})
    cand = next(c for c in PerceptionDetector(site, run).poll(FAR) if c.get("candidate_id") == "CAM-A-Fight_OneManDown-0001")
    assert set(cand) == {"candidate_id", "camera_id", "zone", "kind", "route", "first_seen", "detected_at", "perception"}
    assert (cand["camera_id"], cand["zone"], cand["kind"], cand["route"]) == ("CAM-A", "Zone CAM-A", "fight", "shown_first")
    assert cand["first_seen"] == "2026-01-10T02:00:00" and cand["detected_at"] == "2026-01-10T02:00:16"
    assert cand["perception"]["image"].startswith(str(run / "CAM-A" / "data" / "boards"))


def test_update_shape(tmp_path):
    site = memory_site({"CAM-B": 60})
    run = handoff(tmp_path, {"CAM-B": "Rest_FallOnFloor"})
    upd = next(i for i in PerceptionDetector(site, run).poll(FAR) if "update_id" in i)
    assert set(upd) == {"update_id", "update_of", "camera_id", "at", "perception"}
    assert upd["update_id"] == "CAM-B-Rest_FallOnFloor-0001@26860000"
    assert upd["update_of"] == "CAM-B-Rest_FallOnFloor-0001" and upd["at"] == "2026-01-10T02:00:26"
    assert set(upd["perception"]) == {"id", "pieces", "answers", "verification"}
    assert upd["perception"]["pieces"] == [["2026-01-10T02:00:10", "2026-01-10T02:00:20"]]
    assert set(upd["perception"]["answers"][0]) == {"verdict", "zoom", "sentence", "summary"}


def test_candidates_do_not_depend_on_labels(tmp_path):
    run = handoff(tmp_path, {"CAM-A": "Fight_OneManDown", "CAM-B": "Rest_FallOnFloor"})
    labels = [Label("CAM-A-1", "CAM-A", "fight", START, START + timedelta(seconds=9), True, "two people fight")]
    with_labels = PerceptionDetector(memory_site({"CAM-A": 60, "CAM-B": 60}, labels=labels), run).poll(FAR)
    without = PerceptionDetector(memory_site({"CAM-A": 60, "CAM-B": 60}), run).poll(FAR)
    assert with_labels == without
    assert "two people fight" not in json.dumps(with_labels) and '"real"' not in json.dumps(with_labels)


def test_candidate_never_holds_later_answers(tmp_path):
    site = memory_site({"CAM-B": 60})
    run = handoff(tmp_path, {"CAM-B": "Rest_FallOnFloor"})
    inc = fixture("Rest_FallOnFloor")[0]
    cand = next(c for c in PerceptionDetector(site, run).poll(FAR) if c.get("candidate_id") == "CAM-B-Rest_FallOnFloor-0001")
    t = release_us(inc)
    assert cand["perception"] == perception_field(inc, t, START, run / "CAM-B", deliveries(inc)[0]["evidence"])
    later = [a["reason"] for a in inc["answers"] if a["response_us"] > t]
    assert later
    text = json.dumps(cand)
    for reason in later:
        assert reason[:40] not in text


def test_origin_from_run_json_else_camera_start(tmp_path):
    site = memory_site({"CAM-A": 60, "CAM-B": 60})
    run = handoff(tmp_path, {"CAM-A": "Fight_OneManDown", "CAM-B": "Fight_OneManDown"},
                  origins={"CAM-A": "2026-01-10T02:05:00", "CAM-B": None})
    (run / "CAM-B" / "run.json").unlink()  # no run.json at all: the camera start too
    firsts = {c["camera_id"]: c["detected_at"] for c in reversed(PerceptionDetector(site, run).poll(FAR))
              if c.get("candidate_id", "").endswith("-0001")}
    assert firsts == {"CAM-A": "2026-01-10T02:05:16", "CAM-B": "2026-01-10T02:00:16"}


def test_unknown_camera_folder_stops(tmp_path):
    run = handoff(tmp_path, {"CAM-Z": "Fight_OneManDown"})
    with pytest.raises(SystemExit) as err:
        PerceptionDetector(memory_site({"CAM-A": 60}), run)
    assert str(err.value) == "perception_runs folder CAM-Z is not a camera of Test site: CAM-A"


def test_camera_folder_without_incidents_stops(tmp_path):
    (tmp_path / "run" / "CAM-A").mkdir(parents=True)
    with pytest.raises(SystemExit) as err:
        PerceptionDetector(memory_site({"CAM-A": 60}), tmp_path / "run")
    assert "CAM-A has no incidents.json" in str(err.value)


def test_empty_incidents_give_nothing(tmp_path):
    det = PerceptionDetector(memory_site({"CAM-A": 1300}), handoff(tmp_path, {"CAM-A": "G299"}))
    assert det.due_times() == [] and det.poll(FAR) == [] and det.not_released() == []


def test_follow_up_ids_and_link_to_first(tmp_path):
    long_fall = incident("person_down", [piece(10), piece(140)])
    det = PerceptionDetector(memory_site({"CAM-A": 300}), handoff(tmp_path, {"CAM-A": [long_fall]}))
    cands = [c for c in det.poll(FAR) if "candidate_id" in c]
    assert [c["candidate_id"] for c in cands] == ["CAM-A-X-0001", "CAM-A-X-0001#2"]
    assert "follow_up_of" not in cands[0] and cands[1]["follow_up_of"] == "CAM-A-X-0001"
    assert cands[1]["first_seen"] == "2026-01-10T02:02:10" and cands[1]["detected_at"] == "2026-01-10T02:02:20"


def test_label_only_follow_up_uses_the_latest_piece(tmp_path):
    zone = incident("intrusion", [piece(190)], [answer(194, "k194"), answer(224, "k224", reason="A man climbs in.")],
                    labels=[(194, "not_confirmed"), (224, "confirmed")])
    det = PerceptionDetector(memory_site({"CAM-C": 300}), handoff(tmp_path, {"CAM-C": [zone]}))
    first, follow = [c for c in det.poll(FAR) if "candidate_id" in c]
    assert (first["kind"], first["route"]) == ("after_hours_activity", "agent_first")
    assert (follow["kind"], follow["candidate_id"]) == ("after_hours_person", "CAM-C-X-0001#2")
    assert follow["perception"]["pieces"] == first["perception"]["pieces"] == [["2026-01-10T02:03:00",
                                                                               "2026-01-10T02:03:10"]]
    assert follow["first_seen"] == "2026-01-10T02:03:00"
    assert follow["perception"]["sentence"] == "A person climbs in."


def test_not_released_and_cost(tmp_path):
    site = memory_site({"CAM-A": 60})
    run = handoff(tmp_path, {"CAM-A": "Fight_OneManDown"})
    (run / "CAM-A" / "run.json").write_text(json.dumps({"camera": "CAM-A", "origin": None, "cost_usd": 0.0123}))
    det = PerceptionDetector(site, run)
    assert det.cost_usd == pytest.approx(0.0123)
    assert len(det.not_released()) == 4
    det.poll(START + timedelta(seconds=17))
    assert sorted(det.not_released()) == ["CAM-A-Fight_OneManDown-0003", "CAM-A-Fight_OneManDown-0004"]


def test_not_released_counts_alerts_not_updates(tmp_path):
    det = PerceptionDetector(memory_site({"CAM-B": 60}), handoff(tmp_path, {"CAM-B": "Rest_FallOnFloor"}))
    assert sorted(det.not_released()) == ["CAM-B-Rest_FallOnFloor-0001", "CAM-B-Rest_FallOnFloor-0002"]


def test_cameras_read_from_the_run(tmp_path):
    det = PerceptionDetector(memory_site({"CAM-A": 60, "CAM-B": 60}), handoff(tmp_path, {"CAM-B": "G299"}))
    assert det.cameras == ["CAM-B"]
