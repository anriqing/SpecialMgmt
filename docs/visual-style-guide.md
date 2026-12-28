# 视觉规范

> 版本：2026-12-27  
> 定位：Precision Instrument —— 一块仪表，一套刻度。  
> 适用范围：所有新增页面、页面改版、组件抽取与视觉修复。  

---

## 1. 设计定位

- **气质**：技术、克制、精密，不是营销页。用发丝线、等宽标识符和紧凑密度表达“仪表感”。
- **主色**：Slate/Ink 灰阶 + 华为红 `#c7000b` 作为行动与强调色。
- **辅助色**：青绿 `--auto` 表达“自动带出”；琥珀表达“待确认/待填写”；蓝色表达信息；绿色表达成功；红色只给错误、危险与主行动。
- **字体**：Bahnschrift 用于页面标题/品牌/数字；Microsoft YaHei 用于正文；Cascadia Mono 用于版本号、日期、计数、表头、步骤号。
- **形状**：4px 控件、6px 卡片、8px 仅用于浮层/大面板、999px 用于 pill；禁止 5/14/99px 等临时圆角。
- **背景**：默认纸色 `--paper`；卡片纯白；只有品牌区、Hero、看板图表使用深色渐变与网格纹理。
- **动效**：0.12–0.18s，轻微位移/透明度；禁止弹跳、长时间动画。

---

## 2. 设计令牌

### 2.1 Ink / Surface

Token	值	用途
`--ink-900`	`#0f172a`	页面标题、主文本
`--ink-800`	`#1e293b`	卡片标题、正文强调
`--ink-700`	`#334155`	表格正文、次级标题
`--ink-600`	`#475569`	辅助正文（legacy alias）
`--ink-500`	`#556377`	表单标签、次级说明
`--ink-400`	`#64748b`	hint、弱说明
`--ink-300`	`#8494a8`	表头、微标签、占位
`--ink-200`	`#cbd5e1`	禁用/浅边
`--ink-100`	`#e2e8f0`	分隔
`--ink-50`	`#f1f5f9`	浅底
`--paper`	`#eef1f5`	页面背景
`--surface`	`#ffffff`	卡片/面板
`--surface-sunken`	`#f7f9fb`	表头、工具条、空态

### 2.2 Accent / Status / Auto

Token	值	用途
`--accent`	`#c7000b`	主按钮、当前页、P1、关键数字
`--accent-soft`	`#fdeff0`	当前项浅底
`--accent-tint`	`#fdf6f7`	极浅提示
`--accent-line`	`#f0c9cc`	浅红描边
`--ok` / `--ok-soft` / `--ok-line` / `--ok-ink`	`#047857` / `#e7f5ee` / `#b9e0cd` / `#065f46`	成功、GA、已发布
`--warn` / `--warn-soft` / `--warn-line` / `--warn-ink`	`#b45309` / `#fdf3e3` / `#f0d9b0` / `#92400e`	待确认、待填写、风险
`--err` / `--err-soft` / `--err-line` / `--err-ink`	`#b91c1c` / `#fdecec` / `#f2c9c9` / `#991b1b`	错误、危险、失败
`--info` / `--info-soft` / `--info-line` / `--info-ink`	`#0e6a9e` / `#eaf3fa` / `#c2dcee` / `#1d4ed8`	信息、开发中、链接
`--auto` / `--auto-soft` / `--auto-line`	`#0f766e` / `#e9f5f3` / `#bfe0dc`	自动带出、已转测、参考

**规则：**
- 不允许新增紫色 `#6d28d9`、金色 `#c9a227`、橙色 `#e07b39`、临时蓝 `#526ecc` 等页面色。
- 不允许用 `var(--token, #hex)` 的 fallback 作为实际颜色；token 是唯一来源。
- 红色只给错误/危险/主行动；不要给普通筛选激活态、普通标签或“自动填写”。

### 2.3 Type / Radius / Spacing

