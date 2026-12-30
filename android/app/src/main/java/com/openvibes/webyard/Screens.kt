package com.openvibes.webyard

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun WebYardApp(store: YardStore) {
    val state by store.state.collectAsState()
    var showAddDialog by remember { mutableStateOf(false) }

    if (state.user == null) {
        ConnectScreen(state = state, store = store)
        return
    }

    val selectedSite = state.selectedSiteId?.let { id -> state.sites.find { it.id == id } }

    Scaffold(
        containerColor = YardColors.Bg,
        bottomBar = {
            if (selectedSite == null) {
                NavigationBar(
                    containerColor = YardColors.Panel,
                    tonalElevation = 0.dp,
                ) {
                    val items = listOf(
                        Triple(Tab.YARD, "Yard", Icons.Default.GridView),
                        Triple(Tab.DISCOVER, "Discover", Icons.Default.Radar),
                        Triple(Tab.EVENTS, "Events", Icons.Default.Timeline),
                        Triple(Tab.SETTINGS, "Settings", Icons.Default.Settings),
                    )
                    items.forEach { (tab, label, icon) ->
                        val selected = state.activeTab == tab
                        NavigationBarItem(
                            selected = selected,
                            onClick = { store.selectTab(tab) },
                            icon = { Icon(icon, contentDescription = label) },
                            label = { Text(label, fontSize = 11.sp) },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = YardColors.Brand,
                                selectedTextColor = YardColors.Text,
                                unselectedIconColor = YardColors.Dim,
                                unselectedTextColor = YardColors.Dim,
                                indicatorColor = YardColors.Panel2,
                            ),
                        )
                    }
                }
            }
        },
        floatingActionButton = {
            if (selectedSite == null && state.activeTab == Tab.YARD && state.user?.role == "owner") {
                FloatingActionButton(
                    onClick = { showAddDialog = true },
                    containerColor = YardColors.Brand,
                    contentColor = Color(0xFF06101F),
                    shape = RoundedCornerShape(14.dp),
                ) {
                    Icon(Icons.Default.Add, contentDescription = "Add site")
                }
            }
        },
    ) { innerPadding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .background(YardColors.Bg)
        ) {
            if (selectedSite != null) {
                SiteDetailScreen(
                    site = selectedSite,
                    state = state,
                    store = store,
                )
            } else {
                when (state.activeTab) {
                    Tab.YARD -> YardScreen(state = state, store = store)
                    Tab.DISCOVER -> DiscoverScreen(state = state, store = store)
                    Tab.EVENTS -> EventsScreen(state = state, store = store)
                    Tab.SETTINGS -> SettingsScreen(state = state, store = store)
                }
            }

            state.banner?.let { msg ->
                Surface(
                    color = YardColors.Panel2,
                    border = BorderStroke(1.dp, YardColors.Line2),
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(16.dp)
                        .clickable { store.clearBanner() },
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(msg, color = YardColors.Text, fontSize = 13.sp, modifier = Modifier.weight(1f, fill = false))
                        Icon(Icons.Default.Close, contentDescription = "Dismiss", tint = YardColors.Dim, modifier = Modifier.size(16.dp))
                    }
                }
            }
        }
    }

    if (showAddDialog) {
        AddSiteDialog(
            onDismiss = { showAddDialog = false },
            onAdd = { name, url, group, desc ->
                store.addSite(name, url, group, desc)
                showAddDialog = false
            },
        )
    }
}

