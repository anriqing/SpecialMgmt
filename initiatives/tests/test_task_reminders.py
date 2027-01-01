from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from initiatives.models import Membership, Role, TaskKind, TaskReminder
from initiatives.services.initiatives import create_initiative
from initiatives.services.reminders import (
    add_reminder,
    delete_reminder,
    reminder_context,
)
from initiatives.services.tasks import create_task


class TaskReminderServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = create_initiative(actor=self.admin, name="提醒专项", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.due = timezone.localdate() + timedelta(days=10)
        self.task = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="提醒测试任务",
            assignee=self.member,
            due_date=self.due,
        )

    def test_add_relative_and_absolute_reminders_and_permissions(self):
        relative = add_reminder(task=self.task, actor=self.owner, offset_minutes=1440)
        self.assertEqual((relative.offset_minutes, relative.remind_at), (1440, None))
        absolute_time = timezone.now() + timedelta(days=2)
        absolute = add_reminder(task=self.task, actor=self.owner, remind_at=absolute_time)
        self.assertIsNone(absolute.offset_minutes)
        self.assertIsNotNone(absolute.remind_at)

        with self.assertRaises(PermissionDenied):
            add_reminder(task=self.task, actor=self.member, offset_minutes=120)
        with self.assertRaises(PermissionDenied):
            delete_reminder(reminder=relative, actor=self.member)
        delete_reminder(reminder=relative, actor=self.owner)
        self.assertFalse(TaskReminder.objects.filter(pk=relative.pk).exists())

    def test_validation_past_duplicate_and_missing_due_date(self):
        with self.assertRaises(ValidationError):
            add_reminder(task=self.task, actor=self.owner, offset_minutes=20 * 24 * 60)
        with self.assertRaises(ValidationError):
            add_reminder(
                task=self.task,
                actor=self.owner,
                remind_at=timezone.now() - timedelta(hours=1),
            )
        add_reminder(task=self.task, actor=self.owner, offset_minutes=1440)
        with self.assertRaises(ValidationError):
            add_reminder(task=self.task, actor=self.owner, offset_minutes=1440)

        no_due = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="无截止")
        with self.assertRaises(ValidationError):
            add_reminder(task=no_due, actor=self.owner, offset_minutes=1440)
        context = reminder_context(no_due, self.owner)
        self.assertEqual(context["reminder_items"], [])
        self.assertEqual(context["reminder_presets"], [])

    def test_reminder_context_shows_default_then_custom_items_and_presets(self):
        context = reminder_context(self.task, self.owner)
        self.assertTrue(context["can_manage_reminders"])
        self.assertEqual(len(context["reminder_items"]), 1)
        self.assertTrue(context["reminder_items"][0]["is_default"])
        self.assertIn("默认", context["reminder_items"][0]["label"])
        self.assertTrue({preset["key"] for preset in context["reminder_presets"]} >= {"3d", "1d", "2h", "due"})

        reminder = add_reminder(task=self.task, actor=self.owner, offset_minutes=1440)
        items = reminder_context(self.task, self.owner)["reminder_items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["reminder"].pk, reminder.pk)
        self.assertFalse(items[0]["is_default"])

        member_context = reminder_context(self.task, self.member)
        self.assertFalse(member_context["can_manage_reminders"])


class TaskReminderViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="提醒视图专项", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.due = timezone.localdate() + timedelta(days=10)
        self.task = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="视图提醒任务",
            assignee=self.member,
            due_date=self.due,
        )
        self.detail_url = reverse("task_detail", args=[self.task.pk])
        self.add_url = reverse("task_reminder_add", args=[self.task.pk])

    def test_task_detail_shows_default_reminder_and_owner_can_add_preset(self):
        self.client.force_login(self.owner)
        resp = self.client.get(self.detail_url)
        self.assertContains(resp, "任务提醒")
        self.assertContains(resp, "data-reminder-panel")
        self.assertContains(resp, "（默认）")
        self.assertContains(resp, "reminder-preset")

        resp = self.client.post(self.add_url, {"preset": "1d", "next": self.detail_url})
        self.assertRedirects(resp, self.detail_url)
        reminder = TaskReminder.objects.get(task=self.task)
        self.assertEqual(reminder.offset_minutes, 1440)
        self.assertEqual(reminder.created_by, self.owner)

    def test_ajax_add_and_delete_reminder_return_updated_panel(self):
        self.client.force_login(self.owner)
        future = timezone.localtime(timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        resp = self.client.post(
            self.add_url,
            {"remind_at": future, "next": self.detail_url},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["ok"])
        self.assertIn("指定时间", payload["html"])
        self.assertIn("提醒已添加", payload["message"])
        reminder = TaskReminder.objects.get(task=self.task)

        delete_url = reverse("task_reminder_delete", args=[self.task.pk, reminder.pk])
        resp = self.client.post(
            delete_url,
            {"next": self.detail_url},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["html"].count('class="reminder-item"'), 1)
        self.assertIn("截止前 3 天（默认）", payload["html"])
        self.assertFalse(TaskReminder.objects.filter(pk=reminder.pk).exists())

    def test_member_can_view_but_cannot_manage_and_invalid_ajax_returns_error(self):
        self.client.force_login(self.member)
        resp = self.client.get(self.detail_url)
        self.assertContains(resp, "任务提醒")
        self.assertNotContains(resp, "data-reminder-form")
        self.assertEqual(self.client.post(self.add_url, {"preset": "1d"}).status_code, 403)

        self.client.force_login(self.owner)
        resp = self.client.post(
            self.add_url,
            {"remind_at": "2020-01-01T10:00", "next": self.detail_url},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()["ok"])
        self.assertIn("提醒时间已过", resp.json()["error"])

        resp = self.client.post(
            self.add_url,
            {"preset": "bogus", "next": self.detail_url},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)

    def test_drawer_info_tab_contains_reminder_panel(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse("task_drawer", args=[self.task.pk]))
        self.assertContains(resp, "data-reminder-panel")
        self.assertContains(resp, "默认")
        self.assertEqual(resp.context["can_manage_reminders"], True)
