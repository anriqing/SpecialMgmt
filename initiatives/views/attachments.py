from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_http_methods

from initiatives.models import Attachment, Initiative, Meeting
from initiatives.services.attachments import (
    add_attachment,
    delete_attachment,
    resolve_target,
)
from initiatives.services.images import ALLOWED_IMAGE_FORMATS
from initiatives.services.permissions import resolve_task_for_target


def _target_detail(target):
    if isinstance(target, Initiative):
        return "initiative_detail", target.pk
    if isinstance(target, Meeting):
        return "meeting_detail", target.pk
    task = resolve_task_for_target(target)
    if task is not None:
        return "task_detail", task.pk
    return None


@login_required
@require_http_methods(["POST"])
def attachment_upload(request, target_type, object_id):
    target = resolve_target(target_type, object_id)
    if target is None:
        raise Http404("附件目标不存在")
    if "file" not in request.FILES:
        messages.error(request, "请选择文件")
    else:
        try:
            add_attachment(
                actor=request.user,
                target=target,
                uploaded_file=request.FILES["file"],
            )
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, "附件已上传")
    destination = _target_detail(target)
    if destination is None:
        return redirect("initiative_list")
    return redirect(destination[0], pk=destination[1])


@login_required
def attachment_download(request, pk):
    attachment = get_object_or_404(Attachment, pk=pk)
    return FileResponse(
        attachment.file.open("rb"),
        as_attachment=True,
        filename=attachment.original_name,
        content_type=attachment.mime_type or "application/octet-stream",
    )


@login_required
def attachment_preview(request, pk):
    attachment = get_object_or_404(Attachment, pk=pk)
    allowed_mimes = set(ALLOWED_IMAGE_FORMATS.values())
    if not attachment.is_image or attachment.mime_type not in allowed_mimes:
        raise Http404("图片不存在")
    use_full = request.GET.get("size") == "full"
    if use_full:
        field = attachment.file
        content_type = attachment.mime_type
    elif attachment.thumbnail and attachment.thumbnail.name:
        field = attachment.thumbnail
        content_type = "image/png"
    else:
        field = attachment.file
        content_type = attachment.mime_type
    if not field or not field.name or not field.storage.exists(field.name):
        raise Http404("图片不存在")
    response = FileResponse(
        field.open("rb"),
        as_attachment=False,
        filename=attachment.original_name,
        content_type=content_type,
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
@require_http_methods(["POST"])
def attachment_delete(request, pk):
    attachment = get_object_or_404(Attachment, pk=pk)
    target = attachment.target
    destination = _target_detail(target) if target is not None else None
    delete_attachment(actor=request.user, attachment=attachment)
    messages.success(request, "附件已移除")
    if destination is None:
        return redirect("initiative_list")
    return redirect(destination[0], pk=destination[1])
