import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import ActivityLog, Initiative, Membership, Role, User
from flask_app.services.initiatives import (
    create_initiative,
    set_archived,
    update_initiative,
    update_owners,
)
from flask_app.services.permissions import can_edit_initiative


def _seed(db_session):
    admin = User(username="admin", password="x", is_staff=True)
    owner = User(username="owner", password="x")
    owner2 = User(username="owner2", password="x")
    member = User(username="member", password="x")
    db_session.add_all([admin, owner, owner2, member])
    db_session.commit()
    return admin, owner, owner2, member


def _logs(db_session, initiative):
    return db_session.scalars(
        db.select(ActivityLog).where(ActivityLog.initiative_id == initiative.id)
    ).all()


def test_admin_create_sets_owners_and_logs(db_session):
    admin, owner, _owner2, _member = _seed(db_session)
    initiative = create_initiative(actor=admin, name="降本专项", owner_ids=[owner.id])
    assert initiative.created_by_id == admin.id
    owners = db_session.scalars(
        db.select(Membership).where(
            Membership.initiative_id == initiative.id, Membership.role == Role.OWNER
        )
    ).all()
    assert [m.user_id for m in owners] == [owner.id]
    assert any(log.action == "created" for log in _logs(db_session, initiative))
    assert initiative.id is not None


def test_create_requires_admin_and_at_least_one_owner(db_session):
    admin, owner, _owner2, _member = _seed(db_session)
    with pytest.raises(PermissionError):
        create_initiative(actor=owner, name="x", owner_ids=[owner.id])
    with pytest.raises(ValidationError):
        create_initiative(actor=admin, name="x", owner_ids=[])
    with pytest.raises(ValidationError):
        create_initiative(actor=admin, name="x", owner_ids=[99999])


def test_owner_updates_info_and_changes_logged(db_session):
    admin, owner, _owner2, member = _seed(db_session)
    initiative = create_initiative(actor=admin, name="降本专项", owner_ids=[owner.id])
    db_session.add(Membership(initiative=initiative, user=member, role=Role.MEMBER))
    db_session.commit()
    update_initiative(
        initiative=initiative,
        actor=owner,
        name="降本增效",
        background="新背景",
        start_date=None,
        end_date=None,
    )
    db_session.refresh(initiative)
    assert initiative.name == "降本增效"
    log = sorted(_logs(db_session, initiative), key=lambda item: item.id)[-1]
    assert "名称" in [c["field"] for c in log.changes]
    with pytest.raises(PermissionError):
        update_initiative(
            initiative=initiative,
            actor=member,
            name="x",
            background="",
            start_date=None,
            end_date=None,
        )
    set_archived(initiative=initiative, actor=admin, archived=True)
    assert can_edit_initiative(owner, initiative) is False
    with pytest.raises(PermissionError):
        update_initiative(
            initiative=initiative,
            actor=owner,
            name="y",
            background="",
            start_date=None,
            end_date=None,
        )


def test_update_owners_promotes_demotes_and_logs(db_session):
    admin, owner, owner2, member = _seed(db_session)
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    db_session.add(Membership(initiative=initiative, user=member, role=Role.MEMBER))
    db_session.commit()
    update_owners(initiative=initiative, actor=admin, owner_ids=[owner.id, member.id])
    db_session.refresh(initiative)
    assert (
        db_session.scalar(
            db.select(Membership.role).where(
                Membership.initiative_id == initiative.id, Membership.user_id == member.id
            )
        )
        == Role.OWNER
    )
    update_owners(initiative=initiative, actor=admin, owner_ids=[owner.id, owner2.id])
    assert (
        db_session.scalar(
            db.select(Membership.role).where(
                Membership.initiative_id == initiative.id, Membership.user_id == member.id
            )
        )
        == Role.MEMBER
    )
    assert db_session.scalar(
        db.select(Membership.id).where(
            Membership.initiative_id == initiative.id,
            Membership.user_id == owner2.id,
            Membership.role == Role.OWNER,
        )
    )
    assert any(log.action == "owner_changed" for log in _logs(db_session, initiative))
    with pytest.raises(PermissionError):
        update_owners(initiative=initiative, actor=owner, owner_ids=[owner.id])
    with pytest.raises(ValidationError):
        update_owners(initiative=initiative, actor=admin, owner_ids=[])


def test_archive_only_by_admin_and_unarchive_restores(db_session):
    admin, owner, owner2, _member = _seed(db_session)
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    with pytest.raises(PermissionError):
        set_archived(initiative=initiative, actor=owner, archived=True)
    set_archived(initiative=initiative, actor=admin, archived=True)
    db_session.refresh(initiative)
    assert initiative.is_archived is True
    assert any(log.action == "archived" for log in _logs(db_session, initiative))
    with pytest.raises(PermissionError):
        update_owners(initiative=initiative, actor=admin, owner_ids=[owner2.id])
    set_archived(initiative=initiative, actor=admin, archived=False)
    db_session.refresh(initiative)
    assert initiative.is_archived is False
    assert any(log.action == "unarchived" for log in _logs(db_session, initiative))
