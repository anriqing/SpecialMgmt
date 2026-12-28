# 专项管理系统视觉规范（已废弃 · 仅作历史参考）

> **⚠️ 本规范自 2026-12-27 起已废弃，不再作为新增或修改页面的依据。**
> 当前唯一现行视觉规范为 [Precision Instrument 视觉规范](visual-style-guide.md)（`docs/visual-style-guide.md`）。
> 本文档仅保留用于理解旧版页面与迁移历史；当前业务页面、登录页、管理后台与邮件模板已按新规范完成迁移，请勿继续新增「清爽淡雅」样式、旧令牌或旧组件。

> 适用范围：专项管理系统全部业务页面、登录页、Django 管理后台、邮件通知，以及后续新增的页面与组件。
> 设计参考样张：[客户满意度提升专项 demo](../demo/customer-satisfaction-initiative.html)
> 单一事实来源：`static/css/app.css`（全站设计令牌与组件类）；管理后台补充：`static/css/admin.css`。

## 1. 设计目标

- **清爽**：浅色画布、白色卡片、细边框、足够留白，不使用深色面板或厚重阴影。
- **淡雅**：低饱和雾蓝灰为主色，青绿只作小面积点缀；装饰元素保持克制。
- **工具感**：适合软件开发部门高频使用，保留左侧栏、内容区和表格台账的高信息密度。
- **可读性**：正文与辅助文字保持足够对比度；数字、日期统一使用等宽数字（`tabular-nums`）。
- **轻量**：纯本地 CSS 与系统字体，不引入 CDN、外部字体或新的 UI 框架；桌面端优先，不做手机端专门适配。

### 不要恢复的旧风格

- 深色/黑色背景、红色主按钮、作战室/信号灯式视觉；
- 印章标签、点阵网格、发光效果、粗重边框、2px 小圆角；
- 全大写的等宽小标签、DIN/Bahnschrift 展示字体、大号装饰序号。

## 2. 设计令牌

所有颜色、圆角、阴影、字体必须优先通过 `:root` 变量引用，禁止在模板或组件中新增裸色值。

| 用途 | 令牌 | 色值 / 值 | 说明 |
|---|---|---|---|
| 页面画布 | `--bg` | `#F5F8F9` | 全站浅灰蓝背景 |
| 卡片表面 | `--surface` | `#FFFFFF` | 卡片、表单、登录卡片 |
| 次级表面 | `--surface-soft` | `#F3F7F8` | 备用浅底 |
| 提示浅底 | `--surface-tint` | `#F8FBFC` | 表单内嵌区、时间线备注等 |
| 主文字 | `--ink` | `#1E2933` | 标题与正文强调 |
| 次级文字 | `--ink-soft` | `#44525C` | 正文、表格内容 |
| 辅助文字 | `--muted` | `#5F707C` | 导航、说明文字 |
| 更浅辅助文字 | `--faint` | `#637782` | 时间、次要信息；不要继续调浅 |
| 分割线 | `--line` | `#E2E9EC` | 卡片边框、表格线 |
| 极浅分割线 | `--line-soft` | `#EDF2F4` | 行分隔、顶部操作条 |
| 品牌主色 | `--primary` | `#4F6F82` | 雾蓝灰：主按钮、选中态、链接、进度条 |
| 主色深色 | `--primary-strong` | `#3F5D6F` | 主按钮 hover |
| 主色浅底 | `--primary-soft` | `#EAF1F4` | 选中项、标签底色 |
| 主色极浅底 | `--primary-tint` | `#F2F7F9` | 提示、内嵌区域 |
| 青绿点缀 | `--accent` | `#54A391` | 进度条尾色、少量强调 |
| 青绿浅底 | `--accent-soft` | `#E8F3F0` | Owner 标签、备注条 |
| 成功 | `--success` / `--success-soft` | `#3D8C6B` / `#E9F5EF` | 已完成、启用 |
| 警告 | `--warning` / `--warning-soft` | `#8A5E19` / `#FBF3E4` | 临期、中优先级 |
| 危险 | `--danger` / `--danger-soft` | `#A54842` / `#F9ECEB` | 逾期、错误、删除、归档 |
| 卡片圆角 | `--radius-card` | `12px` | `.sheet`、`.initiative-card` 等 |
| 控件圆角 | `--radius-ctl` | `8px` | 按钮、输入框 |
| 卡片阴影 | `--shadow-card` | `0 1px 2px rgba(30,41,51,.035), 0 10px 28px -24px rgba(30,41,51,.22)` | 极轻 |
| 头版阴影 | `--shadow-hero` | `0 1px 2px rgba(30,41,51,.04), 0 16px 40px -32px rgba(30,41,51,.28)` | 专项头版 |
| 正文字体 | `--sans` | 系统中文无衬线字体栈 | 不加载外部字体 |
| 等宽数字字体 | `--mono` | Cascadia Mono / Consolas 等 | 仅 ID、代码等少量场景 |
| 侧栏宽度 | `--rail-w` | `228px` | 应用外壳 |
| 页面最大宽度 | `--page-max` | `1680px` | 主内容区（1920 桌面下正文更宽） |
| 表单最大宽度 | `--form-max` | `1080px` | `.form-shell` 表单页容器 |

