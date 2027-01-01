"""Initiative list, detail and management routes."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, select

from flask_app.extensions import db
from flask_app.forms import InitiativeCreateForm, InitiativeForm, OwnersForm
from flask_app.models import (
    ActivityLog,
    Goal,
    Initiative,
    Meeting,
    Membership,
    Role,
    Task,
    TaskStatus,
    User,
)
from flask_app.services.attachments import attachment_items_for_target
from flask_app.services.initiatives import (
    create_initiative,
    set_archived,
    update_initiative,
    update_owners,
)
from flask_app.services.permissions import (
    can_edit_initiative,
    can_upload_attachment,
    get_role,
    is_system_admin,
)
from flask_app.services.progress import goal_progress, initiative_progress, task_stats
from flask_app.views.utils import first_form_error, get_or_404, require_post

initiatives_bp = Blueprint("initiatives", __name__)


@initiatives_bp.route("/")
@login_required
def initiative_list():
    user = current_user
    is_admin = is_system_admin(user)
    role_rows = db.session.execute(
        select(Membership.initiative_id, Membership.role).where(
            Membership.user_id == user.id
        )
    ).all()
    roles = {row[0]: row[1] for row in role_rows}
    initiatives = list(
        db.session.scalars(
            select(Initiative).order_by(Initiative.is_archived, Initiative.created_at.desc(), Initiative.id.desc())
        )
    )
    all_cards = [
        {
            "initiative": initiative,
            "progress": initiative_progress(initiative),
            "role": roles.get(initiative.id),
            "is_admin": is_admin,
        }
        for initiative in initiatives
    ]
    stats = {
        "total": len(all_cards),
        "active": sum(1 for card in all_cards if not card["initiative"].is_archived),
        "archived": sum(1 for card in all_cards if card["initiative"].is_archived),
    }
    q = (request.args.get("q") or "").strip()
    state = (request.args.get("state") or "").strip()
    if state not in ("active", "archived"):
        state = ""
    role = (request.args.get("role") or "").strip()
    if role not in (Role.OWNER, Role.MEMBER):
        role = ""
    cards = all_cards
    if q:
        keyword = q.casefold()
        cards = [
            card
            for card in cards
            if keyword in card["initiative"].name.casefold()
            or keyword in (card["initiative"].background or "").casefold()
        ]
    if state == "active":
        cards = [card for card in cards if not card["initiative"].is_archived]
    elif state == "archived":
        cards = [card for card in cards if card["initiative"].is_archived]
    if role:
        cards = [card for card in cards if card["role"] == role]
    return render_template(
        "initiatives/initiative_list.html",
        cards=cards,
        stats=stats,
        filters={"q": q, "state": state, "role": role},
        has_filter=bool(q or state or role),
    )


def _attach_activity_targets(activities, initiative):
    task_ids = {a.entity_id for a in activities if a.entity_type == "task"}
    meeting_ids = {a.entity_id for a in activities if a.entity_type == "meeting"}
    goal_ids = {a.entity_id for a in activities if a.entity_type == "goal"}
    existing_tasks = (
        set(
            db.session.scalars(
                select(Task.id).where(Task.initiative_id == initiative.id, Task.id.in_(task_ids))
            )
        )
        if task_ids
        else set()
    )
    existing_meetings = (
        set(
            db.session.scalars(
                select(Meeting.id).where(
                    Meeting.initiative_id == initiative.id, Meeting.id.in_(meeting_ids)
                )
            )
        )
        if meeting_ids
        else set()
    )
    existing_goals = (
        set(
            db.session.scalars(
                select(Goal.id).where(Goal.initiative_id == initiative.id, Goal.id.in_(goal_ids))
            )
        )
        if goal_ids
        else set()
    )
    for activity in activities:
        target_url = ""
        if activity.entity_type == "task" and activity.entity_id in existing_tasks:
            target_url = f"/tasks/{activity.entity_id}/"
        elif activity.entity_type == "meeting" and activity.entity_id in existing_meetings:
            target_url = f"/meetings/{activity.entity_id}/"
        elif activity.entity_type == "goal" and activity.entity_id in existing_goals:
            target_url = f"/initiatives/{initiative.id}/goals/#goal-{activity.entity_id}"
        elif activity.entity_type == "initiative" and activity.entity_id == initiative.id:
            target_url = f"/initiatives/{initiative.id}/"
        activity.target_url = target_url
    return activities


@initiatives_bp.route("/initiatives/<int:pk>/")
@login_required
def initiative_detail(pk):
    initiative = get_or_404(Initiative, pk)
    user = current_user
    goals = [{"goal": goal, "progress": goal_progress(goal)} for goal in initiative.goals]
    leftover_tasks = list(
        db.session.scalars(
            select(Task)
            .where(
                Task.initiative_id == initiative.id,
                Task.meeting_id.is_not(None),
                Task.status.notin_([TaskStatus.DONE, TaskStatus.CANCELLED]),
            )
            .order_by(Task.due_date.asc().nulls_last(), Task.id)
            .limit(5)
        )
    )
    owners = sorted(
        (m.user for m in initiative.memberships if m.role == Role.OWNER),
        key=lambda u: (u.display_name or "", u.username or ""),
    )
    attachments, _ = attachment_items_for_target(initiative, user)
    activities = _attach_activity_targets(
        list(
            db.session.scalars(
                select(ActivityLog)
                .where(ActivityLog.initiative_id == initiative.id)
                .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
                .limit(10)
            )
        ),
        initiative,
    )
    role = get_role(user, initiative)
    return render_template(
        "initiatives/initiative_detail.html",
        initiative=initiative,
        progress=initiative_progress(initiative),
        goals=goals,
        stats=task_stats(initiative),
        recent_meetings=list(
            db.session.scalars(
                select(Meeting)
                .where(Meeting.initiative_id == initiative.id)
                .order_by(Meeting.held_at.desc(), Meeting.id.desc())
                .limit(3)
            )
        ),
        leftover_tasks=leftover_tasks,
        activities=activities,
        attachments=attachments,
        attachment_images=[item for item in attachments if item["is_image"]],
        attachment_files=[item for item in attachments if not item["is_image"]],
        attachment_group=f"initiative-{initiative.id}",
        attachment_target_type="initiative",
        attachment_target_id=initiative.id,
        can_upload_attachment=can_upload_attachment(user, initiative),
        can_edit=can_edit_initiative(user, initiative),
        is_admin=is_system_admin(user),
        role=role,
        owners=owners,
    )


@initiatives_bp.route("/initiatives/new/", methods=["GET", "POST"])
@login_required
def initiative_create():
    if not is_system_admin(current_user):
        raise PermissionError("只有系统管理员可以创建专项")
    if request.method == "POST":
        form = InitiativeCreateForm(request.form)
        if form.validate():
            initiative = create_initiative(
                actor=current_user,
                name=form.name.data,
                background=form.background.data or "",
                start_date=form.start_date.data,
                end_date=form.end_date.data,
                owner_ids=list(form.owners.data or []),
            )
            flash(f"已创建专项「{initiative.name}」", "success")
            return redirect(url_for("initiatives.initiative_detail", pk=initiative.id))
    else:
        form = InitiativeCreateForm()
    return render_template("initiatives/initiative_form.html", form=form, initiative=None)


@initiatives_bp.route("/initiatives/<int:pk>/edit/", methods=["GET", "POST"])
@login_required
def initiative_edit(pk):
    initiative = get_or_404(Initiative, pk)
    if not can_edit_initiative(current_user, initiative):
        raise PermissionError("无权编辑该专项")
    if request.method == "POST":
        form = InitiativeForm(request.form)
        if form.validate():
            update_initiative(
                initiative=initiative,
                actor=current_user,
                name=form.name.data,
                background=form.background.data or "",
                start_date=form.start_date.data,
                end_date=form.end_date.data,
            )
            flash("专项信息已更新", "success")
            return redirect(url_for("initiatives.initiative_detail", pk=initiative.id))
    else:
        form = InitiativeForm(
            data={
                "name": initiative.name,
                "background": initiative.background,
                "start_date": initiative.start_date,
                "end_date": initiative.end_date,
            }
        )
    context = {"form": form, "initiative": initiative}
    if is_system_admin(current_user):
        owner_ids = [m.user_id for m in initiative.memberships if m.role == Role.OWNER]
        context["owners_form"] = OwnersForm(data={"owners": owner_ids})
    return render_template("initiatives/initiative_form.html", **context)


@initiatives_bp.route("/initiatives/<int:pk>/owners/", methods=["POST"])
@login_required
def initiative_owners(pk):
    initiative = get_or_404(Initiative, pk)
    if not is_system_admin(current_user):
        raise PermissionError("只有系统管理员可以变更 Owner")
    form = OwnersForm(request.form)
    if form.validate():
        update_owners(
            initiative=initiative,
            actor=current_user,
            owner_ids=list(form.owners.data or []),
        )
        flash("Owner 已更新", "success")
    else:
        flash("Owner 更新失败，请至少选择一名有效的 Owner", "error")
    return redirect(url_for("initiatives.initiative_edit", pk=initiative.id))


@initiatives_bp.route("/initiatives/<int:pk>/archive/", methods=["POST"])
@login_required
def initiative_archive(pk):
    initiative = get_or_404(Initiative, pk)
    archived = request.form.get("archived") == "1"
    set_archived(initiative=initiative, actor=current_user, archived=archived)
    flash("已归档专项" if archived else "已取消归档", "success")
    return redirect(url_for("initiatives.initiative_detail", pk=initiative.id))
