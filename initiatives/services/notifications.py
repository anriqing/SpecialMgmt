import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from initiatives.models import Membership, Role, Task, TaskStatus

logger = logging.getLogger(__name__)


def _task_url(task) -> str:
    return f"{settings.SITE_URL.rstrip('/')}/tasks/{task.pk}/"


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
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [assignee.email], fail_silently=False)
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
        else:
            label = "即将到期"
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
                send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
            except Exception:
                logger.exception("发送任务提醒邮件失败：task=%s user=%s", task.pk, user.pk)
                continue
            sent += 1
    return sent
