# 专项管理系统（SpecialMgmt）

公司内网专项工作管理系统，用于替代“群聊 + Excel”的管理方式：每个专项一个主页，集中呈现背景、目标与子目标、任务、进展、会议纪要、遗留事项、附件和操作历史；任务可分配给 LDAP 用户或被分配人更新进展；支持“我的任务”跨专项视图、临期/逾期邮件提醒、Excel 导出、任务与进展图片、评论/回复/关注人。

技术栈：Python 3.12 + Flask 3.1 + Jinja2 + SQLAlchemy 2 / Alembic（Flask-SQLAlchemy + Flask-Migrate）+ Flask-Login + Flask-WTF + Flask-Mail + Flask-Admin + Pillow + openpyxl + SQLite + 本地静态资源（`static/css/app.css`），无 Docker、无外网依赖。面向内网小规模使用（用户 ≤ 50，专项 ≤ 10）。

## 功能概览

- **专项列表**：支持关键字、状态与“我的角色”自动筛选，快捷统计可一键切换全部/进行中/已归档。
- **专项主页**：背景、目标进度、任务统计、近期会议、遗留事项、最近动态；点击任务可直接在抽屉中更新。
- **目标与子目标**：目标进度按子目标任务平均进度计算；删除目标可选择保留或一并删除全部子目标及其附件。
- **任务**：类型（子目标 / 遗留事项 / 其他任务）、状态、负责人、所属目标、关键字、排序、逾期/临期等条件自动筛选；支持列表 / 看板 / 日历视图；支持按当前筛选导出 Excel；看板支持拖拽更新状态与进度。
- **任务抽屉**：任务列表、专项主页、目标页与会议详情点击任务即可打开右侧抽屉，默认展示进展记录，可 AJAX 提交进展（支持状态/进度同步、草稿保存、@提及成员）、评论与回复、关注切换、任务信息编辑与提醒管理。
- **任务与进展图片**：支持 JPG / PNG / WebP / GIF（禁止 SVG），单张默认上限 5 MB（`IMAGE_MAX_MB`）；自动生成缩略图，登录态预览/下载与大图 Lightbox；进展、评论与回复最多各 6 张；删除目标/子目标时清理关联附件。
- **评论、回复与关注人**：评论/回复统一归到顶层评论下；评论人自动关注任务；关注人收到评论、回复、进展更新与字段更新邮件，被 @ 成员单独收到提及邮件且不重复发送。
- **提醒与通知**：任务分配邮件、任务级多提醒、默认截止前 3 天提醒与逾期每日提醒；邮件同时提供纯文本正文与 Precision Instrument 规范配色的 HTML 版本。
- **会议纪要**：结论与遗留事项（遗留事项生成任务，可选择所属目标使其同时成为该目标的子目标）；支持关键字、含遗留事项、我主持的自动筛选。
- **我的任务**（`/my-tasks/`）：按逾期/临期/其他/已完成分组，支持分组快捷统计与关键字筛选。
- **统计与管理**（`/overview/`）：跨专项指标卡、成员任务负载、近期关注任务。
- **成员与用户管理**：系统管理员、专项 Owner、专项 Member、其他登录用户；用户管理页支持 LDAP 添加/同步；配置管理页维护 `config.ini`。
- **管理后台**（`/admin/`）：Flask-Admin 中文后台，覆盖用户、专项成员、专项、目标、会议纪要、任务、任务提醒、任务评论、附件、操作日志（只读），仅 `is_staff` 系统管理员可访问。
- **LDAP**：可选；`LDAP_ENABLED=false` 时退回本地账号登录；LDAP 不可用时本地账号始终可用。

全站遵循 [Precision Instrument 视觉规范](docs/visual-style-guide.md)：Slate/Ink 灰阶 + 华为红 `#c7000b` 主行动色，Bahnschrift / Microsoft YaHei / Cascadia Mono 字体体系，深色渐变左侧 rail、62px 顶栏、整屏分栏登录页；主画布最大 1600px 居中，表单/系统页最大 1440px。业务页面样式入口为 `static/css/app.css`（含当前令牌与新组件迁移层），管理后台为 `static/css/admin.css` 与 `static/css/flask_admin.css`；邮件模板位于 `flask_app/templates/emails/task_notification.html`。旧版 [清爽淡雅规范](docs/ui-style-guide.md) 仅作历史参考；`demo/` 下的静态样张为旧版视觉历史样张。

范围说明：当前不做手机/窄屏专门适配。

## 本地开发（Windows / Linux 均可）

要求 Python 3.12+。

