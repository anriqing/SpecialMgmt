import os

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import reverse

from initiatives.models import (
    ActivityLog,
    Attachment,
    Initiative,
    Meeting,
    Task,
    TaskComment,
    TaskStatus,
)
from initiatives.services.history import log_activity
from initiatives.services.images import IMAGE_MAX_MB, make_thumbnail, validate_image
from initiatives.services.permissions import (
    _is_authenticated,
    can_delete_attachment,
    can_update_task_progress,
    can_upload_attachment,
    resolve_task_for_target,
)

TARGET_MODELS = {
    "initiative": Initiative,
    "meeting": Meeting,
    "task": Task,
    "activity_log": ActivityLog,
    "comment": TaskComment,
}
PROGRESS_IMAGE_MAX_COUNT = 6
_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def resolve_target(target_type: str, object_id: int):
    model = TARGET_MODELS.get(target_type)
    if model is None:
        return None
    return model.objects.filter(pk=object_id).first()


def attachment_items_for_target(target, actor, limit=None):
    if target is None or getattr(target, "pk", None) is None:
        return [], 0
    queryset = (
        Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(target),
            object_id=target.pk,
        )
        .select_related("uploaded_by")
        .order_by("-uploaded_at")
    )
    total = queryset.count()
    attachments = list(queryset[:limit] if limit is not None else queryset)
    items = []
    for attachment in attachments:
        is_image = attachment.is_image
        items.append(
            {
                "attachment": attachment,
                "can_delete": can_delete_attachment(actor, attachment),
                "is_image": is_image,
                "preview_url": (
                    reverse("attachment_preview", args=[attachment.pk]) if is_image else ""
                ),
                "download_url": reverse("attachment_download", args=[attachment.pk]),
            }
        )
    return items, total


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


def _is_intended_image(original_name: str, mime_type: str) -> bool:
    if (mime_type or "").lower().startswith("image/"):
        return True
    _, ext = os.path.splitext(original_name or "")
    return ext.lower() in _IMAGE_EXTENSIONS


def _image_max_mb():
    return getattr(settings, "IMAGE_MAX_MB", IMAGE_MAX_MB)


def _cleanup_attachment_files(attachment):
    if attachment is None:
        return
    if attachment.file and attachment.file.name:
        attachment.file.storage.delete(attachment.file.name)
    if attachment.thumbnail and attachment.thumbnail.name:
        attachment.thumbnail.storage.delete(attachment.thumbnail.name)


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


def _create_image_attachments(*, actor, target, files) -> list[Attachment]:
    prepared = _validate_image_files(files)
    if not prepared:
        return []
    created = []
    try:
        with transaction.atomic():
            for uploaded_file, meta, thumb in prepared:
                attachment = Attachment.objects.create(
                    content_type=ContentType.objects.get_for_model(target),
                    object_id=target.pk,
                    file=uploaded_file,
                    original_name=os.path.basename(uploaded_file.name),
                    size=uploaded_file.size,
                    mime_type=meta.mime_type,
                    uploaded_by=actor,
                    is_image=True,
                    width=meta.width,
                    height=meta.height,
                )
                created.append(attachment)
                attachment.thumbnail.save("thumbnail.png", thumb, save=False)
                attachment.save(update_fields=["thumbnail"])
    except Exception:
        for attachment in created:
            _cleanup_attachment_files(attachment)
        raise
    return created


def add_attachment(*, actor, target, uploaded_file) -> Attachment:
    if not can_upload_attachment(actor, target):
        raise PermissionDenied("无权上传附件")
    size = uploaded_file.size
    if size <= 0:
        raise ValidationError("附件为空")
    original_name = os.path.basename(uploaded_file.name)
    mime_type = getattr(uploaded_file, "content_type", "") or ""
    is_image = _is_intended_image(original_name, mime_type)
    meta = None
    thumb = None
    if is_image:
        meta = validate_image(uploaded_file, max_mb=_image_max_mb())
        thumb = make_thumbnail(uploaded_file, meta=meta)
        mime_type = meta.mime_type
    else:
        max_bytes = settings.ATTACHMENT_MAX_MB * 1024 * 1024
        if size > max_bytes:
            raise ValidationError(f"附件不能超过 {settings.ATTACHMENT_MAX_MB} MB")
    initiative = _initiative_of(target)
    attachment = None
    try:
        with transaction.atomic():
            attachment = Attachment.objects.create(
                content_type=ContentType.objects.get_for_model(target),
                object_id=target.pk,
                file=uploaded_file,
                original_name=original_name,
                size=size,
                mime_type=mime_type,
                uploaded_by=actor,
                is_image=meta is not None,
                width=meta.width if meta else None,
                height=meta.height if meta else None,
            )
            if thumb is not None:
                attachment.thumbnail.save("thumbnail.png", thumb, save=False)
                attachment.save(update_fields=["thumbnail"])
            log_activity(
                initiative=initiative,
                actor=actor,
                entity=target,
                action="attachment_added",
                summary=f"上传附件「{original_name}」",
            )
    except Exception:
        _cleanup_attachment_files(attachment)
        raise
    return attachment


def add_progress_images(*, actor, activity_log, files) -> list[Attachment]:
    task = resolve_task_for_target(activity_log)
    if (
        not isinstance(activity_log, ActivityLog)
        or task is None
        or activity_log.entity_type != "task"
        or activity_log.entity_id != task.pk
        or not can_update_task_progress(actor, task)
    ):
        raise PermissionDenied("无权上传进展图片")
    return _create_image_attachments(actor=actor, target=activity_log, files=files)


def add_comment_images(*, actor, comment, files) -> list[Attachment]:
    task = resolve_task_for_target(comment)
    if (
        not isinstance(comment, TaskComment)
        or task is None
        or comment.task_id != task.pk
        or not _is_authenticated(actor)
        or task.initiative.is_archived
        or task.status == TaskStatus.CANCELLED
    ):
        raise PermissionDenied("无权上传评论图片")
    return _create_image_attachments(actor=actor, target=comment, files=files)


def delete_attachments_for_target(target) -> int:
    if target is None or getattr(target, "pk", None) is None:
        return 0
    content_type = ContentType.objects.get_for_model(target)
    attachments = list(
        Attachment.objects.filter(content_type=content_type, object_id=target.pk)
    )
    for attachment in attachments:
        file_name = attachment.file.name if attachment.file else ""
        thumb_name = attachment.thumbnail.name if attachment.thumbnail else ""
        file_storage = attachment.file.storage if attachment.file else None
        thumb_storage = attachment.thumbnail.storage if attachment.thumbnail else None
        attachment.delete()
        if file_name:
            file_storage.delete(file_name)
        if thumb_name:
            thumb_storage.delete(thumb_name)
    return len(attachments)


def delete_attachment(*, actor, attachment) -> None:
    if not can_delete_attachment(actor, attachment):
        raise PermissionDenied("无权移除附件")
    target = attachment.target
    initiative = _initiative_of(target)
    file_name = attachment.file.name if attachment.file else ""
    thumb_name = attachment.thumbnail.name if attachment.thumbnail else ""
    file_storage = attachment.file.storage if attachment.file else None
    thumb_storage = attachment.thumbnail.storage if attachment.thumbnail else None
    with transaction.atomic():
        if isinstance(target, (Initiative, Meeting, Task)):
            log_activity(
                initiative=initiative,
                actor=actor,
                entity=target,
                action="attachment_removed",
                summary=f"移除附件「{attachment.original_name}」",
            )
        attachment.delete()
    if file_name:
        file_storage.delete(file_name)
    if thumb_name:
        thumb_storage.delete(thumb_name)
