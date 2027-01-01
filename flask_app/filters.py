"""Jinja2 filters ported from Django's initiative_extras."""

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from markupsafe import Markup, escape

SHANGHAI = ZoneInfo("Asia/Shanghai")

_ENTITY_RE = re.compile(r"「([^」]+)」")
_VALUE_RE = re.compile(r"(\d+(?:\.\d+)?%|\d{4}-\d{2}-\d{2})")
_MENTION_RE = re.compile(r"(?<![A-Za-z0-9._%+-])@([A-Za-z0-9_.\-\u4e00-\u9fff]+)")


def highlight_activity(summary):
    text = str(escape(summary or ""))
    text = _ENTITY_RE.sub(r'<span class="tl-entity">「\1」</span>', text)
    text = _VALUE_RE.sub(r'<span class="tl-value">\1</span>', text)
    return Markup(text)


def highlight_mentions(note):
    text = str(escape(note or ""))
    text = _MENTION_RE.sub(r'<span class="mention">@\1</span>', text)
    return Markup(text)


def _local_moment(value, current):
    moment = value
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return moment, current


def relative_time(value, now=None):
    if not value:
        return ""
    current = now or datetime.now(timezone.utc)
    moment, current = _local_moment(value, current)
    seconds = (current - moment).total_seconds()
    local = moment.astimezone(SHANGHAI)
    today = current.astimezone(SHANGHAI).date()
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


_DJANGO_DATE_TOKENS = {
    "Y": "%Y",
    "y": "%y",
    "m": "%m",
    "n": "%m",
    "d": "%d",
    "j": "%d",
    "H": "%H",
    "G": "%H",
    "h": "%I",
    "g": "%I",
    "i": "%M",
    "s": "%S",
    "F": "%B",
    "M": "%b",
    "l": "%A",
    "D": "%a",
    "T": "%H:%M:%S",
    "O": "%z",
    "Z": "%Z",
}


def _strftime_format(fmt: str) -> str:
    if not fmt:
        return "%Y-%m-%d %H:%M"
    if "%" in fmt:
        return fmt
    return "".join(_DJANGO_DATE_TOKENS.get(char, char) for char in fmt)


def datefmt(value, fmt="%Y-%m-%d %H:%M"):
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(SHANGHAI)
    return value.strftime(_strftime_format(fmt))


def register_filters(app):
    app.add_template_filter(highlight_activity, "highlight_activity")
    app.add_template_filter(highlight_mentions, "highlight_mentions")
    app.add_template_filter(relative_time, "relative_time")
    app.add_template_filter(datefmt, "datefmt")
