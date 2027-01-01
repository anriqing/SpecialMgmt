from datetime import date

from flask_app.extensions import db
from flask_app.models import Membership, Role, TaskStatus
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task, update_task_progress


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    outsider = create_user("outsider", password="x")
    initiative = create_initiative(actor=admin, name="易用性专项", owner_ids=[owner.id])
    db_session.add(Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER))
    db_session.commit()
    task = create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="很长的任务标题用于验证任务列表中不会撑开整行导致横向滚动条出现",
        description="说明",
        assignee=member,
        due_date=date(2027, 1, 10),
    )
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "outsider": outsider,
        "initiative": initiative,
        "task": task,
    }


def test_drawer_requires_login_and_owner_can_edit(db_session, client):
    w = _world(db_session)
    assert client.get(f"/tasks/{w['task'].id}/drawer/").status_code == 302
    _login(client, "owner")
    next_url = f"/initiatives/{w['initiative'].id}/tasks/?status=in_progress"
    resp = client.get(f"/tasks/{w['task'].id}/drawer/?next={next_url}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    for text in (
        "保存更新",
        "data-progress-control",
        "data-drawer-summary",
        'data-drawer-tab="progress"',
        'data-drawer-tab="info"',
        "记录进展",
        "标记完成",
        "data-progress-form",
        f'action="/tasks/{w["task"].id}/edit/"',
        "进展记录",
        "暂无进展记录",
        "data-drawer-tab=\"comments\"",
    ):
        assert text in html
    assert f'name="next" value="{next_url}"' in html
    assert "owner" in html and "member" in html
    assert "outsider" not in html.split("data-drawer-summary")[0]


def test_drawer_progress_history_and_filter_controls(db_session, client):
    w = _world(db_session)
    update_task_progress(
        task=w["task"],
        actor=w["member"],
        status=TaskStatus.IN_PROGRESS,
        progress=55,
        note="已完成首轮走查并同步问题清单",
    )
    for username in ("owner", "member", "outsider"):
        _login(client, username)
        html = client.get(f"/tasks/{w['task'].id}/drawer/").get_data(as_text=True)
        for text in (
            "进展记录",
            "已完成首轮走查并同步问题清单",
            "进展更新",
            "tl-badge--progress",
            "tl-note-label",
            "tl-entity",
            'data-progress-filter="note"',
            'data-progress-filter="changes"',
            "progress-date-group",
            "progress-entry",
        ):
            assert text in html
        client.post("/logout/")


def test_assignee_and_outsider_drawer_permissions(db_session, client):
    w = _world(db_session)
    _login(client, "member")
    html = client.get(f"/tasks/{w['task'].id}/drawer/").get_data(as_text=True)
    assert "记录进展" in html and "标记完成" in html
    assert f'action="/tasks/{w["task"].id}/progress/"' in html
    assert "保存更新" not in html
    client.post("/logout/")
    _login(client, "outsider")
    html = client.get(f"/tasks/{w['task'].id}/drawer/?next=//evil.example/").get_data(as_text=True)
    assert "打开完整任务页" in html
    assert "仅负责人、Owner 或管理员可以记录进展" in html
    assert "记录进展</button>" not in html
    assert "保存更新" not in html
    assert "标记完成" not in html
    assert f'name="next" value="/initiatives/{w["initiative"].id}/tasks/"' in html


def test_progress_feed_pagination_and_ajax_submit(db_session, client):
    w = _world(db_session)
    for index in range(1, 11):
        update_task_progress(
            task=w["task"],
            actor=w["member"],
            status=TaskStatus.IN_PROGRESS,
            progress=min(index * 9, 100),
            note=f"第 {index} 次进展说明",
        )
    _login(client, "owner")
    html = client.get(f"/tasks/{w['task'].id}/drawer/").get_data(as_text=True)
    assert "加载更早进展" in html
    assert "第 10 次进展说明" in html
    assert "第 1 次进展说明" not in html
    payload = client.get(f"/tasks/{w['task'].id}/progress-feed/?limit=20").get_json()
    assert payload["ok"] is True
    assert payload["total_count"] == 10
    assert payload["loaded_count"] == 10
    assert payload["has_more"] is False
    assert "第 1 次进展说明" in payload["html"]
    assert "progress-date-label" in payload["html"]

    client.post("/logout/")
    _login(client, "member")
    resp = client.post(
        f"/tasks/{w['task'].id}/progress/",
        data={
            "status": "done",
            "progress": 30,
            "note": "完成改造，请 @owner 确认",
            "limit": 8,
        },
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["ok"] is True
    assert payload["status"] == "done"
    assert payload["progress"] == 100
    assert "summary_html" in payload and "feed_html" in payload
    assert "total_count" in payload and "has_more" in payload
    db_session.refresh(w["task"])
    assert (w["task"].status, w["task"].progress) == ("done", 100)
