"""Server CRUD and the admin actions on the server page (RCON, MatchZy, players)."""
import re
import secrets
import uuid

from flask import Blueprint, flash, redirect, render_template, request, url_for

from .. import config, matches, rcon, status_service, storage
from ..auth import login_required
from ..discord import build_discord_message

bp = Blueprint("servers", __name__, url_prefix="/servers")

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


def render_server_page(server, **extra):
    setup = matches.get_setup(server["id"])
    context = {
        "server": server,
        "recent": storage.events_for_server(server["id"]),
        "team_setup": setup,
        "map_pool": config.MAP_POOL,
        "map_labels": config.MAP_LABELS,
        "manual_maps": config.MANUAL_MAPS,
        "discord_message": build_discord_message(server, setup["names"]),
        "event_name": matches.event_name,
    }
    context.update(extra)
    return render_template("server_detail.html", **context)


def _send(server, command, timeout=config.ACTION_RCON_TIMEOUT, success=None):
    """Run an RCON command and render the page with its output or error."""
    try:
        output = rcon.run_rcon(server, command, timeout=timeout)
    except rcon.RconError as exc:
        return render_server_page(server, rcon_error=str(exc))
    return render_server_page(server, rcon_output=success(output) if success else output, rcon_command=command)


def _load_server_or_redirect(server_id):
    server = storage.get_server(server_id)
    if not server:
        flash("Server not found.", "error")
    return server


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
        flash("Server not found.", "error")
        return redirect(url_for("main.dashboard"))
    if request.method == "GET":
        return render_template("server_form.html", server=current, is_edit=bool(current))

    f = request.form
    name, host = f.get("name", "").strip(), f.get("host", "").strip()
    port, rcon_port = _port(f.get("port"), 27015), _port(f.get("rcon_port"), 27015)
    if not name or not host or not (1 <= port <= 65535) or not (1 <= rcon_port <= 65535):
        flash("Enter a name, host, and valid ports.", "error")
        return render_template("server_form.html", server=current, is_edit=bool(current))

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
    flash("Server saved. MatchZy webhook settings are ready below.", "success")
    return redirect(url_for("servers.detail", server_id=entry["id"]))


@bp.get("/<server_id>")
@login_required
def detail(server_id):
    server = _load_server_or_redirect(server_id)
    if not server:
        return redirect(url_for("main.dashboard"))
    return render_server_page(server)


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
    server = _load_server_or_redirect(server_id)
    if not server:
        return redirect(url_for("main.dashboard"))
    command = request.form.get("command", "").strip()
    if not command or len(command) > 500:
        return render_server_page(server, rcon_error="Enter a command (maximum 500 characters).", rcon_command=command)
    try:
        output = rcon.run_rcon(server, command, timeout=10)
    except rcon.RconError as exc:
        return render_server_page(server, rcon_error=str(exc), rcon_command=command)
    return render_server_page(server, rcon_output=output, rcon_command=command)


