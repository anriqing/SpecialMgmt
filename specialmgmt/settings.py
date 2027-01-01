"""
Django settings for specialmgmt project.

配置从项目根目录 config.ini 读取（INI 格式，参见 config.ini.example）；
文件不存在或某项留空时使用下列默认值。
"""

import configparser
from pathlib import Path

from accounts.backends import authentication_backends

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "config.ini"

_config = configparser.ConfigParser(interpolation=None)
_config.read(CONFIG_FILE, encoding="utf-8")


def _cfg(section: str, option: str, default: str = "") -> str:
    value = _config.get(section, option, fallback=default)
    return value.strip() if isinstance(value, str) else default


def _cfg_bool(section: str, option: str, default: bool = False) -> bool:
    raw = _cfg(section, option, "true" if default else "false").lower()
    return raw in ("1", "true", "yes", "on")


def _cfg_int(section: str, option: str, default: int = 0) -> int:
    try:
        return int(_cfg(section, option, str(default)))
    except ValueError:
        return default


def _cfg_list(section: str, option: str, default=()) -> list[str]:
    raw = _cfg(section, option, "")
    items = [item.strip() for item in raw.split(",") if item.strip()]
    return items or list(default)


def _cfg_path(section: str, option: str, default: str) -> Path:
    path = Path(_cfg(section, option, default))
    return path if path.is_absolute() else BASE_DIR / path


SECRET_KEY = _cfg("django", "SECRET_KEY", "dev-insecure-secret-key")
DEBUG = _cfg_bool("django", "DEBUG", False)
ALLOWED_HOSTS = _cfg_list("django", "ALLOWED_HOSTS", ["localhost", "127.0.0.1"])
SITE_URL = _cfg("django", "SITE_URL", "http://localhost:8000")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "initiatives",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "specialmgmt.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "initiatives.context_processors.nav",
            ],
        },
    },
]

WSGI_APPLICATION = "specialmgmt.wsgi.application"

_sqlite_path = _cfg_path("django", "SQLITE_PATH", "data/db.sqlite3")
_sqlite_path.parent.mkdir(parents=True, exist_ok=True)

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": _sqlite_path,
    }
}

AUTH_USER_MODEL = "accounts.User"

LDAP_ENABLED = _cfg_bool("ldap", "LDAP_ENABLED", False)
AUTHENTICATION_BACKENDS = authentication_backends(LDAP_ENABLED)

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "zh-hans"

TIME_ZONE = "Asia/Shanghai"

USE_I18N = True

USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = _cfg_path("django", "MEDIA_ROOT", "media")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "login"

ATTACHMENT_MAX_MB = _cfg_int("django", "ATTACHMENT_MAX_MB", 20)
IMAGE_MAX_MB = _cfg_int("django", "IMAGE_MAX_MB", 5)
REMINDER_DAYS_BEFORE = _cfg_int("django", "REMINDER_DAYS_BEFORE", 3)

EMAIL_ENABLED = _cfg_bool("email", "EMAIL_ENABLED", False)
EMAIL_HOST = _cfg("email", "EMAIL_HOST", "localhost")
EMAIL_PORT = _cfg_int("email", "EMAIL_PORT", 25)
EMAIL_HOST_USER = _cfg("email", "EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = _cfg("email", "EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = _cfg_bool("email", "EMAIL_USE_TLS", False)
EMAIL_USE_SSL = _cfg_bool("email", "EMAIL_USE_SSL", False)
DEFAULT_FROM_EMAIL = _cfg("email", "DEFAULT_FROM_EMAIL", "noreply@localhost")
EMAIL_BACKEND = _cfg("email", "EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_TIMEOUT = 10

LDAP_SERVER_URI = _cfg("ldap", "LDAP_SERVER_URI", "")
LDAP_BIND_DN = _cfg("ldap", "LDAP_BIND_DN", "")
LDAP_BIND_PASSWORD = _cfg("ldap", "LDAP_BIND_PASSWORD", "")
LDAP_USER_SEARCH_BASE = _cfg("ldap", "LDAP_USER_SEARCH_BASE", "")
LDAP_USER_SEARCH_FILTER = _cfg("ldap", "LDAP_USER_SEARCH_FILTER", "(sAMAccountName=%(user)s)")
LDAP_USER_ATTR_DISPLAY_NAME = _cfg("ldap", "LDAP_USER_ATTR_DISPLAY_NAME", "displayName")
LDAP_USER_ATTR_EMAIL = _cfg("ldap", "LDAP_USER_ATTR_EMAIL", "mail")
LDAP_USER_ATTR_NAME = _cfg("ldap", "LDAP_USER_ATTR_NAME", "extensionAttribute1")
LDAP_USER_ATTR_DEPARTMENT = _cfg("ldap", "LDAP_USER_ATTR_DEPARTMENT", "physicalDeliveryOfficeName")
LDAP_USER_ATTR_USERNAME = _cfg("ldap", "LDAP_USER_ATTR_USERNAME", "sAMAccountName")
LDAP_REQUIRED_GROUP = _cfg("ldap", "LDAP_REQUIRED_GROUP", "")
LDAP_SYNC_USER_FILTER = _cfg("ldap", "LDAP_SYNC_USER_FILTER", "(objectClass=person)")

if LDAP_ENABLED:
    import ldap
    from django_auth_ldap.config import LDAPSearch

    AUTH_LDAP_SERVER_URI = LDAP_SERVER_URI
    AUTH_LDAP_BIND_DN = LDAP_BIND_DN
    AUTH_LDAP_BIND_PASSWORD = LDAP_BIND_PASSWORD
    AUTH_LDAP_USER_SEARCH = LDAPSearch(
        LDAP_USER_SEARCH_BASE, ldap.SCOPE_SUBTREE, LDAP_USER_SEARCH_FILTER
    )
    AUTH_LDAP_USER_ATTR_MAP = {
        "display_name": LDAP_USER_ATTR_DISPLAY_NAME,
        "email": LDAP_USER_ATTR_EMAIL,
        "name": LDAP_USER_ATTR_NAME,
        "department": LDAP_USER_ATTR_DEPARTMENT,
    }
    AUTH_LDAP_ALWAYS_UPDATE_USER = True
    AUTH_LDAP_GLOBAL_OPTIONS = {ldap.OPT_REFERRALS: 0}
    if LDAP_REQUIRED_GROUP:
        from django_auth_ldap.config import GroupOfNamesType

        AUTH_LDAP_REQUIRE_GROUP = LDAP_REQUIRED_GROUP
        AUTH_LDAP_GROUP_TYPE = GroupOfNamesType()
