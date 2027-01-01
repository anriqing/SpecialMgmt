from unittest import mock

import pytest

from flask_app import config_store
from flask_app.services.accounts import create_user

SAMPLE_INI = """# 本地测试配置
[django]
SECRET_KEY=old-secret
DEBUG=false
ALLOWED_HOSTS=localhost,127.0.0.1
SITE_URL=http://localhost:8000
SQLITE_PATH=data/db.sqlite3
MEDIA_ROOT=media
ATTACHMENT_MAX_MB=20
REMINDER_DAYS_BEFORE=3

[email]
EMAIL_ENABLED=false
EMAIL_HOST=smtp.example.com
EMAIL_PORT=25
EMAIL_HOST_USER=user
EMAIL_HOST_PASSWORD=old-password
EMAIL_USE_TLS=false
EMAIL_USE_SSL=false
DEFAULT_FROM_EMAIL=noreply@localhost

[ldap]
LDAP_ENABLED=false
LDAP_SERVER_URI=ldap://ldap.example.com:389
LDAP_BIND_DN=
LDAP_BIND_PASSWORD=old-ldap-password
LDAP_USER_SEARCH_BASE=
LDAP_USER_SEARCH_FILTER=(sAMAccountName=%(user)s)
LDAP_USER_ATTR_DISPLAY_NAME=displayName
LDAP_USER_ATTR_EMAIL=mail
LDAP_USER_ATTR_NAME=extensionAttribute1
LDAP_USER_ATTR_DEPARTMENT=physicalDeliveryOfficeName
LDAP_USER_ATTR_USERNAME=sAMAccountName
LDAP_REQUIRED_GROUP=
LDAP_SYNC_USER_FILTER=(objectClass=person)

[extra]
KEEP=1
"""


def valid_payload(**overrides):
    data = {}
    for section in config_store.SECTIONS:
        for field in section["fields"]:
            key = field["key"]
            if field["kind"] == "bool":
                continue
            data[key] = "" if field["kind"] == "secret" else field["default"]
    data.update(overrides)
    return data


@pytest.fixture
def config_env(app, tmp_path):
    path = tmp_path / "config.ini"
    path.write_text(SAMPLE_INI, encoding="utf-8")
    app.config["CONFIG_FILE"] = str(path)
    return path


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _users(db_session):
    create_user("admin", password="x", is_staff=True)
    create_user("member", password="x")


def test_access_requires_login_and_staff(db_session, client, config_env):
    _users(db_session)
    resp = client.get("/manage/config/")
    assert resp.status_code == 302
    assert "/login/" in resp.headers["Location"]
    _login(client, "member")
    assert client.get("/manage/config/").status_code == 403
    assert client.post("/manage/config/", data=valid_payload()).status_code == 403


def test_get_renders_all_options_without_exposing_secrets(db_session, client, config_env, app):
    _users(db_session)
    _login(client, "admin")
    with app.app_context():
        resp = client.get("/manage/config/")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    for section in config_store.SECTIONS:
        assert section["label"] in html
        for field in section["fields"]:
            assert field["key"] in html
            assert field["label"] in html
    assert "smtp.example.com" in html
    assert "http://localhost:8000" in html
    for secret in ("old-secret", "old-password", "old-ldap-password"):
        assert secret not in html
    assert "已设置，留空保持不变" in html
    assert "重启服务" in html


def test_save_updates_file_and_keeps_secrets_when_blank(db_session, client, config_env, app):
    _users(db_session)
    _login(client, "admin")
    payload = valid_payload(
        DEBUG="on",
        EMAIL_ENABLED="on",
        EMAIL_HOST="smtp.corp.example",
        EMAIL_PORT="587",
        EMAIL_USE_TLS="on",
        ATTACHMENT_MAX_MB="50",
        IMAGE_MAX_MB="8",
        ALLOWED_HOSTS=" example.com , 10.0.0.1 ",
        SITE_URL="https://special.example.com",
    )
    resp = client.post("/manage/config/", data=payload)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/manage/config/"
    with app.app_context():
        values = config_store.read_values()
    assert values["django"]["DEBUG"] == "true"
    assert values["django"]["ATTACHMENT_MAX_MB"] == "50"
    assert values["django"]["IMAGE_MAX_MB"] == "8"
    assert values["django"]["ALLOWED_HOSTS"] == "example.com,10.0.0.1"
    assert values["django"]["SITE_URL"] == "https://special.example.com"
    assert values["django"]["SECRET_KEY"] == "old-secret"
    assert values["email"]["EMAIL_ENABLED"] == "true"
    assert values["email"]["EMAIL_HOST"] == "smtp.corp.example"
    assert values["email"]["EMAIL_PORT"] == "587"
    assert values["email"]["EMAIL_HOST_PASSWORD"] == "old-password"
    assert values["email"]["EMAIL_USE_SSL"] == "false"
    assert values["ldap"]["LDAP_BIND_PASSWORD"] == "old-ldap-password"
    assert values["ldap"]["LDAP_USER_SEARCH_FILTER"] == "(sAMAccountName=%(user)s)"

    text = config_env.read_text(encoding="utf-8")
    assert "ATTACHMENT_MAX_MB=50" in text
    assert "[extra]" in text
    assert "KEEP=1" in text

    resp = client.get("/manage/config/")
    assert "配置已保存到 config.ini，重启服务后生效。" in resp.get_data(as_text=True)


