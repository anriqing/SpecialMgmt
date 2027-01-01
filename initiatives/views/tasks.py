import calendar
from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods

from initiatives.forms import (
    TaskCreateForm,
    TaskEditForm,
    TaskProgressForm,
    active_user_queryset,
)
from initiatives.models import (
    ActivityLog,
    Attachment,
    Initiative,
    Membership,
    Task,
    TaskComment,
    TaskKind,
    TaskReminder,
    TaskStatus,
)
from initiatives.services.comments import add_comment, comment_context, toggle_watcher
from initiatives.services.exports import export_tasks_xlsx
from initiatives.services.permissions import (
    can_delete_attachment,
    can_edit_initiative,
    can_edit_task,
    can_update_task_progress,
    can_upload_attachment,
)
from initiatives.services.reminders import (
    add_reminder,
    delete_reminder,
    parse_reminder_datetime,
    preset_offset_minutes,
    reminder_context,
)
from initiatives.services.tasks import create_task, update_task, update_task_progress

User = get_user_model()

TASK_LIST_PAGE_SIZE = 50
TASK_DRAWER_PROGRESS_PAGE_SIZE = 8
TASK_DRAWER_PROGRESS_MAX = 100


def _first_error(form) -> str:
    for field, errors in form.errors.items():
        if errors:
            return errors[0]
    return "提交内容无效"


def _param(params, key) -> str:
    value = params.get(key, "")
    if value is None:
        return ""
    return str(value).strip()


def _safe_next(request, candidate: str) -> str:
    candidate = (candidate or "").strip()
    if not candidate or not candidate.startswith("/") or candidate.startswith("//"):
        return ""
    if url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return ""


def _filtered_tasks(initiative, params):
    queryset = initiative.tasks.select_related("goal", "meeting", "assignee", "initiative")

    kind = _param(params, "kind")
    if kind in TaskKind.values:
        queryset = queryset.filter(kind=kind)

    status = _param(params, "status")
    if status in TaskStatus.values:
        queryset = queryset.filter(status=status)

    assignee_raw = _param(params, "assignee")
    if assignee_raw:
        try:
            assignee_id = int(assignee_raw)
        except ValueError:
            assignee_id = None
        if assignee_id is not None:
            queryset = queryset.filter(assignee_id=assignee_id)

    goal_raw = _param(params, "goal")
    if goal_raw == "none":
        queryset = queryset.filter(goal__isnull=True)
    elif goal_raw:
        try:
            goal_id = int(goal_raw)
        except ValueError:
            goal_id = None
        if goal_id is not None:
            queryset = queryset.filter(goal_id=goal_id)

    today = timezone.localdate()
    if _param(params, "overdue") == "1":
        queryset = queryset.filter(due_date__lt=today).exclude(
            status__in=[TaskStatus.DONE, TaskStatus.CANCELLED]
        )
    if _param(params, "upcoming") == "1":
        queryset = queryset.filter(
            due_date__gte=today,
            due_date__lte=today + timedelta(days=settings.REMINDER_DAYS_BEFORE),
        ).exclude(status__in=[TaskStatus.DONE, TaskStatus.CANCELLED])

    q = _param(params, "q")
    if q:
        queryset = queryset.filter(Q(title__icontains=q) | Q(description__icontains=q))

    if _param(params, "sort") == "due":
        queryset = queryset.order_by(F("due_date").asc(nulls_last=True), "-created_at")
    else:
        queryset = queryset.order_by("-updated_at")
    return queryset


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
    today = timezone.localdate()
    return today.year, today.month


def _calendar_query(request, year, month):
    params = request.GET.copy()
    params["view"] = "calendar"
    params["month"] = f"{year}-{month:02d}"
    params.pop("page", None)
    return params.urlencode()


