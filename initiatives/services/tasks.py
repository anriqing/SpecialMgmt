from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from initiatives.models import Goal, Meeting, Priority, Task, TaskKind, TaskStatus
from initiatives.services.attachments import add_progress_images
from initiatives.services.history import human_diff, log_activity
from initiatives.services.members import ensure_member
from initiatives.services.notifications import (
    find_mentioned_users,
    notify_task_watchers,
    send_assignment_email,
    send_mention_notifications,
)
from initiatives.services.permissions import can_edit_initiative, can_edit_task, can_update_task_progress

User = get_user_model()

_TASK_FIELD_LABELS = {
    "kind": "类型",
    "title": "标题",
    "description": "描述",
    "goal": "所属目标",
    "assignee": "负责人",
    "priority": "优先级",
    "due_date": "截止日期",
    "status": "状态",
    "progress": "进度",
}
_EDITABLE_FIELDS = frozenset(_TASK_FIELD_LABELS)


def _validate_task_fields(*, kind, title, description, goal, meeting, assignee, priority, due_date, initiative):
    if kind not in TaskKind.values:
        raise ValidationError("任务类型无效")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("任务标题不能为空")
    if description is not None and not isinstance(description, str):
        raise ValidationError("任务描述无效")
    if priority not in Priority.values:
        raise ValidationError("优先级无效")
    if due_date is not None and not isinstance(due_date, date):
        raise ValidationError("截止日期无效")
    if assignee is not None and not isinstance(assignee, User):
        raise ValidationError("负责人无效")

    if kind == TaskKind.SUBGOAL and goal is None:
        raise ValidationError("子目标任务必须选择所属目标")
    if goal is not None and (not isinstance(goal, Goal) or goal.initiative_id != initiative.id):
        raise ValidationError("所属目标不属于该专项")

    if kind == TaskKind.LEFTOVER and meeting is None:
        raise ValidationError("遗留事项必须关联来源会议")
    if kind not in (TaskKind.LEFTOVER, TaskKind.SUBGOAL) and meeting is not None:
        raise ValidationError("只有遗留事项或子目标可以关联来源会议")
    if meeting is not None and (not isinstance(meeting, Meeting) or meeting.initiative_id != initiative.id):
        raise ValidationError("来源会议不属于该专项")


def create_task(
    *,
    initiative,
    actor,
    kind,
    title,
    description="",
    goal=None,
    meeting=None,
    assignee=None,
    priority=Priority.MEDIUM,
    due_date=None,
) -> Task:
    if not can_edit_initiative(actor, initiative):
        raise PermissionDenied("无权在该专项创建任务")
    _validate_task_fields(
        kind=kind,
        title=title,
        description=description,
        goal=goal,
        meeting=meeting,
        assignee=assignee,
        priority=priority,
        due_date=due_date,
        initiative=initiative,
    )
    title = title.strip()
    description = description or ""

    with transaction.atomic():
        task = Task.objects.create(
            initiative=initiative,
            kind=kind,
            goal=goal,
            meeting=meeting,
            title=title,
            description=description,
            assignee=assignee,
            status=TaskStatus.NOT_STARTED,
            progress=0,
            priority=priority,
            due_date=due_date,
            created_by=actor,
        )
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=task,
            action="created",
            summary=f"创建{task.get_kind_display()}「{title}」",
        )
        if assignee is not None:
            ensure_member(initiative=initiative, user=assignee)

    if assignee is not None:
        send_assignment_email(task)
    return task


def _task_snapshot(*, kind, title, description, goal, assignee, priority, due_date, status, progress) -> dict:
    return {
        "kind": TaskKind(kind).label,
        "title": title,
        "description": description,
        "goal": goal.title if goal is not None else None,
        "assignee": assignee.label if assignee is not None else None,
        "priority": Priority(priority).label,
        "due_date": due_date,
        "status": TaskStatus(status).label,
        "progress": f"{progress}%",
    }


