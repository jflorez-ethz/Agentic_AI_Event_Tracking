"""Only the screen's own page may use the server.

The server listens on 127.0.0.1, but a page of another website, open in the guard's browser, can still send it a
request: a POST with content-type text/plain needs no permission from the server, and a web name that points at
127.0.0.1 reaches it with that name in the Host header. So every request is checked before any route runs, in
this order, and refused with one plain sentence, as every refusal of the server is:

  Host           not 127.0.0.1:<port> or localhost:<port>                                    400
  Origin         present and not http://127.0.0.1:<port> or http://localhost:<port>          403
  Content type   a POST or DELETE whose type is not application/json (parameters are fine)   415

<port> is the port the server really listens on. A refused request to a paid route never loads the key.
"""
from __future__ import annotations

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .errors import Refused

NOT_HERE = "This screen answers only at 127.0.0.1 or localhost on its own port."
NOT_OURS = "This screen answers only its own page."
NOT_JSON = "Send the request as JSON."
WITH_BODY = ("POST", "DELETE")


def refusal(scope: Scope, port: int) -> Refused | None:
    """Why this request is refused, or None when it may go on."""
    headers = Headers(scope=scope)
    own = {f"127.0.0.1:{port}", f"localhost:{port}"}
    hosts = [h.strip().lower() for h in headers.getlist("host")]
    if len(hosts) != 1 or hosts[0] not in own:
        return Refused(NOT_HERE, 400)
    if any(o.strip().lower() not in {f"http://{h}" for h in own} for o in headers.getlist("origin")):
        return Refused(NOT_OURS, 403)
    if scope["method"] in WITH_BODY:
        kind = headers.get("content-type", "").split(";")[0].strip().lower()
        if kind != "application/json":
            return Refused(NOT_JSON, 415)
    return None


class OwnPageOnly:
    """ASGI middleware: refuses a request of another website before any route, or the front end's files, run."""

    def __init__(self, app: ASGIApp, port: int):
        self.app, self.port = app, port

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            refused = refusal(scope, self.port)
            if refused is not None:
                await JSONResponse({"error": refused.sentence}, status_code=refused.status)(scope, receive, send)
                return
        await self.app(scope, receive, send)
