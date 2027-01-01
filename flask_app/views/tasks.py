"""Task list, detail, drawer, form and my-tasks routes."""

import calendar as pycalendar
from datetime import date, timedelta
from urllib.parse import urlsplit, urlencode

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.forms import TaskCreateForm, TaskEditForm, TaskProgressForm, active_user_queryset
from flask_app.models import (
    ActivityLog,
    Attachment,
    Goal,
    Initiative,
    Meeting,
    Membership,
    Task,
    TaskComment,
    TaskKind,
    TaskReminder,
    TaskStatus,
    User,
)
from flask_app.models.common import local_today, to_local
from flask_app.services.attachments import attachment_items_for_target
from flask_app.services.comments import add_comment, comment_context, toggle_watcher
from flask_app.services.exports import export_tasks_xlsx
from flask_app.services.permissions import (
    can_edit_initiative,
    can_edit_task,
    can_update_task_progress,
    can_upload_attachment,
)
from flask_app.services.reminders import (
    add_reminder,
    delete_reminder,
    parse_reminder_datetime,
    preset_offset_minutes,
    reminder_context,
)
from flask_app.services.tasks import create_task, update_task, update_task_progress
from flask_app.views.utils import first_form_error, get_or_404

TASK_LIST_PAGE_SIZE = 50
TASK_DRAWER_PROGRESS_PAGE_SIZE = 8
TASK_DRAWER_PROGRESS_MAX = 100

tasks_bp = Blueprint("tasks", __name__)


def _param(params, key) -> str:
    value = params.get(key, "")
    if value is None:
        return ""
    return str(value).strip()


def _safe_next(request_obj, candidate: str) -> str:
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


def _filtered_tasks(initiative, params):
    query = select(Task).where(Task.initiative_id == initiative.id)
    kind = _param(params, "kind")
    if kind in TaskKind.VALUES:
        query = query.where(Task.kind == kind)
    status = _param(params, "status")
    if status in TaskStatus.VALUES:
        query = query.where(Task.status == status)
    assignee_raw = _param(params, "assignee")
    if assignee_raw:
        try:
            query = query.where(Task.assignee_id == int(assignee_raw))
        except ValueError:
            pass
    goal_raw = _param(params, "goal")
    if goal_raw == "none":
        query = query.where(Task.goal_id.is_(None))
    elif goal_raw:
        try:
            query = query.where(Task.goal_id == int(goal_raw))
        except ValueError:
            pass
    today = local_today()
    if _param(params, "overdue") == "1":
        query = query.where(
            Task.due_date < today,
            Task.status.notin_([TaskStatus.DONE, TaskStatus.CANCELLED]),
        )
    if _param(params, "upcoming") == "1":
        days = 3
        from flask import current_app

        days = current_app.config.get("REMINDER_DAYS_BEFORE", 3)
        query = query.where(
            Task.due_date >= today,
            Task.due_date <= today + timedelta(days=days),
            Task.status.notin_([TaskStatus.DONE, TaskStatus.CANCELLED]),
        )
    q = _param(params, "q")
    if q:
        pattern = f"%{q}%"
        query = query.where(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))
    if _param(params, "sort") == "due":
        query = query.order_by(Task.due_date.asc().nulls_last(), Task.created_at.desc(), Task.id.desc())
    else:
        query = query.order_by(Task.updated_at.desc(), Task.id.desc())
    return query


def _parse_calendar_month(raw):
    text = (raw or "").strip()
    if text:
        try:
            year_text, month_text = text.split("-", 1)
            year = int(year_text)
            month = int(month_text)
            if 2000 <= year <= 2100 and 1 <= month <= 12:
                return year, month
        except (TypeError, ValueError):
            pass
    today = local_today()
    return today.year, today.month


def _calendar_query(year, month):
    items = [
        (key, value)
        for key, value in request.args.items(multi=True)
        if key not in ("view", "month", "page")
    ]
    items.extend([("view", "calendar"), ("month", f"{year}-{month:02d}")])
    return urlencode(items)


def _filter_query():
    items = [
        (key, value)
        for key, value in request.args.items(multi=True)
        if key not in ("view", "page", "month")
    ]
    return urlencode(items)