### 色彩分工原则

- **主色（雾蓝灰）**：主按钮、当前导航、选中态、链接、进度条。每个页面区域原则上只保留一个主按钮。
- **青绿**：只作小面积点缀（进度条尾色、Owner 标签、结论/备注左侧细线），不要整页铺色。
- **红色**：只用于逾期、错误、删除、归档、高优先级等警示语义，不作为普通按钮或品牌主色。
- **绿色**：只用于已完成、启用等成功语义。
- **琥珀色**：只用于临期、中优先级等提醒语义。
- **中性色**：未开始、已取消、普通元信息使用灰蓝阶。

## 3. 字体与排版

- 字体栈：`Segoe UI` → `Microsoft YaHei UI` → `Microsoft YaHei` → `PingFang SC` → `Noto Sans SC` → `system-ui`，全部使用系统字体。
- 基础字号 `14px`，行高 `1.6`；正文与表格内容 `13px–13.5px`；小字说明 `12px–12.5px`。
- 页面标题 `.page-title`：`26px / 600`；专项头版标题 `.cover-title`：`26px / 600`；卡片标题 `.sheet-title`：`14.5px / 600`。
- 标题不加衬线体、不加全大写、不使用过重字重；卡片标题前的小色条由 `.sheet-title::before` 自动生成，无需在模板中添加装饰元素。
- 数字、日期、百分比、进度值用 `font-variant-numeric: tabular-nums`；表格数字可加 `.is-num`。
- 辅助文字不能浅于 `--faint`；不要用低对比度的浅灰文字承载必要信息。

## 4. 布局与间距

- 应用外壳：`.shell` = 固定左侧栏 `.rail`（`228px`） + 主内容区 `.main`。
- 页面容器：`.page` 最大 `1680px`，内边距 `24px 30px 44px`。
- 顶部标题区：`.page-head`（左：面包屑 / 标题 / 副标题；右：`.page-actions`）。
- 卡片：`.sheet`，白底、1px 边框、`12px` 圆角、内边距 `18px 22px 20px`，卡片间距 `18px`。
- 两栏：`.layout-split` = 主列 + `336px` 右栏，间距 `18px`。
- 控件：高度 `34px`（小号 `30px`），圆角 `8px`；卡片内不嵌套多层粗边框。
- 桌面端优先；窄窗口只做基本的单栏降级，不专门适配手机。

## 5. 组件速查

