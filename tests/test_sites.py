from __future__ import annotations

from .conftest import ACTOR, H, add, png


def mk(c, name="Surflex", **kw):
    r = c.post("/api/v1/sites", json={"name": name, "url": "http://100.64.0.1:8830/", **kw}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()["site"]


def test_create_defaults_and_slug(owner):
    s = mk(owner, "My Cool App!", group="Media", tags=["docker", "Docker"])
    assert s["id"] == "my-cool-app" and s["group"] == "Media" and s["tags"] == ["docker"]
    assert s["check"] == {"kind": "http", "target": "", "expect": "200-399", "keyword": "", "interval_s": 30,
                          "timeout_s": 5, "slow_ms": 1500, "fail_threshold": 2}
    assert s["icon"] == {"kind": "auto"} and s["pinned"] is False and s["paused"] is False
    assert s["status"]["state"] == "unknown" and len(s["status"]["spark"]) == 48
    assert mk(owner, "My Cool App")["id"] == "my-cool-app-2"
    assert mk(owner, "Other", id="custom-id")["id"] == "custom-id"
    assert owner.post("/api/v1/sites", json={"name": "x", "url": "http://a.example/", "id": "custom-id"}, headers=H).status_code == 409


def test_validation(owner):
    def bad(**kw):
        body = {"name": "A", "url": "http://100.64.0.1:1/", **kw}
        r = owner.post("/api/v1/sites", json=body, headers=H)
        assert r.status_code == 400 and isinstance(r.json()["detail"], str), (kw, r.text)
    bad(url="ftp://x.example/")
    bad(url="")
    bad(name="  ")
    bad(accent="red")
    bad(check={"kind": "ping"})
    bad(check={"interval_s": 5})
    bad(check={"timeout_s": 31})
    bad(check={"expect": "abc"})
    bad(links=[{"label": "x", "url": "javascript:1"}])
    bad(icon={"kind": "emoji"})
    bad(icon={"kind": "upload"})


def test_get_list_filters_summary(owner):
    mk(owner, "Alpha", group="Media")
    mk(owner, "Beta", group="Tools", description="Needle here")
    mk(owner, "Gamma", paused=True)
    r = owner.get("/api/v1/sites").json()
    assert [s["name"] for s in r["sites"]] == ["Alpha", "Beta", "Gamma"]
    assert r["summary"] == {"total": 3, "up": 0, "slow": 0, "down": 0, "unknown": 2, "paused": 1}
    assert r["groups"] == ["Media", "Tools"]
    assert [s["name"] for s in owner.get("/api/v1/sites?group=Tools").json()["sites"]] == ["Beta"]
    assert [s["name"] for s in owner.get("/api/v1/sites?state=paused").json()["sites"]] == ["Gamma"]
    assert [s["name"] for s in owner.get("/api/v1/sites?q=needle").json()["sites"]] == ["Beta"]
    assert owner.get("/api/v1/sites/alpha").json()["site"]["name"] == "Alpha"


def test_patch_merges_check_key_by_key(owner):
    s = mk(owner, "A", check={"interval_s": 60})
    p = owner.patch(f"/api/v1/sites/{s['id']}", json={"check": {"slow_ms": 900}, "name": "A2"}, headers=H).json()["site"]
    assert p["name"] == "A2" and p["check"]["interval_s"] == 60 and p["check"]["slow_ms"] == 900
    assert p["check"]["kind"] == "http" and p["url"] == s["url"]
    assert owner.patch("/api/v1/sites/zzz", json={"name": "x"}, headers=H).status_code == 404


def test_pause_sets_state_and_event(owner):
    s = mk(owner, "A")
    p = owner.patch(f"/api/v1/sites/{s['id']}", json={"paused": True}, headers=H).json()["site"]
    assert p["status"]["state"] == "paused"
    ev = owner.get("/api/v1/events").json()["events"]
    assert ev[0]["to"] == "paused" and ev[0]["from"] == "unknown" and ev[0]["site_name"] == "A"
    p = owner.patch(f"/api/v1/sites/{s['id']}", json={"paused": False}, headers=H).json()["site"]
    assert p["status"]["state"] == "unknown"


def test_trash_restore_forever(owner):
    s = mk(owner, "A")
    sid = s["id"]
    assert owner.delete(f"/api/v1/sites/{sid}?forever=1", headers=H).status_code == 409     # not in the trash yet
    assert owner.delete(f"/api/v1/sites/{sid}", headers=H).json() == {"ok": True}
    assert owner.get("/api/v1/sites").json()["sites"] == []
    assert [x["id"] for x in owner.get("/api/v1/sites?trash=1").json()["sites"]] == [sid]
    assert owner.get(f"/api/v1/sites/{sid}").status_code == 200       # still readable by id
    assert owner.post(f"/api/v1/sites/{sid}/check", headers=H).status_code == 404
    assert owner.post(f"/api/v1/sites/{sid}/restore", headers=H).json()["site"]["id"] == sid
    assert owner.get("/api/v1/sites?trash=1").json()["sites"] == []
    owner.delete(f"/api/v1/sites/{sid}", headers=H)
    assert owner.delete(f"/api/v1/sites/{sid}?forever=1", headers=H).json() == {"ok": True}
    assert owner.get(f"/api/v1/sites/{sid}").status_code == 404
    assert owner.post(f"/api/v1/sites/{sid}/restore", headers=H).status_code == 404


def test_trash_purged_after_30_days(store, clock):
    s = add(store)
    store.trash(s["id"], ACTOR)
    clock.advance(29 * 86400)
    assert store.purge_trash() == 0
    clock.advance(2 * 86400)
    assert store.purge_trash() == 1
    assert store.list(trash=True)["sites"] == []


def test_reorder(owner):
    for n in ("A", "B", "C"):
        mk(owner, n)
    assert owner.post("/api/v1/sites/reorder", json={"ids": ["c", "a"]}, headers=H).json() == {"ok": True}
    got = owner.get("/api/v1/sites").json()["sites"]
    assert [s["id"] for s in got] == ["c", "a", "b"] and [s["order"] for s in got] == [0, 1, 2]


def test_export_import(owner):
    mk(owner, "A", group="Media", tags=["x"], check={"kind": "tcp"}, links=[{"label": "Docs", "url": "http://a.example/d"}])
    mk(owner, "B")
    exp = owner.get("/api/v1/export").json()
    assert exp["version"] == 1 and len(exp["sites"]) == 2 and "status" not in exp["sites"][0]
    owner.delete("/api/v1/sites/b", headers=H)
    exp["sites"].append({"name": "New", "url": "http://100.64.0.1:9/"})
    r = owner.post("/api/v1/import", json={"sites": exp["sites"], "mode": "merge"}, headers=H).json()
    assert r == {"added": 1, "updated": 2}                      # B was in the trash: restored by id
    assert {s["id"] for s in owner.get("/api/v1/sites").json()["sites"]} == {"a", "b", "new"}
    r = owner.post("/api/v1/import", json={"sites": [{"name": "Only", "url": "http://100.64.0.1:3/"}], "mode": "replace"}, headers=H).json()
    assert r == {"added": 1, "updated": 0}
    assert [s["id"] for s in owner.get("/api/v1/sites").json()["sites"]] == ["only"]
    assert len(owner.get("/api/v1/sites?trash=1").json()["sites"]) == 3
    bad = owner.post("/api/v1/import", json={"sites": [{"name": "x", "url": "nope"}], "mode": "merge"}, headers=H)
    assert bad.status_code == 400
    assert owner.post("/api/v1/import", json={"sites": [], "mode": "zap"}, headers=H).status_code == 400


def test_activity_log(owner):
    s = mk(owner, "A")
    owner.patch(f"/api/v1/sites/{s['id']}", json={"notes": "n"}, headers=H)
    owner.delete(f"/api/v1/sites/{s['id']}", headers=H)
    acts = owner.get("/api/v1/activity?limit=10").json()["activity"]
    assert [a["action"] for a in acts] == ["removed", "edited", "added"]
    assert acts[0]["via"] == "web" and acts[0]["who"] == "Owner" and acts[0]["site_id"] == "a" and acts[0]["summary"]


def test_activity_names_the_key(owner):
    tok = owner.post("/api/v1/keys", json={"name": "my-agent"}, headers=H).json()["token"]
    from fastapi.testclient import TestClient
    TestClient(owner.app).post("/api/v1/sites", json={"name": "A", "url": "http://a.example/"},
                               headers={"Authorization": f"Bearer {tok}"})
    a = owner.get("/api/v1/activity").json()["activity"][0]
    assert (a["who"], a["via"]) == ("my-agent", "api")


def test_history_shape(owner):
    s = mk(owner, "A")
    h24 = owner.get(f"/api/v1/sites/{s['id']}/history").json()["buckets"]
    h7 = owner.get(f"/api/v1/sites/{s['id']}/history?hours=168").json()["buckets"]
    assert len(h24) == 48 and len(h7) == 56 and set(h24[0]) == {"t", "up", "checks", "avg_ms"}
    assert owner.get(f"/api/v1/sites/{s['id']}/history?hours=5").status_code == 400


def test_icon_404_without_icon_and_for_emoji(owner):
    s = mk(owner, "A", icon={"kind": "emoji", "value": "🎬"})
    assert s["icon"] == {"kind": "emoji", "value": "🎬"}
    assert owner.get(f"/api/v1/sites/{s['id']}/icon").status_code == 404
