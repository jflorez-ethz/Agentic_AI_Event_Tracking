"""Test helpers for the perception join: hand-off folders from the pilot fixtures, and sites with no video."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from cctv_playground.perception import US
from cctv_playground.site import Camera, Label, Site

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "perception"
SITE_START = "2026-01-10T02:00:00"
BOARD = {"path": "data/boards/X/abc.jpg", "sha256": "abc", "window": 0, "zoom": "Z1"}


def handoff(root: Path, cameras: dict[str, str | list[dict]], origins: dict[str, str | None] | None = None,
            run: str = "run") -> Path:
    """A perception_runs/<run> folder: per camera, incidents.json (a fixture source name, or a list of incidents)
    and run.json with the given origin (default None: the adapter falls back to the camera start)."""
    run_dir = Path(root) / run
    for camera, source in cameras.items():
        d = run_dir / camera
        d.mkdir(parents=True, exist_ok=True)
        incidents = source if isinstance(source, list) else \
            json.loads((FIXTURES / f"incidents_{source}.json").read_text(encoding="utf-8"))
        (d / "incidents.json").write_text(json.dumps(incidents, indent=1), encoding="utf-8")
        origin = (origins or {}).get(camera)
        (d / "run.json").write_text(json.dumps({"camera": camera, "origin": origin, "cost_usd": 0.0}), encoding="utf-8")
    return run_dir


def memory_site(cameras: dict[str, float], start: str = SITE_START, labels: list[Label] | None = None) -> Site:
    """A Site with the given cameras (id -> duration in s), all starting at `start`, and no video files."""
    t0 = datetime.fromisoformat(start)
    cams = [Camera(id=cid, zone=f"Zone {cid}", path=Path("/no/video.mp4"), start=t0, duration_s=dur, fps=5.0,
                   width=384, height=288) for cid, dur in cameras.items()]
    return Site(name="Test site", start=t0, duration_s=max(cameras.values()), cameras=cams, labels=list(labels or []))


# --- hand-made incidents in the perception alert format (version 3) ---------------------------------
def us(seconds: float) -> int:
    return round(seconds * US)


def piece(t: float, start: float | None = None, key: str | None = None) -> dict:
    """An evidence item delivered at t s, for the 10 s window starting at `start` (default t - 10)."""
    start = t - 10 if start is None else start
    e = {"window": int(start // 10), "rule": "model", "start_us": us(start), "end_us": us(start + 10), "cells": [],
         "source": "model", "clock": {"incident_us": us(t)}}
    if key:
        e["key"] = key
    return e


def answer(t: float, key: str, reason: str | None = "A person lies on the floor.", verdict: str = "PERSON_DOWN",
           summary: str = "A room with a table.", window: int = 0) -> dict:
    return {"key": key, "window": window, "verdict": verdict, "region": "Z1", "reason": reason, "summary": summary,
            "sent_us": us(t - 4), "response_us": us(t), "board": dict(BOARD)}


def incident(cls: str, evidence: list[dict], answers: list[dict] = (), labels: list[tuple] = (),
             incident_s: float | None = None, **extra) -> dict:
    t0 = evidence[0]["clock"]["incident_us"] if incident_s is None else us(incident_s)
    notes = [{"kind": "pre_alert" if cls == "intrusion" else "alert", "at_us": t0, "key": None}]
    notes += [{"kind": "label", "at_us": us(t), "key": f"k{t}", "label": lab} for t, lab in labels]
    inc = {"id": "X-0001", "cls": cls, "camera": "X", "cells": [9], "opened_us": evidence[0]["start_us"],
           "last_end_us": evidence[-1]["end_us"], "state": "open", "evidence": list(evidence),
           "verification": labels[-1][1] if labels else None, "anchor": [9], "full_frame": False, "source": "rule",
           "clock": {"window_end_us": t0, "incident_us": t0}, "notifications": notes, "answers": list(answers),
           "board": dict(BOARD), "frame_size": [384, 288], "anchor_box_px": [96, 72, 288, 216], "object": None}
    inc.update(extra)
    return inc


# --- object hints (session 2) ----------------------------------------------------------------------
def hint_files(camera_dir: Path, source: str = "G299") -> None:
    """status.json (a copy of the fixture's) and calls.json with one 10 s call per hint, as the run script writes."""
    status = json.loads((FIXTURES / f"status_{source}.json").read_text(encoding="utf-8"))
    (Path(camera_dir) / "status.json").write_text(json.dumps(status, indent=1), encoding="utf-8")
    calls = [{"key": h["key"], "window": h["window"], "start_us": h["window"] * 10 * US,
              "end_us": (h["window"] + 1) * 10 * US, "frame_size": [1920, 1080]}
             for h in status.get("secondary", []) if h.get("kind") == "object_hint"]
    (Path(camera_dir) / "calls.json").write_text(json.dumps({"calls": calls}, indent=1), encoding="utf-8")
