"""IRL-veto series: load each map in order, name the teams, follow the score, move on.

The veto happens in real life. The admin enters both team names, the format
(BO1/BO3/BO5) and the maps in play order; the panel then runs the series:

    map.status:    pending → loading → warmup → live → completed   (or skipped)
    series.status: waiting_ready ⇄ live → completed                 (or cancelled)

* loading   – the panel sent the map change and waits until `status` shows that map.
* warmup    – team names were sent (css_team1 / css_team2); players join their
              team and type .ready. No Steam IDs are needed.
* live      – MatchZy sent `going_live`; `round_end` events update the score.
* completed – MatchZy sent `map_result` (or `series_end`), or an admin set the result.
              The next map loads NEXT_MAP_DELAY seconds later, until a team has won
              the series (BO3 ends at 2–0).

Concurrency: every state change happens under one lock and only from the expected
state, so a repeated event or an extra tick can never advance a map twice. RCON
commands are planned under the lock and sent after it is released, so a slow
server never blocks MatchZy's webhook calls. Only the background ticker sends
commands; events and admin actions only change state.
"""
import logging
import re
import threading
import time
import uuid

from . import config, rcon, status_service, storage

log = logging.getLogger(__name__)

ACTIVE = ("waiting_ready", "live")
_lock = threading.RLock()
_LOG_LIMIT = 60


# --------------------------------------------------------------- persistence
def _valid(series):
    """True if an entry has the shape this module writes; anything else is ignored."""
    try:
        return (
            isinstance(series, dict)
            and all(isinstance(series.get(k), str) for k in ("id", "team1", "team2", "status"))
            and series.get("bo") in (1, 3, 5)
            and isinstance(series.get("maps"), list) and len(series["maps"]) == series["bo"]
            and all(isinstance(m, dict) and isinstance(m.get("name"), str) and isinstance(m.get("status"), str)
                    for m in series["maps"])
            and isinstance(series.get("current"), int) and 0 <= series["current"] < series["bo"]
            and isinstance(series.get("log"), list)
        )
    except TypeError:
        return False


def _load():
    data = storage.read_json(config.SERIES_FILE, {})
    if not isinstance(data, dict):
        return {}
    valid = {server_id: item for server_id, item in data.items() if _valid(item)}
    if len(valid) != len(data):
        log.warning("Ignoring %d malformed entries in %s", len(data) - len(valid), config.SERIES_FILE.name)
    return valid


def _save(data):
    storage.write_json(config.SERIES_FILE, data)


def _note(series, text):
    series["log"].insert(0, {"at": storage.utc_now_iso(), "text": text})
    del series["log"][_LOG_LIMIT:]
    series["updated_at"] = storage.utc_now_iso()


def _map_label(name):
    return config.MAP_LABELS.get(name, name)


def _current(series):
    index = series["current"]
    return series["maps"][index] if 0 <= index < len(series["maps"]) else None


def _wins(series):
    wins = {"team1": 0, "team2": 0}
    for item in series["maps"]:
        if item.get("winner") in wins:
            wins[item["winner"]] += 1
    return wins


def _needed(series):
    return series["bo"] // 2 + 1


# ------------------------------------------------------------------ queries
def get(server_id):
    """Public view of the server's series (also finished ones), or None."""
    with _lock:
        series = _load().get(server_id)
        return summary(series) if series else None


def is_active(server_id):
    with _lock:
        series = _load().get(server_id)
        return bool(series and series["status"] in ACTIVE)


def summary(series):
    current = _current(series)
    action = series.get("action") or {}
    next_in = None
    if action.get("type") == "load" and action.get("due") and current and current["status"] == "pending":
        next_in = max(0, round(action["due"] - time.time()))
    return {
        "id": series["id"],
        "status": series["status"],
        "team1": series["team1"],
        "team2": series["team2"],
        "bo": series["bo"],
        "current": series["current"],
        "maps": [
            {k: item.get(k) for k in ("name", "status", "score_team1", "score_team2", "winner")}
            | {"label": _map_label(item["name"])}
            for item in series["maps"]
        ],
        "wins": _wins(series),
        "next_map_in": next_in,
        "log": series["log"][:15],
    }


