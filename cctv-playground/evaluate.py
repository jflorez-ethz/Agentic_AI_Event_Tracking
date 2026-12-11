#!/usr/bin/env python3
"""Batch evaluation: the same detector, triage and tools, without waiting for the clock.

    python evaluate.py
    python evaluate.py --index site/index.json --json results.json
    python evaluate.py --triage agent          # step 5 agent (paid: Claude API, key in .env)
    python evaluate.py --triage agent --repeats 3   # three runs, then verdicts and numbers across them
    python evaluate.py --detector perception --perception-run perception_runs/dev-01   # alerts from perception
    python evaluate.py --detector perception --perception-run perception_runs/dev-01 --triage agent --repeats 3
        # the agent three times on the same perception output (perception is not run again)

An in-memory clock jumps straight to each detection time, so a 30-minute site runs in
seconds. The tools still refuse footage after that moment, so the result is what the
live replay would have produced. The labels are used only here, to score the verdicts.

This is the seed of the KPI script (task B7): add timings, report effort and cost as
those pieces arrive.

Agent runs are kept in their run folder (alerts, evidence copies, audit log) for review.py
and report.py.

With --detector perception the alerts come from the perception chain's files (perception_runs/<run>/):
falls, fights and objects are shown first, zone alerts go through the triage first, alerts of one event
share a card, and the labels only score what the guard was shown, when (agentlab/run_log.py). Agent runs
also keep run_log.jsonl, one line per card.

Model provider (5 December 2026): --provider auto|claude|gemini (default auto: Claude if its key works, else
Gemini, checked at start-up with a free call), --triage-model, --video-model, --second-look-model, and
--budget-usd (default 0.30: the agent's spending cap per run; once reached, the remaining alerts go to a
person with no model call). The same settings can come from CCTV_* environment variables or a YAML file
(--model-config); see agentlab/providers.py. The choice is printed at start-up and written to the run
folder (run.json, audit.jsonl, run_log.jsonl). --model is kept as another name for --triage-model.

With --site-rules FILE (perception alerts only) the site's rules are asked before the agent: a rule can
explain a closed-zone alert with no agent call, send an alert to the guard at once, set a priority or add
words for the guard. Test a rule file first, for free: python rules_test.py --help. Without --site-rules no
rule code runs.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Callable

from agentlab import providers
from cctv_playground import routes
from cctv_playground.alerts import AlertStore
from cctv_playground.clock import ReplayClock
from cctv_playground.context import SiteContext
from cctv_playground.detector import OracleDetector
from cctv_playground.perception import PerceptionDetector
from cctv_playground.recorder import Recorder
from cctv_playground.site import load_site
from cctv_playground.tools import AgentTools
from cctv_playground.triage_stub import NEVER_DISMISS, triage

ROOT = Path(__file__).resolve().parent
AGENT_MODEL = "anthropic:claude-haiku-5-5"
STAT_COLUMNS = ("cost_usd", "requests", "tool_calls", "tool_errors", "overrides", "video")


def run(index: str, delay_s: float = 10.0, triage_fn=None, keep_run: bool = False) -> dict:
    """Replay the detector and triage every candidate, one at a time (the open alerts depend on order).

    triage_fn defaults to the stub. A triage_fn with a `stats` dict (agentlab.triage_agent.AgentTriage)
    adds cost and tool columns to the rows and cost totals to the summary.

    keep_run keeps the alert store, the evidence and an audit log in triage_fn.run_dir (main sets
    it for agent runs; without a run_dir it does nothing)."""
    triage_fn = triage_fn or triage
    stats = getattr(triage_fn, "stats", None)
    keep_dir = getattr(triage_fn, "run_dir", None) if keep_run else None
    if keep_dir:
        from agentlab import audit
        if (keep_dir / "alerts.jsonl").exists():  # before any model call: ids and open alerts would mix
            raise SystemExit(f"{keep_dir} already holds a run. Use a new run folder.")
        record_models(keep_dir, triage_fn)
    site = load_site(index)
    clock = ReplayClock(site.start, site.end)  # in memory
    work = Path(tempfile.mkdtemp(prefix="cctv-playground-eval-"))
    recorder = Recorder(site, clock, work / "clips")
    context = SiteContext(site, clock)
    store = AlertStore(keep_dir or work)
    detector = OracleDetector(site, delay_s=delay_s)

    # In detection order: the clock can jump backwards, and an unattended object that starts
    # first fires last (detector.KIND_DELAYS), so start order would triage later alerts too late.
    for label in sorted(site.labels, key=lambda l: (l.start + detector.delay_for(l.type), l.start)):
        clock.jump(min(label.start + detector.delay_for(label.type), site.end))
        for candidate in detector.poll(clock.now()):
            tools = AgentTools(recorder, context)
            verdict = triage_fn(candidate, tools, store.open_alerts())
            if keep_dir:  # the work folder is temporary: the alert points at copies in the run folder
                cid = candidate["candidate_id"]
                verdict = {**verdict, "evidence": audit.keep_evidence(keep_dir, cid, verdict["evidence"])}
            alert = store.add(candidate, verdict, tools.trace, created_site_time=clock.now())
            if keep_dir:
                audit.append(keep_dir, audit.verdict_entry(alert, site.name, (stats or {}).get(cid),
                                                           getattr(triage_fn, "model_id", None)))

    alerts = {a["candidate"]["candidate_id"]: a for a in store.all()}
    by_id = {a["id"]: a for a in alerts.values()}
    rows = []
    for label in sorted(site.labels, key=lambda l: l.start):
        a = alerts.get(label.id)
        verdict = a["verdict"] if a else "missed by detector"
        reached = bool(a) and (a["verdict"] == "escalate" or
                               (a["verdict"] == "linked" and by_id.get(a.get("linked_to"), {}).get("verdict") == "escalate"))
        row = {
            "event": label.id, "camera": label.camera_id, "type": label.type,
            "first_seen": f"{label.start:%H:%M:%S}", "real": label.real, "verdict": verdict,
            "reached_a_person": reached, "correct": reached == label.real,
            "time_to_alert_s": (datetime.fromisoformat(a["created"]) - label.start).total_seconds() if a else None,
        }
        if stats is not None:
            s = stats.get(label.id) if a else None
            row.update({k: (s or {}).get(k) for k in STAT_COLUMNS})
            # The replay clock stands still while the agent works: add its own seconds (KPI 3).
            row["triage_s"] = (s or {}).get("seconds")
            if row["time_to_alert_s"] is not None and row["triage_s"] is not None:
                row["time_to_alert_s"] = round(row["time_to_alert_s"] + row["triage_s"], 2)
        rows.append(row)

    candidates = len(alerts)
    escalated = sum(1 for a in alerts.values() if a["verdict"] == "escalate")
    real = [r for r in rows if r["real"]]
    kept = sum(1 for r in real if r["reached_a_person"])
    missed_critical = sum(1 for r in real if r["type"] in NEVER_DISMISS and not r["reached_a_person"])
    tta = [r["time_to_alert_s"] for r in rows if r["reached_a_person"] and r["time_to_alert_s"] is not None]
    summary = {
        "detector_events": candidates,
        "alerts_sent_to_a_person": escalated,
        "alerts_reduction_pct": round(100 * (1 - escalated / candidates), 1) if candidates else None,
        "real_events_kept_pct": round(100 * kept / len(real), 1) if real else None,
        "missed_critical_events": missed_critical,
        "median_time_to_alert_s": sorted(tta)[len(tta) // 2] if tta else None,
    }
    if stats is not None:
        costs = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
        summary["total_cost_usd"] = round(sum(costs), 6)
        summary["mean_cost_per_alert_usd"] = round(sum(costs) / len(costs), 6) if costs else None
    if getattr(triage_fn, "budget_usd", None) is not None:
        summary["agent_budget_stops"] = len(triage_fn.budget_stops)
    write_run_json(keep_dir, triage_fn, {"agent_cost_usd": summary.get("total_cost_usd")})
    return {"summary": summary, "events": rows}


def run_perception(index: str, perception_run: str | Path, triage_fn=None, keep_run: bool = False,
                   site_rules: str | Path | None = None) -> dict:
    """Replay the perception chain's alerts through linking, routes and triage, then score what the guard
    was shown. Returns {"summary", "events", "cards", "unmatched"}.

    The in-memory clock jumps to each delivery (a release, an update or a follow-up). A delivery due after
    the site end is never released; it is counted in perception_alerts_not_released.

    site_rules: a site rule file. Its active rules are asked for each candidate, before the agent. The result
    then also holds "rule_errors": the candidates whose rules could not be checked (they went on as if no rule
    matched). Without it no rule code is loaded or run."""
    from agentlab import run_log

    triage_fn = triage_fn or triage
    stats = getattr(triage_fn, "stats", None)
    keep_dir = getattr(triage_fn, "run_dir", None) if keep_run else None
    if keep_dir:
        from agentlab import audit
        if (keep_dir / "alerts.jsonl").exists():  # before any model call: ids and open alerts would mix
            raise SystemExit(f"{keep_dir} already holds a run. Use a new run folder.")
        record_models(keep_dir, triage_fn)
    site = load_site(index)
    clock = ReplayClock(site.start, site.end)  # in memory
    work = Path(tempfile.mkdtemp(prefix="cctv-playground-eval-"))
    recorder = Recorder(site, clock, work / "clips")
    context = SiteContext(site, clock)
    store = AlertStore(keep_dir or work)
    detector = PerceptionDetector(site, perception_run)

    def keep(cid: str, verdict: dict) -> dict:  # the work folder is temporary: copies in the run folder
        return {**verdict, "evidence": audit.keep_evidence(keep_dir, cid, verdict["evidence"])}

    with_rules: dict = {}  # what routes.handle gets on top: nothing at all without --site-rules
    rule_errors: list[dict] = []
    if site_rules is not None:
        import hashlib

        from cctv_playground.site_rules import SiteRules, load_rules
        rules = SiteRules(load_rules(site_rules, site), site, context)

        def rule_error(cid: str, message: str) -> None:
            rule_errors.append({"candidate_id": cid, "error": message})
            if keep_dir:
                audit.append(keep_dir, {"type": "rule_error", "candidate_id": cid, "error": message,
                                        "note": "The site rules could not be checked for this alert. "
                                                "It went on as if no rule matched."})

        with_rules = {"rules": rules, "on_rule_error": rule_error}
        if keep_dir:
            audit.append(keep_dir, {"type": "site_rules", "file": str(site_rules),
                                    "sha256": hashlib.sha256(Path(site_rules).read_bytes()).hexdigest(),
                                    "active": [r["id"] for r in rules.rules]})

    for due in detector.due_times():
        clock.jump(min(due, site.end))
        for item in detector.poll(clock.now()):
            out = routes.handle(item, store, triage_fn, lambda: AgentTools(recorder, context), clock.now,
                                keep=keep if keep_dir else None, **with_rules)
            if keep_dir and out["action"] in ("shown_first", "agent_first", "rule"):
                alert = next(a for a in store.all() if a["id"] == out["alert_id"])
                cid = alert["candidate"]["candidate_id"]
                by_rule = out["action"] == "rule"  # explained by a rule: no agent call, so no model and no stats
                audit.append(keep_dir, audit.verdict_entry(
                    alert, site.name, None if by_rule else (stats or {}).get(cid),
                    None if by_rule else getattr(triage_fn, "model_id", None)))

    rows = run_log.card_rows(store.all(), stats, join=detector.join_index())
    result = run_log.score(rows, site.labels)
    summary = result["summary"]
    summary["perception_cost_usd"] = round(detector.cost_usd, 6)
    summary["total_cost_usd"] = round(detector.cost_usd + (summary["agent_cost_usd"] or 0.0), 6)
    summary["perception_alerts_not_released"] = len(detector.not_released())
    # Their labels score as missed: say so, so a partial run is not read as perception missing events.
    summary["cameras_without_perception_output"] = [c.id for c in site.cameras if c.id not in detector.cameras]
    if getattr(triage_fn, "budget_usd", None) is not None:
        summary["agent_budget_stops"] = len(triage_fn.budget_stops)
    if keep_dir:
        run_log.write(keep_dir / "run_log.jsonl", rows)
        write_run_json(keep_dir, triage_fn, summary)
        # A completed run without alerts still needs an alert log for the guard screen to load it.
        (keep_dir / "alerts.jsonl").touch(exist_ok=True)
    out = {"summary": summary, "events": result["events"], "cards": rows, "unmatched": result["unmatched"]}
    if site_rules is not None:
        out["rule_errors"] = rule_errors
    return out


def print_rules(result: dict, site_rules: str) -> None:
    """What the site rules did in a perception run: the rows a rule explained, the counts, and any error."""
    hms = lambda iso: iso[11:19] if iso else "-"  # noqa: E731
    print(f"Site rules ({site_rules}):")
    for card in result["cards"]:
        for r in [card, *card["follow_ups"]]:
            if r.get("explained_by") == "rule":
                print(f"  {r.get('card') or r.get('alert')} {card['camera']} {hms(r['perception_time'])} "
                      f"explained by rule {r['rule_id']}, no agent call")
            elif r.get("explained_by") == "rule+agent":
                print(f"  {r.get('card') or r.get('alert')} {card['camera']} {hms(r['perception_time'])} "
                      f"explained by rule {r['rule_id']} and the agent's video check")
    s = result["summary"]
    print(f"  {s['explained_by_rule']} explained by a rule, {s['explained_by_agent']} by the agent, "
          f"{s['agent_calls_saved']} agent calls saved.")
    for e in result.get("rule_errors") or []:
        print(f"  The rules could not be checked for {e['candidate_id']} ({e['error']}). "
              "It went on as if no rule matched.")


def print_cards(result: dict) -> None:
    """One line per card of a perception run, then the cards that match no label (to check by eye)."""
    hms = lambda iso: iso[11:19] if iso else "-"  # noqa: E731
    print(f"{'card':<6} {'camera':<7} {'title':<34} {'route':<12} {'verdict':<9} {'priority':<8} "
          f"{'perception':<10} {'to guard':<9} {'follow-ups':<10} labels")
    for c in result["cards"]:
        print(f"{c['card']:<6} {c['camera']:<7} {(c['title'] or c['kind'])[:34]:<34} "
              f"{(c['route'] or '-').replace('_', ' '):<12} {c['verdict']:<9} {c['priority']:<8} "
              f"{hms(c['perception_time']):<10} {hms(c['guard_visible']):<9} {len(c['follow_ups']):<10} "
              f"{', '.join(c['matched_labels']) or '-'}")
    print()
    print("Not matched to a label (check by eye):" + ("" if result["unmatched"] else " none"))
    for u in result["unmatched"]:
        print(f"  {u['card']} {u['camera']} {u['title']}, {hms(u['perception_time'])}, {u['verdict']}: {u['reason']}")


def run_repeats(index: str, n: int, make_triage: Callable[[int], object], delay_s: float = 10.0,
                on_run: Callable[[int, dict, object], None] | None = None, keep_run: bool = False,
                perception_run: str | Path | None = None, site_rules: str | Path | None = None) -> dict:
    """The whole replay n times. make_triage(i) gives run i its own triage function (None: the stub),
    so per-alert stats never mix. on_run(i, result, triage_fn) is called after each run.

    With perception_run, each run reads the same perception output (run_perception): only the triage repeats."""
    runs = []
    for i in range(1, n + 1):
        triage_fn = make_triage(i)
        if perception_run is not None:
            rules = {"site_rules": site_rules} if site_rules is not None else {}
            result = run_perception(index, perception_run, triage_fn=triage_fn, keep_run=keep_run, **rules)
        else:
            result = run(index, delay_s, triage_fn=triage_fn, keep_run=keep_run)
        runs.append(result)
        if on_run:
            on_run(i, result, triage_fn)
    return {"runs": runs, "aggregate": aggregate(runs)}


def _spread(values: list) -> dict:
    nums = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not nums:
        return {"mean": None, "min": None, "max": None}
    return {"mean": round(sum(nums) / len(nums), 4), "min": min(nums), "max": max(nums)}


def aggregate(runs: list[dict]) -> dict:
    """Per alert: its verdict in each run and how many runs got it right. Per summary number: mean,
    min and max over the runs that have it (None values are left out)."""
    events: dict[str, dict] = {}
    for result in runs:
        for r in result["events"]:
            e = events.setdefault(r["event"], {k: r[k] for k in ("event", "camera", "type", "first_seen", "real")}
                                  | {"verdicts": [], "correct": 0, "of": 0, "absorbed": 0,
                                     "times_to_alert_s": []})
            e["verdicts"].append(r["verdict"])
            e["times_to_alert_s"].append(r.get("time_to_alert_s") if r.get("reached_a_person", True)
                                         and r["verdict"] != "absorbed" else None)
            e["correct"] += r["correct"] is True
            e["of"] += r["correct"] is not None  # an absorbed look-alike is neither right nor wrong
            e["absorbed"] += r["correct"] is None
    keys = list(dict.fromkeys(k for result in runs for k in result["summary"]))
    summary = {k: _spread([result["summary"].get(k) for result in runs]) for k in keys}
    return {"repeats": len(runs), "events": list(events.values()), "summary": summary}


def _score(e: dict) -> str:
    return f"{e['correct']}/{e['of']}" + (f" (+{e['absorbed']} absorbed)" if e.get("absorbed") else "")


def print_aggregate(agg: dict) -> None:
    n = agg["repeats"]
    print(f"Across {n} runs")
    print(f"{'event':<10} {'type':<20} {'seen':<9} {'real':<6} {'correct':<8} {'to alert s':<20} verdicts")
    for e in agg["events"]:
        times = ", ".join("-" if t is None else f"{t:.1f}" for t in e.get("times_to_alert_s", []))
        print(f"{e['event']:<10} {e['type']:<20} {e['first_seen']:<9} {str(e['real']):<6} "
              f"{_score(e):<8} {times:<20} {', '.join(e['verdicts'])}")
    print()
    print(f"{'':<28} {'mean':>10} {'min':>10} {'max':>10}")
    fmt = lambda v: "-" if v is None else f"{v:g}"  # noqa: E731
    for k, v in agg["summary"].items():
        print(f"{k.replace('_', ' '):<28} {fmt(v['mean']):>10} {fmt(v['min']):>10} {fmt(v['max']):>10}")


MODEL_SETTINGS: dict = {}  # the command line's model settings, set by main() for make_agent
_CHOSEN: list = []         # the checked choice: the key check runs once per process


def model_choice(model: str | None = None) -> "providers.Choice":
    """The provider and models of this process: the free key check runs the first time only.
    model (the older --model) is taken as the triage model when --triage-model is not given."""
    if not _CHOSEN:
        cli = dict(MODEL_SETTINGS)
        if model and not cli.get("triage"):
            cli["triage"] = model
        _CHOSEN.append(providers.start(cli))
    return _CHOSEN[0]


def make_agent(model: str | None = None, run_dir: Path | None = None, profile: dict | None = None,
               choice=None):
    """The step 5 triage agent and a run folder for this run, on the provider and models of model_choice()
    (Claude Haiku 5.5 and Sonnet 5.5 when the Anthropic key works, as before; else Gemini), under its budget.
    Raises SystemExit before any alert is read when no key works."""
    from agentlab.triage_agent import AgentTriage

    choice = choice or model_choice(model)
    return AgentTriage(run_dir=run_dir or run_dir_for(datetime.now()), profile=profile, choice=choice)


def record_models(keep_dir: Path | None, triage_fn) -> None:
    """First line of the audit log: the provider and models chosen at start-up (agent runs only)."""
    choice = getattr(triage_fn, "choice", None)
    if keep_dir and choice is not None:
        from agentlab import audit
        Path(keep_dir).mkdir(parents=True, exist_ok=True)
        audit.append(keep_dir, {"type": "models", **choice.as_dict()})


def write_run_json(keep_dir: Path | None, triage_fn, summary: dict) -> None:
    """run.json in the agent's run folder: provider, models chosen and actually called, budget and spend."""
    if not keep_dir or getattr(triage_fn, "stats", None) is None:
        return
    choice = getattr(triage_fn, "choice", None)
    used = sorted({m for s in triage_fn.stats.values() for m in s.get("models_used") or []})
    info = {"written": datetime.now().isoformat(timespec="seconds"),
            "provider": getattr(triage_fn, "provider", None),
            "models": ({"triage": choice.triage, "video": choice.video, "second_look": choice.second_look}
                       if choice else {"triage": getattr(triage_fn, "model_id", None)}),
            "models_used": used, "evaluated_configuration": choice.evaluated if choice else None,
            "key_check": choice.key_check if choice else None,
            "settings_from": choice.sources if choice else None,
            "budget_usd": getattr(triage_fn, "budget_usd", None),
            "agent_spent_usd": getattr(triage_fn, "spent_usd", None),
            "budget_stops": list(getattr(triage_fn, "budget_stops", [])),
            "agent_cost_usd": summary.get("agent_cost_usd")}
    keep_dir.mkdir(parents=True, exist_ok=True)
    (keep_dir / "run.json").write_text(json.dumps(info, indent=1) + "\n")


