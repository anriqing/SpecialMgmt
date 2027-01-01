from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from initiatives.models import Initiative, Membership, Role, TaskKind, TaskStatus
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.tasks import create_task, update_task_progress


class OverviewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="统计专项A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        today = timezone.localdate()

        self.overdue = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="逾期关注任务",
            assignee=self.member,
            due_date=today - timedelta(days=2),
        )
        update_task_progress(
            task=self.overdue,
            actor=self.member,
            status=TaskStatus.IN_PROGRESS,
            progress=20,
        )
        self.due_soon = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="临期关注任务",
            assignee=self.member,
            due_date=today + timedelta(days=1),
        )
        self.unassigned = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="未分配临期任务",
            due_date=today + timedelta(days=3),
        )
        self.far = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="远期任务",
            assignee=self.member,
            due_date=today + timedelta(days=10),
        )
        self.done = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="近期完成任务",
            assignee=self.member,
        )
        update_task_progress(
            task=self.done,
            actor=self.member,
            status=TaskStatus.DONE,
            progress=100,
        )
        self.old_done = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="早期完成任务",
             assignee=self.member,
        )
        update_task_progress(
            task=self.old_done,
            actor=self.member,
            status=TaskStatus.DONE,
            progress=100,
        )
        Task = self.old_done.__class__
        Task.objects.filter(pk=self.old_done.pk).update(
            completed_at=timezone.now() - timedelta(days=60)
        )
        self.cancelled = create_task(
            initiative=self.init,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="已取消任务",
            assignee=self.member,
            due_date=today - timedelta(days=3),
        )
        update_task_progress(
            task=self.cancelled,
            actor=self.owner,
            status=TaskStatus.CANCELLED,
            progress=0,
        )
        self.archived = create_initiative(actor=self.admin, name="归档统计专项", owner_ids=[self.owner.pk])
        create_task(
            initiative=self.archived,
            actor=self.owner,
            kind=TaskKind.OTHER,
            title="归档逾期任务",
            assignee=self.member,
            due_date=today - timedelta(days=5),
        )
        set_archived(initiative=self.archived, actor=self.admin, archived=True)

    def test_overview_requires_login(self):
        self.assertEqual(self.client.get("/overview/").status_code, 302)

    def test_overview_metrics_and_tables(self):
        self.client.force_login(self.member)
        resp = self.client.get(reverse("overview"))
        self.assertEqual(resp.status_code, 200)
        totals = resp.context["totals"]
        self.assertEqual(totals["active_initiatives"], 1)
        self.assertEqual(totals["open_tasks"], 4)
        self.assertEqual(totals["overdue_tasks"], 1)
        self.assertEqual(totals["due_soon_tasks"], 2)
        self.assertEqual(totals["completed_recent"], 1)

        row = resp.context["initiative_rows"][0]
        self.assertEqual(row["initiative"], self.init)
        self.assertEqual(row["stats"]["total"], 7)
        self.assertEqual(row["stats"]["not_started"], 3)
        self.assertEqual(row["stats"]["in_progress"], 1)
        self.assertEqual(row["stats"]["done"], 2)
        self.assertEqual(row["stats"]["cancelled"], 1)
        self.assertEqual(row["stats"]["overdue"], 1)
        self.assertEqual(row["stats"]["due_soon"], 2)

        member_row = resp.context["member_rows"][0]
        self.assertEqual(
            (member_row["open_count"], member_row["overdue_count"], member_row["due_soon_count"], member_row["done_recent_count"]),
            (3, 1, 1, 1),
        )
        self.assertEqual(resp.context["unassigned"]["open_count"], 1)
        self.assertEqual(resp.context["unassigned"]["due_soon_count"], 1)

        attention = resp.context["attention_tasks"]
        self.assertEqual([task.title for task in attention], ["逾期关注任务", "临期关注任务", "未分配临期任务"])
        self.assertEqual(attention[0].insight_due_state, "overdue")
        self.assertEqual(attention[1].insight_due_state, "due_soon")
        self.assertEqual(resp.context["attention_total"], 3)

        self.assertContains(resp, "统计与管理")
        self.assertContains(resp, "统计专项A")
        self.assertNotContains(resp, "归档统计专项")
        self.assertContains(resp, "成员任务负载")
        self.assertContains(resp, "近期关注任务")
        self.assertContains(resp, "逾期关注任务")
        self.assertContains(resp, "data-task-drawer")
        self.assertContains(resp, f"/initiatives/{self.init.pk}/tasks/?overdue=1")
        self.assertContains(resp, f"/initiatives/{self.init.pk}/tasks/?status=in_progress")

    def test_overview_no_active_initiatives(self):
        self.init.is_archived = True
        self.init.save(update_fields=["is_archived"])
        self.client.force_login(self.member)
        resp = self.client.get(reverse("overview"))
        self.assertContains(resp, "暂无进行中的专项")
        self.assertEqual(resp.context["totals"]["active_initiatives"], 0)
        self.assertEqual(resp.context["attention_tasks"], [])
