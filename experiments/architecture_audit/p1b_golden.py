"""Golden requests before the P1b change: every request the agents would send (contents + full config, sha256) and the
signature of every replay, for legacy and level_first on the 16 KPI runs and on the P1 PickedUp fixture. No model call.

    .venv/bin/python experiments/architecture_audit/p1b_golden.py tests/fixtures/p1b_request_golden.json
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay  # noqa: E402

FIXTURE = replay.ROOT / "tests/fixtures/p1b_pickedup_r1"  # P1 reduced, r1 treatment LeftBag_PickedUp (live answers)


def cases():
    for run in replay.runs():
        for routing in ("legacy", "level_first"):
            yield f"{run.name}/{routing}", run, routing
    yield "PickedUp_P1_r1/level_first", FIXTURE, "level_first"


def record():
    out = {}
    for key, run, routing in cases():
        analysis, used, sent = replay.requests(run, routing=routing)
        out[key] = {"used": used, "requests": [[r["role"], replay.request_digest(r)] for r in sent],
                    **replay.signature(analysis)}
        print(f"{key:36s} requests {len(sent):2d} faithful={used['faithful']}")
    return out


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(record(), indent=1) + "\n")
