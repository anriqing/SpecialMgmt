# Task & Progress Images Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为任务附件、任务进展（以及评论扩展）增加安全、可预览、可清理的图片能力，并在任务详情页与任务抽屉中展示。

**Architecture:** 继续使用 `Attachment` 作为统一文件记录，通过 GenericForeignKey 支持 `Task`、`ActivityLog`、`TaskComment` 目标；新增 Pillow 图片校验/缩略图服务、登录态预览接口、进度/评论多文件 multipart 提交和可复用的图片网格/Lightbox 组件。文本字段保持纯文本，不引入富文本 HTML。

**Tech Stack:** Django 5.2, Django templates, existing `static/js/app.js` / `static/css/app.css`, Pillow.

**Spec:** `docs/superpowers/specs/2027-01-01-task-images-and-chat-notifications-design.md`（子系统 A）

## Global Constraints

- 业务页面必须继承 `base.html`，样式只写 `static/css/app.css`，复用 Precision Instrument 令牌与现有组件；禁止外部 CDN/字体/图标库。
- 不修改 `.venv` / Django 包内文件；新增依赖只加 `Pillow` 到 `requirements.txt`。
- 所有图片下载/预览必须登录鉴权；不直接暴露 `/media/`。
- 允许图片格式仅 JPEG / PNG / WebP / GIF；禁止 SVG；单张上限 `IMAGE_MAX_MB=5`；单条进展/评论最多 6 张。
- 保留既有纯文本进展、评论、附件下载 URL 与现有测试。
- 页面改动至少运行相关 Django 测试，并在 1440px 真实渲染目检抽屉、详情页。

## Review Focus

- 用户上传伪装成 `.png` 的 HTML/SVG/文本文件：必须拒绝且不留下文件或数据库记录（Task 1/2/5）。
- 进展提交成功但第 2 张图片超限/损坏：整条进展与图片事务必须原子回滚或只保留明确允许的结果，不能留下孤立文件（Task 5）。
- 已归档专项/无权限用户直接请求预览 `/attachments/<pk>/preview/`：未登录跳登录，登录后按现有规则可读但上传/删除受权限限制（Task 3）。
- 删除任务/评论/进展或删除单个图片时，图片物理文件和 `Attachment` 记录都被清理，不能被 `GenericForeignKey` 遗留成孤儿（Task 2/5/7）。
- 既有非图片附件、旧进展文本在详情页/抽屉/邮件中仍正常展示，不因新图片字段报错（Task 4/6/8）。

---

### Task 1: 图片校验与缩略图服务

**Files:**
- Modify: `requirements.txt`
- Create: `initiatives/services/images.py`
- Test: `initiatives/tests/test_image_processing.py`

**Interfaces:**
- Produces:
  - `ALLOWED_IMAGE_FORMATS: dict[str, str]`：Pillow format → MIME（JPEG/PNG/WEBP/GIF）
  - `ImageMeta` dataclass：`format`, `mime_type`, `width`, `height`
  - `validate_image(uploaded_file, *, max_mb=None) -> ImageMeta`
  - `make_thumbnail(uploaded_file, *, max_edge=480) -> ContentFile | None`（返回 JPEG/PNG 缩略图内容，不修改原文件）
  - `IMAGE_MAX_MB = 5`

- [ ] **Step 1: Write the failing test** — 在 `test_image_processing.py` 用 Pillow 内存生成 PNG/JPEG，断言：
  - `validate_image` 返回宽高/MIME；
  - 超过 5MB、空文件、`image/svg+xml`、文本内容伪装 `.png` 均抛 `ValidationError`；
  - `make_thumbnail` 输出最大边 ≤480。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_image_processing -v 2`  
Expected: FAIL（模块不存在）

- [ ] **Step 3: Implement `validate_image` / `make_thumbnail`**

使用 Pillow `Image.open` + `verify()` 后重新 `open` 读取尺寸；`uploaded_file.seek(0)` 复位；`ImageOps.exif_transpose` 处理方向；缩略图只生成内存 `ContentFile`；错误统一抛中文 `ValidationError`。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_image_processing -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add requirements.txt initiatives/services/images.py initiatives/tests/test_image_processing.py
git commit -m "feat: add image validation and thumbnail service"
```

