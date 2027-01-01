import re
from datetime import date, timedelta
from io import BytesIO

from PIL import Image
from werkzeug.datastructures import FileStorage

from flask_app.extensions import db
from flask_app.models import Membership, Role
from flask_app.services.accounts import create_user
from flask_app.services.attachments import add_attachment
from flask_app.services.comments import add_comment
from flask_app.services.initiatives import create_initiative
from flask_app.services.reminders import add_reminder
from flask_app.services.tasks import create_task, update_task_progress


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _png_bytes(size=(120, 90), color=(20, 110, 190)):
    buffer = BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def _png_file(name="截图.png"):
    return FileStorage(
        stream=BytesIO(_png_bytes()), filename=name, content_type="image/png"
    )


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x", email="owner@example.com")
    member = create_user("member", password="x", email="member@example.com")
    outsider = create_user("outsider", password="x")
    initiative = create_initiative(actor=admin, name="契约专项", owner_ids=[owner.id])
    db_session.add(Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER))
    db_session.commit()
    task = create_task(
        initiative=initiative,
        actor=owner,
        kind="other",
        title="契约任务",
        description="任务描述",
        assignee=member,
        goal=None,
        due_date=date.today() + timedelta(days=5),
    )
    update_task_progress(
        task=task,
        actor=member,
        status="in_progress",
        progress=40,
        note="契约进展说明",
        images=[_png_file("进展图.png")],
    )
    add_comment(
        task=task,
        actor=member,
        content="契约评论",
        images=[_png_file("评论图.png")],
    )
    add_attachment(actor=owner, target=task, uploaded_file=_png_file("附件图.png"))
    add_reminder(task=task, actor=owner, offset_minutes=1440)
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "outsider": outsider,
        "initiative": initiative,
        "task": task,
    }


def _assert_post_forms_have_csrf(html):
    forms = re.findall(r"<form\b[^>]*method=[\"']?post[\"']?[^>]*>.*?</form>", html, re.S | re.I)
    assert forms, "expected at least one POST form"
    for form in forms:
        assert 'name="csrfmiddlewaretoken"' in form, form[:240]


