"""The run model: the times behind the four moments of section 6, and what a card carries."""
from __future__ import annotations

import json
import re

from .helpers import BASE, NEVER_SEEN, alert, card, clock, model_of, run_of, start, starter


def test_the_base_run_has_eight_cards_and_eleven_alerts(settings):
    m = model_of(settings)
    assert [c["id"] for c in m["cards"]] == ["A-001", "A-002", "A-003", "A-007", "A-008", "A-009", "A-010", "A-011"]
    assert sum(len(c["alerts"]) for c in m["cards"]) == 11
    assert [a["id"] for a in card(m, "A-001")["alerts"]] == ["A-001", "A-004", "A-006"]
    assert [a["id"] for a in card(m, "A-002")["alerts"]] == ["A-002", "A-005"]
    assert m["run"] == {"id": BASE, "name": "Demo site (real clips)", "line": "Sunday 11 March 2018, closed all day",
                        "start": "2018-03-11T13:50:00", "duration_s": 840, "site_records": True, "rules_on": True}
    assert m["targets_s"] == {"person_down": 60, "fight": 30, "unattended_object": 60} and m["nearby_window_s"] == 600


def test_when_each_kind_is_on_screen(settings):
    m = model_of(settings)
    a2 = alert(m, "A-002")       # a closed-zone alert: a pre-alert at the camera's time, high after the agent
    assert (a2["path"], a2["standing"], clock(m, a2["detected_at"]), clock(m, a2["resolved_at"])) == \
        ("agent", "high", "13:51:23", "13:51:40")
    assert clock(m, card(m, "A-002")["appears_at"]) == "13:51:23"
    a8 = alert(m, "A-008")       # a fall: high at once
    assert (a8["path"], a8["standing"], clock(m, a8["resolved_at"])) == ("shown", "high", "13:56:45")
    a10 = alert(m, "A-010")
    assert clock(m, a10["agent"]["context_at"]) == "13:59:56" and a10["agent"]["s"] == 2.82
    a9 = alert(m, "A-009")       # an object hint: on screen only when the agent has looked
    assert (a9["path"], a9["standing"], clock(m, a9["resolved_at"])) == ("hint", "medium", "13:59:42")
    assert clock(m, card(m, "A-009")["appears_at"]) == "13:59:42"
    a1 = alert(m, "A-001")       # explained by the starter rule R-001, at the camera's time
    assert (a1["path"], a1["standing"], clock(m, a1["resolved_at"]), a1["rule"]["id"]) == ("rule", "explained", "13:50:11", "R-001")
    assert [clock(m, alert(m, i)["resolved_at"]) for i in ("A-003", "A-007", "A-005", "A-011")] == \
        ["13:51:43", "13:54:50", "13:53:09", "14:02:37"]


def test_without_r001_the_agent_explains_the_hall(settings):
    run = run_of(settings)
    m = model_of(settings, events=[start(run, [r for r in starter(run) if r["id"] != "R-001"])])
    a1 = alert(m, "A-001")
    assert (a1["path"], a1["standing"], clock(m, a1["detected_at"]), clock(m, a1["resolved_at"]), a1["rule"]) == \
        ("agent", "explained", "13:50:11", "13:50:16", None)


def test_the_never_seen_run(settings):
    m = model_of(settings, NEVER_SEEN)
    assert len(m["cards"]) == 19 and m["run"]["rules_on"] is False
    assert m["run"]["line"] == "No site records: site rules are off for this run"
    a11 = alert(m, "A-011")      # a hint the agent did not confirm
    assert (a11["path"], a11["standing"], clock(m, a11["resolved_at"])) == ("hint", "not_confirmed", "12:01:54")
    a1 = alert(m, "A-001")
    assert (a1["path"], a1["standing"], clock(m, a1["detected_at"])) == ("shown", "high", "12:00:34")
    assert card(m, "A-001")["target_s"] == 30 and card(m, "A-002")["target_s"] == 60
    assert card(m, "A-001")["procedure"]["lead"] == "What to do."
    assert sum(1 for c in m["cards"] if c["appears_at"] <= 210) == 17   # 12:03:30


