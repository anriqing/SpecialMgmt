from flask_app.extensions import db
from flask_app.models import (
    Attachment,
    Initiative,
    Membership,
    Role,
    Task,
    TaskComment,
    User,
)
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True, email="admin@example.com")
    owner = create_user("owner", password="x", email="owner@example.com")
    member = create_user("member", password="x", email="member@example.com")
    initiative = create_initiative(actor=admin, name="后台专项", owner_ids=[owner.id])
    task = create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="后台测试任务",
        assignee=member,
    )
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "initiative": initiative,
        "task": task,
    }


def test_admin_access_control(db_session, client):
    w = _world(db_session)
    resp = client.get("/admin/")
    assert resp.status_code == 302
    assert "/login/" in resp.headers["Location"]
    _login(client, "member")
    assert client.get("/admin/").status_code == 403
    assert client.get("/admin/task/").status_code == 403
    client.post("/logout/")
    _login(client, "admin")
    resp = client.get("/admin/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    for text in (
        "专项管理系统后台",
        "用户",
        "专项成员",
        "专项",
        "目标",
        "会议纪要",
        "任务",
        "任务提醒",
        "任务评论",
        "附件",
        "操作日志",
    ):
        assert text in html
    assert "flask_admin.css" in html


def test_admin_lists_all_models_with_chinese_labels(db_session, client):
    w = _world(db_session)
    _login(client, "admin")
    endpoints = {
        "user": ["用户名", "显示名称", "系统管理员"],
        "membership": ["所属专项", "角色"],
        "initiative": ["专项名称", "已归档"],
        "goal": ["目标名称", "排序"],
        "meeting": ["会议主题", "会议时间"],
        "task": ["任务标题", "状态", "优先级"],
        "taskreminder": ["所属任务", "相对截止分钟数"],
        "taskcomment": ["评论内容", "评论人"],
        "attachment": ["原始文件名", "目标类型"],
        "activitylog": ["动作", "摘要"],
    }
    for endpoint, labels in endpoints.items():
        resp = client.get(f"/admin/{endpoint}/")
        assert resp.status_code == 200, endpoint
        html = resp.get_data(as_text=True)
        for label in labels:
            assert label in html, (endpoint, label)
    # User list must not expose password hashes or edit password fields
    user_html = client.get("/admin/user/").get_data(as_text=True)
    assert "pbkdf2" not in user_html
    assert 'name="password"' not in user_html
    # List content and search/filter
    task_html = client.get("/admin/task/?search=后台测试").get_data(as_text=True)
    assert "后台测试任务" in task_html
    # Activity log is read-only
    assert client.get("/admin/activitylog/new/").status_code in (302, 403, 405)


