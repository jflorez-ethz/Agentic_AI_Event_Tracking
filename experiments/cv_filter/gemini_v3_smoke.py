"""Smoke test of question v3 (ARCHITECTURE.md 4.3): at most 5 boards built by the real hybrid path (chain.run with
hybrid=True, hybrid.plan), each sent once with its composed question and its own answer schema. The expected answer of
every case is written in gemini_v3_smoke_cases.json BEFORE anything is sent, by looking at the board.

    .venv/bin/python experiments/cv_filter/gemini_v3_smoke.py --prepare
        builds the 5 boards locally (data/gemini_batches/v3_smoke/, gitignored) and writes the cases file with each
        board's SHA-256, its question, permitted verdicts and regions; existing expectations are kept when the board
        and the question are unchanged; sends nothing
    .venv/bin/python experiments/cv_filter/gemini_v3_smoke.py --dry-run
        the whole sending path with a FAKE client (empty findings): checks the boards and expectations, validates the
        fake answers; sends nothing, writes nothing
    GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_v3_smoke.py [--model ...] [--period ...]
        checks each board is byte-identical to the one the expectation was written for and that its question is
        unchanged, prints the list and the maximum cost, waits for 'send' typed at an interactive terminal, sends each
        board once, checks each answer against its schema (a list of 0 to 3 findings; INTRUSION only when the question
        has an R1 clause; regions among the zooms present and V), compares with the expected answer, records answers,
        tokens, real cost and latency in gemini_v3_smoke.json, and stops.

Cases, all through the real hybrid path (Z1-Z3 zooms, question v3), never centred by hand:
  intrusion     G509 window 18, demo zone (NOT VALIDATED), R1 checked by RF-DETR Nano: the man on the stairs
  gym_person    G299, the first window with a "person still" candidate (R2 routed by RF-DETR Nano)
  normal        G301 window 17, a V3 window with a vehicle on the road
  fall          Rest_FallOnFloor (CAVIAR), the first window sent that ends after the fall (26.44 s)
  fight         Fight_OneManDown (CAVIAR), the first window sent that ends after the middle of the XML "fighting"
                group (7.68-14.72 s, middle 11.2 s): the window 0-10 s shows the fight at its last instant only (S18)
MEVA development cameras (CC BY 4.0) and CAVIAR clips already used in development; no CHAD image.

Correct answer: every required (verdict, regions) is found (regions: a list of acceptable regions, or null for any),
and every other finding's verdict is among the case's acceptable verdicts.
"""
import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.hybrid import (MAX_FINDINGS, HybridCall, HybridGemini, answer_schema,  # noqa: E402
                                       parse_answer)
from security_augmented.triage_gemini import DEFAULT_MODEL, IMAGE_TOKENS, PRICES, real_cost  # noqa: E402

BOARDS = ROOT / "data/gemini_batches/v3_smoke"
CASES = HERE / "gemini_v3_smoke_cases.json"
OUT = HERE / "gemini_v3_smoke.json"
SESSION = "v3-smoke"
MAX_CASES = 5
MAX_OUTPUT_TOKENS = 1024


def sha(data) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


# ---------- building the boards (local only) ----------

def meva_call(cam, demo, r1_confirm, pick, t1=300):
    import arch_chain as ac
    from security_augmented.chain import ChainConfig, run
    from security_augmented.hybrid import plan
    assert cam not in ac.TEST_CAMERAS
    _, frames, frame_at, size, zone, clock = ac.clip_inputs(cam, 0, t1, demo_zone=demo)
    cfg = ChainConfig(camera=cam, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size,
                      r1_confirm=r1_confirm, hybrid=True)
    res, boards = run(frames, t1 * US, frame_at, cfg)
    call = pick(plan(res, SESSION))
    return call, boards[call.board]


def caviar_call(video, t_event):
    import cv2

    import arch_chain as ac
    import caviar_reach as cr
    from security_augmented.chain import ChainConfig, run
    from security_augmented.hybrid import plan
    frames, size = cr.decode(ROOT / "data/raw" / video)
    W, H = size
    grey = [(k * 200_000, cv2.resize(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), (384, round(H * 384 / W / 2) * 2),
                                     interpolation=cv2.INTER_AREA)) for k, f in enumerate(frames)]

    def frame_at(t_us):
        return frames[min(len(frames) - 1, max(0, round(t_us / 200_000)))]
    cfg = ChainConfig(camera=Path(video).stem, filter=ac.V3, source_size=size, hybrid=True)
    res, boards = run(grey, len(frames) * 200_000, frame_at, cfg)
    calls = [c for c in plan(res, SESSION) if c.end_us > t_event * US]
    call = min(calls, key=lambda c: c.window)  # the first window sent that ends after the event
    return call, boards[call.board]


