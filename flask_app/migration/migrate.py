"""Legacy Django SQLite to Flask SQLite migration with reporting."""

import json
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import text

from flask_app.migration.django_source import DjangoSource

CONTENT_TYPE_MAP = {
    "initiative": "initiative",
    "meeting": "meeting",
    "task": "task",
    "taskcomment": "comment",
    "activitylog": "activity_log",
}
ENTITY_TYPE_MAP = {
    "initiative": "initiatives",
    "meeting": "meetings",
    "task": "tasks",
    "taskcomment": "task_comments",
    "activitylog": "activity_logs",
}

SOURCE_TABLES = {
    "users": "accounts_user",
    "initiatives": "initiatives_initiative",
    "memberships": "initiatives_membership",
    "goals": "initiatives_goal",
    "meetings": "initiatives_meeting",
    "tasks": "initiatives_task",
    "task_reminders": "initiatives_taskreminder",
    "task_comments": "initiatives_taskcomment",
    "attachments": "initiatives_attachment",
    "activity_logs": "initiatives_activitylog",
    "meeting_attendees": "initiatives_meeting_attendees",
    "task_watchers": "initiatives_task_watchers",
}
TABLE_ORDER = [
    "users",
    "initiatives",
    "memberships",
    "goals",
    "meetings",
    "meeting_attendees",
    "tasks",
    "task_watchers",
    "task_reminders",
    "task_comments",
    "attachments",
    "activity_logs",
]
DELETE_ORDER = list(reversed(TABLE_ORDER))

TARGET_COLUMNS = {
    "users": [
        "id",
        "password",
        "last_login",
        "is_superuser",
        "username",
        "first_name",
        "last_name",
        "email",
        "is_staff",
        "is_active",
        "date_joined",
        "display_name",
        "name",
        "department",
        "is_ldap",
    ],
    "initiatives": [
        "id",
        "name",
        "background",
        "start_date",
        "end_date",
        "is_archived",
        "created_by_id",
        "created_at",
        "updated_at",
    ],
    "memberships": ["id", "initiative_id", "user_id", "role", "created_at"],
    "goals": [
        "id",
        "initiative_id",
        "title",
        "description",
        "sort_order",
        "created_by_id",
        "created_at",
        "updated_at",
    ],
    "meetings": [
        "id",
        "initiative_id",
        "title",
        "held_at",
        "location",
        "host_id",
        "other_attendees",
        "content",
        "conclusions",
        "created_by_id",
        "updated_by_id",
        "created_at",
        "updated_at",
    ],
    "meeting_attendees": ["meeting_id", "user_id"],
    "tasks": [
        "id",
        "initiative_id",
        "kind",
        "goal_id",
        "meeting_id",
        "title",
        "description",
        "assignee_id",
        "status",
        "progress",
        "priority",
        "due_date",
        "created_by_id",
        "created_at",
        "updated_at",
        "completed_at",
        "overdue_reminded_on",
    ],
    "task_watchers": ["task_id", "user_id"],
    "task_reminders": [
        "id",
        "task_id",
        "offset_minutes",
        "remind_at",
        "sent_at",
        "created_by_id",
        "created_at",
    ],
    "task_comments": [
        "id",
        "task_id",
        "author_id",
        "parent_id",
        "content",
        "created_at",
        "updated_at",
    ],
    "attachments": [
        "id",
        "target_type",
        "target_id",
        "file",
        "thumbnail",
        "original_name",
        "size",
        "mime_type",
        "uploaded_by_id",
        "is_image",
        "width",
        "height",
        "uploaded_at",
    ],
    "activity_logs": [
        "id",
        "initiative_id",
        "entity_type",
        "entity_id",
        "actor_id",
        "action",
        "summary",
        "changes",
        "note",
        "created_at",
    ],
}

