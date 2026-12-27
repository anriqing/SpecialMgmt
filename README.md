# 专项管理系统（SpecialMgmt）

公司内网专项工作管理系统，用于替代"群聊 + Excel"的管理方式：每个专项一个主页，集中呈现背景、目标与子目标、任务、进展、会议纪要、遗留事项、附件和操作历史；任务可分配给 LDAP 用户或被分配人更新进展；支持"我的任务"跨专项视图、临期/逾期邮件提醒、Excel 导出。

技术栈：Python 3.12 + Django 5.2 LTS + SQLite + Django 模板 + 本地打包的 Bootstrap 5，无 Docker、无外网依赖。面向内网小规模使用（用户 ≤ 50，专项 ≤ 10）。

## 功能概览

- **专项主页**：背景、目标进度条、任务统计、近期会议、遗留事项摘要、最近动态。
- **目标与子目标**：目标进度按子目标任务的平均进度实时计算。
- **任务**：三种类型（子目标 `subgoal` / 遗留事项 `leftover` / 其他任务 `other`）统一管理；支持筛选、排序与按当前筛选导出 Excel。
- **任务详情**：字段、进展更新（状态 / 进度 / 说明）、附件、时间线。
- **会议纪要**：结论与遗留事项（遗留事项直接生成任务）。
- **我的任务**（`/my-tasks/`）：按截止时间分组（已逾期 / 即将到期 / 其他 / 已完成）。
- **成员与角色**：系统管理员、专项 Owner、专项 Member、其他登录用户。
- **通知**：任务分配邮件 + 每日临期/逾期提醒（cron 调用管理命令）。
- **LDAP**：可选，`LDAP_ENABLED=false` 时退回纯本地账号登录；LDAP 不可用时本地账号始终可用。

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

# 3. 准备环境变量（.env 已被 .gitignore 忽略，不要提交）
cp .env.example .env

# 4. 初始化数据库
python manage.py migrate

# 5. 创建本地管理员账号
python manage.py createsuperuser

# 6. 启动开发服务器
python manage.py runserver
# 访问 http://127.0.0.1:8000/

# 7. 运行测试
python manage.py test
```

说明：

- Windows 上 `requirements-ldap.txt` 中的 `django-auth-ldap` / `python-ldap` 无预编译 wheel，**不要**在本地安装；本地默认 `LDAP_ENABLED=false`，使用本地账号登录。`accounts.tests.test_ldap` 中依赖 LDAP 后端碰撞的一项测试在 Windows 上会 skipped，属预期。
- 数据库文件默认位于 `data/db.sqlite3`，附件默认位于 `media/`，两者都在 `.gitignore` 中。
- 本地开发时 `EMAIL_ENABLED=false` 不会实际发信，仅在日志中记录跳过信息。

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
# 将项目代码复制/解压到 /opt/specialmgmt（排除 .venv、.env、data、media 等本地产物）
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

# 准备 .env 并按下方配置项表填写（至少修改 SECRET_KEY、DEBUG、ALLOWED_HOSTS、SITE_URL）
sudo -u specialmgmt cp .env.example .env
sudo -u specialmgmt chmod 600 .env
sudo -u specialmgmt vi .env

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

`deploy/specialmgmt.service` 使用 `EnvironmentFile=/opt/specialmgmt/.env` 加载配置，`ExecStart` 为 `/opt/specialmgmt/.venv/bin/gunicorn -c deploy/gunicorn.conf.py specialmgmt.wsgi:application`，`Restart=on-failure`。worker 等参数见 `deploy/gunicorn.conf.py`（3 workers、60s 超时）。

### 5. nginx

```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/specialmgmt
sudo ln -s /etc/nginx/sites-available/specialmgmt /etc/nginx/sites-enabled/specialmgmt
# 移除 Ubuntu nginx 自带的 default 站点：它占用 80 端口的 default_server，
# 而本配置使用 server_name _，不移除时请求会被 default 站点接管，应用无法访问
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

