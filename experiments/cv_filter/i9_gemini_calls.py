"""How many Gemini calls the demo path would make, and at what cost, on G509 and G301 (20 min each, MEVA development
cameras). Nothing is sent: the chain runs locally (boards not composed), triage_gemini.plan_calls counts the calls.

    .venv/bin/python experiments/cv_filter/i9_gemini_calls.py                       # G509, G301 -> i9_gemini_calls.json
    .venv/bin/python experiments/cv_filter/i9_gemini_calls.py G299 G341             # -> i9_gemini_calls_G299-G341.json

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


def main(cameras=None):
    cameras = cameras or CAMERAS
    assert not set(cameras) & ac.TEST_CAMERAS, "development cameras only"
    out = {"window_s": [T0, T1], "r1_confirm": "RF-DETR Nano", "model_default": DEFAULT_MODEL, "cameras": {}}
    for cam in cameras:
        out["cameras"][cam] = {}
        has_demo = (HERE / "zones" / f"{cam}_demo.json").exists()
        for demo in ((False, True) if has_demo else (False,)):
            entry, frames, frame_at, size, zone, clock = ac.clip_inputs(cam, T0, T1, demo_zone=demo)
            cfg = ChainConfig(camera=cam, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size,
                              r1_confirm=True, compose_boards=False)
            res, _ = run(frames, (T1 - T0) * US, frame_at, cfg)
            calls = plan_calls(res)
            hours = (T1 - T0) / 3600
            n_r1, n_r2 = sum(c.rule == "R1" for c in calls), sum(c.rule == "R2" for c in calls)
            costs = {m: {p: {k: round(estimate_cost(len(calls) / hours, m, p, output_tokens=v), 4)
                             for k, v in OUTPUT_TOKENS.items()} for p in PRICES[m]} for m in PRICES}
            key = "demo_zone" if demo else "committed"
            out["cameras"][cam][key] = {
                "windows": res["windows"], "windows_sent": len(res["windows_sent"]),
                "r1_incidents_confirmed": n_r1, "r1_rejected_pieces": len(res["r1_rejected"]),
                "r2_windows": n_r2, "n_calls": len(calls), "calls_per_hour": round(len(calls) / hours, 1),
                "calls": [{"window": c.window, "rule": c.rule, "cells": c.cells, "incident": c.incident} for c in calls],
                "usd_per_hour": costs}
            print(cam, key, "| sent", len(res["windows_sent"]), "| calls", len(calls), f"(R1 {n_r1}, R2 {n_r2})",
                  "| per hour", round(len(calls) / hours, 1), flush=True)
    name = "i9_gemini_calls.json" if cameras == CAMERAS else f"i9_gemini_calls_{'-'.join(cameras)}.json"
    (HERE / name).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:] or None)
