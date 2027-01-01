from datetime import timedelta

from flask_app.extensions import db
from flask_app.models import Membership, Role
from flask_app.models.common import local_today
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative, set_archived
from flask_app.services.tasks import create_task, update_task_progress
from flask_app.models import TaskStatus


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    initiative = create_initiative(actor=admin, name="统计专项A", owner_ids=[owner.id])
    db_session.add(Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER))
    db_session.commit()
    today = local_today()
    overdue = create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="逾期关注任务",
        assignee=member,
        due_date=today - timedelta(days=2),
    )
    update_task_progress(
        task=overdue, actor=member, status=TaskStatus.IN_PROGRESS, progress=20
    )
    create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="临期关注任务",
        assignee=member,
        due_date=today + timedelta(days=1),
    )
    archived = create_initiative(actor=admin, name="归档统计专项", owner_ids=[owner.id])
    set_archived(initiative=archived, actor=admin, archived=True)
    return {"admin": admin, "owner": owner, "member": member, "initiative": initiative}


def test_overview_requires_login(db_session, client):
    assert client.get("/overview/").status_code == 302


def test_overview_page_metrics_and_tables(db_session, client):
    world = _world(db_session)
    _login(client, "member")
    resp = client.get("/overview/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    for text in (
        "统计与管理",
        "统计专项A",
        "成员任务负载",
        "近期关注任务",
        "逾期关注任务",
        "临期关注任务",
        "data-task-drawer",
        f"/initiatives/{world['initiative'].id}/tasks/?overdue=1",
        f"/initiatives/{world['initiative'].id}/tasks/?status=in_progress",
        "/tasks/",
    ):
        assert text in html
    assert "归档统计专项" not in html


def test_overview_no_active_initiatives(db_session, client):
    world = _world(db_session)
    world["initiative"].is_archived = True
    db_session.commit()
    _login(client, "member")
    html = client.get("/overview/").get_data(as_text=True)
    assert "暂无进行中的专项" in html