# ------------------------------------------------------------- admin actions
def start(server, team1, team2, maps):
    """Create a series (replacing any earlier one) and queue loading map 1."""
    series = {
        "id": uuid.uuid4().hex,
        "server_id": server["id"],
        "team1": team1,
        "team2": team2,
        "bo": len(maps),
        "maps": [
            {"name": name, "status": "pending", "score_team1": 0, "score_team2": 0,
             "winner": None, "load_attempts": 0}
            for name in maps
        ],
        "current": 0,
        "status": "waiting_ready",
        "action": {"type": "load", "due": time.time(), "force": False},
        "log": [],
        "created_at": storage.utc_now_iso(),
    }
    _note(series, f"Series started: {team1} vs {team2}, best of {len(maps)} "
                  f"({', '.join(_map_label(m) for m in maps)}).")
    with _lock:
        data = _load()
        data[server["id"]] = series
        _save(data)
    return summary(series)


def set_result(server_id, winner):
    """Admin override: give the current map to `winner` ('team1' or 'team2')."""
    with _lock:
        data = _load()
        series = data.get(server_id)
        if not series or series["status"] not in ACTIVE:
            return False, "There is no series running on this server."
        current = _current(series)
        if not current or current["status"] in ("pending", "skipped") or (current["status"] == "completed" and current["winner"]):
            return False, "The current map already has a result."
        _complete(series, current, winner, by_admin=True)
        _save(data)
        return True, None


def reload_map(server_id):
    """Send the current map again and re-apply the team names."""
    with _lock:
        data = _load()
        series = data.get(server_id)
        if not series or series["status"] not in ACTIVE:
            return False, "There is no series running on this server."
        current = _current(series)
        current.update(status="pending", score_team1=0, score_team2=0, winner=None, load_attempts=0)
        series["status"] = "waiting_ready"
        series["action"] = {"type": "load", "due": time.time(), "force": True}
        _note(series, f"Admin reloaded map {series['current'] + 1} ({_map_label(current['name'])}).")
        _save(data)
        return True, None


def cancel(server_id):
    with _lock:
        data = _load()
        series = data.get(server_id)
        if not series or series["status"] not in ACTIVE:
            return False, "There is no series running on this server."
        series["status"] = "cancelled"
        series["action"] = None
        _note(series, "Admin ended the series.")
        _save(data)
        return True, None


def forget(server_id):
    """Drop a finished series so the setup form shows again."""
    with _lock:
        data = _load()
        if data.get(server_id, {}).get("status") not in ACTIVE:
            data.pop(server_id, None)
            _save(data)


# ----------------------------------------------------------- MatchZy events
def _our_scores(series, payload):
    """Scores as (team1, team2) of *our* series, and whether MatchZy's teams are swapped."""
    t1, t2 = payload.get("team1"), payload.get("team2")
    if not isinstance(t1, dict) or not isinstance(t2, dict):
        return None, False
    swapped = t1.get("name") == series["team2"] or t2.get("name") == series["team1"]
    s1, s2 = int(t1.get("score") or 0), int(t2.get("score") or 0)
    return ((s2, s1) if swapped else (s1, s2)), swapped


def _event_winner(series, payload, swapped):
    winner = payload.get("winner")
    team = winner.get("team") if isinstance(winner, dict) else None
    if team not in ("team1", "team2"):
        return None
    if swapped:
        team = "team2" if team == "team1" else "team1"
    return team