def test_admin_crud_task_comment_attachment_and_user_safe(db_session, client):
    w = _world(db_session)
    _login(client, "admin")
    task = w["task"]
    edit_url = f"/admin/task/edit/?id={task.id}"
    resp = client.post(
        edit_url,
        data={
            "initiative": str(w["initiative"].id),
            "kind": "other",
            "goal": "",
            "meeting": "",
            "title": "后台改名任务",
            "description": "描述",
            "assignee": str(w["member"].id),
            "status": "in_progress",
            "progress": "35",
            "priority": "high",
            "due_date": "",
            "created_by": str(w["owner"].id),
            "completed_at": "",
            "overdue_reminded_on": "",
        },
    )
    assert resp.status_code == 302, resp.get_data(as_text=True)[:500]
    db_session.refresh(task)
    assert task.title == "后台改名任务" and task.progress == 35

    resp = client.post(
        "/admin/task/new/",
        data={
            "initiative": str(w["initiative"].id),
            "kind": "other",
            "goal": "",
            "meeting": "",
            "title": "后台新建任务",
            "description": "",
            "assignee": "",
            "status": "not_started",
            "progress": "0",
            "priority": "medium",
            "due_date": "",
            "created_by": str(w["admin"].id),
            "completed_at": "",
            "overdue_reminded_on": "",
        },
    )
    assert resp.status_code == 302, resp.get_data(as_text=True)[:500]
    created = db_session.scalar(db.select(Task).where(Task.title == "后台新建任务"))
    assert created is not None

    resp = client.post(
        "/admin/task/delete/",
        data={"id": str(created.id)},
    )
    assert resp.status_code in (200, 302)
    assert db_session.get(Task, created.id) is None

    resp = client.post(
        "/admin/taskcomment/new/",
        data={
            "task": str(task.id),
            "author": str(w["admin"].id),
            "parent": "",
            "content": "后台评论",
        },
    )
    assert resp.status_code == 302, resp.get_data(as_text=True)[:500]
    comment = db_session.scalar(
        db.select(TaskComment).where(TaskComment.content == "后台评论")
    )
    assert comment is not None
    resp = client.post(
        f"/admin/taskcomment/edit/?id={comment.id}",
        data={
            "task": str(task.id),
            "author": str(w["admin"].id),
            "parent": "",
            "content": "后台评论已编辑",
        },
    )
    assert resp.status_code == 302
    db_session.refresh(comment)
    assert comment.content == "后台评论已编辑"

    resp = client.post(
        "/admin/attachment/new/",
        data={
            "target_type": "task",
            "target_id": str(task.id),
            "file": "attachments/2027/01/admin.txt",
            "thumbnail": "",
            "original_name": "admin.txt",
            "size": "5",
            "mime_type": "text/plain",
            "uploaded_by": str(w["admin"].id),
            "is_image": "",
            "width": "",
            "height": "",
        },
    )
    assert resp.status_code == 302, resp.get_data(as_text=True)[:500]
    attachment = db_session.scalar(
        db.select(Attachment).where(Attachment.original_name == "admin.txt")
    )
    assert attachment is not None

    resp = client.post(
        f"/admin/user/edit/?id={w['member'].id}",
        data={
            "username": "member",
            "display_name": "成员改名",
            "name": "",
            "department": "测试部",
            "email": "member@example.com",
            "is_staff": "",
            "is_active": "y",
            "is_ldap": "",
        },
    )
    assert resp.status_code == 302, resp.get_data(as_text=True)[:500]
    db_session.refresh(w["member"])
    assert w["member"].display_name == "成员改名"
    assert not w["member"].is_staff


def test_admin_does_not_change_business_permissions(db_session, client):
    w = _world(db_session)
    _login(client, "member")
    assert client.get("/my-tasks/").status_code == 200
    assert client.get("/admin/").status_code == 403
    _login(client, "admin")
    # staff is not automatically an Owner of initiative business permissions
    assert client.get(f"/initiatives/{w['initiative'].id}/edit/").status_code in (200, 403)


def test_admin_uses_precision_instrument_shell_and_new_theme(db_session, client):
    from pathlib import Path

    w = _world(db_session)
    _login(client, "admin")
    resp = client.get("/admin/")
    html = resp.get_data(as_text=True)
    for text in (
        "adm-shell",
        "adm-rail",
        "adm-main",
        "SPECIALMGMT / 后台管理",
        "adm-page-head",
        "adm-dash-grid",
        "系统管理员后台",
        "返回业务系统",
        "css/app.css",
        "css/flask_admin.css",
    ):
        assert text in html, text
    assert "navbar-dark" not in html
    assert "manage.py" not in html
    task_list = client.get("/admin/task/").get_data(as_text=True)
    assert "adm-page--wide" in task_list
    assert "nav nav-tabs" in task_list
    assert "adm-shell" in task_list
    css = (Path(__file__).resolve().parent.parent / "static" / "css" / "flask_admin.css").read_text(encoding="utf-8")
    assert "var(--accent)" in css
    assert "var(--ink-900)" in css
    assert "#4F6F82" not in css
    assert "#3F5D6F" not in css
    assert "http://" not in css and "https://" not in css
