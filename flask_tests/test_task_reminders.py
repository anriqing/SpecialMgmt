from datetime import timedelta

from flask_app.extensions import db
from flask_app.models import Membership, Role, TaskReminder
from flask_app.models.common import local_today
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    outsider = create_user("outsider", password="x")
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    db_session.add(Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER))
    db_session.commit()
    task = create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="提醒任务",
        assignee=member,
        due_date=local_today() + timedelta(days=5),
    )
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "outsider": outsider,
        "initiative": initiative,
        "task": task,
    }


def test_detail_shows_default_reminder_and_owner_adds_deletes(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    html = client.get(f"/tasks/{w['task'].id}/").get_data(as_text=True)
    assert "任务提醒" in html
    assert "截止前 3 天（默认）" in html
    assert "指定时间" in html

    resp = client.post(
        f"/tasks/{w['task'].id}/reminders/add/",
        data={"preset": "1d", "next": f"/tasks/{w['task'].id}/"},
    )
    assert resp.status_code == 302
    reminder = db_session.scalar(
        db.select(TaskReminder).where(TaskReminder.task_id == w["task"].id)
    )
    assert reminder.offset_minutes == 1440
    assert reminder.created_by_id == w["owner"].id

    resp = client.post(
        f"/tasks/{w['task'].id}/reminders/{reminder.id}/delete/",
        data={"next": f"/tasks/{w['task'].id}/"},
    )
    assert resp.status_code == 302
    assert db_session.get(TaskReminder, reminder.id) is None


def test_reminder_ajax_add_delete_and_permissions(db_session, client):
    w = _world(db_session)
    _login(client, "member")
    resp = client.post(
        f"/tasks/{w['task'].id}/reminders/add/",
        data={"preset": "2h", "next": f"/tasks/{w['task'].id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 403
    assert resp.get_json()["ok"] is False
    client.post("/logout/")
    _login(client, "owner")
    resp = client.post(
        f"/tasks/{w['task'].id}/reminders/add/",
        data={"preset": "2h", "next": f"/tasks/{w['task'].id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["ok"] is True and "data-reminder-panel" in payload["html"]
    reminder = db_session.scalar(db.select(TaskReminder).where(TaskReminder.task_id == w["task"].id))
    resp = client.post(
        f"/tasks/{w['task'].id}/reminders/{reminder.id}/delete/",
        data={"next": f"/tasks/{w['task'].id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    payload = resp.get_json()
    assert payload["ok"] is True and "提醒已移除" in payload["message"]
    assert db_session.get(TaskReminder, reminder.id) is None


def test_reminder_validation_and_disabled_chat_placeholder(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    resp = client.post(
        f"/tasks/{w['task'].id}/reminders/add/",
        data={"preset": "bogus", "next": f"/tasks/{w['task'].id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 400
    assert "提醒选项无效" in resp.get_json()["error"]
    resp = client.post(
        f"/tasks/{w['task'].id}/reminders/add/",
        data={"next": f"/tasks/{w['task'].id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 400
    assert "请选择提醒时间" in resp.get_json()["error"]
