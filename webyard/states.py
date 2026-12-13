"""The state machine and the small value types around a check. Pure functions, no I/O."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .db import Invalid

STATES = ("up", "slow", "down", "unknown", "paused")

DEFAULT_CHECK: dict[str, Any] = {
    "kind": "http", "target": "", "expect": "200-399", "keyword": "",
    "interval_s": 30, "timeout_s": 5, "slow_ms": 1500, "fail_threshold": 2,
}


@dataclass
class Result:
    """What one check found."""

    ok: bool
    ms: int | None = None
    code: int | None = None
    message: str = ""
    title: str = ""
    page: bytes | None = None      # first bytes of the body (for the icon finder), never stored
    final_url: str = ""


def parse_expect(expect: str) -> list[tuple[int, int]]:
    """"200-399" or "200,401" or "200-299,401" → [(200, 399)] …"""
    out: list[tuple[int, int]] = []
    for part in (expect or "").replace(" ", "").split(","):
        if not part:
            continue
        try:
            lo, _, hi = part.partition("-")
            a, b = int(lo), int(hi or lo)
        except ValueError:
            raise Invalid(f"“{expect}” isn't a list of status codes like 200-399 or 200,401.") from None
        if not (100 <= a <= b <= 599):
            raise Invalid(f"“{expect}” isn't a list of status codes like 200-399 or 200,401.")
        out.append((a, b))
    if not out:
        raise Invalid("Say which status codes count as up, for example 200-399.")
    return out


def code_ok(code: int, expect: str) -> bool:
    return any(a <= code <= b for a, b in parse_expect(expect))


def apply_result(prev: dict[str, Any], res: Result, check: dict[str, Any], now: float) -> dict[str, Any]:
    """New status after a check.

    prev: state, since, fails, latency_ms, http_status, message, title.
    A failure keeps the previous state until `fail_threshold` failures in a row, then it is "down".
    """
    new = dict(prev, checked_at=now)
    if res.ok:
        state = "slow" if res.ms is not None and res.ms > int(check["slow_ms"]) else "up"
        new.update(state=state, fails=0, latency_ms=res.ms, http_status=res.code,
                   message=f"Slow: answered in {res.ms} ms" if state == "slow" else "",
                   title=res.title or prev.get("title", "") if check["kind"] == "http" else prev.get("title", ""))
    else:
        fails = int(prev.get("fails") or 0) + 1
        new["fails"] = fails
        if fails >= int(check["fail_threshold"]):
            new.update(state="down", latency_ms=None, http_status=res.code, message=res.message)
    if new["state"] != prev["state"]:
        new["since"] = now
    return new
