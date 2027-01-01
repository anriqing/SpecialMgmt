# Flask 3.x + Jinja2 迁移设计文档（SPEC）

日期：2027-01-01  
状态：待确认  
路线：路线 C — 按独立项目重写，完成功能对等后切换

## 1. 背景与决策

当前 SpecialMgmt 是 Django 5.2 单体应用（Python 3.12、SQLite、Django 模板、本地静态资源），已具备专项、目标、任务、会议、进展、评论/关注、提醒、附件与图片、统计概览、LDAP/本地登录、配置管理页面和中文后台。

基于对当前代码规模与 Django 依赖面的评估，决定采用路线 C：**使用 Flask 3.x + Jinja2 重写应用**，而不是在 Django 上继续叠加或在迁移中途双栈长期并存。迁移目标是完成现有功能对等，不借迁移顺便更改业务规则与视觉规范。

迁移前置结论：

- 这是一次重写项目，不是框架替换脚本；
- 现有 10 个业务模型、约 2,564 行服务层逻辑和 238 个测试是主要迁移成本；
- 当前数据必须可完整迁移或可回滚；
- 聊天工具通知（自研聊天工具、应用消息私聊、`[chat]` 配置）属于迁移后的后续功能阶段，不在本次功能对等验收内；其模型与配置接口在架构中预留。

## 2. 目标 / 非目标 / 反目标

### 目标

- 使用 Flask 3.x + Jinja2 重建现有全部业务页面、后台管理、配置页、CLI 与测试；
- 保持现有 URL、核心权限、业务行为、邮件模板、图片上传/预览/清理和视觉规范基本不变；
- 使用 SQLAlchemy 2.x + Alembic 管理数据模型与迁移；
- 提供从现有 Django SQLite 数据库与媒体目录到 Flask 应用的数据迁移命令和验证报告；
- 新应用可在现有 Linux + gunicorn + nginx + systemd + cron 环境部署；
- 交付可重复运行的自动化测试套件与迁移演练/切换/回滚手册。

### 非目标

- 不在迁移期新增复杂业务功能（含自研聊天工具真实发送适配器）；
- 不改为前后端分离 SPA，不引入 React/Vue/Node 构建链；
- 不引入 Docker/K8s、Redis/Celery 等新基础设施；
- 不切换数据库引擎（默认继续 SQLite）；
- 不改动 Precision Instrument 视觉规范、CSS 设计令牌与现有静态 JS 交互契约；
- 不做移动 App、多租户、对外注册、审批流或 LDAP 写回。

### 反目标（做出来算失败）

- 迁移后丢失历史数据、附件文件或出现权限越权；
- 旧书签/邮件/聊天中的 URL 打开后失效（除非明确列入重定向）；
- 归档只读、负责人/ Owner 权限、提醒去重、图片清理等关键规则出现行为漂移；
- 迁移后必须人工重录用户或强制所有 LDAP 用户无法登录；
- 依赖外网 CDN/字体/图标，或扩大部署依赖到无法在内网安装。

## 3. 现状盘点（迁移范围基线）

### 3.1 规模

| 项目 | 当前规模 |
|---|---|
| Python 代码 | 约 11,500 行（不含迁移）、105 个 `.py` 文件 |
| 服务层 | 16 个模块，约 2,564 行 |
| 视图层 | 约 1,850 行 |
| 模板 | 约 3,100 行，33 个 HTML 模板 |
| 测试 | 35 个测试模块、238 个测试，约 4,500 行 |
| 模型 | 10 个业务模型，另有 M2M 关联表 |
| 路由 | 约 40+ 条业务与后台路由 |
| 数据 | SQLite `data/db.sqlite3`；媒体文件位于 `media/` |

### 3.2 必须迁移的功能模块

