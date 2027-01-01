import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db, mail
from flask_app.models import Membership, Role, TaskComment
from flask_app.services.accounts import create_user
from flask_app.services.comments import add_comment, toggle_watcher
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task, update_task, update_task_progress


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x", email="owner@example.com")
    member = create_user("member", password="x", email="member@example.com")
    watcher = create_user("watcher", password="x", email="watcher@example.com")
    outsider = create_user("outsider", password="x")
    initiative = create_initiative(actor=admin, name="讨论专项", owner_ids=[owner.id])
    db_session.add(Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER))
    db_session.commit()
    task = create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="讨论测试任务",
        assignee=member,
    )
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "watcher": watcher,
        "outsider": outsider,
        "initiative": initiative,
        "task": task,
    }


def test_add_comment_reply_flatten_auto_watch_and_validation(db_session):
    w = _world(db_session)
    root = add_comment(task=w["task"], actor=w["member"], content="  第一条评论  ")
    assert root.content == "第一条评论"
    assert db_session.scalar(
        db.select(db.func.count()).select_from(TaskComment)
    ) == 1
    assert any(user.id == w["member"].id for user in w["task"].watchers)
    reply = add_comment(task=w["task"], actor=w["owner"], content="回复第一条", parent=root)
    assert reply.parent_id == root.id
    nested = add_comment(task=w["task"], actor=w["member"], content="回复的回复", parent=reply)
    assert nested.parent_id == root.id
    with pytest.raises(ValidationError):
        add_comment(task=w["task"], actor=w["member"], content="   ")
    with pytest.raises(ValidationError):
        add_comment(task=w["task"], actor=w["member"], content="x" * 2001)


def test_watcher_toggle(db_session):
    w = _world(db_session)
    assert toggle_watcher(task=w["task"], user=w["owner"]) is True
    assert any(u.id == w["owner"].id for u in w["task"].watchers)
    assert toggle_watcher(task=w["task"], user=w["owner"]) is False
    assert not any(u.id == w["owner"].id for u in w["task"].watchers)


def test_comment_and_progress_notifications_dedupe(db_session, migrated_app, monkeypatch):
    w = _world(db_session)
    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", True)
    monkeypatch.setitem(migrated_app.config, "SITE_URL", "http://sm.internal:8000")
    w["task"].watchers.extend([w["owner"], w["watcher"]])
    db_session.commit()
    with mail.record_messages() as outbox:
        add_comment(task=w["task"], actor=w["owner"], content="请 @member 确认方案")
        recipients = sorted(address for message in outbox for address in message.recipients)
        assert recipients == ["member@example.com", "watcher@example.com"]
        subjects = {message.recipients[0]: message.subject for message in outbox}
        assert "提及" in subjects["member@example.com"]
        assert "评论" in subjects["watcher@example.com"]

        outbox.clear()
        update_task_progress(
            task=w["task"], actor=w["member"], status="in_progress", progress=30, note="进展更新说明"
        )
        recipients = sorted(address for message in outbox for address in message.recipients)
        assert recipients == ["owner@example.com", "watcher@example.com"]

        outbox.clear()
        update_task(task=w["task"], actor=w["owner"], title="通知测试任务改名")
        assert outbox
        assert any("任务更新" in message.subject for message in outbox)


def test_comment_views_and_ajax(db_session, client):
    w = _world(db_session)
    task = w["task"]
    detail_url = f"/tasks/{task.id}/"
    comment_url = f"/tasks/{task.id}/comments/add/"
    watch_url = f"/tasks/{task.id}/watch/"
    _login(client, "member")
    html = client.get(detail_url).get_data(as_text=True)
    assert "讨论" in html and "data-comment-form" in html and "关注任务" in html

    resp = client.post(comment_url, data={"content": "页面评论 @owner", "parent": "", "next": detail_url})
    assert resp.status_code == 302
    assert resp.headers["Location"] == detail_url
    comment = db_session.scalar(db.select(TaskComment).where(TaskComment.task_id == task.id))
    assert comment.content == "页面评论 @owner"
    assert any(u.id == w["member"].id for u in task.watchers)

    html = client.post(watch_url, data={"next": detail_url}, follow_redirects=True).get_data(as_text=True)
    assert "已取消关注" in html
    assert not any(u.id == w["member"].id for u in task.watchers)
    html = client.post(watch_url, data={"next": detail_url}, follow_redirects=True).get_data(as_text=True)
    assert "已关注任务" in html
    assert any(u.id == w["member"].id for u in task.watchers)

    resp = client.post(
        comment_url,
        data={"content": "AJAX 根评论", "parent": "", "next": detail_url},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.headers["Content-Type"].startswith("application/json")
    payload = resp.get_json()
    assert payload["ok"] is True and "AJAX 根评论" in payload["html"]
    root = db_session.scalar(db.select(TaskComment).where(TaskComment.content == "AJAX 根评论"))
    resp = client.post(
        comment_url,
        data={"content": "AJAX 回复", "parent": root.id, "next": detail_url},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    payload = resp.get_json()
    assert "comment-item--reply" in payload["html"]
    assert "AJAX 回复" in payload["html"]
    assert payload["message"] == "回复已发布"

    resp = client.post(watch_url, data={"next": detail_url}, headers={"X-Requested-With": "XMLHttpRequest"})
    payload = resp.get_json()
    assert payload["ok"] is True and "data-comments-panel" in payload["html"]

    resp = client.post(
        comment_url,
        data={"content": "   ", "next": detail_url},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 400
    assert "评论内容不能为空" in resp.get_json()["error"]


def test_drawer_has_comments_tab_and_panel(db_session, client):
    w = _world(db_session)
    add_comment(task=w["task"], actor=w["member"], content="抽屉评论")
    _login(client, "member")
    resp = client.get(f"/tasks/{w['task'].id}/drawer/")
    html = resp.get_data(as_text=True)
    for text in (
        'data-drawer-tab="comments"',
        'data-drawer-panel="comments"',
        "data-comments-panel",
        "data-watch-toggle",
        "抽屉评论",
    ):
        assert text in html
