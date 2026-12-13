from __future__ import annotations

import asyncio
import json

from webyard.bus import Bus, stream


def test_stream_delivers_events_pings_and_closes():
    async def go():
        bus = Bus()
        bus.bind(asyncio.get_running_loop())
        it = stream(bus, ping_every=0.05).__aiter__()
        out = [await it.__anext__()]                                   # hello comment
        assert out[0].startswith(":")
        assert await it.__anext__() == ": ping\n\n"
        bus.publish("status", {"id": "a", "status": {"state": "up"}})
        bus.publish("sites", {})
        got = [await it.__anext__(), await it.__anext__()]
        bus.close()
        end = None
        try:
            while True:
                await it.__anext__()
        except StopAsyncIteration:
            end = True
        return got, end, len(bus.subs)

    got, end, subs = asyncio.run(go())
    assert got[0].startswith("event: status\ndata: ") and json.loads(got[0].split("data: ")[1])["id"] == "a"
    assert got[1] == "event: sites\ndata: {}\n\n"
    assert end and subs == 0


def test_publish_from_other_thread():
    import threading

    async def go():
        bus = Bus()
        bus.bind(asyncio.get_running_loop())
        q = bus.subscribe()
        threading.Thread(target=bus.publish, args=("event", {"x": 1})).start()
        return await asyncio.wait_for(q.get(), 2)

    assert asyncio.run(go()) == ("event", {"x": 1})


def test_stream_route_needs_auth(client, owner):
    from fastapi.testclient import TestClient
    assert TestClient(client.app).get("/api/v1/stream").status_code == 401


def test_app_serves_placeholder_or_files(client, tmp_path):
    assert client.get("/").status_code == 200 and client.get("/app/").status_code == 200
    assert client.get("/api/v1/nope").status_code in (401, 404)