1. **账号与登录**：本地账号、LDAP 账号、同名本地账号与 LDAP 冲突保护、用户列表、LDAP 添加/同步；
2. **专项管理**：列表/详情/新建/编辑/归档/Owner 变更/成员增删；
3. **目标与子目标**：目标 CRUD、子目标创建/删除、保留或删除子目标的策略；
4. **任务**：列表/看板/日历多视图、创建/编辑/详情、筛选/排序/自动筛选、导出 Excel、我的任务；
5. **任务进展**：状态/进度/说明、进展 Feed、时间线、分页加载、快捷完成、草稿自动保存、进度联动完成 100%；
6. **评论、回复与关注人**：评论/一级回复、@提及高亮、关注切换、评论自动关注、通知去重；
7. **提醒与通知**：默认提前 N 天提醒、任务级多提醒、逾期每日提醒、邮件纯文本 + HTML、提醒管理 UI、发送成功去重；
8. **附件与图片**：任务/专项/会议附件、任务/进展/评论图片、缩略图、登录态预览、Lightbox、删除与清理；
9. **会议纪要与遗留事项**：会议 CRUD、结论、遗留事项转任务、关联目标子目标；
10. **统计与管理**：`/overview/` 跨专项指标、专项概览、成员负载、近期关注任务；
11. **配置管理**：`/manage/config/` 读取/校验/原子写入 `config.ini`，密钥掩码，仅 `is_staff` 可访问；
12. **Django 后台等价能力**：当前注册的 10 个模型的中文后台管理能力（用户与业务模型 CRUD）；
13. **管理命令**：`sync_ldap_users`、`add_ldap_user`（对应用户管理功能）、`send_reminders`、`seed_performance_demo`；
14. **权限规则**：系统管理员/专项 Owner/专项 Member/其他登录用户的完整权限矩阵。

### 3.3 当前配置项

`config.ini` 现有分组：

- `[django]`：SECRET_KEY、DEBUG、ALLOWED_HOSTS、SITE_URL、SQLITE_PATH、MEDIA_ROOT、ATTACHMENT_MAX_MB、IMAGE_MAX_MB、REMINDER_DAYS_BEFORE；
- `[email]`：EMAIL_ENABLED、SMTP 主机/端口/账号/密码/TLS/SSL、DEFAULT_FROM_EMAIL、EMAIL_BACKEND；
- `[ldap]`：LDAP_ENABLED、服务器 URI、Bind DN/密码、搜索 Base/Filter、属性映射、Required Group、同步过滤条件；
- `[chat]`：后续自研聊天工具阶段新增（CHAT_ENABLED、CHAT_PROVIDER=internal、API 地址/密钥、默认渠道、失败回退等），本期仅预留配置段扩展机制。

配置页面行为基线：读取现有值、密钥不回显（留空保持不变/可清除）、字段类型与边界校验、原子写入、只记录“需重启服务生效”，不提交真实 `config.ini`。

### 3.4 当前 URL 与交互契约

- 页面 URL 与旧链接保持兼容；建议全部保留原路径（`/login/`、`/`、`/overview/`、`/my-tasks/`、`/initiatives/<pk>/...`、`/tasks/<pk>/drawer/`、`/attachments/<pk>/preview/` 等）；
- AJAX/JSON 契约必须兼容现有前端 JS：任务抽屉 HTML 片段、进展提交 JSON、评论面板 HTML、提醒面板 HTML、看板拖拽状态更新、图片预览与上传、附件删除重定向；
- `SITE_URL` 用于邮件/后续聊天链接；迁移后路径不变则不破坏历史链接。

## 4. 目标技术架构

### 4.1 技术选型

| 领域 | 选型 | 说明 |
|---|---|---|
| Web 框架 | Flask 3.x | Application Factory + Blueprints |
| 模板 | Jinja2 | 与 Flask 原生集成 |
| ORM | SQLAlchemy 2.x | 显式 Session/transaction，保留服务层边界 |
| 迁移 | Alembic | 基线迁移 + 版本化变更 |
| 登录/会话 | Flask-Login | 签名 Cookie Session；保持 CSRF 与会话安全配置 |
| 表单/CSRF | Flask-WTF + WTForms | 全站 CSRFProtect；动态配置表单 |
| 邮件 | Flask-Mail（或封装标准库 SMTP） | 保持 EMAIL_ENABLED、HTML + 纯文本双版本 |
| LDAP | python-ldap（可选依赖） | 直接实现登录搜索/绑定与用户同步，替代 django-auth-ldap 依赖路径 |
| 图片/导出 | Pillow、openpyxl | 复用现有校验/缩略图/Excel 逻辑 |
| CLI | Flask CLI（Click） | 替代 `manage.py` 管理命令 |
| 部署 | gunicorn + nginx + systemd + cron | 不变 |
| 数据库 | SQLite | 保持现有部署与备份方式 |

