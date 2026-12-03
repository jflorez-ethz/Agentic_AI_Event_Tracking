"""General evaluation, ARCHITECTURE.md section 15: the frozen system on fresh data, source by source, with the frozen
draw and cuts (general_eval_truth.json, general_eval_cuts.json); measures of 15.6, verdicts of 15.7.

    .venv/bin/python experiments/cv_filter/general_eval.py --prepare
        refuses unless HEAD is the commit tagged v1-gel and the tree is clean; runs the real chain (V3, rules,
        detector, object branch, boards, question v3) on every recall cut and every normal-base video, one source at
        a time; counts the exact calls; guaranteed cost = calls x 0.005 USD, twice for a window carrying a rule
        candidate; if it exceeds the ceiling (12 USD), drops normal-base videos only (seeded draw, at least 10
        minutes kept per source), never an incident, or refuses; writes data/eval/run/selection.json (read by --send
        and --score) and a copy, general_eval_selection.json, to commit; sends nothing
    GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/general_eval.py --send --chad-agreed
        refuses unless on v1-gel (run it from `git checkout --detach v1-gel`: commits made after the freeze, the
        journal and the selection copy, are not the frozen commit) and unless the selection was prepared on v1-gel;
        checks every board and question against the preparation; prints the sources, the
        exact number of calls and the guaranteed maximum; waits for 'send' typed at an interactive terminal; sends
        source by source; the ceiling is checked before each attempt and an attempt past it fails ('budget'): the
        window is 'not judged' and the run goes on to the end. --chad-agreed attests Christian's agreement of
        2 December to send CHAD images for this evaluation (15.10); without it the script refuses when CHAD is in
        the selection. An interrupted run resumes without paying twice (archive and journals).
    .venv/bin/python experiments/cv_filter/general_eval.py --score
        calls nothing: matches incidents to the truth, computes the measures of 15.6 and the verdicts of 15.7,
        writes general_eval_results.json and general_eval_report.md
    .venv/bin/python experiments/cv_filter/general_eval.py --dry-run [--sample 1]
        the whole path (prepare, send, score) with a FAKE Gemini, on --sample units per source, in
        data/eval/dryrun/; the freeze check is printed but does not stop a dry run; sends nothing

Matching (15.6, written before any result): an event of the truth is 'signalled in time' when an unused incident of
the same class is received by the registry (its first notification) no later than the class deadline after the event
start (for a left object: after it became eligible, 60 s after the owner left), and its evidence ends no earlier than
10 s before the event start (the truth is precise to about 4 s, the windows last 10 s). Without cells in the truth,
position is not checked. A window not judged counts as a miss. Every notification (pre-alert or alert) of the normal
base matched to nothing is a false alert.
"""
import argparse
import datetime
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import send_common as sc  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig  # noqa: E402
from security_augmented.hybrid import CallJournal, HybridGemini  # noqa: E402
from security_augmented.incidents import DEADLINES_S  # noqa: E402
from security_augmented.triage_gemini import DEFAULT_MODEL, real_cost  # noqa: E402

TAG = "v1-gel"
CEILING = 12.0
USD_PER_CALL_BOUND = 0.005  # 15.8: 1,500 input and 1,024 output tokens, December 2026 prices
SEED = 20261208
FLOOR_MIN = 10  # minutes kept per source of the normal base when it must be reduced
REVIEW_S, OPERATOR_USD_H, OPERATOR_BASELINE = 20, 25.0, 1.56
EVIDENCE_SLACK_US = 10 * US
TRUTH, CUTS = HERE / "general_eval_truth.json", HERE / "general_eval_cuts.json"
RUN = sc.ROOT / "data/eval/run"
SELECTION = RUN / "selection.json"  # read by --send and --score; general_eval_selection.json is the committed copy
NOTIFY = ("pre_alert", "alert")
MIN_EVENTS = 5


# ---------- freeze ----------

