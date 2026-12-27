from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role, TaskKind, TaskStatus
from initiatives.services.tasks import create_task, update_task, update_task_progress


class UpdateProgressTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        Membership.objects.create(initiative=self.init, user=self.outsider, role=Role.MEMBER)
        self.task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="t",
                                assignee=self.member)

    def test_assignee_updates_own_task_and_note_is_logged(self):
        update_task_progress(task=self.task, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=60, note="完成初稿")
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.IN_PROGRESS, 60))
        log = ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk).latest("id")
        self.assertEqual((log.action, log.note), ("progress_updated", "完成初稿"))
        self.assertEqual({c["field"] for c in log.changes}, {"状态", "进度"})

    def test_owner_and_admin_can_update_any_task(self):
        update_task_progress(task=self.task, actor=self.owner, status=TaskStatus.IN_PROGRESS, progress=10)
        update_task_progress(task=self.task, actor=self.admin, status=TaskStatus.IN_PROGRESS, progress=20)
        self.task.refresh_from_db()
        self.assertEqual(self.task.progress, 20)

    def test_other_member_cannot_update(self):
        with self.assertRaises(PermissionDenied):
            update_task_progress(task=self.task, actor=self.outsider, status=TaskStatus.IN_PROGRESS, progress=10)

    def test_cancelled_and_archived_tasks_rejected(self):
        update_task(task=self.task, actor=self.owner, status=TaskStatus.CANCELLED)
        with self.assertRaises(PermissionDenied):
            update_task_progress(task=self.task, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=10)
        self.task.status = TaskStatus.IN_PROGRESS
        self.task.save()
        self.init.is_archived = True
        self.init.save()
        with self.assertRaises(PermissionDenied):
            update_task_progress(task=self.task, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=10)

    def test_done_forces_100_and_out_of_range_progress_rejected(self):
        update_task_progress(task=self.task, actor=self.member, status=TaskStatus.DONE, progress=55)
        self.task.refresh_from_db()
        self.assertEqual(self.task.progress, 100)
        self.assertIsNotNone(self.task.completed_at)
        with self.assertRaises(ValidationError):
            update_task_progress(task=self.task, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=101)
        with self.assertRaises(ValidationError):
            update_task_progress(task=self.task, actor=self.member, status="bogus", progress=10)
