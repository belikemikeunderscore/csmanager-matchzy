"""Pre-match team setup and live match state derived from MatchZy events."""
from . import config, storage

VALID_SERIES = (1, 3, 5)
VALID_VETO_FIRST = ("team1", "team2")


def is_valid_map_order(map_order):
    return (
        isinstance(map_order, list)
        and len(map_order) == len(config.MAP_POOL)
        and set(map_order) == set(config.MAP_POOL)
    )


def setup_team_names(setup):
    """Team names saved in the pre-match setup (accepts the legacy ct/t keys)."""
    names = setup.get("names") if isinstance(setup, dict) else None
    names = names if isinstance(names, dict) else {}
    return {
        "team1": names.get("team1") or names.get("ct") or config.DEFAULT_TEAM_NAMES["team1"],
        "team2": names.get("team2") or names.get("t") or config.DEFAULT_TEAM_NAMES["team2"],
    }


def normalize_setup(setup):
    """Return a complete, valid setup, replacing any invalid stored value with its default."""
    setup = setup if isinstance(setup, dict) else {}
    map_order = setup.get("map_order")
    num_maps = setup.get("num_maps")
    veto_first = setup.get("veto_first")
    return {
        "names": setup_team_names(setup),
        "map_order": map_order if is_valid_map_order(map_order) else config.MAP_POOL[:],
        "num_maps": num_maps if num_maps in VALID_SERIES else 3,
        "veto_first": veto_first if veto_first in VALID_VETO_FIRST else "team1",
    }


def get_setup(server_id):
    return normalize_setup(storage.list_team_setups().get(server_id))


def clean_team_name(value, fallback):
    value = str(value or "").strip()
    value = "".join(ch for ch in value if ch.isalnum() or ch in " _.-")
    return " ".join(value.split())[:32] or fallback


def matchzy_config(setup):
    """JSON body MatchZy downloads through matchzy_loadmatch_url."""
    return {
        "team1": {"name": setup["names"]["team1"], "players": {}},
        "team2": {"name": setup["names"]["team2"], "players": {}},
        "num_maps": setup["num_maps"],
        "maplist": setup["map_order"],
        "skip_veto": False,
        "veto_first": setup["veto_first"],
        "players_per_team": 5,
        "clinch_series": True,
    }


def event_name(payload):
    if not isinstance(payload, dict):
        return "MatchZy event"
    return payload.get("event", payload.get("event_name", "MatchZy event"))


def match_states(all_events=None):
    """Per server: whether a match is live and the team names it is played with.

    events.json is newest-first, so the first matching event per server wins.
    """
    all_events = storage.list_events() if all_events is None else all_events
    setups = storage.list_team_setups()
    latest_state, latest_names = {}, {}

    for event in all_events:
        server_id = event.get("server_id")
        payload = event.get("payload")
        if not server_id or not isinstance(payload, dict):
            continue
        name = payload.get("event", payload.get("event_name", ""))
        if server_id not in latest_state and name in ("going_live", "series_end"):
            latest_state[server_id] = name
        if server_id not in latest_names:
            team1, team2 = payload.get("team1") or {}, payload.get("team2") or {}
            if isinstance(team1, dict) and isinstance(team2, dict) and (team1.get("name") or team2.get("name")):
                latest_names[server_id] = (team1.get("name"), team2.get("name"))

    states = {}
    for server in storage.list_servers():
        server_id = server.get("id")
        saved = setup_team_names(setups.get(server_id))
        event_team1, event_team2 = latest_names.get(server_id, (None, None))
        states[server_id] = {
            "match_running": latest_state.get(server_id) == "going_live",
            "team1": event_team1 or saved["team1"],
            "team2": event_team2 or saved["team2"],
        }
    return states
