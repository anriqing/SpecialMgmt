from datetime import date, timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.notifications import send_reminders
from initiatives.services.tasks import update_task

TODAY = date(2026, 12, 27)


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   REMINDER_DAYS_BEFORE=3, SITE_URL="http://sm.internal:8000")
class ReminderTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="x", email="owner@example.com")
        self.owner2 = User.objects.create_user(username="owner2", password="x", email="owner2@example.com")
        self.assignee = User.objects.create_user(username="dev", password="x", email="dev@example.com")
        self.init = Initiative.objects.create(name="专项A", created_by=self.owner)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.owner2, role=Role.OWNER)
        mail.outbox.clear()

    def _task(self, title, due, assignee=None, status=TaskStatus.IN_PROGRESS):
        return Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title=title, due_date=due,
                                   assignee=assignee, status=status, progress=0, created_by=self.owner)

    def test_assigned_overdue_and_upcoming_go_to_assignee_only(self):
        self._task("已逾期", TODAY - timedelta(days=1), self.assignee)
        self._task("即将到期", TODAY + timedelta(days=3), self.assignee)
        self._task("窗口外", TODAY + timedelta(days=4), self.assignee)
        self.assertEqual(send_reminders(today=TODAY), 2)
        self.assertEqual([m.to for m in mail.outbox], [["dev@example.com"], ["dev@example.com"]])
        subjects = " ".join(m.subject for m in mail.outbox)
        self.assertIn("已逾期", subjects)
        self.assertIn("即将到期", subjects)

    def test_reminder_email_has_styled_html_alternative_with_status(self):
        self._task("逾期的任务", TODAY - timedelta(days=1), self.assignee)
        self.assertEqual(send_reminders(today=TODAY), 1)
        msg = mail.outbox[0]
        html_parts = [content for content, mimetype in msg.alternatives if mimetype == "text/html"]
        self.assertEqual(len(html_parts), 1)
        self.assertIn("已逾期", html_parts[0])
        self.assertIn("#F5F8F9", html_parts[0])

    def test_unassigned_upcoming_and_overdue_go_to_all_owners(self):
        self._task("无主临期", TODAY + timedelta(days=1))
        self._task("无主逾期", TODAY - timedelta(days=2))
        self.assertEqual(send_reminders(today=TODAY), 4)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox),
                         sorted(["owner@example.com", "owner2@example.com"] * 2))

    def test_excluded_states_and_archived_initiative(self):
        self._task("已完成", TODAY - timedelta(days=1), self.assignee, TaskStatus.DONE)
        self._task("已取消", TODAY - timedelta(days=1), self.assignee, TaskStatus.CANCELLED)
        self._task("无截止", None, self.assignee)
        archived = Initiative.objects.create(name="归档专项", created_by=self.owner, is_archived=True)
        Membership.objects.create(initiative=archived, user=self.owner, role=Role.OWNER)
        Task.objects.create(initiative=archived, kind=TaskKind.OTHER, title="归档任务", due_date=TODAY,
                            assignee=self.assignee, created_by=self.owner)
        self.assertEqual(send_reminders(today=TODAY), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_each_owner_gets_unassigned_task_once_even_if_also_assignee_elsewhere(self):
        self._task("无主任务", TODAY, None)
        self._task("负责人是 owner 的任务", TODAY, self.owner)
        send_reminders(today=TODAY)
        owner_mails = [m for m in mail.outbox if m.to == ["owner@example.com"]]
        self.assertEqual(len(owner_mails), 2)  # 两个不同任务各 1 封
        self.assertEqual(len([m for m in owner_mails if "无主任务" in m.subject]), 1)
        self.assertEqual(len([m for m in mail.outbox if m.to == ["owner2@example.com"]]), 1)

    def test_email_disabled_returns_zero(self):
        self._task("临期", TODAY, self.assignee)
        with override_settings(EMAIL_ENABLED=False):
            self.assertEqual(send_reminders(today=TODAY), 0)
        self.assertEqual(len(mail.outbox), 0)


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ReminderCommandTests(TestCase):
    def test_command_output_enabled(self):
        out = StringIO()
        call_command("send_reminders", stdout=out)
        self.assertIn("已发送 0 封提醒邮件。", out.getvalue())

    @override_settings(EMAIL_ENABLED=False)
    def test_command_output_disabled(self):
        out = StringIO()
        call_command("send_reminders", stdout=out)
        self.assertIn("EMAIL_ENABLED=false，跳过提醒发送。", out.getvalue())
