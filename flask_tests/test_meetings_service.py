from datetime import date, datetime

import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Goal,
    Initiative,
    Membership,
    Role,
    Task,
    TaskKind,
    TaskStatus,
    User,
)
from flask_app.models.common import utcnow
from flask_app.services.accounts import create_user
from flask_app.services.meetings import save_meeting
from flask_app.services.progress import goal_progress
from flask_app.services.tasks import update_task_progress


@pytest.fixture
def meeting_world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x", email="m@example.com")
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
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "initiative": initiative,
    }


def _fields(world, **over):
    base = {
        "title": "启动会",
        "held_at": datetime(2026, 12, 1, 9, 30),
        "location": "3楼会议室",
        "host": world["owner"],
        "attendees": [world["owner"], world["member"]],
        "other_attendees": "外部顾问",
        "content": "纪要正文",
        "conclusions": "结论：按期推进",
    }
    base.update(over)
    return base


def _row(world, **over):
    row = {
        "id": None,
        "title": "补充方案",
        "description": "",
        "assignee_id": world["member"].id,
        "due_date": date(2027, 1, 10),
    }
    row.update(over)
    return row


def test_create_meeting_with_leftovers_creates_tasks_and_logs(db_session, meeting_world):
    world = meeting_world
    meeting = save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        fields=_fields(world),
        leftovers=[_row(world)],
    )
    assert len(meeting.attendees) == 2
    task = meeting.leftover_tasks[0]
    assert (task.kind, task.assignee_id, task.due_date, task.initiative_id) == (
        TaskKind.LEFTOVER,
        world["member"].id,
        date(2027, 1, 10),
        world["initiative"].id,
    )
    assert db_session.scalar(
        db.select(ActivityLog.id).where(
            ActivityLog.entity_type == "meeting",
            ActivityLog.entity_id == meeting.id,
            ActivityLog.action == "meeting_created",
        )
    )


def test_edit_updates_leftover_without_resetting_status_progress_and_adds_new(
    db_session, meeting_world
):
    world = meeting_world
    meeting = save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        fields=_fields(world),
        leftovers=[_row(world)],
    )
    task = meeting.leftover_tasks[0]
    update_task_progress(
        task=task, actor=world["member"], status=TaskStatus.IN_PROGRESS, progress=50
    )
    save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        meeting=meeting,
        fields=_fields(world, conclusions="结论2"),
        leftovers=[
            _row(world, id=task.id, title="改标题", assignee_id=None, due_date=None),
            _row(world, title="新增项"),
        ],
    )
    db_session.refresh(task)
    assert (task.title, task.progress, task.status, task.assignee_id) == (
        "改标题",
        50,
        TaskStatus.IN_PROGRESS,
        None,
    )
    assert len(meeting.leftover_tasks) == 2
    log = sorted(
        db_session.scalars(
            db.select(ActivityLog).where(
                ActivityLog.entity_type == "meeting", ActivityLog.entity_id == meeting.id
            )
        ).all(),
        key=lambda item: item.id,
    )[-1]
    assert log.action == "meeting_updated"


def test_foreign_leftover_id_rejected_atomically(db_session, meeting_world):
    world = meeting_world
    other_init = Initiative(name="B", created_by=world["admin"])
    db_session.add(other_init)
    db_session.flush()
    db_session.add(Membership(initiative=other_init, user=world["owner"], role=Role.OWNER))
    db_session.commit()
    meeting2 = save_meeting(
        actor=world["owner"],
        initiative=other_init,
        fields=_fields(world),
        leftovers=[_row(world)],
    )
    foreign = meeting2.leftover_tasks[0]
    with pytest.raises(ValidationError):
        save_meeting(
            actor=world["owner"],
            initiative=world["initiative"],
            fields=_fields(world),
            leftovers=[_row(world), _row(world, id=foreign.id, title="偷改")],
        )
    assert not db_session.scalar(
        db.select(Task.id).where(Task.initiative_id == world["initiative"].id)
    )
    db_session.refresh(foreign)
    assert foreign.title != "偷改"


