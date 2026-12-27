import logging

from django.conf import settings
from django.core.mail import send_mail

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