def update_task(*, task, actor, **fields) -> Task:
    if not can_edit_task(actor, task):
        raise PermissionDenied("无权编辑该任务")
    unknown = sorted(set(fields) - _EDITABLE_FIELDS)
    if unknown:
        raise TypeError(f"update_task() got unexpected field(s): {', '.join(unknown)}")

    changes_in = dict(fields)

    if "title" in changes_in:
        title = changes_in["title"]
        if not isinstance(title, str) or not title.strip():
            raise ValidationError("任务标题不能为空")
        changes_in["title"] = title.strip()
    if "description" in changes_in:
        description = changes_in["description"]
        if description is None:
            description = ""
        if not isinstance(description, str):
            raise ValidationError("任务描述无效")
        changes_in["description"] = description
    if "kind" in changes_in:
        kind = changes_in["kind"]
        if kind not in TaskKind.values:
            raise ValidationError("任务类型无效")
        if kind != task.kind:
            if task.meeting_id is None:
                raise ValidationError("只有会议遗留事项可以调整是否作为子目标")
            if kind not in (TaskKind.SUBGOAL, TaskKind.LEFTOVER):
                raise ValidationError("只能在遗留事项与子目标之间切换")
    if "priority" in changes_in and changes_in["priority"] not in Priority.values:
        raise ValidationError("优先级无效")
    if "status" in changes_in and changes_in["status"] not in TaskStatus.values:
        raise ValidationError("状态无效")
    if "progress" in changes_in:
        progress = changes_in["progress"]
        if isinstance(progress, bool) or not isinstance(progress, int) or not 0 <= progress <= 100:
            raise ValidationError("进度必须为 0–100 的整数")
    if "due_date" in changes_in:
        due_date = changes_in["due_date"]
        if due_date is not None and not isinstance(due_date, date):
            raise ValidationError("截止日期无效")
    if "assignee" in changes_in:
        assignee = changes_in["assignee"]
        if assignee is not None and not isinstance(assignee, User):
            raise ValidationError("负责人无效")
    if "goal" in changes_in:
        goal = changes_in["goal"]
        if goal is not None and not isinstance(goal, Goal):
            raise ValidationError("所属目标无效")
        if goal is not None and goal.initiative_id != task.initiative_id:
            raise ValidationError("所属目标不属于该专项")

    new_kind = changes_in.get("kind", task.kind)
    new_goal_checked = changes_in.get("goal", task.goal)
    if "kind" in changes_in or "goal" in changes_in:
        if new_kind == TaskKind.SUBGOAL and new_goal_checked is None:
            raise ValidationError("子目标任务必须选择所属目标")
        if new_kind == TaskKind.LEFTOVER and new_goal_checked is not None:
            raise ValidationError("遗留事项不作为子目标时不能保留所属目标")

    old_goal = task.goal
    old_assignee = task.assignee
    old_status = task.status
    old_progress = task.progress
    old_due_date = task.due_date
    old = _task_snapshot(
        kind=task.kind,
        title=task.title,
        description=task.description,
        goal=old_goal,
        assignee=old_assignee,
        priority=task.priority,
        due_date=task.due_date,
        status=old_status,
        progress=old_progress,
    )

    new_title = changes_in.get("title", task.title)
    new_description = changes_in.get("description", task.description)
    new_goal = changes_in.get("goal", old_goal)
    new_assignee = changes_in.get("assignee", old_assignee)
    new_priority = changes_in.get("priority", task.priority)
    new_due_date = changes_in.get("due_date", task.due_date)
    new_status = changes_in.get("status", old_status)
    new_progress = changes_in.get("progress", old_progress)

    if new_status == TaskStatus.DONE:
        new_progress = 100
        new_completed_at = task.completed_at or timezone.now()
    else:
        new_completed_at = None

    new = _task_snapshot(
        kind=new_kind,
        title=new_title,
        description=new_description,
        goal=new_goal,
        assignee=new_assignee,
        priority=new_priority,
        due_date=new_due_date,
        status=new_status,
        progress=new_progress,
    )
    changes = human_diff(old, new, _TASK_FIELD_LABELS)
    if not changes:
        return task

    old_assignee_id = old_assignee.pk if old_assignee is not None else None
    new_assignee_id = new_assignee.pk if new_assignee is not None else None
    assignee_changed = old_assignee_id != new_assignee_id

    if assignee_changed:
        action = "assigned"
        if new_assignee is not None:
            summary = f"将任务「{new_title}」分配给 {new_assignee.label}"
        else:
            summary = f"取消任务「{new_title}」的负责人"
    elif new_status == TaskStatus.CANCELLED and old_status != TaskStatus.CANCELLED:
        action = "cancelled"
        summary = f"取消任务「{new_title}」"
    else:
        action = "updated"
        summary = f"更新任务「{new_title}」"

    task.kind = new_kind
    task.title = new_title
    task.description = new_description
    task.goal = new_goal
    task.assignee = new_assignee
    task.priority = new_priority
    task.due_date = new_due_date
    task.status = new_status
    task.progress = new_progress
    task.completed_at = new_completed_at

    with transaction.atomic():
        task.save()
        if new_due_date != old_due_date:
            from initiatives.services.reminders import reset_relative_reminders

            reset_relative_reminders(task)
            if task.overdue_reminded_on is not None:
                task.overdue_reminded_on = None
                task.save(update_fields=["overdue_reminded_on"])
        if assignee_changed and new_assignee is not None:
            ensure_member(initiative=task.initiative, user=new_assignee)
        log_activity(
            initiative=task.initiative,
            actor=actor,
            entity=task,
            action=action,
            summary=summary,
            changes=changes,
        )

    if assignee_changed and new_assignee is not None:
        send_assignment_email(task)
    changed_labels = "、".join(change["field"] for change in changes)
    actor_label = actor.label if actor is not None else "系统"
    exclude_ids = {new_assignee.pk} if assignee_changed and new_assignee is not None else set()
    notify_task_watchers(
        task=task,
        actor=actor,
        subject_label="任务更新",
        heading="关注的任务有更新",
        intro=f"{actor_label} 更新了任务「{task.title}」：{changed_labels}",
        exclude_user_ids=exclude_ids,
    )
    return task