### 4.2 目录与分层

```text
flask_app/             # 与现有 Django 并行开发，切换后保留此包
  __init__.py          # create_app, extensions, blueprints, error handlers
  config.py            # config.ini 加载、类型转换、默认值
  config_store.py      # 配置读写/校验/原子写/密钥掩码（从当前逻辑移植）
  extensions.py        # db/session、login_manager、csrf、mail、alembic
  cli.py               # flask 命令入口
  models/              # SQLAlchemy 模型（accounts / initiatives）
  services/            # 业务逻辑（权限、任务、进展、提醒、附件、图片、通知、导出等）
  views/               # Blueprints
    auth.py            # 登录/登出
    users.py           # 用户管理与 LDAP
    initiatives.py     # 专项
    goals.py           # 目标/子目标
    tasks.py           # 任务列表/详情/抽屉/AJAX/进展/评论/提醒
    meetings.py        # 会议
    members.py         # 成员
    attachments.py     # 附件/图片预览/上传/删除
    insights.py        # 统计与管理
    config.py          # /manage/config/
    admin.py           # 中文后台管理（Flask-Admin + staff 权限）
  migration/           # Django SQLite 数据迁移命令与报告
  templates/           # Jinja2 基础模板、业务模板、邮件、后台、错误页
migrations/            # Alembic versions（Flask-Migrate）
flask_tests/           # pytest：unit/service/view/contract/migration
static/                # 复用 app.css / app.js / admin.css
```

迁移期旧 Django 的 `accounts/`、`initiatives/`、`specialmgmt/`、`templates/` 与 `data/db.sqlite3` 保持不动，Flask 演练使用独立数据库；切换验收后再移除 Django 代码并归档回滚点。

### 4.3 服务层原则

- 当前 `initiatives/services/*` 的规则（权限、进度计算、目标删除、任务更新、评论、提醒计算、通知、附件/图片校验与清理、会议、成员、导出、洞察）按模块移植；
- 服务函数不依赖 Flask request，仅接受显式 actor/payload 与 Session/模型，便于单元测试；
- 所有多步写操作使用 `with session.begin()` / 显式事务；异常回滚并清理已写入文件；
- 时间统一以 UTC 存储，展示/提醒规则按 `Asia/Shanghai` 本地时间计算（保留到期日 18:00 规则）；
- 不把业务逻辑写进视图或模板。

### 4.4 认证、权限与后台

- **本地登录**：保留用户名/密码登录；仅 `is_ldap=False` 账号允许本地密码登录；
- **Django 密码兼容**：实现兼容 Django `pbkdf2_sha256` 哈希格式的校验器，避免迁移后强制本地用户重置密码；新密码使用 Werkzeug/Argon2 或同步实现的安全哈希；
- **LDAP 登录**：保留“同名本地账号存在时拒绝 LDAP 登录”策略；LDAP 不可用时本地管理员/应急账号仍可登录；
- **会话**：Flask-Login `user_loader` 按用户 ID 恢复；Cookie 设置 `HttpOnly`、`SameSite=Lax`、生产 `Secure`（按 HTTPS 配置）；迁移切换后所有旧 Django 会话失效属预期；
- **权限**：逐函数移植现有 `permissions` 规则（管理员 `is_staff`、Owner、Member、归档冻结、负责人进展、附件/图片删除权限、评论上传权限），并保留权限矩阵测试；
- **后台管理**：保留 `/manage/users/`、`/manage/config/`；为当前注册的 10 个模型提供中文后台 CRUD/查询能力（实现方式见待确认项，候选 Flask-Admin + 自定义模板/CSS，或无外部 Admin 依赖的 staff CRUD 页面）；
- **错误处理**：HTML 请求渲染中文错误页；AJAX 请求返回 JSON `{ok:false,error}`；403/404/400/500 统一处理；`next` 跳转做站内安全校验。

### 4.5 邮件、提醒与通知

