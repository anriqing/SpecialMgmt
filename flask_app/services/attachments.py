"""Attachment upload, image validation, preview metadata and cleanup."""

import os
import re
import uuid
from datetime import datetime
from pathlib import Path

from flask import current_app, has_app_context, url_for

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Attachment,
    Initiative,
    Meeting,
    Task,
    TaskComment,
)
from flask_app.models.common import utcnow
from flask_app.services.history import log_activity
from flask_app.services.images import (
    IMAGE_MAX_MB,
    file_size,
    make_thumbnail,
    validate_image,
)
from flask_app.services.permissions import (
    _is_authenticated,
    can_delete_attachment,
    can_update_task_progress,
    can_upload_attachment,
    resolve_task_for_target,
)

TARGET_TYPES = {
    Initiative: "initiative",
    Meeting: "meeting",
    Task: "task",
    ActivityLog: "activity_log",
    TaskComment: "comment",
}
TARGET_MODELS = {value: model for model, value in TARGET_TYPES.items()}
PROGRESS_IMAGE_MAX_COUNT = 6
_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def target_type_for(target):
    for model, target_type in TARGET_TYPES.items():
        if isinstance(target, model):
            return target_type
    return None


def resolve_attachment_target(target_type: str, target_id: int):
    model = TARGET_MODELS.get(target_type)
    if model is None:
        return None
    return db.session.get(model, target_id)


def resolve_target(target_type: str, object_id: int):
    return resolve_attachment_target(target_type, object_id)


def _initiative_of(target):
    if isinstance(target, Initiative):
        return target
    if isinstance(target, ActivityLog):
        return target.initiative
    if isinstance(target, TaskComment):
        return target.task.initiative
    if isinstance(target, (Task, Meeting)):
        return target.initiative
    return None


def _media_root() -> Path:
    root = current_app.config["MEDIA_ROOT"]
    return Path(root)


def _safe_file_name(filename: str) -> str:
    base = os.path.basename((filename or "file").replace("\\", "/"))
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", base).strip() or "file"
    return cleaned[:120]


def _image_max_mb():
    if has_app_context():
        return current_app.config.get("IMAGE_MAX_MB", IMAGE_MAX_MB)
    return IMAGE_MAX_MB


def _is_intended_image(original_name: str, mime_type: str) -> bool:
    if (mime_type or "").lower().startswith("image/"):
        return True
    _, ext = os.path.splitext(original_name or "")
    return ext.lower() in _IMAGE_EXTENSIONS


def _write_bytes(relative_path: str, content: bytes):
    target = _media_root() / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)


def _write_upload(uploaded_file, relative_path: str):
    uploaded_file.seek(0)
    _write_bytes(relative_path, uploaded_file.read())
    uploaded_file.seek(0)


def _delete_relative(relative_path: str):
    if not relative_path:
        return
    target = Path(relative_path)
    if not target.is_absolute():
        target = _media_root() / target
    try:
        target.unlink(missing_ok=True)
    except OSError:
        pass


def _cleanup_attachment_files(attachment):
    if attachment is None:
        return
    _delete_relative(attachment.file)
    _delete_relative(attachment.thumbnail)


def _validate_image_files(files):
    files = list(files or [])
    if len(files) > PROGRESS_IMAGE_MAX_COUNT:
        raise ValidationError(f"最多上传 {PROGRESS_IMAGE_MAX_COUNT} 张图片")
    prepared = []
    for uploaded_file in files:
        if not uploaded_file:
            continue
        meta = validate_image(uploaded_file, max_mb=_image_max_mb())
        thumb = make_thumbnail(uploaded_file, meta=meta)
        prepared.append((uploaded_file, meta, thumb))
    return prepared


def _create_image_attachments(*, actor, target, files, _commit=True):
    target_type = target_type_for(target)
    if target_type is None or getattr(target, "id", None) is None:
        raise ValidationError("附件目标无效")
    prepared = _validate_image_files(files)
    if not prepared:
        return []
    created = []
    try:
        for uploaded_file, meta, thumb in prepared:
            now = datetime.now()
            original_name = _safe_file_name(uploaded_file.filename or "file")
            relative = f"attachments/{now:%Y/%m}/{uuid.uuid4().hex}_{original_name}"
            thumb_relative = f"attachments/thumbnails/{now:%Y/%m}/{uuid.uuid4().hex}.png"
            size = file_size(uploaded_file)
            _write_upload(uploaded_file, relative)
            _write_bytes(thumb_relative, thumb.read())
            attachment = Attachment(
                target_type=target_type,
                target_id=target.id,
                file=relative,
                thumbnail=thumb_relative,
                original_name=os.path.basename(uploaded_file.filename or "file"),
                size=size,
                mime_type=meta.mime_type,
                uploaded_by=actor,
                is_image=True,
                width=meta.width,
                height=meta.height,
                uploaded_at=utcnow(),
            )
            db.session.add(attachment)
            created.append(attachment)
        db.session.flush()
        if _commit:
            db.session.commit()
    except Exception:
        db.session.rollback()
        for attachment in created:
            _cleanup_attachment_files(attachment)
        raise
    return created


