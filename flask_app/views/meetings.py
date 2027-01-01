"""Meeting minutes list, detail, create and edit routes."""

from datetime import timezone

from flask import Blueprint, flash, redirect, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.filters import SHANGHAI
from flask_app.forms import MeetingForm, parse_leftover_rows
from flask_app.models import Initiative, Meeting, Task, TaskKind, User
from flask_app.services.attachments import attachment_items_for_target
from flask_app.services.meetings import save_meeting
from flask_app.services.permissions import (
    can_edit_initiative,
    can_upload_attachment,
)
from flask_app.views.utils import first_form_error, get_or_404

meetings_bp = Blueprint("meetings", __name__)


def _local_naive_to_utc_naive(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=SHANGHAI)
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _utc_naive_to_local_naive(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(SHANGHAI).replace(tzinfo=None)


def _form_fields(form) -> dict:
    host = db.session.get(User, form.host.data) if form.host.data else None
    attendees = [
        user
        for user_id in (form.attendees.data or [])
        if (user := db.session.get(User, user_id)) is not None
    ]
    return {
        "title": form.title.data or "",
        "held_at": _local_naive_to_utc_naive(form.held_at.data),
        "location": form.location.data or "",
        "host": host,
        "attendees": attendees,
        "other_attendees": form.other_attendees.data or "",
        "content": form.content.data or "",
        "conclusions": form.conclusions.data or "",
    }


def _leftover_rows(meeting):
    return [
        {
            "id": task.id,
            "title": task.title,
            "description": task.description,
            "assignee_id": task.assignee_id,
            "due_date": task.due_date,
            "goal_id": task.goal_id if task.kind == TaskKind.SUBGOAL else None,
        }
        for task in sorted(meeting.leftover_tasks, key=lambda item: item.id)
    ]


@meetings_bp.route("/initiatives/<int:pk>/meetings/")
@login_required
def meeting_list(pk):
    initiative = get_or_404(Initiative, pk)
    base = select(Meeting).where(Meeting.initiative_id == initiative.id)
    total = db.session.scalar(
        select(func.count()).select_from(Meeting).where(Meeting.initiative_id == initiative.id)
    ) or 0
    with_leftover = db.session.scalar(
        select(func.count(func.distinct(Task.meeting_id)))
        .select_from(Task)
        .join(Meeting, Task.meeting_id == Meeting.id)
        .where(Meeting.initiative_id == initiative.id)
    ) or 0
    hosted = db.session.scalar(
        select(func.count())
        .select_from(Meeting)
        .where(
            Meeting.initiative_id == initiative.id,
            Meeting.host_id == current_user.id,
        )
    ) or 0
    q = (request.args.get("q") or "").strip()
    scope = (request.args.get("scope") or "").strip()
    if scope not in ("leftover", "hosted"):
        scope = ""
    query = base
    if q:
        pattern = f"%{q}%"
        query = query.outerjoin(User, Meeting.host_id == User.id).where(
            or_(
                Meeting.title.ilike(pattern),
                Meeting.location.ilike(pattern),
                Meeting.conclusions.ilike(pattern),
                Meeting.content.ilike(pattern),
                User.name.ilike(pattern),
                User.display_name.ilike(pattern),
                User.username.ilike(pattern),
            )
        )
    if scope == "hosted":
        query = query.where(Meeting.host_id == current_user.id)
    meetings = list(
        db.session.scalars(query.order_by(Meeting.held_at.desc(), Meeting.id.desc()))
    )
    for meeting in meetings:
        meeting.leftover_count = len(meeting.leftover_tasks)
    if scope == "leftover":
        meetings = [meeting for meeting in meetings if meeting.leftover_count > 0]
    return render_template(
        "initiatives/meeting_list.html",
        initiative=initiative,
        meetings=meetings,
        can_edit=can_edit_initiative(current_user, initiative),
        stats={"total": total, "with_leftover": with_leftover, "hosted": hosted},
        filters={"q": q, "scope": scope},
        has_filter=bool(q or scope),
    )


@meetings_bp.route("/meetings/<int:pk>/")
@login_required
def meeting_detail(pk):
    meeting = get_or_404(Meeting, pk)
    initiative = meeting.initiative
    attachments, _ = attachment_items_for_target(meeting, current_user)
    context = {
        "meeting": meeting,
        "initiative": initiative,
        "leftover_tasks": sorted(meeting.leftover_tasks, key=lambda item: item.id),
        "can_edit": can_edit_initiative(current_user, initiative),
        "attachments": attachments,
        "attachment_images": [item for item in attachments if item["is_image"]],
        "attachment_files": [item for item in attachments if not item["is_image"]],
        "can_upload_attachment": can_upload_attachment(current_user, meeting),
        "attachment_target_type": "meeting",
        "attachment_target_id": meeting.id,
        "attachment_group": f"meeting-{meeting.id}",
    }
    return render_template("initiatives/meeting_detail.html", **context)


@meetings_bp.route(
    "/initiatives/<int:pk>/meetings/new/", methods=["GET", "POST"]
)
@login_required
def meeting_create(pk):
    initiative = get_or_404(Initiative, pk)
    if not can_edit_initiative(current_user, initiative):
        raise PermissionError("无权在该专项创建会议纪要")
    leftover_rows = []
    form_error = ""
    if request.method == "POST":
        form = MeetingForm(request.form, initiative=initiative)
        if form.validate():
            try:
                rows = parse_leftover_rows(request.form)
            except ValidationError as exc:
                form_error = exc.message
                flash(form_error, "error")
            else:
                try:
                    meeting = save_meeting(
                        actor=current_user,
                        initiative=initiative,
                        fields=_form_fields(form),
                        leftovers=rows,
                    )
                except ValidationError as exc:
                    form_error = "; ".join(exc.messages)
                    flash(form_error, "error")
                else:
                    flash("会议纪要已创建", "success")
                    return redirect(f"/meetings/{meeting.id}/")
        else:
            form_error = first_form_error(form)
            flash(form_error, "error")
    else:
        form = MeetingForm(initiative=initiative)
    return render_template(
        "initiatives/meeting_form.html",
        form=form,
        initiative=initiative,
        meeting=None,
        leftover_rows=leftover_rows,
        form_error=form_error,
    )


@meetings_bp.route("/meetings/<int:pk>/edit/", methods=["GET", "POST"])
@login_required
def meeting_edit(pk):
    meeting = get_or_404(Meeting, pk)
    initiative = meeting.initiative
    if not can_edit_initiative(current_user, initiative):
        raise PermissionError("无权编辑该会议纪要")
    leftover_rows = []
    form_error = ""
    if request.method == "POST":
        form = MeetingForm(request.form, meeting=meeting, initiative=initiative)
        if form.validate():
            try:
                rows = parse_leftover_rows(request.form)
            except ValidationError as exc:
                form_error = exc.message
                flash(form_error, "error")
            else:
                try:
                    meeting = save_meeting(
                        actor=current_user,
                        initiative=initiative,
                        meeting=meeting,
                        fields=_form_fields(form),
                        leftovers=rows,
                    )
                except ValidationError as exc:
                    form_error = "; ".join(exc.messages)
                    flash(form_error, "error")
                else:
                    flash("会议纪要已更新", "success")
                    return redirect(f"/meetings/{meeting.id}/")
        else:
            form_error = first_form_error(form)
            flash(form_error, "error")
    else:
        form = MeetingForm(
            data={
                "title": meeting.title,
                "held_at": _utc_naive_to_local_naive(meeting.held_at),
                "location": meeting.location,
                "host": meeting.host_id,
                "attendees": [user.id for user in meeting.attendees],
                "other_attendees": meeting.other_attendees,
                "content": meeting.content,
                "conclusions": meeting.conclusions,
            },
            meeting=meeting,
            initiative=initiative,
        )
        leftover_rows = _leftover_rows(meeting)
    return render_template(
        "initiatives/meeting_form.html",
        form=form,
        initiative=initiative,
        meeting=meeting,
        leftover_rows=leftover_rows,
        form_error=form_error,
    )
