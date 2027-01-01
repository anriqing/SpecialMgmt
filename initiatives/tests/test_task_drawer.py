import shutil
import tempfile
from datetime import date
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from accounts.models import User
from initiatives.models import ActivityLog, Attachment, Meeting, Membership, Role, TaskKind, TaskStatus
from initiatives.services.attachments import add_attachment
from initiatives.services.initiatives import create_initiative
from initiatives.services.tasks import create_task, update_task_progress


class TaskDrawerAndReturnFlowTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = create_initiative(actor=self.admin, name="易用性专项", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.task = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="很长的任务标题用于验证任务列表中不会撑开整行导致横向滚动条出现",
            description="说明",
            assignee=self.member,
            due_date=date(2027, 1, 10),
        )
        self.meeting = Meeting.objects.create(
            initiative=self.init,
            title="易用性评审会",
            held_at=timezone.now(),
            conclusions="结论",
            created_by=self.owner,
        )
        self.leftover = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.LEFTOVER,
            title="会议遗留任务",
            meeting=self.meeting,
            assignee=self.member,
        )

    def _edit_data(self, **overrides):
        data = {
            "title": self.task.title,
            "description": "说明",
            "goal": "",
            "assignee": self.member.pk,
            "priority": "medium",
            "due_date": "2027-01-10",
            "status": "not_started",
            "progress": 0,
        }
        data.update(overrides)
        return data

    def test_drawer_progress_form_and_feed_render_images(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        buffer = BytesIO()
        Image.new("RGB", (20, 12), (199, 0, 11)).save(buffer, format="PNG")
        image = SimpleUploadedFile("进展图.png", buffer.getvalue(), content_type="image/png")
        self.client.force_login(self.member)
        resp = self.client.post(
            f"/tasks/{self.task.pk}/progress/",
            {"status": "in_progress", "progress": 35, "note": "带图进展", "images": [image]},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        attachment = Attachment.objects.get()
        self.assertIn("data-progress-images", data["feed_html"])
        self.assertIn(f"/attachments/{attachment.pk}/preview/", data["feed_html"])

        page = self.client.get(f"/tasks/{self.task.pk}/drawer/")
        self.assertContains(page, 'enctype="multipart/form-data"')
        self.assertContains(page, 'name="images"')
        self.assertContains(page, "data-image-uploader")
        self.assertContains(page, "data-progress-images")
        self.assertContains(page, f"/attachments/{attachment.pk}/preview/")
        self.assertContains(page, "带图进展")

    def test_drawer_shows_image_gallery_for_readonly_user_and_text_files(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        buffer = BytesIO()
        Image.new("RGB", (20, 12), (199, 0, 11)).save(buffer, format="PNG")
        image_att = add_attachment(
            actor=self.owner,
            target=self.task,
            uploaded_file=SimpleUploadedFile("现场图.png", buffer.getvalue(), content_type="image/png"),
        )
        add_attachment(
            actor=self.owner,
            target=self.task,
            uploaded_file=SimpleUploadedFile("记录.txt", b"hello", content_type="text/plain"),
        )
        self.client.force_login(self.outsider)
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/")
        self.assertContains(resp, 'class="attachment-gallery attachment-gallery--compact"')
        self.assertContains(resp, "data-image-preview")
        self.assertContains(resp, f"/attachments/{image_att.pk}/preview/")
        self.assertContains(resp, "现场图.png")
        self.assertContains(resp, "记录.txt")

    def test_progress_ajax_multipart_with_images_saves_attachments(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        buffer = BytesIO()
        Image.new("RGB", (20, 12), (199, 0, 11)).save(buffer, format="PNG")
        image = SimpleUploadedFile("进展图.png", buffer.getvalue(), content_type="image/png")
        self.client.force_login(self.member)
        resp = self.client.post(
            f"/tasks/{self.task.pk}/progress/",
            {"status": "in_progress", "progress": 35, "note": "带图进展", "images": [image]},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["ok"])
        attachment = Attachment.objects.get()
        self.assertTrue(attachment.is_image)
        self.assertIsInstance(attachment.target, ActivityLog)
        self.assertEqual(attachment.target.note, "带图进展")
        self.assertEqual(attachment.target.entity_id, self.task.pk)

    def test_progress_ajax_rejects_fake_image_and_keeps_task(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        fake = SimpleUploadedFile("fake.png", b"<html>bad</html>", content_type="image/png")
        self.client.force_login(self.member)
        resp = self.client.post(
            f"/tasks/{self.task.pk}/progress/",
            {"status": "in_progress", "progress": 35, "note": "不应保存", "images": [fake]},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()["ok"])
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.NOT_STARTED, 0))
        self.assertFalse(Attachment.objects.exists())

    def test_owner_drawer_renders_edit_form_with_safe_next(self):
        self.client.force_login(self.owner)
        next_url = f"/initiatives/{self.init.pk}/tasks/?status=in_progress"
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/?next={next_url}")
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "initiatives/_task_drawer.html")
        self.assertContains(resp, "保存更新")
        self.assertContains(resp, "data-progress-control")
        self.assertContains(resp, "data-drawer-summary")
        self.assertContains(resp, 'data-drawer-tab="progress"')
        self.assertContains(resp, 'data-drawer-tab="info"')
        self.assertContains(resp, "记录进展")
        self.assertContains(resp, "标记完成")
        self.assertContains(resp, "data-progress-form")
        self.assertContains(resp, f'action="/tasks/{self.task.pk}/edit/"')
        self.assertContains(resp, f'name="next" value="{next_url}"')
        self.assertContains(resp, "进展记录")
        self.assertContains(resp, "暂无进展记录")
        self.assertTrue(resp.context["can_edit"])
        self.assertIsNotNone(resp.context["edit_form"])
        self.assertIsNotNone(resp.context["progress_form"])
        mention_labels = {item["label"] for item in resp.context["mention_users"]}
        self.assertIn("owner", mention_labels)
        self.assertIn("member", mention_labels)
        self.assertNotIn("outsider", mention_labels)

    def test_drawer_shows_progress_history_for_owner_assignee_and_outsider(self):
        update_task_progress(
            task=self.task,
            actor=self.member,
            status=TaskStatus.IN_PROGRESS,
            progress=55,
            note="已完成首轮走查并同步问题清单",
        )
        for user in (self.owner, self.member, self.outsider):
            self.client.force_login(user)
            resp = self.client.get(f"/tasks/{self.task.pk}/drawer/")
            self.assertContains(resp, "进展记录")
            self.assertContains(resp, "已完成首轮走查并同步问题清单")
            self.assertContains(resp, "进展更新")
            self.assertContains(resp, "tl-badge--progress")
            self.assertContains(resp, "tl-note-label")
            self.assertContains(resp, "tl-entity")
            self.assertContains(resp, 'data-progress-filter="note"')
            self.assertContains(resp, 'data-progress-filter="changes"')
            self.assertContains(resp, "progress-date-group")
            self.assertContains(resp, "progress-entry")

    def test_assignee_drawer_renders_progress_form_only(self):
        self.client.force_login(self.member)
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "记录进展")
        self.assertContains(resp, "标记完成")
        self.assertContains(resp, f'action="/tasks/{self.task.pk}/progress/"')
        self.assertNotContains(resp, "保存更新")
        self.assertFalse(resp.context["can_edit"])
        self.assertTrue(resp.context["can_update"])
        self.assertIsNotNone(resp.context["progress_form"])

    def test_outsider_drawer_is_read_only_and_unsafe_next_is_ignored(self):
        self.client.force_login(self.outsider)
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/?next=//evil.example/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "打开完整任务页")
        self.assertContains(resp, "仅负责人、Owner 或管理员可以记录进展")
        self.assertNotContains(resp, "记录进展</button>")
        self.assertNotContains(resp, "保存更新")
        self.assertNotContains(resp, "标记完成")
        self.assertEqual(resp.context["return_to"], f"/initiatives/{self.init.pk}/tasks/")

    def test_drawer_requires_login(self):
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/")
        self.assertEqual(resp.status_code, 302)

    def test_progress_feed_pagination_and_load_more_endpoint(self):
        for index in range(1, 11):
            update_task_progress(
                task=self.task,
                actor=self.member,
                status=TaskStatus.IN_PROGRESS,
                progress=min(index * 9, 100),
                note=f"第 {index} 次进展说明",
            )
        self.client.force_login(self.owner)
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/")
        self.assertEqual(resp.context["progress_total_count"], 10)
        self.assertEqual(resp.context["progress_loaded_count"], 8)
        self.assertTrue(resp.context["progress_has_more"])
        self.assertContains(resp, "加载更早进展")
        self.assertContains(resp, "第 10 次进展说明")
        self.assertNotContains(resp, "第 1 次进展说明")

        feed_resp = self.client.get(f"/tasks/{self.task.pk}/progress-feed/?limit=20")
        self.assertEqual(feed_resp.status_code, 200)
        payload = feed_resp.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["total_count"], 10)
        self.assertEqual(payload["loaded_count"], 10)
        self.assertFalse(payload["has_more"])
        self.assertIn("第 1 次进展说明", payload["html"])
        self.assertIn("progress-date-label", payload["html"])

    def test_progress_ajax_submit_returns_summary_feed_and_updates_task(self):
        self.client.force_login(self.member)
        resp = self.client.post(
            f"/tasks/{self.task.pk}/progress/",
            {
                "status": "done",
                "progress": 30,
                "note": "完成改造，请 @owner 确认",
                "limit": 8,
                "next": f"/initiatives/{self.init.pk}/tasks/",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["task_id"], self.task.pk)
        self.assertEqual((payload["status"], payload["progress"]), (TaskStatus.DONE, 100))
        self.assertIn("已完成", payload["summary_html"])
        self.assertIn("完成改造，请", payload["feed_html"])
        self.assertIn('<span class="mention">@owner</span>', payload["feed_html"])
        self.assertIn("100%", payload["feed_html"])
        self.assertEqual(payload["total_count"], 1)
        self.assertFalse(payload["has_more"])
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.DONE, 100))

    def test_progress_ajax_validation_error_returns_json_and_keeps_task(self):
        self.client.force_login(self.member)
        resp = self.client.post(
            f"/tasks/{self.task.pk}/progress/",
            {"status": "in_progress", "progress": 150, "note": "非法进度", "limit": 8},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)
        payload = resp.json()
        self.assertFalse(payload["ok"])
        self.assertIn("100", payload["error"])
        self.task.refresh_from_db()
        self.assertEqual(self.task.progress, 0)

    def test_task_edit_with_next_redirects_back_and_done_forces_100(self):
        self.client.force_login(self.owner)
        next_url = f"/initiatives/{self.init.pk}/tasks/"
        resp = self.client.post(
            f"/tasks/{self.task.pk}/edit/",
            self._edit_data(status="done", progress=30, next=next_url),
        )
        self.assertRedirects(resp, next_url)
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.DONE, 100))

        resp = self.client.post(
            f"/tasks/{self.task.pk}/edit/",
            self._edit_data(next="https://evil.example/"),
        )
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")

    def test_progress_with_next_path_redirects_back_and_unsafe_falls_back(self):
        self.client.force_login(self.member)
        next_url = f"/initiatives/{self.init.pk}/tasks/?status=in_progress"
        resp = self.client.post(
            f"/tasks/{self.task.pk}/progress/",
            {"status": "in_progress", "progress": 40, "note": "", "next": next_url},
        )
        self.assertRedirects(resp, next_url)
        resp = self.client.post(
            f"/tasks/{self.task.pk}/progress/",
            {"status": "done", "progress": 40, "note": "", "next": "//evil.example/"},
        )
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.DONE, 100))

    def test_task_list_uses_compact_drawer_rows_and_ellipsis_title(self):
        self.client.force_login(self.owner)
        resp = self.client.get(f"/initiatives/{self.init.pk}/tasks/")
        self.assertContains(resp, "task-table")
        self.assertContains(resp, "task-row-title")
        self.assertContains(resp, "data-task-drawer")
        self.assertContains(resp, f"/tasks/{self.task.pk}/drawer/")
        self.assertContains(resp, f'title="{self.task.title}"')

    def test_initiative_home_leftover_task_opens_drawer(self):
        self.client.force_login(self.member)
        resp = self.client.get(f"/initiatives/{self.init.pk}/")
        self.assertContains(resp, "data-task-drawer")
        self.assertContains(resp, f"/tasks/{self.leftover.pk}/drawer/")
        self.assertContains(resp, "点击任务即可在当前页打开更新抽屉")
