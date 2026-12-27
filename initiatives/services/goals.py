from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from initiatives.models import Goal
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