@login_required
def task_list(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    queryset = _filtered_tasks(initiative, request.GET)
    current_view = _param(request.GET, "view")
    if current_view not in ("list", "board", "calendar"):
        current_view = "list"

    filter_params = request.GET.copy()
    for key in ("view", "page", "month"):
        filter_params.pop(key, None)
    filter_query = filter_params.urlencode()

    context = {
        "initiative": initiative,
        "filters": dict(request.GET.items()),
        "assignee_options": active_user_queryset(),
        "goal_options": initiative.goals.all(),
        "can_edit": can_edit_initiative(request.user, initiative),
        "current_view": current_view,
        "filter_query": filter_query,
    }

    if current_view == "list":
        paginator = Paginator(queryset, TASK_LIST_PAGE_SIZE)
        page_obj = paginator.get_page(request.GET.get("page"))
        context.update(
            {
                "page_obj": page_obj,
                "tasks": page_obj.object_list,
                "result_count": paginator.count,
                "calendar_month_param": "",
            }
        )
    else:
        tasks = list(queryset[:500])
        context.update({"page_obj": None, "tasks": tasks, "result_count": len(tasks)})

    if current_view == "board":
        board_map = {value: [] for value, _ in TaskStatus.choices}
        for task in context["tasks"]:
            task.board_can_update = can_update_task_progress(request.user, task)
            board_map.setdefault(task.status, []).append(task)
        context["board_columns"] = [
            {"value": value, "label": label, "tasks": board_map.get(value, [])}
            for value, label in TaskStatus.choices
        ]
        context["calendar_month_param"] = ""

    if current_view == "calendar":
        year, month = _parse_calendar_month(_param(request.GET, "month"))
        today = timezone.localdate()
        tasks_by_day = {}
        undated_count = 0
        for task in context["tasks"]:
            if task.due_date is None:
                undated_count += 1
                continue
            tasks_by_day.setdefault(task.due_date, []).append(task)
        weeks = []
        for week in calendar.Calendar(firstweekday=0).monthdatescalendar(year, month):
            cells = []
            for day in week:
                cells.append(
                    {
                        "date": day,
                        "in_month": day.month == month,
                        "is_today": day == today,
                        "tasks": tasks_by_day.get(day, []),
                    }
                )
            weeks.append(cells)
        first_day = date(year, month, 1)
        prev_month = first_day - timedelta(days=1)
        next_month = (first_day.replace(day=28) + timedelta(days=4)).replace(day=1)
        month_param = f"{year}-{month:02d}"
        context.update(
            {
                "calendar_weeks": weeks,
                "calendar_weekdays": ["一", "二", "三", "四", "五", "六", "日"],
                "calendar_month_label": f"{year}年{month}月",
                "calendar_prev_query": _calendar_query(request, prev_month.year, prev_month.month),
                "calendar_next_query": _calendar_query(request, next_month.year, next_month.month),
                "calendar_month_param": month_param,
                "calendar_undated_count": undated_count,
            }
        )

    return render(request, "initiatives/task_list.html", context)


@login_required
def task_export(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    content = export_tasks_xlsx(_filtered_tasks(initiative, request.GET))
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="specialmgmt-tasks-{initiative.pk}.xlsx"'
    )
    return response


@login_required
def task_detail(request, pk):
    task = get_object_or_404(
        Task.objects.select_related("initiative", "goal", "meeting", "assignee", "created_by"),
        pk=pk,
    )
    initiative = task.initiative
    can_edit = can_edit_task(request.user, task)
    timeline = _annotate_progress_images(
        ActivityLog.objects.filter(entity_type="task", entity_id=task.pk)
        .select_related("actor")
        .order_by("-created_at", "-id"),
        "timeline",
    )
    attachments, _ = _attachment_items(request, task)
    context = {
        "task": task,
        "initiative": initiative,
        "timeline": timeline,
        "progress_form": TaskProgressForm(
            initial={"status": task.status, "progress": task.progress}
        ),
        "can_edit": can_edit,
        "can_update": can_update_task_progress(request.user, task),
        "attachments": attachments,
        "attachment_images": [item for item in attachments if item["is_image"]],
        "attachment_files": [item for item in attachments if not item["is_image"]],
        "can_upload_attachment": can_upload_attachment(request.user, task),
        "attachment_target_type": "task",
        "attachment_target_id": task.pk,
        "return_to": request.get_full_path(),
    }
    context.update(reminder_context(task, request.user))
    context.update(
        comment_context(
            task=task,
            user=request.user,
            mention_users=_mentionable_users(task),
            return_to=request.get_full_path(),
        )
    )
    _annotate_comment_images(context["comment_threads"], "detail")
    if can_edit:
        context["edit_form"] = TaskEditForm(instance=task, initiative=initiative)
    return render(request, "initiatives/task_detail.html", context)


def _parse_progress_limit(raw, default=TASK_DRAWER_PROGRESS_PAGE_SIZE) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = default
    return max(1, min(value, TASK_DRAWER_PROGRESS_MAX))


def _annotate_progress_images(entries, group_prefix: str):
    entries = list(entries)
    log_ids = [entry.pk for entry in entries]
    images_by_log = {}
    if log_ids:
        content_type = ContentType.objects.get_for_model(ActivityLog)
        attachments = (
            Attachment.objects.filter(
                content_type=content_type,
                object_id__in=log_ids,
                is_image=True,
            )
            .select_related("uploaded_by")
            .order_by("uploaded_at", "id")
        )
        for attachment in attachments:
            images_by_log.setdefault(attachment.object_id, []).append(
                {
                    "attachment": attachment,
                    "preview_url": reverse("attachment_preview", args=[attachment.pk]),
                    "download_url": reverse("attachment_download", args=[attachment.pk]),
                }
            )
    for entry in entries:
        entry.progress_images = images_by_log.get(entry.pk, [])
        entry.progress_image_group = f"{group_prefix}-{entry.pk}"
    return entries


def _annotate_comment_images(threads, group_prefix: str):
    comments = []
    for root in threads:
        comments.append(root)
        comments.extend(getattr(root, "reply_items", []))
    comment_ids = [comment.pk for comment in comments]
    images_by_comment = {}
    if comment_ids:
        content_type = ContentType.objects.get_for_model(TaskComment)
        attachments = (
            Attachment.objects.filter(
                content_type=content_type,
                object_id__in=comment_ids,
                is_image=True,
            )
            .select_related("uploaded_by")
            .order_by("uploaded_at", "id")
        )
        for attachment in attachments:
            images_by_comment.setdefault(attachment.object_id, []).append(
                {
                    "attachment": attachment,
                    "preview_url": reverse("attachment_preview", args=[attachment.pk]),
                    "download_url": reverse("attachment_download", args=[attachment.pk]),
                }
            )
    for comment in comments:
        comment.images = images_by_comment.get(comment.pk, [])
        comment.image_group = f"{group_prefix}-comment-{comment.pk}"
    return threads


def _progress_groups(entries):
    today = timezone.localdate()
    yesterday = today - timedelta(days=1)
    groups = []
    for entry in entries:
        moment = entry.created_at
        if timezone.is_naive(moment):
            local_moment = moment
        else:
            local_moment = timezone.localtime(moment)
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


def _progress_feed_data(task, limit: int) -> dict:
    queryset = (
        ActivityLog.objects.filter(
            entity_type="task",
            entity_id=task.pk,
            action="progress_updated",
        )
        .select_related("actor")
        .order_by("-created_at", "-id")
    )
    total_count = queryset.count()
    entries = _annotate_progress_images(queryset[:limit], "drawer")
    loaded_count = len(entries)
    return {
        "progress_groups": _progress_groups(entries),
        "progress_total_count": total_count,
        "progress_loaded_count": loaded_count,
        "progress_limit": limit,
        "progress_has_more": loaded_count < total_count,
    }


def _mentionable_users(task) -> list[dict]:
    users = {}
    memberships = (
        Membership.objects.filter(initiative=task.initiative, user__is_active=True)
        .select_related("user")
    )
    for membership in memberships:
        users[membership.user_id] = membership.user
    if task.assignee_id and task.assignee and task.assignee.is_active:
        users[task.assignee_id] = task.assignee
    ordered = sorted(users.values(), key=lambda user: (user.label.casefold(), user.pk))
    return [
        {"id": user.pk, "label": user.label, "username": user.username, "token": f"@{user.label}"}
        for user in ordered
    ]


def _format_datetime(value) -> str:
    if not value:
        return ""
    moment = timezone.localtime(value) if timezone.is_aware(value) else value
    return moment.strftime("%Y-%m-%d %H:%M")


def _attachment_items(request, task, limit=None):
    queryset = (
        Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(task),
            object_id=task.pk,
        )
        .select_related("uploaded_by")
        .order_by("-uploaded_at")
    )
    total = queryset.count()
    attachments = list(queryset[:limit] if limit is not None else queryset)
    items = []
    for attachment in attachments:
        is_image = attachment.is_image
        items.append(
            {
                "attachment": attachment,
                "can_delete": can_delete_attachment(request.user, attachment),
                "is_image": is_image,
                "preview_url": (
                    reverse("attachment_preview", args=[attachment.pk]) if is_image else ""
                ),
                "download_url": reverse("attachment_download", args=[attachment.pk]),
            }
        )
    return items, total


