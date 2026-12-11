"""Pre-match setup (teams, format, maps in play order) and match state for the UI."""
from . import config, series, storage

VALID_SERIES = (1, 3, 5)


def setup_team_names(setup):
    """Team names saved in the pre-match setup (accepts the legacy ct/t keys)."""
    names = setup.get("names") if isinstance(setup, dict) else None
    names = names if isinstance(names, dict) else {}
    return {
        "team1": names.get("team1") or names.get("ct") or config.DEFAULT_TEAM_NAMES["team1"],
        "team2": names.get("team2") or names.get("t") or config.DEFAULT_TEAM_NAMES["team2"],
    }


def validate_maps(maps, num_maps):
    """Error message for a map list, or None when it is valid."""
    if num_maps not in VALID_SERIES:
        return "Choose best of 1, 3 or 5."
    if len(maps) != num_maps:
        return f"Choose {num_maps} {'map' if num_maps == 1 else 'maps'}."
    if any(name not in config.MAP_POOL for name in maps):
        return "Choose maps from the list."
    if len(set(maps)) != len(maps):
        return "Each map can only be played once in a series."
    return None


def normalize_setup(setup):
    """A complete, valid setup; invalid stored values fall back to defaults."""
    setup = setup if isinstance(setup, dict) else {}
    num_maps = setup.get("num_maps") if setup.get("num_maps") in VALID_SERIES else 3
    maps = setup.get("maps")
    if not isinstance(maps, list) or validate_maps(maps, num_maps):
        # Older setups stored a 7-map veto pool order: keep its first maps.
        order = setup.get("map_order") if isinstance(setup.get("map_order"), list) else []
        order = [m for m in order if m in config.MAP_POOL]
        maps = list(dict.fromkeys(order + config.MAP_POOL))[:num_maps]
    return {"names": setup_team_names(setup), "num_maps": num_maps, "maps": maps}


def get_setup(server_id):
    return normalize_setup(storage.list_team_setups().get(server_id))


def clean_team_name(value, fallback):
    value = str(value or "").strip()
    value = "".join(ch for ch in value if ch.isalnum() or ch in " _.-")
    return " ".join(value.split())[:32] or fallback


def matchzy_config(setup):
    """JSON for /api/matchzy/match-config. Kept for servers configured with that URL;
    the panel itself no longer loads match configs (the veto happens IRL)."""
    return {
        "team1": {"name": setup["names"]["team1"], "players": {}},
        "team2": {"name": setup["names"]["team2"], "players": {}},
        "num_maps": setup["num_maps"],
        "maplist": setup["maps"],
        "skip_veto": True,
        "clinch_series": True,
    }


def match_states(all_events=None):
    """Per server: whether a match is live and the team names it is played with.

    A running panel series wins; otherwise the newest MatchZy events decide
    (events.json is newest-first, so the first matching event per server wins).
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
        if server_id not in latest_state and name in ("going_live", "series_end", "map_result"):
            latest_state[server_id] = name
        if server_id not in latest_names:
            team1, team2 = payload.get("team1") or {}, payload.get("team2") or {}
            if isinstance(team1, dict) and isinstance(team2, dict) and (team1.get("name") or team2.get("name")):
                latest_names[server_id] = (team1.get("name"), team2.get("name"))

    states = {}
    for server in storage.list_servers():
        server_id = server.get("id")
        running = series.get(server_id)
        if running and running["status"] in series.ACTIVE:
            states[server_id] = {
                "match_running": running["status"] == "live",
                "team1": running["team1"],
                "team2": running["team2"],
            }
            continue
        saved = setup_team_names(setups.get(server_id))
        event_team1, event_team2 = latest_names.get(server_id, (None, None))
        states[server_id] = {
            "match_running": latest_state.get(server_id) == "going_live",
            "team1": event_team1 or saved["team1"],
            "team2": event_team2 or saved["team2"],
        }
    return states
