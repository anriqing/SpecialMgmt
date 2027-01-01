"""Initiative membership services."""

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import Membership, Role
from flask_app.services.history import log_activity
from flask_app.services.permissions import can_edit_initiative


def ensure_member(*, initiative, user, commit: bool = False) -> Membership:
    membership = db.session.scalar(
        db.select(Membership).where(
            Membership.initiative_id == initiative.id,
            Membership.user_id == user.id,
        )
    )
    if membership is not None:
        return membership
    membership = Membership(initiative=initiative, user=user, role=Role.MEMBER)
    db.session.add(membership)
    db.session.flush()
    if commit:
        db.session.commit()
    return membership


def add_member(*, initiative, actor, user) -> Membership:
    if not can_edit_initiative(actor, initiative):
        raise PermissionError("无权管理该专项成员")
    exists = db.session.scalar(
        db.select(Membership.id).where(
            Membership.initiative_id == initiative.id,
            Membership.user_id == user.id,
        )
    )
    if exists:
        raise ValidationError("该用户已是专项成员")
    try:
        membership = Membership(initiative=initiative, user=user, role=Role.MEMBER)
        db.session.add(membership)
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="member_added",
            summary=f"添加成员 {user.label}",
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return membership


def remove_member(*, initiative, actor, user):
    if not can_edit_initiative(actor, initiative):
        raise PermissionError("无权管理该专项成员")
    membership = db.session.scalar(
        db.select(Membership).where(
            Membership.initiative_id == initiative.id,
            Membership.user_id == user.id,
        )
    )
    if membership is None:
        raise ValidationError("该用户不是专项成员")
    if membership.role == Role.OWNER:
        raise ValidationError("不能移除 Owner")
    try:
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=initiative,
            action="member_removed",
            summary=f"移除成员 {user.label}",
        )
        db.session.delete(membership)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
