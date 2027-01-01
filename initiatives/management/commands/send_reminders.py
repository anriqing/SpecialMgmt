from django.conf import settings
from django.core.management.base import BaseCommand

from initiatives.services.notifications import send_reminders


class Command(BaseCommand):
    help = "发送任务提醒邮件（默认提醒、自定义多提醒与逾期每日提醒）"

    def handle(self, *args, **options):
        if not settings.EMAIL_ENABLED:
            self.stdout.write("EMAIL_ENABLED=false，跳过提醒发送。")
            return
        sent = send_reminders()
        self.stdout.write(f"已发送 {sent} 封提醒邮件。")
