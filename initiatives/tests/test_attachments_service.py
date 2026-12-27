import os
import shutil
import tempfile
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from accounts.models import User
from initiatives.models import ActivityLog, Attachment, Initiative, Membership, Role, TaskKind
from initiatives.services.attachments import add_attachment, delete_attachment, resolve_target
from initiatives.services.tasks import create_task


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
