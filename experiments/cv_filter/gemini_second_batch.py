"""Second, hard Gemini test batch: gym candidates, multi-person and distant intrusions, CAVIAR falls, left objects and
a fight. The expected answer of every case is written in gemini_second_batch_cases.json BEFORE anything is sent.

    .venv/bin/python experiments/cv_filter/gemini_second_batch.py --prepare
        builds the boards locally (data/gemini_batches/second/, gitignored), writes the cases file with each board's
        SHA-256 and an empty 'expected' for new cases (existing expectations are kept); sends nothing
    GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_second_batch.py [--model ...] [--period ...]
        reads the prepared boards, checks each is byte-identical to the SHA-256 recorded in the cases file (the boards
        whose expected answer was written by looking at them) and that every case has an expected answer, prints the list and the maximum cost, waits for 'send' at an interactive terminal, sends each board
        once with the v2 question of its rule (triage_gemini.question_for), records the answer, tokens, real cost and
        latency, compares with the expected answer, writes gemini_second_batch.json, and stops.

Cases (MEVA development cameras, CC BY 4.0; CAVIAR clips already used in development or in the held-out KPI):
  multi_person     G509 window 68 (two people on the forbidden stairs, missed by the first batch), R1
  distant          the first R1 incidents confirmed by RF-DETR Nano in the demo zones of G341 and G423 (NOT VALIDATED)
  gym              R2 candidates of G299 confirmed by RF-DETR Nano (the demo path's R2 confirmation), spread over 20 min
  caviar_fall      the four falls with a known time, board 4 s after the fall, centred on the fallen person (R2)
  caviar_object    the five object placements, board 8 s after, centred on the object (R2)
  caviar_fight     Fight_OneManDown during its XML 'fighting' group (7.68-14.72 s), centred on the two fighters (V3)
Fights beyond this single clip are left to CHAD once it is labelled (chad_eval_plan.json).
"""
import argparse
import datetime
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import arch_chain as ac  # noqa: E402
import caviar_reach as cr  # noqa: E402
import r2_still as r1  # noqa: E402

from security_augmented.activity_filter import US, SampleScorer, windows  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.planche import compose, encode_jpeg  # noqa: E402
from security_augmented.triage_gemini import (DEFAULT_MODEL, PRICES, GeminiTriage, TriageCall, max_cost,  # noqa: E402
                                               plan_calls, real_cost)

BOARDS = ROOT / "data/gemini_batches/second"
CASES = HERE / "gemini_second_batch_cases.json"
OUT = HERE / "gemini_second_batch.json"
CAVIAR = [  # video, XML, event time s, XML object id(s) or None, offset s, rule, group
    ("Rest_FallOnFloor.mpg", "Rest_FallOnFloor.xml", 26.44, None, 4, "R2", "caviar_fall"),
    ("Rest_SlumpOnFloor.mpg", "Rest_SlumpOnFloor.xml", 26.08, ["5"], 4, "R2", "caviar_fall"),
    ("Rest_WiggleOnFloor_pts.mkv", "Rest_WiggleOnFloor.xml", 27.76, ["2"], 4, "R2", "caviar_fall"),
    ("Fight_OneManDown.mpg", "Fight_OneManDown_1.xml", 13.72, ["5"], 4, "R2", "caviar_fall"),
    ("LeftBag.mpg", "LeftBag.xml", 38.04, None, 8, "R2", "caviar_object"),
    ("LeftBag_AtChair.mpg", "LeftBag_AtChair.xml", 18.36, None, 8, "R2", "caviar_object"),
    ("LeftBag_PickedUp.mpg", "lbpugt.xml", 20.36, None, 8, "R2", "caviar_object"),
    ("LeftBox_pts.mkv", "LeftBox.xml", 23.08, None, 8, "R2", "caviar_object"),
    ("LeftBag_BehindChair.mpg", None, 20.96, None, 8, "R2", "caviar_object"),  # manual label, no XML box
    ("Fight_OneManDown.mpg", "Fight_OneManDown_1.xml", 9.0, ["4", "5"], 0, "V3", "caviar_fight"),
]