类别	值
字号	`10 / 11 / 12 / 13 / 14 / 16 / 20 / 28`；页面标题 `22`；看板 KPI 数字 `32`；表头 `10` mono
字体	Display `Bahnschrift`；UI `Microsoft YaHei`；Mono `Cascadia Mono`
圆角	`2 / 3 / 4 / 6 / 8 / 999`；控件 4，卡片 6，浮层 8，pill 999
间距	`2 / 4 / 8 / 12 / 16 / 24 / 40`
阴影	`--shadow-sm/md/lg`；默认用发丝线，不用重阴影

---

## 3. 页面骨架

区域	规范
左侧 rail	宽 `188px`；深色 slate 渐变 + 细网格；分组标签 11px mono；导航项 13px；当前项红色左轨 + 红点
顶栏	高 `62px`；面包屑 kicker 10px mono 青绿；标题 13px；右侧用户/角色
画布	padding `24px`；列表/看板可全宽；表单/系统/配置页 `max-width:1440px`（`canvas-vm`）
页面头	`view-head`：标题 22px Bahnschrift，**不加红点**；描述 12px ink-400；右侧 actions + metrics
Metrics	标签 10px mono 大写 ink-300；数值 22px display；标签在上、数值在下
页面动作	主行动在 view-head 右侧；卡片内动作放 `.card-actions`；不要同时在页面头和卡片头放同一主行动
登录页	整屏分栏：左侧品牌面板 + 右侧登录表单；不使用 rail/topbar

---

## 4. 组件规范

### 4.1 卡片

- `.card`：白底、1px `--line-soft`、6px 圆角、padding `18px 20px 20px`。
- 红色 L 角标只给首张/主卡片：`.card.card-primary::before`；不要每张卡片都加。
- `.card-head`：flex + gap 10，padding-bottom 10，1px 下边线，margin-bottom 12。
- `.card-step`：24×24、4px 圆角、`--accent-soft` 底、`--accent` 字、mono 10px。
- `.card-title` / `.card-head h2`：14px / 600 / ink-800。
- `.card-hint`：11px / ink-400。
- `.card-actions`：右对齐，gap 8。

### 4.2 表格

- 表头：10px mono 大写、`--ink-300`、`--surface-sunken` 底、1px `--line` 下边线。
- 分组表头：组名 10px mono / ink-500；列名 10px mono / ink-300；用 2–3px 色轨表达分组，不用整行深色带。
- 正文：12px；数字右对齐；版本号/日期/计数用 mono。
- 行 hover：`--surface-sunken`；不要用彩色整行底色，除非是生命周期矩阵等明确例外。
- 禁止页面自建 `th` 字号/颜色；统一引用全局表头。

### 4.3 表单

- 标签在上：11px / 600 / ink-500；与控件间距 4px。
- 控件：32px 高、4px 圆角、1px `--line`；focus 用 `--accent` + 3px `--accent-soft` ring。
- 提示：10px / ink-400；错误：`--err`。
- 主按钮：30px、r4、红色渐变；次按钮：30px 白底；危险按钮：`--err` 底白字。
- 不在卡片内再套 sunken 表单面板；高密度筛选可用 `.filter-bar` / filter popover 变体，但控件高度/标签必须遵循本规范。

### 4.4 Tab / Segmented / Chip

- `.tabs`：36px、12px、红色下划线激活；用于页面级视图切换。
- `.seg`：28px 总高、激活 ink-900 实心；用于筛选/模式。
- `.chip-toggle`：26px pill、激活 `--accent-soft` + `--accent-line` + `--accent` 字；用于多选场景。
- 不再新增第 4 套 tab/segment 高度或激活色。

### 4.5 登录状态 / Auth chip

- `.auth-chip`：30px pill、7px 状态点、11px 文本、`--surface-sunken` 底、`--line-soft` 边。
- 状态：ok 绿、off 琥珀、err 红。
- 动作：平台相关；CMC/PBI/Support 用「同步 W3 登录」，CDO 用「刷新状态」。
- 平台登录页可用平台卡片，但状态行应复用 `.auth-chip` 或同款 dot/text 语法。

### 4.6 状态 / 自动带出

