<p align="center">
  <img src="site/assets/icon.svg" width="96" height="96" alt="WebYard icon: four rounded app tiles with a signal-blue live tile and mint status dot">
</p>

<h1 align="center">WebYard</h1>

<p align="center">
  <b>Every web app on your server, one glance away.</b><br>
  A self-hosted yard of every web app running on your home server: one card per app with its link, live status every 30 seconds, 24 h / 7 d uptime bars, port discovery, and an MCP server for your AI agents.<br>
  Runs in one Docker container on your own server. No cloud, no telemetry, no open ports.
</p>

<p align="center">
  <a href="https://webyard.servewell.site/"><b>Website</b></a> ·
  <a href="https://webyard.servewell.site/#demo"><b>Demo film</b></a> ·
  <a href="https://github.com/OpenVibes/webyard/releases/latest">Download APK</a> ·
  <a href="#run-it">Run it</a> ·
  <a href="#mcp-for-ai-agents">MCP</a> ·
  <a href="#security-and-privacy">Security</a>
</p>

<p align="center">
  <img src="site/assets/shots/web-yard.png" alt="WebYard web dashboard showing grouped self-hosted apps with live status dots, latencies, and 48-bar 24-hour uptime sparklines">
</p>

When you run a dozen self-hosted apps on a home server, you spend half your time remembering port numbers and wondering whether a container quietly crashed overnight. WebYard puts every web app on one calm dark page: click a card to open the app, glance at its 24-hour uptime sparkline, discover open ports you forgot to register, or let your AI agents inspect and update the yard over MCP.

## Features

**The Yard**
- **One card per app.** Shows the fetched favicon (or tinted letter tile / emoji), name, link, live status dot, latency in milliseconds, and a 48-bar 24-hour uptime sparkline.
- **Groups, pins, and views.** Group apps by Media, Notes, Tools, or Home, pin favourites to the top, filter by status (`up`, `slow`, `down`, `paused`), and switch between small icons (click one and its card pops up), full cards, and a compact list.
- **QR codes.** Show any app's link, or one of its extra links, as a QR code to scan with a phone. Your own server draws it.
- **Command palette.** Press `Ctrl K` (or `/`) to jump straight to any app, view, or action from the keyboard.

**Monitoring & History**
- **Checked every 30 seconds.** Supports HTTP checks (custom status ranges like `200-399`, optional body keyword, configurable `slow_ms` and `fail_threshold`), raw TCP port checks, or passive link-only cards.
- **24 h and 7 d uptime bars.** Every site page shows 30-minute buckets for 24 hours, 3-hour buckets for 7 days, average latency, extra links (such as API docs), and a chronological up/down event log.
- **Live over SSE.** Status updates, state flips, and card edits stream live over `GET /api/v1/stream` with no page reloads.

**Discovery**
- **Finds listening ports automatically.** Reads host TCP sockets from `/proc/net/tcp` and `/proc/net/tcp6`, skips system ports (`22`, `53`, `139`, `445`, `631`), probes each port for `<title>` and `Server`, and lets you add unmonitored apps in one click.

**AI Agents (MCP)**
- **Streamable HTTP MCP at `/mcp`.** Authenticate with a `wyk_` Bearer key (full or read-only). Exposes 9 tools: `list_sites`, `get_site`, `add_site`, `update_site`, `remove_site`, `check_site`, `discover_sites`, `changes`, and `recent_events`.
- **Audited activity log.** Every change made via the web app, REST API, or MCP is logged with who made it and through which channel.

**Web & Android**
- **Zero-build web app.** Served directly by the FastAPI server at `/app/` using vanilla ES modules.
- **Native Android client.** Built in Kotlin and Jetpack Compose (`com.openvibes.webyard`), ~2 MB signed release APK with live SSE updates, uptime history, port discovery, and API key management.

## Screens

<table>
  <tr>
    <td width="50%"><img src="site/assets/shots/web-site-detail.png" alt="Site detail page with 24h and 7d uptime bar chart and check settings"><br><sub>Site detail: live status, 24 h / 7 d uptime bars, extra links, and check config</sub></td>
    <td width="50%"><img src="site/assets/shots/web-discover.png" alt="Discover screen showing open listening ports on the server with Add buttons"><br><sub>Discover: scans host listening ports and adds unmonitored apps in one click</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="site/assets/shots/web-events.png" alt="Chronological events log of up, slow, and down state transitions"><br><sub>Events: chronological up, slow, and down transitions with error details</sub></td>
    <td width="50%" align="center"><img src="site/assets/shots/android-yard.png" width="240" alt="WebYard Android app showing live yard cards and sparklines"><br><sub>Android app: live SSE yard, detail history, Discover, Events, and Settings</sub></td>
  </tr>
</table>

<sub>Screenshots show a throwaway `webyard demo` server with made-up apps.</sub>

## Run it

You need Docker with Compose v2 on a Linux host.

1. Clone the repository:

```bash
git clone https://github.com/OpenVibes/webyard.git
```

2. Enter `server/` and copy the optional env file:

```bash
cd webyard/server && cp .env.example .env
```

3. Build and start the container:

```bash
docker compose up -d --build
```

Open `http://<your-server>:8780/app/` over Tailscale or WireGuard. The first account you register becomes the owner and closes registration. Interactive API docs are at `/api/docs`, and health is at `/api/v1/health`.

