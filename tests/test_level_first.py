"""level_first routing (R1) and inspection repair (R3), experiments/architecture_audit/p1_rules.json.

Offline: archived KPI runs replayed with archived or scripted decisions, no model call.
"""
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from security_augmented.agents import (
    AgentRun, InspectionRejected, OFFSET_GRID_US, additional_frame_indices, route_level_first, slot_class,
)
from security_augmented.contracts import Interval, VideoError
from security_augmented.evidence import CorroborationRequired
from security_augmented.video import _select
from security_augmented.workflow import Budget

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/architecture_audit"))
import replay  # noqa: E402

GOLDEN = json.loads((ROOT / "tests/fixtures/p1_legacy_golden.json").read_text())
RUNS = {run.name: run for run in replay.runs()}


def _available(run):
    try:
        replay.load(run)
        return True
    except (OSError, VideoError):
        return False


needs_videos = pytest.mark.skipif(not all(_available(r) for r in RUNS.values()), reason="CAVIAR source videos not available")


# ---------- the flag ----------

def test_routing_flag_defaults_to_legacy_and_rejects_unknown_values():
    assert Budget().routing == "legacy"
    assert Budget(routing="level_first").routing == "level_first"
    with pytest.raises(VideoError):
        Budget(routing="smart")


@needs_videos
@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_legacy_reproduces_the_frozen_decisions(name):
    """Golden signatures recorded on main at 0682d81, before any R1/R3 code (replay.py)."""
    analysis, used = replay.replay(RUNS[name])
    assert json.loads(json.dumps({"used": used, **replay.signature(analysis)})) == GOLDEN[name]


# ---------- routing order (pure) ----------

def finding(identifier, category, start_s, possible=None):
    observation = SimpleNamespace(id=identifier, category=category, possible_category=possible)
    citation = SimpleNamespace(interval=Interval(int(start_s * 1e6), int(start_s * 1e6) + 1))
    return SimpleNamespace(observation=observation, citation=citation)


def test_slot_classes():
    assert slot_class(finding("a", "object_placed", 1)) == (1, "claim")
    assert slot_class(finding("b", "object_removed", 1)) == (2, "claim")
    assert slot_class(finding("c", "object_appeared", 1)) == (2, "claim")  # no watch-list level yet: treated as 2
    assert slot_class(finding("d", "insufficient_evidence", 1, "object_placed")) == (1, "suspicion")
    assert slot_class(finding("e", "insufficient_evidence", 1, "person_moved")) == (None, "other")
    assert slot_class(finding("f", "person_moved", 1)) == (3, "routine")


def test_order_level_then_kind_then_time_and_the_cap():
    initial = {f.observation.id: f for f in [
        finding("walk", "person_moved", 0), finding("rem2", "object_removed", 2), finding("put9", "object_placed", 9),
        finding("sus5", "insufficient_evidence", 5, "object_placed"), finding("put3", "object_placed", 3),
        finding("susR", "insufficient_evidence", 1, "object_removed"), finding("appear", "person_appeared", 4)]}
    watch, leftover, over_cap, displaced = route_level_first(initial, ["walk", "appear"], 4)
    assert watch == ["put3", "put9", "sus5", "rem2"]  # level-1 claims, level-1 suspicion, then level 2
    assert over_cap == ["susR"] and leftover == [] and displaced == ["walk", "appear"]
    watch, leftover, _, displaced = route_level_first(initial, ["walk", "appear"], 7)
    assert len(watch) == 5 and leftover == ["walk", "appear"] and displaced == []


# ---------- level_first on archived runs, with scripted Verification ----------

def scripted(stored, verification, investigation=None):
    calls = iter(c for c in stored["role_calls"] if c["role"] == "investigation")
    contexts = []

    def decide(role, context):
        contexts.append((role, context))
        if role == "investigation" and investigation is not None:
            return investigation(context)
        if role == "investigation":
            call = next(calls, None)
            if call is None:
                raise VideoError("no archived Investigation decision")
            return json.loads(json.dumps(call["decision"]))
        if role == "verification":
            return verification(context)
        return {"action": "report", "lead_id": None, "emphasis": "uncertainty", "reason": "scripted"}
    return decide, contexts


