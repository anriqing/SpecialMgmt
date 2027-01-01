"""Login/logout routes."""

from urllib.parse import urlsplit

from flask import Blueprint, redirect, render_template, request, url_for
from flask_login import login_required, login_user, logout_user

from flask_app.extensions import db, login_manager
from flask_app.models import User
from flask_app.models.common import utcnow
from flask_app.services.accounts import authenticate_ldap, authenticate_local

auth_bp = Blueprint("auth", __name__)


@login_manager.user_loader
def load_user(user_id):
    try:
        user = db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None
    if user is None or not user.is_active:
        return None
    return user


def _safe_next(candidate: str) -> str:
    candidate = (candidate or "").strip()
    if (
        not candidate
        or not candidate.startswith("/")
        or candidate.startswith("//")
        or "\\" in candidate
        or "%5c" in candidate.lower()
    ):
        return ""
    parsed = urlsplit(candidate)
    if parsed.scheme or parsed.netloc:
        return ""
    return candidate


@auth_bp.route("/login/", methods=["GET", "POST"])
def login():
    next_url = _safe_next(request.values.get("next") or "")
    error = ""
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = authenticate_local(username, password)
        if user is None:
            user = authenticate_ldap(username, password)
        if user is not None:
            login_user(user)
            user.last_login = utcnow()
            db.session.commit()
            return redirect(next_url or "/")
        error = "用户名或密码错误"
    return render_template(
        "registration/login.html",
        error=error,
        form_error=error,
        next=next_url,
    )


@auth_bp.route("/logout/", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))
