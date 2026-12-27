from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from initiatives.forms import MemberAddForm
from initiatives.models import Initiative, Role
from initiatives.services.members import add_member, remove_member
from initiatives.services.permissions import can_edit_initiative

User = get_user_model()


@login_required
def member_list(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    base = initiative.memberships.select_related("user")
    stats = {
        "total": base.count(),
        "owner": base.filter(role=Role.OWNER).count(),
        "member": base.filter(role=Role.MEMBER).count(),
    }
    q = (request.GET.get("q") or "").strip()
    role = (request.GET.get("role") or "").strip()
    if role not in (Role.OWNER, Role.MEMBER):
        role = ""

    members = base
    if q:
        members = members.filter(
            Q(user__name__icontains=q)
            | Q(user__display_name__icontains=q)
            | Q(user__username__icontains=q)
            | Q(user__department__icontains=q)
        )
    if role:
        members = members.filter(role=role)

    context = {
        "initiative": initiative,
        "members": members.order_by("role", "user__display_name"),
        "form": MemberAddForm(),
        "can_manage": can_edit_initiative(request.user, initiative),
        "stats": stats,
        "filters": {"q": q, "role": role},
        "has_filter": bool(q or role),
    }
    return render(request, "initiatives/members.html", context)


@login_required
@require_http_methods(["POST"])
def member_add(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    if not can_edit_initiative(request.user, initiative):
        raise PermissionDenied("无权管理该专项成员")
    form = MemberAddForm(request.POST)
    if not form.is_valid():
        messages.error(request, "添加成员失败，请选择有效的用户")
        return redirect("member_list", pk=pk)
    user = form.cleaned_data["user"]
    try:
        add_member(initiative=initiative, actor=request.user, user=user)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, f"已添加成员 {user.label}")
    return redirect("member_list", pk=pk)


@login_required
@require_http_methods(["POST"])
def member_remove(request, pk, user_id):
    initiative = get_object_or_404(Initiative, pk=pk)
    user = get_object_or_404(User, pk=user_id)
    try:
        remove_member(initiative=initiative, actor=request.user, user=user)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, f"已移除成员 {user.label}")
    return redirect("member_list", pk=pk)
