"""Test helpers for the site rules: the demo site without its videos, and the candidates of one recorded run.

Nothing here reads runs/, site_real/ or never_seen/. The demo site is rebuilt from site_profile.real.yaml and
the records under context/real/, which are in git. Its camera files do not exist, so a test that passes on it
has read no video.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEMO_START = "2018-03-11T13:50:00"  # a Sunday
DAY = "2018-03-11T"

# A few labels of the demo site (ground truth), for the tests of --with-labels only.
DEMO_LABELS = [
    ("CAM-01-1", "CAM-01", "after_hours_vehicle", "13:51:06", "13:51:24", True, "LABEL NOTE red pickup"),
    ("CAM-01-2", "CAM-01", "after_hours_vehicle", "13:52:42", "13:53:22", True, "LABEL NOTE white SUV"),
    ("CAM-01-3", "CAM-01", "after_hours_vehicle", "13:54:20", "13:54:36", False, "LABEL NOTE the guard's car"),
    ("CAM-02-1", "CAM-02", "after_hours_vehicle", "13:51:29", "13:51:56", True, "LABEL NOTE red pickup again"),
    ("CAM-03-1", "CAM-03", "after_hours_person", "13:50:00", "13:55:00", False, "LABEL NOTE the hall booking"),
    ("CAM-07-1", "CAM-07", "after_hours_person", "14:02:25", "14:02:31", True, "LABEL NOTE stairwell door"),
]


def demo_index(folder: Path, labels: bool = True) -> Path:
    """index.json of the demo site: the seven cameras of site_profile.real.yaml (area, doors, neighbours), the
    records of context/real/, and no video file."""
    profile = yaml.safe_load((ROOT / "site_profile.real.yaml").read_text(encoding="utf-8"))
    cameras = [{"id": c["id"], "zone": c["area"], "file": f"cams/{c['id']}.mp4", "start": DEMO_START,
                "duration_s": 840.0, "fps": 10, "width": 640, "height": 360, "doors": c.get("doors", []),
                "neighbors": c.get("neighbors", [])} for c in profile["cameras"]]
    index = {"name": profile["site"]["name"], "start": DEMO_START, "duration_s": 840.0, "cameras": cameras,
             "labels": [{"id": i, "camera_id": cam, "type": kind, "start": DAY + start, "end": DAY + end,
                         "real": real, "note": note} for i, cam, kind, start, end, real, note in DEMO_LABELS]
             if labels else [],
             "context": {name: str(ROOT / "context" / "real" / file) for name, file in
                         (("access_log", "access_log.csv"), ("roster", "roster.csv"), ("procedures", "procedures.md"))}}
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "index.json"
    path.write_text(json.dumps(index, indent=1), encoding="utf-8")
    return path


AREAS = {"CAM-01": "Drop-off loop", "CAM-02": "Car park", "CAM-03": "Hall", "CAM-04": "Staff room",
         "CAM-05": "Waiting area", "CAM-06": "Lobby", "CAM-07": "Stairwell door"}
CLASSES = {"person_down": "person_down", "fight": "fight", "unattended_object": "object_left",
           "after_hours_person": "intrusion", "after_hours_activity": "intrusion"}
ZONE_KINDS = ("after_hours_person", "after_hours_activity")


def candidate(camera: str, kind: str, first_seen: str, detected_at: str, n: int = 1, follow: int | None = None,
              verification: str | None = None, hint: bool = False, **extra) -> dict:
    """A perception candidate of the demo site, in the shape the adapter gives. Times are HH:MM:SS."""
    pid = f"hint-{n:04d}" if hint else f"{camera}-20180311-{n:04d}"
    first_id = f"{camera}-{pid}"
    start = DAY + first_seen
    end = f"{start[:-2]}{int(start[-2:]) + 10:02d}" if int(start[-2:]) < 50 else start
    c = {"candidate_id": first_id if follow is None else f"{first_id}#{follow}", "camera_id": camera,
         "zone": AREAS[camera], "kind": kind,
         "route": "agent_first" if kind in ZONE_KINDS or hint else "shown_first",
         "first_seen": start, "detected_at": DAY + detected_at,
         "perception": {"id": pid, "cls": "object_hint" if hint else CLASSES[kind], "verification": verification,
                        "verdict": None, "zoom": "Z1", "sentence": "Perception saw something.", "summary": None,
                        "image": None, "box_px": None if hint else [0, 90, 640, 360], "frame_size": [640, 360],
                        "whole_scene": False, "pieces": [[start, end]]}}
    if follow is not None:
        c["follow_up_of"] = first_id
    c.update(extra)
    return c


# --- rules and records of the demo site ---------------------------------------------------------------------
HALL_RULE = {"id": "R-001", "name": "Hall: people during a booked event", "status": "active", "then": "explain",
             "cameras": ["CAM-03"], "kinds": ["after_hours_person", "after_hours_activity"],
             "evidence": {"roster": True}, "words": "People in the Hall during a booked event are expected.",
             "source": "user"}


def checked(site, **changes) -> dict:
    """A rule in the loaded form that passed the checks. It starts from the hall rule; pass None to drop a key."""
    from cctv_playground.site_rules import check_rule, normalise
    raw = {k: v for k, v in {**HALL_RULE, **changes}.items() if v is not None}
    assert check_rule(raw, site) == [], check_rule(raw, site)
    return normalise(raw, site)


def other(site, then: str, rid: str, **changes) -> dict:
    """An always_alert, priority or instruction rule (no evidence, no words unless given)."""
    return checked(site, **{"id": rid, "then": then, "evidence": None, "words": None, **changes})


def demo_records(site):
    """The demo site's roster and badge log, readable up to the site end."""
    from cctv_playground.clock import ReplayClock
    from cctv_playground.context import SiteContext
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.end)
    return SiteContext(site, clock)


