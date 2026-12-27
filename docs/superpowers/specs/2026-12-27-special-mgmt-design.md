# 专项管理系统（SpecialMgmt）设计文档

日期：2026-12-27
状态：待确认

## 1. 背景与意图

公司专项工作目前靠群聊 + Excel 管理：消息分散、进展难追踪。需要一个统一的内网 Web 系统，让登录用户在同一个页面看到每个专项的背景、目标与子目标、任务、进展、会议结论和遗留事项；任务可分配给 LDAP 用户，由被分配人更新进展。

规模：公司内网部署，Linux，不使用 Docker；用户 ≤ 50，专项 ≤ 10。

## 2. 目标 / 非目标 / 反目标

**目标**

- 每个专项一个主页，集中呈现背景、目标进度、任务、会议纪要、遗留事项和动态。
- 子目标与遗留事项统一作为可跟踪、可指派、可统计的任务。
- 会议纪要包含结论和遗留事项，遗留事项直接生成任务。
- LDAP 登录；系统管理员建专项并指定 Owner；Owner 分任务、Member 更新自己任务的进展。
- "我的任务"跨专项视图、临期/逾期邮件提醒、操作历史、附件上传、Excel 导出。

**非目标（首期不做）**

- 移动 App、实时消息推送、审批流、工时统计、甘特图/任务依赖、多人实时编辑、LDAP 写回。
- 对外用户注册、多租户、前后端分离 SPA、Docker/K8s 部署。

**反目标（做出来算失败）**

- 比 Excel 更难操作；页面依赖外网资源（CDN、在线字体）；LDAP 不可用时系统完全无法登录（保留本地账号兜底）。

## 3. 约束

- 技术栈（已定）：Python 3.12 + Django 5.2 LTS + SQLite + Django 模板 + Bootstrap 5（静态资源随项目本地打包）+ 少量原生 JS。
- 部署（已定）：Linux，无 Docker。gunicorn + nginx + systemd；SQLite 单文件；附件落本地磁盘；定时任务用 cron 调 Django 管理命令。
- 公司 LDAP 细节尚未提供：实现配置项和对接代码，`LDAP_ENABLED=false` 时退回纯本地账号。
- 界面语言中文；时区 Asia/Shanghai。

## 4. 方案选择（已拍板）

- **方案一（选用）**：单体 Django 应用 + 统一任务模型。子目标、遗留事项、手工任务都是 Task，以 kind 区分；"我的任务"、提醒、统计只查一张表。
- 方案二（弃）：子目标单独建表、遗留事项转普通任务——字段和统计两套来源，复杂。
- 方案三（弃）：Django API + Vue SPA——50 人内网工具，收益不抵两套代码和 Node 构建链成本。

## 5. 数据模型

Django app：`accounts`（用户与认证）、`initiatives`（业务）。

### 5.1 User（自定义用户模型 `accounts.User`，项目初始即设 `AUTH_USER_MODEL`）

继承 `AbstractUser`，增加：

| 字段 | 说明 |
|---|---|
| `display_name` | 显示姓名（LDAP displayName 或本地手填） |
| `is_ldap` | 来源 LDAP 的账号为 True；LDAP 账号不能走本地密码登录 |

- 本地账号：`createsuperuser` 或后台创建，用于开发调试和 LDAP 故障时的应急管理员。
- LDAP 账号首次登录自动创建，见 §9。
- 系统管理员 = `is_staff`（可进 Django 管理后台）。

### 5.2 Membership（专项成员与角色）

- 字段：`initiative` FK、`user` FK、`role`（`owner` / `member`），`unique(initiative, user)`。
- 一个专项可有多个 Owner。
- 只有系统管理员能建专项、指定/变更 Owner；Owner 可以添加/移除 Member（从本地用户表选人）。
- 移除 Member 不改变其已分配任务，Owner 负责改派；不能通过成员页移除 Owner。

### 5.3 Initiative（专项）

