"""Static configuration: paths, map pool and polling/RCON timings."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

SERVERS_FILE = DATA_DIR / "servers.json"
EVENTS_FILE = DATA_DIR / "events.json"
USERS_FILE = DATA_DIR / "users.json"
TEAMS_FILE = DATA_DIR / "teams.json"

MAX_STORED_EVENTS = 1000

# Default seven-map CS2 veto pool used by the pre-match setup.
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
