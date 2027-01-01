from datetime import date
from io import BytesIO

import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.forms import (
    MeetingForm,
    SubGoalForm,
    parse_leftover_rows,
    user_label,
    user_queryset_with_current,
)
from flask_app.models import Goal, Initiative, User


def _multi(**lists):
    from werkzeug.datastructures import MultiDict

    md = MultiDict()
    for key, values in lists.items():
        md.setlist(key, values)
    return md


def _user(db_session, username, **fields):
    user = User(username=username, password="x", **fields)
    db_session.add(user)
    db_session.commit()
    return user


def test_parse_leftover_rows_blank_skipped_and_values_parsed():
    data = _multi(
        leftover_id=["", ""],
        leftover_title=["", "补充方案"],
        leftover_description=["", "d"],
        leftover_assignee=["", "3"],
        leftover_due_date=["", "2027-01-10"],
    )
    assert parse_leftover_rows(data) == [
        {
            "id": None,
            "title": "补充方案",
            "description": "d",
            "assignee_id": 3,
            "due_date": date(2027, 1, 10),
            "goal_id": None,
        }
    ]


def test_parse_leftover_rows_goal_and_existing_id_and_errors():
    data = _multi(
        leftover_id=[""],
        leftover_title=["兼子目标"],
        leftover_description=[""],
        leftover_assignee=[""],
        leftover_due_date=[""],
        leftover_goal=["7"],
    )
    assert parse_leftover_rows(data) == [
        {
            "id": None,
            "title": "兼子目标",
            "description": "",
            "assignee_id": None,
            "due_date": None,
            "goal_id": 7,
        }
    ]
    ok = _multi(
        leftover_id=["5"],
        leftover_title=["改标题"],
        leftover_description=[""],
        leftover_assignee=[""],
        leftover_due_date=[""],
    )
    assert parse_leftover_rows(ok)[0]["id"] == 5
    bad = _multi(
        leftover_id=["5"],
        leftover_title=[""],
        leftover_description=[""],
        leftover_assignee=[""],
        leftover_due_date=[""],
    )
    with pytest.raises(ValidationError):
        parse_leftover_rows(bad)
    bad_date = _multi(
        leftover_id=[""],
        leftover_title=["x"],
        leftover_description=[""],
        leftover_assignee=[""],
        leftover_due_date=["not-a-date"],
    )
    with pytest.raises(ValidationError):
        parse_leftover_rows(bad_date)


def test_user_fields_prefer_name_and_meeting_form_choices(db_session):
    user = _user(db_session, "zhangsan", display_name="Zhang San", name="张三")
    assert user_label(user) == "张三"
    inactive = _user(db_session, "lisi", display_name="李四", is_active=False)
    assert user_label(inactive) == "李四（已停用）"
    ids = {item.id for item in user_queryset_with_current([inactive.id])}
    assert inactive.id in ids
    form = MeetingForm()
    host_choices = dict(form.fields["host"].choices)
    attendee_choices = dict(form.fields["attendees"].choices)
    assert host_choices[user.id] == "张三"
    assert attendee_choices[user.id] == "张三"
    assert form.assignee_options()[0]["label"] == "张三"


def test_meeting_form_options_scoped_and_textareas_tall(db_session):
    owner = _user(db_session, "owner")
    initiative = Initiative(name="A", created_by=owner)
    db_session.add(initiative)
    db_session.flush()
    goal1 = Goal(initiative=initiative, title="接口优化", created_by=owner)
    goal2 = Goal(initiative=initiative, title="大屏优化", created_by=owner)
    other = Initiative(name="B", created_by=owner)
    db_session.add_all([goal1, goal2, other])
    db_session.commit()
    db_session.add(Goal(initiative=other, title="其他专项目标", created_by=owner))
    db_session.commit()
    form = MeetingForm(initiative=initiative)
    assert form.goal_options() == [
        {"pk": goal1.id, "title": "接口优化"},
        {"pk": goal2.id, "title": "大屏优化"},
    ]
    assert MeetingForm().goal_options() == []
    assert form.fields["content"].render_kw["rows"] >= 10
    assert form.fields["conclusions"].render_kw["rows"] >= 8
    subgoal_form = SubGoalForm(initiative=initiative)
    assert subgoal_form.fields["goal"].choices == [
        (goal1.id, "接口优化"),
        (goal2.id, "大屏优化"),
    ]