def spread(items, n):
    if len(items) <= n:
        return items
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def meva_cases():
    out = []
    specs = [("G509", True, False, "multi_person", lambda calls: [c for c in calls if c.rule == "R1" and c.window == 68]),
             ("G341", True, False, "distant", lambda calls: spread([c for c in calls if c.rule == "R1"], 3)),
             ("G423", True, False, "distant", lambda calls: spread([c for c in calls if c.rule == "R1"], 3)),
             ("G299", False, True, "gym", lambda calls: spread([c for c in calls if c.rule == "R2"], 5))]
    for cam, demo, r2c, group, pick in specs:
        entry, frames, frame_at, size, zone, clock = ac.clip_inputs(cam, 0, 1200, demo_zone=demo)
        cfg = ChainConfig(camera=cam, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size,
                          r1_confirm=True, r2_confirm=r2c)
        res, boards = run(frames, 1200 * US, frame_at, cfg)
        for c in pick(plan_calls(res)):
            out.append({"group": group, "source": cam, "window": c.window, "rule": c.rule, "cells": c.cells,
                        "time_s": [c.window * 10, c.window * 10 + 10], "jpeg": boards[c.board]})
        print(cam, group, len([x for x in out if x["source"] == cam]), "cases", flush=True)
    return out


def xml_cells(xml, frame, ids, size):
    root = ET.parse(ROOT / "data/annotations" / xml).getroot()
    f = next((f for f in root.iter("frame") if int(f.get("number")) == frame), None)
    cells = set()
    for o in (f.iter("object") if f is not None else []):
        if ids is None or o.get("id") in ids:
            b = o.find("box")
            xc, yc, w, h = (int(b.get(k)) for k in ("xc", "yc", "w", "h"))
            cells |= r1.box_cells((xc - w / 2, yc - h / 2, xc + w / 2, yc + h / 2), size)
    return sorted(cells)


