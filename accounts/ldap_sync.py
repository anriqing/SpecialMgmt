from django.conf import settings

from accounts.models import User


def _first(attrs: dict, name: str) -> str:
    values = attrs.get(name) or []
    if not values:
        return ""
    value = values[0]
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value


def _ldap_search():
    import ldap

    conn = ldap.initialize(settings.LDAP_SERVER_URI)
    conn.simple_bind_s(settings.LDAP_BIND_DN, settings.LDAP_BIND_PASSWORD)
    results = conn.search_s(
        settings.LDAP_USER_SEARCH_BASE,
        ldap.SCOPE_SUBTREE,
        settings.LDAP_SYNC_USER_FILTER,
        [
            settings.LDAP_USER_ATTR_USERNAME,
            settings.LDAP_USER_ATTR_DISPLAY_NAME,
            settings.LDAP_USER_ATTR_EMAIL,
        ],
    )
    return [(dn, attrs) for dn, attrs in results if attrs is not None]


def sync_ldap_users(searcher=None) -> dict[str, list[str]]:
    """把 LDAP 用户同步为本地用户；同名本地账号冲突时不覆盖。"""
    search = searcher or _ldap_search
    created: list[str] = []
    updated: list[str] = []
    conflicts: list[str] = []

    for _dn, attrs in search():
        username = _first(attrs, settings.LDAP_USER_ATTR_USERNAME)
        if not username:
            continue
        display_name = _first(attrs, settings.LDAP_USER_ATTR_DISPLAY_NAME)
        email = _first(attrs, settings.LDAP_USER_ATTR_EMAIL)

        user = User.objects.filter(username=username).first()
        if user is None:
            user = User.objects.create_user(
                username,
                email=email,
                display_name=display_name,
                is_ldap=True,
            )
            user.set_unusable_password()
            user.save(update_fields=["password"])
            created.append(username)
        elif not user.is_ldap:
            conflicts.append(username)
        else:
            if display_name:
                user.display_name = display_name
            if email:
                user.email = email
            user.save(update_fields=["display_name", "email"])
            updated.append(username)

    return {"created": created, "updated": updated, "conflicts": conflicts}
