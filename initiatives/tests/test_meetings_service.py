from datetime import date, datetime
from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role, TaskKind, TaskStatus
from initiatives.services.meetings import save_meeting
from initiatives.services.tasks import create_task, update_task, update_task_progress


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class SaveMeetingTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x", email="m@example.com")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        mail.outbox.clear()

    def _fields(self, **over):
        base = {"title": "启动会", "held_at": timezone.make_aware(datetime(2026, 12, 1, 9, 30)),
                "location": "3楼会议室", "host": self.owner, "attendees": [self.owner, self.member],
                "other_attendees": "外部顾问", "content": "纪要正文", "conclusions": "结论：按期推进"}
        base.update(over)
        return base

    def _row(self, **over):
        row = {"id": None, "title": "补充方案", "description": "", "assignee_id": self.member.pk, "due_date": date(2027, 1, 10)}
        row.update(over)
        return row

    def test_create_meeting_with_leftovers_creates_tasks_and_emails_assignee(self):
        m = save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(), leftovers=[self._row()])
        self.assertEqual(m.attendees.count(), 2)
        t = m.leftover_tasks.get()
        self.assertEqual((t.kind, t.assignee_id, t.due_date, t.initiative_id),
                         (TaskKind.LEFTOVER, self.member.pk, date(2027, 1, 10), self.init.pk))
        self.assertEqual([x.to for x in mail.outbox], [["m@example.com"]])
        self.assertTrue(ActivityLog.objects.filter(entity_type="meeting", entity_id=m.pk, action="meeting_created").exists())

    def test_edit_updates_leftover_without_resetting_status_progress_and_adds_new(self):
        m = save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(), leftovers=[self._row()])
        t = m.leftover_tasks.get()
        update_task_progress(task=t, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=50)
        mail.outbox.clear()
        save_meeting(actor=self.owner, initiative=self.init, meeting=m,
                     fields=self._fields(conclusions="结论2"),
                     leftovers=[self._row(id=t.pk, title="改标题", assignee_id=None, due_date=None),
                                self._row(title="新增项")])
        t.refresh_from_db()
        self.assertEqual((t.title, t.progress, t.status, t.assignee_id), ("改标题", 50, TaskStatus.IN_PROGRESS, None))
        self.assertEqual(m.leftover_tasks.count(), 2)
        self.assertEqual(len(mail.outbox), 1)  # 只有新增项分配给 member 发信，改派为 None 不发
        log = ActivityLog.objects.filter(entity_type="meeting", entity_id=m.pk).latest("id")
        self.assertEqual(log.action, "meeting_updated")

    def test_foreign_leftover_id_rejected_atomically(self):
        other_init = Initiative.objects.create(name="B", created_by=self.admin)
        Membership.objects.create(initiative=other_init, user=self.owner, role=Role.OWNER)
        m2 = save_meeting(actor=self.owner, initiative=other_init, fields=self._fields(), leftovers=[self._row()])
        foreign = m2.leftover_tasks.get()
        with self.assertRaises(ValidationError):
            save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(),
                         leftovers=[self._row(), self._row(id=foreign.pk, title="偷改")])
        self.assertFalse(self.init.tasks.exists())  # 第一行新任务也不能被创建
        foreign.refresh_from_db()
        self.assertNotEqual(foreign.title, "偷改")

    def test_member_cannot_save_and_blank_conclusions_rejected(self):
        with self.assertRaises(PermissionDenied):
            save_meeting(actor=self.member, initiative=self.init, fields=self._fields())
        with self.assertRaises(ValidationError):
            save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(conclusions="  "))

    def test_deactivated_leftover_assignee_kept_only_on_own_row(self):
        m = save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(), leftovers=[self._row()])
        t = m.leftover_tasks.get()
        self.member.is_active = False
        self.member.save(update_fields=["is_active"])
        other = User.objects.create_user(username="inactive2", password="x", is_active=False)
        save_meeting(actor=self.owner, initiative=self.init, meeting=m,
                     fields=self._fields(conclusions="结论2"),
                     leftovers=[self._row(id=t.pk, title="改标题", assignee_id=self.member.pk)])
        t.refresh_from_db()
        self.assertEqual(t.assignee_id, self.member.pk)
        with self.assertRaises(ValidationError):
            save_meeting(actor=self.owner, initiative=self.init, meeting=m,
                         fields=self._fields(conclusions="结论3"),
                         leftovers=[self._row(id=t.pk, assignee_id=other.pk)])