- 通用 badge：soft 底 + `-ink` 字；9.5–10px；圆角 3–4px。
- 自动带出：青绿描边 badge（`--auto-soft` 底 + `--auto-line` 边 + `--auto` 字），**禁止蓝底白字**。
- 待确认/待填写：琥珀描边/浅底；手动：中性灰；参考：中性灰。
- 每页只保留一条 auto summary：来源 + 自动 N 项 + 待确认/待填写 N 项 + 查看/清除标记。
- 字段标记：2px 左轨 + 小徽标；不要整块蓝色/紫色背景；用户确认/修改后清除。
- 术语固定：`自动带出 / 待确认 / 待填写 / 手动 / 已套用 / 参考`。

### 4.7 空态 / 错误 / 加载

- 统一 `.empty-state`：虚线容器 + 标记 + 标题 + 说明；表格/看板共用。
- 统一 `.error-state`：错误说明 + 重试按钮；不要裸露 `TypeError` / `Failed to fetch`。
- 401 不在正文显示登录提示；登录入口固定在 view-head 的 auth chip。
- 加载态：表格内一行「正在加载…」；看板/面板用统一 skeleton 或居中提示。

### 4.8 浮层 / 抽屉 / 弹窗

- 圆角 6–8px；header/footer 与 `.card-head` 语法一致。
- 关闭按钮、标题、footer 动作位置统一；不要每个页面自建一套。
- 全屏抽屉可用 8px 圆角；不要 14px。

---

## 5. 页面类型与例外

类型	宽度	允许的例外
列表（版本列表、已交付、审批记录、版本计划）	全宽	card-fill；表格内部滚动
看板（版本看板、审批看板、计划看板）	全宽	KPI + 图表/日历；状态色必须用全局 token
表单（补丁、PBI、T 打包、CDO）	1440	步骤卡片头；双栏/三栏网格
文档/评审（组织版本评审、发布评审纪要）	1440	密集表格；表头仍用 10px mono
系统/配置（用户、权限、平台登录、应用配置、系统配置）	1440	侧边子导航；不要二级编号
登录	整屏	品牌分栏；不套 rail
生命周期	全宽	分组表头 + 色轨；状态列可用 badge，行底色仅作矩阵例外

---

## 6. 新增页面 Checklist

1. [ ] 只使用 `shared.css` / `shell.css` 的 token，没有新增 hex 色。
2. [ ] 页面宽度正确：列表/看板全宽；表单/系统/配置 1440。
3. [ ] `view-head` 标题 22px Bahnschrift、无红点；描述/指标/动作位置正确。
4. [ ] 卡片使用 `.card` + `.card-head` + `.card-step` + `.card-title` + `.card-hint` + `.card-actions`。
5. [ ] 表头 10px mono / ink-300 / surface-sunken；没有页面自建 th。
6. [ ] 表单标签在上、11px/ink-500；控件 32px；主按钮 30px。
7. [ ] Tab 36px / Seg 28px / Chip 26px；没有第 4 套高度。
8. [ ] 登录状态用 `.auth-chip`；自动带出用青绿描边 + 一条 summary。
9. [ ] 空态/错误/加载有统一组件；401 不出现正文登录提示。
10. [ ] 没有紫色/金色/临时蓝、没有 5/14/99px 圆角、没有 15/18/21/24/86px 等非标字号（除非文档明确为 display 数字）。
11. [ ] 1440 / 1920 / 820 / 390 无横向溢出；键盘 focus 可见。
12. [ ] 没有硬编码 NEW、版本号、build 号；没有嵌套编号。

---

## 7. 反模式（禁止）

- 新页面自建一套灰阶/紫色/金色/橙色 palette。
- 页面 CSS 自建 `th` 字号/颜色、卡片头、按钮、tab、segment。
- 蓝底白字「自动填写」；紫色「已转测」；金色/橙色 severity 硬编码。
- 每张卡片都加红色角标；标题后加红点。
- 页面内再套 sunken 表单面板（高密度筛选除外，需评审）。
- 正文 401 登录提示 + 按钮；登录入口应在 view-head auth chip。
- 重复 metrics/计数；页面头和卡片头各放一套。
- 应用配置二级编号；导航与权限页顺序不一致。
- 硬编码版本号/build、NEW 标记。