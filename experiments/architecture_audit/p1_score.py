"""Score the P1 live runs against p1_rules.json (and correction 1). No model call: run folders and truth only.

    .venv/bin/python experiments/architecture_audit/p1_score.py experiments/p1_runs/<set>

Reads <set>/r<k>/<arm>/<Video>/{run/analysis.json, meta.json}; writes <set>/p1_results.json and <set>/P1_RESULTS.md.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "experiments/kpi"))
import kpi  # noqa: E402

RULES = json.loads((HERE / "p1_rules.json").read_text())
TOL = 2.0
# Floor alerts (person_on_floor) answer the person_fell reference events, identically in both arms.
MAPPING = {"object_placed": ["object_placed"], "object_removed": ["object_removed"],
           "person_fell": ["person_fell", "person_on_floor"]}
DISPUTED = {"LeftBag": [1.5, 4.0]}  # set-down / pick-up: physically real, not reference events
ROUTINE = {"person_moved", "person_appeared"}
WATCH = {"object_placed", "object_removed", "person_enters_area", "object_appeared", "object_disappeared"}
PRICE = (0.75, 3.75)


def truth(name, video_file, analysis):
    dev = json.loads((ROOT / "experiments/kpi/rules.json").read_text())["videos"]
    held = json.loads((ROOT / "experiments/kpi/heldout_truth.json").read_text())["videos"]
    if video_file in held:
        return [{"category": e["category"], "t": e["t"]} for e in held[video_file]["events"]], \
            held[video_file].get("unscorable_after_s")
    return kpi.xml_events(ROOT / "data/annotations" / dev[video_file]["xml"], analysis["video"]), None


def usage_tokens(u):
    u = dict(u or {})
    return u.get("prompt_token_count", 0) + u.get("candidates_token_count", 0) + u.get("thoughts_token_count", 0)


def usd(u):
    u = dict(u or {})
    return (u.get("prompt_token_count", 0) * PRICE[0]
            + (u.get("candidates_token_count", 0) + u.get("thoughts_token_count", 0)) * PRICE[1]) / 1e6


def run_cost(result):
    """Agents, targeted inspections, floor probes and floor assessments; the replayed first look costs nothing."""
    an = result["analysis"]
    return (sum(usd(c["usage"]) for c in result.get("role_calls", []))
            + sum(usd(e["inference"]["usage"]) for e in an["evidence"] if e.get("inference") and e["phase"] != "initial")
            + sum(usd(((i.get("assessment") or {}).get("inference") or {}).get("usage")) for i in an.get("floor_incidents") or []))


def spent(set_dir):
    """Cost so far of the finished runs of a set (the launcher's spending cap)."""
    return sum(run_cost(json.loads(p.read_text())) for p in Path(set_dir).glob("r*/*/*/run/analysis.json"))


def score_run(run_dir, meta):
    result = json.loads((run_dir / "run/analysis.json").read_text())
    an = result["analysis"]
    events, cut = truth(meta["name"], meta["video"], an)
    items = [i for i in kpi.human_items(an) if cut is None or i["start"] < cut]
    matched, false_idx, _ = kpi.match(items, events, TOL, MAPPING)
    reached = sorted({round(events[e]["t"], 2) for _, e in matched})
    disputed = DISPUTED.get(meta["name"], [])
    false_supported = [items[i] for i in false_idx if items[i]["kind"] == "supported"
                       and not any(abs(items[i]["start"] - t) <= TOL or abs(items[i]["end"] - t) <= TOL for t in disputed)]
    initial = {f["observation"]["id"]: f["observation"] for e in an["evidence"] if e["phase"] == "initial" for f in e["findings"]}
    suspicions = {i for i, o in initial.items() if o["category"] == "insufficient_evidence" and o.get("possible_category") in WATCH}
    trace = an["trace"]
    inspected, decisions, candidate = set(), defaultdict(int), None
    pending = []
    for k, t in enumerate(trace):
        if t["actor"] == "verification" and t["action"] == "decision":
            pending.append(k)
        if t["actor"] == "verification" and t["action"] == "inspect" and t["observation_ids"]:
            seed = t["observation_ids"][0]
            after = next((u for u in trace[k + 1:] if u["actor"] == "verification" and u["action"] in ("tool_result", "tool_failure")), None)
            if after and after["action"] == "tool_result" and (after.get("details") or {}).get("new_display_indices"):
                inspected.add(seed)
        if t["actor"] == "verification" and t["action"] == "verdict":
            seed = (t.get("details") or {}).get("candidate_id")
            decisions[seed] += len(pending)
            pending = []
    resolved = [(t.get("details") or {}).get("candidate_id") for t in trace if t["action"] == "suspicion_resolved"]
    routine_decisions = sum(n for i, n in decisions.items() if initial.get(i, {}).get("category") in ROUTINE)
    verification_tokens = sum(usage_tokens(c["usage"]) for c in result.get("role_calls", []) if c["role"] == "verification")
    cost = run_cost(result)
    media = len(result.get("media_attempts", []))
    return {
        "events": [round(e["t"], 2) for e in events], "reached": reached,
        "false_supported": len(false_supported),
        "suspicions": sorted(suspicions), "suspicions_inspected": sorted(suspicions & inspected),
        "suspicions_resolved": sorted(set(resolved) & suspicions),
        "routine_decisions": routine_decisions, "verification_tokens": verification_tokens,
        "refusals": sum(1 for t in trace if t["action"] == "inspection_rejected"),
        "repairs": sum(1 for t in trace if t["action"] == "inspect" and (t.get("details") or {}).get("repair")),
        "media_requests": media, "media_limit": result.get("max_physical_media_requests"),
        "cost_usd": round(cost, 4), "routing": an["budget"].get("routing", "legacy"),
    }


def mean(values):
    return statistics.mean(values) if values else 0.0


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("set_dir", type=Path)
    parser.add_argument("--spent", action="store_true", help="print the cost so far of the set and exit")
    args = parser.parse_args(argv)
    if args.spent:
        print(f"{spent(args.set_dir):.4f}")
        return 0
    readme = args.set_dir / "README.md"
    if readme.exists() and readme.read_text().startswith("# ABORTED"):
        raise SystemExit(f"{args.set_dir} is marked ABORTED ({readme}); it is never scored")
    manifest = json.loads((args.set_dir / "manifest.json").read_text()) if (args.set_dir / "manifest.json").exists() else {}
    corrections = manifest.get("corrections") or [manifest.get("correction", "experiments/architecture_audit/p1_rules_correction_1.json")]
    runs = defaultdict(dict)   # (arm, repeat) -> name -> score
    failures = []
    for meta_path in sorted(args.set_dir.glob("r*/*/*/meta.json")):
        meta = json.loads(meta_path.read_text())
        if meta.get("exit_code") != 0 or not (meta_path.parent / "run/analysis.json").exists():
            failures.append(str(meta_path.parent.relative_to(args.set_dir)))
            continue
        runs[(meta["arm"], meta["repeat"])][meta["name"]] = score_run(meta_path.parent, meta)
    repeats = sorted({r for _, r in runs})
    names = sorted({n for scores in runs.values() for n in scores})

    def per_arm(arm, key, agg=sum):
        return [agg(runs[(arm, r)][n][key] for n in names if n in runs[(arm, r)]) for r in repeats]

    def always_reached(arm):
        out = set()
        for n in names:
            sets = [set(runs[(arm, r)][n]["reached"]) for r in repeats if n in runs[(arm, r)]]
            if len(sets) == len(repeats):
                out |= {(n, t) for t in set.intersection(*sets)}
        return out

    base_always, treat_always = always_reached("baseline"), always_reached("treatment")
    lost = sorted(base_always - treat_always)
    sus_total = sum(len(runs[("treatment", r)][n]["suspicions"]) for r in repeats for n in names if n in runs[("treatment", r)])
    sus_inspected = sum(len(runs[("treatment", r)][n]["suspicions_inspected"]) for r in repeats for n in names if n in runs[("treatment", r)])
    sus_base = sum(len(runs[("baseline", r)][n]["suspicions_inspected"]) for r in repeats for n in names if n in runs[("baseline", r)])
    videos = len(names) or 1
    fb, ft = per_arm("baseline", "false_supported"), per_arm("treatment", "false_supported")
    vb, vt = per_arm("baseline", "verification_tokens"), per_arm("treatment", "verification_tokens")
    rb, rt = per_arm("baseline", "refusals"), per_arm("treatment", "refusals")
    over_budget = [(arm, r, n) for (arm, r), scores in runs.items() for n, s in scores.items()
                   if s["media_limit"] is not None and s["media_requests"] > s["media_limit"]]
    success = {
        "S1_no_recall_loss": not lost,
        "S2_suspicions": bool(sus_total) and sus_inspected / sus_total >= 0.5,
        "S3_false_seen": mean(ft) <= mean(fb),
        "S4_tokens": mean(vt) / videos <= mean(vb) / videos,
        "S5_refusals": mean(rt) <= 0.3 * mean(rb) and not over_budget,
    }
    out = {
        "set": str(args.set_dir), "repeats": repeats, "videos": names, "failures": failures,
        "recall": {"baseline_always": sorted(base_always), "treatment_always": sorted(treat_always), "lost": lost},
        "suspicions": {"treatment_total": sus_total, "treatment_inspected": sus_inspected, "baseline_inspected": sus_base,
                       "treatment_resolved": sum(len(runs[("treatment", r)][n]["suspicions_resolved"]) for r in repeats for n in names if n in runs[("treatment", r)])},
        "false_supported": {"baseline": fb, "treatment": ft},
        "verification_tokens_per_video": {"baseline": [v / videos for v in vb], "treatment": [v / videos for v in vt]},
        "routine_decisions": {"baseline": per_arm("baseline", "routine_decisions"), "treatment": per_arm("treatment", "routine_decisions")},
        "refusals": {"baseline": rb, "treatment": rt}, "repairs": per_arm("treatment", "repairs"),
        "over_budget": over_budget,
        "cost_usd": {"baseline": per_arm("baseline", "cost_usd"), "treatment": per_arm("treatment", "cost_usd")},
        "success": success, "kept": all(success.values()) and not failures,
        "per_run": {f"{arm}/r{r}": scores for (arm, r), scores in sorted(runs.items())},
    }
    (args.set_dir / "p1_results.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    spread = lambda xs: f"{mean(xs):.1f} [{min(xs)}–{max(xs)}]" if xs else "—"
    lines = [
        "# P1 results: level_first routing (R1) + inspection repair (R3)", "",
        f"Set `{args.set_dir}` ({manifest.get('kind', 'full')}); rules `p1_rules.json` + "
        f"{' + '.join('`' + Path(c).name + '`' for c in corrections)}; {len(names)} videos, repeats {repeats}; "
        f"failed runs: {len(failures)}{' (' + ', '.join(failures) + ')' if failures else ''}.", "",
        "| Criterion | Baseline (legacy) | Treatment (level_first) | Met |", "| --- | --- | --- | --- |",
        f"| S1 reference events reaching the guard in all repeats | {len(base_always)} | {len(treat_always)} (lost: {len(lost)}) | {success['S1_no_recall_loss']} |",
        f"| S2 suspicions with a new-frame inspection | {sus_base} | {sus_inspected}/{sus_total} | {success['S2_suspicions']} |",
        f"| S3 false 'supported' (disputed excluded), per repeat | {spread(fb)} | {spread(ft)} | {success['S3_false_seen']} |",
        f"| S4 Verification tokens per video | {mean(vb) / videos:,.0f} | {mean(vt) / videos:,.0f} | {success['S4_tokens']} |",
        f"| S5 inspection refusals, per repeat (all videos) | {spread(rb)} | {spread(rt)} (repairs {spread(per_arm('treatment', 'repairs'))}) | {success['S5_refusals']} |",
        "", f"Routine Verification decisions per repeat: baseline {spread(per_arm('baseline', 'routine_decisions'))}, "
            f"treatment {spread(per_arm('treatment', 'routine_decisions'))}. Suspicions resolved as their category (treatment, pooled): "
            f"{out['suspicions']['treatment_resolved']}.",
        f"Cost per repeat (USD, launch rates, first look excluded): baseline {spread([round(c, 2) for c in out['cost_usd']['baseline']])}, "
        f"treatment {spread([round(c, 2) for c in out['cost_usd']['treatment']])}.", "",
        f"**Decision rule:** keep R1+R3 only if S1–S5 all hold. Result: **{'keep' if out['kept'] else 'do not keep (or rerun failed runs)'}**.",
    ]
    if manifest.get("smoke"):
        lines[2:2] = ["**Smoke test, not P1:** it checks that the runs, traces and scorer work; S1–S5 here mean nothing.", ""]
    (args.set_dir / "P1_RESULTS.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if out["kept"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
