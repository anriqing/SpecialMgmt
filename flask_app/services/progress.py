"""Goal/initiative progress and task statistics."""

from sqlalchemy import func

from flask_app.extensions import db
from flask_app.models import Task, TaskKind, TaskStatus


def goal_progress(goal):
    avg = db.session.scalar(
        db.select(func.avg(Task.progress)).where(
            Task.goal_id == goal.id,
            Task.kind == TaskKind.SUBGOAL,
            Task.status != TaskStatus.CANCELLED,
        )
    )
    if avg is None:
        return None
    return int(avg + 0.5)


def initiative_progress(initiative):
    values = [
        value
        for value in (goal_progress(goal) for goal in initiative.goals)
        if value is not None
    ]
    if not values:
        return None
    return int(sum(values) / len(values) + 0.5)


def task_stats(initiative) -> dict:
    counts = {
        row.status: row.count
        for row in db.session.execute(
            db.select(Task.status, func.count(Task.id).label("count"))
            .where(Task.initiative_id == initiative.id)
            .group_by(Task.status)
        )
    }
    tasks = list(
        db.session.scalars(db.select(Task).where(Task.initiative_id == initiative.id))
    )
    return {
        "not_started": counts.get(TaskStatus.NOT_STARTED, 0),
        "in_progress": counts.get(TaskStatus.IN_PROGRESS, 0),
        "done": counts.get(TaskStatus.DONE, 0),
        "cancelled": counts.get(TaskStatus.CANCELLED, 0),
        "overdue": sum(1 for task in tasks if task.is_overdue),
        "upcoming": sum(1 for task in tasks if task.is_upcoming),
        "total": sum(counts.values()),
    }
