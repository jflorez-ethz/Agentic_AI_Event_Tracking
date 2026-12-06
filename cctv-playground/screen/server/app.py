"""The guard screen's local server: every route, built by create_app."""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from . import media
from .config import ROOT, RunConfig, Settings
from . import actions, assistant, report, working
from .errors import Refused
from .model import run_line
from .own_page import OwnPageOnly
from .runfiles import RunFiles, load_run
from .session import Session

DIST = ROOT / "screen" / "web" / "dist"
START_COMMAND = "python -m screen.server"
NOT_BUILT = "The front end is not built yet. Run: cd screen/web && npm install && npm run build"
NO_MODEL = "This server was started with --no-model, so it calls no model."
# An open range of a video ("bytes=N-") is answered with this much at most. A browser opens at most six connections to one
# server, and a video holds its connection for as long as its answer lasts, so with whole answers the seventh camera of
# the Cameras view never loaded. With pieces each video gives its connection back and asks again for the next piece.
PIECE = 2 * 1024 * 1024
_OPEN_RANGE = re.compile(r"^bytes=(\d+)-$")


def media_answer(found: Path, request: Request):
    """A picture or a video from disk. An open range of a video is answered with one piece (PIECE); anything else as asked."""
    match = _OPEN_RANGE.match(request.headers.get("range", "").strip())
    if found.suffix.lower() != ".mp4" or not match:
        return FileResponse(found)
    size = found.stat().st_size
    start = int(match[1])
    if start >= size:
        return Response(status_code=416, headers={"content-range": f"bytes */{size}"})
    end = min(size - 1, start + PIECE - 1)
    with found.open("rb") as f:
        f.seek(start)
        data = f.read(end - start + 1)
    return Response(data, status_code=206, media_type="video/mp4",
                    headers={"content-range": f"bytes {start}-{end}/{size}", "accept-ranges": "bytes"})


def _run_summary(settings: Settings, config: RunConfig) -> dict:
    run = load_run(config, settings)
    return {
        "id": config.id, "name": config.name, "line": run_line(run),
        "start": run.start.isoformat(timespec="seconds"), "duration_s": run.duration_s,
        "cameras": len(run.site.cameras), "cards": len(run.cards), "minutes": run.duration_s // 60,
        "rules_on": run.records is not None, "default": config.default,
    }


