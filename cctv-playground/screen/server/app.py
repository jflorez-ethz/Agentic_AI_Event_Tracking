"""The guard screen's local server: every route, built by create_app."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import media
from .config import ROOT, RunConfig, Settings
from .errors import Refused
from .model import run_line
from .runfiles import RunFiles, load_run
from .session import Session

DIST = ROOT / "screen" / "web" / "dist"
START_COMMAND = "python -m screen.server"
NOT_BUILT = "The front end is not built yet. Run: cd screen/web && npm install && npm run build"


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

    app.state.sessions = {}

    def session_of(run_id: str | None) -> Session:
        """The one Session of a run, made on first use."""
        files = run_of(run_id)
        if files.config.id not in app.state.sessions:
            app.state.sessions[files.config.id] = Session(settings, files)
        return app.state.sessions[files.config.id]

    async def body_of(request: Request, *fields: str) -> dict:
        """The JSON object of a request, with the named fields present. Anything else is one plain sentence."""
        try:
            body = await request.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise Refused("The request body must be a JSON object.")
        for field in fields:
            if field not in body or body[field] is None:
                raise Refused(f"The request lacks the field {field}.")
        return body

    def text_of(body: dict, field: str) -> str:
        if not isinstance(body.get(field), str):
            raise Refused(f"The field {field} must be text.")
        return body[field]

    @app.get("/api/session")
    def get_session(run: str | None = None) -> dict:
        """The run model, the session's lines, the name on shift and the front. Before a session exists the
        model is built with the starter rules, active from the start."""
        return session_of(run).payload()

    @app.post("/api/session/start")
    async def start_session(request: Request) -> dict:
        body = await body_of(request, "run", "name")
        session = session_of(text_of(body, "run"))
        session.start(text_of(body, "name"))
        return session.payload()

    @app.post("/api/session/reset")
    async def reset_session(request: Request) -> dict:
        body = await body_of(request, "run")
        session = session_of(text_of(body, "run"))
        if "name" in body and body["name"] is None:      # an explicit null: nobody on shift, not started
            session.reset(forget=True)
        else:
            session.reset(text_of(body, "name") if "name" in body else None)
        return session.payload()

    @app.post("/api/session/on-shift")
    async def on_shift(request: Request) -> dict:
        body = await body_of(request, "run", "name", "replay_time")
        session = session_of(text_of(body, "run"))
        new = session.set_name(text_of(body, "name"), text_of(body, "replay_time"))
        return {"on_shift": session.on_shift, "front": session.front, "events": new}

    @app.post("/api/session/front")
    async def move_front(request: Request) -> dict:
        body = await body_of(request, "run", "replay_time")
        session = session_of(text_of(body, "run"))
        new = session.advance(text_of(body, "replay_time"))
        return {"front": session.front, "events": new}

    @app.post("/api/events")
    async def post_event(request: Request) -> dict:
        body = await body_of(request, "run", "type", "card", "replay_time")
        session = session_of(text_of(body, "run"))
        kind, card_id = text_of(body, "type"), text_of(body, "card")
        if kind not in ("opened", "acknowledged"):
            raise Refused("The screen logs only opened and acknowledged here.")
        at = text_of(body, "replay_time")
        card = next((c for c in session.model()["cards"] if c["id"] == card_id), None)
        if card is None:
            raise Refused(f"There is no card {card_id} in this run.", 404)
        moment = session.run.iso(card["appears_at"])
        asked = session.time_of(at)
        if moment > asked:
            raise Refused(f"{card_id} is not on the screen yet at {asked[11:19]}.", 409)
        new = session.append(kind, asked, card=card_id)
        return {"front": session.front, "events": new}

    @app.get("/api/media/{camera}")
    def get_media(camera: str, run: str | None = None, card: str | None = None, kind: str | None = None,
                  images: str | None = None):
        """A card's still or clip. When there is no file the answer is 404 with the reason, never a path."""
        if images == "off":
            return JSONResponse({"reason": "hidden"}, status_code=404)
        files = run_of(run)
        if kind not in media.KINDS:
            raise Refused("Ask for kind still or kind clip.", 404)
        if camera not in {c.id for c in files.site.cameras}:
            raise Refused(f"There is no camera {camera} in this run.", 404)
        if not card:
            raise Refused("Say which card the image is for.", 404)
        if not any(r["card"] == card and r["camera"] == camera for r in files.cards):
            known = any(r["card"] == card for r in files.cards)
            raise Refused(f"Card {card} is not on camera {camera}." if known else f"There is no card {card} in this run.", 404)
        found = media.find(files, settings, card, kind)
        if isinstance(found, str):
            return JSONResponse({"reason": found}, status_code=404)
        return FileResponse(found)

    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="front-end")
    else:
        @app.get("/", response_class=PlainTextResponse)
        def not_built() -> str:
            return NOT_BUILT

    return app