- 保留 `EMAIL_ENABLED` 开关与当前邮件主题/纯文本/HTML 模板内容；
- `send_reminders` 迁移为 CLI 命令，逻辑保持：逾期每日一次、任务级自定义提醒、无自定义提醒任务的默认 T-N 提醒、发送成功去重、截止日改动重置相对提醒；
- 邮件发送异常记录日志并按当前规则不阻塞业务请求；
- `[chat]` 通知体系（ChatAccount、TaskReminder.channel、NotificationDelivery、internal 适配器、页面配置）作为迁移后第二阶段实现，本期只保证配置注册表与数据库/Alembic 扩展点可平滑加入。

### 4.6 附件与图片

- 保留上传校验（JPEG/PNG/WebP/GIF、单张 IMAGE_MAX_MB、单条最多 6 张、禁止 SVG、伪装格式拒绝）；
- 文件存储路径格式与现有 `media/attachments/YYYY/MM/...`、缩略图目录保持兼容，迁移后原文件可直接使用；
- `Attachment` 由 Django `ContentType + object_id` 迁移为显式：
  - `target_type`：`initiative` / `meeting` / `task` / `activity_log` / `comment`
  - `target_id`：整数目标 ID
  - 保留 `file`、`thumbnail`、`original_name`、`size`、`mime_type`、`uploaded_by`、`uploaded_at`、`is_image`、`width`、`height`；
- 预览接口继续要求登录、白名单 MIME、inline、`X-Content-Type-Options: nosniff`，非图片/缺失文件返回 404；
- 删除任务/子目标、删除评论/进展及删除单个附件时，清理原图、缩略图与附件记录；保留当前无孤儿文件测试；
- 任务/进展/评论表单的 multipart 上传字段名保持 `images`；附件上传字段保持 `file`。

## 5. 数据模型与迁移

### 5.1 目标模型清单

| Django 模型 | 目标 SQLAlchemy 模型 | 关键迁移说明 |
|---|---|---|
| `accounts.User` | `User` | 保留 AbstractUser 常用字段 + display_name/name/department/is_ldap；保留 password/is_staff/is_active/is_superuser/email/last_login/date_joined 等 |
| `initiatives.Membership` | `Membership` | `unique(initiative_id, user_id)`，role 枚举 |
| `Initiatives.Initiative` | `Initiative` | 日期、归档、created_by、时间戳 |
| `Goal` | `Goal` | sort_order、标题/描述、创建人 |
| `Meeting` | `Meeting` | attendees 多对多、host/created_by/updated_by、held_at |
| `Task` | `Task` | watchers 多对多、goal/meeting/assignee、priority/status/kind、completed_at/overdue_reminded_on |
| `TaskReminder` | `TaskReminder` | offset_minutes/remind_at 二选一约束、sent_at、created_by |
| `TaskComment` | `TaskComment` | parent 自关联、author 可空、评论/回复 |
| `Attachment` | `Attachment` | `content_type/object_id` 转为 `target_type/target_id`；保留图片元数据 |
| `ActivityLog` | `ActivityLog` | entity_type/entity_id、action、summary、changes JSON、note、actor 可空 |

保留的枚举值：Role（owner/member）、TaskKind（subgoal/leftover/other）、TaskStatus（not_started/in_progress/done/cancelled）、Priority（high/medium/low）以及现有 `TaskReminder` 二进制字段。

### 5.2 数据迁移策略

采用**新建干净 Flask 数据库 + 一次性导入脚本**，不尝试复用 Django 系统表：

1. 停止写入（应用与 cron），备份 `data/db.sqlite3`、`config.ini`、`media/`；
2. Alembic 建立目标 schema；
3. 运行 `flask migrate-from-django --source data/db.sqlite3 --report ...`：
   - 先 `--dry-run` 输出源/目标表行数、外键缺失、孤儿附件、媒体文件缺失、密码字段统计；
   - `--execute` 时按依赖顺序导入，保留主键 ID（稳定 URL/关联），保留创建/更新时间；
   - `django_content_type` → `target_type` 名称映射；
   - `accounts_user` 的 Django 密码哈希原样导入，通过兼容校验器继续登录；
   - 丢弃 Django `auth_*` 权限表、`django_session`、`django_migrations`、`django_admin_log`、`django_content_type` 等系统表数据；
   - 媒体文件不复制迁移，保留原 `media/` 目录路径并校验记录指向的文件/缩略图存在性；
   - 转换时间格式并核对时区（UTC 存储、Asia/Shanghai 业务规则）；
   - 处理字段默认值与空值（如旧数据 `is_image` 按 MIME 回填的兼容策略另见待确认项）。
