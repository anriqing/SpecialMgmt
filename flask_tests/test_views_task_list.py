from datetime import timedelta
from io import BytesIO

from openpyxl import load_workbook

from flask_app.extensions import db
from flask_app.models import Goal, Membership, Role, Task, TaskKind, TaskStatus
from flask_app.models.common import local_today
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    a = create_user("a", password="x")
    b = create_user("b", password="x")
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    goal = Goal(initiative=initiative, title="G", created_by=owner)
    db_session.add(goal)
    db_session.flush()
    today = local_today()
    overdue = Task(
        initiative=initiative,
        kind=TaskKind.SUBGOAL,
        goal=goal,
        title="逾期子目标",
        assignee=a,
        status=TaskStatus.IN_PROGRESS,
        progress=30,
        due_date=today - timedelta(days=1),
        created_by=owner,
    )
    planned = Task(
        initiative=initiative,
        kind=TaskKind.OTHER,
        title="计划任务关键字",
        assignee=b,
        status=TaskStatus.NOT_STARTED,
        created_by=owner,
    )
    cancelled = Task(
        initiative=initiative,
        kind=TaskKind.OTHER,
        title="已取消任务",
        status=TaskStatus.CANCELLED,
        due_date=today - timedelta(days=1),
        created_by=owner,
    )
    db_session.add_all([overdue, planned, cancelled])
    db_session.commit()
    return {
        "admin": admin,
        "owner": owner,
        "a": a,
        "b": b,
        "initiative": initiative,
        "goal": goal,
        "overdue": overdue,
        "planned": planned,
    }


def test_filters(db_session, client):
    w = _world(db_session)
    _login(client, "a")
    base = f"/initiatives/{w['initiative'].id}/tasks/"
    html = client.get(base + "?kind=subgoal").get_data(as_text=True)
    assert "逾期子目标" in html and "计划任务关键字" not in html and "已取消任务" not in html
    html = client.get(base + "?status=in_progress").get_data(as_text=True)
    assert "逾期子目标" in html and "计划任务关键字" not in html
    html = client.get(base + f"?assignee={w['b'].id}").get_data(as_text=True)
    assert "计划任务关键字" in html and "逾期子目标" not in html
    html = client.get(base + "?overdue=1").get_data(as_text=True)
    assert "逾期子目标" in html and "已取消任务" not in html
    html = client.get(base + "?q=关键字").get_data(as_text=True)
    assert "计划任务关键字" in html and "逾期子目标" not in html
    html = client.get(base + f"?goal={w['goal'].id}").get_data(as_text=True)
    assert "逾期子目标" in html and "计划任务关键字" not in html
    html = client.get(base + "?goal=none").get_data(as_text=True)
    assert "计划任务关键字" in html and "已取消任务" in html and "逾期子目标" not in html
    html = client.get(base + "?kind=bogus&status=bogus&assignee=abc&goal=bogus").get_data(as_text=True)
    assert "逾期子目标" in html and "计划任务关键字" in html and "已取消任务" in html
    html = client.get(base).get_data(as_text=True)
    assert "data-auto-filter" in html
    assert "更改条件后自动筛选" in html


def test_anonymous_redirected_and_upcoming_filter(db_session, client):
    w = _world(db_session)
    assert client.get(f"/initiatives/{w['initiative'].id}/tasks/").status_code == 302
    today = local_today()
    db_session.add_all(
        [
            Task(
                initiative=w["initiative"],
                kind=TaskKind.OTHER,
                title="临期任务",
                status=TaskStatus.IN_PROGRESS,
                due_date=today + timedelta(days=1),
                created_by=w["owner"],
            ),
            Task(
                initiative=w["initiative"],
                kind=TaskKind.OTHER,
                title="已完成但日期在窗口内",
                status=TaskStatus.DONE,
                due_date=today,
                created_by=w["owner"],
            ),
            Task(
                initiative=w["initiative"],
                kind=TaskKind.OTHER,
                title="较晚任务",
                status=TaskStatus.NOT_STARTED,
                due_date=today + timedelta(days=10),
                created_by=w["owner"],
            ),
        ]
    )
    db_session.commit()
    _login(client, "a")
    html = client.get(f"/initiatives/{w['initiative'].id}/tasks/?upcoming=1").get_data(as_text=True)
    assert "临期任务" in html
    assert "已完成但日期在窗口内" not in html and "较晚任务" not in html
    assert 'id="filter_upcoming"' in html
    assert "checked" in html


def test_board_and_calendar_views(db_session, client):
    w = _world(db_session)
    _login(client, "a")
    base = f"/initiatives/{w['initiative'].id}/tasks/"
    html = client.get(base + "?view=board&status=in_progress").get_data(as_text=True)
    for text in (
        "data-board-root",
        'data-board-column="not_started"',
        'data-board-column="in_progress"',
        'data-board-column="done"',
        'data-board-column="cancelled"',
        f'data-board-task-id="{w["overdue"].id}"',
        'draggable="true"',
        "view=board",
        "status=in_progress",
    ):
        assert text in html
    assert f'data-board-task-id="{w["planned"].id}"' not in html

    html = client.get(base + "?view=calendar").get_data(as_text=True)
    today = local_today()
    assert 'class="calendar-grid"' in html
    assert "calendar-weekday" in html
    assert "逾期子目标" in html
    assert "另有 1 项任务未设置截止日期" in html
    assert "view=calendar" in html and "month=" in html
    assert f"{today.year}年{today.month}月" in html

    html = client.get(base + f"?view=calendar&month={today.year}-{today.month:02d}&status=in_progress").get_data(as_text=True)
    assert "逾期子目标" in html and "计划任务关键字" not in html


def test_export_respects_filters_and_is_xlsx(db_session, client):
    w = _world(db_session)
    _login(client, "a")
    resp = client.get(f"/initiatives/{w['initiative'].id}/tasks/export/?status=in_progress")
    assert resp.status_code == 200
    assert resp.headers["Content-Type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment;" in resp.headers["Content-Disposition"]
    ws = load_workbook(BytesIO(resp.data)).active
    rows = list(ws.iter_rows(values_only=True))
    assert len(rows) == 2
    assert rows[1][2] == "逾期子目标"
