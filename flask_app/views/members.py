"""Initiative member management routes."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_, select

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.forms import MemberAddForm
from flask_app.models import Initiative, Membership, Role, User
from flask_app.services.members import add_member, remove_member
from flask_app.services.permissions import can_edit_initiative
from flask_app.views.utils import get_or_404

members_bp = Blueprint("members", __name__)


@members_bp.route("/initiatives/<int:pk>/members/")
@login_required
def member_list(pk):
    initiative = get_or_404(Initiative, pk)
    all_memberships = list(initiative.memberships)
    stats = {
        "total": len(all_memberships),
        "owner": sum(1 for m in all_memberships if m.role == Role.OWNER),
        "member": sum(1 for m in all_memberships if m.role == Role.MEMBER),
    }
    q = (request.args.get("q") or "").strip()
    role = (request.args.get("role") or "").strip()
    if role not in (Role.OWNER, Role.MEMBER):
        role = ""
    members = all_memberships
    if q:
        keyword = q.casefold()
        members = [
            m
            for m in members
            if keyword in (m.user.name or "").casefold()
            or keyword in (m.user.display_name or "").casefold()
            or keyword in (m.user.username or "").casefold()
            or keyword in (m.user.department or "").casefold()
        ]
    if role:
        members = [m for m in members if m.role == role]
    members = sorted(members, key=lambda m: (m.role, m.user.display_name or ""))
    return render_template(
        "initiatives/members.html",
        initiative=initiative,
        members=members,
        form=MemberAddForm(),
        can_manage=can_edit_initiative(current_user, initiative),
        stats=stats,
        filters={"q": q, "role": role},
        has_filter=bool(q or role),
    )


@members_bp.route("/initiatives/<int:pk>/members/add/", methods=["POST"])
@login_required
def member_add(pk):
    initiative = get_or_404(Initiative, pk)
    if not can_edit_initiative(current_user, initiative):
        raise PermissionError("无权管理该专项成员")
    form = MemberAddForm(request.form)
    if not form.validate():
        flash("添加成员失败，请选择有效的用户", "error")
        return redirect(url_for("members.member_list", pk=pk))
    user = db.session.get(User, form.user.data)
    if user is None:
        flash("添加成员失败，请选择有效的用户", "error")
        return redirect(url_for("members.member_list", pk=pk))
    try:
        add_member(initiative=initiative, actor=current_user, user=user)
    except ValidationError as exc:
        flash("; ".join(exc.messages), "error")
    else:
        flash(f"已添加成员 {user.label}", "success")
    return redirect(url_for("members.member_list", pk=pk))


@members_bp.route("/initiatives/<int:pk>/members/<int:user_id>/remove/", methods=["POST"])
@login_required
def member_remove(pk, user_id):
    initiative = get_or_404(Initiative, pk)
    user = get_or_404(User, user_id)
    try:
        remove_member(initiative=initiative, actor=current_user, user=user)
    except ValidationError as exc:
        flash("; ".join(exc.messages), "error")
    else:
        flash(f"已移除成员 {user.label}", "success")
    return redirect(url_for("members.member_list", pk=pk))
