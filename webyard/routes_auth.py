"""Accounts, sessions and API keys."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from .auth import Auth
from .db import NotFound
from .deps import COOKIE, current, require_full_token

router = APIRouter(prefix="/api/v1")


class Register(BaseModel):
    email: str
    password: str
    name: str = ""


class Login(BaseModel):
    email: str
    password: str


class KeyIn(BaseModel):
    name: str = ""
    read_only: bool = False


class PasswordIn(BaseModel):
    current: str
    new: str


def _auth(request: Request) -> Auth:
    return request.app.state.auth


def _session(request: Request, response: Response, user: dict) -> dict[str, Any]:
    a = _auth(request)
    raw, _ = a.issue(user["id"], "session", request.headers.get("user-agent", "")[:60] or "Browser")
    response.set_cookie(COOKIE, raw, max_age=a.session_days * 86400, httponly=True, samesite="strict", path="/")
    return {"token": raw, "user": Auth.user_out(user)}


@router.get("/auth/state")
def state(request: Request) -> dict:
    a = _auth(request)
    return {"needs_owner": not a.has_users(), "registration_open": a.registration_open()}


@router.post("/auth/register")
def register(body: Register, request: Request, response: Response) -> dict:
    user = _auth(request).register(body.email, body.password, body.name)
    return _session(request, response, user)


@router.post("/auth/login")
def login(body: Login, request: Request, response: Response) -> dict:
    return _session(request, response, _auth(request).login(body.email, body.password))


@router.post("/auth/logout")
def logout(request: Request, response: Response) -> dict:
    user, token = current(request)
    if token["kind"] == "session":
        _auth(request).revoke(user["id"], token["id"])
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.post("/auth/logout-all")
def logout_all(request: Request, response: Response) -> dict:
    user, _ = require_full_token(request)
    _auth(request).revoke_all(user["id"])
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request) -> dict:
    return {"user": Auth.user_out(current(request)[0])}


@router.post("/auth/password")
def password(body: PasswordIn, request: Request) -> dict:
    user, token = require_full_token(request)
    _auth(request).change_password(user["id"], body.current, body.new, token["id"] if token["kind"] == "session" else None)
    return {"ok": True}


@router.get("/keys")
def keys(request: Request) -> dict:
    user, _ = current(request)
    return {"keys": [Auth.key_out(t) for t in _auth(request).keys(user["id"])]}


@router.post("/keys")
def make_key(body: KeyIn, request: Request) -> dict:
    user, _ = require_full_token(request)
    raw, row = _auth(request).issue(user["id"], "key", body.name, body.read_only)
    return {"key": Auth.key_out(row), "token": raw}


@router.delete("/keys/{key_id}")
def delete_key(key_id: str, request: Request) -> dict:
    user, _ = require_full_token(request)
    if not _auth(request).revoke(user["id"], key_id, "key"):
        raise NotFound("No such key.")
    return {"ok": True}
