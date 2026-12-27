from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from initiatives.forms import GoalForm, SubGoalForm
from initiatives.models import Goal, Initiative, Task, TaskKind
from initiatives.services.goals import create_goal, delete_goal, delete_subgoal, update_goal
from initiatives.services.permissions import can_edit_initiative
from initiatives.services.progress import goal_progress
from initiatives.services.tasks import create_task


def _first_error(form) -> str:
    for field, errors in form.errors.items():
        if errors:
            return errors[0]
    return "提交内容无效"


@login_required
def goal_list(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    rows = []
    for goal in initiative.goals.all():
        subgoals = list(goal.tasks.filter(kind=TaskKind.SUBGOAL).select_related("assignee"))
        rows.append(
            {
                "goal": goal,
                "progress": goal_progress(goal),
                "subgoals": subgoals,
                "subgoal_count": len(subgoals),
            }
        )
    context = {
        "initiative": initiative,
        "rows": rows,
        "can_edit": can_edit_initiative(request.user, initiative),
        "goal_form": GoalForm(),
        "subgoal_form": SubGoalForm(initiative=initiative),
    }
    return render(request, "initiatives/goals.html", context)


@login_required
@require_http_methods(["POST"])
def goal_create(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    if not can_edit_initiative(request.user, initiative):
        raise PermissionDenied("无权在该专项创建目标")
    form = GoalForm(request.POST)
    if form.is_valid():
        create_goal(
            initiative=initiative,
            actor=request.user,
            title=form.cleaned_data["title"],
            description=form.cleaned_data["description"],
        )
        messages.success(request, "目标已创建")
    else:
        messages.error(request, _first_error(form))
    return redirect("goal_list", pk=initiative.pk)


@login_required
def goal_edit(request, pk):
    goal = get_object_or_404(Goal, pk=pk)
    if not can_edit_initiative(request.user, goal.initiative):
        raise PermissionDenied("无权编辑该目标")
    if request.method == "POST":
        # Bind without instance so the service can diff old vs new values.
        form = GoalForm(request.POST)
        if form.is_valid():
            update_goal(
                goal=goal,
                actor=request.user,
                title=form.cleaned_data["title"],
                description=form.cleaned_data["description"],
            )
            messages.success(request, "目标已更新")
            return redirect("goal_list", pk=goal.initiative_id)
    else:
        form = GoalForm(instance=goal)
    context = {"form": form, "goal": goal, "initiative": goal.initiative}
    return render(request, "initiatives/goal_form.html", context)


@login_required
@require_http_methods(["POST"])
def goal_delete(request, pk):
    goal = get_object_or_404(Goal.objects.select_related("initiative"), pk=pk)
    initiative_id = goal.initiative_id
    if not can_edit_initiative(request.user, goal.initiative):
        raise PermissionDenied("无权删除该目标")
    delete_subgoals = request.POST.get("subgoal_action") == "delete"
    try:
        result = delete_goal(
            goal=goal,
            actor=request.user,
            delete_subgoals=delete_subgoals,
        )
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        if result["deleted_subgoals"]:
            messages.success(
                request,
                f"已删除目标「{result['title']}」及 {result['deleted_subgoals']} 个子目标",
            )
        elif result["kept_subgoals"]:
            messages.success(
                request,
                f"已删除目标「{result['title']}」，{result['kept_subgoals']} 个子目标已保留并解除目标关联",
            )
        else:
            messages.success(request, f"已删除目标「{result['title']}」")
    return redirect("goal_list", pk=initiative_id)


@login_required
@require_http_methods(["POST"])
def subgoal_delete(request, pk):
    task = get_object_or_404(
        Task.objects.select_related("initiative", "goal"),
        pk=pk,
        kind=TaskKind.SUBGOAL,
    )
    initiative_id = task.initiative_id
    if not can_edit_initiative(request.user, task.initiative):
        raise PermissionDenied("无权删除该子目标")
    try:
        result = delete_subgoal(task=task, actor=request.user)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, f"已删除子目标「{result['title']}」")
    return redirect("goal_list", pk=initiative_id)


@login_required
@require_http_methods(["POST"])
def subgoal_create(request, pk):
    initiative = get_object_or_404(Initiative, pk=pk)
    if not can_edit_initiative(request.user, initiative):
        raise PermissionDenied("无权在该专项创建子目标")
    form = SubGoalForm(request.POST, initiative=initiative)
    if form.is_valid():
        cd = form.cleaned_data
        try:
            create_task(
                initiative=initiative,
                actor=request.user,
                kind=TaskKind.SUBGOAL,
                goal=cd["goal"],
                title=cd["title"],
                description=cd["description"],
                assignee=cd["assignee"],
                priority=cd["priority"],
                due_date=cd["due_date"],
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, f"已创建子目标「{cd['title'].strip()}」")
    else:
        messages.error(request, _first_error(form))
    return redirect("goal_list", pk=initiative.pk)
