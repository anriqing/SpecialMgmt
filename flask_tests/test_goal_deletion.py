import os

import pytest
from datetime import datetime

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Attachment,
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
from flask_app.services.accounts import create_user
from flask_app.services.goals import delete_goal, delete_subgoal
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task, update_task_progress


@pytest.fixture
def world(db_session, app):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    db_session.add(Membership(initiative=initiative, user=member, role=Role.MEMBER))
    db_session.commit()
    goal = Goal(initiative=initiative, title="目标一", created_by=owner)
    meeting = Meeting(
        initiative=initiative,
        title="启动会",
        held_at=datetime(2027, 1, 1, 9, 0),
        conclusions="结论",
        created_by=owner,
    )
    db_session.add_all([goal, meeting])
    db_session.commit()
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "initiative": initiative,
        "goal": goal,
        "meeting": meeting,
    }


def _task(owner, initiative, title, *, kind=TaskKind.SUBGOAL, goal=None, meeting=None):
    return create_task(
        initiative=initiative,
        actor=owner,
        kind=kind,
        title=title,
        goal=goal,
        meeting=meeting,
    )


def _attachment(db_session, owner, task, app, tmp_path):
    path = tmp_path / "media" / "attachments" / "sub.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"hello")
    attachment = Attachment(
        target_type="task",
        target_id=task.id,
        file="attachments/sub.txt",
        original_name="子目标附件.txt",
        size=5,
        mime_type="text/plain",
        uploaded_by=owner,
    )
    db_session.add(attachment)
    db_session.commit()
    return attachment, path


def test_delete_goal_without_subgoals_logs_and_checks_permission(db_session, world):
    with pytest.raises(PermissionError):
        delete_goal(goal=world["goal"], actor=world["member"])
    result = delete_goal(goal=world["goal"], actor=world["owner"])
    assert db_session.get(Goal, world["goal"].id) is None
    assert result["deleted_subgoals"] == 0
    assert db_session.scalar(
        db.select(ActivityLog.id).where(
            ActivityLog.entity_type == "goal", ActivityLog.action == "goal_deleted"
        )
    )


def test_keep_subgoals_converts_pure_to_other_and_meeting_linked_to_leftover(db_session, world):
    pure = _task(world["owner"], world["initiative"], "纯子目标", goal=world["goal"])
    update_task_progress(task=pure, actor=world["owner"], status=TaskStatus.IN_PROGRESS, progress=40)
    linked = _task(
        world["owner"],
        world["initiative"],
        "会议子目标",
        goal=world["goal"],
        meeting=world["meeting"],
    )
    result = delete_goal(goal=world["goal"], actor=world["owner"], delete_subgoals=False)
    db_session.refresh(pure)
    db_session.refresh(linked)
    assert db_session.get(Goal, world["goal"].id) is None
    assert (pure.kind, pure.goal_id, pure.progress) == (TaskKind.OTHER, None, 40)
    assert (linked.kind, linked.goal_id, linked.meeting_id) == (
        TaskKind.LEFTOVER,
        None,
        world["meeting"].id,
    )
    assert result["kept_subgoals"] == 2
    assert db_session.scalar(
        db.select(ActivityLog.id).where(
            ActivityLog.entity_type == "task",
            ActivityLog.entity_id == pure.id,
            ActivityLog.action == "updated",
        )
    )


def test_delete_all_subgoals_removes_tasks_attachments_and_files(db_session, world, app, tmp_path):
    subgoal = _task(world["owner"], world["initiative"], "待删除子目标", goal=world["goal"])
    other = _task(
        world["owner"], world["initiative"], "其他任务", kind=TaskKind.OTHER, goal=world["goal"]
    )
    attachment, path = _attachment(db_session, world["owner"], subgoal, app, tmp_path)
    result = delete_goal(goal=world["goal"], actor=world["owner"], delete_subgoals=True)
    assert db_session.get(Goal, world["goal"].id) is None
    assert db_session.get(Task, subgoal.id) is None
    assert db_session.get(Attachment, attachment.id) is None
    assert not path.exists()
    db_session.refresh(other)
    assert other.goal_id is None
    assert result["deleted_subgoals"] == 1


def test_delete_subgoal_deletes_attachments_and_rejects_non_subgoal(
    db_session, world, app, tmp_path
):
    subgoal = _task(world["owner"], world["initiative"], "可删子目标", goal=world["goal"])
    attachment, path = _attachment(db_session, world["owner"], subgoal, app, tmp_path)
    with pytest.raises(PermissionError):
        delete_subgoal(task=subgoal, actor=world["member"])
    result = delete_subgoal(task=subgoal, actor=world["owner"])
    assert result["title"] == "可删子目标"
    assert db_session.get(Task, subgoal.id) is None
    assert db_session.get(Attachment, attachment.id) is None
    assert not path.exists()
    other = _task(world["owner"], world["initiative"], "非子目标", kind=TaskKind.OTHER)
    with pytest.raises(ValidationError):
        delete_subgoal(task=other, actor=world["owner"])
