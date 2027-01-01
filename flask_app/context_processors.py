"""Navigation context for Jinja templates."""

_SECTION_LABELS = {
    "overview": "统计与管理",
    "my_tasks": "我的任务",
    "initiative_create": "新建专项",
    "users": "用户管理",
    "config": "配置管理",
    "initiatives": "专项管理",
}


def nav_context():
    from flask import has_request_context, request

    if not has_request_context():
        return {"nav_section": "", "topbar_label": "专项管理"}
    path = request.path or ""
    if path == "/overview/":
        section = "overview"
    elif path == "/my-tasks/":
        section = "my_tasks"
    elif path == "/initiatives/new/":
        section = "initiative_create"
    elif path.startswith("/manage/users/"):
        section = "users"
    elif path.startswith("/manage/config/"):
        section = "config"
    elif path == "/" or path.startswith(
        ("/initiatives/", "/goals/", "/tasks/", "/meetings/", "/attachments/")
    ):
        section = "initiatives"
    else:
        section = ""
    return {
        "nav_section": section,
        "topbar_label": _SECTION_LABELS.get(section, "专项管理"),
    }


def register_context_processors(app):
    app.context_processor(nav_context)