def caviar_cases():
    import cv2
    kpi = json.loads((ROOT / "experiments/kpi/kpi.json").read_text())["videos"]
    out = []
    for video, xml, t_event, ids, offset, rule, group in CAVIAR:
        if ids is None and xml and video in kpi:  # development events carry their XML object
            ev = min(kpi[video]["main"]["events"], key=lambda e: abs(e["t"] - t_event))
            ids = [str(ev["xml_object"])]
        frames, size = cr.decode(ROOT / "data/raw" / video)
        W, H = size
        p = ac.V3
        s = SampleScorer(p, size)
        samples = [s(cv2.resize(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), (384, round(H * 384 / W / 2) * 2),
                                interpolation=cv2.INTER_AREA), source_time_us=k * 200_000) for k, f in enumerate(frames)]
        ws = windows(samples, len(frames) * 200_000, p)
        t = t_event + offset
        k = min(len(ws) - 1, int(t // 10))
        cells = xml_cells(xml, round(t * 25), ids, size) if xml else []

        def frame_at(t_us):
            return frames[min(len(frames) - 1, max(0, round(t_us / 200_000)))]
        board, meta = compose(ws[k], frame_at, camera=video, change_threshold=p.change_threshold, focus_cells=cells)
        out.append({"group": group, "source": video, "window": k, "rule": rule, "cells": cells,
                    "time_s": [k * 10, k * 10 + 10], "event_s": t_event, "jpeg": encode_jpeg(board)})
        print(video, group, "window", k, "cells", cells, flush=True)
    return out


def build():
    cases = meva_cases() + caviar_cases()
    for i, c in enumerate(cases, 1):
        c["id"] = f"S{i:02d}"
        c["board"] = f"{c['id']}_{c['group']}_{Path(c['source']).stem}_w{c['window']}.jpg"
        c["board_sha256"] = hashlib.sha256(c["jpeg"]).hexdigest()
    return cases


def prepare():
    cases = build()
    BOARDS.mkdir(parents=True, exist_ok=True)
    old = {c["board_sha256"]: c for c in json.loads(CASES.read_text())["cases"]} if CASES.exists() else {}
    rows = []
    for c in cases:
        (BOARDS / c["board"]).write_bytes(c["jpeg"])
        keep = old.get(c["board_sha256"], {})
        rows.append({k: c[k] for k in ("id", "group", "source", "window", "rule", "cells", "time_s", "board",
                                        "board_sha256")} | ({"event_s": c["event_s"]} if "event_s" in c else {})
                    | {"expected": keep.get("expected", ""), "acceptable": keep.get("acceptable", []),
                       "seen": keep.get("seen", "")})
    CASES.write_text(json.dumps({"written": "expected answers are written by looking at each board before any call",
                                 "boards": str(BOARDS.relative_to(ROOT)), "cases": rows}, indent=1,
                                ensure_ascii=False) + "\n")
    print(f"{len(rows)} cases -> {CASES}, boards in {BOARDS}")


def send(args):
    spec = json.loads(CASES.read_text())["cases"]
    cases = []
    for c in spec:
        path = BOARDS / c["board"]
        if not path.exists():
            raise SystemExit(f"{path} missing: run --prepare, then review the expectations.")
        jpeg = path.read_bytes()
        if hashlib.sha256(jpeg).hexdigest() != c["board_sha256"]:
            raise SystemExit(f"{path} differs from the board the expectation was written for: run --prepare and review.")
        cases.append({"jpeg": jpeg})
    missing = [c["id"] for c in spec if not c["expected"]]
    if missing:
        raise SystemExit(f"No expected answer for {missing}: write them before sending.")
    print(f"{len(spec)} boards (in {BOARDS}):")
    for c in spec:
        print(f"  {c['id']} {c['group']:<14} {c['source']:<26} w{c['window']:<4} {c['rule']} expected {c['expected']}")
    bound = max_cost(len(spec), args.model, args.period)
    print(f"\nModel {args.model}, prices {args.period}: maximum {bound:.4f} USD")
    if not sys.stdin.isatty() or input(f"Send {len(spec)} boards? Type 'send' to continue: ").strip() != "send":
        print("Nothing sent.")
        return
    triage = GeminiTriage.from_env(authorized=True, model=args.model)
    results, failures = [], 0
    for c, built in zip(spec, cases):
        call = TriageCall(c["source"], c["window"], c["rule"], c["board"], None, c["cells"])
        try:
            a = triage.ask(call, built["jpeg"])
            u = a["usage"]
            a.update({"id": c["id"], "group": c["group"], "expected": c["expected"],
                      "correct": a["verdict"] == c["expected"] or a["verdict"] in c.get("acceptable", []), "usd": round(real_cost(u, args.model, args.period), 6),
                      "tokens": {"input": u.get("prompt_token_count"), "thinking": u.get("thoughts_token_count"),
                                 "output": u.get("candidates_token_count")}})
            results.append(a)
            failures = 0
            print(f"  {c['id']} {a['verdict']:<12} expected {c['expected']:<12} {'ok' if a['correct'] else 'WRONG'}"
                  f" | {a['latency_ms']} ms {a['usd']:.5f} USD | {a['reason']}", flush=True)
        except Exception as exc:
            failures += 1
            results.append({"id": c["id"], "error": type(exc).__name__, "http_status": getattr(exc, "code", None)})
            print(f"  {c['id']} failed: {type(exc).__name__}", flush=True)
            if failures == 2:
                print("Two consecutive failures: stopping.")
                break
    done = [r for r in results if "error" not in r]
    groups = sorted({c["group"] for c in spec})
    summary = {"date": datetime.datetime.now().isoformat(timespec="seconds"), "model": args.model,
               "prices": args.period, "max_cost_usd": round(bound, 6), "sent": len(results), "answered": len(done),
               "correct": sum(r["correct"] for r in done),
               "by_group": {g: f"{sum(r['correct'] for r in done if r['group'] == g)}/"
                               f"{sum(1 for r in done if r['group'] == g)}" for g in groups},
               "real_cost_usd": round(sum(r["usd"] for r in done), 6), "calls": results}
    OUT.write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    print(f"\n{summary['correct']}/{len(done)} correct, {summary['real_cost_usd']:.5f} USD -> {OUT}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--model", default=DEFAULT_MODEL, choices=sorted(PRICES))
    ap.add_argument("--period", default="2027" if datetime.date.today().year >= 2027 else "2026", choices=["2026", "2027"])
    args = ap.parse_args()
    prepare() if args.prepare else send(args)


if __name__ == "__main__":
    main()
