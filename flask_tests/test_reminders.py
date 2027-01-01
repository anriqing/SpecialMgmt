from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import Initiative, Membership, Role, Task, TaskKind, TaskReminder, TaskStatus, User
from flask_app.services.reminders import (
    DUE_HOUR,
    add_reminder,
    default_reminder_time,
    delete_reminder,
    offset_label,
    parse_reminder_datetime,
    preset_offset_minutes,
    reminder_context,
    reminder_label,
    reminder_time,
    task_deadline,
)

SHANGHAI = ZoneInfo("Asia/Shanghai")
TODAY = date(2026, 12, 27)


def at(day, hour=10, minute=0):
    return datetime.combine(day, time(hour, minute), tzinfo=SHANGHAI)


@pytest.fixture
def reminder_world(db_session, migrated_app, monkeypatch):
    monkeypatch.setitem(migrated_app.config, "REMINDER_DAYS_BEFORE", 3)
    owner = User(username="owner", password="x", email="owner@example.com")
    member = User(username="member", password="x", email="member@example.com")
    db_session.add_all([owner, member])
    db_session.flush()
    initiative = Initiative(name="专项A", created_by=owner)
    db_session.add(initiative)
    db_session.flush()
    db_session.add_all(
        [
            Membership(initiative=initiative, user=owner, role=Role.OWNER),
            Membership(initiative=initiative, user=member, role=Role.MEMBER),
        ]
    )
    db_session.commit()
    return {"owner": owner, "member": member, "initiative": initiative}


def _task(world, title="t", due=TODAY + timedelta(days=3), **overrides):
    data = dict(
        initiative=world["initiative"],
        kind=TaskKind.OTHER,
        title=title,
        due_date=due,
        assignee=world["member"],
        status=TaskStatus.IN_PROGRESS,
        progress=0,
        created_by=world["owner"],
    )
    data.update(overrides)
    task = Task(**data)
    db.session.add(task)
    db.session.commit()
    return task


def test_deadline_offsets_and_labels(reminder_world):
    task = _task(reminder_world)
    assert DUE_HOUR == 18
    assert task_deadline(task) == at(TODAY + timedelta(days=3), 18, 0)
    assert default_reminder_time(task) == at(TODAY, 18, 0)
    assert offset_label(0) == "截止时"
    assert offset_label(3 * 1440) == "截止前 3 天"
    assert offset_label(120) == "截止前 2 小时"
    assert offset_label(30) == "截止前 30 分钟"
    assert offset_label(None) == "指定时间"
    assert preset_offset_minutes("3d") == 3 * 1440
    assert preset_offset_minutes("1d") == 1440
    assert preset_offset_minutes("2h") == 120
    assert preset_offset_minutes("due") == 0
    assert preset_offset_minutes("bogus") is None
    assert task_deadline(_task(reminder_world, title="nodue", due=None)) is None


def test_add_relative_and_absolute_reminders_and_validate(reminder_world, monkeypatch):
    world = reminder_world
    task = _task(world)
    monkeypatch.setattr(
        "flask_app.services.reminders._aware_now",
        lambda now=None: at(TODAY, 9, 0),
    )
    relative = add_reminder(task=task, actor=world["owner"], offset_minutes=180)
    assert relative.offset_minutes == 180
    assert reminder_time(relative) == task_deadline(task) - timedelta(minutes=180)
    assert reminder_label(relative) == "截止前 3 小时"
    with pytest.raises(ValidationError, match="相同提醒已存在"):
        add_reminder(task=task, actor=world["owner"], offset_minutes=180)

    absolute = add_reminder(
        task=task, actor=world["owner"], remind_at=at(TODAY + timedelta(days=1), 9, 0)
    )
    assert reminder_label(absolute) == "指定时间"
    assert reminder_time(absolute) == at(TODAY + timedelta(days=1), 9, 0)

    with pytest.raises(PermissionError):
        add_reminder(task=task, actor=world["member"], offset_minutes=60)
    with pytest.raises(ValidationError, match="请提供提醒时间"):
        add_reminder(task=task, actor=world["owner"])
    with pytest.raises(ValidationError, match="请提供提醒时间"):
        add_reminder(task=task, actor=world["owner"], offset_minutes=60, remind_at=at(TODAY, 10))
    with pytest.raises(ValidationError, match="已过"):
        add_reminder(task=task, actor=world["owner"], offset_minutes=10 * 1440)
    with pytest.raises(ValidationError, match="截止日期"):
        add_reminder(
            task=_task(world, title="nodue", due=None),
            actor=world["owner"],
            offset_minutes=60,
        )
    with pytest.raises(ValidationError, match="提醒时间格式无效"):
        parse_reminder_datetime("not-a-date")
    with pytest.raises(ValidationError, match="请选择提醒时间"):
        parse_reminder_datetime("")


