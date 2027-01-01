from datetime import timedelta

from flask_app.extensions import db
from flask_app.models import Initiative, Membership, Priority, Role, Task, TaskKind, TaskStatus, User
from flask_app.models.common import local_today, utcnow
from flask_app.services.initiatives import create_initiative, set_archived
from flask_app.services.insights import management_overview
from flask_app.services.tasks import create_task, update_task_progress


def _build_overview_world(db_session):
    admin = User(username="admin", password="x", is_staff=True)
    owner = User(username="owner", password="x")
    member = User(username="member", password="x")
    db_session.add_all([admin, owner, member])
    db_session.commit()
    initiative = create_initiative(actor=admin, name="统计专项A", owner_ids=[owner.id])
    db_session.add(Membership(initiative=initiative, user=member, role=Role.MEMBER))
    db_session.commit()
    today = local_today()
    overdue = create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="逾期关注任务",
        assignee=member,
        due_date=today - timedelta(days=2),
    )
    update_task_progress(
        task=overdue,
        actor=member,
        status=TaskStatus.IN_PROGRESS,
        progress=20,
    )
    create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="临期关注任务",
        assignee=member,
        due_date=today + timedelta(days=1),
    )
    create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="未分配临期任务",
        due_date=today + timedelta(days=3),
    )
    create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="远期任务",
        assignee=member,
        due_date=today + timedelta(days=10),
    )
    done = create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="近期完成任务",
        assignee=member,
    )
    update_task_progress(
        task=done, actor=member, status=TaskStatus.DONE, progress=100
    )
    old_done = create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="早期完成任务",
        assignee=member,
    )
    update_task_progress(
        task=old_done, actor=member, status=TaskStatus.DONE, progress=100
    )
    old_done.completed_at = utcnow() - timedelta(days=60)
    db_session.commit()
    cancelled = create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="已取消任务",
        assignee=member,
        due_date=today - timedelta(days=3),
    )
    update_task_progress(
        task=cancelled, actor=owner, status=TaskStatus.CANCELLED, progress=0
    )
    archived = create_initiative(actor=admin, name="归档统计专项", owner_ids=[owner.id])
    create_task(
        initiative=archived,
        actor=owner,
        kind=TaskKind.OTHER,
        title="归档逾期任务",
        assignee=member,
        due_date=today - timedelta(days=5),
    )
    set_archived(initiative=archived, actor=admin, archived=True)
    return {"admin": admin, "owner": owner, "member": member, "initiative": initiative}


def test_management_overview_metrics_and_tables(db_session):
    world = _build_overview_world(db_session)
    data = management_overview()
    totals = data["totals"]
    assert totals["active_initiatives"] == 1
    assert totals["open_tasks"] == 4
    assert totals["overdue_tasks"] == 1
    assert totals["due_soon_tasks"] == 2
    assert totals["completed_recent"] == 1

    row = data["initiative_rows"][0]
    assert row["initiative"].id == world["initiative"].id
    assert row["stats"]["total"] == 7
    assert row["stats"]["not_started"] == 3
    assert row["stats"]["in_progress"] == 1
    assert row["stats"]["done"] == 2
    assert row["stats"]["cancelled"] == 1
    assert row["stats"]["overdue"] == 1
    assert row["stats"]["due_soon"] == 2

    member_row = data["member_rows"][0]
    assert (
        member_row["open_count"],
        member_row["overdue_count"],
        member_row["due_soon_count"],
        member_row["done_recent_count"],
    ) == (3, 1, 1, 1)
    assert data["unassigned"]["open_count"] == 1
    assert data["unassigned"]["due_soon_count"] == 1
    attention = data["attention_tasks"]
    assert [task.title for task in attention] == ["逾期关注任务", "临期关注任务", "未分配临期任务"]
    assert attention[0].insight_due_state == "overdue"
    assert attention[1].insight_due_state == "due_soon"
    assert data["attention_total"] == 3


def test_management_overview_no_active_initiatives(db_session, monkeypatch):
    world = _build_overview_world(db_session)
    world["initiative"].is_archived = True
    db_session.commit()
    data = management_overview()
    assert data["totals"]["active_initiatives"] == 0
    assert data["attention_tasks"] == []
