from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from initiatives.models import Membership, Role
from initiatives.services.history import log_activity
from initiatives.services.permissions import can_edit_initiative


def ensure_member(*, initiative, user) -> Membership:
    membership = Membership.objects.filter(initiative=initiative, user=user).first()
    if membership is not None:
        return membership
    membership, _ = Membership.objects.get_or_create(
        initiative=initiative, user=user, defaults={"role": Role.MEMBER}
    )
    return membership


def add_member(*, initiative, actor, user) -> Membership:
    if not can_edit_initiative(actor, initiative):
        raise PermissionDenied("无权管理该专项成员")
    if Membership.objects.filter(initiative=initiative, user=user).exists():
        raise ValidationError("该用户已是专项成员")
    with transaction.atomic():
        membership = Membership.objects.create(initiative=initiative, user=user, role=Role.MEMBER)
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="member_added",
            summary=f"添加成员 {user.label}",
        )
    return membership


def remove_member(*, initiative, actor, user) -> None:
    if not can_edit_initiative(actor, initiative):
        raise PermissionDenied("无权管理该专项成员")
    membership = Membership.objects.filter(initiative=initiative, user=user).first()
    if membership is None:
        raise ValidationError("该用户不是专项成员")
    if membership.role == Role.OWNER:
        raise ValidationError("不能移除 Owner")
    with transaction.atomic():
        membership.delete()
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="member_removed",
            summary=f"移除成员 {user.label}",
        )
