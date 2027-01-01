# Flask 3.x + Jinja2 Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在保留现有 Django 应用可运行的前提下，新建 `flask_app/` 完成 SpecialMgmt 的 Flask 3.x + Jinja2 功能对等重写、数据迁移演练与切换，最终替换 Django 部署。

**Architecture:** 迁移期采用并行包：新代码全部位于 `flask_app/`（app factory、models、services、blueprints、Jinja2 模板），复用现有 `static/` 资源；根目录 `migrations/` 存 Alembic 版本，`flask_tests/` 存 pytest 测试。旧 Django 代码与 `data/db.sqlite3` 不动，供对照与回滚；切换时使用新的 SQLite 数据库与 `flask_app.wsgi:app` 部署，验收后删除 Django 栈。聊天工具通知在功能对等上线后另案实施。

**Tech Stack:** Python 3.12, Flask==3.1.3, Jinja2, SQLAlchemy 2.x (via Flask-SQLAlchemy==3.1.1), Alembic (via Flask-Migrate==4.1.0), Flask-Login==0.6.3, Flask-WTF==1.3.0, WTForms, Flask-Mail==0.10.0, Flask-Admin==2.2.2, Pillow==11.1.0, openpyxl==3.1.5, gunicorn==27.0.1, pytest==9.2.0, python-ldap (optional Linux).

**Spec:** `docs/superpowers/specs/2027-01-01-flask-migration-design.md`

## Global Constraints

- 迁移期不改动现有 Django 业务代码、模板、迁移与 `data/db.sqlite3`；新 Flask 代码只写 `flask_app/`、`migrations/`、`flask_tests/`、`deploy/`（切换阶段）及文档。
- 保持现有 URL 路径、AJAX JSON 字段、HTML `data-*` 属性、multipart 字段名（附件 `file`、图片 `images`）和 Precision Instrument CSS/JS 契约；不引入外网 CDN/字体。
- 数据库继续 SQLite；保留 Django `pbkdf2_sha256` 密码哈希兼容登录；配置继续以 `config.ini` 为准并由 `/manage/config/` 管理。
- 权限规则与现有 `initiatives/services/permissions.py` 等价；归档专项冻结只读；`is_staff` 是系统管理员。
- 迁移期使用独立测试/演练数据库（如 `data/flask.sqlite3`），不得写入正式 `data/db.sqlite3`；切换为维护窗口一次性切换，不双写。
- 聊天工具通知（自研聊天/应用消息私聊/`[chat]` 配置/投递 Outbox）为功能对等后的下一阶段，本计划只预留配置扩展点。
- 每个任务结束前运行该任务测试并提交；所有测试不得访问外网。

## Review Focus

- **Django 密码与 LDAP 冲突**：迁移后的本地用户（含 `pbkdf2_sha256` 哈希与不可用密码 `!`）可登录；LDAP 不可用或同名本地账号存在时行为与 Django 一致（Task 3/16）。
- **迁移数据与文件孤儿**：主键/外键/多对多/JSON/时间/附件 `target_type` 映射正确；源库只读；迁移失败不污染目标库；媒体文件缺失在报告可见（Task 2/16）。
- **权限回归**：匿名/其他登录用户/Member/Owner/管理员/归档专项/已取消任务在任务进展、编辑、附件、图片预览/删除、评论、成员管理等矩阵与 Django 一致（Task 5/7–13）。
- **前端契约漂移**：任务抽屉/进展/评论/关注/提醒/附件/图片 Lightbox/看板拖拽/日历/自动筛选/草稿在 Flask 路由下保持同一 JSON、HTML 结构和 CSRF 字段名 `csrfmiddlewaretoken`（Task 7–12/17）。
- **提醒/图片/邮件副作用**：重复发送去重、截止日 18:00 与 Asia/Shanghai、默认提醒与自定义提醒互斥规则、图片伪装格式拒绝、事务回滚清理原图/缩略图保持不回归（Task 11/12/16）。

---

### Task 1: Flask 应用骨架、配置加载与测试基础

**Files:**
- Modify: `requirements.txt`（迁移期新增 Flask 依赖，暂保留 Django 以支持对照/回滚；最终任务再移除）
- Create: `flask_app/__init__.py`
- Create: `flask_app/config.py`
- Create: `flask_app/extensions.py`
- Create: `flask_app/filters.py`
- Create: `flask_app/templates/base.html`（最小占位，后续任务替换）
- Create: `flask_tests/conftest.py`
- Test: `flask_tests/test_app_factory.py`, `flask_tests/test_config.py`

**Interfaces:**
- Produces:
  - `create_app(config_object=None) -> Flask`：加载 `config.ini`，注册扩展、Jinja filters、错误处理、blueprints
  - `Config.from_ini(path=None) -> Config`：读取 `[django]/[email]/[ldap]`，提供 `SECRET_KEY/DEBUG/ALLOWED_HOSTS/SITE_URL/SQLITE_PATH/MEDIA_ROOT/ATTACHMENT_MAX_MB/IMAGE_MAX_MB/REMINDER_DAYS_BEFORE/EMAIL_*/LDAP_*` 与默认值
  - `flask_app.extensions.db`（Flask-SQLAlchemy）、`migrate`、`login_manager`、`csrf`、`mail`
  - `init_app(app)` 注册扩展；`WTF_CSRF_FIELD_NAME = "csrfmiddlewaretoken"`
  - Jinja filters：`highlight_activity`, `highlight_mentions`, `relative_time`（与 `initiatives/templatetags/initiative_extras.py` 同语义）

- [ ] **Step 1: 写失败测试** `test_app_factory.py` / `test_config.py`：
  - `create_app({"TESTING": True, "SQLITE_PATH": tmp_path/"app.sqlite3"})` 返回 Flask 实例，静态路径指向现有 `static/`，模板目录指向 `flask_app/templates/`；
  - 默认配置与 `specialmgmt/settings.py` 默认值一致（`ATTACHMENT_MAX_MB=20`, `IMAGE_MAX_MB=5`, `REMINDER_DAYS_BEFORE=3`, `EMAIL_ENABLED=False`, `LDAP_ENABLED=False`）；
  - `config.ini` 中布尔/整数/路径解析正确，环境变量/测试字典覆盖生效；
  - `highlight_activity` 转义 HTML 并包裹 `「实体」`/百分比/日期；`highlight_mentions` 转义并包裹 `@提及`；`relative_time` 对刚刚/分钟/小时/昨天/跨年输出与现有测试一致。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_app_factory.py flask_tests/test_config.py -q`  
Expected: FAIL（`flask_app` 不存在）

- [ ] **Step 3: 实现骨架**

在 `requirements.txt` 增加 Flask 生态依赖；实现 `Config`、extensions、filters、最小 `create_app`；`conftest.py` 提供 `app`/`client`/`db_session` fixtures，测试数据库使用临时 SQLite 文件。`init_app` 注册 `CSRFProtect`；配置 `SESSION_COOKIE_HTTPONLY=True`、`SESSION_COOKIE_SAMESITE="Lax"`。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_app_factory.py flask_tests/test_config.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add requirements.txt flask_app/__init__.py flask_app/config.py flask_app/extensions.py flask_app/filters.py flask_app/templates/base.html flask_tests/conftest.py flask_tests/test_app_factory.py flask_tests/test_config.py
git commit -m "feat(flask): scaffold app factory, config and test harness"
```

