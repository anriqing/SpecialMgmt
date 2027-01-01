"""Permission rules ported from Django."""

from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Initiative,
    Meeting,
    Membership,
    Role,
    Task,
    TaskComment,
    TaskStatus,
)


def _is_authenticated(user) -> bool:
    return bool(user is not None and getattr(user, "is_authenticated", False))


def resolve_task_for_target(target):
    if isinstance(target, Task):
        return target
    if isinstance(target, ActivityLog):
        if target.entity_type != "task":
            return None
        return db.session.get(Task, target.entity_id)
    if isinstance(target, TaskComment):
        return target.task
    return None


def _initiative_of(target):
    if isinstance(target, Initiative):
        return target
    if isinstance(target, ActivityLog):
        return target.initiative
    task = resolve_task_for_target(target)
    if task is not None:
        return task.initiative
    if isinstance(target, Meeting):
        return target.initiative
    return None


def is_system_admin(user) -> bool:
    return _is_authenticated(user) and bool(user.is_staff)


def get_role(user, initiative):
    if not _is_authenticated(user) or initiative is None or getattr(initiative, "id", None) is None:
        return None
    return db.session.scalar(
        db.select(Membership.role).where(
            Membership.initiative_id == initiative.id,
            Membership.user_id == user.id,
        )
    )


def is_owner(user, initiative) -> bool:
    return is_system_admin(user) or get_role(user, initiative) == Role.OWNER


def can_edit_initiative(user, initiative) -> bool:
    return is_owner(user, initiative) and not initiative.is_archived


def can_toggle_archive(user) -> bool:
    return is_system_admin(user)


def can_edit_task(user, task) -> bool:
    return can_edit_initiative(user, task.initiative)


def can_update_task_progress(user, task) -> bool:
    if task.initiative.is_archived or task.status == TaskStatus.CANCELLED:
        return False
    if is_system_admin(user) or is_owner(user, task.initiative):
        return True
    return _is_authenticated(user) and task.assignee_id == user.id


def can_upload_attachment(user, target) -> bool:
    initiative = _initiative_of(target)
    if initiative is None:
        return False
    if can_edit_initiative(user, initiative):
        return True
    if isinstance(target, ActivityLog):
        task = resolve_task_for_target(target)
        return task is not None and can_update_task_progress(user, task)
    if isinstance(target, TaskComment):
        task = resolve_task_for_target(target)
        return bool(
            task is not None
            and _is_authenticated(user)
            and not initiative.is_archived
            and task.status != TaskStatus.CANCELLED
        )
    return (
        isinstance(target, Task)
        and _is_authenticated(user)
        and target.assignee_id == user.id
        and not initiative.is_archived
        and target.status != TaskStatus.CANCELLED
    )


def can_delete_attachment(user, attachment) -> bool:
    target = attachment.target
    initiative = _initiative_of(target)
    if initiative is None or initiative.is_archived:
        return False
    if can_edit_initiative(user, initiative):
        return True
    task = resolve_task_for_target(target)
    if task is None or not _is_authenticated(user):
        return False
    if attachment.uploaded_by_id != user.id:
        return False
    if isinstance(target, (TaskComment, ActivityLog)):
        return True
    return task.assignee_id == user.id
