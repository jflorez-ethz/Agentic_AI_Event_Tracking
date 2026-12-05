"""The site profile as the agent reads it (session 2, item 1): the closed zone of each camera."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cctv_playground.site_profile import check_profile, closed_zones, load_profile  # noqa: E402
from perception_helpers import memory_site  # noqa: E402


def test_closed_zones_of_the_real_profile():
    profile = load_profile(ROOT / "site_profile.real.yaml")
    assert closed_zones(profile, "CAM-03") == ["Hall floor and stands"]
    assert closed_zones(profile, "CAM-01") == ["Loop and access road"]
    assert closed_zones(profile, "CAM-04") == []
    assert closed_zones(profile, "CAM-99") == []


def test_profile_with_an_unknown_camera_stops():
    profile = {"cameras": [{"id": "CAM-A", "zones": []}, {"id": "CAM-03", "zones": []}]}
    check_profile(profile, memory_site({"CAM-A": 60, "CAM-03": 60}))  # every camera known: no stop
    with pytest.raises(SystemExit) as err:
        check_profile(profile, memory_site({"CAM-A": 60}))
    assert str(err.value) == "The site profile names cameras that are not in Test site: CAM-03"


def test_not_a_profile_stops(tmp_path):
    path = tmp_path / "p.yaml"
    path.write_text("site: {name: x}\n")
    with pytest.raises(SystemExit) as err:
        load_profile(path)
    assert str(err.value) == f"{path} is not a site profile: no cameras list."
