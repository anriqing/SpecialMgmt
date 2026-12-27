# 专项管理系统（SpecialMgmt）实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `D:\04.Work\SpecialMgmt`（GitHub `anriqing/SpecialMgmt`，当前为空仓库）从零搭建内网专项管理系统：专项/目标/子目标、会议纪要与遗留事项、统一任务跟踪、LDAP 预留登录、Owner/Member 权限、附件、操作历史、邮件提醒、Excel 导出，最终可部署到 Linux（无 Docker）。

**Architecture:** 单体 Django 5.2 应用（`specialmgmt` 项目，`accounts` + `initiatives` 两个 app），SQLite，服务端模板 + 本地 Bootstrap 5。所有业务写入集中在 `initiatives/services/*`，服务层负责权限校验、写 ActivityLog、触发邮件；视图保持薄。子目标、遗留事项、其他任务统一在 `Task` 表里用 `kind` 区分。

**Tech Stack:** Python 3.12、Django 5.2.20、django-environ 0.14.0、openpyxl 3.1.5、gunicorn 27.0.1、django-auth-ldap 5.4.0（仅 Linux 部署安装）、Bootstrap 5.3.3（本地静态文件）、SQLite。

**Spec:** `docs/superpowers/specs/2026-12-27-special-mgmt-design.md`（实现前先通读；本计划的接口与规则都以它为准）

## Global Constraints

- Python 依赖：`requirements.txt` = `Django==5.2.20`、`django-environ==0.14.0`、`openpyxl==3.1.5`、`gunicorn==27.0.1`。`requirements-ldap.txt` = `django-auth-ldap==5.4.0`，**只在 Linux 部署环境安装**（它依赖的 `python-ldap` 在 Windows 没有 wheel，开发机不装它；所有 `django_auth_ldap`/`ldap` 的导入必须放在 try/except 或函数内部，保证开发环境不装也能运行和测试）。
- 开发命令统一在仓库根目录、Windows Git Bash 下用 `.venv/Scripts/python.exe` 执行（Linux 部署用 `.venv/bin/python`）。测试命令：`.venv/Scripts/python.exe manage.py test <label> -v 2`。
- 界面中文；`LANGUAGE_CODE="zh-hans"`、`TIME_ZONE="Asia/Shanghai"`、`USE_TZ=True`、`DEFAULT_AUTO_FIELD="django.db.models.BigAutoField"`、`AUTH_USER_MODEL="accounts.User"`。
- 页面不引用任何公网 CDN；Bootstrap 5.3.3 的 `bootstrap.min.css` 和 `bootstrap.bundle.min.js` 放 `static/vendor/bootstrap/`。
- 所有业务页面 `@login_required`；业务写入（含系统管理员操作）只走 `initiatives/services/*` 里的函数，服务层做权限（无权限抛 `django.core.exceptions.PermissionDenied`）、数据校验（抛 `django.core.exceptions.ValidationError`）、写 `ActivityLog`、触发邮件。Django 管理后台只用于账号与应急清理，不写日志、不发邮件。
- 业务页面不物理删除 Initiative / Goal / Task / Meeting（归档或取消状态代替）；Attachment 与 Membership 可以删。
- 每个任务的测试先写、先看到失败，再实现，再看到通过，然后才提交（commit）。提交只 `git add` 明确列出的文件；不 push。
- 模板里指向后续任务才创建页面的链接、表单 `action` 一律用固定路径（如 `/initiatives/{{ initiative.pk }}/goals/`），不要用尚未注册的 `{% url %}` 名，避免当前任务渲染报 NoReverseMatch。

## Review Focus

以下是设计隐含、最容易做错且用户会直接碰到的 5 类情况。每一条的测试已写进对应任务的测试步骤里，实现时不要删减：

1. **已归档专项的只读性**：归档后 Owner、被分配人、管理员通过任何业务入口（进展更新、附件上传/删除、会议保存、成员增删、Owner 变更、进展邮件）都不得修改，只有管理员能取消归档。测试见 Task 3/4/7/8/9/14/20。
2. **LDAP 与本地同名账号冲突**：LDAP 登录必须被拒绝、同步命令必须跳过并在结果里列出冲突，本地应急管理员（如 `admin`）不能被覆盖成 `is_ldap=True`。测试见 Task 12。
3. **无负责人任务的提醒对象与去重**：无负责人的临期和逾期任务都发给该专项所有 Owner；有负责人的只发负责人；同一人同一任务一次运行最多一封；done/cancelled/已归档/无截止日一律不发。测试见 Task 10。
4. **跨专项/不匹配的外键与中途失败**：子目标的 goal、遗留事项的 meeting 必须属于同一专项；会议编辑提交的遗留事项 id 必须属于该会议；校验失败时不能留下半截数据（`save_meeting` 用 `transaction.atomic` 并先校验全部行）。测试见 Task 6/8/19。
5. **日期边界与四舍五入**：due_date 等于今天算临期不算逾期；已过期的 done/cancelled 不算逾期；`REMINDER_DAYS_BEFORE` 窗口边界含端点；进度平均按四舍五入（50.5→51），不排除 cancelled 会算错。测试见 Task 2/5/10。

---

## File Map（全部文件与职责）

```
SpecialMgmt/
  manage.py
  requirements.txt / requirements-ldap.txt / .env.example / .gitignore / README.md
  specialmgmt/settings.py, urls.py, wsgi.py, asgi.py
  accounts/
    models.py            # User(AbstractUser): display_name, is_ldap, label
    backends.py          # LocalPasswordBackend, ldap_login_blocked, authentication_backends, CollisionSafeLDAPBackend(可选)
    ldap_sync.py         # sync_ldap_users(searcher=None)
    signals.py           # populate_user_handler
    apps.py              # ready() 里连接 populate_user 信号（仅 LDAP 库可用时）
    admin.py / urls.py   # 自定义 UserAdmin；login/logout 路由
    management/commands/sync_ldap_users.py
    tests/test_auth.py, test_ldap.py
  initiatives/
    models.py            # Role, TaskKind, TaskStatus, Priority, Initiative, Membership, Goal, Meeting, Task, Attachment, ActivityLog
    forms.py             # 所有表单 + parse_leftover_rows
    urls.py
    admin.py             # 全部业务模型注册（应急清理用）
    services/
      permissions.py     # 角色与对象级权限判断函数
      history.py         # log_activity, human_diff
      members.py         # ensure_member, add_member, remove_member
      initiatives.py     # create_initiative, update_initiative, update_owners, set_archived
      goals.py           # create_goal, update_goal
      progress.py        # goal_progress, initiative_progress, task_stats
      tasks.py           # create_task, update_task, update_task_progress
      meetings.py        # save_meeting
      attachments.py     # resolve_target, add_attachment, delete_attachment
      notifications.py   # send_assignment_email, send_reminders
      exports.py         # TASK_EXPORT_HEADERS, export_tasks_xlsx
    views/
      __init__.py
      initiatives.py     # 列表/主页/新建/编辑/Owner/归档
      members.py         # 成员页/增/删
      goals.py           # 目标页/增/改/子目标新建
      tasks.py           # 列表/导出/详情/编辑/新建/进展/我的任务
      meetings.py        # 会议列表/详情/新建/编辑
      attachments.py     # 上传/下载/删除
    management/commands/send_reminders.py
    templates/initiatives/*.html   # 见各视图任务
    tests/                # 每个任务对应的测试文件
  templates/base.html, templates/registration/login.html
  static/vendor/bootstrap/bootstrap.min.css, bootstrap.bundle.min.js
  deploy/gunicorn.conf.py, specialmgmt.service, nginx.conf, crontab.example
  docs/superpowers/specs, docs/superpowers/plans
```

---

### Task 1: 项目骨架、依赖、自定义用户与本地登录

**Files:**
- Create: `.gitignore`、`requirements.txt`、`requirements-ldap.txt`、`.env.example`
- Create: `specialmgmt/settings.py`、`specialmgmt/urls.py`（`django-admin startproject` 生成后修改）、`manage.py`
- Create: `accounts/models.py`、`accounts/backends.py`、`accounts/urls.py`、`accounts/apps.py`、`accounts/admin.py`、`accounts/migrations/0001_initial.py`
- Create: `initiatives/apps.py`、`initiatives/models.py`（空）、`initiatives/urls.py`（`urlpatterns = []`）、`initiatives/views/__init__.py`（删除 startapp 生成的 `initiatives/views.py`）、`initiatives/admin.py`（空）
- Create: `templates/base.html`、`templates/registration/login.html`
- Create: `static/vendor/bootstrap/bootstrap.min.css`、`static/vendor/bootstrap/bootstrap.bundle.min.js`（下载）
- Test: `accounts/tests/__init__.py`、`accounts/tests/test_auth.py`

**Interfaces:**
- Consumes: 无
- Produces:
  - `accounts.User(AbstractUser)`：`display_name: CharField(max_length=150, blank=True)`、`is_ldap: BooleanField(default=False)`、属性 `label -> str`（`display_name or username`）
  - `accounts.backends.LocalPasswordBackend(ModelBackend)`：`authenticate(request, username=None, password=None, **kwargs)` 对 `is_ldap=True` 的账号返回 `None`
  - `accounts.backends.authentication_backends(ldap_enabled: bool) -> list[str]`：`True` → `["accounts.backends.CollisionSafeLDAPBackend", "accounts.backends.LocalPasswordBackend"]`；`False` → `["accounts.backends.LocalPasswordBackend"]`
  - 设置项：`ATTACHMENT_MAX_MB`（默认 20）、`REMINDER_DAYS_BEFORE`（默认 3）、`EMAIL_ENABLED`（默认 False）、`EMAIL_TIMEOUT=10`、`SITE_URL`（默认 `http://localhost:8000`）、`MEDIA_ROOT`、`MEDIA_URL="/media/"`、`STATIC_URL="/static/"`、`STATICFILES_DIRS=[BASE_DIR/"static"]`、`STATIC_ROOT=BASE_DIR/"staticfiles"`、`LOGIN_URL="login"`、`LOGIN_REDIRECT_URL="/"`、`LOGOUT_REDIRECT_URL="login"`
  - URL 名：`login`（`/login/`）、`logout`（`/logout/`，POST）

- [ ] **Step 1: 初始化仓库、虚拟环境与脚手架**

```bash
git init -b main
git remote add origin https://github.com/anriqing/SpecialMgmt.git
python -m venv .venv
.venv/Scripts/python.exe -m pip install "Django==5.2.20" "django-environ==0.14.0" "openpyxl==3.1.5" "gunicorn==27.0.1"
.venv/Scripts/python.exe -m django startproject specialmgmt .
.venv/Scripts/python.exe manage.py startapp accounts
.venv/Scripts/python.exe manage.py startapp initiatives
rm -f initiatives/views.py accounts/tests.py initiatives/tests.py
mkdir -p initiatives/views templates/registration accounts/tests initiatives/tests static/vendor/bootstrap
touch initiatives/views/__init__.py accounts/tests/__init__.py initiatives/tests/__init__.py initiatives/urls.py accounts/urls.py
mkdir -p static/vendor/bootstrap
curl -fsSL -o static/vendor/bootstrap/bootstrap.min.css https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css
curl -fsSL -o static/vendor/bootstrap/bootstrap.bundle.min.js https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js
ls -l static/vendor/bootstrap   # 两个文件都应 > 10KB
```

`requirements.txt`：

```
Django==5.2.20
django-environ==0.14.0
openpyxl==3.1.5
gunicorn==27.0.1
```

`requirements-ldap.txt`（说明注释：仅 Linux 部署环境安装，依赖 python-ldap）：

```
django-auth-ldap==5.4.0
```

`.gitignore`：`.venv/`、`__pycache__/`、`*.pyc`、`.env`、`data/`、`media/`、`staticfiles/`、`*.sqlite3`。

`.env.example` 必须列出全部配置项及注释（值用示例占位）：`SECRET_KEY`、`DEBUG=false`、`ALLOWED_HOSTS=localhost,127.0.0.1`、`SITE_URL=http://localhost:8000`、`SQLITE_PATH=data/db.sqlite3`、`MEDIA_ROOT=media`、`ATTACHMENT_MAX_MB=20`、`REMINDER_DAYS_BEFORE=3`、`EMAIL_ENABLED=false`、`EMAIL_HOST`、`EMAIL_PORT`、`EMAIL_HOST_USER`、`EMAIL_HOST_PASSWORD`、`EMAIL_USE_TLS`、`EMAIL_USE_SSL`、`DEFAULT_FROM_EMAIL`、`LDAP_ENABLED=false`、`LDAP_SERVER_URI=ldap://ldap.example.com:389`、`LDAP_BIND_DN=`、`LDAP_BIND_PASSWORD=`、`LDAP_USER_SEARCH_BASE=`、`LDAP_USER_SEARCH_FILTER=(sAMAccountName=%(user)s)`、`LDAP_USER_ATTR_DISPLAY_NAME=displayName`、`LDAP_USER_ATTR_EMAIL=mail`、`LDAP_USER_ATTR_USERNAME=sAMAccountName`、`LDAP_REQUIRED_GROUP=`、`LDAP_SYNC_USER_FILTER=(objectClass=person)`。

- [ ] **Step 2: 写失败测试**

`accounts/tests/test_auth.py`：

```python
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.backends import authentication_backends

User = get_user_model()


class LocalAuthTests(TestCase):
    def test_login_page_and_local_login(self):
        user = User.objects.create_user(username="alice", password="pw12345!", display_name="爱丽丝")
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        resp = self.client.post(reverse("login"), {"username": "alice", "password": "pw12345!"})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], "/")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_ldap_user_cannot_authenticate_with_local_password(self):
        User.objects.create_user(username="bob", password="pw12345!", is_ldap=True)
        self.assertIsNone(authenticate(username="bob", password="pw12345!"))

    def test_local_user_authenticates(self):
        user = User.objects.create_user(username="carol", password="pw12345!")
        self.assertEqual(authenticate(username="carol", password="pw12345!"), user)

    def test_user_label_falls_back_to_username(self):
        self.assertEqual(User(username="x", display_name="张三").label, "张三")
        self.assertEqual(User(username="x", display_name="").label, "x")

    def test_authentication_backends_toggle(self):
        self.assertEqual(authentication_backends(False), ["accounts.backends.LocalPasswordBackend"])
        self.assertEqual(
            authentication_backends(True),
            ["accounts.backends.CollisionSafeLDAPBackend", "accounts.backends.LocalPasswordBackend"],
        )

    def test_bootstrap_assets_are_vendored(self):
        css = settings.BASE_DIR / "static/vendor/bootstrap/bootstrap.min.css"
        js = settings.BASE_DIR / "static/vendor/bootstrap/bootstrap.bundle.min.js"
        self.assertGreater(css.stat().st_size, 10000)
        self.assertGreater(js.stat().st_size, 10000)
```

- [ ] **Step 3: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test accounts -v 2`
Expected: FAIL（`accounts.backends` 不存在、`User` 无 `display_name` 字段等）

- [ ] **Step 4: 实现 settings、用户模型、后端、路由、模板**

`specialmgmt/settings.py` 要点（用 `django-environ`：`env = environ.Env(...)`，`BASE_DIR = Path(__file__).resolve().parent.parent`，`environ.Env.read_env(BASE_DIR / ".env")`）：
- `SECRET_KEY=env("SECRET_KEY", default="dev-insecure-secret-key")`、`DEBUG=env.bool("DEBUG", default=False)`、`ALLOWED_HOSTS=env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])`、`SITE_URL=env("SITE_URL", default="http://localhost:8000")`
- `DATABASES["default"]` 用 `env("SQLITE_PATH", default=str(BASE_DIR / "data/db.sqlite3"))`，并 `Path(...).parent.mkdir(parents=True, exist_ok=True)`
- `MEDIA_ROOT=env.path("MEDIA_ROOT", default=str(BASE_DIR / "media"))`、`MEDIA_URL="/media/"`
- `EMAIL_ENABLED=env.bool("EMAIL_ENABLED", default=False)`；`EMAIL_HOST`、`EMAIL_PORT`（默认 25）、`EMAIL_HOST_USER`、`EMAIL_HOST_PASSWORD`、`EMAIL_USE_TLS`（False）、`EMAIL_USE_SSL`（False）、`DEFAULT_FROM_EMAIL`（默认 `noreply@localhost`）、`EMAIL_BACKEND=env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")`、`EMAIL_TIMEOUT=10`
- `ATTACHMENT_MAX_MB=env.int("ATTACHMENT_MAX_MB", default=20)`、`REMINDER_DAYS_BEFORE=env.int("REMINDER_DAYS_BEFORE", default=3)`
- `LDAP_ENABLED=env.bool("LDAP_ENABLED", default=False)`，`AUTHENTICATION_BACKENDS=authentication_backends(LDAP_ENABLED)`（import 自 `accounts.backends`）
- 其余 LDAP 变量读入为模块级变量（`LDAP_SERVER_URI`、`LDAP_BIND_DN`、`LDAP_BIND_PASSWORD`、`LDAP_USER_SEARCH_BASE`、`LDAP_USER_SEARCH_FILTER`、`LDAP_USER_ATTR_DISPLAY_NAME`、`LDAP_USER_ATTR_EMAIL`、`LDAP_USER_ATTR_USERNAME`、`LDAP_REQUIRED_GROUP`、`LDAP_SYNC_USER_FILTER`）；Task 12 再补 `if LDAP_ENABLED:` 的 django-auth-ldap 配置块
- `INSTALLED_APPS` 含 `accounts`、`initiatives`；`TEMPLATES[0]["DIRS"] = [BASE_DIR / "templates"]`；`LANGUAGE_CODE="zh-hans"`、`TIME_ZONE="Asia/Shanghai"`、`USE_TZ=True`、`LOGIN_URL="login"`、`LOGIN_REDIRECT_URL="/"`、`LOGOUT_REDIRECT_URL="login"`、`STATIC_URL="/static/"`、`STATICFILES_DIRS=[BASE_DIR / "static"]`、`STATIC_ROOT=BASE_DIR / "staticfiles"`

`accounts/models.py`：`User(AbstractUser)` 加两个字段和 `label` 属性。

`accounts/backends.py`：

```python
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model

try:
    from django_auth_ldap.backend import LDAPBackend
except ImportError:  # 开发环境不装 python-ldap / django-auth-ldap
    LDAPBackend = None


class LocalPasswordBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is not None and user.is_ldap:
            return None
        return user


def ldap_login_blocked(username) -> bool:
    return bool(username) and get_user_model().objects.filter(username=username, is_ldap=False).exists()


def authentication_backends(ldap_enabled: bool) -> list[str]:
    if ldap_enabled:
        return ["accounts.backends.CollisionSafeLDAPBackend", "accounts.backends.LocalPasswordBackend"]
    return ["accounts.backends.LocalPasswordBackend"]
```

