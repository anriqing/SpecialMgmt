"""WTForms form classes and parsing helpers."""

from datetime import date, datetime

from wtforms import (
    DateField,
    DateTimeField,
    Form,
    IntegerField,
    SelectField,
    SelectMultipleField,
    StringField,
    TextAreaField,
)
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, ValidationError as WTValidationError

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import Goal, Priority, TaskKind, TaskStatus, User

_LEFTOVER_KEYS = (
    "leftover_id",
    "leftover_title",
    "leftover_description",
    "leftover_assignee",
    "leftover_due_date",
    "leftover_goal",
)


def active_user_queryset():
    return list(
        db.session.scalars(
            db.select(User)
            .where(User.is_active == True)  # noqa: E712
            .order_by(User.name, User.display_name, User.username)
        )
    )


def user_queryset_with_current(current_ids=()):
    ids = [pk for pk in current_ids if pk]
    if not ids:
        return active_user_queryset()
    return list(
        db.session.scalars(
            db.select(User)
            .where(db.or_(User.is_active == True, User.id.in_(ids)))  # noqa: E712
            .order_by(User.name, User.display_name, User.username)
        )
    )


def user_label(user) -> str:
    if user.is_active:
        return user.label
    return f"{user.label}（已停用）"


def active_user_choices(empty_label=None, current_ids=()):
    choices = []
    if empty_label is not None:
        choices.append((0, empty_label))
    choices.extend((user.id, user_label(user)) for user in user_queryset_with_current(current_ids))
    return choices


def _parse_optional_int(raw: str, message: str):
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        raise ValidationError(message)


def parse_leftover_rows(data):
    columns = []
    for key in _LEFTOVER_KEYS:
        if hasattr(data, "getlist"):
            columns.append(list(data.getlist(key)))
        else:
            columns.append([data.get(key, "")])
    length = max((len(values) for values in columns), default=0)
    rows = []
    for index in range(length):
        raw_values = [values[index] if index < len(values) else "" for values in columns]
        if not any(str(value).strip() for value in raw_values):
            continue
        id_raw, title_raw, description, assignee_raw, due_raw, goal_raw = raw_values
        title = (title_raw or "").strip()
        if not title:
            raise ValidationError("遗留事项标题不能为空")
        leftover_id = _parse_optional_int(str(id_raw), "遗留事项标识无效")
        assignee_id = _parse_optional_int(str(assignee_raw), "遗留事项负责人无效")
        goal_id = _parse_optional_int(str(goal_raw), "遗留事项所属目标无效")
        due_raw = (due_raw or "").strip()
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
                "description": description or "",
                "assignee_id": assignee_id,
                "due_date": due_date,
                "goal_id": goal_id,
            }
        )
    return rows


class BaseForm(Form):
    @property
    def fields(self):
        return self._fields


class FlexibleDateTimeField(DateTimeField):
    def process_formdata(self, valuelist):
        if not valuelist:
            return
        raw = (valuelist[0] or "").strip()
        for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
            try:
                self.data = datetime.strptime(raw, fmt)
                return
            except ValueError:
                continue
        self.data = None
        raise ValueError("会议时间格式无效")


class InitiativeForm(BaseForm):
    name = StringField(
        "名称",
        validators=[
            DataRequired(message="请填写专项名称"),
            Length(max=200, message="专项名称不能超过 200 个字符"),
        ],
    )
    background = TextAreaField("背景", render_kw={"rows": 4})
    start_date = DateField("开始日期", format="%Y-%m-%d", validators=[Optional()], render_kw={"type": "date"})
    end_date = DateField("结束日期", format="%Y-%m-%d", validators=[Optional()], render_kw={"type": "date"})


