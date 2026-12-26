"""MCP server at /mcp: lets agents look at the yard and, with a full key, change it.

The tool logic lives in `Tools` (plain methods that take the caller), so tests can call it directly;
`create_mcp` only wraps it for the MCP protocol.
"""

from __future__ import annotations

import contextvars
import json
from dataclasses import dataclass
from typing import Annotated, Any

import anyio
from fastapi import FastAPI
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from . import discovery
from .db import WebYardError
from .deps import Actor
from .mcp_from import RANGE_SENTENCE, By, From, Server, To
from .timewords import BadTime

INSTRUCTIONS = """WebYard is the user's yard of every web app running on their home server: one card per app with its link and
whether it is live right now.

- Look: `list_sites` (optionally only one state such as down, or one group), `get_site` for details and uptime,
  `recent_events` for what went up or down lately.
- `check_site` checks one site right now. `discover_sites` lists web servers listening on the machine that are not in the yard yet.
- Change: `add_site`, `update_site`, `remove_site` (moves to the trash, the user can restore it). Only change what the user asked for.
- """ + RANGE_SENTENCE + "\n"


@dataclass(frozen=True)
class Caller:
    user: dict[str, Any]
    token: dict[str, Any]
    host: str = "localhost"

    @property
    def actor(self) -> Actor:
        return Actor(self.token["name"] or "API key", "mcp")

    def can_write(self) -> bool:
        return self.user["role"] == "owner" and not self.token["read_only"]


_caller: contextvars.ContextVar[Caller | None] = contextvars.ContextVar("webyard_mcp", default=None)


def _slim(s: dict[str, Any]) -> dict[str, Any]:
    st = s["status"]
    return {"id": s["id"], "name": s["name"], "url": s["url"], "group": s["group"], "state": st["state"], "since": st["since"],
            "latency_ms": st["latency_ms"], "message": st["message"], "uptime_24h": st["uptime_24h"], "paused": s["paused"],
            "created_at": s["created_at"], "updated_at": s["updated_at"]}


class Tools:
    """What each MCP tool does. Methods raise `WebYardError` with a sentence on any problem."""

    def __init__(self, app: FastAPI):
        self.app = app

    @property
    def store(self):  # type: ignore[no-untyped-def]
        return self.app.state.store

    @staticmethod
    def _writer(c: Caller) -> Actor:
        if not c.can_write():
            raise WebYardError("This API key can't change sites (it is read-only, or not the owner's).")
        return c.actor

    def list_sites(self, c: Caller, state: str | None = None, group: str | None = None, from_: str = "", to: str = "",
                   by: str = "") -> dict[str, Any]:
        r = self.store.list(state=state or "", group=group or "", when={"from": from_, "to": to, "by": by})
        return {"summary": r["summary"], "groups": r["groups"], "sites": [_slim(s) for s in r["sites"]]}

    def get_site(self, c: Caller, id: str) -> dict[str, Any]:
        return self.store.get(id)

    def add_site(self, c: Caller, name: str, url: str, group: str = "", description: str = "",
                 check_kind: str = "", links: list[dict[str, str]] | None = None) -> dict[str, Any]:
        data: dict[str, Any] = {"name": name, "url": url, "group": group, "description": description}
        if check_kind:
            data["check"] = {"kind": check_kind}
        if links:
            data["links"] = links
        site = self.store.create(data, self._writer(c))
        self.app.state.checker.kick(site["id"])
        return site

    def update_site(self, c: Caller, id: str, **fields: Any) -> dict[str, Any]:
        allowed = {"name", "url", "group", "description", "tags", "links", "check", "check_kind", "icon", "accent",
                   "pinned", "paused", "notes"}
        data = {k: v for k, v in fields.items() if v is not None and k in allowed}
        if "check_kind" in data:
            data["check"] = {**(data.get("check") or {}), "kind": data.pop("check_kind")}
        site = self.store.update(id, data, self._writer(c))
        self.app.state.checker.kick(id)
        return site

    def remove_site(self, c: Caller, id: str) -> dict[str, Any]:
        self.store.trash(id, self._writer(c))
        return {"ok": True, "note": "Moved to the trash for 30 days."}

    async def check_site(self, c: Caller, id: str) -> dict[str, Any]:
        await anyio.to_thread.run_sync(self.store.get, id)
        return await self.app.state.checker.check_site(id) or self.store.get(id)

    async def discover_sites(self, c: Caller) -> dict[str, Any]:
        from urllib.parse import urlsplit
        ports: dict[int, str] = {}
        for s in self.store.list()["sites"]:
            p = urlsplit(s["url"])
            ports.setdefault(p.port or (443 if p.scheme == "https" else 80), s["id"])
        st = self.app.state.settings
        return await discovery.discover(st.public_host or c.host, st.port, ports)

    def recent_events(self, c: Caller, limit: int = 20) -> dict[str, Any]:
        return {"events": self.store.events(limit=limit)}

    def changes(self, c: Caller, *asked: Any) -> dict[str, Any]:
        return self.store.changes.list(*asked)


