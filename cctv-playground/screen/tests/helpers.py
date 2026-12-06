"""Helpers for the guard screen tests: the two sample runs and a few rules. Nothing here reads runs/."""
from __future__ import annotations

from datetime import datetime

from cctv_playground.site_rules import check_rule, normalise

from screen.server.model import build_model
from screen.server.rules import listed, starter_events, starter_rules
from screen.server.runfiles import load_run

BASE, NEVER_SEEN = "20261204-121359-r1", "20261204-141838"
DAY = "2018-03-11T"
ZONE_KINDS = ["after_hours_person", "after_hours_activity"]

R004 = {"id": "R-004", "name": "Car park: open on Sunday afternoon", "status": "active", "then": "explain",
        "areas": ["Car park"], "kinds": ZONE_KINDS, "when": {"days": ["sun"], "from": "13:00", "to": "15:00"},
        "words": "The car park is open on Sunday from 13:00 to 15:00.", "source": "user"}


def run_of(settings, run_id: str = BASE):
    return load_run(settings.run(run_id), settings)


def rule(run, **fields) -> dict:
    """A rule that passed the checks, in the loaded form. It starts from the car-park rule."""
    raw = {k: v for k, v in {**R004, **fields}.items() if v is not None}
    assert check_rule(raw, run.site) == [], check_rule(raw, run.site)
    return normalise(raw, run.site)


def starter(run) -> list[dict]:
    return [r for r in starter_rules(run)["rules"] if r["status"] == "active"]


def start(run, rules: list[dict], by: str | None = "Guard") -> dict:
    return {"type": "session_start", "replay_time": run.iso(0), "wall_time": None, "by": by,
            "run": run.config.id, "rules": listed(rules)}


def switched_on(r: dict, at: str, by: str = "Guard") -> dict:
    return {"type": "rule_switched_on", "replay_time": DAY + at, "wall_time": None, "by": by,
            "rule_id": r["id"], "name": r["name"], "rule": r}


def switched_off(r: dict, at: str, by: str = "Guard") -> dict:
    return {"type": "rule_switched_off", "replay_time": DAY + at, "wall_time": None, "by": by,
            "rule_id": r["id"], "name": r["name"]}


def model_of(settings, run_id: str = BASE, events: list[dict] | None = None) -> dict:
    run = run_of(settings, run_id)
    return build_model(run, starter_events(run) if events is None else events, settings)


def alert(model: dict, alert_id: str) -> dict:
    return next(a for c in model["cards"] for a in c["alerts"] if a["id"] == alert_id)


def card(model: dict, card_id: str) -> dict:
    return next(c for c in model["cards"] if c["id"] == card_id)


def clock(model: dict, seconds: int) -> str:
    start = datetime.fromisoformat(model["run"]["start"])
    total = start.hour * 3600 + start.minute * 60 + start.second + seconds
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def words(alert_row: dict) -> list[tuple[str, str]]:
    return [(c["mark"], c["word"]) for c in alert_row["checks"]]
