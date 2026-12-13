from __future__ import annotations

import asyncio
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from webyard.bus import Bus
from webyard.checker import Checker, probe_http, probe_tcp, find_title, describe_error
from webyard.states import Result, apply_result, code_ok, parse_expect

from .conftest import ACTOR, add

UP = Result(True, ms=40, code=200, title="T")
DOWN = Result(False, message="Connection refused")


def state(store, sid):
    return store.get(sid)["status"]


def test_parse_expect():
    assert parse_expect("200-399") == [(200, 399)]
    assert code_ok(401, "200,401") and not code_ok(402, "200,401") and code_ok(250, "200-299, 401")


def test_failures_keep_state_until_threshold(store, clock):
    s = add(store)                                   # fail_threshold 2
    sid = s["id"]
    store.record_check(sid, UP, clock())
    assert state(store, sid)["state"] == "up"
    clock.advance(30)
    store.record_check(sid, DOWN, clock())
    assert state(store, sid)["state"] == "up"        # one failure: still up
    clock.advance(30)
    out, ev = store.record_check(sid, DOWN, clock())
    st = out["status"]
    assert st["state"] == "down" and st["latency_ms"] is None and st["message"] == "Connection refused"
    assert ev["from"] == "up" and ev["to"] == "down" and ev["site_id"] == sid
    assert st["since"] == "2027-01-15T08:01:00Z"     # clock + 60 s
    clock.advance(30)
    _, ev = store.record_check(sid, DOWN, clock())
    assert ev is None and state(store, sid)["since"] == st["since"]      # no new event while it stays down
    clock.advance(30)
    out, ev = store.record_check(sid, UP, clock())
    assert out["status"]["state"] == "up" and ev["from"] == "down" and ev["to"] == "up"


def test_no_history_goes_unknown_then_down(store, clock):
    sid = add(store, check={"fail_threshold": 2})["id"]
    store.record_check(sid, DOWN, clock())
    assert state(store, sid)["state"] == "unknown"
    store.record_check(sid, DOWN, clock())
    assert state(store, sid)["state"] == "down"


def test_threshold_one_goes_down_at_once(store, clock):
    sid = add(store, check={"fail_threshold": 1})["id"]
    _, ev = store.record_check(sid, DOWN, clock())
    assert ev["from"] == "unknown" and ev["to"] == "down"


def test_slow_and_back(store, clock):
    sid = add(store, check={"slow_ms": 1000})["id"]
    out, ev = store.record_check(sid, Result(True, ms=1001, code=200), clock())
    assert out["status"]["state"] == "slow" and ev["to"] == "slow"
    out, ev = store.record_check(sid, Result(True, ms=1000, code=200), clock())
    assert out["status"]["state"] == "up" and ev["from"] == "slow"


def test_failure_counter_resets_on_success(store, clock):
    sid = add(store)["id"]
    store.record_check(sid, UP, clock())
    store.record_check(sid, DOWN, clock())
    store.record_check(sid, UP, clock())
    store.record_check(sid, DOWN, clock())
    assert state(store, sid)["state"] == "up"        # not two in a row


def test_title_kept_on_failure(store, clock):
    sid = add(store)["id"]
    store.record_check(sid, UP, clock())
    store.record_check(sid, DOWN, clock())
    store.record_check(sid, DOWN, clock())
    assert state(store, sid)["title"] == "T"


def test_paused_and_none_sites_are_not_recorded(store, clock):
    sid = add(store, paused=True)["id"]
    assert state(store, sid)["state"] == "paused"
    assert store.record_check(sid, UP, clock()) is None
    nid = add(store, "N", check={"kind": "none"})["id"]
    assert store.record_check(nid, UP, clock()) is None
    assert [s["id"] for s in store.checkable()] == []


def test_apply_result_is_pure():
    prev = {"state": "up", "since": 1.0, "fails": 0, "latency_ms": 5, "http_status": 200, "message": "", "title": ""}
    chk = {"kind": "http", "slow_ms": 100, "fail_threshold": 3}
    n = apply_result(prev, DOWN, chk, 10.0)
    assert prev["fails"] == 0 and n["state"] == "up" and n["fails"] == 1 and n["since"] == 1.0


