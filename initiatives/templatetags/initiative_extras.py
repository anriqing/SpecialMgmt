import re
from datetime import timedelta

from django import template
from django.utils import timezone
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

_ENTITY_RE = re.compile(r"「([^」]+)」")
_VALUE_RE = re.compile(r"(\d+(?:\.\d+)?%|\d{4}-\d{2}-\d{2})")
_MENTION_RE = re.compile(r"(?<![A-Za-z0-9._%+-])@([A-Za-z0-9_.\-\u4e00-\u9fff]+)")


@register.filter
def highlight_activity(summary):
    """Escape an activity summary and wrap entity names / values for emphasis."""
    text = escape(summary or "")
    text = _ENTITY_RE.sub(r'<span class="tl-entity">「\1」</span>', text)
    text = _VALUE_RE.sub(r'<span class="tl-value">\1</span>', text)
    return mark_safe(text)


@register.filter
def highlight_mentions(note):
    """Escape a note and highlight @mentions."""
    text = escape(note or "")
    text = _MENTION_RE.sub(r'<span class="mention">@\1</span>', text)
    return mark_safe(text)


@register.filter
def relative_time(value):
    if not value:
        return ""
    current = timezone.now()
    moment = value
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment)
    seconds = (current - moment).total_seconds()
    local = timezone.localtime(moment)
    today = timezone.localdate()
    if seconds < 0:
        return local.strftime("%m-%d %H:%M")
    if seconds < 60:
        return "刚刚"
    if seconds < 3600:
        return f"{int(seconds // 60)} 分钟前"
    if seconds < 86400:
        return f"{int(seconds // 3600)} 小时前"
    if local.date() == today - timedelta(days=1):
        return f"昨天 {local.strftime('%H:%M')}"
    if local.year == today.year:
        return local.strftime("%m-%d %H:%M")
    return local.strftime("%Y-%m-%d %H:%M")
