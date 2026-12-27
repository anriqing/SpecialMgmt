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


def _target_detail_url_name(target) -> str:
    if isinstance(target, Initiative):
        return "initiative_detail"
    if isinstance(target, Meeting):
        return "meeting_detail"
    return "task_detail"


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
    return redirect(_target_detail_url_name(target), pk=target.pk)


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
@require_http_methods(["POST"])
def attachment_delete(request, pk):
    attachment = get_object_or_404(Attachment, pk=pk)
    target = attachment.target
    url_name = _target_detail_url_name(target) if target is not None else None
    target_pk = target.pk if target is not None else None
    delete_attachment(actor=request.user, attachment=attachment)
    messages.success(request, "附件已移除")
    if url_name is None:
        return redirect("initiative_list")
    return redirect(url_name, pk=target_pk)