@Composable
private fun ConnectScreen(state: YardUiState, store: YardStore) {
    var server by remember(state.serverUrl) { mutableStateOf(state.serverUrl) }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var name by remember { mutableStateOf("") }
    val needsOwner = state.authState?.needsOwner == true

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(YardColors.Bg)
            .statusBarsPadding()
            .navigationBarsPadding()
            .padding(24.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .widthIn(max = 400.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                WebYardMark(size = 44.dp)
                Column {
                    Text("WebYard", color = YardColors.Text, fontSize = 24.sp, fontWeight = FontWeight.Bold)
                    Text(
                        "Every web app on your server, one glance away.",
                        color = YardColors.Dim,
                        fontSize = 13.sp,
                    )
                }
            }

            Surface(
                color = YardColors.Panel,
                border = BorderStroke(1.dp, YardColors.Line),
                shape = RoundedCornerShape(12.dp),
            ) {
                Column(
                    modifier = Modifier.padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    OutlinedTextField(
                        value = server,
                        onValueChange = { server = it },
                        label = { Text("Server URL") },
                        placeholder = { Text("http://100.64.0.1:8780") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                        colors = yardTextFieldColors(),
                    )

                    if (state.authState == null) {
                        Button(
                            onClick = { store.checkServer(server) },
                            enabled = !state.connecting,
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                            shape = RoundedCornerShape(8.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = YardColors.Brand, contentColor = Color(0xFF06101F)),
                        ) {
                            if (state.connecting) {
                                CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = Color(0xFF06101F))
                            } else {
                                Text("Continue", fontWeight = FontWeight.SemiBold)
                            }
                        }
                    } else {
                        if (needsOwner) {
                            OutlinedTextField(
                                value = name,
                                onValueChange = { name = it },
                                label = { Text("Your name") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                                colors = yardTextFieldColors(),
                            )
                        }
                        OutlinedTextField(
                            value = email,
                            onValueChange = { email = it },
                            label = { Text("Email") },
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                            colors = yardTextFieldColors(),
                        )
                        OutlinedTextField(
                            value = password,
                            onValueChange = { password = it },
                            label = { Text("Password") },
                            visualTransformation = PasswordVisualTransformation(),
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                            colors = yardTextFieldColors(),
                        )
                        Button(
                            onClick = { store.signIn(server, email, password, name, register = needsOwner) },
                            enabled = !state.connecting,
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                            shape = RoundedCornerShape(8.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = YardColors.Brand, contentColor = Color(0xFF06101F)),
                        ) {
                            if (state.connecting) {
                                CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = Color(0xFF06101F))
                            } else {
                                Text(if (needsOwner) "Create owner account" else "Sign in", fontWeight = FontWeight.SemiBold)
                            }
                        }
                    }

                    state.connectError?.let { err ->
                        Text(err, color = YardColors.Down, fontSize = 13.sp)
                    }
                }
            }

            Text(
                "Connects over your Tailscale or WireGuard tailnet. Your server address is never hardcoded.",
                color = YardColors.Dim,
                fontSize = 12.sp,
            )
        }
    }
}

@Composable
private fun YardScreen(state: YardUiState, store: YardStore) {
    val context = LocalContext.current
    val filtered = remember(state.sites, state.filterState, state.filterGroup, state.searchQuery) {
        val q = state.searchQuery.trim().lowercase()
        state.sites.filter { s ->
            (state.filterState.isEmpty() || s.status.state == state.filterState) &&
                (state.filterGroup.isEmpty() || s.group == state.filterGroup) &&
                (q.isEmpty() || s.name.lowercase().contains(q) || s.url.lowercase().contains(q) || s.description.lowercase().contains(q))
        }
    }
    val grouped = remember(filtered) {
        val pinned = filtered.filter { it.pinned }
        val rest = filtered.filterNot { it.pinned }.groupBy { it.group.ifBlank { "Apps" } }
        buildList {
            if (pinned.isNotEmpty()) add("Pinned" to pinned)
            rest.toSortedMap().forEach { (g, list) -> add(g to list) }
        }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 92.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    WebYardMark(size = 30.dp)
                    Column {
                        Text("WebYard", color = YardColors.Text, fontSize = 20.sp, fontWeight = FontWeight.Bold)
                        SummaryLine(state.summary, state.sseConnected)
                    }
                }
                IconButton(onClick = { store.triggerRefreshSites() }) {
                    Icon(Icons.Default.Refresh, contentDescription = "Refresh", tint = YardColors.Dim)
                }
            }
        }

        item {
            OutlinedTextField(
                value = state.searchQuery,
                onValueChange = { store.setSearchQuery(it) },
                placeholder = { Text("Filter sites…", color = YardColors.Dim) },
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null, tint = YardColors.Dim, modifier = Modifier.size(18.dp)) },
                trailingIcon = {
                    if (state.searchQuery.isNotEmpty()) {
                        IconButton(onClick = { store.setSearchQuery("") }) {
                            Icon(Icons.Default.Close, contentDescription = "Clear", tint = YardColors.Dim, modifier = Modifier.size(16.dp))
                        }
                    }
                },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp),
                colors = yardTextFieldColors(),
            )
        }

        item {
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                StateChip("All", state.summary.total, state.filterState == "", null) { store.setFilterState("") }
                if (state.summary.up > 0) StateChip("Up", state.summary.up, state.filterState == "up", YardColors.Live) { store.setFilterState("up") }
                if (state.summary.slow > 0) StateChip("Slow", state.summary.slow, state.filterState == "slow", YardColors.Slow) { store.setFilterState("slow") }
                if (state.summary.down > 0) StateChip("Down", state.summary.down, state.filterState == "down", YardColors.Down) { store.setFilterState("down") }
                if (state.summary.paused > 0) StateChip("Paused", state.summary.paused, state.filterState == "paused", YardColors.Idle) { store.setFilterState("paused") }
            }
        }

        if (state.groups.isNotEmpty()) {
            item {
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    state.groups.forEach { g ->
                        val active = state.filterGroup == g
                        Surface(
                            shape = RoundedCornerShape(99.dp),
                            color = if (active) YardColors.Brand.copy(alpha = 0.2f) else Color.Transparent,
                            border = BorderStroke(1.dp, if (active) YardColors.Brand else YardColors.Line2),
                            modifier = Modifier.clickable { store.setFilterGroup(g) },
                        ) {
                            Text(
                                g,
                                color = if (active) YardColors.Brand2 else YardColors.Dim,
                                fontSize = 12.sp,
                                modifier = Modifier.padding(horizontal = 11.dp, vertical = 5.dp),
                            )
                        }
                    }
                }
            }
        }

        if (filtered.isEmpty() && !state.loadingSites) {
            item {
                Box(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 48.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text("No matching sites.", color = YardColors.Dim, fontSize = 14.sp)
                }
            }
        }

        grouped.forEach { (groupName, sites) ->
            item(key = "header_$groupName") {
                Text(
                    "${groupName.uppercase()}  ·  ${sites.size}",
                    color = YardColors.Dim,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 0.8.sp,
                    modifier = Modifier.padding(top = 8.dp, bottom = 2.dp),
                )
            }
            items(sites, key = { it.id }) { site ->
                SiteCard(
                    site = site,
                    checking = site.id in state.checkingIds,
                    api = store.currentApi(),
                    onOpenDetail = { store.openSite(site.id) },
                    onLaunchUrl = { openUrl(context, site.url) },
                    onCheckNow = { store.checkNow(site.id) },
                )
            }
        }
    }
}