def freeze_state() -> dict:
    def git(*a):
        r = subprocess.run(["git", *a], cwd=sc.ROOT, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    head, tag = git("rev-parse", "HEAD"), git("rev-parse", f"{TAG}^{{commit}}")
    dirty = git("status", "--porcelain", "--untracked-files=no")
    return {"head": head, "tag": tag, "on_tag": bool(tag) and head == tag, "clean": dirty == "", "ok":
            bool(tag) and head == tag and dirty == ""}


def require_frozen(dry_run: bool) -> dict:
    st = freeze_state()
    if not st["ok"]:
        msg = (f"Refusal: HEAD {st['head']} is {'not ' if not st['on_tag'] else ''}the commit tagged {TAG} "
               f"({st['tag'] or 'tag absent'}); working tree {'clean' if st['clean'] else 'NOT clean'}.")
        if not dry_run:
            raise SystemExit(msg + " Nothing is run.")
        print(msg + " DRY RUN: continuing with a fake client only.")
    return st


# ---------- units ----------

def units(sample: int | None = None) -> list[dict]:
    """Every unit the evaluation runs: recall cuts (with their events, relative to the cut) and normal-base videos,
    grouped by source in a fixed order. sample keeps the first units of each source (dry runs)."""
    t, cuts = json.loads(TRUTH.read_text()), json.loads(CUTS.read_text())["cuts"]
    vids = {(v["source"], v["video"]): v for v in t["videos"]}
    quota = {(r["source"], r["video"]): r["quota_class"] for r in t["recall_set"]}
    out = []
    for c in cuts:
        v = vids[(c["source"], c["video"])]
        events = []
        for i in v["incidents"] or []:
            if not (c["from_s"] - 1e-6 <= i["start_s"] < c["to_s"]):
                continue
            e = {"class": i["class"], "start_s": round(i["start_s"] - c["from_s"], 3),
                 "end_s": round(min(i["end_s"], c["to_s"]) - c["from_s"], 3), "origin": i.get("origin"),
                 "in_quota": i["class"] in quota[(c["source"], c["video"])].split("+")}
            if i["class"] == "object_left":
                e["last_owner_s"] = round(i["last_owner_s"] - c["from_s"], 3)
                e["eligible"] = i.get("eligible", False)
            events.append(e)
        out.append({"id": f"{c['source']}|{c['video']}|{c['cut']}", "set": "recall", "source": c["source"],
                    "unit": c["video"] if c["source"] != "CHAD" else c["video"], "file": c["file"],
                    "duration_s": c["duration_s"], "events": events})
    for n in t["normal_base"]:
        src = n["source"] if n["source"] != "MEVA" else f"MEVA {n['camera']}"
        out.append({"id": f"{src}|{Path(n['file']).name}", "set": "normal", "source": src,
                    "unit": n.get("camera") or Path(n["file"]).name, "file": n["file"], "duration_s": n["duration_s"],
                    "stratum": "busy" if n.get("camera") == "G424" else "quiet", "events": []})
    if sample:
        seen, keep = {}, []
        for u in out:
            k = (u["set"], u["source"].split(" ")[0] if u["source"].startswith("MEVA") else u["source"])
            if seen.get(k, 0) < sample:
                seen[k] = seen.get(k, 0) + 1
                keep.append(u)
        out = keep
    return out


def safe(uid: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in uid)


# ---------- preparation ----------

def prepare(run: Path) -> dict:
    """Every unit of the frozen selection through the real chain, one source at a time (units() keeps them
    grouped by source); then the exact count and the selection."""
    run.mkdir(parents=True, exist_ok=True)
    sel = prepare_into(run, None, run / SELECTION.name, session="eval")
    (HERE / "general_eval_selection.json").write_text((run / SELECTION.name).read_text())
    return sel


def unit_bound(u) -> float:
    return sum(USD_PER_CALL_BOUND * (2 if sc.call_of(c).retry_allowed else 1) for c in u["calls"])


def select(prepared, ceiling: float = CEILING, out: Path = HERE / "general_eval_selection.json") -> dict:
    """Exact count and guaranteed cost; if over the ceiling, drop normal-base units only (seeded order, at least
    FLOOR_MIN minutes kept per source), else refuse."""
    keep = [u["id"] for u in prepared]
    total = sum(unit_bound(u) for u in prepared)
    dropped = []
    if total > ceiling:
        rng = random.Random(f"{SEED}|normal-reduction")
        normal = [u for u in prepared if u["set"] == "normal"]
        rng.shuffle(normal)
        minutes = {}
        for u in prepared:
            if u["set"] == "normal":
                minutes[u["source"]] = minutes.get(u["source"], 0) + u["duration_s"] / 60
        for u in normal:
            if total <= ceiling:
                break
            if minutes[u["source"]] - u["duration_s"] / 60 < FLOOR_MIN:
                continue
            minutes[u["source"]] -= u["duration_s"] / 60
            total -= unit_bound(u)
            keep.remove(u["id"])
            dropped.append(u["id"])
    refused = total > ceiling
    rows = {}
    for u in prepared:
        if u["id"] in keep:
            r = rows.setdefault(u["source"], {"set": u["set"], "units": 0, "minutes": 0.0, "calls": 0, "bound_usd": 0.0})
            r["units"] += 1
            r["minutes"] = round(r["minutes"] + u["duration_s"] / 60, 2)
            r["calls"] += len(u["calls"])
            r["bound_usd"] = round(r["bound_usd"] + unit_bound(u), 4)
    sel = {"written": datetime.datetime.now().isoformat(timespec="seconds"), "freeze": freeze_state(),
           "ceiling_usd": ceiling, "calls": sum(r["calls"] for r in rows.values()),
           "guaranteed_usd": round(total, 4), "dropped_normal_units": dropped, "refused": refused,
           "by_source": rows, "kept": keep}
    if refused:
        sel["refusal"] = (f"Refus : coût garanti {total:.2f} $ au-delà du plafond de {ceiling:.0f} $ ; aucun incident "
                          f"n'est retiré ; rien n'est envoyé")
    out.write_text(json.dumps(sel, indent=1, ensure_ascii=False) + "\n")
    return sel


# ---------- sending ----------

def send(run: Path, sel_path: Path, ask=None, chad_agreed=False, model=DEFAULT_MODEL) -> None:
    m = json.loads((run / "manifest.json").read_text())
    sel = json.loads(sel_path.read_text())
    if sel["refused"]:
        raise SystemExit(sel["refusal"])
    if ask is None and not (sel["freeze"]["ok"] and sel["freeze"]["head"] == freeze_state()["head"]):
        raise SystemExit(f"Refusal: the selection was prepared on {sel['freeze']['head']} "
                         f"(frozen: {sel['freeze']['ok']}), not on the current frozen commit. Nothing is sent.")
    kept = set(sel["kept"])
    todo = [u for u in m["units"] if u["id"] in kept]
    for u in todo:
        for c in u["calls"]:
            if sc.sha(c["question"]) != c["question_sha256"]:
                raise SystemExit(f"question changed since preparation: {c['key']}")
        sc.load_boards(u["calls"])
    if any(u["source"] == "CHAD" or u["source"] == "CHAD normal" for u in todo) and not chad_agreed and ask is None:
        raise SystemExit("CHAD is in the selection: --chad-agreed is required (Christian's agreement, 15.10).")
    print(f"General evaluation, frozen commit {sel['freeze']['head']}, ceiling {sel['ceiling_usd']} USD")
    for src, r in sel["by_source"].items():
        print(f"  {src:32s} {r['set']:6s} {r['units']:4d} units {r['minutes']:7.1f} min {r['calls']:5d} calls "
              f"max {r['bound_usd']:.3f} USD")
    if ask is None:
        if not sc.confirm_send(sel["calls"], sel["guaranteed_usd"], sel["ceiling_usd"]):
            print("Nothing sent.")
            return
        gemini = HybridGemini.from_env(authorized=True, model=model)
    archive = run / ("answers_dryrun.jsonl" if ask is not None else "answers.jsonl")
    res_dir = run / "results"
    res_dir.mkdir(parents=True, exist_ok=True)
    for u in todo:  # source by source, in the order of the manifest
        boards = sc.load_boards(u["calls"])
        sender = sc.Sender(ask if ask is not None else gemini.answer_fn(boards), archive, sel["ceiling_usd"],
                           lambda c: USD_PER_CALL_BOUND, model)
        journal = run / "journals" / f"{safe(u['id'])}.jsonl"
        journal.parent.mkdir(parents=True, exist_ok=True)
        try:
            reg, log = sc.run_source(u["calls"], sender, journal=journal)
            out = {"id": u["id"], "incidents": reg.to_json(), "status": reg.status_json(),
                   "log": {k: log[k] for k in ("calls", "attempts", "journal_hits", "degraded_s", "findings")},
                   "budget_refusals": sender.refused}
        except Exception as exc:  # recorded; the evaluation goes on
            out = {"id": u["id"], "crash": f"{type(exc).__name__}: {exc}"}
        (res_dir / f"{safe(u['id'])}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print("spent", round(sc.Sender(None, archive, 0, lambda c: 0, model).spent, 5), "USD")


# ---------- scoring (no call) ----------

def received_us(inc) -> int:
    ts = [n["at_us"] for n in inc["notifications"] if n["kind"] in NOTIFY]
    return min(ts) if ts else inc["opened_us"]


def match_unit(events, incidents) -> list[dict]:
    """One row per event: matched or not, delay; greedy in event order, an incident serves one event."""
    used, rows = set(), []
    for e in sorted(events, key=lambda e: e["start_s"]):
        t0 = int(e["start_s"] * US)
        if e["class"] == "object_left":
            ref = int((e["last_owner_s"] + 60) * US)
        else:
            ref = t0
        limit = ref + DEADLINES_S[e["class"]] * US
        best = None
        for k, inc in enumerate(incidents):
            if k in used or inc["cls"] != e["class"]:
                continue
            r = received_us(inc)
            if r <= limit and inc["last_end_us"] >= t0 - EVIDENCE_SLACK_US and (best is None or r < best[1]):
                best = (k, r)
        if best:
            used.add(best[0])
        rows.append({**e, "matched": best is not None, "delay_s": None if not best else round((best[1] - ref) / US, 2)})
    return rows, used


def bootstrap(units_rows, num, den, n=10_000, seed=SEED):
    """Percentile interval of sum(num)/sum(den) resampling whole units."""
    vals = [(num(u), den(u)) for u in units_rows]
    vals = [v for v in vals if v[1] > 0]
    if len(vals) < MIN_EVENTS:
        return None
    rng = random.Random(seed)
    stats = []
    for _ in range(n):
        s = [vals[rng.randrange(len(vals))] for _ in vals]
        d = sum(x[1] for x in s)
        stats.append(sum(x[0] for x in s) / d if d else 0.0)
    stats.sort()
    return [round(stats[int(0.025 * n)], 4), round(stats[int(0.975 * n) - 1], 4)]


def verdict_recall(n, x, ci):
    if n < MIN_EVENTS:
        return "non évalué"
    rate = x / n
    if ci and rate >= 0.9 and ci[0] >= 0.75:
        return "réussite"
    if ci and ci[1] < 0.9:
        return "échec"
    return "indéterminé"


def verdict_rate(ci, limit):
    if ci is None:
        return "indéterminé"
    if ci[1] <= limit if limit == 2 else ci[1] < limit:
        return "réussite"
    if ci[0] > limit:
        return "échec"
    return "indéterminé"


def score(run: Path, sel_path: Path, archive_name="answers.jsonl", out_name="general_eval") -> dict:
    m = json.loads((run / "manifest.json").read_text())
    kept = set(json.loads(sel_path.read_text())["kept"])
    archive = {}
    if (run / archive_name).exists():
        for line in (run / archive_name).read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                archive.setdefault(r["camera"], []).append(r)
    recall_units, normal_units, crashes, apart = [], [], [], []
    for u in m["units"]:
        if u["id"] not in kept:
            continue
        p = run / "results" / f"{safe(u['id'])}.json"
        if not p.exists():
            crashes.append({"id": u["id"], "crash": "not run"})
            continue
        res = json.loads(p.read_text())
        if "crash" in res:
            crashes.append(res)
        incs = res.get("incidents", [])
        recs = archive.get(u["camera"], [])
        usd26 = sum(r.get("usd", 0.0) for r in recs)
        usd27 = sum(real_cost(r["usage"], DEFAULT_MODEL, "2027") for r in recs if r.get("usage"))
        nots = sum(1 for i in incs for n in i["notifications"] if n["kind"] in NOTIFY)
        base = {"id": u["id"], "source": u["source"], "unit": u["unit"], "hours": u["duration_s"] / 3600,
                "usd_2026": usd26, "usd_2027": usd27, "notifications": nots,
                "not_judged": len(res.get("status", {}).get("not_judged", [])),
                "invalid": sum(r.get("valid_schema") is False for r in recs)}
        if u["set"] == "recall":
            ev = [e for e in u["events"] if e["class"] in ("fight", "person_down", "object_left")]
            rows, used = match_unit(ev, incs)
            others = [e for e in u["events"] if e["class"] == "other"]
            unmatched = [i for k, i in enumerate(incs) if k not in used]
            on_other = [i for i in unmatched for e in others
                        if i["last_end_us"] >= (e["start_s"] * US - EVIDENCE_SLACK_US) and i["opened_us"] <= e["end_s"] * US + 60 * US]
            apart.append({"id": u["id"], "unmatched_incidents": len(unmatched), "on_chad_other": len(on_other)})
            recall_units.append({**base, "events": rows})
        else:
            normal_units.append({**base, "stratum": u["stratum"], "camera": u["unit"]})
    classes = {}
    for cls in ("fight", "person_down", "object_left"):
        def rows_of(u, src=None, quota=True, eligible_only=True):
            return [e for e in u["events"] if e["class"] == cls and (src is None or u["source"] == src)
                    and (not quota or e["in_quota"]) and (cls != "object_left" or not eligible_only or e["eligible"])]
        groups = {"all": None}
        for src in sorted({u["source"] for u in recall_units}):
            groups[src] = src
        out = {}
        for g, src in groups.items():
            us_ = [u for u in recall_units if src is None or u["source"] == src]
            ev = [e for u in us_ for e in rows_of(u, src)]
            x = sum(e["matched"] for e in ev)
            ci = bootstrap(us_, lambda u: sum(e["matched"] for e in rows_of(u, src)), lambda u: len(rows_of(u, src)))
            delays = sorted(e["delay_s"] for e in ev if e["matched"])
            out[g] = {"events": len(ev), "signalled_in_time": x, "share": round(x / len(ev), 4) if ev else None,
                      "ci95": ci, "delay_median_s": sc.quantile(delays, 0.5), "delay_max_s": max(delays) if delays else None}
            if g == "all":
                out[g]["verdict"] = verdict_recall(len(ev), x, ci)
        extra = [e for u in recall_units for e in u["events"] if e["class"] == cls and not e["in_quota"]]
        out["outside_quota"] = {"events": len(extra), "signalled_in_time": sum(e["matched"] for e in extra)}
        if cls == "object_left":
            ne = [e for u in recall_units for e in u["events"] if e["class"] == cls and not e["eligible"]]
            out["not_eligible"] = {"events": len(ne), "incidents_matched": sum(e["matched"] for e in ne)}
        classes[cls] = out
    classes["intrusion"] = {"all": {"verdict": "non évaluée", "why": "aucune source annotée ; démo sur G509"}}
    classes["incendie"] = {"all": {"verdict": "non couvert"}}
    strata = {}
    for st in ("quiet", "busy"):
        us_ = [u for u in normal_units if u["stratum"] == st]
        by_unit = {}
        for u in us_:  # MEVA: the camera is the unit
            k = u["camera"] if u["source"].startswith("MEVA") else u["id"]
            a = by_unit.setdefault(k, {"hours": 0.0, "notifications": 0, "usd_2027": 0.0, "usd_2026": 0.0})
            for f in ("hours", "notifications", "usd_2027", "usd_2026"):
                a[f] += u[f]
        units_ = list(by_unit.values())
        hours = sum(a["hours"] for a in units_)
        notif = sum(a["notifications"] for a in units_)
        review = lambda a: a["notifications"] * REVIEW_S / 3600 * OPERATOR_USD_H  # noqa: E731
        fa_ci = bootstrap(units_, lambda a: a["notifications"], lambda a: a["hours"])
        cost_ci = bootstrap(units_, lambda a: a["usd_2027"] + review(a), lambda a: a["hours"])
        total27 = sum(a["usd_2027"] + review(a) for a in units_)
        strata[st] = {"units": len(units_), "hours": round(hours, 3),
                      "false_alerts_per_hour": round(notif / hours, 3) if hours else None, "false_alerts_ci95": fa_ci,
                      "false_alerts_verdict": verdict_rate(fa_ci, 2),
                      "usd_per_camera_hour_2026": round(sum(a["usd_2026"] for a in units_) / hours, 4) if hours else None,
                      "usd_per_camera_hour_2027_with_review": round(total27 / hours, 4) if hours else None,
                      "cost_ci95": cost_ci, "cost_verdict": verdict_rate(cost_ci, OPERATOR_BASELINE)}
    recs = [r for v in archive.values() for r in v]
    report = {"written": datetime.datetime.now().isoformat(timespec="seconds"), "freeze": freeze_state(),
              "classes": classes, "normal_base": strata,
              "technical": {"not_judged": sum(u["not_judged"] for u in recall_units + normal_units),
                            "invalid_answers": sum(r.get("valid_schema") is False for r in recs),
                            "latency": sc.latency_stats(recs), "crashes": crashes,
                            "real_usd": round(sum(r.get("usd", 0.0) for r in recs), 5)},
              "recall_cuts_apart": {"unmatched_incidents": sum(a["unmatched_incidents"] for a in apart),
                                    "on_chad_other_segments": sum(a["on_chad_other"] for a in apart)}}
    (HERE / f"{out_name}_results.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    (HERE / f"{out_name}_report.md").write_text(markdown(report))
    return report


def markdown(r) -> str:
    names = {"fight": "Bagarre", "person_down": "Personne au sol", "object_left": "Objet abandonné",
             "intrusion": "Intrusion", "incendie": "Incendie"}
    lines = ["# Évaluation générale : résultats", "", f"Écrit le {r['written']} ; commit {r['freeze']['head']} "
             f"({'gelé v1-gel' if r['freeze']['ok'] else 'NON GELÉ : essai seulement'}).", "",
             "## Part signalée dans le délai (sites jamais vus), dans l'ordre des classes", "",
             "| Classe | Groupe | Événements | Signalés à temps | Part | Intervalle 95 % | Délai médian | Pire délai | Verdict |",
             "|---|---|---:|---:|---:|---|---:|---:|---|"]
    for cls in ("fight", "person_down", "object_left", "intrusion", "incendie"):
        for g, v in r["classes"][cls].items():
            if g in ("outside_quota", "not_eligible"):
                continue
            lines.append(f"| {names[cls]} | {g} | {v.get('events', '')} | {v.get('signalled_in_time', '')} | "
                         f"{v.get('share', '')} | {v.get('ci95', '')} | {v.get('delay_median_s', '')} | "
                         f"{v.get('delay_max_s', '')} | {v.get('verdict', '')} |")
    lines += ["", "## Base normale : fausses alertes et coût", "",
              "| Strate | Heures | Fausses alertes / h | Intervalle | Verdict | $/h 2026 | $/h 2027 + relecture | Intervalle | Verdict |",
              "|---|---:|---:|---|---|---:|---:|---|---|"]
    for st, v in r["normal_base"].items():
        lines.append(f"| {st} | {v['hours']} | {v['false_alerts_per_hour']} | {v['false_alerts_ci95']} | "
                     f"{v['false_alerts_verdict']} | {v['usd_per_camera_hour_2026']} | "
                     f"{v['usd_per_camera_hour_2027_with_review']} | {v['cost_ci95']} | {v['cost_verdict']} |")
    t = r["technical"]
    lines += ["", "## Technique", "", f"Fenêtres non jugées {t['not_judged']} ; réponses hors schéma "
              f"{t['invalid_answers']} ; plantages {len(t['crashes'])} ; dépense réelle {t['real_usd']} $ ; délais : "
              f"{t['latency']}", ""]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--prepare", action="store_true")
    g.add_argument("--send", action="store_true")
    g.add_argument("--score", action="store_true")
    g.add_argument("--dry-run", action="store_true")
    ap.add_argument("--chad-agreed", action="store_true")
    ap.add_argument("--sample", type=int, default=1)
    args = ap.parse_args(argv)
    if args.dry_run:
        require_frozen(dry_run=True)
        run = sc.ROOT / "data/eval/dryrun"
        sel_path = run / "selection.json"
        run.mkdir(parents=True, exist_ok=True)
        us = prepare_into(run, args.sample, sel_path)
        print("selection:", json.dumps({k: us[k] for k in ("calls", "guaranteed_usd", "refused")}))
        send(run, sel_path, ask=sc.fake_ask("general-eval"))
        rep = score(run, sel_path, archive_name="answers_dryrun.jsonl", out_name="general_eval_dryrun")
        print(json.dumps({c: v["all"].get("verdict") for c, v in rep["classes"].items()}, ensure_ascii=False))
        return
    require_frozen(dry_run=False)
    if args.prepare:
        sel = prepare(RUN)
        print(json.dumps({k: sel[k] for k in ("calls", "guaranteed_usd", "refused")}))
    elif args.send:
        send(RUN, SELECTION, chad_agreed=args.chad_agreed)
    else:
        score(RUN, SELECTION)


def prepare_into(run: Path, sample, sel_path: Path, session: str = "eval-dryrun") -> dict:
    import arch_chain as ac
    prepared = []
    for u in units(sample):
        frames, frame_at, size, duration = sc.decode(sc.ROOT / u["file"])
        cam = safe(u["id"])[:80]
        cfg = ChainConfig(camera=cam, filter=ac.V3, source_size=size, hybrid=True,
                          object_budget_path=str(run / "object_budget" / f"{cam}.json"))
        p = sc.prepare_source(cam, frames, duration, frame_at, cfg, run / "boards", session)
        prepared.append({**u, "camera": cam, "calls": p["calls"], "v3_windows": p["v3_windows"]})
        print(" ", u["id"], len(p["calls"]), "calls", flush=True)
    (run / "manifest.json").write_text(json.dumps({"units": prepared}, indent=1) + "\n")
    return select(prepared, out=sel_path)


if __name__ == "__main__":
    main()
