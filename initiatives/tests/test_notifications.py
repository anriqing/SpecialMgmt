from datetime import date
from django.core import mail
from django.test import TestCase, override_settings
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, TaskKind
from initiatives.services.tasks import create_task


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