@bp.post("/<server_id>/teams")
@login_required
def team_manager(server_id):
    server = _load_server_or_redirect(server_id)
    if not server:
        return redirect(url_for("main.dashboard"))

    names = {
        "team1": matches.clean_team_name(request.form.get("team1_name"), config.DEFAULT_TEAM_NAMES["team1"]),
        "team2": matches.clean_team_name(request.form.get("team2_name"), config.DEFAULT_TEAM_NAMES["team2"]),
    }
    map_order = request.form.getlist("map_order")
    if not matches.is_valid_map_order(map_order):
        return render_server_page(server, rcon_error="Choose each of the seven maps exactly once, in your preferred veto-pool order.")

    try:
        num_maps = int(request.form.get("num_maps", "3"))
    except ValueError:
        num_maps = 0
    if num_maps not in matches.VALID_SERIES:
        return render_server_page(server, rcon_error="Series format must be BO1, BO3 or BO5.")

    veto_first = request.form.get("veto_first", "team1")
    if veto_first not in matches.VALID_VETO_FIRST:
        veto_first = "team1"

    storage.save_team_setup(server_id, {
        "names": names, "map_order": map_order, "num_maps": num_maps, "veto_first": veto_first,
    })

    if request.form.get("apply") != "1":
        return render_server_page(server, rcon_output="Pre-match setup saved for this server.", rcon_command="Save pre-match setup")

    if not server.get("rcon_password"):
        return render_server_page(server, rcon_error="Add the server RCON password before loading the MatchZy setup.")

    # MatchZy fetches this authenticated JSON config from the panel itself.
    public_base = request.url_root.rstrip("/")
    if any(ch in public_base for ch in '";\r\n'):
        return render_server_page(server, rcon_error="The panel URL contains characters that cannot be used in the MatchZy load command. Check the panel hostname.")
    config_url = f"{public_base}{url_for('matchzy.match_config', server_id=server_id)}"
    header_name = server.get("event_header") or "Authorization"
    header_token = server.get("event_token") or ""
    if not header_token or any(ch in header_name + header_token for ch in '";\r\n'):
        return render_server_page(server, rcon_error="The MatchZy webhook header/token is missing or invalid. Edit the server settings first.")

    command = f'matchzy_loadmatch_url "{config_url}" "{header_name}" "{header_token}"'
    try:
        output = rcon.run_rcon(server, command, timeout=20)
    except rcon.RconError as exc:
        return render_server_page(server, rcon_error=f"Could not load MatchZy setup: {exc}")
    return render_server_page(
        server,
        rcon_output=(f"Sent MatchZy pre-match setup.\nMap pool order: {' → '.join(map_order)}\n"
                     f"Series: BO{num_maps}\nVeto starts with: {names[veto_first]}\n\n{output}"),
        rcon_command=command,
    )


@bp.post("/<server_id>/matchzy")
@login_required
def matchzy_action(server_id):
    server = _load_server_or_redirect(server_id)
    if not server:
        return redirect(url_for("main.dashboard"))

    action = request.form.get("action", "")
    command = MATCHZY_ACTIONS.get(action)

    if action == "backups":
        command = "matchzy_listbackups"
    elif action == "restore":
        round_value = request.form.get("round", "").strip()
        if not round_value.isdigit() or int(round_value) > 999:
            return render_server_page(server, rcon_error="Enter a valid round number (0–999).")
        command = f"css_restore {int(round_value)}"
    elif action == "map":
        map_name = request.form.get("map", "").strip()
        if not MAP_NAME.fullmatch(map_name) or ".." in map_name:
            return render_server_page(server, rcon_error="Invalid map name.")
        command = f'css_map "{map_name}"'

    if not command:
        return render_server_page(server, rcon_error="Unknown MatchZy action.")

    status_service.forget(server_id)
    return _send(server, command, success=lambda output: output or f"Sent: {command}")


@bp.post("/<server_id>/players/<int:userid>/action")
@login_required
def player_action(server_id, userid):
    server = _load_server_or_redirect(server_id)
    if not server:
        return redirect(url_for("main.dashboard"))

    action = request.form.get("action", "")
    try:
        if action == "kick":
            output = rcon.run_rcon(server, f'kickid {userid} "Removed by admin panel"')
        elif action == "ban":
            try:
                minutes = int(request.form.get("minutes", "0"))
            except ValueError:
                return render_server_page(server, rcon_error="Invalid ban duration.")
            if not 0 <= minutes <= 525600:
                return render_server_page(server, rcon_error="Ban duration must be between 0 and 525600 minutes.")
            output = rcon.run_rcon(server, f"banid {minutes} {userid}")
            rcon.run_rcon(server, f'kickid {userid} "Banned by admin panel"')
            rcon.run_rcon(server, "writeid")
            output = output or f"Ban issued for userid {userid} ({minutes} minutes; 0 = permanent)."
        else:
            return render_server_page(server, rcon_error="Unknown player action.")
    except rcon.RconError as exc:
        return render_server_page(server, rcon_error=str(exc))

    # The next poll then shows the player list without the removed player.
    status_service.forget(server_id)
    return render_server_page(server, rcon_output=output or "Player action sent.", rcon_command=action)
