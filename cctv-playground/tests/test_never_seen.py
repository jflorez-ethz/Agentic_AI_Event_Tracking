"""scripts/never_seen.py: an evaluation run folder of the perception chain (text only) becomes a perception run
and a site index with neutral camera ids, and replays through linking and routes. No API call, no video read."""
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import never_seen  # noqa: E402
from cctv_playground.perception import PerceptionDetector  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402

US = 1_000_000
OBJ, FALL = "ABODA_video2.avi_0", "Le2i_fall.avi_0"


def _incident(cam: str, n: int, full_frame: bool) -> dict:
    """A person_down alert of the chain on the piece 0-10 s, answered at 13 s (as in results/<unit>.json)."""
    key = f"{cam}|eval|0|v3"
    board = {"path": f"data/boards/{cam}/abc.jpg", "sha256": "abc", "window": 0, "zoom": "V" if full_frame else "Z1"}
    clock = {"window_end_us": 10 * US, "local_decision_us": 10 * US, "sent_us": 10 * US, "response_us": 13 * US,
             "incident_us": 13 * US}
    finding = {"verdict": "PERSON_DOWN", "region": board["zoom"], "reason": "A person falls and stays on the floor."}
    return {
        "id": f"{cam}-{n:04d}", "cls": "person_down", "camera": cam, "cells": [5], "opened_us": 0,
        "last_end_us": 10 * US, "state": "open", "pre_alert_at_us": None, "verification": None,
        "anchor": [] if full_frame else [5], "full_frame": full_frame, "source": "model", "follows": None,
        "evidence": [{"window": 0, "rule": "model", "start_us": 0, "end_us": 10 * US, "cells": [5], "source": "model",
                      "clock": clock, "key": key, "board": board, "confirmation": {"finding": finding}}],
        "clock": {**clock, "displayed_us": None, "card_opened_us": None, "acknowledged_us": None, "closed_us": None},
        "notifications": [{"kind": "alert", "at_us": 13 * US, "key": key, "at_wall": None}],
        "answers": [{"key": key, "window": 0, **finding, "summary": "A person falls in a room.", "sent_us": 10 * US,
                     "response_us": 13 * US, "board": board, "response_wall": None}],
        "board": board,
    }


@pytest.fixture
def eval_run(tmp_path) -> Path:
    """Two units: an object video cut 10 s into its original, with one hint; a fall reported on zoom and scene."""
    run = tmp_path / "eval"
    (run / "results").mkdir(parents=True)
    hint_key = f"{OBJ}|eval|40000000|v3"
    units = [
        {"id": "ABODA|video2.avi|0", "set": "recall", "source": "ABODA", "unit": "video2.avi",
         "file": "data/eval/cuts/ABODA/video2__10.00-94.03.mp4", "duration_s": 84.0, "camera": OBJ,
         "events": [{"class": "object_left", "start_s": 42.0, "end_s": 84.0, "origin": "ai", "in_quota": True}],
         "calls": [{"key": hint_key, "window": 4, "start_us": 40 * US, "end_us": 50 * US, "question": "..."}]},
        {"id": "Le2i|fall.avi|0", "set": "recall", "source": "Le2i", "unit": "fall.avi",
         "file": "data/le2i/fall.avi", "duration_s": 20.0, "camera": FALL,
         "events": [{"class": "person_down", "start_s": 2.0, "end_s": 8.0, "origin": "official", "in_quota": True},
                    {"class": "other", "start_s": 0.0, "end_s": 1.0, "origin": "ai", "in_quota": False}],
         "calls": [{"key": f"{FALL}|eval|0|v3", "window": 0, "start_us": 0, "end_us": 10 * US}]},
    ]
    (run / "manifest.json").write_text(json.dumps({"units": units}))
    hint = {"kind": "object_hint", "cells": [9], "t_us": 53 * US, "key": hint_key, "window": 4,
            "verdict": "OBJECT_LEFT", "region": "Z1", "reason": "A backpack is left on the floor.",
            "summary": "Two people leave a backpack behind.", "sent_us": 50 * US, "response_us": 53 * US,
            "board": {"path": f"data/boards/{OBJ}/def.jpg", "sha256": "def", "window": 4, "zoom": "Z1"}}
    empty = {"degraded": [], "technical": [], "not_judged": [], "not_shown": []}
    (run / "results" / f"{OBJ}.json").write_text(json.dumps(
        {"id": "ABODA|video2.avi|0", "incidents": [], "status": {**empty, "secondary": [hint]}}))
    (run / "results" / f"{FALL}.json").write_text(json.dumps(
        {"id": "Le2i|fall.avi|0", "incidents": [_incident(FALL, 1, False), _incident(FALL, 2, True)],
         "status": {**empty, "secondary": []}}))
    return run


