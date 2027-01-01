# 专项管理系统（SpecialMgmt）

公司内网专项工作管理系统，用于替代"群聊 + Excel"的管理方式：每个专项一个主页，集中呈现背景、目标与子目标、任务、进展、会议纪要、遗留事项、附件和操作历史；任务可分配给 LDAP 用户或被分配人更新进展；支持"我的任务"跨专项视图、临期/逾期邮件提醒、Excel 导出。

技术栈：Python 3.12 + Django 5.2 LTS + SQLite + Django 模板 + 本地静态资源（`static/css/app.css`），无 Docker、无外网依赖。面向内网小规模使用（用户 ≤ 50，专项 ≤ 10）。

## 功能概览

- **专项列表**：支持关键字、状态与“我的角色”自动筛选，快捷统计可一键切换全部/进行中/已归档。
- **专项主页**：背景、目标进度仪表盘、可点击任务统计（总数与各状态自动跳转任务列表并筛选）、近期会议、遗留事项摘要、最近动态；目标进度百分比可查看该目标下任务。
- **目标与子目标**：目标进度按子目标任务的平均进度实时计算；支持删除子目标，以及删除目标时选择保留或一并删除全部子目标；子目标标题可直接打开任务抽屉。
- **任务**：三种类型（子目标 `subgoal` / 遗留事项 `leftover` / 其他任务 `other`）统一管理；任务台账采用 Teambition 风格紧凑布局，长标题单行省略；类型、状态、负责人、所属目标、关键字、排序、逾期/临期条件变化后自动筛选，无需点击筛选按钮；支持按当前筛选导出 Excel。
- **多视图任务跟踪**：任务列表支持「列表 / 看板 / 日历」视图切换并保留筛选条件；看板按状态分列，有权限用户可拖动卡片切换状态（拖动到已完成自动同步进度 100%）；日历按月展示截止日期任务，点击任务可在抽屉中更新。
- **任务更新**：在任务列表、专项主页、目标页与会议详情点击任务即可打开右侧抽屉直接更新，无需跳转详情页；抽屉默认展示「进展」Tab，含状态/进度摘要、Owner 与负责人可用的进展录入、按日期分组的进展记录、全部/仅看有说明/仅看有变化筛选、长说明折叠、分页加载、快捷标记完成与草稿自动保存，支持 @提及成员并发送邮件提醒；AJAX 提交后不关闭抽屉并同步任务列表行；「讨论」Tab 支持评论与回复，「任务信息」Tab 提供完整编辑、属性与附件摘要。状态改为「已完成」时进度自动同步为 100%。
- **评论、回复与关注人**：任务详情页与抽屉「讨论」Tab 支持发表评论、回复评论（回复统一归到顶层评论下）与 @提及成员；评论人自动关注任务，任意登录用户可点击「关注 / 已关注」切换关注状态；关注人会收到评论、回复、进展更新与任务字段更新邮件，被 @ 的成员单独收到提及邮件且不会重复收到关注人邮件。
- **任务与进展图片**：任务附件图片以缩略图画廊展示，支持登录态预览/下载与大图 Lightbox；任务详情与抽屉的进展表单支持选择、拖拽或粘贴上传图片（单条最多 6 张），评论和回复同样支持图片；允许 JPG / PNG / WebP / GIF（禁止 SVG），单张默认上限 5 MB（`IMAGE_MAX_MB`），校验失败或删除不会留下孤儿文件。
- **任务详情**：进展与时间线作为宽幅主阅读区，右侧为任务属性、描述与附件；时间线支持按全部 / 进展更新 / 字段变更 / 附件筛选，按动作类型显示徽标，并高亮对象名称、数值、进展说明与字段变更。
- **最近动态**：专项主页右侧最近动态支持点击进入对应任务、会议、目标或专项详情；已删除对象保持文字展示。
- **统计与管理**（`/overview/`）：跨专项查看进行中专项数、未完成任务、已逾期、未来 7 天到期与近 30 天完成指标；专项概览中的数量可点击进入对应任务筛选；提供成员任务负载表与近期关注任务列表，点击任务可在当前页抽屉中更新。
- **会议纪要**：结论与遗留事项（遗留事项直接生成任务；可选择所属目标，使该遗留事项同时成为该目标的子目标，在任务列表中只保留一条记录）；列表支持关键字、含遗留事项、我主持的自动筛选与快捷统计。
- **我的任务**（`/my-tasks/`）：按截止时间分组（已逾期 / 即将到期 / 其他 / 已完成），支持分组快捷统计与关键字自动筛选。
- **成员与用户管理**：成员列表、用户列表支持快捷统计与关键字/角色/状态自动筛选。
- **成员与角色**：系统管理员、专项 Owner、专项 Member、其他登录用户。
- **用户管理**（`/manage/users/`，系统管理员）：查看本地与 LDAP 用户（用户名、姓名、部门、DisplayName、电子邮件、类型、状态）；按用户名从 LDAP 获取并添加/更新 LDAP 用户；一键批量同步全部 LDAP 用户。
- **通知**：任务分配邮件、任务级多提醒与逾期每日提醒（cron 每 10 分钟调用 `send_reminders`）；任务详情/抽屉支持默认截止前 3 天提醒、多个相对/绝对时间提醒、移除提醒；邮件同时提供纯文本正文与 Precision Instrument 规范配色的 HTML 版本。
- **LDAP**：可选，`LDAP_ENABLED=false` 时退回纯本地账号登录；LDAP 不可用时本地账号始终可用。属性映射包括 DisplayName、电子邮件、姓名（默认 `extensionAttribute1`）、部门（默认 `physicalDeliveryOfficeName`）。