`CollisionSafeLDAPBackend` 在 Task 12 加。

`accounts/urls.py`：`path("login/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login")`、`path("logout/", auth_views.LogoutView.as_view(), name="logout")`。

`specialmgmt/urls.py`：`path("admin/", admin.site.urls)`、`path("", include("accounts.urls"))`、`path("", include("initiatives.urls"))`。

`accounts/admin.py`：继承 `UserAdmin`，`list_display = ("username", "display_name", "email", "is_ldap", "is_staff", "is_active")`，`fieldsets` 追加 `("LDAP", {"fields": ("display_name", "is_ldap")})`，注册 `User`。

`templates/base.html`：`{% load static %}`；本地 bootstrap CSS/JS；顶部导航含品牌链接 `/`、固定路径链接 `/my-tasks/`、`{% if user.is_staff %}<a href="/initiatives/new/">新建专项</a>{% endif %}`、登录用户名 `{{ user.label }}`、退出用 `<form method="post" action="{% url 'logout' %}">{% csrf_token %}<button>退出</button></form>`；`{% if messages %}` 渲染每条 message（Bootstrap alert）；`{% block content %}`。

`templates/registration/login.html`：继承 base，POST 表单（`{% csrf_token %}`，`name="username"`、`name="password"`、`<input type="hidden" name="next" value="{{ next }}">`），显示 `form.errors` 中文"用户名或密码错误"。

- [ ] **Step 5: 生成迁移并运行测试**

Run:
```bash
.venv/Scripts/python.exe manage.py makemigrations accounts
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe manage.py test accounts -v 2
```
Expected: 全部 PASS

- [ ] **Step 6: 提交**

```bash
git add .gitignore requirements.txt requirements-ldap.txt .env.example manage.py specialmgmt accounts initiatives templates static/vendor/bootstrap
git commit -m "feat: bootstrap Django project with custom user model and local login"
```

---

### Task 2: 数据模型、迁移与后台注册

**Files:**
- Modify: `initiatives/models.py`
- Modify: `initiatives/admin.py`
- Create: `initiatives/migrations/0001_initial.py`（makemigrations 生成）
- Test: `initiatives/tests/test_models.py`

**Interfaces:**
- Consumes: `accounts.User`
- Produces（`initiatives.models`）：
  - `Role(TextChoices)`: `OWNER="owner","Owner"`、`MEMBER="member","Member"`
  - `TaskKind(TextChoices)`: `SUBGOAL="subgoal","子目标"`、`LEFTOVER="leftover","遗留事项"`、`OTHER="other","其他任务"`
  - `TaskStatus(TextChoices)`: `NOT_STARTED="not_started","未开始"`、`IN_PROGRESS="in_progress","进行中"`、`DONE="done","已完成"`、`CANCELLED="cancelled","已取消"`
  - `Priority(TextChoices)`: `HIGH="high","高"`、`MEDIUM="medium","中"`、`LOW="low","低"`
  - `attachment_upload_to(instance, filename) -> str`
  - 模型与字段完全按设计文档 §5.2–§5.8：`Initiative(name, background, start_date, end_date, is_archived, created_by, created_at, updated_at)`；`Membership(initiative, user, role, created_at)` + `UniqueConstraint(initiative, user)`；`Goal(initiative, title, description, sort_order, created_by, created_at, updated_at)`（`ordering=["sort_order","id"]`）；`Meeting(initiative, title, held_at, location, host, attendees, other_attendees, content, conclusions, created_by, updated_by, created_at, updated_at)`（`ordering=["-held_at","-id"]`）；`Task(initiative, kind, goal, meeting, title, description, assignee, status, progress, priority, due_date, created_by, created_at, updated_at, completed_at)`；`Attachment(content_type, object_id, target(GenericForeignKey), file, original_name, size, mime_type, uploaded_by, uploaded_at)`；`ActivityLog(initiative, entity_type, entity_id, actor, action, summary, changes(JSONField, default=list), note, created_at)`（`ordering=["-created_at","-id"]`）
  - 删除行为：业务外键 `PROTECT`（`Initiative.created_by`、`Goal.created_by`、`Meeting.created_by`、`Task.created_by`、`Task.goal`、`Task.meeting`、`Attachment.uploaded_by`）；`Membership`、`Goal.initiative`、`Meeting.initiative`、`Task.initiative`、`ActivityLog.initiative`、`Attachment.content_type` 用 `CASCADE`；`Task.assignee`、`Meeting.host`、`Meeting.updated_by`、`ActivityLog.actor` 用 `SET_NULL`（`null=True`）
  - `Task.is_overdue`、`Task.is_upcoming` 属性（逻辑见设计 §7.1；`is_upcoming` 读 `settings.REMINDER_DAYS_BEFORE`，用 `timezone.localdate()`）
  - `Task.Meta.indexes`：`(initiative, status)`、`(initiative, kind)`、`assignee`、`due_date`；`Initiative` 的 `attendees` 即 `Meeting.attendees = M2M(User, blank=True, related_name="attended_meetings")`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_models.py`：

```python
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from initiatives.models import (
    Initiative, Membership, Role, Task, TaskKind, TaskStatus, attachment_upload_to,
)


class ModelTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.user = User.objects.create_user(username="u1", password="x")
        self.init = Initiative.objects.create(name="专项A", created_by=self.admin)

    def test_membership_unique_per_initiative_and_user(self):
        Membership.objects.create(initiative=self.init, user=self.user, role=Role.OWNER)
        with self.assertRaises(Exception):
            Membership.objects.create(initiative=self.init, user=self.user, role=Role.MEMBER)

    def test_task_defaults_and_overdue_flag(self):
        today = timezone.localdate()
        t = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="x", created_by=self.user,
                                due_date=today - timedelta(days=1))
        self.assertEqual(t.status, TaskStatus.NOT_STARTED)
        self.assertEqual(t.priority, "medium")
        self.assertEqual(t.progress, 0)
        self.assertTrue(t.is_overdue)
        t.status = TaskStatus.DONE
        self.assertFalse(t.is_overdue)
        t.status = TaskStatus.CANCELLED
        self.assertFalse(t.is_overdue)

    @override_settings(REMINDER_DAYS_BEFORE=3)
    def test_upcoming_window_boundaries(self):
        today = timezone.localdate()
        t = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="x", created_by=self.user, due_date=today)
        self.assertTrue(t.is_upcoming)
        self.assertFalse(t.is_overdue)  # 今天到期不算逾期
        t.due_date = today + timedelta(days=3)
        self.assertTrue(t.is_upcoming)
        t.due_date = today + timedelta(days=4)
        self.assertFalse(t.is_upcoming)
        t.due_date = None
        self.assertFalse(t.is_upcoming)

    def test_attachment_upload_path_is_randomised(self):
        path = attachment_upload_to(None, "C:\\fakepath\\会议材料.pdf")
        self.assertRegex(path, r"^attachments/\d{4}/\d{2}/[0-9a-f]{32}_会议材料\.pdf$")
        self.assertNotEqual(path, attachment_upload_to(None, "会议材料.pdf"))
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_models -v 2`
Expected: FAIL（模型不存在 / ImportError）

- [ ] **Step 3: 实现模型、后台注册并生成迁移**

按 Interfaces 与设计文档 §5 写完 `initiatives/models.py`。`attachment_upload_to`：`attachments/{datetime.now():%Y/%m}/{uuid4().hex}_{get_valid_filename(os.path.basename(filename))}`。`Task.is_overdue`：`due_date` 非空且 `< today` 且 status 不在 `(DONE, CANCELLED)`；`Task.is_upcoming`：`due_date` 非空且 status 不在 `(DONE, CANCELLED)` 且 `today <= due_date <= today + timedelta(days=settings.REMINDER_DAYS_BEFORE)`。`Meeting.attendees = models.ManyToManyField("accounts.User", blank=True, related_name="attended_meetings")`。`initiatives/admin.py` 把 7 个业务模型都用 `admin.site.register` 注册（应急清理）。

Run:
```bash
.venv/Scripts/python.exe manage.py makemigrations initiatives
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe manage.py test initiatives.tests.test_models -v 2
```
Expected: PASS，迁移文件 `initiatives/migrations/0001_initial.py` 已生成

- [ ] **Step 4: 提交**

```bash
git add initiatives/models.py initiatives/admin.py initiatives/migrations/0001_initial.py initiatives/tests/test_models.py
git commit -m "feat: add initiative domain models"
```

---

### Task 3: 权限函数与操作历史服务

**Files:**
- Create: `initiatives/services/__init__.py`、`initiatives/services/permissions.py`、`initiatives/services/history.py`
- Test: `initiatives/tests/test_permissions.py`、`initiatives/tests/test_history.py`

**Interfaces:**
- Consumes: Task 2 的模型与 `Role/TaskStatus`；`accounts.User`
- Produces（`initiatives.services.permissions`）：
  - `is_system_admin(user) -> bool`
  - `get_role(user, initiative) -> str | None`（返回 `Role.OWNER` / `Role.MEMBER` / `None`；匿名返 `None`）
  - `is_owner(user, initiative) -> bool`（系统管理员恒为 True）
  - `can_edit_initiative(user, initiative) -> bool`（`is_owner` 且未归档）
  - `can_toggle_archive(user) -> bool`（`is_system_admin`）
  - `can_edit_task(user, task) -> bool`（`can_edit_initiative(user, task.initiative)`）
  - `can_update_task_progress(user, task) -> bool`（未归档、`task.status != CANCELLED`，且（系统管理员 或 专项 Owner 或 `task.assignee_id == user.id`））
  - `can_upload_attachment(user, target) -> bool`（`target` 可为 Initiative/Meeting/Task；先取所属 `initiative`：Initiative 自己、Meeting→meeting.initiative、Task→task.initiative；若 `can_edit_initiative(user, initiative)` 为真→True；否则仅当 target 是 Task、`target.assignee_id == user.id`、未归档且 `target.status != CANCELLED`→True；其余 False）
  - `can_delete_attachment(user, attachment) -> bool`（附件所属专项未归档；`can_edit_initiative(user, initiative)`→True；否则仅当 target 是 Task、`attachment.uploaded_by_id == user.id` 且 `target.assignee_id == user.id`→True；其余 False）
- Produces（`initiatives.services.history`）：
  - `log_activity(*, initiative, actor, entity, action: str, summary: str, changes: list[dict] | None = None, note: str = "") -> ActivityLog`：`entity_type = entity._meta.model_name`、`entity_id = entity.pk`
  - `human_diff(old: dict, new: dict, labels: dict[str, str]) -> list[dict]`：只遍历 `labels` 中的键（保持 labels 顺序）；值 `None`→`"—"`，其余 `str(v)`；只返回有变化的项 `{"field": labels[k], "old": ..., "new": ...}`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_permissions.py`（要点）：

```python
from django.test import TestCase
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, Task, TaskKind, TaskStatus, Attachment
from initiatives.services.permissions import (
    can_delete_attachment, can_edit_initiative, can_edit_task, can_toggle_archive,
    can_update_task_progress, can_upload_attachment, get_role, is_owner, is_system_admin,
)

class PermissionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.task = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="t",
                                        assignee=self.member, created_by=self.owner)

    def test_roles_and_admin_override(self):
        self.assertEqual(get_role(self.owner, self.init), Role.OWNER)
        self.assertEqual(get_role(self.member, self.init), Role.MEMBER)
        self.assertIsNone(get_role(self.outsider, self.init))
        self.assertTrue(is_owner(self.admin, self.init))
        self.assertFalse(is_owner(self.member, self.init))
        self.assertTrue(is_system_admin(self.admin))
        self.assertFalse(is_system_admin(self.owner))

    def test_archived_blocks_editing_but_admin_can_toggle(self):
        self.init.is_archived = True
        self.init.save()
        self.assertFalse(can_edit_initiative(self.owner, self.init))
        self.assertFalse(can_edit_initiative(self.admin, self.init))
        self.assertTrue(can_toggle_archive(self.admin))
        self.assertFalse(can_toggle_archive(self.owner))

    def test_progress_update_matrix(self):
        self.assertTrue(can_update_task_progress(self.member, self.task))
        self.assertTrue(can_update_task_progress(self.owner, self.task))
        self.assertTrue(can_update_task_progress(self.admin, self.task))
        self.assertFalse(can_update_task_progress(self.outsider, self.task))
        self.task.assignee = None
        self.assertFalse(can_update_task_progress(self.member, self.task))
        self.assertTrue(can_update_task_progress(self.owner, self.task))
        self.task.assignee = self.member
        self.task.status = TaskStatus.CANCELLED
        self.assertFalse(can_update_task_progress(self.member, self.task))
        self.task.status = TaskStatus.IN_PROGRESS
        self.init.is_archived = True
        self.init.save()
        self.assertFalse(can_update_task_progress(self.member, self.task))
        self.assertFalse(can_update_task_progress(self.admin, self.task))

    def test_attachment_permissions(self):
        from django.contrib.contenttypes.models import ContentType
        ct = ContentType.objects.get_for_model(Task)
        att = Attachment.objects.create(content_type=ct, object_id=self.task.pk, file="attachments/a.txt",
                                        original_name="a.txt", size=1, uploaded_by=self.member)
        self.assertTrue(can_upload_attachment(self.member, self.task))
        self.assertTrue(can_upload_attachment(self.owner, self.task))
        self.assertFalse(can_upload_attachment(self.outsider, self.task))
        self.assertFalse(can_upload_attachment(self.member, self.init))
        self.assertTrue(can_delete_attachment(self.member, att))
        self.assertTrue(can_delete_attachment(self.owner, att))
        self.assertFalse(can_delete_attachment(self.outsider, att))
        att.uploaded_by = self.owner
        att.save()
        self.assertFalse(can_delete_attachment(self.member, att))
```

`initiatives/tests/test_history.py`：

```python
from django.test import TestCase
from accounts.models import User
from initiatives.models import Initiative, Task, TaskKind
from initiatives.services.history import human_diff, log_activity

class HistoryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.user)
        self.task = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="t", created_by=self.user)

    def test_log_activity_records_entity_and_payload(self):
        log = log_activity(initiative=self.init, actor=self.user, entity=self.task, action="updated",
                           summary="修改任务", changes=[{"field": "标题", "old": "a", "new": "b"}], note="备注")
        log.refresh_from_db()
        self.assertEqual((log.entity_type, log.entity_id), ("task", self.task.pk))
        self.assertEqual(log.changes, [{"field": "标题", "old": "a", "new": "b"}])
        self.assertEqual(log.note, "备注")

    def test_human_diff_only_labels_changed_keys_in_order(self):
        diff = human_diff({"title": "a", "due": None}, {"title": "b", "due": None, "extra": 1},
                          {"title": "标题", "due": "截止日期", "extra": "多余"})
        self.assertEqual(diff, [{"field": "标题", "old": "a", "new": "b"}])

    def test_human_diff_none_becomes_dash(self):
        self.assertEqual(human_diff({"x": None}, {"x": "1"}, {"x": "X"}), [{"field": "X", "old": "—", "new": "1"}])
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_permissions initiatives.tests.test_history -v 2`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `permissions.py` 与 `history.py`**

按 Interfaces 实现。`_initiative_of(target)` 私有辅助：`isinstance(target, Initiative)` → target；`hasattr(target, "meeting")` → `target.initiative`（Task）；`Meeting` → `target.initiative`。`get_role` 用 `initiative.memberships.filter(user_id=user.id).values_list("role", flat=True).first()`，匿名直接返回 `None`。`log_activity` 用 `ActivityLog.objects.create(...)`，`changes=changes or []`。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_permissions initiatives.tests.test_history -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/__init__.py initiatives/services/permissions.py initiatives/services/history.py initiatives/tests/test_permissions.py initiatives/tests/test_history.py
git commit -m "feat: add permission helpers and activity history service"
```

---

### Task 4: 专项与成员服务

**Files:**
- Create: `initiatives/services/members.py`、`initiatives/services/initiatives.py`
- Test: `initiatives/tests/test_initiatives_service.py`、`initiatives/tests/test_members_service.py`

**Interfaces:**
- Consumes: Task 2 模型；Task 3 的 `permissions`、`log_activity`、`human_diff`
- Produces（`initiatives.services.members`）：
  - `ensure_member(*, initiative, user) -> Membership`：已有 Membership（任意角色）直接返回且不改角色；否则建 `role=MEMBER`；不写日志
  - `add_member(*, initiative, actor, user) -> Membership`：要求 `can_edit_initiative(actor, initiative)` 否则 `PermissionDenied`；已是成员抛 `ValidationError("该用户已是专项成员")`；创建后 `log_activity(action="member_added", summary=f"添加成员 {user.label}")`
  - `remove_member(*, initiative, actor, user) -> None`：要求 `can_edit_initiative` 否则 `PermissionDenied`；目标是 OWNER 抛 `ValidationError("不能移除 Owner")`；删除后 `log_activity(action="member_removed", summary=f"移除成员 {user.label}")`
- Produces（`initiatives.services.initiatives`）：
  - `create_initiative(*, actor, name: str, background: str = "", start_date=None, end_date=None, owner_ids: list[int]) -> Initiative`：仅系统管理员否则 `PermissionDenied`；`owner_ids` 为空或用户不存在抛 `ValidationError`；建 Initiative + 每个 owner 的 Membership(OWNER)；`log_activity(initiative=init, actor=actor, entity=init, action="created", summary=f"创建专项「{name}」")`
  - `update_initiative(*, initiative, actor, name, background, start_date, end_date) -> Initiative`：要求 `can_edit_initiative` 否则 `PermissionDenied`；用 `human_diff`（labels：`name:名称, background:背景, start_date:开始日期, end_date:结束日期`）写 `action="updated"` 日志；无变化不写日志
  - `update_owners(*, initiative, actor, owner_ids: list[int]) -> None`：仅系统管理员否则 `PermissionDenied`；已归档抛 `PermissionDenied`；`owner_ids` 为空或用户不存在抛 `ValidationError`；新增的 owner：无 Membership 则建 OWNER，已有则升为 OWNER；被移除的原 OWNER 降级为 MEMBER（保留成员身份，不删 Membership）；写 `action="owner_changed"` 日志（无变化不写）
  - `set_archived(*, initiative, actor, archived: bool) -> Initiative`：仅 `can_toggle_archive(actor)` 否则 `PermissionDenied`；值未变直接返回；保存后写 `action="archived"` 或 `"unarchived"` 日志

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_initiatives_service.py`（要点）：

