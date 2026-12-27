from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from initiatives.models import Initiative, Membership, Role
from initiatives.services.history import human_diff, log_activity
from initiatives.services.permissions import can_edit_initiative, can_toggle_archive, is_system_admin

User = get_user_model()

_INITIATIVE_FIELD_LABELS = {
    "name": "名称",
    "background": "背景",
    "start_date": "开始日期",
    "end_date": "结束日期",
}


def _resolve_owner_users(owner_ids) -> list:
    ordered_ids = list(dict.fromkeys(owner_ids or []))
    if not ordered_ids:
        raise ValidationError("至少需要指定一名 Owner")
    users = list(User.objects.filter(pk__in=ordered_ids))
    if len(users) != len(ordered_ids):
        raise ValidationError("指定的 Owner 用户不存在")
    by_id = {user.pk: user for user in users}
    return [by_id[pk] for pk in ordered_ids]


def _join_labels(users) -> str:
    return "、".join(user.label for user in users) or "—"


def create_initiative(
    *, actor, name: str, background: str = "", start_date=None, end_date=None, owner_ids: list[int]
) -> Initiative:
    if not is_system_admin(actor):
        raise PermissionDenied("只有系统管理员可以创建专项")
    owners = _resolve_owner_users(owner_ids)
    with transaction.atomic():
        initiative = Initiative.objects.create(
            name=name,
            background=background,
            start_date=start_date,
            end_date=end_date,
            created_by=actor,
        )
        Membership.objects.bulk_create(
            Membership(initiative=initiative, user=user, role=Role.OWNER) for user in owners
        )
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="created",
            summary=f"创建专项「{name}」",
        )
    return initiative


def update_initiative(*, initiative, actor, name, background, start_date, end_date) -> Initiative:
    if not can_edit_initiative(actor, initiative):
        raise PermissionDenied("无权编辑该专项")
    old = {
        "name": initiative.name,
        "background": initiative.background,
        "start_date": initiative.start_date,
        "end_date": initiative.end_date,
    }
    new = {
        "name": name,
        "background": background,
        "start_date": start_date,
        "end_date": end_date,
    }
    changes = human_diff(old, new, _INITIATIVE_FIELD_LABELS)
    if not changes:
        return initiative
    initiative.name = name
    initiative.background = background
    initiative.start_date = start_date
    initiative.end_date = end_date
    with transaction.atomic():
        initiative.save()
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="updated",
            summary=f"更新专项信息「{initiative.name}」",
            changes=changes,
        )
    return initiative


def update_owners(*, initiative, actor, owner_ids: list[int]) -> None:
    if not is_system_admin(actor):
        raise PermissionDenied("只有系统管理员可以变更 Owner")
    if initiative.is_archived:
        raise PermissionDenied("已归档的专项不能变更 Owner")
    owners = _resolve_owner_users(owner_ids)
    owner_pks = {user.pk for user in owners}

    with transaction.atomic():
        memberships = {
            m.user_id: m
            for m in initiative.memberships.select_related("user").select_for_update()
        }
        current_owners = [m.user for m in memberships.values() if m.role == Role.OWNER]
        current_owner_ids = {user.pk for user in current_owners}
        to_promote = [user for user in owners if user.pk not in current_owner_ids]
        to_demote = [m for m in memberships.values() if m.role == Role.OWNER and m.user_id not in owner_pks]

        if not to_promote and not to_demote:
            return

        for user in to_promote:
            membership = memberships.get(user.pk)
            if membership is None:
                Membership.objects.create(initiative=initiative, user=user, role=Role.OWNER)
            else:
                membership.role = Role.OWNER
                membership.save(update_fields=["role"])

        for membership in to_demote:
            membership.role = Role.MEMBER
            membership.save(update_fields=["role"])

        demoted_users = [m.user for m in to_demote]
        parts = []
        if to_promote:
            parts.append(f"设为 Owner：{_join_labels(to_promote)}")
        if demoted_users:
            parts.append(f"取消 Owner：{_join_labels(demoted_users)}")
        changes = human_diff(
            {"owners": _join_labels(current_owners)},
            {"owners": _join_labels(owners)},
            {"owners": "Owner"},
        )
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="owner_changed",
            summary="变更 Owner：" + "；".join(parts),
            changes=changes,
        )


def set_archived(*, initiative, actor, archived: bool) -> Initiative:
    if not can_toggle_archive(actor):
        raise PermissionDenied("只有系统管理员可以归档或取消归档")
    archived = bool(archived)
    if initiative.is_archived == archived:
        return initiative
    initiative.is_archived = archived
    with transaction.atomic():
        initiative.save(update_fields=["is_archived", "updated_at"])
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="archived" if archived else "unarchived",
            summary=f"{'归档' if archived else '取消归档'}专项「{initiative.name}」",
        )
    return initiative
