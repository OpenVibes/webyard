package com.openvibes.webyard

import android.app.Application
import android.content.Context
import android.content.Intent
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.json.JSONObject

enum class Tab { YARD, DISCOVER, EVENTS, SETTINGS }

data class YardUiState(
    val serverUrl: String = "",
    val token: String = "",
    val user: UserInfo? = null,
    val authState: AuthState? = null,
    val connecting: Boolean = false,
    val connectError: String? = null,
    val activeTab: Tab = Tab.YARD,
    val sites: List<Site> = emptyList(),
    val summary: SitesSummary = SitesSummary(),
    val groups: List<String> = emptyList(),
    val filterState: String = "",
    val filterGroup: String = "",
    val searchQuery: String = "",
    val loadingSites: Boolean = false,
    val selectedSiteId: String? = null,
    val detailHistoryHours: Int = 24,
    val detailHistory: List<HistoryBucket> = emptyList(),
    val detailEvents: List<YardEvent> = emptyList(),
    val checkingIds: Set<String> = emptySet(),
    val discoverHost: String = "",
    val discoverItems: List<DiscoverCandidate> = emptyList(),
    val loadingDiscover: Boolean = false,
    val events: List<YardEvent> = emptyList(),
    val loadingEvents: Boolean = false,
    val keys: List<ApiKeyInfo> = emptyList(),
    val createdKeyToken: String? = null,
    val banner: String? = null,
    val sseConnected: Boolean = false,
)

class YardStore(app: Application) : AndroidViewModel(app) {
    private val prefs = app.getSharedPreferences("webyard_session", Context.MODE_PRIVATE)
    private val _state = MutableStateFlow(
        YardUiState(
            serverUrl = prefs.getString("server_url", "").orEmpty(),
            token = prefs.getString("token", "").orEmpty(),
        )
    )
    val state: StateFlow<YardUiState> = _state.asStateFlow()

    private var api: WebYardApi? = null
    private var sseJob: Job? = null
    private var testHookApplied = false

    init {
        val savedUrl = _state.value.serverUrl
        val savedTok = _state.value.token
        if (savedUrl.isNotBlank() && savedTok.isNotBlank()) {
            api = WebYardApi(savedUrl, savedTok)
            viewModelScope.launch { resumeSession() }
        }
    }

    fun currentApi(): WebYardApi? = api

    fun applyTestHookIfDebug(intent: Intent?) {
        if (!BuildConfig.DEBUG || testHookApplied || intent == null) return
        val testServer = intent.getStringExtra("test_server")?.trim().orEmpty()
        val testEmail = intent.getStringExtra("test_email")?.trim().orEmpty()
        val testPassword = intent.getStringExtra("test_password").orEmpty()
        val testOpen = intent.getStringExtra("test_open")?.trim().orEmpty()
        if (testServer.isEmpty()) return
        testHookApplied = true

        viewModelScope.launch {
            val url = YardParsers.normalizeServerUrl(testServer)
            _state.update { it.copy(serverUrl = url, connecting = true, connectError = null) }
            try {
                val client = WebYardApi(url)
                val (token, user) = client.login(testEmail, testPassword)
                saveSession(url, token, user)
                refreshSites()
                refreshEvents()
                refreshDiscover()
                refreshKeys()
                startSse()
                when {
                    testOpen == "discover" -> _state.update { it.copy(activeTab = Tab.DISCOVER) }
                    testOpen == "events" -> _state.update { it.copy(activeTab = Tab.EVENTS) }
                    testOpen == "settings" -> _state.update { it.copy(activeTab = Tab.SETTINGS) }
                    testOpen.startsWith("site:") -> {
                        val id = testOpen.removePrefix("site:")
                        openSite(if (id == "first") _state.value.sites.firstOrNull()?.id.orEmpty() else id)
                    }
                }
            } catch (e: Exception) {
                _state.update { it.copy(connecting = false, connectError = e.message ?: "Test login failed") }
            }
        }
    }

    private suspend fun resumeSession() {
        val client = api ?: return
        _state.update { it.copy(connecting = true, connectError = null) }
        try {
            val user = client.me()
            _state.update { it.copy(user = user, connecting = false) }
            refreshSites()
            startSse()
        } catch (e: ApiException) {
            if (e.status == 401) {
                clearSession()
            } else {
                _state.update { it.copy(connecting = false, banner = e.message) }
            }
        } catch (e: Exception) {
            _state.update { it.copy(connecting = false, connectError = "Could not reach server: ${e.message}") }
        }
    }

    fun checkServer(rawUrl: String) {
        val url = YardParsers.normalizeServerUrl(rawUrl)
        if (url.isBlank()) {
            _state.update { it.copy(connectError = "Enter your server URL") }
            return
        }
        viewModelScope.launch {
            _state.update { it.copy(serverUrl = url, connecting = true, connectError = null) }
            try {
                val client = WebYardApi(url)
                client.health()
                val auth = client.authState()
                _state.update { it.copy(authState = auth, connecting = false) }
            } catch (e: Exception) {
                _state.update { it.copy(connecting = false, connectError = e.message ?: "Could not reach WebYard") }
            }
        }
    }

