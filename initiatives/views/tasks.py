from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from initiatives.forms import active_user_queryset
from initiatives.models import Initiative, TaskKind, TaskStatus
from initiatives.services.exports import export_tasks_xlsx
from initiatives.services.permissions import can_edit_initiative

TASK_LIST_PAGE_SIZE = 50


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