@tasks_bp.route("/initiatives/<int:pk>/tasks/")
@login_required
def task_list(pk):
    initiative = get_or_404(Initiative, pk)
    query = _filtered_tasks(initiative, request.args)
    current_view = _param(request.args, "view")
    if current_view not in ("list", "board", "calendar"):
        current_view = "list"
    context = {
        "initiative": initiative,
        "filters": dict(request.args),
        "assignee_options": active_user_queryset(),
        "goal_options": list(initiative.goals),
        "can_edit": can_edit_initiative(current_user, initiative),
        "current_view": current_view,
        "filter_query": _filter_query(),
    }
    if current_view == "list":
        total = db.session.scalar(
            select(func.count()).select_from(query.order_by(None).subquery())
        ) or 0
        try:
            page = max(1, int(request.args.get("page", "1")))
        except ValueError:
            page = 1
        total_pages = max(1, (total + TASK_LIST_PAGE_SIZE - 1) // TASK_LIST_PAGE_SIZE)
        page = min(page, total_pages)
        tasks = list(
            db.session.scalars(query.limit(TASK_LIST_PAGE_SIZE).offset((page - 1) * TASK_LIST_PAGE_SIZE))
        )
        context.update(
            {
                "tasks": tasks,
                "result_count": total,
                "page": page,
                "total_pages": total_pages,
                "page_range": range(1, total_pages + 1),
                "has_previous": page > 1,
                "has_next": page < total_pages,
                "previous_page": page - 1,
                "next_page": page + 1,
                "calendar_month_param": "",
            }
        )
    else:
        tasks = list(db.session.scalars(query.limit(500)))
        context.update({"tasks": tasks, "result_count": len(tasks)})
    if current_view == "board":
        board_map = {value: [] for value, _ in TaskStatus.CHOICES}
        for task in context["tasks"]:
            task.board_can_update = can_update_task_progress(current_user, task)
            board_map.setdefault(task.status, []).append(task)
        context["board_columns"] = [
            {"value": value, "label": label, "tasks": board_map.get(value, [])}
            for value, label in TaskStatus.CHOICES
        ]
        context["calendar_month_param"] = ""
    if current_view == "calendar":
        year, month = _parse_calendar_month(_param(request.args, "month"))
        today = local_today()
        tasks_by_day = {}
        undated_count = 0
        for task in context["tasks"]:
            if task.due_date is None:
                undated_count += 1
                continue
            tasks_by_day.setdefault(task.due_date, []).append(task)
        weeks = []
        for week in pycalendar.Calendar(firstweekday=0).monthdatescalendar(year, month):
            weeks.append(
                [
                    {
                        "date": day,
                        "in_month": day.month == month,
                        "is_today": day == today,
                        "tasks": tasks_by_day.get(day, []),
                    }
                    for day in week
                ]
            )
        first_day = date(year, month, 1)
        prev_month = first_day - timedelta(days=1)
        next_month = (first_day.replace(day=28) + timedelta(days=4)).replace(day=1)
        context.update(
            {
                "calendar_weeks": weeks,
                "calendar_weekdays": ["一", "二", "三", "四", "五", "六", "日"],
                "calendar_month_label": f"{year}年{month}月",
                "calendar_prev_query": _calendar_query(prev_month.year, prev_month.month),
                "calendar_next_query": _calendar_query(next_month.year, next_month.month),
                "calendar_month_param": f"{year}-{month:02d}",
                "calendar_undated_count": undated_count,
            }
        )
    return render_template("initiatives/task_list.html", **context)


@tasks_bp.route("/initiatives/<int:pk>/tasks/export/")
@login_required
def task_export(pk):
    initiative = get_or_404(Initiative, pk)
    tasks = list(db.session.scalars(_filtered_tasks(initiative, request.args)))
    content = export_tasks_xlsx(tasks)
    response = Response(
        content,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response.headers["Content-Disposition"] = (
        f'attachment; filename="specialmgmt-tasks-{initiative.id}.xlsx"'
    )
    return response


def _annotate_progress_images(entries, group_prefix):
    entries = list(entries)
    log_ids = [entry.id for entry in entries]
    images_by_log = {}
    if log_ids:
        attachments = db.session.scalars(
            select(Attachment)
            .where(
                Attachment.target_type == "activity_log",
                Attachment.target_id.in_(log_ids),
                Attachment.is_image == True,  # noqa: E712
            )
            .order_by(Attachment.uploaded_at, Attachment.id)
        )
        for attachment in attachments:
            images_by_log.setdefault(attachment.target_id, []).append(
                {
                    "attachment": attachment,
                    "preview_url": f"/attachments/{attachment.id}/preview/",
                    "download_url": f"/attachments/{attachment.id}/download/",
                }
            )
    for entry in entries:
        entry.progress_images = images_by_log.get(entry.id, [])
        entry.progress_image_group = f"{group_prefix}-{entry.id}"
    return entries


def _annotate_comment_images(threads, group_prefix):
    comments = []
    for root in threads:
        comments.append(root)
        comments.extend(getattr(root, "reply_items", []))
    comment_ids = [comment.id for comment in comments]
    images_by_comment = {}
    if comment_ids:
        attachments = db.session.scalars(
            select(Attachment)
            .where(
                Attachment.target_type == "comment",
                Attachment.target_id.in_(comment_ids),
                Attachment.is_image == True,  # noqa: E712
            )
            .order_by(Attachment.uploaded_at, Attachment.id)
        )
        for attachment in attachments:
            images_by_comment.setdefault(attachment.target_id, []).append(
                {
                    "attachment": attachment,
                    "preview_url": f"/attachments/{attachment.id}/preview/",
                    "download_url": f"/attachments/{attachment.id}/download/",
                }
            )
    for comment in comments:
        comment.images = images_by_comment.get(comment.id, [])
        comment.image_group = f"{group_prefix}-comment-{comment.id}"
    return threads


def _progress_groups(entries):
    today = local_today()
    yesterday = today - timedelta(days=1)
    groups = []
    for entry in entries:
        local_moment = to_local(entry.created_at)
        day = local_moment.date()
        if day == today:
            label = "今天"
        elif day == yesterday:
            label = "昨天"
        elif day.year == today.year:
            label = f"{day.month}月{day.day}日"
        else:
            label = f"{day.year}年{day.month}月{day.day}日"
        if not groups or groups[-1]["date"] != day:
            groups.append({"date": day, "label": label, "entries": []})
        groups[-1]["entries"].append(entry)
    return groups


def _parse_progress_limit(raw, default=TASK_DRAWER_PROGRESS_PAGE_SIZE):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = default
    return max(1, min(value, TASK_DRAWER_PROGRESS_MAX))


def _progress_entries(task, limit):
    base_where = (
        ActivityLog.entity_type == "task",
        ActivityLog.entity_id == task.id,
        ActivityLog.action == "progress_updated",
    )
    total_count = db.session.scalar(
        select(func.count()).select_from(ActivityLog).where(*base_where)
    ) or 0
    entries = list(
        db.session.scalars(
            select(ActivityLog)
            .where(*base_where)
            .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
            .limit(limit)
        )
    )
    entries = _annotate_progress_images(entries, "drawer")
    return entries, total_count


def _progress_feed_data(task, limit):
    entries, total_count = _progress_entries(task, limit)
    loaded_count = len(entries)
    return {
        "progress_groups": _progress_groups(entries),
        "progress_total_count": total_count,
        "progress_loaded_count": loaded_count,
        "progress_limit": limit,
        "progress_has_more": loaded_count < total_count,
    }


def _mentionable_users(task):
    users = {}
    memberships = db.session.scalars(
        select(Membership).where(Membership.initiative_id == task.initiative_id)
    )
    for membership in memberships:
        if membership.user and membership.user.is_active:
            users[membership.user_id] = membership.user
    if task.assignee_id and task.assignee and task.assignee.is_active:
        users[task.assignee_id] = task.assignee
    ordered = sorted(users.values(), key=lambda user: (user.label.casefold(), user.id))
    return [
        {"id": user.id, "label": user.label, "username": user.username, "token": f"@{user.label}"}
        for user in ordered
    ]


def _apply_comment_context(context, task, mention_users, return_to, group_prefix):
    context.update(
        comment_context(
            task=task,
            user=current_user,
            mention_users=mention_users,
            return_to=return_to,
        )
    )
    _annotate_comment_images(context["comment_threads"], group_prefix)
    return context


def _format_datetime(value):
    if not value:
        return ""
    return to_local(value).strftime("%Y-%m-%d %H:%M")


def _drawer_context(task, limit):
    initiative = task.initiative
    can_edit = can_edit_task(current_user, task)
    can_update = can_update_task_progress(current_user, task)
    return_to = _safe_next(
        request,
        request.form.get("next") or _param(request.args, "next"),
    )
    if not return_to:
        return_to = f"/initiatives/{initiative.id}/tasks/"
    attachments, attachment_total = attachment_items_for_target(
        task, current_user, limit=4
    )
    mention_users = _mentionable_users(task)
    context = {
        "task": task,
        "initiative": initiative,
        "can_edit": can_edit,
        "can_update": can_update,
        "return_to": return_to,
        "edit_form": TaskEditForm(initiative=initiative, task=task) if can_edit else None,
        "progress_form": (
            TaskProgressForm(data={"status": task.status, "progress": task.progress})
            if can_update
            else None
        ),
        "mention_users": mention_users,
        "attachments": attachments,
        "attachment_images": [item for item in attachments if item["is_image"]],
        "attachment_files": [item for item in attachments if not item["is_image"]],
        "attachment_total": attachment_total,
        "attachment_more_count": max(0, attachment_total - len(attachments)),
        "can_quick_complete": can_update
        and task.status not in (TaskStatus.DONE, TaskStatus.CANCELLED),
    }
    context.update(_progress_feed_data(task, limit))
    context.update(reminder_context(task, current_user))
    _apply_comment_context(context, task, mention_users, return_to, "drawer")
    context["comment_scope"] = "drawer"
    return context


def _drawer_progress_json(task, message):
    limit = _parse_progress_limit(request.form.get("limit"))
    context = _drawer_context(task, limit)
    summary_html = render_template("initiatives/_task_drawer_summary.html", **context)
    feed_html = render_template("initiatives/_progress_feed_items.html", **context)
    return {
        "ok": True,
        "task_id": task.id,
        "message": message,
        "summary_html": summary_html,
        "feed_html": feed_html,
        "status": task.status,
        "status_label": task.status_label,
        "progress": task.progress,
        "updated_at": _format_datetime(task.updated_at),
        "total_count": context["progress_total_count"],
        "loaded_count": context["progress_loaded_count"],
        "limit": context["progress_limit"],
        "has_more": context["progress_has_more"],
        "can_quick_complete": context["can_quick_complete"],
    }


@tasks_bp.route("/tasks/<int:pk>/")
@login_required
def task_detail(pk):
    task = get_or_404(Task, pk)
    initiative = task.initiative
    can_edit = can_edit_task(current_user, task)
    timeline = list(
        db.session.scalars(
            select(ActivityLog)
            .where(ActivityLog.entity_type == "task", ActivityLog.entity_id == task.id)
            .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        )
    )
    timeline = _annotate_progress_images(timeline, "timeline")
    for entry in timeline:
        entry.target_url = ""
    attachments, _ = attachment_items_for_target(task, current_user)
    mention_users = _mentionable_users(task)
    context = {
        "task": task,
        "initiative": initiative,
        "timeline": timeline,
        "progress_form": TaskProgressForm(
            data={"status": task.status, "progress": task.progress}
        ),
        "can_edit": can_edit,
        "can_update": can_update_task_progress(current_user, task),
        "attachments": attachments,
        "attachment_images": [item for item in attachments if item["is_image"]],
        "attachment_files": [item for item in attachments if not item["is_image"]],
        "attachment_group": f"task-{task.id}",
        "can_upload_attachment": can_upload_attachment(current_user, task),
        "attachment_target_type": "task",
        "attachment_target_id": task.id,
        "return_to": request.full_path.rstrip("?"),
    }
    context.update(reminder_context(task, current_user))
    _apply_comment_context(
        context, task, mention_users, context["return_to"], "detail"
    )
    return render_template("initiatives/task_detail.html", **context)


@tasks_bp.route("/tasks/<int:pk>/drawer/")
@login_required
def task_drawer(pk):
    task = get_or_404(Task, pk)
    limit = _parse_progress_limit(request.args.get("limit"))
    return render_template("initiatives/_task_drawer.html", **_drawer_context(task, limit))


@tasks_bp.route("/tasks/<int:pk>/progress-feed/")
@login_required
def task_progress_feed(pk):
    task = get_or_404(Task, pk)
    limit = _parse_progress_limit(request.args.get("limit"))
    data = _progress_feed_data(task, limit)
    html = render_template(
        "initiatives/_progress_feed_items.html", task=task, **data
    )
    return {
        "ok": True,
        "html": html,
        "total_count": data["progress_total_count"],
        "loaded_count": data["progress_loaded_count"],
        "limit": data["progress_limit"],
        "has_more": data["progress_has_more"],
    }


@tasks_bp.route("/tasks/<int:pk>/edit/", methods=["GET", "POST"])
@login_required
def task_edit(pk):
    task = get_or_404(Task, pk)
    initiative = task.initiative
    if not can_edit_task(current_user, task):
        raise PermissionError("无权编辑该任务")
    return_to = _safe_next(
        request,
        request.form.get("next") or _param(request.args, "next"),
    )
    form_error = ""
    if request.method == "POST":
        form = TaskEditForm(request.form, initiative=initiative, task=task)
        if form.validate():
            goal = db.session.get(Goal, form.goal.data) if form.goal.data else None
            assignee = (
                db.session.get(User, form.assignee.data) if form.assignee.data else None
            )
            try:
                update_task(
                    task=task,
                    actor=current_user,
                    title=form.title.data,
                    description=form.description.data or "",
                    goal=goal,
                    assignee=assignee,
                    priority=form.priority.data,
                    due_date=form.due_date.data,
                    status=form.status.data,
                    progress=form.progress.data,
                )
            except ValidationError as exc:
                form_error = "; ".join(exc.messages)
                flash(form_error, "error")
            else:
                flash("任务已更新", "success")
                if return_to:
                    return redirect(return_to)
                return redirect(url_for("tasks.task_detail", pk=pk))
        else:
            form_error = first_form_error(form)
            flash(form_error, "error")
    else:
        form = TaskEditForm(initiative=initiative, task=task)
    return render_template(
        "initiatives/task_form.html",
        form=form,
        task=task,
        initiative=initiative,
        return_to=return_to,
        form_error=form_error,
    )


@tasks_bp.route("/initiatives/<int:pk>/tasks/new/", methods=["GET", "POST"])
@login_required
def task_create(pk):
    initiative = get_or_404(Initiative, pk)
    if not can_edit_initiative(current_user, initiative):
        raise PermissionError("无权在该专项创建任务")
    if request.method == "POST":
        form = TaskCreateForm(request.form, initiative=initiative)
        if form.validate():
            goal = db.session.get(Goal, form.goal.data) if form.goal.data else None
            assignee = (
                db.session.get(User, form.assignee.data) if form.assignee.data else None
            )
            try:
                task = create_task(
                    initiative=initiative,
                    actor=current_user,
                    kind=TaskKind.OTHER,
                    title=form.title.data,
                    description=form.description.data or "",
                    goal=goal,
                    assignee=assignee,
                    priority=form.priority.data or "medium",
                    due_date=form.due_date.data,
                )
            except ValidationError as exc:
                flash("; ".join(exc.messages), "error")
            else:
                flash("任务已创建", "success")
                return redirect(url_for("tasks.task_detail", pk=task.id))
    else:
        form = TaskCreateForm(initiative=initiative)
    return render_template(
        "initiatives/task_form.html", form=form, initiative=initiative
    )


@tasks_bp.route("/tasks/<int:pk>/progress/", methods=["POST"])
@login_required
def task_progress(pk):
    task = get_or_404(Task, pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    form = TaskProgressForm(request.form)
    if form.validate():
        try:
            update_task_progress(
                task=task,
                actor=current_user,
                status=form.status.data,
                progress=form.progress.data,
                note=form.note.data or "",
                images=request.files.getlist("images"),
            )
        except ValidationError as exc:
            error = "; ".join(exc.messages)
            if is_ajax:
                from flask import jsonify

                return jsonify({"ok": False, "error": error}), 400
            flash(error, "error")
        except PermissionError as exc:
            if is_ajax:
                from flask import jsonify

                return jsonify({"ok": False, "error": str(exc) or "无权操作"}), 403
            raise
        else:
            if is_ajax:
                db.session.refresh(task)
                from flask import jsonify

                return jsonify(_drawer_progress_json(task, "进展已更新"))
            flash("进展已更新", "success")
    else:
        error = first_form_error(form)
        if is_ajax:
            from flask import jsonify

            return jsonify({"ok": False, "error": error}), 400
        flash(error, "error")
    next_raw = (request.form.get("next") or "").strip()
    if next_raw == "my":
        return redirect("/my-tasks/")
    next_url = _safe_next(request, next_raw)
    if next_url:
        return redirect(next_url)
    return redirect(url_for("tasks.task_detail", pk=pk))


@tasks_bp.route("/my-tasks/")
@login_required
def my_tasks():
    group = (request.args.get("group") or "").strip()
    if group not in ("overdue", "upcoming", "other", "done"):
        group = ""
    q = (request.args.get("q") or "").strip()
    show_all = request.args.get("show") == "all" or group == "done"
    query = (
        select(Task)
        .join(Initiative, Task.initiative_id == Initiative.id)
        .where(
            Task.assignee_id == current_user.id,
            Initiative.is_archived == False,  # noqa: E712
            Task.status != TaskStatus.CANCELLED,
        )
    )
    if q:
        pattern = f"%{q}%"
        query = query.where(
            or_(
                Task.title.ilike(pattern),
                Task.description.ilike(pattern),
                Initiative.name.ilike(pattern),
            )
        )
    tasks = list(
        db.session.scalars(
            query.order_by(Task.due_date.asc().nulls_last(), Task.created_at.desc())
        )
    )
    overdue_all = [t for t in tasks if t.is_overdue]
    upcoming_all = [t for t in tasks if not t.is_overdue and t.is_upcoming]
    done_all = [t for t in tasks if t.status == TaskStatus.DONE]
    other_all = [
        t
        for t in tasks
        if t.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
        and not t.is_overdue
        and not t.is_upcoming
    ]
    stats = {
        "pending": len(overdue_all) + len(upcoming_all) + len(other_all),
        "overdue": len(overdue_all),
        "upcoming": len(upcoming_all),
        "other": len(other_all),
        "done": len(done_all),
        "total": len(tasks),
    }
    if group:
        overdue = overdue_all if group == "overdue" else []
        upcoming = upcoming_all if group == "upcoming" else []
        other = other_all if group == "other" else []
        done = done_all if group == "done" else []
    else:
        overdue = overdue_all
        upcoming = upcoming_all
        other = other_all
        done = done_all if show_all else []
    for task in tasks:
        task.progress_form = TaskProgressForm(
            data={"status": task.status, "progress": task.progress}
        )
    if group:
        visible_count = len(overdue) + len(upcoming) + len(other) + len(done)
    elif show_all:
        visible_count = stats["total"]
    else:
        visible_count = stats["pending"]
    return render_template(
        "initiatives/my_tasks.html",
        overdue=overdue,
        upcoming=upcoming,
        other=other,
        done=done,
        show_all=show_all,
        stats=stats,
        visible_count=visible_count,
        filters={"q": q, "group": group},
        has_filter=bool(q or group),
    )


def _comment_payload(task, return_to, message):
    from flask import jsonify

    mention_users = _mentionable_users(task)
    context = {
        "task": task,
        "comment_mention_users": mention_users,
        "comment_scope": "drawer",
    }
    _apply_comment_context(context, task, mention_users, return_to, "drawer")
    html = render_template("initiatives/_task_comments.html", **context)
    return jsonify(
        {
            "ok": True,
            "html": html,
            "message": message,
            "watching": context["is_watching"],
            "watchers_count": len(context["watchers"]),
        }
    )


@tasks_bp.route("/tasks/<int:pk>/comments/add/", methods=["POST"])
@login_required
def task_comment_add(pk):
    from flask import jsonify

    task = get_or_404(Task, pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    return_to = _safe_next(request, request.form.get("next") or "") or f"/tasks/{task.id}/"
    parent = None
    parent_raw = (request.form.get("parent") or "").strip()
    try:
        if parent_raw:
            try:
                parent_id = int(parent_raw)
            except ValueError:
                raise ValidationError("回复的评论无效")
            parent = db.session.scalar(
                select(TaskComment).where(
                    TaskComment.id == parent_id, TaskComment.task_id == task.id
                )
            )
            if parent is None:
                raise ValidationError("回复的评论不存在")
        add_comment(
            task=task,
            actor=current_user,
            content=request.form.get("content") or "",
            parent=parent,
            images=request.files.getlist("images"),
        )
    except (ValidationError, PermissionError) as exc:
        error = "; ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc)
        error = error or "无权上传评论图片"
        if is_ajax:
            status_code = 400 if isinstance(exc, ValidationError) else 403
            return jsonify({"ok": False, "error": error}), status_code
        if isinstance(exc, PermissionError):
            raise
        flash(error, "error")
    else:
        message = "回复已发布" if parent is not None else "评论已发布"
        if is_ajax:
            return _comment_payload(task, return_to, message)
        flash(message, "success")
    return redirect(return_to)


@tasks_bp.route("/tasks/<int:pk>/watch/", methods=["POST"])
@login_required
def task_watch_toggle(pk):
    from flask import jsonify

    task = get_or_404(Task, pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    return_to = _safe_next(request, request.form.get("next") or "") or f"/tasks/{task.id}/"
    watching = toggle_watcher(task=task, user=current_user)
    message = "已关注任务" if watching else "已取消关注"
    if is_ajax:
        payload = _comment_payload(task, return_to, message)
        data = payload.get_json()
        data["watching"] = watching
        data["watchers_count"] = len(task.watchers)
        return jsonify(data)
    flash(message, "success")
    return redirect(return_to)


def _reminder_json(task, return_to, message):
    from flask import jsonify

    context = {"task": task, "return_to": return_to}
    context.update(reminder_context(task, current_user))
    html = render_template("initiatives/_task_reminders.html", **context)
    return jsonify({"ok": True, "html": html, "message": message})


@tasks_bp.route("/tasks/<int:pk>/reminders/add/", methods=["POST"])
@login_required
def task_reminder_add(pk):
    from flask import jsonify

    task = get_or_404(Task, pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    return_to = _safe_next(request, request.form.get("next") or "") or f"/tasks/{task.id}/"
    try:
        preset = (request.form.get("preset") or "").strip()
        if preset:
            offset = preset_offset_minutes(preset)
            if offset is None:
                raise ValidationError("提醒选项无效")
            add_reminder(task=task, actor=current_user, offset_minutes=offset)
        elif request.form.get("remind_at"):
            remind_at = parse_reminder_datetime(request.form.get("remind_at"))
            add_reminder(task=task, actor=current_user, remind_at=remind_at)
        else:
            raise ValidationError("请选择提醒时间")
    except PermissionError as exc:
        if is_ajax:
            return jsonify({"ok": False, "error": str(exc)}), 403
        raise
    except ValidationError as exc:
        error = "; ".join(exc.messages)
        if is_ajax:
            return jsonify({"ok": False, "error": error}), 400
        flash(error, "error")
    else:
        if is_ajax:
            return _reminder_json(task, return_to, "提醒已添加")
        flash("提醒已添加", "success")
    return redirect(return_to)


@tasks_bp.route("/tasks/<int:pk>/reminders/<int:reminder_id>/delete/", methods=["POST"])
@login_required
def task_reminder_delete(pk, reminder_id):
    from flask import jsonify

    task = get_or_404(Task, pk)
    reminder = get_or_404(TaskReminder, reminder_id)
    if reminder.task_id != task.id:
        from flask import abort

        abort(404)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    return_to = _safe_next(request, request.form.get("next") or "") or f"/tasks/{task.id}/"
    try:
        delete_reminder(reminder=reminder, actor=current_user)
    except PermissionError as exc:
        if is_ajax:
            return jsonify({"ok": False, "error": str(exc)}), 403
        raise
    except ValidationError as exc:
        error = "; ".join(exc.messages)
        if is_ajax:
            return jsonify({"ok": False, "error": error}), 400
        flash(error, "error")
    else:
        if is_ajax:
            return _reminder_json(task, return_to, "提醒已移除")
        flash("提醒已移除", "success")
    return redirect(return_to)
