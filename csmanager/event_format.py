"""Turn raw MatchZy event payloads into short, readable lines for the activity feeds."""

# MatchZy (Get5-compatible) uses the CS team numbers for sides.
_SIDES = {"2": "T", "3": "CT"}

CATEGORIES = {
    "series_start": "match", "series_end": "match", "going_live": "match",
    "map_result": "match", "map_picked": "match", "map_vetoed": "match",
    "side_picked": "match", "backup_loaded": "match", "knife_round_ended": "match",
    "round_start": "round", "round_end": "round",
    "player_connect": "player", "player_disconnect": "player", "player_say": "player",
}


def _team_name(payload, key, fallback):
    team = payload.get(key)
    return team.get("name") if isinstance(team, dict) and team.get("name") else fallback


def _score_line(payload):
    team1, team2 = payload.get("team1"), payload.get("team2")
    if not isinstance(team1, dict) or not isinstance(team2, dict):
        return ""
    return f"{_team_name(payload, 'team1', 'Team 1')} {team1.get('score', 0)}–{team2.get('score', 0)} {_team_name(payload, 'team2', 'Team 2')}"


def _winner(payload):
    winner = payload.get("winner")
    if not isinstance(winner, dict) or winner.get("team") not in ("team1", "team2"):
        return None, None
    return _team_name(payload, winner["team"], winner["team"]), _SIDES.get(str(winner.get("side")))


def _map_number(payload):
    number = payload.get("map_number")
    return number + 1 if isinstance(number, int) else None


def describe_event(payload):
    """Return {kind, category, tone, title, detail} for one event payload."""
    if not isinstance(payload, dict):
        return {"kind": "unknown", "category": "other", "tone": "muted", "title": "Unreadable event", "detail": ""}

    kind = str(payload.get("event") or payload.get("event_name") or "unknown")
    category = CATEGORIES.get(kind, "other")
    map_no = _map_number(payload)
    on_map = f"Map {map_no}" if map_no else ""
    title, detail, tone = kind.replace("_", " ").capitalize(), "", "neutral"

    if kind == "series_start":
        maps = payload.get("num_maps")
        title = "Series started"
        detail = f"{_team_name(payload, 'team1', 'Team 1')} vs {_team_name(payload, 'team2', 'Team 2')}"
        if maps:
            detail += f", best of {maps}"
        tone = "live"
    elif kind == "going_live":
        title, tone = (f"{on_map} is live" if on_map else "Match is live"), "live"
    elif kind == "round_start":
        title = f"Round {payload.get('round_number', '?')} started"
        detail, tone = on_map, "muted"
    elif kind == "round_end":
        name, side = _winner(payload)
        title = f"Round to {name}" + (f" ({side})" if side else "") if name else "Round ended"
        detail = _score_line(payload)
    elif kind == "map_result":
        name, _ = _winner(payload)
        title = f"{on_map or 'Map'} won by {name}" if name else f"{on_map or 'Map'} ended without a winner"
        detail, tone = _score_line(payload), "result"
    elif kind == "series_end":
        name, _ = _winner(payload)
        title = f"Series won by {name}" if name else "Series ended"
        detail = (f"{payload.get('team1_series_score', 0)}–{payload.get('team2_series_score', 0)} in maps")
        tone = "result"
    elif kind in ("map_picked", "map_vetoed"):
        verb = "picked" if kind == "map_picked" else "banned"
        title = f"{_team_name(payload, 'team', payload.get('team', 'A team'))} {verb} {payload.get('map_name', 'a map')}"
    elif kind == "side_picked":
        title = f"{payload.get('team', 'A team')} chose {str(payload.get('side', '')).upper()} on {payload.get('map_name', 'the map')}"
    elif kind in ("player_connect", "player_disconnect"):
        player = payload.get("player") if isinstance(payload.get("player"), dict) else {}
        name = player.get("name", "A player")
        title = f"{name} {'joined' if kind == 'player_connect' else 'left'}"
        side = str(player.get("side", "")).upper()
        detail = f"{side} side" if side in ("CT", "T") else ""
        tone = "muted"
    elif kind == "player_say":
        player = payload.get("player") if isinstance(payload.get("player"), dict) else {}
        title = f"{player.get('name', 'A player')} said “{payload.get('message', '')}”"
        tone = "muted"
    elif on_map:
        detail = on_map

    return {"kind": kind, "category": category, "tone": tone, "title": title, "detail": detail}