# ---------------------------------------------------------------- uptime and spark

def test_uptime_and_spark_math(store, clock):
    sid = add(store)["id"]
    now = clock()
    # last bucket (index 47): 2 up, 2 down; bucket 46: 1 up; a check 3 days ago; one 9 days ago (outside everything)
    for at, ok in [(now - 10, 1), (now - 20, 1), (now - 30, 0), (now - 40, 0), (now - 1900, 1),
                   (now - 3 * 86400, 0), (now - 9 * 86400, 0)]:
        store.insert_check(sid, at, bool(ok), 10, 200)
    st = state(store, sid)
    assert st["uptime_24h"] == 0.6
    assert st["uptime_7d"] == round(3 / 6, 4)
    assert len(st["spark"]) == 48
    assert st["spark"][47] == 0.5 and st["spark"][46] == 1.0
    assert st["spark"][0] is None and sum(x is not None for x in st["spark"]) == 2


def test_uptime_null_without_checks(store):
    st = state(store, add(store)["id"])
    assert st["uptime_24h"] is None and st["uptime_7d"] is None and st["spark"] == [None] * 48


def test_history_buckets(store, clock):
    sid = add(store)["id"]
    now = clock()
    store.insert_check(sid, now - 100, True, 100, 200)
    store.insert_check(sid, now - 90, False, None, None)
    store.insert_check(sid, now - 2 * 86400, True, 50, 200)
    h24 = store.history(sid, 24)["buckets"]
    assert h24[-1]["checks"] == 2 and h24[-1]["up"] == 0.5 and h24[-1]["avg_ms"] == 100
    h7 = store.history(sid, 168)["buckets"]
    assert len(h7) == 56 and sum(b["checks"] for b in h7) == 3


def test_prune_drops_old_checks(store, clock):
    sid = add(store)["id"]
    store.insert_check(sid, clock() - 9 * 86400, True, 1, 200)
    store.insert_check(sid, clock() - 7 * 86400, True, 1, 200)
    store.prune()
    assert store.db.val("SELECT COUNT(*) FROM checks") == 1


# ---------------------------------------------------------------- the checker with a fake probe

def test_checker_with_fake_probe_and_bus(store, clock):
    results = [UP, DOWN, DOWN, UP]
    seen = []

    async def probe(site):
        seen.append(site["id"])
        return results.pop(0)

    async def go():
        bus = Bus()
        bus.bind(asyncio.get_running_loop())
        q = bus.subscribe()
        store.bus = bus
        chk = Checker(store, bus, clock=clock, probe=probe, fetch_icons=False)
        sid = add(store)["id"]
        for _ in range(4):
            await chk.check_site(sid)
            clock.advance(30)
        await asyncio.sleep(0.05)
        msgs = []
        while not q.empty():
            msgs.append(q.get_nowait())
        return msgs

    msgs = asyncio.run(go())
    names = [m[0] for m in msgs]
    assert names.count("event") == 3 and "status" in names     # unknown→up, up→down, down→up
    assert [m[1]["to"] for m in msgs if m[0] == "event"] == ["up", "down", "up"]
    status = [m[1] for m in msgs if m[0] == "status"]
    assert status[0]["id"] == "surflex" and "spark" in status[0]["status"]


def test_checker_runs_at_most_16_at_once(store, clock):
    running = 0
    peak = 0

    async def probe(site):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.02)
        running -= 1
        return UP

    async def go():
        chk = Checker(store, Bus(), clock=clock, probe=probe, fetch_icons=False)
        ids = [add(store, f"S{i}")["id"] for i in range(40)]
        await asyncio.gather(*(chk.check_site(i) for i in ids))
        return chk

    chk = asyncio.run(go())
    assert 1 < peak <= 16 and chk.max_running <= 16


