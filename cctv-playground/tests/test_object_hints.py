"""Object hints (session 2, item 4): perception's unattended-object sightings outside its object rule, from
status.json, delivered as agent-first unattended_object candidates. No API call."""
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic_ai import models

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.linking import find_card  # noqa: E402
from cctv_playground.perception import (  # noqa: E402
    US, PerceptionDetector, hint_deliveries, hint_groups, is_hint, is_hint_id, object_hints,
)
from perception_helpers import FIXTURES, handoff, hint_files, memory_site  # noqa: E402

models.ALLOW_MODEL_REQUESTS = False


def g299_hints() -> list[dict]:
    status = json.loads((FIXTURES / "status_G299.json").read_text())
    calls = [{"key": h["key"], "start_us": h["window"] * 10 * US, "end_us": (h["window"] + 1) * 10 * US,
              "frame_size": [1920, 1080]} for h in status["secondary"]]
    return object_hints(status, calls)


def retimed(starts: list[float], delay: float = 3.0) -> list[dict]:
    """The first G299 hint entries, moved to the given piece starts (s), each known `delay` s after its piece."""
    out = []
    for h, s in zip(g299_hints(), starts):
        w = int(s // 10)
        out.append({**h, "window": w, "key": f"G299|pilot|{int(s * US)}|v3", "start_us": int(s * US),
                    "end_us": int((s + 10) * US), "t_us": int((s + 10 + delay) * US)})
    return out


def seconds(us: int) -> float:
    return round(us / US, 3)


def test_g299_hints_group_into_five_candidates():
    assert [len(g) for g in hint_groups(g299_hints())] == [1, 1, 2, 4, 4]


def test_hint_release_30_s_after_the_piece_and_later_hints_are_updates():
    out = [hint_deliveries(g) for g in hint_groups(g299_hints())]
    releases = [d[0] for d in out]
    assert [d["type"] for d in releases] == ["release"] * 5
    assert [seconds(d["at_us"]) for d in releases] == [370, 700, 880, 990, 1140]
    assert [len(d["hints"]) for d in releases] == [1, 1, 1, 2, 3]
    updates = [d for ds in out for d in ds[1:]]
    assert [d["type"] for d in updates] == ["update"] * 4
    assert [seconds(d["at_us"]) for d in updates] == [893.723, 1005.285, 1043.369, 1143.184]


def test_g299_late_hints_stay_updates():
    """On the real timing no group lasts long enough for a follow-up: every update is under 120 s after release."""
    for group in hint_groups(g299_hints()):
        ds = hint_deliveries(group)
        assert all(d["n"] == 1 and d["type"] != "follow_up" for d in ds)
        assert all(d["at_us"] - ds[0]["at_us"] < 120 * US for d in ds)


def test_late_hint_of_a_group_is_a_follow_up():
    [group] = hint_groups(retimed([0, 50, 100, 150, 200]))
    ds = hint_deliveries(group)
    assert [(d["type"], d["n"], seconds(d["at_us"]), len(d["hints"])) for d in ds] == [
        ("release", 1, 40, 1), ("update", 1, 63, 1), ("update", 1, 113, 1),
        ("follow_up", 2, 190, 1), ("update", 2, 213, 1)]
    # exactly 120 s after the last release is a follow-up, 119.9 s is an update
    [g] = hint_groups(retimed([0, 50, 100], delay=0))
    g[2] = {**g[2], "t_us": g[0]["end_us"] + 30 * US + 120 * US}
    assert [d["type"] for d in hint_deliveries(g)] == ["release", "update", "follow_up"]
    g[2] = {**g[2], "t_us": g[0]["end_us"] + 30 * US + int(119.9 * US)}
    assert [d["type"] for d in hint_deliveries(g)] == ["release", "update", "update"]


def test_60_s_chains_61_s_does_not():
    assert [len(g) for g in hint_groups(retimed([0, 60, 120]))] == [3]
    assert [len(g) for g in hint_groups(retimed([0, 61, 122]))] == [1, 1, 1]
    assert [len(g) for g in hint_groups(retimed([0, 60, 121]))] == [2, 1]


def test_is_hint_id():
    assert is_hint_id("CAM-05-hint-0053") and is_hint_id("CAM-05-hint-0053#2")
    assert not is_hint_id("CAM-05-0001") and not is_hint_id("G509-0001") and not is_hint_id("CAM-05-hint-53")


# --- the detector ------------------------------------------------------------------------------------------
def hint_run(tmp_path: Path, duration: float = 1200, retime: list[float] | None = None):
    site = memory_site({"CAM-X": duration})
    run = handoff(tmp_path, {"CAM-X": []})
    hint_files(run / "CAM-X")
    if retime:
        status = json.loads((run / "CAM-X" / "status.json").read_text())
        hints = retimed(retime)
        status["secondary"] = [{k: v for k, v in h.items() if k not in ("start_us", "end_us", "frame_size")}
                               for h in hints]
        (run / "CAM-X" / "status.json").write_text(json.dumps(status))
        calls = [{"key": h["key"], "window": h["window"], "start_us": h["start_us"], "end_us": h["end_us"],
                  "frame_size": [1920, 1080]} for h in hints]
        (run / "CAM-X" / "calls.json").write_text(json.dumps({"calls": calls}))
    return site, run


def every(detector: PerceptionDetector, site) -> list[dict]:
    return detector.poll(site.start + timedelta(hours=1))


def test_detector_hint_candidate_shape(tmp_path):
    site, run = hint_run(tmp_path)
    items = every(PerceptionDetector(site, run), site)
    first = next(i for i in items if i.get("candidate_id") == "CAM-X-hint-0033")
    t0 = site.start
    assert (first["kind"], first["route"], first["zone"]) == ("unattended_object", "agent_first", "Zone CAM-X")
    assert first["first_seen"] == (t0 + timedelta(seconds=330)).isoformat()
    assert first["detected_at"] == (t0 + timedelta(seconds=370)).isoformat()
    p = first["perception"]
    assert set(p) == {"id", "cls", "verification", "verdict", "zoom", "sentence", "summary", "image", "box_px",
                      "frame_size", "whole_scene", "pieces"}
    assert (p["id"], p["cls"], p["verification"], p["verdict"], p["zoom"]) == \
        ("hint-0033", "object_hint", None, "OBJECT_LEFT", "Z2")
    assert (p["whole_scene"], p["box_px"], p["frame_size"]) == (False, None, [1920, 1080])
    assert p["pieces"] == [[(t0 + timedelta(seconds=330)).isoformat(), (t0 + timedelta(seconds=340)).isoformat()]]
    assert p["image"].startswith(str(run / "CAM-X" / "data" / "boards" / "G299"))
    assert is_hint(first) and "follow_up_of" not in first
    upd = next(i for i in items if i.get("update_id") == "CAM-X-hint-0084@893723000")
    assert upd["update_of"] == "CAM-X-hint-0084" and upd["perception"]["verification"] is None
    assert [c["candidate_id"] for c in items if "candidate_id" in c] == \
        ["CAM-X-hint-0033", "CAM-X-hint-0066", "CAM-X-hint-0084", "CAM-X-hint-0095", "CAM-X-hint-0110"]


def test_detector_hint_follow_up_ids(tmp_path):
    site, run = hint_run(tmp_path, retime=[0, 50, 100, 150, 200])
    items = every(PerceptionDetector(site, run), site)
    cands = [i for i in items if "candidate_id" in i]
    assert [c["candidate_id"] for c in cands] == ["CAM-X-hint-0000", "CAM-X-hint-0000#2"]
    follow = cands[1]
    assert follow["follow_up_of"] == "CAM-X-hint-0000" and follow["route"] == "agent_first"
    assert follow["detected_at"] == (site.start + timedelta(seconds=190)).isoformat()
    assert follow["first_seen"] == (site.start + timedelta(seconds=150)).isoformat()
    last = items[-1]
    assert last["update_of"] == "CAM-X-hint-0000" and last["at"] == (site.start + timedelta(seconds=213)).isoformat()


def test_hint_sentences_are_neutral(tmp_path):
    site, run = hint_run(tmp_path)
    items = every(PerceptionDetector(site, run), site)
    upd = next(i for i in items if i.get("update_id") == "CAM-X-hint-0095@1005285000")
    [answer] = upd["perception"]["answers"]
    assert "as the person walks away" in answer["sentence"] and "man" not in answer["sentence"].split()


def test_no_status_or_no_hints_changes_nothing(tmp_path):
    site = memory_site({"CAM-X": 1200})
    plain = handoff(tmp_path / "a", {"CAM-X": "Rest_FallOnFloor"})
    before = every(PerceptionDetector(site, plain), site)
    empty = handoff(tmp_path / "b", {"CAM-X": "Rest_FallOnFloor"})
    (empty / "CAM-X" / "status.json").write_text(json.dumps({"secondary": [], "not_shown": []}))
    assert every(PerceptionDetector(site, empty), site) == \
        json.loads(json.dumps(before).replace(str(plain), str(empty)))
    (empty / "CAM-X" / "status.json").write_text(json.dumps({"degraded": []}))  # no secondary at all
    assert len(every(PerceptionDetector(site, empty), site)) == len(before)


def test_hint_without_its_call_stops(tmp_path):
    site, run = hint_run(tmp_path)
    (run / "CAM-X" / "calls.json").unlink()
    with pytest.raises(SystemExit) as err:
        PerceptionDetector(site, run)
    assert str(err.value) == "CAM-X: object hint G299|pilot|330000000|v3 has no call in calls.json; it cannot be timed."


def test_hint_after_the_site_end_is_not_released(tmp_path):
    site, run = hint_run(tmp_path, duration=360)
    det = PerceptionDetector(site, run)
    det.poll(site.end)
    assert "CAM-X-hint-0033" in det.not_released()


def card(alert_id: str, candidate: dict) -> dict:
    return {"id": alert_id, "candidate": candidate, "attached": [], "status": "pending"}


def test_fall_never_lands_on_a_hint_card(tmp_path):
    site, run = hint_run(tmp_path)
    hint = next(i for i in every(PerceptionDetector(site, run), site) if i.get("candidate_id") == "CAM-X-hint-0033")
    hint = {**hint, "perception": {**hint["perception"], "whole_scene": True}}
    fall = {"candidate_id": "CAM-X-F-0001", "camera_id": "CAM-X", "zone": "Zone CAM-X", "kind": "person_down",
            "route": "shown_first", "first_seen": hint["first_seen"], "detected_at": hint["detected_at"],
            "perception": {**hint["perception"], "id": "F-0001", "cls": "person_down", "whole_scene": True}}
    assert find_card(fall, [card("A-001", hint)]) is None
    assert find_card(hint, [card("A-001", fall)]) is None