4. 输出验证报告：表计数、外键完整性、抽样任务/评论/附件对比、登录样例、旧 URL 访问验证；
5. 切换后保留旧 Django 数据库与旧代码部署包作为回滚快照，至少一个发布周期。

### 5.3 回滚策略

- 切换前完整备份数据库与媒体目录；
- 若验收失败：停止 gunicorn，恢复到旧 Django 代码与旧数据库/媒体快照，cron 切回旧命令；
- 迁移期间不双写，避免两套 ORM 事务与附件清理规则互相污染；
- 回滚窗口内不接收业务写入或明确公告只读维护窗口。

## 6. 模板、前端与静态资源

- 保留 `static/css/app.css`、`static/css/admin.css`、`static/js/app.js` 的设计体系与主要 DOM/JS 契约；
- Jinja2 迁移规则：
  - `{% url 'name' args %}` → `url_for('blueprint.name', ...)`
  - `{% csrf_token %}` → 隐藏 `csrf_token()` 字段
  - `{% load initiative_extras %}` 自定义过滤器 → Jinja2 filters：`highlight_activity`、`highlight_mentions`、`relative_time`、日期格式、模型 label/get_status_display 等辅助函数
  - `{% include %}` 拆分模板保留；邮件 HTML 模板转换为 Jinja2 并维持纯文本 + HTML；
  - flash messages 使用 Jinja2 context 显示；
  - 表单错误、默认值、选择项保持中文与现有交互。
- 现有 `app.js` 能不改则不改；如端点/HTML 字段有调整，必须先以契约测试锁定 JSON 结构、data 属性和 CSS 类名；
- 1440/1920px 视觉回归验收；保持 Precision Instrument 规范，禁止外网资源。

## 7. 测试与验收

### 7.1 测试架构

- pytest + Flask test client + 独立临时 SQLite 测试库 + Alembic 迁移；
- 单元测试：权限矩阵、进度计算、目标/任务/会议/成员服务、提醒计算与去重、附件图片校验清理、通知内容、导出、洞察统计；
- 集成测试：登录/LDAP 模拟、页面渲染、AJAX 抽屉/进展/评论/提醒、附件上传/预览/删除、配置页、后台 CRUD；
- 契约测试：所有前端 JS 使用的 URL、multipart 字段名、JSON keys、HTML data 属性、状态码；
- 迁移测试：Django 示例 SQLite 源库 → 新库 dry-run/execute，断言行数、ID、外键、附件/缩略图、密码校验；
- 浏览器验收：1440px 关键链路（登录→专项→任务列表/看板/日历→抽屉进展/评论→图片 Lightbox→统计→配置页）。

### 7.2 功能对等验收清单

- [ ] 本地账号与 LDAP 登录、退出、冲突保护和应急管理员；
- [ ] 用户管理、LDAP 添加/同步；
- [ ] 专项、成员、Owner、归档只读与取消归档；
- [ ] 目标/子目标 CRUD 与删除策略；
- [ ] 任务列表筛选/排序/导出、看板拖拽、日历月视图、我的任务；
- [ ] 任务详情/抽屉、进展 Feed/分页/草稿/快捷完成/时间线筛选；
- [ ] 评论/回复/@提及/关注人/自动关注与邮件通知去重；
- [ ] 任务级多提醒、默认 T-N、逾期每日、发送去重；
- [ ] 附件/进展图片/评论图片上传、校验、缩略图、Lightbox、预览权限、清理；
- [ ] 会议纪要与遗留事项转任务；
- [ ] `/overview/` 指标、专项概览、成员负载、近期关注；
- [ ] `/manage/config/` 配置读写/校验/密钥掩码/权限；
- [ ] 中文后台对 10 个模型的 CRUD 能力；
- [ ] CLI 命令与 cron；
- [ ] 数据迁移演练 + 回滚演练通过。

## 8. 实施阶段（不替代后续详细 Plan）

