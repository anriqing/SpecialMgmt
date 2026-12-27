from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook

TASK_EXPORT_HEADERS = [
    "专项", "类型", "标题", "所属目标", "来源会议", "负责人", "状态",
    "进度%", "优先级", "截止日期", "是否逾期", "创建时间", "完成时间",
]


def export_tasks_xlsx(tasks) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "任务"
    ws.append(TASK_EXPORT_HEADERS)
    for task in tasks:
        ws.append([
            task.initiative.name,
            task.get_kind_display(),
            task.title,
            task.goal.title if task.goal else "",
            task.meeting.title if task.meeting else "",
            task.assignee.label if task.assignee else "",
            task.get_status_display(),
            int(task.progress),
            task.get_priority_display(),
            task.due_date.isoformat() if task.due_date else "",
            "是" if task.is_overdue else "否",
            timezone.localtime(task.created_at).strftime("%Y-%m-%d %H:%M"),
            timezone.localtime(task.completed_at).strftime("%Y-%m-%d %H:%M") if task.completed_at else "",
        ])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
