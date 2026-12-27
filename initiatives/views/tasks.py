from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from initiatives.forms import (
    TaskCreateForm,
    TaskEditForm,
    TaskProgressForm,
    active_user_queryset,
)
from initiatives.models import ActivityLog, Attachment, Initiative, Task, TaskKind, TaskStatus
from initiatives.services.exports import export_tasks_xlsx
from initiatives.services.permissions import (
    can_delete_attachment,
    can_edit_initiative,
    can_edit_task,
    can_update_task_progress,
    can_upload_attachment,
)
from initiatives.services.tasks import create_task, update_task, update_task_progress

TASK_LIST_PAGE_SIZE = 50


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

    if _param(params, "overdue") == "1":
        queryset = queryset.filter(due_date__lt=timezone.localdate()).exclude(
            status__in=[TaskStatus.DONE, TaskStatus.CANCELLED]
        )

    q = _param(params, "q")
    if q:
        queryset = queryset.filter(Q(title__icontains=q) | Q(description__icontains=q))

    if _param(params, "sort") == "due":
        queryset = queryset.order_by(F("due_date").asc(nulls_last=True), "-created_at")
    else:
        queryset = queryset.order_by("-updated_at")
    return queryset


@login_required
def task_list(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    queryset = _filtered_tasks(initiative, request.GET)
    paginator = Paginator(queryset, TASK_LIST_PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))
    filters = dict(request.GET.items())
    context = {
        "initiative": initiative,
        "page_obj": page_obj,
        "tasks": page_obj.object_list,
        "filters": filters,
        "assignee_options": active_user_queryset(),
        "can_edit": can_edit_initiative(request.user, initiative),
    }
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
    timeline = (
        ActivityLog.objects.filter(entity_type="task", entity_id=task.pk)
        .select_related("actor")
        .order_by("-created_at", "-id")
    )
    attachments = [
        {"attachment": attachment, "can_delete": can_delete_attachment(request.user, attachment)}
        for attachment in Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(task),
            object_id=task.pk,
        )
        .select_related("uploaded_by")
        .order_by("-uploaded_at")
    ]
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
        "can_upload_attachment": can_upload_attachment(request.user, task),
        "attachment_target_type": "task",
        "attachment_target_id": task.pk,
    }
    if can_edit:
        context["edit_form"] = TaskEditForm(instance=task, initiative=initiative)
    return render(request, "initiatives/task_detail.html", context)


@login_required
def task_edit(request, pk):
    task = get_object_or_404(Task.objects.select_related("initiative"), pk=pk)
    initiative = task.initiative
    if not can_edit_task(request.user, task):
        raise PermissionDenied("无权编辑该任务")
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
                return redirect("task_detail", pk=pk)
    else:
        form = TaskEditForm(instance=task, initiative=initiative)
    context = {"form": form, "task": task, "initiative": initiative}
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


@login_required
@require_http_methods(["POST"])
def task_progress(request, pk):
    task = get_object_or_404(Task.objects.select_related("initiative"), pk=pk)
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
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "进展已更新")
    else:
        messages.error(request, _first_error(form))
    if request.POST.get("next") == "my":
        return redirect("/my-tasks/")
    return redirect("task_detail", pk=pk)


@login_required
def my_tasks(request):
    show_all = request.GET.get("show") == "all"
    queryset = (
        Task.objects.filter(assignee=request.user, initiative__is_archived=False)
        .exclude(status=TaskStatus.CANCELLED)
        .select_related("initiative", "goal", "meeting", "assignee")
    )
    if not show_all:
        queryset = queryset.exclude(status=TaskStatus.DONE)
    tasks = list(queryset.order_by(F("due_date").asc(nulls_last=True), "-created_at"))
    overdue = [t for t in tasks if t.is_overdue]
    upcoming = [t for t in tasks if not t.is_overdue and t.is_upcoming]
    done = [t for t in tasks if t.status == TaskStatus.DONE]
    other = [
        t
        for t in tasks
        if t.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
        and not t.is_overdue
        and not t.is_upcoming
    ]
    for task in tasks:
        task.progress_form = TaskProgressForm(
            initial={"status": task.status, "progress": task.progress},
            auto_id=f"task_{task.pk}_%s",
        )
    context = {
        "overdue": overdue,
        "upcoming": upcoming,
        "other": other,
        "done": done,
        "show_all": show_all,
    }
    return render(request, "initiatives/my_tasks.html", context)
