#!/usr/bin/env python3
"""Check a perception run folder against the list of fields the agent layer reads. Free: no model, no video.

    python scripts/check_perception_run.py perception_runs/dev-01
    python scripts/check_perception_run.py perception_runs/dev-01 --index site_real/index.json   # folder names too
    python scripts/check_perception_run.py --fields        # print the list (the table of docs/perception-fields.md)

It prints one line per camera folder, then every problem in plain words. The exit code is 0 when the folder
passes and 1 when it does not. The list itself is in cctv_playground/perception_fields.py.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.perception_fields import check_run, counts, table  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", nargs="?", help="a perception_runs/<run> folder")
    ap.add_argument("--index", help="a site index (index.json): also check that each folder is a camera of the site")
    ap.add_argument("--fields", action="store_true", help="print the list of fields and stop")
    args = ap.parse_args()
    if args.fields:
        print(table())
        return 0
    if not args.run_dir:
        ap.error("give a perception run folder, or --fields")

    cameras = None
    if args.index:
        cameras = [c["id"] for c in json.loads(Path(args.index).read_text(encoding="utf-8"))["cameras"]]
    problems = check_run(args.run_dir, cameras)
    run_dir = Path(args.run_dir)
    if run_dir.is_dir():
        for camera, n in counts(run_dir).items():
            bad = sum(1 for p in problems if p.startswith(f"{camera}/") or p.startswith(f"{camera}:"))
            state = "ok" if not bad else f"{bad} problem{'s' if bad != 1 else ''}"
            print(f"{camera:<10} {n['alerts']:>3} alerts {n['hints']:>3} object hints   {state}")
    if problems:
        print()
        for p in problems:
            print(p)
        print(f"\n{args.run_dir}: {len(problems)} problem{'s' if len(problems) != 1 else ''}. "
              "The agent layer cannot read this folder as it is.")
        return 1
    print(f"\n{args.run_dir}: every field the agent layer reads is there.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