全站已按 [Precision Instrument 视觉规范](docs/visual-style-guide.md) 完成整体视觉迁移：Slate/Ink 灰阶 + 华为红 `#c7000b` 主行动色，Bahnschrift / Microsoft YaHei / Cascadia Mono 字体体系，深色渐变左侧 rail、62px 顶栏、整屏分栏登录页；主画布最大 1600px 居中，表单/系统页最大 1440px；管理后台与邮件模板同步使用新规范配色。仓库根目录的 `AGENTS.md` / `CLAUDE.md` 已将该规范设为后续开发（包括 AI 编码代理）的默认约束；旧版 [清爽淡雅规范](docs/ui-style-guide.md) 仅作历史参考。原有静态样张 [客户满意度提升专项 demo](demo/customer-satisfaction-initiative.html) 与 [易用性专项任务工作台 demo](demo/usability-task-workbench.html) 为旧版视觉历史样张。

范围说明：业务页面与登录页使用 `app.css`；Django 管理后台使用 `templates/admin/base_site.html`、`templates/admin/app_list.html` 与 `static/css/admin.css`；邮件通知的 HTML 版本在 `templates/emails/task_notification.html`。当前不做手机/窄屏专门适配。

## 本地开发（Windows / Linux 均可）

要求 Python 3.12+。

```bash
# 1. 创建并激活虚拟环境
python -m venv .venv
# Windows (Git Bash):
source .venv/Scripts/activate
# Linux/macOS:
# source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 准备配置文件（config.ini 已被 .gitignore 忽略，不要提交）
cp config.ini.example config.ini

# 4. 初始化数据库
python manage.py migrate

# 5. 创建本地管理员账号
python manage.py createsuperuser

# 6. 启动开发服务器
python manage.py runserver
# 访问 http://127.0.0.1:8000/

# 7. 运行测试
python manage.py test

# 8.（可选）生成软件开发部门示例专项「管控软件性能提升专项」
python manage.py seed_performance_demo
```

说明：

