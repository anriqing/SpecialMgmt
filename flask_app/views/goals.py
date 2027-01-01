"""Goal and subgoal page routes."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.forms import GoalForm, SubGoalForm
from flask_app.models import Goal, Initiative, Task, TaskKind, User
from flask_app.services.goals import create_goal, delete_goal, delete_subgoal, update_goal
from flask_app.services.permissions import can_edit_initiative
from flask_app.services.progress import goal_progress
from flask_app.services.tasks import create_task
from flask_app.views.utils import first_form_error, get_or_404, require_post

goals_bp = Blueprint("goals", __name__)


@goals_bp.route("/initiatives/<int:pk>/goals/")
@login_required
def goal_list(pk):
    initiative = get_or_404(Initiative, pk)
    rows = []
    for goal in initiative.goals:
        subgoals = list(
            db.session.scalars(
                select(Task).where(Task.goal_id == goal.id, Task.kind == TaskKind.SUBGOAL)
            )
        )
        rows.append(
            {
                "goal": goal,
                "progress": goal_progress(goal),
                "subgoals": subgoals,
                "subgoal_count": len(subgoals),
            }
        )
    return render_template(
        "initiatives/goals.html",
        initiative=initiative,
        rows=rows,
        can_edit=can_edit_initiative(current_user, initiative),
        goal_form=GoalForm(),
        subgoal_form=SubGoalForm(initiative=initiative),
    )


@goals_bp.route("/initiatives/<int:pk>/goals/new/", methods=["POST"])
@login_required
def goal_create(pk):
    initiative = get_or_404(Initiative, pk)
    if not can_edit_initiative(current_user, initiative):
        raise PermissionError("无权在该专项创建目标")
    form = GoalForm(request.form)
    if form.validate():
        create_goal(
            initiative=initiative,
            actor=current_user,
            title=form.title.data,
            description=form.description.data or "",
        )
        flash("目标已创建", "success")
    else:
        flash(first_form_error(form), "error")
    return redirect(url_for("goals.goal_list", pk=initiative.id))


@goals_bp.route("/goals/<int:pk>/edit/", methods=["GET", "POST"])
@login_required
def goal_edit(pk):
    goal = get_or_404(Goal, pk)
    if not can_edit_initiative(current_user, goal.initiative):
        raise PermissionError("无权编辑该目标")
    if request.method == "POST":
        form = GoalForm(request.form)
        if form.validate():
            update_goal(
                goal=goal,
                actor=current_user,
                title=form.title.data,
                description=form.description.data or "",
            )
            flash("目标已更新", "success")
            return redirect(url_for("goals.goal_list", pk=goal.initiative_id))
    else:
        form = GoalForm(data={"title": goal.title, "description": goal.description})
    return render_template(
        "initiatives/goal_form.html", form=form, goal=goal, initiative=goal.initiative
    )


@goals_bp.route("/goals/<int:pk>/delete/", methods=["POST"])
@login_required
def goal_delete(pk):
    goal = get_or_404(Goal, pk)
    initiative_id = goal.initiative_id
    if not can_edit_initiative(current_user, goal.initiative):
        raise PermissionError("无权删除该目标")
    delete_subgoals = request.form.get("subgoal_action") == "delete"
    try:
        result = delete_goal(
            goal=goal, actor=current_user, delete_subgoals=delete_subgoals
        )
    except ValidationError as exc:
        flash("; ".join(exc.messages), "error")
    else:
        if result["deleted_subgoals"]:
            flash(
                f"已删除目标「{result['title']}」及 {result['deleted_subgoals']} 个子目标",
                "success",
            )
        elif result["kept_subgoals"]:
            flash(
                f"已删除目标「{result['title']}」，{result['kept_subgoals']} 个子目标已保留并解除目标关联",
                "success",
            )
        else:
            flash(f"已删除目标「{result['title']}」", "success")
    return redirect(url_for("goals.goal_list", pk=initiative_id))


@goals_bp.route("/subgoals/<int:pk>/delete/", methods=["POST"])
@login_required
def subgoal_delete(pk):
    task = get_or_404(Task, pk)
    if task.kind != TaskKind.SUBGOAL:
        from flask import abort

        abort(404)
    initiative_id = task.initiative_id
    if not can_edit_initiative(current_user, task.initiative):
        raise PermissionError("无权删除该子目标")
    try:
        result = delete_subgoal(task=task, actor=current_user)
    except ValidationError as exc:
        flash("; ".join(exc.messages), "error")
    else:
        flash(f"已删除子目标「{result['title']}」", "success")
    return redirect(url_for("goals.goal_list", pk=initiative_id))


@goals_bp.route("/initiatives/<int:pk>/subgoals/new/", methods=["POST"])
@login_required
def subgoal_create(pk):
    initiative = get_or_404(Initiative, pk)
    if not can_edit_initiative(current_user, initiative):
        raise PermissionError("无权在该专项创建子目标")
    form = SubGoalForm(request.form, initiative=initiative)
    if form.validate():
        goal = db.session.get(Goal, form.goal.data)
        assignee = db.session.get(User, form.assignee.data) if form.assignee.data else None
        try:
            create_task(
                initiative=initiative,
                actor=current_user,
                kind=TaskKind.SUBGOAL,
                goal=goal,
                title=form.title.data,
                description=form.description.data or "",
                assignee=assignee,
                priority=form.priority.data or "medium",
                due_date=form.due_date.data,
            )
        except ValidationError as exc:
            flash("; ".join(exc.messages), "error")
        else:
            flash(f"已创建子目标「{form.title.data.strip()}」", "success")
    else:
        flash(first_form_error(form), "error")
    return redirect(url_for("goals.goal_list", pk=initiative.id))
