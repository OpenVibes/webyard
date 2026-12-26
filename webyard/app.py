"""The FastAPI app: REST API under /api/v1, the web app at /app/, the landing page at /, MCP at /mcp."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import AsyncIterator

import anyio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Mount, Route

from . import __version__
from .auth import Auth
from .bus import Bus
from .checker import Checker, Probe
from .config import Settings
from .db import DB, WebYardError
from .guard import Guard
from .mcp_tools import create_mcp
from .routes_auth import router as auth_router
from .routes_sites import router as sites_router
from .store import Store
from .timewords import BadTime

WEB = Path(__file__).parent / "web"

PLACEHOLDER = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>WebYard</title><body style="font:16px system-ui;margin:12vh auto;max-width:34rem;padding:0 1rem;color:#333">
<h1>WebYard</h1><p>Every web app on your server, one glance away.</p>
<p>The server is running. This part of the web app isn't installed yet.</p>
<p><a href="/api/docs">API docs</a> · <a href="/api/v1/health">health</a></p>"""


class Site(StaticFiles):
    """Static files from a folder that may not exist yet. Unknown paths without a file extension get index.html
    (so deep links of a single-page app work); a missing folder gives a small placeholder page."""

    def __init__(self, directory: Path, spa: bool = False) -> None:
        super().__init__(directory=directory, html=True, check_dir=False)
        self.root, self.spa = Path(directory), spa

    async def get_response(self, path: str, scope):  # type: ignore[no-untyped-def]
        if not (self.root / "index.html").is_file():
            return HTMLResponse(PLACEHOLDER)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code == 404 and self.spa and "." not in path.rsplit("/", 1)[-1]:
                return await super().get_response("index.html", scope)
            if e.status_code == 404 and scope["path"].startswith("/api/"):
                return JSONResponse({"detail": "Not found."}, status_code=404)
            raise


def create_app(settings: Settings | None = None, probe: Probe | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.data.mkdir(parents=True, exist_ok=True)
    db = DB(settings.data / "webyard.sqlite")
    bus = Bus()
    store = Store(db, settings.data, trash_days=settings.trash_days, default_interval=settings.interval, bus=bus,
                  tz=settings.tz)
    checker = Checker(store, bus, probe=probe)

    @asynccontextmanager
    async def lifespan(a: FastAPI) -> AsyncIterator[None]:
        bus.bind(asyncio.get_running_loop())

        async def sweep() -> None:
            while True:
                await anyio.to_thread.run_sync(store.purge_trash)
                await anyio.to_thread.run_sync(store.prune)
                await asyncio.sleep(3600)

        tasks = [asyncio.create_task(sweep())]
        if settings.run_checker:
            tasks.append(asyncio.create_task(checker.run()))
        async with a.state.mcp.session_manager.run():
            yield
        bus.close()
        for t in tasks:
            t.cancel()
        for t in tasks:
            with suppress(asyncio.CancelledError):
                await t
        await checker.aclose()

    app = FastAPI(title="WebYard", version=__version__, docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json", lifespan=lifespan)
    app.state.settings, app.state.db, app.state.bus = settings, db, bus
    app.state.auth = Auth(db, settings.registration, settings.session_days)
    app.state.store, app.state.checker = store, checker
    app.include_router(auth_router)
    app.include_router(sites_router)
    app.state.mcp, mcp_asgi = create_mcp(app)
    for path in ("/mcp", "/mcp/"):
        app.router.routes.append(Route(path, endpoint=mcp_asgi, methods=["GET", "POST", "DELETE"], include_in_schema=False))

    @app.exception_handler(WebYardError)
    async def _err(_: Request, e: WebYardError) -> JSONResponse:
        return JSONResponse({"detail": e.detail}, status_code=e.status)

    @app.exception_handler(BadTime)
    async def _bad_time(_: Request, e: BadTime) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=400)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, e: RequestValidationError) -> JSONResponse:
        first = e.errors()[0] if e.errors() else {}
        where = ".".join(str(x) for x in first.get("loc", ())[1:])
        return JSONResponse({"detail": f"{where + ': ' if where else ''}{first.get('msg', 'Invalid request.')}"}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException) -> JSONResponse:
        return JSONResponse({"detail": e.detail if isinstance(e.detail, str) else "Error."}, status_code=e.status_code,
                            headers=getattr(e, "headers", None))

    app.add_middleware(Guard, fastapi_app=app)

    @app.middleware("http")
    async def _headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        r = await call_next(request)
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.url.path.startswith("/api/"):
            r.headers.setdefault("Cache-Control", "no-cache")
        if not request.url.path.startswith("/api/docs"):
            r.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'self'")
        return r

    @app.get("/api/v1/health")
    def health() -> dict:
        return {"app": "webyard", "version": __version__, "ok": True}

    @app.get("/app", include_in_schema=False)
    def app_redirect() -> RedirectResponse:
        return RedirectResponse("/app/")

    app.router.routes.append(Mount("/app", app=Site(WEB / "app", spa=True), name="web"))
    app.router.routes.append(Mount("/", app=Site(WEB / "landing"), name="landing"))
    return app
