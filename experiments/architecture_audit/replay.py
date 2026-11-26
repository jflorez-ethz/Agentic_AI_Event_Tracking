"""Offline replay of the 16 KPI runs through the current agent layer, with no model call.

The archived first look (phase 'initial') is fed to `workflow._analyze` unchanged, except that the
pre-floor-check category person_fell is read as person_on_floor (p1_rules.json, inputs.normalisation).
Model decisions come from the archived role calls, in order; targeted inspections come from the archived
targeted evidence with the same interval and modality; the floor probe is unavailable offline (probe_failed).
Because the code and the agents' inputs changed since the KPI runs, a replay is a deterministic regression
fixture, not a reproduction of the original run: `faithful` says whether every archived decision was used.

    .venv/bin/python experiments/architecture_audit/replay.py --golden tests/fixtures/p1_legacy_golden.json
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace
from pathlib import Path

from pydantic import TypeAdapter

from security_augmented.contracts import VideoError
from security_augmented.video import ingest
from security_augmented.workflow import Analysis, Budget, _analyze

ROOT = Path(__file__).resolve().parents[2]
LEGACY = {"person_fell": "person_on_floor"}


def runs():
    for listing in ("runs.txt", "runs_heldout.txt"):
        for line in (ROOT / "experiments/kpi" / listing).read_text().split():
            yield ROOT / line


def _normalise(entry):
    findings = tuple(replace(f, observation=replace(
        f.observation, category=LEGACY.get(f.observation.category, f.observation.category),
        possible_category=LEGACY.get(f.observation.possible_category, f.observation.possible_category)))
        for f in entry.findings)
    return replace(entry, findings=findings)


def load(run):
    stored = json.loads((run / "run/analysis.json").read_text())
    analysis = TypeAdapter(Analysis).validate_python(stored["analysis"])
    video = ingest(Path(analysis.video.source_path))
    if video.sha256 != analysis.video.sha256:
        raise VideoError(f"{run.name}: source video differs from the archived one")
    return stored, analysis, video


def budget_of(analysis, **changes):
    fields = {k: v for k, v in asdict(analysis.budget).items() if k in Budget.__dataclass_fields__}
    return Budget(**{**fields, **changes})


def replay(run, *, decide=None, **budget_changes):
    """Run the agent layer on the archived first look. decide=None replays the archived decisions."""
    stored, archived, video = load(run)
    initial = [_normalise(e) for e in archived.evidence if e.phase == "initial"]
    targeted = [e for e in archived.evidence if e.phase == "targeted"]
    calls = [(c["role"], c.get("decision")) for c in stored["role_calls"]]
    used = {"decisions": 0, "inspections": 0, "unmatched": 0}

    def archived_decide(role, context):
        if used["decisions"] >= len(calls) or calls[used["decisions"]][0] != role or calls[used["decisions"]][1] is None:
            used["unmatched"] += 1
            raise VideoError("no archived decision for this call")
        used["decisions"] += 1
        return json.loads(json.dumps(calls[used["decisions"] - 1][1]))

    def inspect(interval, modality, **options):
        match = [e for e in targeted if e.modality == modality and e.interval == interval]
        if not match:
            raise VideoError("no archived inspection for this request")
        used["inspections"] += 1
        return (match[0],)

    def floor_ask(times_us, phase):
        raise VideoError("floor probe unavailable offline")

    analysis = _analyze(video, list(initial), inspect, budget_of(archived, **budget_changes),
                        decide=decide or archived_decide, controller="langgraph", initial_scan="completed",
                        relational_tasks=bool(stored.get("independent_relational_tasks")), adaptive=True,
                        floor_ask=floor_ask)
    faithful = decide is None and used["decisions"] == len(calls) and not used["unmatched"]
    return analysis, {**used, "archived_decisions": len(calls), "faithful": faithful}


def signature(analysis):
    """What a regression test compares: every trace step (actor, action, ids, details) and every event."""
    def clean(value):
        return json.loads(json.dumps(value, default=str))
    return {
        "trace": [[d.actor, d.action, list(d.observation_ids), clean(d.details)] for d in analysis.trace],
        "events": [[e.category, e.verdict, e.interval.start_us, e.interval.end_us, list(e.observation_ids)]
                   for e in (*analysis.timeline, *analysis.unresolved)],
        "completion": clean({k: v for k, v in (analysis.completion or {}).items() if k != "observation_dispositions"}),
        "alerts": [[a["category"], a["reason_code"], a["observation_id"]] for a in (analysis.review or {}).get("alerts", [])],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--golden", type=Path, help="write the signatures of every run to this file")
    args = parser.parse_args()
    out = {}
    for run in runs():
        analysis, used = replay(run)
        out[run.name] = {"used": used, **signature(analysis)}
        print(f"{run.name:24s} decisions {used['decisions']}/{used['archived_decisions']} inspections {used['inspections']} "
              f"faithful={used['faithful']} events={len(out[run.name]['events'])}")
    if args.golden:
        args.golden.parent.mkdir(parents=True, exist_ok=True)
        args.golden.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
