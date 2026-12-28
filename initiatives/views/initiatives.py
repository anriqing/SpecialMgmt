from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from initiatives.forms import InitiativeCreateForm, InitiativeForm, OwnersForm
from initiatives.models import Attachment, Goal, Initiative, Meeting, Role, Task, TaskStatus
from initiatives.services.initiatives import (
    create_initiative,
    set_archived,
    update_initiative,
    update_owners,
)
from initiatives.services.permissions import (
    can_delete_attachment,
    can_edit_initiative,
    can_upload_attachment,
    get_role,
    is_system_admin,
)
from initiatives.services.progress import goal_progress, initiative_progress, task_stats

User = get_user_model()


@login_required
def initiative_list(request):
    user = request.user
    is_admin = is_system_admin(user)
    roles = dict(user.memberships.values_list("initiative_id", "role"))
    initiatives = Initiative.objects.prefetch_related("goals").order_by("is_archived", "-created_at")
    all_cards = [
        {
            "initiative": initiative,
            "progress": initiative_progress(initiative),
            "role": roles.get(initiative.pk),
            "is_admin": is_admin,
        }
        for initiative in initiatives
    ]
    stats = {
        "total": len(all_cards),
        "active": sum(1 for card in all_cards if not card["initiative"].is_archived),
        "archived": sum(1 for card in all_cards if card["initiative"].is_archived),
    }
    q = (request.GET.get("q") or "").strip()
    state = (request.GET.get("state") or "").strip()
    if state not in ("active", "archived"):
        state = ""
    role = (request.GET.get("role") or "").strip()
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

    context = {
        "cards": cards,
        "stats": stats,
        "filters": {"q": q, "state": state, "role": role},
        "has_filter": bool(q or state or role),
    }
    return render(request, "initiatives/initiative_list.html", context)


def _attach_activity_targets(activities, initiative):
    task_ids = {activity.entity_id for activity in activities if activity.entity_type == "task"}
    meeting_ids = {activity.entity_id for activity in activities if activity.entity_type == "meeting"}
    goal_ids = {activity.entity_id for activity in activities if activity.entity_type == "goal"}
    existing_tasks = (
        set(Task.objects.filter(initiative=initiative, pk__in=task_ids).values_list("pk", flat=True))
        if task_ids
        else set()
    )
    existing_meetings = (
        set(Meeting.objects.filter(initiative=initiative, pk__in=meeting_ids).values_list("pk", flat=True))
        if meeting_ids
        else set()
    )
    existing_goals = (
        set(Goal.objects.filter(initiative=initiative, pk__in=goal_ids).values_list("pk", flat=True))
        if goal_ids
        else set()
    )
    for activity in activities:
        target_url = ""
        if activity.entity_type == "task" and activity.entity_id in existing_tasks:
            target_url = reverse("task_detail", args=[activity.entity_id])
        elif activity.entity_type == "meeting" and activity.entity_id in existing_meetings:
            target_url = reverse("meeting_detail", args=[activity.entity_id])
        elif activity.entity_type == "goal" and activity.entity_id in existing_goals:
            target_url = f"{reverse('goal_list', args=[initiative.pk])}#goal-{activity.entity_id}"
        elif activity.entity_type == "initiative" and activity.entity_id == initiative.pk:
            target_url = reverse("initiative_detail", args=[initiative.pk])
        activity.target_url = target_url
    return activities