def _drawer_context(request, task, limit: int) -> dict:
    initiative = task.initiative
    can_edit = can_edit_task(request.user, task)
    can_update = can_update_task_progress(request.user, task)
    return_to = _safe_next(
        request,
        request.POST.get("next") or _param(request.GET, "next"),
    )
    if not return_to:
        return_to = reverse("task_list", args=[initiative.pk])
    attachments, attachment_total = _attachment_items(request, task, limit=4)
    mention_users = _mentionable_users(task)
    context = {
        "task": task,
        "initiative": initiative,
        "can_edit": can_edit,
        "can_update": can_update,
        "return_to": return_to,
        "edit_form": TaskEditForm(instance=task, initiative=initiative) if can_edit else None,
        "progress_form": (
            TaskProgressForm(
                initial={"status": task.status, "progress": task.progress},
                auto_id="progress_%s",
            )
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
    context.update(reminder_context(task, request.user))
    context.update(
        comment_context(
            task=task,
            user=request.user,
            mention_users=mention_users,
            return_to=return_to,
        )
    )
    _annotate_comment_images(context["comment_threads"], "drawer")
    context["comment_scope"] = "drawer"
    return context


def _drawer_progress_json(request, task, message: str) -> JsonResponse:
    limit = _parse_progress_limit(request.POST.get("limit"))
    context = _drawer_context(request, task, limit)
    summary_html = render_to_string(
        "initiatives/_task_drawer_summary.html", context, request=request
    )
    feed_html = render_to_string(
        "initiatives/_progress_feed_items.html", context, request=request
    )
    return JsonResponse(
        {
            "ok": True,
            "task_id": task.pk,
            "message": message,
            "summary_html": summary_html,
            "feed_html": feed_html,
            "status": task.status,
            "status_label": task.get_status_display(),
            "progress": task.progress,
            "updated_at": _format_datetime(task.updated_at),
            "total_count": context["progress_total_count"],
            "loaded_count": context["progress_loaded_count"],
            "limit": context["progress_limit"],
            "has_more": context["progress_has_more"],
            "can_quick_complete": context["can_quick_complete"],
        }
    )


@login_required
def task_drawer(request, pk):
    task = get_object_or_404(
        Task.objects.select_related("initiative", "goal", "meeting", "assignee", "created_by"),
        pk=pk,
    )
    limit = _parse_progress_limit(request.GET.get("limit"))
    return render(request, "initiatives/_task_drawer.html", _drawer_context(request, task, limit))


@login_required
def task_progress_feed(request, pk):
    task = get_object_or_404(Task.objects.select_related("initiative"), pk=pk)
    limit = _parse_progress_limit(request.GET.get("limit"))
    data = _progress_feed_data(task, limit)
    html = render_to_string(
        "initiatives/_progress_feed_items.html",
        {"task": task, **data},
        request=request,
    )
    return JsonResponse(
        {
            "ok": True,
            "html": html,
            "total_count": data["progress_total_count"],
            "loaded_count": data["progress_loaded_count"],
            "limit": data["progress_limit"],
            "has_more": data["progress_has_more"],
        }
    )


@login_required
def task_edit(request, pk):
    task = get_object_or_404(Task.objects.select_related("initiative"), pk=pk)
    initiative = task.initiative
    if not can_edit_task(request.user, task):
        raise PermissionDenied("无权编辑该任务")
    return_to = _safe_next(
        request,
        request.POST.get("next") or request.GET.get("next") or "",
    )
    if request.method == "POST":
        form = TaskEditForm(
            request.POST, instance=Task.objects.get(pk=pk), initiative=initiative
        )
        if form.is_valid():
            cd = form.cleaned_data
            fresh = Task.objects.get(pk=pk)
            try:
                update_task(
                    task=fresh,
                    actor=request.user,
                    title=cd["title"],
                    description=cd["description"],
                    goal=cd["goal"],
                    assignee=cd["assignee"],
                    priority=cd["priority"],
                    due_date=cd["due_date"],
                    status=cd["status"],
                    progress=cd["progress"],
                )
            except ValidationError as exc:
                form.add_error(None, "; ".join(exc.messages))
            else:
                messages.success(request, "任务已更新")
                if return_to:
                    return redirect(return_to)
                return redirect("task_detail", pk=pk)
    else:
        form = TaskEditForm(instance=task, initiative=initiative)
    context = {
        "form": form,
        "task": task,
        "initiative": initiative,
        "return_to": return_to,
    }
    return render(request, "initiatives/task_form.html", context)


@login_required
def task_create(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    if not can_edit_initiative(request.user, initiative):
        raise PermissionDenied("无权在该专项创建任务")
    if request.method == "POST":
        form = TaskCreateForm(request.POST, initiative=initiative)
        if form.is_valid():
            cd = form.cleaned_data
            try:
                task = create_task(
                    initiative=initiative,
                    actor=request.user,
                    kind=TaskKind.OTHER,
                    title=cd["title"],
                    description=cd["description"],
                    goal=cd["goal"],
                    assignee=cd["assignee"],
                    priority=cd["priority"],
                    due_date=cd["due_date"],
                )
            except ValidationError as exc:
                form.add_error(None, "; ".join(exc.messages))
            else:
                messages.success(request, "任务已创建")
                return redirect("task_detail", pk=task.pk)
    else:
        form = TaskCreateForm(initiative=initiative)
    context = {"form": form, "initiative": initiative}
    return render(request, "initiatives/task_form.html", context)


def _comment_payload(request, task, return_to: str, message: str) -> dict:
    mention_users = _mentionable_users(task)
    context = {
        "task": task,
        "comment_mention_users": mention_users,
        "comment_scope": "drawer",
    }
    context.update(
        comment_context(
            task=task,
            user=request.user,
            mention_users=mention_users,
            return_to=return_to,
        )
    )
    _annotate_comment_images(context["comment_threads"], "drawer")
    html = render_to_string("initiatives/_task_comments.html", context, request=request)
    return {
        "ok": True,
        "html": html,
        "message": message,
        "watching": context["is_watching"],
        "watchers_count": len(context["watchers"]),
    }


def _comment_json(request, task, return_to: str, message: str) -> JsonResponse:
    return JsonResponse(_comment_payload(request, task, return_to, message))


@login_required
@require_http_methods(["POST"])
def task_comment_add(request, pk):
    task = get_object_or_404(Task.objects.select_related("initiative"), pk=pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    return_to = _safe_next(request, request.POST.get("next") or "") or reverse(
        "task_detail", args=[task.pk]
    )
    parent = None
    parent_raw = (request.POST.get("parent") or "").strip()
    try:
        if parent_raw:
            try:
                parent_id = int(parent_raw)
            except ValueError:
                raise ValidationError("回复的评论无效")
            parent = TaskComment.objects.filter(pk=parent_id, task=task).first()
            if parent is None:
                raise ValidationError("回复的评论不存在")
        add_comment(
            task=task,
            actor=request.user,
            content=request.POST.get("content") or "",
            parent=parent,
            images=request.FILES.getlist("images"),
        )
    except ValidationError as exc:
        error = "; ".join(exc.messages)
        if is_ajax:
            return JsonResponse({"ok": False, "error": error}, status=400)
        messages.error(request, error)
    else:
        message = "回复已发布" if parent is not None else "评论已发布"
        if is_ajax:
            return _comment_json(request, task, return_to, message)
        messages.success(request, message)
    return redirect(return_to)


@login_required
@require_http_methods(["POST"])
def task_watch_toggle(request, pk):
    task = get_object_or_404(Task.objects.select_related("initiative"), pk=pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    return_to = _safe_next(request, request.POST.get("next") or "") or reverse(
        "task_detail", args=[task.pk]
    )
    watching = toggle_watcher(task=task, user=request.user)
    message = "已关注任务" if watching else "已取消关注"
    if is_ajax:
        payload = _comment_payload(request, task, return_to, message)
        payload["watching"] = watching
        payload["watchers_count"] = task.watchers.count()
        return JsonResponse(payload)
    messages.success(request, message)
    return redirect(return_to)


def _reminder_json(request, task, return_to: str, message: str) -> JsonResponse:
    context = {"task": task, "return_to": return_to}
    context.update(reminder_context(task, request.user))
    html = render_to_string("initiatives/_task_reminders.html", context, request=request)
    return JsonResponse({"ok": True, "html": html, "message": message})


@login_required
@require_http_methods(["POST"])
def task_reminder_add(request, pk):
    task = get_object_or_404(Task.objects.select_related("initiative"), pk=pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    return_to = _safe_next(request, request.POST.get("next") or "") or reverse(
        "task_detail", args=[task.pk]
    )
    try:
        preset = (request.POST.get("preset") or "").strip()
        if preset:
            offset = preset_offset_minutes(preset)
            if offset is None:
                raise ValidationError("提醒选项无效")
            add_reminder(task=task, actor=request.user, offset_minutes=offset)
        elif request.POST.get("remind_at"):
            remind_at = parse_reminder_datetime(request.POST.get("remind_at"))
            add_reminder(task=task, actor=request.user, remind_at=remind_at)
        else:
            raise ValidationError("请选择提醒时间")
    except PermissionDenied as exc:
        if is_ajax:
            return JsonResponse({"ok": False, "error": str(exc)}, status=403)
        raise
    except ValidationError as exc:
        error = "; ".join(exc.messages)
        if is_ajax:
            return JsonResponse({"ok": False, "error": error}, status=400)
        messages.error(request, error)
    else:
        if is_ajax:
            return _reminder_json(request, task, return_to, "提醒已添加")
        messages.success(request, "提醒已添加")
    return redirect(return_to)


@login_required
@require_http_methods(["POST"])
def task_reminder_delete(request, pk, reminder_id):
    task = get_object_or_404(Task.objects.select_related("initiative"), pk=pk)
    reminder = get_object_or_404(TaskReminder, pk=reminder_id, task=task)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    return_to = _safe_next(request, request.POST.get("next") or "") or reverse(
        "task_detail", args=[task.pk]
    )
    try:
        delete_reminder(reminder=reminder, actor=request.user)
    except PermissionDenied as exc:
        if is_ajax:
            return JsonResponse({"ok": False, "error": str(exc)}, status=403)
        raise
    except ValidationError as exc:
        error = "; ".join(exc.messages)
        if is_ajax:
            return JsonResponse({"ok": False, "error": error}, status=400)
        messages.error(request, error)
    else:
        if is_ajax:
            return _reminder_json(request, task, return_to, "提醒已移除")
        messages.success(request, "提醒已移除")
    return redirect(return_to)


@login_required
@require_http_methods(["POST"])
def task_progress(request, pk):
    task = get_object_or_404(Task.objects.select_related("initiative", "assignee"), pk=pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    form = TaskProgressForm(request.POST)
    if form.is_valid():
        cd = form.cleaned_data
        try:
            update_task_progress(
                task=task,
                actor=request.user,
                status=cd["status"],
                progress=cd["progress"],
                note=cd["note"],
                images=request.FILES.getlist("images"),
            )
        except ValidationError as exc:
            error = "; ".join(exc.messages)
            if is_ajax:
                return JsonResponse({"ok": False, "error": error}, status=400)
            messages.error(request, error)
        else:
            if is_ajax:
                task.refresh_from_db()
                return _drawer_progress_json(request, task, "进展已更新")
            messages.success(request, "进展已更新")
    else:
        error = _first_error(form)
        if is_ajax:
            return JsonResponse({"ok": False, "error": error}, status=400)
        messages.error(request, error)
    next_raw = (request.POST.get("next") or "").strip()
    if next_raw == "my":
        return redirect("/my-tasks/")
    next_url = _safe_next(request, next_raw)
    if next_url:
        return redirect(next_url)
    return redirect("task_detail", pk=pk)


@login_required
def my_tasks(request):
    group = (request.GET.get("group") or "").strip()
    if group not in ("overdue", "upcoming", "other", "done"):
        group = ""
    q = (request.GET.get("q") or "").strip()
    show_all = request.GET.get("show") == "all" or group == "done"

    queryset = (
        Task.objects.filter(assignee=request.user, initiative__is_archived=False)
        .exclude(status=TaskStatus.CANCELLED)
        .select_related("initiative", "goal", "meeting", "assignee")
    )
    if q:
        queryset = queryset.filter(
            Q(title__icontains=q) | Q(description__icontains=q) | Q(initiative__name__icontains=q)
        )
    tasks = list(queryset.order_by(F("due_date").asc(nulls_last=True), "-created_at"))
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
            initial={"status": task.status, "progress": task.progress},
            auto_id=f"task_{task.pk}_%s",
        )
    if group:
        visible_count = len(overdue) + len(upcoming) + len(other) + len(done)
    elif show_all:
        visible_count = stats["total"]
    else:
        visible_count = stats["pending"]
    context = {
        "overdue": overdue,
        "upcoming": upcoming,
        "other": other,
        "done": done,
        "show_all": show_all,
        "stats": stats,
        "visible_count": visible_count,
        "filters": {"q": q, "group": group},
        "has_filter": bool(q or group),
    }
    return render(request, "initiatives/my_tasks.html", context)
