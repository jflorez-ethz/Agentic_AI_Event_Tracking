"""The site profile (design 2026-12-04, section 7), as the agent reads it: the closed zones of each camera.

The perception chain calls a closed zone "the forbidden zone"; the profile gives its name (zones[].name), so the
agent's task can say which part of the site that is.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from .site import Site


def load_profile(path: str | Path) -> dict:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or not isinstance(data.get("cameras"), list):
        raise SystemExit(f"{path} is not a site profile: no cameras list.")
    return data


def closed_zones(profile: dict, camera_id: str) -> list[str]:
    """The names of the camera's closed zones, in order; [] for a camera with none or not in the profile."""
    for cam in profile.get("cameras") or []:
        if cam.get("id") == camera_id:
            return [z["name"] for z in cam.get("zones") or [] if z.get("name")]
    return []


def check_profile(profile: dict, site: Site) -> None:
    """Stop when the profile names cameras the site does not have: it belongs to another site."""
    known = {c.id for c in site.cameras}
    ids = [c.get("id") for c in profile.get("cameras") or [] if c.get("id") not in known]
    if ids:
        raise SystemExit(f"The site profile names cameras that are not in {site.name}: {', '.join(map(str, ids))}")
