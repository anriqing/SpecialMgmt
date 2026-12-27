from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from initiatives.models import (
    Initiative, Membership, Role, Task, TaskKind, TaskStatus, attachment_upload_to,
)


class ModelTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.user = User.objects.create_user(username="u1", password="x")
        self.init = Initiative.objects.create(name="专项A", created_by=self.admin)

    def test_membership_unique_per_initiative_and_user(self):
        Membership.objects.create(initiative=self.init, user=self.user, role=Role.OWNER)
        with self.assertRaises(Exception):
            Membership.objects.create(initiative=self.init, user=self.user, role=Role.MEMBER)

    def test_task_defaults_and_overdue_flag(self):
        today = timezone.localdate()
        t = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="x", created_by=self.user,
                                due_date=today - timedelta(days=1))
        self.assertEqual(t.status, TaskStatus.NOT_STARTED)
        self.assertEqual(t.priority, "medium")
        self.assertEqual(t.progress, 0)
        self.assertTrue(t.is_overdue)
        t.status = TaskStatus.DONE
        self.assertFalse(t.is_overdue)
        t.status = TaskStatus.CANCELLED
        self.assertFalse(t.is_overdue)

    @override_settings(REMINDER_DAYS_BEFORE=3)
    def test_upcoming_window_boundaries(self):
        today = timezone.localdate()
        t = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="x", created_by=self.user, due_date=today)
        self.assertTrue(t.is_upcoming)
        self.assertFalse(t.is_overdue)  # 今天到期不算逾期
        t.due_date = today + timedelta(days=3)
        self.assertTrue(t.is_upcoming)
        t.due_date = today + timedelta(days=4)
        self.assertFalse(t.is_upcoming)
        t.due_date = None
        self.assertFalse(t.is_upcoming)

    def test_attachment_upload_path_is_randomised(self):
        path = attachment_upload_to(None, "C:\\fakepath\\会议材料.pdf")
        self.assertRegex(path, r"^attachments/\d{4}/\d{2}/[0-9a-f]{32}_会议材料\.pdf$")
        self.assertNotEqual(path, attachment_upload_to(None, "会议材料.pdf"))
