"""The run models the front-end tests use are what the server builds from the sample today."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("make_fixtures", ROOT / "screen" / "tools" / "make_fixtures.py")
make_fixtures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_fixtures)


def test_the_committed_fixtures_are_current():
    built = make_fixtures.fixtures()
    assert sorted(built) == ["base-r001-off.json", "base-r004-midrun.json", "base-r004-start.json",
                             "base-starter.json", "never-seen.json"]
    for name, model in built.items():
        path = make_fixtures.OUT / name
        assert path.is_file(), f"{name} is missing: run .venv/bin/python screen/tools/make_fixtures.py"
        assert path.read_text(encoding="utf-8") == make_fixtures.text(model), \
            f"{name} is out of date: run .venv/bin/python screen/tools/make_fixtures.py"


def test_the_shared_state_cases_are_current():
    """The same session lines go to actions.card_state here and to stateAt in the front-end tests."""
    path = make_fixtures.OUT / make_fixtures.CASES
    cases = make_fixtures.state_cases()
    assert len(cases) >= 15 and all(case["cards"] for case in cases)
    assert path.is_file(), "state-cases.json is missing: run .venv/bin/python screen/tools/make_fixtures.py"
    assert path.read_text(encoding="utf-8") == make_fixtures.text(cases), \
        "state-cases.json is out of date: run .venv/bin/python screen/tools/make_fixtures.py"
