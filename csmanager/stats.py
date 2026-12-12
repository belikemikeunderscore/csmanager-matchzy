"""Per-map player stats from MatchZy events, for the Stats tab.

Every round_end / map_result from MatchZy carries each player's cumulative stats
for the map (Get5 format: kills, deaths, damage, 1k..5k, 1v1..1v5, ...). The
newest snapshot per (server, match id, map number) is kept in data/stats.json,
so finished maps stay available after the event log has rotated.
"""
import threading

from . import config, storage

_lock = threading.RLock()
STAT_EVENTS = ("round_end", "map_result")


def _load():
    data = storage.read_json(config.STATS_FILE, None)
    if data is None:
        data = _backfill()
    return data if isinstance(data, dict) else {}


def _save(data):
    # Keep the newest maps only.
    if len(data) > config.MAX_STORED_STAT_MAPS:
        keep = sorted(data.items(), key=lambda kv: kv[1].get("updated_at", ""), reverse=True)
        data = dict(keep[:config.MAX_STORED_STAT_MAPS])
    storage.write_json(config.STATS_FILE, data)


def _team(raw):
    players = []
    for player in raw.get("players") or []:
        if isinstance(player, dict) and isinstance(player.get("stats"), dict):
            players.append({
                "steamid": str(player.get("steamid") or ""),
                "name": str(player.get("name") or "Player"),
                "stats": player["stats"],
            })
    return {"name": str(raw.get("name") or ""), "score": int(raw.get("score") or 0), "players": players}


def _apply(data, server_id, payload, received_at, map_name=None):
    """Store one event's snapshot in `data`. Returns True if it changed anything."""
    kind = payload.get("event") or payload.get("event_name")
    t1, t2 = payload.get("team1"), payload.get("team2")
    if kind not in STAT_EVENTS or not isinstance(t1, dict) or not isinstance(t2, dict):
        return False
    team1, team2 = _team(t1), _team(t2)
    if not team1["players"] and not team2["players"]:
        return False
    key = f"{server_id}:{payload.get('matchid', '')}:{payload.get('map_number', 0)}"
    previous = data.get(key, {})
    data[key] = {
        "key": key,
        "server_id": server_id,
        "match_id": payload.get("matchid"),
        "map_number": payload.get("map_number") or 0,
        "map_name": previous.get("map_name") or map_name,
        "final": previous.get("final", False) or kind == "map_result",
        "round_number": payload.get("round_number") or previous.get("round_number"),
        "updated_at": received_at,
        "team1": team1,
        "team2": team2,
    }
    return True


def _backfill():
    """First run: build the stats file from the events already received."""
    data = {}
    for event in reversed(storage.list_events()):  # oldest first
        payload = event.get("payload")
        if isinstance(payload, dict) and event.get("server_id"):
            _apply(data, event["server_id"], payload, event.get("received_at", ""))
    storage.write_json(config.STATS_FILE, data)
    return data


def record(server_id, payload, received_at, map_name=None):
    """Called for every MatchZy event; keeps the snapshot of events that carry player stats."""
    if not isinstance(payload, dict):
        return
    with _lock:
        data = _load()
        if _apply(data, server_id, payload, received_at, map_name):
            _save(data)


# ------------------------------------------------------------------ reading
def _num(stats, key):
    try:
        return int(stats.get(key) or 0)
    except (TypeError, ValueError):
        return 0


def _player_row(player, total_rounds):
    s = player["stats"]
    kills, deaths, assists = _num(s, "kills"), _num(s, "deaths"), _num(s, "assists")
    rounds = _num(s, "rounds_played") or total_rounds or 0
    damage = _num(s, "damage")
    return {
        "steamid": player["steamid"],
        "name": player["name"],
        "score": _num(s, "score"),
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "diff": kills - deaths,
        "kd": round(kills / deaths, 2) if deaths else float(kills),
        "adr": round(damage / rounds, 1) if rounds else 0.0,
        "hs": round(100 * _num(s, "headshot_kills") / kills) if kills else 0,
        # KAST is only in the stats when MatchZy tracks it.
        "kast": round(100 * _num(s, "kast") / rounds) if rounds and "kast" in s else None,
        "fk": _num(s, "first_kills_t") + _num(s, "first_kills_ct"),
        "fd": _num(s, "first_deaths_t") + _num(s, "first_deaths_ct"),
        "mk": _num(s, "3k") + _num(s, "4k") + _num(s, "5k"),
        "aces": _num(s, "5k"),
        "clutches": sum(_num(s, f"1v{n}") for n in range(1, 6)),
        "ud": _num(s, "utility_damage"),
        "fa": _num(s, "flash_assists"),
        "plants": _num(s, "bomb_plants"),
        "defuses": _num(s, "bomb_defuses"),
        "mvp": _num(s, "mvp"),
        "damage": damage,
        "rounds": rounds,
    }


def _rank_key(row):
    # The in-game score when MatchZy sends it, then kills and damage.
    return (row["score"], row["kills"], row["adr"])


def _view(snapshot):
    total_rounds = snapshot["team1"]["score"] + snapshot["team2"]["score"]
    teams = {}
    for side in ("team1", "team2"):
        team = snapshot[side]
        rows = sorted((_player_row(p, total_rounds) for p in team["players"]), key=_rank_key, reverse=True)
        teams[side] = {"name": team["name"] or ("Team 1" if side == "team1" else "Team 2"), "score": team["score"], "players": rows}

    everyone = teams["team1"]["players"] + teams["team2"]["players"]
    match_mvp = max(everyone, key=_rank_key)["steamid"] if everyone else None
    for side in ("team1", "team2"):
        rows = teams[side]["players"]
        teams[side]["mvp"] = rows[0]["steamid"] if rows else None
    return {
        "key": snapshot["key"],
        "match_id": snapshot.get("match_id"),
        "map_number": snapshot.get("map_number", 0),
        "map_name": snapshot.get("map_name"),
        "final": snapshot.get("final", False),
        "round_number": snapshot.get("round_number"),
        "rounds_played": total_rounds,
        "updated_at": snapshot.get("updated_at"),
        "match_mvp": match_mvp,
        "team1": teams["team1"],
        "team2": teams["team2"],
    }


def for_server(server_id, key=None):
    """{"maps": [summary...], "selected": view or None} for the server, newest map first."""
    with _lock:
        snapshots = [s for s in _load().values() if s.get("server_id") == server_id]
    snapshots.sort(key=lambda s: s.get("updated_at", ""), reverse=True)
    maps = [
        {
            "key": s["key"],
            "label": (config.MAP_LABELS.get(s.get("map_name") or "", s.get("map_name") or f"Map {int(s.get('map_number') or 0) + 1}")),
            "match_id": s.get("match_id"),
            "teams": f"{s['team1']['name'] or 'Team 1'} {s['team1']['score']}–{s['team2']['score']} {s['team2']['name'] or 'Team 2'}",
            "final": s.get("final", False),
            "updated_at": s.get("updated_at"),
        }
        for s in snapshots
    ]
    chosen = next((s for s in snapshots if s["key"] == key), snapshots[0] if snapshots else None)
    return {"maps": maps, "selected": _view(chosen) if chosen else None}
