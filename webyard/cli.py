"""`webyard serve` and admin commands (run inside the container with `docker exec`)."""

from __future__ import annotations

import argparse
import secrets
import sys


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="webyard", description="WebYard server and admin commands")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="run the server")
    s.add_argument("--host")
    s.add_argument("--port", type=int)
    k = sub.add_parser("create-key", help="make an API key for an account and print it once")
    k.add_argument("--email", required=True)
    k.add_argument("--name", default="CLI")
    k.add_argument("--read-only", action="store_true", help="a key that can only read")
    rp = sub.add_parser("reset-password", help="set a new random password for an account and print it")
    rp.add_argument("--email", required=True)
    im = sub.add_parser("import", help="add sites from an export file (JSON); restart the server afterwards")
    im.add_argument("file", help="path to the JSON file, or - for stdin")
    im.add_argument("--replace", action="store_true", help="move sites that aren't in the file to the trash")
    d = sub.add_parser("demo", help="run a throwaway demo server with made-up sites")
    d.add_argument("--port", type=int, default=8781)
    a = p.parse_args(argv)

    from .config import Settings

    if a.cmd == "serve":
        import uvicorn

        from .app import create_app

        st = Settings.from_env()
        uvicorn.run(create_app(st), host=a.host or st.bind, port=a.port or st.port, proxy_headers=False)
        return 0
    if a.cmd == "demo":
        from .demo import run_demo

        return run_demo(a.port)

    import json

    from .auth import Auth
    from .db import DB

    st = Settings.from_env()
    st.data.mkdir(parents=True, exist_ok=True)
    if a.cmd == "import":
        from .deps import Actor
        from .store import Store

        raw = sys.stdin.read() if a.file == "-" else open(a.file, encoding="utf-8").read()
        store = Store(DB(st.data / "webyard.sqlite"), st.data, default_interval=st.interval)
        r = store.import_(json.loads(raw), "replace" if a.replace else "merge", Actor("CLI", "api"))
        print(f"Added {r['added']}, updated {r['updated']}.")
        return 0
    auth = Auth(DB(st.data / "webyard.sqlite"))
    user = auth.find_user(a.email)
    if not user:
        print(f"No account with the email {a.email}.", file=sys.stderr)
        return 2
    if a.cmd == "create-key":
        raw, _ = auth.issue(user["id"], "key", a.name, a.read_only)
        print(raw)
        return 0
    if a.cmd == "reset-password":
        new = secrets.token_urlsafe(14)
        auth.set_password(user["id"], new)
        print(f"New password for {user['email']}: {new}\nAll other sessions were signed out. Change it after signing in.")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
