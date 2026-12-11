"""Server CRUD and the admin actions on the server page (RCON, MatchZy, players).

Actions answer with JSON when the page's scripts call them (Accept: application/json)
and fall back to re-rendering the page when JavaScript is off.
"""
import re
import secrets
import uuid

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from .. import config, matches, rcon, status_service, storage
from ..auth import login_required
from ..discord import build_discord_message
from ..event_format import describe_event

bp = Blueprint("servers", __name__, url_prefix="/servers")

TABS = ("match", "controls", "console", "matchzy", "activity")

MATCHZY_ACTIONS = {
    "start": "css_start",
    "restart": "css_restart",
    "endmatch": "css_endmatch",
    "forcepause": "css_forcepause",
    "forceunpause": "css_forceunpause",
    "prac": "css_prac",
    "exitprac": "css_exitprac",
    "roundknife": "css_roundknife",
    "playout": "css_playout",
}
MAP_NAME = re.compile(r"[A-Za-z0-9_/-]{1,64}")


def render_server_page(server, notice=None, tab="match"):
    """Render the server page. `notice` is the result of the last action, shown in `tab`."""
    setup = matches.get_setup(server["id"])
    recent = [
        {**event, "info": describe_event(event.get("payload"))}
        for event in storage.events_for_server(server["id"], limit=100)
    ]
    return render_template(
        "server_detail.html",
        server=server,
        recent=recent,
        team_setup=setup,
        map_pool=config.MAP_POOL,
        map_labels=config.MAP_LABELS,
        manual_maps=config.MANUAL_MAPS,
        discord_message=build_discord_message(server, setup["names"]),
        match=matches.match_states().get(server["id"]) or {"match_running": False, **setup["names"]},
        notice=notice,
        active_tab=tab if tab in TABS or tab == "live" else "match",
    )


def wants_json():
    return request.accept_mimetypes.best == "application/json"


def respond(server, *, tab, command=None, output=None, error=None):
    """Answer an action: JSON for the page's scripts, a full page without JavaScript."""
    notice = {"ok": error is None, "command": command, "output": output, "error": error}
    if wants_json():
        return jsonify(notice), (200 if error is None else 400)
    return render_server_page(server, notice=notice, tab=tab)


def _send(server, command, *, tab, timeout=config.ACTION_RCON_TIMEOUT):
    """Run an RCON command and answer with its output or error."""
    try:
        output = rcon.run_rcon(server, command, timeout=timeout)
    except rcon.RconError as exc:
        return respond(server, tab=tab, command=command, error=str(exc))
    return respond(server, tab=tab, command=command, output=output)


def _missing_server():
    if wants_json():
        return jsonify(ok=False, error="This server no longer exists."), 404
    flash("Server not found.", "error")
    return redirect(url_for("main.dashboard"))


def _port(value, default):
    try:
        return int(value or default)
    except ValueError:
        return 0


@bp.route("/new", methods=["GET", "POST"])
@bp.route("/<server_id>/edit", methods=["GET", "POST"])
@login_required
def form(server_id=None):
    current = storage.get_server(server_id) if server_id else None
    if server_id and not current:
        return _missing_server()
    if request.method == "GET":
        return render_template("server_form.html", server=current, is_edit=bool(current))

    f = request.form
    name, host = f.get("name", "").strip(), f.get("host", "").strip()
    port, rcon_port = _port(f.get("port"), 27015), _port(f.get("rcon_port"), 27015)
    if not name or not host or not (1 <= port <= 65535) or not (1 <= rcon_port <= 65535):
        flash("Enter a name, an address, and ports between 1 and 65535.", "error")
        return render_template("server_form.html", server=current, is_edit=bool(current), form=f)

    previous = current or {}
    entry = {
        "id": previous.get("id") or uuid.uuid4().hex,
        "name": name, "host": host, "port": port, "rcon_port": rcon_port,
        "region": f.get("region", "").strip(),
        "notes": f.get("notes", "").strip(),
        "rcon_password": f.get("rcon_password", "") or previous.get("rcon_password", ""),
        "event_header": f.get("event_header", "Authorization").strip() or "Authorization",
        "event_token": f.get("event_token", "") or previous.get("event_token") or secrets.token_urlsafe(32),
        "created_at": previous.get("created_at") or storage.utc_now_iso(),
    }
    storage.upsert_server(entry)
    status_service.forget(entry["id"])
    flash("Server saved." if current else "Server added. Copy its MatchZy settings from the MatchZy setup tab.", "success")
    return redirect(url_for("servers.detail", server_id=entry["id"]))


@bp.get("/<server_id>")
@login_required
def detail(server_id):
    server = storage.get_server(server_id)
    if not server:
        return _missing_server()
    return render_server_page(server, tab=request.args.get("tab", "match"))


@bp.post("/<server_id>/delete")
@login_required
def delete(server_id):
    storage.delete_server(server_id)
    status_service.forget(server_id)
    flash("Server deleted.", "success")
    return redirect(url_for("main.dashboard"))


@bp.post("/<server_id>/rcon")
@login_required
def rcon_console(server_id):
    server = storage.get_server(server_id)
    if not server:
        return _missing_server()
    command = request.form.get("command", "").strip()
    if not command or len(command) > 500:
        return respond(server, tab="console", command=command, error="Enter a command of up to 500 characters.")
    return _send(server, command, tab="console", timeout=10)


