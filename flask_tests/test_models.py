from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Attachment,
    Goal,
    Meeting,
    Membership,
    Initiative,
    Role,
    Task,
    TaskComment,
    TaskKind,
    TaskReminder,
    TaskStatus,
    User,
)
from flask_app.models.common import utcnow


@pytest.fixture
def seeded(db_session):
    admin = User(username="admin", password="!", is_staff=True, is_superuser=True)
    owner = User(username="owner", password="x", name="Owner")
    member = User(
        username="member",
        password="x",
        display_name="Member Display",
        email="member@example.com",
    )
    db_session.add_all([admin, owner, member])
    db_session.flush()
    initiative = Initiative(name="专项A", created_by=owner)
    db_session.add(initiative)
    db_session.flush()
    membership = Membership(initiative=initiative, user=owner, role=Role.OWNER)
    member_membership = Membership(initiative=initiative, user=member, role=Role.MEMBER)
    goal = Goal(initiative=initiative, title="目标1", created_by=owner)
    meeting = Meeting(
        initiative=initiative,
        title="启动会",
        held_at=datetime(2027, 1, 1, 9, 0),
        host=owner,
        created_by=owner,
    )
    meeting.attendees.append(member)
    db_session.add_all([membership, member_membership, goal, meeting])
    db_session.flush()
    task = Task(
        initiative=initiative,
        kind=TaskKind.SUBGOAL,
        goal=goal,
        title="任务1",
        assignee=member,
        status=TaskStatus.IN_PROGRESS,
        progress=40,
        priority="medium",
        due_date=date(2027, 1, 10),
        created_by=owner,
    )
    task.watchers.append(owner)
    db_session.add(task)
    db_session.commit()
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "initiative": initiative,
        "goal": goal,
        "meeting": meeting,
        "task": task,
    }


def test_alembic_upgrade_creates_all_tables(migrated_app):
    with migrated_app.app_context():
        names = set(inspect(db.engine).get_table_names())
    assert {
        "users",
        "initiatives",
        "memberships",
        "goals",
        "meetings",
        "meeting_attendees",
        "tasks",
        "task_watchers",
        "task_reminders",
        "task_comments",
        "attachments",
        "activity_logs",
    }.issubset(names)
    assert "django_migrations" not in names
    assert "django_content_type" not in names


def test_user_defaults_label_and_login_properties(db_session):
    user = User(username="alice", password="x", name="", display_name="Alice Display")
    db_session.add(user)
    db_session.flush()
    assert user.is_active is True
    assert user.is_staff is False
    assert user.is_ldap is False
    assert user.label == "Alice Display"
    assert user.is_authenticated is True
    assert user.is_anonymous is False
    assert user.get_id() == str(user.id)
    user.name = "真实姓名"
    assert user.label == "真实姓名"
    user.name = ""
    user.display_name = ""
    assert user.label == "alice"


def test_relationships_and_membership_unique_constraint(db_session, seeded):
    initiative = seeded["initiative"]
    task = seeded["task"]
    assert seeded["member"] not in task.watchers
    assert seeded["owner"] in task.watchers
    assert seeded["member"] in seeded["meeting"].attendees
    assert task in initiative.tasks
    db_session.add(
        Membership(
            initiative=initiative,
            user=seeded["owner"],
            role=Role.MEMBER,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_task_reminder_check_constraint(db_session, seeded):
    task_id = seeded["task"].id
    db_session.add(TaskReminder(task_id=task_id))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
    task = db_session.get(Task, task_id)
    db_session.add(TaskReminder(task=task, offset_minutes=180))
    db_session.flush()


def test_attachment_target_resolver(db_session, seeded):
    attachment = Attachment(
        target_type="task",
        target_id=seeded["task"].id,
        file="attachments/a.png",
        thumbnail="attachments/thumbnails/a.png",
        original_name="a.png",
        size=10,
        mime_type="image/png",
        uploaded_by=seeded["owner"],
        is_image=True,
        width=20,
        height=10,
    )
    db_session.add(attachment)
    db_session.flush()
    assert attachment.target == seeded["task"]
    bad = Attachment(
        target_type="bogus",
        target_id=1,
        file="attachments/b.bin",
        original_name="b.bin",
        size=1,
        uploaded_by=seeded["owner"],
    )
    db_session.add(bad)
    db_session.flush()
    assert bad.target is None


def test_task_overdue_and_upcoming_properties(migrated_app, db_session):
    now = utcnow()
    owner = User(username="o", password="x")
    db_session.add(owner)
    db_session.flush()
    initiative = Initiative(name="I", created_by=owner)
    db_session.add(initiative)
    db_session.flush()
    today = datetime.now(timezone(timedelta(hours=8))).date()
    overdue = Task(
        initiative=initiative,
        kind=TaskKind.OTHER,
        title="overdue",
        status=TaskStatus.IN_PROGRESS,
        due_date=today - timedelta(days=1),
        created_by=owner,
    )
    upcoming = Task(
        initiative=initiative,
        kind=TaskKind.OTHER,
        title="upcoming",
        status=TaskStatus.NOT_STARTED,
        due_date=today + timedelta(days=1),
        created_by=owner,
    )
    done = Task(
        initiative=initiative,
        kind=TaskKind.OTHER,
        title="done",
        status=TaskStatus.DONE,
        due_date=today - timedelta(days=1),
        created_by=owner,
    )
    db_session.add_all([overdue, upcoming, done])
    db_session.flush()
    assert overdue.is_overdue is True
    assert done.is_overdue is False
    assert upcoming.is_upcoming is True
    assert done.is_upcoming is False


def test_delete_task_cascades_comments_reminders_keeps_activity_log(db_session, seeded):
    task = seeded["task"]
    task_id = task.id
    comment = TaskComment(task=task, author=seeded["member"], content="hello")
    reminder = TaskReminder(task=task, offset_minutes=60)
    log = ActivityLog(
        initiative=seeded["initiative"],
        entity_type="task",
        entity_id=task_id,
        actor=seeded["owner"],
        action="created",
        summary="创建任务",
        changes=[{"field": "标题", "old": "", "new": task.title}],
    )
    db_session.add_all([comment, reminder, log])
    db_session.commit()
    comment_id = comment.id
    reminder_id = reminder.id
    db_session.delete(task)
    db_session.commit()
    db_session.expire_all()
    assert db_session.get(TaskComment, comment_id) is None
    assert db_session.get(TaskReminder, reminder_id) is None
    assert db_session.query(ActivityLog).filter_by(entity_type="task", entity_id=task_id).count() == 1
    assert db_session.get(ActivityLog, log.id) is not None
