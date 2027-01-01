from datetime import datetime, timedelta
from io import BytesIO

from openpyxl import load_workbook

from flask_app.extensions import db
from flask_app.models import (
    Goal,
    Initiative,
    Meeting,
    Priority,
    Task,
    TaskKind,
    TaskStatus,
    User,
)
from flask_app.models.common import local_today
from flask_app.services.exports import TASK_EXPORT_HEADERS, export_tasks_xlsx


def test_headers_and_row_values(db_session):
    admin = User(username="admin", password="x", is_staff=True)
    assignee = User(username="zhang", password="x", display_name="张三")
    db_session.add_all([admin, assignee])
    db_session.flush()
    initiative = Initiative(name="专项A", created_by=admin)
    db_session.add(initiative)
    db_session.flush()
    goal = Goal(initiative=initiative, title="目标一", created_by=admin)
    meeting = Meeting(
        initiative=initiative,
        title="启动会",
        held_at=datetime(2027, 1, 1, 10, 0),
        conclusions="c",
        created_by=admin,
    )
    db_session.add_all([goal, meeting])
    db_session.flush()
    today = local_today()
    task1 = Task(
        initiative=initiative,
        kind=TaskKind.SUBGOAL,
        goal=goal,
        title="子目标1",
        assignee=assignee,
        status=TaskStatus.IN_PROGRESS,
        progress=60,
        priority=Priority.HIGH,
        due_date=today - timedelta(days=1),
        created_by=admin,
    )
    task2 = Task(
        initiative=initiative,
        kind=TaskKind.LEFTOVER,
        meeting=meeting,
        title="遗留1",
        created_by=admin,
    )
    db_session.add_all([task1, task2])
    db_session.commit()
    ws = load_workbook(
        BytesIO(
            export_tasks_xlsx(
                [task1, task2]
            )
        )
    ).active
    rows = [list(row) for row in ws.iter_rows(values_only=True)]
    assert rows[0] == TASK_EXPORT_HEADERS
    assert len(rows) == 3
    r1, r2 = rows[1], rows[2]
    assert r1[:7] == ["专项A", "子目标", "子目标1", "目标一", None, "张三", "进行中"]
    assert r1[7:11] == [60, "高", (today - timedelta(days=1)).isoformat(), "是"]
    assert r2[:6] == ["专项A", "遗留事项", "遗留1", None, "启动会", None]
    assert r2[10] == "否"
