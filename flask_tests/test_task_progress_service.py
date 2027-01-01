import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Initiative,
    Membership,
    Role,
    Task,
    TaskKind,
    TaskStatus,
    User,
)
from flask_app.services.tasks import create_task, update_task, update_task_progress


@pytest.fixture
def progress_world(db_session):
    admin = User(username="admin", password="x", is_staff=True)
    owner = User(username="owner", password="x")
    member = User(username="member", password="x")
    outsider = User(username="outsider", password="x")
    db_session.add_all([admin, owner, member, outsider])
    db_session.flush()
    initiative = Initiative(name="A", created_by=admin)
    db_session.add(initiative)
    db_session.flush()
    db_session.add_all(
        [
            Membership(initiative=initiative, user=owner, role=Role.OWNER),
            Membership(initiative=initiative, user=member, role=Role.MEMBER),
            Membership(initiative=initiative, user=outsider, role=Role.MEMBER),
        ]
    )
    db_session.commit()
    task = create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="t",
        assignee=member,
    )
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "outsider": outsider,
        "initiative": initiative,
        "task": task,
    }


def test_assignee_updates_own_task_and_note_logged(db_session, progress_world):
    w = progress_world
    update_task_progress(
        task=w["task"],
        actor=w["member"],
        status=TaskStatus.IN_PROGRESS,
        progress=60,
        note="完成初稿",
    )
    db_session.refresh(w["task"])
    assert (w["task"].status, w["task"].progress) == (TaskStatus.IN_PROGRESS, 60)
    log = sorted(
        db_session.scalars(
            db.select(ActivityLog).where(
                ActivityLog.entity_type == "task",
                ActivityLog.entity_id == w["task"].id,
                ActivityLog.action == "progress_updated",
            )
        ).all(),
        key=lambda item: item.id,
    )[-1]
    assert (log.action, log.note) == ("progress_updated", "完成初稿")
    assert {c["field"] for c in log.changes} == {"状态", "进度"}


def test_owner_and_admin_can_update_any_task(db_session, progress_world):
    w = progress_world
    update_task_progress(
        task=w["task"], actor=w["owner"], status=TaskStatus.IN_PROGRESS, progress=10
    )
    update_task_progress(
        task=w["task"], actor=w["admin"], status=TaskStatus.IN_PROGRESS, progress=20
    )
    db_session.refresh(w["task"])
    assert w["task"].progress == 20


def test_other_member_cannot_update(db_session, progress_world):
    with pytest.raises(PermissionError):
        update_task_progress(
            task=progress_world["task"],
            actor=progress_world["outsider"],
            status=TaskStatus.IN_PROGRESS,
            progress=10,
        )


def test_cancelled_and_archived_tasks_rejected(db_session, progress_world):
    w = progress_world
    update_task(task=w["task"], actor=w["owner"], status=TaskStatus.CANCELLED)
    with pytest.raises(PermissionError):
        update_task_progress(
            task=w["task"], actor=w["member"], status=TaskStatus.IN_PROGRESS, progress=10
        )
    w["task"].status = TaskStatus.IN_PROGRESS
    w["initiative"].is_archived = True
    db_session.commit()
    with pytest.raises(PermissionError):
        update_task_progress(
            task=w["task"], actor=w["member"], status=TaskStatus.IN_PROGRESS, progress=10
        )


def test_done_forces_100_and_out_of_range_progress_rejected(db_session, progress_world):
    w = progress_world
    update_task_progress(
        task=w["task"], actor=w["member"], status=TaskStatus.DONE, progress=55
    )
    db_session.refresh(w["task"])
    assert w["task"].progress == 100
    assert w["task"].completed_at is not None
    with pytest.raises(ValidationError):
        update_task_progress(
            task=w["task"], actor=w["member"], status=TaskStatus.IN_PROGRESS, progress=101
        )
    with pytest.raises(ValidationError):
        update_task_progress(
            task=w["task"], actor=w["member"], status="bogus", progress=10
        )