@Composable
private fun SummaryLine(summary: SitesSummary, live: Boolean) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(
            modifier = Modifier
                .size(7.dp)
                .clip(CircleShape)
                .background(if (summary.down > 0) YardColors.Down else if (live) YardColors.Live else YardColors.Idle)
        )
        val parts = buildList {
            add("${summary.up} up")
            if (summary.slow > 0) add("${summary.slow} slow")
            if (summary.down > 0) add("${summary.down} down")
            if (summary.paused > 0) add("${summary.paused} paused")
        }
        Text(parts.joinToString(" · "), color = YardColors.Dim, fontSize = 12.sp)
    }
}

@Composable
private fun StateChip(label: String, count: Int?, active: Boolean, dotColor: Color?, onClick: () -> Unit) {
    Surface(
        shape = RoundedCornerShape(99.dp),
        color = if (active) YardColors.Text else Color.Transparent,
        border = BorderStroke(1.dp, if (active) YardColors.Text else YardColors.Line2),
        modifier = Modifier.clickable(onClick = onClick),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 11.dp, vertical = 5.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp),
        ) {
            if (dotColor != null) {
                Box(modifier = Modifier.size(7.dp).clip(CircleShape).background(dotColor))
            }
            Text(
                if (count == null) label else "$label $count",
                color = if (active) YardColors.Bg else YardColors.Dim,
                fontSize = 12.sp,
                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
            )
        }
    }
}

@Composable
private fun SiteCard(
    site: Site,
    checking: Boolean,
    api: WebYardApi?,
    onOpenDetail: () -> Unit,
    onLaunchUrl: () -> Unit,
    onCheckNow: () -> Unit,
) {
    val stColor = YardColors.forState(site.status.state)
    val borderColor = if (site.status.state == "down") YardColors.DownBorder else YardColors.Line
    var showQr by remember { mutableStateOf(false) }
    if (showQr) QrDialog(site = site, api = api, onDismiss = { showQr = false })

    Surface(
        color = YardColors.Panel,
        border = BorderStroke(1.dp, borderColor),
        shape = RoundedCornerShape(10.dp),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onOpenDetail),
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                SiteIconBadge(site = site, api = api, size = 40.dp)
                Column(modifier = Modifier.weight(1f)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                        Text(
                            site.name,
                            color = YardColors.Text,
                            fontSize = 15.sp,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        if (site.pinned) {
                            Icon(Icons.Default.PushPin, contentDescription = "Pinned", tint = YardColors.Dim, modifier = Modifier.size(13.dp))
                        }
                    }
                    Text(
                        YardParsers.shortUrl(site.url),
                        color = YardColors.Dim,
                        fontSize = 12.sp,
                        fontFamily = FontFamily.Monospace,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                IconButton(onClick = { showQr = true }, modifier = Modifier.size(32.dp)) {
                    Icon(Icons.Default.QrCode, contentDescription = "Show QR code", tint = YardColors.Dim, modifier = Modifier.size(18.dp))
                }
                IconButton(onClick = onLaunchUrl, modifier = Modifier.size(32.dp)) {
                    Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = "Open", tint = YardColors.Brand, modifier = Modifier.size(18.dp))
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(7.dp),
            ) {
                Box(modifier = Modifier.size(8.dp).clip(CircleShape).background(stColor))
                Text(
                    YardColors.labelForState(site.status.state),
                    color = YardColors.Text,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                )
                if (site.status.state == "down" && site.status.message.isNotBlank()) {
                    Text(
                        site.status.message,
                        color = YardColors.Down,
                        fontSize = 12.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                } else {
                    Spacer(modifier = Modifier.weight(1f))
                }
                Text(
                    YardParsers.formatLatency(site.status.latencyMs),
                    color = YardColors.Dim,
                    fontSize = 12.sp,
                    fontFamily = FontFamily.Monospace,
                )
            }

            SparklineBars(spark = site.status.spark, height = 22.dp)

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    "24h ${YardParsers.formatUptime(site.status.uptime24h)}",
                    color = YardColors.Dim,
                    fontSize = 12.sp,
                )
                TextButton(
                    onClick = onCheckNow,
                    enabled = !checking,
                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp),
                    modifier = Modifier.height(26.dp),
                ) {
                    Text(
                        if (checking) "Checking…" else "Check now",
                        color = YardColors.Dim,
                        fontSize = 12.sp,
                    )
                }
            }
        }
    }
}

