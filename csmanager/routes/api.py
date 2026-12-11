"""JSON endpoints read by the browser's polling."""
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

from .. import matches, series, status_service, storage
from ..auth import login_required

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
        })

    response = jsonify(servers=payload, generated_at=datetime.now(timezone.utc).isoformat())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/health")
def health():
    return jsonify(status="ok")