def insufficient(context):
    return {"action": "verdict", "verdict": "insufficient", "ids": [context["candidate_id"]], "correspondence": [],
            "reason": "scripted"}


def level_first(name, verification=insufficient, investigation=None, **budget):
    stored, _, _ = replay.load(RUNS[name])
    decide, contexts = scripted(stored, verification, investigation)
    analysis, _ = replay.replay(RUNS[name], decide=decide, routing="level_first", **budget)
    return analysis, contexts


def slots(analysis):
    return [d for d in analysis.trace if d.actor == "routing" and d.action == "slot"]


@needs_videos
def test_leftbag_removal_at_54_s_now_gets_a_slot():
    analysis, _ = level_first("LeftBag")
    got = slots(analysis)
    assert [d.details["kind"] for d in got] == ["claim"] * 4
    removal = [d for d in got if d.details["level"] == 2 and d.reason == "level-2 claim"]
    starts = sorted(f.citation.interval.start_us for f in analysis.observations if f.observation.id in
                    {d.observation_ids[0] for d in removal})
    assert starts[-1] > 50_000_000  # the 54 s removal
    assert all(d.details["inspections"] == 1 for d in got)  # 4 inspections shared by 4 watch-list slots


@needs_videos
def test_a_suspicion_investigation_excluded_gets_a_slot_and_its_suspected_category():
    analysis, contexts = level_first("LeftBag_PickedUp")
    (suspicion,) = [d for d in slots(analysis) if d.details["kind"] == "suspicion"]
    assert suspicion.details["suspected_category"] == "object_removed" and suspicion.details["rank"] == 1
    first = next(c for role, c in contexts if role == "verification")
    assert first["candidate_id"] == suspicion.observation_ids[0] and first["suspected_category"] == "object_removed"
    assert first["routing"]["slot"] == "level-1 suspicion" or first["routing"]["slot"] == "level-2 suspicion"
    # It still reaches the guard: unresolved, it stays an 'unclear' alert.
    assert any(a["observation_id"] == suspicion.observation_ids[0] and a["reason_code"] == "unclear_observation"
               for a in analysis.review["alerts"])
    displaced = [d for d in analysis.trace if d.actor == "routing" and d.action == "no_slot"]
    assert [d.details["why"] for d in displaced] == ["displaced_routine"]


@needs_videos
def test_routine_gets_one_decision_and_no_inspection():
    seen = []

    def always_inspect(context):
        seen.append(context["candidate_id"])
        span = context["evidence"][context["candidate_id"]]["interval"]
        return {"action": "inspect", "modality": "frames", "start_us": span["start_us"], "end_us": span["end_us"],
                "reason": "scripted"}
    analysis, contexts = level_first("Walk2", always_inspect)
    routine = [d.observation_ids[0] for d in slots(analysis)]
    assert len(routine) == 4 and all(d.details["iterations"] == 1 and d.details["inspections"] == 0 for d in slots(analysis))
    assert sorted(seen) == sorted(routine)  # one decision each, never a second one
    assert not any(d.action == "inspect" for d in analysis.trace)  # no inspection was dispatched
    assert all(c["can_inspect_and_reconsider"] is False for role, c in contexts if role == "verification")


@needs_videos
def test_new_frames_hint_for_every_category_under_level_first_only():
    _, contexts = level_first("Walk2")
    assert all("new_frames_at_500ms_in_citation" in c for role, c in contexts if role == "verification")
    stored, _, _ = replay.load(RUNS["Walk2"])
    decide, legacy_contexts = scripted(stored, insufficient)
    replay.replay(RUNS["Walk2"], decide=decide)
    assert not any("new_frames_at_500ms_in_citation" in c for role, c in legacy_contexts if role == "verification")


