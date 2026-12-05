#!/usr/bin/env python3
"""Write the run models that the front-end tests use, from the sample runs. Free: no model call.

    .venv/bin/python screen/tools/make_fixtures.py

The files go to screen/web/src/state/fixtures/. screen/tests/test_screen_fixtures.py fails when a committed
fixture is not what the server builds, so run this again after a change to the run model.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cctv_playground.site_rules import check_rule, normalise  # noqa: E402

from screen.server.config import load_settings  # noqa: E402
from screen.server.model import build_model  # noqa: E402
from screen.server.rules import active_of, listed, starter_rules  # noqa: E402
from screen.server.runfiles import load_run  # noqa: E402

OUT = ROOT / "screen" / "web" / "src" / "state" / "fixtures"
BASE, NEVER_SEEN = "20261204-121359-r1", "20261204-141838"
CAR_PARK = {"id": "R-004", "name": "Car park: open on Sunday afternoon", "status": "active", "then": "explain",
            "areas": ["Car park"], "kinds": ["after_hours_person", "after_hours_activity"],
            "when": {"days": ["sun"], "from": "13:00", "to": "15:00"},
            "words": "The car park is open on Sunday from 13:00 to 15:00.", "source": "user"}


def fixtures() -> dict[str, dict]:
    """Every fixture by file name, built from the sample only."""
    settings = load_settings(ROOT / "screen" / "tests" / "fixtures" / "settings.test.yaml")
    base, never_seen = load_run(settings.run(BASE), settings), load_run(settings.run(NEVER_SEEN), settings)
    starter = active_of(starter_rules(base))
    assert check_rule(CAR_PARK, base.site) == []
    car_park = normalise(CAR_PARK, base.site)

    def start(run, rules):
        return {"type": "session_start", "replay_time": run.iso(0), "wall_time": None, "by": None,
                "run": run.config.id, "rules": listed(rules)}

    on_later = {"type": "rule_switched_on", "replay_time": "2018-03-11T13:53:00", "wall_time": None, "by": None,
                "rule_id": "R-004", "name": car_park["name"], "rule": car_park}
    return {
        "base-starter.json": build_model(base, [start(base, starter)], settings),
        "base-r004-start.json": build_model(base, [start(base, starter + [car_park])], settings),
        "base-r004-midrun.json": build_model(base, [start(base, starter), on_later], settings),
        "base-r001-off.json": build_model(base, [start(base, [r for r in starter if r["id"] != "R-001"])], settings),
        "never-seen.json": build_model(never_seen, [start(never_seen, [])], settings),
    }


def text(model: dict) -> str:
    return json.dumps(model, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, model in fixtures().items():
        (OUT / name).write_text(text(model), encoding="utf-8")
        print(f"wrote {name}: {len(model['cards'])} cards")
