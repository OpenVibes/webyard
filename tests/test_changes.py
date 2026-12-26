"""Times and `changes` (docs/CHANGES.md), and that nothing an older client reads has changed.

data/ holds a made-up yard saved by 0.1.0, and what 0.1.0 answered for it.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from webyard.app import create_app
from webyard.config import Settings
from webyard.states import Result

from .conftest import ACTOR, H, add, png

DATA = Path(__file__).parent / "data"
API = "/api/v1"
HOUR, DAY = 3600, 86400
UP, DOWN = Result(True, 20, 200), Result(False, None, 502, "HTTP 502")


@pytest.fixture(scope="module")
def was():
    return json.loads((DATA / "webyard-0.1.0-answers.json").read_text())


class World:
    """A server with its owner signed in, an agent's key and a read-only key, on a clock of its own."""

    def __init__(self, folder: Path, clock, register: bool = True, **settings):
        self.app = create_app(Settings(data=folder, run_checker=False, **settings))
        self.store, self.clock = self.app.state.store, clock
        self.store.clock = clock
        auth = self.app.state.auth
        if register:
            auth.register("owner@example.com", "correct-horse-1", "Sam")
        uid = auth.find_user("owner@example.com")["id"]

        def client(kind, name, read_only=False):
            return TestClient(self.app, headers={"Authorization": "Bearer " + auth.issue(uid, kind, name, read_only)[0], **H})
        self.me, self.agent, self.reader = client("session", "Web"), client("key", "claude-code"), client("key", "reader", True)

    def do(self, method, path, body=None, who=None, status=200):
        r = (who or self.me).request(method, API + path, json=body)
        assert r.status_code == status, r.text
        return r.json()

    def get(self, path, status=200):
        return self.do("GET", path, who=self.reader, status=status)

    def changes(self, query="limit=200"):
        return self.get("/changes?" + query)["changes"]

    def said(self, query="limit=200"):
        return [(c["kind"].removeprefix("webyard.site."), c["object"], c["title"], c["summary"], c["actor"]["type"]) for c in self.changes(query)]

    def rpc(self, method, params, who=None):
        r = (who or self.reader).post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                      headers={"Accept": "application/json, text/event-stream"})
        return json.loads(r.text.split("data: ", 1)[1] if "data: " in r.text else r.text)["result"]

    def tool(self, tool, who=None, **args):
        r = self.rpc("tools/call", {"name": tool, "arguments": args}, who)
        return r["content"][0]["text"] if r.get("isError") else json.loads(r["content"][0]["text"])


@pytest.fixture
def w(tmp_path, clock, monkeypatch):
    monkeypatch.setattr("webyard.changes.time", SimpleNamespace(time=clock))
    return World(tmp_path / "data", clock)


@pytest.fixture
def old(tmp_path, clock, monkeypatch, was):
    """The yard of 0.1.0, opened by this version, at the moment its answers were recorded."""
    clock.t = was["now"]
    monkeypatch.setattr("webyard.changes.time", SimpleNamespace(time=clock))
    (tmp_path / "data").mkdir()
    shutil.copy(DATA / "webyard-0.1.0.db", tmp_path / "data" / "webyard.sqlite")
    return World(tmp_path / "data", clock, register=False)


def added(was, now, where=""):
    """Everything old must still be there and equal; gives the names of the fields that came along."""
    if isinstance(was, dict):
        assert isinstance(now, dict) and set(was) <= set(now), where
        return (set(now) - set(was)).union(*(added(was[k], now[k], f"{where}.{k}") for k in was))
    if isinstance(was, list):
        assert isinstance(now, list) and len(was) == len(now), where
        return set().union(*(added(a, b, f"{where}[{i}]") for i, (a, b) in enumerate(zip(was, now))))
    assert was == now, where
    return set()


# ---------------------------------------------------------------- older clients, older databases

def test_every_old_answer_is_still_there(old, was):
    for path, before in was["rest"].items():
        assert added(before, old.get(path), path) <= {"deleted_at"}, path
    for path in ("/sites", "/events", "/activity", "/export"):
        assert old.get(path) == was["rest"][path]
    with old.me:
        for name, args, before in was["mcp"]:
            assert added(before, old.tool(name, **args), name) <= {"created_at", "updated_at"}, name
        now = {t["name"]: set(t["inputSchema"].get("properties", {})) for t in old.rpc("tools/list", {})["tools"]}
    assert set(now) - set(was["tools"]) == {"changes"}
    assert all(set(args) <= now[n] <= set(args) | {"from", "to", "by"} for n, args in was["tools"].items())


