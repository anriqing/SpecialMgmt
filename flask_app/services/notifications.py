"""Task notification emails."""

import logging

from flask import current_app, render_template
from flask_mail import Message
from sqlalchemy import select

from flask_app.extensions import db, mail
from flask_app.models import Membership, Task, User

logger = logging.getLogger(__name__)


def _base_url() -> str:
    return (current_app.config.get("SITE_URL") or "").rstrip("/")


def _task_url(task) -> str:
    return f"{_base_url()}/tasks/{task.id}/"


def _send_task_email(
    *,
    task,
    subject: str,
    body: str,
    recipient_email: str,
    recipient_name: str,
    heading: str,
    intro: str,
    badge_label: str,
    badge_bg: str,
    badge_fg: str,
) -> None:
    html_body = render_template(
        "emails/task_notification.html",
        subject=subject,
        recipient_name=recipient_name,
        heading=heading,
        intro=intro,
        badge_label=badge_label,
        badge_bg=badge_bg,
        badge_fg=badge_fg,
        initiative_name=task.initiative.name,
        task_title=task.title,
        due_date=task.due_date.isoformat() if task.due_date else "未设置",
        task_url=_task_url(task),
    )
    message = Message(
        subject=subject,
        recipients=[recipient_email],
        body=body,
        html=html_body,
        sender=current_app.config.get("DEFAULT_FROM_EMAIL"),
    )
    mail.send(message)


def send_assignment_email(task) -> bool:
    if not current_app.config.get("EMAIL_ENABLED", False):
        logger.info("EMAIL_ENABLED=false，跳过任务分配邮件：task=%s", task.id)
        return False
    assignee = task.assignee
    if assignee is None or not assignee.email:
        return False
    try:
        due_date = task.due_date.isoformat() if task.due_date else "未设置"
        body = (
            f"专项：{task.initiative.name}\n"
            f"任务：{task.title}\n"
            f"截止日期：{due_date}\n"
            f"链接：{_task_url(task)}\n"
        )
        _send_task_email(
            task=task,
            subject=f"【专项任务】{task.title} 已分配给你",
            body=body,
            recipient_email=assignee.email,
            recipient_name=assignee.label,
            heading="新的任务已分配给你",
            intro="有一项新任务分配给你，请查看任务详情并及时跟进。",
            badge_label="新任务",
            badge_bg="#eaf3fa",
            badge_fg="#1d4ed8",
        )
    except Exception:
        logger.exception("发送任务分配邮件失败：task=%s assignee=%s", task.id, assignee.id)
        return False
    return True


def find_mentioned_users(task, text):
    if not text or "@" not in text:
        return []
    candidates = {}
    memberships = db.session.scalars(
        select(Membership).where(Membership.initiative_id == task.initiative_id)
    )
    for membership in memberships:
        if membership.user and membership.user.is_active:
            candidates[membership.user_id] = membership.user
    if task.assignee_id and task.assignee and task.assignee.is_active:
        candidates[task.assignee_id] = task.assignee
    mentioned = []
    for user in candidates.values():
        tokens = {f"@{user.label}", f"@{user.username}"}
        if user.display_name:
            tokens.add(f"@{user.display_name}")
        if any(token in text for token in tokens):
            mentioned.append(user)
    return mentioned


