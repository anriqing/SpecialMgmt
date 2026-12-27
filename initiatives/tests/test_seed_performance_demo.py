import shutil
import tempfile
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from accounts.models import User
from initiatives.models import (
    Attachment,
    Initiative,
    Membership,
    Role,
    Task,
    TaskKind,
    TaskStatus,
)
from initiatives.services.progress import initiative_progress


class SeedPerformanceDemoCommandTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.override = override_settings(MEDIA_ROOT=self.tmp)
        self.override.enable()
        self.addCleanup(self.override.disable)

    def _make_admin(self):
        return User.objects.create_user(username="admin", password="x", is_staff=True)

    def test_requires_existing_staff_user(self):
        with self.assertRaises(CommandError):
            call_command("seed_performance_demo", stdout=StringIO())

    def test_creates_full_example_and_is_idempotent(self):
        self._make_admin()
        out = StringIO()
        call_command("seed_performance_demo", stdout=out)
        self.assertIn("管控软件性能提升专项", out.getvalue())

        init = Initiative.objects.get(name="管控软件性能提升专项")
        self.assertFalse(init.is_archived)
        self.assertTrue(init.activities.filter(action="created").exists())

        owner_names = list(
            Membership.objects.filter(initiative=init, role=Role.OWNER)
            .values_list("user__name", flat=True)
        )
        self.assertEqual(owner_names, ["刘洋"])
        member_names = set(
            Membership.objects.filter(initiative=init, role=Role.MEMBER)
            .values_list("user__name", flat=True)
        )
        self.assertTrue({"赵敏", "孙浩", "吴静", "周凯"}.issubset(member_names))

        self.assertEqual(init.goals.count(), 4)
        self.assertEqual(init.tasks.filter(kind=TaskKind.SUBGOAL).count(), 12)
        self.assertEqual(init.tasks.filter(kind=TaskKind.LEFTOVER).count(), 7)
        self.assertEqual(init.tasks.filter(kind=TaskKind.OTHER).count(), 4)
        self.assertEqual(init.tasks.count(), 23)
        self.assertEqual(init.meetings.count(), 3)
        self.assertEqual(init.tasks.filter(status=TaskStatus.DONE).count(), 4)
        self.assertGreater(init.tasks.filter(status=TaskStatus.IN_PROGRESS).count(), 0)
        self.assertEqual(Attachment.objects.count(), 3)
        self.assertEqual(initiative_progress(init), 40)

        liuyang = User.objects.get(username="liuyang")
        self.assertEqual(
            (liuyang.display_name, liuyang.name, liuyang.department, liuyang.email),
            ("刘洋", "刘洋", "研发一部", "liuyang@example.com"),
        )
        self.assertFalse(liuyang.is_ldap)
        self.assertTrue(liuyang.check_password("Demo@2026!"))

        second = StringIO()
        call_command("seed_performance_demo", stdout=second)
        self.assertIn("已存在，跳过", second.getvalue())
        self.assertEqual(Initiative.objects.filter(name="管控软件性能提升专项").count(), 1)
        self.assertEqual(Task.objects.filter(initiative=init).count(), 23)
        self.assertEqual(Attachment.objects.count(), 3)

    def test_password_option(self):
        self._make_admin()
        call_command("seed_performance_demo", "--password", "Other@2026", stdout=StringIO())
        liuyang = User.objects.get(username="liuyang")
        self.assertTrue(liuyang.check_password("Other@2026"))
        self.assertFalse(liuyang.check_password("Demo@2026!"))

    def test_existing_users_are_not_modified(self):
        self._make_admin()
        existing = User.objects.create_user(
            username="liuyang", password="Keep@2026", display_name="原有账号", department="其他部门"
        )
        call_command("seed_performance_demo", stdout=StringIO())
        existing.refresh_from_db()
        self.assertEqual((existing.display_name, existing.department), ("原有账号", "其他部门"))
        self.assertTrue(existing.check_password("Keep@2026"))
        init = Initiative.objects.get(name="管控软件性能提升专项")
        self.assertTrue(Membership.objects.filter(initiative=init, user=existing, role=Role.OWNER).exists())
