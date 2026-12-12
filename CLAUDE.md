# CLAUDE.md — CS2 Server Manager & Match Orchestrator

Web panel for CS2 server management and LAN/tournament match orchestration.
Flask backend talking to servers over Source RCON and receiving MatchZy webhook
events. No database: JSON files in `data/`. Frontend is Jinja templates + vanilla
ES modules (no framework, no build step).

Map vetoes happen in real life (IRL). Admins enter the two team names, the format
(BO1/BO3/BO5) and the maps in play order; the panel loads each map, sets the team
names through MatchZy, follows the score from MatchZy events and loads the next map
until the series is decided. MatchZy's in-game veto and match configs
(`matchzy_loadmatch_url`) are **not** used: they need players' Steam IDs, which we
don't have. Players join their team and type `.ready`.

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
- `csmanager/config.py` — paths, `MAP_POOL` (7 Active Duty maps), poll interval, RCON timeouts,
  series timings and the MatchZy command templates (`TEAM1_NAME_COMMAND`, `MAP_COMMAND`, …).
- `csmanager/storage.py` — JSON read/write under one lock; servers/events/teams/users helpers.
- `csmanager/rcon.py` — Source RCON client; always go through `run_rcon(server, cmd, timeout)`.
- `csmanager/status_parser.py` — parses `status` output (Source and CS2 formats).
- `csmanager/status_service.py` — live status: 1.5 s cache, one RCON query in flight per server, thread pool.
- `csmanager/series.py` — the IRL-veto series state machine and its background ticker.
- `csmanager/matches.py` — setup (teams, BO, maps) validation, match state for the UI.
- `csmanager/event_format.py` — turns MatchZy event payloads into readable activity lines. Pass the
  server's team names (`matches.match_states()[server_id]`): `series_end`, pauses and picks only say
  "team1"/"team2". Kills (`player_death`) have their own category and filter.
- `csmanager/discord.py` — the Discord announcement (single source of its text).
- `csmanager/stats.py` — per-map player stats for the Stats tab. `round_end` / `map_result` carry each
  player's cumulative map stats (Get5 format); the newest snapshot per server+match+map is kept in
  `data/stats.json` (built from `events.json` on first use). Read via `GET /api/servers/<id>/stats`;
  `static/js/stats.js` polls it only while the Stats tab is open (`tabs.onChange`).
- `csmanager/backups.py` — lists MatchZy round backups (`matchzy_<match>_<map>_round<NN>.json`) from the
  server's `backup_dir` (Edit server; the panel must run on the game server's machine). Only the
  newest match's rounds are offered, because `css_restore <round>` restores the running match.
- `csmanager/routes/` — blueprints `main`, `servers`, `matchzy`, `api`; `auth` lives in `auth.py`.
- `static/js/` — `api.js`, `poller.js`, `clipboard.js`, `live-indicator.js`, `server-status.js`,
  `tabs.js`, `actions.js`, `console.js`, `local-time.js`, `series-format.js`,
  `series-tracker.js`, `activity-live.js`, plus one entry script per page.
