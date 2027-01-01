from datetime import timedelta

from flask_app.extensions import db
from flask_app.models import Membership, Role, Task, TaskStatus
from flask_app.models.common import local_today
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative, set_archived
from flask_app.services.tasks import create_task, update_task, update_task_progress


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    me = create_user("me", password="x")
    other = create_user("other", password="x")
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    today = local_today()
    create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="逾期项",
        assignee=me,
        due_date=today - timedelta(days=1),
    )
    overdue = db_session.scalar(db.select(Task).where(Task.title == "逾期项"))
    update_task_progress(
        task=overdue, actor=me, status=TaskStatus.IN_PROGRESS, progress=30
    )
    create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="临期项",
        assignee=me,
        due_date=today + timedelta(days=1),
    )
    create_task(initiative=initiative, actor=owner, kind="other", title="普通项", assignee=me)
    done = create_task(initiative=initiative, actor=owner, kind="other", title="完成项", assignee=me)
    update_task_progress(task=done, actor=me, status=TaskStatus.DONE, progress=100)
    cancelled = create_task(initiative=initiative, actor=owner, kind="other", title="取消项", assignee=me)
    update_task(task=cancelled, actor=owner, status=TaskStatus.CANCELLED)
    create_task(initiative=initiative, actor=owner, kind="other", title="别人的任务", assignee=other)
    archived = create_initiative(actor=admin, name="归档", owner_ids=[owner.id])
    archived_task = create_task(
        initiative=archived, actor=owner, kind="other", title="归档项", assignee=me
    )
    set_archived(initiative=archived, actor=admin, archived=True)
    return {
        "admin": admin,
        "owner": owner,
        "me": me,
        "other": other,
        "initiative": initiative,
        "archived_task": archived_task,
    }


def test_default_groups_and_exclusions(db_session, client):
    _world(db_session)
    _login(client, "me")
    html = client.get("/my-tasks/").get_data(as_text=True)
    for text in ("逾期项", "临期项", "普通项"):
        assert text in html
    for text in ("完成项", "取消项", "归档项", "别人的任务"):
        assert text not in html


def test_show_all_includes_done_only(db_session, client):
    _world(db_session)
    _login(client, "me")
    html = client.get("/my-tasks/?show=all").get_data(as_text=True)
    assert "完成项" in html
    assert "取消项" not in html


def test_inline_form_posts_with_next_my(db_session, client):
    w = _world(db_session)
    other_task = db_session.scalar(db.select(Task).where(Task.title == "普通项"))
    _login(client, "me")
    resp = client.post(
        f"/tasks/{other_task.id}/progress/",
        data={"status": "in_progress", "progress": 20, "note": "开始", "next": "my"},
    )
    assert resp.headers["Location"] == "/my-tasks/"


def test_quick_group_and_keyword_filter(db_session, client):
    _world(db_session)
    _login(client, "me")
    html = client.get("/my-tasks/?group=done").get_data(as_text=True)
    assert "完成项" in html and "逾期项" not in html
    html = client.get("/my-tasks/?group=overdue").get_data(as_text=True)
    assert "逾期项" in html and "完成项" not in html
    html = client.get("/my-tasks/?q=普通").get_data(as_text=True)
    assert "普通项" in html and "逾期项" not in html
    assert "data-auto-filter" in html
    assert "更改条件后自动筛选" in html
