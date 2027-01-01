"""Activity log and field diff helpers."""

from flask_app.extensions import db
from flask_app.models import ActivityLog


def log_activity(
    *,
    initiative,
    actor,
    entity,
    action: str,
    summary: str,
    changes=None,
    note: str = "",
) -> ActivityLog:
    log = ActivityLog(
        initiative=initiative,
        entity_type=entity.__class__.__name__.lower(),
        entity_id=entity.id,
        actor=actor,
        action=action,
        summary=summary,
        changes=list(changes or []),
        note=note or "",
    )
    db.session.add(log)
    db.session.flush()
    return log


def _display(value) -> str:
    return "—" if value is None else str(value)


def human_diff(old: dict, new: dict, labels: dict) -> list:
    diff = []
    for key, label in labels.items():
        if key not in old:
            continue
        old_value = old.get(key)
        new_value = new.get(key)
        if old_value != new_value:
            diff.append(
                {"field": label, "old": _display(old_value), "new": _display(new_value)}
            )
    return diff
