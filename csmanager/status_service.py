"""Live server status with a short cache and at most one RCON query in flight per server.

Every browser tab polls every 2 s. Without this layer each poll would open a new
RCON connection per server, and a slow server would let requests pile up. Here:

* a status younger than STATUS_CACHE_TTL is returned as is;
* if a query for a server is already running, callers reuse it (no new query);
* all servers are queried in parallel on a shared thread pool;
* a request waits at most STATUS_REQUEST_DEADLINE; a server that is slower keeps
  its previous status, marked ``stale``, and its query finishes in the background.
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait

from . import config, rcon, storage
from .status_parser import parse_server_status

_executor = ThreadPoolExecutor(max_workers=config.STATUS_MAX_WORKERS, thread_name_prefix="status")
_lock = threading.Lock()
_cache = {}      # server_id -> status dict
_inflight = {}   # server_id -> Future


def _query(server):
    checked_at = storage.utc_now_iso()
    if not server.get("rcon_password"):
        return {"state": "unconfigured", "error": "No RCON password set.", "checked_at": checked_at}
    try:
        output = rcon.run_rcon(server, "status", timeout=config.STATUS_RCON_TIMEOUT)
    except rcon.RconError as exc:
        return {"state": "offline", "error": str(exc) or exc.__class__.__name__, "checked_at": checked_at}
    return {"state": "online", "error": None, "checked_at": checked_at, **parse_server_status(output)}


def _query_and_store(server):
    """Runs on a worker thread. The cache is written before the future completes,
    so a caller returning from wait() always sees the new value."""
    server_id = server["id"]
    try:
        result = _query(server)
    except Exception as exc:  # never let a bug in one query break the others
        result = {"state": "offline", "error": f"Status query failed: {exc}", "checked_at": storage.utc_now_iso()}
    result["_monotonic"] = time.monotonic()
    with _lock:
        _cache[server_id] = result
        _inflight.pop(server_id, None)


def _future_for(server):
    """Return a running or new query for this server, or None if the cache is fresh."""
    server_id = server["id"]
    with _lock:
        cached = _cache.get(server_id)
        if cached and time.monotonic() - cached["_monotonic"] < config.STATUS_CACHE_TTL:
            return None
        future = _inflight.get(server_id)
        if future is None:
            future = _executor.submit(_query_and_store, dict(server))
            _inflight[server_id] = future
        return future


def _public(status):
    return {k: v for k, v in status.items() if not k.startswith("_")}


def get_statuses(server_list):
    """Status per server id for the given servers, querying only what is out of date."""
    futures = [f for f in (_future_for(s) for s in server_list) if f is not None]
    if futures:
        wait(futures, timeout=config.STATUS_REQUEST_DEADLINE)

    results = {}
    with _lock:
        for server in server_list:
            server_id = server["id"]
            cached = _cache.get(server_id)
            pending = server_id in _inflight
            if cached:
                results[server_id] = {**_public(cached), "stale": pending}
            else:
                results[server_id] = {"state": "pending", "error": None, "checked_at": None, "stale": pending}
    return results


def cached(server_id):
    """The last known status of a server, without querying it (None if never checked)."""
    with _lock:
        status = _cache.get(server_id)
        return _public(status) if status else None


def forget(server_id):
    """Drop the cached status, e.g. after a server is edited or a player is kicked."""
    with _lock:
        _cache.pop(server_id, None)
