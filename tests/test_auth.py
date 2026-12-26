from __future__ import annotations

from .conftest import EMAIL, H, PASSWORD
from fastapi.testclient import TestClient

from webyard.app import create_app
from webyard.config import Settings


def test_health(client):
    assert client.get("/api/v1/health").json() == {"app": "webyard", "version": "0.1.1", "ok": True}


def test_first_account_is_owner_and_registration_closes(client):
    assert client.get("/api/v1/auth/state").json() == {"needs_owner": True, "registration_open": True}
    r = client.post("/api/v1/auth/register", json={"email": EMAIL, "password": PASSWORD, "name": "O"})
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["role"] == "owner" and body["token"].startswith("wys_")
    assert set(body["user"]) == {"id", "email", "name", "role", "created_at"}
    assert client.get("/api/v1/auth/state").json() == {"needs_owner": False, "registration_open": False}
    r2 = client.post("/api/v1/auth/register", json={"email": "two@example.com", "password": PASSWORD})
    assert r2.status_code == 403 and isinstance(r2.json()["detail"], str)


def test_cookie_flags_and_me(owner):
    r = owner.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    sc = r.headers["set-cookie"].lower()
    assert "wys=" in sc and "httponly" in sc and "samesite=strict" in sc and "path=/" in sc
    assert owner.get("/api/v1/auth/me").json()["user"]["email"] == EMAIL


def test_short_password_and_bad_email(client):
    assert client.post("/api/v1/auth/register", json={"email": EMAIL, "password": "short"}).status_code == 400
    assert client.post("/api/v1/auth/register", json={"email": "nope", "password": PASSWORD}).status_code == 400


def test_csrf_header_needed_for_cookie_writes(owner):
    site = {"name": "A", "url": "http://100.64.0.1:1/"}
    assert owner.post("/api/v1/sites", json=site).status_code == 403
    assert owner.post("/api/v1/sites", json=site, headers=H).status_code == 200
    assert owner.get("/api/v1/sites").status_code == 200       # reads need no header


def test_writes_need_sign_in(client):
    assert client.post("/api/v1/sites", json={"name": "A", "url": "http://x.example/"}, headers=H).status_code == 401
    assert client.get("/api/v1/sites").status_code == 401


def test_bearer_needs_no_csrf_header(owner):
    token = owner.post("/api/v1/keys", json={"name": "k", "read_only": False}, headers=H).json()["token"]
    fresh = TestClient(owner.app)
    r = fresh.post("/api/v1/sites", json={"name": "A", "url": "http://100.64.0.1:1/"},
                   headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


def test_keys_and_read_only_key_refused_on_writes(owner):
    r = owner.post("/api/v1/keys", json={"name": "viewer", "read_only": True}, headers=H).json()
    assert r["token"].startswith("wyk_") and r["key"]["read_only"] is True and r["key"]["prefix"] == r["token"][:8]
    owner.post("/api/v1/sites", json={"name": "A", "url": "http://100.64.0.1:1/"}, headers=H)
    ro = TestClient(owner.app)
    auth = {"Authorization": f"Bearer {r['token']}"}
    assert ro.get("/api/v1/sites", headers=auth).status_code == 200
    assert ro.post("/api/v1/sites", json={"name": "B", "url": "http://x.example/"}, headers=auth).status_code == 403
    assert ro.patch("/api/v1/sites/a", json={"name": "Z"}, headers=auth).status_code == 403
    assert ro.delete("/api/v1/sites/a", headers=auth).status_code == 403
    assert ro.post("/api/v1/keys", json={"name": "x"}, headers=auth).status_code == 403
    assert ro.post("/api/v1/sites/a/check", headers=auth).status_code == 200      # checks are allowed
    listed = owner.get("/api/v1/keys").json()["keys"]
    assert [k["name"] for k in listed] == ["viewer"] and "token" not in listed[0]
    assert owner.delete(f"/api/v1/keys/{r['key']['id']}", headers=H).json() == {"ok": True}
    assert ro.get("/api/v1/sites", headers=auth).status_code == 401


def test_member_is_read_only():
    import tempfile, pathlib
    s = Settings(data=pathlib.Path(tempfile.mkdtemp()), registration="open", run_checker=False)
    with TestClient(create_app(s)) as c:
        c.post("/api/v1/auth/register", json={"email": EMAIL, "password": PASSWORD})
        c.post("/api/v1/sites", json={"name": "A", "url": "http://x.example/"}, headers=H)
        m = TestClient(c.app)
        r = m.post("/api/v1/auth/register", json={"email": "m@example.com", "password": PASSWORD})
        assert r.json()["user"]["role"] == "member"
        assert m.get("/api/v1/sites").status_code == 200
        assert m.post("/api/v1/sites", json={"name": "B", "url": "http://x.example/"}, headers=H).status_code == 403
        assert m.post("/api/v1/sites/a/check", headers=H).status_code == 200


def test_logout_clears_session(owner):
    assert owner.post("/api/v1/auth/logout", headers=H).json() == {"ok": True}
    assert owner.get("/api/v1/auth/me").status_code == 401


def test_logout_all_voids_sessions_and_keys(owner):
    token = owner.post("/api/v1/keys", json={"name": "k"}, headers=H).json()["token"]
    other = TestClient(owner.app)
    sess = other.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD}).json()["token"]
    assert owner.post("/api/v1/auth/logout-all", headers=H).json() == {"ok": True}
    for t in (token, sess):
        assert TestClient(owner.app).get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401
    assert owner.get("/api/v1/auth/me").status_code == 401


def test_login_rate_limit(owner):
    c = TestClient(owner.app)
    for _ in range(5):
        assert c.post("/api/v1/auth/login", json={"email": EMAIL, "password": "wrong-password"}).status_code == 401
    r = c.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 429 and "detail" in r.json()


def test_change_password_voids_other_sessions(owner):
    other = TestClient(owner.app)
    other.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert owner.post("/api/v1/auth/password", json={"current": "nope-nope-nope", "new": "brand-new-pass-1"}, headers=H).status_code == 401
    assert owner.post("/api/v1/auth/password", json={"current": PASSWORD, "new": "brand-new-pass-1"}, headers=H).json() == {"ok": True}
    assert owner.get("/api/v1/auth/me").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401
    assert TestClient(owner.app).post("/api/v1/auth/login", json={"email": EMAIL, "password": "brand-new-pass-1"}).status_code == 200


def test_errors_are_detail_sentences(owner):
    r = owner.post("/api/v1/auth/login", json={"email": EMAIL})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    assert owner.get("/api/v1/sites/nope").json() == {"detail": "No such site."}
