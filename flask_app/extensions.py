"""Flask extension singletons."""

from pathlib import Path

from flask import Flask
from flask_login import LoginManager
from flask_mail import Mail
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine

from flask_app.config import BASE_DIR

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()
mail = Mail()


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def init_extensions(app: Flask) -> None:
    sqlite_path = Path(app.config["SQLITE_PATH"])
    if not sqlite_path.is_absolute():
        sqlite_path = BASE_DIR / sqlite_path
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    app.config["SQLITE_PATH"] = str(sqlite_path)
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{sqlite_path.as_posix()}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "connect_args": {"check_same_thread": False},
    }

    db.init_app(app)
    migrate.init_app(
        app,
        db,
        directory=str(BASE_DIR / "migrations"),
        render_as_batch=True,
    )
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "请先登录"
    csrf.init_app(app)

    app.config["MAIL_SERVER"] = app.config.get("EMAIL_HOST", "localhost")
    app.config["MAIL_PORT"] = app.config.get("EMAIL_PORT", 25)
    app.config["MAIL_USERNAME"] = app.config.get("EMAIL_HOST_USER") or None
    app.config["MAIL_PASSWORD"] = app.config.get("EMAIL_HOST_PASSWORD") or None
    app.config["MAIL_USE_TLS"] = bool(app.config.get("EMAIL_USE_TLS"))
    app.config["MAIL_USE_SSL"] = bool(app.config.get("EMAIL_USE_SSL"))
    app.config["MAIL_DEFAULT_SENDER"] = app.config.get("DEFAULT_FROM_EMAIL")
    app.config["MAIL_TIMEOUT"] = app.config.get("EMAIL_TIMEOUT", 10)
    mail.init_app(app)
