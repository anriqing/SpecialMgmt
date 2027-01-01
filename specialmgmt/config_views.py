from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from specialmgmt import config_store
from specialmgmt.config_forms import ConfigForm, form_sections


def _require_staff(request):
    if not request.user.is_staff:
        raise PermissionDenied("仅系统管理员可管理配置")


@login_required
@require_http_methods(["GET", "POST"])
def config_edit(request):
    _require_staff(request)
    existing = config_store.read_values()
    if request.method == "POST":
        form = ConfigForm(request.POST, existing=existing)
        if form.is_valid():
            config_store.write_values(form.resolved_values())
            messages.success(request, "配置已保存到 config.ini，重启服务后生效。")
            return redirect("config_edit")
    else:
        form = ConfigForm(existing=existing)
    return render(
        request,
        "manage/config_form.html",
        {"form": form, "sections": form_sections(form)},
    )
