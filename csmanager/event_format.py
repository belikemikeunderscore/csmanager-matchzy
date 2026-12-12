"""Turn raw MatchZy event payloads into short, readable lines for the activity feeds.

Some events name the teams (round_end, map_result), others only say "team1" /
"team2" (series_end, side_picked, pauses). Pass `names` — the server's current
team names, from matches.match_states() — so those still read as real names.
"""

# MatchZy (Get5-compatible) uses the CS team numbers for sides.
_SIDES = {"2": "T", "3": "CT", "t": "T", "ct": "CT"}

CATEGORIES = {
    "series_start": "match", "series_end": "match", "going_live": "match",
    "map_result": "match", "map_picked": "match", "map_vetoed": "match",
    "side_picked": "match", "backup_loaded": "match", "knife_round_ended": "match",
    "game_paused": "match", "game_unpaused": "match", "demo_upload_ended": "match",
    "round_start": "round", "round_end": "round",
    "bomb_planted": "round", "bomb_defused": "round", "bomb_exploded": "round",
    "player_death": "kill",
    "player_connect": "player", "player_disconnect": "player", "player_say": "player",
}

_WEAPONS = {
    "usp_silencer": "USP-S", "hkp2000": "P2000", "glock": "Glock-18", "p250": "P250",
    "deagle": "Desert Eagle", "elite": "Dual Berettas", "fiveseven": "Five-SeveN",
    "tec9": "Tec-9", "cz75a": "CZ75-Auto", "revolver": "R8 Revolver",
    "ak47": "AK-47", "m4a1": "M4A4", "m4a1_silencer": "M4A1-S", "awp": "AWP",
    "ssg08": "SSG 08", "galilar": "Galil AR", "famas": "FAMAS", "aug": "AUG",
    "sg556": "SG 553", "mp9": "MP9", "mac10": "MAC-10", "mp7": "MP7", "mp5sd": "MP5-SD",
    "ump45": "UMP-45", "p90": "P90", "bizon": "PP-Bizon", "nova": "Nova", "xm1014": "XM1014",
    "mag7": "MAG-7", "sawedoff": "Sawed-Off", "negev": "Negev", "m249": "M249",
    "g3sg1": "G3SG1", "scar20": "SCAR-20", "hegrenade": "HE grenade", "inferno": "fire",
    "molotov": "Molotov", "incgrenade": "incendiary", "taser": "Zeus", "knife": "knife",
    "planted_c4": "the bomb", "world": "the world",
}


def _weapon(payload):
    weapon = payload.get("weapon")
    name = weapon.get("name", "") if isinstance(weapon, dict) else ""
    name = str(name).replace("weapon_", "")
    if name.startswith("knife") or name == "bayonet":
        return "knife"
    return _WEAPONS.get(name, name.replace("_", " "))


def _player(payload, key="player"):
    player = payload.get(key)
    return player.get("name") or "A player" if isinstance(player, dict) else None


class _Names:
    """Team names for one event: the payload's own, else the server's current ones."""

    def __init__(self, payload, names):
        self.payload, self.names = payload, names or {}

    def __call__(self, key):
        team = self.payload.get(key)
        if isinstance(team, dict) and team.get("name"):
            return team["name"]
        if key in ("team1", "team2"):
            return self.names.get(key) or ("Team 1" if key == "team1" else "Team 2")
        return None

    def score_line(self):
        t1, t2 = self.payload.get("team1"), self.payload.get("team2")
        if not isinstance(t1, dict) or not isinstance(t2, dict):
            return ""
        return f"{self('team1')} {t1.get('score', 0)}–{t2.get('score', 0)} {self('team2')}"

    def winner(self):
        winner = self.payload.get("winner")
        if not isinstance(winner, dict) or winner.get("team") not in ("team1", "team2"):
            return None, None
        return self(winner["team"]), _SIDES.get(str(winner.get("side")).lower())


