package com.openvibes.webyard

import org.json.JSONArray
import org.json.JSONObject
import java.time.Duration
import java.time.Instant
import kotlin.math.roundToInt

data class UserInfo(
    val id: String,
    val email: String,
    val name: String,
    val role: String,
    val createdAt: String,
)

data class AuthState(
    val needsOwner: Boolean,
    val registrationOpen: Boolean,
)

data class SiteLink(
    val label: String,
    val url: String,
)

data class SiteCheck(
    val kind: String = "http",
    val target: String = "",
    val expect: String = "200-399",
    val keyword: String = "",
    val intervalS: Int = 30,
    val timeoutS: Int = 5,
    val slowMs: Int = 1500,
    val failThreshold: Int = 2,
)

data class SiteIcon(
    val kind: String = "auto",
    val value: String = "",
)

data class SiteStatus(
    val state: String = "unknown",
    val since: String = "",
    val checkedAt: String = "",
    val latencyMs: Int? = null,
    val httpStatus: Int? = null,
    val message: String = "",
    val title: String = "",
    val uptime24h: Double? = null,
    val uptime7d: Double? = null,
    val spark: List<Double?> = emptyList(),
)

data class Site(
    val id: String,
    val name: String,
    val description: String = "",
    val url: String,
    val group: String = "",
    val tags: List<String> = emptyList(),
    val links: List<SiteLink> = emptyList(),
    val check: SiteCheck = SiteCheck(),
    val icon: SiteIcon = SiteIcon(),
    val accent: String = "",
    val pinned: Boolean = false,
    val paused: Boolean = false,
    val order: Int = 0,
    val notes: String = "",
    val status: SiteStatus = SiteStatus(),
)

data class SitesSummary(
    val total: Int = 0,
    val up: Int = 0,
    val slow: Int = 0,
    val down: Int = 0,
    val unknown: Int = 0,
    val paused: Int = 0,
)

data class SitesResponse(
    val sites: List<Site>,
    val summary: SitesSummary,
    val groups: List<String>,
)

data class HistoryBucket(
    val t: String,
    val up: Double?,
    val checks: Int,
    val avgMs: Int?,
)

data class DiscoverCandidate(
    val port: Int,
    val bind: String,
    val url: String,
    val title: String,
    val server: String,
    val siteId: String?,
)

data class YardEvent(
    val id: String,
    val siteId: String,
    val siteName: String,
    val at: String,
    val from: String,
    val to: String,
    val message: String,
)

data class ApiKeyInfo(
    val id: String,
    val name: String,
    val readOnly: Boolean,
    val createdAt: String,
    val lastUsedAt: String?,
    val prefix: String,
)