@Composable
private fun SiteIconBadge(site: Site, api: WebYardApi?, size: Dp) {
    var bitmap by remember(site.id, site.icon.kind) { mutableStateOf<ImageBitmap?>(null) }
    LaunchedEffect(site.id, site.icon.kind) {
        if (site.icon.kind != "emoji" && api != null) {
            val bytes = api.fetchIconBytes(site.id)
            if (bytes != null) {
                bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
            }
        }
    }

    val accent = if (site.accent.isNotBlank()) YardColors.parseHex(site.accent) else YardColors.Brand
    Box(
        modifier = Modifier
            .size(size)
            .clip(RoundedCornerShape(8.dp))
            .background(if (bitmap == null && site.icon.kind != "emoji") accent.copy(alpha = 0.16f) else YardColors.Panel2)
            .border(1.dp, YardColors.Line, RoundedCornerShape(8.dp)),
        contentAlignment = Alignment.Center,
    ) {
        when {
            site.icon.kind == "emoji" && site.icon.value.isNotBlank() -> {
                Text(site.icon.value, fontSize = (size.value * 0.52f).sp)
            }
            bitmap != null -> {
                Image(
                    bitmap = bitmap!!,
                    contentDescription = site.name,
                    modifier = Modifier.fillMaxSize().padding(5.dp),
                )
            }
            else -> {
                Text(
                    site.name.take(1).uppercase(),
                    color = accent,
                    fontWeight = FontWeight.Bold,
                    fontSize = (size.value * 0.44f).sp,
                )
            }
        }
    }
}

@Composable
fun SparklineBars(spark: List<Double?>, height: Dp = 24.dp, modifier: Modifier = Modifier) {
    val buckets = if (spark.isEmpty()) List(48) { null } else spark
    Canvas(modifier = modifier.fillMaxWidth().height(height)) {
        val count = buckets.size.coerceAtLeast(1)
        val gap = 2.dp.toPx()
        val barW = ((size.width - gap * (count - 1)) / count).coerceAtLeast(1.5f)
        buckets.forEachIndexed { idx, value ->
            val x = idx * (barW + gap)
            val (color, frac) = when {
                value == null -> YardColors.Line to 0.12f
                value >= 0.99 -> YardColors.Live to 1f
                value >= 0.5 -> YardColors.Slow to (0.45f + (value.toFloat() * 0.5f))
                else -> YardColors.Down to 0.72f
            }
            val h = (size.height * frac).coerceAtLeast(3f)
            drawRoundRect(
                color = color,
                topLeft = Offset(x, size.height - h),
                size = Size(barW, h),
                cornerRadius = CornerRadius(2f, 2f),
            )
        }
    }
}

