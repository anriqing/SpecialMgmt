"""Attachment target resolution and view-item helpers (upload ported in Task 12)."""

from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Attachment,
    Initiative,
    Meeting,
    Task,
    TaskComment,
)
from flask_app.services.permissions import can_delete_attachment

TARGET_TYPES = {
    Initiative: "initiative",
    Meeting: "meeting",
    Task: "task",
    ActivityLog: "activity_log",
    TaskComment: "comment",
}


def target_type_for(target):
    for model, target_type in TARGET_TYPES.items():
        if isinstance(target, model):
            return target_type
    return None


def resolve_attachment_target(target_type: str, target_id: int):
    mapping = {
        "initiative": Initiative,
        "meeting": Meeting,
        "task": Task,
        "activity_log": ActivityLog,
        "comment": TaskComment,
    }
    model = mapping.get(target_type)
    if model is None:
        return None
    return db.session.get(model, target_id)


def attachment_items_for_target(target, actor, limit=None):
    target_type = target_type_for(target)
    if target is None or target_type is None or getattr(target, "id", None) is None:
        return [], 0
    query = (
        db.select(Attachment)
        .where(
            Attachment.target_type == target_type,
            Attachment.target_id == target.id,
        )
        .order_by(Attachment.uploaded_at.desc(), Attachment.id.desc())
    )
    total = db.session.scalar(
        db.select(db.func.count())
        .select_from(Attachment)
        .where(
            Attachment.target_type == target_type,
            Attachment.target_id == target.id,
        )
    ) or 0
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