TARGET_DEFAULTS = {
    "users": {
        "password": "!",
        "first_name": "",
        "last_name": "",
        "email": "",
        "is_superuser": 0,
        "is_staff": 0,
        "is_active": 1,
        "date_joined": "2026-01-01 00:00:00",
        "display_name": "",
        "name": "",
        "department": "",
        "is_ldap": 0,
    },
    "initiatives": {
        "background": "",
        "is_archived": 0,
        "created_at": "2026-01-01 00:00:00",
        "updated_at": "2026-01-01 00:00:00",
    },
    "memberships": {"role": "member", "created_at": "2026-01-01 00:00:00"},
    "goals": {
        "description": "",
        "sort_order": 0,
        "created_at": "2026-01-01 00:00:00",
        "updated_at": "2026-01-01 00:00:00",
    },
    "meetings": {
        "location": "",
        "other_attendees": "",
        "content": "",
        "conclusions": "",
        "created_at": "2026-01-01 00:00:00",
        "updated_at": "2026-01-01 00:00:00",
    },
    "tasks": {
        "description": "",
        "status": "not_started",
        "progress": 0,
        "priority": "medium",
        "created_at": "2026-01-01 00:00:00",
        "updated_at": "2026-01-01 00:00:00",
    },
    "task_reminders": {"created_at": "2026-01-01 00:00:00"},
    "task_comments": {
        "created_at": "2026-01-01 00:00:00",
        "updated_at": "2026-01-01 00:00:00",
    },
    "attachments": {
        "thumbnail": "",
        "mime_type": "",
        "is_image": 0,
        "uploaded_at": "2026-01-01 00:00:00",
    },
    "activity_logs": {
        "changes": "[]",
        "note": "",
        "created_at": "2026-01-01 00:00:00",
    },
}

FK_CHECKS = {
    "memberships": [
        ("initiative_id", "initiatives"),
        ("user_id", "users"),
    ],
    "goals": [
        ("initiative_id", "initiatives"),
        ("created_by_id", "users"),
    ],
    "meetings": [
        ("initiative_id", "initiatives"),
        ("host_id", "users"),
        ("created_by_id", "users"),
        ("updated_by_id", "users"),
    ],
    "meeting_attendees": [
        ("meeting_id", "meetings"),
        ("user_id", "users"),
    ],
    "tasks": [
        ("initiative_id", "initiatives"),
        ("goal_id", "goals"),
        ("meeting_id", "meetings"),
        ("assignee_id", "users"),
        ("created_by_id", "users"),
    ],
    "task_watchers": [
        ("task_id", "tasks"),
        ("user_id", "users"),
    ],
    "task_reminders": [
        ("task_id", "tasks"),
        ("created_by_id", "users"),
    ],
    "task_comments": [
        ("task_id", "tasks"),
        ("author_id", "users"),
        ("parent_id", "task_comments"),
    ],
    "attachments": [
        ("uploaded_by_id", "users"),
    ],
    "activity_logs": [
        ("initiative_id", "initiatives"),
        ("actor_id", "users"),
    ],
}


def _serialize_value(value):
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ")
    return value


def _as_bool(value, default=False):
    if value is None:
        return int(default)
    if isinstance(value, str):
        return int(value.strip().lower() in ("1", "true", "yes"))
    return int(bool(value))


def _password_stats(rows):
    algorithms = {}
    usable = unusable = empty = 0
    for row in rows:
        password = row.get("password") or ""
        if not password:
            empty += 1
            continue
        if password.startswith("!"):
            unusable += 1
            continue
        usable += 1
        algorithm = password.split("$", 1)[0] if "$" in password else "unknown"
        algorithms[algorithm] = algorithms.get(algorithm, 0) + 1
    return {
        "total": len(rows),
        "usable": usable,
        "unusable": unusable,
        "empty": empty,
        "algorithms": algorithms,
    }