`deploy/nginx.conf` 监听 80 端口，`client_max_body_size 25m`（对应附件上限 20 MB），`/static/` 直接指向 `/opt/specialmgmt/staticfiles/`，其余请求反代到 `127.0.0.1:8000`。**不配置 `/media/` 直出**——附件一律经登录校验后的应用视图下载。若使用正式域名，可将 `deploy/nginx.conf` 中的 `server_name _;` 改为实际域名（并在 `.env` 的 `ALLOWED_HOSTS` 中加入该域名），此时可保留系统 default 站点。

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
| 每天 08:30 | `manage.py send_reminders`（临期/逾期提醒，需 `EMAIL_ENABLED=true`） |
| 每天 07:00（可选，默认注释） | `manage.py sync_ldap_users`（从 LDAP 同步用户，需 `LDAP_ENABLED=true`） |
| 每天 02:30 | `sqlite3 data/db.sqlite3 ".backup 'backup/db-$(date +\%F).sqlite3'"` 备份数据库 |
| 每天 02:30 | `tar -czf backup/media-$(date +\%F).tar.gz media/` 备份附件 |

cron 按服务器本地时区执行，请确认服务器时区为 `Asia/Shanghai`。备份目录 `backup/` 建议纳入定期清理或异地归档策略。

## 配置项（`.env`）

`settings.py` 通过 `django-environ` 从项目根目录 `.env` 读取；留空或删除时使用下列默认值。`.env.example` 是模板。

| 变量 | 默认值 | 说明 |
|---|---|---|
| `SECRET_KEY` | `dev-insecure-secret-key` | 生产环境**必须**改为随机长字符串（`openssl rand -hex 32`） |
| `DEBUG` | `false` | 生产环境必须为 `false` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | 逗号分隔的允许访问域名/IP |
| `SITE_URL` | `http://localhost:8000` | 邮件中链接使用的站点根地址 |
| `SQLITE_PATH` | `data/db.sqlite3` | SQLite 文件路径（相对项目根目录） |
| `MEDIA_ROOT` | `media` | 上传附件保存目录（相对项目根目录） |
| `ATTACHMENT_MAX_MB` | `20` | 单个附件大小上限（MB） |
| `REMINDER_DAYS_BEFORE` | `3` | 任务到期前多少天开始提醒（临期窗口） |
| `EMAIL_ENABLED` | `false` | `false` 时不实际发送邮件，仅记录日志 |
| `EMAIL_HOST` | `localhost` | SMTP 服务器地址 |
| `EMAIL_PORT` | `25` | SMTP 端口 |
| `EMAIL_HOST_USER` | 空 | SMTP 登录账号 |
| `EMAIL_HOST_PASSWORD` | 空 | SMTP 登录密码 |
| `EMAIL_USE_TLS` | `false` | 是否启用 STARTTLS |
| `EMAIL_USE_SSL` | `false` | 是否启用 SMTPS（SSL） |
| `DEFAULT_FROM_EMAIL` | `noreply@localhost` | 发件人地址 |
| `EMAIL_BACKEND` | `django.core.mail.backends.smtp.EmailBackend` | 可选；调试时可设为 `django.core.mail.backends.console.EmailBackend` 在日志中查看邮件 |
| `LDAP_ENABLED` | `false` | 是否启用 LDAP 登录与同步；启用前须安装 `requirements-ldap.txt` |
| `LDAP_SERVER_URI` | 空（示例 `ldap://ldap.example.com:389`） | LDAP 服务器地址 |
| `LDAP_BIND_DN` | 空 | 查询用绑定账号 DN |
| `LDAP_BIND_PASSWORD` | 空 | 绑定账号密码 |
| `LDAP_USER_SEARCH_BASE` | 空 | 用户搜索基准 DN |
| `LDAP_USER_SEARCH_FILTER` | `(sAMAccountName=%(user)s)` | 用户搜索过滤器 |
| `LDAP_USER_ATTR_DISPLAY_NAME` | `displayName` | 显示姓名属性 |
| `LDAP_USER_ATTR_EMAIL` | `mail` | 邮箱属性 |
| `LDAP_USER_ATTR_USERNAME` | `sAMAccountName` | 用户名属性 |
| `LDAP_REQUIRED_GROUP` | 空 | 仅允许该组（DN）成员登录，留空表示不限 |
| `LDAP_SYNC_USER_FILTER` | `(objectClass=person)` | `sync_ldap_users` 命令搜索用户时使用的过滤器 |

> 安全提示：`.env` 已列入 `.gitignore`，**不要提交到 Git**，也不要放进公开的备份或文档中。

### LDAP 启用步骤

