"""MatchZy control panel application factory."""
import os
import secrets

from dotenv import load_dotenv
from flask import Flask

from . import config


def create_app():
    load_dotenv(config.BASE_DIR / ".env")
    config.DATA_DIR.mkdir(exist_ok=True)

    app = Flask(
        __name__,
        template_folder=str(config.BASE_DIR / "templates"),
        static_folder=str(config.BASE_DIR / "static"),
    )
    app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.context_processor
    def polling_settings():
        return {"poll_interval_ms": config.POLL_INTERVAL_MS}

    from .auth import bp as auth_bp, init_admin
    from .routes.api import bp as api_bp
    from .routes.dashboard import bp as dashboard_bp
    from .routes.matchzy import bp as matchzy_bp
    from .routes.servers import bp as servers_bp

    for blueprint in (auth_bp, dashboard_bp, servers_bp, matchzy_bp, api_bp):
        app.register_blueprint(blueprint)

    init_admin()

    from . import series
    if not app.config.get("TESTING") and os.environ.get("CSMANAGER_NO_TICKER") != "1":
        series.start_ticker()
    return app