def inspect_source(source_path, media_root=None, report_path=None):
    with DjangoSource(source_path) as source:
        tables = {}
        source_rows = {}
        for target_table, source_table in SOURCE_TABLES.items():
            rows = source.rows(source_table)
            source_rows[target_table] = rows
            tables[target_table] = {
                "source_table": source_table,
                "source": len(rows),
                "source_table_exists": source.has_table(source_table),
            }
        content_types = {
            row["id"]: (row.get("model") or "").strip().lower()
            for row in source.rows("django_content_type")
        }
        media_root = Path(media_root) if media_root else None
        media = {
            "files_checked": 0,
            "files_missing": [],
            "thumbnails_checked": 0,
            "thumbnails_missing": [],
        }
        if media_root is not None:
            for row in source_rows["attachments"]:
                file_name = row.get("file") or ""
                if file_name:
                    media["files_checked"] += 1
                    if not (media_root / file_name).is_file():
                        media["files_missing"].append(file_name)
                thumb_name = row.get("thumbnail") or ""
                if thumb_name:
                    media["thumbnails_checked"] += 1
                    if not (media_root / thumb_name).is_file():
                        media["thumbnails_missing"].append(thumb_name)
        ids = {
            table: {row["id"] for row in rows if row.get("id") is not None}
            for table, rows in source_rows.items()
            if table not in ("meeting_attendees", "task_watchers")
        }
        orphans = []
        for table, checks in FK_CHECKS.items():
            for row in source_rows[table]:
                row_id = row.get("id") or row.get("task_id") or row.get("meeting_id")
                for field, target_table in checks:
                    value = row.get(field)
                    if value is None:
                        continue
                    if value not in ids.get(target_table, set()):
                        orphans.append(
                            {
                                "table": table,
                                "row": row_id,
                                "field": field,
                                "value": value,
                                "missing_table": target_table,
                            }
                        )
        failures = []
        for row in source_rows["attachments"]:
            content_type_id = row.get("content_type_id")
            model = content_types.get(content_type_id)
            target_type = CONTENT_TYPE_MAP.get(model or "")
            if target_type is None:
                failures.append(
                    {
                        "table": "attachments",
                        "row": row.get("id"),
                        "error": f"未知的 Django ContentType：{content_type_id}/{model}",
                    }
                )
        source_entity_ids = {}
        for entity_type, table in ENTITY_TYPE_MAP.items():
            source_entity_ids[entity_type] = ids.get(table, set())
        entity_orphans = []
        for row in source_rows["activity_logs"]:
            entity_type = (row.get("entity_type") or "").strip().lower()
            if entity_type in source_entity_ids:
                entity_id = row.get("entity_id")
                if entity_id is not None and entity_id not in source_entity_ids[entity_type]:
                    entity_orphans.append(
                        {
                            "table": "activity_logs",
                            "row": row.get("id"),
                            "field": "entity_id",
                            "value": entity_id,
                            "entity_type": entity_type,
                        }
                    )
    return {
        "source": str(source_path),
        "tables": tables,
        "source_rows": source_rows,
        "content_types": content_types,
        "orphans": orphans,
        "entity_orphans": entity_orphans,
        "media": media,
        "password_hashes": _password_stats(source_rows["users"]),
        "failures": failures,
        "report_path": str(report_path) if report_path else None,
        "ok": not orphans and not failures,
    }


def _target_counts(session):
    counts = {}
    for table in TABLE_ORDER:
        counts[table] = int(
            session.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar()
            or 0
        )
    return counts


