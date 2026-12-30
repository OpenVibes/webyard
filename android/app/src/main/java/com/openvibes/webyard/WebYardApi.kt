package com.openvibes.webyard

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.isActive
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.concurrent.ConcurrentHashMap

class ApiException(val status: Int, message: String) : Exception(message)

class WebYardApi(
    private val baseUrl: String,
    private val token: String? = null,
) {
    private val iconCache = ConcurrentHashMap<String, ByteArray>()

    private suspend fun request(
        method: String,
        path: String,
        body: JSONObject? = null,
        timeoutMs: Int = 10_000,
    ): JSONObject = withContext(Dispatchers.IO) {
        val conn = (URL("$baseUrl$path").openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = timeoutMs
            readTimeout = timeoutMs
            setRequestProperty("Accept", "application/json")
            setRequestProperty("X-WebYard", "1")
            if (!token.isNullOrBlank()) {
                setRequestProperty("Authorization", "Bearer $token")
            }
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        try {
            if (body != null) {
                conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else (conn.errorStream ?: conn.inputStream)
            val text = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            val json = if (text.isNotBlank()) {
                try { JSONObject(text) } catch (_: Exception) { JSONObject() }
            } else JSONObject()

            if (code !in 200..299) {
                val detail = json.optString("detail").ifBlank { "HTTP $code" }
                throw ApiException(code, detail)
            }
            json
        } finally {
            conn.disconnect()
        }
    }

    suspend fun health(): JSONObject = request("GET", "/api/v1/health", timeoutMs = 5_000)

    suspend fun authState(): AuthState {
        val obj = request("GET", "/api/v1/auth/state", timeoutMs = 5_000)
        return AuthState(
            needsOwner = obj.optBoolean("needs_owner"),
            registrationOpen = obj.optBoolean("registration_open"),
        )
    }

    suspend fun login(email: String, password: String): Pair<String, UserInfo> {
        val obj = request("POST", "/api/v1/auth/login", JSONObject().apply {
            put("email", email)
            put("password", password)
        })
        return obj.getString("token") to YardParsers.parseUser(obj.getJSONObject("user"))
    }

    suspend fun register(email: String, password: String, name: String): Pair<String, UserInfo> {
        val obj = request("POST", "/api/v1/auth/register", JSONObject().apply {
            put("email", email)
            put("password", password)
            put("name", name)
        })
        return obj.getString("token") to YardParsers.parseUser(obj.getJSONObject("user"))
    }

    suspend fun me(): UserInfo = YardParsers.parseUser(request("GET", "/api/v1/auth/me").getJSONObject("user"))

    suspend fun logout() {
        try { request("POST", "/api/v1/auth/logout") } catch (_: Exception) {}
    }

    suspend fun listSites(group: String = "", state: String = "", q: String = ""): SitesResponse {
        val params = buildList {
            if (group.isNotBlank()) add("group=${URLEncoder.encode(group, "UTF-8")}")
            if (state.isNotBlank()) add("state=${URLEncoder.encode(state, "UTF-8")}")
            if (q.isNotBlank()) add("q=${URLEncoder.encode(q, "UTF-8")}")
        }
        val qs = if (params.isEmpty()) "" else "?" + params.joinToString("&")
        return YardParsers.parseSitesResponse(request("GET", "/api/v1/sites$qs"))
    }

    suspend fun getSite(id: String): Site =
        YardParsers.parseSite(request("GET", "/api/v1/sites/$id").getJSONObject("site"))

    suspend fun createSite(
        name: String,
        url: String,
        group: String = "",
        description: String = "",
        checkKind: String = "http",
    ): Site {
        val body = JSONObject().apply {
            put("name", name)
            put("url", url)
            if (group.isNotBlank()) put("group", group)
            if (description.isNotBlank()) put("description", description)
            put("check", JSONObject().put("kind", checkKind))
        }
        return YardParsers.parseSite(request("POST", "/api/v1/sites", body).getJSONObject("site"))
    }

    suspend fun updateSite(id: String, fields: JSONObject): Site =
        YardParsers.parseSite(request("PATCH", "/api/v1/sites/$id", fields).getJSONObject("site"))

    suspend fun deleteSite(id: String) {
        request("DELETE", "/api/v1/sites/$id")
    }

    suspend fun checkSite(id: String): Site =
        YardParsers.parseSite(request("POST", "/api/v1/sites/$id/check", timeoutMs = 15_000).getJSONObject("site"))

    suspend fun getHistory(id: String, hours: Int = 24): List<HistoryBucket> =
        YardParsers.parseHistory(request("GET", "/api/v1/sites/$id/history?hours=$hours"))

    suspend fun discover(): Pair<String, List<DiscoverCandidate>> =
        YardParsers.parseDiscover(request("GET", "/api/v1/discover", timeoutMs = 15_000))

    suspend fun events(siteId: String = "", limit: Int = 50): List<YardEvent> {
        val qs = buildString {
            append("?limit=$limit")
            if (siteId.isNotBlank()) append("&site=${URLEncoder.encode(siteId, "UTF-8")}")
        }
        return YardParsers.parseEvents(request("GET", "/api/v1/events$qs"))
    }

    suspend fun listKeys(): List<ApiKeyInfo> = YardParsers.parseKeys(request("GET", "/api/v1/keys"))

    suspend fun createKey(name: String, readOnly: Boolean): Pair<ApiKeyInfo, String> {
        val obj = request("POST", "/api/v1/keys", JSONObject().apply {
            put("name", name)
            put("read_only", readOnly)
        })
        val k = obj.getJSONObject("key")
        val info = ApiKeyInfo(
            id = k.optString("id"),
            name = k.optString("name"),
            readOnly = k.optBoolean("read_only"),
            createdAt = k.optString("created_at"),
            lastUsedAt = if (k.isNull("last_used_at")) null else k.optString("last_used_at"),
            prefix = k.optString("prefix"),
        )
        return info to obj.getString("token")
    }

    suspend fun deleteKey(id: String) {
        request("DELETE", "/api/v1/keys/$id")
    }

    suspend fun fetchIconBytes(siteId: String): ByteArray? {
        iconCache[siteId]?.let { return it }
        return withContext(Dispatchers.IO) {
            try {
                val conn = (URL("$baseUrl/api/v1/sites/$siteId/icon").openConnection() as HttpURLConnection).apply {
                    connectTimeout = 4_000
                    readTimeout = 4_000
                    if (!token.isNullOrBlank()) setRequestProperty("Authorization", "Bearer $token")
                }
                try {
                    if (conn.responseCode == 200) {
                        val bytes = conn.inputStream.use { it.readBytes() }
                        if (bytes.isNotEmpty()) iconCache[siteId] = bytes
                        bytes
                    } else null
                } finally {
                    conn.disconnect()
                }
            } catch (_: Exception) {
                null
            }
        }
    }

    /** The site's address as a QR code picture, or its extra link number [link]. Null when the server can't draw it. */
    suspend fun fetchQrBytes(siteId: String, link: Int?): ByteArray? = withContext(Dispatchers.IO) {
        try {
            val query = if (link == null) "" else "?link=$link"
            val conn = (URL("$baseUrl/api/v1/sites/$siteId/qr$query").openConnection() as HttpURLConnection).apply {
                connectTimeout = 8_000
                readTimeout = 8_000
                if (!token.isNullOrBlank()) setRequestProperty("Authorization", "Bearer $token")
            }
            try {
                if (conn.responseCode == 200) conn.inputStream.use { it.readBytes() } else null
            } finally {
                conn.disconnect()
            }
        } catch (_: java.io.IOException) {
            null
        }
    }

    suspend fun streamEvents(onEvent: (event: String, data: String) -> Unit) = withContext(Dispatchers.IO) {
        val conn = (URL("$baseUrl/api/v1/stream").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 8_000
            readTimeout = 45_000
            setRequestProperty("Accept", "text/event-stream")
            if (!token.isNullOrBlank()) setRequestProperty("Authorization", "Bearer $token")
        }
        try {
            if (conn.responseCode != 200) throw ApiException(conn.responseCode, "SSE HTTP ${conn.responseCode}")
            BufferedReader(InputStreamReader(conn.inputStream, Charsets.UTF_8)).use { reader ->
                var currentEvent = "message"
                val dataBuf = StringBuilder()
                while (currentCoroutineContext().isActive) {
                    val line = reader.readLine() ?: break
                    when {
                        line.startsWith("event:") -> currentEvent = line.removePrefix("event:").trim()
                        line.startsWith("data:") -> {
                            if (dataBuf.isNotEmpty()) dataBuf.append('\n')
                            dataBuf.append(line.removePrefix("data:").trim())
                        }
                        line.isEmpty() -> {
                            if (dataBuf.isNotEmpty()) {
                                onEvent(currentEvent, dataBuf.toString())
                                dataBuf.setLength(0)
                            }
                            currentEvent = "message"
                        }
                    }
                }
            }
        } finally {
            conn.disconnect()
        }
    }
}
