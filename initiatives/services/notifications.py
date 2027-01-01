import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

from initiatives.models import Membership, Role, Task, TaskReminder, TaskStatus
from initiatives.services.reminders import (
    _aware_now,
    default_offset_minutes,
    default_reminder_time,
    offset_label,
    reminder_label,
    reminder_time,
    task_deadline,
)

logger = logging.getLogger(__name__)


def _task_url(task) -> str:
    return f"{settings.SITE_URL.rstrip('/')}/tasks/{task.pk}/"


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
    """发送任务通知邮件：纯文本正文 + 统一视觉的 HTML 版本。"""
    task_url = _task_url(task)
    html_body = render_to_string(
        "emails/task_notification.html",
        {
            "subject": subject,
            "recipient_name": recipient_name,
            "heading": heading,
            "intro": intro,
            "badge_label": badge_label,
            "badge_bg": badge_bg,
            "badge_fg": badge_fg,
            "initiative_name": task.initiative.name,
            "task_title": task.title,
            "due_date": task.due_date.isoformat() if task.due_date else "未设置",
            "task_url": task_url,
        },
    )
    message = EmailMultiAlternatives(
        subject,
        body,
        settings.DEFAULT_FROM_EMAIL,
        [recipient_email],
    )
    message.attach_alternative(html_body, "text/html")
    message.send(fail_silently=False)


def send_assignment_email(task) -> bool:
    if not settings.EMAIL_ENABLED:
        logger.info("EMAIL_ENABLED=false，跳过任务分配邮件：task=%s", task.pk)
        return False
    assignee = task.assignee
    if assignee is None or not assignee.email:
        return False
    try:
        subject = f"【专项任务】{task.title} 已分配给你"
        due_date = task.due_date.isoformat() if task.due_date else "未设置"
        body = (
            f"专项：{task.initiative.name}\n"
            f"任务：{task.title}\n"
            f"截止日期：{due_date}\n"
            f"链接：{_task_url(task)}\n"
        )
        _send_task_email(
            task=task,
            subject=subject,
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
        logger.exception("发送任务分配邮件失败：task=%s assignee=%s", task.pk, assignee.pk)
        return False
    return True


def find_mentioned_users(task, text):
    if not text or "@" not in text:
        return []
    candidates = {}
    memberships = Membership.objects.filter(
        initiative=task.initiative,
        user__is_active=True,
    ).select_related("user")
    for membership in memberships:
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
    if not settings.EMAIL_ENABLED or not note or "@" not in note:
        return 0
    actor_id = actor.pk if actor is not None else None
    actor_label = actor.label if actor is not None else "系统"
    image_line = f"\n包含 {image_count} 张图片" if image_count else ""
    sent = 0
    for user in find_mentioned_users(task, note):
        if user.pk == actor_id or not user.email:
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
            logger.exception("发送任务提及邮件失败：task=%s user=%s", task.pk, user.pk)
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
    if not settings.EMAIL_ENABLED:
        return 0
    if image_count:
        intro = f"{intro}\n包含 {image_count} 张图片"
    excluded = set(exclude_user_ids)
    if actor is not None:
        excluded.add(actor.pk)
    watchers = (
        task.watchers.filter(is_active=True)
        .exclude(pk__in=excluded)
        .exclude(email="")
        .order_by("name", "display_name", "username")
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
            logger.exception("发送任务关注人邮件失败：task=%s user=%s", task.pk, user.pk)
            continue
        sent += 1
    return sent


def _reminder_recipients(task):
    if task.assignee is not None:
        return [task.assignee]
    return [
        membership.user
        for membership in Membership.objects.filter(
            initiative=task.initiative, role=Role.OWNER
        ).select_related("user")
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
        if user is None or not user.email or user.pk in seen:
            continue
        seen.add(user.pk)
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
            logger.exception("发送任务提醒邮件失败：task=%s user=%s", task.pk, user.pk)
            continue
        sent += 1
    return sent


def send_reminders(now=None) -> int:
    if not settings.EMAIL_ENABLED:
        logger.info("EMAIL_ENABLED=false，跳过提醒邮件发送")
        return 0
    now = _aware_now(now)
    today = timezone.localtime(now).date()
    sent = 0
    active_tasks = (
        Task.objects.filter(initiative__is_archived=False)
        .exclude(status__in=(TaskStatus.DONE, TaskStatus.CANCELLED))
        .select_related("initiative", "assignee")
    )

    # 1) 逾期任务：每天催办一次
    overdue_tasks = active_tasks.filter(due_date__lt=today).exclude(overdue_reminded_on=today)
    for task in overdue_tasks.order_by("due_date", "pk"):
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
            Task.objects.filter(pk=task.pk).update(overdue_reminded_on=today)

    # 2) 任务级自定义提醒（相对截止日期或指定时间），每条只发送一次
    reminders = (
        TaskReminder.objects.filter(task__in=active_tasks, sent_at__isnull=True)
        .select_related("task", "task__initiative", "task__assignee")
        .order_by("id")
    )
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
            timezone.localtime(due).strftime("%Y-%m-%d %H:%M")
            if due is not None
            else "未设置"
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
            TaskReminder.objects.filter(pk=reminder.pk, sent_at__isnull=True).update(sent_at=now)

    # 3) 未配置自定义提醒的任务：使用默认“截止前 N 天”提醒一次
    tasks_with_reminders = set(
        TaskReminder.objects.filter(task__in=active_tasks).values_list("task_id", flat=True)
    )
    default_offset = default_offset_minutes()
    default_tasks = (
        active_tasks.filter(due_date__isnull=False, due_date__gte=today)
        .exclude(pk__in=tasks_with_reminders)
        .order_by("due_date", "pk")
    )
    for task in default_tasks:
        scheduled = default_reminder_time(task)
        if scheduled is None or scheduled > now:
            continue
        label = offset_label(default_offset)
        due = task_deadline(task)
        due_text = timezone.localtime(due).strftime("%Y-%m-%d %H:%M") if due else "未设置"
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
            TaskReminder.objects.create(
                task=task,
                offset_minutes=default_offset,
                sent_at=now,
                created_by=None,
            )
    return sent
