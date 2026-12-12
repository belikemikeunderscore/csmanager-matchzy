"""Which team is on which side right now (teams swap at halftime).

Asks the RoundWin plugin (`css_teamsides` → "[RoundWin] CT=<name> | T=<name>").
Without the plugin it falls back to the newest round_end event, whose winner
says which side that team was on.
"""
import re
import threading
import time

from . import rcon, storage

_CACHE_SECONDS = 3
_cache = {}  # server_id -> (monotonic time, result)
_lock = threading.Lock()
_REPLY = re.compile(r"CT=(?P<ct>.*?)\s*\|\s*T=(?P<t>.*?)\s*$", re.M)
_SIDE_NUMBERS = {"3": "ct", "2": "t"}


def _from_events(server_id):
    for event in storage.events_for_server(server_id, limit=200):
        payload = event.get("payload")
        if not isinstance(payload, dict) or payload.get("event") not in ("round_end", "map_result"):
            continue
        winner = payload.get("winner") if isinstance(payload.get("winner"), dict) else {}
        side = _SIDE_NUMBERS.get(str(winner.get("side")))
        team = winner.get("team")
        t1, t2 = payload.get("team1") or {}, payload.get("team2") or {}
        if side and team in ("team1", "team2") and isinstance(t1, dict) and isinstance(t2, dict):
            won = (t1 if team == "team1" else t2).get("name") or ""
            lost = (t2 if team == "team1" else t1).get("name") or ""
            return {"ct": won if side == "ct" else lost, "t": won if side == "t" else lost, "source": "events"}
    return None


def current(server):
    """{"ct": name, "t": name, "source": "server"|"events"} or None if unknown."""
    server_id = server["id"]
    now = time.monotonic()
    with _lock:
        cached = _cache.get(server_id)
        if cached and now - cached[0] < _CACHE_SECONDS:
            return cached[1]

    result = None
    if server.get("rcon_password"):
        try:
            match = _REPLY.search(rcon.run_rcon(server, "css_teamsides", timeout=2))
            if match:
                result = {"ct": match.group("ct").strip(), "t": match.group("t").strip(), "source": "server"}
        except rcon.RconError:
            pass
    if result is None or not (result["ct"] or result["t"]):
        result = _from_events(server_id) or result

    with _lock:
        _cache[server_id] = (now, result)
    return result