def build():
    specs = [
        ("intrusion", "G509", lambda: meva_call("G509", True, True, lambda cs: next(c for c in cs if c.window == 18))),
        ("gym_person", "G299", lambda: meva_call("G299", False, False,
                                                 lambda cs: next(c for c in cs if "person" in c.reasons))),
        ("normal", "G301", lambda: meva_call("G301", False, False, lambda cs: next(c for c in cs if c.window == 17))),
        ("fall", "Rest_FallOnFloor.mpg", lambda: caviar_call("Rest_FallOnFloor.mpg", 26.44)),
        ("fight", "Fight_OneManDown.mpg", lambda: caviar_call("Fight_OneManDown.mpg", 11.2)),
    ]
    out = []
    for i, (group, source, make) in enumerate(specs, 1):
        call, jpeg = make()
        cid = f"V{i:02d}"
        out.append({"id": cid, "group": group, "source": source, "window": call.window,
                    "time_s": [call.start_us / US, call.end_us / US], "reasons": call.reasons,
                    "board": f"{cid}_{group}_{Path(source).stem}_w{call.window}.jpg", "board_sha256": sha(jpeg),
                    "question": call.question, "question_sha256": sha(call.question), "verdicts": call.verdicts,
                    "regions": call.regions, "zooms": call.zooms,
                    "pieces": [{k: p[k] for k in ("role", "cells", "rejected", "zooms")} for p in call.pieces],
                    "jpeg": jpeg})
        print(cid, group, source, "window", call.window, call.reasons, [(z["name"], z["roles"]) for z in call.zooms],
              flush=True)
    return out