---

### Task 2: 扩展 Attachment 目标、字段与附件服务

**Files:**
- Modify: `initiatives/models.py`（`Attachment`）
- Modify: `initiatives/services/attachments.py`
- Modify: `initiatives/services/permissions.py`
- Modify: `initiatives/services/tasks.py` / `initiatives/services/comments.py`（目标解析支持）
- Test: `initiatives/tests/test_attachments_service.py`
- Migration: `initiatives/migrations/0005_attachment_image_fields.py`

**Interfaces:**
- Consumes: Task 1 的 `validate_image`, `make_thumbnail`, `ImageMeta`
- Produces:
  - `Attachment` 新字段：`is_image: bool`, `width: int|None`, `height: int|None`, `thumbnail: ImageField(blank=True)`
  - `TARGET_MODELS` 新增 `"activity_log": ActivityLog`, `"comment": TaskComment`
  - `resolve_task_for_target(target) -> Task | None`：支持 `Task`、`ActivityLog`（`entity_type == "task"` 时按 `entity_id` 查 Task）、`TaskComment`（`.task`）
  - `add_attachment(*, actor, target, uploaded_file) -> Attachment` 兼容旧签名；图片自动设置 `is_image/width/height/mime_type/thumbnail`
  - `add_progress_images(*, actor, activity_log, files) -> list[Attachment]`
  - `add_comment_images(*, actor, comment, files) -> list[Attachment]`
  - `delete_attachments_for_target(target)`：删除目标关联附件记录及物理文件；`delete_attachment` 支持 ActivityLog/TaskComment 目标

- [ ] **Step 1: Write the failing test** — 扩展现有附件测试：
  - 上传合法 PNG 到任务 → `Attachment.is_image=True`、宽高>0、`thumbnail` 非空；
  - 上传文本文件仍 `is_image=False`、`width/height=None`；
  - 上传 7 张进展图片抛 `ValidationError("最多上传 6 张图片")`；
  - 上传伪装图片抛错且 `Attachment` 数量与磁盘文件均不增加。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_attachments_service -v 2`  
Expected: FAIL（字段/服务未实现）

- [ ] **Step 3: Implement model + migration + service**

`Attachment` 增加可空字段；`add_attachment` 对图片走 Task 1 校验、写 `is_image/width/height`、生成缩略图并保存；`add_progress_images`/`add_comment_images` 校验数量（`PROGRESS_IMAGE_MAX_COUNT=6`）与权限，逐张创建，异常时删除已写物理文件并事务回滚；`permissions.py` 扩展 `_initiative_of`/`can_delete_attachment` 处理 `ActivityLog`/`TaskComment`，通过 `resolve_task_for_target` 找到所属任务后按任务/上传者规则判断（`ActivityLog` 没有 `task` 外键，须用 `entity_type="task"` + `entity_id` 解析）；测试覆盖任务/进展/评论三类目标的删除权限与清理。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_attachments_service initiatives.tests.test_views_attachments -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/models.py initiatives/migrations/0005_attachment_image_fields.py initiatives/services/attachments.py initiatives/services/permissions.py initiatives/tests/test_attachments_service.py
git commit -m "feat: support image attachments for tasks and progress"
```

---

### Task 3: 图片预览接口与安全响应头

**Files:**
- Modify: `initiatives/views/attachments.py`
- Modify: `initiatives/urls.py`
- Modify: `initiatives/tests/test_views_attachments.py`

**Interfaces:**
- Consumes: `Attachment.thumbnail`, `Attachment.is_image`, `resolve_target`, `resolve_task_for_target`
- Produces: `GET /attachments/<int:pk>/preview/` → `FileResponse`（`inline`，默认缩略图；`?size=full` 原图）；响应头 `X-Content-Type-Options: nosniff`、受控图片 MIME
- `attachment_delete` 在目标为 `ActivityLog`/`TaskComment` 时重定向到所属任务的 `task_detail(pk=task.pk)`，不能使用 `target.pk`

