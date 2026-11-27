"""Per-call trace (brief step 0). Derives one record per model call from a saved analysis.json; no model call.

    python -m security_augmented.call_trace RUN_DIR            # writes RUN_DIR/calls.json (schema docs/trace_schema.json)

Every record says which of its fields are measured (recorded by the run), derived (computed here from measured
fields, e.g. dollars from tokens) or not_recorded (the run predates the field, or the provider never reports it).
Runs made before the 2026-11-27 instrumentation have no wall-clock times, request sizes or host record.
"""
from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path

SCHEMA_VERSION = 1
# Parameters the code never sets: the provider applies its defaults, which the response does not report.
GENERATION_NOT_SET = {"temperature": None, "top_p": None, "top_k": None, "media_resolution": None}
# Prices: experiments/kpi/rules.json (stated by the project owner on 2026-11-24; not a provider invoice).
PRICES = {"gemini-3.6-flash": {"launch": (0.75, 3.75), "standard": (1.5, 7.5)}}


def host_info():
    def first(path, key):
        try:
            return next((line.split(":", 1)[1].strip() for line in open(path) if line.startswith(key)), None)
        except OSError:
            return None

    mem = first("/proc/meminfo", "MemTotal")
    return {"cpu": first("/proc/cpuinfo", "model name") or platform.processor() or None,
            "logical_cpus": os.cpu_count(), "ram_gib": int(mem.split()[0]) // 1024 // 1024 if mem else None,
            "os": platform.platform(), "python": platform.python_version(), "gpu": None}


def run_instrumentation(started_unix_ms, finished_unix_ms):
    return {"schema": "docs/trace_schema.json", "version": SCHEMA_VERSION, "host": host_info(),
            "run_started_unix_ms": started_unix_ms, "alerts_emitted_unix_ms": finished_unix_ms,
            "alert_emission": "batch: every alert is emitted when the analysis returns",
            "generation_not_set": GENERATION_NOT_SET}


def _usage(u):
    u = dict(u or {})
    keys = ("prompt_token_count", "candidates_token_count", "thoughts_token_count", "total_token_count")
    return {k.removesuffix("_token_count"): u.get(k) for k in keys} if u else None


def _cost(model, usage):
    price = PRICES.get(model)
    if price is None or usage is None:
        return None
    i, o = usage["prompt"] or 0, (usage["candidates"] or 0) + (usage["thoughts"] or 0)
    return {tier: round((i * p[0] + o * p[1]) / 1e6, 6) for tier, p in price.items()}


def _settings(inference):
    return dict(inference.get("settings") or [])