| 场景 | 类名 | 说明 |
|---|---|---|
| 页面标题区 | `.page-head` `.page-head__main` `.crumb` `.page-title` `.page-sub` `.page-actions` | 标准页面顶部 |
| 卡片 | `.sheet` `.sheet-head` `.sheet-title` `.sheet-link` `.sheet-sub` | 内容容器 |
| 按钮 | `.btn` + `.btn--primary` / `.btn--outline` / `.btn--danger` / `.btn--danger-solid` / `.btn--ghost`，尺寸 `.btn--sm`、`.btn--block` | 主按钮每区一个；`--danger-solid` 仅用于确认删除弹窗 |
| 表格 | `.table-wrap` `.ledger` `.ledger--compact` `.ledger--wide` | 台账列表；状态用 `.stamp` |
| 任务台账 | `.task-table` `.task-row` `.task-row-title` `.task-row-sub` `.task-meter` `.icon-btn` | Teambition 风格任务列表；标题单行省略，列宽固定 |
| 更新抽屉 | `.drawer-dialog` `.drawer-shell` `.drawer-top` `.drawer-scroll` `.task-prop-grid` `.task-props` `.drawer-actions` | 任务列表/专项主页内更新任务 |
| 进度控件 | `.progress-control` `.progress-number`（模板 `_progress_control.html`） | 滑块 + 数字；状态改为已完成时由 `static/js/app.js` 自动置 100 并只读 |
| 确认弹窗 | `.modal` `.modal-card` `.modal-head` `.modal-body` `.modal-foot` `.choice-card` | 删除目标/子目标等不可逆操作 |
| 状态胶囊 | `.stamp` + `.stamp--not_started` / `.stamp--in_progress` / `.stamp--done` / `.stamp--cancelled` / `.stamp--overdue` | 任务状态 |
| 角色/优先级/类型 | `.tag` + `.tag--owner` / `.tag--member` / `.tag--admin` / `.tag--high` / `.tag--medium` / `.tag--low` / `.tag--kind` | 标签 |
| 进度条 | `.meter` + `.meter--thick` / `.meter--ticks` / `.meter--overdue` / `.meter--muted` | 内部 `<span style="width: …%">` 只用于进度宽度 |
| 列表行 | `.row-list` `.row-item` `.row-main` `.row-title` `.row-meta` `.row-side` | 目标、遗留事项、会议行 |
| 时间线 | `.timeline` `.tl-item` `.tl-badge` `.tl-head` `.tl-time` `.tl-body` `.tl-actor` `.tl-entity` `.tl-value` `.tl-note` `.tl-note-label` `.tl-changes` `.tl-change-field` `.tl-change-old` `.tl-change-new` `.tl-entry-link` `.tl-open-hint` | 任务时间线、抽屉进展记录、专项最近动态；共享 `_timeline.html` |
| 表单 | `.field` `.mini-field` `.form-grid` `.form-actions` `.form-shell` `.help` `.field-error` | 输入框/下拉框全局已有样式 |
| 筛选 | `.filter-bar` `.filter-grid` `.mini-field` `.filter-actions` `.check-field` | 列表页筛选栏；配合 `data-auto-filter` 自动提交 |
| 筛选反馈 | `.filter-live-hint` `.filter-result-count` | “更改条件后自动筛选”提示与结果数量 |
| 快捷统计 | `.quick-stats` `.quick-stat` `.is-active` `.quick-stat--danger` | 可点击统计入口/快捷筛选链接 |
| 附件 | `.att-list` `.att-item` `.att-name` `.att-meta` `.upload-row` | 上传/下载/移除 |
| 提示 | `.flash-stack` `.flash` + `.flash--success` / `.flash--danger` / `.flash--warning` / `.flash--info`，`.note-strip` | 顶部消息与说明 |
| 空状态 | `.empty` | 不额外加图标或插画 |
| 专项卡片 | `.initiative-grid` `.initiative-card` `.initiative-name` `.initiative-progress` `.initiative-foot` | 专项列表 |
| 专项头版 | `.cover` `.cover-main` `.cover-meta` `.cover-bg` `.cover-aside` `.gauge` `.cover-readout` `.cover-actions` | 专项详情顶部 |
| 专项统计 | `.stat-hero` `.stat-bar` `.stat-row` `.dot` `.stat-link` | 右栏任务统计；总数与各状态行为链接，跳转任务列表并自动筛选 |
| 分页 | `.pager` `.is-current` `.is-disabled` | 列表分页 |
| 登录 | `.login-page` `.login-shell` `.login-brand` `.login-card` `.login-title` `.login-sub` `.login-error` `.login-foot` | 登录页 |

