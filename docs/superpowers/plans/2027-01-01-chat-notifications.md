# Chat Tool Notifications Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在保持现有 SMTP 邮件提醒完全兼容的前提下，增加统一通知层、按渠道/接收人的投递记录、聊天工具适配器与提醒渠道选择，为接入公司内部聊天工具做好可测试、可重试、可扩展的基础。

**Architecture:** 统一使用 `NotificationMessage` + `BaseChannel`；`EmailChannel` 封装现有邮件模板与发送；`ChatChannel` 通过 provider adapter 发送公司聊天工具消息（首个 provider 联调时确定，核心层与具体 provider 解耦）；`NotificationDelivery` 记录每任务/提醒/渠道/接收人的幂等投递状态；`plan_reminders` + `dispatch_pending` 通过 cron 驱动，`send_reminders` 保留为兼容入口。

**Tech Stack:** Django 5.2, SQLite, Django templates, 原生 JS/CSS, `urllib.request`（标准库 HTTP 客户端，不引入额外 HTTP 依赖）。

**Spec:** `docs/superpowers/specs/2027-01-01-task-images-and-chat-notifications-design.md`（子系统 B）

> 迁移编号说明：当前最新迁移为 `initiatives/0004_task_watchers_taskcomment.py`。若按 spec 顺序先完成图片计划（占用 `0005`），聊天模型迁移使用 `0006`；若单独先实施聊天计划，则运行 `makemigrations` 生成的 `0005` 文件即为对应迁移，其余文件名不变。

## Global Constraints

- `CHAT_ENABLED=false` 时现有邮件提醒、评论/@提及/关注人通知行为与测试必须保持不变。
- 密钥只写入 `config.ini` / 环境变量，不提交 Git；默认 `CHAT_PROVIDER=wecom` 仅作为待确认配置占位。
- 不引入 Redis/Celery/Docker；使用数据库表 + cron 管理命令。
- 页面与样式遵守 `docs/visual-style-guide.md`；通知管理数据在 Django 后台保持中文 verbose_name。
- 聊天消息只发送摘要与任务链接，不发送完整任务描述、敏感附件或未经授权内容；详细内容需登录系统查看。
- 所有新测试不得访问外网；聊天请求使用 mock/fake adapter。

## Review Focus

- 某条提醒有邮件 + 聊天两个渠道，邮件成功、聊天失败：重跑 dispatcher 时只能重试聊天，不能重复发邮件（Task 3/4）。
- 任务逾期每日提醒与默认/自定义提醒同一天同时触发：不能给同一用户发两条相同逾期/到期邮件或聊天消息（Task 3）。
- 用户没有 `ChatAccount`、聊天工具超时/限流/返回非 2xx：按 `CHAT_FALLBACK_TO_EMAIL` 回退邮件或记录 skipped/failed，不阻塞其他收件人（Task 4）。
- 评论/回复/@提及/关注人同时命中被 @ 用户：被 @ 用户只收到一次正确渠道消息，已 @ 的人不重复收到关注人通知（Task 6）。
- 旧数据库里已有 `TaskReminder.sent_at`、`Task.overdue_reminded_on`：升级后首次运行不能把历史已发送提醒重复补发（Task 3）。

---

### Task 1: 通知消息模型与邮件渠道适配器

**Files:**
- Create: `initiatives/services/notification_types.py`
- Create: `initiatives/services/channels.py`
- Modify: `initiatives/services/notifications.py`
- Test: `initiatives/tests/test_notification_channels.py`

**Interfaces:**
- Produces:
  - `NotificationMessage` dataclass：`event_type`, `task`, `recipient`, `title`, `text`, `url`, `subject`, `heading`, `intro`, `badge_label`, `badge_bg`, `badge_fg`, `metadata`
  - `DeliveryResult` dataclass：`ok: bool`, `error: str`, `retryable: bool`
  - `BaseChannel` protocol / 基类：`send(message: NotificationMessage) -> DeliveryResult`
  - `EmailChannel.send(message)` 复用现有邮件渲染/发送行为（提醒邮件对应 `_send_reminder_mail`，提及/关注人/分配邮件对应 `_send_task_email`），保留纯文本 + HTML 双版本
  - `get_channel(name: str) -> BaseChannel`（支持 `"email"`）；`BaseChannel.is_enabled() -> bool`（邮件渠道检查 `EMAIL_ENABLED`）

