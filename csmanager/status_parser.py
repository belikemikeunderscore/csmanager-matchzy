"""Parse the output of the RCON `status` command (Source and CS2 formats)."""
import re

_HOSTNAME = re.compile(r"hostname\s*:\s*(.+)", re.I)
_MAP = re.compile(r"\bmap\s*:\s*(\S+)", re.I)
_SPAWNGROUP_MAP = re.compile(r"\b(de_[A-Za-z0-9_]+)\s*\|\s*main lump", re.I)
_PLAYER_COUNT = re.compile(r"players\s*:\s*(\d+)\s+humans?,\s*(\d+)\s+bots?", re.I)
# Source-style: # userid "name" steamid
_SOURCE_PLAYER = re.compile(r"^\s*#\s*(\d+)\s+(?:(\d+)\s+)?[\"']([^\"']+)[\"']\s+(\S+)")
# CS2: userid time ping loss state rate address 'name' #end
_CS2_PLAYER = re.compile(
    r"^\s*(\d+)\s+(\S+)\s+(\d+)\s+(\d+)\s+"
    r"(\S+)\s+(\d+)\s+(\S+)\s+'([^']+)'\s*(?:#.*)?$"
)


def parse_server_status(output):
    info = {"hostname": "Unknown", "map": "Unknown", "humans": 0, "bots": 0, "players": []}

    for line in output.splitlines():
        m = _HOSTNAME.search(line)
        if m:
            info["hostname"] = m.group(1).strip()

        m = _MAP.search(line)
        if m:
            info["map"] = m.group(1).strip()

        # CS2 map can also be found in the loaded spawngroup.
        if info["map"] == "Unknown":
            m = _SPAWNGROUP_MAP.search(line)
            if m:
                info["map"] = m.group(1)

        m = _PLAYER_COUNT.search(line)
        if m:
            info["humans"] = int(m.group(1))
            info["bots"] = int(m.group(2))

        m = _SOURCE_PLAYER.match(line)
        if m:
            info["players"].append({"userid": int(m.group(1)), "name": m.group(3), "steamid": m.group(4)})
            continue

        m = _CS2_PLAYER.match(line)
        if m:
            info["players"].append({
                "userid": int(m.group(1)),
                "name": m.group(8),
                "steamid": "",
                "address": m.group(7),
                "state": m.group(5),
            })

    for player in info["players"]:
        steamid = str(player.get("steamid", "")).strip()
        if steamid:
            player["identity"] = f"steamid:{steamid}"
        else:
            player["identity"] = (
                f"session:{player.get('userid', '')}:"
                f"{player.get('address', '')}:{player.get('name', '')}"
            )

    return info