def test_secret_can_be_replaced_and_cleared(db_session, client, config_env, app):
    _users(db_session)
    _login(client, "admin")
    payload = valid_payload(
        EMAIL_HOST_PASSWORD="new-password",
        clear_LDAP_BIND_PASSWORD="on",
    )
    resp = client.post("/manage/config/", data=payload)
    assert resp.status_code == 302
    with app.app_context():
        values = config_store.read_values()
    assert values["email"]["EMAIL_HOST_PASSWORD"] == "new-password"
    assert values["ldap"]["LDAP_BIND_PASSWORD"] == ""
    assert values["django"]["SECRET_KEY"] == "old-secret"


def test_invalid_values_keep_file_unchanged(db_session, client, config_env):
    _users(db_session)
    _login(client, "admin")
    before = config_env.read_text(encoding="utf-8")
    payload = valid_payload(ATTACHMENT_MAX_MB="abc", EMAIL_PORT="70000")
    resp = client.post("/manage/config/", data=payload)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "请输入整数" in html
    assert "不能大于 65535" in html
    assert config_env.read_text(encoding="utf-8") == before


def test_tls_and_ssl_conflict(db_session, client, config_env):
    _users(db_session)
    _login(client, "admin")
    resp = client.post(
        "/manage/config/", data=valid_payload(EMAIL_USE_TLS="on", EMAIL_USE_SSL="on")
    )
    assert resp.status_code == 200
    assert "不能与「使用 TLS」同时开启" in resp.get_data(as_text=True)


def test_site_url_must_be_http(db_session, client, config_env):
    _users(db_session)
    _login(client, "admin")
    resp = client.post("/manage/config/", data=valid_payload(SITE_URL="localhost:8000"))
    assert resp.status_code == 200
    assert "站点地址需以 http:// 或 https:// 开头" in resp.get_data(as_text=True)

    resp = client.post("/manage/config/", data=valid_payload(SITE_URL=""))
    assert resp.status_code == 200
    assert "请输入站点地址" in resp.get_data(as_text=True)


def test_ldap_enable_requires_dependency(db_session, client, config_env, app):
    _users(db_session)
    _login(client, "admin")
    with mock.patch("flask_app.forms.config_forms.find_spec", return_value=None):
        resp = client.post("/manage/config/", data=valid_payload(LDAP_ENABLED="on"))
    assert resp.status_code == 200
    assert "当前环境未安装 LDAP 依赖" in resp.get_data(as_text=True)
    with app.app_context():
        assert config_store.read_values()["ldap"]["LDAP_ENABLED"] == "false"


def test_missing_file_uses_defaults_and_save_creates_file(db_session, client, config_env, app):
    config_env.unlink()
    with app.app_context():
        values = config_store.read_values()
        assert values["django"]["SITE_URL"] == "http://localhost:8000"
        assert values["django"]["IMAGE_MAX_MB"] == "5"
        assert values["email"]["EMAIL_BACKEND"] == "django.core.mail.backends.smtp.EmailBackend"

    _users(db_session)
    _login(client, "admin")
    resp = client.post("/manage/config/", data=valid_payload())
    assert resp.status_code == 302
    assert config_env.exists()
    text = config_env.read_text(encoding="utf-8")
    for section in config_store.SECTIONS:
        assert f"[{section['key']}]" in text
        for field in section["fields"]:
            assert f"{field['key']}=" in text


def test_nav_links_to_config_page_for_staff(db_session, client, config_env):
    _users(db_session)
    _login(client, "admin")
    resp = client.get("/manage/users/")
    html = resp.get_data(as_text=True)
    assert "/manage/config/" in html
    assert "配置管理" in html
