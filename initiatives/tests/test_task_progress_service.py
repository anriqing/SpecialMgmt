import os
import shutil
import tempfile
from io import BytesIO

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from accounts.models import User
from initiatives.models import (
    ActivityLog,
    Attachment,
    Initiative,
    Membership,
    Role,
    TaskKind,
    TaskStatus,
)
from initiatives.services.tasks import create_task, update_task, update_task_progress


def png_upload(name="进展图.png", size=(20, 12)):
    buffer = BytesIO()
    Image.new("RGB", size, (199, 0, 11)).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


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

    def test_progress_images_create_activity_log_attachments(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        update_task_progress(
            task=self.task,
            actor=self.member,
            status=TaskStatus.IN_PROGRESS,
            progress=30,
            note="带图进展",
            images=[png_upload()],
        )
        attachment = Attachment.objects.get()
        self.assertTrue(attachment.is_image)
        self.assertIsInstance(attachment.target, ActivityLog)
        self.assertEqual(attachment.target.entity_id, self.task.pk)
        self.assertEqual(attachment.target.note, "带图进展")
        self.assertTrue(os.path.exists(attachment.file.path))
        self.assertTrue(os.path.exists(attachment.thumbnail.path))

    def test_progress_images_validation_rolls_back_task_and_files(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        log_count = ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk).count()
        with self.assertRaisesMessage(ValidationError, "最多上传 6 张图片"):
            update_task_progress(
                task=self.task,
                actor=self.member,
                status=TaskStatus.IN_PROGRESS,
                progress=70,
                note="不应保存",
                images=[png_upload(f"{i}.png") for i in range(7)],
            )
        with self.assertRaises(ValidationError):
            update_task_progress(
                task=self.task,
                actor=self.member,
                status=TaskStatus.IN_PROGRESS,
                progress=70,
                note="不应保存",
                images=[
                    png_upload("ok.png"),
                    SimpleUploadedFile("fake.png", b"<html>bad</html>", content_type="image/png"),
                ],
            )
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.NOT_STARTED, 0))
        self.assertEqual(
            ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk).count(),
            log_count,
        )
        self.assertFalse(Attachment.objects.exists())
        self.assertEqual([f for _, _, files in os.walk(tmp) for f in files], [])

    def test_unauthorized_user_cannot_attach_progress_images(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        with self.assertRaises(PermissionDenied):
            update_task_progress(
                task=self.task,
                actor=self.outsider,
                status=TaskStatus.IN_PROGRESS,
                progress=20,
                images=[png_upload()],
            )
        self.assertFalse(Attachment.objects.exists())