### 新建业务页面骨架

```django
{% extends "base.html" %}

{% block title %}页面名称 - 专项管理系统{% endblock %}

{% block content %}
<div class="page-head">
  <div class="page-head__main">
    <nav class="crumb" aria-label="路径">
      <a href="{% url 'initiative_list' %}">专项列表</a>
      <span class="sep">/</span>
      <span>页面名称</span>
    </nav>
    <h1 class="page-title">页面名称</h1>
    <p class="page-sub">一句话说明这个页面的用途。</p>
  </div>
  <div class="page-actions">
    <a class="btn btn--primary" href="#">主要操作</a>
  </div>
</div>

<section class="sheet">
  <div class="sheet-head">
    <h2 class="sheet-title">区块标题</h2>
    <a class="sheet-link" href="#">查看全部</a>
  </div>
  <p class="empty">暂无数据</p>
</section>
{% endblock %}
```

## 6. 状态与语义色映射

任务状态由模板直接输出 `stamp stamp--{{ task.status }}`，对应关系固定如下：

| 业务状态 | 类名 | 视觉 |
|---|---|---|
| 未开始 | `.stamp--not_started` | 浅灰蓝胶囊、深灰蓝文字 |
| 进行中 | `.stamp--in_progress` | 浅雾蓝胶囊、雾蓝文字、小圆点 |
| 已完成 | `.stamp--done` | 浅绿胶囊、绿色文字、小圆点 |
| 已取消 | `.stamp--cancelled` | 浅灰胶囊、灰蓝文字、删除线 |
| 已逾期 | `.stamp--overdue` | 浅红胶囊、红色文字、小圆点 |
| 归档 / 停用 | `.stamp--cancelled` | 中性灰 |

其他语义：

| 业务含义 | 使用的类 |
|---|---|
| 专项进行中（头版状态） | `.stamp .stamp--seal` |
| 专项已归档 | `.stamp .stamp--seal .stamp--archived` |
| Owner / Member / 管理员 | `.tag--owner` / `.tag--member` / `.tag--admin` |
| 高 / 中 / 低优先级 | `.tag--high` / `.tag--medium` / `.tag--low` |
| 任务类型 | `.tag--kind` |
| 逾期日期 / 逾期进度条 | `.is-danger` / `.meter--overdue` |
| 临期日期 | `.is-warning` |

不要新增语义之外的颜色用途。例如，不应把“进行中”改成绿色，也不应把普通主按钮改成红色。

## 7. 典型页面模式

### 7.1 列表页

1. `.page-head` 放标题与主要操作；
2. 筛选区使用 `section.sheet.filter-bar` + `form.filter-grid`；
3. 数据区使用 `section.sheet` + `.table-wrap` + `table.ledger`；
4. 分页使用 `.pager`；
5. 表格中的标题链接保持低调，只有当前行状态保留语义色。

### 7.2 详情页

1. `.page-head` 放面包屑、标题、状态标签、主要操作；
2. `.layout-split` 左侧放主要内容（更新进展、任务信息、描述、附件），右侧放时间线等辅助信息；
3. 信息展示使用 `.info-grid`；
4. 结论类长文本使用 `.conclusion-text`（浅底 + 青绿细线）；
5. 进展说明 / 变更明细使用 `.tl-note` / `.tl-changes`。

### 7.3 表单页

1. 外层 `.form-shell`（最大宽度 `1080px`），卡片 `.sheet`；
2. 字段使用 `.form-grid` + `.field`，长文本字段加 `.field--wide`；
3. 按钮区使用 `.form-actions`，主按钮 `.btn--primary`，取消 `.btn--outline`；
4. 错误使用 `.field-error`，帮助说明使用 `.help`；
5. 内嵌列表（遗留事项、进展更新）使用 `.leftover-row` / `.progress-inline` 的浅底区块；
6. 会议纪要表单：纪要正文、会议结论使用加高文本域（12 行 / 9 行）；遗留事项行分两行，第一行为标题（`.lf-title`）、所属目标（`.lf-goal`，可选，选择后该项同时成为该目标的子目标）、负责人（`.lf-assignee`）、截止日期（`.lf-due`）、移除按钮，第二行为全宽描述文本域（`.lf-desc`，2 行）。