```bash
# 1. 创建并激活虚拟环境
python -m venv .venv
# Windows (Git Bash):
source .venv/Scripts/activate
# Linux/macOS:
# source .venv/bin/activate

# 2. 安装依赖（开发/测试环境含 pytest）
pip install -r requirements-dev.txt

# 3. 准备配置文件（config.ini 已被 .gitignore 忽略，不要提交）
cp config.ini.example config.ini

# 4. 初始化/升级数据库（Alembic 版本位于 migrations/）
flask --app flask_app db upgrade

# 5. 创建本地管理员账号（交互式 shell）
flask --app flask_app shell
# 在 shell 中执行：
# from flask_app.services.accounts import create_user
# create_user("admin", password="请替换为强密码", is_staff=True, display_name="管理员")

# 6. 启动开发服务器
flask --app flask_app run --port 8000
# 或检查 WSGI 入口：python -c "from flask_app.wsgi import app; print(app.name)"
# 访问 http://127.0.0.1:8000/

# 7. 运行测试
pytest flask_tests -q

# 8.（可选）生成软件开发部门示例专项“管控软件性能提升专项”
flask --app flask_app seed-performance-demo
```

说明：

- `seed-performance-demo` 会创建演示专项“管控软件性能提升专项”：4 个目标、12 个子目标、3 次会议纪要与 7 条遗留事项、4 条其他任务；演示用户默认密码 `Demo@2026!`（可用 `--password` 指定），命令可重复执行，示例已存在时跳过；需要先有系统管理员账号，已存在的同名用户不会被修改。
- Windows 上 `requirements-ldap.txt` 中的 `python-ldap` 无预编译 wheel，**不要**在本地安装；本地默认 `LDAP_ENABLED=false`，使用本地账号登录。LDAP 相关测试通过 mock/跳过覆盖。
- 数据库文件默认位于 `data/db.sqlite3`，附件默认位于 `media/`，两者都在 `.gitignore` 中。
- 本地开发时 `EMAIL_ENABLED=false` 不会实际发信，相关流程会记录跳过日志；测试使用 Flask-Mail `record_messages()` 验证邮件内容与收件人。
- 配置文件 `config.ini` 放在项目根目录，即使从其他目录启动也会按应用根目录读取；可用 `SPECIALMGMT_<OPTION>` 环境变量覆盖单个配置项（例如 `SPECIALMGMT_SQLITE_PATH`）。

## CLI 命令

| 命令 | 说明 |
| --- | --- |
| `flask --app flask_app db upgrade` | 应用 Alembic 迁移，创建/升级 SQLite 表结构（Flask-Migrate） |
| `flask --app flask_app send-reminders` | 检查并发送到期提醒邮件（需 `EMAIL_ENABLED=true`；建议 cron 每 10 分钟） |
| `flask --app flask_app sync-ldap-users` | 从 LDAP 同步全部用户（需 `LDAP_ENABLED=true`） |
| `flask --app flask_app add-ldap-user <username>` | 按用户名从 LDAP 获取并添加/更新单个用户 |
| `flask --app flask_app seed-performance-demo [--password ...]` | 生成示例专项（幂等） |
| `flask --app flask_app migrate-from-django --source <旧库> [--dry-run\|--execute] [--replace] [--media-root media] [--report PATH]` | 从旧 Django SQLite 库迁移数据，输出 JSON/控制台报告（默认演练，不写入目标库） |

迁移与切换完整步骤见 [docs/flask-migration-runbook.md](docs/flask-migration-runbook.md)，功能对等验收结果见 [docs/flask-migration-checklist.md](docs/flask-migration-checklist.md)。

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

# 准备 config.ini（至少修改 SECRET_KEY、DEBUG、ALLOWED_HOSTS、SITE_URL）
sudo -u specialmgmt cp config.ini.example config.ini
sudo -u specialmgmt chmod 600 config.ini
sudo -u specialmgmt vi config.ini

