"""Panel login: first-run admin, the login_required guard and the login/logout routes."""
import os
import secrets
from functools import wraps

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import storage

bp = Blueprint("auth", __name__)


def init_admin():
    users = storage.list_users()
    if users:
        return
    username = os.environ.get("ADMIN_USERNAME", "admin")
    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        password = secrets.token_urlsafe(16)
        print("\n" + "=" * 58 + "\nFIRST-RUN ADMIN CREDENTIALS\nUsername: " + username +
              "\nPassword: " + password + "\nSet ADMIN_PASSWORD to choose your own.\n" + "=" * 58 + "\n")
    users[username] = generate_password_hash(password)
    storage.save_users(users)


def login_required(fn):
    """Redirect pages to the login form; answer JSON endpoints with 401 instead."""
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user"):
            if request.path.startswith("/api/"):
                return jsonify(error="Not signed in."), 401
            return redirect(url_for("auth.login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped


def _safe_next(target):
    # Only follow local paths, never another host.
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("main.dashboard")


@bp.get("/login")
def login():
    if session.get("user"):
        return redirect(url_for("main.dashboard"))
    return render_template("login.html")


@bp.post("/login")
def login_post():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    user = storage.list_users().get(username)
    if user and check_password_hash(user, password):
        session.clear()
        session["user"] = username
        return redirect(_safe_next(request.args.get("next")))
    flash("Invalid username or password.", "error")
    return redirect(url_for("auth.login"))


@bp.post("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
