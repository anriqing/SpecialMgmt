from django.contrib.messages import get_messages
from django.test import TestCase
from accounts.models import User
from initiatives.models import Goal, Initiative, Membership, Role, Task, TaskKind
from initiatives.services.initiatives import create_initiative


class GoalViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def test_owner_creates_goal_and_subgoal_and_page_shows_them(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/goals/new/", {"title": "目标一", "description": "d"})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        goal = Goal.objects.get(initiative=self.init, title="目标一")
        resp = self.client.post(f"/initiatives/{self.init.pk}/subgoals/new/", {
            "goal": goal.pk, "title": "子目标1", "description": "", "assignee": self.member.pk,
            "priority": "high", "due_date": "2027-01-15"})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        task = Task.objects.get(initiative=self.init, title="子目标1")
        self.assertEqual((task.kind, task.goal_id, task.assignee_id, task.priority), (TaskKind.SUBGOAL, goal.pk, self.member.pk, "high"))
        resp = self.client.get(f"/initiatives/{self.init.pk}/goals/")
        self.assertContains(resp, "目标一")
        self.assertContains(resp, "子目标1")

    def test_member_cannot_post_or_open_edit(self):
        goal = Goal.objects.create(initiative=self.init, title="G", created_by=self.owner)
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/goals/new/", {"title": "x"}).status_code, 403)
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/subgoals/new/", {"goal": goal.pk, "title": "x"}).status_code, 403)
        self.assertEqual(self.client.get(f"/goals/{goal.pk}/edit/").status_code, 403)

    def test_owner_edits_goal_and_subgoal_goal_from_other_initiative_rejected(self):
        self.client.force_login(self.owner)
        goal = Goal.objects.create(initiative=self.init, title="G", created_by=self.owner)
        other = create_initiative(actor=self.admin, name="B", owner_ids=[self.owner.pk])
        other_goal = Goal.objects.create(initiative=other, title="OG", created_by=self.owner)
        resp = self.client.post(f"/goals/{goal.pk}/edit/", {"title": "G2", "description": ""})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        goal.refresh_from_db()
        self.assertEqual(goal.title, "G2")
        resp = self.client.post(f"/initiatives/{self.init.pk}/subgoals/new/", {"goal": other_goal.pk, "title": "非法"})
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Task.objects.filter(title="非法").exists())

    def test_invalid_goal_flashes_chinese_message_not_field_name(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/goals/new/", {"title": ""}, follow=True)
        flashed = [str(m) for m in get_messages(resp.wsgi_request)]
        self.assertIn("请填写目标名称", flashed)
        self.assertNotIn("title", flashed)

    def test_invalid_subgoal_flashes_chinese_message_not_field_name(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            f"/initiatives/{self.init.pk}/subgoals/new/", {"goal": "", "title": "x"}, follow=True
        )
        flashed = [str(m) for m in get_messages(resp.wsgi_request)]
        self.assertIn("请选择所属目标", flashed)
        self.assertNotIn("goal", flashed)
