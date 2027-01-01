from datetime import datetime

from flask_app.extensions import db
from flask_app.models import Goal, Initiative, Meeting, Membership, Role, TaskKind
from flask_app.services.accounts import create_user
from flask_app.services.history import log_activity
from flask_app.services.initiatives import create_initiative, set_archived
from flask_app.services.members import add_member
from flask_app.services.tasks import create_task


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _setup(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    outsider = create_user("outsider", password="x")
    initiative = create_initiative(
        actor=admin, name="降本专项", background="背景说明", owner_ids=[owner.id]
    )
    add_member(initiative=initiative, actor=owner, user=member)
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "outsider": outsider,
        "initiative": initiative,
    }


def test_login_required_and_any_user_can_view(db_session, client):
    world = _setup(db_session)
    assert client.get("/").status_code == 302
    assert client.get(f"/initiatives/{world['initiative'].id}/").status_code == 302

    create_task(
        initiative=world["initiative"],
        actor=world["owner"],
        kind=TaskKind.OTHER,
        title="零散任务",
    )
    _login(client, "outsider")
    resp = client.get("/")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "降本专项" in html
    resp = client.get(f"/initiatives/{world['initiative'].id}/")
    html = resp.get_data(as_text=True)
    assert "背景说明" in html
    assert "任务 1" in html


def test_admin_create_and_owner_forbidden(db_session, client):
    world = _setup(db_session)
    _login(client, "owner")
    assert client.get("/initiatives/new/").status_code == 403
    assert client.post("/initiatives/new/", data={"name": "x", "owners": [world["owner"].id]}).status_code == 403
    client.post("/logout/")
    _login(client, "admin")
    assert client.get("/initiatives/new/").status_code == 200
    resp = client.post(
        "/initiatives/new/",
        data={"name": "新专项", "background": "b", "owners": [world["owner"].id]},
    )
    assert resp.status_code == 302
    new = db_session.scalar(db.select(Initiative).where(Initiative.name == "新专项"))
    assert new is not None
    assert resp.headers["Location"] == f"/initiatives/{new.id}/"
    assert db_session.scalar(
        db.select(Membership.role).where(
            Membership.initiative_id == new.id, Membership.user_id == world["owner"].id
        )
    ) == Role.OWNER


def test_owner_edits_and_archive(db_session, client):
    world = _setup(db_session)
    base = f"/initiatives/{world['initiative'].id}"
    _login(client, "member")
    assert client.get(base + "/edit/").status_code == 403
    assert client.post(base + "/edit/", data={"name": "改名", "background": ""}).status_code == 403
    client.post("/logout/")
    _login(client, "owner")
    resp = client.post(base + "/edit/", data={"name": "改名", "background": "新背景", "start_date": "", "end_date": ""})
    assert resp.status_code == 302
    assert resp.headers["Location"] == base + "/"
    db_session.refresh(world["initiative"])
    assert (world["initiative"].name, world["initiative"].background) == ("改名", "新背景")

    assert client.post(base + "/archive/", data={"archived": "1"}).status_code == 403
    client.post("/logout/")
    _login(client, "admin")
    resp = client.post(base + "/archive/", data={"archived": "1"})
    assert resp.status_code == 302
    db_session.refresh(world["initiative"])
    assert world["initiative"].is_archived is True
    resp = client.get("/")
    assert "已归档" in resp.get_data(as_text=True)
    client.post(base + "/archive/", data={"archived": "0"})
    db_session.refresh(world["initiative"])
    assert world["initiative"].is_archived is False


