"""Settings, all from environment variables (see server/.env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _int(value: str | None, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(value))) if value else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    data: Path = Path("/data")          # database and cached icons
    port: int = 8780
    bind: str = "0.0.0.0"
    registration: str = "closed"        # "open" lets anyone with the address make a (read-only) account
    public_host: str | None = None      # host put into discovered links (default: the request's Host)
    interval: int = 30                  # default check interval in seconds
    session_days: int = 30
    trash_days: int = 30
    tz: str = "UTC"                     # what `today` means in a time range
    run_checker: bool = True            # tests switch the background checker off

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            data=Path(e("WEBYARD_DATA", "/data")),
            port=_int(e("WEBYARD_PORT"), 8780, 1, 65535),
            bind=e("WEBYARD_BIND", "0.0.0.0"),
            registration=(e("WEBYARD_REGISTRATION") or "closed").lower(),
            public_host=(e("WEBYARD_PUBLIC_HOST") or "").strip() or None,
            interval=_int(e("WEBYARD_INTERVAL"), 30, 10, 3600),
            session_days=_int(e("WEBYARD_SESSION_DAYS"), 30, 1, 365),
            trash_days=_int(e("WEBYARD_TRASH_DAYS"), 30, 1, 3650),
            tz=e("WEBYARD_TZ") or "UTC",
            run_checker=(e("WEBYARD_CHECKER", "1") != "0"),
        )
