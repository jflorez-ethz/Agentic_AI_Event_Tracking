"""The guard screen's local server: every route, built by create_app."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import yaml
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT, RunConfig, Settings

DIST = ROOT / "screen" / "web" / "dist"
START_COMMAND = "python -m screen.server"
NOT_BUILT = "The front end is not built yet. Run: cd screen/web && npm install && npm run build"
NO_RECORDS_LINE = "No site records: site rules are off for this run"

_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"]


def _read_lines(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _closed_all_day(profile_path: Path | None) -> bool:
    if profile_path is None or not profile_path.is_file():
        return False
    profile = yaml.safe_load(profile_path.read_text()) or {}
    closed = (profile.get("site") or {}).get("closed")
    return closed == [["00:00", "24:00"]]


def _line(run: RunConfig, start: datetime) -> str:
    if run.site_records is None:
        return NO_RECORDS_LINE
    text = f"{_WEEKDAYS[start.weekday()]} {start.day} {_MONTHS[start.month - 1]} {start.year}"
    return text + (", closed all day" if _closed_all_day(run.site_profile) else "")


def _run_summary(settings: Settings, run: RunConfig) -> dict:
    index = json.loads(run.index.read_text())
    start = datetime.fromisoformat(index["start"])
    duration_s = int(float(index["duration_s"]))

    def used(camera_id: str) -> bool:
        source = settings.source_of(camera_id)
        return source is not None and source.used

    return {
        "id": run.id,
        "name": run.name,
        "line": _line(run, start),
        "start": index["start"],
        "duration_s": duration_s,
        "cameras": sum(1 for c in index.get("cameras", []) if used(c["id"])),
        "cards": sum(1 for row in _read_lines(run.folder / "run_log.jsonl") if used(row.get("camera", ""))),
        "minutes": duration_s // 60,
        "rules_on": run.site_records is not None,
        "default": run.default,
    }


def create_app(settings: Settings, *, report_writer=None, assistant_factory=None) -> FastAPI:
    """report_writer and assistant_factory are kept for later steps and do nothing yet."""
    app = FastAPI(title="Guard screen", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/settings")
    def get_settings() -> dict:
        return {
            "runs": [_run_summary(settings, run) for run in settings.runs],
            "sources": {name: {"used": s.used, "show_images": s.show_images, "credit": s.credit}
                        for name, s in settings.sources.items()},
            "start_command": START_COMMAND,
        }

    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="front-end")
    else:
        @app.get("/", response_class=PlainTextResponse)
        def not_built() -> str:
            return NOT_BUILT

    return app