- `manage.py seed_performance_demo` 会创建演示专项「管控软件性能提升专项」：研发/测试/运维演示成员（本地账号，默认密码 `Demo@2026!`，可用 `--password` 指定）、4 个目标与 12 个子目标、3 次会议纪要与 7 条遗留事项、4 条其他任务和 3 个附件。命令可重复执行，示例已存在时跳过；需要先有系统管理员账号（`is_staff`），已存在的同名用户不会被修改。
- Windows 上 `requirements-ldap.txt` 中的 `django-auth-ldap` / `python-ldap` 无预编译 wheel，**不要**在本地安装；本地默认 `LDAP_ENABLED=false`，使用本地账号登录。`accounts.tests.test_ldap` 中依赖 LDAP 后端碰撞的一项测试在 Windows 上会 skipped，属预期。
- 数据库文件默认位于 `data/db.sqlite3`，附件默认位于 `media/`，两者都在 `.gitignore` 中。
- 本地开发时 `EMAIL_ENABLED=false` 不会实际发信，仅在日志中记录跳过信息。
- 配置文件 `config.ini` 放在项目根目录（与 `manage.py` 同级），即使从其他目录启动也会按项目根目录读取。

## Linux 部署（无 Docker）

目标环境：内网 Linux 服务器，代码部署在 `/opt/specialmgmt/`，由专用系统用户 `specialmgmt` 运行；gunicorn 监听 `127.0.0.1:8000`，nginx 反向代理并负责 `/static/`，cron 执行提醒、LDAP 同步与备份。部署文件均在 `deploy/` 目录。

### 1. 系统依赖

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-dev build-essential \
    libldap2-dev libsasl2-dev nginx sqlite3
```

- `libldap2-dev`、`libsasl2-dev` 是编译 `python-ldap`（`requirements-ldap.txt`）所需。
- `sqlite3` 命令行工具用于 cron 中的数据库备份。

### 2. 创建运行用户并放置代码

```bash
sudo useradd --system --home /opt/specialmgmt --shell /usr/sbin/nologin specialmgmt
sudo mkdir -p /opt/specialmgmt
# 将项目代码复制/解压到 /opt/specialmgmt（排除 .venv、config.ini、data、media 等本地产物）
sudo chown -R specialmgmt:specialmgmt /opt/specialmgmt
```

### 3. 安装依赖与初始化

```bash
cd /opt/specialmgmt
sudo -u specialmgmt python3 -m venv .venv
# 含 LDAP 支持：
sudo -u specialmgmt .venv/bin/pip install -r requirements.txt -r requirements-ldap.txt
# 暂不启用 LDAP 时只需：
# sudo -u specialmgmt .venv/bin/pip install -r requirements.txt

# 准备 config.ini 并按下方配置项表填写（至少修改 SECRET_KEY、DEBUG、ALLOWED_HOSTS、SITE_URL）
sudo -u specialmgmt cp config.ini.example config.ini
sudo -u specialmgmt chmod 600 config.ini
sudo -u specialmgmt vi config.ini

# 初始化数据库、收集静态资源、创建本地管理员
sudo -u specialmgmt .venv/bin/python manage.py migrate
sudo -u specialmgmt .venv/bin/python manage.py collectstatic --noinput
sudo -u specialmgmt .venv/bin/python manage.py createsuperuser
```

说明：`data/`、`media/` 目录会在 migrate 或首次上传时自动创建，需保证属主为 `specialmgmt`。`SECRET_KEY` 可用 `openssl rand -hex 32` 生成；生产环境 `DEBUG=false`。

### 4. systemd

```bash
sudo cp deploy/specialmgmt.service /etc/systemd/system/specialmgmt.service
sudo systemctl daemon-reload
sudo systemctl enable --now specialmgmt
sudo systemctl status specialmgmt
# 查看日志（gunicorn access/error 均输出到 stderr）
sudo journalctl -u specialmgmt -f
```

应用通过 `WorkingDirectory=/opt/specialmgmt` 读取项目根目录的 `config.ini`（不再使用 `EnvironmentFile`），`ExecStart` 为 `/opt/specialmgmt/.venv/bin/gunicorn -c deploy/gunicorn.conf.py specialmgmt.wsgi:application`，`Restart=on-failure`。worker 等参数见 `deploy/gunicorn.conf.py`（3 workers、60s 超时）。

### 5. nginx

```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/specialmgmt
sudo ln -s /etc/nginx/sites-available/specialmgmt /etc/nginx/sites-enabled/specialmgmt
# 移除 Ubuntu nginx 自带的 default 站点：它占用 80 端口的 default_server，
# 而本配置使用 server_name _，不移除时请求会被 default 站点接管，应用无法访问
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

