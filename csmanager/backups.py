"""MatchZy round backups, read from the server's backup folder.

MatchZy writes one file per round to csgo/MatchZyDataBackup, named
matchzy_<match id>_<map number>_round<NN>.json. Its `.restore <round>` command
(css_restore over RCON) only restores rounds of the match that is running, so
only the newest match's rounds are offered.

The folder is read directly, so the panel must run on the same machine as the
game server (set the path per server in Edit server).
"""
import re
from datetime import datetime, timezone
from pathlib import Path

BACKUP_NAME = re.compile(r"^matchzy_(\d+)_(\d+)_round(\d+)\.json$")


def list_backups(server):
    """{"folder", "match_id", "map_number", "rounds": [{round, saved_at}], "error"} (newest round first)."""
    folder = (server.get("backup_dir") or "").strip()
    result = {"folder": folder, "match_id": None, "map_number": None, "rounds": [], "error": None}
    if not folder:
        result["error"] = "Set the backup folder in Edit server to restore rounds."
        return result

    path = Path(folder)
    try:
        entries = [(m, p.stat().st_mtime) for p in path.iterdir() if (m := BACKUP_NAME.match(p.name))]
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
    newest, _ = max(entries, key=lambda item: item[1])
    match_id, map_number = newest.group(1), newest.group(2)
    rounds = {}
    for match, mtime in entries:
        if match.group(1) == match_id and match.group(2) == map_number:
            number = int(match.group(3))
            rounds[number] = max(mtime, rounds.get(number, 0))

    result.update(
        match_id=int(match_id),
        map_number=int(map_number),
        rounds=[
            {"round": number, "saved_at": datetime.fromtimestamp(mtime, timezone.utc).isoformat()}
            for number, mtime in sorted(rounds.items(), reverse=True)
        ],
    )
    return result