def test_what_a_card_carries(settings):
    m = model_of(settings)
    c9 = card(m, "A-009")
    assert c9["procedure"] == {"lead": "Procedure 7.", "text": "A guard checks the object in Waiting area in person. "
                                                               "It is not moved before it is checked."}
    assert (c9["group"], c9["target_s"], c9["camera"], c9["area"]) == ("object", 60, "CAM-05", "Waiting area")
    assert c9["media"]["credit"] == "Footage: MEVA dataset, Kitware Inc. and IARPA, mevadata.org, CC BY 4.0."
    assert card(m, "A-008")["media"]["credit"].startswith("Footage: CAUCAFall dataset")
    assert (card(m, "A-008")["group"], card(m, "A-002")["group"], card(m, "A-002")["target_s"]) == ("risk", "zone", None)
    assert card(m, "A-002")["procedure"]["lead"] == "Procedure 2." and card(m, "A-008")["procedure"]["lead"] == "Procedure 3."
    assert len(card(m, "A-002")["updates"]) == 29 and len(card(m, "A-001")["updates"]) == 56
    assert len(card(m, "A-008")["attached"]) == 1 and clock(m, card(m, "A-008")["attached"][0]["at"]) == "13:56:45"
    assert alert(m, "A-005")["sentence"] == "Intrusion detected in the closed zone where individuals are present near parked cars."
    assert alert(m, "A-009")["piece_s"] == 10
    # the strip shows the camera's summary; the panel shows what it saw in that piece
    assert alert(m, "A-010")["sentence"] == "A person sitting on a chair collapses onto the floor."
    assert alert(m, "A-010")["saw"] == "A person falls from a chair and lies collapsed on the floor."
    assert card(m, "A-010")["attached"][0]["sentence"] == "A person falls onto the floor next to a white chair."
    # an update is a new piece, or the camera's answer about one; only an answer with a verdict has a sentence
    updates = {clock(m, u["at"]): u for u in card(m, "A-002")["updates"]}
    assert updates["13:53:10"] == {"at": updates["13:53:10"]["at"], "sentence": None, "report": False}
    assert updates["13:53:13"]["sentence"] == "People are present near vehicles inside the closed zone."
    assert updates["13:54:52"]["sentence"] == "People are visible standing and walking around parked cars in the closed zone."
    assert (updates["13:55:04"]["sentence"], updates["13:55:04"]["report"]) == (None, True)
    cam = {c["id"]: c for c in m["cameras"]}
    assert cam["CAM-01"]["neighbors"] == ["CAM-02"] and cam["CAM-03"]["doors"] == ["Hall door"] and len(cam) == 7


def test_the_model_holds_no_path_and_no_label(settings):
    for run_id in (BASE, NEVER_SEEN):
        text = json.dumps(model_of(settings, run_id))
        assert not re.search(r"/Users/|/var/|/private/|\.mp4|\.jpg|\.avi|matched_labels|sk-ant", text)
        assert str(settings.root) not in text


def test_a_source_that_is_off_leaves_its_cameras_out(settings):
    from dataclasses import replace
    off = replace(settings, sources={**settings.sources, "caucafall": replace(settings.sources["caucafall"], used=False)})
    m = model_of(off)
    assert "CAM-04" not in [c["id"] for c in m["cameras"]]
    assert [c["id"] for c in m["cards"]] == ["A-001", "A-002", "A-003", "A-007", "A-009", "A-011"]


def test_a_card_appears_when_the_first_of_its_alerts_arrives(settings):
    for run_id in (BASE, NEVER_SEEN):
        for c in model_of(settings, run_id)["cards"]:
            arrivals = [a["resolved_at"] if a["path"] == "hint" else a["detected_at"] for a in c["alerts"]]
            assert c["appears_at"] == min(arrivals)


def test_a_recorded_dismissal_of_a_fall_is_never_trusted(settings, tmp_path):
    """No model can dismiss or lower a fall, a fight or an unattended object. The screen does not rely on the
    recorded run for that: a fall whose stored verdict says "dismiss, low" is still shown as high."""
    import dataclasses
    import shutil
    base = settings.run(BASE)
    folder = tmp_path / "tampered"
    shutil.copytree(base.folder, folder)
    rows = [json.loads(line) for line in (folder / "run_log.jsonl").read_text().splitlines()]
    for row in rows:
        if row["card"] in ("A-008", "A-010"):
            row["verdict"], row["priority"] = "dismiss", "low"
    (folder / "run_log.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    tampered = dataclasses.replace(settings, runs=tuple(
        dataclasses.replace(r, folder=folder) if r.id == BASE else r for r in settings.runs))
    m = model_of(tampered)
    for card_id in ("A-008", "A-010"):
        a = alert(m, card_id)
        assert (a["path"], a["standing"], a["resolved_at"]) == ("shown", "high", a["detected_at"])
