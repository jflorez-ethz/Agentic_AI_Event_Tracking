"""How many Gemini calls the demo path would make, and at what cost, on G509 and G301 (20 min each, MEVA development
cameras). Nothing is sent: the chain runs locally (boards not composed), triage_gemini.plan_calls counts the calls.

    .venv/bin/python experiments/cv_filter/i9_gemini_calls.py                       # G509, G301 -> i9_gemini_calls.json
    .venv/bin/python experiments/cv_filter/i9_gemini_calls.py G299 G341             # -> i9_gemini_calls_G299-G341.json
    .venv/bin/python experiments/cv_filter/i9_gemini_calls.py --r2-confirm G509 G301 G299 G341
        # R2 candidates also need a person found by RF-DETR Nano -> i9_gemini_calls_r2confirm_<cameras>.json

Cost per hour is given two ways: the estimate (60 / 400 / 1,024 billed output tokens per call) and, when
gemini_first_calls.json exists, the real mean tokens per call of the first batch (input, thinking, output) at each
model's prices (Flash-Lite with Flash's measured tokens: an assumption, its thinking may differ).

Two configurations per camera: the committed zones (no forbidden zone: R1 never fires) and the demo zones
(zones/<camera>_demo.json, NOT VALIDATED), when the camera has one. R1 confirmation by RF-DETR Nano is on in both, as
the demo path requires.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))
import arch_chain as ac  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.triage_gemini import DEFAULT_MODEL, PRICES, estimate_cost, plan_calls  # noqa: E402

CAMERAS, T0, T1 = ["G509", "G301"], 0, 1200
OUTPUT_TOKENS = {"answer only (~60 tokens, no thinking)": 60, "LOW thinking, typical guess (~400 tokens)": 400,
                 "cap (max_output_tokens = 1024)": 1024}


def measured_tokens():
    f = HERE / "gemini_first_calls.json"
    if not f.exists():
        return None
    calls = [c for c in json.loads(f.read_text())["calls"] if "tokens" in c]
    n = len(calls)
    return {"calls": n, "model": json.loads(f.read_text())["model"],
            **{k: round(sum(c["tokens"][k] or 0 for c in calls) / n, 1) for k in ("input", "thinking", "output")}}


def measured_cost_per_hour(calls_per_hour, tokens):
    out = {}
    for m, periods in PRICES.items():
        out[m] = {p: round(calls_per_hour * (tokens["input"] * pi + (tokens["thinking"] + tokens["output"]) * po) / 1e6, 4)
                  for p, (pi, po) in periods.items()}
    return out


def main(cameras=None, r2_confirm=False):
    cameras = cameras or CAMERAS
    tokens = measured_tokens()
    assert not set(cameras) & ac.TEST_CAMERAS, "development cameras only"
    out = {"window_s": [T0, T1], "r1_confirm": "RF-DETR Nano", "r2_confirm": "RF-DETR Nano" if r2_confirm else "off",
           "model_default": DEFAULT_MODEL, "measured_tokens_per_call": tokens, "cameras": {}}
    for cam in cameras:
        out["cameras"][cam] = {}
        has_demo = (HERE / "zones" / f"{cam}_demo.json").exists()
        for demo in ((False, True) if has_demo else (False,)):
            entry, frames, frame_at, size, zone, clock = ac.clip_inputs(cam, T0, T1, demo_zone=demo)
            cfg = ChainConfig(camera=cam, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size,
                              r1_confirm=True, r2_confirm=r2_confirm, compose_boards=False)
            res, _ = run(frames, (T1 - T0) * US, frame_at, cfg)
            calls = plan_calls(res)
            hours = (T1 - T0) / 3600
            n_r1, n_r2 = sum(c.rule == "R1" for c in calls), sum(c.rule == "R2" for c in calls)
            costs = {m: {p: {k: round(estimate_cost(len(calls) / hours, m, p, output_tokens=v), 4)
                             for k, v in OUTPUT_TOKENS.items()} for p in PRICES[m]} for m in PRICES}
            key = "demo_zone" if demo else "committed"
            out["cameras"][cam][key] = {
                "windows": res["windows"], "windows_sent": len(res["windows_sent"]),
                "r1_incidents_confirmed": n_r1, "r1_rejected_pieces": len([r for r in res["rejected"] if r["rule"] == "R1"]),
                "r2_windows": n_r2, "n_calls": len(calls), "calls_per_hour": round(len(calls) / hours, 1),
                "calls": [{"window": c.window, "rule": c.rule, "cells": c.cells, "incident": c.incident} for c in calls],
                "usd_per_hour": costs,
                "usd_per_hour_measured_tokens": measured_cost_per_hour(len(calls) / hours, tokens) if tokens else None}
            print(cam, key, "| sent", len(res["windows_sent"]), "| calls", len(calls), f"(R1 {n_r1}, R2 {n_r2})",
                  "| per hour", round(len(calls) / hours, 1), flush=True)
    name = ("i9_gemini_calls" + ("_r2confirm" if r2_confirm else "") +
            ("" if cameras == CAMERAS and not r2_confirm else f"_{'-'.join(cameras)}") + ".json")
    (HERE / name).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args or None, r2_confirm="--r2-confirm" in sys.argv[1:])
