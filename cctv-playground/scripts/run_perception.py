#!/usr/bin/env python3
"""Run the frozen perception chain on a playground site and write its alerts as files.

Design: docs/design/2026-12-04-perception-join-design.md, sections 1 and 8. The perception code is used unchanged,
from its own worktree and with its own Python. Nothing in that worktree is written.

Run from cctv-playground, with the PERCEPTION environment's Python:

    ../../perception-prototype/.venv/bin/python scripts/run_perception.py --run dev-01
        Step 1, free. For each camera: motion filter, rules, person detector and summary images, all local.
        The calls are kept under perception_runs/dev-01/<camera>/. Prints how many 10-second pieces each camera
        keeps and the guaranteed maximum cost. Sends nothing.

    ../../perception-prototype/.venv/bin/python scripts/run_perception.py --run dev-01 --send
        Step 2, paid. Reuses the prepared calls, prints the cost, waits for 'send' typed at the terminal, asks
        Gemini once per kept piece and writes incidents.json, status.json and run.json per camera. An interrupted
        run resumes with the same command: answers already received are read from the archive, never paid twice.

A paid run is refused unless the perception code is the frozen tag with no local change. The tag is v1-gel;
if the chain is frozen again under another tag, name it with --frozen-tag TAG.

Settings are those of the perception pilot: hybrid path, frozen filter parameters, question version 3, model
gemini-3.6-flash with thinking LOW, one zone file per camera where a zone exists. Person confirmation on zone
alerts stays off (the chain's default).

Files per camera, under perception_runs/<run>/<camera>/:
    calls.json        the prepared calls (question, zooms, pieces) and the counts of step 1
    boards/           the summary images, by name (git-ignored)
    data/boards/      the same images at the path each alert names in "board.path" (git-ignored)
    answers.jsonl     every attempt: Gemini's answer, tokens, cost, latency
    journal.jsonl     one final outcome per call
    incidents.json    the alerts, alert format version 3 (registry.to_json())
    status.json       the camera's status (registry.status_json())
    run.json          what was run: video, zone, code version, model, calls, latency; "origin" is the clock
                      time of video second 0 and "cost_usd" the Gemini cost of this camera
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

PLAYGROUND = Path(__file__).resolve().parents[1]
FROZEN_TAG = "v1-gel"  # the default of --frozen-tag
EXPECTED_USD_PER_CALL = 0.0019  # the perception status note of 3 December 2026
FAKE_TEXT = json.dumps({"findings": [], "summary": "STEP 1 ONLY: no Gemini call was made."})


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def code_version(repo: Path, tag: str = FROZEN_TAG) -> dict:
    """The perception commit, and whether its src and tests are those of the frozen tag with no local change."""
    head = git(repo, "rev-parse", "HEAD").stdout.strip() or None
    found = git(repo, "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}")
    if found.returncode != 0:
        return {"commit": head, "tag": tag, "same_as_tag": None, "clean": None, "frozen": False,
                "why": f"tag {tag} not found: run 'git fetch origin --tags' in the perception worktree, "
                       "or name the right tag with --frozen-tag"}
    same = git(repo, "diff", "--quiet", tag, "HEAD", "--", "src", "tests").returncode == 0
    clean = git(repo, "status", "--porcelain", "--", "src", "tests").stdout.strip() == ""
    return {"commit": head, "tag": tag, "same_as_tag": same, "clean": clean, "frozen": same and clean}


def refusal(version: dict) -> str | None:
    """Why a paid run is refused for this code version, or None when the code is the frozen tag."""
    if version["frozen"]:
        return None
    return (f"refusing a paid run: the perception code is not the frozen {version['tag']} ({version}). "
            "If the chain was frozen again under another tag, name it with --frozen-tag TAG.")


def load_env_key(env_file: Path) -> None:
    """Take the Gemini key from the playground's .env when the shell has none. The key is never printed."""
    if os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() in ("GOOGLE_API_KEY", "GEMINI_API_KEY") and value.strip():
            os.environ[name.strip()] = value.strip().strip('"').strip("'")
            return


def stub_detector(image):
    """Tests of this script only: a person detector that never sees anyone."""
    return []


stub_detector.name = "stub (test of the script only)"


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True, help="name of the run, e.g. dev-01")
    ap.add_argument("--site", default=str(PLAYGROUND / "site_real" / "index.json"))
    ap.add_argument("--zones", default=str(PLAYGROUND / "zones" / "real"), help="folder of <camera>.json zone files")
    ap.add_argument("--out", default=str(PLAYGROUND / "perception_runs"))
    ap.add_argument("--perception", default=str(PLAYGROUND.parents[1] / "perception-prototype"))
    ap.add_argument("--cameras", help="comma-separated camera ids (default: all)")
    ap.add_argument("--ceiling", type=float, default=3.0, help="spending ceiling in USD for the whole run")
    ap.add_argument("--send", action="store_true", help="step 2: ask Gemini (paid, waits for 'send')")
    ap.add_argument("--frozen-tag", default=FROZEN_TAG,
                    help=f"the git tag the perception code must match for a paid run (default: {FROZEN_TAG})")
    ap.add_argument("--stub-detector", action="store_true", help=argparse.SUPPRESS)
    return ap