def send_mention_notifications(*, task, actor, note, source_label="进展", image_count=0) -> int:
    if not current_app.config.get("EMAIL_ENABLED", False) or not note or "@" not in note:
        return 0
    actor_id = actor.id if actor is not None else None
    actor_label = actor.label if actor is not None else "系统"
    image_line = f"\n包含 {image_count} 张图片" if image_count else ""
    sent = 0
    for user in find_mentioned_users(task, note):
        if user.id == actor_id or not user.email:
            continue
        try:
            subject = f"【专项任务·提及】{task.title} 提到了你"
            intro = f"{actor_label} 在任务{source_label}中提到了你：\n{note}{image_line}"
            body = (
                f"专项：{task.initiative.name}\n"
                f"任务：{task.title}\n"
                f"{actor_label} 在任务{source_label}中提到了你：\n{note}{image_line}\n"
                f"链接：{_task_url(task)}\n"
            )
            _send_task_email(
                task=task,
                subject=subject,
                body=body,
                recipient_email=user.email,
                recipient_name=user.label,
                heading=f"任务{source_label}中提到了你",
                intro=intro,
                badge_label="提及",
                badge_bg="#e9f5f3",
                badge_fg="#0f766e",
            )
        except Exception:
            logger.exception("发送任务提及邮件失败：task=%s user=%s", task.id, user.id)
            continue
        sent += 1
    return sent


def notify_task_watchers(
    *,
    task,
    actor,
    subject_label,
    heading,
    intro,
    badge_bg="#eaf3fa",
    badge_fg="#1d4ed8",
    exclude_user_ids=(),
    image_count=0,
) -> int:
    if not current_app.config.get("EMAIL_ENABLED", False):
        return 0
    if image_count:
        intro = f"{intro}\n包含 {image_count} 张图片"
    excluded = set(exclude_user_ids)
    if actor is not None:
        excluded.add(actor.id)
    watchers = sorted(
        (
            user
            for user in task.watchers
            if user.is_active and user.id not in excluded and user.email
        ),
        key=lambda u: (u.name or "", u.display_name or "", u.username or ""),
    )
    sent = 0
    subject = f"【专项任务·{subject_label}】{task.title}"
    body = (
        f"专项：{task.initiative.name}\n"
        f"任务：{task.title}\n"
        f"{intro}\n"
        f"链接：{_task_url(task)}\n"
    )
    for user in watchers:
        try:
            _send_task_email(
                task=task,
                subject=subject,
                body=body,
                recipient_email=user.email,
                recipient_name=user.label,
                heading=heading,
                intro=intro,
                badge_label=subject_label,
                badge_bg=badge_bg,
                badge_fg=badge_fg,
            )
        except Exception:
            logger.exception("发送任务关注人邮件失败：task=%s user=%s", task.id, user.id)
            continue
        sent += 1
    return sent


def _reminder_recipients(task):
    from flask_app.models import Membership, Role

    if task.assignee is not None:
        return [task.assignee]
    return [
        membership.user
        for membership in db.session.scalars(
            select(Membership).where(
                Membership.initiative_id == task.initiative_id,
                Membership.role == Role.OWNER,
            )
        )
        if membership.user is not None
    ]


def _send_reminder_mail(*, task, label, heading, intro, badge_bg, badge_fg, recipients) -> int:
    sent = 0
    seen = set()
    due_text = task.due_date.isoformat() if task.due_date else "未设置"
    body = (
        f"专项：{task.initiative.name}\n"
        f"任务：{task.title}\n"
        f"截止日期：{due_text}\n"
        f"{intro}\n"
        f"链接：{_task_url(task)}\n"
    )
    for user in recipients:
        if user is None or not user.email or user.id in seen:
            continue
        seen.add(user.id)
        try:
            _send_task_email(
                task=task,
                subject=f"【专项任务·{label}】{task.title}",
                body=body,
                recipient_email=user.email,
                recipient_name=user.label,
                heading=heading,
                intro=intro,
                badge_label=label,
                badge_bg=badge_bg,
                badge_fg=badge_fg,
            )
        except Exception:
            logger.exception("发送任务提醒邮件失败：task=%s user=%s", task.id, user.id)
            continue
        sent += 1
    return sent


