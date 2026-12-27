from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.backends import authentication_backends

User = get_user_model()


class LocalAuthTests(TestCase):
    def test_login_page_and_local_login(self):
        user = User.objects.create_user(username="alice", password="pw12345!", display_name="爱丽丝")
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        resp = self.client.post(reverse("login"), {"username": "alice", "password": "pw12345!"})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], "/")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_ldap_user_cannot_authenticate_with_local_password(self):
        User.objects.create_user(username="bob", password="pw12345!", is_ldap=True)
        self.assertIsNone(authenticate(username="bob", password="pw12345!"))

    def test_local_user_authenticates(self):
        user = User.objects.create_user(username="carol", password="pw12345!")
        self.assertEqual(authenticate(username="carol", password="pw12345!"), user)

    def test_user_label_falls_back_to_username(self):
        self.assertEqual(User(username="x", display_name="张三").label, "张三")
        self.assertEqual(User(username="x", display_name="").label, "x")

    def test_authentication_backends_toggle(self):
        self.assertEqual(authentication_backends(False), ["accounts.backends.LocalPasswordBackend"])
        self.assertEqual(
            authentication_backends(True),
            ["accounts.backends.CollisionSafeLDAPBackend", "accounts.backends.LocalPasswordBackend"],
        )

    def test_bootstrap_assets_are_vendored(self):
        css = settings.BASE_DIR / "static/vendor/bootstrap/bootstrap.min.css"
        js = settings.BASE_DIR / "static/vendor/bootstrap/bootstrap.bundle.min.js"
        self.assertGreater(css.stat().st_size, 10000)
        self.assertGreater(js.stat().st_size, 10000)