/** The site's address as a QR code for another phone to scan, with a chip per extra link. The server draws the picture. */
@Composable
private fun QrDialog(site: Site, api: WebYardApi?, onDismiss: () -> Unit) {
    var link by remember { mutableStateOf<Int?>(null) }          // null = the app itself
    var picture by remember { mutableStateOf<ImageBitmap?>(null) }
    var failed by remember { mutableStateOf(false) }
    val url = link?.let { site.links.getOrNull(it)?.url } ?: site.url
    LaunchedEffect(link) {
        picture = null
        failed = false
        val bytes = api?.fetchQrBytes(site.id, link)
        picture = bytes?.let { BitmapFactory.decodeByteArray(it, 0, it.size)?.asImageBitmap() }
        failed = picture == null
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = YardColors.Panel,
        title = { Text(site.name, color = YardColors.Text, fontSize = 18.sp, fontWeight = FontWeight.SemiBold) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if (site.links.isNotEmpty()) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.horizontalScroll(rememberScrollState()),
                    ) {
                        StateChip("App", null, link == null, null) { link = null }
                        site.links.forEachIndexed { i, l -> StateChip(l.label, null, link == i, null) { link = i } }
                    }
                }
                Box(
                    modifier = Modifier.fillMaxWidth().aspectRatio(1f).clip(RoundedCornerShape(8.dp)).background(Color.White),
                    contentAlignment = Alignment.Center,
                ) {
                    picture?.let { Image(bitmap = it, contentDescription = "QR code for $url", modifier = Modifier.fillMaxSize()) }
                    if (failed) {
                        Text(
                            "Can't load the QR code. The server may need an update.",
                            color = Color(0xFF3A3F4B),
                            fontSize = 13.sp,
                            modifier = Modifier.padding(24.dp),
                        )
                    }
                }
                Text(url, color = YardColors.Text, fontSize = 13.sp, fontFamily = FontFamily.Monospace)
                YardParsers.reach(url)?.let { Text(it, color = YardColors.Dim, fontSize = 12.sp) }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Done", color = YardColors.Brand2) } },
    )
}

@Composable
private fun SiteDetailScreen(site: Site, state: YardUiState, store: YardStore) {
    val context = LocalContext.current
    val stColor = YardColors.forState(site.status.state)
    val checking = site.id in state.checkingIds
    var showQr by remember { mutableStateOf(false) }
    if (showQr) QrDialog(site = site, api = store.currentApi(), onDismiss = { showQr = false })

    LazyColumn(
        modifier = Modifier.fillMaxSize().statusBarsPadding(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                IconButton(onClick = { store.closeSite() }) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back", tint = YardColors.Text)
                }
                Text("Back to Yard", color = YardColors.Dim, fontSize = 14.sp)
            }
        }

        item {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                SiteIconBadge(site = site, api = store.currentApi(), size = 52.dp)
                Column(modifier = Modifier.weight(1f)) {
                    Text(site.name, color = YardColors.Text, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                    Text(
                        site.url,
                        color = YardColors.Brand,
                        fontSize = 13.sp,
                        fontFamily = FontFamily.Monospace,
                        modifier = Modifier.clickable { openUrl(context, site.url) },
                    )
                    if (site.description.isNotBlank()) {
                        Text(site.description, color = YardColors.Dim, fontSize = 13.sp, modifier = Modifier.padding(top = 2.dp))
                    }
                }
                IconButton(onClick = { showQr = true }) {
                    Icon(Icons.Default.QrCode, contentDescription = "Show QR code", tint = YardColors.Text)
                }
            }
        }

        item {
            Surface(
                color = YardColors.Panel,
                border = BorderStroke(1.dp, if (site.status.state == "down") YardColors.DownBorder else YardColors.Line),
                shape = RoundedCornerShape(10.dp),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Box(modifier = Modifier.size(12.dp).clip(CircleShape).background(stColor))
                        Text(YardColors.labelForState(site.status.state), color = YardColors.Text, fontSize = 24.sp, fontWeight = FontWeight.Bold)
                        site.status.latencyMs?.let {
                            Text("$it ms", color = YardColors.Dim, fontSize = 15.sp, fontFamily = FontFamily.Monospace)
                        }
                        site.status.httpStatus?.let {
                            Text("HTTP $it", color = YardColors.Dim, fontSize = 13.sp, fontFamily = FontFamily.Monospace)
                        }
                    }
                    if (site.status.message.isNotBlank()) {
                        Text(site.status.message, color = YardColors.Down, fontSize = 13.sp)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = { openUrl(context, site.url) },
                            colors = ButtonDefaults.buttonColors(containerColor = YardColors.Brand, contentColor = Color(0xFF06101F)),
                            shape = RoundedCornerShape(8.dp),
                        ) {
                            Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(6.dp))
                            Text("Open", fontWeight = FontWeight.SemiBold)
                        }
                        OutlinedButton(
                            onClick = { store.checkNow(site.id) },
                            enabled = !checking,
                            border = BorderStroke(1.dp, YardColors.Line2),
                            shape = RoundedCornerShape(8.dp),
                        ) {
                            Text(if (checking) "Checking…" else "Check now", color = YardColors.Text)
                        }
                        if (state.user?.role == "owner") {
                            OutlinedButton(
                                onClick = { store.togglePause(site) },
                                border = BorderStroke(1.dp, YardColors.Line2),
                                shape = RoundedCornerShape(8.dp),
                            ) {
                                Text(if (site.paused) "Resume" else "Pause", color = YardColors.Dim)
                            }
                        }
                    }
                }
            }
        }

        item {
            Surface(
                color = YardColors.Panel,
                border = BorderStroke(1.dp, YardColors.Line),
                shape = RoundedCornerShape(10.dp),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column {
                            Text("Uptime history", color = YardColors.Text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                            val pct = if (state.detailHistoryHours == 24) site.status.uptime24h else site.status.uptime7d
                            Text(
                                "${state.detailHistoryHours}h · ${YardParsers.formatUptime(pct)}",
                                color = YardColors.Dim,
                                fontSize = 12.sp,
                            )
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            listOf(24 to "24 h", 168 to "7 d").forEach { (hrs, label) ->
                                val active = state.detailHistoryHours == hrs
                                Surface(
                                    color = if (active) YardColors.Line2 else Color.Transparent,
                                    shape = RoundedCornerShape(6.dp),
                                    modifier = Modifier.clickable { store.setHistoryHours(hrs) },
                                ) {
                                    Text(
                                        label,
                                        color = if (active) YardColors.Text else YardColors.Dim,
                                        fontSize = 12.sp,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                    )
                                }
                            }
                        }
                    }
                    val bars = if (state.detailHistory.isNotEmpty()) state.detailHistory.map { it.up } else site.status.spark
                    SparklineBars(spark = bars, height = 56.dp)
                }
            }
        }

        if (site.links.isNotEmpty()) {
            item {
                Surface(
                    color = YardColors.Panel,
                    border = BorderStroke(1.dp, YardColors.Line),
                    shape = RoundedCornerShape(10.dp),
                ) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Extra links", color = YardColors.Text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.horizontalScroll(rememberScrollState())) {
                            site.links.forEach { link ->
                                OutlinedButton(
                                    onClick = { openUrl(context, link.url) },
                                    border = BorderStroke(1.dp, YardColors.Line2),
                                    shape = RoundedCornerShape(8.dp),
                                ) {
                                    Text(link.label, color = YardColors.Brand2, fontSize = 13.sp)
                                }
                            }
                        }
                    }
                }
            }
        }

        item {
            Surface(
                color = YardColors.Panel,
                border = BorderStroke(1.dp, YardColors.Line),
                shape = RoundedCornerShape(10.dp),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Check configuration", color = YardColors.Text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                    KeyValueRow("Kind", site.check.kind.uppercase())
                    KeyValueRow("Interval", "Every ${site.check.intervalS} s")
                    KeyValueRow("Timeout", "${site.check.timeoutS} s")
                    KeyValueRow("Slow threshold", "${site.check.slowMs} ms")
                    if (site.check.kind == "http") KeyValueRow("Expected status", site.check.expect)
                }
            }
        }

        if (state.detailEvents.isNotEmpty()) {
            item {
                Text("RECENT EVENTS", color = YardColors.Dim, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.8.sp)
            }
            items(state.detailEvents, key = { it.id }) { ev ->
                EventRow(ev)
            }
        }

        if (state.user?.role == "owner") {
            item {
                OutlinedButton(
                    onClick = { store.deleteSite(site.id) },
                    border = BorderStroke(1.dp, YardColors.DownBorder),
                    shape = RoundedCornerShape(8.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Move to trash", color = YardColors.Down)
                }
            }
        }
    }
}

