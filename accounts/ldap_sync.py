import logging

from django.conf import settings
from django.core.exceptions import ValidationError

from accounts.models import User

logger = logging.getLogger(__name__)


def _first(attrs: dict, name: str) -> str:
    if not name:
        return ""
    values = attrs.get(name) or []
    if not values:
        return ""
    value = values[0]
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value


def _attr_names() -> list[str]:
    return [
        settings.LDAP_USER_ATTR_USERNAME,
        settings.LDAP_USER_ATTR_DISPLAY_NAME,
        settings.LDAP_USER_ATTR_EMAIL,
        settings.LDAP_USER_ATTR_NAME,
        settings.LDAP_USER_ATTR_DEPARTMENT,
    ]


def _fields_from_attrs(attrs: dict) -> dict[str, str]:
    return {
        "username": _first(attrs, settings.LDAP_USER_ATTR_USERNAME),
        "display_name": _first(attrs, settings.LDAP_USER_ATTR_DISPLAY_NAME),
        "email": _first(attrs, settings.LDAP_USER_ATTR_EMAIL),
        "name": _first(attrs, settings.LDAP_USER_ATTR_NAME),
        "department": _first(attrs, settings.LDAP_USER_ATTR_DEPARTMENT),
    }


def _ldap_search():
    import ldap

    conn = ldap.initialize(settings.LDAP_SERVER_URI)
    try:
        conn.simple_bind_s(settings.LDAP_BIND_DN, settings.LDAP_BIND_PASSWORD)
        results = conn.search_s(
            settings.LDAP_USER_SEARCH_BASE,
            ldap.SCOPE_SUBTREE,
            settings.LDAP_SYNC_USER_FILTER,
            _attr_names(),
        )
    finally:
        try:
            conn.unbind_s()
        except Exception:
            pass
    return [(dn, attrs) for dn, attrs in results if attrs is not None]


def _ldap_search_user(username: str):
    import ldap
    from ldap.filter import escape_filter_chars

    conn = ldap.initialize(settings.LDAP_SERVER_URI)
    try:
        conn.simple_bind_s(settings.LDAP_BIND_DN, settings.LDAP_BIND_PASSWORD)
        filter_str = settings.LDAP_USER_SEARCH_FILTER % {"user": escape_filter_chars(username)}
        results = conn.search_s(
            settings.LDAP_USER_SEARCH_BASE,
            ldap.SCOPE_SUBTREE,
            filter_str,
            _attr_names(),
        )
    finally:
        try:
            conn.unbind_s()
        except Exception:
            pass
    for _dn, attrs in results:
        if attrs is not None and _first(attrs, settings.LDAP_USER_ATTR_USERNAME):
            return attrs
    return None


def sync_ldap_users(searcher=None) -> dict[str, list[str]]:
    """把 LDAP 用户同步为本地用户；同名本地账号冲突时不覆盖。"""
    search = searcher or _ldap_search
    created: list[str] = []
    updated: list[str] = []
    conflicts: list[str] = []

    for _dn, attrs in search():
        fields = _fields_from_attrs(attrs)
        username = fields["username"]
        if not username:
            continue

        user = User.objects.filter(username=username).first()
        if user is None:
            user = User.objects.create_user(
                username,
                email=fields["email"],
                display_name=fields["display_name"],
                name=fields["name"],
                department=fields["department"],
                is_ldap=True,
            )
            user.set_unusable_password()
            user.save(update_fields=["password"])
            created.append(username)
        elif not user.is_ldap:
            conflicts.append(username)
        else:
            changed = []
            for field in ("display_name", "email", "name", "department"):
                value = fields[field]
                if value and getattr(user, field) != value:
                    setattr(user, field, value)
                    changed.append(field)
            if changed:
                user.save(update_fields=changed)
            updated.append(username)

    return {"created": created, "updated": updated, "conflicts": conflicts}


def add_ldap_user(username: str, searcher=None) -> tuple[User, bool]:
    """按用户名从 LDAP 获取用户信息并创建/更新本地 LDAP 用户。

    返回 (user, created)；LDAP 未启用、查无此人、同名本地账号冲突或
    查询失败时抛出 ValidationError。
    """
    username = (username or "").strip()
    if not username:
        raise ValidationError("请输入 LDAP 用户名")
    if not settings.LDAP_ENABLED:
        raise ValidationError("LDAP 未启用，无法从 LDAP 添加用户")
    search = searcher or _ldap_search_user
    try:
        attrs = search(username)
    except Exception as exc:
        logger.exception("LDAP lookup failed for username %r", username)
        raise ValidationError("查询 LDAP 失败，请检查 LDAP 配置或网络连接") from exc
    if not attrs:
        raise ValidationError(f"LDAP 中未找到用户「{username}」")

    fields = _fields_from_attrs(attrs)
    ldap_username = fields["username"] or username
    existing = User.objects.filter(username=ldap_username).first()
    if existing is not None and not existing.is_ldap:
        raise ValidationError("同名本地账号已存在，未添加（请先重命名或删除本地账号）")
    if existing is None:
        user = User.objects.create_user(
            username=ldap_username,
            email=fields["email"],
            display_name=fields["display_name"],
            name=fields["name"],
            department=fields["department"],
            is_ldap=True,
        )
        user.set_unusable_password()
        user.save(update_fields=["password"])
        return user, True

    changed = []
    for field in ("display_name", "email", "name", "department"):
        value = fields[field]
        if value and getattr(existing, field) != value:
            setattr(existing, field, value)
            changed.append(field)
    if changed:
        existing.save(update_fields=changed)
    return existing, False
