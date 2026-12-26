"""SQLite storage: one file, WAL mode, a connection per thread, a schema version table."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  password TEXT,
  role TEXT NOT NULL DEFAULT 'member',          -- owner | member
  created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS tokens(
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,                           -- session | key
  name TEXT NOT NULL DEFAULT '',
  prefix TEXT NOT NULL,
  hash TEXT UNIQUE NOT NULL,
  read_only INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, last_used_at REAL, expires_at REAL
);
CREATE INDEX IF NOT EXISTS tokens_user ON tokens(user_id);

CREATE TABLE IF NOT EXISTS sites(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL,
  grp TEXT NOT NULL DEFAULT '',
  tags TEXT NOT NULL DEFAULT '[]',
  links TEXT NOT NULL DEFAULT '[]',
  check_cfg TEXT NOT NULL,
  icon TEXT NOT NULL DEFAULT '{"kind":"auto"}',
  accent TEXT NOT NULL DEFAULT '',
  pinned INTEGER NOT NULL DEFAULT 0,
  paused INTEGER NOT NULL DEFAULT 0,
  ord INTEGER NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL,
  deleted_at REAL,
  icon_checked_at REAL
);

CREATE TABLE IF NOT EXISTS site_status(
  site_id TEXT PRIMARY KEY REFERENCES sites(id) ON DELETE CASCADE,
  state TEXT NOT NULL DEFAULT 'unknown',
  since REAL NOT NULL,
  checked_at REAL, latency_ms INTEGER, http_status INTEGER,
  message TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
  fails INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS checks(
  site_id TEXT NOT NULL, at REAL NOT NULL, ok INTEGER NOT NULL, ms INTEGER, code INTEGER
);
CREATE INDEX IF NOT EXISTS checks_site_at ON checks(site_id, at);
CREATE INDEX IF NOT EXISTS checks_at ON checks(at);

CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  site_id TEXT NOT NULL, site_name TEXT NOT NULL DEFAULT '',
  at REAL NOT NULL, from_state TEXT NOT NULL, to_state TEXT NOT NULL, message TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS events_site ON events(site_id, id);

CREATE TABLE IF NOT EXISTS activity(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at REAL NOT NULL, who TEXT NOT NULL DEFAULT '', via TEXT NOT NULL DEFAULT 'web',
  action TEXT NOT NULL, site_id TEXT, summary TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS changes(             -- since 0.1.1, see changes.py
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at REAL NOT NULL, kind TEXT NOT NULL, site_id TEXT, title TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '',
  who TEXT NOT NULL DEFAULT '', via TEXT NOT NULL DEFAULT 'web', quiet INTEGER
);
CREATE INDEX IF NOT EXISTS changes_site ON changes(site_id, id);
CREATE INDEX IF NOT EXISTS changes_at ON changes(at);
"""
# Columns that came after 0.1.0. They may be empty, so an older version can still open the database, and what it writes
# is what has no `seen`.
ADDED = {"activity": "seen INTEGER", "events": "seen INTEGER"}


class WebYardError(Exception):
    status = 400

    def __init__(self, detail: str = ""):
        super().__init__(detail)
        self.detail = detail


class Invalid(WebYardError):
    status = 400


class Unauthorized(WebYardError):
    status = 401


class Forbidden(WebYardError):
    status = 403


class NotFound(WebYardError):
    status = 404


class Conflict(WebYardError):
    status = 409


class TooLarge(WebYardError):
    status = 413


class TooMany(WebYardError):
    status = 429


def iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def jload(v: Any, default: Any = None) -> Any:
    if v is None or v == "":
        return default
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default


def jdump(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


class DB:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._local = threading.local()
        c = sqlite3.connect(self.path, timeout=30)
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        for table, column in ADDED.items():
            if column.split()[0] not in {r[1] for r in c.execute(f"PRAGMA table_info({table})")}:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
        row = c.execute("SELECT version FROM schema_version").fetchone()
        if row is None:
            c.execute("INSERT INTO schema_version(version) VALUES(?)", (SCHEMA_VERSION,))
        # (future migrations: run them here while row[0] < SCHEMA_VERSION, then update the row)
        c.commit()
        c.close()

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None, check_same_thread=False)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA synchronous=NORMAL")
            c.execute("PRAGMA busy_timeout=30000")
            self._local.c = c
        return c

    def q(self, sql: str, args: tuple | list | dict = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn().execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple | list | dict = ()) -> dict[str, Any] | None:
        r = self.conn().execute(sql, args).fetchone()
        return dict(r) if r else None

    def val(self, sql: str, args: tuple | list | dict = (), default: Any = None) -> Any:
        r = self.conn().execute(sql, args).fetchone()
        return r[0] if r and r[0] is not None else default

    def x(self, sql: str, args: tuple | list | dict = ()) -> sqlite3.Cursor:
        return self.conn().execute(sql, args)

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        c = self.conn()
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