def test_delete_reminder_permission_and_reset_relative(reminder_world, monkeypatch):
    world = reminder_world
    task = _task(world)
    monkeypatch.setattr(
        "flask_app.services.reminders._aware_now",
        lambda now=None: at(TODAY, 9, 0),
    )
    reminder = add_reminder(task=task, actor=world["owner"], offset_minutes=60)
    with pytest.raises(PermissionError):
        delete_reminder(reminder=reminder, actor=world["member"])
    delete_reminder(reminder=reminder, actor=world["owner"])
    assert db.session.get(TaskReminder, reminder.id) is None


def test_reminder_context_default_and_presets(reminder_world, monkeypatch):
    world = reminder_world
    task = _task(world)
    monkeypatch.setattr(
        "flask_app.services.reminders._aware_now",
        lambda now=None: at(TODAY, 9, 0),
    )
    context = reminder_context(task, world["owner"])
    assert context["can_manage_reminders"] is True
    assert len(context["reminder_items"]) == 1
    item = context["reminder_items"][0]
    assert item["is_default"] is True
    assert item["label"] == "截止前 3 天（默认）"
    assert [preset["key"] for preset in context["reminder_presets"]] == ["3d", "1d", "2h", "due"]
    assert context["reminder_min_at"] == "2026-12-27T09:00"
    assert "截止日 18:00" in context["reminder_note"]
    assert reminder_context(task, world["member"])["can_manage_reminders"] is False


# ---- send_reminders engine tests ----

from flask_app.extensions import mail
from flask_app.models.common import utcnow
from flask_app.services.accounts import create_user
from flask_app.services.notifications import send_reminders
from flask_app.services.reminders import _naive_utc
from flask_app.services.tasks import update_task


def _send_task(world, title, due, assignee=None, status=TaskStatus.IN_PROGRESS):
    task = Task(
        initiative=world["initiative"],
        kind=TaskKind.OTHER,
        title=title,
        due_date=due,
        assignee=assignee,
        status=status,
        progress=0,
        created_by=world["owner"],
    )
    db.session.add(task)
    db.session.commit()
    return task


def test_default_reminder_sends_once_at_three_days_before_deadline(reminder_world, migrated_app, monkeypatch):
    world = reminder_world
    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", True)
    monkeypatch.setitem(migrated_app.config, "REMINDER_DAYS_BEFORE", 3)
    monkeypatch.setitem(migrated_app.config, "SITE_URL", "http://sm.internal:8000")
    task = _send_task(world, "默认提醒任务", TODAY + timedelta(days=3), world["member"])
    assert default_reminder_time(task) == at(TODAY, 18, 0)
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY, 17, 0)) == 0
        assert outbox == []
        assert send_reminders(now=at(TODAY, 18, 5)) == 1
        assert [m.recipients for m in outbox] == [["member@example.com"]]
        assert "截止前 3 天" in outbox[0].subject
        assert "#eef1f5" in outbox[0].html
        reminder = db.session.scalar(db.select(TaskReminder).where(TaskReminder.task_id == task.id))
        assert reminder.offset_minutes == 3 * 24 * 60
        assert reminder.sent_at is not None
        assert send_reminders(now=at(TODAY, 19, 0)) == 0
        assert len(outbox) == 1