| 阶段 | 交付物 | 关键验收 |
|---|---|---|
| M0 基线冻结 | 路由/模型/权限/验收清单；源数据快照；停止相关功能并行改动 | 清单评审通过 |
| M1 Flask 地基 | app factory、配置加载、扩展、CLI、基础模板、错误页、CSRF、登录/密码兼容/LDAP | 登录与基础 RBAC 测试通过 |
| M2 数据层 | SQLAlchemy 模型、Alembic 基线、迁移命令（dry-run/execute/report） | 迁移演练无丢失、无孤儿 |
| M3 核心业务 | 专项、目标、成员、任务 CRUD/列表/详情 | 核心服务/视图测试、权限矩阵通过 |
| M4 协作与文件 | 进展、评论/关注、提醒/通知/邮件、附件/图片/缩略图/清理、导出 | 抽屉 AJAX、图片/附件、提醒测试通过 |
| M5 其余功能 | 会议/遗留事项、统计概览、配置管理页、中文后台、CLI/seed | 全部功能对等清单通过 |
| M6 全量回归 | pytest 全量、浏览器验收、迁移演练、性能/安全/备份检查 | 验收清单全绿 |
| M7 切换 | 维护窗口、最终备份、正式迁移、启动 Flask/cron、观察、旧 Django 归档回滚点 | 线上验证通过；回滚预案可执行 |

## 9. 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 模板/JS 契约漂移 | 页面功能不可用 | 先冻结 URL/JSON/data-attr 契约，逐页比对测试，保留旧前端 JS 不变优先 |
| 密码/LDAP 行为变化 | 用户无法登录 | 兼容 Django PBKDF2 校验器；LDAP 冲突规则显式测试；保留本地应急账号 |
| 数据迁移遗漏/孤儿附件 | 历史数据或图片丢失 | 只读源库 + dry-run 报告 + 计数/外键/文件校验 + 抽样对比 + 回滚快照 |
| 权限规则遗漏 | 数据越权 | 权限矩阵原样移植并扩充正反向测试（匿名/成员/Owner/管理员/归档/取消任务） |
| 后台管理能力不足 | 管理员无法维护数据 | 明确后台范围；用 Flask-Admin 或 staff CRUD 做功能对照验收 |
| 事务与文件清理不一致 | 留下孤儿文件/半条记录 | 所有写操作显式事务；文件写入登记并在异常/回滚清理；复用现有图片/附件测试 |
| 时间/提醒规则偏移 | 提醒日期错误 | 统一 UTC 存储 + Asia/Shanghai 转换；移植提醒时间测试（含截止日 18:00、逾期、改期） |
| 迁移期继续加功能导致返工 | 工期与质量风险 | 迁移完成前冻结新功能（尤其聊天适配器）；聊天通知放在功能对等后的下一阶段 |
| 安全默认能力下降 | 漏洞/配置错误 | Flask-WTF CSRF、Secure Cookie、安全响应头、安全跳转、上传白名单、预览鉴权逐项列入验收 |

## 10. 待确认决策

1. **后台实现方式**：使用 Flask-Admin（中文标签 + 模板定制）还是无外部 Admin 依赖的 staff CRUD 页面？需确认是否要求完整复刻 Django Admin 的权限/历史日志能力；本 SPEC 默认要求“10 个模型可管理 + 用户管理/配置页/关键业务权限”等价，不要求复刻 Django Admin 内部机制。
2. **密码兼容策略**：默认保留 Django `pbkdf2_sha256` 哈希兼容登录，避免重置；确认是否允许强制重置本地密码以简化实现。
3. **数据库**：默认继续 SQLite；确认是否借迁移改为 PostgreSQL（会显著增加迁移、备份和部署工作量）。
4. **切换方式**：默认维护窗口一次性切换、不双写；确认是否接受短暂停机，以及回滚快照保留周期。
5. **聊天工具通知**：自研聊天工具应用消息私聊适配器与 `[chat]` 配置放在 Flask 对等上线后的下一阶段实施；确认是否同意先迁移、后聊天通知。
6. **旧数据兼容**：旧附件 `is_image` 按 MIME 回填、原图 EXIF 清理/缩略图统一处理是否纳入迁移数据修复范围。
7. **后台历史日志**：是否必须保留 `django_admin_log` 一类管理操作记录；当前业务审计以 `ActivityLog` 为主，默认不迁移 Django 系统表日志。
