from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.initiatives import set_archived
from initiatives.services.tasks import create_task, update_task, update_task_progress


class MyTasksViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.me = User.objects.create_user(username="me", password="x")
        self.other = User.objects.create_user(username="other", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        today = timezone.localdate()
        self.t_overdue = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="逾期项",
                                     assignee=self.me, due_date=today - timedelta(days=1))
        update_task_progress(task=self.t_overdue, actor=self.me, status=TaskStatus.IN_PROGRESS, progress=30)
        self.t_upcoming = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="临期项",
                                      assignee=self.me, due_date=today + timedelta(days=1))
        self.t_other = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="普通项",
                                   assignee=self.me)
        self.t_done = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="完成项",
                                  assignee=self.me)
        update_task_progress(task=self.t_done, actor=self.me, status=TaskStatus.DONE, progress=100)
        self.t_cancelled = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="取消项",
                                       assignee=self.me)
        update_task(task=self.t_cancelled, actor=self.owner, status=TaskStatus.CANCELLED)
        create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="别人的任务", assignee=self.other)
        archived = Initiative.objects.create(name="归档", created_by=self.admin)
        Membership.objects.create(initiative=archived, user=self.owner, role=Role.OWNER)
        self.t_archived = create_task(initiative=archived, actor=self.owner, kind=TaskKind.OTHER, title="归档项",
                                      assignee=self.me)

    def _titles(self, tasks):
        return [t.title for t in tasks]

    def test_default_groups_and_exclusions(self):
        set_archived(initiative=self.t_archived.initiative, actor=self.admin, archived=True)
        self.client.force_login(self.me)
        resp = self.client.get("/my-tasks/")
        self.assertEqual(self._titles(resp.context["overdue"]), ["逾期项"])
        self.assertEqual(self._titles(resp.context["upcoming"]), ["临期项"])
        self.assertEqual(self._titles(resp.context["other"]), ["普通项"])
        self.assertEqual(resp.context["done"], [])
        self.assertNotContains(resp, "完成项")
        self.assertNotContains(resp, "取消项")
        self.assertNotContains(resp, "归档项")
        self.assertNotContains(resp, "别人的任务")

    def test_show_all_includes_done_only(self):
        self.client.force_login(self.me)
        resp = self.client.get("/my-tasks/?show=all")
        self.assertEqual(self._titles(resp.context["done"]), ["完成项"])
        self.assertNotContains(resp, "取消项")

    def test_inline_form_posts_with_next_my(self):
        self.client.force_login(self.me)
        resp = self.client.post(f"/tasks/{self.t_other.pk}/progress/",
                                {"status": "in_progress", "progress": 20, "note": "开始", "next": "my"})
        self.assertRedirects(resp, "/my-tasks/")

    def test_quick_group_filter_and_keyword_filter(self):
        self.client.force_login(self.me)
        resp = self.client.get("/my-tasks/?group=done")
        self.assertEqual(self._titles(resp.context["done"]), ["完成项"])
        self.assertEqual(resp.context["overdue"], [])
        self.assertContains(resp, "完成项")
        self.assertNotContains(resp, "逾期项")

        resp = self.client.get("/my-tasks/?group=overdue")
        self.assertEqual(self._titles(resp.context["overdue"]), ["逾期项"])
        self.assertEqual(resp.context["done"], [])
        self.assertNotContains(resp, "完成项")

        resp = self.client.get("/my-tasks/?q=普通")
        self.assertEqual(self._titles(resp.context["other"]), ["普通项"])
        self.assertEqual(resp.context["overdue"], [])
        self.assertEqual(resp.context["stats"]["total"], 1)
        self.assertContains(resp, "data-auto-filter")
        self.assertContains(resp, "更改条件后自动筛选")
