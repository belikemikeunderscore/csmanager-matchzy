"""JSON file storage with a process-wide lock and small repository helpers."""
import json
import os
import threading
import uuid
from datetime import datetime, timezone

from . import config

_LOCK = threading.RLock()


def read_json(path, default):
    with _LOCK:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return default


def write_json(path, data):
    with _LOCK:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


# --- Servers ---------------------------------------------------------------
def list_servers():
    return read_json(config.SERVERS_FILE, [])


def save_servers(items):
    write_json(config.SERVERS_FILE, items)


def get_server(server_id):
    return next((s for s in list_servers() if s.get("id") == server_id), None)


def upsert_server(entry):
    with _LOCK:
        items = list_servers()
        for index, item in enumerate(items):
            if item.get("id") == entry["id"]:
                items[index] = entry
                break
        else:
            items.append(entry)
        save_servers(items)


def delete_server(server_id):
    with _LOCK:
        save_servers([s for s in list_servers() if s.get("id") != server_id])


# --- Events (newest first) -----------------------------------------------
def list_events():
    return read_json(config.EVENTS_FILE, [])


def events_for_server(server_id, limit=30):
    return [e for e in list_events() if e.get("server_id") == server_id][:limit]


def events_after(after_id, server_id=None, limit=50):
    """Events newer than `after_id` (newest first), optionally for one server.

    Returns (events, found): `found` is False when `after_id` is no longer in the
    log (trimmed, or never seen); the caller then gets the newest `limit` events
    and should replace what it shows instead of adding to it.
    """
    newer, found = [], False
    for event in list_events():
        if after_id and event.get("id") == after_id:
            found = True
            break
        if server_id is None or event.get("server_id") == server_id:
            newer.append(event)
    return newer[:limit], found or not after_id


def add_event(server, payload):
    entry = {
        "id": uuid.uuid4().hex,
        "server_id": server["id"],
        "server_name": server["name"],
        "received_at": utc_now_iso(),
        "payload": payload,
    }
    with _LOCK:
        log = list_events()
        log.insert(0, entry)
        write_json(config.EVENTS_FILE, log[:config.MAX_STORED_EVENTS])
    return entry


# --- Team setups -----------------------------------------------------------
def list_team_setups():
    return read_json(config.TEAMS_FILE, {})


def save_team_setup(server_id, setup):
    with _LOCK:
        setups = list_team_setups()
        setups[server_id] = setup
        write_json(config.TEAMS_FILE, setups)


# --- Users -----------------------------------------------------------------
def list_users():
    return read_json(config.USERS_FILE, {})


def save_users(users):
    write_json(config.USERS_FILE, users)
