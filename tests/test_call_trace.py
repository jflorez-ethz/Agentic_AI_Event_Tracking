"""Per-call trace (brief step 0): schema, derivation from frozen runs, and the new live instrumentation. Offline."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from security_augmented.agents import RoleHTTPBudget
from security_augmented.call_trace import calls, run_instrumentation, trace

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "docs/trace_schema.json").read_text())
RUNS = [ROOT / line for f in ("runs.txt", "runs_heldout.txt")
        for line in (ROOT / "experiments/kpi" / f).read_text().split()]


@pytest.mark.parametrize("run", RUNS, ids=lambda p: p.name)
def test_frozen_runs_give_valid_traces(run):
    jsonschema = pytest.importorskip("jsonschema")
    result = json.loads((run / "run/analysis.json").read_text())
    doc = trace(result, run.name)
    jsonschema.validate(doc, SCHEMA)
    kinds = [c["kind"] for c in doc["calls"]]
    an = result["analysis"]
    assert kinds.count("perception_initial") == sum(e["phase"] == "initial" for e in an["evidence"])
    assert sum(k.startswith("role_") for k in kinds) == len(result["role_calls"])
    # Frozen runs predate the clock: honest nulls, never invented values.
    assert all(c["timing"]["sent_unix_ms"] is None for c in doc["calls"])
    assert doc["host"] is None and "host" in doc["not_recorded"]
    for c in doc["calls"]:
        if c["kind"] == "perception_initial":
            assert c["input"]["image_count"] == len(c["input"]["images"]) > 0
            assert c["usage"]["prompt"] > 0 and c["cost_usd"]["standard"] == pytest.approx(2 * c["cost_usd"]["launch"], abs=2e-6)
        assert "generation.temperature" in c["provenance"]["not_recorded"]


def test_http_budget_records_clock_and_size_without_touching_the_request():
    budget = RoleHTTPBudget(2, media_limit=1)
    request = SimpleNamespace(content=b'{"contents": "x"}')
    budget.before_send(request)  # media request (no role attempt open)
    budget.after_response(SimpleNamespace(status_code=200))
    m = budget.media_attempts[0]
    assert m["request_bytes"] == 17 and m["http_status"] == 200 and m["received_unix_ms"] >= m["sent_unix_ms"] > 0
    assert request.content == b'{"contents": "x"}'
    budget.attempts = []
    budget.before_send(SimpleNamespace(content=b"abc"))
    budget.after_response(SimpleNamespace(status_code=429))
    assert budget.attempts[0]["request_bytes"] == 3 and budget.attempts[0]["http_status"] == 429


def test_new_runs_map_clock_to_perception_calls():
    result = json.loads((RUNS[0] / "run/analysis.json").read_text())
    n = sum(1 for e in result["analysis"]["evidence"] if e.get("inference"))
    result["media_attempts"] = [{"request_number": k + 1, "sent_unix_ms": 1000 + k, "received_unix_ms": 2000 + k,
                                 "request_bytes": 10, "http_status": 200} for k in range(n)]
    result["instrumentation"] = run_instrumentation(900, 5000)
    doc = trace(result, "x")
    perception = [c for c in doc["calls"] if c["kind"].startswith("perception")]
    assert [c["timing"]["sent_unix_ms"] for c in perception] == [1000 + k for k in range(n)]
    assert "timing.sent_unix_ms" in perception[0]["provenance"]["measured"]
    assert doc["host"]["logical_cpus"] and all(a["emitted_unix_ms"] == 5000 for a in doc["alerts"])
    assert doc["not_recorded"] == []


def test_calls_cover_cost_of_a_frozen_run_like_the_kpi_script():
    import sys
    sys.path.insert(0, str(ROOT / "experiments/kpi"))
    import kpi

    result = json.loads((RUNS[0] / "run/analysis.json").read_text())
    c = kpi.cost(result)
    total = sum(x["cost_usd"]["launch"] for x in calls(result))
    assert total == pytest.approx(c["launch"]["perception"] + c["launch"]["agents"], abs=1e-4)
