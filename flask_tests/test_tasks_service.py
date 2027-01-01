from datetime import date

import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Goal,
    Initiative,
    Meeting,
    Membership,
    Role,
    Task,
    TaskKind,
    TaskStatus,
    User,
)
from flask_app.services.tasks import create_task, update_task


@pytest.fixture
def task_world(db_session):
    admin = User(username="admin", password="x", is_staff=True)
    owner = User(username="owner", password="x")
    member = User(username="member", password="x", email="m@example.com")
    other = User(username="other", password="x", email="o@example.com")
    db_session.add_all([admin, owner, member, other])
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
    goal = Goal(initiative=initiative, title="G", created_by=owner)
    meeting = Meeting(
        initiative=initiative,
        title="M",
        conclusions="c",
        held_at=date(2027, 1, 1),
        created_by=owner,
    )
    db_session.add_all([goal, meeting])
    db_session.commit()
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "other": other,
        "initiative": initiative,
        "goal": goal,
        "meeting": meeting,
    }


def _create(world, **overrides):
    data = {
        "initiative": world["initiative"],
        "actor": world["owner"],
        "kind": TaskKind.OTHER,
        "title": "x",
    }
    data.update(overrides)
    return create_task(**data)


def test_subgoal_requires_goal_of_same_initiative(db_session, task_world):
    world = task_world
    other_init = Initiative(name="B", created_by=world["admin"])
    db_session.add(other_init)
    db_session.flush()
    other_goal = Goal(initiative=other_init, title="g", created_by=world["admin"])
    db_session.add(other_goal)
    db_session.commit()
    with pytest.raises(ValidationError):
        _create(world, kind=TaskKind.SUBGOAL, title="s")
    with pytest.raises(ValidationError):
        _create(world, kind=TaskKind.SUBGOAL, title="s", goal=other_goal)


def test_leftover_meeting_rules(db_session, task_world):
    world = task_world
    with pytest.raises(ValidationError):
        _create(world, kind=TaskKind.LEFTOVER, title="l")
    with pytest.raises(ValidationError):
        _create(world, kind=TaskKind.OTHER, title="o", meeting=world["meeting"])
    task = _create(world, kind=TaskKind.LEFTOVER, title="l", meeting=world["meeting"])
    assert (task.kind, task.meeting_id) == (TaskKind.LEFTOVER, world["meeting"].id)


def test_member_cannot_create_task(db_session, task_world):
    world = task_world
    with pytest.raises(PermissionError):
        _create(world, actor=world["member"])


def test_done_forces_100_and_reopen_clears_completed_at(db_session, task_world):
    world = task_world
    task = _create(world)
    update_task(task=task, actor=world["owner"], status=TaskStatus.DONE, progress=40)
    db_session.refresh(task)
    assert task.progress == 100
    assert task.completed_at is not None
    log = sorted(
        db_session.scalars(
            db.select(ActivityLog).where(
                ActivityLog.entity_type == "task", ActivityLog.entity_id == task.id
            )
        ).all(),
        key=lambda item: item.id,
    )[-1]
    assert log.action == "updated"
    assert "进度" in [c["field"] for c in log.changes]
    update_task(task=task, actor=world["owner"], status=TaskStatus.IN_PROGRESS, progress=30)
    db_session.refresh(task)
    assert task.completed_at is None
    assert task.progress == 30


def test_reassign_adds_new_assignee_as_member_and_logs(db_session, task_world):
    world = task_world
    task = _create(world, assignee=world["member"])
    update_task(task=task, actor=world["owner"], assignee=world["other"])
    db_session.refresh(task)
    assert task.assignee_id == world["other"].id
    assert db_session.scalar(
        db.select(Membership.id).where(
            Membership.initiative_id == world["initiative"].id,
            Membership.user_id == world["other"].id,
            Membership.role == Role.MEMBER,
        )
    )
    log = sorted(
        db_session.scalars(
            db.select(ActivityLog).where(
                ActivityLog.entity_type == "task", ActivityLog.entity_id == task.id
            )
        ).all(),
        key=lambda item: item.id,
    )[-1]
    assert log.action == "assigned"


def test_cancel_via_update_logs_cancelled_action(db_session, task_world):
    world = task_world
    task = _create(world)
    update_task(task=task, actor=world["owner"], status=TaskStatus.CANCELLED)
    log = sorted(
        db_session.scalars(
            db.select(ActivityLog).where(
                ActivityLog.entity_type == "task", ActivityLog.entity_id == task.id
            )
        ).all(),
        key=lambda item: item.id,
    )[-1]
    assert log.action == "cancelled"


def test_no_changes_no_log_and_assignee_cannot_full_edit(db_session, task_world):
    world = task_world
    task = _create(world, assignee=world["member"])
    before = db_session.scalar(
        db.select(db.func.count())
        .select_from(ActivityLog)
        .where(ActivityLog.entity_type == "task", ActivityLog.entity_id == task.id)
    )
    update_task(task=task, actor=world["owner"], title="x")
    assert (
        db_session.scalar(
            db.select(db.func.count())
            .select_from(ActivityLog)
            .where(ActivityLog.entity_type == "task", ActivityLog.entity_id == task.id)
        )
        == before
    )
    with pytest.raises(PermissionError):
        update_task(task=task, actor=world["member"], title="改标题")


def test_unknown_field_and_invalid_progress_rejected(db_session, task_world):
    world = task_world
    task = _create(world)
    with pytest.raises(TypeError):
        update_task(task=task, actor=world["owner"], meeting=world["meeting"])
    with pytest.raises(ValidationError):
        update_task(task=task, actor=world["owner"], progress=101)


def test_subgoal_meeting_toggle_and_archived_blocks(db_session, task_world):
    world = task_world
    task = _create(
        world,
        kind=TaskKind.SUBGOAL,
        goal=world["goal"],
        meeting=world["meeting"],
        title="兼子目标",
    )
    assert (task.kind, task.goal_id, task.meeting_id) == (
        TaskKind.SUBGOAL,
        world["goal"].id,
        world["meeting"].id,
    )
    other = _create(world, kind=TaskKind.OTHER, title="o", goal=world["goal"])
    with pytest.raises(ValidationError):
        update_task(task=other, actor=world["owner"], kind=TaskKind.SUBGOAL)
    leftover = _create(world, kind=TaskKind.LEFTOVER, meeting=world["meeting"], title="l")
    update_task(task=leftover, actor=world["owner"], kind=TaskKind.SUBGOAL, goal=world["goal"])
    db_session.refresh(leftover)
    assert (leftover.kind, leftover.goal_id) == (TaskKind.SUBGOAL, world["goal"].id)
    update_task(task=leftover, actor=world["owner"], kind=TaskKind.LEFTOVER, goal=None)
    db_session.refresh(leftover)
    assert (leftover.kind, leftover.goal_id) == (TaskKind.LEFTOVER, None)
    with pytest.raises(ValidationError):
        update_task(task=leftover, actor=world["owner"], kind=TaskKind.SUBGOAL)
    world["initiative"].is_archived = True
    db_session.commit()
    with pytest.raises(PermissionError):
        update_task(task=task, actor=world["owner"], title="y")