```python
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role
from initiatives.services.initiatives import create_initiative, set_archived, update_initiative, update_owners

class InitiativeServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.owner2 = User.objects.create_user(username="owner2", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="降本专项", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def test_admin_create_sets_owners_and_logs(self):
        self.assertEqual(self.init.created_by, self.admin)
        self.assertEqual(list(Membership.objects.filter(initiative=self.init, role=Role.OWNER)
                              .values_list("user_id", flat=True)), [self.owner.pk])
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="created").exists())

    def test_create_requires_admin_and_at_least_one_owner(self):
        with self.assertRaises(PermissionDenied):
            create_initiative(actor=self.owner, name="x", owner_ids=[self.owner.pk])
        with self.assertRaises(ValidationError):
            create_initiative(actor=self.admin, name="x", owner_ids=[])

    def test_owner_updates_info_and_changes_are_logged(self):
        update_initiative(initiative=self.init, actor=self.owner, name="降本增效", background="新背景",
                          start_date=None, end_date=None)
        self.init.refresh_from_db()
        self.assertEqual(self.init.name, "降本增效")
        log = ActivityLog.objects.filter(initiative=self.init, action="updated").latest("id")
        self.assertIn("名称", [c["field"] for c in log.changes])

    def test_member_and_archived_cannot_update(self):
        with self.assertRaises(PermissionDenied):
            update_initiative(initiative=self.init, actor=self.member, name="x", background="", start_date=None, end_date=None)
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        with self.assertRaises(PermissionDenied):
            update_initiative(initiative=self.init, actor=self.owner, name="y", background="",
                              start_date=None, end_date=None)

    def test_update_owners_promotes_demotes_and_logs(self):
        update_owners(initiative=self.init, actor=self.admin, owner_ids=[self.owner.pk, self.member.pk])
        self.assertEqual(Membership.objects.get(initiative=self.init, user=self.member).role, Role.OWNER)
        update_owners(initiative=self.init, actor=self.admin, owner_ids=[self.owner.pk, self.owner2.pk])
        self.assertEqual(Membership.objects.get(initiative=self.init, user=self.member).role, Role.MEMBER)
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.owner2, role=Role.OWNER).exists())
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="owner_changed").exists())
        with self.assertRaises(PermissionDenied):
            update_owners(initiative=self.init, actor=self.owner, owner_ids=[self.owner.pk])
        with self.assertRaises(ValidationError):
            update_owners(initiative=self.init, actor=self.admin, owner_ids=[])

    def test_archive_only_by_admin_and_unarchive_restores(self):
        with self.assertRaises(PermissionDenied):
            set_archived(initiative=self.init, actor=self.owner, archived=True)
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.init.refresh_from_db()
        self.assertTrue(self.init.is_archived)
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="archived").exists())
        with self.assertRaises(PermissionDenied):
            update_owners(initiative=self.init, actor=self.admin, owner_ids=[self.owner2.pk])
        set_archived(initiative=self.init, actor=self.admin, archived=False)
        self.init.refresh_from_db()
        self.assertFalse(self.init.is_archived)
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="unarchived").exists())
```

注：规则统一为——被移除的 Owner 降级为 MEMBER（保留成员身份，不删 Membership），与上面 Interfaces 一致。

`initiatives/tests/test_members_service.py`（要点）：

```python
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role
from initiatives.services.members import add_member, ensure_member, remove_member

class MemberServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.newbie = User.objects.create_user(username="newbie", password="x", display_name="新人")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def test_owner_adds_and_removes_member_with_logs(self):
        m = add_member(initiative=self.init, actor=self.owner, user=self.newbie)
        self.assertEqual(m.role, Role.MEMBER)
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="member_added").exists())
        with self.assertRaises(ValidationError):
            add_member(initiative=self.init, actor=self.owner, user=self.newbie)
        remove_member(initiative=self.init, actor=self.owner, user=self.newbie)
        self.assertFalse(Membership.objects.filter(initiative=self.init, user=self.newbie).exists())
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="member_removed").exists())

    def test_member_cannot_manage_and_owner_cannot_be_removed(self):
        with self.assertRaises(PermissionDenied):
            add_member(initiative=self.init, actor=self.member, user=self.newbie)
        with self.assertRaises(PermissionDenied):
            remove_member(initiative=self.init, actor=self.member, user=self.newbie)
        with self.assertRaises(ValidationError):
            remove_member(initiative=self.init, actor=self.owner, user=self.owner)

    def test_ensure_member_is_idempotent_and_silent(self):
        before = ActivityLog.objects.count()
        m1 = ensure_member(initiative=self.init, user=self.owner)
        self.assertEqual(m1.role, Role.OWNER)
        m2 = ensure_member(initiative=self.init, user=self.newbie)
        m3 = ensure_member(initiative=self.init, user=self.newbie)
        self.assertEqual(m2.pk, m3.pk)
        self.assertEqual(ActivityLog.objects.count(), before)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_initiatives_service initiatives.tests.test_members_service -v 2`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `members.py` 与 `initiatives.py`**

按 Interfaces 实现；`update_owners` 中被移除 Owner 统一降级为 `Role.MEMBER`（见测试注释）。把常改的字段用 snapshot dict + `human_diff` 记录。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_initiatives_service initiatives.tests.test_members_service -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/members.py initiatives/services/initiatives.py initiatives/tests/test_initiatives_service.py initiatives/tests/test_members_service.py
git commit -m "feat: add initiative lifecycle and membership services"
```

---

### Task 5: 进度计算与统计

**Files:**
- Create: `initiatives/services/progress.py`
- Test: `initiatives/tests/test_progress.py`

**Interfaces:**
- Consumes: Task 2 模型（`Task.kind/status/progress`，`Goal.tasks` 反向名，`Initiative.goals/tasks`）
- Produces（`initiatives.services.progress`）：
  - `goal_progress(goal) -> int | None`：该目标下 `kind=SUBGOAL` 且 status ≠ CANCELLED 的任务 progress 平均值，四舍五入（`int(avg + 0.5)`）；无子目标返回 `None`
  - `initiative_progress(initiative) -> int | None`：所有 `goal_progress` 非空的值的平均值四舍五入；全空返回 `None`
  - `task_stats(initiative) -> dict[str, int]`：键固定为 `not_started, in_progress, done, cancelled, overdue, upcoming, total`（`total` 为全部任务数，含 cancelled）

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_progress.py`：

```python
from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from accounts.models import User
from initiatives.models import Goal, Initiative, Task, TaskKind, TaskStatus
from initiatives.services.progress import goal_progress, initiative_progress, task_stats

class ProgressTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.user)
        self.goal = Goal.objects.create(initiative=self.init, title="G1", created_by=self.user)

    def _task(self, **kw):
        defaults = dict(initiative=self.init, kind=TaskKind.SUBGOAL, goal=self.goal, title="t", created_by=self.user)
        defaults.update(kw)
        return Task.objects.create(**defaults)

    def test_goal_progress_rounds_half_up_and_ignores_cancelled_and_other_kinds(self):
        self._task(progress=50, status=TaskStatus.IN_PROGRESS)
        self._task(progress=51, status=TaskStatus.IN_PROGRESS)
        self._task(progress=0, status=TaskStatus.CANCELLED)
        self._task(kind=TaskKind.OTHER, progress=100, status=TaskStatus.DONE)
        self.assertEqual(goal_progress(self.goal), 51)  # 50.5 -> 51

    def test_empty_goal_returns_none(self):
        self.assertIsNone(goal_progress(self.goal))

    def test_initiative_progress_averages_goals_and_skips_empty(self):
        g2 = Goal.objects.create(initiative=self.init, title="G2", created_by=self.user)
        g3 = Goal.objects.create(initiative=self.init, title="G3", created_by=self.user)
        self._task(goal=self.goal, progress=100, status=TaskStatus.DONE)
        self._task(goal=g3, progress=0, status=TaskStatus.NOT_STARTED)
        # g2 没有子目标，被跳过 → (100 + 0) / 2 = 50
        self.assertEqual(initiative_progress(self.init), 50)
        self.assertIsNone(initiative_progress(Initiative.objects.create(name="empty", created_by=self.user)))

    @override_settings(REMINDER_DAYS_BEFORE=3)
    def test_task_stats_keys_and_counts(self):
        today = timezone.localdate()
        self._task(status=TaskStatus.NOT_STARTED)
        self._task(status=TaskStatus.IN_PROGRESS, due_date=today - timedelta(days=1))
        self._task(status=TaskStatus.IN_PROGRESS, due_date=today + timedelta(days=1))
        self._task(status=TaskStatus.DONE, progress=100, due_date=today - timedelta(days=5))
        self._task(status=TaskStatus.CANCELLED, due_date=today - timedelta(days=5))
        stats = task_stats(self.init)
        self.assertEqual(stats, {"not_started": 1, "in_progress": 2, "done": 1, "cancelled": 1,
                                 "overdue": 1, "upcoming": 1, "total": 5})
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_progress -v 2`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `progress.py`**

用 ORM `Avg("progress")` 聚合实现平均值（不依赖 `Task.is_upcoming` 属性做过滤）；`task_stats` 用 `initiative.tasks.values("status").annotate(c=Count("id"))` 统计状态计数，overdue/upcoming 用 `sum(1 for t in initiative.tasks.all() if t.is_overdue)` 与 `t.is_upcoming`。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_progress -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/progress.py initiatives/tests/test_progress.py
git commit -m "feat: add goal and initiative progress calculation"
```

---

### Task 6: 分配邮件与任务创建/编辑服务

**Files:**
- Create: `initiatives/services/notifications.py`（本任务只含 `send_assignment_email`）
- Create: `initiatives/services/tasks.py`（本任务含 `create_task`、`update_task`）
- Test: `initiatives/tests/test_notifications.py`、`initiatives/tests/test_tasks_service.py`

**Interfaces:**
- Consumes: Task 2 模型；Task 3 `permissions.can_edit_task` / `human_diff` / `log_activity`；Task 4 `members.ensure_member`
- Produces（`initiatives.services.notifications`）：
  - `send_assignment_email(task) -> bool`：`not settings.EMAIL_ENABLED` → 返回 False；`task.assignee` 为空或无 email → 返回 False；否则 `send_mail`（subject `f"【专项任务】{task.title} 已分配给你"`，body 含专项名、任务标题、截止日期或"未设置"、链接 `f"{settings.SITE_URL.rstrip('/')}/tasks/{task.pk}/"`），成功返回 True；任何异常 catch 后 log 并返回 False
- Produces（`initiatives.services.tasks`）：
  - `create_task(*, initiative, actor, kind, title, description="", goal=None, meeting=None, assignee=None, priority=Priority.MEDIUM, due_date=None) -> Task`
  - `update_task(*, task, actor, **fields) -> Task`；`fields` 允许键：`title, description, goal, assignee, priority, due_date, status, progress`；未知键抛 `TypeError`
  - 规则：见下方 Step 3

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_notifications.py`：

```python
from datetime import date
from django.core import mail
from django.test import TestCase, override_settings
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, TaskKind
from initiatives.services.tasks import create_task


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   SITE_URL="http://sm.internal:8000")
class AssignmentEmailTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.assignee = User.objects.create_user(username="zhang", password="x", display_name="张三",
                                                 email="zhang@example.com")
        self.init = Initiative.objects.create(name="专项A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)

    def test_assignment_email_content_and_auto_membership(self):
        task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="整理清单",
                           assignee=self.assignee, due_date=date(2026, 12, 31))
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["zhang@example.com"])
        self.assertIn("专项A", msg.body)
        self.assertIn("整理清单", msg.body)
        self.assertIn(f"http://sm.internal:8000/tasks/{task.pk}/", msg.body)
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.assignee, role=Role.MEMBER).exists())

    def test_no_email_when_disabled_or_unassigned(self):
        with override_settings(EMAIL_ENABLED=False):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="a", assignee=self.assignee)
        create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="b")
        self.assertEqual(len(mail.outbox), 0)
```

`initiatives/tests/test_tasks_service.py`（要点）：

```python
from datetime import date
from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from accounts.models import User
from initiatives.models import (ActivityLog, Goal, Initiative, Meeting, Membership, Role, Task, TaskKind, TaskStatus)
from initiatives.services.tasks import create_task, update_task


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class TaskServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x", email="m@example.com")
        self.other = User.objects.create_user(username="other", password="x", email="o@example.com")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.goal = Goal.objects.create(initiative=self.init, title="G", created_by=self.owner)
        self.meeting = Meeting.objects.create(initiative=self.init, title="M", conclusions="c",
                                              held_at=timezone.now(), created_by=self.owner)
        mail.outbox.clear()

    def test_subgoal_requires_goal_of_same_initiative(self):
        other_init = Initiative.objects.create(name="B", created_by=self.admin)
        other_goal = Goal.objects.create(initiative=other_init, title="g", created_by=self.admin)
        with self.assertRaises(ValidationError):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.SUBGOAL, title="s")
        with self.assertRaises(ValidationError):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.SUBGOAL, title="s", goal=other_goal)

    def test_leftover_requires_meeting_of_same_initiative_and_other_forbids_meeting(self):
        with self.assertRaises(ValidationError):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.LEFTOVER, title="l")
        with self.assertRaises(ValidationError):
            create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="o", meeting=self.meeting)
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.LEFTOVER, title="l", meeting=self.meeting)
        self.assertEqual((t.kind, t.meeting_id), (TaskKind.LEFTOVER, self.meeting.pk))

    def test_member_cannot_create_task(self):
        with self.assertRaises(PermissionDenied):
            create_task(initiative=self.init, actor=self.member, kind=TaskKind.OTHER, title="x")

    def test_done_forces_100_sets_completed_at_and_reopen_clears_it(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x")
        update_task(task=t, actor=self.owner, status=TaskStatus.DONE, progress=40)
        t.refresh_from_db()
        self.assertEqual(t.progress, 100)
        self.assertIsNotNone(t.completed_at)
        log = ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).latest("id")
        self.assertEqual(log.action, "updated")
        self.assertIn("进度", [c["field"] for c in log.changes])
        update_task(task=t, actor=self.owner, status=TaskStatus.IN_PROGRESS, progress=30)
        t.refresh_from_db()
        self.assertIsNone(t.completed_at)
        self.assertEqual(t.progress, 30)

    def test_reassign_adds_new_assignee_as_member_and_sends_email(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x", assignee=self.member)
        mail.outbox.clear()
        update_task(task=t, actor=self.owner, assignee=self.other)
        t.refresh_from_db()
        self.assertEqual(t.assignee_id, self.other.pk)
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.other, role=Role.MEMBER).exists())
        self.assertEqual([m.to for m in mail.outbox], [["o@example.com"]])
        self.assertEqual(ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).latest("id").action, "assigned")

    def test_cancel_via_update_logs_cancelled_action(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x")
        update_task(task=t, actor=self.owner, status=TaskStatus.CANCELLED)
        self.assertEqual(ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).latest("id").action, "cancelled")

    def test_no_changes_no_log_and_assignee_cannot_full_edit(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x", assignee=self.member)
        before = ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).count()
        update_task(task=t, actor=self.owner, title="x")
        self.assertEqual(ActivityLog.objects.filter(entity_type="task", entity_id=t.pk).count(), before)
        with self.assertRaises(PermissionDenied):
            update_task(task=t, actor=self.member, title="改标题")

    def test_unknown_field_and_invalid_progress_rejected(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x")
        with self.assertRaises(TypeError):
            update_task(task=t, actor=self.owner, kind=TaskKind.SUBGOAL)
        with self.assertRaises(ValidationError):
            update_task(task=t, actor=self.owner, progress=101)

    def test_archived_initiative_blocks_owner_update(self):
        t = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="x")
        self.init.is_archived = True
        self.init.save()
        with self.assertRaises(PermissionDenied):
            update_task(task=t, actor=self.owner, title="y")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_notifications initiatives.tests.test_tasks_service -v 2`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `notifications.send_assignment_email` 与 `tasks.py`**

`create_task` 校验顺序：权限（`can_edit_initiative(actor, initiative)` else `PermissionDenied`）→ kind 合法、title 去空白非空 → 按 kind 校验 `goal`/`meeting`（规则见测试与设计 §5.5）→ goal 若给出必须 `goal.initiative_id == initiative.id` → 创建 `Task(status=NOT_STARTED, progress=0, ...)` → 写 `log_activity(initiative=initiative, actor=actor, entity=task, action="created", summary=f"创建{task.get_kind_display()}「{title}」")` → 若 assignee：`ensure_member(initiative=initiative, user=assignee)` 然后 `send_assignment_email(task)`。

`update_task` 规则：`can_edit_task(actor, task)` else `PermissionDenied`；未知键 `TypeError`；新值先全部校验（progress 0–100 整数；goal 按 kind 校验归属，subgoal 不可置空；status/priority 必须合法选项）再写库；记录旧值快照→应用新值→生成 `human_diff`（labels：`title:标题, description:描述, goal:所属目标, assignee:负责人, priority:优先级, due_date:截止日期, status:状态, progress:进度`；FK 显示为 `goal.title` / `assignee.label` / `status` 的 `get_status_display()` / `priority` 的 `get_priority_display()` / `progress` 存为 `f"{p}%"`）；`status == DONE` 时 `progress=100` 且 `completed_at = completed_at or timezone.now()`，离开 DONE 清 `completed_at=None`；没有任何变化则不保存不写日志直接返回；`assignee` 变化且新 assignee 非空时 `ensure_member` 并在保存后发分配邮件；写日志 action：assignee 变化→`"assigned"`，否则 `status` 变为 CANCELLED→`"cancelled"`，否则 `"updated"`。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_notifications initiatives.tests.test_tasks_service -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/notifications.py initiatives/services/tasks.py initiatives/tests/test_notifications.py initiatives/tests/test_tasks_service.py
git commit -m "feat: add task create/update services with assignment emails"
```

---

### Task 7: 任务进展更新服务

**Files:**
- Modify: `initiatives/services/tasks.py`（追加 `update_task_progress`）
- Test: `initiatives/tests/test_task_progress_service.py`

**Interfaces:**
- Consumes: `permissions.can_update_task_progress`、`history.human_diff/log_activity`
- Produces：`update_task_progress(*, task, actor, status, progress, note="") -> Task`
  - 权限 `can_update_task_progress(actor, task)` 否则 `PermissionDenied`（已取消、已归档、非负责人且非 Owner/管理员都返回 False）
  - `progress` 必须 0–100 整数否则 `ValidationError`；`status` 必须为 `TaskStatus` 合法值否则 `ValidationError`
  - `status == DONE` → `progress=100` 并设置 `completed_at`；离开 DONE 清空 `completed_at`
  - 写日志 `action="progress_updated"`、`note=note`、`changes` 含状态/进度变化（labels：`status:状态, progress:进度`，进度显示为 `f"{n}%"`）

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_task_progress_service.py`（要点）：

