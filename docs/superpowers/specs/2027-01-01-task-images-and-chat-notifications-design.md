# 任务图片与聊天工具通知设计文档（Spec 总结）

日期：2027-01-01  
状态：待确认  
范围：任务/进展图片、公司内部聊天工具提醒

## 1. 背景与意图

当前 SpecialMgmt 已经具备任务附件、进展说明、评论、关注人、任务级多提醒和邮件通知，但：

1. 任务与进展只支持文字；附件仅以文件列表展示，不支持图片上传上下文、缩略图和预览；
2. 提醒与评论/进展通知全部直接绑定 SMTP 邮件，无法接入公司内部聊天工具，也缺少按渠道/接收人的发送状态、重试和回退；
3. 现有 `TaskReminder.sent_at` 与 `Task.overdue_reminded_on` 是单通道标记，无法表达“邮件成功、聊天失败”或“某用户未绑定聊天账号”。

本设计将两个能力拆成独立子系统分别实施：

- **A. 任务与进展图片能力**（独立可交付）；
- **B. 公司内部聊天工具通知**（独立可交付，先抽象通知层，保持邮件兼容）。

## 2. 目标 / 非目标

### 目标

**图片能力**

- 任务附件中的图片以缩略图/图库形式展示，支持登录态预览与放大查看；
- 进展说明支持上传 1–6 张图片，随进展一起保存、在时间线和抽屉进展 Feed 中展示；
- 评论图片作为同一附件的第二阶段扩展（复用相同组件与服务）；
- 图片权限、大小/格式校验、清理、安全响应头与邮件/聊天摘要符合内网系统要求；
- 既有纯文本任务、进展、评论和既有附件保持兼容。

**聊天工具通知**

- 抽象统一通知消息与渠道适配器：邮件渠道、聊天工具渠道；
- 提醒支持选择通知渠道（邮件 / 聊天 / 两者），默认由系统配置决定；
- 引入按渠道/接收人的投递记录、幂等去重、失败重试、回退邮件与可观测日志；
- 用户可维护聊天工具账号映射（`ChatAccount`）；
- 保持 `CHAT_ENABLED=false` 时现有邮件行为和测试不变；
- 评论、回复、@提及、关注人更新后续统一走通知层（可分阶段接入）。

### 非目标

- 不引入自由 HTML / Markdown 富文本编辑器；
- 不做图片裁剪编辑器、图库版本、OCR、视频；
- 不在首期实现聊天机器人双向交互、群管理、消息已读回执、审批流；
- 不直接把 `/media/` 暴露到 nginx；
- 不把聊天工具做成与邮件强耦合的第二条 `if` 分支。

## 3. 约束

- 技术栈：Python 3.12 + Django 5.2 LTS + SQLite + Django 模板 + 本地静态资源；新增依赖仅允许必要、可离线安装的包（图片校验/缩略图使用 `Pillow`）。
- 部署：Linux 内网，gunicorn + nginx + systemd + cron；无 Docker、无外网依赖。
- 规模：用户 ≤ 50，专项 ≤ 10；功能保持轻量，不引入队列中间件（Redis/Celery）。
- 视觉规范：`docs/visual-style-guide.md`（Precision Instrument）；图片网格、渠道标签、投递状态使用现有令牌和组件样式。
- 访问控制：所有业务页面和图片预览必须登录；附件下载/预览继续经应用鉴权。

## 4. 子系统 A：任务与进展图片

### 4.1 方案选择

**选用：结构化附件 + 上下文关联。**

- 继续使用 `Attachment` 作为统一文件记录；
- 扩展 GenericForeignKey 目标：`Initiative`、`Meeting`、`Task`、`ActivityLog`（进展）、`TaskComment`（评论）；
- 不引入 HTML 富文本；文字字段保持纯文本，图片通过附件关系绑定到具体进展/评论/任务。

**弃用：**

- 富文本 HTML/Markdown 内嵌图片：XSS/清洗成本高，聊天工具和邮件渲染不稳定；
- 独立 `TaskImage` 表：与现有附件上传、下载、权限、清理逻辑重复。

### 4.2 数据模型调整

`Attachment` 增加/明确：