class McpAuth:
    """Checks the bearer token before the MCP app sees the request."""

    def __init__(self, fastapi_app: FastAPI, mcp_app: ASGIApp):
        self.fastapi_app, self.mcp_app = fastapi_app, mcp_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        h = headers.get("authorization", "")
        got = self.fastapi_app.state.auth.check(h[7:].strip()) if h.lower().startswith("bearer ") else None
        if not got:
            resp = JSONResponse({"detail": "Send a wyk_ API key as a bearer token."}, status_code=401)
            await resp(scope, receive, send)
            return
        host = headers.get("host", "localhost").rsplit(":", 1)[0] if not headers.get("host", "").endswith("]") else headers["host"]
        reset = _caller.set(Caller(got[0], got[1], host or "localhost"))
        try:
            await self.mcp_app(dict(scope, path="/", raw_path=b"/", root_path=""), receive, send)
        finally:
            _caller.reset(reset)


def create_mcp(fastapi_app: FastAPI) -> tuple[Server, ASGIApp]:
    mcp = Server(name="WebYard", instructions=INSTRUCTIONS, stateless_http=True, streamable_http_path="/",
                  transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    tools = Tools(fastapi_app)

    def caller() -> Caller:
        c = _caller.get()
        if c is None:
            raise ToolError("Not signed in.")
        return c

    async def run(fn, *a, **kw):  # type: ignore[no-untyped-def]
        try:
            return json.dumps(await anyio.to_thread.run_sync(lambda: fn(caller(), *a, **kw)), ensure_ascii=False)
        except WebYardError as e:
            raise ToolError(e.detail) from e
        except BadTime as e:
            raise ToolError(str(e)) from e

    @mcp.tool(description="List the sites in the yard with their state (up, slow, down, unknown, paused). Optionally only one state or group, "
                          "or those added (by=updated: changed) in a time range.")
    async def list_sites(state: Annotated[str | None, Field(description="up, slow, down, unknown or paused")] = None,
                         group: str | None = None, from_: From = "", to: To = "", by: By = "") -> str:
        return await run(tools.list_sites, state, group, from_, to, by)

    @mcp.tool(description="Everything about one site: link, check settings, status, uptime and a 24 h spark line.")
    async def get_site(id: str) -> str:
        return await run(tools.get_site, id)

    @mcp.tool(description="Add a web app to the yard. check_kind is http (default), tcp or none.")
    async def add_site(name: str, url: str, group: str = "", description: str = "", check_kind: str = "",
                       links: list[dict[str, str]] | None = None) -> str:
        return await run(tools.add_site, name, url, group, description, check_kind, links)

    @mcp.tool(description="Change a site. Leave out what stays. check_kind: http, tcp or none; paused: true/false.")
    async def update_site(id: str, name: str | None = None, url: str | None = None, group: str | None = None,
                          description: str | None = None, tags: list[str] | None = None,
                          links: list[dict[str, str]] | None = None, check_kind: str | None = None,
                          paused: bool | None = None, pinned: bool | None = None, notes: str | None = None) -> str:
        return await run(tools.update_site, id, name=name, url=url, group=group, description=description, tags=tags,
                         links=links, check_kind=check_kind, paused=paused, pinned=pinned, notes=notes)

    @mcp.tool(description="Move a site to the trash (the user can restore it for 30 days).")
    async def remove_site(id: str) -> str:
        return await run(tools.remove_site, id)

    @mcp.tool(description="Check one site right now and return its fresh status.")
    async def check_site(id: str) -> str:
        try:
            return json.dumps(await tools.check_site(caller(), id), ensure_ascii=False)
        except WebYardError as e:
            raise ToolError(e.detail) from e

    @mcp.tool(description="Web servers listening on this machine, with title and server name, and whether a site already uses the port.")
    async def discover_sites() -> str:
        return json.dumps(await tools.discover_sites(caller()), ensure_ascii=False)

    @mcp.tool(description="What happened in a time range, newest first: sites that were added, edited or removed and by whom, and apps that "
                          "went down and came back. kinds: for example [\"site.down\"] or [\"site.created\", \"site.deleted\"]. actor: me, agent, "
                          "app (WebYard itself), or a name. limit: at most 200. cursor: next_cursor of the last answer, for the next page.")
    async def changes(from_: From = "", to: To = "", kinds: list[str] | None = None, actor: str = "", limit: int = 50, cursor: str = "") -> str:
        return await run(tools.changes, from_, to, kinds, actor, limit, cursor)

    @mcp.tool(description="Latest up/down events across all sites, newest first. `changes` is the same with a time range.")
    async def recent_events(limit: int = 20) -> str:
        return await run(tools.recent_events, limit)

    return mcp, McpAuth(fastapi_app, mcp.streamable_http_app())