- [ ] **Step 1: Write failing test** — 使用 `@override_settings(EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SITE_URL=...)`：
  - 构造 `NotificationMessage`，`EmailChannel().send()` 返回 `ok=True`，`mail.outbox` 有 1 封纯文本 + HTML alternative；
  - 关闭 `EMAIL_ENABLED` 返回 `ok=False`/`retryable=False` 且不发信；
  - `get_channel("email")` 返回 `EmailChannel`，未知渠道抛 `ValidationError`。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_notification_channels -v 2`  
Expected: FAIL（模块不存在）

- [ ] **Step 3: Implement types/channels** — `EmailChannel` 内部回调现有 `_send_task_email` / `_send_reminder_mail` 或把邮件渲染/发送逻辑抽到 `channels.py` 的 `send_email_message`，`notifications.py` 保持现有公开函数委托到新渠道；`channels.get_channel("email")` 不因 `EMAIL_ENABLED` 抛错，而是由 `EmailChannel.send`/`is_enabled` 返回明确结果。
- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_notification_channels initiatives.tests.test_notifications initiatives.tests.test_reminders -v 2`  
Expected: PASS（既有邮件测试仍全绿）

- [ ] **Step 5: Commit**

```bash
git add initiatives/services/notification_types.py initiatives/services/channels.py initiatives/services/notifications.py initiatives/tests/test_notification_channels.py
git commit -m "refactor: add notification message and email channel abstraction"
```

---

### Task 2: ChatAccount、TaskReminder.channel 与 NotificationDelivery 模型

**Files:**
- Modify: `initiatives/models.py`
- Modify: `initiatives/admin.py`
- Create migration: `initiatives/migrations/0006_chat_account_and_notification_delivery.py`
- Test: `initiatives/tests/test_notification_models.py`

**Interfaces:**
- Produces:
  - `ChatAccount(user FK, provider char, external_id char, display_name char, is_active bool, timestamps)`，约束 `(provider, external_id)`、`(user, provider)` 唯一
  - `TaskReminder.channel` choices `email` / `chat` / `both`，默认 `email`
  - `NotificationDelivery(task FK, reminder FK nullable, channel char, recipient FK User, dedupe_key char unique, status choices pending/sent/failed/skipped, attempts int default 0, last_error text blank, sent_at nullable, timestamps)`
  - 中文 `verbose_name` / `verbose_name_plural`，后台注册 `ChatAccount`、`NotificationDelivery`

- [ ] **Step 1: Write failing test** —
  - `ChatAccount` 同 provider 同 external_id 重复创建触发 IntegrityError；同 user 同 provider 重复触发；
  - `TaskReminder` 默认 channel=`email`，可保存 `chat/both`；
  - `NotificationDelivery.dedupe_key` 重复触发 IntegrityError；默认 status=`pending`；
  - `makemigrations --check` 通过。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_notification_models -v 2`  
Expected: FAIL（模型不存在）

- [ ] **Step 3: Implement models + migration + admin**

按现有模型中文 verbose 样式添加；`NotificationDelivery.Meta` 加 ordering `["status", "created_at", "id"]` 或按查询需要；索引 `(status, channel)`、`(task, status)`；`TaskReminder.channel` 默认 `email` 不影响现有数据。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_notification_models -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/models.py initiatives/admin.py initiatives/migrations/0006_chat_account_and_notification_delivery.py initiatives/tests/test_notification_models.py
git commit -m "feat: add chat accounts, reminder channels and delivery records"
```

---

### Task 3: 提醒 Plan/Dispatch 引擎（邮件优先，兼容旧状态）