`deploy/nginx.conf` 监听 80 端口，`client_max_body_size 25m`（对应附件上限 20 MB），`/static/` 直接指向 `/opt/specialmgmt/staticfiles/`，其余请求反代到 `127.0.0.1:8000`。**不配置 `/media/` 直出**——附件一律经登录校验后的应用视图下载。若使用正式域名，可将 `deploy/nginx.conf` 中的 `server_name _;` 改为实际域名（并在 `config.ini` 的 `ALLOWED_HOSTS` 中加入该域名），此时可保留系统 default 站点。

### 6. cron 定时任务

```bash
# 先创建备份目录与日志文件并授权给运行用户
sudo install -d -o specialmgmt -g specialmgmt /opt/specialmgmt/backup
sudo touch /var/log/specialmgmt-reminders.log /var/log/specialmgmt-ldap-sync.log
sudo chown specialmgmt:specialmgmt /var/log/specialmgmt-reminders.log /var/log/specialmgmt-ldap-sync.log

# 编辑 specialmgmt 用户的 crontab，参照 deploy/crontab.example 粘贴
sudo crontab -u specialmgmt -e
```

`deploy/crontab.example` 包含：

| 时间 | 任务 |
|---|---|
| 每 10 分钟 | `manage.py send_reminders`（默认提醒、任务级多提醒与逾期每日提醒，需 `EMAIL_ENABLED=true`） |
| 每天 07:00（可选，默认注释） | `manage.py sync_ldap_users`（从 LDAP 同步用户，需 `LDAP_ENABLED=true`） |
| 每天 02:30 | `sqlite3 data/db.sqlite3 ".backup 'backup/db-$(date +\%F).sqlite3'"` 备份数据库 |
| 每天 02:30 | `tar -czf backup/media-$(date +\%F).tar.gz media/` 备份附件 |

cron 按服务器本地时区执行，请确认服务器时区为 `Asia/Shanghai`。备份目录 `backup/` 建议纳入定期清理或异地归档策略。

## 任务提醒规则

系统仅通过邮件发送任务提醒（需 `EMAIL_ENABLED=true` 且 SMTP 配置正确），提醒记录以任务为单位保存，支持默认提醒、任务级多提醒与逾期每日提醒。

### 默认提醒

- 任务没有任何自定义提醒记录、且设置了截止日期时，自动使用默认提醒。
- 默认在**截止日前 `REMINDER_DAYS_BEFORE` 天（默认 3 天）的 `18:00`** 提醒一次；例如截止日期为 1 月 12 日，默认提醒时间为 1 月 9 日 18:00。
- 提醒对象：任务有负责人时发给负责人；无负责人时发给该专项的所有 Owner。
- 默认提醒发送一次后会生成一条已发送的提醒记录，不会重复发送；修改截止日期后，相对提醒会按新截止日期重新计算并恢复待发送状态。
- 已完成、已取消、已归档专项的任务以及未设置截止日期的任务不参与默认提醒。

### 自定义多提醒

- 在任务详情页右侧「任务提醒」或任务抽屉「任务信息」Tab 中管理提醒；仅 Owner 与系统管理员可添加/移除，负责人与其他登录用户可查看。
- 快捷预设（按截止日 18:00 计算）：
  - 截止前 3 天
  - 截止前 1 天
  - 截止前 2 小时
  - 截止时
