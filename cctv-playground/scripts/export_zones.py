#!/usr/bin/env python3
"""Write the perception chain's zone files from a site profile, so both halves read the same zones.

    .venv/bin/python scripts/export_zones.py site_profile.real.yaml zones/real

One file per camera that has a zone: {"camera", "grid", "forbidden_cells": [16 booleans, row by row],
"forbidden_hours": [["HH:MM", "HH:MM"], ...], "r2_mode": "triage"}, the format read by the perception
chain's load_zone. A camera with several zones gets the union of their cells; their hours must be the same.
Cameras without a zone get no file. Design: docs/design/2026-12-04-perception-join-design.md, section 7.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

GRID = 4


def zone_file(camera: dict) -> dict | None:
    zones = camera.get("zones") or []
    if not zones:
        return None
    hours = zones[0]["armed"]
    cells: set[int] = set()
    for z in zones:
        if z["armed"] != hours:
            raise ValueError(f"{camera['id']}: zones with different hours cannot share one perception zone file")
        bad = [c for c in z["cells"] if not 0 <= c < GRID * GRID]
        if bad:
            raise ValueError(f"{camera['id']}: cells out of the {GRID}x{GRID} grid: {bad}")
        cells.update(z["cells"])
    return {
        "camera": camera["id"],
        "grid": GRID,
        "forbidden_cells": [c in cells for c in range(GRID * GRID)],
        "forbidden_hours": hours,
        "r2_mode": "triage",
        "area": camera.get("area"),
        "zone_names": [z["name"] for z in zones],
        "note": "Exported from the site profile by scripts/export_zones.py. Edit the profile, not this file.",
    }


def main(profile_path: str, out_dir: str) -> None:
    profile = yaml.safe_load(Path(profile_path).read_text(encoding="utf-8"))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for camera in profile["cameras"]:
        z = zone_file(camera)
        if z is None:
            print(f"{camera['id']}: no zone")
            continue
        (out / f"{camera['id']}.json").write_text(json.dumps(z, indent=1) + "\n", encoding="utf-8")
        cells = [i for i, on in enumerate(z["forbidden_cells"]) if on]
        print(f"{camera['id']}: cells {cells}, armed {z['forbidden_hours']}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