def handle_event(server_id, payload):
    """Apply one MatchZy event to the server's running series. Never sends RCON."""
    if not isinstance(payload, dict):
        return
    kind = payload.get("event") or payload.get("event_name")
    with _lock:
        data = _load()
        series = data.get(server_id)
        if not series or series["status"] not in ACTIVE:
            return
        current = _current(series)
        if not current:
            return
        number = series["current"] + 1
        changed = False

        # Without a loaded match MatchZy may never send going_live: the first round
        # that starts or ends also means the map is live. Only from warmup (names
        # set on the new map): while it loads, events can still come from the
        # css_endmatch sent before the map change.
        if (kind == "going_live" and current["status"] in ("loading", "warmup")) or (
                kind in ("round_start", "round_end") and current["status"] == "warmup"):
            current["status"] = "live"
            series["status"] = "live"
            series["action"] = None
            _note(series, f"Map {number} ({_map_label(current['name'])}) is live.")
            changed = True

        if kind == "round_end" and current["status"] == "live":
            scores, swapped = _our_scores(series, payload)
            if scores:
                current["score_team1"], current["score_team2"] = scores
                current["swapped"] = swapped
                changed = True

        elif kind == "map_result" and current["status"] in ("warmup", "live"):
            scores, swapped = _our_scores(series, payload)
            if scores:
                current["score_team1"], current["score_team2"] = scores
            _complete(series, current, _event_winner(series, payload, swapped))
            changed = True

        elif kind == "series_end" and current["status"] == "live":
            # Without a loaded match MatchZy may close each map with series_end only.
            _complete(series, current, _event_winner(series, payload, current.get("swapped", False)))
            changed = True

        if changed:
            _save(data)


def _complete(series, current, winner, by_admin=False):
    """Close the current map and queue the next one (or finish the series). Caller holds the lock."""
    number = series["current"] + 1
    if winner is None and current["score_team1"] != current["score_team2"]:
        winner = "team1" if current["score_team1"] > current["score_team2"] else "team2"
    current["status"] = "completed"
    current["winner"] = winner
    series["action"] = None

    score = f"{current['score_team1']}–{current['score_team2']}"
    if winner is None:
        series["status"] = "waiting_ready"
        _note(series, f"Map {number} ended without a winner ({score}). Set the result to continue.")
        return

    name = series[winner]
    _note(series, f"Map {number} ({_map_label(current['name'])}) {'given' if by_admin else 'won'} "
                  f"to {name}" + ("" if by_admin else f", {score}") + ".")

    wins = _wins(series)
    if max(wins.values()) >= _needed(series):
        for item in series["maps"][number:]:
            item["status"] = "skipped"
        series["status"] = "completed"
        _note(series, f"Series won by {name}, {wins['team1']}–{wins['team2']}.")
        return

    series["current"] += 1
    series["status"] = "waiting_ready"
    series["action"] = {"type": "load", "due": time.time() + config.NEXT_MAP_DELAY, "force": False}
    nxt = _current(series)
    _note(series, f"Map {series['current'] + 1} ({_map_label(nxt['name'])}) loads in {config.NEXT_MAP_DELAY} s.")


# ------------------------------------------------------------------ ticking
def _plan(server_id, live_status):
    """Decide what to send for this server now. Returns (commands, after) or None."""
    now = time.time()
    with _lock:
        data = _load()
        series = data.get(server_id)
        if not series or series["status"] not in ACTIVE:
            return None
        current = _current(series)
        action = series.get("action") or {}
        online = live_status.get("state") == "online"
        on_map = online and live_status.get("map") == current["name"]
        number = series["current"] + 1
        commands, after, changed = [], None, False

        if action.get("type") == "load" and now >= action.get("due", 0):
            if on_map and not action.get("force"):
                after = "names"
            else:
                if current["load_attempts"] >= config.MAP_LOAD_RETRIES:
                    series["action"] = None
                    _note(series, f"Map {number} did not load after {config.MAP_LOAD_RETRIES} tries. "
                                  "Check the server, then use Reload map.")
                    _save(data)
                    return None
                current["status"] = "loading"
                current["load_attempts"] += 1
                series["action"] = {"type": "await_map", "since": now}
                commands = [config.END_MATCH_COMMAND, config.MAP_COMMAND.format(map=current["name"])]
                _note(series, f"Loading map {number} ({_map_label(current['name'])}).")
                changed = True
        elif action.get("type") == "await_map":
            if on_map:
                after = "names"
            elif now - action.get("since", now) > config.MAP_LOAD_TIMEOUT:
                series["action"] = {"type": "load", "due": now, "force": True}
                _note(series, f"Map {number} is taking too long to load. Trying again.")
                changed = True

        if after == "names":
            commands = [
                config.TEAM1_NAME_COMMAND.format(name=series["team1"]),
                config.TEAM2_NAME_COMMAND.format(name=series["team2"]),
            ]
            current["status"] = "warmup"
            series["action"] = None
            _note(series, f"Team names set on map {number}. Waiting for players to join their team and type .ready.")
            changed = True

        if changed:
            _save(data)
        return commands


