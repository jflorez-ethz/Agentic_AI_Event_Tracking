"""Score the P1b live runs against p1b_rules.json. No model call: run folders and truth only.

    .venv/bin/python experiments/architecture_audit/p1b_score.py experiments/p1_runs/p1b-<time>-<commit>

Reads <set>/r<k>/<arm>/<Video>/{run/analysis.json, meta.json}; writes <set>/p1b_results.json and <set>/P1B_RESULTS.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import p1_score  # noqa: E402

RULES = json.loads((HERE / "p1b_rules.json").read_text())
TOL = 2.0


def resolutions(analysis):
    """Resolved suspicions: (candidate id, suspected category, start s, end s of the resolved event)."""
    out = []
    events = analysis.get("timeline", []) + analysis.get("unresolved", [])
    for step in analysis["trace"]:
        if step["action"] != "suspicion_resolved":
            continue
        d = step["details"]
        ev = next((e for e in events if d["candidate_id"] in e["observation_ids"] and e["category"] == d["suspected_category"]), None)
        span = (ev["interval"]["start_us"] / 1e6, ev["interval"]["end_us"] / 1e6) if ev else (None, None)
        out.append((d["candidate_id"], d["suspected_category"], *span))
    return out


def score_run(run_dir, meta):
    result = json.loads((run_dir / "run/analysis.json").read_text())
    an = result["analysis"]
    base = p1_score.score_run(run_dir, meta)
    truth, _ = p1_score.truth(meta["name"], meta["video"], an)
    resolved = []
    for cid, category, start, end in resolutions(an):
        correct = start is not None and any(
            e["category"] in ({category} | ({"person_fell"} if category == "person_on_floor" else set()))
            and start - TOL <= e["t"] <= end + TOL for e in truth)
        resolved.append({"candidate_id": cid, "category": category, "start_s": start, "end_s": end, "correct": correct})
    return {**base, "resolved": resolved, "suspicion_semantics": bool(an["budget"].get("suspicion_semantics"))}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("set_dir", type=Path)
    args = parser.parse_args(argv)
    readme = args.set_dir / "README.md"
    if readme.exists() and readme.read_text().startswith("# ABORTED"):
        raise SystemExit(f"{args.set_dir} is marked ABORTED ({readme}); it is never scored")
    manifest = json.loads((args.set_dir / "manifest.json").read_text()) if (args.set_dir / "manifest.json").exists() else {}
    runs, failures = defaultdict(dict), []
    for meta_path in sorted(args.set_dir.glob("r*/*/*/meta.json")):
        meta = json.loads(meta_path.read_text())
        if meta.get("exit_code") != 0 or not (meta_path.parent / "run/analysis.json").exists():
            failures.append(str(meta_path.parent.relative_to(args.set_dir)))
            continue
        scored = score_run(meta_path.parent, meta)
        if scored["routing"] != "level_first" or scored["suspicion_semantics"] != (meta["arm"] == "treatment"):
            failures.append(f"{meta_path.parent.relative_to(args.set_dir)} (wrong arm settings)")
            continue
        runs[(meta["arm"], meta["repeat"])][meta["name"]] = scored
    repeats = sorted({r for _, r in runs})
    names = sorted({n for scores in runs.values() for n in scores})

    def always_reached(arm):
        out = set()
        for n in names:
            sets = [set(runs[(arm, r)][n]["reached"]) for r in repeats if n in runs[(arm, r)]]
            if len(sets) == len(repeats):
                out |= {(n, t) for t in set.intersection(*sets)}
        return out

    def resolved_in(arm, name):
        return [r for r in repeats if runs[(arm, r)].get(name, {}).get("resolved")]

    lost = sorted(always_reached("baseline") - always_reached("treatment"))
    picked = resolved_in("treatment", "LeftBag_PickedUp")
    browse = resolved_in("treatment", "Browse2")
    success = {
        "R1_pickedup": len(picked) >= 2,
        "R2_browse2": not browse and any("Browse2" in runs[("treatment", r)] for r in repeats),
        "R3_no_loss": not lost,
    }
    tokens = {arm: {n: [runs[(arm, r)][n]["verification_tokens"] for r in repeats if n in runs[(arm, r)]] for n in names}
              for arm in ("baseline", "treatment")}
    cost = {arm: round(sum(s["cost_usd"] for (a, _), sc in runs.items() if a == arm for s in sc.values()), 3)
            for arm in ("baseline", "treatment")}
    all_resolved = [{"arm": a, "repeat": r, "video": n, **x} for (a, r), sc in sorted(runs.items())
                    for n, s in sorted(sc.items()) for x in s["resolved"]]
    out = {"set": str(args.set_dir), "kind": manifest.get("kind"), "repeats": repeats, "videos": names,
           "failures": failures, "lost": lost, "resolved": all_resolved,
           "pickedup_treatment_repeats_resolved": picked, "browse2_treatment_repeats_resolved": browse,
           "verification_tokens": tokens, "cost_usd": cost, "success": success,
           "kept": all(success.values()) and not failures,
           "per_run": {f"{a}/r{r}": sc for (a, r), sc in sorted(runs.items())}}
    (args.set_dir / "p1b_results.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    mean = lambda xs: sum(xs) / len(xs) if xs else 0  # noqa: E731
    false = [x for x in all_resolved if not x["correct"]]
    atchair = [x for x in all_resolved if x["video"] == "LeftBag_AtChair" and x["arm"] == "treatment"]
    lines = ["# P1b results: what a verdict on a suspicion means", ""]
    if manifest.get("smoke"):
        lines += ["**Smoke test, not P1b:** it checks that the runs, traces and scorer work; R1–R3 here mean nothing.", ""]
    lines += [
        f"Set `{args.set_dir}`; rules `p1b_rules.json`; {len(names)} videos, repeats {repeats}; failed runs: {len(failures)}"
        f"{' (' + ', '.join(failures) + ')' if failures else ''}.", "",
        "| Criterion | Result | Met |", "| --- | --- | --- |",
        f"| R1 PickedUp suspicion resolved in ≥ 2 of 3 treatment repeats | {len(picked)} of {len(repeats)} {picked} | {success['R1_pickedup']} |",
        f"| R2 no resolution on Browse2 (treatment) | {len(browse)} repeats with a resolution {browse} | {success['R2_browse2']} |",
        f"| R3 no reference event lost | lost: {lost or 'none'} | {success['R3_no_loss']} |", "",
        "Reported, not criteria:",
        f"- Resolutions in the baseline arm: {sum(1 for x in all_resolved if x['arm'] == 'baseline')}; "
        f"AtChair (treatment): {len(atchair)} ({sum(x['correct'] for x in atchair)} correct, truth removal 37.20 s); "
        f"false resolutions (any arm, any video): {len(false)}.",
        "- Verification tokens per run, mean: " + "; ".join(
            f"{n} {mean(tokens['baseline'][n]):,.0f} → {mean(tokens['treatment'][n]):,.0f}" for n in names) + ".",
        f"- Cost (USD, launch rates, first look excluded): baseline {cost['baseline']}, treatment {cost['treatment']}.", "",
        f"**Decision rule:** keep only if R1–R3 all hold and no run failed. Result: "
        f"**{'keep' if out['kept'] else 'do not keep (or rerun failed runs)'}**.",
    ]
    (args.set_dir / "P1B_RESULTS.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if out["kept"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