**Files:**
- Create: `initiatives/services/delivery.py`
- Modify: `initiatives/services/notifications.py`（`send_reminders` 委托给新引擎）
- Modify: `initiatives/services/reminders.py`（提供统一收件人解析 helper，如 `reminder_recipients(task)`）
- Modify: `initiatives/management/commands/send_reminders.py`（移除 `EMAIL_ENABLED` 前置拦截，统一调用 `send_reminders`，按渠道分别判断启用状态）
- Test: `initiatives/tests/test_reminders.py`, `initiatives/tests/test_delivery.py`

**Interfaces:**
- Consumes: Task 1 渠道、Task 2 Delivery/Channel
- Produces:
  - `plan_reminders(now=None) -> int`：创建 pending `NotificationDelivery`，返回新建数量
  - `dispatch_pending(*, limit=100, now=None) -> int`：处理 pending/failed 可重试记录，返回成功发送数；最大尝试次数使用 `getattr(settings, "CHAT_MAX_ATTEMPTS", 3)`
  - `send_reminders(now=None) -> int`：等价于 `plan_reminders(now); dispatch_pending(now=now)`；不再以 `settings.EMAIL_ENABLED` 作为全局开关，渠道是否启用由 `channel.is_enabled()` 决定
  - 投递 key 约定：`reminder:{reminder.id}:{channel}:{recipient_id}`、`overdue:{task.id}:{date:%Y%m%d}:{channel}:{recipient_id}`、`default:{task.id}:{date:%Y%m%d}:{channel}:{recipient_id}`
  - `NotificationDelivery` 状态迁移：pending → sent（写 sent_at）/ failed（attempts+1、last_error）/ skipped

- [ ] **Step 1: Write failing test** — `test_delivery.py` 用 fake channel/真实 ORM：
  - 默认提醒/自定义多提醒/逾期每日提醒分别生成预期 delivery 行，重复 `plan_reminders` 不新增（幂等）；
  - `TaskReminder.sent_at` 已有值的旧数据不重复生成 delivery；`Task.overdue_reminded_on == today` 不重复生成逾期 delivery；
  - `dispatch_pending` 发送成功后 status=sent，第二次不重复；
  - fake channel 抛 retryable 错误：status=failed、attempts 增加、失败原因记录，再次 dispatch 可重试；超过最大尝试次数的行为明确标记 failed/skipped；
  - 邮件渠道输出与旧 `test_reminders.py` 断言兼容（默认/多提醒/逾期去重/改期重置，包括过渡期 `TaskReminder.sent_at`、`Task.overdue_reminded_on` 写入与默认提醒记录创建）；
  - `EMAIL_ENABLED=False` 且存在其他可用渠道时，plan 仍生成该渠道 delivery（不会因邮件关闭整体跳过）；管理命令不再因 `EMAIL_ENABLED=False` 提前返回。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_delivery initiatives.tests.test_reminders -v 2`  
Expected: FAIL（新引擎不存在）

- [ ] **Step 3: Implement Plan/Dispatch**

`plan_reminders` 复用现有 `reminders.py` 的 `default_reminder_time` / `reminder_time` / `task_deadline` 判定；按任务收件人规则（负责人，未分配则 Owner）生成 delivery；默认提醒与任务级提醒互斥规则保持不变；逾期每日提醒仍优先于相对/默认提醒；`dispatch_pending` 通过 `get_channel(delivery.channel).send(message)` 发送，邮件消息与当前邮件标题/正文/徽标一致；过渡期保持旧字段写入以兼容现有测试与升级前状态：email-only 场景下成功发送任务级提醒后写 `TaskReminder.sent_at`，成功发送逾期邮件后写 `Task.overdue_reminded_on`，默认提醒仍创建对应的 `TaskReminder` 记录；`send_reminders` 兼容旧调用并返回已成功发送的 delivery 数量。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_delivery initiatives.tests.test_reminders initiatives.tests.test_task_reminders -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/services/delivery.py initiatives/services/notifications.py initiatives/services/reminders.py initiatives/management/commands/send_reminders.py initiatives/tests/test_delivery.py initiatives/tests/test_reminders.py
git commit -m "refactor: add delivery outbox for reminder scheduling"
```

