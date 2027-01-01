import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import ActivityLog, Initiative, Membership, Role, User
from flask_app.services.members import add_member, ensure_member, remove_member


def _seed(db_session):
    admin = User(username="admin", password="x", is_staff=True)
    owner = User(username="owner", password="x")
    member = User(username="member", password="x")
    newbie = User(username="newbie", password="x", display_name="新人")
    db_session.add_all([admin, owner, member, newbie])
    db_session.flush()
    initiative = Initiative(name="A", created_by=admin)
    db_session.add(initiative)
    db_session.flush()
    db_session.add_all(
        [
            Membership(initiative=initiative, user=owner, role=Role.OWNER),
            Membership(initiative=initiative, user=member, role=Role.MEMBER),
        ]
    )
    db_session.commit()
    return admin, owner, member, newbie, initiative


def test_owner_adds_and_removes_member_with_logs(db_session):
    _admin, owner, _member, newbie, initiative = _seed(db_session)
    membership = add_member(initiative=initiative, actor=owner, user=newbie)
    assert membership.role == Role.MEMBER
    actions = db_session.scalars(
        db.select(ActivityLog.action).where(ActivityLog.initiative_id == initiative.id)
    ).all()
    assert "member_added" in actions
    with pytest.raises(ValidationError):
        add_member(initiative=initiative, actor=owner, user=newbie)
    remove_member(initiative=initiative, actor=owner, user=newbie)
    assert (
        db_session.scalar(
            db.select(Membership.id).where(
                Membership.initiative_id == initiative.id, Membership.user_id == newbie.id
            )
        )
        is None
    )
    actions = db_session.scalars(
        db.select(ActivityLog.action).where(ActivityLog.initiative_id == initiative.id)
    ).all()
    assert "member_removed" in actions


def test_member_cannot_manage_and_owner_cannot_be_removed(db_session):
    _admin, owner, member, newbie, initiative = _seed(db_session)
    with pytest.raises(PermissionError):
        add_member(initiative=initiative, actor=member, user=newbie)
    with pytest.raises(PermissionError):
        remove_member(initiative=initiative, actor=member, user=newbie)
    with pytest.raises(ValidationError):
        remove_member(initiative=initiative, actor=owner, user=owner)


def test_ensure_member_is_idempotent_and_silent(db_session):
    _admin, owner, _member, newbie, initiative = _seed(db_session)
    before = db_session.scalar(db.select(db.func.count()).select_from(ActivityLog))
    m1 = ensure_member(initiative=initiative, user=owner)
    assert m1.role == Role.OWNER
    m2 = ensure_member(initiative=initiative, user=newbie)
    m3 = ensure_member(initiative=initiative, user=newbie)
    db_session.commit()
    assert m2.id == m3.id
    assert db_session.scalar(db.select(db.func.count()).select_from(ActivityLog)) == before
