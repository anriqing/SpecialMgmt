from datetime import date

from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Attachment,
    Initiative,
    Membership,
    Role,
    Task,
    TaskComment,
    TaskKind,
    TaskStatus,
    User,
)
from flask_app.services.attachments import attachment_items_for_target
from flask_app.services.permissions import (
    _initiative_of,
    can_delete_attachment,
    can_edit_initiative,
    can_edit_task,
    can_toggle_archive,
    can_update_task_progress,
    can_upload_attachment,
    get_role,
    is_owner,
    is_system_admin,
    resolve_task_for_target,
)


def _make_world(db_session):
    admin = User(username="admin", password="x", is_staff=True)
    owner = User(username="owner", password="x")
    member = User(username="member", password="x")
    outsider = User(username="outsider", password="x")
    db_session.add_all([admin, owner, member, outsider])
    db_session.flush()
    initiative = Initiative(name="A", created_by=admin)
    db_session.add(initiative)
    db_session.flush()
    db_session.add_all(
        [
            Membership(initiative=initiative, user=owner, role=Role.OWNER),
            Membership(initiative=initiative, user=member, role=Role.MEMBER),
        ]
    )
    task = Task(
        initiative=initiative,
        kind=TaskKind.OTHER,
        title="t",
        assignee=member,
        created_by=owner,
    )
    db_session.add(task)
    db_session.commit()
    return {
        "admin": admin,
        "owner": owner,
        "member": member,
        "outsider": outsider,
        "initiative": initiative,
        "task": task,
    }


def test_roles_and_admin_override(db_session):
    w = _make_world(db_session)
    assert get_role(w["owner"], w["initiative"]) == Role.OWNER
    assert get_role(w["member"], w["initiative"]) == Role.MEMBER
    assert get_role(w["outsider"], w["initiative"]) is None
    assert get_role(None, w["initiative"]) is None
    assert is_owner(w["admin"], w["initiative"]) is True
    assert is_owner(w["member"], w["initiative"]) is False
    assert is_system_admin(w["admin"]) is True
    assert is_system_admin(w["owner"]) is False
    assert is_system_admin(None) is False


def test_archived_blocks_editing_but_admin_can_toggle(db_session):
    w = _make_world(db_session)
    initiative = w["initiative"]
    initiative.is_archived = True
    db_session.commit()
    assert can_edit_initiative(w["owner"], initiative) is False
    assert can_edit_initiative(w["admin"], initiative) is False
    assert can_toggle_archive(w["admin"]) is True
    assert can_toggle_archive(w["owner"]) is False
    assert can_edit_task(w["owner"], w["task"]) is False


def test_progress_update_matrix(db_session):
    w = _make_world(db_session)
    task = w["task"]
    assert can_update_task_progress(w["member"], task) is True
    assert can_update_task_progress(w["owner"], task) is True
    assert can_update_task_progress(w["admin"], task) is True
    assert can_update_task_progress(w["outsider"], task) is False
    assert can_update_task_progress(None, task) is False
    task.assignee = None
    db_session.commit()
    assert can_update_task_progress(w["member"], task) is False
    assert can_update_task_progress(w["owner"], task) is True
    task.assignee = w["member"]
    task.status = TaskStatus.CANCELLED
    db_session.commit()
    assert can_update_task_progress(w["member"], task) is False
    task.status = TaskStatus.IN_PROGRESS
    w["initiative"].is_archived = True
    db_session.commit()
    assert can_update_task_progress(w["member"], task) is False
    assert can_update_task_progress(w["admin"], task) is False


def test_attachment_upload_and_delete_permissions_for_task_log_and_comment(db_session):
    w = _make_world(db_session)
    task = w["task"]
    member = w["member"]
    owner = w["owner"]
    outsider = w["outsider"]

    task_att = Attachment(
        target_type="task",
        target_id=task.id,
        file="attachments/a.txt",
        original_name="a.txt",
        size=1,
        uploaded_by=member,
    )
    db_session.add(task_att)
    db_session.commit()
    assert can_upload_attachment(member, task) is True
    assert can_upload_attachment(owner, task) is True
    assert can_upload_attachment(outsider, task) is False
    assert can_upload_attachment(member, w["initiative"]) is False
    assert can_delete_attachment(member, task_att) is True
    assert can_delete_attachment(owner, task_att) is True
    assert can_delete_attachment(outsider, task_att) is False
    task_att.uploaded_by = owner
    db_session.commit()
    assert can_delete_attachment(member, task_att) is False

    log = ActivityLog(
        initiative=w["initiative"],
        entity_type="task",
        entity_id=task.id,
        actor=member,
        action="progress_updated",
        summary="更新进展",
        note="带图",
    )
    db_session.add(log)
    db_session.commit()
    log_att = Attachment(
        target_type="activity_log",
        target_id=log.id,
        file="attachments/b.png",
        thumbnail="attachments/thumbnails/b.png",
        original_name="b.png",
        size=1,
        mime_type="image/png",
        uploaded_by=member,
        is_image=True,
        width=20,
        height=10,
    )
    db_session.add(log_att)
    db_session.commit()
    assert resolve_task_for_target(log) == task
    assert _initiative_of(log) == w["initiative"]
    assert can_upload_attachment(member, log) is True
    assert can_upload_attachment(outsider, log) is False
    # 任务转派后，原上传者仍可删除自己上传的进展图片
    task.assignee = w["outsider"]
    db_session.commit()
    assert can_delete_attachment(member, log_att) is True
    assert can_delete_attachment(owner, log_att) is True
    assert can_delete_attachment(outsider, log_att) is False

    comment = TaskComment(task=task, author=member, content="带图评论")
    db_session.add(comment)
    db_session.commit()
    comment_att = Attachment(
        target_type="comment",
        target_id=comment.id,
        file="attachments/c.png",
        thumbnail="attachments/thumbnails/c.png",
        original_name="c.png",
        size=1,
        mime_type="image/png",
        uploaded_by=member,
        is_image=True,
        width=10,
        height=10,
    )
    db_session.add(comment_att)
    db_session.commit()
    assert resolve_task_for_target(comment) == task
    assert _initiative_of(comment) == w["initiative"]
    assert can_upload_attachment(outsider, comment) is True
    assert can_delete_attachment(member, comment_att) is True
    assert can_delete_attachment(outsider, comment_att) is False

    empty_task = Task(initiative=w["initiative"], kind=TaskKind.OTHER, title="empty", created_by=owner)
    db_session.add(empty_task)
    db_session.commit()
    items, total = attachment_items_for_target(task, owner)
    assert total == 1
    assert items[0]["attachment"].id == task_att.id
    assert items[0]["download_url"] == f"/attachments/{task_att.id}/download/"
    log_items, log_total = attachment_items_for_target(log, owner)
    assert log_total == 1
    assert log_items[0]["is_image"] is True
    assert log_items[0]["preview_url"] == f"/attachments/{log_att.id}/preview/"
    assert attachment_items_for_target(None, owner) == ([], 0)
