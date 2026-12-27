from datetime import date
from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from accounts.models import User
from initiatives.models import (ActivityLog, Goal, Initiative, Meeting, Membership, Role, Task, TaskKind, TaskStatus)
from initiatives.services.tasks import create_task, update_task


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class TaskServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x", email="m@example.com")
        self.other = User.objects.create_user(username="other", password="x", email="o@example.com")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.goal = Goal.objects.create(initiative=self.init, title="G", created_by=self.owner)
        self.meeting = Meeting.objects.create(initiative=self.init, title="M", conclusions="c",
                                              held_at=timezone.now(), created_by=self.owner)
        mail.outbox.clear()

    def test_subgoal_requires_goal_of_same_initiative(self):
        other_init = Initiative.objects.create(name="B", created_by=self.admin)
        other_goal = Goal.objects.create(initiative=other_init, title="g", created_by=self.admin)
        with self.assertRaises(ValidationError):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.SUBGOAL, title="s")
        with self.assertRaises(ValidationError):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.SUBGOAL, title="s", goal=other_goal)

    def test_leftover_requires_meeting_of_same_initiative_and_other_forbids_meeting(self):
        with self.assertRaises(ValidationError):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.LEFTOVER, title="l")
        with self.assertRaises(ValidationError):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="o", meeting=self.meeting)
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.LEFTOVER, title="l", meeting=self.meeting)
        self.assertEqual((t.kind, t.meeting_id), (TaskKind.LEFTOVER, self.meeting.pk))

    def test_member_cannot_create_task(self):
        with self.assertRaises(PermissionDenied):
            create_task(initiative=self.init, actor=self.member, kind=TaskKind.OTHER, title="x")

    def test_done_forces_100_sets_completed_at_and_reopen_clears_it(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x")
        update_task(task=t, actor=self.owner, status=TaskStatus.DONE, progress=40)
        t.refresh_from_db()
        self.assertEqual(t.progress, 100)
        self.assertIsNotNone(t.completed_at)
        log = ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).latest("id")
        self.assertEqual(log.action, "updated")
        self.assertIn("进度", [c["field"] for c in log.changes])
        update_task(task=t, actor=self.owner, status=TaskStatus.IN_PROGRESS, progress=30)
        t.refresh_from_db()
        self.assertIsNone(t.completed_at)
        self.assertEqual(t.progress, 30)

    def test_reassign_adds_new_assignee_as_member_and_sends_email(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x", assignee=self.member)
        mail.outbox.clear()
        update_task(task=t, actor=self.owner, assignee=self.other)
        t.refresh_from_db()
        self.assertEqual(t.assignee_id, self.other.pk)
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.other, role=Role.MEMBER).exists())
        self.assertEqual([m.to for m in mail.outbox], [["o@example.com"]])
        self.assertEqual(ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).latest("id").action, "assigned")

    def test_cancel_via_update_logs_cancelled_action(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x")
        update_task(task=t, actor=self.owner, status=TaskStatus.CANCELLED)
        self.assertEqual(ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).latest("id").action, "cancelled")

    def test_no_changes_no_log_and_assignee_cannot_full_edit(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x", assignee=self.member)
        before = ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).count()
        update_task(task=t, actor=self.owner, title="x")
        self.assertEqual(ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).count(), before)
        with self.assertRaises(PermissionDenied):
            update_task(task=t, actor=self.member, title="改标题")

    def test_unknown_field_and_invalid_progress_rejected(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x")
        with self.assertRaises(TypeError):
            update_task(task=t, actor=self.owner, meeting=self.meeting)
        with self.assertRaises(ValidationError):
            update_task(task=t, actor=self.owner, progress=101)

    def test_subgoal_can_reference_meeting_and_non_meeting_task_cannot_change_kind(self):
        t = create_task(
            initiative=self.init, actor=self.owner, kind=TaskKind.SUBGOAL,
            goal=self.goal, meeting=self.meeting, title="兼子目标",
        )
        self.assertEqual((t.kind, t.goal_id, t.meeting_id), (TaskKind.SUBGOAL, self.goal.pk, self.meeting.pk))
        other = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="o", goal=self.goal)
        with self.assertRaises(ValidationError):
            update_task(task=other, actor=self.owner, kind=TaskKind.SUBGOAL)

    def test_meeting_leftover_can_toggle_subgoal(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.LEFTOVER, meeting=self.meeting, title="x")
        update_task(task=t, actor=self.owner, kind=TaskKind.SUBGOAL, goal=self.goal)
        t.refresh_from_db()
        self.assertEqual((t.kind, t.goal_id, t.meeting_id), (TaskKind.SUBGOAL, self.goal.pk, self.meeting.pk))
        update_task(task=t, actor=self.owner, kind=TaskKind.LEFTOVER, goal=None)
        t.refresh_from_db()
        self.assertEqual((t.kind, t.goal_id), (TaskKind.LEFTOVER, None))
        with self.assertRaises(ValidationError):
            update_task(task=t, actor=self.owner, kind=TaskKind.SUBGOAL)

    def test_archived_initiative_blocks_owner_update(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x")
        self.init.is_archived = True
        self.init.save()
        with self.assertRaises(PermissionDenied):
            update_task(task=t, actor=self.owner, title="y")
