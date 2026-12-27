from django.db.models import Avg, Count

from initiatives.models import TaskKind, TaskStatus


def goal_progress(goal) -> int | None:
    avg = (
        goal.tasks.filter(kind=TaskKind.SUBGOAL)
        .exclude(status=TaskStatus.CANCELLED)
        .aggregate(avg=Avg("progress"))["avg"]
    )
    if avg is None:
        return None
    return int(avg + 0.5)


def initiative_progress(initiative) -> int | None:
    values = [p for p in (goal_progress(goal) for goal in initiative.goals.all()) if p is not None]
    if not values:
        return None
    return int(sum(values) / len(values) + 0.5)


def task_stats(initiative) -> dict[str, int]:
    counts = {
        row["status"]: row["c"]
        for row in initiative.tasks.values("status").annotate(c=Count("id"))
    }
    tasks = list(initiative.tasks.all())
    return {
        "not_started": counts.get(TaskStatus.NOT_STARTED, 0),
        "in_progress": counts.get(TaskStatus.IN_PROGRESS, 0),
        "done": counts.get(TaskStatus.DONE, 0),
        "cancelled": counts.get(TaskStatus.CANCELLED, 0),
        "overdue": sum(1 for t in tasks if t.is_overdue),
        "upcoming": sum(1 for t in tasks if t.is_upcoming),
        "total": sum(counts.values()),
    }
