"""Attachment upload, download, image preview and delete routes."""

import mimetypes
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    request,
    send_file,
)
from flask_login import current_user, login_required

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import ActivityLog, Attachment, Initiative, Meeting, Task, TaskComment
from flask_app.services.attachments import (
    add_attachment,
    delete_attachment,
    resolve_attachment_target,
    resolve_task_for_target,
)
from flask_app.views.utils import get_or_404

attachments_bp = Blueprint("attachments", __name__)

PREVIEW_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
}


def _redirect_for_target(target):
    if isinstance(target, Initiative):
        return f"/initiatives/{target.id}/"
    if isinstance(target, Meeting):
        return f"/meetings/{target.id}/"
    if isinstance(target, Task):
        return f"/tasks/{target.id}/"
    if isinstance(target, (ActivityLog, TaskComment)):
        task = resolve_task_for_target(target)
        if task is not None:
            return f"/tasks/{task.id}/"
    return "/"


def _attachment_path(relative_path: str) -> Path:
    return Path(current_app.config["MEDIA_ROOT"]) / relative_path


@attachments_bp.route(
    "/attachments/<target_type>/<int:object_id>/upload/", methods=["POST"]
)
@login_required
def attachment_upload(target_type, object_id):
    target = resolve_attachment_target(target_type, object_id)
    if target is None:
        abort(404)
    redirect_url = _redirect_for_target(target)
    uploaded_file = request.files.get("file")
    if uploaded_file is None or not uploaded_file.filename:
        flash("请选择文件", "error")
        return redirect(redirect_url)
    try:
        add_attachment(actor=current_user, target=target, uploaded_file=uploaded_file)
    except ValidationError as exc:
        flash("; ".join(exc.messages), "error")
    else:
        flash("附件已上传", "success")
    return redirect(redirect_url)


@attachments_bp.route("/attachments/<int:pk>/download/")
@login_required
def attachment_download(pk):
    attachment = get_or_404(Attachment, pk)
    path = _attachment_path(attachment.file)
    if not path.is_file():
        abort(404)
    mime_type = (
        attachment.mime_type
        or mimetypes.guess_type(attachment.original_name or attachment.file)[0]
        or "application/octet-stream"
    )
    response = send_file(
        path,
        mimetype=mime_type,
        as_attachment=True,
        download_name=attachment.original_name or path.name,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@attachments_bp.route("/attachments/<int:pk>/preview/")
@login_required
def attachment_preview(pk):
    attachment = get_or_404(Attachment, pk)
    if not attachment.is_image or attachment.mime_type not in PREVIEW_MIME_TYPES:
        abort(404)
    relative = attachment.file
    using_thumbnail = False
    if request.args.get("size") != "full" and attachment.thumbnail:
        thumb_path = _attachment_path(attachment.thumbnail)
        if thumb_path.is_file():
            relative = attachment.thumbnail
            using_thumbnail = True
    path = _attachment_path(relative)
    if not path.is_file():
        abort(404)
    response = send_file(
        path,
        mimetype="image/png" if using_thumbnail else attachment.mime_type,
        as_attachment=False,
        download_name=attachment.original_name,
        max_age=0,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@attachments_bp.route("/attachments/<int:pk>/delete/", methods=["POST"])
@login_required
def attachment_delete(pk):
    attachment = get_or_404(Attachment, pk)
    target = attachment.target
    redirect_url = _redirect_for_target(target)
    try:
        delete_attachment(actor=current_user, attachment=attachment)
    except ValidationError as exc:
        flash("; ".join(exc.messages), "error")
    else:
        flash("附件已移除", "success")
    return redirect(redirect_url)