```python
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role, TaskKind, TaskStatus
from initiatives.services.tasks import create_task, update_task, update_task_progress


class UpdateProgressTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        Membership.objects.create(initiative=self.init, user=self.outsider, role=Role.MEMBER)
        self.task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="t",
                                assignee=self.member)

    def test_assignee_updates_own_task_and_note_is_logged(self):
        update_task_progress(task=self.task, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=60, note="完成初稿")
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.IN_PROGRESS, 60))
        log = ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk).latest("id")
        self.assertEqual((log.action, log.note), ("progress_updated", "完成初稿"))
        self.assertEqual({c["field"] for c in log.changes}, {"状态", "进度"})

    def test_owner_and_admin_can_update_any_task(self):
        update_task_progress(task=self.task, actor=self.owner, status=TaskStatus.IN_PROGRESS, progress=10)
        update_task_progress(task=self.task, actor=self.admin, status=TaskStatus.IN_PROGRESS, progress=20)
        self.task.refresh_from_db()
        self.assertEqual(self.task.progress, 20)

    def test_other_member_cannot_update(self):
        with self.assertRaises(PermissionDenied):
            update_task_progress(task=self.task, actor=self.outsider, status=TaskStatus.IN_PROGRESS, progress=10)

    def test_cancelled_and_archived_tasks_rejected(self):
        update_task(task=self.task, actor=self.owner, status=TaskStatus.CANCELLED)
        with self.assertRaises(PermissionDenied):
            update_task_progress(task=self.task, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=10)
        self.task.status = TaskStatus.IN_PROGRESS
        self.task.save()
        self.init.is_archived = True
        self.init.save()
        with self.assertRaises(PermissionDenied):
            update_task_progress(task=self.task, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=10)

    def test_done_forces_100_and_out_of_range_progress_rejected(self):
        update_task_progress(task=self.task, actor=self.member, status=TaskStatus.DONE, progress=55)
        self.task.refresh_from_db()
        self.assertEqual(self.task.progress, 100)
        self.assertIsNotNone(self.task.completed_at)
        with self.assertRaises(ValidationError):
            update_task_progress(task=self.task, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=101)
        with self.assertRaises(ValidationError):
            update_task_progress(task=self.task, actor=self.member, status="bogus", progress=10)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_task_progress_service -v 2`
Expected: FAIL（`update_task_progress` 不存在）

- [ ] **Step 3: 实现 `update_task_progress`**

按 Interfaces 实现；保存时更新 `progress`、`status`、`completed_at`、`updated_at`；无实际变化也写一条 `progress_updated` 日志（note 保留）。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_task_progress_service -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/tasks.py initiatives/tests/test_task_progress_service.py
git commit -m "feat: add task progress update service for assignees"
```

---

### Task 8: 会议纪要与遗留事项服务 + 遗留事项解析

**Files:**
- Create: `initiatives/services/meetings.py`
- Create: `initiatives/forms.py`（本任务只含 `parse_leftover_rows`）
- Test: `initiatives/tests/test_meetings_service.py`、`initiatives/tests/test_forms.py`

**Interfaces:**
- Consumes: `tasks.create_task`、`tasks.update_task`、`history`、`permissions.can_edit_initiative`
- Produces（`initiatives.services.meetings`）：
  - `save_meeting(*, actor, initiative, meeting: Meeting | None = None, fields: dict, leftovers: list[dict] | None = None) -> Meeting`
  - `fields` 键：`title, held_at, location="", host=None, attendees=(), other_attendees="", content="", conclusions`（`attendees` 为 User 可迭代对象）
  - 清理事项行 dict 键：`id`（int|None）、`title`、`description`、`assignee_id`（int|None）、`due_date`（date|None）
- Produces（`initiatives.forms`）：
  - `parse_leftover_rows(data) -> list[dict]`：`data` 是 `QueryDict`；读取并行列表键 `leftover_id`、`leftover_title`、`leftover_description`、`leftover_assignee`、`leftover_due_date`（用 `data.getlist`）；按最长列表等长遍历；整行全空则跳过；`title` 去空白后为空（包括带 id 的已有行）抛 `forms.ValidationError("遗留事项标题不能为空")`；`id` 空→None，否则 `int()` 失败抛 `ValidationError`；`assignee` 空→None，否则 `int()`；`due_date` 空→None，否则 `date.fromisoformat`，失败抛 `ValidationError("遗留事项截止日期格式无效")`；返回 dict 行列表

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_forms.py`：

```python
from datetime import date
from django.core.exceptions import ValidationError
from django.http import QueryDict
from django.test import TestCase
from initiatives.forms import parse_leftover_rows


class ParseLeftoverRowsTests(TestCase):
    def _q(self, **lists):
        q = QueryDict(mutable=True)
        for k, v in lists.items():
            q.setlist(k, v)
        return q

    def test_blank_rows_skipped_and_values_parsed(self):
        data = self._q(leftover_id=["", ""], leftover_title=["", "补充方案"], leftover_description=["", "d"],
                       leftover_assignee=["", "3"], leftover_due_date=["", "2027-01-10"])
        self.assertEqual(parse_leftover_rows(data), [
            {"id": None, "title": "补充方案", "description": "d", "assignee_id": 3, "due_date": date(2027, 1, 10)}])

    def test_existing_row_keeps_id_and_blank_title_raises(self):
        ok = self._q(leftover_id=["5"], leftover_title=["改标题"], leftover_description=[""], leftover_assignee=[""], leftover_due_date=[""])
        self.assertEqual(parse_leftover_rows(ok), [
            {"id": 5, "title": "改标题", "description": "", "assignee_id": None, "due_date": None}])
        bad = self._q(leftover_id=["5"], leftover_title=[""], leftover_description=[""], leftover_assignee=[""], leftover_due_date=[""])
        with self.assertRaises(ValidationError):
            parse_leftover_rows(bad)

    def test_bad_date_raises(self):
        data = self._q(leftover_id=[""], leftover_title=["x"], leftover_description=[""], leftover_assignee=[""], leftover_due_date=["not-a-date"])
        with self.assertRaises(ValidationError):
            parse_leftover_rows(data)
```

`initiatives/tests/test_meetings_service.py`（要点）：

```python
from datetime import date, datetime
from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role, TaskKind, TaskStatus
from initiatives.services.meetings import save_meeting
from initiatives.services.tasks import create_task, update_task, update_task_progress


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class SaveMeetingTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x", email="m@example.com")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        mail.outbox.clear()

    def _fields(self, **over):
        base = {"title": "启动会", "held_at": timezone.make_aware(datetime(2026, 12, 1, 9, 30)),
                "location": "3楼会议室", "host": self.owner, "attendees": [self.owner, self.member],
                "other_attendees": "外部顾问", "content": "纪要正文", "conclusions": "结论：按期推进"}
        base.update(over)
        return base

    def _row(self, **over):
        row = {"id": None, "title": "补充方案", "description": "", "assignee_id": self.member.pk, "due_date": date(2027, 1, 10)}
        row.update(over)
        return row

    def test_create_meeting_with_leftovers_creates_tasks_and_emails_assignee(self):
        m = save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(), leftovers=[self._row()])
        self.assertEqual(m.attendees.count(), 2)
        t = m.leftover_tasks.get()
        self.assertEqual((t.kind, t.assignee_id, t.due_date, t.initiative_id),
                         (TaskKind.LEFTOVER, self.member.pk, date(2027, 1, 10), self.init.pk))
        self.assertEqual([x.to for x in mail.outbox], [["m@example.com"]])
        self.assertTrue(ActivityLog.objects.filter(entity_type="meeting", entity_id=m.pk, action="meeting_created").exists())

    def test_edit_updates_leftover_without_resetting_status_progress_and_adds_new(self):
        m = save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(), leftovers=[self._row()])
        t = m.leftover_tasks.get()
        update_task_progress(task=t, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=50)
        mail.outbox.clear()
        save_meeting(actor=self.owner, initiative=self.init, meeting=m,
                     fields=self._fields(conclusions="结论2"),
                     leftovers=[self._row(id=t.pk, title="改标题", assignee_id=None, due_date=None),
                                self._row(title="新增项")])
        t.refresh_from_db()
        self.assertEqual((t.title, t.progress, t.status, t.assignee_id), ("改标题", 50, TaskStatus.IN_PROGRESS, None))
        self.assertEqual(m.leftover_tasks.count(), 2)
        self.assertEqual(len(mail.outbox), 1)  # 只有新增项分配给 member 发信，改派为 None 不发
        log = ActivityLog.objects.filter(entity_type="meeting", entity_id=m.pk).latest("id")
        self.assertEqual(log.action, "meeting_updated")

    def test_foreign_leftover_id_rejected_atomically(self):
        other_init = Initiative.objects.create(name="B", created_by=self.admin)
        Membership.objects.create(initiative=other_init, user=self.owner, role=Role.OWNER)
        m2 = save_meeting(actor=self.owner, initiative=other_init, fields=self._fields(), leftovers=[self._row()])
        foreign = m2.leftover_tasks.get()
        with self.assertRaises(ValidationError):
            save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(),
                         leftovers=[self._row(), self._row(id=foreign.pk, title="偷改")])
        self.assertFalse(self.init.tasks.exists())  # 第一行新任务也不能被创建
        foreign.refresh_from_db()
        self.assertNotEqual(foreign.title, "偷改")

    def test_member_cannot_save_and_blank_conclusions_rejected(self):
        with self.assertRaises(PermissionDenied):
            save_meeting(actor=self.member, initiative=self.init, fields=self._fields())
        with self.assertRaises(ValidationError):
            save_meeting(actor=self.owner, initiative=self.init, fields=self._fields(conclusions="  "))
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_forms initiatives.tests.test_meetings_service -v 2`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `forms.parse_leftover_rows` 与 `meetings.save_meeting`**

`save_meeting` 必须整体包在 `transaction.atomic()` 中：先做全部校验（权限、`meeting.initiative_id == initiative.id`、title/conclusions 非空、所有 `leftovers` 提供 `assignee_id` 的用户存在且 active、现有 `id` 全部属于 `meeting.leftover_tasks` 且 kind=LEFTOVER）→ 再创建/更新 Meeting（含 `attendees.set(...)`）与遗留事项（新建走 `create_task(... kind=LEFTOVER, meeting=meeting ...)`；已有行把新值与该任务当前值比较后，仅把有变化的 `title/description/assignee/due_date` 传给 `update_task` — 不得传 `status/progress`）。Meeting 日志：新建 `action="meeting_created"`；编辑用 `human_diff`（labels：`title:主题, held_at:会议时间, location:地点, host:主持人, attendees:参会人, other_attendees:其他参会人, content:纪要正文, conclusions:会议结论`；参会人格式化为按 `label` 排序后以"、"连接的字符串）；无变化不写日志。编辑时 `updated_by=actor`。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_forms initiatives.tests.test_meetings_service -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/meetings.py initiatives/forms.py initiatives/tests/test_forms.py initiatives/tests/test_meetings_service.py
git commit -m "feat: add meeting minutes service with leftover task handling"
```

---

### Task 9: 附件服务

**Files:**
- Create: `initiatives/services/attachments.py`
- Test: `initiatives/tests/test_attachments_service.py`

**Interfaces:**
- Consumes: `permissions.can_upload_attachment` / `can_delete_attachment`、`history.log_activity`、Task 2 `Attachment`、`attachment_upload_to`
- Produces（`initiatives.services.attachments`）：
  - `TARGET_MODELS = {"initiative": Initiative, "meeting": Meeting, "task": Task}`
  - `resolve_target(target_type: str, object_id: int) -> Initiative | Meeting | Task | None`：未知类型或对象不存在返回 None
  - `add_attachment(*, actor, target, uploaded_file) -> Attachment`：权限不足 `PermissionDenied`；`size <= 0` 或 `size > settings.ATTACHMENT_MAX_MB * 1024 * 1024` 抛 `ValidationError(f"附件不能超过 {settings.ATTACHMENT_MAX_MB} MB")`（空文件提示"附件为空"）；`original_name=os.path.basename(uploaded_file.name)`、`mime_type=getattr(uploaded_file, "content_type", "") or ""`；`GenericForeignKey` 指向 target；写 `log_activity(initiative=所属专项, actor=actor, entity=target, action="attachment_added", summary=f"上传附件「{original_name}」")`
  - `delete_attachment(*, actor, attachment) -> None`：`can_delete_attachment(actor, attachment)` 否则 `PermissionDenied`；先 `log_activity(..., entity=attachment.target, action="attachment_removed", summary=f"移除附件「{attachment.original_name}」")`，再 `attachment.file.delete(save=False)`、删行

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_attachments_service.py`（要点）：

```python
import os
import shutil
import tempfile

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from accounts.models import User
from initiatives.models import ActivityLog, Attachment, Initiative, Membership, Role, TaskKind
from initiatives.services.attachments import add_attachment, delete_attachment, resolve_target
from initiatives.services.tasks import create_task


class AttachmentServiceTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.override = override_settings(MEDIA_ROOT=self.tmp, ATTACHMENT_MAX_MB=1)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.member2 = User.objects.create_user(username="member2", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        Membership.objects.create(initiative=self.init, user=self.member2, role=Role.MEMBER)
        self.task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="t", assignee=self.member)

    def _file(self, name="会议材料.txt", content=b"hello"):
        return SimpleUploadedFile(name, content, content_type="text/plain")

    def test_owner_uploads_and_deletes_and_file_removed(self):
        att = add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
        self.assertEqual((att.original_name, att.size, att.mime_type), ("会议材料.txt", 5, "text/plain"))
        self.assertTrue(att.file.name.startswith("attachments/"))
        self.assertTrue(ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk, action="attachment_added").exists())
        path = att.file.path
        delete_attachment(actor=self.owner, attachment=att)
        self.assertFalse(os.path.exists(path))
        self.assertFalse(Attachment.objects.filter(pk=att.pk).exists())
        self.assertTrue(ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk, action="attachment_removed").exists())

    def test_member_uploads_only_to_own_task(self):
        add_attachment(actor=self.member, target=self.task, uploaded_file=self._file())
        with self.assertRaises(PermissionDenied):
            add_attachment(actor=self.member2, target=self.task, uploaded_file=self._file())
        with self.assertRaises(PermissionDenied):
            add_attachment(actor=self.member, target=self.init, uploaded_file=self._file())

    def test_member_deletes_only_own_upload_on_own_task(self):
        by_owner = add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
        by_member = add_attachment(actor=self.member, target=self.task, uploaded_file=self._file())
        with self.assertRaises(PermissionDenied):
            delete_attachment(actor=self.member, attachment=by_owner)
        delete_attachment(actor=self.member, attachment=by_member)

    def test_size_limit_and_empty_file(self):
        with self.assertRaises(ValidationError):
            add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file(content=b"x" * (1024 * 1024 + 1)))
        with self.assertRaises(ValidationError):
            add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file(content=b""))

    def test_archived_blocks_upload_and_resolve_target(self):
        self.assertEqual(resolve_target("task", self.task.pk), self.task)
        self.assertIsNone(resolve_target("task", 999999))
        self.assertIsNone(resolve_target("bogus", 1))
        self.init.is_archived = True
        self.init.save()
        with self.assertRaises(PermissionDenied):
            add_attachment(actor=self.owner, target=self.task, uploaded_file=self._file())
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_attachments_service -v 2`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `attachments.py`**

按 Interfaces 实现。所属专项辅助：`initiative = target if isinstance(target, Initiative) else target.initiative`；`ContentType.objects.get_for_model(target)`。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_attachments_service -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/attachments.py initiatives/tests/test_attachments_service.py
git commit -m "feat: add attachment upload and delete services"
```

---

### Task 10: 每日提醒（send_reminders 与管理命令）

**Files:**
- Modify: `initiatives/services/notifications.py`（追加 `send_reminders`）
- Create: `initiatives/management/__init__.py`、`initiatives/management/commands/__init__.py`、`initiatives/management/commands/send_reminders.py`
- Test: `initiatives/tests/test_reminders.py`

**Interfaces:**
- Consumes: `Task`、`Membership`、`Role`、`settings.EMAIL_ENABLED/REMINDER_DAYS_BEFORE/SITE_URL`
- Produces：
  - `send_reminders(today=None) -> int`：`EMAIL_ENABLED` 为 False 时 log 并返回 0
    - 候选任务：`initiative__is_archived=False`、`due_date` 非空、`due_date <= today + timedelta(days=settings.REMINDER_DAYS_BEFORE)`、status 不在 `(DONE, CANCELLED)`
    - 每任务：`due_date < today` 为"已逾期"，否则"即将到期"（到期日=今天算临期）
    - 收件人：有 assignee → 仅 assignee；无 assignee → 该专项所有 `Membership(role=OWNER)` 用户；无 email 的收件人跳过
    - 去重：同一个 `(user.id, task.id)` 一次运行最多一封
    - 邮件主题 `f"【专项任务·已逾期】{task.title}"` 或 `f"【专项任务·即将到期】{task.title}"`；正文含专项名、任务标题、截止日期、链接 `{SITE_URL}/tasks/{task.pk}/`
    - 每封发送异常 catch 记日志继续；返回值 = 成功发送的邮件数
  - 管理命令 `send_reminders`：`EMAIL_ENABLED` 为 False 时 stdout 写 `"EMAIL_ENABLED=false，跳过提醒发送。"`；否则调用 `send_reminders()` 并 stdout 写 `f"已发送 {n} 封提醒邮件。"`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_reminders.py`（要点）：

