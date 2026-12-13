from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from webyard.app import create_app
from webyard.config import Settings
from webyard.db import DB
from webyard.deps import Actor
from webyard.store import Store

H = {"X-WebYard": "1"}
EMAIL, PASSWORD = "owner@example.com", "correct-horse-1"
ACTOR = Actor("Tester", "web")


class Clock:
    def __init__(self, t: float = 1_800_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, s: float) -> None:
        self.t += s


def png(size: tuple[int, int] = (32, 32), fmt: str = "PNG", color=(200, 30, 30, 255)) -> bytes:  # type: ignore[no-untyped-def]
    out = io.BytesIO()
    im = Image.new("RGBA", size, color)
    if fmt == "JPEG":
        im = im.convert("RGB")
    im.save(out, fmt)
    return out.getvalue()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data=tmp_path / "data", run_checker=False)


@pytest.fixture
def client(settings: Settings) -> TestClient:
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def owner(client: TestClient) -> TestClient:
    """A client signed in as the owner (cookie set); send H on writes."""
    r = client.post("/api/v1/auth/register", json={"email": EMAIL, "password": PASSWORD, "name": "Owner"})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def store(tmp_path: Path, clock: Clock) -> Store:
    return Store(DB(tmp_path / "s.sqlite"), tmp_path, clock=clock)


def add(store: Store, name: str = "Surflex", **kw):  # type: ignore[no-untyped-def]
    return store.create({"name": name, "url": "http://100.64.0.1:8830/", **kw}, ACTOR)
