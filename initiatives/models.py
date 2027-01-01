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


def attachment_thumbnail_upload_to(instance, filename):
    return f"attachments/thumbnails/{datetime.now():%Y/%m}/{uuid.uuid4().hex}.png"


class Initiative(models.Model):
    name = models.CharField("专项名称", max_length=200)
    background = models.TextField("背景说明", blank=True)
    start_date = models.DateField("开始日期", null=True, blank=True)
    end_date = models.DateField("结束日期", null=True, blank=True)
    is_archived = models.BooleanField("已归档", default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_initiatives",
        verbose_name="创建人",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "专项"
        verbose_name_plural = "专项"

    def __str__(self):
        return self.name


class Membership(models.Model):
    initiative = models.ForeignKey(
        Initiative,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name="所属专项",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name="用户",
    )
    role = models.CharField("角色", max_length=20, choices=Role.choices, default=Role.MEMBER)
    created_at = models.DateTimeField("加入时间", auto_now_add=True)

    class Meta:
        verbose_name = "专项成员"
        verbose_name_plural = "专项成员"
        constraints = [
            models.UniqueConstraint(fields=["initiative", "user"], name="uniq_membership_initiative_user"),
        ]

    def __str__(self):
        return f"{self.initiative.name} - {self.user.label}（{self.get_role_display()}）"


class Goal(models.Model):
    initiative = models.ForeignKey(
        Initiative,
        on_delete=models.CASCADE,
        related_name="goals",
        verbose_name="所属专项",
    )
    title = models.CharField("目标名称", max_length=200)
    description = models.TextField("描述", blank=True)
    sort_order = models.IntegerField("排序", default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_goals",
        verbose_name="创建人",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "目标"
        verbose_name_plural = "目标"

    def __str__(self):
        return self.title


class Meeting(models.Model):
    initiative = models.ForeignKey(
        Initiative,
        on_delete=models.CASCADE,
        related_name="meetings",
        verbose_name="所属专项",
    )
    title = models.CharField("会议主题", max_length=200)
    held_at = models.DateTimeField("会议时间")
    location = models.CharField("地点", max_length=200, blank=True)
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hosted_meetings",
        verbose_name="主持人",
    )
    attendees = models.ManyToManyField(
        "accounts.User",
        blank=True,
        related_name="attended_meetings",
        verbose_name="参会人",
    )
    other_attendees = models.TextField("其他参会人", blank=True)
    content = models.TextField("纪要正文", blank=True)
    conclusions = models.TextField("会议结论")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_meetings",
        verbose_name="创建人",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_meetings",
        verbose_name="更新人",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        ordering = ["-held_at", "-id"]
        verbose_name = "会议纪要"
        verbose_name_plural = "会议纪要"

    def __str__(self):
        return self.title


class Task(models.Model):
    initiative = models.ForeignKey(
        Initiative,
        on_delete=models.CASCADE,
        related_name="tasks",
        verbose_name="所属专项",
    )
    kind = models.CharField("类型", max_length=20, choices=TaskKind.choices)
    goal = models.ForeignKey(
        Goal,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tasks",
        verbose_name="所属目标",
    )
    meeting = models.ForeignKey(
        Meeting,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="leftover_tasks",
        verbose_name="来源会议",
    )
    title = models.CharField("标题", max_length=200)
    description = models.TextField("描述", blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tasks",
        verbose_name="负责人",
    )
    status = models.CharField(
        "状态", max_length=20, choices=TaskStatus.choices, default=TaskStatus.NOT_STARTED
    )
    progress = models.IntegerField("进度（%）", default=0)
    priority = models.CharField(
        "优先级", max_length=10, choices=Priority.choices, default=Priority.MEDIUM
    )
    due_date = models.DateField("截止日期", null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_tasks",
        verbose_name="创建人",
    )
    watchers = models.ManyToManyField(
        "accounts.User",
        blank=True,
        related_name="watched_tasks",
        verbose_name="关注人",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)
    completed_at = models.DateTimeField("完成时间", null=True, blank=True)
    overdue_reminded_on = models.DateField("逾期提醒日期", null=True, blank=True)

    class Meta:
        verbose_name = "任务"
        verbose_name_plural = "任务"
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


class TaskReminder(models.Model):
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="reminders",
        verbose_name="任务",
    )
    offset_minutes = models.PositiveIntegerField("提前分钟数", null=True, blank=True)
    remind_at = models.DateTimeField("提醒时间", null=True, blank=True)
    sent_at = models.DateTimeField("发送时间", null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_reminders",
        verbose_name="创建人",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "任务提醒"
        verbose_name_plural = "任务提醒"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(offset_minutes__isnull=False) | models.Q(remind_at__isnull=False),
                name="task_reminder_has_schedule",
            )
        ]


class TaskComment(models.Model):
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="任务",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="task_comments",
        verbose_name="评论人",
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="replies",
        verbose_name="回复对象",
    )
    content = models.TextField("评论内容")
    created_at = models.DateTimeField("评论时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "任务评论"
        verbose_name_plural = "任务评论"


class Attachment(models.Model):
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name="内容类型",
    )
    object_id = models.PositiveIntegerField("对象 ID")
    target = GenericForeignKey("content_type", "object_id")
    file = models.FileField("文件", upload_to=attachment_upload_to, max_length=255)
    original_name = models.CharField("原始文件名", max_length=255)
    size = models.PositiveBigIntegerField("文件大小（字节）")
    mime_type = models.CharField("MIME 类型", max_length=200, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_attachments",
        verbose_name="上传人",
    )
    is_image = models.BooleanField("是否图片", default=False)
    width = models.PositiveIntegerField("图片宽度", null=True, blank=True)
    height = models.PositiveIntegerField("图片高度", null=True, blank=True)
    thumbnail = models.ImageField(
        "缩略图",
        upload_to=attachment_thumbnail_upload_to,
        max_length=255,
        blank=True,
    )
    uploaded_at = models.DateTimeField("上传时间", auto_now_add=True)

    class Meta:
        verbose_name = "附件"
        verbose_name_plural = "附件"

    def __str__(self):
        return self.original_name


class ActivityLog(models.Model):
    initiative = models.ForeignKey(
        Initiative,
        on_delete=models.CASCADE,
        related_name="activities",
        verbose_name="所属专项",
    )
    entity_type = models.CharField("对象类型", max_length=50)
    entity_id = models.PositiveIntegerField("对象 ID")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activity_logs",
        verbose_name="操作人",
    )
    action = models.CharField("动作", max_length=50)
    summary = models.CharField("摘要", max_length=255)
    changes = models.JSONField("变更明细", default=list, blank=True)
    note = models.TextField("备注/进展说明", blank=True)
    created_at = models.DateTimeField("操作时间", auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "操作记录"
        verbose_name_plural = "操作记录"

    def __str__(self):
        return self.summary

    @property
    def action_label(self) -> str:
        return ACTIVITY_ACTION_META.get(self.action, ("动态", "neutral"))[0]

    @property
    def action_tone(self) -> str:
        return ACTIVITY_ACTION_META.get(self.action, ("动态", "neutral"))[1]
