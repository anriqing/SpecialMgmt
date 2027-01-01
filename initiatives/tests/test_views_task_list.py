from datetime import timedelta
from io import BytesIO
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from accounts.models import User
from initiatives.models import Goal, Initiative, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.initiatives import create_initiative


class TaskListViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.a = User.objects.create_user(username="a", password="x")
        self.b = User.objects.create_user(username="b", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        self.goal = Goal.objects.create(initiative=self.init, title="G", created_by=self.owner)
        today = timezone.localdate()
        self.t_overdue = Task.objects.create(initiative=self.init, kind=TaskKind.SUBGOAL, goal=self.goal, title="逾期子目标",
                                             assignee=self.a, status=TaskStatus.IN_PROGRESS, progress=30,
                                             due_date=today - timedelta(days=1), created_by=self.owner)
        self.t_planned = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="计划任务关键字",
                                             assignee=self.b, status=TaskStatus.NOT_STARTED, created_by=self.owner)
        Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="已取消任务",
                            status=TaskStatus.CANCELLED, due_date=today - timedelta(days=1), created_by=self.owner)

    def _titles(self, resp):
        return [t.title for t in resp.context["tasks"]]

    def test_filters(self):
        self.client.force_login(self.a)
        base = f"/initiatives/{self.init.pk}/tasks/"
        self.assertEqual(self._titles(self.client.get(base + "?kind=subgoal")), ["逾期子目标"])
        self.assertEqual(self._titles(self.client.get(base + "?status=in_progress")), ["逾期子目标"])
        self.assertEqual(self._titles(self.client.get(base + f"?assignee={self.b.pk}")), ["计划任务关键字"])
        self.assertEqual(self._titles(self.client.get(base + "?overdue=1")), ["逾期子目标"])
        self.assertEqual(self._titles(self.client.get(base + "?q=关键字")), ["计划任务关键字"])
        self.assertEqual(self._titles(self.client.get(base + f"?goal={self.goal.pk}")), ["逾期子目标"])
        self.assertEqual(
            set(self._titles(self.client.get(base + "?goal=none"))),
            {"计划任务关键字", "已取消任务"},
        )
        self.assertEqual(len(self._titles(self.client.get(base + "?kind=bogus&status=bogus&assignee=abc&goal=bogus"))), 3)
        resp = self.client.get(base)
        self.assertContains(resp, "data-auto-filter")
        self.assertContains(resp, "更改条件后自动筛选")

    def test_anonymous_redirected(self):
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/tasks/").status_code, 302)

    def test_upcoming_filter_returns_only_active_tasks_in_reminder_window(self):
        today = timezone.localdate()
        Task.objects.create(
            initiative=self.init,
            kind=TaskKind.OTHER,
            title="临期任务",
            status=TaskStatus.IN_PROGRESS,
            due_date=today + timedelta(days=1),
            created_by=self.owner,
        )
        Task.objects.create(
            initiative=self.init,
            kind=TaskKind.OTHER,
            title="已完成但日期在窗口内",
            status=TaskStatus.DONE,
            due_date=today,
            created_by=self.owner,
        )
        Task.objects.create(
            initiative=self.init,
            kind=TaskKind.OTHER,
            title="较晚任务",
            status=TaskStatus.NOT_STARTED,
            due_date=today + timedelta(days=10),
            created_by=self.owner,
        )
        self.client.force_login(self.a)
        resp = self.client.get(f"/initiatives/{self.init.pk}/tasks/?upcoming=1")
        self.assertEqual(self._titles(resp), ["临期任务"])
        self.assertContains(resp, 'id="filter_upcoming"')
        self.assertContains(resp, "checked")

    def test_board_view_renders_columns_cards_and_preserves_filters(self):
        self.client.force_login(self.a)
        base = f"/initiatives/{self.init.pk}/tasks/"
        resp = self.client.get(base + "?view=board&status=in_progress")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["current_view"], "board")
        self.assertEqual(resp.context["result_count"], 1)
        self.assertContains(resp, 'data-board-root')
        self.assertContains(resp, 'data-board-column="not_started"')
        self.assertContains(resp, 'data-board-column="in_progress"')
        self.assertContains(resp, 'data-board-column="done"')
        self.assertContains(resp, 'data-board-column="cancelled"')
        self.assertContains(resp, f'data-board-task-id="{self.t_overdue.pk}"')
        self.assertContains(resp, 'draggable="true"')
        self.assertNotContains(resp, f'data-board-task-id="{self.t_planned.pk}"')
        self.assertContains(resp, f"view=board")
        self.assertContains(resp, "status=in_progress")

        resp = self.client.get(base + "?view=board")
        self.assertEqual(sum(len(column["tasks"]) for column in resp.context["board_columns"]), 3)
        card_permissions = {
            task.pk: task.board_can_update
            for column in resp.context["board_columns"]
            for task in column["tasks"]
        }
        self.assertTrue(card_permissions[self.t_overdue.pk])
        self.assertFalse(card_permissions[self.t_planned.pk])

    def test_calendar_view_renders_month_grid_and_navigation(self):
        today = timezone.localdate()
        self.client.force_login(self.a)
        base = f"/initiatives/{self.init.pk}/tasks/"
        resp = self.client.get(base + "?view=calendar")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["current_view"], "calendar")
        self.assertEqual(resp.context["calendar_month_label"], f"{today.year}年{today.month}月")
        self.assertContains(resp, 'class="calendar-grid"')
        self.assertContains(resp, "calendar-weekday")
        self.assertContains(resp, "逾期子目标")
        self.assertContains(resp, "另有 1 项任务未设置截止日期")
        self.assertContains(resp, "view=calendar")
        self.assertContains(resp, "month=")
        self.assertEqual(resp.context["calendar_undated_count"], 1)

        month_param = resp.context["calendar_month_param"]
        resp = self.client.get(base + f"?view=calendar&month={month_param}&status=in_progress")
        self.assertEqual(resp.context["result_count"], 1)
        self.assertContains(resp, "逾期子目标")
        self.assertNotContains(resp, "计划任务关键字")

    def test_export_respects_filters_and_is_xlsx(self):
        self.client.force_login(self.a)
        resp = self.client.get(f"/initiatives/{self.init.pk}/tasks/export/?status=in_progress")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn("attachment;", resp["Content-Disposition"])
        ws = load_workbook(BytesIO(resp.content)).active
        rows = list(ws.iter_rows(values_only=True))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][2], "逾期子目标")
