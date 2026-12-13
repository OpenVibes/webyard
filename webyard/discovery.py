"""Find web apps on this machine: listening TCP sockets from /proc/net/tcp and /proc/net/tcp6."""

from __future__ import annotations

import asyncio
import ipaddress
from pathlib import Path
from typing import Any

import httpx

from .checker import USER_AGENT, find_title

SKIP_PORTS = {22, 53, 139, 445, 631}
LISTEN = "0A"


def _addr(hexaddr: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """/proc prints each 32-bit word of the address in host (little-endian) byte order."""
    raw = bytes.fromhex(hexaddr)
    if len(raw) == 4:
        return ipaddress.IPv4Address(raw[::-1])
    return ipaddress.IPv6Address(b"".join(raw[i:i + 4][::-1] for i in range(0, 16, 4)))


def parse_proc_net_tcp(text: str) -> list[tuple[str, int]]:
    """[(bind address, port)] of the sockets in LISTEN state."""
    out = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 4 or parts[3] != LISTEN:
            continue
        try:
            host, _, port = parts[1].partition(":")
            out.append((str(_addr(host)), int(port, 16)))
        except ValueError:
            continue
    return out


def _loopback(addr: str) -> bool:
    ip = ipaddress.ip_address(addr)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback


def exposed_ports(sockets: list[tuple[str, int]], own_port: int | None = None) -> list[tuple[int, str]]:
    """[(port, bind)] sorted by port: not loopback-only, not a skipped port, one entry per port."""
    best: dict[int, str] = {}
    for addr, port in sockets:
        if _loopback(addr) or port in SKIP_PORTS or port == own_port:
            continue
        # prefer showing "0.0.0.0" over "::" over a specific address when a port is bound several ways
        rank = lambda a: 0 if a == "0.0.0.0" else 1 if a == "::" else 2  # noqa: E731
        if port not in best or rank(addr) < rank(best[port]):
            best[port] = addr
    return sorted(best.items())


def read_listeners(root: Path = Path("/proc/net")) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for name in ("tcp", "tcp6"):
        try:
            out += parse_proc_net_tcp((root / name).read_text())
        except OSError:
            pass
    return out


async def probe_port(client: httpx.AsyncClient, port: int) -> dict[str, str] | None:
    """GET http://127.0.0.1:<port>/ → {"title","server"}; None when it doesn't speak HTTP."""
    try:
        async with asyncio.timeout(2):
            async with client.stream("GET", f"http://127.0.0.1:{port}/", timeout=2) as r:
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) >= 64 * 1024:
                        break
                return {"title": find_title(bytes(body)), "server": r.headers.get("server", "")[:80]}
    except Exception:  # noqa: BLE001
        return None


def host_part(host: str) -> str:
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


async def discover(host: str, own_port: int, site_ports: dict[int, str], root: Path = Path("/proc/net"),
                   probe=probe_port) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """`site_ports`: port → id of the site already using it."""
    ports = exposed_ports(await asyncio.to_thread(read_listeners, root), own_port)
    sem = asyncio.Semaphore(16)
    async with httpx.AsyncClient(follow_redirects=False, headers={"User-Agent": USER_AGENT}) as client:
        async def one(port: int) -> dict[str, str] | None:
            async with sem:
                return await probe(client, port)

        found = await asyncio.gather(*(one(p) for p, _ in ports))
    candidates = [{"port": port, "bind": bind, "url": f"http://{host_part(host)}:{port}/", "title": info["title"],
                   "server": info["server"], "site_id": site_ports.get(port)}
                  for (port, bind), info in zip(ports, found) if info is not None]
    return {"host": host, "candidates": candidates}
