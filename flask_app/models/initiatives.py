"""Initiative, task, meeting, comment and attachment models."""

from flask import current_app, has_app_context

from flask_app.extensions import db
from flask_app.models.common import (
    ACTIVITY_ACTION_META,
    ATTACHMENT_TARGET_TYPES,
    Priority,
    Role,
    TaskKind,
    TaskStatus,
    local_today,
    meeting_attendees,
    task_watchers,
    utcnow,
)


class Initiative(db.Model):
    __tablename__ = "initiatives"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    background = db.Column(db.Text, nullable=False, default="")
    start_date = db.Column(db.Date, nullable=True)
    end_date = db.Column(db.Date, nullable=True)
    is_archived = db.Column(db.Boolean, nullable=False, default=False)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    created_by = db.relationship("User", foreign_keys=[created_by_id])
    memberships = db.relationship(
        "Membership",
        back_populates="initiative",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    goals = db.relationship(
        "Goal",
        back_populates="initiative",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Goal.sort_order, Goal.id",
    )
    meetings = db.relationship(
        "Meeting",
        back_populates="initiative",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    tasks = db.relationship(
        "Task",
        back_populates="initiative",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    activities = db.relationship(
        "ActivityLog",
        back_populates="initiative",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __str__(self) -> str:
        return self.name


class Membership(db.Model):
    __tablename__ = "memberships"
    __table_args__ = (
        db.UniqueConstraint("initiative_id", "user_id", name="uniq_membership_initiative_user"),
    )

    id = db.Column(db.Integer, primary_key=True)
    initiative_id = db.Column(
        db.Integer, db.ForeignKey("initiatives.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role = db.Column(db.String(20), nullable=False, default=Role.MEMBER)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    initiative = db.relationship("Initiative", back_populates="memberships")
    user = db.relationship("User", back_populates="memberships")

    @property
    def role_label(self) -> str:
        return Role.LABELS.get(self.role, self.role)

    def get_role_display(self) -> str:
        return self.role_label

    def __str__(self) -> str:
        return f"{self.initiative.name} - {self.user.label}（{self.role_label}）"


class Goal(db.Model):
    __tablename__ = "goals"

    id = db.Column(db.Integer, primary_key=True)
    initiative_id = db.Column(
        db.Integer, db.ForeignKey("initiatives.id", ondelete="CASCADE"), nullable=False
    )
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    initiative = db.relationship("Initiative", back_populates="goals")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    tasks = db.relationship("Task", back_populates="goal")

    def __str__(self) -> str:
        return self.title


class Meeting(db.Model):
    __tablename__ = "meetings"

    id = db.Column(db.Integer, primary_key=True)
    initiative_id = db.Column(
        db.Integer, db.ForeignKey("initiatives.id", ondelete="CASCADE"), nullable=False
    )
    title = db.Column(db.String(200), nullable=False)
    held_at = db.Column(db.DateTime, nullable=False)
    location = db.Column(db.String(200), nullable=False, default="")
    host_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    other_attendees = db.Column(db.Text, nullable=False, default="")
    content = db.Column(db.Text, nullable=False, default="")
    conclusions = db.Column(db.Text, nullable=False, default="")
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    initiative = db.relationship("Initiative", back_populates="meetings")
    host = db.relationship("User", foreign_keys=[host_id])
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    updated_by = db.relationship("User", foreign_keys=[updated_by_id])
    attendees = db.relationship(
        "User",
        secondary=meeting_attendees,
        backref=db.backref("attended_meetings", lazy="select"),
    )
    leftover_tasks = db.relationship("Task", back_populates="meeting")

    def __str__(self) -> str:
        return self.title


class Task(db.Model):
    __tablename__ = "tasks"
    __table_args__ = (
        db.Index("ix_tasks_initiative_status", "initiative_id", "status"),
        db.Index("ix_tasks_initiative_kind", "initiative_id", "kind"),
        db.Index("ix_tasks_assignee", "assignee_id"),
        db.Index("ix_tasks_due_date", "due_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    initiative_id = db.Column(
        db.Integer, db.ForeignKey("initiatives.id", ondelete="CASCADE"), nullable=False
    )
    kind = db.Column(db.String(20), nullable=False)
    goal_id = db.Column(db.Integer, db.ForeignKey("goals.id", ondelete="RESTRICT"), nullable=True)
    meeting_id = db.Column(
        db.Integer, db.ForeignKey("meetings.id", ondelete="RESTRICT"), nullable=True
    )
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    assignee_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status = db.Column(db.String(20), nullable=False, default=TaskStatus.NOT_STARTED)
    progress = db.Column(db.Integer, nullable=False, default=0)
    priority = db.Column(db.String(10), nullable=False, default=Priority.MEDIUM)
    due_date = db.Column(db.Date, nullable=True)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)
    overdue_reminded_on = db.Column(db.Date, nullable=True)

    initiative = db.relationship("Initiative", back_populates="tasks")
    goal = db.relationship("Goal", back_populates="tasks")
    meeting = db.relationship("Meeting", back_populates="leftover_tasks")
    assignee = db.relationship("User", foreign_keys=[assignee_id])
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    watchers = db.relationship(
        "User",
        secondary=task_watchers,
        backref=db.backref("watched_tasks", lazy="select"),
    )
    comments = db.relationship(
        "TaskComment",
        back_populates="task",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TaskComment.created_at, TaskComment.id",
    )
    reminders = db.relationship(
        "TaskReminder",
        back_populates="task",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TaskReminder.id",
    )

    @property
    def kind_label(self) -> str:
        return TaskKind.LABELS.get(self.kind, self.kind)

    @property
    def status_label(self) -> str:
        return TaskStatus.LABELS.get(self.status, self.status)

    @property
    def priority_label(self) -> str:
        return Priority.LABELS.get(self.priority, self.priority)

    def get_kind_display(self) -> str:
        return self.kind_label

    def get_status_display(self) -> str:
        return self.status_label

    def get_priority_display(self) -> str:
        return self.priority_label

    @property
    def is_overdue(self) -> bool:
        if self.due_date is None or self.status in (TaskStatus.DONE, TaskStatus.CANCELLED):
            return False
        return self.due_date < local_today()

    @property
    def is_upcoming(self) -> bool:
        if self.due_date is None or self.status in (TaskStatus.DONE, TaskStatus.CANCELLED):
            return False
        today = local_today()
        days = 3
        if has_app_context():
            days = current_app.config.get("REMINDER_DAYS_BEFORE", 3)
        from datetime import timedelta

        return today <= self.due_date <= today + timedelta(days=days)

    def __str__(self) -> str:
        return self.title


class TaskReminder(db.Model):
    __tablename__ = "task_reminders"
    __table_args__ = (
        db.CheckConstraint(
            "offset_minutes IS NOT NULL OR remind_at IS NOT NULL",
            name="task_reminder_has_schedule",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(
        db.Integer, db.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    offset_minutes = db.Column(db.Integer, nullable=True)
    remind_at = db.Column(db.DateTime, nullable=True)
    sent_at = db.Column(db.DateTime, nullable=True)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    task = db.relationship("Task", back_populates="reminders")
    created_by = db.relationship("User", foreign_keys=[created_by_id])

    def __str__(self) -> str:
        return f"{self.task.title} 提醒"


class TaskComment(db.Model):
    __tablename__ = "task_comments"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(
        db.Integer, db.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    author_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    parent_id = db.Column(
        db.Integer, db.ForeignKey("task_comments.id", ondelete="CASCADE"), nullable=True
    )
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    task = db.relationship("Task", back_populates="comments")
    author = db.relationship("User", foreign_keys=[author_id])
    parent = db.relationship(
        "TaskComment",
        remote_side="TaskComment.id",
        back_populates="replies",
    )
    replies = db.relationship(
        "TaskComment",
        back_populates="parent",
        cascade="all, delete-orphan",
        single_parent=True,
    )

    def __str__(self) -> str:
        return self.content[:40]


class Attachment(db.Model):
    __tablename__ = "attachments"
    __table_args__ = (db.Index("ix_attachments_target", "target_type", "target_id"),)

    id = db.Column(db.Integer, primary_key=True)
    target_type = db.Column(db.String(30), nullable=False)
    target_id = db.Column(db.Integer, nullable=False)
    file = db.Column(db.String(255), nullable=False)
    thumbnail = db.Column(db.String(255), nullable=False, default="")
    original_name = db.Column(db.String(255), nullable=False)
    size = db.Column(db.BigInteger, nullable=False)
    mime_type = db.Column(db.String(200), nullable=False, default="")
    uploaded_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    is_image = db.Column(db.Boolean, nullable=False, default=False)
    width = db.Column(db.Integer, nullable=True)
    height = db.Column(db.Integer, nullable=True)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_id])

    @property
    def target(self):
        if self.target_type not in ATTACHMENT_TARGET_TYPES:
            return None
        mapping = {
            "initiative": Initiative,
            "meeting": Meeting,
            "task": Task,
            "activity_log": ActivityLog,
            "comment": TaskComment,
        }
        model = mapping.get(self.target_type)
        if model is None:
            return None
        return db.session.get(model, self.target_id)

    def __str__(self) -> str:
        return self.original_name


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    initiative_id = db.Column(
        db.Integer, db.ForeignKey("initiatives.id", ondelete="CASCADE"), nullable=False
    )
    entity_type = db.Column(db.String(50), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    actor_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action = db.Column(db.String(50), nullable=False)
    summary = db.Column(db.String(255), nullable=False)
    changes = db.Column(db.JSON, nullable=False, default=list)
    note = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    initiative = db.relationship("Initiative", back_populates="activities")
    actor = db.relationship("User", foreign_keys=[actor_id])

    @property
    def action_label(self) -> str:
        return ACTIVITY_ACTION_META.get(self.action, ("动态", "neutral"))[0]

    @property
    def action_tone(self) -> str:
        return ACTIVITY_ACTION_META.get(self.action, ("动态", "neutral"))[1]

    def __str__(self) -> str:
        return self.summary