---

### Task 2: SQLAlchemy 数据模型与 Alembic 基线

**Files:**
- Create: `flask_app/models/__init__.py`, `flask_app/models/accounts.py`, `flask_app/models/initiatives.py`
- Create: `migrations/`（Flask-Migrate init 生成）
- Test: `flask_tests/test_models.py`

**Interfaces:**
- Consumes: Task 1 的 `db` 扩展
- Produces（表名与字段）：
  - `User`: `id, username(unique), password, first_name, last_name, email, is_staff, is_active, is_superuser, last_login, date_joined, display_name, name, department, is_ldap`，属性 `label`（`name or display_name or username`）
  - `Membership`: `initiative_id, user_id, role(owner|member), created_at`，唯一 `(initiative_id,user_id)`
  - `Initiative`: `name, background, start_date, end_date, is_archived, created_by_id, created_at, updated_at`
  - `Goal`: `initiative_id, title, description, sort_order, created_by_id, created_at, updated_at`
  - `Meeting`: `initiative_id, title, held_at, location, host_id, other_attendees, content, conclusions, created_by_id, updated_by_id, created_at, updated_at`，`attendees` M2M → `meeting_attendees`
  - `Task`: `initiative_id, kind, goal_id, meeting_id, title, description, assignee_id, status, progress, priority, due_date, created_by_id, created_at, updated_at, completed_at, overdue_reminded_on`，`watchers` M2M → `task_watchers`
  - `TaskReminder`: `task_id, offset_minutes, remind_at, sent_at, created_by_id, created_at`，CHECK (`offset_minutes` 与 `remind_at` 至少一个非空)
  - `TaskComment`: `task_id, author_id, parent_id, content, created_at, updated_at`
  - `Attachment`: `target_type(initiative|meeting|task|activity_log|comment), target_id, file, thumbnail, original_name, size, mime_type, uploaded_by_id, uploaded_at, is_image, width, height`，索引 `(target_type,target_id)`；属性 `target` 通过 resolver 返回
  - `ActivityLog`: `initiative_id, entity_type, entity_id, actor_id, action, summary, changes(JSON), note, created_at`
  - 枚举字符串值与原 Django 完全一致：`owner/member`、`subgoal/leftover/other`、`not_started/in_progress/done/cancelled`、`high/medium/low`

- [ ] **Step 1: 写失败测试** `test_models.py`：
  - 创建上述模型并断言字段默认值/关系/唯一约束/级联行为（删除 Initiative 级联 Task/Goal/Meeting/Membership；删除 Task 级联 Comment/Reminder，`ActivityLog` 保留）；
  - 创建违反 `TaskReminder` 二选一约束的记录抛 `IntegrityError`；
  - `Task.watchers`、`Meeting.attendees` 多对多可读写；`User.label` 回退规则正确；
  - `flask --app flask_app db upgrade`（在测试 app 上执行）可从空库创建全部表。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_models.py -q`  
Expected: FAIL（模型/迁移不存在）

- [ ] **Step 3: 实现模型与初始迁移**

定义 SQLAlchemy 2.x Declarative 模型与约束；初始化 Flask-Migrate，生成初始 Alembic revision；确认 `upgrade()` 在临时 SQLite 成功。不要复制 Django 的 `auth_*`/`contenttypes` 系统表。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_models.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/models migrations flask_tests/test_models.py
git commit -m "feat(flask): add SQLAlchemy models and Alembic baseline"
```

---

### Task 3: 认证、Django 密码兼容与 LDAP 登录

**Files:**
- Create: `flask_app/services/accounts.py`（LDAP/密码同步逻辑移植）
- Create: `flask_app/views/auth.py`
- Create: `flask_app/views/users.py`
- Create: `flask_app/templates/registration/login.html`
- Create: `flask_app/templates/accounts/user_list.html`
- Test: `flask_tests/test_auth.py`, `flask_tests/test_ldap.py`, `flask_tests/test_user_management.py`

**Interfaces:**
- Consumes: Task 2 `User`
- Produces:
  - `verify_password(user, password) -> bool`（兼容 `pbkdf2_sha256$iterations$salt$hash`，`!` 开头不可用）
  - `authenticate_local(username, password) -> User | None`（`is_ldap=True` 禁止本地密码）
  - `authenticate_ldap(username, password) -> User | None`（保留同名本地账号冲突拒绝策略）
  - `sync_ldap_users(searcher=None) -> dict`、`add_ldap_user(username, searcher=None) -> tuple[User,bool]`
  - 路由：`GET/POST /login/`（name `auth.login`）、`POST /logout/`（`auth.logout`）、`GET /manage/users/`、`POST /manage/users/add-ldap/`、`POST /manage/users/sync-ldap/`
  - Flask-Login `login_required` 重定向 `next` 安全校验；`is_staff` 用户管理页权限

- [ ] **Step 1: 写失败测试**：
  - 本地用户可登录；Django 测试向量 `pbkdf2_sha256$390000$salt$...` 密码校验通过；错误密码失败；
  - LDAP 用户不可用本地密码登录；本地同名账号存在时 mock LDAP 登录被拒绝；`LDAP_ENABLED=false` 时仅本地可用；
  - 登录后访问受保护页面成功，匿名 302 到 `/login/?next=...`；开放重定向 `next=//evil` 被忽略；
  - 用户列表/添加 LDAP/同步（mock searcher）权限：仅 staff 可操作；同步冲突不覆盖本地账号。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_auth.py flask_tests/test_ldap.py flask_tests/test_user_management.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现认证与用户管理**