def main() -> None:
    args = parser().parse_args()

    repo = Path(args.perception).resolve()
    if not (repo / "src" / "security_augmented").is_dir():
        raise SystemExit(f"perception worktree not found at {repo}")
    sys.path.insert(0, str(repo / "src"))
    sys.path.insert(0, str(repo / "experiments" / "cv_filter"))
    import send_common as sc
    from security_augmented.activity_filter import US, FilterParams
    from security_augmented.chain import ChainConfig, run as run_chain
    from security_augmented.hybrid import CallJournal, HybridGemini, calls_json, plan, replay, store_boards
    from security_augmented.incidents import IncidentIds, Registry, load_zone
    from security_augmented.triage_gemini import DEFAULT_MODEL

    cv_dir = repo / "experiments" / "cv_filter"
    v3 = replace(replace(FilterParams(), **json.loads((cv_dir / "frozen_params.json").read_text())["params"]),
                 **json.loads((cv_dir / "meva_threshold_frozen.json").read_text())["params"])

    version = code_version(repo, args.frozen_tag)
    if args.send and refusal(version):
        raise SystemExit(refusal(version))
    if args.send and args.stub_detector:
        raise SystemExit("refusing a paid run with the stub detector")

    site_path = Path(args.site).resolve()
    site = json.loads(site_path.read_text(encoding="utf-8"))
    origin = datetime.fromisoformat(site["start"])
    clock_start_s = origin.hour * 3600 + origin.minute * 60 + origin.second
    wanted = set(args.cameras.split(",")) if args.cameras else None
    cameras = [c for c in site["cameras"] if wanted is None or c["id"] in wanted]
    if not cameras:
        raise SystemExit("no camera selected")
    run_dir = Path(args.out).resolve() / args.run
    model = DEFAULT_MODEL

    def bound(call) -> float:
        return sc.call_bound(call.question, model, "2026")

    # ---------- step 1: local, free ----------
    prepared = []
    for cam in cameras:
        cam_id, video = cam["id"], (site_path.parent / cam["file"]).resolve()
        cam_dir = run_dir / cam_id
        zone_path = Path(args.zones) / f"{cam_id}.json"
        video_sha = sha256_file(video)
        zone_sha = sha256_file(zone_path) if zone_path.exists() else None
        detector_name = stub_detector.name if args.stub_detector else "rfdetr_nano_384"
        calls_file = cam_dir / "calls.json"
        meta = json.loads(calls_file.read_text()) if calls_file.exists() else None
        fresh = not (meta and meta["video_sha256"] == video_sha and meta["zone_sha256"] == zone_sha
                     and meta["detector"] == detector_name and meta["perception_commit"] == version["commit"])
        if fresh:
            if (cam_dir / "answers.jsonl").exists():
                raise SystemExit(f"{cam_dir} holds answers for another video, zone or code version: use a new --run name")
            print(f"{cam_id}: running the chain on {video.name} ...", flush=True)
            cam_dir.mkdir(parents=True, exist_ok=True)
            (cam_dir / "object_budget.json").unlink(missing_ok=True)
            frames, frame_at, size, duration_us = sc.decode(video)
            cfg = ChainConfig(camera=cam_id, filter=v3, zone=load_zone(zone_path) if zone_path.exists() else None,
                              clock_start_s=clock_start_s, source_size=size, hybrid=True,
                              object_budget_path=str(cam_dir / "object_budget.json"))
            result, boards = run_chain(frames, duration_us, frame_at, cfg,
                                       detector=stub_detector if args.stub_detector else None)
            calls = plan(result, session=args.run)
            (cam_dir / "boards").mkdir(exist_ok=True)
            for name, data in boards.items():
                (cam_dir / "boards" / name).write_bytes(data)
            store_boards(result, boards, cam_dir)
            rows = []
            for row in calls_json(calls):
                row.pop("priority", None)
                rows.append(row)
            meta = {"camera": cam_id, "video": cam["file"], "video_sha256": video_sha,
                    "zone": str(zone_path.name) if zone_sha else None, "zone_sha256": zone_sha,
                    "detector": detector_name, "perception_commit": version["commit"],
                    "duration_s": duration_us / US, "frame_size": list(size), "windows": result["windows"],
                    "v3_windows": result["hybrid"]["v3_windows"],
                    "rule_only_windows": result["hybrid"]["rule_only_windows"], "calls": rows}
            calls_file.write_text(json.dumps(meta, indent=1) + "\n")
        else:
            print(f"{cam_id}: prepared earlier, reused", flush=True)
        calls = [sc.call_of(r) for r in meta["calls"]]
        prepared.append((cam, cam_dir, meta, calls))

    print(f"\n{'camera':8} {'zone':5} {'pieces':>6} {'kept':>5} {'share':>6} {'max USD':>8}  reasons")
    total_calls, total_bound = 0, 0.0
    for cam, cam_dir, meta, calls in prepared:
        reasons: dict[str, int] = {}
        for c in calls:
            for r in c.reasons:
                reasons[r] = reasons.get(r, 0) + 1
        b = sc.guaranteed(calls, bound)
        total_calls, total_bound = total_calls + len(calls), total_bound + b
        share = len(calls) / meta["windows"] if meta["windows"] else 0.0
        print(f"{cam['id']:8} {'yes' if meta['zone'] else 'no':5} {meta['windows']:6d} {len(calls):5d} {share:6.0%} "
              f"{b:8.2f}  {reasons}")
    print(f"{'total':8} {'':5} {'':6} {total_calls:5d} {'':6} {total_bound:8.2f}")
    print(f"Expected cost at {EXPECTED_USD_PER_CALL} USD per piece: {total_calls * EXPECTED_USD_PER_CALL:.2f} USD. "
          f"Guaranteed maximum {total_bound:.2f} USD (every answer at its cap, retries counted). "
          f"Ceiling {args.ceiling:.2f} USD.")
    print(f"Perception code: {version}")

    if not args.send:
        # What the registry holds before any answer: the zone pre-alerts raised by the rules alone.
        for cam, cam_dir, meta, calls in prepared:
            reg = Registry(origin=origin, ids=IncidentIds(), session=args.run, frame_size=meta["frame_size"])
            reg, _ = replay(calls, lambda call: {"text": FAKE_TEXT, "latency_ms": 4000, "usage": {}},
                            journal=CallJournal(), registry=reg)
            pre = [i for i in reg.to_json() if i["pre_alert_at_us"] is not None]
            if pre:
                times = ", ".join(i["pre_alert_at_wall"][11:19] for i in pre)
                print(f"{cam['id']}: {len(pre)} zone pre-alert(s) from the rules alone, at {times}")
        print("\nStep 1 only: nothing was sent. Add --send for the paid run.")
        return

    # ---------- step 2: paid ----------
    load_env_key(PLAYGROUND / ".env")
    if not sc.confirm_send(total_calls, total_bound, args.ceiling):
        print("Nothing was sent.")
        return
    gemini = HybridGemini.from_env(authorized=True)
    spent_before = 0.0
    for cam, cam_dir, meta, calls in prepared:
        boards = {c.board: (cam_dir / "boards" / c.board).read_bytes() for c in calls if c.board}
        for c in calls:
            if c.board and hashlib.sha256(boards[c.board]).hexdigest() != c.board_sha256:
                raise SystemExit(f"{cam['id']}: board {c.board} changed since step 1")
        sender = sc.Sender(gemini.answer_fn(boards), cam_dir / "answers.jsonl",
                           max(0.0, args.ceiling - spent_before), bound, model)
        reg = Registry(origin=origin, ids=IncidentIds(cam_dir / "ids.json"), session=args.run,
                       frame_size=meta["frame_size"])
        reg, log = replay(calls, sender, journal=CallJournal(cam_dir / "journal.jsonl"), registry=reg)
        incidents = reg.to_json()
        (cam_dir / "incidents.json").write_text(json.dumps(incidents, indent=1, ensure_ascii=False) + "\n")
        (cam_dir / "status.json").write_text(json.dumps(reg.status_json(), indent=1, ensure_ascii=False) + "\n")
        records = list(sender.records.values())
        latencies = sorted(r["latency_ms"] / 1000 for r in records if r.get("valid_schema"))
        by_class: dict[str, int] = {}
        for i in incidents:
            by_class[i["cls"]] = by_class.get(i["cls"], 0) + 1
        info = {"written": datetime.now().isoformat(timespec="seconds"), "run": args.run, "camera": cam["id"],
                "video": meta["video"], "video_sha256": meta["video_sha256"], "origin": site["start"],
                "clock_start_s": clock_start_s, "zone": meta["zone"], "zone_sha256": meta["zone_sha256"],
                "perception": version, "detector": meta["detector"], "model": model, "thinking": "LOW",
                "question_version": calls[0].version if calls else None, "r1_confirm": False,
                "windows": meta["windows"], "calls": len(calls), "attempts": len(records),
                "asked_now": sender.asked, "refused_by_ceiling": sender.refused,
                "cost_usd": round(sender.spent, 6), "not_judged": len(log["not_judged"]),
                "invalid_answers": len(log["invalid_answers"]), "degraded_s": log.get("degraded_s"),
                "latency_s": {"median": round(statistics.median(latencies), 2) if latencies else None,
                              "max": round(latencies[-1], 2) if latencies else None},
                "incidents": by_class, "board_root": ".",
                "machine": {"platform": platform.platform(), "python": platform.python_version()}}
        (cam_dir / "run.json").write_text(json.dumps(info, indent=1) + "\n")
        spent_before += sender.spent
        print(f"{cam['id']}: {len(calls)} calls, {sender.asked} asked now, {sender.spent:.4f} USD, "
              f"{len(incidents)} alerts {by_class}, {len(log['not_judged'])} pieces not judged", flush=True)
    print(f"\nSpent {spent_before:.4f} USD. Alerts are in {run_dir}/<camera>/incidents.json")


if __name__ == "__main__":
    main()