# 初始化数据库并创建本地管理员
sudo -u specialmgmt .venv/bin/flask --app flask_app db upgrade
sudo -u specialmgmt .venv/bin/flask --app flask_app shell
# 在 shell 中执行：
# from flask_app.services.accounts import create_user
# create_user("admin", password="请替换为强密码", is_staff=True, display_name="管理员")
```

说明：`data/`、`media/` 目录会在首次迁移或上传时自动创建，需保证属主为 `specialmgmt`。`SECRET_KEY` 可用 `openssl rand -hex 32` 生成；生产环境 `DEBUG=false`。Flask 直接服务仓库根目录 `static/`，无需 `collectstatic`。

### 4. systemd

```bash
sudo cp deploy/specialmgmt.service /etc/systemd/system/specialmgmt.service
sudo systemctl daemon-reload
sudo systemctl enable --now specialmgmt
sudo systemctl status specialmgmt
# 查看日志（gunicorn access/error 均输出到 stderr）
sudo journalctl -u specialmgmt -f
```

应用通过 `WorkingDirectory=/opt/specialmgmt` 读取项目根目录 `config.ini`，`ExecStart` 为 `/opt/specialmgmt/.venv/bin/gunicorn -c deploy/gunicorn.conf.py flask_app.wsgi:app`，`Restart=on-failure`。worker 等参数见 `deploy/gunicorn.conf.py`（3 workers、60s 超时）。

### 5. nginx

```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/specialmgmt
sudo ln -s /etc/nginx/sites-available/specialmgmt /etc/nginx/sites-enabled/specialmgmt
# 移除 Ubuntu nginx 自带的 default 站点：它占用 80 端口 default_server，会接管请求
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

`deploy/nginx.conf` 已将 `/static/` 指向 `/opt/specialmgmt/static/`；附件（`MEDIA_ROOT`）不得直接暴露，必须经应用鉴权后访问。

### 6. 定时任务（cron）

```bash
sudo crontab -u specialmgmt -e
# 粘贴 deploy/crontab.example 中的内容（按需取消注释 LDAP 同步）
```

定时任务说明：

| 时间 | 命令 | 说明 |
| --- | --- | --- |
| 每 10 分钟 | `flask --app flask_app send-reminders` | 默认提醒、任务级多提醒与逾期每日提醒，需 `EMAIL_ENABLED=true` |
| 每天 07:00（可选） | `flask --app flask_app sync-ldap-users` | 从 LDAP 同步用户，需 `LDAP_ENABLED=true` |
| 每天 02:30 | `sqlite3 ... ".backup ..."` | 备份 SQLite 数据库 |
| 每天 02:30 | `tar -czf ... media/` | 备份附件目录 |

提醒按 Asia/Shanghai 时区计算：任务截止日默认 18:00；默认提醒提前 `REMINDER_DAYS_BEFORE`（默认 3）天；任务有自定义提醒时不再发送默认提醒；逾期后每天提醒一次，状态为已完成/已取消或专项已归档的任务不提醒。

## 配置项（`config.ini`）

`flask_app/config.py` 使用 Python 标准库 `configparser` 从项目根目录 `config.ini` 读取配置（INI 格式，含 `[django]`、`[email]`、`[ldap]` 三个段；段名沿用旧版以保持兼容）；文件不存在或某项留空时使用默认值。`config.ini.example` 是模板。`config.ini` 已列入 `.gitignore`，**不要提交到 Git**。系统管理员也可以在页面 `/manage/config/` 维护该文件（原子写入，敏感项按页面策略显示）。

### `[django]`

| 键 | 默认值 | 说明 |
| --- | --- | --- |
| `SECRET_KEY` | `dev-insecure-secret-key` | 生产必须改为随机长字符串（`openssl rand -hex 32`） |
| `DEBUG` | `false` | 生产保持 `false` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | 逗号分隔的允许 Host（含正式域名） |
| `SITE_URL` | `http://localhost:8000` | 邮件中的任务链接前缀，如 `http://specialmgmt.example.com` |
| `SQLITE_PATH` | `data/db.sqlite3` | SQLite 数据库路径；相对路径按项目根目录解析 |
| `MEDIA_ROOT` | `media` | 附件与缩略图保存目录（需可写） |
| `ATTACHMENT_MAX_MB` | `20` | 单个非图片附件上限（MB） |
| `IMAGE_MAX_MB` | `5` | 单张图片上限（MB）；进展/评论单次最多 6 张 |
| `REMINDER_DAYS_BEFORE` | `3` | 默认提前提醒天数（相对截止日 18:00） |

### `[email]`

| 键 | 默认值 | 说明 |
| --- | --- | --- |
| `EMAIL_ENABLED` | `false` | 总开关；`false` 时所有邮件发送跳过并记录日志 |
| `EMAIL_HOST` | `localhost` | SMTP 主机 |
| `EMAIL_PORT` | `25` | SMTP 端口 |
| `EMAIL_HOST_USER` | 空 | SMTP 用户名 |
| `EMAIL_HOST_PASSWORD` | 空 | SMTP 密码（建议文件权限 600） |
| `EMAIL_USE_TLS` | `false` | STARTTLS |
| `EMAIL_USE_SSL` | `false` | SMTPS |
| `DEFAULT_FROM_EMAIL` | `noreply@localhost` | 发件人地址 |
| `EMAIL_TIMEOUT` | `10` | SMTP 超时秒数 |
| `EMAIL_BACKEND` | `smtp` | 配置页保留字段；Flask-Mail 使用 SMTP，测试使用 `record_messages()` |