def test_the_database_only_gains(old):
    def shape(path):
        with sqlite3.connect(path) as c:
            tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            return {t: {(r[1], r[2], r[3]) for r in c.execute(f"PRAGMA table_info({t})")} for t in tables}

    before, after = shape(DATA / "webyard-0.1.0.db"), shape(old.store.db.path)
    assert set(after) - set(before) == {"changes"}
    assert all(cols <= after[t] and not any(c[2] for c in after[t] - cols) for t, cols in before.items())


def test_changes_reads_the_old_lists(old):
    films, tide, wiki, bells, lamp = ("site:" + i for i in ("moss-films", "tide-notes", "old-wiki", "bells", "lamp"))
    assert old.said()[::-1] == [
        ("created", films, "Moss films", "New site", "me"),
        ("created", tide, "Tide notes", "New site", "agent"),
        ("created", wiki, "Old wiki", "New site", "me"),
        ("updated", tide, "Tide notebook", "Edited", "me"),
        ("updated", films, "Moss films", "Edited", "agent"),
        ("down", films, "Moss films", "HTTP 502", "app"),
        ("up", films, "Moss films", "Back after 14 minutes", "app"),
        ("updated", films, "Moss films", "New icon", "me"),
        ("updated", films, "Moss films", "Icon back to the site's own", "me"),
        ("updated", tide, "Tide notebook", "Edited", "me"),
        ("updated", tide, "Tide notebook", "Edited", "me"),
        ("deleted", wiki, "Old wiki", "Moved to the trash", "me"),
        ("restored", wiki, "Old wiki", "Back from the trash", "me"),
        ("deleted", wiki, "Old wiki", "Moved to the trash", "me"),
        ("purged", wiki, "Old wiki", "Deleted for good", "me"),
        ("created", bells, "Bells", "New site", "me"),
        ("deleted", bells, "Bells", "Moved to the trash", "me"),
        ("reordered", "", "The sites", "New order", "me"),
        ("imported", "", "1 site", "1 new, 0 updated", "me"),
        ("down", lamp, "Lamp", "HTTP 502", "app"),
        ("up", lamp, "Lamp", "Back after 11 minutes", "app"),
        ("down", lamp, "Lamp", "HTTP 502", "app"),
        ("up", lamp, "Lamp", "Back after 11 minutes", "app"),
        ("flapping", lamp, "Lamp", "Keeps going down and coming back", "app"),
        ("up", lamp, "Lamp", "Up for an hour now, after going down again and again", "app"),
        ("down", lamp, "Lamp", "HTTP 502", "app")]
    rows = old.changes()
    assert "my-server" not in json.dumps(rows) and [c["title"] for c in rows if c["quiet"]] == ["Moss films"] * 2
    assert rows[-1] == {"id": 1, "at": "2026-12-01T04:40:00+00:00", "kind": "webyard.site.created", "object": films, "title": "Moss films",
                        "summary": "New site", "quiet": False, "actor": {"type": "me", "name": "Sam", "via": "web"}}
    assert rows[-2]["actor"] == {"type": "agent", "name": "claude-code", "via": "mcp"}
    assert rows[0]["actor"] == {"type": "app", "name": "WebYard", "via": "system"}


def test_what_an_older_version_wrote_in_between(old):
    db, n = old.store.db, len(old.changes())
    db.x("INSERT INTO activity(at,who,via,action,site_id,summary) VALUES(1796200000,'Sam','web','added','x','Added Moss')")
    db.x("INSERT INTO events(site_id,site_name,at,from_state,to_state,message) VALUES('x','Moss',1796200060,'unknown','down','HTTP 500')")
    old.do("PATCH", "/sites/lamp", {"name": "Lamp"})                    # changes nothing, so no line, now or after a restart
    old.clock.t = 1796200100
    again = World(old.store.data, old.clock, register=False)
    assert again.said()[:2] == [("down", "site:x", "Moss", "HTTP 500", "app"), ("created", "site:x", "Moss", "New site", "me")]
    assert len(again.changes()) == n + 2 == len(World(old.store.data, old.clock, register=False).changes())


# ---------------------------------------------------------------- ranges

def test_ranges_on_every_list(old):
    def ids(path):
        return [s["id"] for s in old.get(path)["sites"]]
    assert ids("/sites?from=2026-12-01T04:45") == ["tide-notes", "lamp"] and ids("/sites?to=2026-12-01T04:45") == ["moss-films"]
    assert ids("/sites?by=updated&from=2026-12-01T06:30&to=2026-12-01T06:50") == ["tide-notes"] and ids("/sites?from=2026-12-02") == []
    assert ids("/sites?trash=1&by=updated&from=2026-12-01T07:40") == ["bells"] == ids("/sites?trash=1&from=2026-12-01T07:30")
    assert old.get("/sites?from=2026-12-02")["summary"]["total"] == 3
    assert len(old.get("/events?from=2026-12-01T05:30&to=2026-12-01T05:50")["events"]) == 2 and old.get("/events?site=lamp&to=2026-12-01T05:00")["events"] == []
    assert [a["action"] for a in old.get("/activity?from=2026-12-01T07:50")["activity"]] == ["imported", "reordered"]
    for path in ("/sites", "/events", "/activity", "/changes"):
        assert "last 7 days" in old.get(path + "?from=someday", status=400)["detail"], path
    old.get("/sites?by=price", status=400)


