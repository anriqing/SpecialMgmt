"""Task comments, replies and watcher services."""

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import TaskComment
from flask_app.services.attachments import add_comment_images
from flask_app.services.notifications import (
    find_mentioned_users,
    notify_task_watchers,
    send_mention_notifications,
)


def add_comment(*, task, actor, content, parent=None, images=()):
    if not isinstance(content, str) or not content.strip():
        raise ValidationError("评论内容不能为空")
    content = content.strip()
    if len(content) > 2000:
        raise ValidationError("评论内容不能超过 2000 个字符")
    if parent is not None:
        if not isinstance(parent, TaskComment) or parent.task_id != task.id:
            raise ValidationError("回复的评论不属于该任务")
        if parent.parent_id is not None:
            parent = parent.parent
    images = list(images or [])
    try:
        comment = TaskComment(
            task=task,
            author=actor,
            parent=parent,
            content=content,
        )
        db.session.add(comment)
        if not any(user.id == actor.id for user in task.watchers):
            task.watchers.append(actor)
        db.session.flush()
        if images:
            add_comment_images(
                actor=actor, comment=comment, files=images, _commit=False
            )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    mentioned = find_mentioned_users(task, content)
    mentioned_ids = {user.id for user in mentioned}
    send_mention_notifications(
        task=task,
        actor=actor,
        note=content,
        source_label="评论",
        image_count=len(images),
    )
    is_reply = parent is not None
    actor_label = actor.label if actor is not None else "系统"
    notify_task_watchers(
        task=task,
        actor=actor,
        subject_label="回复" if is_reply else "评论",
        heading="任务有新回复" if is_reply else "任务有新评论",
        intro=f"{actor_label} {'回复了任务评论' if is_reply else '评论了任务'}：\n{content}",
        exclude_user_ids=mentioned_ids,
        image_count=len(images),
    )
    return comment


def toggle_watcher(*, task, user) -> bool:
    watcher = next((u for u in task.watchers if u.id == user.id), None)
    if watcher is not None:
        task.watchers.remove(watcher)
        db.session.commit()
        return False
    task.watchers.append(user)
    db.session.commit()
    return True


def comment_threads(task):
    comments = list(
        db.session.scalars(
            db.select(TaskComment)
            .where(TaskComment.task_id == task.id)
            .order_by(TaskComment.created_at, TaskComment.id)
        )
    )
    by_id = {comment.id: comment for comment in comments}
    for comment in comments:
        comment.reply_items = []
    roots = []
    for comment in comments:
        parent = by_id.get(comment.parent_id) if comment.parent_id else None
        if parent is not None and parent.parent_id is None:
            parent.reply_items.append(comment)
        else:
            roots.append(comment)
    return roots


def comment_context(*, task, user, mention_users, return_to=""):
    watchers = sorted(
        (
            watcher
            for watcher in task.watchers
            if watcher.is_active
        ),
        key=lambda u: (u.name or "", u.display_name or "", u.username or ""),
    )
    is_watching = bool(
        user
        and getattr(user, "is_authenticated", False)
        and any(w.id == user.id for w in watchers)
    )
    threads = comment_threads(task)
    total = sum(1 + len(comment.reply_items) for comment in threads)
    return {
        "comment_threads": threads,
        "comment_count": total,
        "watchers": watchers,
        "is_watching": is_watching,
        "comment_mention_users": mention_users,
        "comment_return_to": return_to,
    }
