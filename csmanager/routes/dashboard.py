from flask import Blueprint, render_template

from .. import matches, storage
from ..auth import login_required
from ..event_format import describe_event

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
    recent = [
        {**event, "info": describe_event(event.get("payload"), states.get(event.get("server_id")))}
        for event in all_events[:15]
    ]
    return render_template(
        "dashboard.html",
        servers=dashboard_servers,
        live_count=sum(1 for s in dashboard_servers if s["match_running"]),
        recent=recent,
        total_events=len(all_events),
    )