@bp.post("/<server_id>/teams")
@login_required
def team_manager(server_id):
    server = storage.get_server(server_id)
    if not server:
        return _missing_server()

    names = {
        "team1": matches.clean_team_name(request.form.get("team1_name"), config.DEFAULT_TEAM_NAMES["team1"]),
        "team2": matches.clean_team_name(request.form.get("team2_name"), config.DEFAULT_TEAM_NAMES["team2"]),
    }
    map_order = request.form.getlist("map_order")
    if not matches.is_valid_map_order(map_order):
        return respond(server, tab="match", error="Use each of the seven maps exactly once in the veto pool.")

    try:
        num_maps = int(request.form.get("num_maps", "3"))
    except ValueError:
        num_maps = 0
    if num_maps not in matches.VALID_SERIES:
        return respond(server, tab="match", error="Choose BO1, BO3 or BO5.")

    veto_first = request.form.get("veto_first", "team1")
    if veto_first not in matches.VALID_VETO_FIRST:
        veto_first = "team1"

    storage.save_team_setup(server_id, {
        "names": names, "map_order": map_order, "num_maps": num_maps, "veto_first": veto_first,
    })

    if request.form.get("apply") != "1":
        return respond(server, tab="match", output="Setup saved. The Discord announcement now uses these team names.")

    if not server.get("rcon_password"):
        return respond(server, tab="match", error="Setup saved, but not loaded: add the RCON password in Edit server first.")

    # MatchZy fetches this authenticated JSON config from the panel itself.
    public_base = request.url_root.rstrip("/")
    if any(ch in public_base for ch in '";\r\n'):
        return respond(server, tab="match", error="Setup saved, but not loaded: the panel address contains characters MatchZy cannot use.")
    config_url = f"{public_base}{url_for('matchzy.match_config', server_id=server_id)}"
    header_name = server.get("event_header") or "Authorization"
    header_token = server.get("event_token") or ""
    if not header_token or any(ch in header_name + header_token for ch in '";\r\n'):
        return respond(server, tab="match", error="Setup saved, but not loaded: the MatchZy header or secret is missing or invalid. Fix it in Edit server.")

    command = f'matchzy_loadmatch_url "{config_url}" "{header_name}" "{header_token}"'
    try:
        output = rcon.run_rcon(server, command, timeout=20)
    except rcon.RconError as exc:
        return respond(server, tab="match", command="matchzy_loadmatch_url", error=f"Setup saved, but MatchZy could not load it: {exc}")
    return respond(
        server, tab="match", command="matchzy_loadmatch_url",
        output=(f"Loaded into MatchZy: {names['team1']} vs {names['team2']}, BO{num_maps}, "
                f"{names[veto_first]} starts the veto.\n\n{output}"),
    )


@bp.post("/<server_id>/matchzy")
@login_required
def matchzy_action(server_id):
    server = storage.get_server(server_id)
    if not server:
        return _missing_server()

    action = request.form.get("action", "")
    command = MATCHZY_ACTIONS.get(action)

    if action == "backups":
        command = "matchzy_listbackups"
    elif action == "restore":
        round_value = request.form.get("round", "").strip()
        if not round_value.isdigit() or int(round_value) > 999:
            return respond(server, tab="controls", error="Enter a round number from 0 to 999.")
        command = f"css_restore {int(round_value)}"
    elif action == "map":
        map_name = request.form.get("map", "").strip()
        if not MAP_NAME.fullmatch(map_name) or ".." in map_name:
            return respond(server, tab="controls", error="Choose a map from the list.")
        command = f'css_map "{map_name}"'

    if not command:
        return respond(server, tab="controls", error="Unknown MatchZy action.")

    status_service.forget(server_id)
    return _send(server, command, tab="controls")


@bp.post("/<server_id>/players/<int:userid>/action")
@login_required
def player_action(server_id, userid):
    server = storage.get_server(server_id)
    if not server:
        return _missing_server()

    action = request.form.get("action", "")
    try:
        if action == "kick":
            command = f'kickid {userid} "Removed by admin panel"'
            output = rcon.run_rcon(server, command)
        elif action == "ban":
            try:
                minutes = int(request.form.get("minutes", "0"))
            except ValueError:
                return respond(server, tab="live", error="The ban length must be a number of minutes.")
            if not 0 <= minutes <= 525600:
                return respond(server, tab="live", error="The ban length must be between 0 and 525600 minutes.")
            command = f"banid {minutes} {userid}"
            output = rcon.run_rcon(server, command)
            rcon.run_rcon(server, f'kickid {userid} "Banned by admin panel"')
            rcon.run_rcon(server, "writeid")
            output = f"Banned user {userid} ({'permanently' if minutes == 0 else f'{minutes} minutes'}).\n{output}"
        else:
            return respond(server, tab="live", error="Unknown player action.")
    except rcon.RconError as exc:
        return respond(server, tab="live", command=action, error=str(exc))

    # The next poll then shows the player list without the removed player.
    status_service.forget(server_id)
    return respond(server, tab="live", command=command, output=output)
