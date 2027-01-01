from datetime import date

from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Membership,
    Role,
    Task,
    TaskKind,
    TaskStatus,
)
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative, set_archived
from flask_app.services.tasks import create_task, update_task_progress


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    other = create_user("other", password="x")
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    db_session.add_all(
        [
            Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER),
            Membership(initiative_id=initiative.id, user_id=other.id, role=Role.MEMBER),
        ]
    )
    db_session.commit()
    task = create_task(
        initiative=initiative,
        actor=owner,
        kind=TaskKind.OTHER,
        title="任务甲",
        description="说明",
        assignee=member,
        due_date=date(2027, 1, 10),
    )
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "other": other,
        "initiative": initiative,
        "task": task,
    }


def test_detail_shows_task_timeline_and_filters(db_session, client):
    w = _world(db_session)
    update_task_progress(
        task=w["task"],
        actor=w["member"],
        status=TaskStatus.IN_PROGRESS,
        progress=50,
        note="完成 <b>初稿</b> 并评审",
    )
    _login(client, "member")
    resp = client.get(f"/tasks/{w['task'].id}/")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    for text in (
        "任务甲",
        "task-detail-layout",
        "data-timeline-root",
        'data-timeline-filter="all"',
        'data-timeline-filter="progress"',
        'data-timeline-filter="change"',
        'data-timeline-filter="attachment"',
        'data-timeline-kind="progress"',
        "tl-badge--progress",
        "进展更新",
        '<span class="tl-entity">「任务甲」</span>',
        "tl-note-label",
        "完成 &lt;b&gt;初稿&lt;/b&gt; 并评审",
        "tl-change-field",
        "tl-change-new",
    ):
        assert text in html
    assert "完成 <b>初稿</b> 并评审" not in html


def test_assignee_updates_progress_and_redirects(db_session, client):
    w = _world(db_session)
    _login(client, "member")
    resp = client.post(
        f"/tasks/{w['task'].id}/progress/",
        data={"status": "in_progress", "progress": 40, "note": "进行中"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/tasks/{w['task'].id}/"
    db_session.refresh(w["task"])
    assert (w["task"].status, w["task"].progress) == (TaskStatus.IN_PROGRESS, 40)
    log = sorted(
        db_session.scalars(
            db.select(ActivityLog).where(
                ActivityLog.entity_type == "task",
                ActivityLog.entity_id == w["task"].id,
            )
        ).all(),
        key=lambda item: item.id,
    )[-1]
    assert log.note == "进行中"


def test_progress_next_my_redirect_and_permissions(db_session, client):
    w = _world(db_session)
    _login(client, "member")
    resp = client.post(
        f"/tasks/{w['task'].id}/progress/",
        data={"status": "in_progress", "progress": 10, "note": "", "next": "my"},
    )
    assert resp.headers["Location"] == "/my-tasks/"
    client.post("/logout/")
    _login(client, "other")
    assert client.post(
        f"/tasks/{w['task'].id}/progress/",
        data={"status": "in_progress", "progress": 10},
    ).status_code == 403


def test_invalid_progress_shows_error_and_keeps_values(db_session, client):
    w = _world(db_session)
    _login(client, "member")
    resp = client.post(
        f"/tasks/{w['task'].id}/progress/",
        data={"status": "in_progress", "progress": 150},
        follow_redirects=True,
    )
    assert "100" in resp.get_data(as_text=True)
    db_session.refresh(w["task"])
    assert w["task"].progress == 0


def test_owner_edits_task_member_gets_403_and_deactivated_assignee_kept(db_session, client):
    w = _world(db_session)
    url = f"/tasks/{w['task'].id}/edit/"
    _login(client, "member")
    assert client.post(url, data={"title": "改名"}).status_code == 403
    client.post("/logout/")
    _login(client, "owner")
    data = {
        "title": "新标题",
        "description": "说明",
        "goal": "0",
        "assignee": str(w["other"].id),
        "priority": "medium",
        "due_date": "2027-01-10",
        "status": "in_progress",
        "progress": "20",
    }
    resp = client.post(url, data=data)
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/tasks/{w['task'].id}/"
    db_session.refresh(w["task"])
    assert (w["task"].title, w["task"].assignee_id) == ("新标题", w["other"].id)
    assert db_session.scalar(
        db.select(Membership.id).where(
            Membership.initiative_id == w["initiative"].id, Membership.user_id == w["other"].id
        )
    )

    w["member"].is_active = False
    db_session.commit()
    deactivated_task = create_task(
        initiative=w["initiative"],
        actor=w["owner"],
        kind=TaskKind.OTHER,
        title="停用负责人任务",
        assignee=w["member"],
    )
    deactivated_url = f"/tasks/{deactivated_task.id}/edit/"
    html = client.get(deactivated_url).get_data(as_text=True)
    assert "已停用" in html
    assert f'value="{w["member"].id}"' in html
    data2 = dict(data, title="只改标题", assignee=str(w["member"].id), status="not_started", progress="0")
    resp = client.post(deactivated_url, data=data2)
    assert resp.status_code == 302
    db_session.refresh(deactivated_task)
    assert (deactivated_task.title, deactivated_task.assignee_id) == ("只改标题", w["member"].id)
    logs = db_session.scalars(
        db.select(ActivityLog).where(
            ActivityLog.entity_type == "task", ActivityLog.entity_id == deactivated_task.id
        )
    ).all()
    assert not any(log.action == "assigned" for log in logs)
    assert any(log.action == "updated" for log in logs)


def test_owner_creates_other_task_and_member_gets_403(db_session, client):
    w = _world(db_session)
    url = f"/initiatives/{w['initiative'].id}/tasks/new/"
    _login(client, "member")
    data = {
        "title": "x",
        "description": "",
        "goal": "0",
        "assignee": "0",
        "priority": "medium",
        "due_date": "",
    }
    assert client.post(url, data=data).status_code == 403
    client.post("/logout/")
    _login(client, "owner")
    resp = client.post(
        url,
        data={
            "title": "手动任务",
            "description": "",
            "goal": "0",
            "assignee": str(w["member"].id),
            "priority": "high",
            "due_date": "",
        },
    )
    task = db_session.scalar(db.select(Task).where(Task.title == "手动任务"))
    assert task is not None
    assert resp.headers["Location"] == f"/tasks/{task.id}/"
    assert (task.kind, task.priority) == (TaskKind.OTHER, "high")


def test_archived_initiative_blocks_edit_page(db_session, client):
    w = _world(db_session)
    set_archived(initiative=w["initiative"], actor=w["admin"], archived=True)
    _login(client, "owner")
    assert client.get(f"/tasks/{w['task'].id}/edit/").status_code == 403