def test_static_assets_served_and_post_forms_keep_csrf_field(db_session, client):
    w = _world(db_session)
    for path in (
        "/static/js/app.js",
        "/static/css/app.css",
        "/static/css/admin.css",
        "/static/css/flask_admin.css",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
    js = client.get("/static/js/app.js").get_data(as_text=True)
    for marker in (
        "csrfmiddlewaretoken",
        "data-progress-form",
        "data-progress-submit-url",
        "data-progress-feed-url",
        "data-watch-url",
        "data-comment-form",
        "data-reminder-form",
        "data-image-uploader",
        "data-lightbox-image",
        "data-board-root",
        "data-auto-filter",
        "data-goal-delete-open",
    ):
        assert marker in js

    _assert_post_forms_have_csrf(client.get("/login/").get_data(as_text=True))

    _login(client, "owner")
    pages = [
        "/",
        f"/initiatives/{w['initiative'].id}/",
        f"/initiatives/{w['initiative'].id}/edit/",
        f"/initiatives/{w['initiative'].id}/goals/",
        f"/initiatives/{w['initiative'].id}/members/",
        f"/initiatives/{w['initiative'].id}/tasks/",
        f"/initiatives/{w['initiative'].id}/tasks/?view=board",
        f"/initiatives/{w['initiative'].id}/tasks/new/",
        f"/tasks/{w['task'].id}/",
        f"/tasks/{w['task'].id}/edit/",
        f"/tasks/{w['task'].id}/drawer/",
        "/my-tasks/",
        f"/initiatives/{w['initiative'].id}/meetings/",
        f"/initiatives/{w['initiative'].id}/meetings/new/",
        "/overview/",
    ]
    for page in pages:
        resp = client.get(page)
        assert resp.status_code == 200, page
        _assert_post_forms_have_csrf(resp.get_data(as_text=True))


def test_task_pages_dom_and_data_attributes_match_app_js(db_session, client):
    w = _world(db_session)
    init_id = w["initiative"].id
    task_id = w["task"].id
    _login(client, "owner")
    list_html = client.get(f"/initiatives/{init_id}/tasks/").get_data(as_text=True)
    for text in (
        "data-auto-filter",
        "data-task-drawer",
        'data-drawer-url="/tasks/',
        'data-task-row="',
        "data-row-status",
        "data-row-meter",
        "data-row-progress",
        "data-row-updated",
        "id=\"image-lightbox\"",
        "data-task-drawer-content",
    ):
        assert text in list_html, text
    board_html = client.get(f"/initiatives/{init_id}/tasks/?view=board").get_data(as_text=True)
    for text in (
        "data-board-root",
        "data-board-feedback",
        "data-board-column=",
        "data-board-cards",
        "data-board-count",
        "data-board-task-id=",
        "data-update-url=",
        'draggable="true"',
        "data-drawer-url=",
    ):
        assert text in board_html, text
    calendar_html = client.get(f"/initiatives/{init_id}/tasks/?view=calendar").get_data(as_text=True)
    for text in ("calendar-grid", "calendar-weekday", "data-task-drawer", "data-drawer-url="):
        assert text in calendar_html, text

    detail_html = client.get(f"/tasks/{task_id}/").get_data(as_text=True)
    for text in (
        "data-progress-control",
        "data-progress-range",
        "data-progress-input",
        "data-image-uploader",
        "data-max-images=\"6\"",
        "data-image-input",
        "data-image-previews",
        "data-image-error",
        "data-image-preview",
        "data-preview-title",
        "data-download-url",
        "data-preview-group",
        "data-timeline-root",
        "data-timeline-filter=",
        "data-timeline-item",
        "data-timeline-kind=",
        "data-timeline-count=",
        "data-timeline-empty",
        "data-comments-panel",
        "data-comment-form",
        "data-comment-input",
        "data-comment-parent",
        "data-comment-reply-bar",
        "data-mention-insert",
        "data-reminder-panel",
        "data-reminder-form",
        "data-reminder-feedback",
        'enctype="multipart/form-data"',
        "csrfmiddlewaretoken",
    ):
        assert text in detail_html, text
    assert 'name="images"' in detail_html
    assert 'name="file"' in detail_html
    assert "multiple" in detail_html

    drawer_html = client.get(f"/tasks/{task_id}/drawer/?next=/my-tasks/").get_data(as_text=True)
    for text in (
        "data-drawer-summary",
        "data-task-id=",
        "data-progress-form",
        "data-progress-submit-url=",
        "data-progress-feed-url=",
        "data-progress-limit-input",
        "data-progress-submit",
        "data-progress-note",
        "data-progress-feedback",
        "data-progress-error",
        "data-progress-feed-root",
        "data-progress-filter=",
        "data-progress-filter-bar",
        "data-progress-count=",
        "data-progress-total=",
        "data-progress-total-label",
        "data-progress-total-tab",
        "data-progress-entry",
        "data-has-note=",
        "data-has-changes=",
        "data-progress-empty",
        "data-progress-filter-empty",
        "data-progress-load-more",
        "data-quick-complete",
        "data-watch-toggle",
        "data-watch-url=",
        "data-drawer-tab=",
        "data-drawer-panel=",
        "data-comments-panel",
        "data-image-uploader",
        "data-reminder-panel",
        "data-reminder-form",
        "进展图.png",
        "附件图.png",
    ):
        assert text in drawer_html, text
    assert 'name="next" value="/my-tasks/"' in drawer_html

    my_html = client.get("/my-tasks/").get_data(as_text=True)
    assert "data-auto-filter" in my_html


def test_ajax_json_contracts_and_error_shapes(db_session, client):
    w = _world(db_session)
    task_id = w["task"].id
    _login(client, "member")

    resp = client.post(
        f"/tasks/{task_id}/progress/",
        data={
            "status": "in_progress",
            "progress": "65",
            "note": "AJAX 进展",
            "limit": "8",
            "images": (BytesIO(_png_bytes()), "ajax.png"),
        },
        content_type="multipart/form-data",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    for key in (
        "ok",
        "task_id",
        "message",
        "summary_html",
        "feed_html",
        "status",
        "status_label",
        "progress",
        "updated_at",
        "total_count",
        "loaded_count",
        "limit",
        "has_more",
        "can_quick_complete",
    ):
        assert key in payload, key
    assert payload["ok"] is True and payload["progress"] == 65
    assert payload["task_id"] == task_id
    assert "data-drawer-summary" in payload["summary_html"]
    assert "data-progress-entry" in payload["feed_html"]
    assert "AJAX 进展" in payload["feed_html"]
    assert "ajax.png" in payload["feed_html"]
    assert "data-progress-images" in payload["feed_html"]

    feed = client.get(
        f"/tasks/{task_id}/progress-feed/?limit=1",
        headers={"X-Requested-With": "XMLHttpRequest"},
    ).get_json()
    for key in ("ok", "html", "total_count", "loaded_count", "limit", "has_more"):
        assert key in feed, key
    assert feed["ok"] is True and feed["limit"] == 1 and feed["has_more"] is True
    assert "progress-date-group" in feed["html"]

    comment_id = db.session.scalar(
        db.select(__import__("flask_app.models", fromlist=["TaskComment"]).TaskComment.id)
    )
    resp = client.post(
        f"/tasks/{task_id}/comments/add/",
        data={"content": "AJAX 评论", "parent": "", "next": f"/tasks/{task_id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    payload = resp.get_json()
    assert resp.status_code == 200
    for key in ("ok", "html", "message", "watching", "watchers_count"):
        assert key in payload
    assert payload["ok"] is True and "data-comments-panel" in payload["html"]
    assert "AJAX 评论" in payload["html"]

    resp = client.post(
        f"/tasks/{task_id}/comments/add/",
        data={"content": "回复", "parent": str(comment_id), "next": f"/tasks/{task_id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert "comment-item--reply" in resp.get_json()["html"]

    resp = client.post(
        f"/tasks/{task_id}/watch/",
        data={"next": f"/tasks/{task_id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    payload = resp.get_json()
    for key in ("ok", "html", "watching", "watchers_count"):
        assert key in payload
    assert payload["ok"] is True

    resp = client.post(
        f"/tasks/{task_id}/reminders/add/",
        data={"preset": "2h", "next": f"/tasks/{task_id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 403 and resp.get_json()["ok"] is False
    client.post("/logout/")
    _login(client, "owner")
    resp = client.post(
        f"/tasks/{task_id}/reminders/add/",
        data={"preset": "2h", "next": f"/tasks/{task_id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    payload = resp.get_json()
    assert payload["ok"] is True and "html" in payload and "message" in payload
    assert "data-reminder-panel" in payload["html"]
    from flask_app.models import TaskReminder

    reminder = db.session.scalar(
        db.select(TaskReminder).where(TaskReminder.offset_minutes == 120)
    )
    resp = client.post(
        f"/tasks/{task_id}/reminders/{reminder.id}/delete/",
        data={"next": f"/tasks/{task_id}/"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    payload = resp.get_json()
    assert payload["ok"] is True and "html" in payload and "message" in payload

    # error shapes: validation 400 and permission 403 both JSON for AJAX
    client.post("/logout/")
    _login(client, "member")
    resp = client.post(
        f"/tasks/{task_id}/progress/",
        data={"status": "in_progress", "progress": "999"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 400
    assert resp.get_json()["ok"] is False and resp.get_json()["error"]

    resp = client.post(
        f"/tasks/{task_id}/comments/add/",
        data={"content": "   "},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 400
    assert resp.get_json()["ok"] is False and resp.get_json()["error"]

    resp = client.post(
        f"/tasks/{task_id}/reminders/add/",
        data={"preset": "bogus"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 400
    assert resp.get_json()["ok"] is False

    client.post("/logout/")
    _login(client, "outsider")
    resp = client.post(
        f"/tasks/{task_id}/progress/",
        data={"status": "in_progress", "progress": "10"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 403
    assert resp.get_json()["ok"] is False and resp.get_json()["error"]

    resp = client.post(
        f"/tasks/{task_id}/reminders/add/",
        data={"preset": "2h"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 403
    assert resp.get_json()["ok"] is False


def test_attachment_upload_contract_and_export_headers(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    resp = client.post(
        f"/attachments/task/{w['task'].id}/upload/",
        data={"file": (BytesIO(_png_bytes()), "契约上传.png", "image/png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/tasks/{w['task'].id}/"
    html = client.get(f"/tasks/{w['task'].id}/").get_data(as_text=True)
    assert "契约上传.png" in html
    assert "/preview/" in html and "/download/" in html
    export = client.get(f"/initiatives/{w['initiative'].id}/tasks/export/")
    assert export.status_code == 200
    assert (
        export.headers["Content-Type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment;" in export.headers["Content-Disposition"]


def test_html_escaping_and_safe_next_redirects(db_session, client):
    w = _world(db_session)
    task = w["task"]
    task.title = '<script>alert("x")</script>'
    db_session.add(
        __import__("flask_app.models", fromlist=["TaskComment"]).TaskComment(
            task_id=task.id,
            author_id=w["member"].id,
            content="<img src=x onerror=alert(1)>",
        )
    )
    db_session.commit()
    _login(client, "member")
    for path in (
        f"/initiatives/{w['initiative'].id}/tasks/",
        f"/tasks/{task.id}/",
        f"/tasks/{task.id}/drawer/",
        "/my-tasks/",
    ):
        html = client.get(path).get_data(as_text=True)
        assert '<script>alert("x")</script>' not in html, path
        assert "&lt;script&gt;" in html, path
    detail = client.get(f"/tasks/{task.id}/").get_data(as_text=True)
    assert "<img src=x onerror=alert(1)>" not in detail
    assert "&lt;img src=x onerror=alert(1)&gt;" in detail

    resp = client.post(
        f"/tasks/{task.id}/progress/",
        data={
            "status": "in_progress",
            "progress": 50,
            "note": "safe next",
            "next": "//evil.example/steal",
        },
    )
    assert resp.status_code == 302
    assert "evil.example" not in resp.headers["Location"]
    assert resp.headers["Location"] == f"/tasks/{task.id}/"

    resp = client.post(
        f"/tasks/{task.id}/comments/add/",
        data={"content": "safe", "next": "https://evil.example/"},
    )
    assert resp.status_code == 302
    assert "evil.example" not in resp.headers["Location"]
    assert resp.headers["Location"] == f"/tasks/{task.id}/"

    client.post("/logout/")
    resp = client.post(
        "/login/",
        data={"username": "member", "password": "x", "next": "//evil.example/"},
    )
    assert resp.status_code == 302
    assert "evil.example" not in resp.headers["Location"]
    assert resp.headers["Location"] == "/"


def test_ajax_errors_return_json_for_csrf_and_404(tmp_path):
    from flask_app import create_app

    app = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": True,
            "SQLITE_PATH": str(tmp_path / "csrf.sqlite3"),
            "MEDIA_ROOT": str(tmp_path / "media"),
            "SECRET_KEY": "csrf-test",
        }
    )
    client = app.test_client()
    resp = client.post(
        "/tasks/1/progress/",
        data={"status": "in_progress", "progress": "10"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["ok"] is False and payload["error"]
    resp = client.get(
        "/definitely-not-a-page/",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 404
    payload = resp.get_json()
    assert payload["ok"] is False and payload["error"]


def test_backslash_safe_next_is_rejected_for_task_redirects(db_session, client):
    w = _world(db_session)
    task = w["task"]
    _login(client, "member")
    resp = client.post(
        f"/tasks/{task.id}/progress/",
        data={
            "status": "in_progress",
            "progress": 45,
            "note": "backslash next",
            "next": "/\\evil.example/steal",
        },
    )
    assert resp.status_code == 302
    assert "evil.example" not in resp.headers["Location"]
    assert resp.headers["Location"] == f"/tasks/{task.id}/"
