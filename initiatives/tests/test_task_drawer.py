from datetime import date

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from initiatives.models import Meeting, Membership, Role, TaskKind, TaskStatus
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

    def test_owner_drawer_renders_edit_form_with_safe_next(self):
        self.client.force_login(self.owner)
        next_url = f"/initiatives/{self.init.pk}/tasks/?status=in_progress"
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/?next={next_url}")
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "initiatives/_task_drawer.html")
        self.assertContains(resp, "保存更新")
        self.assertContains(resp, "data-progress-control")
        self.assertContains(resp, f'action="/tasks/{self.task.pk}/edit/"')
        self.assertContains(resp, f'name="next" value="{next_url}"')
        self.assertContains(resp, "进展记录")
        self.assertContains(resp, "暂无进展记录")
        self.assertTrue(resp.context["can_edit"])
        self.assertIsNotNone(resp.context["edit_form"])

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

    def test_assignee_drawer_renders_progress_form_only(self):
        self.client.force_login(self.member)
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "更新进展")
        self.assertContains(resp, f'action="/tasks/{self.task.pk}/progress/"')
        self.assertNotContains(resp, "保存更新")
        self.assertFalse(resp.context["can_edit"])
        self.assertTrue(resp.context["can_update"])

    def test_outsider_drawer_is_read_only_and_unsafe_next_is_ignored(self):
        self.client.force_login(self.outsider)
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/?next=//evil.example/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "打开完整任务页")
        self.assertNotContains(resp, "更新进展")
        self.assertNotContains(resp, "保存更新")
        self.assertEqual(resp.context["return_to"], f"/initiatives/{self.init.pk}/tasks/")

    def test_drawer_requires_login(self):
        resp = self.client.get(f"/tasks/{self.task.pk}/drawer/")
        self.assertEqual(resp.status_code, 302)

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