def send_reminders(now=None) -> int:
    from flask_app.models import Initiative, Task, TaskReminder, TaskStatus
    from flask_app.models.common import local_today, to_local
    from flask_app.services.reminders import (
        _aware_now,
        _naive_utc,
        default_offset_minutes,
        default_reminder_time,
        offset_label,
        reminder_label,
        reminder_time,
        task_deadline,
    )

    if not current_app.config.get("EMAIL_ENABLED", False):
        logger.info("EMAIL_ENABLED=false，跳过提醒邮件发送")
        return 0
    now = _aware_now(now)
    today = to_local(now).date()
    active_tasks = list(
        db.session.scalars(
            select(Task)
            .join(Initiative, Task.initiative_id == Initiative.id)
            .where(
                Initiative.is_archived == False,  # noqa: E712
                Task.status.notin_([TaskStatus.DONE, TaskStatus.CANCELLED]),
            )
            .order_by(Task.due_date, Task.id)
        )
    )
    sent = 0

    overdue_tasks = [
        task
        for task in active_tasks
        if task.due_date is not None
        and task.due_date < today
        and task.overdue_reminded_on != today
    ]
    overdue_changed = False
    for task in overdue_tasks:
        count = _send_reminder_mail(
            task=task,
            label="已逾期",
            heading="任务已逾期",
            intro="以下任务已超过截止日期，请尽快处理。",
            badge_bg="#fdecec",
            badge_fg="#991b1b",
            recipients=_reminder_recipients(task),
        )
        sent += count
        if count:
            task.overdue_reminded_on = today
            overdue_changed = True
    if overdue_changed:
        db.session.commit()

    active_ids = [task.id for task in active_tasks]
    reminders = []
    if active_ids:
        reminders = list(
            db.session.scalars(
                select(TaskReminder)
                .where(
                    TaskReminder.task_id.in_(active_ids),
                    TaskReminder.sent_at.is_(None),
                )
                .order_by(TaskReminder.id)
            )
        )
    reminders_changed = False
    for reminder in reminders:
        task = reminder.task
        if (
            reminder.offset_minutes is not None
            and task.due_date is not None
            and task.due_date < today
        ):
            continue
        scheduled = reminder_time(reminder)
        if scheduled is None or scheduled > now:
            continue
        label = reminder_label(reminder)
        due = task_deadline(task)
        due_text = (
            to_local(due).strftime("%Y-%m-%d %H:%M") if due is not None else "未设置"
        )
        count = _send_reminder_mail(
            task=task,
            label=label,
            heading="任务提醒",
            intro=f"提醒：{label}，任务截止时间为 {due_text}。",
            badge_bg="#eaf3fa",
            badge_fg="#1d4ed8",
            recipients=_reminder_recipients(task),
        )
        sent += count
        if count:
            reminder.sent_at = _naive_utc(now)
            reminders_changed = True
    if reminders_changed:
        db.session.commit()

    tasks_with_reminders = set(
        db.session.scalars(
            select(TaskReminder.task_id).where(TaskReminder.task_id.in_(active_ids))
        )
    ) if active_ids else set()
    default_offset = default_offset_minutes()
    default_tasks = [
        task
        for task in active_tasks
        if task.due_date is not None
        and task.due_date >= today
        and task.id not in tasks_with_reminders
    ]
    for task in default_tasks:
        scheduled = default_reminder_time(task)
        if scheduled is None or scheduled > now:
            continue
        label = offset_label(default_offset)
        due = task_deadline(task)
        due_text = to_local(due).strftime("%Y-%m-%d %H:%M") if due else "未设置"
        count = _send_reminder_mail(
            task=task,
            label=label,
            heading="任务即将到期",
            intro=f"提醒：{label}，任务将于 {due_text} 截止。",
            badge_bg="#fdf3e3",
            badge_fg="#92400e",
            recipients=_reminder_recipients(task),
        )
        sent += count
        if count:
            db.session.add(
                TaskReminder(
                    task=task,
                    offset_minutes=default_offset,
                    sent_at=_naive_utc(now),
                    created_by_id=None,
                )
            )
            db.session.commit()
    return sent
