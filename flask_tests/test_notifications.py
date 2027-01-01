from datetime import date

from flask_app.extensions import db, mail
from flask_app.models import Initiative, Membership, Role, TaskStatus, User
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative
from flask_app.services.tasks import create_task, update_task_progress


def test_assignment_email_content_and_html_alternative(db_session, migrated_app, monkeypatch):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    assignee = create_user("zhang", password="x", display_name="张三", email="zhang@example.com")
    initiative = create_initiative(actor=admin, name="专项A", owner_ids=[owner.id])
    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", True)
    monkeypatch.setitem(migrated_app.config, "SITE_URL", "http://sm.internal:8000")
    with mail.record_messages() as outbox:
        task = create_task(
            initiative=initiative,
            actor=owner,
            kind="other",
            title="整理清单",
            assignee=assignee,
            due_date=date(2026, 12, 31),
        )
    assert len(outbox) == 1
    msg = outbox[0]
    assert msg.recipients == ["zhang@example.com"]
    assert "专项A" in msg.body
    assert "整理清单" in msg.body
    assert f"http://sm.internal:8000/tasks/{task.id}/" in msg.body
    assert msg.html
    assert "整理清单" in msg.html
    assert "专项A" in msg.html
    assert "#eef1f5" in msg.html
    assert db_session.scalar(
        db.select(Membership.id).where(
            Membership.initiative_id == initiative.id,
            Membership.user_id == assignee.id,
            Membership.role == Role.MEMBER,
        )
    )


def test_no_email_when_disabled_or_unassigned(db_session, migrated_app, monkeypatch):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x")
    assignee = create_user("zhang", password="x", email="zhang@example.com")
    initiative = create_initiative(actor=admin, name="专项A", owner_ids=[owner.id])
    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", False)
    with mail.record_messages() as outbox:
        create_task(initiative=initiative, actor=owner, kind="other", title="a", assignee=assignee)
        create_task(initiative=initiative, actor=owner, kind="other", title="b")
    assert outbox == []


def test_progress_mention_email(db_session, migrated_app, monkeypatch):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x", email="owner@example.com")
    assignee = create_user("zhang", password="x", display_name="张三", email="zhang@example.com")
    initiative = create_initiative(actor=admin, name="专项A", owner_ids=[owner.id])
    monkeypatch.setitem(migrated_app.config, "EMAIL_ENABLED", True)
    monkeypatch.setitem(migrated_app.config, "SITE_URL", "http://sm.internal:8000")
    task = create_task(
        initiative=initiative, actor=owner, kind="other", title="提及测试任务", assignee=assignee
    )
    with mail.record_messages() as outbox:
        update_task_progress(
            task=task,
            actor=assignee,
            status=TaskStatus.IN_PROGRESS,
            progress=20,
            note="请 @owner 确认方案",
        )
    assert len(outbox) == 1
    message = outbox[0]
    assert message.recipients == ["owner@example.com"]
    assert "提到了你" in message.subject
    assert "请 @owner 确认方案" in message.body
    assert f"/tasks/{task.id}/" in message.body