def test_filters_and_pages(old):
    assert len(old.changes("kinds=site.down")) == 4 == len(old.changes("kinds=webyard.site.down"))
    assert {c["kind"] for c in old.changes("kinds=site.purged,site.flapping")} == {"webyard.site.purged", "webyard.site.flapping"}
    assert old.changes("kinds=sit") == [] and len(old.changes("actor=agent")) == 2 and len(old.changes("actor=app")) == 9
    assert len(old.changes("from=2026-12-01T08:10&to=2026-12-01T09:00")) == 5
    seen, cursor = [], ""
    while cursor is not None:
        page = old.get(f"/changes?limit=4&cursor={cursor}")
        seen += page["changes"]
        cursor = page["next_cursor"]
    assert seen == old.changes() and len(seen) == 26
    old.get("/changes?cursor=nope", status=400)
    assert TestClient(old.app).get(API + "/changes").status_code == 401


def test_today_follows_the_zone(old):
    w = World(old.store.data, old.clock, register=False, tz="Pacific/Auckland")     # 11:00 UTC is midnight there
    assert w.changes("limit=1")[0]["at"] == "2026-12-02T03:58:00+13:00"
    assert w.said("from=2026-12-02")[0][0] == "down" and len(w.changes("from=2026-12-02")) == 1


# ---------------------------------------------------------------- what people and agents do

def test_what_was_done(w):
    a = w.do("POST", "/sites", {"name": "Moss films", "url": "http://my-server:8830/"}, w.agent)["site"]["id"]
    b = w.do("POST", "/sites", {"name": "Lamp", "url": "http://my-server:8500/"})["site"]["id"]
    for body in ({"name": "Moss"}, {"url": "http://my-server:1/", "group": "Media"}, {"paused": True}, {"paused": False}, {"pinned": True},
                 {"icon": {"kind": "emoji", "value": "M"}}, {"name": "Moss", "pinned": True}):
        w.do("PATCH", f"/sites/{a}", body)
    w.me.put(f"{API}/sites/{a}/icon", files={"file": ("i.png", png())}).raise_for_status()
    w.do("POST", "/sites/reorder", {"ids": [a, b]})                 # as it is already
    w.do("POST", "/sites/reorder", {"ids": [b, a]})
    w.do("DELETE", f"/sites/{b}")
    w.do("POST", f"/sites/{b}/restore")
    w.do("DELETE", f"/sites/{b}")
    w.do("DELETE", f"/sites/{b}?forever=1")
    moss, lamp = f"site:{a}", f"site:{b}"
    assert w.said()[::-1] == [
        ("created", moss, "Moss films", "New site", "agent"),
        ("created", lamp, "Lamp", "New site", "me"),
        ("updated", moss, "Moss", "Renamed, was Moss films", "me"),
        ("updated", moss, "Moss", "Changed the address and the group", "me"),
        ("updated", moss, "Moss", "Paused", "me"),
        ("updated", moss, "Moss", "Checked again", "me"),
        ("updated", moss, "Moss", "Pinned", "me"),
        ("updated", moss, "Moss", "Changed the icon", "me"),
        ("updated", moss, "Moss", "New icon", "me"),
        ("reordered", "", "The sites", "New order", "me"),
        ("deleted", lamp, "Lamp", "Moved to the trash", "me"),
        ("restored", lamp, "Lamp", "Back from the trash", "me"),
        ("deleted", lamp, "Lamp", "Moved to the trash", "me"),
        ("purged", lamp, "Lamp", "Deleted for good", "me")]
    assert [c["summary"] for c in w.changes() if c["quiet"]] == ["New icon", "Changed the icon"]
    assert "my-server" not in json.dumps(w.changes()) and len(w.get("/activity")["activity"]) == 16
    first = w.get("/changes?limit=5")                               # all of this happened within one second
    assert first["changes"] + w.changes(f"limit=200&cursor={first['next_cursor']}") == w.changes()


def test_an_import_tells_about_each_site(w):
    for name in ("Moss", "Lamp", "Tide"):
        w.do("POST", "/sites", {"name": name, "url": "http://my-server/"})
    n = len(w.changes())
    sites = [{"name": "Moss", "url": "http://my-server/"}, {"name": "Lamp", "url": "http://my-server:2/"}, {"name": "Bells", "url": "http://my-server:3/"}]
    w.do("POST", "/import", {"mode": "replace", "sites": sites})
    assert w.said()[:-n] == [("deleted", "site:tide", "Tide", "Moved to the trash, wasn't in the import", "me"),
                             ("created", "site:bells", "Bells", "New site, imported", "me"),
                             ("updated", "site:lamp", "Lamp", "Changed the address, imported", "me")]