To try WebYard locally without Docker using made-up demo sites:

```bash
python3 -m venv .venv && .venv/bin/pip install -e . && .venv/bin/webyard demo
```

Then open `http://127.0.0.1:8781/app/` and sign in with `demo@example.com` / `demo-password-1`.

## Settings

| Variable | Default | What it does |
|---|---|---|
| `WEBYARD_DATA` | `/data` | Directory for the SQLite database and cached favicons |
| `WEBYARD_BIND` | `0.0.0.0` | Address to listen on (firewall to your tailnet interface) |
| `WEBYARD_PORT` | `8780` | HTTP port |
| `WEBYARD_REGISTRATION` | `closed` | Set `open` to allow additional read-only member accounts |
| `WEBYARD_PUBLIC_HOST` | request host | Hostname or tailnet IP placed into discovered app URLs |
| `WEBYARD_INTERVAL` | `30` | Default check interval in seconds for newly added sites |
| `WEBYARD_TZ` | `UTC` | What `today` means in a time range, for example `Europe/Berlin` |

## Admin commands

```bash
docker compose exec api webyard create-key --email you@example.com --name "my-agent" [--read-only]
```

```bash
docker compose exec api webyard reset-password --email you@example.com
```

## MCP (for AI agents)

Create an API key in **Settings** (or via `webyard create-key`), then add WebYard to Claude Code, Codex, or any streamable-HTTP MCP client:

```json
{
  "mcpServers": {
    "webyard": {
      "type": "http",
      "url": "http://100.64.0.1:8780/mcp",
      "headers": {
        "Authorization": "Bearer wyk_..."
      }
    }
  }
}
```

### What happened

Sites, events and the activity log take a time range: `from` and `to` (a date, a time, or words such as `yesterday` and `last 7 days`), for sites also `by=created|updated`. `changes` (`GET /api/v1/changes`, and over MCP) tells in one list what you and your agents did with the yard and which apps went down and came back. The rules are in [docs/CHANGES.md](docs/CHANGES.md).

- An app that only turns slow is not in it; the events list has that.
- An app that goes down for the third time within six hours gets one line, `site.flapping`, and then none until it has stayed up or down for an hour.
- Lines about nothing but an icon carry `quiet: true`.
- WebYard sends no alerts (part 5 of those rules).

## How it works

```text
  ┌─────────────────────────┐       Tailscale / WireGuard       ┌──────────────────────────┐
  │  Your Server (:8780)    │ ◄───────────────────────────────► │  Browser (/app/)         │
  │  FastAPI + SQLite       │                                   │  Android APK (Kotlin)    │
  │  30 s HTTP/TCP checker  │                                   │  AI Agents (/mcp)        │
  │  /proc/net/tcp Discover │                                   └──────────────────────────┘
  └─────────────────────────┘
```

1. WebYard runs with `network_mode: host` so it can probe apps bound to your host and read `/proc/net/tcp` for Discover.
2. Check results, 24 h / 7 d history buckets, up/down events, and cached favicons are stored in one SQLite volume (`/data`).
3. Connected browsers and Android phones hold an SSE stream (`/api/v1/stream`) and update cards in real time as checks complete.

## Security and privacy

- **Keep it on Tailscale or WireGuard.** WebYard speaks plain HTTP; firewall port `8780` from the internet and your LAN so only your private WireGuard mesh can reach it.
- **Hashed credentials.** Passwords are hashed with scrypt (minimum 10 characters). Web session tokens (`wys_`) and API keys (`wyk_`) are stored only as hashes; revoking a key or signing out everywhere voids them immediately.
- **CSRF & rate limits.** Cookie-authenticated writes require header `X-WebYard: 1`. Five failed logins for an email within 10 minutes return HTTP `429`.
- **Zero telemetry.** No analytics, no external requests beyond probing the sites you configure and fetching their favicons.

## Apps

| Platform | Download / Access | Notes |
|---|---|---|
| **Web** | `http://<your-server>:8780/app/` | Served by the container; vanilla ES modules, no build step |
| **Android** | [WebYard-android.apk](https://github.com/OpenVibes/webyard/releases/latest/download/WebYard-android.apk) | Android 10+ (minSdk 29), Kotlin + Jetpack Compose, signed release APK |
| **AI Agents** | `http://<your-server>:8780/mcp` | Streamable HTTP MCP with `wyk_` Bearer keys |

## Development

Run the Python test suite:

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[test]' && .venv/bin/python -m pytest -q
```

Build and test the Android app (requires JDK 21 and Android SDK 35):

```bash
cd android && ./build.sh test && ./build.sh debug
```

Project layout:

```text
webyard/        FastAPI server, SQLite store, checker, Discover, MCP, and web UI (/app/, /)
android/        Native Kotlin + Jetpack Compose Android client (com.openvibes.webyard)
server/         Dockerfile, docker-compose.yml, .env.example, and deploy helper
site/           Static landing page published to GitHub Pages
tests/          Pytest suite (auth, sites, states, icons, discovery, stream, MCP, CLI)
CONTRACT.md     Frozen v1 HTTP, SSE, and MCP API contract
```

## License

MIT License — Copyright (c) OpenVibes.
