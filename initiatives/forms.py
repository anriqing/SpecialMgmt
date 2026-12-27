from datetime import date

from django.core.exceptions import ValidationError

_LEFTOVER_KEYS = (
    "leftover_id",
    "leftover_title",
    "leftover_description",
    "leftover_assignee",
    "leftover_due_date",
)


def _parse_optional_int(raw: str, message: str):
    raw = raw.strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        raise ValidationError(message)


def parse_leftover_rows(data) -> list[dict]:
    columns = [data.getlist(key) for key in _LEFTOVER_KEYS]
    length = max((len(values) for values in columns), default=0)
    rows = []
    for index in range(length):
        raw_values = [values[index] if index < len(values) else "" for values in columns]
        if not any(str(value).strip() for value in raw_values):
            continue
        id_raw, title_raw, description, assignee_raw, due_raw = raw_values
        title = title_raw.strip()
        if not title:
            raise ValidationError("遗留事项标题不能为空")
        leftover_id = _parse_optional_int(id_raw, "遗留事项标识无效")
        assignee_id = _parse_optional_int(assignee_raw, "遗留事项负责人无效")
        due_raw = due_raw.strip()
        if due_raw:
            try:
                due_date = date.fromisoformat(due_raw)
            except ValueError:
                raise ValidationError("遗留事项截止日期格式无效")
        else:
            due_date = None
        rows.append(
            {
                "id": leftover_id,
                "title": title,
                "description": description,
                "assignee_id": assignee_id,
                "due_date": due_date,
            }
        )
    return rows
