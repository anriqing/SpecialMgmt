# Flask 迁移功能对等验收清单

- 验收日期：2027-01-01（最终审查修复后全量复跑 211 passed）
- 代码基线：Task 1–16 Flask 迁移提交（`flask_app/`、`flask_tests/`），旧 Django 代码保留用于回滚对照。
- 自动化结果：`./.venv/Scripts/python.exe -m pytest flask_tests -q` → **211 passed**；`python -m compileall flask_app` → 通过；`node --check static/js/app.js` → 通过。
- 浏览器验收：Flask dev server 在临时 SQLite/媒体目录 + `seed-performance-demo` 数据上验证；1440×900 与 1920×1080 抽查；控制台无错误、页面无横向溢出。

## 1. 功能对等清单

| 模块 | 功能点 | 实现/路由 | 自动化覆盖 | 浏览器/演练 | 状态 |
| --- | --- | --- | --- | --- | --- |
| 应用工厂/配置 | `create_app`、config.ini 加载、环境变量覆盖、静态与模板路径、CSRF 字段名 `csrfmiddlewaretoken` | `flask_app/__init__.py`、`config.py`、`extensions.py` | `test_app_factory.py`、`test_config.py`、`test_filters.py` | 配置页可读取/展示配置 | 完成 |
| 账号与认证 | 本地登录、登录失败提示、登出、密码哈希兼容 Django PBKDF2、`!` 不可用密码 | `/login/`、`/logout/`、`services/accounts.py` | `test_auth.py` | 登录/退出与错误密码流程 | 完成 |
| LDAP | LDAP 登录、本地账号冲突拦截、同步用户、添加 LDAP 用户、LDAP 禁用提示 | `services/accounts.py`、`/manage/users/*` | `test_ldap.py`、`test_user_management.py`、`test_cli.py`（mock） | 未连真实 LDAP；CLI 与 mock 覆盖 | 完成（mock） |
| 用户管理 | 用户列表、角色/状态筛选、管理员/启用/LDAP 标签、添加 LDAP、同步 LDAP | `/manage/users/` | `test_user_management.py` | 浏览器可访问（staff） | 完成 |
| 配置管理 | 读取/校验/原子写入 config.ini，敏感项回显策略 | `/manage/config/`、`config_store.py`、`forms/config_forms.py` | `test_config_page.py` | 浏览器可访问，33 个输入控件 | 完成 |
| 专项 | 列表/筛选/新建/详情/编辑/Owner 管理/归档、进度统计、最近动态 | `/`、`/initiatives/*` | `test_initiatives_service.py`、`test_views_initiatives.py` | 列表与详情（日期显示已修复） | 完成 |
| 目标 | 目标列表、创建/编辑、删除目标/子目标、附件清理、进度 | `/goals/*`、`/subgoals/*` | `test_goals_service.py`、`test_goal_deletion.py`、`test_views_goals.py` | 目标页与删除弹窗 DOM 已覆盖 | 完成 |
| 成员 | 成员列表、添加/移除、角色权限 | `/initiatives/<pk>/members/*` | `test_members_service.py`、`test_views_members.py` | 已覆盖契约 | 完成 |
| 任务列表 | 多维筛选（类型/状态/负责人/目标/关键字/排序/逾期/临期）、分页、自动筛选 | `/initiatives/<pk>/tasks/` | `test_views_task_list.py`、`test_contracts.py` | 1440 下无溢出，23 条任务 | 完成 |
| 看板 | 状态列、拖拽更新状态/进度（AJAX JSON 契约）、无权限只读 | `?view=board`、`/tasks/<pk>/progress/` | `test_views_task_list.py`、`test_contracts.py` | 4 列 23 卡片，DOM 契约通过 | 完成 |
| 日历 | 月视图、上月/下月、保留筛选参数、未设置截止日期计数 | `?view=calendar` | `test_views_task_list.py`、`test_contracts.py` | 35 格、19 个日历任务、4 个无日期 | 完成 |
| 导出 | 按当前筛选导出 xlsx、正确的 Content-Type/Disposition | `/initiatives/<pk>/tasks/export/` | `test_exports.py`、`test_views_task_list.py`、`test_contracts.py` | 接口/headers 已验证 | 完成 |
| 任务详情/编辑/新建 | 详情信息、状态/进度/字段编辑、已停用负责人保留、权限与归档只读 | `/tasks/<pk>/`、`/tasks/<pk>/edit/`、`/initiatives/<pk>/tasks/new/` | `test_views_task_detail.py`、`test_tasks_service.py`、`test_task_progress_service.py` | 任务详情页正常 | 完成 |
| 我的任务 | 逾期/临期/其他/已完成分组、关键字筛选、行内进展表单 | `/my-tasks/` | `test_views_my_tasks.py`、`test_contracts.py` | 7 条任务与 7 个行内表单 | 完成 |
| 任务抽屉 | 摘要、进展/讨论/信息三标签、AJAX 提交、行内状态/进度同步、分页加载 | `/tasks/<pk>/drawer/`、progress/feed | `test_task_drawer.py`、`test_contracts.py` | 打开抽屉提交进展，摘要与列表行同步更新 | 完成 |
| 进展与时间线 | 进展说明、字段变更高亮、时间线分类筛选、详情/抽屉一致 | `_timeline.html`、`_progress_feed_items.html` | `test_views_task_detail.py`、`test_task_drawer.py`、`test_contracts.py` | 抽屉提交后立即显示进展记录 | 完成 |
| 评论与回复 | 评论/回复（二级扁平）、@提及、附件图片、AJAX 面板刷新、HTML 转义 | `/tasks/<pk>/comments/add/` | `test_comments.py`、`test_attachments_service.py`、`test_contracts.py` | 抽屉发评论成功显示 | 完成 |
| 关注人 | 关注/取消关注、评论自动关注、抽屉/详情按钮同步 | `/tasks/<pk>/watch/` | `test_comments.py`、`test_contracts.py` | 切换关注按钮状态成功 | 完成 |
| 任务提醒 | 默认截止前 N 天、逾期每日、多提醒（相对/绝对）、提醒面板 AJAX、定时发送引擎 | `/tasks/<pk>/reminders/*`、`send-reminders` | `test_reminders.py`、`test_task_reminders.py`、`test_cli.py`、`test_notifications.py` | 无截止日期任务提示正确（面板）；有日期场景由自动化覆盖 | 完成 |
| 邮件通知 | 分配邮件、进展/评论/回复关注人邮件、@提及去重、HTML+纯文本模板、EMAIL_ENABLED 开关 | `services/notifications.py`、`templates/emails/task_notification.html` | `test_notifications.py`、`test_comments.py`、`test_reminders.py`（Flask-Mail record_messages） | 未连真实 SMTP；模板与收件人由测试验证 | 完成（测试级） |
| 附件 | 上传/下载/删除、权限、活动日志、目标删除清理、非图片预览拒绝 | `/attachments/<pk>/*`、`services/attachments.py` | `test_attachments_service.py`、`test_views_attachments.py`、`test_views_meetings.py`、`test_contracts.py` | 浏览器上传 PNG 成功 | 完成 |
| 图片 | Pillow 校验（JPG/PNG/WebP/GIF、拒 SVG/损坏/超限）、缩略图、EXIF、EXIF 旋转、进展/评论图片、Lightbox | `services/images.py`、`_image_uploader.html`、base lightbox | `test_image_processing.py`、`test_views_attachments.py`、`test_contracts.py` | 上传后预览图加载、Lightbox 打开并显示“1 / 1”与下载链接 | 完成 |
| 会议纪要 | 列表筛选（含遗留/我主持）、详情、新建/编辑、遗留事项任务、目标/子目标归属 | `/initiatives/<pk>/meetings/*`、`/meetings/*` | `test_meetings_service.py`、`test_views_meetings.py` | 列表与表单已覆盖契约 | 完成 |
| 统计与管理 | 总览指标、需要关注任务列表、我的任务/专项入口 | `/overview/` | `test_insights_service.py`、`test_overview.py` | 浏览器访问正常（5 个指标卡） | 完成 |
| 后台管理 | Flask-Admin 中文后台、10 个模型列表、搜索/过滤/分页、User 隐藏密码哈希、staff-only、ActivityLog 只读 | `/admin/`、`views/admin.py` | `test_admin.py` | 后台首页与任务列表中文列名，无横向溢出 | 完成 |
| 错误处理 | 权限 403、校验 400、404/500 中文错误页、AJAX 错误 JSON、`next` 安全跳转 | `create_app` errorhandlers、views | `test_routes.py`、`test_contracts.py`、`test_auth.py` | 无控制台错误 | 完成 |
| 数据迁移 | `migrate-from-django` dry-run/execute、只读源库、ContentType/附件映射、is_image 回填、外键孤儿、媒体校验、密码统计、报告 JSON、目标非空拒绝/`--replace`、失败回滚 | `flask_app/migration/*`、`cli.py` | `test_migration_command.py`（fixture 旧库） | 使用 `data/db.sqlite3` 副本演练成功（见下） | 完成 |
| CLI | `send-reminders`、`sync-ldap-users`、`add-ldap-user`、`seed-performance-demo`、`migrate-from-django` | `flask_app/cli.py` | `test_cli.py`、`test_migration_command.py` | seed 命令用于浏览器验收数据 | 完成 |