def add_attachment(*, actor, target, uploaded_file):
    if not can_upload_attachment(actor, target):
        raise PermissionError("无权上传附件")
    if uploaded_file is None:
        raise ValidationError("请选择文件")
    size = file_size(uploaded_file)
    if size <= 0:
        raise ValidationError("附件为空")
    original_name = os.path.basename(uploaded_file.filename or "file")
    mime_type = getattr(uploaded_file, "content_type", "") or ""
    is_image = _is_intended_image(original_name, mime_type)
    meta = None
    thumb = None
    if is_image:
        meta = validate_image(uploaded_file, max_mb=_image_max_mb())
        thumb = make_thumbnail(uploaded_file, meta=meta)
        mime_type = meta.mime_type
    else:
        max_mb = current_app.config.get("ATTACHMENT_MAX_MB", 20)
        if size > max_mb * 1024 * 1024:
            raise ValidationError(f"附件不能超过 {max_mb} MB")
    target_type = target_type_for(target)
    now = datetime.now()
    safe_name = _safe_file_name(original_name)
    relative = f"attachments/{now:%Y/%m}/{uuid.uuid4().hex}_{safe_name}"
    thumb_relative = (
        f"attachments/thumbnails/{now:%Y/%m}/{uuid.uuid4().hex}.png" if thumb else ""
    )
    attachment = None
    try:
        _write_upload(uploaded_file, relative)
        if thumb is not None:
            _write_bytes(thumb_relative, thumb.read())
        attachment = Attachment(
            target_type=target_type,
            target_id=target.id,
            file=relative,
            thumbnail=thumb_relative,
            original_name=original_name,
            size=size,
            mime_type=mime_type,
            uploaded_by=actor,
            is_image=meta is not None,
            width=meta.width if meta else None,
            height=meta.height if meta else None,
            uploaded_at=utcnow(),
        )
        db.session.add(attachment)
        if isinstance(target, (Initiative, Meeting, Task)):
            log_activity(
                initiative=_initiative_of(target),
                actor=actor,
                entity=target,
                action="attachment_added",
                summary=f"上传附件「{original_name}」",
            )
        db.session.commit()
    except Exception:
        db.session.rollback()
        if attachment is not None:
            _cleanup_attachment_files(attachment)
        else:
            _delete_relative(relative)
            _delete_relative(thumb_relative)
        raise
    return attachment


def add_progress_images(*, actor, activity_log, files, _commit=True):
    task = resolve_task_for_target(activity_log)
    if (
        not isinstance(activity_log, ActivityLog)
        or task is None
        or activity_log.entity_type != "task"
        or activity_log.entity_id != task.id
        or not can_update_task_progress(actor, task)
    ):
        raise PermissionError("无权上传进展图片")
    return _create_image_attachments(
        actor=actor, target=activity_log, files=files, _commit=_commit
    )


def add_comment_images(*, actor, comment, files, _commit=True):
    task = resolve_task_for_target(comment)
    if (
        not isinstance(comment, TaskComment)
        or task is None
        or comment.task_id != task.id
        or not _is_authenticated(actor)
        or task.initiative.is_archived
        or task.status == "cancelled"
    ):
        raise PermissionError("无权上传评论图片")
    return _create_image_attachments(
        actor=actor, target=comment, files=files, _commit=_commit
    )


def delete_attachments_for_target(target):
    target_type = target_type_for(target)
    if target is None or target_type is None or getattr(target, "id", None) is None:
        return 0
    attachments = list(
        db.session.scalars(
            db.select(Attachment).where(
                Attachment.target_type == target_type,
                Attachment.target_id == target.id,
            )
        )
    )
    paths = []
    for attachment in attachments:
        paths.extend([attachment.file, attachment.thumbnail])
        db.session.delete(attachment)
    db.session.commit()
    for path in paths:
        _delete_relative(path)
    return len(attachments)


def delete_attachment(*, actor, attachment):
    if not can_delete_attachment(actor, attachment):
        raise PermissionError("无权移除附件")
    target = attachment.target
    file_path = attachment.file
    thumb_path = attachment.thumbnail
    target_type = attachment.target_type
    target_id = attachment.target_id
    try:
        if isinstance(target, (Initiative, Meeting, Task)):
            log_activity(
                initiative=_initiative_of(target),
                actor=actor,
                entity=target,
                action="attachment_removed",
                summary=f"移除附件「{attachment.original_name}」",
            )
        db.session.delete(attachment)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    _delete_relative(file_path)
    _delete_relative(thumb_path)


def attachment_items_for_target(target, actor, limit=None):
    target_type = target_type_for(target)
    if target is None or target_type is None or getattr(target, "id", None) is None:
        return [], 0
    base_where = (
        Attachment.target_type == target_type,
        Attachment.target_id == target.id,
    )
    total = db.session.scalar(
        db.select(db.func.count()).select_from(Attachment).where(*base_where)
    ) or 0
    query = (
        db.select(Attachment)
        .where(*base_where)
        .order_by(Attachment.uploaded_at.desc(), Attachment.id.desc())
    )
    attachments = list(
        db.session.scalars(query.limit(limit) if limit is not None else query)
    )
    items = []
    for attachment in attachments:
        is_image = attachment.is_image
        items.append(
            {
                "attachment": attachment,
                "can_delete": can_delete_attachment(actor, attachment),
                "is_image": is_image,
                "preview_url": (
                    f"/attachments/{attachment.id}/preview/" if is_image else ""
                ),
                "download_url": f"/attachments/{attachment.id}/download/",
            }
        )
    return items, total
