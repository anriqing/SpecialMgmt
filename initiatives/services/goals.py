from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q

from initiatives.models import ActivityLog, Attachment, Goal, Task, TaskComment, TaskKind
from initiatives.services.history import human_diff, log_activity
from initiatives.services.permissions import can_edit_initiative

_GOAL_FIELD_LABELS = {
    "title": "名称",
    "description": "描述",
}


def create_goal(*, initiative, actor, title, description="") -> Goal:
    if not can_edit_initiative(actor, initiative):
        raise PermissionDenied("无权在该专项创建目标")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("目标名称不能为空")
    title = title.strip()
    description = description or ""
    with transaction.atomic():
        goal = Goal.objects.create(
            initiative=initiative,
            title=title,
            description=description,
            created_by=actor,
        )
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=goal,
            action="goal_created",
            summary=f"创建目标「{title}」",
        )
    return goal


def update_goal(*, goal, actor, title, description) -> Goal:
    if not can_edit_initiative(actor, goal.initiative):
        raise PermissionDenied("无权编辑该目标")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("目标名称不能为空")
    title = title.strip()
    description = description or ""
    old = {"title": goal.title, "description": goal.description}
    new = {"title": title, "description": description}
    changes = human_diff(old, new, _GOAL_FIELD_LABELS)
    if not changes:
        return goal
    goal.title = title
    goal.description = description
    with transaction.atomic():
        goal.save()
        log_activity(
            initiative=goal.initiative,
            actor=actor,
            entity=goal,
            action="goal_updated",
            summary=f"更新目标「{title}」",
            changes=changes,
        )
    return goal


def _detach_and_remove_attachments(task_ids):
    if not task_ids:
        return []
    log_ids = list(
        ActivityLog.objects.filter(
            entity_type="task",
            entity_id__in=task_ids,
        ).values_list("id", flat=True)
    )
    comment_ids = list(
        TaskComment.objects.filter(task_id__in=task_ids).values_list("id", flat=True)
    )
    task_ct = ContentType.objects.get_for_model(Task)
    query = Q(content_type=task_ct, object_id__in=task_ids)
    if log_ids:
        query |= Q(
            content_type=ContentType.objects.get_for_model(ActivityLog),
            object_id__in=log_ids,
        )
    if comment_ids:
        query |= Q(
            content_type=ContentType.objects.get_for_model(TaskComment),
            object_id__in=comment_ids,
        )
    attachments = list(Attachment.objects.filter(query))
    files = []
    for attachment in attachments:
        if attachment.file and attachment.file.name:
            files.append((attachment.file.storage, attachment.file.name))
        if attachment.thumbnail and attachment.thumbnail.name:
            files.append((attachment.thumbnail.storage, attachment.thumbnail.name))
    if attachments:
        Attachment.objects.filter(pk__in=[attachment.pk for attachment in attachments]).delete()
    return files


def _delete_files(files) -> None:
    for storage, name in files:
        storage.delete(name)


def delete_goal(*, goal, actor, delete_subgoals: bool = False) -> dict:
    if not can_edit_initiative(actor, goal.initiative):
        raise PermissionDenied("无权删除该目标")
    if not isinstance(delete_subgoals, bool):
        raise ValidationError("子目标处理方式无效")

    initiative = goal.initiative
    title = goal.title
    subgoals = list(goal.tasks.filter(kind=TaskKind.SUBGOAL))
    other_linked = list(goal.tasks.exclude(kind=TaskKind.SUBGOAL))
    deleted_count = 0
    kept_count = 0
    files = []

    with transaction.atomic():
        if delete_subgoals:
            task_ids = [task.pk for task in subgoals]
            files = _detach_and_remove_attachments(task_ids)
            if task_ids:
                Task.objects.filter(pk__in=task_ids).delete()
            deleted_count = len(task_ids)
        else:
            for task in subgoals:
                new_kind = TaskKind.LEFTOVER if task.meeting_id is not None else TaskKind.OTHER
                task.kind = new_kind
                task.goal = None
                task.save(update_fields=["kind", "goal", "updated_at"])
                log_activity(
                    initiative=initiative,
                    actor=actor,
                    entity=task,
                    action="updated",
                    summary=f"目标「{title}」删除后，子目标转为{TaskKind(new_kind).label}「{task.title}」",
                    changes=[
                        {"field": "所属目标", "old": title, "new": "—"},
                        {"field": "类型", "old": TaskKind.SUBGOAL.label, "new": TaskKind(new_kind).label},
                    ],
                )
                kept_count += 1

        for task in other_linked:
            task.goal = None
            task.save(update_fields=["goal", "updated_at"])
            log_activity(
                initiative=initiative,
                actor=actor,
                entity=task,
                action="updated",
                summary=f"目标「{title}」删除后，解除任务「{task.title}」的目标关联",
                changes=[{"field": "所属目标", "old": title, "new": "—"}],
            )

        if delete_subgoals and deleted_count:
            summary = f"删除目标「{title}」及 {deleted_count} 个子目标"
            resolution = f"同时删除 {deleted_count} 个子目标"
        elif kept_count:
            summary = f"删除目标「{title}」，{kept_count} 个子目标已保留"
            resolution = f"保留 {kept_count} 个子目标并解除目标关联"
        else:
            summary = f"删除目标「{title}」"
            resolution = "无子目标"
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=goal,
            action="goal_deleted",
            summary=summary,
            changes=[{"field": "子目标处理", "old": "—", "new": resolution}],
        )
        goal.delete()

    _delete_files(files)
    return {
        "title": title,
        "deleted_subgoals": deleted_count,
        "kept_subgoals": kept_count,
    }


def delete_subgoal(*, task, actor) -> dict:
    if not isinstance(task, Task) or task.kind != TaskKind.SUBGOAL:
        raise ValidationError("只能删除子目标")
    initiative = task.initiative
    if not can_edit_initiative(actor, initiative):
        raise PermissionDenied("无权删除该子目标")
    title = task.title
    goal_title = task.goal.title if task.goal is not None else ""
    files = []
    with transaction.atomic():
        files = _detach_and_remove_attachments([task.pk])
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=task,
            action="deleted",
            summary=f"删除子目标「{title}」",
            changes=[{"field": "所属目标", "old": goal_title or "—", "new": "—"}],
        )
        task.delete()
    _delete_files(files)
    return {"title": title}