- `name` 名称、`background` 背景说明（多行纯文本）、`start_date` / `end_date` 计划起止（可空）、`is_archived` 归档、`created_by`、`created_at`、`updated_at`。
- 业务页面不提供删除，只归档：系统管理员在专项编辑页归档/取消归档。
- **归档 = 冻结只读**：归档后专项信息、目标、任务、会议、成员、附件和进展更新全部不可再修改，仍可查看和导出；仍出现在专项列表并带"已归档"标记；其任务不进入"我的任务"、不发提醒。取消归档后恢复。系统管理员取消归档是唯一允许对已归档专项执行的操作。

### 5.4 Goal（专项目标）

- `initiative` FK、`title`、`description`、`sort_order`、`created_by`、`created_at`、`updated_at`。
- 进度不落库，实时按子目标计算（§7.1）。
- 业务页面不提供删除，只可编辑。

### 5.5 Task（任务，三种类型一张表）

| 字段 | 说明 |
|---|---|
| `initiative` FK | 冗余自 goal/meeting，用于列表、权限、导出直接过滤；创建时强制一致 |
| `kind` | `subgoal` 子目标 / `leftover` 遗留事项 / `other` 其他任务 |
| `goal` FK 可空 | `subgoal` 必填；`other` 可选（"属于哪个目标"）；`leftover` 可选 |
| `meeting` FK 可空 | `leftover` 必填 |
| `title`、`description` | 标题、描述（多行纯文本） |
| `assignee` FK User 可空 | 负责人；允许未分配，未分配任务只有 Owner/管理员能编辑 |
| `status` | `not_started` 未开始 / `in_progress` 进行中 / `done` 已完成 / `cancelled` 已取消，默认未开始 |
| `progress` | 0–100 整数，默认 0 |
| `priority` | `high` 高 / `medium` 中 / `low` 低，默认中 |
| `due_date` | 截止日期，可空 |
| `created_by`、`created_at`、`updated_at`、`completed_at` | 审计字段 |

- 一致性规则：变为 `done` 时 `progress` 强制 100 并写 `completed_at`；离开 `done` 清空 `completed_at`；`cancelled` 不参与进度统计与提醒。
- 业务页面不提供任务删除：作废用"已取消"。测试脏数据由管理员后台清理。
- 索引：`(initiative, status)`、`(initiative, kind)`、`assignee`、`due_date`。

### 5.6 Meeting（会议纪要）

- `initiative` FK、`title` 主题、`held_at` 会议时间（DateTime）、`location` 地点（可空）。
- `host` 主持人 FK User 可空；`attendees` M2M User（从本地用户表多选）；`other_attendees` 文本（可选，非系统用户的参会人）。
- `content` 纪要正文（多行纯文本，可空）；`conclusions` 会议结论（多行纯文本，必填）。
- `created_by`、`updated_by`、`created_at`、`updated_at`。
- 业务页面不提供删除，只可编辑。
- 遗留事项不是独立文本字段，就是 `kind=leftover` 的 Task，随会议表单一起维护（§7.3）。

### 5.7 Attachment（附件）

- 通用挂载：`content_type` + `object_id`（GenericForeignKey），可挂在 Initiative / Meeting / Task。
- `file`（存 `MEDIA_ROOT/attachments/YYYY/MM/<随机前缀>_<原名>`）、`original_name`、`size`、`content_type`、`uploaded_by`、`uploaded_at`。
- 单文件上限 `ATTACHMENT_MAX_MB`（默认 20）；不做类型白名单；下载一律经登录校验的视图以 `Content-Disposition: attachment` 返回，不直接暴露媒体目录。
- 权限：Owner 可对本专项任何对象上传/移除；Member 只能给自己被分配的任务上传，并删除自己上传的附件。
- 删除附件同时删磁盘文件。

### 5.8 ActivityLog（操作历史）

