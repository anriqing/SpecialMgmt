from datetime import date

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Q

from initiatives.models import Goal, Initiative, Priority, Task, TaskKind, TaskStatus

User = get_user_model()


def active_user_queryset():
    return User.objects.filter(is_active=True).order_by("name", "display_name", "username")


def user_queryset_with_current(current_ids=()):
    """Active users plus any referenced users that have since been deactivated."""
    ids = [pk for pk in current_ids if pk]
    if not ids:
        return active_user_queryset()
    return User.objects.filter(Q(is_active=True) | Q(pk__in=ids)).order_by(
        "name", "display_name", "username"
    )


def user_label(user) -> str:
    if user.is_active:
        return user.label
    return f"{user.label}（已停用）"


class UserChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return user_label(obj)


class UserMultipleChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return user_label(obj)

_LEFTOVER_KEYS = (
    "leftover_id",
    "leftover_title",
    "leftover_description",
    "leftover_assignee",
    "leftover_due_date",
    "leftover_goal",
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
        id_raw, title_raw, description, assignee_raw, due_raw, goal_raw = raw_values
        title = title_raw.strip()
        if not title:
            raise ValidationError("遗留事项标题不能为空")
        leftover_id = _parse_optional_int(id_raw, "遗留事项标识无效")
        assignee_id = _parse_optional_int(assignee_raw, "遗留事项负责人无效")
        goal_id = _parse_optional_int(str(goal_raw), "遗留事项所属目标无效")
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
                "goal_id": goal_id,
            }
        )
    return rows


class InitiativeForm(forms.ModelForm):
    class Meta:
        model = Initiative
        fields = ["name", "background", "start_date", "end_date"]
        labels = {
            "name": "名称",
            "background": "背景",
            "start_date": "开始日期",
            "end_date": "结束日期",
        }
        widgets = {
            "background": forms.Textarea(attrs={"rows": 4}),
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }
        error_messages = {
            "name": {
                "required": "请填写专项名称",
                "max_length": "专项名称不能超过 200 个字符",
            },
            "start_date": {"invalid": "开始日期格式无效"},
            "end_date": {"invalid": "结束日期格式无效"},
        }


class InitiativeCreateForm(InitiativeForm):
    owners = UserMultipleChoiceField(
        queryset=active_user_queryset(),
        label="Owner",
        error_messages={
            "required": "至少需要指定一名 Owner",
            "invalid_choice": "所选 Owner 无效",
        },
    )


class OwnersForm(forms.Form):
    owners = UserMultipleChoiceField(
        queryset=active_user_queryset(),
        label="Owner",
        error_messages={
            "required": "至少需要指定一名 Owner",
            "invalid_choice": "所选 Owner 无效",
        },
    )


class MemberAddForm(forms.Form):
    user = UserChoiceField(
        queryset=active_user_queryset(),
        label="用户",
        error_messages={
            "required": "请选择要添加的用户",
            "invalid_choice": "所选用户无效",
        },
    )


class GoalForm(forms.ModelForm):
    class Meta:
        model = Goal
        fields = ["title", "description"]
        labels = {
            "title": "名称",
            "description": "描述",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }
        error_messages = {
            "title": {
                "required": "请填写目标名称",
                "max_length": "目标名称不能超过 200 个字符",
            },
        }


