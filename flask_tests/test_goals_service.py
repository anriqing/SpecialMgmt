import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import ActivityLog, Initiative, Membership, Role, User
from flask_app.services.goals import create_goal, update_goal


def _seed(db_session):
    admin = User(username="admin", password="x", is_staff=True)
    owner = User(username="owner", password="x")
    member = User(username="member", password="x")
    db_session.add_all([admin, owner, member])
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
    return admin, owner, member, initiative


def test_create_and_update_goal_with_logs(db_session):
    _admin, owner, _member, initiative = _seed(db_session)
    goal = create_goal(initiative=initiative, actor=owner, title="目标一", description="说明")
    logs = db_session.scalars(
        db.select(ActivityLog).where(
            ActivityLog.entity_type == "goal",
            ActivityLog.entity_id == goal.id,
            ActivityLog.action == "goal_created",
        )
    ).all()
    assert logs
    update_goal(goal=goal, actor=owner, title="目标一改", description="说明")
    db_session.refresh(goal)
    log = sorted(
        db_session.scalars(
            db.select(ActivityLog).where(
                ActivityLog.entity_type == "goal", ActivityLog.entity_id == goal.id
            )
        ).all(),
        key=lambda item: item.id,
    )[-1]
    assert (log.action, log.changes) == (
        "goal_updated",
        [{"field": "名称", "old": "目标一", "new": "目标一改"}],
    )


def test_member_denied_and_blank_title_rejected(db_session):
    _admin, owner, member, initiative = _seed(db_session)
    with pytest.raises(PermissionError):
        create_goal(initiative=initiative, actor=member, title="x")
    with pytest.raises(ValidationError):
        create_goal(initiative=initiative, actor=owner, title="  ")
    goal = create_goal(initiative=initiative, actor=owner, title="g")
    with pytest.raises(PermissionError):
        update_goal(goal=goal, actor=member, title="y", description="")