- `initiative` FK（冗余，便于按专项筛选）、`entity_type`、`entity_id`、`actor` FK、`action`、`summary`（人可读摘要）、`changes`（JSON：`[{field, old, new}]`，可空）、`note`（进展说明，可空）、`created_at`。
- 只增不改不删。记录范围：专项信息修改、归档/取消归档、目标增改、任务创建/编辑/分配变更/状态与进度更新/取消、会议创建与修改、成员与 Owner 增减、附件上传/移除。
- 所有业务写入（包括系统管理员在业务页面的操作）走同一服务层并记录；Django 管理后台仅作应急清理，后台改动不写 ActivityLog、不发邮件。
- 任务详情页时间线 = 该任务日志（含进展说明）按时间倒序；专项主页"最近动态"显示该专项最近 N 条。

## 6. 角色与权限矩阵

系统角色：系统管理员（is_staff）、专项 Owner、专项 Member、普通登录用户（非该专项成员）。

| 操作 | 系统管理员 | 专项 Owner | 专项 Member | 其他登录用户 |
|---|---|---|---|---|
| 查看所有专项的页面、附件、历史、导出 | ✓ | ✓ | ✓ | ✓ |
| 建专项、指定/变更 Owner、归档 | ✓ | ✗ | ✗ | ✗ |
| 编辑专项信息、目标、会议、任务全字段 | ✓（全部专项） | ✓（自己的专项） | ✗ | ✗ |
| 添加/移除 Member | ✓ | ✓ | ✗ | ✗ |
| 改自己任务的状态/进度/进展说明 | ✓ | ✓（若为负责人） | ✓（仅自己负责的任务） | ✓（仅自己负责的任务） |
| 给任务上传附件 | ✓ | ✓ | ✓（仅自己负责的任务） | ✓（仅自己负责的任务） |

规则：

- 所有业务页面 `login_required`；权限在视图 + 表单层做对象级校验，越权返回 403。
- 任务被分配给非该专项成员时，自动把对方加为 Member（不自动移除）。
- "负责人"（可为任何人）与"Member"（专项成员身份）是两回事；被分配后自动获得 Member 身份，符合上一条。
- 系统管理员建专项、指定/变更 Owner、归档都走业务页面（`/initiatives/new/` 和专项编辑页），与 Owner 的写入走同一服务层，同样记入操作历史、触发分配邮件。
- 已归档专项对所有角色只读，唯一例外是系统管理员取消归档。
- "我的任务"对任何登录用户开放，显示 `assignee=自己` 的任务（已归档专项除外）。

## 7. 业务规则

### 7.1 进度与期限

- 目标进度 = 该目标下 `kind=subgoal` 且状态 ≠ cancelled 的任务 `progress` 平均值，四舍五入取整；无子目标显示"—"。
- 专项整体进度 = 所有有子目标的目标进度平均值；无则"—"。
- 逾期：`due_date < 今天` 且状态 ∉ {done, cancelled}。
- 临期：`今天 ≤ due_date ≤ 今天 + REMINDER_DAYS_BEFORE`（默认 3 天）且状态 ∉ {done, cancelled}。

### 7.2 进展更新

- 被分配人（或 Owner/管理员）在任务详情或"我的任务"中提交：状态、进度%、进展说明（可选）。
- 保存时写一条 ActivityLog（note = 进展说明）；状态与进度变化记入 changes。
- `done` 时进度强制 100。

### 7.3 会议遗留事项

- 会议新建/编辑页内嵌遗留事项列表：每行 = 事项标题 + 负责人（可空）+ 截止日期（可空）+ 描述（可空）。
- 保存会议时：新行创建 `Task(kind=leftover, meeting=该会议, initiative=会议所属专项)`；已有行只允许修改标题/描述/负责人/截止日期；不提供从会议侧删除——作废请到任务页改为"已取消"。
- 遗留事项任务正常出现在任务列表、"我的任务"、提醒和统计中。

### 7.4 邮件通知

- 触发：
  1. **任务分配**：创建或改派时 `assignee` 变为非空 → 邮件发给新负责人，含专项、任务标题、截止日期、链接。
  2. **每日提醒**：cron 每天 08:30 调 `manage.py send_reminders`——临期与逾期任务发给负责人；无负责人的临期与逾期任务发给该专项所有 Owner；已归档专项不参与。同一任务、同一人、同一次运行最多一封（同时逾期和临期时按逾期算）。