    fun signIn(rawUrl: String, email: String, password: String, name: String = "", register: Boolean = false) {
        val url = YardParsers.normalizeServerUrl(rawUrl)
        if (url.isBlank() || email.isBlank() || password.isBlank()) {
            _state.update { it.copy(connectError = "Fill in server, email and password") }
            return
        }
        viewModelScope.launch {
            _state.update { it.copy(serverUrl = url, connecting = true, connectError = null) }
            try {
                val client = WebYardApi(url)
                val (token, user) = if (register) {
                    client.register(email.trim(), password, name.trim().ifBlank { "Owner" })
                } else {
                    client.login(email.trim(), password)
                }
                saveSession(url, token, user)
                refreshSites()
                startSse()
            } catch (e: Exception) {
                _state.update { it.copy(connecting = false, connectError = e.message ?: "Sign in failed") }
            }
        }
    }

    private fun saveSession(url: String, token: String, user: UserInfo) {
        prefs.edit().putString("server_url", url).putString("token", token).apply()
        api = WebYardApi(url, token)
        _state.update {
            it.copy(
                serverUrl = url,
                token = token,
                user = user,
                connecting = false,
                connectError = null,
            )
        }
    }

    fun signOut() {
        val client = api
        viewModelScope.launch {
            client?.logout()
            clearSession()
        }
    }

    private fun clearSession() {
        sseJob?.cancel()
        sseJob = null
        api = null
        prefs.edit().remove("token").apply()
        _state.update {
            YardUiState(serverUrl = it.serverUrl)
        }
    }

    private fun startSse() {
        sseJob?.cancel()
        val client = api ?: return
        sseJob = viewModelScope.launch {
            while (isActive) {
                try {
                    _state.update { it.copy(sseConnected = true) }
                    client.streamEvents { event, data ->
                        when (event) {
                            "status" -> {
                                try {
                                    val obj = JSONObject(data)
                                    val id = obj.optString("id")
                                    val st = YardParsers.parseStatus(obj.optJSONObject("status"))
                                    _state.update { cur ->
                                        val updated = cur.sites.map { if (it.id == id) it.copy(status = st) else it }
                                        cur.copy(sites = updated, summary = computeSummary(updated))
                                    }
                                } catch (_: Exception) {}
                            }
                            "event" -> {
                                try {
                                    val e = JSONObject(data)
                                    val ev = YardEvent(
                                        id = e.optString("id"),
                                        siteId = e.optString("site_id"),
                                        siteName = e.optString("site_name"),
                                        at = e.optString("at"),
                                        from = e.optString("from"),
                                        to = e.optString("to"),
                                        message = e.optString("message"),
                                    )
                                    _state.update { cur -> cur.copy(events = (listOf(ev) + cur.events).take(60)) }
                                } catch (_: Exception) {}
                            }
                            "sites" -> viewModelScope.launch { refreshSites() }
                        }
                    }
                } catch (_: Exception) {
                    _state.update { it.copy(sseConnected = false) }
                    delay(4_000)
                }
            }
        }
    }

    private fun computeSummary(sites: List<Site>): SitesSummary = SitesSummary(
        total = sites.size,
        up = sites.count { it.status.state == "up" },
        slow = sites.count { it.status.state == "slow" },
        down = sites.count { it.status.state == "down" },
        unknown = sites.count { it.status.state == "unknown" },
        paused = sites.count { it.status.state == "paused" },
    )

    fun selectTab(tab: Tab) {
        _state.update { it.copy(activeTab = tab, selectedSiteId = null) }
        when (tab) {
            Tab.YARD -> viewModelScope.launch { refreshSites() }
            Tab.DISCOVER -> viewModelScope.launch { refreshDiscover() }
            Tab.EVENTS -> viewModelScope.launch { refreshEvents() }
            Tab.SETTINGS -> viewModelScope.launch { refreshKeys() }
        }
    }

    fun setFilterState(state: String) {
        _state.update { it.copy(filterState = if (it.filterState == state) "" else state) }
    }

    fun setFilterGroup(group: String) {
        _state.update { it.copy(filterGroup = if (it.filterGroup == group) "" else group) }
    }

    fun setSearchQuery(q: String) {
        _state.update { it.copy(searchQuery = q) }
    }

    fun clearBanner() {
        _state.update { it.copy(banner = null) }
    }

    fun dismissCreatedKey() {
        _state.update { it.copy(createdKeyToken = null) }
    }

    suspend fun refreshSites() {
        val client = api ?: return
        _state.update { it.copy(loadingSites = true) }
        try {
            val res = client.listSites()
            _state.update {
                it.copy(
                    sites = res.sites,
                    summary = res.summary,
                    groups = res.groups,
                    loadingSites = false,
                )
            }
        } catch (e: Exception) {
            _state.update { it.copy(loadingSites = false, banner = e.message) }
        }
    }

