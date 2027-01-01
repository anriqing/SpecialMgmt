import os
import shutil
import tempfile
from datetime import date
from io import BytesIO

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, TaskKind, TaskStatus
from initiatives.services.tasks import create_task, update_task_progress


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   SITE_URL="http://sm.internal:8000")
class AssignmentEmailTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.assignee = User.objects.create_user(username="zhang", password="x", display_name="张三",
                                                 email="zhang@example.com")
        self.init = Initiative.objects.create(name="专项A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)

    def test_assignment_email_content_and_auto_membership(self):
        task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="整理清单",
                           assignee=self.assignee, due_date=date(2026, 12, 31))
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["zhang@example.com"])
        self.assertIn("专项A", msg.body)
        self.assertIn("整理清单", msg.body)
        self.assertIn(f"http://sm.internal:8000/tasks/{task.pk}/", msg.body)
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.assignee, role=Role.MEMBER).exists())

    def test_assignment_email_has_styled_html_alternative(self):
        task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="整理清单",
                           assignee=self.assignee, due_date=date(2026, 12, 31))
        msg = mail.outbox[0]
        html_parts = [content for content, mimetype in msg.alternatives if mimetype == "text/html"]
        self.assertEqual(len(html_parts), 1)
        html = html_parts[0]
        self.assertIn("整理清单", html)
        self.assertIn("专项A", html)
        self.assertIn("#eef1f5", html)
        self.assertIn(f"http://sm.internal:8000/tasks/{task.pk}/", html)

    def test_no_email_when_disabled_or_unassigned(self):
        with override_settings(EMAIL_ENABLED=False):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="a", assignee=self.assignee)
        create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="b")
        self.assertEqual(len(mail.outbox), 0)

    def test_progress_mention_sends_email_to_mentioned_member(self):
        self.owner.email = "owner@example.com"
        self.owner.save(update_fields=["email"])
        task = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="提及测试任务",
            assignee=self.assignee,
        )
        mail.outbox.clear()
        update_task_progress(
            task=task,
            actor=self.assignee,
            status=TaskStatus.IN_PROGRESS,
            progress=20,
            note="请 @owner 确认方案",
        )
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["owner@example.com"])
        self.assertIn("提到了你", message.subject)
        self.assertIn("请 @owner 确认方案", message.body)
        self.assertIn(f"/tasks/{task.pk}/", message.body)

    def test_progress_image_mention_email_includes_image_summary_without_base64(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)
        self.owner.email = "owner@example.com"
        self.owner.save(update_fields=["email"])
        task = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="带图进展通知任务",
            assignee=self.assignee,
        )
        mail.outbox.clear()
        buffer = BytesIO()
        Image.new("RGB", (20, 12), (199, 0, 11)).save(buffer, format="PNG")
        image = SimpleUploadedFile("进展.png", buffer.getvalue(), content_type="image/png")
        update_task_progress(
            task=task,
            actor=self.assignee,
            status=TaskStatus.IN_PROGRESS,
            progress=20,
            note="请 @owner 看图",
            images=[image],
        )
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["owner@example.com"])
        self.assertIn("包含 1 张图片", message.body)
        self.assertNotIn("base64", message.body)
        for content, mimetype in message.alternatives:
            if mimetype == "text/html":
                self.assertNotIn("data:image", content)
