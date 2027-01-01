from pathlib import Path

from flask_app.config import BASE_DIR, Config


def test_config_defaults_match_django_defaults(tmp_path):
    cfg = Config.from_ini(tmp_path / "missing.ini")
    assert cfg.SECRET_KEY == "dev-insecure-secret-key"
    assert cfg.DEBUG is False
    assert cfg.ALLOWED_HOSTS == ["localhost", "127.0.0.1"]
    assert cfg.SITE_URL == "http://localhost:8000"
    assert Path(cfg.SQLITE_PATH).resolve() == (BASE_DIR / "data" / "db.sqlite3").resolve()
    assert Path(cfg.MEDIA_ROOT).resolve() == (BASE_DIR / "media").resolve()
    assert cfg.ATTACHMENT_MAX_MB == 20
    assert cfg.IMAGE_MAX_MB == 5
    assert cfg.REMINDER_DAYS_BEFORE == 3
    assert cfg.EMAIL_ENABLED is False
    assert cfg.EMAIL_PORT == 25
    assert cfg.EMAIL_TIMEOUT == 10
    assert cfg.LDAP_ENABLED is False
    assert cfg.LDAP_USER_ATTR_USERNAME == "sAMAccountName"


def test_config_reads_ini_sections_and_types(tmp_path):
    ini = tmp_path / "config.ini"
    ini.write_text(
        """
[django]
SECRET_KEY=abc123
DEBUG=true
ALLOWED_HOSTS=example.com, localhost
SITE_URL=https://sm.example.com
SQLITE_PATH=custom/app.sqlite3
MEDIA_ROOT=custom-media
ATTACHMENT_MAX_MB=12
IMAGE_MAX_MB=4
REMINDER_DAYS_BEFORE=7

[email]
EMAIL_ENABLED=yes
EMAIL_HOST=smtp.internal
EMAIL_PORT=587
EMAIL_HOST_USER=bot
EMAIL_HOST_PASSWORD=secret
EMAIL_USE_TLS=1
EMAIL_USE_SSL=false
DEFAULT_FROM_EMAIL=bot@example.com

[ldap]
LDAP_ENABLED=on
LDAP_SERVER_URI=ldap://ldap.internal
LDAP_USER_SEARCH_FILTER=(uid=%(user)s)
""",
        encoding="utf-8",
    )
    cfg = Config.from_ini(ini)
    assert cfg.SECRET_KEY == "abc123"
    assert cfg.DEBUG is True
    assert cfg.ALLOWED_HOSTS == ["example.com", "localhost"]
    assert cfg.SITE_URL == "https://sm.example.com"
    assert Path(cfg.SQLITE_PATH).resolve() == (BASE_DIR / "custom" / "app.sqlite3").resolve()
    assert Path(cfg.MEDIA_ROOT).resolve() == (BASE_DIR / "custom-media").resolve()
    assert cfg.ATTACHMENT_MAX_MB == 12
    assert cfg.IMAGE_MAX_MB == 4
    assert cfg.REMINDER_DAYS_BEFORE == 7
    assert cfg.EMAIL_ENABLED is True
    assert cfg.EMAIL_HOST == "smtp.internal"
    assert cfg.EMAIL_PORT == 587
    assert cfg.EMAIL_HOST_USER == "bot"
    assert cfg.EMAIL_HOST_PASSWORD == "secret"
    assert cfg.EMAIL_USE_TLS is True
    assert cfg.EMAIL_USE_SSL is False
    assert cfg.DEFAULT_FROM_EMAIL == "bot@example.com"
    assert cfg.LDAP_ENABLED is True
    assert cfg.LDAP_SERVER_URI == "ldap://ldap.internal"
    assert cfg.LDAP_USER_SEARCH_FILTER == "(uid=%(user)s)"


def test_config_env_override_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("SPECIALMGMT_ATTACHMENT_MAX_MB", "9")
    monkeypatch.setenv("SPECIALMGMT_EMAIL_ENABLED", "true")
    cfg = Config.from_ini(tmp_path / "missing.ini")
    assert cfg.ATTACHMENT_MAX_MB == 9
    assert cfg.EMAIL_ENABLED is True
