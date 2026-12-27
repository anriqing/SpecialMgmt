from initiatives.models import ActivityLog


def log_activity(
    *, initiative, actor, entity, action: str, summary: str, changes: list[dict] | None = None, note: str = ""
) -> ActivityLog:
    return ActivityLog.objects.create(
        initiative=initiative,
        entity_type=entity._meta.model_name,
        entity_id=entity.pk,
        actor=actor,
        action=action,
        summary=summary,
        changes=changes or [],
        note=note,
    )


def _display(value) -> str:
    return "—" if value is None else str(value)


def human_diff(old: dict, new: dict, labels: dict[str, str]) -> list[dict]:
    diff = []
    for key, label in labels.items():
        if key not in old:
            continue
        old_value = old.get(key)
        new_value = new.get(key)
        if old_value != new_value:
            diff.append({"field": label, "old": _display(old_value), "new": _display(new_value)})
    return diff
