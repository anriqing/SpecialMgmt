import logging

from django.contrib.auth import get_user_model

try:
    from django_auth_ldap.backend import LDAPBackend
except ImportError:  # 开发环境不装 python-ldap / django-auth-ldap
    LDAPBackend = None

logger = logging.getLogger(__name__)


def _local_password_backend():
    """延迟导入 ModelBackend：settings.py 在应用注册前导入本模块。"""
    from django.contrib.auth.backends import ModelBackend

    class LocalPasswordBackend(ModelBackend):
        def authenticate(self, request, username=None, password=None, **kwargs):
            user = super().authenticate(request, username=username, password=password, **kwargs)
            if user is not None and user.is_ldap:
                return None
            return user

    LocalPasswordBackend.__qualname__ = "LocalPasswordBackend"
    return LocalPasswordBackend


def __getattr__(name):
    if name == "LocalPasswordBackend":
        cls = _local_password_backend()
        globals()[name] = cls
        return cls
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def ldap_login_blocked(username) -> bool:
    return bool(username) and get_user_model().objects.filter(username=username, is_ldap=False).exists()


def authentication_backends(ldap_enabled: bool) -> list[str]:
    if ldap_enabled:
        return ["accounts.backends.CollisionSafeLDAPBackend", "accounts.backends.LocalPasswordBackend"]
    return ["accounts.backends.LocalPasswordBackend"]


if LDAPBackend is not None:

    class CollisionSafeLDAPBackend(LDAPBackend):
        def authenticate(self, request, username=None, password=None, **kwargs):
            if ldap_login_blocked(username):
                logger.warning("LDAP 登录被拒绝：存在同名本地账号 %s", username)
                return None
            return super().authenticate(request, username=username, password=password, **kwargs)
