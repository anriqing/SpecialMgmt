from datetime import timedelta
from io import BytesIO
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from accounts.models import User
from initiatives.models import Goal, Initiative, Meeting, Priority, Task, TaskKind, TaskStatus
from initiatives.services.exports import TASK_EXPORT_HEADERS, export_tasks_xlsx


class ExportTests(TestCase):
    def test_headers_and_row_values(self):
        admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        assignee = User.objects.create_user(username="zhang", password="x", display_name="张三")
        init = Initiative.objects.create(name="专项A", created_by=admin)
        goal = Goal.objects.create(initiative=init, title="目标一", created_by=admin)
        meeting = Meeting.objects.create(initiative=init, title="启动会", held_at=timezone.now(),
                                         conclusions="c", created_by=admin)
        today = timezone.localdate()
        Task.objects.create(initiative=init, kind=TaskKind.SUBGOAL, goal=goal, title="子目标1", assignee=assignee,
                            status=TaskStatus.IN_PROGRESS, progress=60, priority=Priority.HIGH,
                            due_date=today - timedelta(days=1), created_by=admin)
        Task.objects.create(initiative=init, kind=TaskKind.LEFTOVER, meeting=meeting, title="遗留1", created_by=admin)
        ws = load_workbook(BytesIO(export_tasks_xlsx(Task.objects.select_related(
            "initiative", "goal", "meeting", "assignee").order_by("id")))).active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        self.assertEqual(rows[0], TASK_EXPORT_HEADERS)
        self.assertEqual(len(rows), 3)
        r1, r2 = rows[1], rows[2]
        self.assertEqual(r1[:7], ["专项A", "子目标", "子目标1", "目标一", None, "张三", "进行中"])
        self.assertEqual(r1[7:11], [60, "高", (today - timedelta(days=1)).isoformat(), "是"])
        self.assertEqual(r2[:6], ["专项A", "遗留事项", "遗留1", None, "启动会", None])
        self.assertEqual(r2[10], "否")