def test_admin_updates_owners_and_archived_hides_edit(db_session, client):
    world = _setup(db_session)
    initiative = world["initiative"]
    base = f"/initiatives/{initiative.id}"
    _login(client, "owner")
    assert client.post(base + "/owners/", data={"owners": [world["owner"].id]}).status_code == 403
    client.post("/logout/")
    _login(client, "admin")
    resp = client.post(base + "/owners/", data={"owners": [world["owner"].id, world["member"].id]})
    assert resp.status_code == 302
    assert db_session.scalar(
        db.select(Membership.role).where(
            Membership.initiative_id == initiative.id, Membership.user_id == world["member"].id
        )
    ) == Role.OWNER

    set_archived(initiative=initiative, actor=world["admin"], archived=True)
    client.post("/logout/")
    _login(client, "owner")
    resp = client.get(base + "/")
    html = resp.get_data(as_text=True)
    assert "已归档" in html
    assert f"/initiatives/{initiative.id}/edit/" not in html


def test_task_stats_links_and_recent_activities(db_session, client):
    world = _setup(db_session)
    initiative = world["initiative"]
    create_task(initiative=initiative, actor=world["owner"], kind=TaskKind.OTHER, title="统计链接任务")
    goal = Goal(initiative=initiative, title="目标甲", created_by=world["owner"])
    meeting = Meeting(
        initiative=initiative,
        title="例会",
        held_at=datetime(2027, 1, 1, 10, 0),
        conclusions="结论",
        created_by=world["owner"],
    )
    db_session.add_all([goal, meeting])
    db_session.commit()
    task = create_task(initiative=initiative, actor=world["owner"], kind=TaskKind.OTHER, title="动态任务")
    deleted_task = create_task(initiative=initiative, actor=world["owner"], kind=TaskKind.OTHER, title="已删除任务")
    log_activity(initiative=initiative, actor=world["owner"], entity=task, action="updated", summary="更新任务「动态任务」")
    log_activity(initiative=initiative, actor=world["owner"], entity=goal, action="goal_updated", summary="更新目标「目标甲」")
    log_activity(initiative=initiative, actor=world["owner"], entity=meeting, action="meeting_updated", summary="更新会议「例会」")
    log_activity(initiative=initiative, actor=world["owner"], entity=deleted_task, action="updated", summary="更新任务「已删除任务」")
    deleted_id = deleted_task.id
    db_session.delete(deleted_task)
    db_session.commit()

    _login(client, "outsider")
    resp = client.get(f"/initiatives/{initiative.id}/")
    html = resp.get_data(as_text=True)
    base = f"/initiatives/{initiative.id}/tasks/"
    for href in (
        base,
        base + "?status=not_started",
        base + "?status=in_progress",
        base + "?status=done",
        base + "?status=cancelled",
        base + "?overdue=1",
        base + "?upcoming=1",
    ):
        assert f'href="{href}"' in html
    assert "stat-hero stat-link stat-hero-link" in html
    assert f'href="/tasks/{task.id}/"' in html
    assert f'href="/meetings/{meeting.id}/"' in html
    assert f'href="/initiatives/{initiative.id}/goals/#goal-{goal.id}"' in html
    assert "查看详情" in html
    assert "已删除任务" in html
    assert f'href="/tasks/{deleted_id}/"' not in html
    assert "tl-badge--goal" in html
    assert "tl-entity" in html

    goals_resp = client.get(f"/initiatives/{initiative.id}/goals/")
    assert f'id="goal-{goal.id}"' in goals_resp.get_data(as_text=True)


def test_initiative_list_auto_filters(db_session, client):
    world = _setup(db_session)
    archived = create_initiative(actor=world["admin"], name="归档专项", owner_ids=[world["owner"].id])
    set_archived(initiative=archived, actor=world["admin"], archived=True)
    _login(client, "member")

    html = client.get("/").get_data(as_text=True)
    assert "data-auto-filter" in html
    assert "降本专项" in html and "归档专项" in html

    html = client.get("/?state=archived").get_data(as_text=True)
    assert "归档专项" in html and "降本专项" not in html

    html = client.get("/?role=member").get_data(as_text=True)
    assert "降本专项" in html and "归档专项" not in html

    html = client.get("/?q=背景").get_data(as_text=True)
    assert "降本专项" in html and "归档专项" not in html

    html = client.get("/?q=不存在的关键字").get_data(as_text=True)
    assert "暂无符合条件的专项" in html
