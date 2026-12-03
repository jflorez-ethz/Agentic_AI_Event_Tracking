"""ai_truth.py: cut plan, window count and the frozen draw, on synthetic truth (no video, no model)."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ai_truth", ROOT / "experiments/cv_filter/ai_truth.py")
at = importlib.util.module_from_spec(spec)
spec.loader.exec_module(at)
RULE = json.loads((ROOT / "experiments/cv_filter/general_eval_cut_rule.json").read_text())


def test_cut_plan_follows_the_frozen_rule():
    v = {"duration_s": 600.0, "incidents": [{"class": "fight", "start_s": 100.0, "end_s": 130.0},
                                            {"class": "person_down", "start_s": 170.0, "end_s": 200.0},
                                            {"class": "other", "start_s": 500.0, "end_s": 510.0}]}
    assert at.cut_plan(v, RULE) == [[40.0, 260.0]]  # 60 s each side, touching cuts merged, 'other' not cut
    obj = {"duration_s": 400.0, "incidents": [{"class": "object_left", "start_s": 100.0, "last_owner_s": 110.0,
                                               "end_s": 400.0}]}
    assert at.cut_plan(obj, RULE) == [[40.0, 260.0]]  # deposit - 60 to last owner + 60 + 60 + 30
    short = {"duration_s": 70.0, "incidents": [{"class": "fight", "start_s": 5.0, "end_s": 10.0}]}
    assert at.cut_plan(short, RULE) == [[0.0, 70.0]]  # less than 10 s left out: whole video
    assert at.windows(10.0) == 1 and at.windows(10.01) == 2 and at.windows(0.4) == 1


def _video(src, name, fight=0, down=0, usable=True):
    inc = [{"class": "fight", "start_s": 1.0, "end_s": 2.0}] * fight + \
          [{"class": "person_down", "start_s": 3.0, "end_s": 4.0}] * down
    return {"source": src, "video": name, "incidents": inc, "usable": usable, "duration_s": 30.0}


def test_draw_gives_the_chad_shortfall_to_ucf_one_at_a_time_and_fills_people_down_with_le2i():
    V = []
    for src in ("UCF-Crime Fighting", "UCF-Crime Assault"):
        for k, n in enumerate(at.draw_order(src)):
            V.append(_video(src, n, fight=1, usable=k != 0))  # the first of each order is excluded
    chad = at.draw_order("CHAD")
    for k, n in enumerate(chad):
        V.append(_video("CHAD", n, fight=1 if k < 5 else 0, down=1 if 5 <= k < 8 else 0))
    for r in range(70):
        V.append({**_video("Le2i", f"le2i_{r}", down=1), "draw_rank": r})
    d = at.draw({"videos": V})
    assert d["shares_fight"] == {"UCF-Crime Fighting": 28, "UCF-Crime Assault": 27, "CHAD": 5}
    taken = d["taken"]
    assert sum(t["source"] == "UCF-Crime Fighting" for t in taken) == 28
    assert [s["rank"] for s in d["skipped"]] == [0, 0]
    assert sum(t["source"] == "Le2i" for t in taken) == 57 and d["le2i_taken"] == 57
    assert [t["video"] for t in taken if t["source"] == "Le2i"][:2] == ["le2i_0", "le2i_1"]


def test_draw_refuses_to_go_past_the_annotated_videos():
    V = [{**_video("UCF-Crime Fighting", n), "incidents": None} for n in at.draw_order("UCF-Crime Fighting")]
    V += [_video("UCF-Crime Assault", n, fight=1) for n in at.draw_order("UCF-Crime Assault")]
    V += [_video("CHAD", n) for n in at.draw_order("CHAD")]
    with pytest.raises(SystemExit, match="not annotated"):
        at.draw({"videos": V})
