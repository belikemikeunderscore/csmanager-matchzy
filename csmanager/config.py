"""Static configuration: paths, map pool and polling/RCON timings."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

SERVERS_FILE = DATA_DIR / "servers.json"
EVENTS_FILE = DATA_DIR / "events.json"
USERS_FILE = DATA_DIR / "users.json"
TEAMS_FILE = DATA_DIR / "teams.json"

MAX_STORED_EVENTS = 1000

# Active Duty maps offered in the series setup.
MAP_POOL = [
    "de_dust2", "de_mirage", "de_inferno", "de_nuke",
    "de_ancient", "de_anubis", "de_overpass",
]
MAP_LABELS = {
    "de_dust2": "Dust II", "de_mirage": "Mirage",
    "de_inferno": "Inferno", "de_nuke": "Nuke",
    "de_ancient": "Ancient", "de_anubis": "Anubis",
    "de_overpass": "Overpass",
}

# Maps offered by the "Change map manually" buttons on the server page.
MANUAL_MAPS = [
    ("de_dust2", "Dust II"), ("de_mirage", "Mirage"), ("de_inferno", "Inferno"),
    ("de_nuke", "Nuke"), ("de_ancient", "Ancient"), ("de_anubis", "Anubis"),
    ("de_overpass", "Overpass"), ("de_train", "Train"), ("de_vertigo", "Vertigo"),
    ("cs_office", "Office"), ("cs_italy", "Italy"), ("de_cache", "Cache"),
]

DEFAULT_TEAM_NAMES = {"team1": "Team Alpha", "team2": "Team Bravo"}

# --- Live status polling -------------------------------------------------
# How often the browser asks for fresh status (milliseconds, sent to the JS).
POLL_INTERVAL_MS = 2000
# A cached status younger than this is served without a new RCON call, so
# several open tabs never multiply the load on the game servers.
STATUS_CACHE_TTL = 1.5
# RCON timeout for one background status query (seconds).
STATUS_RCON_TIMEOUT = 2.5
# How long one /api/servers/status request waits for all servers (seconds).
STATUS_REQUEST_DEADLINE = 3.0
# Worker threads shared by every status query.
STATUS_MAX_WORKERS = 8

# RCON timeout for admin actions (seconds).
ACTION_RCON_TIMEOUT = 12

# --- IRL-veto series ------------------------------------------------------
# Own file name: an older data/series.json from another tool may exist with another format.
SERIES_FILE = DATA_DIR / "series_state.json"

# Per-map player stats for the Stats tab (newest maps kept).
STATS_FILE = DATA_DIR / "stats.json"
MAX_STORED_STAT_MAPS = 60
# Seconds to wait after a map ends before loading the next one, so players
# see the final scoreboard.
NEXT_MAP_DELAY = 15
# How often the background ticker advances running series (seconds).
SERIES_TICK_SECONDS = 2
# If the server has not switched to the expected map after this long, send
# the map change again (seconds), at most MAP_LOAD_RETRIES times.
MAP_LOAD_TIMEOUT = 60
MAP_LOAD_RETRIES = 3
# MatchZy admin commands for the team names (chat .team1 / .team2). Older
# MatchZy builds used css_ctname / css_tname: change them here if needed.
TEAM1_NAME_COMMAND = 'css_team1 "{name}"'
TEAM2_NAME_COMMAND = 'css_team2 "{name}"'
# The game's own map change. MatchZy's css_map is a chat command and is not
# accepted over RCON on every build.
MAP_COMMAND = "changelevel {map}"
# Sent before every series map change, so MatchZy does not carry a match that
# was still running (e.g. after an admin gave the map away) onto the next map,
# where it would ignore .ready / Start match. Its output and errors are ignored.
END_MATCH_COMMAND = "css_endmatch"
# While a series map is in warmup or live, check the team names on the server
# this often (seconds) and send them again if MatchZy reset them (it can, right
# after a map loads or after a restore). The cvars MatchZy sets for the names:
NAME_CHECK_SECONDS = 10
TEAM_NAME_CVARS = ("mp_teamname_1", "mp_teamname_2")
# Needs the RoundWin plugin (plugins/RoundWin) on the game server.
ROUND_WIN_COMMAND = "css_roundwin {side}"  # {side}: ct, t or a quoted team name (plugin 2.1+)