- `templates/` — pages + `partials/`.
- `plugins/RoundWin/` — CounterStrikeSharp plugin (C#), server console/RCON only:
  `css_roundwin ct|t|"team name"` for the "Win round" buttons on the server page scoreboard (the
  panel sends the team name, so it follows the halftime side swap) and `css_teamsides`
  ("CT=<name> | T=<name>", from each side's clan name), read by `csmanager/sides.py` to show each
  team on its current side (falls back to the newest round_end). It kills the losing side's living players so the game
  scores the round itself: `TerminateRound` + editing team scores was tried and the game rebuilt
  the score at the next round end. Don't go back to that. Built by `.github/workflows/roundwin-plugin.yml`;
  install steps in its README. The panel reports "unknown command" as a missing plugin.

## How it works today
- **Live status:** the browser polls `GET /api/servers/status` (`?id=` for one server)
  every 2 s via `createPoller`: the next request starts only after the previous one
  ends, stale answers are dropped, polling pauses while the tab is hidden and stops
  on `pagehide`. Server side, `status_service` throttles RCON so tabs don't multiply load.
- **Activity feeds** (dashboard and server page) poll `GET /api/events?after=<newest id>[&server=<id>]`
  every 2 s and prepend new items (same markup as `partials/_activity_item.html`); `reset: true`
  means the newest shown id was trimmed from the log, so the list is replaced.
- **Match running / team names:** from the running series when there is one,
  otherwise from MatchZy events in `data/events.json` (newest first, max 1000).
- **Setup (Match tab):** team names, BO and exactly BO maps (unique, from `MAP_POOL`),
  saved in `data/teams.json` as `{names, num_maps, maps}`. The form shows one map field
  per map; without JS all five are sent and the server keeps the first `num_maps`.
- **Discord announcement:** each server page has a copy button for this exact text
  (built in `csmanager/discord.py` from host:port and the saved team names):
  ```text
  @everyone IP: `connect [IP:PORTA]`

  Por favor, entrem nas seguintes equipas:
  [EQUIPA 1] - CT
  [EQUIPA 2] - T
  ```

## Series flow (`csmanager/series.py`)
State per server in `data/series_state.json` (own name: a `data/series.json` from an older
tool may exist; entries that do not match the schema are ignored, see `series._valid`):
`{team1, team2, bo, maps: [{name, status, score_team1, score_team2, winner}], current,
status, action, log}`.

- `map.status`: `pending → loading → warmup → live → completed` (or `skipped`).
- `series.status`: `waiting_ready ⇄ live → completed` (or `cancelled`).

1. **Start series** (`POST /servers/<id>/teams` with `start=1`) creates the series and
   queues loading map 1.
2. The **ticker** (daemon thread started in `create_app`, every 2 s) is the only code
   that sends RCON for a series: `css_endmatch` then `changelevel <map>` (endmatch resets MatchZy,
   which otherwise keeps a match given away by an admin running and ignores Start match / .ready) (MatchZy's `css_map` is a chat command, not
   accepted over RCON everywhere); once `status` shows that map,
   `css_team1 "<name>"` / `css_team2 "<name>"` → `warmup`. While a map is in `warmup` or `live`, the ticker checks
   `mp_teamname_1` / `mp_teamname_2` every 10 s and sends the names again if MatchZy reset them
   (it can, right after a map loads or after a restore). A map that does not load in
   60 s is sent again, at most 3 times. A dropped RCON connection during the map change is
   normal (keep waiting); an "Unknown command" reply stops the series with a log line.
3. **MatchZy events** (`series.handle_event`, called from the webhook) only change state:
   `going_live` → `live` (without a loaded match MatchZy may skip it, so `round_start` /
   `round_end` in `warmup` also make the map live; events while a map is `loading` are ignored,
   they can come from the `css_endmatch`); `round_end` → live score; `map_result` (or `series_end`, which is
   all MatchZy sends per map without a loaded match) → `completed`.
4. On completion: winner from the event (mapped by team name, since MatchZy's team1/2
   can be swapped) or the score. If a team has `bo // 2 + 1` maps the series ends and the
   rest are `skipped`; otherwise the next map loads after `NEXT_MAP_DELAY` (15 s).
   A map with no winner (e.g. 0–0) waits for an admin to set the result.
5. **Admin overrides** (`POST /servers/<id>/series/<result|reload|cancel|dismiss>`):
   give the map to a team, reload the current map, end the series, clear a finished one.

Rules for this code:
- Every transition runs under `series._lock` and only from the expected state, so a
  repeated event or tick can't advance twice. Plan RCON under the lock, send it after.
- The series summary is exposed in `GET /api/servers/status` (`series` per server);
  the tracker (`static/js/series-tracker.js`) re-renders from it only when it changes.
- Run a single process (`python app.py` or one worker): each process starts a ticker.
  Tests set `CSMANAGER_NO_TICKER=1` and call `series.tick(server)` themselves.
- If the server's MatchZy build names the commands differently (older ones used
  `css_ctname` / `css_tname`), change the templates in `config.py`, not the code.
- `/api/matchzy/match-config/<id>` still answers (URL is public) but the panel no
  longer loads match configs.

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