### `[ldap]`

| 键 | 默认值 | 说明 |
| --- | --- | --- |
| `LDAP_ENABLED` | `false` | 是否启用 LDAP 认证与同步 |
| `LDAP_SERVER_URI` | 空 | 如 `ldap://ldap.example.com:389` 或 `ldaps://...` |
| `LDAP_BIND_DN` / `LDAP_BIND_PASSWORD` | 空 | 查询/绑定账号 |
| `LDAP_USER_SEARCH_BASE` | 空 | 用户搜索 Base DN |
| `LDAP_USER_SEARCH_FILTER` | `(sAMAccountName=%(user)s)` | 登录检索过滤器 |
| `LDAP_USER_ATTR_DISPLAY_NAME` | `displayName` | 显示名属性 |
| `LDAP_USER_ATTR_EMAIL` | `mail` | 邮箱属性 |
| `LDAP_USER_ATTR_NAME` | `extensionAttribute1` | 姓名属性 |
| `LDAP_USER_ATTR_DEPARTMENT` | `physicalDeliveryOfficeName` | 部门属性 |
| `LDAP_USER_ATTR_USERNAME` | `sAMAccountName` | 用户名属性 |
| `LDAP_REQUIRED_GROUP` | 空 | 可选：仅允许属于该组的用户登录 |
| `LDAP_SYNC_USER_FILTER` | `(objectClass=person)` | 同步用户检索过滤器 |

LDAP 使用说明：

1. 设置 `LDAP_ENABLED=true` 并填写服务器、Bind DN、搜索 Base 等；先在测试环境验证。
2. 登录时若本地存在同名账号且该账号不是 LDAP 账号，则提示冲突并拒绝 LDAP 登录（防止覆盖本地账号）；本地账号继续可用。
3. 同步/添加用户可在用户管理页操作，或运行 `flask --app flask_app sync-ldap-users` / `flask --app flask_app add-ldap-user <username>`。
4. `LDAP_ENABLED=false` 时相关命令输出提示并跳过。

## 权限模型

系统角色：**系统管理员**（`is_staff`，可使用“用户管理”“配置管理”与 `/admin/` 后台）、**专项 Owner**、**专项 Member**、**普通登录用户**（非该专项成员）。所有业务页面均需登录，越权写操作返回 403；已归档专项为只读；已取消任务为只读。

- 系统管理员与专项 Owner 可编辑专项、管理成员、目标与会议纪要、编辑任务；
- 任务负责人、Owner 与系统管理员可更新任务进展/状态/进度；负责人、Owner 与系统管理员可上传任务附件；上传人/负责人/Owner/管理员可删除附件；
- 任意登录用户可发表评论、切换关注状态；
- 提醒管理仅限 Owner、系统管理员与任务负责人。

## 项目结构

```text
flask_app/                 # Flask 应用包
  __init__.py              # create_app 工厂、错误处理、蓝图注册
  config.py                # config.ini 读取与环境变量覆盖
  extensions.py            # SQLAlchemy / Migrate / Login / CSRF / Mail
  models/                  # SQLAlchemy 模型（10 个模型 + 枚举/工具）
  services/                # 业务服务层（权限、任务、评论、附件/图片、提醒、通知、导出、统计等）
  views/                   # 蓝图路由（auth/users/config/initiatives/goals/members/tasks/meetings/attachments/insights/admin）
  forms/                   # WTForms 表单与配置表单
  templates/               # Jinja2 模板（base.html、各业务页面、邮件模板）
  cli.py                   # Flask CLI 命令
  wsgi.py                  # gunicorn 入口 flask_app.wsgi:app
  migration/               # 旧 Django SQLite 迁移读取/导入/报告模块
migrations/                # Alembic 版本（Flask-Migrate）
flask_tests/               # pytest 测试套件（路由、契约、服务、权限、图片、提醒、迁移、后台、部署）
flask_tests/fixtures/      # 旧库 SQL fixture
static/                    # 业务与管理后台 CSS/JS（无外网依赖）
deploy/                    # systemd / gunicorn / nginx / crontab 示例
docs/                      # 视觉规范、迁移 SPEC/PLAN、切换 Runbook 与验收清单
```

开发/测试说明：业务写入统一走 `flask_app/services/` 服务层，视图保持薄；运行 `pytest flask_tests -q` 执行完整测试套件。旧 Django 代码已在 Flask 切换验收后移除，迁移前代码保留在 Git 历史中，数据库备份与回滚步骤见 Runbook。
