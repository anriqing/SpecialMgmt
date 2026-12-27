import shutil
import tempfile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from accounts.models import User
from initiatives.models import Attachment, Membership, Role
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.tasks import create_task, update_task
from initiatives.models import TaskKind, TaskStatus


class AttachmentViewTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.override = override_settings(MEDIA_ROOT=self.tmp, ATTACHMENT_MAX_MB=1)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.other = User.objects.create_user(username="other", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        Membership.objects.create(initiative=self.init, user=self.other, role=Role.MEMBER)
        self.task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="t", assignee=self.member)

    def _upload(self, client, target_type="task", obj_id=None, name="材料.txt", content=b"hello"):
        f = SimpleUploadedFile(name, content, content_type="text/plain")
        return client.post(f"/attachments/{target_type}/{obj_id or self.task.pk}/upload/", {"file": f})

    def test_member_uploads_to_own_task_and_downloads(self):
        self.client.force_login(self.member)
        resp = self._upload(self.client)
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        att = Attachment.objects.get()
        resp = self.client.get(f"/attachments/{att.pk}/download/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp["Content-Disposition"])
        self.assertEqual(b"".join(resp.streaming_content), b"hello")
        page = self.client.get(f"/tasks/{self.task.pk}/")
        self.assertContains(page, "材料.txt")

    def test_download_requires_login_but_any_logged_in_user_can_download(self):
        self.client.force_login(self.member)
        self._upload(self.client)
        att = Attachment.objects.get()
        self.client.logout()
        self.assertEqual(self.client.get(f"/attachments/{att.pk}/download/").status_code, 302)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(f"/attachments/{att.pk}/download/").status_code, 200)

    def test_delete_permissions_and_redirect(self):
        self.client.force_login(self.member)
        self._upload(self.client)
        att = Attachment.objects.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(f"/attachments/{att.pk}/delete/").status_code, 403)
        self.client.force_login(self.member)
        resp = self.client.post(f"/attachments/{att.pk}/delete/")
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.assertFalse(Attachment.objects.filter(pk=att.pk).exists())

    def test_archived_allows_download_but_blocks_upload(self):
        self.client.force_login(self.owner)
        self._upload(self.client)
        att = Attachment.objects.get()
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(f"/attachments/{att.pk}/download/").status_code, 200)
        self.assertEqual(self._upload(self.client, name="b.txt").status_code, 403)

    def test_upload_without_file_and_oversize_show_errors(self):
        self.client.force_login(self.member)
        resp = self.client.post(f"/attachments/task/{self.task.pk}/upload/", {}, follow=True)
        self.assertContains(resp, "请选择文件")
        resp = self._upload(self.client, name="big.bin", content=b"x" * (1024 * 1024 + 1))
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.assertEqual(Attachment.objects.count(), 0)

    def test_meeting_and_initiative_detail_pages_render_upload_form_for_owner(self):
        self.client.force_login(self.owner)
        initiative_page = self.client.get(f"/initiatives/{self.init.pk}/")
        self.assertContains(initiative_page, f"/attachments/initiative/{self.init.pk}/upload/")
