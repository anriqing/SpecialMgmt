"""Meeting minutes and leftover-task services."""

from datetime import date, datetime

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import Goal, Meeting, Task, TaskKind, User
from flask_app.services.history import human_diff, log_activity
from flask_app.services.permissions import can_edit_initiative
from flask_app.services.tasks import create_task, update_task

_MEETING_FIELD_LABELS = {
    "title": "主题",
    "held_at": "会议时间",
    "location": "地点",
    "host": "主持人",
    "attendees": "参会人",
    "other_attendees": "其他参会人",
    "content": "纪要正文",
    "conclusions": "会议结论",
}


def _text(value, message: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError(message)
    return value


def _validate_fields(fields) -> dict:
    if not isinstance(fields, dict):
        raise ValidationError("会议信息无效")
    title = fields.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("会议主题不能为空")
    held_at = fields.get("held_at")
    if not isinstance(held_at, datetime):
        raise ValidationError("会议时间无效")
    conclusions = fields.get("conclusions")
    if not isinstance(conclusions, str) or not conclusions.strip():
        raise ValidationError("会议结论不能为空")
    host = fields.get("host")
    if host is not None and not isinstance(host, User):
        raise ValidationError("主持人无效")
    raw_attendees = fields.get("attendees", ())
    if raw_attendees is None:
        raw_attendees = ()
    if isinstance(raw_attendees, str):
        raise ValidationError("参会人无效")
    try:
        raw_attendees = list(raw_attendees)
    except TypeError:
        raise ValidationError("参会人无效")
    attendees = []
    seen = set()
    for user in raw_attendees:
        if not isinstance(user, User):
            raise ValidationError("参会人无效")
        if user.id in seen:
            continue
        seen.add(user.id)
        attendees.append(user)
    return {
        "title": title.strip(),
        "held_at": held_at,
        "location": _text(fields.get("location"), "会议地点无效"),
        "host": host,
        "attendees": attendees,
        "other_attendees": _text(fields.get("other_attendees"), "其他参会人无效"),
        "content": _text(fields.get("content"), "纪要正文无效"),
        "conclusions": conclusions,
    }


def _validate_leftovers(*, meeting, initiative, leftovers):
    existing = {}
    if meeting is not None and meeting.id is not None:
        existing = {
            task.id: task
            for task in db.session.scalars(
                db.select(Task).where(
                    Task.meeting_id == meeting.id,
                    Task.kind.in_([TaskKind.LEFTOVER, TaskKind.SUBGOAL]),
                )
            )
        }
    rows = list(leftovers or [])
    seen_ids = set()
    assignee_ids = set()
    goal_ids = set()
    normalized = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValidationError("遗留事项数据无效")
        title = row.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValidationError("遗留事项标题不能为空")
        description = _text(row.get("description", ""), "遗留事项描述无效")
        row_id = row.get("id")
        if row_id is not None:
            if isinstance(row_id, bool) or not isinstance(row_id, int):
                raise ValidationError("遗留事项标识无效")
            if meeting is None or row_id not in existing:
                raise ValidationError("遗留事项不属于该会议")
            if row_id in seen_ids:
                raise ValidationError("遗留事项重复")
            seen_ids.add(row_id)
        assignee_id = row.get("assignee_id")
        if assignee_id is not None:
            if isinstance(assignee_id, bool) or not isinstance(assignee_id, int):
                raise ValidationError("负责人无效")
            assignee_ids.add(assignee_id)
        goal_id = row.get("goal_id")
        if goal_id is not None:
            if isinstance(goal_id, bool) or not isinstance(goal_id, int):
                raise ValidationError("所属目标无效")
            goal_ids.add(goal_id)
        due_date = row.get("due_date")
        if due_date is not None and not isinstance(due_date, date):
            raise ValidationError("截止日期无效")
        normalized.append(
            {
                "id": row_id,
                "title": title.strip(),
                "description": description,
                "assignee_id": assignee_id,
                "goal_id": goal_id,
                "due_date": due_date,
            }
        )

    users = {}
    if assignee_ids:
        users = {
            user.id: user
            for user in db.session.scalars(db.select(User).where(User.id.in_(assignee_ids)))
        }
    for row in normalized:
        assignee_id = row.pop("assignee_id")
        if assignee_id is not None:
            assignee = users.get(assignee_id)
            keeps_current = (
                row["id"] is not None and existing[row["id"]].assignee_id == assignee_id
            )
            if assignee is None or (not assignee.is_active and not keeps_current):
                raise ValidationError("负责人不存在或已停用")
            row["assignee"] = assignee
        else:
            row["assignee"] = None

    goals = {}
    if goal_ids:
        goals = {
            goal.id: goal
            for goal in db.session.scalars(
                db.select(Goal).where(
                    Goal.id.in_(goal_ids),
                    Goal.initiative_id == initiative.id,
                )
            )
        }
    for row in normalized:
        goal_id = row.pop("goal_id")
        if goal_id is not None:
            goal = goals.get(goal_id)
            if goal is None:
                raise ValidationError("所属目标不属于该专项")
            row["goal"] = goal
        else:
            row["goal"] = None
    return normalized, existing


def _attendees_text(users) -> str:
    return "、".join(sorted(user.label for user in users))


def _meeting_snapshot(*, title, held_at, location, host, attendees, other_attendees, content, conclusions) -> dict:
    return {
        "title": title,
        "held_at": held_at,
        "location": location,
        "host": host.label if host is not None else None,
        "attendees": _attendees_text(attendees),
        "other_attendees": other_attendees,
        "content": content,
        "conclusions": conclusions,
    }


def save_meeting(*, actor, initiative, meeting=None, fields: dict, leftovers=None):
    if not can_edit_initiative(actor, initiative):
        raise PermissionError("无权保存会议纪要")
    data = _validate_fields(fields)
    try:
        if meeting is not None and (
            not isinstance(meeting, Meeting) or meeting.initiative_id != initiative.id
        ):
            raise ValidationError("会议不属于该专项")
        rows, existing = _validate_leftovers(
            meeting=meeting, initiative=initiative, leftovers=leftovers
        )
        if meeting is None:
            meeting = Meeting(
                initiative=initiative,
                title=data["title"],
                held_at=data["held_at"],
                location=data["location"],
                host=data["host"],
                other_attendees=data["other_attendees"],
                content=data["content"],
                conclusions=data["conclusions"],
                created_by=actor,
            )
            db.session.add(meeting)
            db.session.flush()
            meeting.attendees = data["attendees"]
            log_activity(
                initiative=initiative,
                actor=actor,
                entity=meeting,
                action="meeting_created",
                summary=f"创建会议「{meeting.title}」",
            )
        else:
            old = _meeting_snapshot(
                title=meeting.title,
                held_at=meeting.held_at,
                location=meeting.location,
                host=meeting.host,
                attendees=list(meeting.attendees),
                other_attendees=meeting.other_attendees,
                content=meeting.content,
                conclusions=meeting.conclusions,
            )
            new = _meeting_snapshot(
                title=data["title"],
                held_at=data["held_at"],
                location=data["location"],
                host=data["host"],
                attendees=data["attendees"],
                other_attendees=data["other_attendees"],
                content=data["content"],
                conclusions=data["conclusions"],
            )
            changes = human_diff(old, new, _MEETING_FIELD_LABELS)
            if changes:
                meeting.title = data["title"]
                meeting.held_at = data["held_at"]
                meeting.location = data["location"]
                meeting.host = data["host"]
                meeting.other_attendees = data["other_attendees"]
                meeting.content = data["content"]
                meeting.conclusions = data["conclusions"]
                meeting.updated_by = actor
                meeting.attendees = data["attendees"]
                log_activity(
                    initiative=initiative,
                    actor=actor,
                    entity=meeting,
                    action="meeting_updated",
                    summary=f"更新会议「{meeting.title}」",
                    changes=changes,
                )
        for row in rows:
            goal = row["goal"]
            if row["id"] is None:
                create_task(
                    initiative=initiative,
                    actor=actor,
                    kind=TaskKind.SUBGOAL if goal is not None else TaskKind.LEFTOVER,
                    title=row["title"],
                    description=row["description"],
                    goal=goal,
                    meeting=meeting,
                    assignee=row["assignee"],
                    due_date=row["due_date"],
                    _commit=False,
                )
                continue
            task = existing[row["id"]]
            updates = {}
            if task.title != row["title"]:
                updates["title"] = row["title"]
            if task.description != row["description"]:
                updates["description"] = row["description"]
            new_assignee_id = row["assignee"].id if row["assignee"] is not None else None
            if task.assignee_id != new_assignee_id:
                updates["assignee"] = row["assignee"]
            if task.due_date != row["due_date"]:
                updates["due_date"] = row["due_date"]
            if goal is not None:
                if task.kind != TaskKind.SUBGOAL or task.goal_id != goal.id:
                    updates["kind"] = TaskKind.SUBGOAL
                    updates["goal"] = goal
            elif task.kind != TaskKind.LEFTOVER or task.goal_id is not None:
                updates["kind"] = TaskKind.LEFTOVER
                updates["goal"] = None
            if updates:
                update_task(task=task, actor=actor, _commit=False, **updates)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return meeting
