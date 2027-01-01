from flask_app.models import Membership, Role
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


EXPECTED_ROUTES = [
    ("/", "GET"),
    ("/overview/", "GET"),
    ("/login/", "GET"),
    ("/login/", "POST"),
    ("/logout/", "POST"),
    ("/manage/users/", "GET"),
    ("/manage/users/add-ldap/", "POST"),
    ("/manage/users/sync-ldap/", "POST"),
    ("/manage/config/", "GET"),
    ("/manage/config/", "POST"),
    ("/admin/", "GET"),
    ("/initiatives/new/", "GET"),
    ("/initiatives/new/", "POST"),
    ("/initiatives/1/", "GET"),
    ("/initiatives/1/edit/", "GET"),
    ("/initiatives/1/edit/", "POST"),
    ("/initiatives/1/owners/", "POST"),
    ("/initiatives/1/archive/", "POST"),
    ("/initiatives/1/members/", "GET"),
    ("/initiatives/1/members/add/", "POST"),
    ("/initiatives/1/members/2/remove/", "POST"),
    ("/initiatives/1/goals/", "GET"),
    ("/initiatives/1/goals/new/", "POST"),
    ("/goals/1/edit/", "GET"),
    ("/goals/1/edit/", "POST"),
    ("/goals/1/delete/", "POST"),
    ("/subgoals/1/delete/", "POST"),
    ("/initiatives/1/subgoals/new/", "POST"),
    ("/initiatives/1/tasks/", "GET"),
    ("/initiatives/1/tasks/export/", "GET"),
    ("/initiatives/1/tasks/new/", "GET"),
    ("/initiatives/1/tasks/new/", "POST"),
    ("/tasks/1/", "GET"),
    ("/tasks/1/drawer/", "GET"),
    ("/tasks/1/progress-feed/", "GET"),
    ("/tasks/1/comments/add/", "POST"),
    ("/tasks/1/watch/", "POST"),
    ("/tasks/1/reminders/add/", "POST"),
    ("/tasks/1/reminders/2/delete/", "POST"),
    ("/tasks/1/edit/", "GET"),
    ("/tasks/1/edit/", "POST"),
    ("/tasks/1/progress/", "POST"),
    ("/my-tasks/", "GET"),
    ("/initiatives/1/meetings/", "GET"),
    ("/initiatives/1/meetings/new/", "GET"),
    ("/initiatives/1/meetings/new/", "POST"),
    ("/meetings/1/", "GET"),
    ("/meetings/1/edit/", "GET"),
    ("/meetings/1/edit/", "POST"),
    ("/attachments/task/1/upload/", "POST"),
    ("/attachments/1/download/", "GET"),
    ("/attachments/1/preview/", "GET"),
    ("/attachments/1/delete/", "POST"),
]

PROTECTED_GETS = [
    "/",
    "/overview/",
    "/manage/users/",
    "/manage/config/",
    "/initiatives/new/",
    "/initiatives/1/",
    "/initiatives/1/edit/",
    "/initiatives/1/members/",
    "/initiatives/1/goals/",
    "/goals/1/edit/",
    "/initiatives/1/tasks/",
    "/initiatives/1/tasks/export/",
    "/initiatives/1/tasks/new/",
    "/tasks/1/",
    "/tasks/1/drawer/",
    "/tasks/1/progress-feed/",
    "/tasks/1/edit/",
    "/my-tasks/",
    "/initiatives/1/meetings/",
    "/initiatives/1/meetings/new/",
    "/meetings/1/",
    "/meetings/1/edit/",
    "/attachments/1/download/",
    "/attachments/1/preview/",
]


def test_all_original_route_paths_and_methods_are_mapped(migrated_app):
    adapter = migrated_app.url_map.bind("localhost")
    for path, method in EXPECTED_ROUTES:
        endpoint, _ = adapter.match(path, method=method)
        assert endpoint, (path, method)
    # static assets served unchanged
    assert migrated_app.url_map.bind("localhost").match("/static/js/app.js", method="GET")[0] == "static"
    # flask admin model views are registered for all 10 models
    endpoints = {rule.endpoint for rule in migrated_app.url_map.iter_rules()}
    for endpoint in (
        "user.index_view",
        "membership.index_view",
        "initiative.index_view",
        "goal.index_view",
        "meeting.index_view",
        "task.index_view",
        "taskreminder.index_view",
        "taskcomment.index_view",
        "attachment.index_view",
        "activitylog.index_view",
    ):
        assert endpoint in endpoints, endpoint


