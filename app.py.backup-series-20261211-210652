import os, json, secrets, socket, struct, threading, uuid, re
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
DATA = BASE / "data"
DATA.mkdir(exist_ok=True)
SERVERS_FILE = DATA / "servers.json"
EVENTS_FILE = DATA / "events.json"
USERS_FILE = DATA / "users.json"
LOCK = threading.RLock()

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

def read_json(path, default):
    with LOCK:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return default

def write_json(path, data):
    with LOCK:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)

def servers(): return read_json(SERVERS_FILE, [])
def save_servers(items): write_json(SERVERS_FILE, items)
def events(): return read_json(EVENTS_FILE, [])
def save_events(items): write_json(EVENTS_FILE, items)

TEAMS_FILE = DATA / "teams.json"

def team_setups():
    return read_json(TEAMS_FILE, {})

def save_team_setups(items):
    write_json(TEAMS_FILE, items)


# Default seven-map CS2 veto pool used by the pre-match setup.
MAP_POOL = [
    "de_dust2", "de_mirage", "de_inferno", "de_nuke",
    "de_ancient", "de_anubis", "de_overpass",
]
MAP_LABELS = {
    "de_dust2": "Dust II", "de_mirage": "Mirage",
    "de_inferno": "Inferno", "de_nuke": "Nuke",
    "de_ancient": "Ancient", "de_anubis": "Anubis",
    "de_overpass": "Overpass",
}

def init_admin():
    users = read_json(USERS_FILE, {})
    if not users:
        username = os.environ.get("ADMIN_USERNAME", "admin")
        password = os.environ.get("ADMIN_PASSWORD")
        if not password:
            password = secrets.token_urlsafe(16)
            print("\\n" + "="*58 + "\\nFIRST-RUN ADMIN CREDENTIALS\\nUsername: " + username +
                  "\\nPassword: " + password + "\\nSet ADMIN_PASSWORD to choose your own.\\n" + "="*58 + "\\n")
        users[username] = generate_password_hash(password)
        write_json(USERS_FILE, users)

init_admin()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user"): return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped

@app.after_request
def headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response

@app.get("/login")
def login():
    if session.get("user"): return redirect(url_for("dashboard"))
    return render_template("login.html")

@app.post("/login")
def login_post():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    user = read_json(USERS_FILE, {}).get(username)
    if user and check_password_hash(user, password):
        session.clear()
        session["user"] = username
        return redirect(request.args.get("next") or url_for("dashboard"))
    flash("Invalid username or password.", "error")
    return redirect(url_for("login"))