### 7.4 专项详情页头版

- 使用现有 `article.cover` 结构，无需自行拼装；
- 左侧：面包屑、标题、`.cover-meta`（可带内联 SVG 图标）、`.cover-bg` 背景说明；
- 右侧：`.gauge` 环形进度（`style="--p: NN;"`）+ `.cover-state` 状态与任务概况；
- 底部：`.cover-actions`，主操作靠右，管理入口靠左；
- 头版进度环的 `--p` 已是模板约定，不要改成固定宽度进度条。

### 7.5 图标

- 可用图标定义在 `templates/_icons.html`（`i-list`、`i-tasks`、`i-users`、`i-plus`、`i-sliders`、`i-logout`、`i-calendar`、`i-user`、`i-target`、`i-video`、`i-arrow-right`、`i-chevron-right`、`i-edit`、`i-archive`、`i-paperclip`、`i-upload`、`i-inbox`、`i-x`）。
- 在模板中使用：

```django
<svg class="icon" aria-hidden="true"><use href="#i-calendar"/></svg>
```

- 图标仅作语义辅助，不堆叠装饰图标；新增图标沿用 24×24 viewBox、1.7 描边，并加到 `templates/_icons.html`。

### 7.6 任务列表与更新抽屉

- 任务列表采用 Teambition 风格紧凑台账：`table.ledger.task-table`，列为「任务 / 负责人 / 截止日期 / 优先级 / 状态 / 进度 / 更新时间 / 操作」；类型、所属目标与逾期信息收在标题下方的 `.task-row-sub`。
- 标题使用 `.task-row-title` 单行省略并保留 `title` 原生提示；表格 `table-layout: fixed`，避免长标题撑开列宽导致横向滚动。
- 任务列表与专项主页的遗留事项通过 `data-task-drawer` + `data-drawer-url` 触发 `#task-drawer` 抽屉，抽屉内容由 `/tasks/<id>/drawer/` 返回的 `_task_drawer.html` 片段加载。
- 有任务全字段编辑权限的用户在抽屉内看到完整编辑表单；仅负责人/管理员看到「更新进展」表单；其他用户看到只读信息与完整任务页入口。表单提交后通过安全的 `next` 参数返回当前列表。
- 抽屉属性区使用 `.task-prop-grid`（编辑）或 `.task-props`（只读），进度使用 `_progress_control.html`；`static/js/app.js` 负责：状态选择为「已完成」时进度自动同步为 `100` 并只读，取消已完成后恢复可编辑。
- 抽屉底部固定展示「进展记录」，读取该任务最近 6 条 `progress_updated` 活动，复用 `_timeline.html` 展示进展说明、状态/进度变化；所有可见角色（Owner、负责人、只读用户）都能查看，无需打开完整任务页。
- 无 JavaScript 时标题链接仍回退到完整任务详情页。

### 7.7 目标与子目标删除

- 目标卡片操作区提供「删除目标」，子目标行提供「编辑 / 删除」；仅 Owner 与系统管理员可见。
- 删除目标前使用 `#goal-delete-dialog` 弹窗提示子目标数量并让用户二选一：
  - **保留子目标**（默认）：解除与目标的关联；普通子目标转为「其他任务」，关联会议的转为「遗留事项」，负责人、进度、截止时间不变；
  - **删除全部子目标**：同时删除全部子目标及其附件文件，不可恢复。
- 删除子目标使用 `#subgoal-delete-dialog` 二次确认；删除目标/子目标均写入操作历史。
- 确认删除按钮使用 `.btn--danger-solid`；页面普通位置仍使用描边 `.btn--danger`，红色只表达删除/警示语义。