- SMTP 用环境变量配置；`EMAIL_TIMEOUT=10`；`EMAIL_ENABLED=false` 时跳过发送只记日志（开发默认 false）。
- 业务操作里的邮件发送失败只记日志，不阻塞保存。
- 邮件中的链接前缀取 `SITE_URL`。

### 7.5 Excel 导出

- openpyxl 生成 `.xlsx` 下载；列：专项、类型、标题、所属目标、来源会议、负责人、状态、进度%、优先级、截止日期、是否逾期、创建时间、完成时间。
- 导出遵循当前列表的筛选条件；表头中文。

## 8. URL 与页面

模板用 Django templates + Bootstrap 5，桌面为主，移动端基本可用。

| 路径 | 页面 |
|---|---|
| `/login/`、`/logout/` | 登录（用户名+密码，LDAP 或本地）、退出 |
| `/` | 专项列表（卡片：名称、整体进度、我的角色、是否归档） |
| `/initiatives/<id>/` | 专项主页：背景、目标进度条、任务统计（各状态计数、逾期数）、近期会议、遗留事项摘要、最近动态 |
| `/initiatives/<id>/goals/` | 目标与子目标；Owner 可增改目标、增改子目标 |
| `/initiatives/<id>/tasks/` | 任务列表：筛选（类型/状态/负责人/是否逾期/关键词）、排序（截止日期/更新时间）、导出当前筛选 |
| `/tasks/<id>/` | 任务详情：字段、进展更新表单（负责人可见）、附件、时间线、Owner 完整编辑表单 |
| `/initiatives/<id>/meetings/` | 会议列表 |
| `/meetings/new/`、`/meetings/<id>/`、`/meetings/<id>/edit/` | 新建、详情、编辑（含遗留事项行） |
| `/initiatives/<id>/members/` | 成员管理（Owner） |
| `/my-tasks/` | 我的任务（默认只看未完成，分组：已逾期 / 即将到期 / 其他 / 已完成；不含已归档专项） |
| `/initiatives/new/` | 建专项并指定 Owner（仅系统管理员）；专项编辑页内含 Owner 管理、归档/取消归档（仅系统管理员） |
| `/admin/` | Django 管理后台：仅用于用户/本地账号管理和应急数据清理（不写操作历史、不发邮件） |

- 附件：上传、下载、删除接口，全部鉴权。
- 表单校验失败回到原页面并显示中文错误；成功操作用 Django messages 提示。

## 9. LDAP 对接（预留配置）

- 依赖 `django-auth-ldap`。`AUTHENTICATION_BACKENDS`：`LDAP_ENABLED=true` 时 `[LDAPBackend, ModelBackend]`，否则 `[ModelBackend]`。
- 环境变量（写进 `.env.example`，公司信息留空）：

```
LDAP_ENABLED=false
LDAP_SERVER_URI=ldap://ldap.example.com:389
LDAP_BIND_DN=cn=svc-specialmgmt,ou=services,dc=example,dc=com
LDAP_BIND_PASSWORD=
LDAP_USER_SEARCH_BASE=ou=users,dc=example,dc=com
LDAP_USER_SEARCH_FILTER=(sAMAccountName=%(user)s)
LDAP_USER_ATTR_DISPLAY_NAME=displayName
LDAP_USER_ATTR_EMAIL=mail
LDAP_REQUIRED_GROUP=
LDAP_SYNC_USER_FILTER=(objectClass=person)
```