@app.post("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.get("/")
@login_required
def dashboard():
    items = servers()
    all_events = events()
    setups = team_setups()
    latest_state = {}
    latest_team_names = {}

    # events.json is newest-first; retain the newest state event per server.
    for event in all_events:
        server_id = event.get("server_id")
        payload = event.get("payload") or {}
        if not isinstance(payload, dict):
            continue
        event_name = payload.get("event", payload.get("event_name", ""))
        if server_id and server_id not in latest_state and event_name in ("going_live", "series_end"):
            latest_state[server_id] = event_name
        if server_id and server_id not in latest_team_names:
            team1 = payload.get("team1") or {}
            team2 = payload.get("team2") or {}
            if isinstance(team1, dict) and isinstance(team2, dict) and (team1.get("name") or team2.get("name")):
                latest_team_names[server_id] = (team1.get("name"), team2.get("name"))

    dashboard_servers = []
    for original in items:
        server = dict(original)
        setup = setups.get(server.get("id"), {})
        names = setup.get("names", {}) if isinstance(setup, dict) else {}
        names = names if isinstance(names, dict) else {}
        event_names = latest_team_names.get(server.get("id"), (None, None))
        server["match_running"] = latest_state.get(server.get("id")) == "going_live"
        server["match_team1"] = event_names[0] or names.get("team1") or names.get("ct") or "Team 1"
        server["match_team2"] = event_names[1] or names.get("team2") or names.get("t") or "Team 2"
        dashboard_servers.append(server)

    recent = all_events[:12]
    return render_template("dashboard.html", servers=dashboard_servers, recent=recent, total_events=len(all_events))

@app.route("/servers/new", methods=["GET", "POST"])
@app.route("/servers/<server_id>/edit", methods=["GET", "POST"])
@login_required
def server_form(server_id=None):
    items = servers()
    current = next((s for s in items if s["id"] == server_id), None) if server_id else None
    if server_id and not current:
        flash("Server not found.", "error"); return redirect(url_for("dashboard"))
    if request.method == "POST":
        f = request.form
        name, host = f.get("name","").strip(), f.get("host","").strip()
        try: port = int(f.get("port","27015"))
        except ValueError: port = 0
        try: rcon_port = int(f.get("rcon_port","27015"))
        except ValueError: rcon_port = 0
        if not name or not host or not (1 <= port <= 65535) or not (1 <= rcon_port <= 65535):
            flash("Enter a name, host, and valid ports.", "error")
            return render_template("server_form.html", server=current, is_edit=bool(current))
        entry = {
            "id": current["id"] if current else uuid.uuid4().hex,
            "name": name, "host": host, "port": port, "rcon_port": rcon_port,
            "region": f.get("region","").strip(),
            "notes": f.get("notes","").strip(),
            "rcon_password": f.get("rcon_password","") or (current or {}).get("rcon_password",""),
            "event_header": f.get("event_header","Authorization").strip() or "Authorization",
            "event_token": f.get("event_token","") or (current or {}).get("event_token") or secrets.token_urlsafe(32),
            "created_at": (current or {}).get("created_at") or datetime.now(timezone.utc).isoformat(),
        }
        if current:
            items[items.index(current)] = entry
        else: items.append(entry)
        save_servers(items)
        flash("Server saved. MatchZy webhook settings are ready below.", "success")
        return redirect(url_for("server_detail", server_id=entry["id"]))
    return render_template("server_form.html", server=current, is_edit=bool(current))

@app.get("/servers/<server_id>")
@login_required
def server_detail(server_id):
    server = next((s for s in servers() if s["id"] == server_id), None)
    if not server: return redirect(url_for("dashboard"))
    return render_server_page(server)

@app.post("/servers/<server_id>/delete")
@login_required
def server_delete(server_id):
    items = servers()
    save_servers([s for s in items if s["id"] != server_id])
    flash("Server deleted.", "success")
    return redirect(url_for("dashboard"))

def rcon_command(host, port, password, command, timeout=10):
    def packet(pid, ptype, body):
        data = struct.pack("<ii", pid, ptype) + body.encode("utf-8") + b"\x00\x00"
        return struct.pack("<i", len(data)) + data

    def receive(sock):
        def read_exact(n):
            data = b""
            while len(data) < n:
                chunk = sock.recv(n - len(data))
                if not chunk:
                    raise RuntimeError("RCON connection closed unexpectedly.")
                data += chunk
            return data

        size = struct.unpack("<i", read_exact(4))[0]
        if size < 10 or size > 65536:
            raise RuntimeError(f"Invalid RCON packet size: {size}")
        data = read_exact(size)
        pid, ptype = struct.unpack("<ii", data[:8])
        return pid, ptype, data[8:-2].decode("utf-8", errors="replace")

    with socket.create_connection((host, int(port)), timeout=timeout) as sock:
        sock.settimeout(timeout)

        sock.sendall(packet(1, 3, password))
        while True:
            auth_id, auth_type, _ = receive(sock)
            if auth_id == -1:
                raise RuntimeError("RCON authentication failed.")
            if auth_id == 1 and auth_type == 2:
                break

        # Send command, followed by an empty command as an end-of-response marker.
        sock.sendall(packet(2, 2, command))
        sock.sendall(packet(3, 2, ""))

        output = []
        total_size = 0

        while True:
            response_id, response_type, body = receive(sock)

            if response_id == 3:
                break

            if response_id == 2:
                output.append(body)
                total_size += len(body)
                if total_size > 1_000_000:
                    raise RuntimeError("RCON output exceeded 1 MB.")

        return "".join(output) or "(Command sent; server returned no output.)"


@app.post("/servers/<server_id>/rcon")
@login_required
def rcon(server_id):
    server = next((s for s in servers() if s["id"] == server_id), None)
    if not server:
        return jsonify(error="Server not found."), 404

    command = request.form.get("command", "").strip()
    output = None
    error = None

    if not command or len(command) > 500:
        error = "Enter a command (maximum 500 characters)."
    elif not server.get("rcon_password"):
        error = "Add an RCON password in server settings first."
    else:
        try:
            output = rcon_command(
                server["host"], server["rcon_port"],
                server["rcon_password"], command
            )
        except (OSError, RuntimeError) as exc:
            error = str(exc)

    recent = [e for e in events() if e.get("server_id") == server_id][:30]

    return render_server_page(
        server, rcon_output=output, rcon_error=error, rcon_command=command
    )


def parse_server_status(output):
    info = {
        "hostname": "Unknown",
        "map": "Unknown",
        "humans": 0,
        "bots": 0,
        "players": []
    }

    for line in output.splitlines():
        m = re.search(r'hostname\s*:\s*(.+)', line, re.I)
        if m:
            info["hostname"] = m.group(1).strip()

        m = re.search(r'\bmap\s*:\s*(\S+)', line, re.I)
        if m:
            info["map"] = m.group(1).strip()

        # CS2 map can also be found in the loaded spawngroup.
        if info["map"] == "Unknown":
            m = re.search(r'\b(de_[A-Za-z0-9_]+)\s*\|\s*main lump', line, re.I)
            if m:
                info["map"] = m.group(1)

        m = re.search(
            r'players\s*:\s*(\d+)\s+humans?,\s*(\d+)\s+bots?',
            line, re.I
        )
        if m:
            info["humans"] = int(m.group(1))
            info["bots"] = int(m.group(2))

        # Source-style status format: # userid "name" steamid
        m = re.match(
            r'^\s*#\s*(\d+)\s+(?:(\d+)\s+)?["\']([^"\']+)["\']\s+(\S+)',
            line
        )
        if m:
            info["players"].append({
                "userid": int(m.group(1)),
                "name": m.group(3),
                "steamid": m.group(4)
            })
            continue

        # CS2 format: userid time ping loss state rate address 'name' #end
        m = re.match(
            r"^\s*(\d+)\s+(\S+)\s+(\d+)\s+(\d+)\s+"
            r"(\S+)\s+(\d+)\s+(\S+)\s+'([^']+)'\s*(?:#.*)?$",
            line
        )
        if m:
            info["players"].append({
                "userid": int(m.group(1)),
                "name": m.group(8),
                "steamid": "",
                "address": m.group(7),
                "state": m.group(5)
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

def render_server_page(server, **extra):
    setups = team_setups()
    context = {
        "server": server,
        "recent": [e for e in events() if e.get("server_id") == server["id"]][:30],
        "team_setup": setups.get(server["id"], {
            "names": {"team1": "Team Alpha", "team2": "Team Bravo"},
            "map_order": MAP_POOL[:], "num_maps": 3, "veto_first": "team1"
        }),
        "map_pool": MAP_POOL,
        "map_labels": MAP_LABELS,
    }
    context.update(extra)
    return render_template("server_detail.html", **context)


@app.post("/servers/<server_id>/refresh")
@login_required
def server_refresh(server_id):
    server = next((s for s in servers() if s["id"] == server_id), None)
    if not server:
        return redirect(url_for("dashboard"))

    try:
        output = rcon_command(
            server["host"], server["rcon_port"],
            server["rcon_password"], "status", timeout=12
        )
        return render_server_page(
            server,
            live_status=parse_server_status(output),
            rcon_output=output,
            rcon_command="status"
        )
    except (OSError, RuntimeError) as exc:
        return render_server_page(server, rcon_error=str(exc))


@app.post("/servers/<server_id>/teams")
@login_required
def team_manager(server_id):
    server = next((s for s in servers() if s["id"] == server_id), None)
    if not server:
        return redirect(url_for("dashboard"))

    def clean_team_name(value, fallback):
        value = str(value or "").strip()
        value = "".join(ch for ch in value if ch.isalnum() or ch in " _.-")
        return " ".join(value.split())[:32] or fallback

    names = {
        "team1": clean_team_name(request.form.get("team1_name"), "Team Alpha"),
        "team2": clean_team_name(request.form.get("team2_name"), "Team Bravo"),
    }
    map_order = request.form.getlist("map_order")
    if len(map_order) != 7 or len(set(map_order)) != 7 or set(map_order) != set(MAP_POOL):
        return render_server_page(server, rcon_error="Choose each of the seven maps exactly once, in your preferred veto-pool order.")

    try:
        num_maps = int(request.form.get("num_maps", "3"))
    except ValueError:
        num_maps = 0
    if num_maps not in (1, 3, 5):
        return render_server_page(server, rcon_error="Series format must be BO1, BO3 or BO5.")

    veto_first = request.form.get("veto_first", "team1")
    if veto_first not in ("team1", "team2"):
        veto_first = "team1"

    setups = team_setups()
    setups[server_id] = {
        "names": names,
        "map_order": map_order,
        "num_maps": num_maps,
        "veto_first": veto_first,
    }
    save_team_setups(setups)

    if request.form.get("apply") != "1":
        return render_server_page(server, rcon_output="Pre-match setup saved for this server.", rcon_command="Save pre-match setup")

    if not server.get("rcon_password"):
        return render_server_page(server, rcon_error="Add the server RCON password before loading the MatchZy setup.")

    # MatchZy fetches this authenticated JSON config from the panel itself.
    public_base = request.url_root.rstrip("/")
    if any(ch in public_base for ch in '";\r\n'):
        return render_server_page(server, rcon_error="The panel URL contains characters that cannot be used in the MatchZy load command. Check the panel hostname.")
    config_url = f"{public_base}{url_for('matchzy_match_config', server_id=server_id)}"
    header_name = server.get("event_header") or "Authorization"
    header_token = server.get("event_token") or ""
    if not header_token or any(ch in header_name + header_token for ch in '";\r\n'):
        return render_server_page(server, rcon_error="The MatchZy webhook header/token is missing or invalid. Edit the server settings first.")

    command = f'matchzy_loadmatch_url "{config_url}" "{header_name}" "{header_token}"'
    try:
        output = rcon_command(
            server["host"], server["rcon_port"], server["rcon_password"],
            command, timeout=20
        )
        return render_server_page(
            server,
            rcon_output=(f"Sent MatchZy pre-match setup.\nMap pool order: {' → '.join(map_order)}\nSeries: BO{num_maps}\nVeto starts with: {names[veto_first]}\n\n{output}"),
            rcon_command=command
        )
    except (OSError, RuntimeError) as exc:
        return render_server_page(server, rcon_error=f"Could not load MatchZy setup: {exc}")


@app.get("/api/matchzy/match-config/<server_id>")
def matchzy_match_config(server_id):
    server = next((s for s in servers() if s["id"] == server_id), None)
    if not server:
        return jsonify(error="Unknown server"), 404
    header_name = server.get("event_header") or "Authorization"
    supplied = request.headers.get(header_name, "")
    expected = server.get("event_token", "")
    if not expected or not secrets.compare_digest(supplied, expected):
        return jsonify(error="Unauthorized"), 401

    setup = team_setups().get(server_id, {})
    names = setup.get("names", {}) if isinstance(setup, dict) else {}
    map_order = setup.get("map_order", MAP_POOL) if isinstance(setup, dict) else MAP_POOL
    if len(map_order) != 7 or len(set(map_order)) != 7 or set(map_order) != set(MAP_POOL):
        map_order = MAP_POOL[:]
    num_maps = setup.get("num_maps", 3) if isinstance(setup, dict) else 3
    if num_maps not in (1, 3, 5):
        num_maps = 3
    veto_first = setup.get("veto_first", "team1") if isinstance(setup, dict) else "team1"
    if veto_first not in ("team1", "team2"):
        veto_first = "team1"

    return jsonify({
        "team1": {"name": names.get("team1") or names.get("ct") or "Team Alpha", "players": {}},
        "team2": {"name": names.get("team2") or names.get("t") or "Team Bravo", "players": {}},
        "num_maps": num_maps,
        "maplist": map_order,
        "skip_veto": False,
        "veto_first": veto_first,
        "players_per_team": 5,
        "clinch_series": True,
    })


@app.post("/servers/<server_id>/matchzy")
@login_required
def matchzy_action(server_id):
    server = next((s for s in servers() if s["id"] == server_id), None)
    if not server:
        return redirect(url_for("dashboard"))

    actions = {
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

    action = request.form.get("action", "")
    command = actions.get(action)

    if action == "backups":
        command = "matchzy_listbackups"

    elif action == "restore":
        round_value = request.form.get("round", "").strip()
        if not round_value.isdigit() or int(round_value) > 999:
            return render_server_page(server, rcon_error="Enter a valid round number (0–999).")
        command = f"css_restore {int(round_value)}"

    if action == "map":
        map_name = request.form.get("map", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_/-]{1,64}", map_name) or ".." in map_name:
            return render_server_page(server, rcon_error="Invalid map name.")
        command = f'css_map "{map_name}"'

    if not command:
        return render_server_page(server, rcon_error="Unknown MatchZy action.")

    try:
        output = rcon_command(
            server["host"], server["rcon_port"],
            server["rcon_password"], command, timeout=12
        )
        return render_server_page(
            server, rcon_output=output or f"Sent: {command}",
            rcon_command=command
        )
    except (OSError, RuntimeError) as exc:
        return render_server_page(server, rcon_error=str(exc))


@app.post("/servers/<server_id>/players/<int:userid>/action")
@login_required
def player_action(server_id, userid):
    server = next((s for s in servers() if s["id"] == server_id), None)
    if not server:
        return redirect(url_for("dashboard"))

    action = request.form.get("action", "")

    try:
        if action == "kick":
            output = rcon_command(
                server["host"], server["rcon_port"],
                server["rcon_password"],
                f'kickid {userid} "Removed by admin panel"',
                timeout=12
            )

        elif action == "ban":
            try:
                minutes = int(request.form.get("minutes", "0"))
            except ValueError:
                return render_server_page(server, rcon_error="Invalid ban duration.")

            if not 0 <= minutes <= 525600:
                return render_server_page(server, rcon_error="Ban duration must be between 0 and 525600 minutes.")

            output = rcon_command(
                server["host"], server["rcon_port"],
                server["rcon_password"], f"banid {minutes} {userid}", timeout=12
            )
            rcon_command(
                server["host"], server["rcon_port"],
                server["rcon_password"],
                f'kickid {userid} "Banned by admin panel"',
                timeout=12
            )
            rcon_command(
                server["host"], server["rcon_port"],
                server["rcon_password"], "writeid", timeout=12
            )
            output = output or f"Ban issued for userid {userid} ({minutes} minutes; 0 = permanent)."

        else:
            return render_server_page(server, rcon_error="Unknown player action.")

        status = rcon_command(
            server["host"], server["rcon_port"],
            server["rcon_password"], "status", timeout=12
        )
        return render_server_page(
            server, live_status=parse_server_status(status),
            rcon_output=output or "Player action sent.",
            rcon_command=action
        )

    except (OSError, RuntimeError) as exc:
        return render_server_page(server, rcon_error=str(exc))


@app.post("/api/matchzy/events/<server_id>")
def matchzy_events(server_id):
    server = next((s for s in servers() if s["id"] == server_id), None)
    if not server: return jsonify(error="Unknown server"), 404
    header_name = server.get("event_header") or "Authorization"
    supplied = request.headers.get(header_name, "")
    expected = server.get("event_token", "")
    if not expected or not secrets.compare_digest(supplied, expected):
        return jsonify(error="Unauthorized"), 401
    payload = request.get_json(silent=True)
    if payload is None: return jsonify(error="Expected JSON body"), 400
    entry = {
        "id": uuid.uuid4().hex, "server_id": server_id, "server_name": server["name"],
        "received_at": datetime.now(timezone.utc).isoformat(), "payload": payload
    }
    log = events()
    log.insert(0, entry)
    save_events(log[:1000])
    return jsonify(ok=True), 200

@app.get("/api/health")
def health(): return jsonify(status="ok")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