@needs_videos
def test_calls_are_kept_for_later_watch_list_slots():
    """With 7 calls (Investigation, Reporting, 5 for Verification) and 4 watch-list slots, the first slot cannot
    use the decisions the three later ones need."""
    calls = []

    def bad_inspection(context):  # an inspection outside the candidate: refused, then recovered once
        calls.append(context["candidate_id"])
        return {"action": "inspect", "modality": "frames", "start_us": 0, "end_us": 1, "reason": "scripted"}
    # A valid Investigation decision that delegates nothing: the code still routes the four watch-list items.
    analysis, _ = level_first("LeftBag", bad_inspection, lambda c: {"action": "delegate", "ids": [], "reason": "scripted"},
                              max_agent_calls=7)
    order = [d.observation_ids[0] for d in slots(analysis)]
    assert set(calls) == set(order)  # every watch-list slot got at least one decision
    assert calls.count(order[0]) == 2  # the first one used its spare call, not the later ones'


# ---------- suspicion resolution ----------

@needs_videos
def test_a_suspicion_is_resolved_only_with_corroborating_new_evidence():
    stored, archived, video = replay.load(RUNS["LeftBag_PickedUp"])
    initial = {f.observation.id: f for e in archived.evidence if e.phase == "initial" for f in e.findings}
    (seed,) = [f for f in initial.values() if f.observation.category == "insufficient_evidence"
               and f.observation.possible_category == "object_removed"]
    other = next(f for f in initial.values() if f.citation.frames and f.citation.frames[0].id
                 not in {x.id for x in seed.citation.frames})
    witness = replace(seed, observation=replace(seed.observation, id="observation-new", category="object_removed",
                                                inspection_id="inspection-new", possible_category=None),
                      citation=replace(seed.citation, inspection_id="inspection-new",
                                       frames=(*seed.citation.frames, other.citation.frames[0])))
    quote = seed.observation.description[:40]
    action = {"action": "verdict", "verdict": "supported", "ids": [seed.observation.id, "observation-new"],
              "reason": "The bag is lifted off the floor.",
              "correspondence": [{"id": "observation-new", "status": "same_event", "seed_quote": quote,
                                  "other_quote": quote, "shared_frame_id": seed.citation.frames[0].id}]}
    visible = {seed.observation.id: seed, "observation-new": witness}

    def run(routing):
        r = AgentRun(video, None, None, Budget(max_candidates=4, routing=routing), [])
        r.initial = initial
        if routing == "level_first":
            r.slots[seed.observation.id] = {"kind": "suspicion", "suspected_category": "object_removed", "level": 2,
                                            "iterations": 4, "inspections": 2, "why": "level-2 suspicion"}
        return r
    ids, status, _, _, refined = run("level_first").verdict(seed, action, dict(visible))
    assert (status, refined, ids) == ("supported", "object_removed", [seed.observation.id, "observation-new"])
    with pytest.raises(CorroborationRequired):  # legacy: a suspicion can never be supported
        run("legacy").verdict(seed, action, dict(visible))
    alone = {**action, "ids": [seed.observation.id], "correspondence": []}
    with pytest.raises(CorroborationRequired):  # its own frames are never enough
        run("level_first").verdict(seed, alone, {seed.observation.id: seed})
    unresolved = {**alone, "verdict": "insufficient"}
    assert run("level_first").verdict(seed, unresolved, {seed.observation.id: seed})[1] == "insufficient"


# ---------- R3: inspection repair ----------

@needs_videos
@pytest.mark.parametrize("span_s, expected_step", [(3, 250), (8, 500)])
def test_a_request_with_no_new_frame_is_repaired_in_the_same_budget(span_s, expected_step):
    stored, archived, video = replay.load(RUNS["LeftBox"])
    seed = next(f for e in archived.evidence if e.phase == "initial" for f in e.findings)
    start = seed.citation.interval.start_us // 500_000 * 500_000
    interval = Interval(start, min(video.duration_us, start + span_s * 1_000_000))
    known = set(_select(video, interval, tuple(range(interval.start_us, interval.end_us, 500_000)))) - {None}
    requests = []

    def inspect(interval, modality, **options):
        requests.append((interval, options))
        return ()

    def run(routing):
        r = AgentRun(video, None, inspect, Budget(max_candidates=4, max_inspections=4, routing=routing), [],
                     sampled_indices=set(known))
        r.can_reconsider = True
        if routing == "level_first":
            r.slots[seed.observation.id] = {"kind": "claim", "level": 1, "iterations": 4, "inspections": 2,
                                            "why": "level-1 claim", "suspected_category": None}
        return r
    action = {"action": "inspect", "modality": "frames", "start_us": interval.start_us, "end_us": interval.end_us,
              "reason": "Is the bag put down here?"}
    with pytest.raises(InspectionRejected) as refused:
        run("legacy").reinspect(seed, action, {seed.observation.id: seed})
    assert refused.value.code == "no_new_frames"
    repaired = run("level_first")
    result = repaired.reinspect(seed, action, {seed.observation.id: seed})
    ((sent, options),) = requests
    assert options["sampling_step_ms"] == expected_step and result["repair"]["sampling_step_ms"] == expected_step
    assert repaired.inspections == 1  # same budget: one inspection
    if expected_step == 250:
        assert sent.start_us % OFFSET_GRID_US == 0 and options["visual_question"] == "Is the bag put down here?"
        assert seed.observation.id in repaired.fine_tasks
    else:
        assert sent.start_us == interval.start_us + OFFSET_GRID_US


