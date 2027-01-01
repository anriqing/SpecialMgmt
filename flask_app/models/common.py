"""Shared enums, time helpers and association tables."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask_app.extensions import db

SHANGHAI = ZoneInfo("Asia/Shanghai")


class Role:
    OWNER = "owner"
    MEMBER = "member"
    CHOICES = ((OWNER, "Owner"), (MEMBER, "Member"))
    LABELS = dict(CHOICES)
    VALUES = (OWNER, MEMBER)


class TaskKind:
    SUBGOAL = "subgoal"
    LEFTOVER = "leftover"
    OTHER = "other"
    CHOICES = ((SUBGOAL, "子目标"), (LEFTOVER, "遗留事项"), (OTHER, "其他任务"))
    LABELS = dict(CHOICES)
    VALUES = (SUBGOAL, LEFTOVER, OTHER)


class TaskStatus:
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    CANCELLED = "cancelled"
    CHOICES = (
        (NOT_STARTED, "未开始"),
        (IN_PROGRESS, "进行中"),
        (DONE, "已完成"),
        (CANCELLED, "已取消"),
    )
    LABELS = dict(CHOICES)
    VALUES = (NOT_STARTED, IN_PROGRESS, DONE, CANCELLED)


class Priority:
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    CHOICES = ((HIGH, "高"), (MEDIUM, "中"), (LOW, "低"))
    LABELS = dict(CHOICES)
    VALUES = (HIGH, MEDIUM, LOW)


ACTIVITY_ACTION_META = {
    "progress_updated": ("进展更新", "progress"),
    "created": ("新建", "created"),
    "updated": ("更新", "updated"),
    "assigned": ("指派", "assigned"),
    "cancelled": ("取消", "danger"),
    "deleted": ("删除", "danger"),
    "goal_created": ("新建目标", "goal"),
    "goal_updated": ("更新目标", "goal"),
    "goal_deleted": ("删除目标", "danger"),
    "meeting_created": ("新建会议", "meeting"),
    "meeting_updated": ("更新会议", "meeting"),
    "attachment_added": ("上传附件", "attachment"),
    "attachment_removed": ("移除附件", "attachment"),
    "member_added": ("添加成员", "member"),
    "member_removed": ("移除成员", "member"),
    "owner_changed": ("变更角色", "member"),
    "archived": ("归档", "neutral"),
    "unarchived": ("取消归档", "neutral"),
}

ATTACHMENT_TARGET_TYPES = ("initiative", "meeting", "task", "activity_log", "comment")


def utcnow() -> datetime:
    """Return current UTC time as a naive datetime (SQLite storage convention)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def local_today():
    return datetime.now(timezone.utc).astimezone(SHANGHAI).date()


def to_local(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(SHANGHAI)


task_watchers = db.Table(
    "task_watchers",
    db.Column(
        "task_id",
        db.Integer,
        db.ForeignKey("tasks.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    db.Column(
        "user_id",
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)

meeting_attendees = db.Table(
    "meeting_attendees",
    db.Column(
        "meeting_id",
        db.Integer,
        db.ForeignKey("meetings.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    db.Column(
        "user_id",
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)