- [ ] **Step 1: Write the failing test** — 断言：
  - 未登录 GET preview 302；
  - 登录用户 GET 合法图片 preview 200、`Content-Disposition` 不含 attachment、`X-Content-Type-Options=nosniff`；
  - `size=full` 返回原图字节，默认返回缩略图；
  - 对非图片附件返回 404；
  - 不存在附件返回 404；
  - 删除进展图片/评论图片后重定向到所属任务详情页（`/tasks/<task.pk>/`）而不是 `ActivityLog`/`TaskComment` 的 pk。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_attachments -v 2`  
Expected: FAIL（preview URL 404/未实现）

- [ ] **Step 3: Implement `attachment_preview` view**

校验 `is_image` 与 MIME 白名单；`size == "full"` 用原文件，否则优先 `thumbnail`；设置 `as_attachment=False`、`filename` 和 `X-Content-Type-Options`；图片缺失文件时 404。路由加入 `initiatives/urls.py`。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_attachments -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/views/attachments.py initiatives/urls.py initiatives/tests/test_views_attachments.py
git commit -m "feat: add authenticated image preview endpoint"
```

---

### Task 4: 任务详情页与抽屉任务附件图片画廊 + Lightbox

**Files:**
- Modify: `initiatives/views/tasks.py`（`task_detail` / `_drawer_context` 附件上下文补充 `preview_url`）
- Modify: `initiatives/templates/initiatives/_attachments.html`
- Modify: `initiatives/templates/initiatives/_task_drawer.html`
- Modify: `templates/base.html`
- Modify: `static/css/app.css`
- Modify: `static/js/app.js`
- Test: `initiatives/tests/test_views_task_detail.py`, `initiatives/tests/test_task_drawer.py`

**Interfaces:**
- Consumes: Task 3 的 preview URL；`Attachment.is_image/thumbnail`
- Produces: `image_lightbox` 全局 `<dialog>` + `initImageLightbox()`，点击 `[data-image-preview]` 打开预览；
  - `_attachments.html` 图片缩略图网格 `.attachment-gallery`
  - 抽屉附件摘要同样显示图片网格

- [ ] **Step 1: Write the failing test** — 上传 PNG/文本附件后 GET task detail 和 drawer：
  - HTML 包含 `data-image-preview`、`/attachments/<pk>/preview/`、`attachment-gallery`；
  - 文本附件仍显示文件名与下载链接；
  - 抽屉只读用户也能看到图片缩略图。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_task_detail initiatives.tests.test_task_drawer -v 2`  
Expected: FAIL（无图片网格/preview 链接）

- [ ] **Step 3: Implement UI + Lightbox**

在附件上下文中标注 `is_image`/`preview_url`；`_attachments.html` 分图片网格与普通文件列表；抽屉附件列表复用图片缩略图；`base.html` 或 `task_detail`/抽屉动态内容中提供 `<dialog class="image-lightbox">`；`app.js` 增加 `initImageLightbox()`（打开、上一张/下一张、关闭、ESC/遮罩、键盘焦点）；CSS 使用令牌实现缩略图网格与预览层。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_task_detail initiatives.tests.test_task_drawer -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/views/tasks.py initiatives/templates/initiatives/_attachments.html initiatives/templates/initiatives/_task_drawer.html static/css/app.css static/js/app.js initiatives/tests/test_views_task_detail.py initiatives/tests/test_task_drawer.py templates/base.html
git commit -m "feat: add task attachment image gallery and lightbox"
```

---

### Task 5: 进展图片服务与 multipart 提交

**Files:**
- Modify: `initiatives/services/tasks.py`（`update_task_progress` 支持 `images=()`）
- Modify: `initiatives/views/tasks.py`（`task_progress` 读取 `request.FILES.getlist("images")`，AJAX/普通提交兼容）
- Modify: `initiatives/services/tasks.py` / `initiatives/services/attachments.py`
- Test: `initiatives/tests/test_task_progress_service.py`, `initiatives/tests/test_task_drawer.py`

