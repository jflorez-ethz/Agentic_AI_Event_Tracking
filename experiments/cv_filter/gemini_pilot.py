"""Pilot (lot 3), ARCHITECTURE.md section 11: the real chain, complete (V3, rules R1 and R2, RF-DETR Nano, object
branch, boards with Z1-Z3 zooms, question v3, registry and alert clock), on 20 minutes of G509 (demo zone, detector
on R1), 20 minutes of G299 and the 4 CAVIAR fall clips, with real calls to Gemini (thinking LOW).

The pilot finds technical problems; its results are not evidence (section 15.1). During and after it, bugs are fixed;
the question, the schema, the thresholds and the parameters are not changed to improve results (11.3). The only
parameter that may change is the 15 s limit, by the rule written in 11.3, which this script computes.

    .venv/bin/python experiments/cv_filter/gemini_pilot.py --prepare
        runs the chain on the 6 sources, keeps the boards (data/gemini_batches/pilot/, gitignored), writes the
        manifest (calls, questions, board SHA-256); sends nothing
    .venv/bin/python experiments/cv_filter/gemini_pilot.py --dry-run
        the whole sending path with a FAKE Gemini (fixed latencies, some over 15 s, some answers not JSON):
        replay, registry, report; sends nothing; writes the report under the name gemini_pilot_dryrun.*
    GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_pilot.py [--ceiling 1.20]
        checks the boards and questions against the manifest, prints the list of windows and the guaranteed
        maximum cost, waits for 'send' typed at an interactive terminal, sends, and writes
        gemini_pilot.json and gemini_pilot_report.md. An interrupted run is resumed by the same command: answers
        already received are read back from the archive, never paid twice.

Per attempt, the archive (data/gemini_batches/pilot/answers.jsonl) keeps the answer, tokens, real cost, latency,
schema check and the 15 s flag. The ceiling is checked before each attempt: past it an attempt fails ('budget'),
its window is 'not judged', and the run goes on to the end (it never stops in the middle).
"""
import argparse
import datetime
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import send_common as sc  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig  # noqa: E402
from security_augmented.hybrid import CallJournal, HybridGemini, replay  # noqa: E402
from security_augmented.triage_gemini import DEFAULT_MODEL, PRICES  # noqa: E402

OUT = sc.ROOT / "data/gemini_batches/pilot"
MANIFEST = OUT / "manifest.json"
SESSION = "pilot"
MEVA = [("G509", True), ("G299", False)]  # camera, demo zone with the detector on R1
CAVIAR = ["Rest_FallOnFloor.mpg", "Rest_SlumpOnFloor.mpg", "Rest_WiggleOnFloor.mpg", "Fight_OneManDown.mpg"]
T1 = 1200  # 20 minutes of each MEVA camera
DEFAULT_CEILING = 1.20  # guaranteed maximum of the prepared manifest (1.13 USD, retries counted), rounded up
EXPECTED_USD_PER_CALL = 0.0021  # mean measured with question v3 (smoke test of 2 December)


# ---------- preparation (local only) ----------

def prepare(t1: int = T1, caviar=tuple(CAVIAR), out: Path = OUT):
    import arch_chain as ac
    sources = []
    for cam, demo in MEVA:
        assert cam not in ac.TEST_CAMERAS
        _, frames, frame_at, size, zone, clock = ac.clip_inputs(cam, 0, t1, demo_zone=demo)
        cfg = ChainConfig(camera=cam, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size,
                          r1_confirm=demo, hybrid=True, object_budget_path=str(out / f"object_budget_{cam}.json"))
        sources.append(sc.prepare_source(cam, frames, t1 * US, frame_at, cfg, out, SESSION))
        print(cam, len(sources[-1]["calls"]), "calls", flush=True)
    for video in caviar:
        frames, frame_at, size, duration = sc.decode(sc.ROOT / "data/raw" / video)
        cam = Path(video).stem
        cfg = ChainConfig(camera=cam, filter=ac.V3, source_size=size, hybrid=True,
                          object_budget_path=str(out / f"object_budget_{cam}.json"))
        sources.append(sc.prepare_source(cam, frames, duration, frame_at, cfg, out, SESSION))
        print(cam, len(sources[-1]["calls"]), "calls", flush=True)
    m = {"written": datetime.datetime.now().isoformat(timespec="seconds"), "session": SESSION,
         "question_version": "v3", "sources": sources}
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(m, indent=1) + "\n")
    return m


