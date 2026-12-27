import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.ldap_sync import add_ldap_user, sync_ldap_users
from accounts.models import User

logger = logging.getLogger(__name__)


def _require_staff(request):
    if not request.user.is_staff:
        raise PermissionDenied("仅系统管理员可管理用户")


@login_required
def user_list(request):
    _require_staff(request)
    users = User.objects.all().order_by("display_name", "username")
    return render(
        request,
        "accounts/user_list.html",
        {"users": users, "ldap_enabled": settings.LDAP_ENABLED},
    )


@login_required
@require_http_methods(["POST"])
def ldap_user_add(request):
    _require_staff(request)
    username = request.POST.get("username", "").strip()
    try:
        user, created = add_ldap_user(username)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        action = "已添加" if created else "已更新"
        messages.success(request, f"{action} LDAP 用户 {user.label}（{user.username}）")
    return redirect("user_list")


@login_required
@require_http_methods(["POST"])
def ldap_user_sync(request):
    _require_staff(request)
    if not settings.LDAP_ENABLED:
        messages.error(request, "LDAP 未启用，无法同步用户")
        return redirect("user_list")
    try:
        result = sync_ldap_users()
    except Exception:
        logger.exception("LDAP user sync failed")
        messages.error(request, "同步 LDAP 用户失败，请检查 LDAP 配置或网络连接")
        return redirect("user_list")
    messages.success(
        request,
        f"LDAP 同步完成：新增 {len(result['created'])} 人，更新 {len(result['updated'])} 人，"
        f"冲突跳过 {len(result['conflicts'])} 人",
    )
    if result["conflicts"]:
        messages.warning(request, "以下用户名与本地账号冲突，已跳过：" + "、".join(result["conflicts"]))
    return redirect("user_list")