```python
from datetime import date, timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.notifications import send_reminders
from initiatives.services.tasks import update_task

TODAY = date(2026, 12, 27)


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   REMINDER_DAYS_BEFORE=3, SITE_URL="http://sm.internal:8000")
class ReminderTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="x", email="owner@example.com")
        self.owner2 = User.objects.create_user(username="owner2", password="x", email="owner2@example.com")
        self.assignee = User.objects.create_user(username="dev", password="x", email="dev@example.com")
        self.init = Initiative.objects.create(name="专项A", created_by=self.owner)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.owner2, role=Role.OWNER)
        mail.outbox.clear()

    def _task(self, title, due, assignee=None, status=TaskStatus.IN_PROGRESS):
        return Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title=title, due_date=due,
                                   assignee=assignee, status=status, progress=0, created_by=self.owner)

    def test_assigned_overdue_and_upcoming_go_to_assignee_only(self):
        self._task("已逾期", TODAY - timedelta(days=1), self.assignee)
        self._task("即将到期", TODAY + timedelta(days=3), self.assignee)
        self._task("窗口外", TODAY + timedelta(days=4), self.assignee)
        self.assertEqual(send_reminders(today=TODAY), 2)
        self.assertEqual([m.to for m in mail.outbox], [["dev@example.com"], ["dev@example.com"]])
        subjects = " ".join(m.subject for m in mail.outbox)
        self.assertIn("已逾期", subjects)
        self.assertIn("即将到期", subjects)

    def test_unassigned_upcoming_and_overdue_go_to_all_owners(self):
        self._task("无主临期", TODAY + timedelta(days=1))
        self._task("无主逾期", TODAY - timedelta(days=2))
        self.assertEqual(send_reminders(today=TODAY), 4)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox),
                         sorted(["owner@example.com", "owner2@example.com"] * 2))

    def test_excluded_states_and_archived_initiative(self):
        self._task("已完成", TODAY - timedelta(days=1), self.assignee, TaskStatus.DONE)
        self._task("已取消", TODAY - timedelta(days=1), self.assignee, TaskStatus.CANCELLED)
        self._task("无截止", None, self.assignee)
        archived = Initiative.objects.create(name="归档专项", created_by=self.owner, is_archived=True)
        Membership.objects.create(initiative=archived, user=self.owner, role=Role.OWNER)
        Task.objects.create(initiative=archived, kind=TaskKind.OTHER, title="归档任务", due_date=TODAY,
                            assignee=self.assignee, created_by=self.owner)
        self.assertEqual(send_reminders(today=TODAY), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_each_owner_gets_unassigned_task_once_even_if_also_assignee_elsewhere(self):
        self._task("无主任务", TODAY, None)
        self._task("负责人是 owner 的任务", TODAY, self.owner)
        send_reminders(today=TODAY)
        owner_mails = [m for m in mail.outbox if m.to == ["owner@example.com"]]
        self.assertEqual(len(owner_mails), 2)  # 两个不同任务各 1 封
        self.assertEqual(len([m for m in owner_mails if "无主任务" in m.subject]), 1)
        self.assertEqual(len([m for m in mail.outbox if m.to == ["owner2@example.com"]]), 1)

    def test_email_disabled_returns_zero(self):
        self._task("临期", TODAY, self.assignee)
        with override_settings(EMAIL_ENABLED=False):
            self.assertEqual(send_reminders(today=TODAY), 0)
        self.assertEqual(len(mail.outbox), 0)


@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ReminderCommandTests(TestCase):
    def test_command_output_enabled(self):
        out = StringIO()
        call_command("send_reminders", stdout=out)
        self.assertIn("已发送 0 封提醒邮件。", out.getvalue())

    @override_settings(EMAIL_ENABLED=False)
    def test_command_output_disabled(self):
        out = StringIO()
        call_command("send_reminders", stdout=out)
        self.assertIn("EMAIL_ENABLED=false，跳过提醒发送。", out.getvalue())
```

注：`test_command_output_enabled` 调用 `send_reminders()` 不传 today → 用 `timezone.localdate()`，数据库无任务 → 0 封；不要 mock 时间。

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_reminders -v 2`
Expected: FAIL（`send_reminders` 与命令不存在）

- [ ] **Step 3: 实现提醒逻辑与管理命令**

按 Interfaces 实现；收件人集合按上述规则构造；发送时对每个收件人 `try: send_mail(...); count += 1 except Exception: logger.exception(...)`。管理命令继承 `BaseCommand`，`help = "发送临期/逾期任务提醒邮件"`，`handle` 读 `settings.EMAIL_ENABLED` 并 `self.stdout.write(...)`。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_reminders -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/notifications.py initiatives/management initiatives/tests/test_reminders.py
git commit -m "feat: add daily task reminder service and command"
```

---

### Task 11: Excel 导出服务

**Files:**
- Create: `initiatives/services/exports.py`
- Test: `initiatives/tests/test_exports.py`

**Interfaces:**
- Consumes: Task 2 模型与 `Task.is_overdue`
- Produces（`initiatives.services.exports`）：
  - `TASK_EXPORT_HEADERS = ["专项","类型","标题","所属目标","来源会议","负责人","状态","进度%","优先级","截止日期","是否逾期","创建时间","完成时间"]`
  - `export_tasks_xlsx(tasks) -> bytes`：工作表名 `"任务"`，第一行 `TASK_EXPORT_HEADERS`；每行 `initiative.name`、`get_kind_display()`、`title`、`goal.title or ""`、`meeting.title or ""`、`assignee.label or ""`、`get_status_display()`、`progress`（int）、`get_priority_display()`、`due_date.isoformat()` 或 `""`、"是"/"否"（`is_overdue`）、`timezone.localtime(created_at).strftime("%Y-%m-%d %H:%M")`、`completed_at` 同上或 `""`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_exports.py`：

```python
from datetime import timedelta
from io import BytesIO
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from accounts.models import User
from initiatives.models import Goal, Initiative, Meeting, Priority, Task, TaskKind, TaskStatus
from initiatives.services.exports import TASK_EXPORT_HEADERS, export_tasks_xlsx


class ExportTests(TestCase):
    def test_headers_and_row_values(self):
        admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        assignee = User.objects.create_user(username="zhang", password="x", display_name="张三")
        init = Initiative.objects.create(name="专项A", created_by=admin)
        goal = Goal.objects.create(initiative=init, title="目标一", created_by=admin)
        meeting = Meeting.objects.create(initiative=init, title="启动会", held_at=timezone.now(),
                                         conclusions="c", created_by=admin)
        today = timezone.localdate()
        Task.objects.create(initiative=init, kind=TaskKind.SUBGOAL, goal=goal, title="子目标1", assignee=assignee,
                            status=TaskStatus.IN_PROGRESS, progress=60, priority=Priority.HIGH,
                            due_date=today - timedelta(days=1), created_by=admin)
        Task.objects.create(initiative=init, kind=TaskKind.LEFTOVER, meeting=meeting, title="遗留1", created_by=admin)
        ws = load_workbook(BytesIO(export_tasks_xlsx(Task.objects.select_related(
            "initiative", "goal", "meeting", "assignee").order_by("id")))).active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        self.assertEqual(rows[0], TASK_EXPORT_HEADERS)
        self.assertEqual(len(rows), 3)
        r1, r2 = rows[1], rows[2]
        self.assertEqual(r1[:7], ["专项A", "子目标", "子目标1", "目标一", None, "张三", "进行中"])
        self.assertEqual(r1[7:11], [60, "高", (today - timedelta(days=1)).isoformat(), "是"])
        self.assertEqual(r2[:6], ["专项A", "遗留事项", "遗留1", None, "启动会", None])
        self.assertEqual(r2[10], "否")
```

注：openpyxl 写空字符串单元格读回为 `None`，故上面的空值断言用 `None`；实现时写 `""` 即可。若实现写 `None` 也通过。

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_exports -v 2`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `exports.py`**

按 Interfaces 实现；用 `Workbook(write_only=False)`，`wb.save(buf)`，`return buf.getvalue()`。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_exports -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/exports.py initiatives/tests/test_exports.py
git commit -m "feat: add task Excel export service"
```

---

### Task 12: LDAP 预留（碰撞保护、同步命令、populate_user 信号、配置块）

**Files:**
- Modify: `accounts/backends.py`（追加 `CollisionSafeLDAPBackend`）
- Create: `accounts/ldap_sync.py`、`accounts/signals.py`
- Modify: `accounts/apps.py`（`ready()` 连接信号）
- Create: `accounts/management/__init__.py`、`accounts/management/commands/__init__.py`、`accounts/management/commands/sync_ldap_users.py`
- Modify: `specialmgmt/settings.py`（`if LDAP_ENABLED:` 配置块）
- Test: `accounts/tests/test_ldap.py`

**Interfaces:**
- Consumes: Task 1 的 `ldap_login_blocked`、`authentication_backends`、settings 中已读入的 `LDAP_*` 模块变量
- Produces：
  - `accounts.backends.CollisionSafeLDAPBackend(LDAPBackend)`（仅当 `LDAPBackend` 可导入时定义）：`authenticate` 先调 `ldap_login_blocked(username)`，为真则 `logger.warning` 并返回 `None`，否则 `super().authenticate(...)`
  - `accounts.ldap_sync.sync_ldap_users(searcher=None) -> dict[str, list[str]]`：返回 `{"created": [...], "updated": [...], "conflicts": [...]}`（用户名字符串列表，按搜索顺序）；`searcher` 为无参可调用，返回 `Iterable[tuple[str, dict[str, list[bytes | str]]]]`（`(dn, attrs)`）；默认 `_ldap_search()` 在函数内部 `import ldap` 并连接 `settings.LDAP_SERVER_URI`、`simple_bind_s(settings.LDAP_BIND_DN, settings.LDAP_BIND_PASSWORD)`、`search_s(settings.LDAP_USER_SEARCH_BASE, ldap.SCOPE_SUBTREE, settings.LDAP_SYNC_USER_FILTER, [settings.LDAP_USER_ATTR_USERNAME, settings.LDAP_USER_ATTR_DISPLAY_NAME, settings.LDAP_USER_ATTR_EMAIL])`；属性值 bytes 按 utf-8 解码取第一个；同步规则：用户名已存在且 `is_ldap=False` → 记入 `conflicts` 并跳过（不改该用户）；已存在且 `is_ldap=True` → 更新 `display_name`/`email` 记入 `updated`；不存在 → `create_user(username, email=..., display_name=..., is_ldap=True)` + `set_unusable_password()` 记入 `created`
  - `accounts.signals.populate_user_handler(sender, user, ldap_user, **kwargs)`：`user.is_ldap = True`、`user.set_unusable_password()`、`user.save(update_fields=["is_ldap", "password"])`
  - 管理命令 `sync_ldap_users`：`settings.LDAP_ENABLED` 为 False → stdout `"LDAP 未启用（LDAP_ENABLED=false），跳过用户同步。"`；否则调 `sync_ldap_users()` 并打印 `已同步：新增 {created}，更新 {updated}，冲突跳过 {conflicts}`（列表用逗号连接）
  - settings `if LDAP_ENABLED:` 块：`import ldap`、`from django_auth_ldap.config import LDAPSearch`；`AUTH_LDAP_SERVER_URI = LDAP_SERVER_URI`、`AUTH_LDAP_BIND_DN = LDAP_BIND_DN`、`AUTH_LDAP_BIND_PASSWORD = LDAP_BIND_PASSWORD`、`AUTH_LDAP_USER_SEARCH = LDAPSearch(LDAP_USER_SEARCH_BASE, ldap.SCOPE_SUBTREE, LDAP_USER_SEARCH_FILTER)`、`AUTH_LDAP_USER_ATTR_MAP = {"display_name": LDAP_USER_ATTR_DISPLAY_NAME, "email": LDAP_USER_ATTR_EMAIL}`、`AUTH_LDAP_ALWAYS_UPDATE_USER = True`、`AUTH_LDAP_GLOBAL_OPTIONS = {ldap.OPT_REFERRALS: 0}`、`LDAP_REQUIRED_GROUP` 非空时 `from django_auth_ldap.config import GroupOfNamesType; AUTH_LDAP_REQUIRE_GROUP = LDAP_REQUIRED_GROUP; AUTH_LDAP_GROUP_TYPE = GroupOfNamesType()`

- [ ] **Step 1: 写失败测试**

`accounts/tests/test_ldap.py`：

```python
from io import StringIO
from unittest import mock, skipUnless

from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts import backends
from accounts.models import User
from accounts.ldap_sync import sync_ldap_users
from accounts.signals import populate_user_handler


class LdapGuardTests(TestCase):
    def test_local_account_collision_blocked(self):
        User.objects.create_user(username="admin", password="x")
        self.assertTrue(backends.ldap_login_blocked("admin"))
        self.assertFalse(backends.ldap_login_blocked("nobody"))
        self.assertFalse(backends.ldap_login_blocked(None))

    def test_ldap_account_is_not_a_collision(self):
        User.objects.create_user(username="ldapuser", is_ldap=True)
        self.assertFalse(backends.ldap_login_blocked("ldapuser"))

    def test_collision_backend_refuses_without_calling_ldap(self):
        if backends.LDAPBackend is None:
            self.skipTest("django-auth-ldap 未安装（Windows 开发环境正常）")
        User.objects.create_user(username="admin", password="x")
        backend = backends.CollisionSafeLDAPBackend()
        with mock.patch.object(backends.LDAPBackend, "authenticate") as m:
            self.assertIsNone(backend.authenticate(None, username="admin", password="pw"))
            m.assert_not_called()


class PopulateUserSignalTests(TestCase):
    def test_handler_marks_ldap_and_unusable_password(self):
        user = User(username="fresh")
        populate_user_handler(sender=None, user=user, ldap_user=None)
        user.refresh_from_db()
        self.assertTrue(user.is_ldap)
        self.assertFalse(user.has_usable_password())


class LdapSyncTests(TestCase):
    def _entries(self):
        return [
            ("cn=Alice,dc=x", {"sAMAccountName": [b"alice"], "displayName": [b"Alice Zhang"], "mail": [b"alice@example.com"]}),
            ("cn=admin,dc=x", {"sAMAccountName": [b"admin"], "displayName": [b"Admin LDAP"], "mail": [b"admin@example.com"]}),
        ]

    def test_sync_creates_updates_and_reports_conflicts(self):
        local_admin = User.objects.create_user(username="admin", password="x")
        first = sync_ldap_users(searcher=self._entries)
        self.assertEqual(first, {"created": ["alice"], "updated": [], "conflicts": ["admin"]})
        alice = User.objects.get(username="alice")
        self.assertTrue(alice.is_ldap)
        self.assertEqual((alice.display_name, alice.email), ("Alice Zhang", "alice@example.com"))
        self.assertFalse(alice.has_usable_password())
        local_admin.refresh_from_db()
        self.assertFalse(local_admin.is_ldap)
        self.assertTrue(local_admin.has_usable_password())

        entries = self._entries()
        entries[0][1]["displayName"] = [b"Alice Z"]
        second = sync_ldap_users(searcher=lambda: entries)
        self.assertEqual(second, {"created": [], "updated": ["alice"], "conflicts": ["admin"]})
        self.assertEqual(User.objects.get(username="alice").display_name, "Alice Z")

    def test_command_disabled_prints_message(self):
        out = StringIO()
        call_command("sync_ldap_users", stdout=out)
        self.assertIn("LDAP 未启用", out.getvalue())

    def test_command_enabled_calls_sync(self):
        out = StringIO()
        result = {"created": ["alice"], "updated": [], "conflicts": ["admin"]}
        with override_settings(LDAP_ENABLED=True), \
                mock.patch("accounts.management.commands.sync_ldap_users.sync_ldap_users", return_value=result):
            call_command("sync_ldap_users", stdout=out)
        self.assertIn("alice", out.getvalue())
        self.assertIn("admin", out.getvalue())
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test accounts.tests.test_ldap -v 2`
Expected: FAIL（`ldap_sync`、`signals` 不存在）

- [ ] **Step 3: 实现**

按 Interfaces 实现。`accounts/apps.py` 的 `ready()`：`try: from django_auth_ldap.backend import populate_user except ImportError: return`，然后 `from .signals import populate_user_handler; populate_user.connect(populate_user_handler, dispatch_uid="accounts.populate_user")`。`ldap_sync._first(attrs, name)` 取 `attrs.get(name)` 的第一个值并 `decode("utf-8")`（若为 str 直接用）。`specialmgmt/settings.py` 末尾加 `if LDAP_ENABLED:` 块（开发环境 `LDAP_ENABLED=false`，不会 import `ldap`）。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test accounts -v 2`
Expected: PASS（collision backend 测试在 Windows 上显示 skipped 属正常）

- [ ] **Step 5: 提交**

```bash
git add accounts/backends.py accounts/ldap_sync.py accounts/signals.py accounts/apps.py accounts/management specialmgmt/settings.py accounts/tests/test_ldap.py
git commit -m "feat: add LDAP login guard, user sync command and config placeholders"
```

---

### Task 13: 专项列表、主页、新建/编辑/归档页面

**Files:**
- Create: `initiatives/views/initiatives.py`
- Create: `initiatives/urls.py`（写入本任务路由；后续任务继续追加）
- Modify: `initiatives/forms.py`（追加 `InitiativeForm`、`InitiativeCreateForm`、`OwnersForm`）
- Create: `initiatives/templates/initiatives/initiative_list.html`、`initiative_detail.html`、`initiative_form.html`
- Test: `initiatives/tests/test_views_initiatives.py`

**Interfaces:**
- Consumes: Task 4 服务；Task 5 `initiative_progress`、`goal_progress`、`task_stats`；`accounts.models.User`
- Produces：
  - `InitiativeForm(ModelForm)`：model `Initiative`，fields `["name", "background", "start_date", "end_date"]`，`background` 用 `Textarea(rows=4)`，日期用 `DateInput(attrs={"type": "date"})`
  - `InitiativeCreateForm(InitiativeForm)`：追加 `owners = ModelMultipleChoiceField(queryset=User.objects.filter(is_active=True).order_by("display_name", "username"), label="Owner")`
  - `OwnersForm(forms.Form)`：`owners = ModelMultipleChoiceField(queryset=同上, label="Owner")`
  - URL 名与路径：`initiative_list` `/`；`initiative_create` `/initiatives/new/`；`initiative_detail` `/initiatives/<int:pk>/`；`initiative_edit` `/initiatives/<int:pk>/edit/`；`initiative_owners` `/initiatives/<int:pk>/owners/`（POST）；`initiative_archive` `/initiatives/<int:pk>/archive/`（POST，`archived=1|0`）
  - 视图函数（均在 `initiatives.views.initiatives`，均 `@login_required`）：
    - `initiative_list(request)`：context `cards = [{"initiative", "progress", "role", "is_admin"}]`，按 `("is_archived", "-created_at")` 排序
    - `initiative_detail(request, pk)`：context `initiative, goals=[{"goal","progress"}], stats, recent_meetings, leftover_tasks, activities, attachments`（本任务 `attachments=[]`，Task 20 填真实数据）、`can_edit, is_admin, role, owners, attachments_*` 占位；`recent_meetings` 取前 3 条；`leftover_tasks` 为未完成/未取消的遗留事项（按 `due_date` 升序 nulls last，取前 5）；`activities` 取该专项最近 10 条（`select_related("actor")`）
    - `initiative_create(request)`：非 `is_system_admin` 在 GET/POST 都直接 `raise PermissionDenied`；成功后 `messages.success` 并 `redirect("initiative_detail", pk=...)`
    - `initiative_edit(request, pk)`：GET/POST 入口先 `if not can_edit_initiative(request.user, initiative): raise PermissionDenied`；POST 成功调 `update_initiative(...)` 后 `redirect("initiative_detail", pk=...)`；context 含 `form`，当 `is_system_admin(request.user)` 时另含 `owners_form = OwnersForm(initial={"owners": owners ids})`
    - `initiative_owners(request, pk)`：`require_http_methods(["POST"])`；校验 `OwnersForm` → `update_owners(...)`；成功 `redirect("initiative_edit", pk=...)`；表单无效则 `messages.error` + redirect
    - `initiative_archive(request, pk)`：`require_http_methods(["POST"])`；`set_archived(initiative=initiative, actor=request.user, archived=request.POST.get("archived") == "1")`；成功 `messages.success` + `redirect("initiative_detail", pk=...)`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_views_initiatives.py`（要点）：

```python
from django.test import TestCase
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, TaskKind
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.members import add_member
from initiatives.services.tasks import create_task


class InitiativeViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = create_initiative(actor=self.admin, name="降本专项", background="背景说明", owner_ids=[self.owner.pk])
        add_member(initiative=self.init, actor=self.owner, user=self.member)

    def test_login_required(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp["Location"])
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/").status_code, 302)

    def test_any_logged_in_user_can_view_list_and_detail(self):
        create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="零散任务")
        self.client.force_login(self.outsider)
        resp = self.client.get("/")
        self.assertContains(resp, "降本专项")
        resp = self.client.get(f"/initiatives/{self.init.pk}/")
        self.assertContains(resp, "背景说明")
        self.assertEqual(resp.context["stats"]["total"], 1)

    def test_only_admin_can_create_initiative(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get("/initiatives/new/").status_code, 403)
        self.assertEqual(self.client.post("/initiatives/new/", {"name": "x", "owners": [self.owner.pk]}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/initiatives/new/").status_code, 200)
        resp = self.client.post("/initiatives/new/", {"name": "新专项", "background": "b", "owners": [self.owner.pk]})
        new = Initiative.objects.get(name="新专项")
        self.assertRedirects(resp, f"/initiatives/{new.pk}/")
        self.assertTrue(Membership.objects.filter(initiative=new, user=self.owner, role=Role.OWNER).exists())

    def test_owner_edits_member_gets_403(self):
        url = f"/initiatives/{self.init.pk}/edit/"
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {"name": "改名", "background": ""}).status_code, 403)
        self.client.force_login(self.owner)
        resp = self.client.post(url, {"name": "改名", "background": "新背景", "start_date": "", "end_date": ""})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/")
        self.init.refresh_from_db()
        self.assertEqual((self.init.name, self.init.background), ("改名", "新背景"))

    def test_admin_toggles_archive_and_archived_label_shows(self):
        url = f"/initiatives/{self.init.pk}/archive/"
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {"archived": "1"}).status_code, 403)
        self.client.force_login(self.admin)
        resp = self.client.post(url, {"archived": "1"})
        self.assertEqual(resp.status_code, 302)
        self.init.refresh_from_db()
        self.assertTrue(self.init.is_archived)
        self.assertContains(self.client.get("/"), "已归档")
        resp = self.client.post(url, {"archived": "0"})
        self.init.refresh_from_db()
        self.assertFalse(self.init.is_archived)

    def test_admin_updates_owners_and_owner_gets_403(self):
        url = f"/initiatives/{self.init.pk}/owners/"
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {"owners": [self.owner.pk]}).status_code, 403)
        self.client.force_login(self.admin)
        resp = self.client.post(url, {"owners": [self.owner.pk, self.member.pk]})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.member, role=Role.OWNER).exists())

    def test_archived_initiative_detail_shows_label_and_hides_edit_link(self):
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.client.force_login(self.owner)
        resp = self.client.get(f"/initiatives/{self.init.pk}/")
        self.assertContains(resp, "已归档")
        self.assertNotContains(resp, f"/initiatives/{self.init.pk}/edit/")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_initiatives -v 2`
Expected: FAIL（视图/路由不存在）

- [ ] **Step 3: 实现表单、视图、URL 与模板**

`initiatives/urls.py` 用 `from .views import initiatives as initiative_views` 导入本任务函数（后续任务在同一文件追加 import 与 path）。模板要点：`initiative_list.html` 每张卡片显示名称、进度（`progress` 为 None 显示"—"，否则 Bootstrap progress-bar 宽 `{{ progress }}%`）、角色徽标（`role == "owner"` 显示"Owner"、`"member"` 显示"Member"）、`is_archived` 显示"已归档"徽标，链接到详情。`initiative_detail.html`：名称、归档徽标、背景（`linebreaksbr`）、`can_edit` 时"编辑"按钮；`is_admin` 时显示表单 POST 到 `/initiatives/{{ initiative.pk }}/archive/`（已归档时按钮文案"取消归档" value `0`，否则"归档" value `1`）；Owner/管理员显示链接到 `/initiatives/{{ initiative.pk }}/members/`、`/goals/`、`/tasks/`、`/meetings/`；目标进度条列表（链接 `/goals/`）；`stats` 各项计数与逾期数；近期会议（链接 `/meetings/<id>/`）；遗留事项（链接 `/tasks/<id>/`）；最近动态遍历 `activities`（`actor.label`、`summary`、`created_at`）；`initiative_form.html` 用 `form.as_p` 风格手写字段、创建页含 owners 多选、编辑页 `is_admin` 时另放一个 POST 到 `/initiatives/{{ initiative.pk }}/owners/` 的 owners 表单。所有"编辑/新建"入口只在有权限时渲染。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_initiatives -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/views/__init__.py initiatives/views/initiatives.py initiatives/urls.py initiatives/forms.py initiatives/templates/initiatives/initiative_list.html initiatives/templates/initiatives/initiative_detail.html initiatives/templates/initiatives/initiative_form.html initiatives/tests/test_views_initiatives.py
git commit -m "feat: add initiative list, detail, create, edit and archive pages"
```

---

### Task 14: 成员管理页面

**Files:**
- Create: `initiatives/views/members.py`、`initiatives/templates/initiatives/members.html`
- Modify: `initiatives/urls.py`、`initiatives/forms.py`（追加 `MemberAddForm`）
- Test: `initiatives/tests/test_views_members.py`

**Interfaces:**
- Consumes: Task 4 `add_member/remove_member/get_role`；`permissions.can_edit_initiative`
- Produces：
  - `MemberAddForm(forms.Form)`：`user = ModelChoiceField(queryset=User.objects.filter(is_active=True).order_by("display_name", "username"))`
  - URL：`member_list` `/initiatives/<int:pk>/members/`；`member_add` `/initiatives/<int:pk>/members/add/`（POST）；`member_remove` `/initiatives/<int:pk>/members/<int:user_id>/remove/`（POST）
  - `member_list(request, pk)`：context `initiative, members`（`initiative.memberships.select_related("user").order_by("role", "user__display_name")`）、`form`（`MemberAddForm`）、`can_manage = can_edit_initiative(request.user, initiative)`
  - `member_add(request, pk)`：POST only；表单有效则调 `add_member(...)`，捕获 `ValidationError` → `messages.error`；成功 `messages.success`；均 `redirect("member_list", pk=pk)`
  - `member_remove(request, pk, user_id)`：POST only；`get_object_or_404(User, pk=user_id)`；捕获 `ValidationError` → `messages.error`；`PermissionDenied` 不捕获（403）；`redirect("member_list", pk=pk)`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_views_members.py`（要点）：

```python
from django.test import TestCase
from accounts.models import User
from initiatives.models import Initiative, Membership, Role
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.members import add_member


class MemberViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x", display_name="负责人")
        self.member = User.objects.create_user(username="member", password="x", display_name="成员甲")
        self.newbie = User.objects.create_user(username="newbie", password="x", display_name="新人乙")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        add_member(initiative=self.init, actor=self.owner, user=self.member)

    def test_owner_sees_members_adds_and_removes(self):
        self.client.force_login(self.owner)
        resp = self.client.get(f"/initiatives/{self.init.pk}/members/")
        self.assertContains(resp, "成员甲")
        resp = self.client.post(f"/initiatives/{self.init.pk}/members/add/", {"user": self.newbie.pk})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/members/")
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.newbie, role=Role.MEMBER).exists())
        resp = self.client.post(f"/initiatives/{self.init.pk}/members/{self.newbie.pk}/remove/")
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/members/")
        self.assertFalse(Membership.objects.filter(initiative=self.init, user=self.newbie).exists())

    def test_owner_row_cannot_be_removed_and_duplicate_shows_error(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/members/{self.owner.pk}/remove/", follow=True)
        self.assertContains(resp, "不能移除 Owner")
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.owner).exists())
        resp = self.client.post(f"/initiatives/{self.init.pk}/members/add/", {"user": self.member.pk}, follow=True)
        self.assertContains(resp, "已是专项成员")

    def test_member_and_outsider_cannot_change_members(self):
        for u in (self.member, self.newbie):
            self.client.force_login(u)
            self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/members/add/", {"user": self.newbie.pk}).status_code, 403)
            self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/members/{self.member.pk}/remove/").status_code, 403)

    def test_archived_blocks_changes(self):
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/members/add/", {"user": self.newbie.pk}).status_code, 403)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_members -v 2`
Expected: FAIL

- [ ] **Step 3: 实现视图、模板与路由**

`members.html`：成员表格（姓名 `member.user.label`、用户名、角色）；`can_manage` 时显示添加表单（`form.user` select + 提交到 `/initiatives/{{ initiative.pk }}/members/add/`）以及每个 MEMBER 行的移除按钮（POST 到 `/initiatives/{{ initiative.pk }}/members/{{ m.user.pk }}/remove/`，带 `{% csrf_token %}`）；OWNER 行不显示移除按钮。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_members -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/views/members.py initiatives/forms.py initiatives/urls.py initiatives/templates/initiatives/members.html initiatives/tests/test_views_members.py
git commit -m "feat: add initiative member management page"
```

---

### Task 15: 目标与子目标页面

**Files:**
- Create: `initiatives/services/goals.py`、`initiatives/views/goals.py`、`initiatives/templates/initiatives/goals.html`、`goal_form.html`
- Modify: `initiatives/forms.py`（追加 `GoalForm`、`SubGoalForm`）、`initiatives/urls.py`
- Test: `initiatives/tests/test_goals_service.py`、`initiatives/tests/test_views_goals.py`

**Interfaces:**
- Consumes: Task 6 `create_task`；Task 3 `permissions`、`history`；Task 5 `goal_progress`
- Produces（`initiatives.services.goals`）：
  - `create_goal(*, initiative, actor, title, description="") -> Goal`：`can_edit_initiative(actor, initiative)` else `PermissionDenied`；title 去空非空 else `ValidationError`；保存后 `log_activity(initiative=initiative, actor=actor, entity=goal, action="goal_created", summary=f"创建目标「{title}」")`
  - `update_goal(*, goal, actor, title, description) -> Goal`：`can_edit_initiative(actor, goal.initiative)` else `PermissionDenied`；用 `human_diff`（labels：`title:名称, description:描述`）写 `action="goal_updated"` 日志，无变化不写
- Produces（`initiatives.forms`）：
  - `GoalForm(ModelForm)`：model `Goal`，fields `["title", "description"]`，description 用 `Textarea(rows=3)`
  - `SubGoalForm(forms.Form)`：字段 `goal`（`ModelChoiceField(queryset=Goal.objects.none())`）、`title`（CharField max_length=200）、`description`（CharField widget Textarea rows=2 required=False）、`assignee`（ModelChoiceField required=False，queryset User active 按 display_name/username 排序）、`priority`（ChoiceField choices=`Priority.choices`，initial=`Priority.MEDIUM`）、`due_date`（DateField required=False，widget `DateInput(attrs={"type": "date"})`）；`__init__(self, *args, initiative, **kwargs)` 把 `goal` queryset 设为 `initiative.goals.all()`
  - 公共辅助：`active_user_queryset()` 返回 `User.objects.filter(is_active=True).order_by("display_name", "username")`，各表单与 `MembersForm` 复用
  - URL：`goal_list` `/initiatives/<int:pk>/goals/`；`goal_create` `/initiatives/<int:pk>/goals/new/`（POST）；`goal_edit` `/goals/<int:pk>/edit/`（GET/POST）；`subgoal_create` `/initiatives/<int:pk>/subgoals/new/`（POST）
  - `goal_list(request, pk)`：context `initiative, rows=[{"goal", "progress", "subgoals"}]`（`subgoals` 为 `goal.tasks.filter(kind=SUBGOAL).select_related("assignee")`）、`can_edit`、`goal_form`、`subgoal_form`
  - `goal_create(request, pk)`：POST only；表单有效调 `create_goal`；无效 `messages.error`（取 `form.errors.as_text()` 首条）；redirect `goal_list`
  - `goal_edit(request, pk)`：`goal = get_object_or_404(Goal, pk=pk)`；无 `can_edit_initiative` 在 GET/POST 直接 `PermissionDenied`；GET 渲染 `goal_form.html`；POST 有效调 `update_goal` → redirect `goal_list`（`goal.initiative_id`）
  - `subgoal_create(request, pk)`：POST only；`SubGoalForm(request.POST, initiative=initiative)`；有效调 `create_task(initiative=initiative, actor=request.user, kind=TaskKind.SUBGOAL, goal=cd["goal"], title=cd["title"], description=cd["description"], assignee=cd["assignee"], priority=cd["priority"], due_date=cd["due_date"])`；无效 `messages.error`；redirect `goal_list`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_goals_service.py`（要点）：

```python
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Goal, Initiative, Membership, Role
from initiatives.services.goals import create_goal, update_goal


class GoalServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def test_create_and_update_goal_with_logs(self):
        g = create_goal(initiative=self.init, actor=self.owner, title="目标一", description="说明")
        self.assertTrue(ActivityLog.objects.filter(entity_type="goal", entity_id=g.pk, action="goal_created").exists())
        update_goal(goal=g, actor=self.owner, title="目标一改", description="说明")
        g.refresh_from_db()
        log = ActivityLog.objects.filter(entity_type="goal", entity_id=g.pk).latest("id")
        self.assertEqual((log.action, log.changes), ("goal_updated", [{"field": "名称", "old": "目标一", "new": "目标一改"}]))

    def test_member_denied_and_blank_title_rejected(self):
        with self.assertRaises(PermissionDenied):
            create_goal(initiative=self.init, actor=self.member, title="x")
        with self.assertRaises(ValidationError):
            create_goal(initiative=self.init, actor=self.owner, title="  ")
        g = create_goal(initiative=self.init, actor=self.owner, title="g")
        with self.assertRaises(PermissionDenied):
            update_goal(goal=g, actor=self.member, title="y", description="")
```

`initiatives/tests/test_views_goals.py`（要点）：

```python
from django.test import TestCase
from accounts.models import User
from initiatives.models import Goal, Initiative, Membership, Role, Task, TaskKind
from initiatives.services.initiatives import create_initiative


class GoalViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def test_owner_creates_goal_and_subgoal_and_page_shows_them(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/goals/new/", {"title": "目标一", "description": "d"})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        goal = Goal.objects.get(initiative=self.init, title="目标一")
        resp = self.client.post(f"/initiatives/{self.init.pk}/subgoals/new/", {
            "goal": goal.pk, "title": "子目标1", "description": "", "assignee": self.member.pk,
            "priority": "high", "due_date": "2027-01-15"})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        task = Task.objects.get(initiative=self.init, title="子目标1")
        self.assertEqual((task.kind, task.goal_id, task.assignee_id, task.priority), (TaskKind.SUBGOAL, goal.pk, self.member.pk, "high"))
        resp = self.client.get(f"/initiatives/{self.init.pk}/goals/")
        self.assertContains(resp, "目标一")
        self.assertContains(resp, "子目标1")

    def test_member_cannot_post_or_open_edit(self):
        goal = Goal.objects.create(initiative=self.init, title="G", created_by=self.owner)
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/goals/new/", {"title": "x"}).status_code, 403)
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/subgoals/new/", {"goal": goal.pk, "title": "x"}).status_code, 403)
        self.assertEqual(self.client.get(f"/goals/{goal.pk}/edit/").status_code, 403)

    def test_owner_edits_goal_and_subgoal_goal_from_other_initiative_rejected(self):
        self.client.force_login(self.owner)
        goal = Goal.objects.create(initiative=self.init, title="G", created_by=self.owner)
        other = create_initiative(actor=self.admin, name="B", owner_ids=[self.owner.pk])
        other_goal = Goal.objects.create(initiative=other, title="OG", created_by=self.owner)
        resp = self.client.post(f"/goals/{goal.pk}/edit/", {"title": "G2", "description": ""})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/goals/")
        goal.refresh_from_db()
        self.assertEqual(goal.title, "G2")
        resp = self.client.post(f"/initiatives/{self.init.pk}/subgoals/new/", {"goal": other_goal.pk, "title": "非法"})
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Task.objects.filter(title="非法").exists())
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_goals_service initiatives.tests.test_views_goals -v 2`
Expected: FAIL

- [ ] **Step 3: 实现服务、表单、视图、路由与模板**

