from io import StringIO
from unittest import mock, skipUnless

from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts import backends
from accounts.models import User
from accounts.ldap_sync import sync_ldap_users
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


class LdapSyncTests(TestCase):
    def _entries(self):
        return [
            ("cn=Alice,dc=x", {"sAMAccountName": [b"alice"], "displayName": [b"Alice Zhang"], "mail": [b"alice@example.com"]}),
            ("cn=admin,dc=x", {"sAMAccountName": [b"admin"], "displayName": [b"Admin LDAP"], "mail": [b"admin@example.com"]}),
        ]

    def test_sync_creates_updates_and_reports_conflicts(self):
        local_admin = User.objects.create_user(username="admin", password="x")
        first = sync_ldap_users(searcher=self._entries)
        self.assertEqual(first, {"created": ["alice"], "updated": [], "conflicts": ["admin"]})
        alice = User.objects.get(username="alice")
        self.assertTrue(alice.is_ldap)
        self.assertEqual((alice.display_name, alice.email), ("Alice Zhang", "alice@example.com"))
        self.assertFalse(alice.has_usable_password())
        local_admin.refresh_from_db()
        self.assertFalse(local_admin.is_ldap)
        self.assertTrue(local_admin.has_usable_password())

        entries = self._entries()
        entries[0][1]["displayName"] = [b"Alice Z"]
        second = sync_ldap_users(searcher=lambda: entries)
        self.assertEqual(second, {"created": [], "updated": ["alice"], "conflicts": ["admin"]})
        self.assertEqual(User.objects.get(username="alice").display_name, "Alice Z")

    def test_sync_keeps_existing_fields_when_ldap_attributes_absent(self):
        user = User.objects.create_user(
            username="bob", display_name="Bob Li", email="bob@example.com", is_ldap=True
        )
        result = sync_ldap_users(searcher=lambda: [
            ("cn=bob,dc=x", {"sAMAccountName": [b"bob"]}),
        ])
        self.assertEqual(result, {"created": [], "updated": ["bob"], "conflicts": []})
        user.refresh_from_db()
        self.assertEqual((user.display_name, user.email), ("Bob Li", "bob@example.com"))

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
