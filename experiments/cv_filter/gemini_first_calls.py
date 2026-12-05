"""First real Gemini calls of the demo path: at most 10 candidate boards from G509 and G301 (MEVA development cameras,
CC BY 4.0). To be run by the project owner with their own key; it asks before sending anything.

    GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_first_calls.py [--model gemini-3.6-flash]
        [--period 2026|2027] [--max-calls 10] [--minutes 20]

What it does, in order:
  1. Runs the model-free chain locally on the first `--minutes` of G509 and G301, with their demo zones
     (zones/<camera>_demo.json, NOT VALIDATED) and R1 confirmation by RF-DETR Nano; composes the boards.
  2. Plans the calls (triage_gemini.plan_calls: R1 incidents confirmed by the detector, windows with R2 candidates)
     and keeps at most --max-calls, never more than 10 (R1 first, then R2, alternating cameras).
  3. Writes those boards to data/meva/gemini_first_calls/ (local) and prints the list and the maximum cost (output
     at its 1,024-token cap, input at twice the estimate).
  4. Asks for confirmation: nothing is sent unless 'send' is typed at an interactive terminal.
  5. Sends the boards one by one (triage_gemini.GeminiTriage, explicit authorization), records per call the answer,
     the input, thinking and output tokens, the real cost from the reported tokens, and the response time; stops after
     two consecutive failures. Results go to experiments/cv_filter/gemini_first_calls.json. Then it stops.
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import arch_chain as ac  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.triage_gemini import (DEFAULT_MODEL, PRICES, GeminiTriage, estimate_cost, max_cost,  # noqa: E402
                                               plan_calls, real_cost, select_calls)

CAMERAS = ["G509", "G301"]
BOARD_DIR = ac.mc.meva_run.MEVA / "gemini_first_calls"
OUT = HERE / "gemini_first_calls.json"


def prepare(minutes):
    calls, boards = {}, {}
    for cam in CAMERAS:
        entry, frames, frame_at, size, zone, clock = ac.clip_inputs(cam, 0, 60 * minutes, demo_zone=True)
        cfg = ChainConfig(camera=cam, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size, r1_confirm=True)
        res, b = run(frames, 60 * minutes * US, frame_at, cfg)
        calls[cam] = plan_calls(res)
        boards.update(b)
        print(f"{cam}: {len(res['windows_sent'])} sent windows, {len(calls[cam])} candidate calls", flush=True)
    return calls, boards


def confirm(n, model, bound):
    if not sys.stdin.isatty():
        print("Not an interactive terminal: nothing sent.")
        return False
    reply = input(f"Send {n} boards to {model}? Maximum cost {bound:.4f} USD. Type 'send' to continue: ")
    return reply.strip() == "send"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=DEFAULT_MODEL, choices=sorted(PRICES))
    ap.add_argument("--period", default="2027" if datetime.date.today().year >= 2027 else "2026", choices=["2026", "2027"])
    ap.add_argument("--max-calls", type=int, default=10)
    ap.add_argument("--minutes", type=int, default=20)
    args = ap.parse_args()
    if not 1 <= args.max_calls <= 10:
        raise SystemExit("--max-calls must be between 1 and 10")

    calls_by_cam, boards = prepare(args.minutes)
    picked = select_calls(calls_by_cam, args.max_calls)
    if not picked:
        raise SystemExit("No candidate board: nothing to send.")
    BOARD_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\n{len(picked)} boards selected (copies in {BOARD_DIR}):")
    for i, c in enumerate(picked, 1):
        path = BOARD_DIR / f"{i:02d}_{c.camera}_w{c.window}_{c.rule}.jpg"
        path.write_bytes(boards[c.board])
        print(f"  {i:2d}. {c.camera} window {c.window} ({c.window * 10}-{c.window * 10 + 10} s) {c.rule}"
              f"{' ' + c.incident if c.incident else ''} cells {c.cells} | {path.name}, {len(boards[c.board]) // 1024} KB")
    bound = max_cost(len(picked), args.model, args.period)
    typical = estimate_cost(len(picked), args.model, args.period, output_tokens=400)
    print(f"\nModel {args.model}, prices {args.period}: maximum {bound:.4f} USD, typical estimate {typical:.4f} USD")

    if not confirm(len(picked), args.model, bound):
        print("Nothing sent.")
        return
    triage = GeminiTriage.from_env(authorized=True, model=args.model)
    results, failures = [], 0
    for i, c in enumerate(picked, 1):
        try:
            a = triage.ask(c, boards[c.board])
            u = a["usage"]
            a["usd"] = round(real_cost(u, args.model, args.period), 6)
            a["tokens"] = {"input": u.get("prompt_token_count"), "thinking": u.get("thoughts_token_count"),
                           "output": u.get("candidates_token_count")}
            results.append({"n": i, "board": f"{i:02d}_{c.camera}_w{c.window}_{c.rule}.jpg", **a})
            failures = 0
            print(f"  {i:2d}. {a['verdict']} ({a['region']}) {a['latency_ms']} ms, {a['tokens']}, {a['usd']:.5f} USD"
                  f" | {a['reason']}", flush=True)
        except Exception as exc:  # the error type only: no response body, no key
            failures += 1
            results.append({"n": i, "camera": c.camera, "window": c.window, "rule": c.rule,
                            "error": type(exc).__name__, "http_status": getattr(exc, "code", None)})
            print(f"  {i:2d}. failed: {type(exc).__name__}", flush=True)
            if failures == 2:
                print("Two consecutive failures: stopping.")
                break
    done = [r for r in results if "error" not in r]
    summary = {"date": datetime.datetime.now().isoformat(timespec="seconds"), "model": args.model,
               "prices": args.period, "minutes": args.minutes, "max_cost_usd": round(bound, 6),
               "sent": len(results), "answered": len(done),
               "real_cost_usd": round(sum(r["usd"] for r in done), 6),
               "mean_latency_ms": round(sum(r["latency_ms"] for r in done) / len(done)) if done else None,
               "calls": results}
    OUT.write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    print(f"\n{len(done)}/{len(results)} answered, real cost {summary['real_cost_usd']:.5f} USD -> {OUT}")


if __name__ == "__main__":
    main()
