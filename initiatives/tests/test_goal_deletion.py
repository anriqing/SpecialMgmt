import os
import shutil
import tempfile
from io import BytesIO

from django.contrib.messages import get_messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from accounts.models import User
from initiatives.models import (
    ActivityLog,
    Attachment,
    Goal,
    Meeting,
    Membership,
    Role,
    Task,
    TaskKind,
    TaskStatus,
)
from initiatives.services.attachments import add_attachment
from initiatives.services.comments import add_comment
from initiatives.services.goals import delete_goal, delete_subgoal
from initiatives.services.initiatives import create_initiative
from initiatives.services.tasks import create_task, update_task_progress


def png_upload(name="图片.png", size=(24, 16)):
    buffer = BytesIO()
    Image.new("RGB", size, (199, 0, 11)).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class GoalDeletionTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.media_override = override_settings(MEDIA_ROOT=self.tmp)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)

        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.goal = Goal.objects.create(initiative=self.init, title="目标一", created_by=self.owner)
        self.meeting = Meeting.objects.create(
            initiative=self.init,
            title="启动会",
            held_at=timezone.now(),
            conclusions="结论",
            created_by=self.owner,
        )

    def _task(self, title, *, kind=TaskKind.SUBGOAL, goal=None, meeting=None):
        return create_task(
            initiative=self.init,
            actor=self.owner,
            kind=kind,
            title=title,
            goal=goal,
            meeting=meeting,
        )

    def _attachment(self, task):
        upload = SimpleUploadedFile("子目标附件.txt", b"hello", content_type="text/plain")
        attachment = add_attachment(actor=self.owner, target=task, uploaded_file=upload)
        return attachment, attachment.file.path

    def test_delete_goal_without_subgoals_logs_and_checks_permission(self):
        with self.assertRaises(PermissionDenied):
            delete_goal(goal=self.goal, actor=self.member)
        result = delete_goal(goal=self.goal, actor=self.owner)
        self.assertFalse(Goal.objects.filter(pk=self.goal.pk).exists())
        self.assertEqual(result["deleted_subgoals"], 0)
        self.assertTrue(
            ActivityLog.objects.filter(entity_type="goal", action="goal_deleted").exists()
        )

    def test_keep_subgoals_converts_pure_to_other_and_meeting_linked_to_leftover(self):
        pure = self._task("纯子目标", goal=self.goal)
        update_task_progress(
            task=pure, actor=self.owner, status=TaskStatus.IN_PROGRESS, progress=40
        )
        linked = self._task("会议子目标", goal=self.goal, meeting=self.meeting)

        result = delete_goal(goal=self.goal, actor=self.owner, delete_subgoals=False)

        self.assertFalse(Goal.objects.filter(pk=self.goal.pk).exists())
        pure.refresh_from_db()
        linked.refresh_from_db()
        self.assertEqual((pure.kind, pure.goal_id, pure.progress), (TaskKind.OTHER, None, 40))
        self.assertEqual(
            (linked.kind, linked.goal_id, linked.meeting_id),
            (TaskKind.LEFTOVER, None, self.meeting.pk),
        )
        self.assertEqual(result["kept_subgoals"], 2)
        self.assertTrue(
            ActivityLog.objects.filter(entity_type="task", entity_id=pure.pk, action="updated").exists()
        )

    def test_delete_all_subgoals_removes_tasks_attachments_and_files(self):
        subgoal = self._task("待删除子目标", goal=self.goal)
        other = self._task("其他任务", kind=TaskKind.OTHER, goal=self.goal)
        attachment, path = self._attachment(subgoal)
        self.assertTrue(os.path.exists(path))

        result = delete_goal(goal=self.goal, actor=self.owner, delete_subgoals=True)

        self.assertFalse(Goal.objects.filter(pk=self.goal.pk).exists())
        self.assertFalse(Task.objects.filter(pk=subgoal.pk).exists())
        self.assertFalse(Attachment.objects.filter(pk=attachment.pk).exists())
        self.assertFalse(os.path.exists(path))
        other.refresh_from_db()
        self.assertIsNone(other.goal_id)
        self.assertEqual(result["deleted_subgoals"], 1)

    def test_delete_subgoal_deletes_attachments_and_rejects_non_subgoal(self):
        subgoal = self._task("可删子目标", goal=self.goal)
        attachment, path = self._attachment(subgoal)
        with self.assertRaises(PermissionDenied):
            delete_subgoal(task=subgoal, actor=self.member)
        result = delete_subgoal(task=subgoal, actor=self.owner)
        self.assertEqual(result["title"], "可删子目标")
        self.assertFalse(Task.objects.filter(pk=subgoal.pk).exists())
        self.assertFalse(Attachment.objects.filter(pk=attachment.pk).exists())
        self.assertFalse(os.path.exists(path))

        other = self._task("非子目标", kind=TaskKind.OTHER)
        with self.assertRaises(ValidationError):
            delete_subgoal(task=other, actor=self.owner)

    def test_delete_subgoal_removes_task_progress_and_comment_image_files(self):
        subgoal = self._task("带图子目标", goal=self.goal)
        add_attachment(actor=self.owner, target=subgoal, uploaded_file=png_upload("任务图.png"))
        update_task_progress(
            task=subgoal,
            actor=self.owner,
            status=TaskStatus.IN_PROGRESS,
            progress=30,
            note="带图进展",
            images=[png_upload("进展图.png")],
        )
        add_comment(
            task=subgoal,
            actor=self.owner,
            content="带图评论",
            images=[png_upload("评论图.png")],
        )
        self.assertEqual(Attachment.objects.count(), 3)
        paths = []
        for attachment in Attachment.objects.all():
            paths.append(attachment.file.path)
            if attachment.thumbnail and attachment.thumbnail.name:
                paths.append(attachment.thumbnail.path)
        self.assertTrue(all(os.path.exists(path) for path in paths))

        delete_subgoal(task=subgoal, actor=self.owner)

        self.assertFalse(Attachment.objects.exists())
        self.assertFalse(any(os.path.exists(path) for path in paths))

    def test_goal_list_view_shows_delete_controls_and_member_does_not_see_them(self):
        self._task("页面子目标", goal=self.goal)
        self.client.force_login(self.owner)
        resp = self.client.get(f"/initiatives/{self.init.pk}/goals/")
        self.assertContains(resp, "删除目标")
        self.assertContains(resp, "goal-delete-dialog")
        self.assertContains(resp, f"/goals/{self.goal.pk}/delete/")
        self.assertContains(resp, "页面子目标")
        self.assertContains(resp, "删除全部子目标")

        self.client.force_login(self.member)
        resp = self.client.get(f"/initiatives/{self.init.pk}/goals/")
        self.assertNotContains(resp, "删除目标")
        self.assertNotContains(resp, "goal-delete-dialog")

    def test_goal_delete_view_passes_choice_and_reports_message(self):
        subgoal = self._task("视图子目标", goal=self.goal)
        self.client.force_login(self.member)
        resp = self.client.post(f"/goals/{self.goal.pk}/delete/", {"subgoal_action": "keep"})
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(Goal.objects.filter(pk=self.goal.pk).exists())

        self.client.force_login(self.owner)
        resp = self.client.post(
            f"/goals/{self.goal.pk}/delete/", {"subgoal_action": "keep"}, follow=True
        )
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        flashed = [str(message) for message in get_messages(resp.wsgi_request)]
        self.assertTrue(any("已保留" in message for message in flashed))
        subgoal.refresh_from_db()
        self.assertEqual((subgoal.kind, subgoal.goal_id), (TaskKind.OTHER, None))

    def test_goal_delete_view_delete_all_and_subgoal_delete_view(self):
        subgoal = self._task("批量删除子目标", goal=self.goal)
        extra = self._task("单独删除子目标", goal=self.goal)
        self.client.force_login(self.owner)
        resp = self.client.post(
            f"/goals/{self.goal.pk}/delete/", {"subgoal_action": "delete"}, follow=True
        )
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        flashed = [str(message) for message in get_messages(resp.wsgi_request)]
        self.assertTrue(any("2 个子目标" in message for message in flashed))
        self.assertFalse(Goal.objects.filter(pk=self.goal.pk).exists())
        self.assertFalse(Task.objects.filter(pk__in=[subgoal.pk, extra.pk]).exists())

        goal2 = Goal.objects.create(initiative=self.init, title="目标二", created_by=self.owner)
        subgoal2 = self._task("单独删除子目标", goal=goal2)
        resp = self.client.post(f"/subgoals/{subgoal2.pk}/delete/", follow=True)
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        self.assertFalse(Task.objects.filter(pk=subgoal2.pk).exists())

        other = self._task("普通任务", kind=TaskKind.OTHER)
        self.assertEqual(self.client.post(f"/subgoals/{other.pk}/delete/").status_code, 404)