@login_required
def initiative_detail(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    user = request.user
    goals = [
        {"goal": goal, "progress": goal_progress(goal)}
        for goal in initiative.goals.all()
    ]
    leftover_tasks = list(
        initiative.tasks.filter(meeting__isnull=False)
        .exclude(status__in=[TaskStatus.DONE, TaskStatus.CANCELLED])
        .select_related("assignee", "goal")
        .order_by(F("due_date").asc(nulls_last=True), "id")[:5]
    )
    owners = [
        membership.user
        for membership in initiative.memberships.filter(role=Role.OWNER)
        .select_related("user")
        .order_by("user__display_name", "user__username")
    ]
    attachments = [
        {"attachment": attachment, "can_delete": can_delete_attachment(user, attachment)}
        for attachment in Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(initiative),
            object_id=initiative.pk,
        )
        .select_related("uploaded_by")
        .order_by("-uploaded_at")
    ]
    activities = _attach_activity_targets(
        list(initiative.activities.select_related("actor")[:10]),
        initiative,
    )
    context = {
        "initiative": initiative,
        "progress": initiative_progress(initiative),
        "goals": goals,
        "stats": task_stats(initiative),
        "recent_meetings": list(initiative.meetings.select_related("host")[:3]),
        "leftover_tasks": leftover_tasks,
        "activities": activities,
        "attachments": attachments,
        "can_upload_attachment": can_upload_attachment(user, initiative),
        "attachment_target_type": "initiative",
        "attachment_target_id": initiative.pk,
        "can_edit": can_edit_initiative(user, initiative),
        "is_admin": is_system_admin(user),
        "role": get_role(user, initiative),
        "owners": owners,
    }
    return render(request, "initiatives/initiative_detail.html", context)


@login_required
def initiative_create(request):
    if not is_system_admin(request.user):
        raise PermissionDenied("只有系统管理员可以创建专项")
    if request.method == "POST":
        form = InitiativeCreateForm(request.POST)
        if form.is_valid():
            initiative = create_initiative(
                actor=request.user,
                name=form.cleaned_data["name"],
                background=form.cleaned_data["background"],
                start_date=form.cleaned_data["start_date"],
                end_date=form.cleaned_data["end_date"],
                owner_ids=[user.pk for user in form.cleaned_data["owners"]],
            )
            messages.success(request, f"已创建专项「{initiative.name}」")
            return redirect("initiative_detail", pk=initiative.pk)
    else:
        form = InitiativeCreateForm()
    return render(
        request,
        "initiatives/initiative_form.html",
        {"form": form, "initiative": None},
    )


@login_required
def initiative_edit(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    if not can_edit_initiative(request.user, initiative):
        raise PermissionDenied("无权编辑该专项")
    if request.method == "POST":
        # Bind without instance so the service can diff old vs new values.
        form = InitiativeForm(request.POST)
        if form.is_valid():
            update_initiative(
                initiative=initiative,
                actor=request.user,
                name=form.cleaned_data["name"],
                background=form.cleaned_data["background"],
                start_date=form.cleaned_data["start_date"],
                end_date=form.cleaned_data["end_date"],
            )
            messages.success(request, "专项信息已更新")
            return redirect("initiative_detail", pk=initiative.pk)
    else:
        form = InitiativeForm(instance=initiative)
    context = {"form": form, "initiative": initiative}
    if is_system_admin(request.user):
        owner_ids = list(
            initiative.memberships.filter(role=Role.OWNER).values_list("user_id", flat=True)
        )
        context["owners_form"] = OwnersForm(initial={"owners": owner_ids})
    return render(request, "initiatives/initiative_form.html", context)


@login_required
@require_http_methods(["POST"])
def initiative_owners(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    if not is_system_admin(request.user):
        raise PermissionDenied("只有系统管理员可以变更 Owner")
    form = OwnersForm(request.POST)
    if form.is_valid():
        update_owners(
            initiative=initiative,
            actor=request.user,
            owner_ids=[user.pk for user in form.cleaned_data["owners"]],
        )
        messages.success(request, "Owner 已更新")
    else:
        messages.error(request, "Owner 更新失败，请至少选择一名有效的 Owner")
    return redirect("initiative_edit", pk=initiative.pk)


@login_required
@require_http_methods(["POST"])
def initiative_archive(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    archived = request.POST.get("archived") == "1"
    set_archived(initiative=initiative, actor=request.user, archived=archived)
    messages.success(request, "已归档专项" if archived else "已取消归档")
    return redirect("initiative_detail", pk=initiative.pk)
