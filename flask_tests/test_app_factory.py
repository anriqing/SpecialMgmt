from pathlib import Path

from flask_app import create_app
from flask_app.config import BASE_DIR


def test_create_app_uses_existing_static_and_package_templates(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLITE_PATH": str(tmp_path / "test.sqlite3"),
            "MEDIA_ROOT": str(tmp_path / "media"),
        }
    )
    assert app.name == "flask_app"
    assert app.static_folder.replace("\\", "/").endswith("/static")
    assert Path(app.static_folder).resolve() == (BASE_DIR / "static").resolve()
    assert Path(app.template_folder).resolve() == (
        BASE_DIR / "flask_app" / "templates"
    ).resolve()


def test_create_app_defaults_match_django_settings(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLITE_PATH": str(tmp_path / "test.sqlite3"),
            "MEDIA_ROOT": str(tmp_path / "media"),
        }
    )
    assert app.config["ATTACHMENT_MAX_MB"] == 20
    assert app.config["IMAGE_MAX_MB"] == 5
    assert app.config["REMINDER_DAYS_BEFORE"] == 3
    assert app.config["EMAIL_ENABLED"] is False
    assert app.config["LDAP_ENABLED"] is False
    assert app.config["WTF_CSRF_FIELD_NAME"] == "csrfmiddlewaretoken"
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///")


def test_create_app_testing_dict_overrides_defaults(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLITE_PATH": str(tmp_path / "custom.sqlite3"),
            "MEDIA_ROOT": str(tmp_path / "custom-media"),
            "ATTACHMENT_MAX_MB": 3,
            "SECRET_KEY": "override-secret",
        }
    )
    assert app.config["SQLITE_PATH"] == str(tmp_path / "custom.sqlite3")
    assert app.config["MEDIA_ROOT"] == str(tmp_path / "custom-media")
    assert app.config["ATTACHMENT_MAX_MB"] == 3
    assert app.config["SECRET_KEY"] == "override-secret"


def test_extensions_are_registered(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLITE_PATH": str(tmp_path / "ext.sqlite3"),
            "MEDIA_ROOT": str(tmp_path / "media"),
        }
    )
    assert "sqlalchemy" in app.extensions
    assert "csrf" in app.extensions
    assert "mail" in app.extensions
