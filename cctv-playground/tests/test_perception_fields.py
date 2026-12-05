"""What the agent layer reads from a perception run folder, and the check of a folder against that list
(site rules design, section 9, job 3). No API call, no video, no perception code.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground import perception_fields  # noqa: E402
from cctv_playground.perception import PerceptionDetector  # noqa: E402
from cctv_playground.perception_fields import FIELDS, check_run, table  # noqa: E402
from perception_helpers import handoff, hint_files, memory_site  # noqa: E402

SOURCES = ("G509", "G299", "Rest_FallOnFloor", "Rest_SlumpOnFloor", "Rest_WiggleOnFloor", "Fight_OneManDown")
DOC = ROOT / "docs" / "perception-fields.md"
SCRIPT = ROOT / "scripts" / "check_perception_run.py"


def fixture_run(tmp_path: Path) -> Path:
    """A hand-off folder as the tests build them: one camera per pilot source, with the G299 hint files."""
    run = handoff(tmp_path, {f"CAM-{i}": source for i, source in enumerate(SOURCES, start=1)})
    hint_files(run / "CAM-2")
    return run


def edit(run: Path, camera: str, name: str, change) -> None:
    path = run / camera / name
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


def test_dev_01_passes():
    assert check_run(ROOT / "perception_runs" / "dev-01") == []


def test_fixtures_pass(tmp_path):
    run = fixture_run(tmp_path)
    assert check_run(run) == []
    # and the adapter does read it: the check is about the same folder shape
    site = memory_site({f"CAM-{i}": 1300 for i in range(1, 7)})
    assert PerceptionDetector(site, run).due_times()


@pytest.mark.parametrize("change, field", [
    (lambda d: d[0].pop("id"), "id"),
    (lambda d: d[0].pop("cls"), "cls"),
    (lambda d: d[0]["clock"].pop("incident_us"), "clock.incident_us"),
    (lambda d: d[0]["evidence"][0].pop("start_us"), "evidence[].start_us"),
    (lambda d: d[0]["evidence"][0]["clock"].update(incident_us="soon"), "evidence[].clock.incident_us"),
    (lambda d: d[0].pop("answers"), "answers"),
    (lambda d: next(n for n in d[0]["notifications"] if n["kind"] == "label").pop("at_us"),
     "notifications[kind=label].at_us"),
    (lambda d: d[0]["board"].update(path=7), "board.path"),
    (lambda d: d[0].update(anchor_box_px=[1, 2, 3]), "anchor_box_px"),
])
def test_each_broken_field_is_named(tmp_path, change, field):
    run = fixture_run(tmp_path)
    edit(run, "CAM-1", "incidents.json", change)  # G509: closed-zone alerts, with labels
    problems = check_run(run)
    assert len(problems) == 1, problems
    assert problems[0].startswith("CAM-1/incidents.json: ") and field in problems[0]
    assert "G509-0001" in problems[0] or field == "id"  # the alert is named when it still has its id


def test_a_hint_without_its_call_is_a_problem(tmp_path):
    run = fixture_run(tmp_path)
    edit(run, "CAM-2", "calls.json", lambda d: d["calls"].pop(0))
    [problem] = check_run(run)
    assert problem.startswith("CAM-2/calls.json: ") and "no call" in problem
    edit(run, "CAM-2", "status.json", lambda d: d["secondary"][1].pop("t_us"))
    assert any("secondary[kind=object_hint].t_us" in p for p in check_run(run))


def test_an_answer_that_cannot_be_timed_is_a_problem(tmp_path):
    run = fixture_run(tmp_path)

    def untimed(d):
        d[0]["answers"][0]["response_us"] = None
        d[0]["answers"][0]["key"] = "no piece has this key"
    edit(run, "CAM-3", "incidents.json", untimed)
    [problem] = check_run(run)
    assert "answers[].response_us" in problem and "cannot be timed" in problem


def test_origin_and_missing_files(tmp_path):
    run = fixture_run(tmp_path)
    (run / "CAM-4" / "run.json").unlink()                      # optional: the camera start is used
    assert check_run(run) == []
    (run / "CAM-5" / "run.json").write_text(json.dumps({"origin": "noon", "cost_usd": "cheap"}))
    (run / "CAM-6" / "incidents.json").unlink()
    (run / "CAM-3" / "incidents.json").write_text("{not json")
    problems = check_run(run)
    assert any(p.startswith("CAM-5/run.json: ") and "origin" in p for p in problems)
    assert any(p.startswith("CAM-5/run.json: ") and "cost_usd" in p for p in problems)
    assert any(p.startswith("CAM-6/incidents.json: ") and "missing" in p for p in problems)
    assert any(p.startswith("CAM-3/incidents.json: ") and "not valid JSON" in p for p in problems)
    assert len(problems) == 4


def test_folder_names_against_the_site(tmp_path):
    run = fixture_run(tmp_path)
    assert check_run(run, cameras=[f"CAM-{i}" for i in range(1, 7)]) == []
    [problem] = check_run(run, cameras=[f"CAM-{i}" for i in range(1, 6)])
    assert problem.startswith("CAM-6: ") and "not a camera of the site" in problem


def test_an_empty_or_missing_folder_is_a_problem(tmp_path):
    assert any("no camera folder" in p for p in check_run(tmp_path))
    assert any("not found" in p for p in check_run(tmp_path / "nowhere"))


def test_the_doc_lists_the_same_fields():
    text = DOC.read_text(encoding="utf-8")
    assert table() in text  # the table in the doc is the one the code prints
    for f in FIELDS:
        assert set(f) == {"file", "field", "type", "needed", "use"}
        assert f"`{f['field']}`" in text
    assert len({(f["file"], f["field"]) for f in FIELDS}) == len(FIELDS)
    assert {f["file"] for f in FIELDS} == {"incidents.json", "run.json", "status.json", "calls.json"}


def test_script_exit_codes(tmp_path):
    good = subprocess.run([sys.executable, str(SCRIPT), str(ROOT / "perception_runs" / "dev-01")],
                          capture_output=True, text=True)
    assert good.returncode == 0, good.stdout + good.stderr
    assert "CAM-01" in good.stdout and "every field the agent layer reads is there" in good.stdout
    run = fixture_run(tmp_path)
    edit(run, "CAM-1", "incidents.json", lambda d: d[0].pop("cls"))
    bad = subprocess.run([sys.executable, str(SCRIPT), str(run)], capture_output=True, text=True)
    assert bad.returncode == 1 and "CAM-1/incidents.json" in bad.stdout and "cls" in bad.stdout
    listed = subprocess.run([sys.executable, str(SCRIPT), "--fields"], capture_output=True, text=True)
    assert listed.returncode == 0 and listed.stdout.strip() == table().strip()


def test_no_perception_code_is_imported():
    for path in (Path(perception_fields.__file__), SCRIPT):
        source = path.read_text(encoding="utf-8")
        assert "security_augmented" not in source and "send_common" not in source
