from datetime import timedelta

from django.core import mail
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from initiatives.models import TaskComment, TaskKind, TaskStatus
from initiatives.services.comments import add_comment, toggle_watcher
from initiatives.services.initiatives import create_initiative
from initiatives.services.tasks import create_task, update_task, update_task_progress


class CommentServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x", email="owner@example.com")
        self.member = User.objects.create_user(username="member", password="x", email="member@example.com")
        self.watcher = User.objects.create_user(username="watcher", password="x", email="watcher@example.com")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = create_initiative(actor=self.admin, name="讨论专项", owner_ids=[self.owner.pk])
        from initiatives.models import Membership, Role

        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.task = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="讨论测试任务",
            assignee=self.member,
            due_date=timezone.localdate() + timedelta(days=5),
        )

    def test_add_comment_and_reply_flatten_to_root_and_auto_watch(self):
        root = add_comment(task=self.task, actor=self.member, content="  第一条评论  ")
        self.assertEqual(root.content, "第一条评论")
        self.assertTrue(self.task.watchers.filter(pk=self.member.pk).exists())

        reply = add_comment(task=self.task, actor=self.owner, content="回复第一条", parent=root)
        self.assertEqual(reply.parent_id, root.pk)
        nested = add_comment(task=self.task, actor=self.member, content="回复的回复", parent=reply)
        self.assertEqual(nested.parent_id, root.pk)

        other_task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="另一个任务")
        with self.assertRaises(ValidationError):
            add_comment(task=self.task, actor=self.member, content="非法", parent=TaskComment.objects.create(
                task=other_task, author=self.owner, content="别的评论"
            ))
        with self.assertRaises(ValidationError):
            add_comment(task=self.task, actor=self.member, content="   ")
        with self.assertRaises(ValidationError):
            add_comment(task=self.task, actor=self.member, content="x" * 2001)

    def test_watcher_toggle(self):
        self.assertFalse(self.task.watchers.filter(pk=self.owner.pk).exists())
        self.assertTrue(toggle_watcher(task=self.task, user=self.owner))
        self.assertTrue(self.task.watchers.filter(pk=self.owner.pk).exists())
        self.assertFalse(toggle_watcher(task=self.task, user=self.owner))
        self.assertFalse(self.task.watchers.filter(pk=self.owner.pk).exists())


@override_settings(
    EMAIL_ENABLED=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SITE_URL="http://sm.internal:8000",
)
class CommentNotificationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x", email="owner@example.com")
        self.member = User.objects.create_user(username="member", password="x", email="member@example.com")
        self.watcher = User.objects.create_user(username="watcher", password="x", email="watcher@example.com")
        self.init = create_initiative(actor=self.admin, name="通知专项", owner_ids=[self.owner.pk])
        from initiatives.models import Membership, Role

        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.task = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="通知测试任务",
            assignee=self.member,
        )
        self.task.watchers.add(self.owner, self.watcher)
        mail.outbox.clear()

    def test_comment_notifies_watchers_and_mentions_without_duplicate(self):
        add_comment(task=self.task, actor=self.owner, content="请 @member 确认方案")
        recipients = sorted(address for message in mail.outbox for address in message.to)
        self.assertEqual(recipients, ["member@example.com", "watcher@example.com"])
        subjects = {message.to[0]: message.subject for message in mail.outbox}
        self.assertIn("提及", subjects["member@example.com"])
        self.assertIn("评论", subjects["watcher@example.com"])
        self.assertTrue(self.task.watchers.filter(pk=self.owner.pk).exists())

    def test_reply_notifies_watchers_and_progress_update_notifies_watcher(self):
        root = add_comment(task=self.task, actor=self.member, content="根评论")
        mail.outbox.clear()
        add_comment(task=self.task, actor=self.member, content="补充回复", parent=root)
        recipients = sorted(address for message in mail.outbox for address in message.to)
        self.assertEqual(recipients, ["owner@example.com", "watcher@example.com"])
        self.assertTrue(all("回复" in message.subject for message in mail.outbox))

        mail.outbox.clear()
        update_task_progress(
            task=self.task,
            actor=self.member,
            status=TaskStatus.IN_PROGRESS,
            progress=30,
            note="进展更新说明",
        )
        recipients = sorted(address for message in mail.outbox for address in message.to)
        self.assertEqual(recipients, ["owner@example.com", "watcher@example.com"])
        mail.outbox.clear()
        update_task(task=self.task, actor=self.owner, title="通知测试任务改名")
        # 普通字段更新也应通知关注人
        self.assertTrue(mail.outbox)
        self.assertTrue(any("任务更新" in message.subject for message in mail.outbox))


class CommentViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="评论视图专项", owner_ids=[self.owner.pk])
        from initiatives.models import Membership, Role

        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.task = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="评论视图任务",
            assignee=self.member,
        )
        self.detail_url = reverse("task_detail", args=[self.task.pk])
        self.comment_url = reverse("task_comment_add", args=[self.task.pk])
        self.watch_url = reverse("task_watch_toggle", args=[self.task.pk])

    def test_detail_page_shows_comments_and_owner_can_post_and_watch(self):
        self.client.force_login(self.member)
        resp = self.client.get(self.detail_url)
        self.assertContains(resp, "讨论")
        self.assertContains(resp, "data-comment-form")
        self.assertContains(resp, "关注任务")
        self.assertContains(resp, "data-comment-reply")

        resp = self.client.post(
            self.comment_url,
            {"content": "页面评论 @owner", "parent": "", "next": self.detail_url},
        )
        self.assertRedirects(resp, self.detail_url)
        comment = TaskComment.objects.get(task=self.task)
        self.assertEqual(comment.content, "页面评论 @owner")
        self.assertTrue(self.task.watchers.filter(pk=self.member.pk).exists())

        resp = self.client.post(self.watch_url, {"next": self.detail_url}, follow=True)
        self.assertContains(resp, "已取消关注")
        self.assertFalse(self.task.watchers.filter(pk=self.member.pk).exists())
        resp = self.client.post(self.watch_url, {"next": self.detail_url}, follow=True)
        self.assertContains(resp, "已关注任务")
        self.assertTrue(self.task.watchers.filter(pk=self.member.pk).exists())

    def test_ajax_comment_reply_and_watch_toggle_return_updated_panel(self):
        self.client.force_login(self.member)
        resp = self.client.post(
            self.comment_url,
            {"content": "AJAX 根评论", "parent": "", "next": self.detail_url},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["ok"])
        self.assertIn("AJAX 根评论", payload["html"])
        self.assertTrue(payload["watching"])
        root = TaskComment.objects.get(task=self.task)

        resp = self.client.post(
            self.comment_url,
            {"content": "AJAX 回复", "parent": root.pk, "next": self.detail_url},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertIn("comment-item--reply", payload["html"])
        self.assertIn("AJAX 回复", payload["html"])
        self.assertEqual(payload["message"], "回复已发布")

        resp = self.client.post(
            self.watch_url,
            {"next": self.detail_url},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertFalse(payload["watching"])
        self.assertIn("data-comments-panel", payload["html"])

        resp = self.client.post(
            self.comment_url,
            {"content": "   ", "next": self.detail_url},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("评论内容不能为空", resp.json()["error"])

    def test_drawer_has_comments_tab_and_panel(self):
        self.client.force_login(self.member)
        resp = self.client.get(reverse("task_drawer", args=[self.task.pk]))
        self.assertContains(resp, 'data-drawer-tab="comments"')
        self.assertContains(resp, 'data-drawer-panel="comments"')
        self.assertContains(resp, "data-comments-panel")
        self.assertContains(resp, "data-watch-toggle")
