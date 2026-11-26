"""P1 offline counts: where level_first routing moves the slots, and what the R3 repair would recover.

No model call. Investigation's archived decision is replayed; every Verification call answers a stub verdict
('insufficient'), so only the routing and the budgets are measured, not verdict quality (that needs the live P1).

    .venv/bin/python experiments/architecture_audit/p1_offline.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay  # noqa: E402

from security_augmented.agents import InspectionRejected, OFFSET_GRID_US, additional_frame_indices  # noqa: E402
from security_augmented.contracts import Interval  # noqa: E402

ROUTINE = {"person_moved", "person_appeared"}


def stub_decider(stored):
    calls = iter(c for c in stored["role_calls"] if c["role"] == "investigation")

    def decide(role, context):
        if role == "investigation":
            call = next(calls, None)
            if call is None or call.get("decision") is None:
                from security_augmented.contracts import VideoError
                raise VideoError("no archived Investigation decision")
            return json.loads(json.dumps(call["decision"]))
        if role == "verification":
            return {"action": "verdict", "verdict": "insufficient", "ids": [context["candidate_id"]],
                    "correspondence": [], "reason": "offline stub: routing count only"}
        return {"action": "report", "lead_id": None, "emphasis": "uncertainty", "reason": "offline stub"}
    return decide


def baseline_slots(stored):
    """Candidates the archived run verified, by kind (from its own trace)."""
    a = stored["analysis"]
    category = {f["observation"]["id"]: (f["observation"]["category"], f["observation"].get("possible_category"))
                for e in a["evidence"] for f in e["findings"]}
    out = Counter()
    for t in a["trace"]:
        if t["actor"] == "investigation" and t["action"] == "delegate":
            for i in t["observation_ids"]:
                cat, possible = category[i]
                out["routine" if cat in ROUTINE else "suspicion" if cat == "insufficient_evidence" else "watch"] += 1
    decisions = Counter()
    current = None
    for t in a["trace"]:
        if t["actor"] == "verification" and t["action"] == "decision":
            decisions["all"] += 1
    return out, decisions


def main():
    total = Counter()
    rows = []
    for run in replay.runs():
        stored, archived, video = replay.load(run)
        analysis, _ = replay.replay(run, decide=stub_decider(stored), routing="level_first")
        slots = [d for d in analysis.trace if d.actor == "routing" and d.action == "slot"]
        no_slot = [d for d in analysis.trace if d.actor == "routing" and d.action == "no_slot"]
        kinds = Counter(d.details["kind"] for d in slots)
        base, _ = baseline_slots(stored)
        # Suspicions present in the agents' input (person_fell read as person_on_floor goes to the floor check).
        initial = {f.observation.id: f for e in archived.evidence if e.phase == "initial" for f in e.findings}
        row = {"video": run.name, "baseline": dict(base), "level_first": dict(kinds),
               "over_cap": sum(d.details["why"] == "cap" for d in no_slot),
               "displaced_routine": sum(d.details["why"] == "displaced_routine" for d in no_slot),
               "routine_decisions_cap": sum(1 for d in slots if d.details["kind"] in ("routine", "other"))}
        rows.append(row)
        for k, v in base.items():
            total["baseline_" + k] += v
        for k, v in kinds.items():
            total["level_first_" + k] += v
        total["over_cap"] += row["over_cap"]
        total["displaced_routine"] += row["displaced_routine"]
        total["routine_decisions_cap"] += row["routine_decisions_cap"]
        if run.name == "LeftBag":
            removal = [f for f in initial.values() if f.observation.category == "object_removed"
                       and f.citation.interval.start_us > 50_000_000]
            ids = {d.observation_ids[0] for d in slots}
            total["leftbag_54s_removal_slot"] = int(bool(removal) and removal[0].observation.id in ids)
        print(f"{run.name:22s} baseline {dict(base)}  level_first {dict(kinds)}  over cap {row['over_cap']}  "
              f"routine displaced {row['displaced_routine']}")

    # Baseline Verification decisions spent on routine items, from the archived traces (audit, traces.py).
    traces = json.loads((HERE / "traces.json").read_text())
    routine_baseline = sum(len(r["path"]) for r in traces if r["category"] in ROUTINE)

    # R3: the inspections the archived runs had refused (no_new_frames): does the offset grid add frames?
    repaired = refused = 0
    for run in replay.runs():
        stored, archived, video = replay.load(run)
        known = {f["display_index"] for e in stored["analysis"]["evidence"] if e.get("inspection") and e["status"] == "success"
                 for f in e["inspection"]["frames"]}
        for t in stored["analysis"]["trace"]:
            d = t.get("details") or {}
            if t["action"] == "inspection_rejected" and d.get("code") == "no_new_frames":
                r = d["requested"]
                if (r.get("sampling_step_ms") or 500) != 500:
                    continue
                refused += 1
                # p1_rules_correction_1.json: aligned 250 ms for spans up to 5 s, else the shifted 500 ms grid.
                # Whether the candidate had already used its 250 ms inspection is not checked here.
                attempts = []
                if r["end_us"] - r["start_us"] <= 5_000_000:
                    attempts.append((Interval(r["start_us"] // OFFSET_GRID_US * OFFSET_GRID_US, r["end_us"]), 250))
                attempts.append((Interval(r["start_us"] + OFFSET_GRID_US, r["end_us"]), 500))
                for interval, step in attempts:
                    try:
                        additional_frame_indices(video, interval, step, known)
                        repaired += 1
                        break
                    except InspectionRejected:
                        continue

    print("\n=== Totals over the 16 runs ===")
    print(f"Slots, baseline (archived delegation): watch-list {total['baseline_watch']}, suspicions "
          f"{total['baseline_suspicion']}, routine {total['baseline_routine']}")
    print(f"Slots, level_first: watch-list claims {total['level_first_claim']}, suspicions {total['level_first_suspicion']}, "
          f"routine/other {total['level_first_routine'] + total['level_first_other']}; over the cap {total['over_cap']}; "
          f"routine displaced {total['displaced_routine']}")
    print(f"Verification decisions on routine items: baseline {routine_baseline} (archived); level_first at most "
          f"{total['routine_decisions_cap']} (1 per routine slot)")
    print(f"LeftBag object_removed at 54 s gets a slot under level_first: {'yes' if total['leftbag_54s_removal_slot'] else 'no'}")
    print(f"R3: refused 500 ms requests in the archive {refused}; the repair adds frames for at least {repaired} "
          f"(lower bound: 'known' includes frames sampled later in the run)")
    (HERE / "p1_offline.json").write_text(json.dumps({"rows": rows, "totals": dict(total), "routine_decisions_baseline":
                                                      routine_baseline, "r3": {"refused": refused, "repaired": repaired}},
                                                     indent=1) + "\n")


if __name__ == "__main__":
    main()
