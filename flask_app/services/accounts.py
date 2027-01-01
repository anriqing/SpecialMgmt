"""Local password, Django password compatibility and LDAP account services."""

import base64
import hashlib
import hmac
import logging

from flask import current_app
from werkzeug.security import check_password_hash

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import User

logger = logging.getLogger(__name__)


def verify_password(user, password) -> bool:
    if user is None or password is None:
        return False
    encoded = user.password or ""
    if not encoded or encoded.startswith("!"):
        return False
    if encoded.startswith("pbkdf2_sha256$"):
        try:
            _algorithm, iterations_text, salt, digest = encoded.split("$", 3)
            iterations = int(iterations_text)
        except (TypeError, ValueError):
            return False
        computed = base64.b64encode(
            hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                salt.encode("utf-8"),
                iterations,
            )
        ).decode("ascii").strip()
        return hmac.compare_digest(computed, digest)
    try:
        return check_password_hash(encoded, password)
    except ValueError:
        return False


def create_user(username, password=None, **fields):
    user = User(username=username, **fields)
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    db.session.add(user)
    db.session.commit()
    return user


def authenticate_local(username, password):
    if not username:
        return None
    user = db.session.scalar(db.select(User).where(User.username == username))
    if user is None or user.is_ldap or not user.is_active:
        return None
    if not verify_password(user, password):
        return None
    return user


def ldap_login_blocked(username) -> bool:
    if not username:
        return False
    return bool(
        db.session.scalar(
            db.select(User.id).where(User.username == username, User.is_ldap == False)  # noqa: E712
        )
    )


def _ldap_enabled() -> bool:
    return bool(current_app.config.get("LDAP_ENABLED", False))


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


def _attr_names():
    return [
        current_app.config.get("LDAP_USER_ATTR_USERNAME", "sAMAccountName"),
        current_app.config.get("LDAP_USER_ATTR_DISPLAY_NAME", "displayName"),
        current_app.config.get("LDAP_USER_ATTR_EMAIL", "mail"),
        current_app.config.get("LDAP_USER_ATTR_NAME", "extensionAttribute1"),
        current_app.config.get("LDAP_USER_ATTR_DEPARTMENT", "physicalDeliveryOfficeName"),
    ]


def _fields_from_attrs(attrs: dict) -> dict:
    return {
        "username": _first(attrs, current_app.config.get("LDAP_USER_ATTR_USERNAME", "sAMAccountName")),
        "display_name": _first(
            attrs, current_app.config.get("LDAP_USER_ATTR_DISPLAY_NAME", "displayName")
        ),
        "email": _first(attrs, current_app.config.get("LDAP_USER_ATTR_EMAIL", "mail")),
        "name": _first(attrs, current_app.config.get("LDAP_USER_ATTR_NAME", "extensionAttribute1")),
        "department": _first(
            attrs,
            current_app.config.get("LDAP_USER_ATTR_DEPARTMENT", "physicalDeliveryOfficeName"),
        ),
    }