| 字段 | 说明 |
|---|---|
| `content_type` / `object_id` | 支持 `ActivityLog`、`TaskComment` 目标 |
| `mime_type` | 服务端根据真实文件内容校验并回写标准 MIME |
| `is_image`（或按 MIME 判断） | 是否图片附件，便于查询/展示 |
| `width` / `height` | 可选，服务端解析图片尺寸 |
| `thumbnail` | 可选，`ImageField`，最大边 480px 缩略图 |
| `original_name` / `size` / `uploaded_by` / `uploaded_at` | 保持现有字段 |

配置与限制：

- `IMAGE_MAX_MB = 5`（单张图片上限）；
- `PROGRESS_IMAGE_MAX_COUNT = 6`（单条进展/评论图片上限）；
- 允许格式：JPEG、PNG、WebP、GIF（禁止 SVG）；
- 缩略图最大边 480px，保留原图；
- 图片处理失败或存储失败不得留下孤立文件/半条记录。

### 4.3 权限与安全

- 任务附件图片：沿用 `can_upload_attachment` / `can_delete_attachment`；
- 进展图片：上传/删除随进展提交人权限 `can_update_task_progress`；删除遵循上传者/Owner/管理员规则；
- 评论图片：评论发表权限 + 删除权限；
- 预览接口必须 `@login_required`，通过 `content_type` 目标解析所属专项；
- 响应头：`X-Content-Type-Options: nosniff`，仅返回图片白名单 MIME，`Content-Disposition: inline` 预览与 `attachment` 下载分离；
- 使用 Pillow 校验真实格式、清理 EXIF、生成缩略图；拒绝伪装扩展名/文件头不符的图片；
- 删除任务/评论/进展（含后台或后续删除入口）时清理附件记录与物理文件，不能留下 `GenericForeignKey` 孤儿附件。

### 4.4 接口与服务

- `initiatives/services/images.py`：新增 `validate_image(uploaded_file) -> ImageMeta`、`make_thumbnail(...)`；
- `initiatives/services/attachments.py`：
  - 扩展 `TARGET_MODELS`、`_initiative_of`、`resolve_task_for_target` 支持 `activity_log` / `comment`（`ActivityLog` 通过 `entity_type="task"` + `entity_id` 解析任务）；
  - 新增 `add_progress_images(*, actor, activity_log, files)` / `add_comment_images(...)` 与 `delete_attachments_for_target(target)`；
  - `add_attachment` 保持兼容；图片走统一图片校验/缩略图流程。
- 进展提交接口（AJAX 与普通 POST 共用）：
  - `POST /tasks/<pk>/progress/` 支持 multipart 字段 `images`（多文件）；
  - 事务内创建 `ActivityLog` + 进展图片附件；成功后 AJAX 返回最新进展 Feed HTML；
  - 错误返回明确字段/图片错误，不写入部分数据。
- 评论提交接口：
  - `POST /tasks/<pk>/comments/add/` 支持 `images` 多文件，先创建评论/回复，再保存评论图片附件；
- 图片预览：
  - `GET /attachments/<pk>/preview/`（返回缩略图或原图，按参数/类型选择）；
  - `GET /attachments/<pk>/download/` 保持原行为；
- 删除：
  - `POST /attachments/<pk>/delete/` 扩展目标解析与 JSON/AJAX 支持（抽屉内可选）。

### 4.5 界面调整

- **任务详情页**：
  - 附件区：图片显示缩略图网格，非图片保留文件列表；
  - 更新进展表单：图片选择/拖拽/粘贴，提交前缩略图预览与移除；
  - 时间线：进展说明下展示图片缩略图，点击打开 Lightbox（前后切换、下载原图）。
- **任务抽屉**：
  - 进展 Tab 的“记录进展”表单增加图片上传区；
  - 进展 Feed 卡片展示图片缩略图；
  - 任务信息 Tab 附件摘要显示图片缩略图；图片上传仍可在抽屉内完成；
  - AJAX 提交后将新的进展/评论 HTML 与图片网格插入；
- **评论（第二阶段）**：
  - 复用图片上传组件，评论/回复下展示图片；
- 图片加载失败/无权限时显示占位，不破坏正文阅读。

### 4.6 通知与导出

- 邮件/聊天消息不嵌入图片二进制/base64；只显示“包含 N 张图片”+ 任务链接；
- Excel 导出继续导出任务字段，不嵌入图片；
- 复制图片链接不绕过登录（预览仍需会话）。

### 4.7 迁移与兼容

- 新增字段均允许为空，既有附件记录迁移后按 MIME 回填 `is_image`；
- 既有进展/评论纯文本无影响；
- 旧附件接口与下载 URL 不变。

