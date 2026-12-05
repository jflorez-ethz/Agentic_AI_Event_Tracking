"""The guard screen's local server: every route, built by create_app."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT, RunConfig, Settings
from .model import build_model, run_line
from .rules import starter_events
from .runfiles import RunFiles, load_run

DIST = ROOT / "screen" / "web" / "dist"
START_COMMAND = "python -m screen.server"
NOT_BUILT = "The front end is not built yet. Run: cd screen/web && npm install && npm run build"


class Refused(Exception):
    """A request the server will not serve, with one plain sentence for the person."""

    def __init__(self, sentence: str, status: int = 400):
        super().__init__(sentence)
        self.sentence, self.status = sentence, status


def _run_summary(settings: Settings, config: RunConfig) -> dict:
    run = load_run(config, settings)
    return {
        "id": config.id, "name": config.name, "line": run_line(run),
        "start": run.start.isoformat(timespec="seconds"), "duration_s": run.duration_s,
        "cameras": len(run.site.cameras), "cards": len(run.cards), "minutes": run.duration_s // 60,
        "rules_on": run.records is not None, "default": config.default,
    }


def create_app(settings: Settings, *, report_writer=None, assistant_factory=None) -> FastAPI:
    """report_writer and assistant_factory are kept for later steps and do nothing yet."""
    app = FastAPI(title="Guard screen", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings

    @app.exception_handler(Refused)
    def refused(_request, err: Refused) -> JSONResponse:
        return JSONResponse({"error": err.sentence}, status_code=err.status)

    def run_of(run_id: str | None) -> RunFiles:
        try:
            return load_run(settings.run(run_id or None), settings)
        except KeyError:
            raise Refused(f"There is no run {run_id} in the settings file.", 404) from None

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

    @app.get("/api/session")
    def get_session(run: str | None = None) -> dict:
        """The run model, the session's lines, the name on shift and the front. Before a session exists the
        model is built with the starter rules, active from the start."""
        files = run_of(run)
        return {"run": files.config.id, "started": False, "on_shift": None, "front": None, "events": [],
                "model": build_model(files, starter_events(files), settings)}

    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="front-end")
    else:
        @app.get("/", response_class=PlainTextResponse)
        def not_built() -> str:
            return NOT_BUILT

    return app