def test_multiple_relative_absolute_and_absolute_without_due_date(reminder_world, migrated_app, monkeypatch):
    world = reminder_world
    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", True)
    monkeypatch.setitem(migrated_app.config, "REMINDER_DAYS_BEFORE", 3)
    monkeypatch.setitem(migrated_app.config, "SITE_URL", "http://sm.internal:8000")
    task = _send_task(world, "多提醒任务", TODAY + timedelta(days=10), world["member"])
    db.session.add_all(
        [
            TaskReminder(task=task, offset_minutes=5 * 24 * 60),
            TaskReminder(task=task, offset_minutes=24 * 60),
            TaskReminder(task=task, remind_at=utcnow() + timedelta(days=6)),
        ]
    )
    db.session.commit()
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY + timedelta(days=5), 18, 5)) == 1
        assert "截止前 5 天" in outbox[0].subject
        assert send_reminders(now=at(TODAY + timedelta(days=9), 18, 5)) == 1
        assert "截止前 1 天" in outbox[1].subject
        assert send_reminders(now=at(TODAY + timedelta(days=9), 19, 0)) == 0
    assert db.session.scalar(
        db.select(db.func.count()).select_from(TaskReminder).where(
            TaskReminder.task_id == task.id, TaskReminder.sent_at.is_not(None)
        )
    ) >= 2

    no_due = _send_task(world, "无截止日期任务", None, world["member"])
    db.session.add(TaskReminder(task=no_due, remind_at=_naive_utc(at(TODAY, 9, 0))))
    db.session.commit()
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY, 9, 5)) == 1
        assert outbox[0].recipients == ["member@example.com"]


def test_overdue_daily_dedupe_unassigned_owners_and_excluded_states(reminder_world, migrated_app, monkeypatch):
    world = reminder_world
    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", True)
    monkeypatch.setitem(migrated_app.config, "REMINDER_DAYS_BEFORE", 3)
    monkeypatch.setitem(migrated_app.config, "SITE_URL", "http://sm.internal:8000")
    owner2 = create_user("owner2", password="x", email="owner2@example.com")
    db_session = db.session
    db_session.add(Membership(initiative_id=world["initiative"].id, user_id=owner2.id, role=Role.OWNER))
    db_session.commit()
    overdue = _send_task(world, "逾期的任务", TODAY - timedelta(days=1), world["member"])
    db_session.add(TaskReminder(task=overdue, offset_minutes=24 * 60))
    db_session.commit()
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY, 10, 0)) == 1
        assert outbox[0].recipients == ["member@example.com"]
        assert "已逾期" in outbox[0].subject
        db_session.refresh(overdue)
        assert overdue.overdue_reminded_on == TODAY
        assert send_reminders(now=at(TODAY, 11, 0)) == 0
        assert len(outbox) == 1
        assert send_reminders(now=at(TODAY + timedelta(days=1), 10, 0)) == 1
        assert len(outbox) == 2

    unassigned = _send_task(world, "无主任务", TODAY + timedelta(days=3), None)
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY + timedelta(days=2), 18, 5)) == 3
        assert sorted(m.recipients[0] for m in outbox) == sorted(
            ["member@example.com", "owner@example.com", "owner2@example.com"]
        )
        assert send_reminders(now=at(TODAY + timedelta(days=2), 18, 10)) == 0

    done = _send_task(world, "已完成", TODAY - timedelta(days=1), world["member"], TaskStatus.DONE)
    cancelled = _send_task(world, "已取消", TODAY - timedelta(days=1), world["member"], TaskStatus.CANCELLED)
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY + timedelta(days=2), 18, 5)) == 0
        assert outbox == []

    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", False)
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY + timedelta(days=5), 18, 5)) == 0
        assert outbox == []


def test_due_date_change_reschedules_relative_reminders(reminder_world, migrated_app, monkeypatch):
    world = reminder_world
    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", True)
    monkeypatch.setitem(migrated_app.config, "REMINDER_DAYS_BEFORE", 3)
    monkeypatch.setitem(migrated_app.config, "SITE_URL", "http://sm.internal:8000")
    task = _send_task(world, "改期任务", TODAY + timedelta(days=3), world["member"])
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY, 18, 5)) == 1
    update_task(task=task, actor=world["owner"], due_date=TODAY + timedelta(days=5))
    reminder = db.session.scalar(db.select(TaskReminder).where(TaskReminder.task_id == task.id))
    assert reminder.sent_at is None
    with mail.record_messages() as outbox:
        assert send_reminders(now=at(TODAY + timedelta(days=2), 18, 5)) == 1
        assert outbox[0].recipients == ["member@example.com"]
