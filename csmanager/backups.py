"""MatchZy round backups, read from the server's backup folder.

MatchZy writes one file per round to csgo/MatchZyDataBackup, named
matchzy_<match id>_<map number>_round<NN>.json. Its `.restore <round>` command
(css_restore over RCON) only restores rounds of the match that is running, so
only the newest match's rounds are offered.

The folder is read directly, so the panel must run on the same machine as the
game server (set the path per server in Edit server).
"""
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

BACKUP_NAME = re.compile(r"^matchzy_(\d+)_(\d+)_round(\d+)\.json$")

# Parsed backup summaries by (path, mtime): files never change once written,
# so each one is read only once.
_summaries = {}
_summaries_lock = threading.Lock()
_MAX_CACHED = 500


def _summary(path, mtime):
    """Teams, scores and map stored in one backup file, or {} if it can't be read."""
    key = (str(path), mtime)
    with _summaries_lock:
        if key in _summaries:
            return _summaries[key]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        summary = {
            "team1": str(data.get("team1_name") or "Team 1"),
            "team2": str(data.get("team2_name") or "Team 2"),
            "score1": int(data.get("team1_score") or 0),
            "score2": int(data.get("team2_score") or 0),
            "team1_side": str(data.get("team1_side") or ""),
            "map": str(data.get("map_name") or ""),
        }
    except (OSError, ValueError, TypeError, AttributeError):
        summary = {}
    with _summaries_lock:
        if len(_summaries) > _MAX_CACHED:
            _summaries.clear()
        _summaries[key] = summary
    return summary


def list_backups(server):
    """{"folder", "match_id", "map_number", "map", "rounds": [...], "error"} (newest round first).

    Each round: {round, saved_at, team1, team2, score1, score2, team1_side, map}, the score
    being the one the game goes back to (team fields are missing if the file can't be read).
    """
    folder = (server.get("backup_dir") or "").strip()
    result = {"folder": folder, "match_id": None, "map_number": None, "rounds": [], "error": None}
    if not folder:
        result["error"] = "Set the backup folder in Edit server to restore rounds."
        return result

    path = Path(folder)
    try:
        entries = [(m, p.stat().st_mtime, p) for p in path.iterdir() if (m := BACKUP_NAME.match(p.name))]
    except FileNotFoundError:
        result["error"] = f"The backup folder {folder} doesn't exist on the panel's machine."
        return result
    except PermissionError:
        result["error"] = f"The panel can't read {folder}. Give its user read access."
        return result
    except OSError as exc:
        result["error"] = f"Could not read {folder}: {exc}"
        return result

    if not entries:
        result["error"] = "No backups yet. MatchZy saves one at the start of every round of a live match."
        return result

    # The newest file decides which match (and map) is current.
    newest = max(entries, key=lambda item: item[1])[0]
    match_id, map_number = newest.group(1), newest.group(2)
    rounds = {}
    for match, mtime, file_path in entries:
        if match.group(1) == match_id and match.group(2) == map_number:
            number = int(match.group(3))
            if number not in rounds or mtime > rounds[number][0]:
                rounds[number] = (mtime, file_path)

    listed = []
    for number, (mtime, file_path) in sorted(rounds.items(), reverse=True):
        listed.append({
            "round": number,
            "saved_at": datetime.fromtimestamp(mtime, timezone.utc).isoformat(),
            **_summary(file_path, mtime),
        })
    result.update(
        match_id=int(match_id),
        map_number=int(map_number),
        map=next((r["map"] for r in listed if r.get("map")), ""),
        rounds=listed,
    )
    return result
