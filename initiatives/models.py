import os
import uuid
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from django.utils.text import get_valid_filename


class Role(models.TextChoices):
    OWNER = "owner", "Owner"
    MEMBER = "member", "Member"


class TaskKind(models.TextChoices):
    SUBGOAL = "subgoal", "子目标"
    LEFTOVER = "leftover", "遗留事项"
    OTHER = "other", "其他任务"


class TaskStatus(models.TextChoices):
    NOT_STARTED = "not_started", "未开始"
    IN_PROGRESS = "in_progress", "进行中"
    DONE = "done", "已完成"
    CANCELLED = "cancelled", "已取消"


class Priority(models.TextChoices):
    HIGH = "high", "高"
    MEDIUM = "medium", "中"
    LOW = "low", "低"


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


def attachment_upload_to(instance, filename):
    safe_name = get_valid_filename(os.path.basename(filename.replace("\\", "/")))
    return f"attachments/{datetime.now():%Y/%m}/{uuid.uuid4().hex}_{safe_name}"


class Initiative(models.Model):
    name = models.CharField(max_length=200)
    background = models.TextField(blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_archived = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_initiatives"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class Membership(models.Model):
    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["initiative", "user"], name="uniq_membership_initiative_user"),
        ]


class Goal(models.Model):
    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="goals")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    sort_order = models.IntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_goals"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.title


class Meeting(models.Model):
    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="meetings")
    title = models.CharField(max_length=200)
    held_at = models.DateTimeField()
    location = models.CharField(max_length=200, blank=True)
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hosted_meetings",
    )
    attendees = models.ManyToManyField("accounts.User", blank=True, related_name="attended_meetings")
    other_attendees = models.TextField(blank=True)
    content = models.TextField(blank=True)
    conclusions = models.TextField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_meetings"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_meetings",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-held_at", "-id"]

    def __str__(self):
        return self.title


class Task(models.Model):
    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="tasks")
    kind = models.CharField(max_length=20, choices=TaskKind.choices)
    goal = models.ForeignKey(
        Goal, on_delete=models.PROTECT, null=True, blank=True, related_name="tasks"
    )
    meeting = models.ForeignKey(
        Meeting, on_delete=models.PROTECT, null=True, blank=True, related_name="leftover_tasks"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tasks",
    )
    status = models.CharField(max_length=20, choices=TaskStatus.choices, default=TaskStatus.NOT_STARTED)
    progress = models.IntegerField(default=0)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    due_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_tasks"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["initiative", "status"]),
            models.Index(fields=["initiative", "kind"]),
            models.Index(fields=["assignee"]),
            models.Index(fields=["due_date"]),
        ]

    def __str__(self):
        return self.title

    @property
    def is_overdue(self) -> bool:
        today = timezone.localdate()
        return (
            self.due_date is not None
            and self.due_date < today
            and self.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
        )

    @property
    def is_upcoming(self) -> bool:
        if self.due_date is None or self.status in (TaskStatus.DONE, TaskStatus.CANCELLED):
            return False
        today = timezone.localdate()
        return today <= self.due_date <= today + timedelta(days=settings.REMINDER_DAYS_BEFORE)


class Attachment(models.Model):
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, related_name="attachments")
    object_id = models.PositiveIntegerField()
    target = GenericForeignKey("content_type", "object_id")
    file = models.FileField(upload_to=attachment_upload_to, max_length=255)
    original_name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    mime_type = models.CharField(max_length=200, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="uploaded_attachments"
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)


class ActivityLog(models.Model):
    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="activities")
    entity_type = models.CharField(max_length=50)
    entity_id = models.PositiveIntegerField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activity_logs",
    )
    action = models.CharField(max_length=50)
    summary = models.CharField(max_length=255)
    changes = models.JSONField(default=list, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def action_label(self) -> str:
        return ACTIVITY_ACTION_META.get(self.action, ("动态", "neutral"))[0]

    @property
    def action_tone(self) -> str:
        return ACTIVITY_ACTION_META.get(self.action, ("动态", "neutral"))[1]