## 5. 子系统 B：公司内部聊天工具通知

### 5.1 方案选择

**选用：统一通知层 + 渠道适配器 + 投递记录 Outbox。**

- 业务事件统一构造 `NotificationMessage`；
- 渠道适配器：`EmailChannel` + `ChatChannel`；
- 每个接收人/渠道生成 `NotificationDelivery`，用唯一 `dedupe_key` 幂等去重；
- 先保持邮件行为，再接入第一个聊天工具，再扩展事件和偏好。

**弃用：**

- 在 `send_reminders` / 评论通知中直接加聊天 webhook 分支：状态无法区分、失败重试会重复发邮件、后续增加渠道会失控；
- 引入 Redis/Celery：当前规模不需要，使用 Django 数据库表 + cron 即可。

### 5.2 数据模型调整

#### ChatAccount（用户聊天账号映射）

| 字段 | 说明 |
|---|---|
| `user` | FK `accounts.User` |
| `provider` | `wecom` / `dingtalk` / `feishu` / `webhook` |
| `external_id` | 聊天工具用户标识 |
| `display_name` | 聊天工具显示名 |
| `is_active` | 是否启用 |
| `created_at` / `updated_at` | 审计 |
| 约束 | `unique(provider, external_id)`、`unique(user, provider)` |

#### TaskReminder 渠道字段

- `channel`：`email` / `chat` / `both`，默认 `email`；启用聊天工具后默认值由配置 `CHAT_DEFAULT_CHANNEL` 决定。
- 现有 `sent_at` 过渡期保留，逐步由 `NotificationDelivery` 状态取代。

#### NotificationDelivery（投递记录）

| 字段 | 说明 |
|---|---|
| `task` | FK Task |
| `reminder` | 可空；默认/任务级提醒可关联 |
| `channel` | `email` / `chat` |
| `recipient` | FK User |
| `dedupe_key` | 唯一幂等键：`reminder:{id}:{channel}:{user_id}`、`overdue:{task_id}:{date}:{channel}:{user_id}`、`event:{event_type}:{entity_id}:{channel}:{user_id}`（评论/进展用评论 ID/操作记录 ID，不使用内容 hash，避免重复文本误去重） |
| `status` | `pending` / `sent` / `failed` / `skipped` |
| `attempts` | 重试次数 |
| `last_error` | 最近错误摘要 |
| `sent_at` | 成功时间 |
| `created_at` / `updated_at` | 审计 |

### 5.3 消息模型与渠道适配器

新增统一消息结构 `NotificationMessage`：

- `event_type`：`task_assigned` / `task_reminder` / `task_overdue` / `comment` / `reply` / `mention` / `watcher_update` 等；
- `task_id`、`task_title`、`initiative_name`、`due_date`、`status`、`progress`；
- `title`、`text`、`url`、`subject`、`heading`、`intro`、`badge_label`、`badge_bg`、`badge_fg`、`mentioned_users`、`image_count`、`metadata`。

渠道接口：

```python
class BaseChannel:
    def send(self, message: NotificationMessage) -> DeliveryResult: ...
```

- `EmailChannel`：封装现有 `_send_task_email` / 邮件模板，行为与测试保持兼容；
- `ChatChannel`：
  - 首选应用消息/私聊通知（需要 `ChatAccount.external_id` 映射）；
  - 群机器人 webhook 作为简化模式，只发精简摘要 + 任务链接；
  - 首个 provider 按公司聊天工具实现（企业微信/钉钉/飞书/内部网关之一），其他 provider 以后按同一接口追加。

### 5.4 发送引擎调整

`send_reminders` 拆成内部两步（保留原命令为兼容入口）：

1. **Plan**：扫描默认提醒、任务级多提醒、逾期每日提醒，按收件人 × 渠道生成 pending `NotificationDelivery`；命中已有 `dedupe_key` 则跳过；
2. **Dispatch**：读取 pending/failed 可重试记录，调用对应渠道；成功写 `sent_at/status=sent`；失败记录 `last_error/attempts`，按配置重试。

**渠道启用判断必须在渠道层完成**：规划器不得因为 `EMAIL_ENABLED=false` 就跳过整个流程；只要邮件或聊天任一渠道启用，任务提醒仍应生成/处理对应渠道的投递记录。管理命令 `send_reminders` 也必须移除“仅 `EMAIL_ENABLED` 为真才执行”的前置判断。

