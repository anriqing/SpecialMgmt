"""Goal and subgoal services."""

from pathlib import Path

from flask import current_app
from sqlalchemy import or_

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import ActivityLog, Attachment, Goal, Task, TaskComment, TaskKind
from flask_app.services.history import human_diff, log_activity
from flask_app.services.permissions import can_edit_initiative

_GOAL_FIELD_LABELS = {"title": "名称", "description": "描述"}


def create_goal(*, initiative, actor, title, description="") -> Goal:
    if not can_edit_initiative(actor, initiative):
        raise PermissionError("无权在该专项创建目标")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("目标名称不能为空")
    title = title.strip()
    description = description or ""
    try:
        goal = Goal(
            initiative=initiative,
            title=title,
            description=description,
            created_by=actor,
        )
        db.session.add(goal)
        db.session.flush()
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=goal,
            action="goal_created",
            summary=f"创建目标「{title}」",
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return goal


def update_goal(*, goal, actor, title, description) -> Goal:
    if not can_edit_initiative(actor, goal.initiative):
        raise PermissionError("无权编辑该目标")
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
    try:
        log_activity(
            initiative=goal.initiative,
            actor=actor,
            entity=goal,
            action="goal_updated",
            summary=f"更新目标「{title}」",
            changes=changes,
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return goal


def _detach_and_remove_attachments(task_ids):
    if not task_ids:
        return []
    log_ids = list(
        db.session.scalars(
            db.select(ActivityLog.id).where(
                ActivityLog.entity_type == "task",
                ActivityLog.entity_id.in_(task_ids),
            )
        )
    )
    comment_ids = list(
        db.session.scalars(
            db.select(TaskComment.id).where(TaskComment.task_id.in_(task_ids))
        )
    )
    conditions = [
        db.and_(Attachment.target_type == "task", Attachment.target_id.in_(task_ids))
    ]
    if log_ids:
        conditions.append(
            db.and_(
                Attachment.target_type == "activity_log",
                Attachment.target_id.in_(log_ids),
            )
        )
    if comment_ids:
        conditions.append(
            db.and_(
                Attachment.target_type == "comment",
                Attachment.target_id.in_(comment_ids),
            )
        )
    attachments = list(
        db.session.scalars(db.select(Attachment).where(or_(*conditions)))
    )
    files = []
    for attachment in attachments:
        if attachment.file:
            files.append(attachment.file)
        if attachment.thumbnail:
            files.append(attachment.thumbnail)
        db.session.delete(attachment)
    return files


def _delete_files(files):
    if not files:
        return
    media_root = Path(current_app.config["MEDIA_ROOT"])
    for relative in files:
        target = Path(relative)
        if not target.is_absolute():
            target = media_root / target
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass


def delete_goal(*, goal, actor, delete_subgoals: bool = False) -> dict:
    if not can_edit_initiative(actor, goal.initiative):
        raise PermissionError("无权删除该目标")
    if not isinstance(delete_subgoals, bool):
        raise ValidationError("子目标处理方式无效")

    initiative = goal.initiative
    title = goal.title
    subgoals = list(
        db.session.scalars(
            db.select(Task).where(Task.goal_id == goal.id, Task.kind == TaskKind.SUBGOAL)
        )
    )
    other_linked = list(
        db.session.scalars(
            db.select(Task).where(Task.goal_id == goal.id, Task.kind != TaskKind.SUBGOAL)
        )
    )
    deleted_count = 0
    kept_count = 0
    files = []
    try:
        if delete_subgoals:
            task_ids = [task.id for task in subgoals]
            files = _detach_and_remove_attachments(task_ids)
            for task in subgoals:
                db.session.delete(task)
            deleted_count = len(task_ids)
        else:
            for task in subgoals:
                new_kind = TaskKind.LEFTOVER if task.meeting_id is not None else TaskKind.OTHER
                old_kind_label = TaskKind.LABELS[TaskKind.SUBGOAL]
                new_kind_label = TaskKind.LABELS[new_kind]
                task.kind = new_kind
                task.goal_id = None
                log_activity(
                    initiative=initiative,
                    actor=actor,
                    entity=task,
                    action="updated",
                    summary=f"目标「{title}」删除后，子目标转为{new_kind_label}「{task.title}」",
                    changes=[
                        {"field": "所属目标", "old": title, "new": "—"},
                        {"field": "类型", "old": old_kind_label, "new": new_kind_label},
                    ],
                )
                kept_count += 1

        for task in other_linked:
            task.goal_id = None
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
        db.session.delete(goal)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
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
        raise PermissionError("无权删除该子目标")
    title = task.title
    goal_title = task.goal.title if task.goal is not None else ""
    try:
        files = _detach_and_remove_attachments([task.id])
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=task,
            action="deleted",
            summary=f"删除子目标「{title}」",
            changes=[{"field": "所属目标", "old": goal_title or "—", "new": "—"}],
        )
        db.session.delete(task)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    _delete_files(files)
    return {"title": title}
