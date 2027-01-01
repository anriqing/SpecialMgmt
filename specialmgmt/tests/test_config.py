import tempfile
from pathlib import Path
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from specialmgmt import config_store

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
            if field["kind"] == "secret":
                data[key] = ""
            else:
                data[key] = field["default"]
    data.update(overrides)
    return data


class ConfigPageTests(TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.config_file = Path(self.tmp_dir.name) / "config.ini"
        self.config_file.write_text(SAMPLE_INI, encoding="utf-8")
        self.override = override_settings(CONFIG_FILE=self.config_file)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.member = User.objects.create_user(username="member", password="x")
        self.url = reverse("config_edit")

    def test_access_requires_login_and_staff(self):
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp["Location"])

        self.client.force_login(self.member)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, valid_payload()).status_code, 403)

    def test_get_renders_all_options_without_exposing_secrets(self):
        self.client.force_login(self.admin)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        for section in config_store.SECTIONS:
            self.assertContains(resp, section["label"])
            for field in section["fields"]:
                self.assertContains(resp, field["key"])
                self.assertContains(resp, field["label"])
        self.assertContains(resp, "smtp.example.com")
        self.assertContains(resp, "http://localhost:8000")
        for secret in ("old-secret", "old-password", "old-ldap-password"):
            self.assertNotContains(resp, secret)
        self.assertContains(resp, "已设置，留空保持不变")
        self.assertContains(resp, "重启服务")

    def test_save_updates_file_and_keeps_secrets_when_blank(self):
        self.client.force_login(self.admin)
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
        resp = self.client.post(self.url, payload)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], self.url)

        values = config_store.read_values()
        self.assertEqual(values["django"]["DEBUG"], "true")
        self.assertEqual(values["django"]["ATTACHMENT_MAX_MB"], "50")
        self.assertEqual(values["django"]["IMAGE_MAX_MB"], "8")
        self.assertEqual(values["django"]["ALLOWED_HOSTS"], "example.com,10.0.0.1")
        self.assertEqual(values["django"]["SITE_URL"], "https://special.example.com")
        self.assertEqual(values["django"]["SECRET_KEY"], "old-secret")
        self.assertEqual(values["email"]["EMAIL_ENABLED"], "true")
        self.assertEqual(values["email"]["EMAIL_HOST"], "smtp.corp.example")
        self.assertEqual(values["email"]["EMAIL_PORT"], "587")
        self.assertEqual(values["email"]["EMAIL_HOST_PASSWORD"], "old-password")
        self.assertEqual(values["email"]["EMAIL_USE_SSL"], "false")
        self.assertEqual(values["ldap"]["LDAP_BIND_PASSWORD"], "old-ldap-password")
        self.assertEqual(values["ldap"]["LDAP_USER_SEARCH_FILTER"], "(sAMAccountName=%(user)s)")

        text = self.config_file.read_text(encoding="utf-8")
        self.assertIn("ATTACHMENT_MAX_MB=50", text)
        self.assertIn("[extra]", text)
        self.assertIn("KEEP=1", text)

        resp = self.client.get(self.url)
        self.assertContains(resp, "配置已保存到 config.ini，重启服务后生效。")

    def test_secret_can_be_replaced_and_cleared(self):
        self.client.force_login(self.admin)
        payload = valid_payload(
            EMAIL_HOST_PASSWORD="new-password",
            clear_LDAP_BIND_PASSWORD="on",
        )
        resp = self.client.post(self.url, payload)
        self.assertEqual(resp.status_code, 302)
        values = config_store.read_values()
        self.assertEqual(values["email"]["EMAIL_HOST_PASSWORD"], "new-password")
        self.assertEqual(values["ldap"]["LDAP_BIND_PASSWORD"], "")
        self.assertEqual(values["django"]["SECRET_KEY"], "old-secret")

    def test_invalid_values_keep_file_unchanged(self):
        self.client.force_login(self.admin)
        before = self.config_file.read_text(encoding="utf-8")
        payload = valid_payload(ATTACHMENT_MAX_MB="abc", EMAIL_PORT="70000")
        resp = self.client.post(self.url, payload)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "请输入整数")
        self.assertContains(resp, "不能大于 65535")
        self.assertEqual(self.config_file.read_text(encoding="utf-8"), before)

    def test_tls_and_ssl_conflict(self):
        self.client.force_login(self.admin)
        payload = valid_payload(EMAIL_USE_TLS="on", EMAIL_USE_SSL="on")
        resp = self.client.post(self.url, payload)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "不能与「使用 TLS」同时开启")

    def test_site_url_must_be_http(self):
        self.client.force_login(self.admin)
        resp = self.client.post(self.url, valid_payload(SITE_URL="localhost:8000"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "站点地址需以 http:// 或 https:// 开头")

        resp = self.client.post(self.url, valid_payload(SITE_URL=""))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "请输入站点地址")

    def test_ldap_enable_requires_dependency(self):
        self.client.force_login(self.admin)
        with mock.patch("specialmgmt.config_forms.find_spec", return_value=None):
            resp = self.client.post(self.url, valid_payload(LDAP_ENABLED="on"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "当前环境未安装 LDAP 依赖")
        self.assertEqual(config_store.read_values()["ldap"]["LDAP_ENABLED"], "false")

    def test_missing_file_uses_defaults_and_save_creates_file(self):
        self.config_file.unlink()
        values = config_store.read_values()
        self.assertEqual(values["django"]["SITE_URL"], "http://localhost:8000")
        self.assertEqual(values["django"]["IMAGE_MAX_MB"], "5")
        self.assertEqual(values["email"]["EMAIL_BACKEND"], "django.core.mail.backends.smtp.EmailBackend")

        self.client.force_login(self.admin)
        resp = self.client.post(self.url, valid_payload())
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(self.config_file.exists())
        text = self.config_file.read_text(encoding="utf-8")
        for section in config_store.SECTIONS:
            self.assertIn(f"[{section['key']}]", text)
            for field in section["fields"]:
                self.assertIn(f"{field['key']}=", text)

    def test_nav_links_to_config_page_for_staff(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("user_list"))
        self.assertContains(resp, self.url)
        self.assertContains(resp, "配置管理")