@Composable
private fun DiscoverScreen(state: YardUiState, store: YardStore) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column {
                    Text("Discover", color = YardColors.Text, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                    Text(
                        "Listening ports on ${state.discoverHost.ifBlank { "your server" }}",
                        color = YardColors.Dim,
                        fontSize = 13.sp,
                    )
                }
                IconButton(onClick = { store.triggerRefreshDiscover() }) {
                    Icon(Icons.Default.Refresh, contentDescription = "Scan", tint = YardColors.Brand)
                }
            }
        }

        if (state.loadingDiscover) {
            item {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = YardColors.Brand)
                }
            }
        } else if (state.discoverItems.isEmpty()) {
            item {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    Text("No listening web ports found.", color = YardColors.Dim)
                }
            }
        } else {
            items(state.discoverItems, key = { it.port }) { c ->
                Surface(
                    color = YardColors.Panel,
                    border = BorderStroke(1.dp, YardColors.Line),
                    shape = RoundedCornerShape(10.dp),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(8.dp))
                                .background(YardColors.Panel2)
                                .border(1.dp, YardColors.Line2, RoundedCornerShape(8.dp))
                                .padding(horizontal = 10.dp, vertical = 8.dp),
                        ) {
                            Text(":${c.port}", color = YardColors.Brand2, fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Bold)
                        }
                        Column(modifier = Modifier.weight(1f)) {
                            Text(c.title.ifBlank { "Port ${c.port}" }, color = YardColors.Text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                            Text(c.url, color = YardColors.Dim, fontSize = 12.sp, fontFamily = FontFamily.Monospace, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            if (c.server.isNotBlank()) {
                                Text(c.server, color = YardColors.Dim, fontSize = 11.sp)
                            }
                        }
                        if (c.siteId != null) {
                            Surface(
                                shape = RoundedCornerShape(99.dp),
                                border = BorderStroke(1.dp, Color(0xFF1F4A39)),
                                color = Color.Transparent,
                            ) {
                                Text("In yard", color = YardColors.Live, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp))
                            }
                        } else if (state.user?.role == "owner") {
                            Button(
                                onClick = {
                                    store.addSite(
                                        name = c.title.ifBlank { "Service ${c.port}" },
                                        url = c.url,
                                        group = "Tools",
                                        description = c.server,
                                    )
                                },
                                colors = ButtonDefaults.buttonColors(containerColor = YardColors.Brand, contentColor = Color(0xFF06101F)),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp),
                                shape = RoundedCornerShape(8.dp),
                            ) {
                                Text("+ Add", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun EventsScreen(state: YardUiState, store: YardStore) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column {
                    Text("Events", color = YardColors.Text, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                    Text("Recent up, slow and down transitions", color = YardColors.Dim, fontSize = 13.sp)
                }
                IconButton(onClick = { store.triggerRefreshEvents() }) {
                    Icon(Icons.Default.Refresh, contentDescription = "Refresh", tint = YardColors.Dim)
                }
            }
        }
        if (state.events.isEmpty() && !state.loadingEvents) {
            item {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    Text("No state changes recorded yet.", color = YardColors.Dim)
                }
            }
        } else {
            items(state.events, key = { it.id }) { ev ->
                EventRow(ev)
            }
        }
    }
}

