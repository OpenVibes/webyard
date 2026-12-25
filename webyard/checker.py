"""The checker: one asyncio task that checks every site on its own (jittered) interval, 16 at a time."""

from __future__ import annotations

import asyncio
import errno
import html
import logging
import random
import re
import socket
import time
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

import httpx

from . import icons
from .bus import Bus
from .states import Result, code_ok
from .store import Store, check_target

log = logging.getLogger("webyard.checker")

USER_AGENT = "WebYard/0.1 (uptime check)"
HEAD_BYTES = 64 * 1024
BODY_BYTES = 512 * 1024          # read this far when a keyword must be found
TITLE_RE = re.compile(rb"<title[^>]*>(.*?)</title\s*>", re.I | re.S)

Probe = Callable[[dict[str, Any]], Awaitable[Result]]


def find_title(head: bytes) -> str:
    m = TITLE_RE.search(head[:HEAD_BYTES])
    if not m:
        return ""
    return " ".join(html.unescape(m.group(1).decode("utf-8", "replace")).split())[:200]


def describe_error(e: BaseException, timeout: float = 0) -> str:
    """A short human reason for a failed connection."""
    if isinstance(e, (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException)):
        return f"Timed out after {timeout:g} s"
    seen: set[int] = set()
    cur: BaseException | None = e
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, ConnectionRefusedError) or getattr(cur, "errno", None) == errno.ECONNREFUSED:
            return "Connection refused"
        if isinstance(cur, socket.gaierror):
            return "Name not found"
        if isinstance(cur, ConnectionResetError):
            return "Connection reset"
        if getattr(cur, "errno", None) in (errno.ENETUNREACH, errno.EHOSTUNREACH):
            return "Host unreachable"
        cur = cur.__cause__ or cur.__context__
    if isinstance(e, httpx.RemoteProtocolError):
        return "Not a valid web server answer"
    if isinstance(e, (httpx.InvalidURL, httpx.UnsupportedProtocol)):
        return "Bad address"
    text = str(e).strip() or type(e).__name__
    return text[:120]


async def probe_http(client: httpx.AsyncClient, url: str, check: dict[str, Any]) -> Result:
    timeout = float(check["timeout_s"])
    need = BODY_BYTES if check.get("keyword") else HEAD_BYTES
    t0 = time.monotonic()
    try:
        async with asyncio.timeout(timeout):
            async with client.stream("GET", url, timeout=timeout) as r:
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) >= need:
                        break
                code, final = r.status_code, str(r.url)
        ms = int((time.monotonic() - t0) * 1000)
    except Exception as e:  # noqa: BLE001 - every failure is a result, never a crash
        return Result(False, message=describe_error(e, timeout))
    head = bytes(body[:HEAD_BYTES])
    title = find_title(head)
    if not code_ok(code, check["expect"]):
        return Result(False, ms=ms, code=code, message=f"HTTP {code}", title=title)
    kw = check.get("keyword")
    if kw and kw.lower().encode() not in bytes(body).lower():
        return Result(False, ms=ms, code=code, message="Keyword not found", title=title)
    return Result(True, ms=ms, code=code, title=title, page=head, final_url=final)


async def probe_tcp(target: str, check: dict[str, Any]) -> Result:
    timeout = float(check["timeout_s"])
    host, _, port = target.rpartition(":")
    t0 = time.monotonic()
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(host.strip("[]"), int(port)), timeout)
    except Exception as e:  # noqa: BLE001
        return Result(False, message=describe_error(e, timeout))
    ms = int((time.monotonic() - t0) * 1000)
    w.close()
    try:
        await w.wait_closed()
    except Exception:  # noqa: BLE001
        pass
    return Result(True, ms=ms)