def test_import_gives_neutral_cameras_and_scoring_labels(eval_run, tmp_path):
    out = tmp_path / "ns"
    assert never_seen.import_run(eval_run, out) == {"cameras": 2, "labels": 2, "units": 2}  # "other" has no label
    index = json.loads((out / "index.json").read_text())
    assert [c["id"] for c in index["cameras"]] == ["NS-001", "NS-002"]
    assert {c["zone"] for c in index["cameras"]} == {"Public area"}
    assert [(l["camera_id"], l["type"]) for l in index["labels"]] == [("NS-001", "unattended_object"),
                                                                    ("NS-002", "person_down")]
    seen = (out / "index.json").read_text() + "".join(p.read_text() for p in (out / "run").rglob("*.json"))
    assert "ABODA" not in seen and "Le2i" not in seen  # a dataset name would tell the agent what to expect
    mapping = json.loads((out / "cameras.json").read_text())
    assert mapping["cameras"]["NS-001"]["source"] == "ABODA" and mapping["labels"]["NS-002-1"]["in_quota"] is True


def test_import_refuses_an_existing_folder(eval_run, tmp_path):
    never_seen.import_run(eval_run, tmp_path / "ns")
    with pytest.raises(SystemExit):
        never_seen.import_run(eval_run, tmp_path / "ns")


def test_videos_keep_only_the_units_found_and_place_a_cut_in_its_original(eval_run, tmp_path):
    videos = tmp_path / "videos" / "ABODA"
    videos.mkdir(parents=True)
    (videos / "video2.avi").write_bytes(b"")  # not a video: the manifest's duration is used
    out = tmp_path / "ns"
    assert never_seen.import_run(eval_run, out, videos.parent)["cameras"] == 1
    cam = json.loads((out / "index.json").read_text())["cameras"][0]
    assert cam["id"] == "NS-001" and Path(cam["file"]) == (videos / "video2.avi").resolve()
    assert cam["start"] == (never_seen.ORIGIN - timedelta(seconds=10)).isoformat()  # unit time 0 is 10 s in
    assert cam["duration_s"] == 94.0
    with pytest.raises(SystemExit):
        never_seen.import_run(eval_run, tmp_path / "none", tmp_path / "videos" / "ABODA" / "nothing-here")


def test_the_hint_becomes_an_agent_first_candidate_on_the_site_clock(eval_run, tmp_path):
    out = tmp_path / "ns"
    never_seen.import_run(eval_run, out)
    site = load_site(out / "index.json")
    detector = PerceptionDetector(site, out / "run")
    items = detector.poll(site.end)
    hint = next(i for i in items if i.get("candidate_id") == "NS-001-hint-0004")
    assert (hint["kind"], hint["route"]) == ("unattended_object", "agent_first")
    assert hint["detected_at"] == (never_seen.ORIGIN + timedelta(seconds=80)).isoformat()  # piece end + 30 s


def test_summary_counts_cards_and_found_events(eval_run, tmp_path):
    out = tmp_path / "ns"
    never_seen.import_run(eval_run, out)
    s = never_seen.summarise(out)
    assert s["totals"] == {"videos": 2, "perception_alerts": 2, "cards": 1, "hint_cards": 1}  # zoom and scene: 1 card
    assert s["by_source"]["Le2i"] == {"videos": 1, "perception_alerts": 2, "cards": 1, "hint_cards": 0}
    fall = s["classes"]["person_down"]
    assert (fall["quota"], fall["found"], fall["in_time"], fall["median_s"]) == (1, 1, 1, 11.0)
    assert s["classes"]["unattended_object"]["found"] == 1  # a hint card exists; the stand-in does not judge it
    never_seen.print_summary(s)