@Composable
private fun EventRow(ev: YardEvent) {
    Surface(
        color = YardColors.Panel,
        border = BorderStroke(1.dp, YardColors.Line),
        shape = RoundedCornerShape(10.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Box(modifier = Modifier.size(9.dp).clip(CircleShape).background(YardColors.forState(ev.to)))
            Column(modifier = Modifier.weight(1f)) {
                Text(ev.siteName.ifBlank { ev.siteId }, color = YardColors.Text, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                Text(
                    "${YardColors.labelForState(ev.from)} → ${YardColors.labelForState(ev.to)}" +
                        if (ev.message.isNotBlank()) " · ${ev.message}" else "",
                    color = if (ev.to == "down") YardColors.Down else YardColors.Dim,
                    fontSize = 12.sp,
                )
            }
            Text(YardParsers.relativeTime(ev.at), color = YardColors.Dim, fontSize = 11.sp, fontFamily = FontFamily.Monospace)
        }
    }
}

@Composable
private fun SettingsScreen(state: YardUiState, store: YardStore) {
    val context = LocalContext.current
    var showKeyDialog by remember { mutableStateOf(false) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Text("Settings", color = YardColors.Text, fontSize = 22.sp, fontWeight = FontWeight.Bold)
        }

        item {
            Surface(
                color = YardColors.Panel,
                border = BorderStroke(1.dp, YardColors.Line),
                shape = RoundedCornerShape(10.dp),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Connection", color = YardColors.Text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                    KeyValueRow("Server", state.serverUrl)
                    KeyValueRow("Account", "${state.user?.name.orEmpty()} (${state.user?.email.orEmpty()})")
                    KeyValueRow("Role", state.user?.role.orEmpty())
                    OutlinedButton(
                        onClick = { store.signOut() },
                        border = BorderStroke(1.dp, YardColors.DownBorder),
                        shape = RoundedCornerShape(8.dp),
                    ) {
                        Text("Sign out", color = YardColors.Down)
                    }
                }
            }
        }

        item {
            Surface(
                color = YardColors.Panel,
                border = BorderStroke(1.dp, YardColors.Line),
                shape = RoundedCornerShape(10.dp),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column {
                            Text("AI & MCP Keys", color = YardColors.Text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                            Text("Bearer keys (wyk_…) for /mcp and API access", color = YardColors.Dim, fontSize = 12.sp)
                        }
                        TextButton(onClick = { showKeyDialog = true }) {
                            Text("+ New key", color = YardColors.Brand2)
                        }
                    }

                    state.createdKeyToken?.let { tok ->
                        Surface(
                            color = YardColors.Panel2,
                            border = BorderStroke(1.dp, YardColors.Brand),
                            shape = RoundedCornerShape(8.dp),
                        ) {
                            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text("Copy this key now — it won't be shown again:", color = YardColors.Brand2, fontSize = 12.sp)
                                Text(tok, color = YardColors.Text, fontFamily = FontFamily.Monospace, fontSize = 12.sp)
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    TextButton(onClick = {
                                        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                        cm.setPrimaryClip(ClipData.newPlainText("WebYard API key", tok))
                                        store.dismissCreatedKey()
                                    }) { Text("Copy & close", color = YardColors.Live) }
                                }
                            }
                        }
                    }

                    state.keys.forEach { k ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(k.name, color = YardColors.Text, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                                Text(
                                    "${k.prefix}… · ${if (k.readOnly) "read-only" else "full"}",
                                    color = YardColors.Dim,
                                    fontSize = 12.sp,
                                    fontFamily = FontFamily.Monospace,
                                )
                            }
                            IconButton(onClick = { store.deleteKey(k.id) }) {
                                Icon(Icons.Default.DeleteOutline, contentDescription = "Revoke", tint = YardColors.Down, modifier = Modifier.size(18.dp))
                            }
                        }
                    }
                }
            }
        }

        item {
            Surface(
                color = YardColors.Panel,
                border = BorderStroke(1.dp, YardColors.Line),
                shape = RoundedCornerShape(10.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    WebYardMark(size = 36.dp)
                    Column {
                        Text("WebYard ${BuildConfig.VERSION_NAME}", color = YardColors.Text, fontWeight = FontWeight.SemiBold)
                        Text("Every web app on your server, one glance away.", color = YardColors.Dim, fontSize = 12.sp)
                        Text("OpenVibes · MIT License", color = YardColors.Dim, fontSize = 11.sp)
                    }
                }
            }
        }
    }

    if (showKeyDialog) {
        var keyName by remember { mutableStateOf("") }
        var readOnly by remember { mutableStateOf(false) }
        AlertDialog(
            onDismissRequest = { showKeyDialog = false },
            containerColor = YardColors.Panel,
            title = { Text("Create API key", color = YardColors.Text) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    OutlinedTextField(
                        value = keyName,
                        onValueChange = { keyName = it },
                        label = { Text("Key name") },
                        placeholder = { Text("claude-code") },
                        singleLine = true,
                        colors = yardTextFieldColors(),
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = readOnly, onCheckedChange = { readOnly = it })
                        Text("Read-only (list and check only)", color = YardColors.Text, fontSize = 13.sp)
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (keyName.isNotBlank()) {
                            store.createKey(keyName, readOnly)
                            showKeyDialog = false
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = YardColors.Brand, contentColor = Color(0xFF06101F)),
                ) { Text("Create") }
            },
            dismissButton = {
                TextButton(onClick = { showKeyDialog = false }) { Text("Cancel", color = YardColors.Dim) }
            },
        )
    }
}