class Checker:
    def __init__(self, store: Store, bus: Bus, *, clock: Callable[[], float] = time.time, probe: Probe | None = None,
                 concurrency: int = 16, fetch_icons: bool = True, rng: random.Random | None = None):
        self.store, self.bus, self.clock = store, bus, clock
        self.custom_probe = probe
        self.concurrency, self.fetch_icons = concurrency, fetch_icons
        self.rng = rng or random.Random()
        self._client: httpx.AsyncClient | None = None
        self._sem: asyncio.Semaphore | None = None
        self.due: dict[str, float] = {}
        self.busy: set[str] = set()
        self.published: dict[str, tuple[tuple, float]] = {}
        self.running_checks = 0          # how many probes run right now (for tests)
        self.max_running = 0

    # ------------------------------------------------------------------ probing

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                follow_redirects=True, verify=False, headers={"User-Agent": USER_AGENT},
                limits=httpx.Limits(max_connections=64, max_keepalive_connections=0))
        return self._client

    async def aclose(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def probe(self, site: dict[str, Any]) -> Result:
        if self.custom_probe:
            return await self.custom_probe(site)
        check = site["check"]
        target = check_target(site["url"], check)
        if check["kind"] == "tcp":
            return await probe_tcp(target, check)
        return await probe_http(self.client, target, check)

    # ------------------------------------------------------------------ one check

    async def check_site(self, site_id: str) -> dict[str, Any] | None:
        """Check one site now and store the result. Returns the updated site (None if it can't be checked)."""
        sites = await asyncio.to_thread(self.store.checkable)
        site = next((s for s in sites if s["id"] == site_id), None)
        if site is None:
            return None
        if self._sem is None:
            self._sem = asyncio.Semaphore(self.concurrency)
        async with self._sem:
            self.running_checks += 1
            self.max_running = max(self.max_running, self.running_checks)
            try:
                res = await self.probe(site)
            finally:
                self.running_checks -= 1
        done = await asyncio.to_thread(self.store.record_check, site_id, res, self.clock())
        if done is None:
            return None
        out, ev = done
        self._publish(site_id, out, ev)
        if res.ok and self.fetch_icons and site["check"]["kind"] == "http":
            await self._icon(site, res)
        return out

    def _publish(self, site_id: str, site: dict[str, Any], ev: dict[str, Any] | None) -> None:
        st = site["status"]
        key = (st["state"], (st["latency_ms"] or 0) // 50, st["http_status"])
        now = self.clock()
        last = self.published.get(site_id)
        # (the store already published the state-change event itself)
        if ev is not None or last is None or last[0] != key or now - last[1] >= 60:
            self.published[site_id] = (key, now)
            self.bus.publish("status", {"id": site_id, "status": st})

    async def _icon(self, site: dict[str, Any], res: Result) -> None:
        try:
            if not await asyncio.to_thread(self.store.due_icon, site["id"], self.clock()):
                return
            base = res.final_url or check_target(site["url"], site["check"])
            page = res.page
            if site["check"].get("target"):          # a health endpoint has no icon: ask the app's own page
                base, page = await icons.fetch_page(self.client, site["url"])
            png = await icons.fetch_auto(self.client, base, page)
            if png:
                from .db import NotFound
                try:
                    await asyncio.to_thread(self.store.save_icon, site["id"], png, False)
                except NotFound:
                    pass
        except Exception:  # noqa: BLE001 - icons are a nicety
            log.exception("icon fetch failed for %s", site["id"])

    # ------------------------------------------------------------------ the loop

    def schedule(self, sites: list[dict[str, Any]], now: float) -> list[str]:
        """Ids due now; also forgets removed sites and gives new ones a first (spread-out) turn."""
        live = {s["id"]: s for s in sites}
        for gone in set(self.due) - set(live):
            self.due.pop(gone, None)
            self.published.pop(gone, None)
        ready = []
        for sid, s in live.items():
            if sid not in self.due:
                self.due[sid] = now + self.rng.uniform(0, 2)
            if self.due[sid] <= now and sid not in self.busy:
                ready.append(sid)
        return ready

    def reschedule(self, site_id: str, interval: float, now: float) -> None:
        self.due[site_id] = now + interval * self.rng.uniform(0.9, 1.1)

    async def _run_one(self, site_id: str, interval: float) -> None:
        self.busy.add(site_id)
        try:
            await self.check_site(site_id)
        except Exception:  # noqa: BLE001
            log.exception("check of %s crashed", site_id)
        finally:
            self.busy.discard(site_id)
            self.reschedule(site_id, interval, self.clock())

    def kick(self, site_id: str) -> None:
        """Check this site as soon as possible (a new or edited site)."""
        self.due[site_id] = 0

    async def run(self) -> None:
        tasks: set[asyncio.Task] = set()
        try:
            while True:
                try:
                    sites = await asyncio.to_thread(self.store.checkable)
                    by_id = {s["id"]: s for s in sites}
                    for sid in self.schedule(sites, self.clock()):
                        t = asyncio.create_task(self._run_one(sid, by_id[sid]["check"]["interval_s"]))
                        tasks.add(t)
                        t.add_done_callback(tasks.discard)
                except Exception:  # noqa: BLE001
                    log.exception("checker tick failed")
                await asyncio.sleep(1)
        finally:
            for t in tasks:
                t.cancel()
            await self.aclose()