@needs_videos
def test_per_candidate_inspection_budget():
    stored, archived, video = replay.load(RUNS["LeftBox"])
    seed = next(f for e in archived.evidence if e.phase == "initial" for f in e.findings)
    r = AgentRun(video, None, lambda *a, **k: (), Budget(max_candidates=4, max_inspections=4, routing="level_first"), [],
                 sampled_indices=set())
    r.can_reconsider = True
    r.slots[seed.observation.id] = {"kind": "claim", "level": 1, "iterations": 4, "inspections": 1,
                                    "why": "level-1 claim", "suspected_category": None}
    span = seed.citation.interval
    first = {"action": "inspect", "modality": "frames", "start_us": span.start_us, "end_us": span.end_us, "reason": "x"}
    r.reinspect(seed, first, {seed.observation.id: seed})
    second = {**first, "start_us": span.start_us + 1}
    with pytest.raises(InspectionRejected) as refused:
        r.reinspect(seed, second, {seed.observation.id: seed})
    assert refused.value.code == "candidate_inspection_budget"


# ---------- P1 entry points: archived first look, CLI ----------

@needs_videos
def test_replay_initial_scan_matches_the_harness_and_checks_the_video():
    from security_augmented.workflow import replay_initial_scan

    stored, archived, video = replay.load(RUNS["Rest_FallOnFloor"])
    entries = replay_initial_scan(RUNS["Rest_FallOnFloor"] / "run", video)
    expected = [replay._normalise(e) for e in archived.evidence if e.phase == "initial"]
    assert entries == expected
    categories = {f.observation.category for e in entries for f in e.findings}
    assert "person_fell" not in categories and "person_on_floor" in categories
    _, _, other = replay.load(RUNS["Walk2"])
    with pytest.raises(VideoError, match="another video"):
        replay_initial_scan(RUNS["Rest_FallOnFloor"] / "run", other)


@needs_videos
def test_analyze_video_with_a_replayed_first_look_sends_no_initial_scan():
    from security_augmented.workflow import analyze_video, replay_initial_scan

    stored, archived, video = replay.load(RUNS["LeftBox"])
    initial = replay_initial_scan(RUNS["LeftBox"] / "run", video)

    class Provider:
        def infer(self, request):
            raise AssertionError("no Perception call expected")

    decide, contexts = scripted(stored, insufficient, lambda c: {"action": "delegate", "ids": [], "reason": "scripted"})
    budget = replay.budget_of(archived, routing="level_first")
    analysis = analyze_video(Path(archived.video.source_path), Provider(), budget=budget, decide=decide,
                             controller="langgraph", initial_evidence=initial)
    assert [e for e in analysis.evidence if e.phase == "initial"] == initial
    assert analysis.completion["initial_scan"] == "completed" and analysis.budget.routing == "level_first"
    assert [d.details["kind"] for d in slots(analysis)] == ["claim"]


def test_cli_routing_and_replay_need_live_mode(tmp_path, capsys):
    from security_augmented.workflow import main

    for flags in (["--routing", "level_first"], ["--replay-initial-scan", str(tmp_path)]):
        with pytest.raises(SystemExit):
            main([str(tmp_path / "v.mkv"), "--archive", str(tmp_path), "--output", str(tmp_path / "out"), *flags])
        assert "apply to live video analysis" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main([str(tmp_path / "v.mkv"), "--live", "--routing", "smart", "--output", str(tmp_path / "o")])