def describe_event(payload, names=None):
    """Return {kind, category, tone, title, detail} for one event payload.

    `names`: optional {"team1": ..., "team2": ...} used when the payload has no team names.
    """
    if not isinstance(payload, dict):
        return {"kind": "unknown", "category": "other", "tone": "muted", "title": "Unreadable event", "detail": ""}

    team = _Names(payload, names)
    kind = str(payload.get("event") or payload.get("event_name") or "unknown")
    category = CATEGORIES.get(kind, "other")
    number = payload.get("map_number")
    on_map = f"Map {number + 1}" if isinstance(number, int) else ""
    round_number = payload.get("round_number")
    in_round = f"Round {round_number}" if isinstance(round_number, int) else ""
    title, detail, tone = kind.replace("_", " ").capitalize(), "", "neutral"

    if kind == "series_start":
        maps = payload.get("num_maps")
        title, tone = "Series started", "live"
        detail = f"{team('team1')} vs {team('team2')}" + (f", best of {maps}" if maps else "")
    elif kind == "going_live":
        title, tone = (f"{on_map} is live" if on_map else "Match is live"), "live"
    elif kind == "round_start":
        title = f"Round {round_number if round_number is not None else '?'} started"
        detail, tone = on_map, "muted"
    elif kind == "round_end":
        name, side = team.winner()
        title = (f"Round to {name}" + (f" ({side})" if side else "")) if name else "Round ended"
        detail = team.score_line()
    elif kind == "map_result":
        name, _ = team.winner()
        title = f"{on_map or 'Map'} won by {name}" if name else f"{on_map or 'Map'} ended without a winner"
        detail, tone = team.score_line(), "result"
    elif kind == "series_end":
        name, _ = team.winner()
        title = f"Series won by {name}" if name else "Series ended"
        detail = f"{team('team1')} {payload.get('team1_series_score', 0)}–{payload.get('team2_series_score', 0)} {team('team2')} in maps"
        tone = "result"
    elif kind in ("map_picked", "map_vetoed"):
        verb = "picked" if kind == "map_picked" else "banned"
        title = f"{team(payload.get('team')) or 'A team'} {verb} {payload.get('map_name', 'a map')}"
    elif kind == "side_picked":
        title = f"{team(payload.get('team')) or 'A team'} chose {str(payload.get('side', '')).upper()} on {payload.get('map_name', 'the map')}"
    elif kind == "player_death":
        victim = _player(payload) or "A player"
        attacker = _player(payload, "attacker")
        weapon = _weapon(payload)
        if payload.get("bomb") or weapon == "the bomb":
            title = f"{victim} died in the bomb explosion"
        elif payload.get("suicide") or not attacker or attacker == victim:
            title = f"{victim} died"
        else:
            title = f"{attacker} killed {victim}"
            extras = [weapon] if weapon else []
            if payload.get("headshot"):
                extras.append("headshot")
            if payload.get("thru_smoke"):
                extras.append("through smoke")
            if payload.get("no_scope"):
                extras.append("no scope")
            if payload.get("friendly_fire"):
                extras.append("team kill")
            assist = _player(payload, "assist")
            if assist:
                extras.append(f"assist {assist}")
            detail = ", ".join(extras)
        detail = ", ".join(x for x in (detail, in_round) if x)
        tone = "muted"
    elif kind == "bomb_planted":
        site = str(payload.get("site", "")).upper()
        title = f"{_player(payload) or 'A player'} planted the bomb" + (f" on {site}" if site else "")
        detail = in_round
    elif kind == "bomb_defused":
        title, detail = f"{_player(payload) or 'A player'} defused the bomb", in_round
    elif kind == "bomb_exploded":
        title, detail = "The bomb exploded", in_round
    elif kind in ("game_paused", "game_unpaused"):
        who = team(payload.get("team")) if payload.get("team") in ("team1", "team2") else None
        reason = str(payload.get("pause_type") or "").replace("_", " ")
        title = ("Game paused" if kind == "game_paused" else "Game unpaused") + (f" by {who}" if who else "")
        detail = f"{reason.capitalize()} pause" if reason else ""
    elif kind in ("player_connect", "player_disconnect"):
        player = payload.get("player") if isinstance(payload.get("player"), dict) else {}
        title = f"{player.get('name', 'A player')} {'joined' if kind == 'player_connect' else 'left'}"
        side = _SIDES.get(str(player.get("side", "")).lower())
        detail, tone = (f"{side} side" if side else ""), "muted"
    elif kind == "player_say":
        title = f"{_player(payload) or 'A player'} said “{payload.get('message', '')}”"
        tone = "muted"
    elif on_map:
        detail = on_map

    return {"kind": kind, "category": category, "tone": tone, "title": title, "detail": detail}
