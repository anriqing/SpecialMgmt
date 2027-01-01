"""SpecialMgmt Flask application factory."""

from pathlib import Path

from flask import Flask

from flask_app.config import BASE_DIR, Config
from flask_app.extensions import init_extensions
from flask_app.filters import register_filters


def create_app(config_object=None) -> Flask:
    overrides = {}
    if isinstance(config_object, str):
        base_config = Config.from_ini(config_object)
    else:
        base_config = Config.from_ini()
        if isinstance(config_object, dict):
            overrides = dict(config_object)
        elif config_object is not None:
            overrides = {
                key: getattr(config_object, key)
                for key in dir(config_object)
                if key.isupper()
            }

    config = Config(base_config)
    config.update(overrides)
    if overrides.get("SQLITE_PATH") and not str(overrides["SQLITE_PATH"]).startswith(
        ("/", "\\")
    ):
        candidate = Path(str(overrides["SQLITE_PATH"]))
        if not candidate.is_absolute():
            config["SQLITE_PATH"] = str(BASE_DIR / candidate)

    package_dir = Path(__file__).resolve().parent
    app = Flask(
        __name__,
        static_folder=str(BASE_DIR / "static"),
        static_url_path="/static",
        template_folder=str(package_dir / "templates"),
    )
    app.config.from_mapping(dict(config))
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.json.ensure_ascii = False

    if app.config.get("TESTING") and "WTF_CSRF_ENABLED" not in overrides:
        app.config["WTF_CSRF_ENABLED"] = False

    init_extensions(app)
    from flask_app import models  # noqa: F401  (register SQLAlchemy metadata)
    from flask_app.views.auth import auth_bp
    from flask_app.views.config import config_bp
    from flask_app.views.users import users_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(config_bp)

    register_filters(app)
    return app