---

### Task 4: 聊天渠道适配器、配置与联调命令

**Files:**
- Create: `initiatives/services/chat.py`
- Modify: `initiatives/services/channels.py`
- Modify: `initiatives/services/delivery.py`（聊天失败/无绑定→回退邮件投递）
- Modify: `specialmgmt/settings.py`
- Modify: `config.ini.example`
- Create: `initiatives/management/commands/test_chat_notification.py`
- Test: `initiatives/tests/test_chat_channel.py`

**Interfaces:**
- Consumes: `BaseChannel`, `NotificationMessage`, `NotificationDelivery`, `ChatAccount`
- Produces:
  - `ChatChannel.send(message) -> DeliveryResult`：按 `settings.CHAT_PROVIDER` 选择 adapter；未绑定 `ChatAccount` 返回 failure 且标记 `metadata["fallback_to_email"]=True`；`ChatChannel.is_enabled()` 检查 `CHAT_ENABLED`
  - `WebhookChatAdapter`（标准库 `urllib.request` POST JSON；测试中 mock `urlopen`）与 provider 接口骨架 `BaseChatAdapter`；首个 provider 可按公司工具实现（配置项 `CHAT_PROVIDER`、`CHAT_WEBHOOK_URL`、`CHAT_APP_*`）
  - `settings` 新配置：`CHAT_ENABLED=False`, `CHAT_PROVIDER`, `CHAT_WEBHOOK_URL`, `CHAT_CORP_ID`, `CHAT_AGENT_ID`, `CHAT_APP_SECRET`, `CHAT_DEFAULT_CHANNEL="email"`, `CHAT_FALLBACK_TO_EMAIL=True`, `CHAT_MAX_ATTEMPTS=3`
  - 管理命令：`manage.py test_chat_notification <username> [--message "..."]`，支持 `--dry-run`（不实际请求，打印 payload）

- [ ] **Step 1: Write failing test** — mock `urllib.request.urlopen`：
  - 已绑定 ChatAccount 的用户收到正确 JSON payload：标题、任务摘要、截止日期、`SITE_URL` 任务链接、@信息、image_count（如有）；断言不含完整任务描述；
  - HTTP 超时/500 返回 `DeliveryResult(ok=False, retryable=True, error=...)`；4xx 认证错误标记不可重试；
  - `CHAT_ENABLED=False` 时 `get_channel("chat")` 不发起网络请求；`ChatChannel.is_enabled()` 为 False，dispatch 将对应 delivery 标为 skipped；
  - 无 ChatAccount 且 `CHAT_FALLBACK_TO_EMAIL=True` 时 delivery dispatch 层为该收件人创建 email delivery（去重键区分渠道，不重复发已成功的邮件）；`False` 时标记 skipped 且 `last_error` 原因清晰；
  - `call_command("test_chat_notification", "alice", "--dry-run")` 输出预期 payload、exit 0。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_chat_channel -v 2`  
Expected: FAIL

- [ ] **Step 3: Implement settings/chat channel/adapter/command**

配置读取沿用 `_cfg` / `_cfg_bool` / `_cfg_int`；`ChatChannel` 查找 `ChatAccount(provider=settings.CHAT_PROVIDER, user=message.recipient, is_active=True)`；adapter 负责 HTTP 请求与错误分类；在 `delivery.py` 的 dispatch 层处理 `fallback_to_email`：仅当 `CHAT_FALLBACK_TO_EMAIL=True` 且该收件人有 email 且对应 email dedupe key 尚未存在/成功时创建 email delivery 并发送，聊天 delivery 记录原失败原因；命令只允许 `is_staff` 或通过 Django command 执行，测试命令不写入真实 delivery 或按 `--dry-run` 不发送。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_chat_channel initiatives.tests.test_delivery -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/services/chat.py initiatives/services/channels.py specialmgmt/settings.py config.ini.example initiatives/management/commands/test_chat_notification.py initiatives/tests/test_chat_channel.py
git commit -m "feat: add chat notification channel and integration command"
```

