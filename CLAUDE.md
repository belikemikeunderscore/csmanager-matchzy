# CLAUDE.md — CS2 Server Manager & Match Orchestrator

Web panel for CS2 server management and LAN/tournament match orchestration.
Flask backend talking to servers over Source RCON and receiving MatchZy webhook
events. No database: JSON files in `data/`. Frontend is Jinja templates + vanilla
ES modules (no framework, no build step).

Goal: map vetoes happen in real life (IRL). Admins enter the resulting teams,
series format (BO1/BO3/BO5) and map order, and the panel automates server setup,
map changes, live score tracking and multi-map series progression. That series
flow is **not built yet** — see "Planned" below.

## Commands
```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py              # http://127.0.0.1:5000 (set PORT to change)
python update_matchzy.py   # install/update a copy from GitHub without git
```
No test suite yet: verify routes with Flask's test client and a fake RCON socket
server, and check JS in a real browser.

## Environment
`.env` (gitignored): `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `FLASK_SECRET_KEY`.
Without `ADMIN_PASSWORD`, the first run prints a random admin password.

## Layout
- `app.py` — entry point only (`create_app()`).
- `csmanager/config.py` — paths, `MAP_POOL` (7 Active Duty maps), poll interval, RCON timeouts.
- `csmanager/storage.py` — JSON read/write under one lock; servers/events/teams/users helpers.
- `csmanager/rcon.py` — Source RCON client; always go through `run_rcon(server, cmd, timeout)`.
- `csmanager/status_parser.py` — parses `status` output (Source and CS2 formats).
- `csmanager/status_service.py` — live status: 1.5 s cache, one RCON query in flight per server, thread pool.
- `csmanager/matches.py` — pre-match setup validation, match state from events, MatchZy match-config JSON.
- `csmanager/event_format.py` — turns MatchZy event payloads into readable activity lines.
- `csmanager/discord.py` — the Discord announcement (single source of its text).
- `csmanager/routes/` — blueprints `main`, `servers`, `matchzy`, `api`; `auth` lives in `auth.py`.
- `static/js/` — `api.js`, `poller.js`, `clipboard.js`, `live-indicator.js`, `server-status.js`,
  `tabs.js`, `actions.js`, `console.js`, `local-time.js`, plus one entry script per page.
- `templates/` — pages + `partials/`.

## How it works today
- **Live status:** the browser polls `GET /api/servers/status` (`?id=` for one server)
  every 2 s via `createPoller`: the next request starts only after the previous one
  ends, stale answers are dropped, polling pauses while the tab is hidden and stops
  on `pagehide`. Server side, `status_service` throttles RCON so tabs don't multiply load.
- **Match running / team names** come from MatchZy events (`going_live`, `series_end`)
  in `data/events.json` (newest first, max 1000).
- **Pre-match:** team names, BO format and a 7-map pool order are saved in
  `data/teams.json`; "Load setup into MatchZy" sends `matchzy_loadmatch_url` pointing
  at `/api/matchzy/match-config/<id>`, and the veto runs in-game (`.ban` / `.pick`).
  This is replaced by the IRL flow below once that is built.
- **Discord announcement:** each server page has a copy button for this exact text
  (built in `csmanager/discord.py` from host:port and the saved team names):
  ```text
  @everyone IP: `connect [IP:PORTA]`

  Por favor, entrem nas seguintes equipas:
  [EQUIPA 1] - CT
  [EQUIPA 2] - T
  ```

## Planned: IRL veto & automated series flow
1. **Setup form:** Team 1 and Team 2 names, a BO dropdown (BO1/BO3/BO5), and `X`
   sequential map dropdowns (play order, 7 Active Duty maps) rendered to match `BO(X)`.
   Replaces the current 7-map veto-pool form.
2. **"Start Matches":** creates the series state in the backend and switches the page
   to an **Active Match / Series Tracker** section. Immediately sends RCON to load
   map 1 (`changelevel` / `map`) and set `mp_teamname_1` / `mp_teamname_2`.
3. **Tracking:** once players ready up, track the active map (`Map 1 of 3`), every
   map's status (`pending | warmup | live | completed`) and the live score
   (Team 1 vs Team 2), via RCON/status queries, server logs or MatchZy events.
4. **Progression:** on map end, record the score, re-apply team names/settings, and
   load the next map until the series ends — including early clinch in BO3/BO5 and
   manual admin override.
5. **Tracker UI:** shown only once started and players are ready: `Map X of Y`, live
   score, series map list, override/reset controls. Refreshed by the existing poller.

Implementation expectations:
- **State model per server**, kept in Python and persisted under `data/`:
  `server_id`, `team_1`, `team_2`, `bo_format` (1|3|5),
  `maps: [{name, status, score_team_1, score_team_2}]`, `current_map_index`,
  `series_status: idle | waiting_ready | live | completed`.
  Transitions go through one module (e.g. `csmanager/series.py`) under a lock, so
  they cannot race the 2-second polling.
- **Map-end / score detection** must be reliable and idempotent: guard against
  duplicate transitions (the same event or poll seen twice must not advance twice).
  Options: MatchZy events already received at `/api/matchzy/events/<id>`, a
  `logaddress_add` HTTP log listener, or RCON status/cvar queries.
- **Separate endpoints/services** to start, read, advance and cancel/reset a series;
  the series state is exposed through the polling API rather than a second loop.
- New RCON commands go through `rcon.run_rcon` (with an explicit timeout and
  `RconError` handling); never open raw sockets elsewhere.

## Rules
- Never change URLs under `/api/matchzy/`: game servers are configured with them.
- `data/` holds RCON passwords, webhook tokens and password hashes in plaintext.
  It is gitignored: never commit, log or print its contents.
- `url_for` uses blueprint names (`main.dashboard`, `servers.detail`, …).
- The Discord message must match the template above exactly (Portuguese). Other UI text is English.
- CSS: use the tokens in `static/style.css` (`--bg`, `--surface`, `--surface-2`, `--sunken`,
  `--line`, `--text`, `--muted`, `--faint`). Colour means something: `--ct` / `--t` only for
  team sides, `--live` for a live match or errors, `--ok` for online/success. Fonts: Saira
  (UI), Saira Condensed (headings, team names), IBM Plex Mono (addresses, console, IDs).
  Page-only styles go in `static/css/<page>.css`. UI text is sentence case, no ALL-CAPS labels.
- Server page actions (Controls, Console, Kick/Ban) post with `data-async`
  (`static/js/actions.js`) and get JSON from `servers.respond()`; without JS they re-render
  the page with `?tab=`. Forms with an input named `action` shadow `form.action`: read
  `form.getAttribute("action")`.
- Player names and event payloads are untrusted: render with Jinja autoescape or
  `textContent`, never `innerHTML`.
- `*.backup*`, `*.before-*`, `*.pre-*` files are old manual copies (gitignored); don't edit them.