# ---------- sending ----------

def plan_table(m, model, period):
    rows, total, n = [], 0.0, 0
    for s in m["sources"]:
        calls = [sc.call_of(r) for r in s["calls"]]
        bound = sc.guaranteed(calls, lambda c: sc.call_bound(c.question, model, period))
        reasons = {}
        for c in calls:
            for r in c.reasons:
                reasons[r] = reasons.get(r, 0) + 1
        rows.append({"source": s["name"], "duration_s": s["duration_s"], "windows": [c.window for c in calls],
                     "calls": len(calls), "by_reason": reasons, "guaranteed_usd": round(bound, 4)})
        total, n = total + bound, n + len(calls)
    return rows, n, total


def check_manifest(m):
    for s in m["sources"]:
        for r in s["calls"]:
            if sc.sha(r["question"]) != r["question_sha256"]:
                raise SystemExit(f"question changed since preparation: {r['key']}")
        sc.load_boards(s["calls"])


def duplicates(reg):
    """Incidents that the registry should have merged (same class, anchors sharing a cell, less than 60 s apart):
    a non-empty list is a fusion bug (section 5)."""
    out, incs = [], reg.incidents
    for i, a in enumerate(incs):
        for b in incs[i + 1:]:
            if a.cls == b.cls and not a.follows and not b.follows and (set(a.anchor) & set(b.anchor) or
                                                                       a.full_frame and b.full_frame):
                gap = max(a.opened_us, b.opened_us) - min(a.last_end_us, b.last_end_us)
                if gap < 60 * US:
                    out.append([a.id, b.id, round(gap / US, 1)])
    return out


def report_source(s, reg, log, records, again_asked, again_same, outcomes=()):
    inc = [i for i in reg.incidents]
    clocks_missing = [i.id for i in inc if not i.clock.get("window_end_us") or not i.clock.get("local_decision_us")
                      or (i.source == "model" and (i.clock.get("sent_us") is None or i.clock.get("response_us") is None))]
    pre = [i for i in inc if i.pre_alert_at_us is not None]
    answers = [n["at_us"] for i in inc for n in i.notifications if n["kind"] == "label"]
    pre_first = (min(i.pre_alert_at_us for i in pre) < min(answers)) if pre and answers else (bool(pre) or None)
    by_cls = {}
    for i in inc:
        by_cls[i.cls] = by_cls.get(i.cls, 0) + 1
    usd = sum(r.get("usd", 0.0) for r in records)
    invalid = [{"window": r["window"], "attempt": r["attempt"], "error": r["schema_error"], "text": r["text"][:300]}
               for r in records if r.get("valid_schema") is False]
    not_judged = [{"window": o.get("window"), "reason": o.get("reason")} for o in outcomes
                  if o["status"] == "not_judged"] if outcomes else log["not_judged"]
    return {"source": s["name"], "calls": len(s["calls"]), "attempts": len(records),
            "answers_archived": len(records), "invalid_answers": invalid,
            "failures": [{"window": r["window"], "error": r["error"]} for r in records if r.get("error")],
            "over_15s": sum(bool(r.get("over_15s")) for r in records),
            "latency": sc.latency_stats(records),
            "not_judged": not_judged, "degraded_s": log["degraded_s"], "max_wait_s": log["max_wait_us"] / US,
            "pieces_not_shown": len(log["not_shown"]), "journal_restart": {"asked": again_asked,
                                                                           "same_incidents": again_same},
            "duplicates": duplicates(reg), "incidents": len(inc), "incidents_by_class": by_cls,
            "clocks_missing": clocks_missing, "pre_alert_before_any_answer": pre_first,
            "real_usd": round(usd, 6), "usd_per_call": round(usd / len(records), 6) if records else None,
            "usd_per_camera_hour": round(usd / (s["duration_s"] / 3600), 4) if s["duration_s"] else None,
            "information_only": {"findings": log["findings"], "windows_with_findings": log["windows_with_findings"],
                                 "outside_zone": len(log["outside_zone"]), "object_hints": len(log["object_hints"]),
                                 "notifications": log["notifications"]}}