实现密码兼容校验器、Flask-Login user_loader、`/login/`/`/logout/`、用户管理蓝图与模板；LDAP 逻辑从 `accounts/ldap_sync.py` 与 `accounts/backends.py` 移植（python-ldap 延迟导入，测试可 mock）。`login.html` 沿用现有 Precision Instrument 分栏登录页结构与中文文案。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_auth.py flask_tests/test_ldap.py flask_tests/test_user_management.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/services/accounts.py flask_app/views/auth.py flask_app/views/users.py flask_app/templates/registration/login.html flask_app/templates/accounts/user_list.html flask_tests/test_auth.py flask_tests/test_ldap.py flask_tests/test_user_management.py
git commit -m "feat(flask): port local/LDAP auth and user management"
```

---

### Task 4: 配置管理页 `/manage/config/`

**Files:**
- Create: `flask_app/config_store.py`（从 `specialmgmt/config_store.py` 移植）
- Create: `flask_app/views/config.py`
- Create: `flask_app/forms/config_forms.py`
- Create: `flask_app/templates/manage/config_form.html`
- Test: `flask_tests/test_config_page.py`

**Interfaces:**
- Consumes: Task 1 的 `Config`，Task 3 的登录/staff 权限
- Produces:
  - `SECTIONS`（django/email/ldap 现有字段与中文标签/help/kind/bounds 完整保留；可扩展 `[chat]` section）
  - `read_values(path=None) -> dict`、`write_values(values, path=None)`（保留原注释策略按现有实现、原子写、文件权限收紧）
  - `ConfigForm`（bool/int/secret/list/url 校验；secret 留空保持不变、可清除非 SECRET_KEY 密钥）
  - 路由：`GET/POST /manage/config/`，仅 `is_staff` 可访问，保存 flash "配置已保存到 config.ini，重启服务后生效。"

- [ ] **Step 1: 写失败测试**（迁移 `specialmgmt/tests/test_config.py` 断言）：
  - 非 staff 用户 GET/POST `/manage/config/` 返回 403；
  - staff 可读取全部字段与中文标签；secret 渲染不回显明文、有占位符；POST 留空 secret 不覆盖旧值；
  - 非法整数范围、URL 格式、换行注入被拒绝并显示中文错误；
  - 合法保存后 `config.ini` 保留其他未编辑字段，原子替换后文件内容正确。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_config_page.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现配置存储、表单与页面**

移植 `config_store.py`、表单字段生成与模板；路由接入 staff 检查与 CSRF。模板复用现有 `templates/manage/config_form.html` 结构并改 Jinja2 语法。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_config_page.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/config_store.py flask_app/views/config.py flask_app/forms/config_forms.py flask_app/templates/manage/config_form.html flask_tests/test_config_page.py
git commit -m "feat(flask): port config.ini management page"
```

---

### Task 5: 权限规则、目标解析与公共查询服务

**Files:**
- Create: `flask_app/services/permissions.py`
- Create: `flask_app/services/progress.py`
- Create: `flask_app/services/history.py`
- Create: `flask_app/services/attachments.py`（先实现目标解析/条目构建 helper，文件上传在 Task 12 完整实现）
- Test: `flask_tests/test_permissions.py`, `flask_tests/test_progress.py`, `flask_tests/test_history.py`

**Interfaces:**
- Produces（与现有函数名保持一致的 SQLAlchemy 版本）：
  - `is_system_admin(user)`, `get_role(user, initiative)`, `is_owner(user, initiative)`, `can_edit_initiative`, `can_toggle_archive`, `can_edit_task`, `can_update_task_progress`, `can_upload_attachment`, `can_delete_attachment`
  - `resolve_task_for_target(target)`, `_initiative_of(target)`
  - `goal_progress(goal)`, `initiative_progress(initiative)`, `task_stats(initiative)`
  - `log_activity(...)`（返回 ActivityLog 记录；`changes` 为 list/dict JSON）
  - `human_diff(old, new, labels) -> list[dict]`
  - `attachment_items_for_target(target, actor, limit=None) -> tuple[list[dict], int]`

- [ ] **Step 1: 写失败测试**（对应迁移现有 `test_permissions.py`/`test_progress.py`/`test_history.py` 全部断言）：
  - 角色矩阵：匿名、outsider、Member、Owner、staff；归档后所有编辑为 False 但 staff 可 toggle archive；
  - 任务进展权限：owner/staff/assignee 可，cancelled/archived 不可；附件上传/删除权限覆盖 Task/ActivityLog/TaskComment（含任务转派后进展图片上传者仍可删除）；
  - 目标/专项进度四舍五入、跳过空目标与取消任务；task_stats keys 与计数；
  - `human_diff` 中文字段名与 change 列表输出。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_permissions.py flask_tests/test_progress.py flask_tests/test_history.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现服务**

按现有 `initiatives/services/{permissions,progress,history}.py` 逻辑移植；SQLAlchemy 查询使用 `select()`/`session.get()`；不使用 Flask request，只接受显式参数。`attachment_items_for_target` 统一构建 `attachment/is_image/preview_url/download_url/can_delete`。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_permissions.py flask_tests/test_progress.py flask_tests/test_history.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/services/permissions.py flask_app/services/progress.py flask_app/services/history.py flask_app/services/attachments.py flask_tests/test_permissions.py flask_tests/test_progress.py flask_tests/test_history.py
git commit -m "feat(flask): port permissions, progress and history services"
```

---

### Task 6: 专项、成员、目标、会议服务层

**Files:**
- Create: `flask_app/services/initiatives.py`, `flask_app/services/members.py`, `flask_app/services/goals.py`, `flask_app/services/meetings.py`
- Test: `flask_tests/test_initiatives_service.py`, `flask_tests/test_members_service.py`, `flask_tests/test_goals_service.py`, `flask_tests/test_goal_deletion.py`, `flask_tests/test_meetings_service.py`

**Interfaces:**
- Consumes: Task 2 models、Task 5 permissions/history
- Produces：从现有同名服务移植的函数：
  - `create_initiative/update_initiative/update_owners/set_archived`
  - `add_member/remove_member`（Owner 不可通过成员页移除；移除成员不改任务负责人）
  - `create_goal/update_goal/delete_goal(..., delete_subgoals)` / `delete_subgoal`
  - `create_meeting/update_meeting/save_meeting`（遗留事项 → Task，关联目标时 kind=subgoal；删除/更新遗留事项行逻辑）
  - 归档冻结校验、所有写操作带 `log_activity`，删除目标/子目标清理 Task/ActivityLog/TaskComment 附件记录及原图/缩略图文件

- [ ] **Step 1: 写失败测试**：逐项迁移现有 5 个服务测试模块断言，并补充事务回滚测试（模拟日志写入失败不留下半条业务数据/附件文件）。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_initiatives_service.py flask_tests/test_members_service.py flask_tests/test_goals_service.py flask_tests/test_goal_deletion.py flask_tests/test_meetings_service.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现四个服务模块**

保持现有中文校验错误与返回结构；SQLAlchemy `session.begin()` 事务；`delete_goal/delete_subgoal` 复用 Task 5 的附件清理 helper。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_initiatives_service.py flask_tests/test_members_service.py flask_tests/test_goals_service.py flask_tests/test_goal_deletion.py flask_tests/test_meetings_service.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/services/initiatives.py flask_app/services/members.py flask_app/services/goals.py flask_app/services/meetings.py flask_tests/test_initiatives_service.py flask_tests/test_members_service.py flask_tests/test_goals_service.py flask_tests/test_goal_deletion.py flask_tests/test_meetings_service.py
git commit -m "feat(flask): port initiative, member, goal and meeting services"
```

