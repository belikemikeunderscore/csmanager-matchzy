"""Endpoints called by the MatchZy plugin on the game server (header-token auth)."""
import secrets

from flask import Blueprint, jsonify, request

from .. import matches, series, stats, status_service, storage

bp = Blueprint("matchzy", __name__, url_prefix="/api/matchzy")


def _authorized(server):
    header_name = server.get("event_header") or "Authorization"
    supplied = request.headers.get(header_name, "")
    expected = server.get("event_token", "")
    return bool(expected) and secrets.compare_digest(supplied, expected)


@bp.get("/match-config/<server_id>")
def match_config(server_id):
    server = storage.get_server(server_id)
    if not server:
        return jsonify(error="Unknown server"), 404
    if not _authorized(server):
        return jsonify(error="Unauthorized"), 401
    return jsonify(matches.matchzy_config(matches.get_setup(server_id)))


@bp.post("/events/<server_id>")
def events(server_id):
    server = storage.get_server(server_id)
    if not server:
        return jsonify(error="Unknown server"), 404
    if not _authorized(server):
        return jsonify(error="Unauthorized"), 401
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify(error="Expected JSON body"), 400
    entry = storage.add_event(server, payload)
    series.handle_event(server_id, payload)
    current = status_service.cached(server_id) or {}
    stats.record(server_id, payload, entry["received_at"],
                 map_name=current.get("map") if current.get("state") == "online" else None)
    return jsonify(ok=True), 200
