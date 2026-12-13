"""Request dependencies: who is calling, and what they may do."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Request

from .db import Forbidden, Unauthorized

COOKIE = "wys"
CSRF_HEADER = "x-webyard"


@dataclass(frozen=True)
class Actor:
    """Who did something, for the activity log."""

    who: str
    via: str            # web | api | mcp


def bearer(request: Request) -> str | None:
    h = request.headers.get("authorization") or ""
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return request.cookies.get(COOKIE)


def current(request: Request) -> tuple[dict[str, Any], dict[str, Any]]:
    """(user, token) for the caller, or 401."""
    cached = getattr(request.state, "auth_pair", None)
    if cached:
        return cached
    got = request.app.state.auth.check(bearer(request))
    if not got:
        raise Unauthorized("Sign in first.")
    request.state.auth_pair = got
    return got


def current_user(request: Request) -> dict[str, Any]:
    return current(request)[0]


def actor_of(user: dict[str, Any], token: dict[str, Any]) -> Actor:
    if token["kind"] == "key":
        return Actor(token["name"] or "API key", "api")
    return Actor(user.get("name") or user["email"], "web")


def require_full_token(request: Request) -> tuple[dict[str, Any], dict[str, Any]]:
    """Account changes (keys, password): any role, but not with a read-only key."""
    user, token = current(request)
    if token["read_only"]:
        raise Forbidden("This API key is read-only.")
    return user, token


def require_write(request: Request) -> tuple[dict[str, Any], Actor]:
    """Changing sites: the owner, and not with a read-only key."""
    user, token = require_full_token(request)
    if user["role"] != "owner":
        raise Forbidden("Only the owner can change sites.")
    return user, actor_of(user, token)


def read_actor(request: Request) -> Actor:
    user, token = current(request)
    return actor_of(user, token)
