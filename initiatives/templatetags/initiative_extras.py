import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

_ENTITY_RE = re.compile(r"「([^」]+)」")
_VALUE_RE = re.compile(r"(\d+(?:\.\d+)?%|\d{4}-\d{2}-\d{2})")


@register.filter
def highlight_activity(summary):
    """Escape an activity summary and wrap entity names / values for emphasis."""
    text = escape(summary or "")
    text = _ENTITY_RE.sub(r'<span class="tl-entity">「\1」</span>', text)
    text = _VALUE_RE.sub(r'<span class="tl-value">\1</span>', text)
    return mark_safe(text)
