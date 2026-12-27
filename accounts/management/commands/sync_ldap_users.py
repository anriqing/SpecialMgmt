from django.conf import settings
from django.core.management.base import BaseCommand

from accounts.ldap_sync import sync_ldap_users


class Command(BaseCommand):
    help = "从 LDAP 同步用户到本地用户表"

    def handle(self, *args, **options):
        if not settings.LDAP_ENABLED:
            self.stdout.write("LDAP 未启用（LDAP_ENABLED=false），跳过用户同步。")
            return
        result = sync_ldap_users()
        self.stdout.write(
            f"已同步：新增 {','.join(result['created'])}，"
            f"更新 {','.join(result['updated'])}，"
            f"冲突跳过 {','.join(result['conflicts'])}"
        )
