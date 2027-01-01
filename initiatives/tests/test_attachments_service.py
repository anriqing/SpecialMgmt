import os
import shutil
import tempfile
from io import BytesIO
from unittest.mock import patch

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
    TaskComment,
    TaskKind,
)
from initiatives.services.attachments import (
    add_attachment,
    add_comment_images,
    add_progress_images,
    delete_attachment,
    delete_attachments_for_target,
    resolve_target,
    resolve_task_for_target,
)
from initiatives.services.tasks import create_task


def png_file(name="图片.png", size=(30, 20)):
    buffer = BytesIO()
    Image.new("RGB", size, (199, 0, 11)).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class AttachmentServiceTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.override = override_settings(MEDIA_ROOT=self.tmp, ATTACHMENT_MAX_MB=1)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.member2 = User.objects.create_user(username="member2", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        Membership.objects.create(initiative=self.init, user=self.member2, role=Role.MEMBER)
        self.task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="t", assignee=self.member)

    def _file(self, name="会议材料.txt", content=b"hello"):
        return SimpleUploadedFile(name, content, content_type="text/plain")

    def test_owner_uploads_and_deletes_and_file_removed(self):
        att = add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
        self.assertEqual((att.original_name, att.size, att.mime_type), ("会议材料.txt", 5, "text/plain"))
        self.assertTrue(att.file.name.startswith("attachments/"))
        self.assertTrue(ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk, action="attachment_added").exists())
        path = att.file.path
        delete_attachment(actor=self.owner, attachment=att)
        self.assertFalse(os.path.exists(path))
        self.assertFalse(Attachment.objects.filter(pk=att.pk).exists())
        self.assertTrue(ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk, action="attachment_removed").exists())

    def test_member_uploads_only_to_own_task(self):
        add_attachment(actor=self.member, target=self.task, uploaded_file=self._file())
        with self.assertRaises(PermissionDenied):
            add_attachment(actor=self.member2, target=self.task, uploaded_file=self._file())
        with self.assertRaises(PermissionDenied):
            add_attachment(actor=self.member, target=self.init, uploaded_file=self._file())

    def test_member_deletes_only_own_upload_on_own_task(self):
        by_owner = add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
        by_member = add_attachment(actor=self.member, target=self.task, uploaded_file=self._file())
        with self.assertRaises(PermissionDenied):
            delete_attachment(actor=self.member, attachment=by_owner)
        delete_attachment(actor=self.member, attachment=by_member)

    def test_size_limit_and_empty_file(self):
        with self.assertRaises(ValidationError):
            add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file(content=b"x" * (1024 * 1024 + 1)))
        with self.assertRaises(ValidationError):
            add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file(content=b""))

    def test_archived_blocks_upload_and_resolve_target(self):
        self.assertEqual(resolve_target("task", self.task.pk), self.task)
        self.assertIsNone(resolve_target("task", 999999))
        self.assertIsNone(resolve_target("bogus", 1))
        self.init.is_archived = True
        self.init.save()
        with self.assertRaises(PermissionDenied):
            add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())

    def test_file_kept_when_row_delete_fails(self):
        att = add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
        path = att.file.path
        with patch.object(Attachment, "delete", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                delete_attachment(actor=self.owner, attachment=att)
        self.assertTrue(os.path.exists(path))
        self.assertTrue(Attachment.objects.filter(pk=att.pk).exists())

    def test_log_failure_on_add_leaves_no_orphan_file(self):
        with patch("initiatives.services.attachments.log_activity", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
        self.assertFalse(Attachment.objects.exists())
        leftovers = [f for _, _, files in os.walk(self.tmp) for f in files]
        self.assertEqual(leftovers, [])

    def test_image_attachment_saves_metadata_and_thumbnail(self):
        att = add_attachment(actor=self.owner, target=self.task, uploaded_file=png_file())
        self.assertTrue(att.is_image)
        self.assertEqual((att.width, att.height), (30, 20))
        self.assertEqual(att.mime_type, "image/png")
        self.assertTrue(att.thumbnail.name)
        self.assertTrue(os.path.exists(att.thumbnail.path))
        thumb_path = att.thumbnail.path
        file_path = att.file.path
        delete_attachment(actor=self.owner, attachment=att)
        self.assertFalse(os.path.exists(file_path))
        self.assertFalse(os.path.exists(thumb_path))

    def test_non_image_attachment_has_no_image_metadata(self):
        att = add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
        self.assertFalse(att.is_image)
        self.assertIsNone(att.width)
        self.assertIsNone(att.height)
        self.assertFalse(att.thumbnail)

    def test_fake_image_rejected_without_orphan_files(self):
        fake = SimpleUploadedFile("fake.png", b"<html>not image</html>", content_type="image/png")
        with self.assertRaises(ValidationError):
            add_attachment(actor=self.owner, target=self.task, uploaded_file=fake)
        self.assertFalse(Attachment.objects.exists())
        leftovers = [f for _, _, files in os.walk(self.tmp) for f in files]
        self.assertEqual(leftovers, [])

    def test_progress_images_limit_target_resolution_and_delete_permissions(self):
        log_entry = ActivityLog.objects.create(
            initiative=self.init,
            entity_type="task",
            entity_id=self.task.pk,
            actor=self.member,
            action="progress_updated",
            summary="更新进展",
            note="带图进展",
        )
        with self.assertRaisesMessage(ValidationError, "最多上传 6 张图片"):
            add_progress_images(
                actor=self.member,
                activity_log=log_entry,
                files=[png_file(f"{i}.png") for i in range(7)],
            )
        self.assertFalse(Attachment.objects.exists())
        attachments = add_progress_images(
            actor=self.member,
            activity_log=log_entry,
            files=[png_file("1.png"), png_file("2.png")],
        )
        self.assertEqual(len(attachments), 2)
        self.assertEqual(resolve_target("activity_log", log_entry.pk), log_entry)
        self.assertEqual(resolve_target("comment", 999999), None)
        self.assertEqual(resolve_task_for_target(log_entry), self.task)
        other = add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
        with self.assertRaises(PermissionDenied):
            add_progress_images(
                actor=self.member2,
                activity_log=log_entry,
                files=[png_file("3.png")],
            )
        with self.assertRaises(PermissionDenied):
            delete_attachment(actor=self.member2, attachment=attachments[0])
        delete_attachment(actor=self.member, attachment=attachments[0])
        self.assertFalse(Attachment.objects.filter(pk=attachments[0].pk).exists())
        self.assertFalse(os.path.exists(attachments[0].file.path))
        self.assertFalse(os.path.exists(attachments[0].thumbnail.path))
        delete_attachments_for_target(log_entry)
        self.assertFalse(Attachment.objects.filter(pk=attachments[1].pk).exists())
        self.assertTrue(Attachment.objects.filter(pk=other.pk).exists())

    def test_comment_images_require_authenticated_non_archived_context(self):
        comment = TaskComment.objects.create(task=self.task, author=self.member, content="带图评论")
        attachments = add_comment_images(actor=self.member, comment=comment, files=[png_file()])
        self.assertEqual(len(attachments), 1)
        self.assertEqual(resolve_target("comment", comment.pk), comment)
        self.assertEqual(resolve_task_for_target(comment), self.task)
        self.init.is_archived = True
        self.init.save()
        with self.assertRaises(PermissionDenied):
            add_comment_images(actor=self.member, comment=comment, files=[png_file()])
        delete_attachments_for_target(comment)
        self.assertFalse(Attachment.objects.filter(pk=attachments[0].pk).exists())

    def test_progress_image_uploader_can_delete_after_task_reassigned(self):
        log_entry = ActivityLog.objects.create(
            initiative=self.init,
            entity_type="task",
            entity_id=self.task.pk,
            actor=self.member,
            action="progress_updated",
            summary="更新进展",
            note="带图进展",
        )
        attachment = add_progress_images(
            actor=self.member,
            activity_log=log_entry,
            files=[png_file()],
        )[0]
        self.task.assignee = self.member2
        self.task.save(update_fields=["assignee"])
        delete_attachment(actor=self.member, attachment=attachment)
        self.assertFalse(Attachment.objects.filter(pk=attachment.pk).exists())