- 支持添加指定日期时间（精确到分钟）的自定义绝对时间提醒。
- 同一任务可添加多条不同提醒，每条提醒只发送一次；重复的未发送提醒、已过去的提醒时间会被拒绝。
- 添加任意自定义提醒后，不再自动生成默认提醒；任务没有截止日期时可添加绝对时间提醒，但不能添加快捷“截止前”提醒。
- 任务截止日期变更时，相对截止日期的提醒会重新计算触发时间；指定日期时间提醒保持不变。

### 逾期每日提醒

- 任务超过截止日期（`due_date < 今天`）且未完成/取消时，每天提醒一次；同一任务同一天只发送一次。
- 逾期任务不再额外发送已过期的默认提醒或相对截止日期的提醒，避免重复邮件；用户显式设置的绝对时间提醒仍会按指定时间发送。
- 逾期提醒对象规则与默认提醒一致：优先发给负责人，无负责人时发给专项 Owner。

### 发送与去重

- `manage.py send_reminders` 负责检查并发送所有到期提醒；`deploy/crontab.example` 默认每 10 分钟执行一次，以支持小时级提醒。
- 每条提醒发送写入 `sent_at`，逾期每日提醒写入任务上的 `overdue_reminded_on`，保证重复执行不会重复发送。
- 发送失败只记录日志，不影响其他任务；后续运行会继续重试未标记发送的提醒。

## 配置项（`config.ini`）

`settings.py` 使用 Python 标准库 `configparser` 从项目根目录 `config.ini` 读取配置（INI 格式，含 `[django]`、`[email]`、`[ldap]` 三个段）；文件不存在或某项留空时使用下列默认值。`config.ini.example` 是模板。`config.ini` 已列入 `.gitignore`，**不要提交到 Git**。

系统管理员（`is_staff`）登录后可在侧栏「配置管理」（`/manage/config/`）页面维护下表中的**全部配置项**：表单按三个段分组，保存时校验类型与范围后写回项目根目录的 `config.ini`（保留原文件权限与未识别的配置项）；`SECRET_KEY`、`EMAIL_HOST_PASSWORD`、`LDAP_BIND_PASSWORD` 不回显，留空表示保持原值。配置在服务启动时读取，**保存后需重启服务**（`sudo systemctl restart specialmgmt`）才生效。

> 从旧版 `.env` 升级：把原 `.env` 中的键值按段写入 `config.ini`（基本与数据库/附件项放 `[django]`、邮件项放 `[email]`、LDAP 项放 `[ldap]`），删除 `.env`，更新 systemd 单元去掉 `EnvironmentFile` 后执行 `sudo -u specialmgmt .venv/bin/python manage.py migrate`（新增用户「姓名」「部门」字段）。

### `[django]`

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `SECRET_KEY` | `dev-insecure-secret-key` | 生产环境**必须**改为随机长字符串（`openssl rand -hex 32`） |
| `DEBUG` | `false` | 生产环境必须为 `false` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | 逗号分隔的允许访问域名/IP |
| `SITE_URL` | `http://localhost:8000` | 邮件中链接使用的站点根地址 |
| `SQLITE_PATH` | `data/db.sqlite3` | SQLite 文件路径（相对项目根目录） |
| `MEDIA_ROOT` | `media` | 上传附件保存目录（相对项目根目录） |
| `ATTACHMENT_MAX_MB` | `20` | 单个附件大小上限（MB） |
| `REMINDER_DAYS_BEFORE` | `3` | 默认提醒：任务到期前多少天提醒一次；任务级多提醒可在任务详情/抽屉中设置 |