过渡兼容：

- 迁移初期保留读取旧 `TaskReminder.sent_at`、`Task.overdue_reminded_on`；
- 迁移任务把旧的“已发送”状态回填为 email delivery；
- 新逻辑稳定后再移除旧字段的写入依赖。

### 5.5 通知事件接入范围

第一阶段：

- 任务提醒（默认/多提醒/逾期）支持 `channel` 选择；
- 评论、回复、@提及、关注人更新通过统一通知服务发送（可先双写/切换邮件与聊天）；
- 任务分配邮件保持现有入口，可后续迁移到统一通知层。

范围外（后续）：

- 用户级通知偏好矩阵（按事件 × 渠道）；
- 免打扰、每日汇总、群机器人摘要；
- 聊天机器人交互回复/确认操作。

### 5.6 配置与运维

`config.ini` 新增 `[chat]`：

```ini
[chat]
CHAT_ENABLED=false
CHAT_PROVIDER=wecom
CHAT_WEBHOOK_URL=
CHAT_CORP_ID=
CHAT_AGENT_ID=
CHAT_APP_SECRET=
CHAT_DEFAULT_CHANNEL=email
CHAT_FALLBACK_TO_EMAIL=true
CHAT_MAX_ATTEMPTS=3
```

- 密钥不提交 Git；
- `CHAT_ENABLED=false` 时保持现有邮件行为不变；
- 用户无 ChatAccount 或聊天发送失败时，如果 `CHAT_FALLBACK_TO_EMAIL=true` 则创建/执行邮件投递，否则标记 `skipped/failed` 并记录原因；
- cron 建议改为每 1–5 分钟执行 dispatcher（或 `send_reminders` 仍每 10 分钟）；
- 新增管理命令 `manage.py test_chat_notification <user> --message "..."` 用于联调；
- 日志记录 `dedupe_key`、渠道、接收人、状态、错误；管理后台注册 `ChatAccount`、`NotificationDelivery`。

### 5.7 界面与权限

- 任务详情/抽屉“任务提醒”：
  - 添加提醒时选择通知方式（邮件 / 聊天工具 / 两者）；
  - 列表展示渠道标签及分渠道投递状态（已发送 / 待发送 / 失败回退邮件）；
- 用户管理页/后台增加 ChatAccount 绑定状态与维护入口；
- 聊天消息仅包含摘要、截止日期、任务链接；详细信息需登录查看，避免群聊泄露；
- 个人提醒优先私聊/应用消息，群机器人仅用于团队摘要或降级方案。

## 6. 验收与测试要点

### 图片

- 任务图片上传/预览/下载/删除权限、文件清理；
- 进展图片 0–6 张、超额/伪装格式/超大文件拒绝；AJAX 提交返回带图片 Feed；
- 普通文本进展与旧附件无回归；
- 预览未登录 302、无权限/不存在 404，响应头含 nosniff；
- 图片删除/评论/任务删除后物理文件被清理；
- 1440/1920 下抽屉/详情图片网格、Lightbox、上传预览正常。

### 聊天通知

- 渠道抽象与邮件渠道回归测试；
- `NotificationDelivery` 幂等、重试、失败回退邮件；
- `TaskReminder.channel=email/chat/both` 路由与 UI 展示；
- ChatAccount 缺失时回退/跳过行为；
- 模拟 ChatChannel 捕获消息，断言链接、摘要、@提及、无敏感全文；
- 配置 `CHAT_ENABLED=false` 时零行为变化；
- 管理命令测试与日志/审计断言。

## 7. 分阶段实施顺序

1. **Plan 1：任务与进展图片**（先完成数据模型/校验/预览，再接入进展与抽屉，最后评论图片与通知摘要）。
2. **Plan 2：聊天工具通知基础**（消息模型、Delivery、邮件渠道重构、幂等/重试，保持现有邮件测试全绿）。
3. **Plan 3：聊天适配器与界面**（ChatAccount、配置、provider adapter、测试命令、提醒 channel UI）。
4. **Plan 4：事件扩展与偏好**（评论/回复/@提及/关注人接入聊天渠道、用户偏好、群摘要/运维面板）。

> 实施前需确认最终聊天工具 provider（企业微信 / 钉钉 / 飞书 / 公司自研）及是否允许应用消息私聊，再确定具体 adapter 协议；核心通知层与图片方案不依赖该选择。