---

### Task 7: 任务、进展、提醒、导出与统计服务层

**Files:**
- Create: `flask_app/services/tasks.py`, `flask_app/services/reminders.py`, `flask_app/services/exports.py`, `flask_app/services/insights.py`
- Create: `flask_app/forms/__init__.py`（WTForms：Initiative/Task/Goal/Meeting/Member 相关表单与校验）
- Test: `flask_tests/test_tasks_service.py`, `flask_tests/test_task_progress_service.py`, `flask_tests/test_reminders.py`, `flask_tests/test_exports.py`, `flask_tests/test_overview.py`, `flask_tests/test_insights_service.py`, `flask_tests/test_forms.py`

**Interfaces:**
- Produces：
  - `create_task/update_task/update_task_progress(*, task, actor, status, progress, note="")`
  - `_task_snapshot`/`human_diff` 任务字段中文 diff；完成状态强制 progress=100、设置/清空 completed_at；
  - `due_date` 变更重置相对提醒与 `overdue_reminded_on`；通知触发点留 hook（Task 10/11 接入）
  - `reminders`: `task_deadline`, `default_reminder_time`, `reminder_time`, `add_reminder/delete_reminder`, `reset_relative_reminders`, `reminder_context`；DUE_HOUR=18、Asia/Shanghai、preset 3d/1d/2h/due
  - `export_tasks_xlsx(queryset/tasks) -> bytes`
  - `management_overview(today=None, horizon_days=7, recent_days=30) -> dict`（与现有一致 keys：initiative_rows/member_rows/unassigned/attention_tasks/totals 等）
  - `flask_app.forms`：与 `initiatives/forms.py` 对应的 WTForms 表单类、中文错误、日期/负责人/目标验证与 active user queryset 逻辑

- [ ] **Step 1: 写失败测试**：迁移现有 `test_tasks_service/test_task_progress_service/test_reminders/test_exports/test_overview/test_forms` 断言；补充：
  - 任务创建/更新字段 diff、assignee 自动 Member、归档/取消任务权限；
  - 进展文本更新/完成强制 100/非法状态进度校验与 ActivityLog；图片用例由 Task 12 加入；
  - 相对提醒按截止日 18:00 计算；未来/重复/非法时间校验；到期日变更重置；
  - xlsx 内容可被 openpyxl 读取并保留筛选结果；
  - 管理概览 totals、逾期/7 天到期、成员负载、未分配与 attention 排序。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_tasks_service.py flask_tests/test_task_progress_service.py flask_tests/test_reminders.py flask_tests/test_exports.py flask_tests/test_overview.py flask_tests/test_insights_service.py flask_tests/test_forms.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现服务层与表单**

按现有服务移植；提醒计算使用 timezone-aware UTC 存储 + Asia/Shanghai 本地化；WTForms 表单字段命名与现有 POST 字段一致，服务层校验错误映射为表单错误。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_tasks_service.py flask_tests/test_task_progress_service.py flask_tests/test_reminders.py flask_tests/test_exports.py flask_tests/test_overview.py flask_tests/test_insights_service.py flask_tests/test_forms.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/services/tasks.py flask_app/services/reminders.py flask_app/services/exports.py flask_app/services/insights.py flask_app/forms flask_tests/test_tasks_service.py flask_tests/test_task_progress_service.py flask_tests/test_reminders.py flask_tests/test_exports.py flask_tests/test_overview.py flask_tests/test_insights_service.py flask_tests/test_forms.py
git commit -m "feat(flask): port task, reminder, export, insights services and forms"
```

---

### Task 8: 基础页面、登录态导航与专项/目标/成员页面

**Files:**
- Create: `flask_app/views/initiatives.py`, `flask_app/views/goals.py`, `flask_app/views/members.py`, `flask_app/views/insights.py`
- Create: `flask_app/templates/base.html`, `_icons.html`, `initiatives/initiative_list.html`, `initiative_detail.html`, `initiative_form.html`, `goals.html`, `goal_form.html`, `members.html`, `overview.html`
- Modify: `flask_app/templates/registration/login.html`（如需要统一导航上下文）
- Test: `flask_tests/test_views_initiatives.py`, `flask_tests/test_views_goals.py`, `flask_tests/test_views_members.py`, `flask_tests/test_overview.py`

**Interfaces:**
- Consumes: Task 3 auth、Task 6/7 services
- Produces：保留原 URL 的页面路由（`/`, `/overview/`, `/initiatives/new/`, `/initiatives/<pk>/`, `edit/`, `owners/`, `archive/`, `members/...`, `goals/...`, `subgoals/...`）；`context_processor` 等价 `nav_section/topbar_label`；自动筛选表单沿用 `data-auto-filter`。

- [ ] **Step 1: 写失败测试**：迁移现有 `test_views_initiatives/goals/members` 与 overview 页面断言：
  - 页面标题/中文文案/权限按钮可见性（owner/staff vs member vs outsider）；
  - 列表筛选参数自动过滤、快捷统计链接、归档标记；
  - 目标/子目标/成员表单提交、错误提示、删除确认弹窗 data 属性；
  - 统计概览指标与表格链接。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_views_initiatives.py flask_tests/test_views_goals.py flask_tests/test_views_members.py flask_tests/test_overview.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现 route + Jinja2 模板**

从现有模板逐页转换：`{% extends %}`/`{% include %}`/`{% url %}`→`url_for`/`{% csrf_token %}`→隐藏 `csrfmiddlewaretoken`；保持 CSS 类名、data 属性、ID 和 JS 交互。使用 Flask `url_for` 与蓝图中定义的 endpoint 名。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_views_initiatives.py flask_tests/test_views_goals.py flask_tests/test_views_members.py flask_tests/test_overview.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/views/initiatives.py flask_app/views/goals.py flask_app/views/members.py flask_app/views/insights.py flask_app/templates/base.html flask_app/templates/_icons.html flask_app/templates/initiatives flask_tests/test_views_initiatives.py flask_tests/test_views_goals.py flask_tests/test_views_members.py flask_tests/test_overview.py
git commit -m "feat(flask): port initiative, goal, member and overview pages"
```

---

### Task 9: 任务列表（列表/看板/日历）、任务表单、详情与我的任务页面

