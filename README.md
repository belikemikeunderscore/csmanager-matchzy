# MatchZy Control Panel

A small Flask dashboard for CS2 servers, Source RCON and MatchZy HTTP event forwarding.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set `ADMIN_USERNAME`, `ADMIN_PASSWORD`, and `FLASK_SECRET_KEY` there. On first launch, if `ADMIN_PASSWORD` is not set, a random password is printed once in the terminal.

```bash
python app.py
```

Open http://127.0.0.1:5000.

## MatchZy setup

For each server, open its detail page and copy the three ConVars into `csgo/cfg/MatchZy/config.cfg`:

```cfg
matchzy_remote_log_url "https://YOUR-PANEL/api/matchzy/events/SERVER_ID"
matchzy_remote_log_header_key "Authorization"
matchzy_remote_log_header_value "YOUR_SERVER_WEBHOOK_SECRET"
```

MatchZy sends event JSON by HTTP POST. The panel authenticates the configured custom header. Use a publicly reachable HTTPS URL from the game server.

MatchZy event forwarding is not a remote command API. This panel uses Source RCON for console commands; enable RCON on the CS2 server and enter the RCON password in server settings.

## Data and security

`data/servers.json`, `data/events.json`, and `data/users.json` are updated automatically. Back up `data/`. RCON passwords and webhook tokens are stored in plaintext JSON, so restrict filesystem permissions and never expose the data directory publicly.

For production, use HTTPS behind a reverse proxy and a production WSGI server (Waitress/Gunicorn), set strong secrets, restrict panel access, and back up JSON files. RCON grants powerful server-console access.