def calls(result, run_id=None):
    an = result["analysis"]
    out = []
    media = list(result.get("media_attempts") or [])
    timed = any("sent_unix_ms" in m for m in media)
    media_calls = [e for e in an["evidence"] if e.get("inference")]
    # Media HTTP requests are sent one per perception call, in call order (no retry: attempts=1).
    mapped = timed and len(media) == len(media_calls)
    for k, e in enumerate(media_calls):
        inf, ins = e["inference"], e["inspection"]
        usage = _usage(inf.get("usage"))
        settings = _settings(inf)
        w, h = (ins.get("frame_size") or [None, None])[:2]
        frames = [{"frame_id": f["id"], "display_index": f["display_index"], "pts": f["pts"],
                   "source_time_us": f["source_time_us"], "rgb24_sha256": f["rgb24_sha256"]}
                  for f in ins.get("frames") or []]
        attempt = media[k] if mapped else {}
        out.append({
            "run_id": run_id, "call_index": len(out), "kind": f"perception_{e['phase']}",
            "model": {"requested": inf["model_id"], "returned_version": inf.get("model_version")},
            "prompt_version": inf.get("prompt_version"),
            "generation": {"thinking_level": settings.get("thinking_level"),
                           "max_output_tokens": settings.get("max_output_tokens"), **GENERATION_NOT_SET},
            "input": {"interval_us": [e["interval"]["start_us"], e["interval"]["end_us"]],
                      "image_count": len(frames), "image_size": [w, h], "images": frames,
                      "visual_history": "none: one user turn holding only this call's frames",
                      "request_bytes": attempt.get("request_bytes")},
            "usage": usage, "cost_usd": _cost(inf["model_id"], usage),
            "timing": {"elapsed_ms": inf.get("elapsed_ms"), "sent_unix_ms": attempt.get("sent_unix_ms"),
                       "received_unix_ms": attempt.get("received_unix_ms")},
            "transport": {"attempts": 1 if mapped or not media else None,
                          "http_status": [attempt.get("http_status")] if mapped else None, "retries": 0},
            "status": e["status"],
            "provenance": {"measured": ["model", "generation.thinking_level", "generation.max_output_tokens",
                                        "input.images", "usage", "timing.elapsed_ms"]
                           + (["timing.sent_unix_ms", "timing.received_unix_ms", "input.request_bytes",
                               "transport"] if mapped else []),
                           "derived": ["cost_usd"],
                           "not_recorded": ["generation.temperature", "generation.top_p", "generation.top_k",
                                            "generation.media_resolution"]
                           + ([] if mapped else ["timing.sent_unix_ms", "timing.received_unix_ms",
                                                 "input.request_bytes"])},
        })
    for c in result.get("role_calls") or []:
        usage = _usage(c.get("usage"))
        attempts = c.get("transport_attempts") or []
        has_clock = "started_unix_ms" in c
        out.append({
            "run_id": run_id, "call_index": len(out), "kind": f"role_{c['role']}",
            "model": {"requested": c["model"], "returned_version": c.get("model_version")},
            "prompt_version": None,
            "generation": {"thinking_level": c.get("thinking_level"), "max_output_tokens": c.get("max_output_tokens"),
                           **GENERATION_NOT_SET},
            "input": {"interval_us": None, "image_count": 0, "image_size": None, "images": [],
                      "visual_history": "none: text context only; images reach a role only through Perception",
                      "request_bytes": attempts[-1].get("request_bytes") if attempts else None},
            "usage": usage, "cost_usd": _cost(c["model"], usage),
            "timing": {"elapsed_ms": c.get("elapsed_ms"), "sent_unix_ms": c.get("started_unix_ms"),
                       "received_unix_ms": attempts[-1].get("received_unix_ms") if attempts else None},
            "transport": {"attempts": len(attempts), "http_status": [a.get("http_status") for a in attempts],
                          "retries": max(0, len(attempts) - 1)},
            "status": c.get("status"),
            "provenance": {"measured": ["model", "generation.thinking_level", "generation.max_output_tokens",
                                        "usage", "timing.elapsed_ms", "transport"]
                           + (["timing.sent_unix_ms", "timing.received_unix_ms", "input.request_bytes"] if has_clock else []),
                           "derived": ["cost_usd"],
                           "not_recorded": ["generation.temperature", "generation.top_p", "generation.top_k",
                                            "generation.media_resolution", "prompt_version"]
                           + ([] if has_clock else ["timing.sent_unix_ms", "timing.received_unix_ms",
                                                    "input.request_bytes"])},
        })
    for incident in an.get("floor_incidents") or []:
        inf = (incident.get("assessment") or {}).get("inference")
        if not inf:
            continue
        usage = _usage(inf.get("usage"))
        out.append({
            "run_id": run_id, "call_index": len(out), "kind": "floor_assessment",
            "model": {"requested": inf.get("model_id") or inf.get("model"), "returned_version": inf.get("model_version")},
            "prompt_version": inf.get("prompt_version"),
            "generation": {"thinking_level": inf.get("thinking_level"), "max_output_tokens": None, **GENERATION_NOT_SET},
            "input": {"interval_us": None, "image_count": 0, "image_size": None, "images": [],
                      "visual_history": "none: text only", "request_bytes": None},
            "usage": usage, "cost_usd": _cost(inf.get("model_id") or inf.get("model"), usage),
            "timing": {"elapsed_ms": inf.get("latency_ms"), "sent_unix_ms": None, "received_unix_ms": None},
            "transport": {"attempts": None, "http_status": None, "retries": None},
            "status": incident["assessment"].get("status"),
            "provenance": {"measured": ["usage", "timing.elapsed_ms"], "derived": ["cost_usd"],
                           "not_recorded": ["timing.sent_unix_ms", "timing.received_unix_ms", "transport",
                                            "generation.max_output_tokens", "generation.temperature",
                                            "generation.media_resolution"]},
        })
    return out


def trace(result, run_id=None):
    inst = result.get("instrumentation") or {}
    review = result["analysis"].get("review") or {}
    alerts = [*review.get("floor_alerts", []), *review.get("alerts", [])]
    return {
        "schema_version": SCHEMA_VERSION, "run_id": run_id,
        "host": inst.get("host"), "run_started_unix_ms": inst.get("run_started_unix_ms"),
        "alerts": [{"category": a.get("category"), "status": a.get("status"),
                    "video_interval_us": [a["interval"]["start_us"], a["interval"]["end_us"]],
                    "emitted_unix_ms": inst.get("alerts_emitted_unix_ms")} for a in alerts],
        "calls": calls(result, run_id),
        "not_recorded": [] if inst else ["host", "run_started_unix_ms", "alerts.emitted_unix_ms"],
    }


def main(argv=None):
    run_dir = Path((argv or sys.argv[1:])[0])
    result = json.loads((run_dir / "run/analysis.json" if (run_dir / "run").is_dir()
                         else run_dir / "analysis.json").read_text())
    out = trace(result, run_dir.name)
    (run_dir / "calls.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"{len(out['calls'])} calls -> {run_dir / 'calls.json'}")


if __name__ == "__main__":
    main()