`goals.html`：目标列表（标题、描述、进度条或"—"、Owner 编辑链接 `/goals/<id>/edit/`）；`can_edit` 时显示创建目标表单（POST `/initiatives/{{ initiative.pk }}/goals/new/`）与每个目标下的子目标表 + "新增子目标"表单（POST `/initiatives/{{ initiative.pk }}/subgoals/new/`，含 `goal` 下拉、标题、描述、负责人、优先级、截止日期）；子目标行显示标题/负责人/状态/进度/截止日期并链接 `/tasks/<id>/`。`goal_form.html` 为编辑页表单。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_goals_service initiatives.tests.test_views_goals -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/services/goals.py initiatives/views/goals.py initiatives/forms.py initiatives/urls.py initiatives/templates/initiatives/goals.html initiatives/templates/initiatives/goal_form.html initiatives/tests/test_goals_service.py initiatives/tests/test_views_goals.py
git commit -m "feat: add goals and sub-goals pages"
```

---

### Task 16: 任务列表与导出页面

**Files:**
- Create: `initiatives/views/tasks.py`（本任务含 `_filtered_tasks`、`task_list`、`task_export`）、`initiatives/templates/initiatives/task_list.html`
- Modify: `initiatives/urls.py`
- Test: `initiatives/tests/test_views_task_list.py`

**Interfaces:**
- Consumes: Task 11 `export_tasks_xlsx`；Task 2 模型
- Produces：
  - `_filtered_tasks(initiative, params) -> QuerySet[Task]`：`params` 为 dict 风格（`request.GET` 或普通 dict）；支持的键：`kind`（等于合法 `TaskKind` 值才生效）、`status`（合法 `TaskStatus` 值—含 `cancelled`—才生效）、`assignee`（int 或 `""`，合法用户 id 才生效）、`overdue`（`"1"` 时 `due_date__lt=timezone.localdate()` 且排除 done/cancelled）、`q`（`title__icontains` 或 `description__icontains`）；`sort=due` 时 `order_by(F("due_date").asc(nulls_last=True), "-created_at")`，否则 `order_by("-updated_at")`；`select_related("goal", "meeting", "assignee", "initiative")`
  - URL：`task_list` `/initiatives/<int:pk>/tasks/`；`task_export` `/initiatives/<int:pk>/tasks/export/`
  - `task_list(request, pk)`：context `initiative, page_obj, filters`（原样保留查询参数的 dict，供模板回填和拼导出链接）、`tasks`（当前页对象列表）、`assignee_options`（active users）、`can_edit`；`Paginator(queryset, 50)`
  - `task_export(request, pk)`：`HttpResponse(export_tasks_xlsx(_filtered_tasks(initiative, request.GET)), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")`，`Content-Disposition: attachment; filename="specialmgmt-tasks-<pk>.xlsx"`；`@login_required`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_views_task_list.py`（要点）：

```python
from datetime import timedelta
from io import BytesIO
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from accounts.models import User
from initiatives.models import Goal, Initiative, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.initiatives import create_initiative


class TaskListViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.a = User.objects.create_user(username="a", password="x")
        self.b = User.objects.create_user(username="b", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        self.goal = Goal.objects.create(initiative=self.init, title="G", created_by=self.owner)
        today = timezone.localdate()
        self.t_overdue = Task.objects.create(initiative=self.init, kind=TaskKind.SUBGOAL, goal=self.goal, title="逾期子目标",
                                             assignee=self.a, status=TaskStatus.IN_PROGRESS, progress=30,
                                             due_date=today - timedelta(days=1), created_by=self.owner)
        self.t_planned = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="计划任务关键字",
                                             assignee=self.b, status=TaskStatus.NOT_STARTED, created_by=self.owner)
        Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="已取消任务",
                            status=TaskStatus.CANCELLED, due_date=today - timedelta(days=1), created_by=self.owner)

    def _titles(self, resp):
        return [t.title for t in resp.context["tasks"]]

    def test_filters(self):
        self.client.force_login(self.a)
        base = f"/initiatives/{self.init.pk}/tasks/"
        self.assertEqual(self._titles(self.client.get(base + "?kind=subgoal")), ["逾期子目标"])
        self.assertEqual(self._titles(self.client.get(base + "?status=in_progress")), ["逾期子目标"])
        self.assertEqual(self._titles(self.client.get(base + f"?assignee={self.b.pk}")), ["计划任务关键字"])
        self.assertEqual(self._titles(self.client.get(base + "?overdue=1")), ["逾期子目标"])
        self.assertEqual(self._titles(self.client.get(base + "?q=关键字")), ["计划任务关键字"])
        self.assertEqual(len(self._titles(self.client.get(base + "?kind=bogus&status=bogus&assignee=abc"))), 3)

    def test_anonymous_redirected(self):
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/tasks/").status_code, 302)

    def test_export_respects_filters_and_is_xlsx(self):
        self.client.force_login(self.a)
        resp = self.client.get(f"/initiatives/{self.init.pk}/tasks/export/?status=in_progress")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn("attachment;", resp["Content-Disposition"])
        ws = load_workbook(BytesIO(resp.content)).active
        rows = list(ws.iter_rows(values_only=True))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][2], "逾期子目标")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_task_list -v 2`
Expected: FAIL

- [ ] **Step 3: 实现视图、路由、模板**

`task_list.html`：顶部筛选表单 GET（kind/status 下拉、assignee 下拉、overdue 复选框、q 文本框、sort 下拉、提交）；"导出 Excel"链接 `/initiatives/{{ initiative.pk }}/tasks/export/?{{ request.GET.urlencode }}`；`can_edit` 时"新建任务"链接 `/initiatives/{{ initiative.pk }}/tasks/new/`；表格列：类型、标题（链接 `/tasks/<id>/`）、目标、负责人、状态、进度%、优先级、截止日期（逾期标红并可显示"逾期"标签）、更新时间（`date:"Y-m-d H:i"`）；分页器保留查询参数。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_task_list -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/views/tasks.py initiatives/urls.py initiatives/templates/initiatives/task_list.html initiatives/tests/test_views_task_list.py
git commit -m "feat: add task list with filters and Excel export endpoint"
```

---

### Task 17: 任务详情、编辑、新建与进展更新页面

**Files:**
- Modify: `initiatives/forms.py`（追加 `TaskCreateForm`、`TaskEditForm`、`TaskProgressForm`）、`initiatives/views/tasks.py`、`initiatives/urls.py`
- Create: `initiatives/templates/initiatives/task_detail.html`、`task_form.html`
- Test: `initiatives/tests/test_views_task_detail.py`

**Interfaces:**
- Consumes: Task 6/7 的 `create_task/update_task/update_task_progress`；Task 3 权限函数；Task 5 `goal_progress`
- Produces（`initiatives.forms`）：
  - `TaskCreateForm(forms.Form)`：`title`、`description`（Textarea rows=3 required=False）、`goal`（ModelChoiceField required=False，`__init__(self, *args, initiative, **kwargs)` 设 queryset `initiative.goals.all()`）、`assignee`（ModelChoiceField required=False，active users）、`priority`（ChoiceField `Priority.choices` initial `Priority.MEDIUM`）、`due_date`（DateField required=False，DateInput type=date）
  - `TaskEditForm(ModelForm)`：model `Task`，fields `["title", "description", "goal", "assignee", "priority", "due_date", "status", "progress"]`；`__init__(self, *args, initiative, **kwargs)` 设置 `goal` queryset 与 `assignee` queryset；`clean_goal`：instance.kind 为 `SUBGOAL` 且 goal 为空 → `add_error("goal", "子目标必须选择所属目标")`
  - `TaskProgressForm(forms.Form)`：`status = ChoiceField(choices=TaskStatus.choices)`、`progress = IntegerField(min_value=0, max_value=100)`、`note = CharField(required=False, widget=Textarea(rows=2))`
  - URL 名/路径：`task_detail` `/tasks/<int:pk>/`；`task_edit` `/tasks/<int:pk>/edit/`；`task_create` `/initiatives/<int:pk>/tasks/new/`；`task_progress` `/tasks/<int:pk>/progress/`（POST）
  - 视图（`initiatives.views.tasks`，均 `@login_required`）：
    - `task_detail(request, pk)`：context `task, initiative, timeline`（`ActivityLog.objects.filter(entity_type="task", entity_id=task.pk).select_related("actor").order_by("-created_at", "-id")`）、`progress_form = TaskProgressForm(initial={"status": task.status, "progress": task.progress})`、`edit_form`（仅 `can_edit_task` 时给 `TaskEditForm(instance=task, initiative=initiative)`）、`can_edit`、`can_update = can_update_task_progress(...)`、`attachments=[]`（Task 20 填）及附件权限占位
    - `task_edit(request, pk)`：无 `can_edit_task` 在 GET/POST 直接 `PermissionDenied`；GET 渲染 `task_form.html`；POST 用 `TaskEditForm(request.POST, instance=Task.objects.get(pk=pk), initiative=initiative)` 校验；有效时重新取 `fresh = Task.objects.get(pk=pk)`，把 `title, description, goal, assignee, priority, due_date, status, progress` 传给 `update_task(task=fresh, actor=request.user, **data)`，`messages.success`，`redirect("task_detail", pk=pk)`；无效重新渲染带错误
    - `task_create(request, pk)`：无 `can_edit_initiative` 直接 `PermissionDenied`；GET 空表单；POST `TaskCreateForm(request.POST, initiative=initiative)` 有效 → `create_task(..., kind=TaskKind.OTHER, ...)` → `redirect("task_detail", pk=task.pk)`
    - `task_progress(request, pk)`：`require_http_methods(["POST"])`；`TaskProgressForm(request.POST)`；有效 → `update_task_progress(...)` 捕获 `ValidationError` 加 `messages.error`，否则 `messages.success(request, "进展已更新")`；无效 → `messages.error(request, 首条错误)`；重定向：`request.POST.get("next") == "my"` → `redirect("my_tasks")`，否则 `redirect("task_detail", pk=pk)`；`PermissionDenied` 不捕获（403）

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_views_task_detail.py`（要点）：

```python
from datetime import date
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.tasks import create_task, update_task


class TaskDetailViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.other = User.objects.create_user(username="other", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        Membership.objects.create(initiative=self.init, user=self.other, role=Role.MEMBER)
        self.task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="任务甲",
                                description="说明", assignee=self.member, due_date=date(2027, 1, 10))

    def _edit_data(self, **over):
        data = {"title": "任务甲", "description": "说明", "goal": "", "assignee": self.member.pk,
                "priority": "medium", "due_date": "2027-01-10", "status": "not_started", "progress": 0}
        data.update(over)
        return data

    def test_detail_shows_task_and_timeline(self):
        self.client.force_login(self.member)
        resp = self.client.get(f"/tasks/{self.task.pk}/")
        self.assertContains(resp, "任务甲")
        self.assertContains(resp, "创建")
        self.assertFalse(resp.context["can_edit"])
        self.assertTrue(resp.context["can_update"])

    def test_assignee_updates_progress_and_redirects(self):
        self.client.force_login(self.member)
        resp = self.client.post(f"/tasks/{self.task.pk}/progress/",
                                {"status": "in_progress", "progress": 40, "note": "进行中"})
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.task.refresh_from_db()
        self.assertEqual((self.task.status, self.task.progress), (TaskStatus.IN_PROGRESS, 40))
        self.assertEqual(ActivityLog.objects.filter(entity_type="task", entity_id=self.task.pk).latest("id").note, "进行中")

    def test_progress_next_my_redirect(self):
        self.client.force_login(self.member)
        resp = self.client.post(f"/tasks/{self.task.pk}/progress/",
                                {"status": "in_progress", "progress": 10, "note": "", "next": "my"})
        self.assertRedirects(resp, "/my-tasks/")

    def test_other_member_gets_403_on_progress(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(f"/tasks/{self.task.pk}/progress/",
                                          {"status": "in_progress", "progress": 10}).status_code, 403)

    def test_invalid_progress_shows_error_and_keeps_values(self):
        self.client.force_login(self.member)
        resp = self.client.post(f"/tasks/{self.task.pk}/progress/",
                                {"status": "in_progress", "progress": 150}, follow=True)
        self.assertContains(resp, "100")  # 表单错误提示包含上限 100
        self.task.refresh_from_db()
        self.assertEqual(self.task.progress, 0)

    def test_owner_edits_task_member_gets_403(self):
        url = f"/tasks/{self.task.pk}/edit/"
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(url, self._edit_data(title="改名")).status_code, 403)
        self.client.force_login(self.owner)
        resp = self.client.post(url, self._edit_data(title="新标题", assignee=self.other.pk, status="in_progress", progress=20))
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.task.refresh_from_db()
        self.assertEqual((self.task.title, self.task.assignee_id), ("新标题", self.other.pk))
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.other).exists())

    def test_owner_creates_other_task_and_member_gets_403(self):
        self.client.force_login(self.member)
        data = {"title": "x", "description": "", "goal": "", "assignee": "", "priority": "medium", "due_date": ""}
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/tasks/new/", data).status_code, 403)
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/tasks/new/",
                                {"title": "手动任务", "description": "", "goal": "", "assignee": self.member.pk,
                                 "priority": "high", "due_date": ""})
        t = Task.objects.get(initiative=self.init, title="手动任务")
        self.assertRedirects(resp, f"/tasks/{t.pk}/")
        self.assertEqual((t.kind, t.priority), (TaskKind.OTHER, "high"))

    def test_archived_initiative_blocks_owner_edit_page(self):
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(f"/tasks/{self.task.pk}/edit/").status_code, 403)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_task_detail -v 2`
Expected: FAIL

- [ ] **Step 3: 实现表单、视图、路由、模板**

`task_detail.html`：标题、类型/状态/优先级徽标、负责人、截止日期（逾期标签）、描述（`linebreaksbr`）；`can_update` 时渲染进展更新表单（POST `/tasks/{{ task.pk }}/progress/`，字段 `status/progress/note`，带 `{% csrf_token %}`）；`can_edit` 时"编辑"链接 `/tasks/{{ task.pk }}/edit/` 和完整编辑表单见 `task_form.html`；附件区块（本任务先留占位，Task 20 接入 `_attachments.html`）；时间线遍历 `timeline`（时间、`actor.label`、`summary`、`note`、`changes` 列表 old→new）。`task_form.html` 同时用于新建和编辑（根据是否有 `task` 显示标题"新建任务"/"编辑任务"）。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_task_detail -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/forms.py initiatives/views/tasks.py initiatives/urls.py initiatives/templates/initiatives/task_detail.html initiatives/templates/initiatives/task_form.html initiatives/tests/test_views_task_detail.py
git commit -m "feat: add task detail, edit, create and progress update pages"
```

---

### Task 18: 我的任务页面

**Files:**
- Modify: `initiatives/views/tasks.py`（追加 `my_tasks`）、`initiatives/urls.py`
- Create: `initiatives/templates/initiatives/my_tasks.html`
- Test: `initiatives/tests/test_views_my_tasks.py`

**Interfaces:**
- Consumes: Task 2 `Task.is_overdue/is_upcoming`；Task 17 `TaskProgressForm`
- Produces：
  - URL：`my_tasks` `/my-tasks/`（视图函数在 `initiatives.views.tasks`，`@login_required`）
  - `my_tasks(request)`：查询 `Task.objects.filter(assignee=request.user, initiative__is_archived=False).exclude(status=TaskStatus.CANCELLED).select_related("initiative", "goal", "meeting", "assignee")`；`show_all = request.GET.get("show") == "all"`，否则再 `.exclude(status=TaskStatus.DONE)`；按 `F("due_date").asc(nulls_last=True), "-created_at"` 排序；context：`overdue`（`is_overdue`）、`upcoming`（非 overdue 且 `is_upcoming`）、`other`（未完成未取消且既非 overdue 也非 upcoming）、`done`（status == DONE），`show_all`；模板每条未完成任务内联进展表单（`TaskProgressForm`，POST 到 `/tasks/<id>/progress/`，隐藏 `next` 值 `my`）
  - 取消任务、已归档专项任务永不出现

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_views_my_tasks.py`（要点）：

```python
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.initiatives import set_archived
from initiatives.services.tasks import create_task, update_task, update_task_progress


class MyTasksViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.me = User.objects.create_user(username="me", password="x")
        self.other = User.objects.create_user(username="other", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        today = timezone.localdate()
        self.t_overdue = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="逾期项",
                                     assignee=self.me, due_date=today - timedelta(days=1))
        update_task_progress(task=self.t_overdue, actor=self.me, status=TaskStatus.IN_PROGRESS, progress=30)
        self.t_upcoming = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="临期项",
                                      assignee=self.me, due_date=today + timedelta(days=1))
        self.t_other = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="普通项",
                                   assignee=self.me)
        self.t_done = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="完成项",
                                  assignee=self.me)
        update_task_progress(task=self.t_done, actor=self.me, status=TaskStatus.DONE, progress=100)
        self.t_cancelled = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="取消项",
                                       assignee=self.me)
        update_task(task=self.t_cancelled, actor=self.owner, status=TaskStatus.CANCELLED)
        create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="别人的任务", assignee=self.other)
        archived = Initiative.objects.create(name="归档", created_by=self.admin)
        Membership.objects.create(initiative=archived, user=self.owner, role=Role.OWNER)
        self.t_archived = create_task(initiative=archived, actor=self.owner, kind=TaskKind.OTHER, title="归档项",
                                      assignee=self.me)

    def _titles(self, tasks):
        return [t.title for t in tasks]

    def test_default_groups_and_exclusions(self):
        set_archived(initiative=self.t_archived.initiative, actor=self.admin, archived=True)
        self.client.force_login(self.me)
        resp = self.client.get("/my-tasks/")
        self.assertEqual(self._titles(resp.context["overdue"]), ["逾期项"])
        self.assertEqual(self._titles(resp.context["upcoming"]), ["临期项"])
        self.assertEqual(self._titles(resp.context["other"]), ["普通项"])
        self.assertEqual(resp.context["done"], [])
        self.assertNotContains(resp, "完成项")
        self.assertNotContains(resp, "取消项")
        self.assertNotContains(resp, "归档项")
        self.assertNotContains(resp, "别人的任务")

    def test_show_all_includes_done_only(self):
        self.client.force_login(self.me)
        resp = self.client.get("/my-tasks/?show=all")
        self.assertEqual(self._titles(resp.context["done"]), ["完成项"])
        self.assertNotContains(resp, "取消项")

    def test_inline_form_posts_with_next_my(self):
        self.client.force_login(self.me)
        resp = self.client.post(f"/tasks/{self.t_other.pk}/progress/",
                                {"status": "in_progress", "progress": 20, "note": "开始", "next": "my"})
        self.assertRedirects(resp, "/my-tasks/")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_my_tasks -v 2`
Expected: FAIL

- [ ] **Step 3: 实现视图、路由、模板**

`my_tasks.html`：标题；切换链接（默认/全部：`?show=all`）；四个分组标题"已逾期 / 即将到期 / 其他 / 已完成"（空组可省略或显示"无"）；每条显示任务标题链接 `/tasks/<id>/`、所属专项名、截止日期、状态/进度；未完成组（前三个）内联进展表单（POST `/tasks/{{ t.pk }}/progress/`，带 `next=my`、`{% csrf_token %}`，字段同 TaskProgressForm）。注意：模板里循环变量名不要与表单字段 `status` 冲突。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_my_tasks -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/views/tasks.py initiatives/urls.py initiatives/templates/initiatives/my_tasks.html initiatives/tests/test_views_my_tasks.py
git commit -m "feat: add my tasks page grouped by deadline"
```

---

### Task 19: 会议纪要页面

**Files:**
- Create: `initiatives/views/meetings.py`、`initiatives/templates/initiatives/meeting_list.html`、`meeting_detail.html`、`meeting_form.html`、`_leftover_rows.html`
- Modify: `initiatives/forms.py`（追加 `MeetingForm`）、`initiatives/urls.py`
- Test: `initiatives/tests/test_views_meetings.py`

**Interfaces:**
- Consumes: Task 8 `save_meeting`、`parse_leftover_rows`；`permissions.can_edit_initiative`；`active_user_queryset`
- Produces（`initiatives.forms.MeetingForm(forms.Form)`）：
  - `title` CharField(max_length=200)
  - `held_at` DateTimeField(widget=`DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")`, input_formats=`["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"]`)
  - `location` CharField(required=False, max_length=200)
  - `host` ModelChoiceField(required=False, queryset=`active_user_queryset()`)
  - `attendees` ModelMultipleChoiceField(required=False, queryset=`active_user_queryset()`)
  - `other_attendees` CharField(required=False)
  - `content` CharField(required=False, widget=Textarea(rows=4))
  - `conclusions` CharField(widget=Textarea(rows=4))
  - 表单 `data` 传给 `save_meeting` 的 `fields` 字典：`title, held_at, location, host, attendees(list), other_attendees, content, conclusions`
- Produces URLs：`meeting_list` `/initiatives/<int:pk>/meetings/`；`meeting_create` `/initiatives/<int:pk>/meetings/new/`；`meeting_detail` `/meetings/<int:pk>/`；`meeting_edit` `/meetings/<int:pk>/edit/`
- 视图（`initiatives.views.meetings`）：
  - `meeting_list(request, pk)`：context `initiative, meetings`（`initiative.meetings.select_related("host").order_by("-held_at", "-id")`）、`can_edit`
  - `meeting_detail(request, pk)`：context `meeting, initiative, leftover_tasks`（`meeting.leftover_tasks.select_related("assignee").order_by("id")`）、`can_edit`、`attachments=[]` 占位
  - `meeting_create(request, pk)`：`can_edit_initiative(request.user, initiative)` else `PermissionDenied`（GET/POST 都检查）；POST 时 `form = MeetingForm(request.POST)`；若 form 有效再 `parse_leftover_rows`（`ValidationError` 用 `form.add_error(None, e)` 转成表单错误）；都通过则 `save_meeting(actor=request.user, initiative=initiative, fields=..., leftovers=rows)`，`messages.success`，`redirect("meeting_detail", pk=meeting.pk)`；模板 context：`form, initiative, meeting=None, leftover_rows=[]`
  - `meeting_edit(request, pk)`：`meeting = get_object_or_404(Meeting, pk=pk)`；`can_edit_initiative(request.user, meeting.initiative)` else `PermissionDenied`；GET 用 `MeetingForm(initial=...)`，`leftover_rows` 为现有 `meeting.leftover_tasks.all()` 转换的 dict（键 `id,title,description,assignee_id,due_date`）；POST 同 create（`save_meeting(..., meeting=meeting, ...)`；`save_meeting` 抛 `ValidationError` 时 `form.add_error(None, e)` 并重新渲染 200）；成功 `redirect("meeting_detail", pk=meeting.pk)`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_views_meetings.py`（要点）：

```python
from django.test import TestCase
from accounts.models import User
from initiatives.models import Initiative, Meeting, Membership, Role, Task, TaskKind, TaskStatus
from initiatives.services.initiatives import create_initiative
from initiatives.services.meetings import save_meeting
from initiatives.services.tasks import update_task_progress


class MeetingViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def _post(self, **over):
        data = {"title": "启动会", "held_at": "2026-12-01T09:30", "location": "3楼", "host": self.owner.pk,
                "attendees": [self.owner.pk, self.member.pk], "other_attendees": "", "content": "正文",
                "conclusions": "结论1",
                "leftover_id": [""], "leftover_title": ["补充方案"], "leftover_description": [""],
                "leftover_assignee": [str(self.member.pk)], "leftover_due_date": ["2027-01-10"]}
        data.update(over)
        return data

    def test_owner_creates_meeting_with_leftover_and_sees_detail(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post())
        m = Meeting.objects.get(initiative=self.init, title="启动会")
        self.assertRedirects(resp, f"/meetings/{m.pk}/")
        self.assertEqual(m.leftover_tasks.get().kind, TaskKind.LEFTOVER)
        resp = self.client.get(f"/meetings/{m.pk}/")
        self.assertContains(resp, "结论1")
        self.assertContains(resp, "补充方案")
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/meetings/").status_code, 200)

    def test_member_cannot_create_or_edit(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(f"/initiatives/{self.init.pk}/meetings/new/").status_code, 403)
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post()).status_code, 403)

    def test_edit_updates_leftover_and_adds_new_without_resetting_progress(self):
        self.client.force_login(self.owner)
        self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post())
        m = Meeting.objects.get(initiative=self.init, title="启动会")
        t = m.leftover_tasks.get()
        update_task_progress(task=t, actor=self.member, status=TaskStatus.IN_PROGRESS, progress=50)
        data = self._post(conclusions="结论2",
                          leftover_id=[str(t.pk), ""], leftover_title=["修改后", "新增项"],
                          leftover_description=["", ""], leftover_assignee=["", ""], leftover_due_date=["", ""])
        resp = self.client.post(f"/meetings/{m.pk}/edit/", data)
        self.assertRedirects(resp, f"/meetings/{m.pk}/")
        t.refresh_from_db()
        self.assertEqual((t.title, t.progress, t.status, t.assignee_id), ("修改后", 50, TaskStatus.IN_PROGRESS, None))
        self.assertEqual(m.leftover_tasks.count(), 2)

    def test_foreign_leftover_id_rerenders_with_error(self):
        self.client.force_login(self.owner)
        self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post(title="另一场"))
        foreign = Meeting.objects.get(title="另一场").leftover_tasks.get()
        data = self._post(leftover_id=["", str(foreign.pk)], leftover_title=["新行", "偷改"])
        resp = self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", data)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Task.objects.filter(title="新行").exists())
        foreign.refresh_from_db()
        self.assertEqual(foreign.title, "补充方案")

    def test_blank_conclusions_or_bad_leftover_row_shows_form_error(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/meetings/new/", self._post(conclusions=""))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Meeting.objects.count(), 0)
        resp = self.client.post(f"/initiatives/{self.init.pk}/meetings/new/",
                                self._post(leftover_id=[str(999999)], leftover_title=["x"], leftover_description=[""],
                                           leftover_assignee=[""], leftover_due_date=[""]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Meeting.objects.count(), 0)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_meetings -v 2`
Expected: FAIL

- [ ] **Step 3: 实现表单、视图、路由、模板**

`meeting_form.html`：`form` 字段手写（`held_at` 值为 `form.held_at.value|date:"Y-m-d\TH:i"` 或直接用 widget 渲染 `{{ form.held_at }}`）；遗留事项行通过 `{% include "initiatives/_leftover_rows.html" %}` 渲染：现有行（含隐藏 `leftover_id`）各字段名为 `leftover_title/leftover_description/leftover_assignee/leftover_due_date`；末尾放 `<template id="leftover-row-template">` 一行空行（`leftover_id` 空），"添加遗留事项"按钮用内联 `<script>` 克隆模板追加到容器；提交按钮。`meeting_detail.html`：主题、时间（`date:"Y-m-d H:i"`）、地点、主持人、参会人（`meeting.attendees.all` 用 `join` 或循环 `a.label`）、其他参会人、纪要正文、会议结论、遗留事项表（标题链接 `/tasks/<id>/`、负责人、状态、进度%、截止日期、逾期标签）、`can_edit` 时"编辑"链接 `/meetings/{{ meeting.pk }}/edit/`；附件区块占位（Task 20 接入）。`meeting_list.html`：表格主题（链接详情）、时间、主持人、`can_edit` 时"新建会议"链接 `/initiatives/{{ initiative.pk }}/meetings/new/`。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_meetings -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/views/meetings.py initiatives/forms.py initiatives/urls.py initiatives/templates/initiatives/meeting_list.html initiatives/templates/initiatives/meeting_detail.html initiatives/templates/initiatives/meeting_form.html initiatives/templates/initiatives/_leftover_rows.html initiatives/tests/test_views_meetings.py
git commit -m "feat: add meeting minutes pages with leftover task rows"
```

---

### Task 20: 附件上传、下载、删除页面与接入详情页

**Files:**
- Create: `initiatives/views/attachments.py`、`initiatives/templates/initiatives/_attachments.html`
- Modify: `initiatives/views/initiatives.py`、`initiatives/views/tasks.py`、`initiatives/views/meetings.py`（详情页补 `attachments` 与权限上下文）、`initiatives/templates/initiatives/initiative_detail.html`、`task_detail.html`、`meeting_detail.html`（把占位替换为 include）、`initiatives/urls.py`
- Test: `initiatives/tests/test_views_attachments.py`

**Interfaces:**
- Consumes: Task 9 `resolve_target/add_attachment/delete_attachment`；Task 3 `can_delete_attachment`
- Produces：
  - URL：`attachment_upload` `/attachments/<str:target_type>/<int:object_id>/upload/`（POST，multipart，字段名 `file`）；`attachment_download` `/attachments/<int:pk>/download/`（GET）；`attachment_delete` `/attachments/<int:pk>/delete/`（POST）
  - 视图（`initiatives.views.attachments`，均 `@login_required`）：
    - `attachment_upload(request, target_type, object_id)`：POST only；`target = resolve_target(...)`，None → `Http404`；无 `"file"` 字段 → `messages.error(request, "请选择文件")`；否则 `try: add_attachment(...) except ValidationError as e: messages.error(request, e.messages[0])` + `else: messages.success(request, "附件已上传")`；redirect 回 target 详情（Initiative→`initiative_detail`，Meeting→`meeting_detail`，Task→`task_detail`）
    - `attachment_download(request, pk)`：`attachment = get_object_or_404(Attachment, pk=pk)`；返回 `FileResponse(attachment.file.open("rb"), as_attachment=True, filename=attachment.original_name, content_type=attachment.mime_type or "application/octet-stream")`
    - `attachment_delete(request, pk)`：POST only；`attachment = get_object_or_404(Attachment, pk=pk)`；记录 `target = attachment.target` 后调 `delete_attachment(actor=request.user, attachment=attachment)`（`PermissionDenied` 不捕获 → 403）；`messages.success(request, "附件已移除")`；redirect 回 target 详情
  - 详情视图统一新增 context：`attachments = [{"attachment": a, "can_delete": can_delete_attachment(request.user, a)} for a in 该对象的附件]`、`can_upload_attachment = can_upload_attachment(request.user, target)`、`attachment_target_type`（`"initiative" | "task" | "meeting"`）、`attachment_target_id = target.pk`；附件 queryset：`Attachment.objects.filter(content_type=ContentType.objects.get_for_model(target), object_id=target.pk).select_related("uploaded_by").order_by("-uploaded_at")`
  - `_attachments.html`：遍历 `attachments`：`original_name` 链接到 `/attachments/{{ a.attachment.pk }}/download/`、上传人、大小、时间，`a.can_delete` 时删除表单 POST `/attachments/{{ a.attachment.pk }}/delete/`；`can_upload_attachment` 时上传表单 `<form method="post" enctype="multipart/form-data" action="/attachments/{{ attachment_target_type }}/{{ attachment_target_id }}/upload/">` 含 `<input type="file" name="file">`

- [ ] **Step 1: 写失败测试**

`initiatives/tests/test_views_attachments.py`（要点）：

```python
import shutil
import tempfile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from accounts.models import User
from initiatives.models import Attachment, Membership, Role
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.tasks import create_task, update_task
from initiatives.models import TaskKind, TaskStatus


class AttachmentViewTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.override = override_settings(MEDIA_ROOT=self.tmp, ATTACHMENT_MAX_MB=1)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.other = User.objects.create_user(username="other", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        Membership.objects.create(initiative=self.init, user=self.other, role=Role.MEMBER)
        self.task = create_task(initiative=self.init, actor=self.owner, kind=TaskKind.OTHER, title="t", assignee=self.member)

    def _upload(self, client, target_type="task", obj_id=None, name="材料.txt", content=b"hello"):
        f = SimpleUploadedFile(name, content, content_type="text/plain")
        return client.post(f"/attachments/{target_type}/{obj_id or self.task.pk}/upload/", {"file": f})

    def test_member_uploads_to_own_task_and_downloads(self):
        self.client.force_login(self.member)
        resp = self._upload(self.client)
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        att = Attachment.objects.get()
        resp = self.client.get(f"/attachments/{att.pk}/download/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp["Content-Disposition"])
        self.assertEqual(b"".join(resp.streaming_content), b"hello")
        page = self.client.get(f"/tasks/{self.task.pk}/")
        self.assertContains(page, "材料.txt")

    def test_download_requires_login_but_any_logged_in_user_can_download(self):
        self.client.force_login(self.member)
        self._upload(self.client)
        att = Attachment.objects.get()
        self.client.logout()
        self.assertEqual(self.client.get(f"/attachments/{att.pk}/download/").status_code, 302)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(f"/attachments/{att.pk}/download/").status_code, 200)

    def test_delete_permissions_and_redirect(self):
        self.client.force_login(self.member)
        self._upload(self.client)
        att = Attachment.objects.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(f"/attachments/{att.pk}/delete/").status_code, 403)
        self.client.force_login(self.member)
        resp = self.client.post(f"/attachments/{att.pk}/delete/")
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.assertFalse(Attachment.objects.filter(pk=att.pk).exists())

    def test_archived_allows_download_but_blocks_upload(self):
        self.client.force_login(self.owner)
        self._upload(self.client)
        att = Attachment.objects.get()
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(f"/attachments/{att.pk}/download/").status_code, 200)
        self.assertEqual(self._upload(self.client, name="b.txt").status_code, 403)

    def test_upload_without_file_and_oversize_show_errors(self):
        self.client.force_login(self.member)
        resp = self.client.post(f"/attachments/task/{self.task.pk}/upload/", {}, follow=True)
        self.assertContains(resp, "请选择文件")
        resp = self._upload(self.client, name="big.bin", content=b"x" * (1024 * 1024 + 1))
        self.assertRedirects(resp, f"/tasks/{self.task.pk}/")
        self.assertEqual(Attachment.objects.count(), 0)

    def test_meeting_and_initiative_detail_pages_render_upload_form_for_owner(self):
        self.client.force_login(self.owner)
        initiative_page = self.client.get(f"/initiatives/{self.init.pk}/")
        self.assertContains(initiative_page, f"/attachments/initiative/{self.init.pk}/upload/")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_attachments -v 2`
Expected: FAIL

- [ ] **Step 3: 实现附件视图、路由，并把三个详情视图与模板接上**

三个详情视图（Task 13/17/19 的函数）按 Interfaces 补上下文（删除原来 `attachments=[]` 的占位）；三个详情模板把附件占位替换为 `{% include "initiatives/_attachments.html" %}`。`attachment_download` 对已归档专项仍允许（只要求登录）。

- [ ] **Step 4: 运行测试确认通过（并回归相关视图测试）**

Run: `.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_attachments initiatives.tests.test_views_initiatives initiatives.tests.test_views_task_detail initiatives.tests.test_views_meetings -v 2`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add initiatives/views/attachments.py initiatives/views/initiatives.py initiatives/views/tasks.py initiatives/views/meetings.py initiatives/urls.py initiatives/templates/initiatives/_attachments.html initiatives/templates/initiatives/initiative_detail.html initiatives/templates/initiatives/task_detail.html initiatives/templates/initiatives/meeting_detail.html initiatives/tests/test_views_attachments.py
git commit -m "feat: add attachment upload, download and delete views"
```

---

### Task 21: 部署配置、README 与全量验证

**Files:**
- Create: `deploy/gunicorn.conf.py`、`deploy/specialmgmt.service`、`deploy/nginx.conf`、`deploy/crontab.example`、`README.md`
- Modify: `.env.example`（核对与 settings 中所有 env 名一致，补 `EMAIL_BACKEND` 可选注释行）

**Interfaces:**
- Consumes: 前面全部任务
- Produces: Linux 无 Docker 部署所需示例文件与说明；无新代码接口

- [ ] **Step 1: 写部署文件与 README**

`deploy/gunicorn.conf.py`：`bind = "127.0.0.1:8000"`、`workers = 3`、`timeout = 60`、`accesslog = "-"`、`errorlog = "-"`。

`deploy/specialmgmt.service`：`[Unit]`（`Description=SpecialMgmt`、`After=network.target`）、`[Service]`（`User=specialmgmt`、`WorkingDirectory=/opt/specialmgmt`、`EnvironmentFile=/opt/specialmgmt/.env`、`ExecStart=/opt/specialmgmt/.venv/bin/gunicorn -c deploy/gunicorn.conf.py specialmgmt.wsgi:application`、`Restart=on-failure`）、`[Install]`（`WantedBy=multi-user.target`）。

`deploy/nginx.conf`：`server { listen 80; server_name _; client_max_body_size 25m; location /static/ { alias /opt/specialmgmt/staticfiles/; } location / { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for; proxy_set_header X-Forwarded-Proto $scheme; } }`（不配置 `/media/` 直出）。

`deploy/crontab.example`：每天 08:30 `cd /opt/specialmgmt && .venv/bin/python manage.py send_reminders >> /var/log/specialmgmt-reminders.log 2>&1`；可选每天 07:00 `sync_ldap_users`；每天 02:30 备份 SQLite（`sqlite3 data/db.sqlite3 ".backup 'backup/db-$(date +\%F).sqlite3'"`）与 `tar` 备份 `media/`（注释说明）。

`README.md`：项目简介；本地开发步骤（venv、`pip install -r requirements.txt`、复制 `.env.example` 为 `.env`、`migrate`、`createsuperuser`、`runserver`、`manage.py test`）；Linux 部署步骤（系统包 `python3-venv build-essential libldap2-dev libsasl2-dev`、`pip install -r requirements.txt -r requirements-ldap.txt`、migrate/collectstatic/createsuperuser、systemd、nginx、cron）；配置项表（含 LDAP 如何启用与 `sync_ldap_users`）；角色与权限简述。

- [ ] **Step 2: 全量验证**

Run:
```bash
.venv/Scripts/python.exe manage.py check
.venv/Scripts/python.exe manage.py makemigrations --check --dry-run
.venv/Scripts/python.exe manage.py test -v 2
```
Expected: `check` 输出 `System check identified no issues (0 silenced).`；`makemigrations --check` 输出 `No changes detected`；测试全绿（`accounts.tests.test_ldap` 里 collision backend 一项在 Windows 上为 skipped）。

- [ ] **Step 3: 提交**

```bash
git add deploy README.md .env.example
git commit -m "chore: add Linux deployment configs and README"
```

---

## 完成定义

- 全部 21 个任务提交完成，`.venv/Scripts/python.exe manage.py test -v 2` 全部通过（Windows 下 LDAP 后端碰撞测试 skipped 属预期）。
- `manage.py check` 与 `makemigrations --check --dry-run` 无问题。
- 对照设计文档 §8 的每个路径均可用；对照 §6 权限矩阵，越权写操作均返回 403；对照 §13 测试重点每条都有对应测试。
- 未 push 到 GitHub；是否 push 由用户决定。