## 2. 迁移演练结果（2027-01-01）

演练方式：将当前 `data/db.sqlite3` 复制到临时目录备份；新建临时目标库执行 `flask db upgrade`；对真实源库执行 `--dry-run` 与 `--execute`；媒体来源为当前 `media/`；报告写入临时目录（未入库、不含敏感字段）。

| 项目 | 结果 |
| --- | --- |
| 模式 | dry-run 与 execute 均退出码 0，报告 `ok: true`、`failures: []` |
| users | 12 -> 12 |
| initiatives | 5 -> 5 |
| memberships | 20 -> 20 |
| goals | 12 -> 12 |
| meetings | 9 -> 9 |
| meeting_attendees | 39 -> 39 |
| tasks | 56 -> 56 |
| task_watchers | 0 -> 0 |
| task_reminders | 0 -> 0 |
| task_comments | 0 -> 0 |
| attachments | 6 -> 6 |
| activity_logs | 149 -> 149 |
| 外键孤儿 | 0 |
| 附件文件 | 6 个检查，缺失 0 |
| 缩略图 | 0 个检查，缺失 0（旧数据未生成缩略图） |
| 密码哈希 | 总计 12：可用 11（pbkdf2_sha256 11），不可用（! 前缀）1，空 0 |
| 源库保护 | 源库只读打开；演练前后源库文件哈希一致 |