def test_the_trash_empties_itself_and_that_stays_known_for_30_days(w):
    w.do("POST", "/sites", {"name": "Moss", "url": "http://my-server/"})
    w.do("DELETE", "/sites/moss")
    w.clock.advance(31 * DAY)
    assert w.store.purge_trash() == 1
    assert w.said("limit=1") == [("purged", "site:moss", "Moss", "Deleted for good after 30 days in the trash", "app")]
    w.clock.advance(31 * DAY)
    assert w.said("kinds=site.purged") == [] and w.store.db.val("SELECT COUNT(*) FROM changes") == 3
    w.store.prune()
    assert w.store.db.val("SELECT COUNT(*) FROM changes") == 2


# ---------------------------------------------------------------- down and back

def run(store, clock, plan, every=30):
    """Check once per `every` seconds: "u", "d" or "s" (slow)."""
    for c in plan:
        store.record_check("surflex", {"u": UP, "d": DOWN, "s": Result(True, 9000, 200)}[c])
        clock.advance(every)


def states(store):
    return [(c["kind"].removeprefix("webyard.site."), c["summary"]) for c in reversed(store.changes.list(limit=200)["changes"]) if c["actor"]["type"] == "app"]


def test_only_down_and_back_are_changes(store, clock):
    add(store)
    run(store, clock, "uusuuduu")                                   # slow once, one failed check: not down yet
    assert states(store) == [] and len(store.events()) == 3
    run(store, clock, "ddddddsuuu")
    assert states(store) == [("down", "HTTP 502"), ("up", "Back after 2 minutes")]
    run(store, clock, "uu" * 500)
    assert len(states(store)) == 2


def test_a_flapping_app_does_not_fill_the_log(store, clock):
    add(store)
    run(store, clock, "dduu" * 400)                                 # 13 hours of going down every two minutes
    assert states(store) == [("down", "HTTP 502"), ("up", "Back after a moment"), ("down", "HTTP 502"), ("up", "Back after a moment"),
                             ("flapping", "Keeps going down and coming back")]
    assert len(store.events(limit=500)) == 500                      # the events list keeps them all
    run(store, clock, "u" * 118)                                    # 59 and a half minutes since it came back
    assert len(states(store)) == 5
    run(store, clock, "u" * 5)
    assert states(store)[5:] == [("up", "Up for an hour now, after going down again and again")]
    clock.advance(DAY)
    run(store, clock, "dd")
    assert states(store)[6:] == [("down", "HTTP 502")]


def test_it_can_end_up_down(store, clock):
    add(store)
    run(store, clock, "dduu" * 3 + "d" * 200)
    assert states(store)[-2:] == [("flapping", "Keeps going down and coming back"), ("down", "Down for an hour now, after going down again and again")]
    run(store, clock, "uu")
    assert states(store)[-1][0] == "up"


def test_pausing_is_what_a_person_did(store, clock):
    add(store)
    run(store, clock, "dd")
    store.update("surflex", {"paused": True}, ACTOR)
    store.update("surflex", {"paused": False}, ACTOR)
    run(store, clock, "uu")
    assert [k for k, _ in states(store)] == ["down"]


# ---------------------------------------------------------------- MCP

def test_over_mcp_the_argument_is_called_from(w):
    w.do("POST", "/sites", {"name": "Moss", "url": "http://my-server/"})
    today = w.changes()[0]["at"][:10]
    with w.me:
        schema = {t["name"]: t["inputSchema"]["properties"] for t in w.rpc("tools/list", {})["tools"]}
        assert not any("from_" in p for p in schema.values()) and {"from", "to", "by"} <= set(schema["list_sites"])
        got = w.tool("changes", **{"from": today, "kinds": ["site.created"]})
        assert [c["title"] for c in got["changes"]] == ["Moss"] and got["next_cursor"] is None
        assert len(w.tool("list_sites", **{"from": today})["sites"]) == 1 and w.tool("list_sites", **{"to": "2020-01-01"})["sites"] == []
        assert "last 7 days" in w.tool("changes", **{"from": "whenever"}) and "last 7 days" in w.tool("list_sites", **{"from": "whenever"})
        w.tool("add_site", w.agent, name="Lamp", url="http://my-server:2/")
        assert w.tool("changes", limit=1)["changes"][0]["actor"] == {"type": "agent", "name": "claude-code", "via": "mcp"}
        said = w.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        assert "call `changes` with a time range such as `yesterday` or `last 7 days`." in said["instructions"]