---

### Task 5: 提醒渠道选择与分渠道投递状态 UI

**Files:**
- Modify: `initiatives/views/tasks.py`（`reminder_context` 增加 channel / delivery 状态）
- Modify: `initiatives/templates/initiatives/_task_reminders.html`
- Modify: `initiatives/views/tasks.py`（`task_reminder_add` 接收 `channel`）
- Modify: `initiatives/services/reminders.py`（`add_reminder` 支持 `channel`，默认由配置决定）
- Modify: `static/css/app.css`
- Test: `initiatives/tests/test_task_reminders.py`, `initiatives/tests/test_notifications.py` 相关路由

**Interfaces:**
- Consumes: Task 2 `TaskReminder.channel`, Task 3 `NotificationDelivery`, Task 4 配置
- Produces:
  - `add_reminder(*, task, actor, offset_minutes=None, remind_at=None, channel=None) -> TaskReminder`；`channel` 校验为 `email/chat/both`，未传使用 `CHAT_DEFAULT_CHANNEL`（聊天未启用时回退 `email`）；当 `CHAT_ENABLED=false` 且显式传入 `chat/both` 时抛 `ValidationError("聊天工具通知未启用")`
  - `reminder_context(task, user)` 每项增加：`channel`, `channel_label`（邮件/聊天工具/邮件+聊天）, `delivery_statuses`（各渠道最近状态）
  - 任务详情/抽屉提醒添加表单出现“通知方式”下拉；列表显示渠道标签与投递状态（如 `邮件已发送` / `聊天工具失败，已回退邮件` / `待发送`）

- [ ] **Step 1: Write failing test** —
  - POST `task_reminder_add` 带 `channel="chat"` 保存 `TaskReminder.channel="chat"`；非法 channel 返回 400/错误消息；
  - `CHAT_ENABLED=false` 时默认渠道仍为 `email`；
  - 有 delivery 记录（email sent / chat failed）时提醒面板 HTML 显示对应状态文本，不显示笼统的单一“已发送”；
  - 抽屉 AJAX 添加/删除提醒返回的 HTML 含渠道选择与状态。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_task_reminders -v 2`  
Expected: FAIL

- [ ] **Step 3: Implement channel in reminder service/context/template**

`_task_reminders.html` 增加 `<select name="channel">`（选项受 `CHAT_ENABLED` 控制，禁用聊天时只展示邮件或隐藏聊天选项）；context 汇总每个 reminder 的 delivery 状态；CSS 增加 `.reminder-channel` / `.delivery-status` 小标签样式，复用现有 token。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_task_reminders initiatives.tests.test_task_drawer -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/views/tasks.py initiatives/templates/initiatives/_task_reminders.html initiatives/services/reminders.py static/css/app.css initiatives/tests/test_task_reminders.py
git commit -m "feat: add reminder channel selection and delivery status UI"
```

---

### Task 6: 评论、回复、@提及与关注人接入统一通知层

**Files:**
- Modify: `initiatives/services/notifications.py`
- Modify: `initiatives/services/comments.py`
- Modify: `initiatives/services/tasks.py`
- Modify: `initiatives/services/delivery.py`（事件型 delivery 创建/发送 helper）
- Test: `initiatives/tests/test_comments.py`, `initiatives/tests/test_notifications.py`

**Interfaces:**
- Consumes: Task 1-4 渠道与 delivery
- Produces:
  - `enqueue_event_notifications(*, task, actor, event_type, event_key, title, text, recipients, exclude_user_ids=(), metadata=None) -> int`（按收件人/渠道生成 delivery，去重键 `event:{event_type}:{event_key}:{channel}:{user_id}`；`event_key` 必须使用实体 ID，如评论 `comment:{comment.pk}`、进展 `activity:{log.pk}`，不得使用内容 hash）
  - `send_mention_notifications` / `notify_task_watchers` 通过统一渠道发送，保留现有邮件测试语义
  - @提及用户不重复收到 watcher 通知；actor 不通知自己；无 ChatAccount 时按配置回退邮件