### `[email]`

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `EMAIL_ENABLED` | `false` | `false` 时不实际发送邮件，仅记录日志 |
| `EMAIL_HOST` | `localhost` | SMTP 服务器地址 |
| `EMAIL_PORT` | `25` | SMTP 端口 |
| `EMAIL_HOST_USER` | 空 | SMTP 登录账号 |
| `EMAIL_HOST_PASSWORD` | 空 | SMTP 登录密码 |
| `EMAIL_USE_TLS` | `false` | 是否启用 STARTTLS |
| `EMAIL_USE_SSL` | `false` | 是否启用 SMTPS（SSL） |
| `DEFAULT_FROM_EMAIL` | `noreply@localhost` | 发件人地址 |
| `EMAIL_BACKEND` | `django.core.mail.backends.smtp.EmailBackend` | 可选；调试时可设为 `django.core.mail.backends.console.EmailBackend` 在日志中查看邮件 |

### `[ldap]`

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `LDAP_ENABLED` | `false` | 是否启用 LDAP 登录与同步；启用前须安装 `requirements-ldap.txt` |
| `LDAP_SERVER_URI` | 空（示例 `ldap://ldap.example.com:389`） | LDAP 服务器地址 |
| `LDAP_BIND_DN` | 空 | 查询用绑定账号 DN |
| `LDAP_BIND_PASSWORD` | 空 | 绑定账号密码 |
| `LDAP_USER_SEARCH_BASE` | 空 | 用户搜索基准 DN |
| `LDAP_USER_SEARCH_FILTER` | `(sAMAccountName=%(user)s)` | 用户搜索过滤器（`%(user)s` 为字面量，不会被 INI 插值） |
| `LDAP_USER_ATTR_DISPLAY_NAME` | `displayName` | DisplayName 属性 |
| `LDAP_USER_ATTR_EMAIL` | `mail` | 电子邮件属性 |
| `LDAP_USER_ATTR_NAME` | `extensionAttribute1` | 姓名属性 |
| `LDAP_USER_ATTR_DEPARTMENT` | `physicalDeliveryOfficeName` | 部门属性 |
| `LDAP_USER_ATTR_USERNAME` | `sAMAccountName` | 用户名属性 |
| `LDAP_REQUIRED_GROUP` | 空 | 仅允许该组（DN）成员登录，留空表示不限 |
| `LDAP_SYNC_USER_FILTER` | `(objectClass=person)` | `sync_ldap_users` 与「同步全部 LDAP 用户」搜索用户时使用的过滤器 |

### LDAP 启用步骤

1. 在 Linux 服务器安装 LDAP 依赖：`.venv/bin/pip install -r requirements-ldap.txt`（依赖 `libldap2-dev`、`libsasl2-dev`）。
2. 在 `config.ini` 的 `[ldap]` 中设置 `LDAP_ENABLED=true`，填写 `LDAP_SERVER_URI`、`LDAP_BIND_DN`、`LDAP_BIND_PASSWORD`、`LDAP_USER_SEARCH_BASE`、`LDAP_USER_SEARCH_FILTER` 等；按公司的 LDAP 属性调整 `LDAP_USER_ATTR_*`（默认 `extensionAttribute1`→姓名、`physicalDeliveryOfficeName`→部门）；需要限制登录人员时填写 `LDAP_REQUIRED_GROUP`。
3. 重启服务：`sudo systemctl restart specialmgmt`。此时认证后端为 LDAP 后端 + 本地密码后端，LDAP 用户首次登录自动创建本地账号（`is_ldap=True`）并同步 DisplayName、电子邮件、姓名、部门；本地账号仍可登录作为应急兜底。
4. **按用户名添加 LDAP 用户**：系统管理员登录后打开侧栏「用户管理」（`/manage/users/`），输入 LDAP 用户名并点击「查询 LDAP 并添加」，系统会自动获取该用户的 DisplayName、电子邮件地址、姓名、部门并创建为 LDAP 用户（已存在的 LDAP 用户则更新上述字段）。若同名本地账号已存在则拒绝添加，不会覆盖本地账号。
5. 批量同步：在用户管理页点击「同步全部 LDAP 用户」，或运行 `sudo -u specialmgmt .venv/bin/python manage.py sync_ldap_users`（按 `LDAP_SYNC_USER_FILTER` 检索全部用户并同步到本地用户表，使从未登录过的人也能被选为负责人/参会人）；也可在 `deploy/crontab.example` 中启用每日 07:00 的定时同步。`LDAP_ENABLED=false` 时命令与页面按钮都会提示并跳过。
6. 同名冲突处理：若本地已存在同用户名且 `is_ldap=False` 的账号，LDAP 登录会被拒绝、同步与按用户名添加会跳过并提示；管理员需先在 `/admin/` 中重命名或删除本地账号后再重试。`is_ldap=True` 的账号不能用本地密码登录。