def run_dir_for(now: datetime, repeat: int | None = None) -> Path:
    """runs/triage/<YYYYmmdd-HHMMSS>: to the second, so two runs in the same minute get their own folder.
    With --repeats, run i of one command goes to <stamp>-r<i>."""
    name = now.strftime("%Y%m%d-%H%M%S") + (f"-r{repeat}" if repeat else "")
    return ROOT / "runs" / "triage" / name


def _tta(row: dict) -> str:
    t = row.get("time_to_alert_s")
    absorbed = row.get("verdict") == "absorbed"  # shown only through another event's card: no time of its own
    return "-" if t is None or absorbed or not row.get("reached_a_person") else f"{t:.1f}"


def _ok(correct) -> str:
    """yes / NO, or - for an absorbed look-alike (counted apart from right and wrong)."""
    return "-" if correct is None else ("yes" if correct else "NO")


def print_table(result: dict, run_dir: Path | None = None) -> None:
    rows = result["events"]
    extra = any("cost_usd" in r for r in rows)
    head = f"{'event':<10} {'type':<20} {'seen':<9} {'real':<6} {'verdict':<10} {'to person':<10} {'to alert s':>10} ok"
    if extra:
        head += f"   {'video':<10} {'cost $':>8} {'agent s':>7} {'req':>4} {'tools':>5} {'err':>4}  overrides"
    print(head)
    for r in rows:
        line = (f"{r['event']:<10} {r['type']:<20} {r['first_seen']:<9} {str(r['real']):<6} "
                f"{r['verdict']:<10} {str(r['reached_a_person']):<10} {_tta(r):>10} {_ok(r['correct'])}")
        if extra and r.get("cost_usd") is not None:
            line = f"{line:<87}{r.get('video') or '-':<10} {r['cost_usd']:>8.4f} " \
                   f"{r.get('triage_s') or 0:>7.1f} {r['requests']:>4} {r['tool_calls']:>5} {r['tool_errors']:>4}  " \
                   f"{', '.join(r['overrides']) or '-'}"
        print(line)
    print()
    for k, v in result["summary"].items():
        print(f"{k.replace('_', ' '):<28} {v}")
    if run_dir:
        print(f"\nrun files: {run_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--index", default=str(ROOT / "site" / "index.json"))
    ap.add_argument("--delay", type=float, default=10.0)
    ap.add_argument("--json", help="also write the results to this file")
    ap.add_argument("--run-dir", type=Path, help="new output folder for one perception agent run")
    ap.add_argument("--triage", choices=["stub", "agent"], default="stub",
                    help="stub: the kit's fixed rules (free); agent: the step 5 agent (paid)")
    ap.add_argument("--model", default=None,
                    help="another name for --triage-model (a provider prefix such as anthropic: is allowed)")
    providers.add_arguments(ap)
    ap.add_argument("--repeats", type=int, default=1,
                    help="run the whole replay N times (run folders <stamp>-r1..rN), then show the spread")
    ap.add_argument("--detector", choices=["oracle", "perception"], default="oracle",
                    help="oracle: the stand-in that reads the labels (tests); perception: the perception chain's files")
    ap.add_argument("--perception-run", help="a perception_runs/<run> folder, for --detector perception")
    ap.add_argument("--site-profile", help="a site profile (site_profile.*.yaml): the agent's task names each "
                                           "camera's closed zone")
    ap.add_argument("--site-rules", help="a site rule file (site_rules.*.yaml), with --detector perception: its "
                                         "active rules are asked before the agent. Test it first with rules_test.py")
    args = ap.parse_args()
    if args.repeats < 1:
        raise SystemExit("--repeats must be 1 or more.")
    if args.run_dir is not None:
        if (args.detector, args.triage, args.repeats) != ("perception", "agent", 1):
            ap.error("--run-dir requires one perception agent run")
        args.run_dir = args.run_dir.resolve()
        args.run_dir.mkdir(parents=True, exist_ok=False)
    rules = {}  # passed on only with --site-rules: without it no rule code is loaded
    if args.site_rules:
        if args.detector != "perception":
            raise SystemExit("--site-rules works with --detector perception only: the rules are for perception alerts.")
        from cctv_playground.site_rules import load_rules
        load_rules(args.site_rules, load_site(args.index))  # a refused file stops here, before any run
        rules = {"site_rules": args.site_rules}
    profile = None
    if args.site_profile:
        from cctv_playground.site_profile import check_profile, load_profile
        profile = load_profile(args.site_profile)
        check_profile(profile, load_site(args.index))

    MODEL_SETTINGS.clear()
    MODEL_SETTINGS.update(providers.cli_of(args))

    def agent_for(run_dir: Path | None):
        """The agent, given the profile only when there is one (make_agent's older callers pass none).
        The first call checks the keys (free) and prints the provider and models, before any alert is read."""
        extra = {"profile": profile} if profile is not None else {}
        return make_agent(args.model, run_dir, **extra) if run_dir else make_agent(args.model, **extra)

    if args.detector == "perception":
        if not args.perception_run:
            raise SystemExit("--detector perception needs --perception-run <folder>")
    if args.detector == "perception" and args.repeats == 1:
        agent = agent_for(args.run_dir) if args.triage == "agent" else None
        result = run_perception(args.index, args.perception_run, triage_fn=agent, keep_run=args.triage == "agent",
                                **rules)
        print_table(result, agent.run_dir if agent else None)
        print()
        print_cards(result)
        if rules:
            print()
            print_rules(result, args.site_rules)
        if args.json:
            Path(args.json).write_text(json.dumps(result, indent=2))
        return

    if args.repeats == 1:
        agent = agent_for(None) if args.triage == "agent" else None
        result = run(args.index, args.delay, triage_fn=agent, keep_run=args.triage == "agent")
        print_table(result, agent.run_dir if agent else None)
        if args.json:
            Path(args.json).write_text(json.dumps(result, indent=2))
        return

    stamp = datetime.now()

    def make_triage(i: int):
        return agent_for(run_dir_for(stamp, i)) if args.triage == "agent" else None

    def show(i: int, result: dict, triage_fn) -> None:
        print(f"=== run {i}/{args.repeats} ===")
        print_table(result, getattr(triage_fn, "run_dir", None))
        print()
        if perception_run is not None:
            print_cards(result)
            print()
            if rules:
                print_rules(result, args.site_rules)
                print()

    perception_run = args.perception_run if args.detector == "perception" else None
    out = run_repeats(args.index, args.repeats, make_triage, args.delay, on_run=show,
                      keep_run=args.triage == "agent", perception_run=perception_run, **rules)
    print_aggregate(out["aggregate"])
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
