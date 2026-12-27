from initiatives.models import Initiative, Meeting, Role, Task, TaskStatus


def _is_authenticated(user) -> bool:
    return bool(user is not None and getattr(user, "is_authenticated", False))


def _initiative_of(target):
    if isinstance(target, Initiative):
        return target
    if isinstance(target, Task):
        return target.initiative
    if isinstance(target, Meeting):
        return target.initiative
    return None


def is_system_admin(user) -> bool:
    return _is_authenticated(user) and bool(user.is_staff)


def get_role(user, initiative):
    if not _is_authenticated(user):
        return None
    return initiative.memberships.filter(user_id=user.id).values_list("role", flat=True).first()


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
    return (
        isinstance(target, Task)
        and _is_authenticated(user)
        and attachment.uploaded_by_id == user.id
        and target.assignee_id == user.id
    )
