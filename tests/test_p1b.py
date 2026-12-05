"""P1b: what a verdict on a suspicion means (experiments/architecture_audit/p1b_rules.json). Offline, no model call."""
import json
import sys
from pathlib import Path

import pytest

from security_augmented.agents import SUSPICION_VERDICT, SUSPICION_VERDICT_INSTRUCTION
from security_augmented.contracts import VideoError
from security_augmented.workflow import Budget

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/architecture_audit"))
import p1b_golden  # noqa: E402
import replay  # noqa: E402

RULES = json.loads((ROOT / "experiments/architecture_audit/p1b_rules.json").read_text())
GOLDEN = json.loads((ROOT / "tests/fixtures/p1b_request_golden.json").read_text())
FIXTURE = p1b_golden.FIXTURE
SUSPICION = "observation-eced90383d04bbcd660a697e5464831b401b067a6206609ccf86d7b4751623a7"  # PickedUp, object_removed?


def _available(run):
    try:
        replay.load(run)
        return True
    except Exception:
        return False


needs_videos = pytest.mark.skipif(not all(_available(r) for _, r, _ in p1b_golden.cases()),
                                  reason="CAVIAR source videos not available")


def test_texts_are_the_frozen_ones():
    assert SUSPICION_VERDICT == RULES["change"]["context_text"]
    assert SUSPICION_VERDICT_INSTRUCTION == RULES["change"]["system_instruction_addendum"]


def test_flag_only_with_level_first():
    assert Budget().suspicion_semantics is False
    Budget(routing="level_first", suspicion_semantics=True)
    with pytest.raises(VideoError):
        Budget(suspicion_semantics=True)
    with pytest.raises(VideoError):
        Budget(routing="level_first", suspicion_semantics=1)


@needs_videos
@pytest.mark.parametrize("key", sorted(GOLDEN))
def test_requests_byte_identical_without_the_flag(key):
    """legacy and level_first (flag off): every request (contents + full config) and the replay are as before."""
    run, routing = next((r, ro) for k, r, ro in p1b_golden.cases() if k == key)
    analysis, used, sent = replay.requests(run, routing=routing)
    assert [[r["role"], replay.request_digest(r)] for r in sent] == GOLDEN[key]["requests"]
    assert used == GOLDEN[key]["used"]
    sig = replay.signature(analysis)
    assert {k: sig[k] for k in ("trace", "events", "completion", "alerts")} == \
        {k: GOLDEN[key][k] for k in ("trace", "events", "completion", "alerts")}


@needs_videos
def test_pickedup_suspicion_gets_the_meaning_and_nothing_else_changes():
    """Replay of the live P1 PickedUp answers with the flag: only the suspicion's Verification requests change."""
    analysis, used, sent = replay.requests(FIXTURE, routing="level_first", suspicion_semantics=True)
    assert used["faithful"]
    golden = GOLDEN["PickedUp_P1_r1/level_first"]["requests"]
    assert len(sent) == len(golden)
    changed = []
    for k, (request, (role, digest)) in enumerate(zip(sent, golden)):
        context = json.loads(request["contents"])
        system = request["config"]["system_instruction"]
        if "suspicion_verdict" in context:
            changed.append(k)
            assert role == request["role"] == "verification" and context["candidate_id"] == SUSPICION
            assert context["suspected_category"] == "object_removed"
            assert context["suspicion_verdict"] == SUSPICION_VERDICT.format(category="object_removed")
            assert "did object_removed happen?" in context["suspicion_verdict"]
            assert system.count(SUSPICION_VERDICT_INSTRUCTION) == 1
        else:
            assert SUSPICION_VERDICT_INSTRUCTION not in system
            assert replay.request_digest(request) == digest  # byte-identical to the request sent without the flag
    assert changed, "the suspicion's Verification calls must carry the meaning"
    # Same archived answers, so the same outcome: the suspicion is still judged 'unsupported' and not resolved.
    assert not [d for d in analysis.trace if d.action == "suspicion_resolved"]