def send(args, ask=None, out: Path = OUT, name="gemini_pilot"):
    m = json.loads((out / "manifest.json").read_text())
    check_manifest(m)
    rows, n, total = plan_table(m, args.model, args.period)
    print(f"Pilot (lot 3), question v3, model {args.model}, prices {args.period}")
    for r in rows:
        print(f"  {r['source']:22s} {r['duration_s']:7.1f} s  {r['calls']:4d} calls  {r['by_reason']}  "
              f"max {r['guaranteed_usd']:.4f} USD")
        print(f"    windows {r['windows']}")
    if ask is None:
        if not sc.confirm_send(n, total, args.ceiling):
            print("Nothing sent.")
            return None
        gemini = HybridGemini.from_env(authorized=True, model=args.model)
    report = {"written": datetime.datetime.now().isoformat(timespec="seconds"), "model": args.model,
              "prices": args.period, "ceiling_usd": args.ceiling, "guaranteed_max_usd": round(total, 4),
              "fake_client": ask is not None, "sources": []}
    archive = out / ("answers_dryrun.jsonl" if ask is not None else "answers.jsonl")
    spent_before = 0.0
    for s in m["sources"]:
        boards = sc.load_boards(s["calls"])
        source_ask = ask if ask is not None else gemini.answer_fn(boards)
        sender = sc.Sender(source_ask, archive, args.ceiling, lambda c: sc.call_bound(c.question, args.model, args.period),
                           args.model, args.period)
        journal = out / f"journal_{'dryrun_' if ask is not None else ''}{s['name']}.jsonl"
        try:
            reg, log = sc.run_source(s["calls"], sender, journal=journal)
        except Exception as exc:  # a crash is a pilot finding: recorded, the other sources still run
            report["sources"].append({"source": s["name"], "crash": f"{type(exc).__name__}: {exc}"})
            continue
        keys = {r["key"] for r in s["calls"]}
        records = [r for r in sender.records.values() if r["key"] in keys]
        # restart check: the same journal asks nothing again and gives the same incidents
        asked = []
        reg2, _ = replay([sc.call_of(r) for r in s["calls"]], lambda c: asked.append(c.key) or {},
                         journal=CallJournal(journal))
        win = {r["key"]: r["window"] for r in s["calls"]}
        outcomes = [{**o, "window": win[k]} for k, o in CallJournal(journal).records.items() if k in win]
        row = report_source(s, reg, log, records, len(asked), reg2.to_json() == reg.to_json(), outcomes)
        row["budget_refusals"] = sender.refused
        report["sources"].append(row)
        spent_before = sender.spent
        print(f"  {s['name']:22s} incidents {row['incidents']}  invalid {len(row['invalid_answers'])}  "
              f"over 15 s {row['over_15s']}  not judged {len(row['not_judged'])}  {row['real_usd']:.5f} USD", flush=True)
    allrec = [r for r in sc.Sender(None, archive, 0, lambda c: 0, args.model).records.values()]
    report["latency_all"] = sc.latency_stats(allrec)
    report["real_usd_total"] = round(spent_before, 6)
    report["expected_usd_per_call"] = EXPECTED_USD_PER_CALL
    rng = random.Random("20261208|pilot|boards")
    pool = sorted({r["board_file"] for s in m["sources"] for r in s["calls"] if r["board_file"]})
    report["boards_to_check_by_eye"] = sorted(rng.sample(pool, min(20, len(pool))))
    report["problems"] = problems(report)
    (sc.HERE / f"{name}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    (sc.HERE / f"{name}_report.md").write_text(markdown(report))
    print("Technical problems:")
    print("\n".join(f"  - {p}" for p in report["problems"]) or "  none")
    return report


def problems(report) -> list:
    """The pass criteria of 11.2, as a list of what failed."""
    out = []
    for s in report["sources"]:
        n = s["source"]
        if "crash" in s:
            out.append(f"{n}: crash ({s['crash']})")
            continue
        if s["invalid_answers"]:
            out.append(f"{n}: {len(s['invalid_answers'])} answers outside the schema (kept in the report)")
        if s["failures"]:
            out.append(f"{n}: {len(s['failures'])} failed requests")
        if s["journal_restart"]["asked"] or not s["journal_restart"]["same_incidents"]:
            out.append(f"{n}: restart asked {s['journal_restart']['asked']} calls again or changed the incidents")
        if s["duplicates"]:
            out.append(f"{n}: {len(s['duplicates'])} pairs of incidents that should have merged")
        if s["clocks_missing"]:
            out.append(f"{n}: {len(s['clocks_missing'])} incidents without their timestamps")
        if s["pre_alert_before_any_answer"] is False:
            out.append(f"{n}: a pre-alert came after an answer")
        if s["budget_refusals"]:
            out.append(f"{n}: {s['budget_refusals']} attempts refused by the ceiling")
        if s["not_judged"]:
            out.append(f"{n}: {len(s['not_judged'])} windows not judged (degraded {s['degraded_s']:.0f} s)")
    lat = report["latency_all"]
    if lat["share_over_15s"] > 0.05:
        out.append(f"latency: {lat['share_over_15s']:.1%} of valid answers over 15 s; {lat['rule_11_3']}")
    return out


def markdown(r) -> str:
    lines = [f"# Pilote (lot 3) : rapport technique{' — FAUX CLIENT, aucun envoi' if r['fake_client'] else ''}", "",
             f"Écrit le {r['written']}. Modèle {r['model']}, tarifs {r['prices']}, plafond {r['ceiling_usd']} $, "
             f"maximum garanti {r['guaranteed_max_usd']} $, dépense réelle {r['real_usd_total']} $.", "",
             "Les résultats du pilote ne sont pas une preuve (ARCHITECTURE.md 15.1). On corrige les bugs ; on ne "
             "change ni la question ni les seuils (11.3).", "", "## Problèmes techniques", ""]
    lines += [f"- {p}" for p in r["problems"]] or ["- aucun"]
    lat = r["latency_all"]
    lines += ["", "## Délais (réponses valides)", "",
              f"médiane {lat['median_s']} s, p95 {lat['p95_s']} s, p99 {lat['p99_s']} s, maximum {lat['max_s']} s ; "
              f"{lat['over_15s']} au-delà de 15 s ({lat['share_over_15s']:.1%}). Règle 11.3 : {lat['rule_11_3']}.",
              "", "## Par source", "",
              "| Source | Appels | Tentatives | Hors schéma | > 15 s | Non jugées | Incidents | Doublons | Coût $ |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for s in r["sources"]:
        if "crash" in s:
            lines.append(f"| {s['source']} | plantage : {s['crash']} |||||||| ")
            continue
        lines.append(f"| {s['source']} | {s['calls']} | {s['attempts']} | {len(s['invalid_answers'])} | "
                     f"{s['over_15s']} | {len(s['not_judged'])} | {s['incidents']} | {len(s['duplicates'])} | "
                     f"{s['real_usd']} |")
    lines += ["", "## Planches à vérifier à l'œil (tirage de 20)", ""] + [f"- `{b}`" for b in r["boards_to_check_by_eye"]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--ceiling", type=float, default=DEFAULT_CEILING)
    ap.add_argument("--model", default=DEFAULT_MODEL, choices=sorted(PRICES))
    ap.add_argument("--period", default="2026", choices=["2026", "2027"])
    args = ap.parse_args(argv)
    if args.prepare:
        prepare()
    elif args.dry_run:
        send(args, ask=sc.fake_ask("pilot"), name="gemini_pilot_dryrun")
    else:
        send(args)


if __name__ == "__main__":
    main()