class SubGoalForm(forms.Form):
    goal = forms.ModelChoiceField(
        queryset=Goal.objects.none(),
        label="所属目标",
        error_messages={
            "required": "请选择所属目标",
            "invalid_choice": "所选目标无效",
        },
    )
    title = forms.CharField(
        max_length=200,
        label="标题",
        error_messages={
            "required": "请填写子目标标题",
            "max_length": "子目标标题不能超过 200 个字符",
        },
    )
    description = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 2}),
        required=False,
        label="描述",
    )
    assignee = UserChoiceField(
        queryset=active_user_queryset(),
        required=False,
        label="负责人",
        error_messages={"invalid_choice": "所选负责人无效"},
    )
    priority = forms.ChoiceField(
        choices=Priority.choices,
        initial=Priority.MEDIUM,
        label="优先级",
    )
    due_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        label="截止日期",
        error_messages={"invalid": "截止日期格式无效"},
    )

    def __init__(self, *args, initiative, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["goal"].queryset = initiative.goals.all()


class TaskCreateForm(forms.Form):
    title = forms.CharField(
        max_length=200,
        label="标题",
        error_messages={
            "required": "请填写任务标题",
            "max_length": "任务标题不能超过 200 个字符",
        },
    )
    description = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3}),
        required=False,
        label="描述",
    )
    goal = forms.ModelChoiceField(
        queryset=Goal.objects.none(),
        required=False,
        label="所属目标",
        error_messages={"invalid_choice": "所选目标无效"},
    )
    assignee = UserChoiceField(
        queryset=active_user_queryset(),
        required=False,
        label="负责人",
        error_messages={"invalid_choice": "所选负责人无效"},
    )
    priority = forms.ChoiceField(
        choices=Priority.choices,
        initial=Priority.MEDIUM,
        label="优先级",
        error_messages={"invalid_choice": "优先级无效"},
    )
    due_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        label="截止日期",
        error_messages={"invalid": "截止日期格式无效"},
    )

    def __init__(self, *args, initiative, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["goal"].queryset = initiative.goals.all()
        self.fields["goal"].empty_label = "不关联目标"
        self.fields["assignee"].empty_label = "未分配"
        self.order_fields(["title", "goal", "assignee", "priority", "due_date", "description"])


class TaskEditForm(forms.ModelForm):
    assignee = UserChoiceField(
        queryset=active_user_queryset(),
        required=False,
        label="负责人",
        error_messages={"invalid_choice": "所选负责人无效"},
    )

    class Meta:
        model = Task
        fields = [
            "title",
            "description",
            "goal",
            "assignee",
            "priority",
            "due_date",
            "status",
            "progress",
        ]
        labels = {
            "title": "标题",
            "description": "描述",
            "goal": "所属目标",
            "assignee": "负责人",
            "priority": "优先级",
            "due_date": "截止日期",
            "status": "状态",
            "progress": "进度（%）",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }
        error_messages = {
            "title": {
                "required": "请填写任务标题",
                "max_length": "任务标题不能超过 200 个字符",
            },
            "due_date": {"invalid": "截止日期格式无效"},
            "priority": {"invalid_choice": "优先级无效"},
            "status": {"invalid_choice": "状态无效"},
            "progress": {"invalid": "进度必须为 0–100 的整数"},
        }

    def __init__(self, *args, initiative, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["goal"].queryset = initiative.goals.all()
        self.fields["goal"].empty_label = "不关联目标"
        self.fields["assignee"].queryset = user_queryset_with_current(
            [self.instance.assignee_id]
        )
        self.fields["assignee"].empty_label = "未分配"
        self.fields["progress"].widget.attrs.update({"min": 0, "max": 100, "step": 1})
        self.order_fields(
            ["title", "status", "progress", "assignee", "due_date", "priority", "goal", "description"]
        )

    def clean_goal(self):
        goal = self.cleaned_data.get("goal")
        if self.instance.kind == TaskKind.SUBGOAL and goal is None:
            self.add_error("goal", "子目标必须选择所属目标")
        return goal


class TaskProgressForm(forms.Form):
    status = forms.ChoiceField(
        choices=TaskStatus.choices,
        label="状态",
        error_messages={"invalid_choice": "状态无效"},
    )
    progress = forms.IntegerField(
        min_value=0,
        max_value=100,
        label="进度（%）",
        error_messages={
            "required": "请填写进度",
            "invalid": "进度必须为 0–100 的整数",
            "min_value": "进度必须为 0–100 的整数",
            "max_value": "进度必须为 0–100 的整数",
        },
    )
    note = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
        label="进展说明",
    )


class MeetingForm(forms.Form):
    title = forms.CharField(
        max_length=200,
        label="主题",
        error_messages={
            "required": "请填写会议主题",
            "max_length": "会议主题不能超过 200 个字符",
        },
    )
    held_at = forms.DateTimeField(
        label="会议时间",
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
        ),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
        error_messages={
            "required": "请填写会议时间",
            "invalid": "会议时间格式无效",
        },
    )
    location = forms.CharField(
        required=False,
        max_length=200,
        label="地点",
        error_messages={"max_length": "会议地点不能超过 200 个字符"},
    )
    host = UserChoiceField(
        queryset=active_user_queryset(),
        required=False,
        label="主持人",
        error_messages={"invalid_choice": "所选主持人无效"},
    )
    attendees = UserMultipleChoiceField(
        queryset=active_user_queryset(),
        required=False,
        label="参会人",
        error_messages={"invalid_choice": "所选参会人无效"},
    )
    other_attendees = forms.CharField(required=False, label="其他参会人")
    content = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 12}),
        label="纪要正文",
    )
    conclusions = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 9}),
        label="会议结论",
        error_messages={"required": "请填写会议结论"},
    )

    def __init__(self, *args, meeting=None, initiative=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._goals = initiative.goals.all() if initiative is not None else Goal.objects.none()
        host_id = meeting.host_id if meeting is not None else None
        attendee_ids = (
            list(meeting.attendees.values_list("pk", flat=True))
            if meeting is not None
            else []
        )
        self._leftover_assignee_ids = (
            list(
                meeting.leftover_tasks.filter(assignee__isnull=False).values_list(
                    "assignee_id", flat=True
                )
            )
            if meeting is not None
            else []
        )
        self.fields["host"].queryset = user_queryset_with_current([host_id])
        self.fields["attendees"].queryset = user_queryset_with_current(attendee_ids)

    def assignee_options(self):
        return [
            {"pk": user.pk, "label": user_label(user)}
            for user in user_queryset_with_current(self._leftover_assignee_ids)
        ]

    def goal_options(self):
        return [{"pk": goal.pk, "title": goal.title} for goal in self._goals]
