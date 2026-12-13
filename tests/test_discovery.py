from __future__ import annotations

import asyncio

from webyard.discovery import discover, exposed_ports, parse_proc_net_tcp

TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 11111 1 0 100 0 0 10 0
   1: 0100007F:0CEA 00000000:0000 0A 00000000:00000000 00:00000000 00000000   100        0 22222 1 0 100 0 0 10 0
   2: 0A004064:0016 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 33333 1 0 100 0 0 10 0
   3: 01004064:2260 01004064:C350 01 00000000:00000000 00:00000000 00000000  1000        0 44444 1 0 100 0 0 10 0
   4: 01004064:1F9A 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 55555 1 0 100 0 0 10 0
   5: 00000000:2268 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 66666 1 0 100 0 0 10 0
   6: 00000000:0035 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 77777 1 0 100 0 0 10 0
"""

TCP6 = """  sl  local_address                         remote_address                        st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000000000000000000000000000:1F90 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 88888 1 0 100 0 0 10 0
   1: 00000000000000000000000001000000:1F91 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 99999 1 0 100 0 0 10 0
   2: 0000000000000000FFFF00000100007F:1F92 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 99998 1 0 100 0 0 10 0
   3: 00000000000000000000000001000000:1F93 00000000000000000000000000000000:0000 01 00000000:00000000 00:00000000 00000000  1000        0 99997 1 0 100 0 0 10 0
   4: B80D0120000000000000000001000000:1F94 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 99996 1 0 100 0 0 10 0
   5: 00000000000000000000000001000000:0050 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 99995 1 0 100 0 0 10 0
"""


def test_parse_ipv4_listeners_only():
    got = parse_proc_net_tcp(TCP)
    assert ("0.0.0.0", 8080) in got and ("127.0.0.1", 3306) in got and ("100.64.0.10", 22) in got
    assert ("100.64.0.1", 8800) not in got            # state 01 = established
    assert ("100.64.0.1", 8090) in got and ("0.0.0.0", 8808) in got


def test_parse_ipv6():
    got = parse_proc_net_tcp(TCP6)
    assert ("::", 8080) in got
    assert ("::1", 8081) in got
    assert ("::ffff:127.0.0.1", 8082) in got
    assert ("::1", 8083) not in got                    # not listening
    assert ("2001:db8::1", 8084) in got


def test_exposed_ports_filters():
    got = dict(exposed_ports(parse_proc_net_tcp(TCP) + parse_proc_net_tcp(TCP6), own_port=8808))
    assert 8080 in got and got[8080] == "0.0.0.0"       # v4 wins over ::
    assert 8090 in got and got[8090] == "100.64.0.1"
    for port in (3306, 22, 53, 8081, 8082, 8808, 80):   # loopback only, skipped, own port
        assert port not in got


def test_discover_with_fake_probe(tmp_path):
    (tmp_path / "tcp").write_text(TCP)
    (tmp_path / "tcp6").write_text(TCP6)

    async def probe(client, port):
        return None if port == 8090 else {"title": f"App {port}", "server": "x"}

    r = asyncio.run(discover("100.64.0.1", 8808, {8080: "surflex"}, root=tmp_path, probe=probe))
    assert r["host"] == "100.64.0.1"
    by = {c["port"]: c for c in r["candidates"]}
    assert set(by) >= {8080, 8084} and 8090 not in by        # no HTTP answer → not listed
    assert by[8080] == {"port": 8080, "bind": "0.0.0.0", "url": "http://100.64.0.1:8080/", "title": "App 8080",
                        "server": "x", "site_id": "surflex"}
    assert by[8084]["site_id"] is None


def test_discover_endpoint(owner):
    r = owner.get("/api/v1/discover")
    assert r.status_code == 200 and "candidates" in r.json() and r.json()["host"] == "testserver"
