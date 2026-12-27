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
        self.assertEqual(len(self._titles(self.client.get(base + "?kind=bogus&status=bogus&assignee=abc"))), 3)

    def test_anonymous_redirected(self):
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/tasks/").status_code, 302)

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