class InitiativeCreateForm(InitiativeForm):
    owners = SelectMultipleField("Owner", coerce=int, validators=[DataRequired(message="至少需要指定一名 Owner")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.owners.choices = active_user_choices()


class OwnersForm(BaseForm):
    owners = SelectMultipleField("Owner", coerce=int, validators=[DataRequired(message="至少需要指定一名 Owner")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.owners.choices = active_user_choices()


class MemberAddForm(BaseForm):
    user = SelectField("用户", coerce=int, validators=[DataRequired(message="请选择要添加的用户")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user.choices = active_user_choices()


class GoalForm(BaseForm):
    title = StringField(
        "名称",
        validators=[
            DataRequired(message="请填写目标名称"),
            Length(max=200, message="目标名称不能超过 200 个字符"),
        ],
    )
    description = TextAreaField("描述", render_kw={"rows": 3})


class SubGoalForm(BaseForm):
    goal = SelectField("所属目标", coerce=int, validators=[DataRequired(message="请选择所属目标")])
    title = StringField(
        "标题",
        validators=[
            DataRequired(message="请填写子目标标题"),
            Length(max=200, message="子目标标题不能超过 200 个字符"),
        ],
    )
    description = TextAreaField("描述", render_kw={"rows": 2})
    assignee = SelectField("负责人", coerce=int, validators=[Optional()])
    priority = SelectField("优先级", choices=Priority.CHOICES, default=Priority.MEDIUM)
    due_date = DateField("截止日期", format="%Y-%m-%d", validators=[Optional()], render_kw={"type": "date"})

    def __init__(self, *args, initiative=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.goal.choices = [(goal.id, goal.title) for goal in initiative.goals] if initiative else []
        self.assignee.choices = active_user_choices(empty_label="未分配")


class TaskCreateForm(BaseForm):
    title = StringField(
        "标题",
        validators=[
            DataRequired(message="请填写任务标题"),
            Length(max=200, message="任务标题不能超过 200 个字符"),
        ],
    )
    description = TextAreaField("描述", render_kw={"rows": 3})
    goal = SelectField("所属目标", coerce=int, validators=[Optional()])
    assignee = SelectField("负责人", coerce=int, validators=[Optional()])
    priority = SelectField("优先级", choices=Priority.CHOICES, validators=[Optional()])
    due_date = DateField("截止日期", format="%Y-%m-%d", validators=[Optional()], render_kw={"type": "date"})

    def __init__(self, *args, initiative=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.goal.choices = [(0, "不关联目标")] + (
            [(goal.id, goal.title) for goal in initiative.goals] if initiative else []
        )
        self.assignee.choices = active_user_choices(empty_label="未分配")


class TaskEditForm(BaseForm):
    title = StringField(
        "标题",
        validators=[
            DataRequired(message="请填写任务标题"),
            Length(max=200, message="任务标题不能超过 200 个字符"),
        ],
    )
    description = TextAreaField("描述", render_kw={"rows": 3})
    goal = SelectField("所属目标", coerce=int, validators=[Optional()])
    assignee = SelectField("负责人", coerce=int, validators=[Optional()])
    priority = SelectField("优先级", choices=Priority.CHOICES)
    due_date = DateField("截止日期", format="%Y-%m-%d", validators=[Optional()], render_kw={"type": "date"})
    status = SelectField("状态", choices=TaskStatus.CHOICES)
    progress = IntegerField(
        "进度（%）",
        validators=[
            InputRequired(message="进度必须为 0–100 的整数"),
            NumberRange(min=0, max=100, message="进度必须为 0–100 的整数"),
        ],
        render_kw={"min": 0, "max": 100, "step": 1},
    )

    def __init__(self, *args, initiative=None, task=None, **kwargs):
        if not args and not kwargs.get("formdata"):
            if task is not None:
                kwargs["data"] = {
                    "title": task.title,
                    "description": task.description,
                    "goal": task.goal_id or 0,
                    "assignee": task.assignee_id or 0,
                    "priority": task.priority,
                    "due_date": task.due_date,
                    "status": task.status,
                    "progress": task.progress,
                }
        super().__init__(*args, **kwargs)
        self.goal.choices = [(0, "不关联目标")] + (
            [(goal.id, goal.title) for goal in initiative.goals] if initiative else []
        )
        current_assignee = [task.assignee_id] if task is not None and task.assignee_id else []
        self.assignee.choices = active_user_choices(empty_label="未分配", current_ids=current_assignee)


class TaskProgressForm(BaseForm):
    status = SelectField("状态", choices=TaskStatus.CHOICES)
    progress = IntegerField(
        "进度（%）",
        validators=[
            InputRequired(message="请填写进度"),
            NumberRange(min=0, max=100, message="进度必须为 0–100 的整数"),
        ],
        render_kw={"min": 0, "max": 100, "step": 1},
    )
    note = TextAreaField("进展说明", render_kw={"rows": 2})


class MeetingForm(BaseForm):
    title = StringField(
        "主题",
        validators=[
            DataRequired(message="请填写会议主题"),
            Length(max=200, message="会议主题不能超过 200 个字符"),
        ],
    )
    held_at = FlexibleDateTimeField(
        "会议时间",
        format="%Y-%m-%dT%H:%M",
        validators=[DataRequired(message="请填写会议时间")],
        render_kw={"type": "datetime-local"},
    )
    location = StringField("地点", validators=[Length(max=200, message="会议地点不能超过 200 个字符")])
    host = SelectField("主持人", coerce=int, validators=[Optional()])
    attendees = SelectMultipleField("参会人", coerce=int, validators=[Optional()])
    other_attendees = StringField("其他参会人")
    content = TextAreaField("纪要正文", render_kw={"rows": 12})
    conclusions = TextAreaField("会议结论", validators=[DataRequired(message="请填写会议结论")], render_kw={"rows": 9})

    def __init__(self, *args, meeting=None, initiative=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._goals = list(initiative.goals) if initiative is not None else []
        host_id = meeting.host_id if meeting is not None else None
        attendee_ids = [user.id for user in meeting.attendees] if meeting is not None else []
        self._leftover_assignee_ids = (
            [task.assignee_id for task in meeting.leftover_tasks if task.assignee_id]
            if meeting is not None
            else []
        )
        self.host.choices = active_user_choices(empty_label="未选择", current_ids=[host_id] if host_id else [])
        self.attendees.choices = active_user_choices(current_ids=attendee_ids)

    def assignee_options(self):
        return [
            {"pk": user.id, "label": user_label(user)}
            for user in user_queryset_with_current(self._leftover_assignee_ids)
        ]

    def goal_options(self):
        return [{"pk": goal.id, "title": goal.title} for goal in self._goals]
