from __future__ import annotations

import io

import pytest
from PIL import Image

from webyard import icons
from webyard.db import Invalid, TooLarge

from .conftest import H, png


def put(c, sid, data, name="icon.png", ctype="image/png"):
    return c.put(f"/api/v1/sites/{sid}/icon", files={"file": (name, data, ctype)}, headers=H)


@pytest.fixture
def site(owner):
    return owner.post("/api/v1/sites", json={"name": "A", "url": "http://100.64.0.1:1/"}, headers=H).json()["site"]


def test_upload_reencodes_to_128_png(owner, site):
    assert owner.get(f"/api/v1/sites/{site['id']}/icon").status_code == 404
    r = put(owner, site["id"], png((300, 100)))
    assert r.status_code == 200 and r.json()["site"]["icon"] == {"kind": "upload"}
    got = owner.get(f"/api/v1/sites/{site['id']}/icon")
    assert got.headers["content-type"] == "image/png"
    im = Image.open(io.BytesIO(got.content))
    assert im.format == "PNG" and im.size == (128, 128)


@pytest.mark.parametrize("fmt", ["JPEG", "WEBP", "ICO"])
def test_other_formats_accepted(owner, site, fmt):
    assert put(owner, site["id"], png((48, 48), fmt), "x." + fmt.lower()).status_code == 200


def test_rejects_non_images_and_svg(owner, site):
    assert put(owner, site["id"], b"hello, I am not an image").status_code == 400
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'
    assert put(owner, site["id"], svg, "x.svg", "image/svg+xml").status_code == 400
    assert put(owner, site["id"], b"").status_code == 400
    gif = io.BytesIO()
    Image.new("P", (4, 4)).save(gif, "GIF")
    assert put(owner, site["id"], gif.getvalue(), "x.gif", "image/gif").status_code == 400


def test_rejects_over_1mb(owner, site):
    r = put(owner, site["id"], b"\x89PNG" + b"0" * (1024 * 1024 + 10))
    assert r.status_code == 413 and isinstance(r.json()["detail"], str)
    with pytest.raises(TooLarge):
        icons.to_png128(b"0" * (icons.MAX_UPLOAD + 1))


def test_site_must_exist_and_writers_only(owner, site):
    assert put(owner, "nope", png()).status_code == 404
    assert owner.put(f"/api/v1/sites/{site['id']}/icon", files={"file": ("a.png", png(), "image/png")}).status_code == 403   # no CSRF header


def test_delete_icon_back_to_auto(owner, site):
    put(owner, site["id"], png())
    r = owner.delete(f"/api/v1/sites/{site['id']}/icon", headers=H)
    assert r.json()["site"]["icon"] == {"kind": "auto"}
    assert owner.get(f"/api/v1/sites/{site['id']}/icon").status_code == 404


def test_auto_fetch_does_not_overwrite_upload(store, owner, site):
    put(owner, site["id"], png(color=(1, 2, 3, 255)))
    app_store = owner.app.state.store
    before = app_store.icon_path(site["id"]).read_bytes()
    app_store.save_icon(site["id"], icons.to_png128(png(color=(250, 250, 0, 255))), upload=False)
    assert app_store.icon_path(site["id"]).read_bytes() == before


def test_icon_urls_order():
    page = b"""<html><head>
      <link rel="stylesheet" href="/s.css">
      <link rel="shortcut icon" href="/fav/x.png">
      <link rel="icon" type="image/svg+xml" href="/icon.svg">
      <link rel="apple-touch-icon" href="touch.png">
      <link rel="icon" href="data:image/png;base64,AAAA">
    </head></html>"""
    assert icons.icon_urls(page, "http://100.64.0.1:8830/app/") == [
        "http://100.64.0.1:8830/app/touch.png", "http://100.64.0.1:8830/icon.svg", "http://100.64.0.1:8830/fav/x.png", "http://100.64.0.1:8830/favicon.ico"]
    assert icons.icon_urls(None, "http://h.example:81/x") == ["http://h.example:81/favicon.ico"]


def test_auto_icon_fetched_after_up_check(store, clock):
    """Checker + a local web server that has a favicon: icon cached once, and not retried within a day."""
    import asyncio
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from webyard.bus import Bus
    from webyard.checker import Checker

    hits = []
    ico = png((64, 64), "PNG", (10, 120, 200, 255))

    class H_(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            if self.path == "/fav.png":
                body, ctype = ico, "image/png"
            else:
                body, ctype = b'<title>X</title><link rel="icon" href="/fav.png">', "text/html"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H_)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    from .conftest import add
    sid = add(store, url=f"http://127.0.0.1:{srv.server_address[1]}/")["id"]

    async def go():
        chk = Checker(store, Bus(), clock=clock)
        await chk.check_site(sid)
        clock.advance(60)
        await chk.check_site(sid)
        await chk.aclose()

    asyncio.run(go())
    srv.shutdown()
    assert store.icon_path(sid).exists()
    assert Image.open(store.icon_path(sid)).size == (128, 128)
    assert hits.count("/fav.png") == 1                        # once a day at most
    assert store.due_icon(sid, clock() + 86400 + 1) is True   # …and due again a day later


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="24" height="24" fill="#ff0000"/></svg>'


def test_svg_icons_are_drawn_as_png():
    im = Image.open(io.BytesIO(icons.svg_to_png128(SVG)))
    assert im.format == "PNG" and im.size == (128, 128) and im.getpixel((64, 64)) == (255, 0, 0, 255)
    tall = Image.open(io.BytesIO(icons.svg_to_png128(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 900000"><path d="M0 0h1v9H0z"/></svg>')))
    assert tall.size == (128, 128)


@pytest.mark.parametrize("bad", [
    b"<svg", b'<svg xmlns="http://www.w3.org/2000/svg"><image href="/etc/x.png" width="9" height="9"/></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><image xlink:href="http://h.example/x.png"/></svg>',
    b'<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"/>'])
def test_svg_that_is_broken_or_loads_files_is_refused(bad):
    with pytest.raises(Invalid):
        icons.svg_to_png128(bad)


def test_icon_comes_from_the_app_page_when_the_check_is_a_health_url(store, clock):
    import asyncio
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from webyard.bus import Bus
    from webyard.checker import Checker

    class H_(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body, ctype = {"/health": (b'{"ok":true}', "application/json"), "/app/": (b'<link rel="icon" href="icon.svg">', "text/html"),
                           "/app/icon.svg": (SVG, "image/svg+xml")}.get(self.path, (b"", "text/plain"))
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H_)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    from .conftest import add
    root = f"http://127.0.0.1:{srv.server_address[1]}"
    sid = add(store, url=root + "/app/", check={"kind": "http", "target": root + "/health"})["id"]

    async def go():
        chk = Checker(store, Bus(), clock=clock)
        await chk.check_site(sid)
        await chk.aclose()

    asyncio.run(go())
    srv.shutdown()
    assert store.icon_path(sid).exists()


def test_a_missing_icon_is_retried_after_an_hour(store, clock):
    from .conftest import add
    sid = add(store, url="http://100.64.0.1:1/")["id"]
    now = clock()
    assert store.due_icon(sid, now) and not store.due_icon(sid, now + 1800) and store.due_icon(sid, now + 3700)
