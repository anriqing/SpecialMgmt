import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

from initiatives.models import Membership, Role, Task, TaskStatus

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


def send_mention_notifications(*, task, actor, note) -> int:
    if not settings.EMAIL_ENABLED or not note or "@" not in note:
        return 0
    candidates = {}
    memberships = Membership.objects.filter(
        initiative=task.initiative,
        user__is_active=True,
    ).select_related("user")
    for membership in memberships:
        candidates[membership.user_id] = membership.user
    if task.assignee_id and task.assignee and task.assignee.is_active:
        candidates[task.assignee_id] = task.assignee

    actor_id = actor.pk if actor is not None else None
    actor_label = actor.label if actor is not None else "系统"
    sent = 0
    for user in candidates.values():
        if user.pk == actor_id or not user.email:
            continue
        tokens = {f"@{user.label}", f"@{user.username}"}
        if user.display_name:
            tokens.add(f"@{user.display_name}")
        if not any(token in note for token in tokens):
            continue
        try:
            subject = f"【专项任务·提及】{task.title} 提到了你"
            intro = f"{actor_label} 在任务进展中提到了你：\n{note}"
            body = (
                f"专项：{task.initiative.name}\n"
                f"任务：{task.title}\n"
                f"{actor_label} 在进展说明中提到了你：\n{note}\n"
                f"链接：{_task_url(task)}\n"
            )
            _send_task_email(
                task=task,
                subject=subject,
                body=body,
                recipient_email=user.email,
                recipient_name=user.label,
                heading="任务进展中提到了你",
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


def send_reminders(today=None) -> int:
    if not settings.EMAIL_ENABLED:
        logger.info("EMAIL_ENABLED=false，跳过提醒邮件发送")
        return 0
    if today is None:
        today = timezone.localdate()
    deadline = today + timedelta(days=settings.REMINDER_DAYS_BEFORE)
    tasks = (
        Task.objects.select_related("initiative", "assignee")
        .filter(
            initiative__is_archived=False,
            due_date__isnull=False,
            due_date__lte=deadline,
        )
        .exclude(status__in=(TaskStatus.DONE, TaskStatus.CANCELLED))
        .order_by("due_date", "pk")
    )
    sent = 0
    seen = set()
    for task in tasks:
        if task.due_date < today:
            label = "已逾期"
            heading = "任务已逾期"
            intro = "以下任务已超过截止日期，请尽快处理。"
            badge_bg, badge_fg = "#fdecec", "#991b1b"
        else:
            label = "即将到期"
            heading = "任务即将到期"
            intro = "以下任务即将到期，请留意截止时间。"
            badge_bg, badge_fg = "#fdf3e3", "#92400e"
        subject = f"【专项任务·{label}】{task.title}"
        if task.assignee is not None:
            recipients = [task.assignee]
        else:
            recipients = [
                membership.user
                for membership in Membership.objects.filter(
                    initiative=task.initiative, role=Role.OWNER
                ).select_related("user")
            ]
        body = (
            f"专项：{task.initiative.name}\n"
            f"任务：{task.title}\n"
            f"截止日期：{task.due_date.isoformat()}\n"
            f"链接：{_task_url(task)}\n"
        )
        for user in recipients:
            key = (user.id, task.id)
            if key in seen:
                continue
            seen.add(key)
            if not user.email:
                continue
            try:
                _send_task_email(
                    task=task,
                    subject=subject,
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