def test_member_cannot_save_and_blank_conclusions_rejected(db_session, meeting_world):
    world = meeting_world
    with pytest.raises(PermissionError):
        save_meeting(actor=world["member"], initiative=world["initiative"], fields=_fields(world))
    with pytest.raises(ValidationError):
        save_meeting(
            actor=world["owner"],
            initiative=world["initiative"],
            fields=_fields(world, conclusions="  "),
        )


def test_deactivated_leftover_assignee_kept_only_on_own_row(db_session, meeting_world):
    world = meeting_world
    meeting = save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        fields=_fields(world),
        leftovers=[_row(world)],
    )
    task = meeting.leftover_tasks[0]
    world["member"].is_active = False
    db_session.commit()
    other = create_user("inactive2", password="x", is_active=False)
    save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        meeting=meeting,
        fields=_fields(world, conclusions="结论2"),
        leftovers=[_row(world, id=task.id, title="改标题", assignee_id=world["member"].id)],
    )
    db_session.refresh(task)
    assert task.assignee_id == world["member"].id
    with pytest.raises(ValidationError):
        save_meeting(
            actor=world["owner"],
            initiative=world["initiative"],
            meeting=meeting,
            fields=_fields(world, conclusions="结论3"),
            leftovers=[_row(world, id=task.id, assignee_id=other.id)],
        )


def test_leftover_with_goal_is_subgoal_in_single_task_record(db_session, meeting_world):
    world = meeting_world
    goal = Goal(initiative=world["initiative"], title="G", created_by=world["owner"])
    db_session.add(goal)
    db_session.commit()
    meeting = save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        fields=_fields(world),
        leftovers=[_row(world, title="兼子目标", goal_id=goal.id)],
    )
    task = meeting.leftover_tasks[0]
    assert (task.kind, task.goal_id, task.meeting_id) == (TaskKind.SUBGOAL, goal.id, meeting.id)
    assert db_session.scalar(
        db.select(db.func.count()).select_from(Task).where(Task.title == "兼子目标")
    ) == 1
    update_task_progress(
        task=task, actor=world["member"], status=TaskStatus.IN_PROGRESS, progress=50
    )
    db_session.refresh(goal)
    assert goal_progress(goal) == 50


def test_edit_leftover_goal_toggles_subgoal_and_keeps_single_task(db_session, meeting_world):
    world = meeting_world
    goal = Goal(initiative=world["initiative"], title="G", created_by=world["owner"])
    db_session.add(goal)
    db_session.commit()
    meeting = save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        fields=_fields(world),
        leftovers=[_row(world)],
    )
    task = meeting.leftover_tasks[0]
    update_task_progress(
        task=task, actor=world["member"], status=TaskStatus.IN_PROGRESS, progress=40
    )
    save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        meeting=meeting,
        fields=_fields(world, conclusions="结论2"),
        leftovers=[_row(world, id=task.id, goal_id=goal.id)],
    )
    db_session.refresh(task)
    assert (task.kind, task.goal_id, task.progress) == (TaskKind.SUBGOAL, goal.id, 40)
    assert db_session.scalar(
        db.select(db.func.count()).select_from(Task).where(Task.title == "补充方案")
    ) == 1
    db_session.refresh(goal)
    assert goal_progress(goal) == 40

    save_meeting(
        actor=world["owner"],
        initiative=world["initiative"],
        meeting=meeting,
        fields=_fields(world, conclusions="结论3"),
        leftovers=[_row(world, id=task.id, goal_id=None)],
    )
    db_session.refresh(task)
    assert (task.kind, task.goal_id) == (TaskKind.LEFTOVER, None)
    db_session.refresh(goal)
    assert goal_progress(goal) is None


def test_leftover_goal_must_belong_to_initiative(db_session, meeting_world):
    world = meeting_world
    other_init = Initiative(name="B", created_by=world["admin"])
    db_session.add(other_init)
    db_session.flush()
    other_goal = Goal(initiative=other_init, title="OG", created_by=world["admin"])
    db_session.add(other_goal)
    db_session.commit()
    with pytest.raises(ValidationError):
        save_meeting(
            actor=world["owner"],
            initiative=world["initiative"],
            fields=_fields(world),
            leftovers=[_row(world, title="非法", goal_id=other_goal.id)],
        )
    assert not db_session.scalar(
        db.select(Task.id).where(Task.initiative_id == world["initiative"].id)
    )
