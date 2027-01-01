from flask_app.extensions import db
from flask_app.models import Goal, Membership, Task, TaskKind, User
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    db_session.add(Membership(initiative_id=initiative.id, user_id=member.id, role="member"))
    db_session.commit()
    return admin, owner, member, initiative


def test_owner_creates_goal_and_subgoal_and_page_shows(db_session, client):
    _admin, owner, member, initiative = _world(db_session)
    _login(client, "owner")
    resp = client.post(f"/initiatives/{initiative.id}/goals/new/", data={"title": "目标一", "description": "d"})
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/initiatives/{initiative.id}/goals/"
    goal = db_session.scalar(db.select(Goal).where(Goal.initiative_id == initiative.id, Goal.title == "目标一"))
    resp = client.post(
        f"/initiatives/{initiative.id}/subgoals/new/",
        data={
            "goal": goal.id,
            "title": "子目标1",
            "description": "",
            "assignee": member.id,
            "priority": "high",
            "due_date": "2027-01-15",
        },
    )
    assert resp.status_code == 302
    task = db_session.scalar(db.select(Task).where(Task.initiative_id == initiative.id, Task.title == "子目标1"))
    assert task is not None
    assert (task.kind, task.goal_id, task.assignee_id, task.priority) == (TaskKind.SUBGOAL, goal.id, member.id, "high")
    html = client.get(f"/initiatives/{initiative.id}/goals/").get_data(as_text=True)
    assert "目标一" in html and "子目标1" in html


def test_member_cannot_post_or_edit(db_session, client):
    _admin, owner, member, initiative = _world(db_session)
    goal = Goal(initiative=initiative, title="G", created_by=owner)
    db_session.add(goal)
    db_session.commit()
    _login(client, "member")
    assert client.post(f"/initiatives/{initiative.id}/goals/new/", data={"title": "x"}).status_code == 403
    assert client.post(f"/initiatives/{initiative.id}/subgoals/new/", data={"goal": goal.id, "title": "x"}).status_code == 403
    assert client.get(f"/goals/{goal.id}/edit/").status_code == 403


def test_owner_edits_goal_and_rejects_foreign_goal(db_session, client):
    admin, owner, _member, initiative = _world(db_session)
    goal = Goal(initiative=initiative, title="G", created_by=owner)
    other = create_initiative(actor=admin, name="B", owner_ids=[owner.id])
    other_goal = Goal(initiative=other, title="OG", created_by=owner)
    db_session.add_all([goal, other_goal])
    db_session.commit()
    _login(client, "owner")
    resp = client.post(f"/goals/{goal.id}/edit/", data={"title": "G2", "description": ""})
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/initiatives/{initiative.id}/goals/"
    db_session.refresh(goal)
    assert goal.title == "G2"
    resp = client.post(
        f"/initiatives/{initiative.id}/subgoals/new/", data={"goal": other_goal.id, "title": "非法"}
    )
    assert resp.status_code == 302
    assert db_session.scalar(db.select(Task.id).where(Task.title == "非法")) is None


def test_invalid_goal_and_subgoal_flash_chinese_messages(db_session, client):
    _admin, _owner, _member, initiative = _world(db_session)
    _login(client, "owner")
    html = client.post(
        f"/initiatives/{initiative.id}/goals/new/", data={"title": ""}, follow_redirects=True
    ).get_data(as_text=True)
    assert "请填写目标名称" in html
    html = client.post(
        f"/initiatives/{initiative.id}/subgoals/new/", data={"goal": "", "title": "x"}, follow_redirects=True
    ).get_data(as_text=True)
    assert "请选择所属目标" in html


def test_goal_and_subgoal_delete_views(db_session, client):
    _admin, owner, _member, initiative = _world(db_session)
    goal = Goal(initiative=initiative, title="删除目标", created_by=owner)
    db_session.add(goal)
    db_session.commit()
    task = Task(initiative=initiative, kind=TaskKind.SUBGOAL, goal=goal, title="子目标", created_by=owner)
    db_session.add(task)
    db_session.commit()
    _login(client, "owner")
    resp = client.post(f"/goals/{goal.id}/delete/", data={"subgoal_action": "keep"}, follow_redirects=True)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "已删除目标" in html
    db_session.refresh(task)
    assert (task.kind, task.goal_id) == (TaskKind.OTHER, None)
    goal2 = Goal(initiative=initiative, title="目标2", created_by=owner)
    db_session.add(goal2)
    db_session.commit()
    subgoal2 = Task(initiative=initiative, kind=TaskKind.SUBGOAL, goal=goal2, title="子目标2", created_by=owner)
    db_session.add(subgoal2)
    db_session.commit()
    resp = client.post(f"/subgoals/{subgoal2.id}/delete/", follow_redirects=True)
    assert "已删除子目标" in resp.get_data(as_text=True)
    other = Task(initiative=initiative, kind=TaskKind.OTHER, title="普通", created_by=owner)
    db_session.add(other)
    db_session.commit()
    assert client.post(f"/subgoals/{other.id}/delete/").status_code == 404