### 7.8 列表筛选与快捷统计约定

- 列表页的 GET 筛选表单统一加 `data-auto-filter`：下拉框、复选框变化后立即提交；关键字输入停止 350ms 后自动提交，并处理中文输入法 `compositionstart/end`；回车可立即提交；空参数在提交前移除，保持 URL 简洁。页面不再展示常驻“筛选”按钮，仅在 `<noscript>` 中保留降级按钮；始终保留“重置”链接。
- 筛选栏右侧显示 `.filter-live-hint`（更改条件后自动筛选）与 `.filter-result-count`（结果数量）；筛选结果为空时提示可调整条件或重置。
- 列表/概览页顶部使用 `.quick-stats` 放置可点击统计入口，点击即进入对应筛选结果并高亮 `.is-active`：
  - 专项列表：全部专项 / 进行中 / 已归档；
  - 我的任务：未完成 / 已逾期 / 即将到期 / 其他 / 已完成；
  - 会议纪要：全部会议 / 含遗留事项 / 我主持的；
  - 成员管理：全部成员 / Owner / Member；
  - 用户管理：全部用户 / 本地账号 / LDAP 账号 / 启用 / 停用 / 管理员。
- 任务列表除类型、状态、负责人、关键字、排序、逾期/临期外，支持按所属目标筛选（`?goal=<id>` 或 `?goal=none`）；专项主页目标进度百分比与目标页子目标数量链接到该目标的任务列表。
- 目标页子目标标题、会议详情遗留事项标题同样通过 `data-task-drawer` 打开任务更新抽屉。

### 7.9 时间线与最近动态

- 任务详情时间线、抽屉进展记录、专项主页最近动态统一使用 `initiatives/_timeline.html`，通过 `time_format` 控制时间显示。
- 每条动态包含动作徽标 `.tl-badge--<tone>`（进展更新、更新、新建、会议、上传附件、删除等）、时间、操作人、摘要；`.tl-entity` 高亮摘要中「」包围的对象名称，`.tl-value` 高亮百分比与日期。
- 进展说明使用 `.tl-note` + `.tl-note-label`（浅底 + 青绿左边线）；字段变化使用 `.tl-changes` 小卡片，旧值删除线、箭头、新值雾蓝加粗。
- 摘要高亮由模板过滤器 `initiatives/templatetags/initiative_extras.py` 的 `highlight_activity` 生成：先转义 HTML，再包裹「…」与数值，禁止直接拼接未转义日志内容。
- 专项主页最近动态支持整条点击跳转：任务→任务详情、会议→会议详情、目标→目标页对应锚点 `#goal-<id>`、专项→专项主页；目标已删除或目标对象不存在时不生成链接，仅保留文字。
- 可点击动态使用 `.tl-entry-link` 包裹动作徽标、摘要、说明与变更，悬停显示浅底并展示 `.tl-open-hint`「查看详情」；不可点击时使用 `.tl-entry` 保持一致间距。

## 8. 特殊范围

### Django 管理后台

- 模板覆盖：`templates/admin/base_site.html`（品牌区、加载 `admin.css`、关闭暗色模式）；
- 样式：`static/css/admin.css`，通过覆盖 Django admin 的 CSS 变量与关键选择器实现浅色主题；
- 不修改 `.venv` 或 `site-packages` 中的 Django 文件；
- 后台仍保留原有功能布局，仅统一品牌色、顶栏、卡片、按钮、表单、表格与登录页。

### 邮件通知

- 纯文本正文保持可读、可测试（`EmailMultiAlternatives` 的 `body`）；
- HTML 版本模板：`templates/emails/task_notification.html`；
- 统一发送入口：`initiatives/services/notifications.py` 中的 `_send_task_email()`；
- 邮件客户端兼容性有限，HTML 邮件必须使用内联样式和表格布局，不引用外部 CSS、图片或字体；
- 邮件配色与全站令牌一致：背景 `#F5F8F9`、卡片 `#FFFFFF`、主按钮 `#4F6F82`、状态徽标按语义色。

