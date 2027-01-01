"""Notification hooks.

Full email/reminder notification behavior is ported in Task 10; these
functions keep service-layer call sites stable during incremental migration.
"""


def send_assignment_email(task) -> bool:
    return False


def find_mentioned_users(task, text):
    return []


def send_mention_notifications(*, task, actor, note, source_label="进展", image_count=0) -> int:
    return 0


def notify_task_watchers(
    *,
    task,
    actor,
    subject_label,
    heading,
    intro,
    badge_bg="#eaf3fa",
    badge_fg="#1d4ed8",
    exclude_user_ids=(),
    image_count=0,
) -> int:
    return 0
