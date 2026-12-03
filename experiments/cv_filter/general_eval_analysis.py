"""Analysis of the general evaluation (ARCHITECTURE.md 15), written after the results: explains, corrects nothing.
Reads data/eval/run (manifest, results, journals) and the committed selection; calls nothing.

    .venv/bin/python experiments/cv_filter/general_eval_analysis.py
        -> experiments/cv_filter/general_eval_analysis.json

1. Every missed in-quota fight and person down: the windows over the event (sent or not by V3), Gemini's findings
   and summaries on them, the incidents near the event, and a proposed cause (checked by eye on the boards and
   written in GENERAL_EVAL_RESULTS.md):
     not_sent        no window over the event before the deadline was sent (V3 closed them)
     not_judged      a window over the event was sent but not judged (late, invalid)
     as_person_down  Gemini saw the scene but reported PERSON_DOWN, not FIGHT
     too_late        an incident of the right class exists, received after the deadline
     not_recognised  windows sent and judged, no finding of the class (visible, small or dark: by eye)
2. The incidents of the recall cuts that match no event (the 136): every one, with its nearest event and whether a
   zoom/V twin exists; a random sample (seed 20261208) is listed for the eye check.
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import general_eval as ge  # noqa: E402
import send_common as sc  # noqa: E402

US = 1_000_000
RUN = sc.ROOT / "data/eval/run"
SAMPLE, SEED = 30, 20261208
VERDICT = {"fight": "FIGHT", "person_down": "PERSON_DOWN"}


def journal(u):
    p = RUN / "journals" / f"{ge.safe(u['id'])}.jsonl"
    out = {}
    if p.exists():
        for line in p.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                out[r["key"]] = r
    return out


def windows_over(u, a_s, b_s, J):
    out = []
    n = int(-(-u["duration_s"] // 10))
    sent = {c["window"]: c for c in u["calls"]}
    for w in range(n):
        s, e = w * 10, (w + 1) * 10
        if e <= a_s or s >= b_s:
            continue
        c = sent.get(w)
        row = {"window": w, "start_s": s, "end_s": min(e, u["duration_s"]), "sent": c is not None}
        if c:
            r = J.get(c["key"], {})
            row.update({"status": r.get("status"), "findings": [f"{f['verdict']}/{f['region']}: {f['reason']}"
                                                               for f in r.get("findings") or []],
                        "summary": r.get("summary"), "board": c["board_file"],
                        "answer_at_s": (r.get("at_us") or 0) / US})
        out.append(row)
    return out


def brief(i):
    return {"cls": i["cls"], "opened_s": i["opened_us"] / US, "received_s": ge.received_us(i) / US,
            "last_end_s": i["last_end_us"] / US, "full_frame": i["full_frame"], "anchor": i["anchor"],
            "reasons": [a.get("reason") for a in i.get("answers", [])][:3]}


def cause(e, wins, incs):
    D = ge.DEADLINES_S[e["class"]]
    t0, lim = e["start_s"], e["start_s"] + D
    before = [w for w in wins if w["start_s"] < lim]
    same = [i for i in incs if i["cls"] == e["class"] and i["last_end_us"] / US >= t0 - 10]
    if same and all(ge.received_us(i) / US > lim for i in same):
        return "too_late"
    if not any(w["sent"] for w in before):
        return "not_sent"
    judged = [w for w in before if w["sent"] and w.get("status") == "judged"]
    if not judged:
        return "not_judged"
    v = VERDICT[e["class"]]
    if any(f.startswith(v) for w in judged for f in w["findings"]):
        return "found_but_unmatched"  # should not happen: inspect
    if e["class"] == "fight" and any(f.startswith("PERSON_DOWN") for w in judged for f in w["findings"]):
        return "as_person_down"
    return "not_recognised"


def main():
    m = json.loads((RUN / "manifest.json").read_text())
    kept = set(json.loads((RUN / "selection.json").read_text())["kept"])
    missed, unmatched = [], []
    for u in m["units"]:
        if u["id"] not in kept or u["set"] != "recall":
            continue
        res = json.loads((RUN / "results" / f"{ge.safe(u['id'])}.json").read_text())
        incs = res.get("incidents", [])
        scored = [e for e in u["events"] if e["class"] in ("fight", "person_down", "object_left")]
        rows, used = ge.match_unit(scored, incs)  # exactly as the scorer
        J = journal(u)
        for e in rows:
            if e["matched"] or not e.get("in_quota") or e["class"] not in VERDICT:
                continue
            wins = windows_over(u, e["start_s"], min(e["end_s"], e["start_s"] + ge.DEADLINES_S[e["class"]]) + 0.001, J)
            near = [brief(i) for i in incs if i["opened_us"] / US <= e["end_s"] + 60
                    and i["last_end_us"] / US >= e["start_s"] - 10]
            missed.append({"id": u["id"], "source": u["source"], "class": e["class"], "start_s": e["start_s"],
                           "end_s": e["end_s"], "origin": e.get("origin"), "duration_s": u["duration_s"],
                           "frame_size": (u["calls"][0]["frame_size"] if u["calls"] else None),
                           "windows": wins, "incidents_near": near, "cause": cause(e, wins, incs)})
        evs = u["events"]
        for k, i in enumerate(incs):
            if k in used:
                continue
            a = min(ev["start_us"] for ev in i["evidence"]) / US
            b = i["last_end_us"] / US
            wins_i = {ev["window"] for ev in i["evidence"]}
            twin = any(j is not i and j["cls"] == i["cls"] and j["full_frame"] != i["full_frame"]
                       and wins_i & {ev["window"] for ev in j["evidence"]} for j in incs)
            overlap = [ev for ev in evs if ev["start_s"] - 10 <= b and a <= ev["end_s"] + 10]
            same = [ev for ev in overlap if ev["class"] == i["cls"]]
            if twin:
                cat = "twin_zoom_v"  # the same finding on the zoom and on V (5.1)
            elif same:
                cat = "same_event_again"  # another incident on an annotated event of its class (anchor, gap, late)
            elif overlap:
                cat = "real_other_class"  # on an annotated event of another class, or outside the quota
            else:
                cat = "no_annotated_event"  # by eye: real but not annotated, or a true false alert
            unmatched.append({"id": u["id"], "source": u["source"], "k": k, **brief(i), "category": cat,
                              "events_overlapping": [f"{ev['class']} {ev['start_s']}-{ev['end_s']}"
                                                     f"{'' if ev.get('in_quota', True) else ' (hors quota)'}"
                                                     for ev in overlap],
                              "boards": sorted({ev["board"]["path"] for ev in i["evidence"] if ev.get("board")})})
    rng = random.Random(f"{SEED}|unmatched")
    sample = sorted(rng.sample(range(len(unmatched)), min(SAMPLE, len(unmatched))))
    out = {"missed": missed, "unmatched": unmatched, "sample_seed": SEED, "sample": sample}
    (HERE / "general_eval_analysis.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    from collections import Counter
    print("missed:", Counter((x["class"], x["cause"]) for x in missed))
    print("unmatched:", len(unmatched), Counter(x["cls"] for x in unmatched), Counter(x["category"] for x in unmatched))
    print("sample:", Counter(unmatched[k]["category"] for k in sample))


if __name__ == "__main__":
    main()
