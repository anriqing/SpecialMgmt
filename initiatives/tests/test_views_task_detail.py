import shutil
import tempfile
from datetime import date
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from accounts.models import User
from initiatives.models import ActivityLog, Attachment, Initiative, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.attachments import add_attachment
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.tasks import create_task, update_task, update_task_progress


def png_upload(name="截图.png"):
    buffer = BytesIO()
    Image.new("RGB", (24, 16), (199, 0, 11)).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class TaskDetailViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.other = User.objects.create_user(username="other", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        Membership.objects.create(initiative=self.init, user=self.other, role=Role.MEMBER)
        self.task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="任务甲",
                                description="说明", assignee=self.member, due_date=date(2027, 1, 10))

    def _edit_data(self, **over):
        data = {"title": "任务甲", "description": "说明", "goal": "", "assignee": self.member.pk,
                "priority": "medium", "due_date": "2027-01-10", "status": "not_started", "progress": 0}
        data.update(over)
        return data

    def test_detail_shows_task_and_timeline(self):
        self.client.force_login(self.member)
        resp = self.client.get(f"/tasks/{self.task.pk}/")
        self.assertContains(resp, "任务甲")
        self.assertContains(resp, "创建")
        self.assertContains(resp, "tl-entity")
        self.assertFalse(resp.context["can_edit"])
        self.assertTrue(resp.context["can_update"])

    def test_detail_renders_image_gallery_and_lightbox_for_images_and_files(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        image_att = add_attachment(actor=self.owner, target=self.task, uploaded_file=png_upload())
        text_att = add_attachment(
            actor=self.owner,
            target=self.task,
            uploaded_file=SimpleUploadedFile("说明.txt", b"hello", content_type="text/plain"),
        )
        self.client.force_login(self.member)
        resp = self.client.get(f"/tasks/{self.task.pk}/")
        self.assertContains(resp, 'class="attachment-gallery"')
        self.assertContains(resp, "data-image-preview")
        self.assertContains(resp, f"/attachments/{image_att.pk}/preview/")
        self.assertContains(resp, f"/attachments/{image_att.pk}/download/")
        self.assertContains(resp, "说明.txt")
        self.assertContains(resp, f"/attachments/{text_att.pk}/download/")
        self.assertContains(resp, 'id="image-lightbox"')

    def test_detail_progress_form_and_timeline_render_images(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        update_task_progress(
            task=self.task,
            actor=self.member,
            status=TaskStatus.IN_PROGRESS,
            progress=40,
            note="带图进展说明",
            images=[png_upload("进展截图.png")],
        )
        update_task_progress(
            task=self.task,
            actor=self.member,
            status=TaskStatus.IN_PROGRESS,
            progress=45,
            note="纯文字进展",
        )
        attachment = Attachment.objects.get()
        self.client.force_login(self.member)
        resp = self.client.get(f"/tasks/{self.task.pk}/")
        self.assertContains(resp, 'enctype="multipart/form-data"')
        self.assertContains(resp, 'name="images"')
        self.assertContains(resp, "multiple")
        self.assertContains(resp, "data-image-uploader")
        self.assertContains(resp, "data-progress-images")
        self.assertContains(resp, f"/attachments/{attachment.pk}/preview/")
        self.assertContains(resp, "带图进展说明")
        self.assertContains(resp, "纯文字进展")

    def test_timeline_highlights_action_entities_note_and_changes(self):
        update_task_progress(
            task=self.task,
            actor=self.member,
            status=TaskStatus.IN_PROGRESS,
            progress=50,
            note="完成 <b>初稿</b> 并评审",
        )
        self.client.force_login(self.member)
        resp = self.client.get(f"/tasks/{self.task.pk}/")
        self.assertContains(resp, "task-detail-layout")
        self.assertContains(resp, "data-timeline-root")
        self.assertContains(resp, 'data-timeline-filter="all"')
        self.assertContains(resp, 'data-timeline-filter="progress"')
        self.assertContains(resp, 'data-timeline-filter="change"')
        self.assertContains(resp, 'data-timeline-filter="attachment"')
        self.assertContains(resp, 'data-timeline-kind="progress"')
        self.assertContains(resp, "tl-badge--progress")
        self.assertContains(resp, "进展更新")
        self.assertContains(resp, '<span class="tl-entity">「任务甲」</span>')
        self.assertContains(resp, 'class="tl-note-label">进展说明</span>')
        self.assertContains(resp, "完成 &lt;b&gt;初稿&lt;/b&gt; 并评审")
        self.assertNotContains(resp, "完成 <b>初稿</b> 并评审")
        self.assertContains(resp, 'class="tl-change-field">状态</span>')
        self.assertContains(resp, 'class="tl-change-new">50%</span>')

    def test_assignee_updates_progress_and_redirects(self):
        self.client.force_login(self.member)
        resp = self.client.post(f"/tasks/{self.task.pk}/progress/",
                                {"status": "in_progress", "progress": 40, "note": "进行中"})
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.IN_PROGRESS, 40))
        self.assertEqual(ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk).latest("id").note, "进行中")

    def test_progress_next_my_redirect(self):
        self.client.force_login(self.member)
        resp = self.client.post(f"/tasks/{self.task.pk}/progress/",
                                {"status": "in_progress", "progress": 10, "note": "", "next": "my"})
        self.assertRedirects(resp, "/my-tasks/")

    def test_other_member_gets_403_on_progress(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(f"/tasks/{self.task.pk}/progress/",
                                          {"status": "in_progress", "progress": 10}).status_code, 403)

    def test_invalid_progress_shows_error_and_keeps_values(self):
        self.client.force_login(self.member)
        resp = self.client.post(f"/tasks/{self.task.pk}/progress/",
                                {"status": "in_progress", "progress": 150}, follow=True)
        self.assertContains(resp, "100")  # 表单错误提示包含上限 100
        self.task.refresh_from_db()
        self.assertEqual(self.task.progress, 0)

    def test_owner_edits_task_member_gets_403(self):
        url = f"/tasks/{self.task.pk}/edit/"
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(url, self._edit_data(title="改名")).status_code, 403)
        self.client.force_login(self.owner)
        resp = self.client.post(url, self._edit_data(title="新标题", assignee=self.other.pk, status="in_progress", progress=20))
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.task.refresh_from_db()
        self.assertEqual((self.task.title, self.task.assignee_id), ("新标题", self.other.pk))
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.other).exists())

    def test_owner_creates_other_task_and_member_gets_403(self):
        self.client.force_login(self.member)
        data = {"title": "x", "description": "", "goal": "", "assignee": "", "priority": "medium", "due_date": ""}
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/tasks/new/", data).status_code, 403)
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/tasks/new/",
                                {"title": "手动任务", "description": "", "goal": "", "assignee": self.member.pk,
                                 "priority": "high", "due_date": ""})
        t = Task.objects.get(initiative=self.init, title="手动任务")
        self.assertRedirects(resp, f"/tasks/{t.pk}/")
        self.assertEqual((t.kind, t.priority), (TaskKind.OTHER, "high"))

    def test_archived_initiative_blocks_owner_edit_page(self):
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(f"/tasks/{self.task.pk}/edit/").status_code, 403)

    def test_edit_keeps_deactivated_assignee_when_saving_other_fields(self):
        self.member.is_active = False
        self.member.save(update_fields=["is_active"])
        self.client.force_login(self.owner)
        url = f"/tasks/{self.task.pk}/edit/"
        resp = self.client.get(url)
        self.assertContains(resp, "已停用")
        self.assertContains(resp, f'<option value="{self.member.pk}" selected>')
        resp = self.client.post(url, self._edit_data(title="只改标题", assignee=self.member.pk))
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.task.refresh_from_db()
        self.assertEqual((self.task.title, self.task.assignee_id), ("只改标题", self.member.pk))
        logs = ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk)
        self.assertFalse(logs.filter(action="assigned").exists())
        self.assertFalse(logs.filter(summary__contains="取消任务").exists())
        self.assertTrue(logs.filter(action="updated").exists())
