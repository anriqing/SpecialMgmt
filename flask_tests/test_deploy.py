from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parent.parent


def test_wsgi_app_is_importable_and_serves_login():
    from flask_app.wsgi import app

    assert isinstance(app, Flask)
    client = app.test_client()
    resp = client.get("/login/")
    assert resp.status_code == 200
    assert "专项管理" in resp.get_data(as_text=True)


def test_requirements_only_contain_flask_runtime_dependencies():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    lowered = requirements.lower()
    assert "django" not in lowered
    for package in (
        "Flask==3.1.3",
        "Flask-Login==0.6.3",
        "Flask-WTF==1.3.0",
        "Flask-Mail==0.10.0",
        "Flask-SQLAlchemy==3.1.1",
        "Flask-Migrate==4.1.0",
        "Flask-Admin==2.2.2",
        "Pillow==11.1.0",
        "openpyxl==3.1.5",
        "gunicorn==27.0.1",
    ):
        assert package in requirements, package
    ldap_requirements = (ROOT / "requirements-ldap.txt").read_text(encoding="utf-8")
    assert "python-ldap" in ldap_requirements
    assert "django-auth-ldap" not in ldap_requirements
    assert "django" not in ldap_requirements.lower().replace("python-ldap", "")


def test_deploy_files_point_to_flask_and_no_django_commands_remain():
    service = (ROOT / "deploy" / "specialmgmt.service").read_text(encoding="utf-8")
    assert "flask_app.wsgi:app" in service
    assert "specialmgmt.wsgi:application" not in service
    assert "deploy/gunicorn.conf.py" in service

    crontab = (ROOT / "deploy" / "crontab.example").read_text(encoding="utf-8")
    assert "flask --app flask_app send-reminders" in crontab
    assert "flask --app flask_app sync-ldap-users" in crontab
    assert "manage.py" not in crontab

    nginx = (ROOT / "deploy" / "nginx.conf").read_text(encoding="utf-8")
    assert "/opt/specialmgmt/static/" in nginx
    assert "collectstatic" not in nginx

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "flask --app flask_app" in readme
    assert "manage.py" not in readme
    assert "Django 5.2" not in readme


def test_flask_cli_has_all_migration_commands(migrated_app):
    for name in (
        "send-reminders",
        "sync-ldap-users",
        "add-ldap-user",
        "seed-performance-demo",
        "migrate-from-django",
    ):
        assert name in migrated_app.cli.commands, name


def test_django_stack_has_been_retired():
    for relative in ("accounts", "initiatives", "specialmgmt", "templates", "manage.py"):
        assert not (ROOT / relative).exists(), relative