object YardParsers {
    fun normalizeServerUrl(raw: String): String {
        val trimmed = raw.trim().trimEnd('/')
        if (trimmed.isEmpty()) return ""
        return if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
            trimmed
        } else {
            "http://$trimmed"
        }
    }

    fun formatUptime(value: Double?): String {
        if (value == null) return "—"
        val pct = value * 100.0
        return if (pct >= 99.95) "100%" else String.format("%.1f%%", pct)
    }

    fun formatLatency(ms: Int?): String = if (ms == null) "—" else "$ms ms"

    fun relativeTime(iso: String): String {
        if (iso.isBlank()) return ""
        return try {
            val then = Instant.parse(iso)
            val secs = Duration.between(then, Instant.now()).seconds.coerceAtLeast(0)
            when {
                secs < 10 -> "just now"
                secs < 60 -> "${secs}s ago"
                secs < 3600 -> "${secs / 60}m ago"
                secs < 86400 -> "${secs / 3600}h ago"
                else -> "${secs / 86400}d ago"
            }
        } catch (_: Exception) {
            iso.take(16).replace('T', ' ')
        }
    }

    fun shortUrl(url: String): String =
        url.removePrefix("https://").removePrefix("http://").trimEnd('/')

    /** Who can open an address: null when it looks public, otherwise what the phone that scans it needs. */
    fun reach(url: String): String? {
        val host = try { java.net.URI(url).host } catch (_: Exception) { null }?.lowercase()?.trim('[', ']') ?: return null
        val v6 = ':' in host
        val ip = host.split('.').map { it.toIntOrNull() ?: -1 }.takeIf { it.size == 4 && it.all { n -> n in 0..255 } }
        val a = ip?.get(0) ?: -1
        val b = ip?.get(1) ?: -1
        return when {
            host == "localhost" || host.endsWith(".localhost") || a == 127 || host == "::1" ->
                "This address only works on the server itself, not on a phone."
            a == 100 && b in 64..127 || host.endsWith(".ts.net") || host.startsWith("fd7a:115c:a1e0:") ->
                "Opens only on phones connected to your Tailscale network."
            a == 10 || a == 172 && b in 16..31 || a == 192 && b == 168 || a == 169 && b == 254 ||
                v6 && Regex("^f[cde]").containsMatchIn(host) ||
                Regex("\\.(local|lan|home|internal|home\\.arpa)$").containsMatchIn(host) || !v6 && '.' !in host ->
                "Opens only on phones on the same network."
            else -> null
        }
    }

    fun parseUser(obj: JSONObject): UserInfo = UserInfo(
        id = obj.optString("id"),
        email = obj.optString("email"),
        name = obj.optString("name"),
        role = obj.optString("role", "member"),
        createdAt = obj.optString("created_at"),
    )

    fun parseStatus(obj: JSONObject?): SiteStatus {
        if (obj == null) return SiteStatus()
        val sparkArr = obj.optJSONArray("spark")
        val spark = buildList {
            if (sparkArr != null) {
                for (i in 0 until sparkArr.length()) {
                    add(if (sparkArr.isNull(i)) null else sparkArr.optDouble(i))
                }
            }
        }
        return SiteStatus(
            state = obj.optString("state", "unknown"),
            since = obj.optString("since"),
            checkedAt = obj.optString("checked_at"),
            latencyMs = if (obj.isNull("latency_ms")) null else obj.optInt("latency_ms"),
            httpStatus = if (obj.isNull("http_status")) null else obj.optInt("http_status"),
            message = obj.optString("message"),
            title = obj.optString("title"),
            uptime24h = if (obj.isNull("uptime_24h")) null else obj.optDouble("uptime_24h"),
            uptime7d = if (obj.isNull("uptime_7d")) null else obj.optDouble("uptime_7d"),
            spark = spark,
        )
    }

    fun parseSite(obj: JSONObject): Site {
        val tagsArr = obj.optJSONArray("tags") ?: JSONArray()
        val tags = (0 until tagsArr.length()).mapNotNull { tagsArr.optString(it).takeIf { s -> s.isNotEmpty() } }

        val linksArr = obj.optJSONArray("links") ?: JSONArray()
        val links = (0 until linksArr.length()).mapNotNull { i ->
            linksArr.optJSONObject(i)?.let {
                SiteLink(label = it.optString("label"), url = it.optString("url"))
            }
        }

        val checkObj = obj.optJSONObject("check")
        val check = if (checkObj != null) {
            SiteCheck(
                kind = checkObj.optString("kind", "http"),
                target = checkObj.optString("target"),
                expect = checkObj.optString("expect", "200-399"),
                keyword = checkObj.optString("keyword"),
                intervalS = checkObj.optInt("interval_s", 30),
                timeoutS = checkObj.optInt("timeout_s", 5),
                slowMs = checkObj.optInt("slow_ms", 1500),
                failThreshold = checkObj.optInt("fail_threshold", 2),
            )
        } else SiteCheck()

        val iconObj = obj.optJSONObject("icon")
        val icon = if (iconObj != null) {
            SiteIcon(kind = iconObj.optString("kind", "auto"), value = iconObj.optString("value"))
        } else SiteIcon()

        return Site(
            id = obj.optString("id"),
            name = obj.optString("name"),
            description = obj.optString("description"),
            url = obj.optString("url"),
            group = obj.optString("group"),
            tags = tags,
            links = links,
            check = check,
            icon = icon,
            accent = obj.optString("accent"),
            pinned = obj.optBoolean("pinned", false),
            paused = obj.optBoolean("paused", false),
            order = obj.optInt("order", 0),
            notes = obj.optString("notes"),
            status = parseStatus(obj.optJSONObject("status")),
        )
    }

    fun parseSitesResponse(obj: JSONObject): SitesResponse {
        val sitesArr = obj.optJSONArray("sites") ?: JSONArray()
        val sites = (0 until sitesArr.length()).mapNotNull { sitesArr.optJSONObject(it)?.let(::parseSite) }

        val sumObj = obj.optJSONObject("summary")
        val summary = if (sumObj != null) {
            SitesSummary(
                total = sumObj.optInt("total", sites.size),
                up = sumObj.optInt("up"),
                slow = sumObj.optInt("slow"),
                down = sumObj.optInt("down"),
                unknown = sumObj.optInt("unknown"),
                paused = sumObj.optInt("paused"),
            )
        } else SitesSummary(total = sites.size)

        val groupsArr = obj.optJSONArray("groups") ?: JSONArray()
        val groups = (0 until groupsArr.length()).mapNotNull { groupsArr.optString(it).takeIf { s -> s.isNotEmpty() } }

        return SitesResponse(sites = sites, summary = summary, groups = groups)
    }

    fun parseHistory(obj: JSONObject): List<HistoryBucket> {
        val arr = obj.optJSONArray("buckets") ?: JSONArray()
        return (0 until arr.length()).mapNotNull { i ->
            arr.optJSONObject(i)?.let { b ->
                HistoryBucket(
                    t = b.optString("t"),
                    up = if (b.isNull("up")) null else b.optDouble("up"),
                    checks = b.optInt("checks"),
                    avgMs = if (b.isNull("avg_ms")) null else b.optDouble("avg_ms").roundToInt(),
                )
            }
        }
    }

    fun parseDiscover(obj: JSONObject): Pair<String, List<DiscoverCandidate>> {
        val host = obj.optString("host")
        val arr = obj.optJSONArray("candidates") ?: JSONArray()
        val items = (0 until arr.length()).mapNotNull { i ->
            arr.optJSONObject(i)?.let { c ->
                DiscoverCandidate(
                    port = c.optInt("port"),
                    bind = c.optString("bind"),
                    url = c.optString("url"),
                    title = c.optString("title"),
                    server = c.optString("server"),
                    siteId = if (c.isNull("site_id")) null else c.optString("site_id").takeIf { it.isNotEmpty() },
                )
            }
        }
        return host to items
    }

    fun parseEvents(obj: JSONObject): List<YardEvent> {
        val arr = obj.optJSONArray("events") ?: JSONArray()
        return (0 until arr.length()).mapNotNull { i ->
            arr.optJSONObject(i)?.let { e ->
                YardEvent(
                    id = e.optString("id"),
                    siteId = e.optString("site_id"),
                    siteName = e.optString("site_name"),
                    at = e.optString("at"),
                    from = e.optString("from"),
                    to = e.optString("to"),
                    message = e.optString("message"),
                )
            }
        }
    }

    fun parseKeys(obj: JSONObject): List<ApiKeyInfo> {
        val arr = obj.optJSONArray("keys") ?: JSONArray()
        return (0 until arr.length()).mapNotNull { i ->
            arr.optJSONObject(i)?.let { k ->
                ApiKeyInfo(
                    id = k.optString("id"),
                    name = k.optString("name"),
                    readOnly = k.optBoolean("read_only"),
                    createdAt = k.optString("created_at"),
                    lastUsedAt = if (k.isNull("last_used_at")) null else k.optString("last_used_at").takeIf { it.isNotEmpty() },
                    prefix = k.optString("prefix"),
                )
            }
        }
    }
}
