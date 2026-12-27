from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from initiatives.forms import MeetingForm, parse_leftover_rows
from initiatives.models import Attachment, Initiative, Meeting, TaskKind
from initiatives.services.meetings import save_meeting
from initiatives.services.permissions import (
    can_delete_attachment,
    can_edit_initiative,
    can_upload_attachment,
)


def _form_fields(cleaned_data) -> dict:
    return {
        "title": cleaned_data["title"],
        "held_at": cleaned_data["held_at"],
        "location": cleaned_data["location"],
        "host": cleaned_data["host"],
        "attendees": list(cleaned_data["attendees"]),
        "other_attendees": cleaned_data["other_attendees"],
        "content": cleaned_data["content"],
        "conclusions": cleaned_data["conclusions"],
    }


def _leftover_rows(meeting) -> list[dict]:
    return [
        {
            "id": task.pk,
            "title": task.title,
            "description": task.description,
            "assignee_id": task.assignee_id,
            "due_date": task.due_date,
            "goal_id": task.goal_id if task.kind == TaskKind.SUBGOAL else None,
        }
        for task in meeting.leftover_tasks.order_by("id")
    ]


@login_required
def meeting_list(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    base = initiative.meetings.select_related("host")
    stats = {
        "total": base.count(),
        "with_leftover": base.filter(leftover_tasks__isnull=False).distinct().count(),
        "hosted": base.filter(host=request.user).count(),
    }
    q = (request.GET.get("q") or "").strip()
    scope = (request.GET.get("scope") or "").strip()
    if scope not in ("leftover", "hosted"):
        scope = ""

    meetings = base.annotate(leftover_count=Count("leftover_tasks", distinct=True))
    if q:
        meetings = meetings.filter(
            Q(title__icontains=q)
            | Q(location__icontains=q)
            | Q(conclusions__icontains=q)
            | Q(content__icontains=q)
            | Q(host__name__icontains=q)
            | Q(host__display_name__icontains=q)
            | Q(host__username__icontains=q)
        )
    if scope == "leftover":
        meetings = meetings.filter(leftover_count__gt=0)
    elif scope == "hosted":
        meetings = meetings.filter(host=request.user)

    context = {
        "initiative": initiative,
        "meetings": meetings.order_by("-held_at", "-id"),
        "can_edit": can_edit_initiative(request.user, initiative),
        "stats": stats,
        "filters": {"q": q, "scope": scope},
        "has_filter": bool(q or scope),
    }
    return render(request, "initiatives/meeting_list.html", context)


@login_required
def meeting_detail(request, pk):
    meeting = get_object_or_404(
        Meeting.objects.select_related("initiative", "host"), pk=pk
    )
    initiative = meeting.initiative
    attachments = [
        {"attachment": attachment, "can_delete": can_delete_attachment(request.user, attachment)}
        for attachment in Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(meeting),
            object_id=meeting.pk,
        )
        .select_related("uploaded_by")
        .order_by("-uploaded_at")
    ]
    context = {
        "meeting": meeting,
        "initiative": initiative,
        "leftover_tasks": meeting.leftover_tasks.select_related("assignee").order_by("id"),
        "can_edit": can_edit_initiative(request.user, initiative),
        "attachments": attachments,
        "can_upload_attachment": can_upload_attachment(request.user, meeting),
        "attachment_target_type": "meeting",
        "attachment_target_id": meeting.pk,
    }
    return render(request, "initiatives/meeting_detail.html", context)


@login_required
def meeting_create(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    if not can_edit_initiative(request.user, initiative):
        raise PermissionDenied("无权在该专项创建会议纪要")
    if request.method == "POST":
        form = MeetingForm(request.POST, initiative=initiative)
        leftover_rows = []
        if form.is_valid():
            try:
                rows = parse_leftover_rows(request.POST)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                try:
                    meeting = save_meeting(
                        actor=request.user,
                        initiative=initiative,
                        fields=_form_fields(form.cleaned_data),
                        leftovers=rows,
                    )
                except ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    messages.success(request, "会议纪要已创建")
                    return redirect("meeting_detail", pk=meeting.pk)
    else:
        form = MeetingForm(initiative=initiative)
        leftover_rows = []
    context = {
        "form": form,
        "initiative": initiative,
        "meeting": None,
        "leftover_rows": leftover_rows,
    }
    return render(request, "initiatives/meeting_form.html", context)


@login_required
def meeting_edit(request, pk):
    meeting = get_object_or_404(Meeting.objects.select_related("initiative"), pk=pk)
    initiative = meeting.initiative
    if not can_edit_initiative(request.user, initiative):
        raise PermissionDenied("无权编辑该会议纪要")
    if request.method == "POST":
        form = MeetingForm(request.POST, meeting=meeting, initiative=initiative)
        leftover_rows = []
        if form.is_valid():
            try:
                rows = parse_leftover_rows(request.POST)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                try:
                    meeting = save_meeting(
                        actor=request.user,
                        initiative=initiative,
                        meeting=meeting,
                        fields=_form_fields(form.cleaned_data),
                        leftovers=rows,
                    )
                except ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    messages.success(request, "会议纪要已更新")
                    return redirect("meeting_detail", pk=meeting.pk)
    else:
        form = MeetingForm(
            initial={
                "title": meeting.title,
                "held_at": meeting.held_at,
                "location": meeting.location,
                "host": meeting.host_id,
                "attendees": list(meeting.attendees.values_list("pk", flat=True)),
                "other_attendees": meeting.other_attendees,
                "content": meeting.content,
                "conclusions": meeting.conclusions,
            },
            meeting=meeting,
            initiative=initiative,
        )
        leftover_rows = _leftover_rows(meeting)
    context = {
        "form": form,
        "initiative": initiative,
        "meeting": meeting,
        "leftover_rows": leftover_rows,
    }
    return render(request, "initiatives/meeting_form.html", context)
