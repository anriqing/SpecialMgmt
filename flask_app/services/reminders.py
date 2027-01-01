"""Task reminder scheduling helpers."""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import current_app

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import TaskReminder
from flask_app.services.permissions import can_edit_task

SHANGHAI = ZoneInfo("Asia/Shanghai")
DUE_HOUR = 18
DUE_MINUTE = 0
MAX_OFFSET_MINUTES = 365 * 24 * 60
PRESETS = (
    ("3d", 3 * 24 * 60),
    ("1d", 24 * 60),
    ("2h", 120),
    ("due", 0),
)


def _aware_now(now=None):
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=SHANGHAI)
    return now


def _naive_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=SHANGHAI)
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _aware_stored_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def default_offset_minutes() -> int:
    days = 3
    try:
        days = int(current_app.config.get("REMINDER_DAYS_BEFORE", 3))
    except RuntimeError:
        pass
    return max(0, days) * 24 * 60


def task_deadline(task):
    if task.due_date is None:
        return None
    return datetime.combine(task.due_date, time(DUE_HOUR, DUE_MINUTE), tzinfo=SHANGHAI)


def default_reminder_time(task):
    deadline = task_deadline(task)
    if deadline is None:
        return None
    return deadline - timedelta(minutes=default_offset_minutes())


def reminder_time(reminder):
    if reminder.offset_minutes is not None:
        deadline = task_deadline(reminder.task)
        if deadline is None:
            return None
        return deadline - timedelta(minutes=reminder.offset_minutes)
    return _aware_stored_utc(reminder.remind_at)


def offset_label(minutes) -> str:
    if minutes is None:
        return "指定时间"
    minutes = int(minutes)
    if minutes == 0:
        return "截止时"
    if minutes % 1440 == 0:
        return f"截止前 {minutes // 1440} 天"
    if minutes % 60 == 0:
        return f"截止前 {minutes // 60} 小时"
    return f"截止前 {minutes} 分钟"


def reminder_label(reminder) -> str:
    if reminder.offset_minutes is not None:
        return offset_label(reminder.offset_minutes)
    return "指定时间"


def preset_offset_minutes(key):
    for preset_key, minutes in PRESETS:
        if preset_key == key:
            return minutes
    return None


def parse_reminder_datetime(raw):
    text = (raw or "").strip()
    if not text:
        raise ValidationError("请选择提醒时间")
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        raise ValidationError("提醒时间格式无效")
    if value.tzinfo is None:
        value = value.replace(tzinfo=SHANGHAI)
    return value


def add_reminder(*, task, actor, offset_minutes=None, remind_at=None):
    if not can_edit_task(actor, task):
        raise PermissionError("无权管理该任务提醒")
    now = _aware_now()
    if (offset_minutes is None) == (remind_at is None):
        raise ValidationError("请提供提醒时间")
    stored_remind_at = None
    if offset_minutes is not None:
        if isinstance(offset_minutes, bool) or not isinstance(offset_minutes, int):
            raise ValidationError("提醒提前量无效")
        if not 0 <= offset_minutes <= MAX_OFFSET_MINUTES:
            raise ValidationError("提醒提前量超出范围")
        if task.due_date is None:
            raise ValidationError("请先设置任务截止日期")
        scheduled = task_deadline(task) - timedelta(minutes=offset_minutes)
    else:
        if remind_at.tzinfo is None:
            remind_at = remind_at.replace(tzinfo=SHANGHAI)
        if remind_at <= now:
            raise ValidationError("提醒时间已过，请选择更晚的时间")
        scheduled = remind_at
        stored_remind_at = _naive_utc(remind_at)
    if scheduled is None:
        raise ValidationError("无法计算提醒时间")
    if scheduled <= now:
        raise ValidationError("提醒时间已过，请选择更晚的时间")
    duplicate = db.session.scalar(
        db.select(TaskReminder.id).where(
            TaskReminder.task_id == task.id,
            TaskReminder.offset_minutes == offset_minutes,
            TaskReminder.remind_at == stored_remind_at,
            TaskReminder.sent_at.is_(None),
        )
    )
    if duplicate:
        raise ValidationError("相同提醒已存在")
    reminder = TaskReminder(
        task=task,
        offset_minutes=offset_minutes,
        remind_at=stored_remind_at,
        created_by=actor,
    )
    db.session.add(reminder)
    db.session.commit()
    return reminder


def delete_reminder(*, reminder, actor):
    if not can_edit_task(actor, reminder.task):
        raise PermissionError("无权管理该任务提醒")
    db.session.delete(reminder)
    db.session.commit()


def reset_relative_reminders(task):
    for reminder in task.reminders:
        if reminder.offset_minutes is not None and reminder.sent_at is not None:
            reminder.sent_at = None


def reminder_context(task, user) -> dict:
    now = _aware_now()
    reminders = []
    if task.id is not None:
        reminders = list(
            db.session.scalars(
                db.select(TaskReminder)
                .where(TaskReminder.task_id == task.id)
                .order_by(TaskReminder.id)
            )
        )
    items = []
    for reminder in reminders:
        scheduled = reminder_time(reminder)
        items.append(
            {
                "reminder": reminder,
                "label": reminder_label(reminder),
                "scheduled_at": scheduled,
                "is_default": False,
                "is_sent": reminder.sent_at is not None,
                "sent_at": reminder.sent_at,
                "is_past": reminder.sent_at is None
                and scheduled is not None
                and scheduled <= now,
            }
        )
    items.sort(
        key=lambda item: (
            item["scheduled_at"] is None,
            item["scheduled_at"] or now,
            item["reminder"].id if item["reminder"] else 0,
        )
    )
    if not reminders and task.due_date:
        scheduled = default_reminder_time(task)
        if scheduled is not None:
            items.append(
                {
                    "reminder": None,
                    "label": offset_label(default_offset_minutes()) + "（默认）",
                    "scheduled_at": scheduled,
                    "is_default": True,
                    "is_sent": False,
                    "sent_at": None,
                    "is_past": scheduled <= now,
                }
            )
    can_manage = can_edit_task(user, task)
    presets = []
    if can_manage and task.due_date:
        deadline = task_deadline(task)
        for key, minutes in PRESETS:
            scheduled = deadline - timedelta(minutes=minutes)
            if scheduled > now:
                presets.append(
                    {"key": key, "label": offset_label(minutes), "offset_minutes": minutes}
                )
    return {
        "reminder_items": items,
        "reminder_presets": presets,
        "can_manage_reminders": can_manage,
        "reminder_min_at": now.astimezone(SHANGHAI).strftime("%Y-%m-%dT%H:%M"),
        "reminder_note": (
            f"提醒按截止日 {DUE_HOUR:02d}:00 计算；未添加自定义提醒时，默认截止前 "
            f"{current_app.config.get('REMINDER_DAYS_BEFORE', 3)} 天提醒一次；逾期后每天提醒一次。"
        ),
    }
