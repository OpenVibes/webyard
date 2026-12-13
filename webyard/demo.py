"""`webyard demo`: a throwaway server on 127.0.0.1 with made-up sites, for screenshots and layout checks."""

from __future__ import annotations

import io
import random
import shutil
import signal
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageDraw

from .app import create_app
from .config import Settings
from .db import Invalid
from .deps import Actor

EMAIL, PASSWORD = "demo@example.com", "demo-password-1"


def favicon(color: str, letter: str) -> bytes:
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((2, 2, 61, 61), radius=14, fill=color)
    d.text((24, 22), letter, fill="white")
    d.ellipse((20, 20, 44, 44), outline="white", width=4)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def make_handler(title: str | None, icon: bytes | None, delay: float = 0, status: int = 200):  # type: ignore[no-untyped-def]
    class H(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            time.sleep(delay)
            if self.path == "/favicon.ico" and icon:
                body, ctype, code = icon, "image/png", 200
            else:
                head = f"<title>{title}</title>" if title else ""
                link = '<link rel="icon" href="/favicon.ico">' if icon else ""
                body = f"<!doctype html><html><head>{head}{link}</head><body>{title or 'ok'}</body></html>".encode()
                ctype, code = "text/html; charset=utf-8", status
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Server", "demo-server")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            pass

    return H


def start_server(title: str | None, icon: bytes | None = None, delay: float = 0, status: int = 200) -> int:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(title, icon, delay, status))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def closed_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def seed(app, specs: list[dict], rng: random.Random) -> None:  # type: ignore[no-untyped-def]
    """Fake a week of history so spark lines and uptime look lived-in."""
    store = app.state.store
    now = time.time()
    actor = Actor("Demo", "web")
    for spec in specs:
        flaky = spec.pop("_history", 0.0)       # share of failed checks in the past
        outage = spec.pop("_outage", None)       # (hours ago start, hours long)
        site = store.create(spec, actor)
        t = now - 7 * 86400
        while t < now - 30 and spec.get("check", {}).get("kind") != "none":
            down = rng.random() < flaky or (outage and (now - t) / 3600 < outage[0] and (now - t) / 3600 > outage[0] - outage[1])
            store.insert_check(site["id"], t, not down, None if down else rng.randint(8, 90), None if down else 200)
            t += 600
        if outage:
            at = now - (outage[0] - outage[1]) * 3600
            store._event(site["id"], site["name"], "up", "down", "Connection refused", now - outage[0] * 3600)
            store._event(site["id"], site["name"], "down", "up", "", at)


def run_demo(port: int = 8781) -> int:
    import uvicorn

    rng = random.Random(7)
    data = Path(tempfile.mkdtemp(prefix="webyard-demo-"))
    try:
        p_surf = start_server("Surflex", favicon("#e5484d", "S"))
        p_gal = start_server("Photo Gallery", favicon("#3e63dd", "G"))
        p_note = start_server("Notebook", favicon("#30a46c", "N"))
        p_tools = start_server("Toolbox")
        p_home = start_server("Home panel", favicon("#f5a524", "H"))
        p_slow = start_server("Jukebox", favicon("#8e4ec6", "J"), delay=1.8)
        p_503 = start_server("Wiki", None, status=503)
        p_kw = start_server("Pastebin")
        h = "127.0.0.1"
        specs = [
            {"name": "Surflex", "description": "Movies and home videos", "url": f"http://{h}:{p_surf}/", "group": "Media",
             "tags": ["docker"], "links": [{"label": "API docs", "url": f"http://{h}:{p_surf}/api/docs"}], "pinned": True,
             "_history": 0.002},
            {"name": "Photo Gallery", "description": "Family pictures", "url": f"http://{h}:{p_gal}/", "group": "Media", "_history": 0.01},
            {"name": "Jukebox", "description": "Music streaming", "url": f"http://{h}:{p_slow}/", "group": "Media",
             "check": {"slow_ms": 1500}, "_history": 0.03},
            {"name": "Notebook", "description": "Markdown notes", "url": f"http://{h}:{p_note}/", "group": "Notes", "tags": ["docker"]},
            {"name": "Wiki", "description": "Team wiki, currently broken", "url": f"http://{h}:{p_503}/", "group": "Notes",
             "check": {"fail_threshold": 1}, "_outage": (30, 26)},
            {"name": "Toolbox", "description": "Converters and little helpers", "url": f"http://{h}:{p_tools}/", "group": "Tools"},
            {"name": "Git server", "description": "Nothing is listening here", "url": f"http://{h}:{closed_port()}/", "group": "Tools",
             "check": {"fail_threshold": 1}, "_outage": (6, 5)},
            {"name": "Pastebin", "description": "Checked for a word in the page", "url": f"http://{h}:{p_kw}/", "group": "Tools",
             "check": {"keyword": "Pastebin"}},
            {"name": "Metrics port", "description": "TCP check only", "url": f"http://{h}:{p_tools}/metrics", "group": "Tools",
             "check": {"kind": "tcp"}},
            {"name": "Home panel", "description": "Lights and heating", "url": f"http://{h}:{p_home}/", "group": "Home", "tags": ["iot"]},
            {"name": "Router", "description": "Admin page, unreachable", "url": f"http://{h}:{closed_port()}/", "group": "Home",
             "check": {"fail_threshold": 1}, "_history": 0.2},
            {"name": "Cameras", "description": "Paused while on holiday", "url": f"http://{h}:{closed_port()}/", "group": "Home", "paused": True},
            {"name": "Printer", "description": "Not checked at all", "url": f"http://{h}:{closed_port()}/", "group": "Home",
             "check": {"kind": "none"}},
        ]
        settings = Settings(data=data, bind=h, port=port, registration="closed")
        app = create_app(settings)
        app.state.auth.register(EMAIL, PASSWORD, "Demo")
        seed(app, specs, rng)
        print(f"WebYard demo on http://{h}:{port}/app/  (landing page: http://{h}:{port}/)\n"
              f"Sign in with {EMAIL} / {PASSWORD}\nCtrl+C to stop.", flush=True)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))      # so the temp folder is removed on `kill`
        uvicorn.run(app, host=h, port=port, log_level="warning")
        return 0
    except Invalid as e:
        print(e.detail)
        return 1
    finally:
        shutil.rmtree(data, ignore_errors=True)