1. 在 Linux 服务器安装 LDAP 依赖：`.venv/bin/pip install -r requirements-ldap.txt`（依赖 `libldap2-dev`、`libsasl2-dev`）。
2. 在 `.env` 中设置 `LDAP_ENABLED=true`，填写 `LDAP_SERVER_URI`、`LDAP_BIND_DN`、`LDAP_BIND_PASSWORD`、`LDAP_USER_SEARCH_BASE`、`LDAP_USER_SEARCH_FILTER` 等；需要限制登录人员时填写 `LDAP_REQUIRED_GROUP`。
3. 重启服务：`sudo systemctl restart specialmgmt`。此时认证后端为 `[LDAPBackend, ModelBackend]`，LDAP 用户首次登录自动创建本地账号（`is_ldap=True`）并同步显示名、邮箱；本地账号仍可登录作为应急兜底。
4. 运行 `sudo -u specialmgmt .venv/bin/python manage.py sync_ldap_users`，按 `LDAP_SYNC_USER_FILTER` 将 LDAP 用户批量同步到本地用户表，使从未登录过的人也能被选为负责人/参会人；也可在 `deploy/crontab.example` 中启用每日 07:00 的定时同步。`LDAP_ENABLED=false` 时该命令会提示并跳过。
5. 同名冲突处理：若本地已存在同用户名且 `is_ldap=False` 的账号，LDAP 登录会被拒绝、同步会跳过该用户并在输出中列出冲突用户名；管理员需先在 `/admin/` 中重命名或删除本地账号后再同步。`is_ldap=True` 的账号不能用本地密码登录。

## 角色与权限

系统角色：**系统管理员**（`is_staff`，可进 Django 管理后台）、**专项 Owner**、**专项 Member**、**普通登录用户**（非该专项成员）。所有业务页面均需登录，越权写操作返回 403。

| 操作 | 系统管理员 | 专项 Owner | 专项 Member | 其他登录用户 |
|---|---|---|---|---|
| 查看所有专项的页面、附件、历史、导出 | 是 | 是 | 是 | 是 |
| 建专项、指定/变更 Owner、归档/取消归档 | 是 | 否 | 否 | 否 |
| 编辑专项信息、目标、会议、任务全字段 | 是（全部专项） | 是（自己的专项） | 否 | 否 |
| 添加/移除 Member | 是 | 是（自己的专项） | 否 | 否 |
| 更新自己负责的任务（状态/进度/进展说明） | 是 | 是（若为负责人） | 是（仅自己负责的任务） | 是（仅自己负责的任务） |
| 给任务上传附件 | 是 | 是（自己的专项） | 是（仅自己负责的任务）；可删自己上传的附件 | 是（仅自己负责的任务）；可删自己上传的附件 |

补充规则：

- 任务被分配给非该专项成员时自动把对方加为 Member（不自动移除）；"负责人"与"Member"是两回事。
- 已归档专项对所有角色只读且不进入"我的任务"、不发提醒，唯一例外是系统管理员取消归档。
- 业务页面不提供删除专项/目标/任务/会议，作废用"已取消"，归档用"归档"；系统管理员可在 `/admin/` 中做应急清理（后台改动不写操作历史、不发邮件）。
- 管理后台 `/admin/` 仅用于用户/本地账号管理和应急数据清理。

## 目录结构

```
SpecialMgmt/
  manage.py
  requirements.txt          # Django、django-environ、openpyxl、gunicorn
  requirements-ldap.txt     # django-auth-ldap（仅 Linux 部署环境安装）
  .env.example              # 环境变量模板
  specialmgmt/              # settings / urls / wsgi / asgi
  accounts/                 # 自定义 User 模型、登录、LDAP 后端与 sync_ldap_users 命令
  initiatives/              # 模型、服务层、视图、表单、模板、管理命令、测试
  templates/                # 基础模板与登录模板
  static/vendor/bootstrap/  # 本地化 Bootstrap 5 等静态资源
  deploy/                   # gunicorn.conf.py、specialmgmt.service、nginx.conf、crontab.example
  docs/superpowers/         # 设计文档与实施计划
```

开发/测试说明：全部业务写入走 `initiatives/services/` 服务层（进度、权限、操作历史、提醒、导出），视图保持薄；运行 `python manage.py test` 执行完整测试套件。
