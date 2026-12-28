from django.test import TestCase
from django.utils import timezone
from accounts.models import User
from initiatives.models import Goal, Initiative, Meeting, Membership, Role, TaskKind
from initiatives.services.history import log_activity
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.members import add_member
from initiatives.services.tasks import create_task


class InitiativeViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = create_initiative(actor=self.admin, name="降本专项", background="背景说明", owner_ids=[self.owner.pk])
        add_member(initiative=self.init, actor=self.owner, user=self.member)

    def test_login_required(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp["Location"])
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/").status_code, 302)

    def test_any_logged_in_user_can_view_list_and_detail(self):
        create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="零散任务")
        self.client.force_login(self.outsider)
        resp = self.client.get("/")
        self.assertContains(resp, "降本专项")
        resp = self.client.get(f"/initiatives/{self.init.pk}/")
        self.assertContains(resp, "背景说明")
        self.assertEqual(resp.context["stats"]["total"], 1)

    def test_only_admin_can_create_initiative(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get("/initiatives/new/").status_code, 403)
        self.assertEqual(self.client.post("/initiatives/new/", {"name": "x", "owners": [self.owner.pk]}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/initiatives/new/").status_code, 200)
        resp = self.client.post("/initiatives/new/", {"name": "新专项", "background": "b", "owners": [self.owner.pk]})
        new = Initiative.objects.get(name="新专项")
        self.assertRedirects(resp, f"/initiatives/{new.pk}/")
        self.assertTrue(Membership.objects.filter(initiative=new, user=self.owner, role=Role.OWNER).exists())

    def test_owner_edits_member_gets_403(self):
        url = f"/initiatives/{self.init.pk}/edit/"
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {"name": "改名", "background": ""}).status_code, 403)
        self.client.force_login(self.owner)
        resp = self.client.post(url, {"name": "改名", "background": "新背景", "start_date": "", "end_date": ""})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/")
        self.init.refresh_from_db()
        self.assertEqual((self.init.name, self.init.background), ("改名", "新背景"))

    def test_admin_toggles_archive_and_archived_label_shows(self):
        url = f"/initiatives/{self.init.pk}/archive/"
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {"archived": "1"}).status_code, 403)
        self.client.force_login(self.admin)
        resp = self.client.post(url, {"archived": "1"})
        self.assertEqual(resp.status_code, 302)
        self.init.refresh_from_db()
        self.assertTrue(self.init.is_archived)
        self.assertContains(self.client.get("/"), "已归档")
        resp = self.client.post(url, {"archived": "0"})
        self.init.refresh_from_db()
        self.assertFalse(self.init.is_archived)

    def test_admin_updates_owners_and_owner_gets_403(self):
        url = f"/initiatives/{self.init.pk}/owners/"
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {"owners": [self.owner.pk]}).status_code, 403)
        self.client.force_login(self.admin)
        resp = self.client.post(url, {"owners": [self.owner.pk, self.member.pk]})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.member, role=Role.OWNER).exists())

    def test_archived_initiative_detail_shows_label_and_hides_edit_link(self):
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.client.force_login(self.owner)
        resp = self.client.get(f"/initiatives/{self.init.pk}/")
        self.assertContains(resp, "已归档")
        self.assertNotContains(resp, f"/initiatives/{self.init.pk}/edit/")

    def test_task_stats_link_to_auto_filtered_task_list(self):
        create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="统计链接任务")
        self.client.force_login(self.outsider)
        resp = self.client.get(f"/initiatives/{self.init.pk}/")
        base = f"/initiatives/{self.init.pk}/tasks/"
        for href in (
            base,
            base + "?status=not_started",
            base + "?status=in_progress",
            base + "?status=done",
            base + "?status=cancelled",
            base + "?overdue=1",
            base + "?upcoming=1",
        ):
            self.assertContains(resp, f'href="{href}"')
        self.assertContains(resp, "stat-hero stat-link stat-hero-link")
        filtered = self.client.get(base + "?status=not_started")
        self.assertEqual([task.title for task in filtered.context["tasks"]], ["统计链接任务"])

    def test_initiative_list_auto_filters_by_keyword_state_and_role(self):
        archived = create_initiative(actor=self.admin, name="归档专项", owner_ids=[self.owner.pk])
        set_archived(initiative=archived, actor=self.admin, archived=True)
        self.client.force_login(self.member)

        resp = self.client.get("/")
        self.assertContains(resp, "data-auto-filter")
        self.assertEqual({card["initiative"].name for card in resp.context["cards"]}, {"降本专项", "归档专项"})

        resp = self.client.get("/?state=archived")
        self.assertEqual([card["initiative"].name for card in resp.context["cards"]], ["归档专项"])

        resp = self.client.get("/?role=member")
        self.assertEqual([card["initiative"].name for card in resp.context["cards"]], ["降本专项"])

        resp = self.client.get("/?q=背景")
        self.assertEqual([card["initiative"].name for card in resp.context["cards"]], ["降本专项"])

        resp = self.client.get("/?q=不存在的关键字")
        self.assertContains(resp, "暂无符合条件的专项")

    def test_recent_activities_link_to_existing_targets_and_skip_deleted(self):
        goal = Goal.objects.create(initiative=self.init, title="目标甲", created_by=self.owner)
        meeting = Meeting.objects.create(
            initiative=self.init,
            title="例会",
            held_at=timezone.now(),
            conclusions="结论",
            created_by=self.owner,
        )
        task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="动态任务")
        deleted_task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="已删除任务")
        log_activity(initiative=self.init, actor=self.owner, entity=task, action="updated", summary="更新任务「动态任务」")
        log_activity(initiative=self.init, actor=self.owner, entity=goal, action="goal_updated", summary="更新目标「目标甲」")
        log_activity(initiative=self.init, actor=self.owner, entity=meeting, action="meeting_updated", summary="更新会议「例会」")
        log_activity(initiative=self.init, actor=self.owner, entity=deleted_task, action="updated", summary="更新任务「已删除任务」")
        deleted_task_id = deleted_task.pk
        deleted_task.delete()

        self.client.force_login(self.owner)
        resp = self.client.get(f"/initiatives/{self.init.pk}/")
        self.assertContains(resp, f'href="/tasks/{task.pk}/"')
        self.assertContains(resp, f'href="/meetings/{meeting.pk}/"')
        self.assertContains(resp, f'href="/initiatives/{self.init.pk}/goals/#goal-{goal.pk}"')
        self.assertContains(resp, "查看详情")
        self.assertContains(resp, "已删除任务")
        self.assertNotContains(resp, f'href="/tasks/{deleted_task_id}/"')
        self.assertContains(resp, "tl-badge--goal")
        self.assertContains(resp, "tl-entity")

        goals_resp = self.client.get(f"/initiatives/{self.init.pk}/goals/")
        self.assertContains(goals_resp, f'id="goal-{goal.pk}"')