**Files:**
- Create: `flask_app/views/tasks.py`（任务列表/详情/创建/编辑/导出/我的任务部分）
- Create: `flask_app/templates/initiatives/task_list.html`, `task_detail.html`, `task_form.html`, `my_tasks.html`, `_timeline.html`, `_progress_feed_items.html`, `_progress_control.html`, `_task_drawer.html`, `_task_drawer_summary.html`, `_attachments.html`, `_image_grid.html`, `_image_uploader.html`, `_task_reminders.html`, `_task_comments.html`, `_leftover_rows.html`, `_my_task_row.html`
- Test: `flask_tests/test_views_task_list.py`, `flask_tests/test_views_task_detail.py`, `flask_tests/test_views_my_tasks.py`, `flask_tests/test_task_drawer.py`

**Interfaces:**
- Consumes: Task 7/6 services、Task 3 auth
- Produces 路由：`/initiatives/<pk>/tasks/`（`view=list|board|calendar`、筛选/排序/分页/导出）、`/tasks/new/`（通过 `/initiatives/<pk>/tasks/new/`）、`/tasks/<pk>/`、`/tasks/<pk>/edit/`、`/tasks/<pk>/drawer/`、`/tasks/<pk>/progress-feed/`、`/my-tasks/`、`/initiatives/<pk>/tasks/export/`；契约含 `data-task-row`、`data-board-column`、`data-board-task-id`、`data-task-drawer`、`data-drawer-url`、看板拖拽 AJAX 到 `/tasks/<pk>/progress/`（Task 10 补齐）/详情页 timeline tabs。

- [ ] **Step 1: 写失败测试**：迁移现有 `test_views_task_list`、`test_views_task_detail`、`test_views_my_tasks`、`test_task_drawer` 中关于页面渲染、筛选、透视切换（列表/看板/日历）、长标题/权限/筛选链接、进度提交重定向、抽屉只读/可编辑/返回路径、草稿相关 HTML data 属性的断言。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_views_task_list.py flask_tests/test_views_task_detail.py flask_tests/test_views_my_tasks.py flask_tests/test_task_drawer.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现任务页面与模板**

保留 `app.js` 依赖的所有 `data-*` 属性、表单 `action` URL 和 `input` 名称；看板/日历/列表切换参数 `view` 与筛选 query 保留；`_task_drawer` 结构先渲染完整上下文，AJAX 进度/评论/提醒在 Task 10-12 接入。任务导出直接使用 Task 7 `export_tasks_xlsx`。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_views_task_list.py flask_tests/test_views_task_detail.py flask_tests/test_views_my_tasks.py flask_tests/test_task_drawer.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/views/tasks.py flask_app/templates/initiatives/task_list.html flask_app/templates/initiatives/task_detail.html flask_app/templates/initiatives/task_form.html flask_app/templates/initiatives/my_tasks.html flask_app/templates/initiatives/_timeline.html flask_app/templates/initiatives/_progress_feed_items.html flask_app/templates/initiatives/_progress_control.html flask_app/templates/initiatives/_task_drawer.html flask_app/templates/initiatives/_task_drawer_summary.html flask_app/templates/initiatives/_attachments.html flask_app/templates/initiatives/_image_grid.html flask_app/templates/initiatives/_image_uploader.html flask_app/templates/initiatives/_task_reminders.html flask_app/templates/initiatives/_task_comments.html flask_app/templates/initiatives/_leftover_rows.html flask_app/templates/initiatives/_my_task_row.html flask_tests/test_views_task_list.py flask_tests/test_views_task_detail.py flask_tests/test_views_my_tasks.py flask_tests/test_task_drawer.py
git commit -m "feat(flask): port task list, board, calendar, detail and drawer pages"
```

---

### Task 10: 任务进展、抽屉 AJAX、评论/关注与提醒交互

**Files:**
- Modify: `flask_app/views/tasks.py`（`/tasks/<pk>/progress/`、`/tasks/<pk>/progress-feed/`、`/tasks/<pk>/comments/add/`、`/tasks/<pk>/watch/`、`/tasks/<pk>/reminders/add/`、`/tasks/<pk>/reminders/<id>/delete/`）
- Create: `flask_app/services/comments.py`
- Create: `flask_app/services/notifications.py`（邮件通知与提醒邮件）
- Test: `flask_tests/test_comments.py`, `flask_tests/test_notifications.py`, `flask_tests/test_task_reminders.py`, `flask_tests/test_task_drawer.py` 补充 AJAX 测试

**Interfaces:**
- Produces:
  - `add_comment(*, task, actor, content, parent=None, images=())`、`toggle_watcher`、`comment_context`
  - `send_mention_notifications/notify_task_watchers/send_assignment_email`（同现有语义，Flask-Mail 内存后端测试）
  - `task_progress` AJAX 返回 keys：`ok, task_id, message, summary_html, feed_html, status, status_label, progress, updated_at, total_count, loaded_count, limit, has_more, can_quick_complete`；
  - `task_progress_feed` 返回 `{ok, html, total_count, loaded_count, limit, has_more}`；
  - `task_comment_add`/`task_watch_toggle`/`task_reminder_add`/`task_reminder_delete` 返回 `{ok, html, message, ...}` 且非 AJAX 保持 redirect；
  - 错误处理：ValidationError/PermissionDenied 在 AJAX 返回 400 JSON `{ok:false,error}`，不返回 HTML 403。

- [ ] **Step 1: 写失败测试**：
  - 迁移 `test_comments`、`test_notifications`、`test_task_reminders`、`test_task_drawer` 全部 AJAX/权限/通知断言；
  - 进展 AJAX 含图片（待 Task 12 完整持久化时补齐文件断言）与无图片路径；快捷完成强制 100；Feed 分页；
  - 评论回复展平到根评论、@提及/关注人去重、评论自动关注、归档/取消任务带图评论 JSON 错误；
  - 提醒新增/删除 AJAX 返回 HTML 片段、权限校验、预设 offset 与时间解析；邮件通知纯文本+HTML 双版本且无 base64 图片。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_comments.py flask_tests/test_notifications.py flask_tests/test_task_reminders.py flask_tests/test_task_drawer.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现交互服务与 AJAX**

把现有 `services/comments.py`/`notifications.py` 逻辑移植为 SQLAlchemy；Flask-Mail 初始化；邮件模板 `flask_app/templates/emails/task_notification.html` 转为 Jinja2；所有 AJAX 使用 CSRF 字段 `csrfmiddlewaretoken`；保持 `app.js` fetch URL/JSON/HTML 契约。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_comments.py flask_tests/test_notifications.py flask_tests/test_task_reminders.py flask_tests/test_task_drawer.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/views/tasks.py flask_app/services/comments.py flask_app/services/notifications.py flask_app/templates/emails/task_notification.html flask_tests/test_comments.py flask_tests/test_notifications.py flask_tests/test_task_reminders.py flask_tests/test_task_drawer.py
git commit -m "feat(flask): port progress AJAX, comments, watchers, reminders and email notifications"
```

