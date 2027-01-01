"""Chinese staff-only Flask-Admin backend."""

from flask import abort, redirect, request, url_for
from flask_admin import Admin, AdminIndexView
from flask_admin.contrib.sqla import ModelView
from flask_admin.theme import Bootstrap4Theme
from flask_login import current_user

from flask_app.extensions import db
from flask_app.models import (
    ActivityLog,
    Attachment,
    Goal,
    Initiative,
    Meeting,
    Membership,
    Task,
    TaskComment,
    TaskReminder,
    User,
)


class StaffAccessMixin:
    extra_css = ["/static/css/flask_admin.css"]

    def is_accessible(self):
        return bool(current_user.is_authenticated and current_user.is_staff)

    def inaccessible_callback(self, name, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login", next=request.url))
        abort(403)


class SecureAdminIndexView(StaffAccessMixin, AdminIndexView):
    pass


class UserAdmin(StaffAccessMixin, ModelView):
    column_list = (
        "id",
        "username",
        "display_name",
        "name",
        "department",
        "email",
        "is_staff",
        "is_active",
        "is_ldap",
    )
    column_searchable_list = ("username", "display_name", "name", "department", "email")
    column_filters = ("is_staff", "is_active", "is_ldap")
    column_labels = {
        "id": "编号",
        "username": "用户名",
        "display_name": "显示名称",
        "name": "姓名",
        "department": "部门",
        "email": "邮箱",
        "is_staff": "系统管理员",
        "is_active": "启用",
        "is_ldap": "LDAP 用户",
        "last_login": "最近登录",
        "date_joined": "创建时间",
    }
    form_columns = (
        "username",
        "display_name",
        "name",
        "department",
        "email",
        "is_staff",
        "is_active",
        "is_ldap",
    )
    column_details_exclude_list = ("password",)
    can_view_details = True


class MembershipAdmin(StaffAccessMixin, ModelView):
    column_list = ("id", "initiative", "user", "role", "created_at")
    column_searchable_list = ("user.username", "user.name", "user.display_name", "initiative.name")
    column_filters = ("role", "initiative")
    column_labels = {
        "id": "编号",
        "initiative": "所属专项",
        "user": "用户",
        "role": "角色",
        "created_at": "加入时间",
    }
    form_columns = ("initiative", "user", "role")


class InitiativeAdmin(StaffAccessMixin, ModelView):
    column_list = ("id", "name", "is_archived", "start_date", "end_date", "created_at")
    column_searchable_list = ("name", "background")
    column_filters = ("is_archived", "start_date", "end_date")
    column_labels = {
        "id": "编号",
        "name": "专项名称",
        "background": "背景",
        "is_archived": "已归档",
        "start_date": "开始日期",
        "end_date": "结束日期",
        "created_by": "创建人",
        "created_at": "创建时间",
        "updated_at": "更新时间",
    }
    form_columns = (
        "name",
        "background",
        "start_date",
        "end_date",
        "is_archived",
        "created_by",
    )


class GoalAdmin(StaffAccessMixin, ModelView):
    column_list = ("id", "initiative", "title", "sort_order", "created_at")
    column_searchable_list = ("title", "description", "initiative.name")
    column_filters = ("initiative",)
    column_labels = {
        "id": "编号",
        "initiative": "所属专项",
        "title": "目标名称",
        "description": "目标说明",
        "sort_order": "排序",
        "created_by": "创建人",
        "created_at": "创建时间",
        "updated_at": "更新时间",
    }
    form_columns = ("initiative", "title", "description", "sort_order", "created_by")


class MeetingAdmin(StaffAccessMixin, ModelView):
    column_list = ("id", "initiative", "title", "held_at", "location", "host")
    column_searchable_list = ("title", "location", "conclusions", "content")
    column_filters = ("initiative", "held_at", "host")
    column_labels = {
        "id": "编号",
        "initiative": "所属专项",
        "title": "会议主题",
        "held_at": "会议时间",
        "location": "地点",
        "host": "主持人",
        "other_attendees": "其他参会人",
        "content": "纪要正文",
        "conclusions": "会议结论",
        "created_by": "创建人",
        "updated_by": "更新人",
        "created_at": "创建时间",
        "updated_at": "更新时间",
    }
    form_columns = (
        "initiative",
        "title",
        "held_at",
        "location",
        "host",
        "attendees",
        "other_attendees",
        "content",
        "conclusions",
        "created_by",
        "updated_by",
    )


class TaskAdmin(StaffAccessMixin, ModelView):
    column_list = (
        "id",
        "title",
        "initiative",
        "kind",
        "status",
        "priority",
        "progress",
        "assignee",
        "due_date",
    )
    column_searchable_list = ("title", "description")
    column_filters = ("kind", "status", "priority", "initiative", "assignee", "due_date")
    column_labels = {
        "id": "编号",
        "initiative": "所属专项",
        "kind": "类型",
        "goal": "所属目标",
        "meeting": "来源会议",
        "title": "任务标题",
        "description": "任务描述",
        "assignee": "负责人",
        "status": "状态",
        "progress": "进度（%）",
        "priority": "优先级",
        "due_date": "截止日期",
        "created_by": "创建人",
        "created_at": "创建时间",
        "updated_at": "更新时间",
        "completed_at": "完成时间",
        "overdue_reminded_on": "逾期提醒日期",
    }
    form_columns = (
        "initiative",
        "kind",
        "goal",
        "meeting",
        "title",
        "description",
        "assignee",
        "status",
        "progress",
        "priority",
        "due_date",
        "created_by",
        "completed_at",
        "overdue_reminded_on",
    )


class TaskReminderAdmin(StaffAccessMixin, ModelView):
    column_list = ("id", "task", "offset_minutes", "remind_at", "sent_at", "created_by")
    column_searchable_list = ("task.title",)
    column_filters = ("task", "sent_at")
    column_labels = {
        "id": "编号",
        "task": "所属任务",
        "offset_minutes": "相对截止分钟数",
        "remind_at": "指定提醒时间",
        "sent_at": "已发送时间",
        "created_by": "创建人",
        "created_at": "创建时间",
    }
    form_columns = ("task", "offset_minutes", "remind_at", "sent_at", "created_by")


class TaskCommentAdmin(StaffAccessMixin, ModelView):
    column_list = ("id", "task", "author", "content", "created_at")
    column_searchable_list = ("content", "task.title")
    column_filters = ("task", "author")
    column_labels = {
        "id": "编号",
        "task": "所属任务",
        "author": "评论人",
        "parent": "回复目标",
        "content": "评论内容",
        "created_at": "创建时间",
        "updated_at": "更新时间",
    }
    form_columns = ("task", "author", "parent", "content")


class AttachmentAdmin(StaffAccessMixin, ModelView):
    column_list = (
        "id",
        "original_name",
        "target_type",
        "target_id",
        "mime_type",
        "size",
        "is_image",
        "uploaded_by",
        "uploaded_at",
    )
    column_searchable_list = ("original_name", "file", "mime_type")
    column_filters = ("target_type", "is_image", "uploaded_by")
    column_labels = {
        "id": "编号",
        "target_type": "目标类型",
        "target_id": "目标编号",
        "file": "文件路径",
        "thumbnail": "缩略图路径",
        "original_name": "原始文件名",
        "size": "大小（字节）",
        "mime_type": "MIME 类型",
        "uploaded_by": "上传人",
        "is_image": "图片",
        "width": "宽度",
        "height": "高度",
        "uploaded_at": "上传时间",
    }
    form_columns = (
        "target_type",
        "target_id",
        "file",
        "thumbnail",
        "original_name",
        "size",
        "mime_type",
        "uploaded_by",
        "is_image",
        "width",
        "height",
    )


class ActivityLogAdmin(StaffAccessMixin, ModelView):
    can_create = False
    can_edit = False
    can_delete = False
    column_list = (
        "id",
        "initiative",
        "entity_type",
        "entity_id",
        "action",
        "summary",
        "actor",
        "created_at",
    )
    column_searchable_list = ("summary", "note", "action")
    column_filters = ("initiative", "entity_type", "action", "actor")
    column_labels = {
        "id": "编号",
        "initiative": "所属专项",
        "entity_type": "对象类型",
        "entity_id": "对象编号",
        "action": "动作",
        "summary": "摘要",
        "changes": "变更内容",
        "note": "备注",
        "actor": "操作人",
        "created_at": "时间",
    }


def init_admin(app):
    admin = Admin(
        app,
        name="专项管理系统后台",
        index_view=SecureAdminIndexView(name="后台首页"),
        theme=Bootstrap4Theme(base_template="admin/specialmgmt_base.html"),
    )
    admin.add_view(UserAdmin(User, db, name="用户", category="账号与权限", endpoint="user"))
    admin.add_view(
        MembershipAdmin(
            Membership,
            db,
            name="专项成员",
            category="账号与权限",
            endpoint="membership",
        )
    )
    admin.add_view(
        InitiativeAdmin(
            Initiative, db, name="专项", category="专项内容", endpoint="initiative"
        )
    )
    admin.add_view(
        GoalAdmin(Goal, db, name="目标", category="专项内容", endpoint="goal")
    )
    admin.add_view(
        MeetingAdmin(Meeting, db, name="会议纪要", category="专项内容", endpoint="meeting")
    )
    admin.add_view(
        TaskAdmin(Task, db, name="任务", category="任务与协作", endpoint="task")
    )
    admin.add_view(
        TaskReminderAdmin(
            TaskReminder,
            db,
            name="任务提醒",
            category="任务与协作",
            endpoint="taskreminder",
        )
    )
    admin.add_view(
        TaskCommentAdmin(
            TaskComment,
            db,
            name="任务评论",
            category="任务与协作",
            endpoint="taskcomment",
        )
    )
    admin.add_view(
        AttachmentAdmin(
            Attachment,
            db,
            name="附件",
            category="任务与协作",
            endpoint="attachment",
        )
    )
    admin.add_view(
        ActivityLogAdmin(
            ActivityLog,
            db,
            name="操作日志",
            category="系统记录",
            endpoint="activitylog",
        )
    )
    return admin
