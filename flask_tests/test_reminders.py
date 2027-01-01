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
