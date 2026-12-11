from flask import Blueprint, render_template

from .. import matches, storage
from ..auth import login_required

bp = Blueprint("main", __name__)


@bp.get("/")
@login_required
def dashboard():
    all_events = storage.list_events()
    states = matches.match_states(all_events)
    dashboard_servers = []
    for server in storage.list_servers():
        state = states.get(server["id"], {})
        dashboard_servers.append({
            **server,
            "match_running": state.get("match_running", False),
            "match_team1": state.get("team1"),
            "match_team2": state.get("team2"),
        })
    return render_template(
        "dashboard.html",
        servers=dashboard_servers,
        recent=all_events[:12],
        total_events=len(all_events),
        event_name=matches.event_name,
    )