- 首次 LDAP 登录自动创建本地 User（`is_ldap=True`），每次登录按映射更新显示名和邮箱。
- `LDAP_REQUIRED_GROUP` 非空时要求用户属于该组 DN 才能登录（可选）。
- `manage.py sync_ldap_users`：按 `LDAP_SYNC_USER_FILTER` 搜索并 upsert 本地用户，让从未登录的人也能被选为负责人/参会人；`LDAP_ENABLED=false` 时提示并退出。定时或按需手工运行。
- **同名冲突不自动合并**：LDAP 登录时若同名账号已存在且 `is_ldap=False`，拒绝该次 LDAP 登录并记日志；`sync_ldap_users` 跳过该用户并在输出中列出冲突用户名，管理员先在后台重命名或停用本地账号后再同步。本地账号不会被 LDAP 覆盖；`is_ldap=True` 的账号不能用本地密码登录（ModelBackend 子类拒绝），只能走 LDAP。
- 本地账号始终可用：开发环境 + LDAP 故障应急。
- 用户选择控件统一搜本地用户表（`display_name` / `username`）。

## 10. 配置项（.env.example）

`SECRET_KEY`、`DEBUG`、`ALLOWED_HOSTS`、`SITE_URL`、`TIME_ZONE=Asia/Shanghai`、`SQLITE_PATH`（默认 `data/db.sqlite3`）、`MEDIA_ROOT`、`ATTACHMENT_MAX_MB=20`、`REMINDER_DAYS_BEFORE=3`、`EMAIL_ENABLED=false`、`EMAIL_HOST`、`EMAIL_PORT`、`EMAIL_HOST_USER`、`EMAIL_HOST_PASSWORD`、`EMAIL_USE_TLS`、`EMAIL_USE_SSL`、`DEFAULT_FROM_EMAIL`、`LDAP_*`（§9）。用 `django-environ` 从项目根目录 `.env` 读取。

## 11. 项目结构

```
SpecialMgmt/
  manage.py
  requirements.txt          # Django、django-auth-ldap、openpyxl、gunicorn、django-environ，固定版本
  .env.example
  specialmgmt/              # settings / urls / wsgi / asgi
  accounts/                 # User 模型、登录视图、LDAP 同步命令
  initiatives/              # 模型、服务层（进度/权限/历史/提醒/导出）、视图、表单、模板
  templates/
  static/vendor/bootstrap/  # 本地化静态资源
  deploy/                   # gunicorn.conf.py、specialmgmt.service、nginx.conf、crontab 示例
  docs/superpowers/specs/
```

服务层集中放：进度计算、权限判断、活动日志写入、提醒发送、Excel 导出，视图保持薄。

## 12. 部署与运维（Linux，无 Docker）

- `/opt/specialmgmt/` 下建 venv；`pip install -r requirements.txt`；`manage.py migrate`；`collectstatic`；`createsuperuser` 建本地管理员。
- gunicorn 监听 `127.0.0.1:8000`（2–4 worker；SQLite 单写者，本规模足够），配 systemd unit。
- nginx 反代并负责 `/static/`；附件和媒体不直接暴露，走应用鉴权下载。
- cron：每天 08:30 `manage.py send_reminders`；按需 `sync_ldap_users`；每日备份 `data/db.sqlite3` 和 `media/`。
- 日志写 stderr（journald）并可选文件。

## 13. 测试重点

- 权限矩阵：各角色对每类操作允许/拒绝，含跨专项越权、非成员访问写接口。
- 进度汇总、逾期/临期判定、取消任务不计入、done 强制 100%。
- 会议保存时遗留事项的创建与更新；会议侧不能删遗留事项。
- 归档专项只读（含进展更新与附件）、不进"我的任务"、不发提醒，取消归档后恢复。
- 提醒命令：临期、逾期均发负责人，无负责人的临期/逾期均发该专项 Owner；已取消、已归档不发；每人每任务每次运行最多一封。
- 导出内容与筛选条件一致。
- LDAP 关闭时本地登录可用；配置随环境变量切换（不依赖真实 LDAP 服务）；同名本地账号冲突时拒绝 LDAP 登录、同步跳过并列出冲突。
- 附件：下载需登录、以 attachment 返回、大小上限、权限校验。

## 14. 留给实现阶段的决定

- 模板样式细节、表单校验文案、分页大小、列表默认排序。
- 具体 URL 命名、模板拆分方式。
- 邮件正文措辞与 HTML 模板样式。
- 使用 Django 自带测试框架；依赖的补丁版本。
