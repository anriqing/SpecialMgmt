from flask_app.extensions import db
from flask_app.models import Initiative, Task, TaskKind, User
from flask_app.services.history import human_diff, log_activity


def _world(db_session):
    user = User(username="u", password="x")
    db_session.add(user)
    db_session.flush()
    initiative = Initiative(name="A", created_by=user)
    db_session.add(initiative)
    db_session.flush()
    task = Task(initiative=initiative, kind=TaskKind.OTHER, title="t", created_by=user)
    db_session.add(task)
    db_session.commit()
    return user, initiative, task


def test_log_activity_records_entity_and_payload(db_session):
    user, initiative, task = _world(db_session)
    log = log_activity(
        initiative=initiative,
        actor=user,
        entity=task,
        action="updated",
        summary="修改任务",
        changes=[{"field": "标题", "old": "a", "new": "b"}],
        note="备注",
    )
    db_session.commit()
    db_session.refresh(log)
    assert (log.entity_type, log.entity_id) == ("task", task.id)
    assert log.changes == [{"field": "标题", "old": "a", "new": "b"}]
    assert log.note == "备注"


def test_human_diff_only_labels_changed_keys_in_order():
    diff = human_diff(
        {"title": "a", "due": None},
        {"title": "b", "due": None, "extra": 1},
        {"title": "标题", "due": "截止日期", "extra": "多余"},
    )
    assert diff == [{"field": "标题", "old": "a", "new": "b"}]


def test_human_diff_none_becomes_dash():
    assert human_diff({"x": None}, {"x": "1"}, {"x": "X"}) == [
        {"field": "X", "old": "—", "new": "1"}
    ]
