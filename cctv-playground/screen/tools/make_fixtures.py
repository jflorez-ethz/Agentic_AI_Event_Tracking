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
CASES = "state-cases.json"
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


def state_cases() -> list[dict]:
    """Session lines and times for which the server (actions.card_state) says what each card is. The front-end
    test stateCases.test.ts feeds the same lines to stateAt and must get the same answer, so the two never drift."""
    from screen.server.actions import card_state

    models = fixtures()
    day, new_year = "2018-03-11T", "2026-01-01T"

    def line(kind: str, at: str, card: str, **more) -> dict:
        return {"type": kind, "replay_time": at, "wall_time": None, "by": "Guard on duty", "card": card, **more}

    hall = ["A-001", "A-004", "A-006"]
    plans = [
        ("nothing done, 13:59:55", "base-starter.json", [], day + "13:59:55"),
        ("a pre-alert being checked", "base-starter.json", [], day + "13:51:30"),
        ("a follow-up still being checked", "base-starter.json", [], day + "13:53:05"),
        ("acknowledged", "base-starter.json", [line("acknowledged", day + "13:59:50", "A-009")], day + "13:59:55"),
        ("a pre-alert acknowledged, then High", "base-starter.json",
         [line("acknowledged", day + "13:51:30", "A-002")], day + "13:59:55"),
        ("a pre-alert acknowledged, still checked", "base-r001-off.json",
         [line("acknowledged", day + "13:50:12", "A-001")], day + "13:50:14"),
        ("a pre-alert acknowledged, then explained by the agent", "base-r001-off.json",
         [line("acknowledged", day + "13:50:12", "A-001")], day + "13:59:55"),
        ("closed", "base-starter.json",
         [line("closed", day + "14:00:00", "A-009", alerts=["A-009"], what="real", reason="Guard sent, handled on site", note="")],
         day + "14:00:05"),
        ("a follow-up after a close", "base-starter.json",
         [line("closed", day + "13:51:00", "A-001", alerts=["A-001"], what="confirm", reason="Explanation confirmed", note="")],
         day + "13:52:30"),
        ("an acknowledge from before a close", "base-starter.json",
         [line("acknowledged", day + "13:50:30", "A-001"),
          line("closed", day + "13:51:00", "A-001", alerts=["A-001"], what="confirm", reason="Explanation confirmed", note="")],
         day + "13:52:30"),
        ("not right", "base-starter.json",
         [line("reopened", day + "13:55:00", "A-001", alerts=hall, reason="Nobody booked the hall")], day + "13:55:10"),
        ("not right, then acknowledged and closed", "base-starter.json",
         [line("reopened", day + "13:55:00", "A-001", alerts=hall, reason="Nobody booked the hall"),
          line("acknowledged", day + "13:55:20", "A-001"),
          line("closed", day + "13:56:00", "A-001", alerts=hall, what="real", reason="Passed to the supervisor", note="")],
         day + "13:57:00"),
        ("explained by a rule from the start", "base-r004-start.json", [], day + "13:59:55"),
        ("a rule switched on mid-run", "base-r004-midrun.json", [], day + "13:59:55"),
        ("the never-seen run", "never-seen.json", [], new_year + "12:03:30"),
        ("a hint not confirmed, then not right", "never-seen.json",
         [line("reopened", new_year + "12:02:30", "A-011", alerts=["A-011"], reason="The bag is still there")],
         new_year + "12:02:40"),
    ]
    cases = []
    for name, fixture, events, at in plans:
        model = models[fixture]
        t = int((__import__("datetime").datetime.fromisoformat(at)
                 - __import__("datetime").datetime.fromisoformat(model["run"]["start"])).total_seconds())
        cards = {}
        for card in model["cards"]:
            state = card_state(model, events, card["id"], t)
            if state["arrived"]:
                cards[card["id"]] = {k: state[k] for k in ("open", "pending", "standing", "acknowledged", "closed")}
        cases.append({"name": name, "fixture": fixture, "events": events, "at": at, "cards": cards})
    return cases


def text(model) -> str:
    return json.dumps(model, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, model in fixtures().items():
        (OUT / name).write_text(text(model), encoding="utf-8")
        print(f"wrote {name}: {len(model['cards'])} cards")
    (OUT / CASES).write_text(text(state_cases()), encoding="utf-8")
    print(f"wrote {CASES}: {len(state_cases())} cases")