---

### Task 11: 提醒发送引擎与 CLI 命令

**Files:**
- Modify: `flask_app/services/notifications.py`（`send_reminders(now=None) -> int`）
- Create: `flask_app/cli.py`
- Create: `flask_app/management.py`（或 CLI 内命令实现）
- Create: `flask_tests/test_reminders.py` 补充发送/CLI 测试
- Modify: `deploy/crontab.example`（新增 Flask CLI 命令示例，保留旧命令注释直至切换）

**Interfaces:**
- Consumes: Task 7 `reminders.py`、Task 10 `notifications.py`
- Produces：
  - `send_reminders(now=None)`：逾期每日一次（`overdue_reminded_on`）、任务级自定义提醒（`sent_at` 去重）、无自定义提醒任务的默认 T-N 提醒（创建默认 TaskReminder 记录）、相对提醒逾期跳过、返回成功数；
  - Flask CLI：`flask --app flask_app send-reminders`（尊重 `EMAIL_ENABLED=false` 并打印中文提示）、`sync-ldap-users`、`add-ldap-user <username>`、`seed-performance-demo [--password]`；
  - `seed-performance-demo` 生成现有示例专项并跳过已存在。

- [ ] **Step 1: 写失败测试**：迁移 `test_reminders.py` 发送引擎断言与 `test_seed_performance_demo.py`；用 Flask test CLI runner (`app.test_cli_runner()`) 验证命令退出码/中文输出与 `EMAIL_ENABLED` 开关。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_reminders.py flask_tests/test_cli.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现 `send_reminders` 与 CLI**

移植 `initiatives/services/notifications.py` 的提醒循环与模型更新为 SQLAlchemy；创建 Click/Flask CLI 命令；crontab 示例改为 `.venv/bin/flask --app flask_app send-reminders`，并在切换前保留 Django 命令注释。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_reminders.py flask_tests/test_cli.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/services/notifications.py flask_app/cli.py flask_app/management.py flask_tests/test_reminders.py flask_tests/test_cli.py deploy/crontab.example
git commit -m "feat(flask): port reminder engine and CLI commands"
```

---

### Task 12: 附件与图片服务、预览、上传与清理

**Files:**
- Modify: `flask_app/services/attachments.py`、`flask_app/services/images.py`（从现有 `services/attachments.py` + `services/images.py` 移植）
- Modify: `flask_app/services/tasks.py`、`flask_app/services/comments.py` 接入 `add_progress_images/add_comment_images`
- Modify: `flask_app/views/tasks.py`（`task_progress` / `task_comment_add` 读取 `images` 多文件）
- Create: `flask_app/views/attachments.py`
- Create: `flask_app/templates/initiatives/_attachments.html` 等界面在 Task 9 已建，按 Task 10/12 补齐 Lightbox 动态数据；创建 `flask_app/templates/admin` 目录按需
- Test: `flask_tests/test_image_processing.py`, `flask_tests/test_attachments_service.py`, `flask_tests/test_views_attachments.py`, `flask_tests/test_task_progress_service.py` 图片用例、`flask_tests/test_comments.py` 图片用例

**Interfaces:**
- Consumes: Task 2 `Attachment` models、Task 5 helpers、Task 7 `update_task_progress`
- Produces：
  - `update_task_progress(*, task, actor, status, progress, note="", images=()) -> Task`；`add_comment(*, task, actor, content, parent=None, images=()) -> TaskComment`；
  - `validate_image(uploaded_file, max_mb=None) -> ImageMeta`；`make_thumbnail(uploaded_file, max_edge=480, max_mb=None, meta=None) -> ContentFile`；格式白名单 JPEG/PNG/WebP/GIF，禁 SVG、伪装内容、5MB 默认上限；
  - `add_attachment(actor, target, uploaded_file) -> Attachment`；`add_progress_images/add_comment_images`；`delete_attachment/delete_attachments_for_target/attachment_items_for_target`；
  - 路由：`POST /attachments/<target_type>/<object_id>/upload/`、`GET /attachments/<pk>/download/`、`GET /attachments/<pk>/preview/`（`?size=full`）、`POST /attachments/<pk>/delete/`；
  - 文件路径保持 `attachments/YYYY/MM/<uuid>_<name>` 与 `attachments/thumbnails/...`；预览要求登录、白名单 MIME、inline、nosniff；删除进展/评论/任务（含子目标删除）清理原图、缩略图与记录；
  - `images` multipart 字段最多 6 张，失败事务回滚不留孤儿。

- [ ] **Step 1: 写失败测试**：迁移图片与附件全部测试断言：
  - 合法 PNG/JPEG/WebP/GIF 校验/缩略图/元数据，空/超限/SVG/伪装 `.png` 拒绝；
  - 任务/专项/会议附件与进展/评论图片创建、缩略图、预览、下载、删除权限、清理；
  - 进展/评论 7 张或含伪装图片原子回滚；任务转派后进展图片上传者仍可删除；删除子目标清理 Task/ActivityLog/TaskComment 附件及缩略图；
  - 专项/会议详情页附件列表不丢失，图片预览 URL/画廊/Lightbox data 属性存在。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_image_processing.py flask_tests/test_attachments_service.py flask_tests/test_views_attachments.py flask_tests/test_task_progress_service.py flask_tests/test_comments.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现文件/图片/附件**

用 SQLAlchemy 替换模型访问，文件路径字段直接存相对路径并沿用 `MEDIA_ROOT`；`ActivityLog`/`TaskComment`/`Task`/`Initiative`/`Meeting` 目标用 `target_type/target_id`；所有写操作显式事务和文件清理；路由接入 Flask-WTF CSRFProtect 与登录权限。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_image_processing.py flask_tests/test_attachments_service.py flask_tests/test_views_attachments.py flask_tests/test_task_progress_service.py flask_tests/test_comments.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/services/attachments.py flask_app/services/images.py flask_app/services/tasks.py flask_app/services/comments.py flask_app/views/tasks.py flask_app/views/attachments.py flask_app/templates/initiatives/_attachments.html flask_app/templates/initiatives/_image_grid.html flask_tests/test_image_processing.py flask_tests/test_attachments_service.py flask_tests/test_views_attachments.py flask_tests/test_task_progress_service.py flask_tests/test_comments.py
git commit -m "feat(flask): port attachments, images, preview and cleanup"
```

---

### Task 13: 会议纪要页面与遗留事项、成员管理界面收尾

**Files:**
- Create: `flask_app/views/meetings.py`
- Create: `flask_app/templates/initiatives/meeting_list.html`, `meeting_detail.html`, `meeting_form.html`
- Modify: `flask_app/views/goals.py`/`initiatives.py`/`members.py` 补齐模板与删除确认弹窗
- Test: `flask_tests/test_views_meetings.py`, `flask_tests/test_views_goals.py`, `flask_tests/test_views_members.py`, `flask_tests/test_goal_deletion.py` 视图断言

