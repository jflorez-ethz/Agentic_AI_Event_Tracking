"""Model-free chain on a few MEVA development clips (ARCHITECTURE.md, step I8, reduced: no budget, no model, no
metrics). Local only; development cameras only, never the test cameras.

    .venv/bin/python experiments/cv_filter/arch_chain.py               # committed configuration
    .venv/bin/python experiments/cv_filter/arch_chain.py --demo-zone   # zones/<camera>_demo.json where it exists
    .venv/bin/python experiments/cv_filter/arch_chain.py --demo-zone --cameras G509 [--r1-confirm]
      --cameras: development cameras to replay (first 5-minute file); --r1-confirm: R1 needs a person found by
      RF-DETR Nano in the forbidden cells (off by default, as in the validated configuration)

Per clip (the first 5-minute file of G301, G341 and G299), the chain runs twice with the committed configuration
(R2 mode from zones/<camera>.json, else triage) and the two runs must match exactly (acceptance test). It runs once
more with R2 forced to 'alert', labelled as a demonstration only: R2 has not been shown to beat chance (R2_PERSON.md).
Boards (MEVA frames, CC BY 4.0) and full results go to data/meva/chain/ (gitignored); a summary without images,
with each board's SHA-256, goes to experiments/cv_filter/arch_chain.json.
"""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import meva_ceiling as mc  # noqa: E402
import meva_tune as mt  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.incidents import load_zone  # noqa: E402

CLIPS = [("G301", 0, 300), ("G341", 0, 300), ("G299", 0, 300)]  # camera, start s, end s (the first 5-minute file)
TEST_CAMERAS = {"G326", "G419", "G421", "G424", "G339"}
V3 = replace(mt.FROZEN, **json.loads((HERE / "meva_threshold_frozen.json").read_text())["params"])
OUT = mc.meva_run.MEVA / "chain"


def clip_inputs(cam, t0, t1, demo_zone=False):
    entry = next(e for e in mc.DEV if e["camera"] == cam)
    z = np.load(mc.meva_run.MEVA / "cache" / f"{cam}.npz")
    W, H = (int(v) for v in z["source_size"])
    times = z["times_us"]
    keep = (times >= t0 * US) & (times < t1 * US)
    frames = [(int(t) - t0 * US, f) for t, f in zip(times[keep], z["frames"][keep])]

    def frame_at(t_us):
        path, _, sec = mc.locate(entry, int(t_us) + t0 * US)
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{sec:.3f}", "-i", str(path), "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.uint8).reshape(H, W, 3)

    zone_file = HERE / "zones" / f"{cam}{'_demo' if demo_zone and (HERE / 'zones' / f'{cam}_demo.json').exists() else ''}.json"
    zone = load_zone(zone_file) if zone_file.exists() else None
    clock = mc.meva_run.sec(entry["start"]) + t0
    return entry, frames, frame_at, (W, H), zone, clock


def chain_once(cam, t0, t1, r2_mode=None, demo_zone=False, r1_confirm=False):
    entry, frames, frame_at, size, zone, clock = clip_inputs(cam, t0, t1, demo_zone)
    cfg = ChainConfig(camera=cam, filter=V3, zone=zone, r2_mode=r2_mode, clock_start_s=clock, source_size=size,
                      r1_confirm=r1_confirm)
    return run(frames, (t1 - t0) * US, frame_at, cfg)


def annotated_in(cam, t0, cells, windows):
    """Annotated MEVA actors (by class) whose box touches the cells during the given windows (clip clock)."""
    import r2_still as r1
    entry = next(e for e in mc.DEV if e["camera"] == cam)
    tracks, _ = mc.load_annotations(entry)
    size = tuple(int(v) for v in np.load(mc.meva_run.MEVA / "cache" / f"{cam}.npz")["source_size"])
    spans = [((t0 + 10 * k) * US, (t0 + 10 * k + 10) * US) for k in windows]
    found = {}
    for tid, tr in tracks.items():
        for f, b in tr["frames"].items():
            t = mc.t_of(tr, f)
            if any(a <= t < z for a, z in spans) and r1.box_cells(b, size) & set(cells):
                found.setdefault(tr["cls"], set()).add(tid[1])
                break
    return {k: len(v) for k, v in sorted(found.items())}


def save(res, boards, name):
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    for f, b in boards.items():
        (d / f).write_bytes(b)
    (d / "chain.json").write_text(json.dumps(res, indent=1) + "\n")