def prepare():
    cases = build()
    BOARDS.mkdir(parents=True, exist_ok=True)
    old = {(c["board_sha256"], c["question_sha256"]): c for c in json.loads(CASES.read_text())["cases"]} \
        if CASES.exists() else {}
    rows = []
    for c in cases:
        (BOARDS / c["board"]).write_bytes(c.pop("jpeg"))
        keep = old.get((c["board_sha256"], c["question_sha256"]), {})
        rows.append(c | {"seen": keep.get("seen", ""), "required": keep.get("required"),
                         "acceptable": keep.get("acceptable", [])})
    CASES.write_text(json.dumps({"written": "expected answers are written by looking at each board before any call",
                                 "boards": str(BOARDS.relative_to(ROOT)), "question_version": "v3",
                                 "correct_when": "every required (verdict, regions) found (regions null: any), and "
                                                 "every other finding's verdict among 'acceptable'",
                                 "cases": rows}, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(rows)} cases -> {CASES}, boards in {BOARDS}")


# ---------- checking an answer ----------

def call_of(c) -> HybridCall:
    return HybridCall(key=f"{c['source']}|{SESSION}|{c['window']}|v3", camera=c["source"], session=SESSION,
                      window=c["window"], start_us=int(c["time_s"][0] * US), end_us=int(c["time_s"][1] * US),
                      ready_us=int(c["time_s"][1] * US), reasons=c["reasons"], board=c["board"], zooms=c["zooms"],
                      pieces=c["pieces"], question=c["question"], verdicts=c["verdicts"], regions=c["regions"])


def check_schema(text: str, c: dict) -> tuple[list | None, list]:
    """(findings or None, problems): parse_answer's strict check, plus the two rules stated separately: at most 3
    findings, INTRUSION only when the question carries an R1 clause."""
    problems = []
    try:
        raw = json.loads(text)
        n = len(raw.get("findings", [])) if isinstance(raw, dict) else None
        if n is not None and n > MAX_FINDINGS:
            problems.append(f"{n} findings, more than {MAX_FINDINGS}")
        has_r1 = "FORBIDDEN ZONE" in c["question"]
        if isinstance(raw, dict) and any(isinstance(f, dict) and f.get("verdict") == "INTRUSION"
                                         for f in raw.get("findings", [])) and not has_r1:
            problems.append("INTRUSION without an R1 clause")
    except json.JSONDecodeError as exc:
        return None, [f"not JSON: {exc}"]
    try:
        findings = parse_answer(text, call_of(c))
    except ValueError as exc:
        return None, problems + [str(exc)[:200]]
    return findings, problems


def correct(findings, c) -> bool:
    got = {(f["verdict"], f["region"]) for f in findings}
    for verdict, region in (tuple(r) for r in c["required"]):
        ok_regions = None if region is None else [region] if isinstance(region, str) else list(region)
        if not any(v == verdict and (ok_regions is None or g in ok_regions) for v, g in got):
            return False
    required = {v for v, _ in c["required"]}
    return all(v in required or v in c["acceptable"] for v, _ in got)


def max_cost(cases, model, period) -> float:
    """Output at its cap, input at twice the estimate (image 1,120 tokens + about 4 characters per text token)."""
    pi, po = PRICES[model][period]
    return sum((2 * (IMAGE_TOKENS + len(c["question"]) // 4 + 1) * pi + MAX_OUTPUT_TOKENS * po) / 1e6 for c in cases)


# ---------- sending ----------

def load_checked():
    spec = json.loads(CASES.read_text())["cases"]
    if len(spec) > MAX_CASES:
        raise SystemExit(f"{len(spec)} cases: at most {MAX_CASES}.")
    jpegs = []
    for c in spec:
        path = BOARDS / c["board"]
        if not path.exists():
            raise SystemExit(f"{path} missing: run --prepare, then review the expectations.")
        jpeg = path.read_bytes()
        if sha(jpeg) != c["board_sha256"]:
            raise SystemExit(f"{path} differs from the board the expectation was written for: --prepare and review.")
        if sha(c["question"]) != c["question_sha256"]:
            raise SystemExit(f"{c['id']}: the question changed since the expectation was written.")
        if c["question"].count("FORBIDDEN ZONE") != sum("R1" in z["roles"] for z in c["zooms"]):
            raise SystemExit(f"{c['id']}: R1 clauses and R1 zooms disagree.")
        jpegs.append(jpeg)
    missing = [c["id"] for c in spec if c.get("required") is None or not c.get("seen")]
    if missing:
        raise SystemExit(f"No expected answer for {missing}: write them before sending.")
    return spec, jpegs


def fake_client():
    from types import SimpleNamespace
    text = json.dumps({"findings": [], "summary": "fake"})
    return SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: SimpleNamespace(
        text=text, usage_metadata=None, model_version="fake")))


def send(args):
    spec, jpegs = load_checked()
    print(f"{len(spec)} boards (in {BOARDS}), question v3:")
    for c in spec:
        need = " + ".join(f"{v}@{'/'.join(r) if isinstance(r, list) else r or 'any'}"
                          for v, r in c["required"]) or "no finding"
        print(f"  {c['id']} {c['group']:<11} {c['source']:<22} w{c['window']:<3} {'+'.join(c['reasons']):<10} "
              f"zooms {[z['name'] + ':' + '/'.join(z['roles'] or ['V3']) for z in c['zooms']]} expected {need}")
    bound = max_cost(spec, args.model, args.period)
    print(f"\nModel {args.model}, prices {args.period}: maximum {bound:.4f} USD "
          f"(output at {MAX_OUTPUT_TOKENS} tokens, input at twice the estimate)")
    if args.dry_run:
        gem = HybridGemini(fake_client(), model=args.model)
        print("DRY RUN: fake client, nothing is sent.")
    else:
        if not sys.stdin.isatty() or input(f"Send {len(spec)} boards? Type 'send' to continue: ").strip() != "send":
            print("Nothing sent.")
            return
        gem = HybridGemini.from_env(authorized=True, model=args.model)
    results = []
    for c, jpeg in zip(spec, jpegs):
        row = {"id": c["id"], "group": c["group"], "source": c["source"], "window": c["window"],
               "required": c["required"], "acceptable": c["acceptable"]}
        try:
            a = gem.ask(call_of(c), jpeg)
        except Exception as exc:
            row.update({"error": str(exc)})
            results.append(row)
            print(f"  {c['id']} failed: {exc}", flush=True)
            continue
        findings, problems = check_schema(a["text"], c)
        u = a["usage"]
        row.update({"text": a["text"], "findings": findings, "schema_ok": findings is not None and not problems,
                    "schema_problems": problems, "correct": findings is not None and correct(findings, c),
                    "latency_ms": a["latency_ms"], "model": args.model, "model_version": a.get("model_version"),
                    "usage": u, "usd": round(real_cost(u, args.model, args.period), 6),
                    "tokens": {"input": u.get("prompt_token_count"), "thinking": u.get("thoughts_token_count"),
                               "output": u.get("candidates_token_count")}})
        results.append(row)
        got = ", ".join(f"{f['verdict']}@{f['region']}" for f in findings or []) or "none"
        print(f"  {c['id']} {got:<30} schema {'ok' if row['schema_ok'] else 'BAD ' + str(problems)} "
              f"{'correct' if row['correct'] else 'WRONG'} | {a['latency_ms']} ms {row['usd']:.5f} USD", flush=True)
    done = [r for r in results if "error" not in r]
    summary = {"date": datetime.datetime.now().isoformat(timespec="seconds"), "model": args.model,
               "prices": args.period, "question_version": "v3", "max_cost_usd": round(bound, 6),
               "sent": len(results), "answered": len(done), "schema_ok": sum(r["schema_ok"] for r in done),
               "correct": sum(r["correct"] for r in done), "real_cost_usd": round(sum(r["usd"] for r in done), 6),
               "mean_latency_ms": round(sum(r["latency_ms"] for r in done) / len(done)) if done else None,
               "calls": results}
    print(f"\nschema ok {summary['schema_ok']}/{len(done)}, correct {summary['correct']}/{len(done)}, "
          f"{summary['real_cost_usd']:.5f} USD")
    if args.dry_run:
        print("DRY RUN: nothing written.")
        return summary
    OUT.write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    print(f"-> {OUT}")
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="fake client: nothing is sent or written")
    ap.add_argument("--model", default=DEFAULT_MODEL, choices=sorted(PRICES))
    ap.add_argument("--period", default="2027" if datetime.date.today().year >= 2027 else "2026",
                    choices=["2026", "2027"])
    args = ap.parse_args()
    prepare() if args.prepare else send(args)


if __name__ == "__main__":
    main()