def test_p1_scorer_on_a_set_built_from_archived_runs(tmp_path):
    """Both arms point at the same archived runs: the scorer runs end to end and finds no difference."""
    sys.path.insert(0, str(ROOT / "experiments/architecture_audit"))
    import p1_score

    chosen = ["LeftBag", "LeftBag_PickedUp", "Rest_SlumpOnFloor"]
    for repeat in (1, 2):
        for arm in ("baseline", "treatment"):
            for name in chosen:
                d = tmp_path / f"r{repeat}" / arm / name
                d.mkdir(parents=True)
                (d / "run").symlink_to(RUNS[name] / "run")
                video = json.loads((RUNS[name] / "run/analysis.json").read_text())["analysis"]["video"]["source_path"]
                (d / "meta.json").write_text(json.dumps({"repeat": repeat, "arm": arm, "name": name,
                                                         "video": Path(video).name, "exit_code": 0}))
    p1_score.main([str(tmp_path)])
    out = json.loads((tmp_path / "p1_results.json").read_text())
    assert out["recall"]["lost"] == [] and out["success"]["S1_no_recall_loss"]
    assert out["false_supported"]["baseline"] == out["false_supported"]["treatment"]
    # Archived Slump false fall at 2.5 s is a false 'supported'; LeftBag's 1.5 / 4.0 s items are disputed, not counted.
    slump = out["per_run"]["baseline/r1"]["Rest_SlumpOnFloor"]
    assert slump["false_supported"] == 1 and out["per_run"]["baseline/r1"]["LeftBag"]["false_supported"] == 0
    assert out["suspicions"]["baseline_inspected"] == 0 and not out["success"]["S2_suspicions"]
    assert (tmp_path / "P1_RESULTS.md").read_text().startswith("# P1 results")


def test_p1_scorer_refuses_an_aborted_set_and_sums_spending(tmp_path, capsys):
    sys.path.insert(0, str(ROOT / "experiments/architecture_audit"))
    import p1_score

    d = tmp_path / "r1" / "baseline" / "LeftBag"
    d.mkdir(parents=True)
    (d / "run").symlink_to(RUNS["LeftBag"] / "run")
    (d / "meta.json").write_text(json.dumps({"repeat": 1, "arm": "baseline", "name": "LeftBag", "video": "LeftBag.mpg",
                                             "exit_code": 0}))
    assert p1_score.main([str(tmp_path), "--spent"]) == 0
    assert abs(float(capsys.readouterr().out) - 0.19) < 0.01  # archived LeftBag: agents + targeted inspections
    (tmp_path / "README.md").write_text("# ABORTED — do not score\n")
    with pytest.raises(SystemExit, match="ABORTED"):
        p1_score.main([str(tmp_path)])
    assert not (tmp_path / "p1_results.json").exists()


def test_p1_correction_2_videos_follow_its_selection_rule():
    """Correction 2 keeps exactly the videos whose agent input holds an object claim or object suspicion."""
    sys.path.insert(0, str(ROOT / "experiments/architecture_audit"))
    import replay
    from security_augmented.agents import slot_class
    from security_augmented.floor_check import is_candidate
    from security_augmented.workflow import replay_initial_scan

    objects = {"object_placed", "object_removed", "object_appeared", "object_disappeared"}
    chosen = set()
    for run in replay.runs():
        _, _, video = replay.load(run)
        initial = {f.observation.id: f for e in replay_initial_scan(run / "run", video) if e.modality == "frames"
                   for f in e.findings}.values()
        for f in initial:
            if is_candidate(f.observation) or slot_class(f)[1] not in ("claim", "suspicion"):
                continue
            o = f.observation
            if o.category in objects or (o.category == "insufficient_evidence" and o.possible_category in objects):
                chosen.add(run.name)
    frozen = json.loads((ROOT / "experiments/architecture_audit/p1_rules_correction_2.json").read_text())["videos"]
    assert chosen == set(frozen)
