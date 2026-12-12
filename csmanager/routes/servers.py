"""Server CRUD and the admin actions on the server page (RCON, MatchZy, players).

Actions answer with JSON when the page's scripts call them (Accept: application/json)
and fall back to re-rendering the page when JavaScript is off.
"""
import re
import secrets
import uuid

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from .. import backups, config, matches, rcon, series, status_service, storage
from ..auth import login_required
from ..discord import build_discord_message
from ..event_format import describe_event

bp = Blueprint("servers", __name__, url_prefix="/servers")

TABS = ("match", "stats", "controls", "console", "matchzy", "activity")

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
    match = matches.match_states().get(server["id"]) or {"match_running": False, **setup["names"]}
    recent = [
        {**event, "info": describe_event(event.get("payload"), match)}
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
        series=series.get(server["id"]),
        backups=backups.list_backups(server),
        match=match,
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
        "backup_dir": f.get("backup_dir", "").strip(),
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


def _setup_from_form():
    """Read the Match tab form. Returns (setup, error)."""
    names = {
        "team1": matches.clean_team_name(request.form.get("team1_name"), config.DEFAULT_TEAM_NAMES["team1"]),
        "team2": matches.clean_team_name(request.form.get("team2_name"), config.DEFAULT_TEAM_NAMES["team2"]),
    }
    try:
        num_maps = int(request.form.get("num_maps", "3"))
    except ValueError:
        num_maps = 0
    # Without JavaScript all five map fields are sent: the first num_maps count.
    maps = [m.strip() for m in request.form.getlist("maps")][:max(num_maps, 0)]
    error = matches.validate_maps(maps, num_maps)
    if not error and names["team1"].casefold() == names["team2"].casefold():
        error = "The two teams need different names."
    return {"names": names, "num_maps": num_maps, "maps": maps}, error


@bp.post("/<server_id>/teams")
@login_required
def team_manager(server_id):
    """Save the Match tab (teams, format, maps) and optionally start the series."""
    server = storage.get_server(server_id)
    if not server:
        return _missing_server()

    setup, error = _setup_from_form()
    if error:
        return respond(server, tab="match", error=error)
    storage.save_team_setup(server_id, setup)

    if request.form.get("start") != "1":
        return respond(server, tab="match", output="Setup saved. The Discord announcement now uses these team names.")
    if series.is_active(server_id):
        return respond(server, tab="match", error="Setup saved, but a series is already running on this server. End it first.")
    if not server.get("rcon_password"):
        return respond(server, tab="match", error="Setup saved, but the series can't start: add the RCON password in Edit server first.")

    series.start(server, setup["names"]["team1"], setup["names"]["team2"], setup["maps"])
    labels = ", ".join(config.MAP_LABELS.get(m, m) for m in setup["maps"])
    return respond(server, tab="match", output=f"Series started: {labels}. The panel is loading map 1 and will set the team names.")


@bp.post("/<server_id>/series/<action>")
@login_required
def series_action(server_id, action):
    """Admin overrides for the running series."""
    server = storage.get_server(server_id)
    if not server:
        return _missing_server()
    if action == "result":
        winner = request.form.get("winner")
        if winner not in ("team1", "team2"):
            return respond(server, tab="match", error="Choose which team won the map.")
        ok, error = series.set_result(server_id, winner)
        message = "Result saved."
    elif action == "reload":
        ok, error = series.reload_map(server_id)
        message = "Reloading the current map. Team names are set again once it loads."
    elif action == "cancel":
        ok, error = series.cancel(server_id)
        message = "Series ended."
    elif action == "dismiss":
        series.forget(server_id)
        ok, error, message = True, None, "Ready for a new series."
    else:
        return respond(server, tab="match", error="Unknown series action.")
    return respond(server, tab="match", output=message if ok else None, error=None if ok else error)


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
    elif action == "roundwin":
        # By team (team1/team2): the plugin finds the side that team is on now,
        # so the button keeps working after the halftime side swap.
        team = request.form.get("team")
        side = request.form.get("side", "")
        if team in ("team1", "team2"):
            state = matches.match_states().get(server_id) or {}
            name = "".join(ch for ch in str(state.get(team) or "") if ch not in '";\r\n').strip()
            if not name:
                return respond(server, tab="live", error="This team has no name on the server yet. Set the team names first.")
            target = f'"{name}"'
        elif side in ("ct", "t"):
            target = side
        else:
            return respond(server, tab="live", error="Choose a team.")
        command = config.ROUND_WIN_COMMAND.format(side=target)
        try:
            output = rcon.run_rcon(server, command)
        except rcon.RconError as exc:
            return respond(server, tab="controls", command=command, error=str(exc))
        if "unknown command" in output.lower():
            return respond(server, tab="live", command=command,
                           error="The server doesn't know css_roundwin: install the RoundWin plugin (see plugins/RoundWin/README.md).")
        if "Usage: css_roundwin ct|t" in output and '"' in target:
            return respond(server, tab="live", command=command,
                           error="The RoundWin plugin on the server is too old to pick a team by name: install version 2.1 or newer.")
        if "[RoundWin]" in output and "Round ended" not in output:
            return respond(server, tab="live", command=command, error=output.strip())
        return respond(server, tab="live", command=command, output=output)
    elif action == "map":
        map_name = request.form.get("map", "").strip()
        if not MAP_NAME.fullmatch(map_name) or ".." in map_name:
            return respond(server, tab="controls", error="Choose a map from the list.")
        command = config.MAP_COMMAND.format(map=map_name)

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
