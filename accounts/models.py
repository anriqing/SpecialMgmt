from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    display_name = models.CharField("显示名称", max_length=150, blank=True)
    name = models.CharField("姓名", max_length=150, blank=True)
    department = models.CharField("部门", max_length=200, blank=True)
    is_ldap = models.BooleanField("LDAP 账号", default=False)

    class Meta:
        verbose_name = "用户"
        verbose_name_plural = "用户"

    @property
    def label(self) -> str:
        return self.name or self.display_name or self.username
