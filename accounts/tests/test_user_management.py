from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User

LDAP_ATTRS = {
    "sAMAccountName": [b"alice"],
    "displayName": [b"Alice Zhang"],
    "mail": [b"alice@example.com"],
    "extensionAttribute1": ["张三".encode()],
    "physicalDeliveryOfficeName": ["研发部".encode()],
}


class UserManagementAccessTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.member = User.objects.create_user(username="member", password="x", display_name="普通成员")

    def test_login_required_and_staff_only(self):
        url = reverse("user_list")
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp["Location"])

        self.client.force_login(self.member)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(reverse("ldap_user_add")).status_code, 405)
        self.assertEqual(self.client.post(reverse("ldap_user_add"), {"username": "alice"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("ldap_user_sync")).status_code, 403)

    def test_admin_sees_users_with_new_fields(self):
        User.objects.create_user(
            username="zhangsan", display_name="Zhang San", email="zs@example.com",
            name="张三", department="研发部", is_ldap=True,
        )
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("user_list"))
        self.assertEqual(resp.status_code, 200)
        for text in ("用户管理", "姓名", "部门", "DisplayName", "电子邮件", "zhangsan", "张三", "研发部", "Zhang San"):
            self.assertContains(resp, text)

    def test_user_list_auto_filters_by_keyword_type_status_and_role(self):
        User.objects.create_user(
            username="zhangsan", display_name="Zhang San", email="zs@example.com",
            name="张三", department="研发部", is_ldap=True, is_active=False,
        )
        self.client.force_login(self.admin)

        resp = self.client.get(reverse("user_list") + "?type=ldap")
        self.assertContains(resp, "zhangsan")
        self.assertNotContains(resp, "普通成员")

        resp = self.client.get(reverse("user_list") + "?status=inactive")
        self.assertContains(resp, "zhangsan")
        self.assertNotContains(resp, "普通成员")

        resp = self.client.get(reverse("user_list") + "?role=admin")
        self.assertContains(resp, "admin")
        self.assertNotContains(resp, "zhangsan")

        resp = self.client.get(reverse("user_list") + "?q=研发")
        self.assertContains(resp, "zhangsan")
        self.assertNotContains(resp, "普通成员")
        self.assertContains(resp, "data-auto-filter")
        self.assertContains(resp, "更改条件后自动筛选")

    @override_settings(LDAP_ENABLED=False)
    def test_ldap_controls_hidden_and_explained_when_disabled(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("user_list"))
        self.assertContains(resp, "LDAP_ENABLED=false")
        self.assertNotContains(resp, reverse("ldap_user_add"))


@override_settings(LDAP_ENABLED=True)
class UserManagementActionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.client.force_login(self.admin)

    def test_add_ldap_user_by_username_fetches_fields(self):
        with mock.patch("accounts.ldap_sync._ldap_search_user", return_value=dict(LDAP_ATTRS)) as lookup:
            resp = self.client.post(reverse("ldap_user_add"), {"username": "alice"}, follow=True)
        lookup.assert_called_once_with("alice")
        self.assertRedirects(resp, reverse("user_list"))
        user = User.objects.get(username="alice")
        self.assertTrue(user.is_ldap)
        self.assertEqual(
            (user.display_name, user.email, user.name, user.department),
            ("Alice Zhang", "alice@example.com", "张三", "研发部"),
        )
        self.assertContains(resp, "已添加 LDAP 用户")
        self.assertContains(resp, "张三")
        self.assertContains(resp, "研发部")

    def test_add_existing_ldap_user_updates_and_reports(self):
        User.objects.create_user(username="alice", display_name="Old", is_ldap=True, name="旧名")
        with mock.patch("accounts.ldap_sync._ldap_search_user", return_value=dict(LDAP_ATTRS)):
            resp = self.client.post(reverse("ldap_user_add"), {"username": "alice"}, follow=True)
        user = User.objects.get(username="alice")
        self.assertEqual((user.display_name, user.name), ("Alice Zhang", "张三"))
        self.assertContains(resp, "已更新 LDAP 用户")

    def test_add_ldap_user_errors_are_flashed(self):
        with mock.patch("accounts.ldap_sync._ldap_search_user", return_value=None):
            resp = self.client.post(reverse("ldap_user_add"), {"username": "nobody"}, follow=True)
        self.assertContains(resp, "LDAP 中未找到用户")

        with mock.patch("accounts.ldap_sync._ldap_search_user", return_value={"sAMAccountName": [b"admin"]}):
            resp = self.client.post(reverse("ldap_user_add"), {"username": "admin"}, follow=True)
        self.assertContains(resp, "同名本地账号已存在")

        with override_settings(LDAP_ENABLED=False):
            resp = self.client.post(reverse("ldap_user_add"), {"username": "alice"}, follow=True)
        self.assertContains(resp, "LDAP 未启用")

    def test_sync_all_ldap_users_button(self):
        result = {"created": ["alice"], "updated": [], "conflicts": ["admin"]}
        with mock.patch("accounts.views.sync_ldap_users", return_value=result):
            resp = self.client.post(reverse("ldap_user_sync"), follow=True)
        self.assertRedirects(resp, reverse("user_list"))
        self.assertContains(resp, "新增 1 人")
        self.assertContains(resp, "冲突跳过 1 人")
        self.assertContains(resp, "admin")

    def test_sync_all_when_disabled_and_on_lookup_failure(self):
        with override_settings(LDAP_ENABLED=False):
            resp = self.client.post(reverse("ldap_user_sync"), follow=True)
        self.assertContains(resp, "LDAP 未启用")

        with mock.patch("accounts.views.sync_ldap_users", side_effect=RuntimeError("down")):
            resp = self.client.post(reverse("ldap_user_sync"), follow=True)
        self.assertContains(resp, "同步 LDAP 用户失败")
