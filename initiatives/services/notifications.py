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
            badge_bg="#EAF1F4",
            badge_fg="#36596C",
        )
    except Exception:
        logger.exception("发送任务分配邮件失败：task=%s assignee=%s", task.pk, assignee.pk)
        return False
    return True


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
            badge_bg, badge_fg = "#F9ECEB", "#9E4640"
        else:
            label = "即将到期"
            heading = "任务即将到期"
            intro = "以下任务即将到期，请留意截止时间。"
            badge_bg, badge_fg = "#FBF3E4", "#8A5E19"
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