def rules_for(site, *rules: dict, records=None):
    from cctv_playground.site_rules import SiteRules
    return SiteRules({"version": 1, "site": site.name, "rules": list(rules), "wishes": []}, site,
                     records or demo_records(site))


# --- the candidates of one recorded agent run -----------------------------------------------------------------
# The 11 alerts of the kept run runs/triage/20261204-121359-r1 on the demo site: camera, kind, first seen,
# detected, perception's person check, what the run decided, and how the row hangs on its card. Written here by
# hand, because runs/ is not in git. (alert, camera, kind, first seen, detected, n, follow-up, check, verdict,
# priority, follows, hint)
RECORDED = [
    ("A-001", "CAM-03", "after_hours_person", "13:50:00", "13:50:11", 1, None, "confirmed", "dismiss", "low", None, False),
    ("A-002", "CAM-01", "after_hours_activity", "13:51:10", "13:51:23", 1, None, "not_confirmed", "escalate", "high", None, False),
    ("A-003", "CAM-02", "after_hours_activity", "13:51:20", "13:51:32", 1, None, "not_confirmed", "escalate", "high", None, False),
    ("A-004", "CAM-03", "after_hours_person", "13:52:10", "13:52:24", 1, 2, "confirmed", "dismiss", "low", "A-001", False),
    ("A-005", "CAM-01", "after_hours_person", "13:52:50", "13:53:03", 1, 2, "confirmed", "escalate", "high", "A-002", False),
    ("A-006", "CAM-03", "after_hours_person", "13:54:20", "13:54:31", 1, 3, "confirmed", "dismiss", "low", "A-001", False),
    ("A-007", "CAM-02", "after_hours_person", "13:54:30", "13:54:43", 2, None, "confirmed", "escalate", "high", None, False),
    ("A-008", "CAM-04", "person_down", "13:56:30", "13:56:45", 1, None, None, "escalate", "high", None, False),
    ("A-009", "CAM-05", "unattended_object", "13:58:50", "13:59:30", 53, None, None, "escalate", "medium", None, True),
    ("A-010", "CAM-04", "person_down", "13:59:40", "13:59:53", 3, None, None, "escalate", "high", None, False),
    ("A-011", "CAM-07", "after_hours_person", "14:02:20", "14:02:33", 1, None, "confirmed", "escalate", "high", None, False),
]


def recorded_run(folder: Path, change=None) -> Path:
    """A run folder (alerts.jsonl) holding the 11 alerts of the kept run. change(alert id, fields) may edit the
    stored fields of an alert, for example to make a run that was itself made with rules."""
    from datetime import datetime

    from cctv_playground.alerts import AlertStore
    from cctv_playground.linking import title
    run = Path(folder) / "run"
    store = AlertStore(run)
    for aid, camera, kind, first, detected, n, follow, check, verdict, priority, follows, hint in RECORDED:
        cand = candidate(camera, kind, first, detected, n=n, follow=follow, verification=check, hint=hint)
        fields = {"verdict": verdict, "priority": priority, "reason": f"Recorded: {verdict}.", "evidence": [],
                  "linked_to": None, "state": "checked", "route": cand["route"], "title": title([kind])}
        if follows:
            fields["follows"] = follows
        trace = [{"site_time": detected, "tool": "roster", "args": {}, "ok": True, "result": {"rows": []}}]
        if change:
            change(aid, fields)
        alert = store.add(cand, fields, [] if fields.get("explained_by") == "rule" else trace,
                          datetime.fromisoformat(DAY + detected))
        assert alert["id"] == aid
    return run