    fun triggerRefreshSites() {
        viewModelScope.launch { refreshSites() }
    }

    fun openSite(id: String) {
        if (id.isBlank()) return
        _state.update { it.copy(selectedSiteId = id, detailHistory = emptyList(), detailEvents = emptyList()) }
        loadSiteDetails(id, _state.value.detailHistoryHours)
    }

    fun closeSite() {
        _state.update { it.copy(selectedSiteId = null) }
    }

    fun setHistoryHours(hours: Int) {
        val id = _state.value.selectedSiteId ?: return
        _state.update { it.copy(detailHistoryHours = hours) }
        loadSiteDetails(id, hours)
    }

    private fun loadSiteDetails(id: String, hours: Int) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                val site = client.getSite(id)
                val history = client.getHistory(id, hours)
                val evs = client.events(siteId = id, limit = 20)
                _state.update { cur ->
                    val updated = cur.sites.map { if (it.id == id) site else it }
                    cur.copy(sites = updated, detailHistory = history, detailEvents = evs)
                }
            } catch (e: Exception) {
                _state.update { it.copy(banner = e.message) }
            }
        }
    }

    fun checkNow(id: String) {
        val client = api ?: return
        viewModelScope.launch {
            _state.update { it.copy(checkingIds = it.checkingIds + id) }
            try {
                val site = client.checkSite(id)
                _state.update { cur ->
                    val updated = cur.sites.map { if (it.id == id) site else it }
                    cur.copy(
                        sites = updated,
                        summary = computeSummary(updated),
                        checkingIds = cur.checkingIds - id,
                    )
                }
                if (_state.value.selectedSiteId == id) {
                    loadSiteDetails(id, _state.value.detailHistoryHours)
                }
            } catch (e: Exception) {
                _state.update { it.copy(checkingIds = it.checkingIds - id, banner = e.message) }
            }
        }
    }

    fun togglePause(site: Site) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                val updatedSite = client.updateSite(site.id, JSONObject().put("paused", !site.paused))
                _state.update { cur ->
                    val updated = cur.sites.map { if (it.id == site.id) updatedSite else it }
                    cur.copy(sites = updated, summary = computeSummary(updated))
                }
            } catch (e: Exception) {
                _state.update { it.copy(banner = e.message) }
            }
        }
    }

    fun addSite(name: String, url: String, group: String, description: String) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                client.createSite(name.trim(), url.trim(), group.trim(), description.trim())
                refreshSites()
                if (_state.value.activeTab == Tab.DISCOVER) refreshDiscover()
                _state.update { it.copy(banner = "Added ${name.trim()} to yard") }
            } catch (e: Exception) {
                _state.update { it.copy(banner = e.message) }
            }
        }
    }

    fun deleteSite(id: String) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                client.deleteSite(id)
                _state.update { it.copy(selectedSiteId = null, banner = "Moved to trash") }
                refreshSites()
            } catch (e: Exception) {
                _state.update { it.copy(banner = e.message) }
            }
        }
    }

    suspend fun refreshDiscover() {
        val client = api ?: return
        _state.update { it.copy(loadingDiscover = true) }
        try {
            val (host, items) = client.discover()
            _state.update { it.copy(discoverHost = host, discoverItems = items, loadingDiscover = false) }
        } catch (e: Exception) {
            _state.update { it.copy(loadingDiscover = false, banner = e.message) }
        }
    }

    fun triggerRefreshDiscover() {
        viewModelScope.launch { refreshDiscover() }
    }

    suspend fun refreshEvents() {
        val client = api ?: return
        _state.update { it.copy(loadingEvents = true) }
        try {
            val evs = client.events(limit = 60)
            _state.update { it.copy(events = evs, loadingEvents = false) }
        } catch (e: Exception) {
            _state.update { it.copy(loadingEvents = false, banner = e.message) }
        }
    }

    fun triggerRefreshEvents() {
        viewModelScope.launch { refreshEvents() }
    }

    suspend fun refreshKeys() {
        val client = api ?: return
        try {
            val keys = client.listKeys()
            _state.update { it.copy(keys = keys) }
        } catch (_: Exception) {}
    }

    fun createKey(name: String, readOnly: Boolean) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                val (info, token) = client.createKey(name.trim(), readOnly)
                _state.update { it.copy(keys = listOf(info) + it.keys, createdKeyToken = token) }
            } catch (e: Exception) {
                _state.update { it.copy(banner = e.message) }
            }
        }
    }

    fun deleteKey(id: String) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                client.deleteKey(id)
                _state.update { it.copy(keys = it.keys.filterNot { k -> k.id == id }) }
            } catch (e: Exception) {
                _state.update { it.copy(banner = e.message) }
            }
        }
    }
}