- [ ] **Step 1: Write failing test** —
  - 开启 `CHAT_ENABLED=True` + fake ChatChannel：评论带 `@member`，member 只收到一条 chat 或 email（不重复），watcher 收到对应通知；
  - 评论带图片时通知 intro 含“包含 N 张图片”；
  - 关闭 `CHAT_ENABLED` 时评论/回复/提及/关注人通知邮件数量、标题、正文与当前测试一致；
  - `mentions` 与 watcher 收件人重叠时去重正确。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_comments initiatives.tests.test_notifications -v 2`  
Expected: FAIL

- [ ] **Step 3: Implement unified event dispatch**

把评论/回复/@提及/关注人/进展更新/任务字段更新的邮件构造统一成 `NotificationMessage`；`notify_task_watchers`/`send_mention_notifications` 调用 `enqueue_event_notifications`（评论传入 `event_key=f"comment:{comment.pk}"`；`update_task_progress` 保留 `log_entry = log_activity(...)` 并传入 `event_key=f"activity:{log_entry.pk}"`）；事件创建 delivery 后立即调用一次该事件的 dispatch（保持现有评论/邮件测试中 `mail.outbox` 立即有邮件），失败留给 cron 的 `dispatch_pending` 重试；邮件渠道保持旧模板与标题，聊天渠道使用摘要 + 链接；事务失败时不发送，失败只记录 delivery。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_comments initiatives.tests.test_notifications initiatives.tests.test_reminders initiatives.tests.test_delivery -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/services/notifications.py initiatives/services/comments.py initiatives/services/tasks.py initiatives/services/delivery.py initiatives/tests/test_comments.py initiatives/tests/test_notifications.py
git commit -m "feat: route comments, mentions and watcher alerts through notification channels"
```

---

### Task 7: 运维配置、文档、回退与整体验证

**Files:**
- Modify: `README.md`, `config.ini.example`, `deploy/crontab.example`
- Test: 全套相关测试

- [ ] **Step 1: Update config/cron/docs**

`config.ini.example` 增加 `[chat]` 全部配置项与默认值（`CHAT_ENABLED=false`）；README 增加聊天通知规则：渠道选择、ChatAccount 绑定、回退邮件、重试/幂等、cron 建议（每 1–5 分钟 `send_reminders` 或 dispatcher）、邮件/聊天渠道可独立启用的说明、安全摘要原则和联调命令；`deploy/crontab.example` 说明 dispatcher 频率（当前已有该文件，直接更新）。

- [ ] **Step 2: Run full related test suite**

Run: `./.venv/Scripts/python.exe manage.py check`  
Run: `./.venv/Scripts/python.exe manage.py makemigrations --check --dry-run`  
Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_notification_channels initiatives.tests.test_notification_models initiatives.tests.test_delivery initiatives.tests.test_chat_channel initiatives.tests.test_reminders initiatives.tests.test_task_reminders initiatives.tests.test_comments initiatives.tests.test_notifications -v 2`  
Expected: ALL PASS

- [ ] **Step 3: Browser/manual verification**

启动应用并设置 `CHAT_ENABLED=true`（使用 fake/dry-run adapter），在 1440px 检查任务详情/抽屉提醒面板的渠道选择、渠道标签、投递状态（邮件已发送/聊天失败回退邮件/待发送），确认 `CHAT_ENABLED=false` 时页面与现有一致；运行 `test_chat_notification --dry-run` 验证 payload。

- [ ] **Step 4: Commit**

```bash
git add README.md config.ini.example deploy/crontab.example docs/superpowers/specs/2027-01-01-task-images-and-chat-notifications-design.md docs/superpowers/plans/2027-01-01-chat-notifications.md
git commit -m "docs: document chat notification configuration and delivery rules"
```