**Interfaces:**
- Consumes: Task 2 的 `add_progress_images`
- Produces:
  - `update_task_progress(*, task, actor, status, progress, note="", images=()) -> Task`（保持向后兼容）
  - `POST /tasks/<pk>/progress/` 接受 multipart `images` 多文件；成功时 AJAX 返回的 feed HTML 中包含图片信息

- [ ] **Step 1: Write the failing test** —
  - `update_task_progress(..., images=[png])` 创建进展日志与 `ActivityLog` 目标的图片附件；
  - 图片数量超过 6 或包含伪装文件时抛 `ValidationError`，进展进度/状态与文件均不改变；
  - POST `/tasks/<pk>/progress/` 带 `images` 成功后，响应/数据库关联图片；AJAX 返回 feed HTML 包含图片预览 URL；
  - 无权限用户上传图片被拒绝。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_task_progress_service initiatives.tests.test_task_drawer -v 2`  
Expected: FAIL（`images` 参数不存在）

- [ ] **Step 3: Implement atomic image progress**

在 `update_task_progress` 的 `transaction.atomic()` 内保存 `log_entry = log_activity(...)`；在同一事务调用 `add_progress_images`，把日志实例作为目标；异常时回滚事务并在事务外清理已写入文件。视图读取 `request.FILES.getlist("images")` 传入；非 AJAX 保持重定向兼容。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_task_progress_service initiatives.tests.test_task_drawer -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/services/tasks.py initiatives/services/attachments.py initiatives/views/tasks.py initiatives/tests/test_task_progress_service.py initiatives/tests/test_task_drawer.py
git commit -m "feat: support images when updating task progress"
```

---

### Task 6: 进展图片在时间线/抽屉 Feed 展示与上传交互

**Files:**
- Modify: `initiatives/views/tasks.py`（`_progress_feed_data` / `task_detail` 为进展日志预取/附加 `preview_images`）
- Create: `initiatives/templates/initiatives/_image_grid.html`
- Modify: `initiatives/templates/initiatives/_progress_feed_items.html`
- Modify: `initiatives/templates/initiatives/_timeline.html`
- Modify: `initiatives/templates/initiatives/task_detail.html`
- Modify: `initiatives/templates/initiatives/_task_drawer.html`
- Modify: `static/js/app.js`
- Modify: `static/css/app.css`
- Test: `initiatives/tests/test_views_task_detail.py`, `initiatives/tests/test_task_drawer.py`

**Interfaces:**
- Consumes: Task 5 的进展图片附件 + Task 3 preview URL
- Produces: `_image_grid.html` 接收 `images`（每项含 `attachment`, `preview_url`, `quality`/`size`）；表单 `enctype="multipart/form-data"`；抽屉 composer 图片预览/删除

- [ ] **Step 1: Write the failing test** — 创建带 PNG 的进展后：
  - 任务详情时间线 HTML 包含 `data-progress-images`、preview URL；
  - 抽屉进度 Feed HTML 包含图片缩略图；
  - 进展表单包含 `enctype="multipart/form-data"` 与 `name="images" multiple`；
  - 无图片进展仍正常显示原文本。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_task_detail initiatives.tests.test_task_drawer -v 2`  
Expected: FAIL（模板无图片表单/网格）

- [ ] **Step 3: Implement feed annotations + image grids + drawer upload UX**

在 `_progress_feed_data` 批量查询 `ContentType(ActivityLog)` 的附件并挂到 entry `.images`；`_image_grid.html` 输出缩略图链接（`[data-image-preview]` + `data-preview-group`）；进展表单加图片输入：点击/拖拽/粘贴、提交前缩略图预览、移除、`FormData` 自动包含多文件；Feed/详情时间线在进展说明下渲染图片网格；CSS 网格与限制提示。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_views_task_detail initiatives.tests.test_task_drawer -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/views/tasks.py initiatives/templates/initiatives/_image_grid.html initiatives/templates/initiatives/_progress_feed_items.html initiatives/templates/initiatives/_timeline.html initiatives/templates/initiatives/task_detail.html initiatives/templates/initiatives/_task_drawer.html static/js/app.js static/css/app.css initiatives/tests/test_views_task_detail.py initiatives/tests/test_task_drawer.py
git commit -m "feat: show and upload images in progress timeline and drawer"
```