def test_schedule_jitter_and_intervals(store, clock):
    import random
    chk = Checker(store, Bus(), clock=clock, probe=None, rng=random.Random(1))
    sites = [{"id": "a", "check": {"interval_s": 30}}, {"id": "b", "check": {"interval_s": 30}}]
    chk.schedule(sites, 100.0)
    assert all(100 <= t <= 102 for t in chk.due.values())                  # first checks spread over 2 s
    chk.reschedule("a", 30, 100.0)
    assert 27 + 100 <= chk.due["a"] <= 33 + 100
    chk.busy.add("b")
    assert "b" not in chk.schedule(sites, 1e9)
    assert chk.schedule(sites[:1], 1e9) == ["a"] and "b" not in chk.due     # removed site forgotten
    chk.kick("a")
    assert chk.due["a"] == 0


# ---------------------------------------------------------------- real network on localhost

class _H(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/boom":
            self.send_response(502)
            body = b"bad gateway"
        else:
            self.send_response(200)
            body = b"<html><head><title> Real &amp; Local </title></head><body>hello needle</body></html>"
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def _serve():
    srv = HTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _closed_port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_real_http_up_and_down(store, clock):
    srv = _serve()
    port = srv.server_address[1]
    dead = _closed_port()

    async def go():
        chk = Checker(store, Bus(), clock=clock, fetch_icons=False)
        up = add(store, "Up", url=f"http://127.0.0.1:{port}/")["id"]
        kw = add(store, "Kw", url=f"http://127.0.0.1:{port}/", check={"keyword": "needle"})["id"]
        nokw = add(store, "NoKw", url=f"http://127.0.0.1:{port}/", check={"keyword": "absent"})["id"]
        bad = add(store, "Bad", url=f"http://127.0.0.1:{port}/boom", check={"fail_threshold": 1})["id"]
        down = add(store, "Down", url=f"http://127.0.0.1:{dead}/", check={"fail_threshold": 1})["id"]
        tcp_up = add(store, "TcpUp", url=f"http://127.0.0.1:{port}/", check={"kind": "tcp"})["id"]
        tcp_down = add(store, "TcpDown", url=f"http://127.0.0.1:{dead}/", check={"kind": "tcp", "fail_threshold": 1})["id"]
        outs = {n: (await chk.check_site(i))["status"] for n, i in
                dict(up=up, kw=kw, nokw=nokw, bad=bad, down=down, tcp_up=tcp_up, tcp_down=tcp_down).items()}
        await chk.aclose()
        return outs

    o = asyncio.run(go())
    srv.shutdown()
    assert o["up"]["state"] == "up" and o["up"]["http_status"] == 200 and o["up"]["title"] == "Real & Local"
    assert o["up"]["latency_ms"] is not None and o["up"]["uptime_24h"] == 1.0
    assert o["kw"]["state"] == "up"
    assert o["nokw"]["message"] == "" and o["nokw"]["state"] == "unknown"      # keyword missing: failure 1 of 2
    assert o["bad"]["state"] == "down" and o["bad"]["message"] == "HTTP 502" and o["bad"]["http_status"] == 502
    assert o["down"]["state"] == "down" and o["down"]["message"] == "Connection refused"
    assert o["tcp_up"]["state"] == "up" and o["tcp_up"]["title"] == ""
    assert o["tcp_down"]["state"] == "down" and o["tcp_down"]["message"] == "Connection refused"


def test_timeout_message():
    class Slow(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            import time
            time.sleep(1.6)
        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    async def go():
        import httpx
        async with httpx.AsyncClient() as c:
            return await probe_http(c, f"http://127.0.0.1:{srv.server_address[1]}/", {"timeout_s": 1, "expect": "200-399"})

    r = asyncio.run(go())
    srv.shutdown()
    assert not r.ok and r.message == "Timed out after 1 s"


def test_title_parsing_and_error_text():
    assert find_title(b"<html><TITLE lang=x>\n A  &lt;b&gt;\n title </TITLE>") == "A <b> title"
    assert find_title(b"no title here") == ""
    assert describe_error(ConnectionRefusedError()) == "Connection refused"
