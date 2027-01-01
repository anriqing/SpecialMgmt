from datetime import timedelta

from flask_app.models import Goal, Initiative, Task, TaskKind, TaskStatus, User
from flask_app.models.common import local_today
from flask_app.services.progress import goal_progress, initiative_progress, task_stats


def _world(db_session):
    user = User(username="u", password="x")
    db_session.add(user)
    db_session.flush()
    initiative = Initiative(name="A", created_by=user)
    db_session.add(initiative)
    db_session.flush()
    goal = Goal(initiative=initiative, title="G1", created_by=user)
    db_session.add(goal)
    db_session.commit()
    return user, initiative, goal


def _task(db_session, user, initiative, goal=None, **kw):
    defaults = dict(
        initiative=initiative,
        kind=TaskKind.SUBGOAL,
        goal=goal,
        title="t",
        created_by=user,
    )
    defaults.update(kw)
    task = Task(**defaults)
    db_session.add(task)
    db_session.commit()
    return task


def test_goal_progress_rounds_half_up_and_ignores_cancelled_and_other_kinds(db_session):
    user, initiative, goal = _world(db_session)
    _task(db_session, user, initiative, goal, progress=50, status=TaskStatus.IN_PROGRESS)
    _task(db_session, user, initiative, goal, progress=51, status=TaskStatus.IN_PROGRESS)
    _task(db_session, user, initiative, goal, progress=0, status=TaskStatus.CANCELLED)
    _task(
        db_session,
        user,
        initiative,
        goal,
        kind=TaskKind.OTHER,
        progress=100,
        status=TaskStatus.DONE,
    )
    db_session.refresh(goal)
    assert goal_progress(goal) == 51


def test_empty_goal_returns_none(db_session):
    _user, _initiative, goal = _world(db_session)
    assert goal_progress(goal) is None


def test_initiative_progress_averages_goals_and_skips_empty(db_session):
    user, initiative, goal = _world(db_session)
    goal2 = Goal(initiative=initiative, title="G2", created_by=user)
    goal3 = Goal(initiative=initiative, title="G3", created_by=user)
    db_session.add_all([goal2, goal3])
    db_session.commit()
    _task(db_session, user, initiative, goal, progress=100, status=TaskStatus.DONE)
    _task(db_session, user, initiative, goal3, progress=0, status=TaskStatus.NOT_STARTED)
    db_session.refresh(initiative)
    assert initiative_progress(initiative) == 50
    empty = Initiative(name="empty", created_by=user)
    db_session.add(empty)
    db_session.commit()
    assert initiative_progress(empty) is None


def test_task_stats_keys_and_counts(migrated_app, db_session, monkeypatch):
    monkeypatch.setitem(migrated_app.config, "REMINDER_DAYS_BEFORE", 3)
    user, initiative, goal = _world(db_session)
    today = local_today()
    _task(db_session, user, initiative, status=TaskStatus.NOT_STARTED)
    _task(
        db_session,
        user,
        initiative,
        status=TaskStatus.IN_PROGRESS,
        due_date=today - timedelta(days=1),
    )
    _task(
        db_session,
        user,
        initiative,
        status=TaskStatus.IN_PROGRESS,
        due_date=today + timedelta(days=1),
    )
    _task(
        db_session,
        user,
        initiative,
        status=TaskStatus.DONE,
        progress=100,
        due_date=today - timedelta(days=5),
    )
    _task(
        db_session,
        user,
        initiative,
        status=TaskStatus.CANCELLED,
        due_date=today - timedelta(days=5),
    )
    stats = task_stats(initiative)
    assert stats == {
        "not_started": 1,
        "in_progress": 2,
        "done": 1,
        "cancelled": 1,
        "overdue": 1,
        "upcoming": 1,
        "total": 5,
    }