def create_app(settings: Settings, *, report_writer=None, assistant_factory=None, assistant_model=None,
               models: bool = True, port: int | None = None) -> FastAPI:
    """port is the port the server really listens on (default: the settings' port). The app answers only at
    127.0.0.1 or localhost on that port, and only to its own page (own_page.py).

    report_writer is the writer of the report draft (a test passes a fake; None builds the real one once a
    draft is asked for). assistant_model is the model of the rules assistant (a test passes a FunctionModel; None
    loads the key and uses the real one once a turn is asked for). assistant_factory is its old name."""
    model_of_assistant = assistant_model if assistant_model is not None else assistant_factory
    app = FastAPI(title="Guard screen", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.port = settings.port if port is None else port
    app.add_middleware(OwnPageOnly, port=app.state.port)     # before any route runs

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
            "reasons": actions.REASONS, "reason_other": actions.OTHER,
        }

    app.state.sessions = {}
    app.state.desks = {}        # the rules assistant's conversation of each run: one for each screen session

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
        app.state.desks.pop(session.run.config.id, None)
        return session.payload()

    @app.post("/api/session/reset")
    async def reset_session(request: Request) -> dict:
        body = await body_of(request, "run")
        session = session_of(text_of(body, "run"))
        if "name" in body and body["name"] is None:      # an explicit null: nobody on shift, not started
            session.reset(forget=True)
        else:
            session.reset(text_of(body, "name") if "name" in body else None)
        app.state.desks.pop(session.run.config.id, None)       # a new session, a new conversation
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
        if kind == "acknowledged":
            actions.check_acknowledge(session, card_id, asked)
        new = session.append(kind, asked, card=card_id)
        return {"front": session.front, "events": new}

    @app.post("/api/cards/{card_id}/close")
    async def close_card(card_id: str, request: Request) -> dict:
        """The close form, or an explained alert's answer: one decision per alert of the card, on the copy."""
        body = await body_of(request, "run", "what", "replay_time")
        session = session_of(text_of(body, "run"))
        what = text_of(body, "what")
        reason = body.get("reason") if isinstance(body.get("reason"), str) else ""
        note = body.get("note") if isinstance(body.get("note"), str) else ""
        new = actions.close_card(session, card_id, what, reason, note, text_of(body, "replay_time"))
        text = report.final(session, card_id) if what == "real" and any(e["type"] == "closed" for e in new) else None
        return {"front": session.front, "events": new, "report": text}

    @app.get("/api/cards/{card_id}/report-facts")
    def report_facts(card_id: str, run: str | None = None) -> dict:
        return report.facts(session_of(run), card_id)

    @app.post("/api/cards/{card_id}/report-draft")
    async def report_draft(card_id: str, request: Request) -> dict:
        """The one paid path of the report: it calls a model, so it needs confirm_paid: true, exactly."""
        body = await body_of(request, "run")
        if body.get("confirm_paid") is not True:
            raise Refused(f"Drafting the report calls a model and costs {report.COST}. Send confirm_paid: true to go on.")
        if not models:  # a server started with --no-model: refused before a key is loaded or a writer is built
            raise Refused(f"{report.NOT_DRAFTED} {NO_MODEL}", 502)
        session = session_of(text_of(body, "run"))
        lines = len(session.events())
        # run_sync starts its own event loop, so it runs in a worker thread, not in the server's loop
        answer = await run_in_threadpool(report.draft, session, card_id, report_writer)
        return {**answer, "front": session.front, "events": session.events()[lines:]}

    # ---- site rules: the working copy of the rules (working.py) ----
    def rule_of(body: dict) -> dict:
        if not isinstance(body.get("rule"), dict):
            raise Refused("The field rule must be a set of fields.")
        return body["rule"]

    def changed(session: Session, new: list[dict]) -> dict:
        return {"front": session.front, "events": new, "rules": working.overview(session)}

    @app.get("/api/rules")
    def get_rules(run: str | None = None) -> dict:
        return working.overview(session_of(run))

    @app.post("/api/rules/check")
    async def check_rule(request: Request) -> dict:
        body = await body_of(request, "run", "rule")
        files = run_of(text_of(body, "run"))
        return working.check(files, rule_of(body), settings)

    @app.post("/api/rules/test")
    async def test_rule(request: Request) -> dict:
        body = await body_of(request, "run")
        files = run_of(text_of(body, "run"))
        if "only" in body and body["only"] is not None:
            return await run_in_threadpool(working.test, settings, files, None, text_of(body, "only"))
        rule = rule_of(body) if body.get("rule") is not None else None
        return await run_in_threadpool(working.test, settings, files, rule, None)

    @app.post("/api/rules/save")
    async def save_rule(request: Request) -> dict:
        body = await body_of(request, "run", "rule", "replay_time")
        session = session_of(text_of(body, "run"))
        origin = text_of(body, "from_alert") if body.get("from_alert") else None
        return changed(session, working.save(session, rule_of(body), text_of(body, "replay_time"), origin))

    @app.post("/api/rules/suggest")
    async def suggest_rule(request: Request) -> dict:
        """A draft rule from the card's own alert. A second call for the same alert answers the same draft."""
        body = await body_of(request, "run", "card", "replay_time")
        session = session_of(text_of(body, "run"))
        card = text_of(body, "card")
        new = working.suggest(session, card, text_of(body, "replay_time"))
        return {**changed(session, new), "rule": working.draft_from(session, card)}

    @app.delete("/api/rules/{rule_id}")
    def drop_rule(rule_id: str, replay_time: str | None = None, run: str | None = None) -> dict:
        if replay_time is None:
            raise Refused("The request lacks the field replay_time.")
        session = session_of(run)
        return changed(session, working.drop(session, rule_id, replay_time))

    @app.post("/api/rules/reset")
    async def reset_rules(request: Request) -> dict:
        body = await body_of(request, "run", "replay_time")
        session = session_of(text_of(body, "run"))
        return changed(session, working.reset(session, text_of(body, "replay_time")))

    @app.post("/api/rules/wish")
    async def add_wish(request: Request) -> dict:
        body = await body_of(request, "run", "text", "needs")
        session = session_of(text_of(body, "run"))
        working.add_wish(session, text_of(body, "text"), text_of(body, "needs"))
        return {"rules": working.overview(session)}

    # ---- the rules assistant: a paid call, and a recorded example that calls nothing ----
    @app.post("/api/assistant/turn")
    async def assistant_turn(request: Request) -> dict:
        """One message to the assistant. Guarded in this order: confirm_paid exactly true, then a server that may
        call a model, then the shift. The turn runs in a worker thread and writes nothing to the rules."""
        body = await body_of(request, "run")
        if body.get("confirm_paid") is not True:
            raise Refused(f"Asking the assistant calls a model and costs {assistant.COST}. Send confirm_paid: true to go on.")
        if not models:  # a server started with --no-model: refused before a key is loaded or a model is built
            raise Refused(f"{assistant.NOT_ANSWERED} {NO_MODEL}", 502)
        session = session_of(text_of(body, "run"))
        working._need_rules(session.run)
        if not session.started:
            raise Refused("Start the shift first.", 409)
        if body.get("replay_time") is not None:
            if session.time_of(text_of(body, "replay_time")) < (session.front or ""):
                raise Refused(f"This is before the front ({session.front[11:19]}). Nothing was logged.", 409)
        text = text_of(body, "text") if "text" in body else ""
        desk = app.state.desks.get(session.run.config.id)
        if desk is None:
            desk = app.state.desks[session.run.config.id] = assistant.Desk(session, model_of_assistant)
        return await run_in_threadpool(desk.turn, text)

    @app.get("/api/assistant/example")
    def assistant_example() -> dict:
        return assistant.example(settings)

    @app.get("/api/media/{camera}")
    def get_media(request: Request, camera: str, run: str | None = None, card: str | None = None, kind: str | None = None,
                  images: str | None = None):
        """A card's still or clip, or a camera's own recording (kind camera). When there is no file the answer is 404
        with the reason, never a path."""
        if images == "off":
            return JSONResponse({"reason": "hidden"}, status_code=404)
        files = run_of(run)
        if kind not in (*media.KINDS, media.CAMERA):
            raise Refused("Ask for kind still, clip or camera.", 404)
        if camera not in {c.id for c in files.site.cameras}:
            raise Refused(f"There is no camera {camera} in this run.", 404)
        if kind == media.CAMERA:
            # the camera's own recording, for the Cameras view: no card is needed
            found = media.camera_video(files, settings, camera)[0]
            if isinstance(found, str):
                return JSONResponse({"reason": found}, status_code=404)
            return media_answer(found, request)
        if not card:
            raise Refused("Say which card the image is for.", 404)
        if not any(r["card"] == card and r["camera"] == camera for r in files.cards):
            known = any(r["card"] == card for r in files.cards)
            raise Refused(f"Card {card} is not on camera {camera}." if known else f"There is no card {card} in this run.", 404)
        found = media.find(files, settings, card, kind)
        if isinstance(found, str):
            return JSONResponse({"reason": found}, status_code=404)
        return media_answer(found, request)

    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="front-end")
    else:
        @app.get("/", response_class=PlainTextResponse)
        def not_built() -> str:
            return NOT_BUILT

    return app