def _report(server_id, text, action):
    with _lock:
        data = _load()
        series = data.get(server_id)
        if series and series["status"] in ACTIVE:
            series["action"] = action
            _note(series, text)
            _save(data)


_last_name_check = {}  # server_id -> time.monotonic() of the last check


def _cvar_value(output, name):
    """Value of `name` in the output of an RCON cvar query, e.g. 'mp_teamname_1 = maike'."""
    match = re.search(rf'{re.escape(name)}"?\s*=\s*"?([^"\r\n]*)', output)
    return match.group(1).strip() if match else None


def _ensure_team_names(server):
    """Send the team names again if the server lost them. Runs at most every NAME_CHECK_SECONDS."""
    now = time.monotonic()
    if now - _last_name_check.get(server["id"], 0) < config.NAME_CHECK_SECONDS:
        return
    _last_name_check[server["id"]] = now

    with _lock:
        series = _load().get(server["id"])
        if not series or series["status"] not in ACTIVE:
            return
        current = _current(series)
        if not current or current["status"] not in ("warmup", "live"):
            return
        wanted = {series["team1"], series["team2"]}
        team1, team2, number = series["team1"], series["team2"], series["current"] + 1

    try:
        names = {_cvar_value(rcon.run_rcon(server, cvar), cvar) for cvar in config.TEAM_NAME_CVARS}
    except rcon.RconError:
        return  # try again at the next check
    if None in names or names == wanted:
        return  # names are right, or this server doesn't report the cvars

    try:
        rcon.run_rcon(server, config.TEAM1_NAME_COMMAND.format(name=team1))
        rcon.run_rcon(server, config.TEAM2_NAME_COMMAND.format(name=team2))
    except rcon.RconError:
        return
    with _lock:
        data = _load()
        series = data.get(server["id"])
        if series and series["status"] in ACTIVE:
            _note(series, f"Team names were reset on map {number} ({', '.join(sorted(n or '(empty)' for n in names))}). Set them again.")
            _save(data)


def tick(server):
    """Advance one server's series: called every few seconds by the ticker."""
    if not is_active(server["id"]):
        return
    status = status_service.get_statuses([server]).get(server["id"], {})
    commands = _plan(server["id"], status)
    if not commands:
        if status.get("state") == "online":
            _ensure_team_names(server)
        return
    map_prefix = config.MAP_COMMAND.split("{")[0]
    try:
        for command in commands:
            optional = command == config.END_MATCH_COMMAND
            try:
                output = rcon.run_rcon(server, command)
            except rcon.RconError as exc:
                if optional:
                    continue
                if command.startswith(map_prefix):
                    # The server often drops the RCON connection while it changes
                    # map: keep waiting; the load timeout retries if it never comes.
                    log.info("RCON closed during map change on %s: %s", server["name"], exc)
                    return
                _report(server["id"], f"Could not send {command.split()[0]}: {exc}. Retrying in 10 s.",
                        {"type": "load", "due": time.time() + 10, "force": False})
                return
            if not optional and "unknown command" in output.lower():
                _report(server["id"],
                        f"The server doesn't know “{command.split()[0]}”. Fix the command in csmanager/config.py, "
                        "then use Reload map.", None)
                return
    finally:
        status_service.forget(server["id"])


def start_ticker():
    """Run tick() for every server with a running series, in a daemon thread.

    Run the panel as a single process (python app.py or one worker): several
    processes would each run a ticker.
    """
    def loop():
        while True:
            try:
                for server in storage.list_servers():
                    tick(server)
            except Exception:  # keep ticking whatever happens to one server
                log.exception("Series ticker failed")
            time.sleep(config.SERIES_TICK_SECONDS)

    thread = threading.Thread(target=loop, name="series-ticker", daemon=True)
    thread.start()
    return thread
