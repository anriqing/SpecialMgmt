from datetime import datetime, timedelta, timezone

from flask_app.filters import highlight_activity, highlight_mentions, relative_time


def test_highlight_activity_escapes_and_wraps_entities_and_values():
    html = highlight_activity("<script>更新「任务甲」进度 50% 截止 2027-01-10</script>")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert '<span class="tl-entity">「任务甲」</span>' in html
    assert '<span class="tl-value">50%</span>' in html
    assert '<span class="tl-value">2027-01-10</span>' in html


def test_highlight_mentions_escapes_html_and_highlights_mentions():
    html = highlight_mentions("请 @张三 确认 <b>方案</b>")
    assert "<b>" not in html
    assert "&lt;b&gt;方案&lt;/b&gt;" in html
    assert '<span class="mention">@张三</span>' in html


def test_relative_time_buckets():
    now = datetime.now(timezone.utc)
    assert relative_time(now - timedelta(seconds=10)) == "刚刚"
    assert relative_time(now - timedelta(minutes=5)) == "5 分钟前"
    assert relative_time(now - timedelta(hours=2)) == "2 小时前"
    old = now - timedelta(days=400)
    assert relative_time(old) == old.astimezone().strftime("%Y-%m-%d %H:%M") or len(relative_time(old)) >= 10
    assert relative_time(None) == ""


def test_datefmt_accepts_django_format_codes_and_shanghai_timezone():
    from datetime import date

    from flask_app.filters import datefmt

    utc_naive = datetime(2026, 12, 1, 1, 30)
    assert datefmt(utc_naive, "Y-m-d H:i") == "2026-12-01 09:30"
    assert datefmt(utc_naive, "Y-m-d") == "2026-12-01"
    assert datefmt(utc_naive, "m-d") == "12-01"
    assert datefmt(utc_naive, "%Y.%m.%d") == "2026.12.01"
    assert datefmt(date(2026, 12, 1), "Y-m-d") == "2026-12-01"
    assert datefmt(None, "Y-m-d") == ""
