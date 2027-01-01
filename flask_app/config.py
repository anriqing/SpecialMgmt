"""config.ini loading for the Flask application."""

import configparser
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_FILE = BASE_DIR / "config.ini"


def _resolve_path(raw: str) -> str:
    path = Path(raw)
    if not path.is_absolute():
        path = BASE_DIR / path
    return str(path)


def _as_bool(raw: str) -> bool:
    return (raw or "").strip().lower() in ("1", "true", "yes", "on")


def _as_int(raw: str, default: int) -> int:
    try:
        return int((raw or "").strip())
    except (TypeError, ValueError):
        return default


class Config(dict):
    """Mapping/attribute config object shared by app factory and tests."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    @classmethod
    def from_ini(cls, path=None):
        parser = configparser.ConfigParser(interpolation=None)
        config_path = Path(path) if path else DEFAULT_CONFIG_FILE
        parser.read(config_path, encoding="utf-8")

        def raw(section, option, default=""):
            env_name = f"SPECIALMGMT_{option}"
            if env_name in os.environ:
                return os.environ[env_name]
            if parser.has_option(section, option):
                value = parser.get(section, option)
                return value.strip() if isinstance(value, str) else default
            return default

        values = {
            "SECRET_KEY": raw("django", "SECRET_KEY", "dev-insecure-secret-key") or "dev-insecure-secret-key",
            "DEBUG": _as_bool(raw("django", "DEBUG", "false")),
            "ALLOWED_HOSTS": [
                item.strip()
                for item in raw("django", "ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
                if item.strip()
            ] or ["localhost", "127.0.0.1"],
            "SITE_URL": raw("django", "SITE_URL", "http://localhost:8000") or "http://localhost:8000",
            "SQLITE_PATH": _resolve_path(raw("django", "SQLITE_PATH", "data/db.sqlite3") or "data/db.sqlite3"),
            "MEDIA_ROOT": _resolve_path(raw("django", "MEDIA_ROOT", "media") or "media"),
            "ATTACHMENT_MAX_MB": _as_int(raw("django", "ATTACHMENT_MAX_MB", "20"), 20),
            "IMAGE_MAX_MB": _as_int(raw("django", "IMAGE_MAX_MB", "5"), 5),
            "REMINDER_DAYS_BEFORE": _as_int(raw("django", "REMINDER_DAYS_BEFORE", "3"), 3),
            "EMAIL_ENABLED": _as_bool(raw("email", "EMAIL_ENABLED", "false")),
            "EMAIL_HOST": raw("email", "EMAIL_HOST", "localhost") or "localhost",
            "EMAIL_PORT": _as_int(raw("email", "EMAIL_PORT", "25"), 25),
            "EMAIL_HOST_USER": raw("email", "EMAIL_HOST_USER", ""),
            "EMAIL_HOST_PASSWORD": raw("email", "EMAIL_HOST_PASSWORD", ""),
            "EMAIL_USE_TLS": _as_bool(raw("email", "EMAIL_USE_TLS", "false")),
            "EMAIL_USE_SSL": _as_bool(raw("email", "EMAIL_USE_SSL", "false")),
            "DEFAULT_FROM_EMAIL": raw("email", "DEFAULT_FROM_EMAIL", "noreply@localhost") or "noreply@localhost",
            "EMAIL_BACKEND": raw("email", "EMAIL_BACKEND", "smtp") or "smtp",
            "EMAIL_TIMEOUT": _as_int(raw("email", "EMAIL_TIMEOUT", "10"), 10),
            "LDAP_ENABLED": _as_bool(raw("ldap", "LDAP_ENABLED", "false")),
            "LDAP_SERVER_URI": raw("ldap", "LDAP_SERVER_URI", ""),
            "LDAP_BIND_DN": raw("ldap", "LDAP_BIND_DN", ""),
            "LDAP_BIND_PASSWORD": raw("ldap", "LDAP_BIND_PASSWORD", ""),
            "LDAP_USER_SEARCH_BASE": raw("ldap", "LDAP_USER_SEARCH_BASE", ""),
            "LDAP_USER_SEARCH_FILTER": raw("ldap", "LDAP_USER_SEARCH_FILTER", "(sAMAccountName=%(user)s)"),
            "LDAP_USER_ATTR_DISPLAY_NAME": raw("ldap", "LDAP_USER_ATTR_DISPLAY_NAME", "displayName"),
            "LDAP_USER_ATTR_EMAIL": raw("ldap", "LDAP_USER_ATTR_EMAIL", "mail"),
            "LDAP_USER_ATTR_NAME": raw("ldap", "LDAP_USER_ATTR_NAME", "extensionAttribute1"),
            "LDAP_USER_ATTR_DEPARTMENT": raw("ldap", "LDAP_USER_ATTR_DEPARTMENT", "physicalDeliveryOfficeName"),
            "LDAP_USER_ATTR_USERNAME": raw("ldap", "LDAP_USER_ATTR_USERNAME", "sAMAccountName"),
            "LDAP_REQUIRED_GROUP": raw("ldap", "LDAP_REQUIRED_GROUP", ""),
            "LDAP_SYNC_USER_FILTER": raw("ldap", "LDAP_SYNC_USER_FILTER", "(objectClass=person)"),
            "WTF_CSRF_FIELD_NAME": "csrfmiddlewaretoken",
            "SESSION_COOKIE_HTTPONLY": True,
            "SESSION_COOKIE_SAMESITE": "Lax",
            "CONFIG_FILE": str(config_path),
        }
        return cls(values)
