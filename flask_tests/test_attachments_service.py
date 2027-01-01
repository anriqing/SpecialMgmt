from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.datastructures import FileStorage

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Attachment,
    Membership,
    Role,
    Task,
    TaskComment,
    TaskStatus,
)
from flask_app.services.accounts import create_user
from flask_app.services.attachments import (
    add_attachment,
    add_comment_images,
    delete_attachment,
    delete_attachments_for_target,
)
from flask_app.services.comments import add_comment
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task, update_task_progress


def _png_file(filename="照片.png", size=(400, 300)):
    buffer = BytesIO()
    Image.new("RGB", size, (30, 120, 200)).save(buffer, format="PNG")
    buffer.seek(0)
    return FileStorage(stream=buffer, filename=filename, content_type="image/png")


def _text_file(filename="说明.txt", content=b"hello"):
    return FileStorage(stream=BytesIO(content), filename=filename, content_type="text/plain")


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    member = create_user("member", password="x")
    outsider = create_user("outsider", password="x")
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
        "outsider": outsider,
        "initiative": initiative,
        "task": task,
    }


def test_add_image_and_text_attachments_write_files_and_activity(db_session, migrated_app):
    w = _world(db_session)
    image = add_attachment(actor=w["owner"], target=w["task"], uploaded_file=_png_file())
    assert image.is_image is True
    assert image.original_name == "照片.png"
    assert image.mime_type == "image/png"
    assert (image.width, image.height) == (400, 300)
    assert image.thumbnail
    media = Path(migrated_app.config["MEDIA_ROOT"])
    assert (media / image.file).is_file()
    assert (media / image.thumbnail).is_file()
    logs = db_session.scalars(
        db.select(ActivityLog).where(ActivityLog.entity_id == w["task"].id)
    ).all()
    assert any(log.action == "attachment_added" for log in logs)

    text = add_attachment(actor=w["owner"], target=w["task"], uploaded_file=_text_file())
    assert text.is_image is False
    assert text.mime_type == "text/plain"
    assert (media / text.file).is_file()

    with pytest.raises(PermissionError):
        add_attachment(actor=w["outsider"], target=w["task"], uploaded_file=_png_file())
    with pytest.raises(ValidationError, match="SVG"):
        svg = FileStorage(stream=BytesIO(b"<svg></svg>"), filename="x.svg", content_type="image/svg+xml")
        add_attachment(actor=w["owner"], target=w["task"], uploaded_file=svg)
    with pytest.raises(ValidationError):
        add_attachment(actor=w["owner"], target=w["task"], uploaded_file=_text_file("e.png", b"bad"))


def test_delete_attachment_files_and_activity(db_session, migrated_app):
    w = _world(db_session)
    image = add_attachment(actor=w["owner"], target=w["task"], uploaded_file=_png_file())
    media = Path(migrated_app.config["MEDIA_ROOT"])
    image_path = media / image.file
    thumb_path = media / image.thumbnail
    assert image_path.is_file() and thumb_path.is_file()
    with pytest.raises(PermissionError):
        delete_attachment(actor=w["member"], attachment=image)
    delete_attachment(actor=w["owner"], attachment=image)
    assert db_session.get(Attachment, image.id) is None
    assert not image_path.exists() and not thumb_path.exists()
    logs = db_session.scalars(
        db.select(ActivityLog).where(ActivityLog.entity_id == w["task"].id)
    ).all()
    assert any(log.action == "attachment_removed" for log in logs)


def test_delete_attachments_for_target_removes_rows_and_files(db_session, migrated_app):
    w = _world(db_session)
    image = add_attachment(actor=w["owner"], target=w["task"], uploaded_file=_png_file())
    text = add_attachment(actor=w["owner"], target=w["task"], uploaded_file=_text_file())
    media = Path(migrated_app.config["MEDIA_ROOT"])
    paths = [media / image.file, media / image.thumbnail, media / text.file]
    assert delete_attachments_for_target(w["task"]) == 2
    assert db_session.scalar(
        db.select(db.func.count()).select_from(Attachment).where(Attachment.target_type == "task")
    ) == 0
    assert all(not path.exists() for path in paths)


def test_progress_images_transactional_and_permissions(db_session, migrated_app):
    w = _world(db_session)
    task = update_task_progress(
        task=w["task"],
        actor=w["member"],
        status=TaskStatus.IN_PROGRESS,
        progress=30,
        note="带图片进展",
        images=[_png_file(), _png_file("second.png")],
    )
    log = db_session.scalar(
        db.select(ActivityLog).where(
            ActivityLog.entity_id == task.id, ActivityLog.action == "progress_updated"
        )
    )
    attachments = db_session.scalars(
        db.select(Attachment).where(
            Attachment.target_type == "activity_log", Attachment.target_id == log.id
        )
    ).all()
    assert len(attachments) == 2
    assert all(a.is_image for a in attachments)
    assert all((Path(migrated_app.config["MEDIA_ROOT"]) / a.file).is_file() for a in attachments)

    with pytest.raises(ValidationError):
        update_task_progress(
            task=w["task"],
            actor=w["member"],
            status=TaskStatus.IN_PROGRESS,
            progress=50,
            note="不应保存",
            images=[_png_file(), FileStorage(stream=BytesIO(b"bad"), filename="bad.png", content_type="image/png")],
        )
    db_session.refresh(task)
    assert task.progress == 30
    logs = db_session.scalars(
        db.select(ActivityLog).where(
            ActivityLog.entity_id == task.id,
            ActivityLog.action == "progress_updated",
            ActivityLog.note == "不应保存",
        )
    ).all()
    assert logs == []


def test_comment_images_and_permissions(db_session, migrated_app):
    w = _world(db_session)
    comment = add_comment(
        task=w["task"],
        actor=w["member"],
        content="带图评论",
        images=[_png_file("评论图.png")],
    )
    attachments = db_session.scalars(
        db.select(Attachment).where(
            Attachment.target_type == "comment", Attachment.target_id == comment.id
        )
    ).all()
    assert len(attachments) == 1
    assert attachments[0].uploaded_by_id == w["member"].id
    assert add_comment_images(actor=w["outsider"], comment=comment, files=[]) == []

    w["task"].status = TaskStatus.CANCELLED
    db_session.commit()
    with pytest.raises(PermissionError):
        add_comment_images(actor=w["owner"], comment=comment, files=[_png_file()])