---

### Task 7: 评论图片与通知摘要

**Files:**
- Modify: `initiatives/services/comments.py`（`add_comment(... images=())`）
- Modify: `initiatives/views/tasks.py`（`task_comment_add` 读取 `images`，AJAX 返回含图片评论面板）
- Modify: `initiatives/templates/initiatives/_task_comments.html`（评论表单 `enctype`、图片网格）
- Modify: `initiatives/services/notifications.py`（评论/进展通知正文追加“包含 N 张图片”）
- Test: `initiatives/tests/test_comments.py`, `initiatives/tests/test_notifications.py`

**Interfaces:**
- Consumes: Task 2 `add_comment_images`, Task 6 `_image_grid.html`
- Produces: `add_comment(*, task, actor, content, parent=None, images=()) -> TaskComment`；评论/回复 HTML 显示图片

- [ ] **Step 1: Write the failing test** —
  - 评论带 1 张 PNG 成功，`TaskComment` 与 `Attachment(target=TaskComment)` 创建；
  - 评论超过 6 张或含非图片伪装文件时整条评论不保存；
  - AJAX 评论回复 HTML 含图片缩略图/preview URL；
  - 进展/评论通知邮件正文包含“包含 1 张图片”且不嵌入 base64。
- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_comments initiatives.tests.test_notifications -v 2`  
Expected: FAIL

- [ ] **Step 3: Implement comment images + notification image count**

`add_comment` 在事务内保存评论后调用 `add_comment_images`；失败回滚清理；评论模板支持 multipart/AJAX；`send_mention_notifications`/`notify_task_watchers` 的 intro 接受可选 `image_count` 并追加摘要，不修改邮件 HTML 为内嵌图片。

- [ ] **Step 4: Run test to verify it passes**

Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_comments initiatives.tests.test_notifications -v 2`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add initiatives/services/comments.py initiatives/views/tasks.py initiatives/templates/initiatives/_task_comments.html initiatives/services/notifications.py initiatives/tests/test_comments.py initiatives/tests/test_notifications.py
git commit -m "feat: support images in task comments and notification summaries"
```

---

### Task 8: 文档、配置与整体回归

**Files:**
- Modify: `README.md`、`config.ini.example`、`static/css/app.css`（必要样式收尾）
- Test: 新增/更新图片相关测试

- [ ] **Step 1: Update docs/config**

README 增加图片能力说明、限制（5MB、6 张、允许格式、登录预览）、配置项；`config.ini.example` 如需新增图片配置项则同步；不提交真实密钥。

- [ ] **Step 2: Run all related tests**

Run: `./.venv/Scripts/python.exe manage.py check`  
Run: `./.venv/Scripts/python.exe manage.py test initiatives.tests.test_image_processing initiatives.tests.test_attachments_service initiatives.tests.test_views_attachments initiatives.tests.test_views_task_detail initiatives.tests.test_task_drawer initiatives.tests.test_task_progress_service initiatives.tests.test_comments initiatives.tests.test_notifications -v 2`  
Expected: ALL PASS

- [ ] **Step 3: Browser verification**

启动应用，在 1440px 检查：任务详情附件图片网格与预览、进展上传/缩略图/删除、抽屉 AJAX 上传与 Feed 图片、评论图片、无图片旧数据；确认无横向溢出和控制台错误。

- [ ] **Step 4: Commit**

```bash
git add README.md config.ini.example static/css/app.css docs/superpowers/specs/2027-01-01-task-images-and-chat-notifications-design.md docs/superpowers/plans/2027-01-01-task-images.md
git commit -m "docs: document task image capabilities and limits"
```