**Interfaces:**
- Consumes: Task 6 服务、Task 12 附件
- Produces：保留原路径的会议路由：`/initiatives/<pk>/meetings/`、`/initiatives/<pk>/meetings/new/`、`/meetings/<pk>/`、`/meetings/<pk>/edit/`；会议详情展示附件与遗留事项，表单支持动态遗留事项行（`data-leftover-row` / `_leftover_rows.html`）。

- [ ] **Step 1: 写失败测试**：迁移现有会议视图测试与目标/成员页面交互；断言会议 CRUD 权限、遗留事项转任务/关联目标、附件上传区、归档只读、删除确认弹窗。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_views_meetings.py flask_tests/test_views_goals.py flask_tests/test_views_members.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现会议页面与收尾模板**

转换 Jinja2 模板；接入 Task 12 附件 partial；保留 JS 事件选择器与表单字段名。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_views_meetings.py flask_tests/test_views_goals.py flask_tests/test_views_members.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/views/meetings.py flask_app/views/goals.py flask_app/views/initiatives.py flask_app/views/members.py flask_app/templates/initiatives/meeting_list.html flask_app/templates/initiatives/meeting_detail.html flask_app/templates/initiatives/meeting_form.html flask_tests/test_views_meetings.py
git commit -m "feat(flask): port meeting pages and complete goal/member UI"
```

---

### Task 14: 中文后台管理（Flask-Admin）与用户管理整合

**Files:**
- Create: `flask_app/views/admin.py`（Flask-Admin 初始化、模型 Admin 视图、`is_accessible` staff 校验、中文 verbose labels）
- Create: `flask_app/templates/admin/`（必要的样式覆盖，复用 `static/css/admin.css` 或适配）
- Test: `flask_tests/test_admin.py`

**Interfaces:**
- Consumes: Task 2 models、Task 3 auth
- Produces：
  - `/admin/` staff-only 管理入口；为 User、Initiative、Membership、Goal、Meeting、Task、TaskReminder、TaskComment、Attachment、ActivityLog 注册 `ModelView`，中文列名/标签/搜索/过滤/分页；
  - 非 staff 访问 `/admin/` 返回 403；匿名跳转登录；
  - User 管理保留 `is_staff/is_active/is_ldap/name/display_name/department/email` 展示；不允许普通业务页面用户访问后台。

- [ ] **Step 1: 写失败测试**：staff 可访问后台首页并查看 10 个模型列表；匿名重定向，普通用户 403；模型中文标签正确；创建/编辑/删除示例（如 Task、TaskComment、Attachment）成功；后台权限不影响业务页面。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_admin.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现 Flask-Admin 与模板样式**

初始化 Flask-Admin（自定义 `AdminIndexView` 与各 ModelView 的中文 `column_labels`/`column_descriptions`/`list_columns`/`form_excluded_columns`；密码字段不显示明文）；处理 SQLite 会话与附件关联；尽量引用 `static/css/admin.css` 并保持 Precision Instrument 风格（不引入外网资源）。如 Flask-Admin 2.2.2 与 Flask 3.1 出现兼容问题，记录 ruling 并用同页面的自定义 staff CRUD 替代，但必须保留测试覆盖和中文标签。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_admin.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/views/admin.py flask_app/templates/admin flask_tests/test_admin.py
git commit -m "feat(flask): add Chinese staff admin"
```

---

### Task 15: 历史数据迁移命令 `migrate-from-django`

**Files:**
- Create: `flask_app/migration/django_source.py`, `flask_app/migration/migrate.py`, `flask_app/cli.py` 注册命令
- Create: `flask_tests/fixtures/legacy_django_schema.sql`
- Test: `flask_tests/test_migration_command.py`

**Interfaces:**
- Consumes: Task 2 目标模型、Task 1 config
- Produces：
  - `flask --app flask_app migrate-from-django --source data/db.sqlite3 [--dry-run|--execute] [--media-root media] [--report PATH]`
  - 源库以只读 SQLite URI 打开；目标为当前 Flask app 的 SQLITE_PATH；不得写入源库；
  - 表映射：`accounts_user`→`users`（保留 id、password 哈希原样、is_ldap/is_staff/is_active/is_superuser/email/name/display_name/department/last_login/date_joined）；`initiatives_*`→目标表；M2M `initiatives_meeting_attendees`、`initiatives_task_watchers`；`initiatives_attachment.content_type_id + object_id` 经 `django_content_type` 映射到 `target_type/target_id`；
  - 丢弃 Django 系统表（auth_*/django_*/contenttypes/sessions/admin_log）不导入；
  - `is_image` 为空/旧的按 MIME 回填 `image/%`；保留文件路径字段；
  - 报告包含：每表源/目标行数、外键孤儿、附件文件/缩略图存在性、密码哈希统计、失败明细；`--execute` 失败整体回滚目标库。

- [ ] **Step 1: 写失败测试** `legacy_django_schema.sql` 构造最小 Django 旧库（含 auth_user 字段、initiative/task/comment/attachment/content_type/activitylog/m2m 与测试数据）：
  - `--dry-run` 不写目标库，报告计数正确；
  - `--execute` 导入后主键、外键、多对多、JSON changes、附件 target_type 映射和密码哈希一致；
  - 缺失媒体文件记入报告但不崩溃；异常导入目标回滚且不污染已有数据；
  - 再次执行默认拒绝/需清空目标或显式参数，避免重复导入。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_migration_command.py -q`  
Expected: FAIL

- [ ] **Step 3: 实现迁移命令**

编写源/目标 SQLite 读取与 SQLAlchemy 批量写入；转换 ContentType 映射、时间字符串、布尔/JSON；`--execute` 使用单事务按依赖顺序导入；媒体校验只读不移动文件；报告 JSON/控制台摘要中文输出。

- [ ] **Step 4: 运行测试确认通过**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_migration_command.py -q`  
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add flask_app/migration flask_app/cli.py flask_tests/fixtures/legacy_django_schema.sql flask_tests/test_migration_command.py
git commit -m "feat(flask): add Django SQLite data migration command and report"
```

---

### Task 16: 全量模板/JS/契约回归与 pytest 功能对等

**Files:**
- Modify: `flask_app/templates/`（转义、URL、CSRF、Jinja2 语法与静态资源收尾）
- Modify: `flask_app/views/`（错误处理、AJAX JSON、next 安全跳转收尾）
- Test: `flask_tests/test_contracts.py`、`flask_tests/test_routes.py`（新增）、迁移所有剩余测试模块

**Interfaces:**
- Produces：所有现有业务路由/方法的 Flask 等价；统一 `403/404/500` 错误处理；契约测试断言：
  - 所有 `app.js` 使用的 URL/method、multipart 字段名、CSRF 字段名 `csrfmiddlewaretoken`、JSON keys、`data-*` 选择器和页面类名；
  - 所有原有页面/API 路径无需改写（通过 route map 表逐一断言）；
  - 所有角色权限回归（匿名/outsider/Member/Owner/staff/归档）。

- [ ] **Step 1: 写失败测试**：新增路由表测试与 JS 契约测试，覆盖附件上传/预览/删除、任务抽屉、评论、关注、提醒、看板拖拽进度提交、日历筛选、导出下载 headers；添加错误 JSON/HTML 断言。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_contracts.py flask_tests/test_routes.py -q`  
Expected: FAIL

