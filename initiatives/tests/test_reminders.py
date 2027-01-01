from datetime import date, datetime, time, timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from initiatives.models import Initiative, Membership, Role, Task, TaskKind, TaskReminder, TaskStatus
from initiatives.services.notifications import send_reminders
from initiatives.services.reminders import default_reminder_time, task_deadline
from initiatives.services.tasks import update_task

TODAY = date(2026, 12, 27)


def at(day, hour=10, minute=0):
    return timezone.make_aware(
        datetime.combine(day, time(hour, minute)),
        timezone.get_current_timezone(),
    )


@override_settings(
    EMAIL_ENABLED=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    REMINDER_DAYS_BEFORE=3,
    SITE_URL="http://sm.internal:8000",
)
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
        return Task.objects.create(
            initiative=self.init,
            kind=TaskKind.OTHER,
            title=title,
            due_date=due,
            assignee=assignee,
            status=status,
            progress=0,
            created_by=self.owner,
        )

    def test_default_reminder_sends_once_at_three_days_before_deadline(self):
        task = self._task("默认提醒任务", TODAY + timedelta(days=3), self.assignee)
        scheduled = default_reminder_time(task)
        self.assertEqual(scheduled, at(TODAY, 18, 0))
        self.assertEqual(send_reminders(now=at(TODAY, 17, 0)), 0)
        self.assertEqual(len(mail.outbox), 0)

        self.assertEqual(send_reminders(now=at(TODAY, 18, 5)), 1)
        self.assertEqual([m.to for m in mail.outbox], [["dev@example.com"]])
        self.assertIn("截止前 3 天", mail.outbox[0].subject)
        reminder = TaskReminder.objects.get(task=task)
        self.assertEqual(reminder.offset_minutes, 3 * 24 * 60)
        self.assertIsNotNone(reminder.sent_at)

        self.assertEqual(send_reminders(now=at(TODAY, 19, 0)), 0)
        self.assertEqual(len(mail.outbox), 1)

    def test_task_outside_default_window_does_not_send(self):
        self._task("窗口外任务", TODAY + timedelta(days=4), self.assignee)
        self.assertEqual(send_reminders(now=at(TODAY, 19, 0)), 0)

    def test_multiple_relative_and_absolute_reminders_fire_once(self):
        task = self._task("多提醒任务", TODAY + timedelta(days=10), self.assignee)
        TaskReminder.objects.create(task=task, offset_minutes=5 * 24 * 60)
        TaskReminder.objects.create(task=task, offset_minutes=24 * 60)
        TaskReminder.objects.create(task=task, remind_at=at(TODAY + timedelta(days=6), 9, 0))

        self.assertEqual(send_reminders(now=at(TODAY + timedelta(days=5), 18, 5)), 1)
        self.assertIn("截止前 5 天", mail.outbox[0].subject)

        self.assertEqual(send_reminders(now=at(TODAY + timedelta(days=6), 9, 5)), 1)
        self.assertIn("指定时间", mail.outbox[1].subject)

        self.assertEqual(send_reminders(now=at(TODAY + timedelta(days=9), 18, 5)), 1)
        self.assertIn("截止前 1 天", mail.outbox[2].subject)

        self.assertEqual(send_reminders(now=at(TODAY + timedelta(days=9), 19, 0)), 0)
        self.assertEqual(TaskReminder.objects.filter(task=task, sent_at__isnull=False).count(), 3)

    def test_absolute_reminder_can_fire_without_due_date(self):
        task = self._task("无截止日期任务", None, self.assignee)
        TaskReminder.objects.create(task=task, remind_at=at(TODAY, 9, 0))
        self.assertEqual(send_reminders(now=at(TODAY, 9, 5)), 1)
        self.assertEqual(mail.outbox[0].to, ["dev@example.com"])

    def test_overdue_daily_reminder_is_not_duplicated_and_repeats_next_day(self):
        task = self._task("逾期的任务", TODAY - timedelta(days=1), self.assignee)
        TaskReminder.objects.create(task=task, offset_minutes=24 * 60)
        self.assertEqual(send_reminders(now=at(TODAY, 10, 0)), 1)
        self.assertEqual(mail.outbox[0].to, ["dev@example.com"])
        self.assertIn("已逾期", mail.outbox[0].subject)
        task.refresh_from_db()
        self.assertEqual(task.overdue_reminded_on, TODAY)
        self.assertFalse(TaskReminder.objects.filter(task=task, sent_at__isnull=False).exists())

        self.assertEqual(send_reminders(now=at(TODAY, 11, 0)), 0)
        self.assertEqual(len(mail.outbox), 1)

        self.assertEqual(send_reminders(now=at(TODAY + timedelta(days=1), 10, 0)), 1)
        self.assertEqual(len(mail.outbox), 2)

    def test_reminder_email_has_styled_html_alternative_with_status(self):
        self._task("逾期的任务", TODAY - timedelta(days=1), self.assignee)
        self.assertEqual(send_reminders(now=at(TODAY, 10, 0)), 1)
        msg = mail.outbox[0]
        html_parts = [content for content, mimetype in msg.alternatives if mimetype == "text/html"]
        self.assertEqual(len(html_parts), 1)
        self.assertIn("已逾期", html_parts[0])
        self.assertIn("#eef1f5", html_parts[0])

    def test_unassigned_default_reminder_goes_to_all_owners_once(self):
        self._task("无主任务", TODAY + timedelta(days=3), None)
        self.assertEqual(send_reminders(now=at(TODAY, 18, 5)), 2)
        self.assertEqual(
            sorted(m.to[0] for m in mail.outbox),
            ["owner2@example.com", "owner@example.com"],
        )
        self.assertEqual(send_reminders(now=at(TODAY, 18, 10)), 0)

    def test_unassigned_overdue_goes_to_owners_and_dedupes_per_run(self):
        self._task("无主逾期", TODAY - timedelta(days=2))
        self._task("无主任务", TODAY + timedelta(days=3))
        # 逾期任务走逾期每日提醒，未逾期任务走默认提醒
        self.assertEqual(send_reminders(now=at(TODAY, 18, 5)), 4)
        self.assertEqual(
            sorted(m.to[0] for m in mail.outbox),
            sorted(["owner@example.com", "owner2@example.com"] * 2),
        )

    def test_excluded_states_and_archived_initiative(self):
        self._task("已完成", TODAY - timedelta(days=1), self.assignee, TaskStatus.DONE)
        self._task("已取消", TODAY - timedelta(days=1), self.assignee, TaskStatus.CANCELLED)
        self._task("无截止", None, self.assignee)
        archived = Initiative.objects.create(name="归档专项", created_by=self.owner, is_archived=True)
        Membership.objects.create(initiative=archived, user=self.owner, role=Role.OWNER)
        Task.objects.create(
            initiative=archived,
            kind=TaskKind.OTHER,
            title="归档任务",
            due_date=TODAY - timedelta(days=1),
            assignee=self.assignee,
            created_by=self.owner,
        )
        self.assertEqual(send_reminders(now=at(TODAY, 18, 5)), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_email_disabled_returns_zero(self):
        self._task("临期", TODAY + timedelta(days=3), self.assignee)
        with override_settings(EMAIL_ENABLED=False):
            self.assertEqual(send_reminders(now=at(TODAY, 18, 5)), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_due_date_change_reschedules_relative_reminders(self):
        task = self._task("改期任务", TODAY + timedelta(days=3), self.assignee)
        self.assertEqual(send_reminders(now=at(TODAY, 18, 5)), 1)
        update_task(task=task, actor=self.owner, due_date=TODAY + timedelta(days=5))
        reminder = TaskReminder.objects.get(task=task)
        self.assertIsNone(reminder.sent_at)
        mail.outbox.clear()
        self.assertEqual(send_reminders(now=at(TODAY + timedelta(days=2), 18, 5)), 1)
        self.assertEqual(mail.outbox[0].to, ["dev@example.com"])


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
