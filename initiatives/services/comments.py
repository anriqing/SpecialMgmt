from django.core.exceptions import ValidationError
from django.db import transaction

from initiatives.models import TaskComment
from initiatives.services.attachments import add_comment_images
from initiatives.services.notifications import (
    find_mentioned_users,
    notify_task_watchers,
    send_mention_notifications,
)


def _cleanup_attachment_files(attachments):
    for attachment in attachments:
        if attachment.file and attachment.file.name:
            attachment.file.storage.delete(attachment.file.name)
        if attachment.thumbnail and attachment.thumbnail.name:
            attachment.thumbnail.storage.delete(attachment.thumbnail.name)


def add_comment(*, task, actor, content, parent=None, images=()) -> TaskComment:
    if not isinstance(content, str) or not content.strip():
        raise ValidationError("评论内容不能为空")
    content = content.strip()
    if len(content) > 2000:
        raise ValidationError("评论内容不能超过 2000 个字符")
    if parent is not None:
        if not isinstance(parent, TaskComment) or parent.task_id != task.pk:
            raise ValidationError("回复的评论不属于该任务")
        if parent.parent_id is not None:
            parent = parent.parent
    images = list(images or [])
    created_attachments = []
    try:
        with transaction.atomic():
            comment = TaskComment.objects.create(
                task=task,
                author=actor,
                parent=parent,
                content=content,
            )
            task.watchers.add(actor)
            if images:
                created_attachments = add_comment_images(
                    actor=actor,
                    comment=comment,
                    files=images,
                )
    except Exception:
        _cleanup_attachment_files(created_attachments)
        raise

    mentioned = find_mentioned_users(task, content)
    mentioned_ids = {user.pk for user in mentioned}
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
        intro=(
            f"{actor_label} {'回复了任务评论' if is_reply else '评论了任务'}：\n{content}"
        ),
        exclude_user_ids=mentioned_ids,
        image_count=len(images),
    )
    return comment


def toggle_watcher(*, task, user) -> bool:
    if task.watchers.filter(pk=user.pk).exists():
        task.watchers.remove(user)
        return False
    task.watchers.add(user)
    return True


def comment_threads(task) -> list[TaskComment]:
    comments = list(
        task.comments.select_related("author", "parent").order_by("created_at", "id")
    )
    by_id = {comment.pk: comment for comment in comments}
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


def comment_context(*, task, user, mention_users, return_to="") -> dict:
    watchers = list(
        task.watchers.filter(is_active=True).order_by("name", "display_name", "username")
    )
    is_watching = bool(user and user.is_authenticated and any(w.pk == user.pk for w in watchers))
    if user and user.is_authenticated and not is_watching:
        is_watching = task.watchers.filter(pk=user.pk).exists()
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