def summary(res):
    return {"r2_mode": res["r2_mode"], "windows": res["windows"],
            "windows_sent": [{k: x[k] for k in ("window", "start_s", "reasons", "active_cells", "board_sha256",
                                                 "fallback_peak_cells")} | {"regions": [r["cell"] for r in x["regions"]]}
                             for x in res["windows_sent"]],
            "incidents": [{"id": i["id"], "cls": i["cls"], "rules": i["rules"], "cells": i["cells"],
                           "opened_s": i["opened_us"] / US, "windows": [e["window"] for e in i["evidence"]],
                           "pre_alert_at_s": None if i["pre_alert_at_us"] is None else i["pre_alert_at_us"] / US,
                           "confirmations": [e["confirmation"] for e in i["evidence"] if "confirmation" in e]}
                          for i in res["incidents"]],
            "triage": [{"window": t["window"], "cells": t["cells"], "rule": t["rule"]} for t in res["triage"]],
            "r1_confirm": res["r1_confirm"],
            "r1_rejected": [{"window": r["window"], "cells": r["cells"], "checked_s": [t / US for t in
                                                                                        r["confirmation"]["checked_us"]]}
                            for r in res["rejected"] if r["rule"] == "R1"]}


def main(demo_zone=False, cameras=None, r1_confirm=False):
    clips = [(c, 0, 300) for c in cameras] if cameras else CLIPS
    assert all(c in {e["camera"] for e in mc.DEV} for c, _, _ in clips), "development cameras only"
    assert not {c for c, _, _ in clips} & TEST_CAMERAS
    tag = ("_demo-zone" if demo_zone else "") + (f"_{'-'.join(cameras)}" if cameras else "") + \
        ("_r1-confirm" if r1_confirm else "")
    out = {"step": "ARCHITECTURE.md I8, reduced (no budget, no model, no metrics)",
           "zones": "zones/<camera>_demo.json where it exists (DEMO, NOT VALIDATED)" if demo_zone else "committed",
           "clips": [], "filter": "V3 frozen (meva_threshold_frozen.json)", "boards": "data/meva/chain/ (local)"}
    out["r1_confirm"] = "RF-DETR Nano, person in the forbidden cells" if r1_confirm else "off"
    for cam, t0, t1 in clips:
        a, boards_a = chain_once(cam, t0, t1, demo_zone=demo_zone, r1_confirm=r1_confirm)
        b, boards_b = chain_once(cam, t0, t1, demo_zone=demo_zone, r1_confirm=r1_confirm)
        identical = a == b and boards_a == boards_b
        save(a, boards_a, f"{cam}_{t0:03d}-{t1:03d}{tag}")
        demo, boards_d = chain_once(cam, t0, t1, r2_mode="alert", demo_zone=demo_zone, r1_confirm=r1_confirm)
        save(demo, boards_d, f"{cam}_{t0:03d}-{t1:03d}{tag}_r2-alert-demo")
        out["clips"].append({"camera": cam, "stratum": next(e for e in mc.DEV if e["camera"] == cam)["stratum"],
                             "from_s": t0, "to_s": t1, "two_runs_identical": identical,
                             "configured": summary(a),
                             "r2_alert_demo": {"note": "R2 forced to alert: demonstration only, R2 does not beat chance",
                                               "incidents": summary(demo)["incidents"]}})
        s = out["clips"][-1]
        for inc in s["configured"]["incidents"]:
            if inc["cls"] == "intrusion":
                inc["annotated_in_zone"] = annotated_in(cam, t0, inc["cells"], inc["windows"])
        print(cam, "identical", identical, "| sent", len(s["configured"]["windows_sent"]), "of", a["windows"],
              "| incidents", len(s["configured"]["incidents"]), "| triage", len(s["configured"]["triage"]),
              "| demo incidents", len(s["r2_alert_demo"]["incidents"]), flush=True)
    (HERE / f"arch_chain{tag.replace('-', '_')}.json").write_text(json.dumps(out, indent=1) + "\n")
    if not all(c["two_runs_identical"] for c in out["clips"]):
        raise SystemExit("two runs differ")


if __name__ == "__main__":
    argv = sys.argv[1:]
    cams = argv[argv.index("--cameras") + 1].split(",") if "--cameras" in argv else None
    main(demo_zone="--demo-zone" in argv, cameras=cams, r1_confirm="--r1-confirm" in argv)
