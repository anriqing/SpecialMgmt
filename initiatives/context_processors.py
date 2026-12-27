def nav(request):
    """给模板提供当前所在的导航分区，用于侧栏高亮。"""
    path = request.path
    if path == "/my-tasks/":
        section = "my_tasks"
    elif path == "/initiatives/new/":
        section = "initiative_create"
    elif path.startswith("/manage/users/"):
        section = "users"
    elif path == "/" or path.startswith(("/initiatives/", "/goals/", "/tasks/", "/meetings/", "/attachments/")):
        section = "initiatives"
    else:
        section = ""
    return {"nav_section": section}
