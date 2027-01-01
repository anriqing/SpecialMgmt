"""Lightweight management overview aggregation."""

from datetime import timedelta

from flask_app.extensions import db
from flask_app.models import Initiative, Membership, Role, Task, TaskStatus
from flask_app.models.common import local_today, utcnow
from flask_app.services.progress import initiative_progress

ATTENTION_LIMIT = 12


def management_overview(*, today=None, horizon_days=7, recent_days=30) -> dict:
    today = today or local_today()
    horizon = today + timedelta(days=horizon_days)
    recent_cutoff = utcnow() - timedelta(days=recent_days)

    initiatives = list(
        db.session.scalars(
            db.select(Initiative)
            .where(Initiative.is_archived == False)  # noqa: E712
            .order_by(Initiative.created_at.desc(), Initiative.id.desc())
        )
    )
    owner_map = {}
    if initiatives:
        memberships = db.session.scalars(
            db.select(Membership).where(
                Membership.initiative_id.in_([item.id for item in initiatives]),
                Membership.role == Role.OWNER,
            )
        )
        ordered_owners = sorted(
            (m for m in memberships if m.user and m.user.is_active),
            key=lambda m: (
                m.user.name or "",
                m.user.display_name or "",
                m.user.username or "",
            ),
        )
        for membership in ordered_owners:
            owner_map.setdefault(membership.initiative_id, []).append(membership.user)

    tasks = []
    if initiatives:
        tasks = list(
            db.session.scalars(
                db.select(Task)
                .where(Task.initiative_id.in_([item.id for item in initiatives]))
                .order_by(Task.due_date.asc().nulls_last(), Task.id)
            )
        )

    initiative_rows = []
    member_map = {}
    attention = []
    totals = {
        "active_initiatives": len(initiatives),
        "open_tasks": 0,
        "overdue_tasks": 0,
        "due_soon_tasks": 0,
        "completed_recent": 0,
    }
    unassigned = {
        "open_count": 0,
        "overdue_count": 0,
        "due_soon_count": 0,
        "done_recent_count": 0,
    }
    by_initiative = {}
    for task in tasks:
        by_initiative.setdefault(task.initiative_id, []).append(task)
    for initiative in initiatives:
        init_tasks = by_initiative.get(initiative.id, [])
        counts = {
            "total": len(init_tasks),
            "not_started": 0,
            "in_progress": 0,
            "done": 0,
            "cancelled": 0,
            "overdue": 0,
            "due_soon": 0,
            "completed_recent": 0,
        }
        for task in init_tasks:
            if task.status == TaskStatus.NOT_STARTED:
                counts["not_started"] += 1
            elif task.status == TaskStatus.IN_PROGRESS:
                counts["in_progress"] += 1
            elif task.status == TaskStatus.DONE:
                counts["done"] += 1
            elif task.status == TaskStatus.CANCELLED:
                counts["cancelled"] += 1
            active = task.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
            is_overdue = bool(active and task.due_date and task.due_date < today)
            is_due_soon = bool(
                active and task.due_date and today <= task.due_date <= horizon
            )
            if is_overdue:
                counts["overdue"] += 1
            if is_due_soon:
                counts["due_soon"] += 1
            if (
                task.status == TaskStatus.DONE
                and task.completed_at is not None
                and task.completed_at >= recent_cutoff
            ):
                counts["completed_recent"] += 1
            if active and task.due_date and task.due_date <= horizon:
                attention.append(task)
        counts["open"] = counts["not_started"] + counts["in_progress"]
        totals["open_tasks"] += counts["open"]
        totals["overdue_tasks"] += counts["overdue"]
        totals["due_soon_tasks"] += counts["due_soon"]
        totals["completed_recent"] += counts["completed_recent"]
        initiative_rows.append(
            {
                "initiative": initiative,
                "owners": owner_map.get(initiative.id, []),
                "progress": initiative_progress(initiative),
                "stats": counts,
            }
        )

    for task in tasks:
        active = task.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
        is_overdue = bool(active and task.due_date and task.due_date < today)
        is_due_soon = bool(active and task.due_date and today <= task.due_date <= horizon)
        completed_recent = bool(
            task.status == TaskStatus.DONE
            and task.completed_at is not None
            and task.completed_at >= recent_cutoff
        )
        if task.assignee_id is None:
            if active:
                unassigned["open_count"] += 1
                unassigned["overdue_count"] += int(is_overdue)
                unassigned["due_soon_count"] += int(is_due_soon)
            unassigned["done_recent_count"] += int(completed_recent)
            continue
        row = member_map.setdefault(
            task.assignee_id,
            {
                "user": task.assignee,
                "open_count": 0,
                "overdue_count": 0,
                "due_soon_count": 0,
                "done_recent_count": 0,
            },
        )
        if active:
            row["open_count"] += 1
            row["overdue_count"] += int(is_overdue)
            row["due_soon_count"] += int(is_due_soon)
        row["done_recent_count"] += int(completed_recent)

    member_rows = sorted(
        member_map.values(),
        key=lambda row: (
            -row["overdue_count"],
            -row["due_soon_count"],
            -row["open_count"],
            row["user"].label.casefold(),
        ),
    )
    attention.sort(key=lambda task: (task.due_date, task.id))
    for task in attention:
        if task.due_date < today:
            task.insight_due_state = "overdue"
            task.insight_due_label = "已逾期"
        else:
            task.insight_due_state = "due_soon"
            task.insight_due_label = "即将到期"
    return {
        "initiative_rows": initiative_rows,
        "member_rows": member_rows,
        "unassigned": unassigned,
        "attention_tasks": attention[:ATTENTION_LIMIT],
        "attention_total": len(attention),
        "totals": totals,
        "today": today,
        "horizon": horizon,
        "recent_days": recent_days,
    }