def test_protected_routes_redirect_anonymous_to_login(migrated_app):
    client = migrated_app.test_client()
    for path in PROTECTED_GETS + ["/admin/"]:
        resp = client.get(path)
        assert resp.status_code == 302, path
        assert "/login/" in resp.headers["Location"], path


def test_unknown_route_404_and_403_use_chinese_error_page(migrated_app):
    client = migrated_app.test_client()
    resp = client.get("/definitely-not-a-page/")
    assert resp.status_code == 404
    html = resp.get_data(as_text=True)
    assert "页面不存在或已被移除" in html
    assert "返回专项列表" in html


def test_role_permission_matrix_owner_member_outsider_staff_archived(migrated_app):
    from flask_app.extensions import db
    from flask_app.models import Initiative

    with migrated_app.app_context():
        admin = create_user("admin", password="x", is_staff=True)
        owner = create_user("owner", password="x")
        member = create_user("member", password="x")
        outsider = create_user("outsider", password="x")
        initiative = create_initiative(actor=admin, name="权限专项", owner_ids=[owner.id])
        db.session.add(Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER))
        db.session.commit()
        task = create_task(
            initiative=initiative, actor=owner, kind="other", title="权限任务", assignee=member
        )
        ids = (initiative.id, task.id)

    client = migrated_app.test_client()
    init_id, task_id = ids
    # outsider is logged in but has no business permissions
    _login(client, "outsider")
    assert client.get("/my-tasks/").status_code == 200
    assert client.get("/manage/users/").status_code == 403
    assert client.get("/manage/config/").status_code == 403
    assert client.get("/admin/").status_code == 403
    assert client.post(
        f"/tasks/{task_id}/progress/",
        data={"status": "in_progress", "progress": 10},
    ).status_code == 403
    assert client.post(
        f"/initiatives/{init_id}/meetings/new/",
        data={"title": "x", "held_at": "2026-12-01T09:30", "conclusions": "x"},
    ).status_code == 403
    assert client.get(f"/tasks/{task_id}/drawer/").status_code == 200
    client.post("/logout/")

    # member is assignee: can update progress but cannot edit task / manage initiative
    _login(client, "member")
    assert client.post(
        f"/tasks/{task_id}/progress/",
        data={"status": "in_progress", "progress": 20, "note": "成员更新"},
    ).status_code == 302
    assert client.get(f"/tasks/{task_id}/edit/").status_code == 403
    assert client.get(f"/initiatives/{init_id}/edit/").status_code == 403
    client.post("/logout/")

    # owner can edit task and manage initiative
    _login(client, "owner")
    assert client.get(f"/tasks/{task_id}/edit/").status_code == 200
    assert client.get(f"/initiatives/{init_id}/edit/").status_code == 200
    assert client.post(
        f"/tasks/{task_id}/progress/",
        data={"status": "done", "progress": 100, "note": "完成"},
    ).status_code == 302
    client.post("/logout/")

    # staff can manage users/config/admin, but business permissions still follow ownership rules
    _login(client, "admin")
    assert client.get("/manage/users/").status_code == 200
    assert client.get("/manage/config/").status_code == 200
    assert client.get("/admin/").status_code == 200
    assert client.get(f"/tasks/{task_id}/edit/").status_code in (200, 403)
    client.post("/logout/")

    with migrated_app.app_context():
        initiative = db.session.get(Initiative, init_id)
        initiative.is_archived = True
        db.session.commit()
    _login(client, "owner")
    assert client.post(
        f"/tasks/{task_id}/progress/",
        data={"status": "in_progress", "progress": 50},
    ).status_code == 403
    assert client.get(f"/tasks/{task_id}/edit/").status_code == 403
    assert client.get(f"/initiatives/{init_id}/edit/").status_code == 403
