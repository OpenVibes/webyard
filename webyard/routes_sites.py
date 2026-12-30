"""Sites, history, events, discovery, import/export and the live stream."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse

from . import discovery
from .bus import stream
from .db import Conflict, Invalid, NotFound, TooLarge
from .deps import Actor, current, read_actor, require_write
from .icons import MAX_UPLOAD
from .qr import qr_png
from .store import Store

router = APIRouter(prefix="/api/v1")
From = Annotated[str, Query(alias="from")]          # a time range, in the words of docs/CHANGES.md


def _store(request: Request) -> Store:
    return request.app.state.store


def _writer(request: Request) -> Actor:
    return require_write(request)[1]


@router.get("/sites")
def list_sites(request: Request, group: str = "", state: str = "", q: str = "", trash: int = 0,
               from_: From = "", to: str = "", by: str = "") -> dict:
    current(request)
    return _store(request).list(group=group, state=state, q=q, trash=bool(trash), when={"from": from_, "to": to, "by": by})


@router.post("/sites")
def create_site(request: Request, body: dict[str, Any] = Body(...), actor: Actor = Depends(_writer)) -> dict:
    site = _store(request).create(body, actor)
    request.app.state.checker.kick(site["id"])
    return {"site": site}


@router.post("/sites/reorder")
def reorder(request: Request, body: dict[str, Any] = Body(...), actor: Actor = Depends(_writer)) -> dict:
    _store(request).reorder(body.get("ids"), actor)  # type: ignore[arg-type]
    return {"ok": True}


@router.get("/sites/{site_id}")
def get_site(site_id: str, request: Request) -> dict:
    current(request)
    return {"site": _store(request).get(site_id, trash=None)}


@router.patch("/sites/{site_id}")
def patch_site(site_id: str, request: Request, body: dict[str, Any] = Body(...), actor: Actor = Depends(_writer)) -> dict:
    site = _store(request).update(site_id, body, actor)
    if "check" in body or "url" in body or "paused" in body:
        request.app.state.checker.kick(site_id)
    return {"site": site}


@router.delete("/sites/{site_id}")
def delete_site(site_id: str, request: Request, forever: int = 0, actor: Actor = Depends(_writer)) -> dict:
    s = _store(request)
    if forever:
        try:
            s.delete_forever(site_id, actor)
        except NotFound:
            if s.db.val("SELECT 1 FROM sites WHERE id=?", (site_id,)):
                raise Conflict("Move the site to the trash first.") from None
            raise
    else:
        s.trash(site_id, actor)
    return {"ok": True}


@router.post("/sites/{site_id}/restore")
def restore_site(site_id: str, request: Request, actor: Actor = Depends(_writer)) -> dict:
    site = _store(request).restore(site_id, actor)
    request.app.state.checker.kick(site_id)
    return {"site": site}


@router.post("/sites/{site_id}/check")
async def check_site(site_id: str, request: Request) -> dict:
    current(request)
    s = _store(request)
    site = await asyncio.to_thread(s.get, site_id)           # 404 when missing or trashed
    done = await request.app.state.checker.check_site(site_id)
    return {"site": done or site}


@router.get("/sites/{site_id}/history")
def history(site_id: str, request: Request, hours: int = 24) -> dict:
    current(request)
    return _store(request).history(site_id, hours)


@router.get("/sites/{site_id}/icon")
def get_icon(site_id: str, request: Request) -> FileResponse:
    current(request)
    p = _store(request).icon_file(site_id)
    if p is None:
        raise NotFound("This site has no icon.")
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.put("/sites/{site_id}/icon")
async def put_icon(site_id: str, request: Request, file: UploadFile = File(...), actor: Actor = Depends(_writer)) -> dict:
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise TooLarge("That image is larger than 1 MB.")
    return {"site": await asyncio.to_thread(_store(request).upload_icon, site_id, data, actor)}


@router.delete("/sites/{site_id}/icon")
def delete_icon(site_id: str, request: Request, actor: Actor = Depends(_writer)) -> dict:
    site = _store(request).reset_icon(site_id, actor)
    request.app.state.checker.kick(site_id)
    return {"site": site}


@router.get("/sites/{site_id}/qr")
def get_qr(site_id: str, request: Request, link: int | None = None) -> Response:
    """The site's address as a QR code, or its extra link number `link` (counted from 0)."""
    current(request)
    site = _store(request).get(site_id)
    if link is not None and not 0 <= link < len(site["links"]):
        raise NotFound("This site has no such link.")
    return Response(qr_png(site["url"] if link is None else site["links"][link]["url"]), media_type="image/png",
                    headers={"Cache-Control": "no-cache"})


@router.get("/events")
def events(request: Request, site: str = "", limit: int = 50, before: int | None = None,
           from_: From = "", to: str = "") -> dict:
    current(request)
    return {"events": _store(request).events(site, limit, before, from_, to)}


@router.get("/activity")
def activity(request: Request, limit: int = 50, from_: From = "", to: str = "") -> dict:
    current(request)
    return {"activity": _store(request).activity(limit, from_, to)}


@router.get("/changes")
def changes(request: Request, from_: From = "", to: str = "", kinds: str = "", actor: str = "", limit: int = 50,
            cursor: str = "") -> dict:
    """What people and agents did, and apps that went down and came back, newest first: docs/CHANGES.md."""
    current(request)
    return _store(request).changes.list(from_, to, kinds, actor, limit, cursor)


def public_host(request: Request) -> str:
    return request.app.state.settings.public_host or request.url.hostname or "localhost"


@router.get("/discover")
async def discover(request: Request) -> dict:
    current(request)
    s = _store(request)
    ports: dict[int, str] = {}
    for site in (await asyncio.to_thread(s.list))["sites"]:
        from urllib.parse import urlsplit
        p = urlsplit(site["url"])
        ports.setdefault(p.port or (443 if p.scheme == "https" else 80), site["id"])
    return await discovery.discover(public_host(request), request.app.state.settings.port, ports)


@router.get("/export")
def export(request: Request) -> dict:
    current(request)
    return _store(request).export()


@router.post("/import")
def import_sites(request: Request, body: dict[str, Any] = Body(...), actor: Actor = Depends(_writer)) -> dict:
    out = _store(request).import_(body, body.get("mode", "merge"), actor)
    for site in _store(request).checkable():
        request.app.state.checker.due.setdefault(site["id"], 0)
    return out


@router.get("/stream")
async def live(request: Request) -> StreamingResponse:
    current(request)
    return StreamingResponse(stream(request.app.state.bus), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
