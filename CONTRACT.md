# WebYard contract (v1)

WebYard: a self-hosted yard of every web app running on your server: the link to each one, and whether it is live right now.
Slogan: "Every web app on your server, one glance away."

This file is the contract between the server (`webyard/*.py`) and the web app (`webyard/web/`). Field names here are frozen: later changes only add optional fields.

## Basics

- Server: Python 3 + FastAPI, package `webyard`, CLI `webyard`. Docker Compose project `webyard`, `network_mode: host`, volume `data:/data`.
- Env: `WEBYARD_DATA` (/data), `WEBYARD_BIND` (0.0.0.0), `WEBYARD_PORT` (8780), `WEBYARD_REGISTRATION` (closed|open, default closed),
  `WEBYARD_PUBLIC_HOST` (host name or IP put into discovered links; default: the hostname of the request's Host header),
  `WEBYARD_INTERVAL` (default check interval, 30 s), `WEBYARD_TZ` (UTC; what `today` means in a time range).
- Paths: `/` landing page (`webyard/web/landing/`), `/app/` web app (`webyard/web/app/`, `index.html` + ES modules), `/api/docs`, `/api/v1/...`, `/mcp`.
- `GET /api/v1/health` → `{"app":"webyard","version":"0.1.2","ok":true}` (no auth).
- Errors: HTTP status + `{"detail": "<human sentence>"}`.
- Times are ISO 8601 UTC strings (`2026-12-13T10:00:00Z`). Durations in ms are integers.

## Auth

- Accounts: email + password (scrypt, min 10 chars). The first account is the owner (`role: "owner"`); after that registration is closed unless `WEBYARD_REGISTRATION=open` (new accounts get `role: "member"`, read-only on sites).
- Web sessions `wys_…` (30 days, sliding), API keys `wyk_…` (full or read-only). Only hashes are stored.
- Login and register set an HttpOnly, `SameSite=Strict`, `Path=/` cookie `wys` with the session token and also return it in JSON. The server accepts the cookie or `Authorization: Bearer <wys_|wyk_>`.
- Requests authenticated by cookie that change anything (POST/PATCH/PUT/DELETE) must send header `X-WebYard: 1` (CSRF guard); otherwise 403.
- 5 failed logins per email per 10 minutes → 429.

| Method | Path | Body | Answer |
|---|---|---|---|
| GET | /api/v1/auth/state | – | `{"needs_owner":bool,"registration_open":bool}` (no auth) |
| POST | /api/v1/auth/register | `{email,password,name}` | `{token,user}` |
| POST | /api/v1/auth/login | `{email,password}` | `{token,user}` |
| POST | /api/v1/auth/logout | – | `{ok:true}` (clears cookie) |
| POST | /api/v1/auth/logout-all | – | `{ok:true}` (voids every session and key of the user) |
| GET | /api/v1/auth/me | – | `{user}` |
| POST | /api/v1/auth/password | `{current,new}` | `{ok:true}` (voids other sessions) |
| GET | /api/v1/keys | – | `{keys:[{id,name,read_only,created_at,last_used_at,prefix}]}` |
| POST | /api/v1/keys | `{name,read_only}` | `{key:{…},token:"wyk_…"}` (token shown once) |
| DELETE | /api/v1/keys/{id} | – | `{ok:true}` |

`user` = `{id,email,name,role,created_at}`.

## Sites

A *site* is one web app you run.

```json
{
  "id": "surflex",                     // slug from the name, unique, [a-z0-9-]
  "name": "Surflex",
  "description": "Movies and home videos",  // optional, short
  "url": "http://100.64.0.1:8830/",     // the link people open
  "group": "Media",                     // optional, free text; "" = ungrouped
  "tags": ["docker"],
  "links": [{"label":"API docs","url":"http://100.64.0.1:8830/api/docs"}],
  "check": {
    "kind": "http",                     // "http" | "tcp" | "none"
    "target": "",                       // "" = derived: the url for http, host:port of the url for tcp
    "expect": "200-399",                // http only: status codes counted as up ("200-399", "200,401")
    "keyword": "",                      // http only: optional text that must be in the body
    "interval_s": 30,                   // 10..3600
    "timeout_s": 5,                     // 1..30
    "slow_ms": 1500,                    // a successful check slower than this = "slow"
    "fail_threshold": 2                 // consecutive failures before "down"
  },
  "icon": {"kind":"auto"},              // "auto" (favicon fetched from the site) | "emoji" {"value":"🎬"} | "upload"
  "accent": "",                         // optional "#RRGGBB" for the card
  "pinned": false,
  "paused": false,                      // paused = not checked, state "paused"
  "order": 0,
  "notes": "",
  "created_at": "...", "updated_at": "...",
  "status": {
    "state": "up",                      // "up" | "slow" | "down" | "unknown" | "paused"
    "since": "...",                     // when this state started
    "checked_at": "...",
    "latency_ms": 42,                   // null when down
    "http_status": 200,                 // null for tcp / errors
    "message": "",                      // why it is down ("Connection refused", "HTTP 502", "Timed out after 5 s")
    "title": "Surflex",                 // <title> of the page, http only, may be ""
    "uptime_24h": 0.998,                // null if no checks yet
    "uptime_7d": 0.97,
    "spark": [1,1,1,0.5,1, ...]         // 48 half-hour buckets for the last 24 h, oldest first; value = share of up checks, null = no data
  }
}
```

"up" and "slow" both count as up for uptime. A failing check before `fail_threshold` is reached keeps the previous state (a site with no history goes `unknown` → `down`).

| Method | Path | Body | Answer |
|---|---|---|---|
| GET | /api/v1/sites | `?group=&state=&q=&trash=0|1&from=&to=&by=created|updated` | `{sites:[site],summary:{total,up,slow,down,unknown,paused},groups:["Media",…]}` |
| POST | /api/v1/sites | site fields (name + url required; id optional) | `{site}` (checked right away in the background) |
| GET | /api/v1/sites/{id} | – | `{site}` |
| PATCH | /api/v1/sites/{id} | any site fields (check merged key by key) | `{site}` |
| DELETE | /api/v1/sites/{id} | – | `{ok:true}`: moves to trash (kept 30 days) |
| POST | /api/v1/sites/{id}/restore | – | `{site}` |
| DELETE | /api/v1/sites/{id}?forever=1 | – | `{ok:true}` (only from trash) |
| POST | /api/v1/sites/{id}/check | – | `{site}` after checking now |
| POST | /api/v1/sites/reorder | `{ids:[…]}` | `{ok:true}` |
| GET | /api/v1/sites/{id}/history | `?hours=24|168` | `{buckets:[{t,up,checks,avg_ms}]}` (30-min buckets for 24 h, 3-h buckets for 168 h; `up` = share 0..1 or null) |
| GET | /api/v1/sites/{id}/icon | – | image (PNG/ICO/SVG-as-PNG), cached; 404 if none → client draws a letter tile |
| PUT | /api/v1/sites/{id}/icon | multipart `file` (png/jpg/webp/ico ≤ 1 MB) | `{site}` (icon.kind = "upload", stored as 128 px PNG) |
| DELETE | /api/v1/sites/{id}/icon | – | `{site}` (back to auto) |
| GET | /api/v1/sites/{id}/qr?link= | – | PNG, the site's `url` as a QR code; `link=0` is its first extra link, and so on; 404 if there is no such link |
| GET | /api/v1/events | `?site=&limit=50&before=&from=&to=` | `{events:[{id,site_id,site_name,at,from,to,message}]}` newest first |
| GET | /api/v1/changes | `?from=&to=&kinds=&actor=&limit=50&cursor=` | `{changes:[{id,at,kind,object,title,actor:{type,name,via},summary,quiet}],next_cursor}` newest first |
| GET | /api/v1/activity | `?limit=50&from=&to=` | `{activity:[{id,at,who,via,action,site_id,summary}]}` (`via` = "web" / "api" / "mcp") |
| GET | /api/v1/discover | – | `{host,candidates:[{port,bind,url,title,server,site_id}]}` |
| GET | /api/v1/export | – | `{version:1,sites:[site without status]}` |
| POST | /api/v1/import | `{sites:[…],mode:"merge"|"replace"}` | `{added,updated}` |
| GET | /api/v1/stream | – | Server-Sent Events, see below |

Time ranges and `changes` came with 0.1.1: `from` and `to` take a date, a date-time or words such as `yesterday` and `last 7 days`; without them every answer is the one it was. `kind` in `changes` is `webyard.site.` and `created`, `updated`, `deleted` (trash), `restored`, `purged`, `reordered`, `imported` (only for imports before 0.1.1), `down`, `up` or `flapping`. A site in the trash also has `deleted_at`. The rules are in `docs/CHANGES.md`.

Members (role `member`) and read-only keys may only use GET routes and `POST …/check`.

Discover reads the listening TCP sockets of the host (`/proc/net/tcp`, `/proc/net/tcp6`; the container uses host networking) that are bound to all interfaces or to a non-loopback address, skips 22, 53, 139, 445, 631 and WebYard's own port, probes each with `GET http://127.0.0.1:<port>/` (2 s) for `<title>` and the `Server` header, and builds `url` as `http://<WEBYARD_PUBLIC_HOST or request host>:<port>/`. `site_id` is the id of a site already using that port, else null.

### Live updates: `GET /api/v1/stream`

`text/event-stream`, cookie or bearer auth, a `: ping` comment every 20 s.
- `event: status` / `data: {"id":"surflex","status":{…}}` after every check whose state, latency bucket or http status changed (at least once a minute per site).
- `event: event` / `data: {event}` when a site changes state.
- `event: sites` / `data: {}` when sites were added, edited, deleted or reordered (client refetches `/api/v1/sites`).

## MCP (`/mcp`, streamable HTTP, Bearer API key)

`list_sites(state?, group?, from?, to?, by?)`, `get_site(id)`, `add_site(name, url, group?, description?, check_kind?, links?)`, `update_site(id, …)`, `remove_site(id)` (trash), `check_site(id)`, `discover_sites()`, `recent_events(limit?)`, `changes(from?, to?, kinds?, actor?, limit?, cursor?)`. Read-only keys get only the read tools and `check_site`. Every change is logged in activity with `via: "mcp"` and the key's name as `who`.

## CLI

`webyard serve`, `webyard create-key --email … --name … [--read-only]`, `webyard reset-password --email …`,
`webyard demo [--port 8781]`: a throwaway server on 127.0.0.1 with a temp data folder, account `demo@example.com` / `demo-password-1`, and made-up sites: several pointing at tiny local HTTP servers it starts itself (up, one deliberately slow ~1.8 s, one answering 503), a few at closed ports (down), one paused, groups "Media", "Notes", "Tools", "Home". Used for every screenshot and layout check.
