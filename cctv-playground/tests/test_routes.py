"""Routes and the alert record (design sections 2 and 5): shown first or agent first, cards, updates and
follow-ups. Fake triage functions; no API call."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.alerts import AlertStore  # noqa: E402
from cctv_playground.clock import ReplayClock  # noqa: E402
from cctv_playground.context import SiteContext  # noqa: E402
from cctv_playground.recorder import Recorder  # noqa: E402
from cctv_playground.routes import SHOWN_FIRST_NOTE, checking_record, enforce_shown_first, handle  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.tools import AgentTools  # noqa: E402
from cctv_playground.triage_stub import triage as stub  # noqa: E402

T0 = datetime(2026, 1, 10, 2, 0, 0)
CLS = {"person_down": "person_down", "fight": "fight", "unattended_object": "object_left",
       "after_hours_person": "intrusion", "after_hours_activity": "intrusion"}


def cand(cid: str, kind: str, at_s: float = 0, whole: bool = False, camera: str = "CAM-A", sentence="Two people fight.",
         image=None, **extra) -> dict:
    c = {"candidate_id": cid, "camera_id": camera, "zone": "Yard", "kind": kind,
         "route": "agent_first" if CLS[kind] == "intrusion" else "shown_first",
         "first_seen": (T0 + timedelta(seconds=at_s)).isoformat(timespec="seconds"),
         "detected_at": (T0 + timedelta(seconds=at_s + 10)).isoformat(timespec="seconds"),
         "perception": {"id": cid, "cls": CLS[kind], "verification": None, "verdict": None, "zoom": None,
                        "sentence": sentence, "summary": None, "image": image, "box_px": None if whole else [0, 0, 9, 9],
                        "frame_size": [384, 288], "whole_scene": whole, "pieces": []}}
    c.update(extra)
    return c


class FakeTools:
    def __init__(self):
        self.trace = []


class FakeTriage:
    """Returns a fixed verdict, records what it was given, and can look at the store while it runs."""

    def __init__(self, verdict="escalate", priority="medium", linked_to=None, raises=None, on_call=None):
        self.out = {"verdict": verdict, "priority": priority, "reason": "The agent checked the roster.",
                    "evidence": ["clip.mp4"], "linked_to": linked_to}
        self.raises, self.on_call, self.calls = raises, on_call, []

    def __call__(self, candidate, tools, open_alerts):
        self.calls.append((candidate["candidate_id"], [a["id"] for a in open_alerts]))
        tools.trace.append({"site_time": "02:00:20", "tool": "roster", "args": {"at": "02:00:10"}, "ok": True,
                            "result": {"rows": [], "count": 0}})
        tools.trace.append({"site_time": "02:00:21", "tool": "get_clip", "args": {}, "ok": True, "result": {}})
        if self.on_call:
            self.on_call()
        if self.raises:
            raise self.raises
        return dict(self.out)


def run(store, item, triage, at_s: float = 10, keep=None) -> dict:
    return handle(item, store, triage, FakeTools, lambda: T0 + timedelta(seconds=at_s), keep=keep)


def test_checking_record_and_floor(tmp_path):
    image = tmp_path / "board.jpg"
    image.write_bytes(b"jpg")
    rec = checking_record(cand("CAM-A-1", "fight", image=str(image)))
    assert rec == {"verdict": "escalate", "priority": "high", "state": "checking", "route": "shown_first",
                   "title": "Fight", "linked_to": None, "evidence": [str(image)],
                   "reason": "Perception: Two people fight. The agent is checking the site context."}
    rec = checking_record(cand("CAM-A-2", "unattended_object", sentence=None, image=str(tmp_path / "gone.jpg")))
    assert (rec["priority"], rec["evidence"]) == ("medium", [])
    assert rec["reason"] == "Perception alert, no sentence yet. The agent is checking the site context."


def test_shown_first_is_in_the_store_before_the_agent_runs(tmp_path):
    store = AlertStore(tmp_path)
    seen = []
    triage = FakeTriage(on_call=lambda: seen.append(store.all()[0]["state"]))
    assert run(store, cand("CAM-A-1", "fight"), triage) == {"action": "shown_first", "alert_id": "A-001"}
    assert seen == ["checking"]
    [alert] = store.all()
    assert alert["state"] == "checked" and alert["verdict"] == "escalate" and alert["status"] == "pending"
    assert [s["tool"] for s in alert["context"]] == ["roster"]
    assert [s["tool"] for s in alert["trace"]] == ["roster", "get_clip"]


def test_agent_cannot_dismiss_a_shown_first_alert(tmp_path):
    store = AlertStore(tmp_path)
    run(store, cand("CAM-A-1", "fight"), FakeTriage("dismiss", "low"))
    run(store, cand("CAM-B-1", "unattended_object", camera="CAM-B"), FakeTriage("dismiss", "low"))
    fight, bag = store.all()
    assert (fight["verdict"], fight["priority"], fight["agent_verdict"]) == ("escalate", "high", "dismiss")
    assert (bag["verdict"], bag["priority"]) == ("escalate", "medium")
    assert fight["overrides"] == ["shown first"] and fight["reason"].endswith(SHOWN_FIRST_NOTE)
    fields, overrides = enforce_shown_first(cand("CAM-A-1", "fight"),
                                            {"verdict": "escalate", "priority": "high", "reason": "Fight.",
                                             "evidence": [], "linked_to": None})
    assert overrides == [] and fields["reason"] == "Fight."


def test_agent_priority_above_the_floor_stands(tmp_path):
    store = AlertStore(tmp_path)
    run(store, cand("CAM-A-1", "unattended_object"), FakeTriage("escalate", "high"))
    assert store.all()[0]["priority"] == "high"


def test_agent_link_on_a_shown_first_alert_becomes_context(tmp_path):
    store = AlertStore(tmp_path)
    run(store, cand("CAM-A-1", "person_down"), FakeTriage("linked", "high", linked_to="A-001"))
    [alert] = store.all()
    assert alert["links"] == ["A-001"] and alert["linked_to"] is None and alert["verdict"] == "escalate"


def test_agent_first_as_today(tmp_path):
    store = AlertStore(tmp_path)
    assert run(store, cand("CAM-C-1", "after_hours_activity"), FakeTriage("dismiss", "low")) == \
        {"action": "agent_first", "alert_id": "A-001"}
    [alert] = store.all()
    assert (alert["verdict"], alert["state"], alert["route"], alert["title"]) == \
        ("dismiss", "checked", "agent_first", "Movement in a closed zone")
    assert alert["status"] == "closed by agent" and [s["tool"] for s in alert["trace"]] == ["roster", "get_clip"]
    assert not (tmp_path / "updates.jsonl").exists()


def test_keep_replaces_the_verdict_before_it_is_stored(tmp_path):
    store = AlertStore(tmp_path)
    keep = lambda cid, v: {**v, "evidence": [f"evidence/{cid}/clip.mp4"]}  # noqa: E731
    run(store, cand("CAM-C-1", "after_hours_activity"), FakeTriage(), keep=keep)
    run(store, cand("CAM-A-1", "fight"), FakeTriage(), keep=keep)
    zone, fight = store.all()
    assert zone["evidence"] == ["evidence/CAM-C-1/clip.mp4"] and fight["evidence"] == ["evidence/CAM-A-1/clip.mp4"]


def test_linked_candidate_attached_without_an_agent_run(tmp_path):
    store = AlertStore(tmp_path)
    triage = FakeTriage()
    run(store, cand("CAM-A-1", "fight"), triage)
    got = run(store, cand("CAM-A-2", "person_down", at_s=6, whole=True), triage, at_s=16)
    assert got == {"action": "attach", "alert_id": "A-001"}
    assert [c for c, _ in triage.calls] == ["CAM-A-1"]
    [alert] = store.all()
    assert [c["candidate_id"] for c in alert["attached"]] == ["CAM-A-2"]
    assert alert["title"] == "Fight, person on the floor"


def test_follow_up_gets_its_own_row_and_follows_the_card(tmp_path):
    store = AlertStore(tmp_path)
    triage = FakeTriage("dismiss", "low")
    run(store, cand("CAM-C-1", "after_hours_activity", whole=True), triage)
    follow = cand("CAM-C-1#2", "after_hours_person", at_s=200, follow_up_of="CAM-C-1")
    assert run(store, follow, FakeTriage("escalate", "high"), at_s=210) == {"action": "agent_first", "alert_id": "A-002"}
    card, row = store.all()
    assert "follows" not in card and row["follows"] == "A-001" and row["verdict"] == "escalate"
    shown = cand("CAM-A-1#2", "fight", at_s=200, whole=True, follow_up_of="CAM-A-1")
    run(store, cand("CAM-A-1", "fight"), FakeTriage())
    run(store, shown, FakeTriage(), at_s=210)
    assert store.all()[-1]["follows"] == "A-003" and store.all()[-1]["state"] == "checked"


def test_update_goes_to_the_card_of_an_attached_incident(tmp_path):
    store = AlertStore(tmp_path)
    run(store, cand("CAM-A-1", "fight"), FakeTriage())
    run(store, cand("CAM-A-2", "person_down", at_s=6, whole=True), FakeTriage(), at_s=16)
    update = {"update_id": "CAM-A-2@30000000", "update_of": "CAM-A-2", "camera_id": "CAM-A",
              "at": "2026-01-10T02:00:30", "perception": {"id": "CAM-A-2", "pieces": [], "answers": [],
                                                          "verification": None}}
    assert run(store, update, FakeTriage(), at_s=30) == {"action": "update", "alert_id": "A-001"}
    [alert] = store.all()
    assert [u["update_id"] for u in alert["updates"]] == ["CAM-A-2@30000000"]
    assert "CAM-A-2@30000000" in store.handled_candidates()


def test_triage_failure_keeps_the_alert_with_the_guard(tmp_path):
    store = AlertStore(tmp_path)
    run(store, cand("CAM-A-1", "person_down"), FakeTriage(raises=RuntimeError("video model down")))
    run(store, cand("CAM-C-1", "after_hours_activity"), FakeTriage(raises=RuntimeError("video model down")))
    down, zone = store.all()
    assert (down["verdict"], down["priority"], down["state"]) == ("escalate", "high", "agent failed")
    assert down["reason"] == ("Agent could not finish: RuntimeError: video model down. "
                              "The alert stays with the guard.")
    assert (zone["verdict"], zone["priority"]) == ("escalate", "medium")
    assert zone["reason"] == "Agent could not finish: RuntimeError: video model down. Passed to a person."


def test_open_alerts_for_the_agent_exclude_the_card_itself(tmp_path):
    store = AlertStore(tmp_path)
    run(store, cand("CAM-B-1", "fight", camera="CAM-B"), FakeTriage())
    triage = FakeTriage()
    run(store, cand("CAM-A-1", "person_down"), triage)
    assert triage.calls == [("CAM-A-1", ["A-001"])]


def test_stub_checks_the_records_for_movement_in_a_closed_zone(site_dir, tmp_path):
    """The free stub treats after_hours_activity like the other after-hours kinds: badge at Door 1 at 02:00:08."""
    site = load_site(site_dir / "site" / "index.json")
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.start + timedelta(seconds=14))
    tools = AgentTools(Recorder(site, clock, tmp_path / "clips"), SiteContext(site, clock))
    activity = {"candidate_id": "CAM-A-P1", "camera_id": "CAM-A", "zone": "Yard", "kind": "after_hours_activity",
                "first_seen": "2026-01-10T02:00:10", "detected_at": "2026-01-10T02:00:14"}
    out = stub(activity, tools, [])
    assert out["verdict"] == "dismiss" and "badge B-1" in out["reason"]


def test_attaching_an_urgent_alert_raises_the_card_priority(tmp_path):
    store = AlertStore(tmp_path)
    run(store, cand("CAM-A-O1", "unattended_object"), FakeTriage("escalate", "medium"))
    assert store.all()[0]["priority"] == "medium"
    fight = cand("CAM-A-F1", "fight", at_s=40, whole=True)
    assert run(store, fight, FakeTriage(), at_s=50) == {"action": "attach", "alert_id": "A-001"}
    [alert] = store.all()
    assert alert["title"] == "Fight, unattended object" and alert["priority"] == "high"


def test_an_urgent_alert_never_joins_a_card_the_guard_dismissed(tmp_path):
    store = AlertStore(tmp_path)
    run(store, cand("CAM-A-D1", "person_down"), FakeTriage())
    store.decide("A-001", "dismissed by guard", T0 + timedelta(seconds=30))
    assert run(store, cand("CAM-A-F1", "fight", at_s=45), FakeTriage(), at_s=55) == \
        {"action": "shown_first", "alert_id": "A-002"}
    assert [a["id"] for a in store.open_alerts()] == ["A-002"]
