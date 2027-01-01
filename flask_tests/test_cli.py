from unittest import mock

from flask_app.models import Initiative, Task, User
from flask_app.services.accounts import create_user


def test_send_reminders_command_disabled_and_enabled(migrated_app):
    runner = migrated_app.test_cli_runner()
    migrated_app.config["EMAIL_ENABLED"] = False
    result = runner.invoke(args=["send-reminders"])
    assert result.exit_code == 0
    assert "EMAIL_ENABLED=false" in result.output

    migrated_app.config["EMAIL_ENABLED"] = True
    with mock.patch("flask_app.cli.send_reminders", return_value=3) as sender:
        result = runner.invoke(args=["send-reminders"])
    assert result.exit_code == 0
    assert "已发送 3 封提醒邮件" in result.output
    sender.assert_called_once()


def test_sync_ldap_users_command_disabled_and_enabled(migrated_app):
    runner = migrated_app.test_cli_runner()
    migrated_app.config["LDAP_ENABLED"] = False
    result = runner.invoke(args=["sync-ldap-users"])
    assert result.exit_code == 0
    assert "LDAP 未启用" in result.output

    migrated_app.config["LDAP_ENABLED"] = True
    result_data = {"created": ["alice"], "updated": [], "conflicts": ["admin"]}
    with mock.patch("flask_app.cli.sync_ldap_users", return_value=result_data):
        result = runner.invoke(args=["sync-ldap-users"])
    assert result.exit_code == 0
    assert "alice" in result.output and "admin" in result.output


def test_add_ldap_user_command_error(migrated_app):
    runner = migrated_app.test_cli_runner()
    migrated_app.config["LDAP_ENABLED"] = False
    result = runner.invoke(args=["add-ldap-user", "alice"])
    assert result.exit_code != 0
    assert "LDAP 未启用" in result.output


def test_seed_performance_demo_creates_and_is_idempotent(migrated_app):
    with migrated_app.app_context():
        admin = create_user("admin", password="x", is_staff=True)
    runner = migrated_app.test_cli_runner()
    result = runner.invoke(args=["seed-performance-demo"])
    assert result.exit_code == 0, result.output
    assert "管控软件性能提升专项" in result.output
    with migrated_app.app_context():
        initiative = Initiative.query.filter_by(name="管控软件性能提升专项").one()
        assert len(initiative.goals) == 4
        assert len(initiative.tasks) == 23
        assert len(initiative.meetings) == 3
        liuyang = User.query.filter_by(username="liuyang").one()
        assert liuyang.check_password("Demo@2026!") is True
        second = runner.invoke(args=["seed-performance-demo"])
        assert "已存在，跳过" in second.output
        assert Initiative.query.filter_by(name="管控软件性能提升专项").count() == 1