def _ldap_search():
    import ldap

    conn = ldap.initialize(current_app.config["LDAP_SERVER_URI"])
    try:
        conn.simple_bind_s(
            current_app.config.get("LDAP_BIND_DN", ""),
            current_app.config.get("LDAP_BIND_PASSWORD", ""),
        )
        results = conn.search_s(
            current_app.config.get("LDAP_USER_SEARCH_BASE", ""),
            ldap.SCOPE_SUBTREE,
            current_app.config.get("LDAP_SYNC_USER_FILTER", "(objectClass=person)"),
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

    conn = ldap.initialize(current_app.config["LDAP_SERVER_URI"])
    try:
        conn.simple_bind_s(
            current_app.config.get("LDAP_BIND_DN", ""),
            current_app.config.get("LDAP_BIND_PASSWORD", ""),
        )
        filter_str = current_app.config.get(
            "LDAP_USER_SEARCH_FILTER", "(sAMAccountName=%(user)s)"
        ) % {"user": escape_filter_chars(username)}
        results = conn.search_s(
            current_app.config.get("LDAP_USER_SEARCH_BASE", ""),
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
        if attrs is not None and _first(
            attrs, current_app.config.get("LDAP_USER_ATTR_USERNAME", "sAMAccountName")
        ):
            return attrs
    return None


def _ldap_in_required_group(conn, user_dn: str, ldap_module) -> bool:
    group_dn = (current_app.config.get("LDAP_REQUIRED_GROUP") or "").strip()
    if not group_dn:
        return True
    from ldap.filter import escape_filter_chars

    try:
        results = conn.search_s(
            group_dn,
            ldap_module.SCOPE_BASE,
            f"(member={escape_filter_chars(user_dn)})",
            ["cn"],
        )
    except Exception:
        logger.exception("LDAP 必需组检查失败：user_dn=%s group=%s", user_dn, group_dn)
        return False
    return any(bool(entry_dn) for entry_dn, _attrs in results)


def _ldap_authenticate(username: str, password: str):
    import ldap
    from ldap.filter import escape_filter_chars

    conn = ldap.initialize(current_app.config["LDAP_SERVER_URI"])
    try:
        conn.set_option(ldap.OPT_REFERRALS, 0)
        conn.simple_bind_s(
            current_app.config.get("LDAP_BIND_DN", ""),
            current_app.config.get("LDAP_BIND_PASSWORD", ""),
        )
        filter_str = current_app.config.get(
            "LDAP_USER_SEARCH_FILTER", "(sAMAccountName=%(user)s)"
        ) % {"user": escape_filter_chars(username)}
        results = conn.search_s(
            current_app.config.get("LDAP_USER_SEARCH_BASE", ""),
            ldap.SCOPE_SUBTREE,
            filter_str,
            _attr_names(),
        )
        for dn, attrs in results:
            if attrs is None:
                continue
            user_conn = ldap.initialize(current_app.config["LDAP_SERVER_URI"])
            try:
                user_conn.set_option(ldap.OPT_REFERRALS, 0)
                user_conn.simple_bind_s(dn, password)
            except Exception:
                try:
                    user_conn.unbind_s()
                except Exception:
                    pass
                continue
            try:
                user_conn.unbind_s()
            except Exception:
                pass
            if not _ldap_in_required_group(conn, dn, ldap):
                logger.warning("LDAP 登录被拒绝：用户 %s 不属于必需组", username)
                return None
            return attrs
        return None
    finally:
        try:
            conn.unbind_s()
        except Exception:
            pass


def _apply_ldap_fields(user, fields):
    changed = []
    for field in ("display_name", "email", "name", "department"):
        value = fields[field]
        if value and getattr(user, field) != value:
            setattr(user, field, value)
            changed.append(field)
    return changed


def authenticate_ldap(username, password):
    if not _ldap_enabled() or not username or not password:
        return None
    if ldap_login_blocked(username):
        logger.warning("LDAP 登录被拒绝：存在同名本地账号 %s", username)
        return None
    try:
        attrs = _ldap_authenticate(username, password)
    except Exception:
        logger.exception("LDAP 登录失败：%s", username)
        return None
    if not attrs:
        return None
    fields = _fields_from_attrs(attrs)
    ldap_username = fields["username"] or username
    user = db.session.scalar(db.select(User).where(User.username == ldap_username))
    if user is None:
        user = User(username=ldap_username, is_ldap=True)
        user.set_unusable_password()
        _apply_ldap_fields(user, fields)
        db.session.add(user)
    else:
        if not user.is_ldap:
            return None
        _apply_ldap_fields(user, fields)
        user.is_ldap = True
    db.session.commit()
    return user


def sync_ldap_users(searcher=None) -> dict:
    search = searcher or _ldap_search
    created = []
    updated = []
    conflicts = []
    for _dn, attrs in search():
        fields = _fields_from_attrs(attrs)
        username = fields["username"]
        if not username:
            continue
        user = db.session.scalar(db.select(User).where(User.username == username))
        if user is None:
            user = User(
                username=username,
                email=fields["email"],
                display_name=fields["display_name"],
                name=fields["name"],
                department=fields["department"],
                is_ldap=True,
            )
            user.set_unusable_password()
            db.session.add(user)
            created.append(username)
        elif not user.is_ldap:
            conflicts.append(username)
        else:
            changed = _apply_ldap_fields(user, fields)
            if changed:
                db.session.add(user)
            updated.append(username)
    db.session.commit()
    return {"created": created, "updated": updated, "conflicts": conflicts}


def add_ldap_user(username: str, searcher=None):
    username = (username or "").strip()
    if not username:
        raise ValidationError("请输入 LDAP 用户名")
    if not _ldap_enabled():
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
    existing = db.session.scalar(db.select(User).where(User.username == ldap_username))
    if existing is not None and not existing.is_ldap:
        raise ValidationError("同名本地账号已存在，未添加（请先重命名或删除本地账号）")
    if existing is None:
        user = User(
            username=ldap_username,
            email=fields["email"],
            display_name=fields["display_name"],
            name=fields["name"],
            department=fields["department"],
            is_ldap=True,
        )
        user.set_unusable_password()
        db.session.add(user)
        db.session.commit()
        return user, True

    changed = _apply_ldap_fields(existing, fields)
    if changed:
        db.session.add(existing)
    db.session.commit()
    return existing, False
