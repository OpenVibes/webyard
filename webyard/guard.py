"""Turns bad write requests away before their bodies are read.

It checks that the caller is signed in, applies the CSRF rule (a request authenticated by cookie that changes
something must send `X-WebYard: 1`), and caps body sizes so nobody can fill the disk with uploads.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .deps import COOKIE, CSRF_HEADER

SMALL = 1 << 20
OPEN = ("/api/v1/auth/login", "/api/v1/auth/register")
WRITES = ("POST", "PUT", "PATCH", "DELETE")
CAPS = {"/api/v1/import": 4 * SMALL}
ICON_CAP = SMALL + 64 * 1024


class Guard:
    def __init__(self, app: ASGIApp, fastapi_app) -> None:  # type: ignore[no-untyped-def]
        self.app, self.fastapi_app = app, fastapi_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in WRITES and scope["path"].startswith("/api/v1/"):
            no = self.refuse(Request(scope))
            if no:
                await no(scope, receive, send)
                return
        await self.app(scope, receive, send)

    def refuse(self, r: Request) -> JSONResponse | None:
        def say(status: int, detail: str) -> JSONResponse:
            # the body was never read, so the connection can't be reused
            return JSONResponse({"detail": detail}, status_code=status, headers={"Connection": "close"})

        path = r.url.path
        h = r.headers.get("authorization", "")
        bearer = h[7:].strip() if h.lower().startswith("bearer ") else None
        if path not in OPEN:
            if not self.fastapi_app.state.auth.check(bearer or r.cookies.get(COOKIE)):
                return say(401, "Sign in first.")
            if bearer is None and r.headers.get(CSRF_HEADER) != "1":
                return say(403, "Missing the X-WebYard: 1 header.")
        cap = ICON_CAP if path.endswith("/icon") else CAPS.get(path, SMALL)
        length = r.headers.get("content-length")
        if length is None and r.headers.get("transfer-encoding"):
            return say(411, "Send a Content-Length.")
        if length is not None and (not length.isdigit() or int(length) > cap):
            return say(413, f"That's larger than {cap // SMALL} MB.")
        return None