## 3. 浏览器验收记录

环境：Flask dev server（临时 SQLite/媒体/配置）+ `seed-performance-demo` 演示专项 + 浏览器上传的真实 Canvas PNG；账号 `liuyang`（Owner）与 `admin`（staff）。

- 1440×900：登录页、专项列表、专项详情、任务列表/看板/日历、任务详情、任务抽屉、我的任务、统计与管理、配置页、后台任务列表；`document.documentElement.scrollWidth - window.innerWidth ≤ 0`（无横向溢出）；控制台错误 0。
- 1920×1080：任务详情页无横向溢出，布局正常。
- 任务抽屉：打开任务 → 提交进展（状态改为进行中，进度 55，填写说明）→ 摘要/进度条/列表行同步更新，进展记录出现；切换讨论标签发表评论成功；关注按钮切换成功。
- 图片：通过任务详情附件表单上传 PNG → 重新加载后缩略图展示 → 点击打开 Lightbox，标题、计数“1 / 1”、下载链接与图片加载均正常。
- 修复项：发现专项日期显示为字面量 `Y.m.d`（模板误用 Django 日期格式），已改为 `%Y.%m.%d` 并复验为 `2026.12.04 / 2027.04.07`；任务抽屉 `next` 参数去除多余尾部 `?`。
- LDAP 与真实 SMTP 不在本次浏览器环境启用；分别由 mock 测试与 Flask-Mail 捕获测试覆盖。

## 4. 已知限制与后续

- 真实 LDAP 服务器、真实 SMTP 服务器需在切换演练环境做一次连通性验证。
- `seed-performance-demo` 保留 4 目标/23 任务/3 会议，未复制旧命令中的 3 个示例附件（迁移不依赖该命令）。
- WTForms tuple choices 的 DeprecationWarning 与一处测试 fixture SAWarning 非阻断，已记录为 deferred minor。
- 自研聊天工具提醒（`[chat]` 配置与出站投递）属于独立计划，不在本次 Flask 框架迁移范围内。
- 旧 Django 代码暂时保留用于回滚；按 `docs/flask-migration-runbook.md` 至少观察一个发布周期后再下线。
