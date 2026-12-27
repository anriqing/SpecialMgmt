from django.test import TestCase
from django.utils import timezone
from accounts.models import User
from initiatives.models import Goal, Initiative, Meeting, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.initiatives import create_initiative
from initiatives.services.meetings import save_meeting
from initiatives.services.tasks import update_task_progress


class MeetingViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def _post(self, **over):
        data = {"title": "启动会", "held_at": "2026-12-01T09:30", "location": "3楼", "host": self.owner.pk,
                "attendees": [self.owner.pk, self.member.pk], "other_attendees": "", "content": "正文",
                "conclusions": "结论1",
                "leftover_id": [""], "leftover_title": ["补充方案"], "leftover_description": [""],
                "leftover_assignee": [str(self.member.pk)], "leftover_due_date": ["2027-01-10"]}
        data.update(over)
        return data

    def test_owner_creates_meeting_with_leftover_and_sees_detail(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post())
        m = Meeting.objects.get(initiative=self.init, title="启动会")
        self.assertRedirects(resp, f"/meetings/{m.pk}/")
        self.assertEqual(m.leftover_tasks.get().kind, TaskKind.LEFTOVER)
        resp = self.client.get(f"/meetings/{m.pk}/")
        self.assertContains(resp, "结论1")
        self.assertContains(resp, "补充方案")
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/meetings/").status_code, 200)

    def test_leftover_can_be_set_as_subgoal_and_shown_once(self):
        goal = Goal.objects.create(initiative=self.init, title="接口优化", created_by=self.owner)
        self.client.force_login(self.owner)
        resp = self.client.post(
            f"/initiatives/{self.init.pk}/meetings/new/",
            self._post(leftover_goal=[str(goal.pk)]),
        )
        m = Meeting.objects.get(initiative=self.init, title="启动会")
        self.assertRedirects(resp, f"/meetings/{m.pk}/")
        t = m.leftover_tasks.get()
        self.assertEqual((t.kind, t.goal_id, t.meeting_id), (TaskKind.SUBGOAL, goal.pk, m.pk))

        tasks_resp = self.client.get(f"/initiatives/{self.init.pk}/tasks/")
        self.assertEqual([x.pk for x in tasks_resp.context["tasks"]], [t.pk])
        goals_resp = self.client.get(f"/initiatives/{self.init.pk}/goals/")
        self.assertContains(goals_resp, "补充方案")
        edit_resp = self.client.get(f"/meetings/{m.pk}/edit/")
        self.assertContains(edit_resp, f'<option value="{goal.pk}" selected>')

    def test_member_cannot_create_or_edit(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/meetings/new/").status_code, 403)
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post()).status_code, 403)

    def test_meeting_list_auto_filters_by_keyword_scope_and_host(self):
        owner_meeting = Meeting.objects.create(
            initiative=self.init,
            title="启动会",
            held_at=timezone.now(),
            location="3楼",
            conclusions="结论",
            host=self.owner,
            created_by=self.owner,
        )
        Meeting.objects.create(
            initiative=self.init,
            title="复盘会",
            held_at=timezone.now(),
            conclusions="其他结论",
            host=self.member,
            created_by=self.owner,
        )
        Task.objects.create(
            initiative=self.init,
            kind=TaskKind.LEFTOVER,
            meeting=owner_meeting,
            title="遗留任务",
            created_by=self.owner,
        )
        self.client.force_login(self.owner)
        base = f"/initiatives/{self.init.pk}/meetings/"

        resp = self.client.get(base + "?scope=leftover")
        self.assertEqual([m.title for m in resp.context["meetings"]], ["启动会"])
        self.assertContains(resp, "1 项")

        resp = self.client.get(base + "?scope=hosted")
        self.assertEqual([m.title for m in resp.context["meetings"]], ["启动会"])

        resp = self.client.get(base + "?q=复盘")
        self.assertEqual([m.title for m in resp.context["meetings"]], ["复盘会"])
        self.assertContains(resp, "data-auto-filter")
        self.assertContains(resp, "更改条件后自动筛选")

    def test_edit_updates_leftover_and_adds_new_without_resetting_progress(self):
        self.client.force_login(self.owner)
        self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post())
        m = Meeting.objects.get(initiative=self.init, title="启动会")
        t = m.leftover_tasks.get()
        update_task_progress(task=t, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=50)
        data = self._post(conclusions="结论2",
                          leftover_id=[str(t.pk), ""], leftover_title=["修改后", "新增项"],
                          leftover_description=["", ""], leftover_assignee=["", ""], leftover_due_date=["", ""])
        resp = self.client.post(f"/meetings/{m.pk}/edit/", data)
        self.assertRedirects(resp, f"/meetings/{m.pk}/")
        t.refresh_from_db()
        self.assertEqual((t.title, t.progress, t.status, t.assignee_id), ("修改后", 50, TaskStatus.IN_PROGRESS, None))
        self.assertEqual(m.leftover_tasks.count(), 2)

    def test_foreign_leftover_id_rerenders_with_error(self):
        self.client.force_login(self.owner)
        self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post(title="另一场"))
        foreign = Meeting.objects.get(title="另一场").leftover_tasks.get()
        data = self._post(leftover_id=["", str(foreign.pk)], leftover_title=["新行", "偷改"])
        resp = self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", data)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Task.objects.filter(title="新行").exists())
        foreign.refresh_from_db()
        self.assertEqual(foreign.title, "补充方案")

    def test_blank_conclusions_or_bad_leftover_row_shows_form_error(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post(conclusions=""))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Meeting.objects.count(), 0)
        resp = self.client.post(f"/initiatives/{self.init.pk}/meetings/new/",
                                self._post(leftover_id=[str(999999)], leftover_title=["x"], leftover_description=[""],
                                           leftover_assignee=[""], leftover_due_date=[""]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Meeting.objects.count(), 0)

    def test_edit_keeps_deactivated_host_attendee_and_leftover_assignee(self):
        self.client.force_login(self.owner)
        self.client.post(
            f"/initiatives/{self.init.pk}/meetings/new/",
            self._post(host=self.member.pk, title="停用前"),
        )
        m = Meeting.objects.get(initiative=self.init, title="停用前")
        t = m.leftover_tasks.get()
        self.member.is_active = False
        self.member.save(update_fields=["is_active"])
        resp = self.client.get(f"/meetings/{m.pk}/edit/")
        self.assertContains(resp, "已停用")
        resp = self.client.post(
            f"/meetings/{m.pk}/edit/",
            self._post(title="停用后", host=self.member.pk,
                       attendees=[self.owner.pk, self.member.pk],
                       leftover_id=[str(t.pk)], leftover_title=["补充方案"],
                       leftover_description=[""], leftover_assignee=[str(self.member.pk)],
                       leftover_due_date=["2027-01-10"]),
        )
        self.assertRedirects(resp, f"/meetings/{m.pk}/")
        m.refresh_from_db()
        t.refresh_from_db()
        self.assertEqual((m.title, m.host_id), ("停用后", self.member.pk))
        self.assertEqual(set(m.attendees.values_list("pk", flat=True)), {self.owner.pk, self.member.pk})
        self.assertEqual(t.assignee_id, self.member.pk)