### 登录页

- 使用 `.login-page` + `.login-shell` + `.login-brand` + `.login-card`；
- 居中白色卡片，柔和浅色径向背景；不恢复左右分栏深色宣传区。

## 9. 新页面开发流程（自动遵循约束）

本仓库已在根目录配置 `AGENTS.md` 与 `CLAUDE.md`，后续在本仓库工作的 AI 编码代理和开发者应先阅读本规范。新增或修改页面时按以下顺序执行：

1. **先读规范**：确认任务是否涉及页面、组件、管理后台或邮件；
2. **复用骨架**：业务页面继承 `templates/base.html`，使用第 5 节的页面骨架与组件类；
3. **只加令牌驱动的样式**：需要新样式时，在 `static/css/app.css` 中复用 `:root` 变量，优先扩展现有类；禁止模板内联颜色；
4. **不引入外部依赖**：不添加 CDN、Google Fonts、Tailwind、新的图标库或 UI 框架；
5. **保持信息架构**：不擅自删改字段、表格列、操作入口；如确需调整，先与需求方确认；
6. **文档同步**：新增组件类或改变视觉规则时，同步更新本文件；重要视觉改动可同步更新参考样张 `demo/customer-satisfaction-initiative.html`；
7. **验证**：运行测试，并用真实数据渲染 1440px 宽度检查；业务页面、登录页、后台、邮件至少各覆盖一次。

### 代码评审快速检查

- [ ] 页面继承 `base.html`，未自建 `body` / 导航外壳；
- [ ] 标题区使用 `.page-head`，内容容器使用 `.sheet`，表格使用 `.ledger`；
- [ ] 主按钮只有一个，危险操作用 `.btn--danger`；
- [ ] 状态/优先级/角色使用 `.stamp` / `.tag` 及对应语义类；
- [ ] 没有新增裸色值、暗色面板、红色主按钮、发光/点阵/印章装饰；
- [ ] 没有外部字体、CDN、图标库或 UI 框架依赖；
- [ ] 数字使用等宽数字；辅助文字可读；
- [ ] 桌面端 1440px 渲染正常；窄屏降级不破坏布局；
- [ ] 相关测试通过。

## 10. 验证命令

```powershell
# Windows（项目根目录）
.\.venv\Scripts\python.exe manage.py test

# Linux / macOS
python manage.py test
```

重点页面建议人工检查：

- 登录页 `/login/`
- 专项列表 `/`
- 专项详情 `/initiatives/<id>/`
- 任务列表 `/initiatives/<id>/tasks/`
- 我的任务 `/my-tasks/`
- 用户管理 `/manage/users/`
- 管理后台 `/admin/` 与 `/admin/login/`
- 邮件通知：测试断言 HTML alternative 存在，并抽查 `templates/emails/task_notification.html`

## 11. 相关文件

| 文件 | 作用 |
|---|---|
| `static/css/app.css` | 全站设计令牌与组件样式（唯一事实来源） |
| `static/js/app.js` | 状态/进度联动、任务更新抽屉、删除确认弹窗交互 |
| `static/css/admin.css` | Django 管理后台浅色主题 |
| `templates/base.html` | 应用外壳、侧栏、消息条 |
| `templates/_icons.html` | 全站内联 SVG 图标 |
| `templates/registration/login.html` | 业务登录页 |
| `templates/admin/base_site.html` | 后台品牌区与样式加载 |
| `templates/emails/task_notification.html` | 邮件 HTML 模板 |
| `initiatives/services/notifications.py` | 邮件发送与模板上下文 |
| `demo/customer-satisfaction-initiative.html` | 已确认的视觉参考样张 |
| `demo/usability-task-workbench.html` | 任务列表/抽屉/目标删除交互样张（独立 HTML，可直接打开） |
| `docs/ui-style-guide.md` | 本规范 |
| `AGENTS.md` / `CLAUDE.md` | 仓库级开发约束（自动提醒读取本规范） |

---

最后更新：2026-12-27
