from io import StringIO
from unittest import mock

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts import backends
from accounts.ldap_sync import add_ldap_user, sync_ldap_users
from accounts.models import User
from accounts.signals import populate_user_handler


class LdapGuardTests(TestCase):
    def test_local_account_collision_blocked(self):
        User.objects.create_user(username="admin", password="x")
        self.assertTrue(backends.ldap_login_blocked("admin"))
        self.assertFalse(backends.ldap_login_blocked("nobody"))
        self.assertFalse(backends.ldap_login_blocked(None))

    def test_ldap_account_is_not_a_collision(self):
        User.objects.create_user(username="ldapuser", is_ldap=True)
        self.assertFalse(backends.ldap_login_blocked("ldapuser"))

    def test_collision_backend_refuses_without_calling_ldap(self):
        if backends.LDAPBackend is None:
            self.skipTest("django-auth-ldap 未安装（Windows 开发环境正常）")
        User.objects.create_user(username="admin", password="x")
        backend = backends.CollisionSafeLDAPBackend()
        with mock.patch.object(backends.LDAPBackend, "authenticate") as m:
            self.assertIsNone(backend.authenticate(None, username="admin", password="pw"))
            m.assert_not_called()


class PopulateUserSignalTests(TestCase):
    def test_handler_marks_ldap_and_unusable_password(self):
        user = User(username="fresh")
        populate_user_handler(sender=None, user=user, ldap_user=None)
        user.refresh_from_db()
        self.assertTrue(user.is_ldap)
        self.assertFalse(user.has_usable_password())


ATTRS = {
    "sAMAccountName": [b"alice"],
    "displayName": [b"Alice Zhang"],
    "mail": [b"alice@example.com"],
    "extensionAttribute1": ["张三".encode()],
    "physicalDeliveryOfficeName": ["研发部".encode()],
}


class LdapSyncTests(TestCase):
    def _entries(self):
        return [
            ("cn=Alice,dc=x", dict(ATTRS)),
            ("cn=admin,dc=x", {"sAMAccountName": [b"admin"], "displayName": [b"Admin LDAP"], "mail": [b"admin@example.com"]}),
        ]

    def test_sync_creates_updates_and_reports_conflicts(self):
        local_admin = User.objects.create_user(username="admin", password="x")
        first = sync_ldap_users(searcher=self._entries)
        self.assertEqual(first, {"created": ["alice"], "updated": [], "conflicts": ["admin"]})
        alice = User.objects.get(username="alice")
        self.assertTrue(alice.is_ldap)
        self.assertEqual(
            (alice.display_name, alice.email, alice.name, alice.department),
            ("Alice Zhang", "alice@example.com", "张三", "研发部"),
        )
        self.assertFalse(alice.has_usable_password())
        local_admin.refresh_from_db()
        self.assertFalse(local_admin.is_ldap)
        self.assertTrue(local_admin.has_usable_password())

        entries = self._entries()
        entries[0][1]["displayName"] = [b"Alice Z"]
        entries[0][1]["extensionAttribute1"] = ["张三丰".encode()]
        entries[0][1]["physicalDeliveryOfficeName"] = ["平台部".encode()]
        second = sync_ldap_users(searcher=lambda: entries)
        self.assertEqual(second, {"created": [], "updated": ["alice"], "conflicts": ["admin"]})
        alice.refresh_from_db()
        self.assertEqual((alice.display_name, alice.name, alice.department), ("Alice Z", "张三丰", "平台部"))

    def test_sync_keeps_existing_fields_when_ldap_attributes_absent(self):
        user = User.objects.create_user(
            username="bob", display_name="Bob Li", email="bob@example.com",
            name="李波", department="财务部", is_ldap=True,
        )
        result = sync_ldap_users(searcher=lambda: [
            ("cn=bob,dc=x", {"sAMAccountName": [b"bob"]}),
        ])
        self.assertEqual(result, {"created": [], "updated": ["bob"], "conflicts": []})
        user.refresh_from_db()
        self.assertEqual(
            (user.display_name, user.email, user.name, user.department),
            ("Bob Li", "bob@example.com", "李波", "财务部"),
        )

    def test_command_disabled_prints_message(self):
        out = StringIO()
        call_command("sync_ldap_users", stdout=out)
        self.assertIn("LDAP 未启用", out.getvalue())

    def test_command_enabled_calls_sync(self):
        out = StringIO()
        result = {"created": ["alice"], "updated": [], "conflicts": ["admin"]}
        with override_settings(LDAP_ENABLED=True), \
                mock.patch("accounts.management.commands.sync_ldap_users.sync_ldap_users", return_value=result):
            call_command("sync_ldap_users", stdout=out)
        self.assertIn("alice", out.getvalue())
        self.assertIn("admin", out.getvalue())


class AddLdapUserTests(TestCase):
    def test_add_ldap_user_fetches_all_fields(self):
        with override_settings(LDAP_ENABLED=True):
            user, created = add_ldap_user("alice", searcher=lambda username: dict(ATTRS))
        self.assertTrue(created)
        self.assertEqual(user.username, "alice")
        self.assertTrue(user.is_ldap)
        self.assertEqual(
            (user.display_name, user.email, user.name, user.department),
            ("Alice Zhang", "alice@example.com", "张三", "研发部"),
        )
        self.assertFalse(user.has_usable_password())

    def test_add_ldap_user_updates_existing_ldap_user_and_keeps_missing_attrs(self):
        user = User.objects.create_user(
            username="alice", display_name="Old", email="old@example.com",
            name="旧名", department="旧部门", is_ldap=True,
        )
        with override_settings(LDAP_ENABLED=True):
            updated, created = add_ldap_user("alice", searcher=lambda username: {
                "sAMAccountName": [b"alice"],
                "displayName": [b"Alice Z"],
                "extensionAttribute1": ["张三".encode()],
                "physicalDeliveryOfficeName": ["研发部".encode()],
            })
        self.assertFalse(created)
        user.refresh_from_db()
        self.assertEqual(
            (user.display_name, user.email, user.name, user.department),
            ("Alice Z", "old@example.com", "张三", "研发部"),
        )

    def test_add_ldap_user_rejects_local_collision_missing_and_blank(self):
        User.objects.create_user(username="admin", password="x")
        with override_settings(LDAP_ENABLED=True):
            with self.assertRaises(ValidationError):
                add_ldap_user("admin", searcher=lambda username: {"sAMAccountName": [b"admin"]})
            with self.assertRaises(ValidationError):
                add_ldap_user("nobody", searcher=lambda username: None)
            with self.assertRaises(ValidationError):
                add_ldap_user("   ", searcher=lambda username: dict(ATTRS))

    def test_add_ldap_user_wraps_lookup_errors(self):
        def boom(username):
            raise RuntimeError("connection refused")

        with override_settings(LDAP_ENABLED=True):
            with self.assertRaises(ValidationError):
                add_ldap_user("alice", searcher=boom)

    def test_add_ldap_user_requires_ldap_enabled(self):
        with self.assertRaises(ValidationError):
            add_ldap_user("alice", searcher=lambda username: dict(ATTRS))


class UserFieldTests(TestCase):
    def test_label_prefers_name_then_display_name_then_username(self):
        self.assertEqual(
            User(username="x", display_name="Zhang San", name="张三").label, "张三"
        )
        self.assertEqual(User(username="x", display_name="显示名").label, "显示名")
        self.assertEqual(User(username="x", name="李四").label, "李四")
        self.assertEqual(User(username="x").label, "x")
