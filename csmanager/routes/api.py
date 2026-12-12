"""JSON endpoints read by the browser's polling."""
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

from .. import backups, matches, series, sides, stats, status_service, storage
from ..auth import login_required
from ..event_format import describe_event

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.get("/servers/status")
@login_required
def servers_status():
    """Live status of every server, or of one with ?id=<server_id>."""
    server_list = storage.list_servers()
    wanted = request.args.get("id")
    if wanted:
        server_list = [s for s in server_list if s.get("id") == wanted]
        if not server_list:
            return jsonify(error="Server not found."), 404

    statuses = status_service.get_statuses(server_list)
    states = matches.match_states()
    payload = []
    for server in server_list:
        server_id = server["id"]
        payload.append({
            "id": server_id,
            "name": server.get("name"),
            "status": statuses[server_id],
            "match": states.get(server_id, {"match_running": False}),
            "series": series.get(server_id),
            # Only for the server page (one server): it costs an RCON call.
            "sides": sides.current(server) if wanted and statuses[server_id].get("state") == "online" else None,
        })

    response = jsonify(servers=payload, generated_at=datetime.now(timezone.utc).isoformat())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/servers/<server_id>/backups")
@login_required
def server_backups(server_id):
    """Round backups of the server's current MatchZy match (newest first)."""
    server = storage.get_server(server_id)
    if not server:
        return jsonify(error="Server not found."), 404
    response = jsonify(backups.list_backups(server))
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/servers/<server_id>/stats")
@login_required
def server_stats(server_id):
    """Player stats of the server's maps: list of maps and the chosen one (?map=<key>, default newest)."""
    if not storage.get_server(server_id):
        return jsonify(error="Server not found."), 404
    response = jsonify(stats.for_server(server_id, request.args.get("map")))
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/events")
@login_required
def events():
    """MatchZy events newer than ?after=<event id>, optionally for ?server=<id>."""
    server_id = request.args.get("server") or None
    after = request.args.get("after") or None
    try:
        limit = max(1, min(int(request.args.get("limit", 50)), 100))
    except ValueError:
        limit = 50
    newer, found = storage.events_after(after, server_id=server_id, limit=limit)
    states = matches.match_states() if newer else {}
    response = jsonify(
        events=[
            {
                "id": e.get("id"),
                "server_name": e.get("server_name"),
                "received_at": e.get("received_at"),
                "info": describe_event(e.get("payload"), states.get(e.get("server_id"))),
                "payload": e.get("payload"),
            }
            for e in newer
        ],
        reset=not found,
        total=len(storage.list_events()) if server_id is None else None,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/health")
def health():
    return jsonify(status="ok")
