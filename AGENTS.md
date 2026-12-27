# SpecialMgmt 开发约定

## 视觉与前端（新增或修改任何页面前必须执行）

- 先阅读 `docs/ui-style-guide.md`。全站视觉方向为「清爽淡雅」的浅色工具风格：雾蓝灰主色（`#4F6F82`）+ 青绿点缀（`#54A391`），面向软件开发部门的高频桌面使用。
- 业务页面必须 `{% extends "base.html" %}`，复用 `page-head` / `sheet` / `btn` / `stamp` / `tag` / `meter` / `ledger` / `field` / `empty` 等现有组件类，不要重写一套外壳或组件。
- 样式统一写在 `static/css/app.css`，优先复用 `:root` 设计令牌；禁止在模板中写死颜色、字号体系，禁止引入外部 CDN、字体、图标库或 UI 框架。模板中的内联 `style` 只允许用于动态数值（如进度宽度、`--p`）。
- 不要恢复深色背景、红色主按钮、印章/点阵/发光/粗边框装饰。状态色按规范：进行中=雾蓝、完成=绿、逾期/错误/删除=红、临期/中优先级=琥珀；红色只做警示语义。
- 保持现有信息架构与信息密度，桌面端优先，不专门做手机/窄屏适配；除任务明确要求，不擅自调整字段、表格列或操作入口。
- 需要新组件时：先在 `app.css` 用令牌定义并在 `docs/ui-style-guide.md` 记录用法，再在页面中使用；视觉参考样张为 `demo/customer-satisfaction-initiative.html`。
- 管理后台样式只改 `templates/admin/base_site.html` + `static/css/admin.css`，不修改 `.venv` / Django 包内文件；邮件 HTML 只改 `templates/emails/task_notification.html` 与 `initiatives/services/notifications.py`，并保持纯文本正文可读。
- 页面改动后至少运行相关 Django 测试，并在 1440px 宽度下目检真实渲染；交付说明中注明是否检查了登录页、业务页、管理后台与邮件。

## 项目常用命令

```powershell
# 运行全量测试
.\.venv\Scripts\python.exe manage.py test

# 启动本地开发服务器
.\.venv\Scripts\python.exe manage.py runserver
```

更多部署与功能说明见 `README.md`。