## 角色与权限

系统角色：**系统管理员**（`is_staff`，可使用「用户管理」「配置管理」与 Django 管理后台）、**专项 Owner**、**专项 Member**、**普通登录用户**（非该专项成员）。所有业务页面均需登录，越权写操作返回 403。

| 操作 | 系统管理员 | 专项 Owner | 专项 Member | 其他登录用户 |
|---|---|---|---|---|
| 查看所有专项的页面、附件、历史、导出 | 是 | 是 | 是 | 是 |
| 建专项、指定/变更 Owner、归档/取消归档 | 是 | 否 | 否 | 否 |
| 编辑专项信息、目标、会议、任务全字段 | 是（全部专项） | 是（自己的专项） | 否 | 否 |
| 删除目标、子目标 | 是（全部专项） | 是（自己的专项） | 否 | 否 |
| 添加/移除 Member | 是 | 是（自己的专项） | 否 | 否 |
| 用户管理（查看用户、从 LDAP 添加/同步用户） | 是 | 否 | 否 | 否 |
| 更新任务进展（状态/进度/进展说明） | 是 | 是（本专项任意任务） | 是（仅自己负责的任务） | 是（仅自己负责的任务） |
| 管理任务提醒（添加/移除） | 是 | 是（自己的专项） | 否 | 否 |
| 给任务上传附件 | 是 | 是（自己的专项） | 是（仅自己负责的任务）；可删自己上传的附件 | 是（仅自己负责的任务）；可删自己上传的附件 |

补充规则：

- 任务被分配给非该专项成员时自动把对方加为 Member（不自动移除）；"负责人"与"Member"是两回事。
- 已归档专项对所有角色只读且不进入"我的任务"、不发提醒，唯一例外是系统管理员取消归档。
- 业务页面不提供删除专项/会议；作废任务用"已取消"，专项归档用"归档"。系统管理员与专项 Owner 可删除目标或子目标：删除目标时需选择保留子目标（转为普通任务/遗留事项并解除目标关联）或删除全部子目标及附件，删除操作写入操作历史。系统管理员仍可在 `/admin/` 中做应急清理（后台改动不写操作历史、不发邮件）。
- Django 管理后台 `/admin/` 用于本地账号管理、查看用户「姓名/部门」字段和应急数据清理；日常添加 LDAP 用户请使用业务页面「用户管理」。

## 目录结构

```
SpecialMgmt/
  manage.py
  requirements.txt          # Django、openpyxl、gunicorn
  requirements-ldap.txt     # django-auth-ldap（仅 Linux 部署环境安装）
  config.ini.example        # 配置文件模板（复制为 config.ini 使用）
  specialmgmt/              # settings（读取 config.ini）/ urls / wsgi / asgi
  accounts/                 # 自定义 User 模型（含姓名/部门）、登录、LDAP 后端、ldap_sync、用户管理页面、sync_ldap_users 命令
  initiatives/              # 模型、服务层、视图、表单、模板、管理命令、测试
  templates/                # 基础模板与登录模板
  static/                   # 本地样式 app.css 及静态资源
  deploy/                   # gunicorn.conf.py、specialmgmt.service、nginx.conf、crontab.example
  docs/superpowers/         # 设计文档与实施计划
```

开发/测试说明：全部业务写入走 `initiatives/services/` 服务层（进度、权限、操作历史、提醒、导出），视图保持薄；运行 `python manage.py test` 执行完整测试套件。
