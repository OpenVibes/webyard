from __future__ import annotations

import asyncio

import pytest

from webyard.db import WebYardError
from webyard.mcp_tools import Caller, Tools

from .conftest import H


@pytest.fixture
def tools(owner):
    app = owner.app
    auth = app.state.auth
    user = auth.find_user("owner@example.com")
    _, full = auth.issue(user["id"], "key", "agent", False)
    _, ro = auth.issue(user["id"], "key", "viewer", True)
    return Tools(app), Caller(user, full), Caller(user, ro), app


def test_add_list_get_update_remove(tools):
    t, full, ro, app = tools
    s = t.add_site(full, "Surflex", "http://100.64.0.1:8830/", group="Media", description="Movies", check_kind="tcp",
                   links=[{"label": "Docs", "url": "http://100.64.0.1:8830/docs"}])
    assert s["id"] == "surflex" and s["check"]["kind"] == "tcp" and s["links"][0]["label"] == "Docs"
    assert app.state.checker.due["surflex"] == 0                    # checked soon
    lst = t.list_sites(ro)
    assert lst["summary"]["total"] == 1 and lst["sites"][0]["state"] == "unknown"
    assert t.list_sites(ro, state="down")["sites"] == [] and t.list_sites(ro, group="Media")["sites"][0]["id"] == "surflex"
    assert t.get_site(ro, "surflex")["name"] == "Surflex"
    up = t.update_site(full, "surflex", name="Surflex 2", paused=True, check_kind="http", group=None)
    assert up["name"] == "Surflex 2" and up["status"]["state"] == "paused" and up["check"]["kind"] == "http" and up["group"] == "Media"
    assert t.remove_site(full, "surflex")["ok"] is True
    assert t.list_sites(ro)["sites"] == []
    with pytest.raises(WebYardError):
        t.remove_site(full, "surflex")      # already in the trash


def test_activity_records_mcp_and_key_name(tools, owner):
    t, full, ro, app = tools
    t.add_site(full, "A", "http://a.example/")
    a = owner.get("/api/v1/activity").json()["activity"][0]
    assert (a["via"], a["who"], a["action"]) == ("mcp", "agent", "added")


def test_read_only_key_cannot_change(tools):
    t, full, ro, _ = tools
    t.add_site(full, "A", "http://a.example/")
    for call in (lambda: t.add_site(ro, "B", "http://b.example/"), lambda: t.update_site(ro, "a", name="Z"),
                 lambda: t.remove_site(ro, "a")):
        with pytest.raises(WebYardError):
            call()
    assert t.list_sites(ro)["summary"]["total"] == 1


def test_bad_input_is_a_sentence(tools):
    t, full, *_ = tools
    with pytest.raises(WebYardError) as e:
        t.add_site(full, "A", "not a url")
    assert "web address" in e.value.detail


def test_check_site_and_events(tools):
    t, full, ro, app = tools
    from webyard.states import Result

    async def probe(site):
        return Result(False, message="Connection refused")
    app.state.checker.custom_probe = probe
    t.add_site(full, "A", "http://100.64.0.1:1/")
    t.update_site(full, "a", check={"fail_threshold": 1})

    async def go():
        return await t.check_site(ro, "a")                      # read-only keys may check
    s = asyncio.run(go())
    assert s["status"]["state"] == "down"
    ev = t.recent_events(ro, 5)["events"]
    assert ev[0]["to"] == "down" and ev[0]["site_id"] == "a"
    with pytest.raises(WebYardError):
        asyncio.run(t.check_site(ro, "missing"))


def test_discover_sites(tools):
    t, full, ro, app = tools
    r = asyncio.run(t.discover_sites(Caller(ro.user, ro.token, "100.64.0.1")))
    assert r["host"] == "100.64.0.1" and isinstance(r["candidates"], list)


def test_mcp_endpoint_needs_bearer_key(owner):
    assert owner.post("/mcp", json={}, headers=H).status_code == 401
    init = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    tok = owner.post("/api/v1/keys", json={"name": "k"}, headers=H).json()["token"]
    r = owner.post("/mcp/", json=init, headers={"Authorization": f"Bearer {tok}", "Accept": "application/json, text/event-stream"})
    assert r.status_code == 200 and "list_sites" in r.text and "recent_events" in r.text
