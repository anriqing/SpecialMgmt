from io import BytesIO

from PIL import Image
from werkzeug.datastructures import FileStorage

from flask_app.extensions import db
from flask_app.models import ActivityLog, Attachment, Membership, Role, Task, TaskComment
from flask_app.services.accounts import create_user
from flask_app.services.comments import add_comment
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task, update_task_progress


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _png_bytes(size=(300, 200), color=(30, 120, 200)):
    buffer = BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def _upload(filename="屏幕截图.png", content=None, content_type="image/png"):
    data = {"file": (BytesIO(content or _png_bytes()), filename, content_type)}
    return data


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    initiative = create_initiative(actor=admin, name="附件专项", owner_ids=[owner.id])
    db_session.add(Membership(initiative_id=initiative.id, user_id=member.id, role=Role.MEMBER))
    db_session.commit()
    task = create_task(
        initiative=initiative, actor=owner, kind="other", title="附件任务", assignee=member
    )
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "initiative": initiative,
        "task": task,
    }


def test_upload_download_preview_delete_flow(db_session, client, migrated_app):
    w = _world(db_session)
    task = w["task"]
    upload_url = f"/attachments/task/{task.id}/upload/"
    assert client.post(upload_url, data=_upload()).status_code == 302  # anonymous redirected to login
    _login(client, "owner")
    resp = client.post(upload_url, data=_upload(), follow_redirects=True)
    assert resp.status_code == 200
    assert "附件已上传" in resp.get_data(as_text=True)
    attachment = db_session.scalar(db.select(Attachment).where(Attachment.target_type == "task"))
    assert attachment is not None and attachment.is_image is True
    assert attachment.original_name == "屏幕截图.png"
    assert attachment.file and attachment.thumbnail
    detail_html = client.get(f"/tasks/{task.id}/").get_data(as_text=True)
    assert f"/attachments/{attachment.id}/preview/" in detail_html
    assert "屏幕截图.png" in detail_html
    assert "data-image-preview" in detail_html

    preview = client.get(f"/attachments/{attachment.id}/preview/")
    assert preview.status_code == 200
    assert preview.mimetype == "image/png"
    assert preview.headers["X-Content-Type-Options"] == "nosniff"
    assert "inline" in preview.headers.get("Content-Disposition", "")
    assert len(preview.data) > 0
    full = client.get(f"/attachments/{attachment.id}/preview/?size=full")
    assert full.status_code == 200
    assert len(full.data) == len(_png_bytes())
    download = client.get(f"/attachments/{attachment.id}/download/")
    assert download.status_code == 200
    assert "attachment" in download.headers["Content-Disposition"]

    client.post("/logout/")
    _login(client, "member")
    assert client.get(f"/attachments/{attachment.id}/preview/").status_code == 200
    assert client.post(f"/attachments/{attachment.id}/delete/").status_code == 403
    client.post("/logout/")
    _login(client, "owner")
    resp = client.post(f"/attachments/{attachment.id}/delete/", follow_redirects=True)
    assert "附件已移除" in resp.get_data(as_text=True)
    assert db_session.get(Attachment, attachment.id) is None


def test_preview_rejects_non_images_and_anonymous(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    resp = client.post(
        f"/attachments/task/{w['task'].id}/upload/",
        data={"file": (BytesIO(b"plain text"), "notes.txt", "text/plain")},
        follow_redirects=True,
    )
    assert "附件已上传" in resp.get_data(as_text=True)
    attachment = db_session.scalar(db.select(Attachment).where(Attachment.target_type == "task"))
    assert attachment.is_image is False
    assert client.get(f"/attachments/{attachment.id}/preview/").status_code == 404
    assert client.get(f"/attachments/{attachment.id}/download/").status_code == 200
    client.post("/logout/")
    assert client.get(f"/attachments/{attachment.id}/preview/").status_code == 302
    assert client.get(f"/attachments/{attachment.id}/download/").status_code == 302


def test_progress_and_comment_images_render_and_appear_in_drawer(db_session, client):
    w = _world(db_session)
    task = w["task"]
    update_task_progress(
        task=task,
        actor=w["member"],
        status="in_progress",
        progress=40,
        note="带图进展",
        images=[
            FileStorage(
                stream=BytesIO(_png_bytes()), filename="p.png", content_type="image/png"
            )
        ],
    )
    log = db_session.scalar(
        db.select(ActivityLog).where(ActivityLog.action == "progress_updated")
    )
    assert log is not None
    _login(client, "member")
    html = client.get(f"/tasks/{task.id}/").get_data(as_text=True)
    assert "data-progress-images" in html
    assert "progress-image-tile" in html
    assert "data-image-uploader" in html
    assert 'data-max-images="6"' in html

    resp = client.post(
        f"/tasks/{task.id}/comments/add/",
        data={"content": "带图评论", "images": (BytesIO(_png_bytes()), "评论图.png")},
        content_type="multipart/form-data",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    payload = resp.get_json()
    assert payload["ok"] is True
    assert "data-progress-images" in payload["html"]
    assert "评论图.png" in payload["html"]
    comment = db_session.scalar(db.select(TaskComment).where(TaskComment.content == "带图评论"))
    assert comment is not None
    drawer = client.get(f"/tasks/{task.id}/drawer/").get_data(as_text=True)
    assert "带图进展" in drawer and "progress-image-tile" in drawer


def test_invalid_image_post_shows_error_and_does_not_save(db_session, client):
    w = _world(db_session)
    _login(client, "member")
    resp = client.post(
        f"/tasks/{w['task'].id}/progress/",
        data={
            "status": "in_progress",
            "progress": 10,
            "note": "坏图",
            "images": (BytesIO(b"not-image"), "broken.png"),
        },
        content_type="multipart/form-data",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert resp.status_code == 400
    assert "图片" in resp.get_json()["error"]
    db_session.refresh(w["task"])
    assert w["task"].progress == 0
    assert db_session.scalar(db.select(Attachment)) is None


def test_jpeg_thumbnail_preview_serves_png_mime_and_initiative_upload_form(db_session, client):
    w = _world(db_session)
    _login(client, "owner")
    detail = client.get(f"/initiatives/{w['initiative'].id}/").get_data(as_text=True)
    assert f'action="/attachments/initiative/{w["initiative"].id}/upload/"' in detail

    jpg = BytesIO()
    Image.new("RGB", (240, 160), (40, 80, 120)).save(jpg, format="JPEG")
    jpg.seek(0)
    resp = client.post(
        f"/attachments/initiative/{w['initiative'].id}/upload/",
        data={"file": (jpg, "专项照片.jpg", "image/jpeg")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/initiatives/{w['initiative'].id}/"
    attachment = db_session.scalar(
        db.select(Attachment).where(Attachment.original_name == "专项照片.jpg")
    )
    assert attachment is not None and attachment.is_image is True
    thumb = client.get(f"/attachments/{attachment.id}/preview/")
    assert thumb.status_code == 200
    assert thumb.mimetype == "image/png"
    full = client.get(f"/attachments/{attachment.id}/preview/?size=full")
    assert full.status_code == 200
    assert full.mimetype == "image/jpeg"