- [ ] **Step 3: 修复所有契约差异**

逐项比对现有模板/JS 与新模板；修正 CSRF 字段、URL 生成、查询参数、HTML 属性、重定向与错误状态；确保 `static/js/app.js` 与 `static/css/app.css` 可原样服务（除非有契约测试同步更新）。

- [ ] **Step 4: 运行 Flask 全量测试**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests -q`  
Expected: ALL PASS（对照现有 Django 238 测试覆盖的功能点逐项标记完成）

- [ ] **Step 5: 提交**

```bash
git add flask_app flask_tests
git commit -m "test(flask): complete route and frontend contract parity"
```

---

### Task 17: 浏览器验收、迁移演练与性能/安全检查

**Files:**
- Create: `docs/flask-migration-runbook.md`（备份、演练、切换、回滚步骤）
- Create: `docs/flask-migration-checklist.md`（功能对等验收清单与结果）
- Test: 手工/浏览器验收记录；pytest 全量；迁移演练报告文件（不入库敏感数据）

**Interfaces:**
- Consumes: Task 1-16 全部产物
- Produces：可执行切换 Runbook 与演练报告；验收清单逐项勾选；备份/回滚命令明确可复现。

- [ ] **Step 1: 准备演练数据**：复制当前 `data/db.sqlite3` 到 `backup/`，复制 `media/` 到演练媒体目录；目标 Flask DB 使用独立文件，执行 dry-run/execute 报告并保存到临时目录。
- [ ] **Step 2: 运行 Flask 全量 pytest 与静态检查**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests -q`  
Run: `./.venv/Scripts/python.exe -m compileall flask_app`  
Run: `node --check static/js/app.js`  
Expected: ALL PASS，无迁移/语法错误。

- [ ] **Step 3: 浏览器验收**：启动 Flask 应用（gunicorn/Flask dev），在 1440px 检查登录→专项列表/详情→任务列表/看板/日历→抽屉进展/评论/提醒→图片上传/Lightbox→统计→配置页→后台；确认控制台无错误、无横向溢出、LDAP/本地登录可切换（mock/配置演练）。
- [ ] **Step 4: 写入 Runbook**：包含停止 gunicorn/cron→备份数据库/media/config→执行迁移报告→切换 `SQLITE_PATH` 与 `flask_app.wsgi:app`→启动新 gunicorn→更新 crontab（`flask --app flask_app send-reminders` / `sync-ldap-users`）→冒烟验收→回滚（恢复旧代码/旧 DB/media/旧 cron）；旧 Django 代码保留一个发布周期。
- [ ] **Step 5: 提交**

```bash
git add docs/flask-migration-runbook.md docs/flask-migration-checklist.md
git commit -m "docs(flask): add migration runbook and parity checklist"
```

---

### Task 18: 切换部署文件与 Django 归档

**Files:**
- Modify: `deploy/specialmgmt.service`（ExecStart 改为 `gunicorn -c deploy/gunicorn.conf.py flask_app.wsgi:app`）
- Modify: `deploy/crontab.example`（最终只保留 Flask CLI 命令）
- Modify: `deploy/nginx.conf`（如需 `/static/` 路径确认；默认无需改动）
- Modify: `README.md`（Flask 启动、测试、CLI、迁移、配置说明；删除 Django 安装/运行说明）
- Create: `flask_app/wsgi.py`
- Delete（切换验收后）：Django 应用文件 `accounts/`、`initiatives/`、`specialmgmt/`（保留迁移前快照/tag 与数据库备份说明）
- Test: `flask_tests/test_deploy.py`（检查 wsgi app 可 import、配置/静态路径、命令存在）

**Interfaces:**
- Consumes: Task 1-17
- Produces：
  - `flask_app.wsgi:app` 可被 gunicorn 加载；
  - `requirements.txt` 只保留 Flask 运行依赖（`Flask==3.1.3`, `Flask-Login==0.6.3`, `Flask-WTF==1.3.0`, `Flask-Mail==0.10.0`, `Flask-SQLAlchemy==3.1.1`, `Flask-Migrate==4.1.0`, `Flask-Admin==2.2.2`, `Pillow==11.1.0`, `openpyxl==3.1.5`, `gunicorn==27.0.1`；`requirements-ldap.txt` 改为 `python-ldap` 对应版本）；
  - 部署文档与 cron/systemd 指向 Flask。

- [ ] **Step 1: 写失败测试**：`test_deploy.py` 断言 `from flask_app.wsgi import app` 为 Flask 实例、`/login/` 可响应、`requirements.txt` 不再包含 Django 运行时依赖、`deploy/specialmgmt.service` 引用 `flask_app.wsgi:app`、crontab 命令指向 `flask --app flask_app`。
- [ ] **Step 2: 运行测试确认失败**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests/test_deploy.py -q`  
Expected: FAIL

- [ ] **Step 3: 更新部署与清理 Django**

更新 systemd/crontab/README/requirements；创建 `flask_app/wsgi.py`；在完成 Task 17 演练与验收后删除 Django 应用包与旧模板目录（保留仓库 tag/备份说明），确保 `pytest flask_tests` 仍通过且 `flask --app flask_app --help` 可见全部命令。

- [ ] **Step 4: 最终验证**

Run: `./.venv/Scripts/python.exe -m pytest flask_tests -q`  
Run: `./.venv/Scripts/python.exe -m flask --app flask_app --help`  
Run: `./.venv/Scripts/python.exe -c "from flask_app.wsgi import app; print(app.name)"`  
Expected: PASS / 命令列表包含 `send-reminders`, `sync-ldap-users`, `add-ldap-user`, `seed-performance-demo`, `migrate-from-django`

- [ ] **Step 5: 提交**

```bash
git rm -r accounts initiatives specialmgmt templates
git add requirements.txt requirements-ldap.txt deploy README.md flask_app/wsgi.py flask_tests/test_deploy.py
git commit -m "chore(flask): switch deployment to Flask and retire Django stack"
```
