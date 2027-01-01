from io import BytesIO

from flask_app.extensions import db
from flask_app.models import Goal, Meeting, Membership, Role, Task, TaskKind, TaskStatus
from flask_app.models.common import utcnow
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative, set_archived
from flask_app.services.tasks import update_task_progress


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    db_session.add(Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER))
    db_session.commit()
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "initiative": initiative,
    }


def _post(w, **overrides):
    data = {
        "title": "启动会",
        "held_at": "2026-12-01T09:30",
        "location": "3楼",
        "host": str(w["owner"].id),
        "attendees": [str(w["owner"].id), str(w["member"].id)],
        "other_attendees": "",
        "content": "正文",
        "conclusions": "结论1",
        "leftover_id": [""],
        "leftover_title": ["补充方案"],
        "leftover_description": [""],
        "leftover_assignee": [str(w["member"].id)],
        "leftover_due_date": ["2027-01-10"],
    }
    data.update(overrides)
    return data


def test_owner_creates_meeting_with_leftover_and_sees_detail(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    resp = client.post(f"/initiatives/{w['initiative'].id}/meetings/new/", data=_post(w))
    meeting = db_session.scalar(db.select(Meeting).where(Meeting.title == "启动会"))
    assert meeting is not None
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/meetings/{meeting.id}/"
    leftover = db_session.scalar(db.select(Task).where(Task.meeting_id == meeting.id))
    assert leftover.kind == TaskKind.LEFTOVER
    html = client.get(f"/meetings/{meeting.id}/").get_data(as_text=True)
    assert "结论1" in html and "补充方案" in html
    assert "遗留事项" in html
    listing = client.get(f"/initiatives/{w['initiative'].id}/meetings/").get_data(as_text=True)
    assert "启动会" in listing and "1 项" in listing


def test_leftover_can_be_subgoal_and_be_seen_in_goals_tasks_and_edit(db_session, client):
    w = _world(db_session)
    goal = Goal(initiative_id=w["initiative"].id, title="接口优化", created_by_id=w["owner"].id)
    db_session.add(goal)
    db_session.commit()
    _login(client, "owner")
    resp = client.post(
        f"/initiatives/{w['initiative'].id}/meetings/new/",
        data=_post(w, leftover_goal=[str(goal.id)]),
    )
    assert resp.status_code == 302
    meeting = db_session.scalar(db.select(Meeting).where(Meeting.title == "启动会"))
    task = db_session.scalar(db.select(Task).where(Task.meeting_id == meeting.id))
    assert (task.kind, task.goal_id, task.meeting_id) == (TaskKind.SUBGOAL, goal.id, meeting.id)
    tasks_html = client.get(f"/initiatives/{w['initiative'].id}/tasks/").get_data(as_text=True)
    assert "补充方案" in tasks_html
    goals_html = client.get(f"/initiatives/{w['initiative'].id}/goals/").get_data(as_text=True)
    assert "补充方案" in goals_html
    edit_html = client.get(f"/meetings/{meeting.id}/edit/").get_data(as_text=True)
    assert f'<option value="{goal.id}" selected>' in edit_html


def test_member_cannot_create_or_edit_and_archived_blocks(db_session, client):
    w = _world(db_session)
    _login(client, "member")
    url = f"/initiatives/{w['initiative'].id}/meetings/new/"
    assert client.get(url).status_code == 403
    assert client.post(url, data=_post(w)).status_code == 403
    client.post("/logout/")
    _login(client, "owner")
    assert client.post(url, data=_post(w)).status_code == 302
    meeting = db_session.scalar(db.select(Meeting).where(Meeting.title == "启动会"))
    set_archived(initiative=w["initiative"], actor=w["admin"], archived=True)
    assert client.get(f"/meetings/{meeting.id}/edit/").status_code == 403
    assert client.post(url, data=_post(w, title="再开一场")).status_code == 403


def test_meeting_list_auto_filters_by_keyword_scope_and_host(db_session, client):
    w = _world(db_session)
    owner_meeting = Meeting(
        initiative_id=w["initiative"].id,
        title="启动会",
        held_at=utcnow(),
        location="3楼",
        conclusions="结论",
        host_id=w["owner"].id,
        created_by_id=w["owner"].id,
    )
    db_session.add(owner_meeting)
    db_session.flush()
    db_session.add(
        Meeting(
            initiative_id=w["initiative"].id,
            title="复盘会",
            held_at=utcnow(),
            conclusions="其他结论",
            host_id=w["member"].id,
            created_by_id=w["owner"].id,
        )
    )
    db_session.add(
        Task(
            initiative_id=w["initiative"].id,
            kind=TaskKind.LEFTOVER,
            meeting_id=owner_meeting.id,
            title="遗留任务",
            created_by_id=w["owner"].id,
        )
    )
    db_session.commit()
    _login(client, "owner")
    base = f"/initiatives/{w['initiative'].id}/meetings/"
    html = client.get(base + "?scope=leftover").get_data(as_text=True)
    assert "启动会" in html and "复盘会" not in html
    assert "1 项" in html
    html = client.get(base + "?scope=hosted").get_data(as_text=True)
    assert "启动会" in html and "复盘会" not in html
    html = client.get(base + "?q=复盘").get_data(as_text=True)
    assert "复盘会" in html and "启动会" not in html
    assert "data-auto-filter" in html and "更改条件后自动筛选" in html


def test_edit_updates_leftover_without_resetting_progress(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    client.post(f"/initiatives/{w['initiative'].id}/meetings/new/", data=_post(w))
    meeting = db_session.scalar(db.select(Meeting).where(Meeting.title == "启动会"))
    task = db_session.scalar(db.select(Task).where(Task.meeting_id == meeting.id))
    update_task_progress(
        task=task, actor=w["member"], status=TaskStatus.IN_PROGRESS, progress=50
    )
    data = _post(
        w,
        conclusions="结论2",
        leftover_id=[str(task.id), ""],
        leftover_title=["修改后", "新增项"],
        leftover_description=["", ""],
        leftover_assignee=["", ""],
        leftover_due_date=["", ""],
    )
    resp = client.post(f"/meetings/{meeting.id}/edit/", data=data)
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/meetings/{meeting.id}/"
    db_session.refresh(task)
    assert (task.title, task.progress, task.status, task.assignee_id) == (
        "修改后",
        50,
        TaskStatus.IN_PROGRESS,
        None,
    )
    assert len(meeting.leftover_tasks) == 2


def test_foreign_leftover_id_rerenders_with_error(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    client.post(f"/initiatives/{w['initiative'].id}/meetings/new/", data=_post(w, title="另一场"))
    foreign = db_session.scalar(db.select(Task).join(Meeting).where(Meeting.title == "另一场"))
    resp = client.post(
        f"/initiatives/{w['initiative'].id}/meetings/new/",
        data=_post(w, leftover_id=[str(foreign.id)]),
    )
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "遗留事项" in html
    assert db_session.scalar(db.select(db.func.count()).select_from(Meeting).where(Meeting.title == "启动会")) == 0


def test_meeting_attachment_upload_and_delete(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    client.post(f"/initiatives/{w['initiative'].id}/meetings/new/", data=_post(w))
    meeting = db_session.scalar(db.select(Meeting).where(Meeting.title == "启动会"))
    png = BytesIO()
    from PIL import Image

    Image.new("RGB", (40, 30), (10, 20, 30)).save(png, format="PNG")
    png.seek(0)
    resp = client.post(
        f"/attachments/meeting/{meeting.id}/upload/",
        data={"file": (png, "会议图.png", "image/png")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "附件已上传" in html and "会议图.png" in html
    from flask_app.models import Attachment

    attachment = db_session.scalar(db.select(Attachment).where(Attachment.target_type == "meeting"))
    assert attachment is not None
    assert client.get(f"/attachments/{attachment.id}/preview/").status_code == 200
    resp = client.post(f"/attachments/{attachment.id}/delete/", follow_redirects=True)
    assert "附件已移除" in resp.get_data(as_text=True)


def test_meeting_edit_prefills_every_field_uses_local_timezone_and_keeps_leftover_due_date(
    db_session, client
):
    from datetime import datetime

    w = _world(db_session)
    _login(client, "owner")
    resp = client.post(f"/initiatives/{w['initiative'].id}/meetings/new/", data=_post(w))
    assert resp.status_code == 302
    meeting = db_session.scalar(db.select(Meeting).where(Meeting.title == "启动会"))
    assert meeting.held_at == datetime(2026, 12, 1, 1, 30)
    leftover = db_session.scalar(db.select(Task).where(Task.meeting_id == meeting.id))

    detail = client.get(f"/meetings/{meeting.id}/").get_data(as_text=True)
    assert "2026-12-01 09:30" in detail
    assert "Y-m-d" not in detail

    edit = client.get(f"/meetings/{meeting.id}/edit/").get_data(as_text=True)
    assert 'value="启动会"' in edit
    assert 'value="2026-12-01T09:30"' in edit
    assert "3楼" in edit
    assert "正文" in edit
    assert "结论1" in edit
    assert 'value="2027-01-10"' in edit
    assert "Y-m-d" not in edit

    data = _post(w, conclusions="结论2")
    data["leftover_id"] = [str(leftover.id)]
    data["leftover_title"] = [leftover.title]
    data["leftover_description"] = [""]
    data["leftover_assignee"] = [""]
    data["leftover_due_date"] = ["2027-01-10"]
    resp = client.post(f"/meetings/{meeting.id}/edit/", data=data)
    assert resp.status_code == 302
    db_session.refresh(leftover)
    assert leftover.due_date.isoformat() == "2027-01-10"
    db_session.refresh(meeting)
    assert meeting.held_at == datetime(2026, 12, 1, 1, 30)
