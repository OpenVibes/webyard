package com.openvibes.webyard

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class WebYardModelsTest {
    @Test
    fun normalizeServerUrlAddsSchemeAndTrimsSlash() {
        assertEquals("http://100.64.0.1:8780", YardParsers.normalizeServerUrl("100.64.0.1:8780/"))
        assertEquals("https://yard.example.com", YardParsers.normalizeServerUrl("https://yard.example.com///"))
        assertEquals("", YardParsers.normalizeServerUrl("   "))
    }

    @Test
    fun formatUptimeHandlesEdgeCases() {
        assertEquals("—", YardParsers.formatUptime(null))
        assertEquals("100%", YardParsers.formatUptime(0.9999))
        assertEquals("98.5%", YardParsers.formatUptime(0.985))
    }

    @Test
    fun parsesSitesResponseAndSparkline() {
        val raw = """
            {
              "sites": [
                {
                  "id": "cinema",
                  "name": "Cinema",
                  "url": "http://100.64.0.1:8830/",
                  "group": "Media",
                  "pinned": true,
                  "paused": false,
                  "check": {"kind": "http", "interval_s": 30, "slow_ms": 1500},
                  "status": {
                    "state": "up",
                    "latency_ms": 24,
                    "http_status": 200,
                    "uptime_24h": 0.996,
                    "spark": [1.0, 1.0, null, 0.5]
                  }
                }
              ],
              "summary": {"total": 1, "up": 1, "slow": 0, "down": 0, "unknown": 0, "paused": 0},
              "groups": ["Media"]
            }
        """.trimIndent()
        val res = YardParsers.parseSitesResponse(JSONObject(raw))
        assertEquals(1, res.sites.size)
        assertEquals("cinema", res.sites[0].id)
        assertTrue(res.sites[0].pinned)
        assertEquals(24, res.sites[0].status.latencyMs)
        assertEquals(4, res.sites[0].status.spark.size)
        assertNull(res.sites[0].status.spark[2])
        assertEquals(listOf("Media"), res.groups)
    }

    @Test
    fun parsesDiscoverAndEvents() {
        val disc = JSONObject("""{"host":"100.64.0.1","candidates":[{"port":8810,"bind":"0.0.0.0","url":"http://100.64.0.1:8810/","title":"Print Server","server":"uvicorn","site_id":null}]}""")
        val (host, items) = YardParsers.parseDiscover(disc)
        assertEquals("100.64.0.1", host)
        assertEquals(1, items.size)
        assertEquals(8810, items[0].port)
        assertNull(items[0].siteId)

        val evs = YardParsers.parseEvents(JSONObject("""{"events":[{"id":"e1","site_id":"cinema","site_name":"Cinema","at":"2026-12-13T10:00:00Z","from":"up","to":"down","message":"HTTP 503"}]}"""))
        assertEquals(1, evs.size)
        assertEquals("down", evs[0].to)
        assertEquals("HTTP 503", evs[0].message)
    }
}
