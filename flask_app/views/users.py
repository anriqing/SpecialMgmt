"""Staff user management and LDAP sync routes."""

import logging

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import User
from flask_app.services.accounts import add_ldap_user, sync_ldap_users

logger = logging.getLogger(__name__)

users_bp = Blueprint("users", __name__)


def _require_staff():
    if not current_user.is_staff:
        abort(403)


def _count_where(*conditions) -> int:
    return db.session.scalar(
        db.select(func.count()).select_from(User).where(*conditions)
    ) or 0


@users_bp.route("/manage/users/")
@login_required
def user_list():
    _require_staff()
    stats = {
        "total": _count_where(),
        "local": _count_where(User.is_ldap == False),  # noqa: E712
        "ldap": _count_where(User.is_ldap == True),  # noqa: E712
        "active": _count_where(User.is_active == True),  # noqa: E712
        "inactive": _count_where(User.is_active == False),  # noqa: E712
        "admin": _count_where(User.is_staff == True),  # noqa: E712
    }
    q = (request.args.get("q") or "").strip()
    account_type = (request.args.get("type") or "").strip()
    if account_type not in ("local", "ldap"):
        account_type = ""
    status = (request.args.get("status") or "").strip()
    if status not in ("active", "inactive"):
        status = ""
    role = (request.args.get("role") or "").strip()
    if role not in ("admin", "normal"):
        role = ""

    query = db.select(User)
    if q:
        pattern = f"%{q}%"
        query = query.where(
            or_(
                User.username.ilike(pattern),
                User.name.ilike(pattern),
                User.display_name.ilike(pattern),
                User.department.ilike(pattern),
                User.email.ilike(pattern),
            )
        )
    if account_type == "local":
        query = query.where(User.is_ldap == False)  # noqa: E712
    elif account_type == "ldap":
        query = query.where(User.is_ldap == True)  # noqa: E712
    if status == "active":
        query = query.where(User.is_active == True)  # noqa: E712
    elif status == "inactive":
        query = query.where(User.is_active == False)  # noqa: E712
    if role == "admin":
        query = query.where(User.is_staff == True)  # noqa: E712
    elif role == "normal":
        query = query.where(User.is_staff == False)  # noqa: E712
    users = db.session.scalars(query.order_by(User.display_name, User.username)).all()
    return render_template(
        "accounts/user_list.html",
        users=users,
        ldap_enabled=bool(current_app.config.get("LDAP_ENABLED", False)),
        stats=stats,
        filters={
            "q": q,
            "type": account_type,
            "status": status,
            "role": role,
        },
        has_filter=bool(q or account_type or status or role),
    )


@users_bp.route("/manage/users/add-ldap/", methods=["POST"])
@login_required
def ldap_user_add():
    _require_staff()
    username = (request.form.get("username") or "").strip()
    try:
        user, created = add_ldap_user(username)
    except ValidationError as exc:
        flash(exc.message, "error")
    else:
        action = "已添加" if created else "已更新"
        flash(f"{action} LDAP 用户 {user.label}（{user.username}）", "success")
    return redirect(url_for("users.user_list"))


# Separate GET handler preserves 405 for GET when authenticated.
@users_bp.route("/manage/users/add-ldap/", methods=["GET"])
@login_required
def ldap_user_add_get():
    abort(405)


@users_bp.route("/manage/users/sync-ldap/", methods=["POST"])
@login_required
def ldap_user_sync():
    _require_staff()
    if not current_app.config.get("LDAP_ENABLED", False):
        flash("LDAP 未启用，无法同步用户", "error")
        return redirect(url_for("users.user_list"))
    try:
        result = sync_ldap_users()
    except Exception:
        logger.exception("LDAP user sync failed")
        flash("同步 LDAP 用户失败，请检查 LDAP 配置或网络连接", "error")
        return redirect(url_for("users.user_list"))
    flash(
        f"LDAP 同步完成：新增 {len(result['created'])} 人，更新 {len(result['updated'])} 人，"
        f"冲突跳过 {len(result['conflicts'])} 人",
        "success",
    )
    if result["conflicts"]:
        flash("以下用户名与本地账号冲突，已跳过：" + "、".join(result["conflicts"]), "warning")
    return redirect(url_for("users.user_list"))


@users_bp.route("/manage/users/sync-ldap/", methods=["GET"])
@login_required
def ldap_user_sync_get():
    abort(405)