def _supported_instead(role, k, decision, context):
    """What-if: the archived 'unsupported' verdict on the suspicion, answered as the new meaning asks."""
    if role == "verification" and context.get("candidate_id") == SUSPICION and decision.get("action") == "verdict":
        return {**decision, "verdict": "supported",
                "reason": "New 250 ms frames show the person lifting the bag off the floor and carrying it away."}
    return decision


@needs_videos
def test_pickedup_answer_under_the_new_meaning_resolves_the_suspicion():
    """With the live Perception answer (object_removed, lift seen) the code accepts 'supported': resolved as removal."""
    analysis, used, _ = replay.requests(FIXTURE, rewrite=_supported_instead, routing="level_first",
                                        suspicion_semantics=True)
    assert used["faithful"]
    resolved = [d for d in analysis.trace if d.action == "suspicion_resolved"]
    assert len(resolved) == 1 and resolved[0].details == {"candidate_id": SUSPICION, "suspected_category": "object_removed"}
    events = [e for e in analysis.timeline if SUSPICION in e.observation_ids]
    assert [(e.category, e.verdict) for e in events] == [("object_removed", "supported")]
    assert 39_500_000 <= events[0].interval.start_us <= 41_500_000  # truth: removal at 40.88 s


@needs_videos
def test_legacy_ignores_the_meaning_even_if_asked():
    """The flag cannot reach legacy (Budget refuses it), and legacy contexts never carry the key."""
    _, _, sent = replay.requests(FIXTURE, routing="legacy")
    assert all("suspicion_verdict" not in json.loads(r["contents"]) for r in sent)


def test_cli_guards(tmp_path, capsys):
    from security_augmented.workflow import main

    video = tmp_path / "v.mkv"
    with pytest.raises(SystemExit):
        main([str(video), "--live", "--authorize-footage-transfer", "--authorize-observation-text-transfer",
              "--suspicion-semantics", "--output", str(tmp_path / "o")])
    assert "--suspicion-semantics requires --routing level_first" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main([str(video), "--archive", str(tmp_path), "--routing", "level_first", "--suspicion-semantics",
              "--output", str(tmp_path / "o")])
    assert "apply to live video analysis" in capsys.readouterr().err


@needs_videos
def test_p1b_scorer_on_a_set_built_from_replays(tmp_path):
    """Baseline = archived PickedUp answers; treatment = the what-if 'supported' answer: R1 counts the resolutions."""
    import p1b_score
    from dataclasses import asdict

    analysis_base, _, _ = replay.requests(FIXTURE, routing="level_first")
    analysis_treat, _, _ = replay.requests(FIXTURE, rewrite=_supported_instead, routing="level_first",
                                           suspicion_semantics=True)
    video = Path(json.loads((FIXTURE / "run/analysis.json").read_text())["analysis"]["video"]["source_path"]).name
    for repeat in (1, 2, 3):
        for arm, analysis in (("baseline", analysis_base), ("treatment", analysis_treat)):
            d = tmp_path / f"r{repeat}" / arm / "LeftBag_PickedUp"
            (d / "run").mkdir(parents=True)
            (d / "run/analysis.json").write_text(json.dumps({"analysis": asdict(analysis), "role_calls": []}, default=str))
            (d / "meta.json").write_text(json.dumps({"repeat": repeat, "arm": arm, "name": "LeftBag_PickedUp",
                                                     "video": video, "exit_code": 0}))
    assert p1b_score.main([str(tmp_path)]) == 1  # Browse2 absent: R2 cannot hold
    out = json.loads((tmp_path / "p1b_results.json").read_text())
    assert out["failures"] == [] and out["pickedup_treatment_repeats_resolved"] == [1, 2, 3]
    assert out["success"]["R1_pickedup"] and out["success"]["R3_no_loss"] and not out["success"]["R2_browse2"]
    assert all(x["correct"] and x["arm"] == "treatment" for x in out["resolved"]) and len(out["resolved"]) == 3
    (tmp_path / "README.md").write_text("# ABORTED — do not score\n")
    with pytest.raises(SystemExit, match="ABORTED"):
        p1b_score.main([str(tmp_path)])
