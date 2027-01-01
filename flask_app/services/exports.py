"""Excel export for task records."""

from io import BytesIO

from openpyxl import Workbook

from flask_app.models.common import to_local

TASK_EXPORT_HEADERS = [
    "专项",
    "类型",
    "标题",
    "所属目标",
    "来源会议",
    "负责人",
    "状态",
    "进度%",
    "优先级",
    "截止日期",
    "是否逾期",
    "创建时间",
    "完成时间",
]


def _format_dt(value):
    if value is None:
        return ""
    return to_local(value).strftime("%Y-%m-%d %H:%M")


def export_tasks_xlsx(tasks) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "任务"
    ws.append(TASK_EXPORT_HEADERS)
    for task in tasks:
        ws.append(
            [
                task.initiative.name,
                task.kind_label,
                task.title,
                task.goal.title if task.goal else "",
                task.meeting.title if task.meeting else "",
                task.assignee.label if task.assignee else "",
                task.status_label,
                int(task.progress),
                task.priority_label,
                task.due_date.isoformat() if task.due_date else "",
                "是" if task.is_overdue else "否",
                _format_dt(task.created_at),
                _format_dt(task.completed_at),
            ]
        )
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
