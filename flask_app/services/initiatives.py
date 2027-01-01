"""Initiative lifecycle services."""

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import Initiative, Membership, Role, User
from flask_app.services.history import human_diff, log_activity
from flask_app.services.permissions import can_edit_initiative, can_toggle_archive, is_system_admin

_INITIATIVE_FIELD_LABELS = {
    "name": "名称",
    "background": "背景",
    "start_date": "开始日期",
    "end_date": "结束日期",
}


def _resolve_owner_users(owner_ids):
    ordered_ids = list(dict.fromkeys(owner_ids or []))
    if not ordered_ids:
        raise ValidationError("至少需要指定一名 Owner")
    users = list(db.session.scalars(db.select(User).where(User.id.in_(ordered_ids))))
    if len(users) != len(ordered_ids):
        raise ValidationError("指定的 Owner 用户不存在")
    by_id = {user.id: user for user in users}
    return [by_id[pk] for pk in ordered_ids]


def _join_labels(users):
    return "、".join(user.label for user in users) or "—"


def create_initiative(
    *, actor, name: str, background: str = "", start_date=None, end_date=None, owner_ids
):
    if not is_system_admin(actor):
        raise PermissionError("只有系统管理员可以创建专项")
    owners = _resolve_owner_users(owner_ids)
    try:
        initiative = Initiative(
            name=name,
            background=background,
            start_date=start_date,
            end_date=end_date,
            created_by=actor,
        )
        db.session.add(initiative)
        db.session.flush()
        for user in owners:
            db.session.add(
                Membership(initiative=initiative, user=user, role=Role.OWNER)
            )
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="created",
            summary=f"创建专项「{name}」",
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return initiative


def update_initiative(*, initiative, actor, name, background, start_date, end_date):
    if not can_edit_initiative(actor, initiative):
        raise PermissionError("无权编辑该专项")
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
    try:
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="updated",
            summary=f"更新专项信息「{initiative.name}」",
            changes=changes,
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return initiative


def update_owners(*, initiative, actor, owner_ids):
    if not is_system_admin(actor):
        raise PermissionError("只有系统管理员可以变更 Owner")
    if initiative.is_archived:
        raise PermissionError("已归档的专项不能变更 Owner")
    owners = _resolve_owner_users(owner_ids)
    owner_ids_set = {user.id for user in owners}
    try:
        memberships = {
            membership.user_id: membership
            for membership in initiative.memberships
        }
        current_owners = [
            membership.user
            for membership in memberships.values()
            if membership.role == Role.OWNER
        ]
        current_owner_ids = {user.id for user in current_owners}
        to_promote = [user for user in owners if user.id not in current_owner_ids]
        to_demote = [
            membership
            for membership in memberships.values()
            if membership.role == Role.OWNER and membership.user_id not in owner_ids_set
        ]
        if not to_promote and not to_demote:
            return
        for user in to_promote:
            membership = memberships.get(user.id)
            if membership is None:
                db.session.add(
                    Membership(initiative=initiative, user=user, role=Role.OWNER)
                )
            else:
                membership.role = Role.OWNER
        for membership in to_demote:
            membership.role = Role.MEMBER
        demoted_users = [membership.user for membership in to_demote]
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
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


def set_archived(*, initiative, actor, archived: bool):
    if not can_toggle_archive(actor):
        raise PermissionError("只有系统管理员可以归档或取消归档")
    archived = bool(archived)
    if initiative.is_archived == archived:
        return initiative
    initiative.is_archived = archived
    try:
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="archived" if archived else "unarchived",
            summary=f"{'归档' if archived else '取消归档'}专项「{initiative.name}」",
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return initiative