@Composable
private fun AddSiteDialog(
    onDismiss: () -> Unit,
    onAdd: (name: String, url: String, group: String, description: String) -> Unit,
) {
    var name by remember { mutableStateOf("") }
    var url by remember { mutableStateOf("") }
    var group by remember { mutableStateOf("Tools") }
    var desc by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = YardColors.Panel,
        title = { Text("Add web app", color = YardColors.Text) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Name") }, singleLine = true, colors = yardTextFieldColors())
                OutlinedTextField(value = url, onValueChange = { url = it }, label = { Text("URL") }, placeholder = { Text("http://100.64.0.1:8830/") }, singleLine = true, colors = yardTextFieldColors())
                OutlinedTextField(value = group, onValueChange = { group = it }, label = { Text("Group") }, singleLine = true, colors = yardTextFieldColors())
                OutlinedTextField(value = desc, onValueChange = { desc = it }, label = { Text("Description (optional)") }, singleLine = true, colors = yardTextFieldColors())
            }
        },
        confirmButton = {
            Button(
                onClick = { if (name.isNotBlank() && url.isNotBlank()) onAdd(name, url, group, desc) },
                colors = ButtonDefaults.buttonColors(containerColor = YardColors.Brand, contentColor = Color(0xFF06101F)),
            ) { Text("Add") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancel", color = YardColors.Dim) }
        },
    )
}

@Composable
private fun KeyValueRow(label: String, value: String) {
    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, color = YardColors.Dim, fontSize = 13.sp)
        Text(value, color = YardColors.Text, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun yardTextFieldColors() = OutlinedTextFieldDefaults.colors(
    focusedBorderColor = YardColors.Brand,
    unfocusedBorderColor = YardColors.Line2,
    focusedTextColor = YardColors.Text,
    unfocusedTextColor = YardColors.Text,
    focusedLabelColor = YardColors.Brand2,
    unfocusedLabelColor = YardColors.Dim,
    cursorColor = YardColors.Brand,
    focusedContainerColor = YardColors.Bg,
    unfocusedContainerColor = YardColors.Bg,
)

private fun openUrl(context: Context, url: String) {
    try {
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    } catch (_: Exception) {}
}