def _transform_rows(table, rows, content_types):
    defaults = TARGET_DEFAULTS.get(table, {})
    transformed = []
    seen_pairs = set()
    for row in rows:
        if table in ("meeting_attendees", "task_watchers"):
            if table == "meeting_attendees":
                pair = (row.get("meeting_id"), row.get("user_id"))
            else:
                pair = (row.get("task_id"), row.get("user_id"))
            if None in pair or pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            transformed.append({TARGET_COLUMNS[table][0]: pair[0], TARGET_COLUMNS[table][1]: pair[1]})
            continue
        item = {}
        for column in TARGET_COLUMNS[table]:
            if column in row:
                value = row[column]
            elif column in defaults:
                value = defaults[column]
            else:
                value = None
            if table in ("users",):
                if column in ("is_staff", "is_active", "is_superuser", "is_ldap"):
                    value = _as_bool(value, default=column == "is_active")
            if table == "initiatives":
                if column == "is_archived":
                    value = _as_bool(value)
            if table == "tasks":
                if column == "progress":
                    value = int(value or 0)
            if table == "attachments":
                if column == "is_image":
                    mime = (row.get("mime_type") or "").lower()
                    if value is None or not int(value or 0):
                        value = int(mime.startswith("image/"))
                    else:
                        value = int(bool(value))
                if column == "size":
                    value = int(value or 0)
            if table == "activity_logs":
                if column == "changes":
                    if isinstance(value, str):
                        try:
                            value = json.dumps(json.loads(value), ensure_ascii=False)
                        except ValueError:
                            value = "[]"
                    elif value is None:
                        value = "[]"
                    else:
                        value = json.dumps(value, ensure_ascii=False)
            if isinstance(value, bool):
                value = int(value)
            item[column] = value
        if table == "attachments":
            model = content_types.get(row.get("content_type_id"))
            item["target_type"] = CONTENT_TYPE_MAP[model]
            item["target_id"] = row.get("object_id")
        transformed.append(item)
    return transformed


def migrate_from_django(
    *,
    session,
    source_path,
    target_path,
    media_root=None,
    dry_run=True,
    replace=False,
    report_path=None,
):
    report = inspect_source(source_path, media_root=media_root, report_path=report_path)
    report["target"] = str(target_path)
    report["mode"] = "dry-run" if dry_run else "execute"
    report["target_counts"] = {}
    for table in TABLE_ORDER:
        report["target_counts"][table] = None
    report["imported"] = {table: 0 for table in TABLE_ORDER}
    report["replaced"] = False
    report["failures"] = list(report.get("failures", []))

    if dry_run:
        report.pop("source_rows", None)
        report.pop("content_types", None)
        report["target_has_data"] = None
        report["ok"] = not report["orphans"] and not report["failures"]
        return report

    current_counts = _target_counts(session)
    report["target_counts"] = current_counts
    target_has_data = any(count > 0 for count in current_counts.values())
    report["target_has_data"] = target_has_data
    if target_has_data and not replace:
        report["failures"].append(
            {
                "table": "*",
                "row": None,
                "error": "目标库已有数据，拒绝重复导入；如需覆盖请显式使用 --replace",
            }
        )
        report["ok"] = False
        return report
    if report["orphans"] or report["failures"]:
        report["ok"] = False
        return report

    source_rows = report.pop("source_rows")
    content_types = report.pop("content_types")
    try:
        if target_has_data and replace:
            for table in DELETE_ORDER:
                session.execute(
                    text(f'DELETE FROM "{table}"')
                )
            report["replaced"] = True
        for table in TABLE_ORDER:
            rows = _transform_rows(table, source_rows[table], content_types)
            if not rows:
                continue
            columns = TARGET_COLUMNS[table]
            placeholders = ", ".join(f":{col}" for col in columns)
            sql = f'INSERT INTO "{table}" ({", ".join(columns)}) VALUES ({placeholders})'
            session.execute(
                text(sql),
                [{col: _serialize_value(row.get(col)) for col in columns} for row in rows],
            )
            report["imported"][table] = len(rows)
        # verify counts inside the transaction before committing
        final_counts = _target_counts(session)
        report["target_counts"] = final_counts
        mismatches = [
            table
            for table in TABLE_ORDER
            if final_counts.get(table, 0) != report["imported"][table]
        ]
        if mismatches:
            raise RuntimeError("目标表行数校验失败：" + ", ".join(mismatches))
        session.commit()
    except Exception as exc:
        session.rollback()
        report["failures"].append(
            {"table": "*", "row": None, "error": f"导入失败并已回滚：{exc}"}
        )
        try:
            report["target_counts"] = _target_counts(session)
        except Exception:
            pass
        report["ok"] = False
        return report
    report["ok"] = True
    return report