def update_task_progress(*, task, actor, status, progress, note="", images=()) -> Task:
    if not can_update_task_progress(actor, task):
        raise PermissionDenied("无权更新该任务进展")
    if status not in TaskStatus.values:
        raise ValidationError("状态无效")
    if isinstance(progress, bool) or not isinstance(progress, int) or not 0 <= progress <= 100:
        raise ValidationError("进度必须为 0–100 的整数")
    images = list(images or [])
    if images and status == TaskStatus.CANCELLED:
        raise ValidationError("已取消任务不能上传进展图片")

    old_status = task.status
    old_progress = task.progress
    old = _task_snapshot(
        kind=task.kind,
        title=task.title,
        description=task.description,
        goal=task.goal,
        assignee=task.assignee,
        priority=task.priority,
        due_date=task.due_date,
        status=old_status,
        progress=old_progress,
    )

    new_status = status
    new_progress = 100 if new_status == TaskStatus.DONE else progress
    if new_status == TaskStatus.DONE:
        new_completed_at = task.completed_at or timezone.now()
    else:
        new_completed_at = None
    new = _task_snapshot(
        kind=task.kind,
        title=task.title,
        description=task.description,
        goal=task.goal,
        assignee=task.assignee,
        priority=task.priority,
        due_date=task.due_date,
        status=new_status,
        progress=new_progress,
    )
    changes = human_diff(old, new, _TASK_FIELD_LABELS)

    task.status = new_status
    task.progress = new_progress
    task.completed_at = new_completed_at

    created_attachments = []
    try:
        with transaction.atomic():
            task.save()
            log_entry = log_activity(
                initiative=task.initiative,
                actor=actor,
                entity=task,
                action="progress_updated",
                summary=f"更新任务「{task.title}」进展",
                changes=changes,
                note=note,
            )
            if images:
                created_attachments = add_progress_images(
                    actor=actor,
                    activity_log=log_entry,
                    files=images,
                )
    except Exception:
        for attachment in created_attachments:
            if attachment.file and attachment.file.name:
                attachment.file.storage.delete(attachment.file.name)
            if attachment.thumbnail and attachment.thumbnail.name:
                attachment.thumbnail.storage.delete(attachment.thumbnail.name)
        raise
    mentioned_ids = set()
    if note and note.strip():
        mentioned = find_mentioned_users(task, note)
        mentioned_ids = {user.pk for user in mentioned}
        send_mention_notifications(
            task=task,
            actor=actor,
            note=note,
            image_count=len(images),
        )
    actor_label = actor.label if actor is not None else "系统"
    progress_text = note.strip() if note and note.strip() else "状态或进度有更新"
    notify_task_watchers(
        task=task,
        actor=actor,
        subject_label="进展更新",
        heading="任务进展有更新",
        intro=f"{actor_label} 更新了任务「{task.title}」的进展：\n{progress_text}",
        exclude_user_ids=mentioned_ids,
        image_count=len(images),
    )
    return task
