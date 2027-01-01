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
    from flask_app.context_processors import register_context_processors
    from flask_app.errors import ValidationError
    from flask_app.views.attachments import attachments_bp
    from flask_app.views.auth import auth_bp
    from flask_app.views.config import config_bp
    from flask_app.views.goals import goals_bp
    from flask_app.views.initiatives import initiatives_bp
    from flask_app.views.insights import insights_bp
    from flask_app.views.meetings import meetings_bp
    from flask_app.views.members import members_bp
    from flask_app.views.tasks import tasks_bp
    from flask_app.views.users import users_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(attachments_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(config_bp)
    app.register_blueprint(initiatives_bp)
    app.register_blueprint(meetings_bp)
    app.register_blueprint(goals_bp)
    app.register_blueprint(members_bp)
    app.register_blueprint(insights_bp)
    app.register_blueprint(tasks_bp)

    from flask_app.views.admin import init_admin

    init_admin(app)

    register_filters(app)
    register_context_processors(app)
    from flask_app.cli import register_cli

    register_cli(app)

    def _error_response(code, message):
        from flask import jsonify, render_template, request

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": False, "error": message}), code
        return render_template("errors/error.html", code=code, message=message), code

    @app.errorhandler(PermissionError)
    def handle_permission_error(exc):
        return _error_response(403, str(exc) or "无权访问")

    @app.errorhandler(ValidationError)
    def handle_validation_error(exc):
        return _error_response(400, exc.message or "请求无效")

    @app.errorhandler(403)
    def handle_403(exc):
        return _error_response(403, "无权访问该页面")

    @app.errorhandler(404)
    def handle_404(exc):
        return _error_response(404, "页面不存在或已被移除")

    @app.errorhandler(500)
    def handle_500(exc):
        db.session.rollback()
        return _error_response(500, "服务器内部错误，请稍后重试")

    from flask_wtf.csrf import CSRFError

    @app.errorhandler(CSRFError)
    def handle_csrf_error(exc):
        return _error_response(400, "表单校验失败，请刷新页面后重试")

    return app
