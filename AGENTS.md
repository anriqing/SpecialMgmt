# SpecialMgmt 开发约定

## 视觉与前端（新增或修改任何页面前必须执行）

- 先完整阅读 `docs/visual-style-guide.md`（Precision Instrument）。它是本项目唯一现行视觉规范，已取代旧版 `docs/ui-style-guide.md`；旧文件仅作历史参考，不得据此新增页面或继续扩散旧令牌（雾蓝灰 `#4F6F82` / 青绿 `#54A391`、浅色侧栏、12px 大圆角等）。
- 新规范核心：Slate/Ink 灰阶 + 华为红 `#c7000b` 作为主行动与强调色；青绿 `--auto` 只表达自动带出；Bahnschrift 用于标题/品牌/数字，Microsoft YaHei 用于正文，Cascadia Mono 用于表头、日期、计数、版本号；圆角只用 2/3/4/6/8/999（控件 4、卡片 6、浮层 8、pill 999）；左侧 rail 188px 深色 slate 渐变 + 细网格；主画布 `.page` 最大 1600px 居中（`--page-max`），表单/系统/配置页最大 1440px（`--form-max`）。
- 禁止新规范列出的反模式：紫色/金色/橙色/临时蓝页面色、`var(--token, #hex)` 回退色、5/14/99px 临时圆角、非标字号、页面自建 `th` 字号颜色、每张卡片都加红色角标、标题后加红点、正文 401 登录提示、硬编码版本号/build/NEW 标记。红色只给错误/危险/主行动，不要给普通筛选激活态、普通标签或自动带出。
- 业务页面必须 `{% extends "base.html" %}`（模板位于 `flask_app/templates/`）；新组件按新规范命名与结构实现（`.view-head` / `.card` / `.card-head` / `.card-step` / `.card-title` / `.card-hint` / `.card-actions` / `.tabs` / `.seg` / `.chip-toggle` / `.auth-chip` / `.empty-state` / `.error-state` 等），统一写入样式入口，不要自建一套外壳或组件。
- 样式统一维护在 `static/css/app.css`（业务与登录页）和 `static/css/admin.css` + `static/css/flask_admin.css`（管理后台）；新规范中的 `shared.css` / `shell.css` 在本项目对应这些入口，后续如拆分共享样式再按规范命名。`app.css` 末尾「Precision Instrument · 现行视觉规范迁移层」是当前令牌与新组件的唯一事实来源；`page-head` / `sheet` / `btn` / `stamp` / `tag` / `meter` / `ledger` / `field` 等既有类已映射到新视觉，新增页面可直接复用，但优先使用新规范组件命名。
- 优先复用 `:root` 令牌；禁止在模板中写死颜色、字号体系，禁止引入外部 CDN、字体、图标库或 UI 框架；模板内联 `style` 只允许用于动态数值（如进度宽度、`--p`）。
- 登录页按新规范采用整屏分栏（左侧品牌面板 + 右侧登录表单），不使用 rail/topbar；桌面端优先。业务外壳顶栏统一由 `flask_app/templates/base.html` 的 `.topbar` 输出，不要在页面内重复创建顶栏。
- 管理后台样式与视图只改 `flask_app/views/admin.py`、`static/css/admin.css`、`static/css/flask_admin.css` 与必要的 `flask_app/templates/admin/` 覆盖模板，不修改 `.venv` / Flask-Admin 包内文件；后台应用名、模型名、字段名与站点文案保持中文。
- 邮件 HTML 只改 `flask_app/templates/emails/task_notification.html` 与 `flask_app/services/notifications.py`，并保持纯文本正文可读；邮件配色使用新规范令牌对应的十六进制值（背景 `#eef1f5`、卡片 `#ffffff`、主按钮 `#c7000b`、状态语义色）。
- 每次页面改动交付前对照 `docs/visual-style-guide.md` 第 6 节 checklist 自查；页面改动后至少运行相关 Flask 测试，并在 1440px 宽度下目检真实渲染；交付说明中注明是否检查了 1440/1920、登录页、业务页、管理后台与邮件。

## 项目常用命令

```powershell
# 运行全量测试
.\.venv\Scripts\python.exe -m pytest flask_tests -q

# 启动本地开发服务器
.\.venv\Scripts\python.exe -m flask --app flask_app run --port 8000

# 应用数据库迁移
.\.venv\Scripts\python.exe -m flask --app flask_app db upgrade
```

更多部署与功能说明见 `README.md`。
