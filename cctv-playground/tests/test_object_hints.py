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


# --- end to end on a built site (session 2, Task 4) ------------------------------------------------------
@pytest.fixture(scope="module")
def hint_site(tmp_path_factory):
    """(site index, perception run folder): one camera CAM-H, 1200 s, with the G299 hints."""
    import os
    import subprocess
    import textwrap
    d = tmp_path_factory.mktemp("hint_site")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=1:d=1200",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(d / "h.mp4")], check=True)
    (d / "access.csv").write_text("time,door,badge,holder,result\n")
    (d / "roster.csv").write_text("start,end,who,role,zones,note\n")
    (d / "procedures.md").write_text("Test procedures.\n")
    (d / "site.yaml").write_text(textwrap.dedent("""
        site: {name: Hint test site, start: "2026-01-10T02:00:00", duration_s: 1200, fps: 1, size: [160, 90]}
        context: {access_log: access.csv, roster: roster.csv, procedures: procedures.md}
        cameras:
          - id: CAM-H
            zone: Waiting area
            source: h.mp4
            labels:
              - {type: unattended_object, start: 335, end: 345, real: true, note: LABEL NOTE bag}
              - {type: unattended_object, start: 600, end: 605, real: false, note: LABEL NOTE look-alike}
    """))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py"), str(d / "site.yaml")], check=True,
                   capture_output=True, env={**os.environ, "CCTV_PLAYGROUND_NO_TEXT": "1"})
    run = handoff(d, {"CAM-H": []})
    hint_files(run / "CAM-H")
    return d / "site" / "index.json", run


def test_stub_run_scores_a_hint_card(hint_site):
    import evaluate
    index, run = hint_site
    result = evaluate.run_perception(str(index), run)
    cards = result["cards"]
    assert len(cards) == 5
    assert all(c["route"] == "agent_first" and c["verdict"] == "escalate" and c["kind"] == "unattended_object"
               for c in cards)
    assert result["summary"]["perception_alerts"] == 0
    events = {e["event"]: e for e in result["events"]}
    assert events["CAM-H-1"]["reached_a_person"] and events["CAM-H-1"]["time_to_alert_s"] == 35.0


def test_scripted_agent_cannot_dismiss_a_hint_without_a_second_look(hint_site, tmp_path):
    import evaluate
    from agentlab import run_log
    from agentlab.triage_agent import AgentTriage
    from test_triage_agent import FakeChecker, scripted
    index, run = hint_site
    triage = AgentTriage(run_dir=tmp_path / "agent", checker_factory=lambda kind, tag: FakeChecker())
    out = scripted(("OUTPUT", {"verdict": "dismiss", "priority": "low", "reason": "The bag looks attended to."}))
    with triage.perception_agent.override(model=out):
        result = evaluate.run_perception(str(index), run, triage_fn=triage, keep_run=True)
    first = next(c for c in result["cards"] if c["card"] == "A-001")
    assert (first["verdict"], first["priority"]) == ("escalate", "medium")
    assert triage.stats["CAM-H-hint-0033"]["overrides"] == ["hint without second look"]
    [row] = [r for r in run_log.read(tmp_path / "agent" / "run_log.jsonl") if r["card"] == "A-001"]
    assert (row["verdict"], row["priority"]) == ("escalate", "medium")


def test_stub_run_lookalike_with_no_hint_says_no_alert(hint_site):
    import evaluate
    index, run = hint_site
    e = next(e for e in evaluate.run_perception(str(index), run)["events"] if e["event"] == "CAM-H-2")
    assert (e["verdict"], e["correct"], e["reached_a_person"]) == ("no alert", True, False)
