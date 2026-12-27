import os

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from initiatives.models import Attachment, Initiative, Meeting, Task
from initiatives.services.history import log_activity
from initiatives.services.permissions import can_delete_attachment, can_upload_attachment

TARGET_MODELS = {"initiative": Initiative, "meeting": Meeting, "task": Task}


def resolve_target(target_type: str, object_id: int):
    model = TARGET_MODELS.get(target_type)
    if model is None:
        return None
    return model.objects.filter(pk=object_id).first()


def _initiative_of(target):
    if isinstance(target, Initiative):
        return target
    return target.initiative


def add_attachment(*, actor, target, uploaded_file) -> Attachment:
    if not can_upload_attachment(actor, target):
        raise PermissionDenied("无权上传附件")
    size = uploaded_file.size
    if size <= 0:
        raise ValidationError("附件为空")
    max_bytes = settings.ATTACHMENT_MAX_MB * 1024 * 1024
    if size > max_bytes:
        raise ValidationError(f"附件不能超过 {settings.ATTACHMENT_MAX_MB} MB")
    original_name = os.path.basename(uploaded_file.name)
    mime_type = getattr(uploaded_file, "content_type", "") or ""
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
            )
            log_activity(
                initiative=initiative,
                actor=actor,
                entity=target,
                action="attachment_added",
                summary=f"上传附件「{original_name}」",
            )
    except Exception:
        if attachment is not None and attachment.file:
            attachment.file.delete(save=False)
        raise
    return attachment


def delete_attachment(*, actor, attachment) -> None:
    if not can_delete_attachment(actor, attachment):
        raise PermissionDenied("无权移除附件")
    target = attachment.target
    initiative = _initiative_of(target)
    storage = attachment.file.storage
    name = attachment.file.name
    with transaction.atomic():
        log_activity(
            initiative=initiative,
            actor=actor,
            entity=target,
            action="attachment_removed",
            summary=f"移除附件「{attachment.original_name}」",
        )
        attachment.delete()
    if name:
        storage.delete(name)
