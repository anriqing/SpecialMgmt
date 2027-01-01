# Flask 迁移切换 Runbook

> 适用范围：SpecialMgmt 从 Django 5.2 切换到 Flask 3.1（`flask_app.wsgi:app`）的生产切换、数据迁移与回滚。
> 目标环境：Linux + gunicorn + SQLite + cron；配置继续使用仓库根目录 `config.ini`（不入库）。
> 演练与验收结果见 `docs/flask-migration-checklist.md`。

## 0. 切换前原则

- 迁移期间**冻结写入**：暂停业务使用（或至少暂停 gunicorn 与 cron），避免源库在迁移过程中变化。
- **源库只读**：`migrate-from-django` 以 SQLite 只读 URI 打开源库，不会写入源库；但仍然先做完整备份。
- **媒体文件不移动**：Flask 与旧 Django 使用相同的 `MEDIA_ROOT` 相对路径（`attachments/YYYY/MM/...`、`attachments/thumbnails/YYYY/MM/...`），迁移只校验文件是否存在，不搬动文件。
- **目标库用独立文件**：推荐新建 `data/flask.sqlite3`，保持旧 `data/db.sqlite3` 原封不动，便于随时回滚。
- **旧 Django 代码保留至少一个发布周期**（建议两个发布周期或一个月），确认新系统稳定后再执行下线的清理提交。

## 1. 记录当前状态并停止服务

```bash
cd /opt/specialmgmt
date -Is
sudo systemctl stop specialmgmt-gunicorn 2>/dev/null || pkill -f "gunicorn.*specialmgmt" || true
sudo crontab -u specialmgmt -l > /tmp/specialmgmt-crontab-backup.txt
sudo crontab -u specialmgmt -r 2>/dev/null || true
```

确认没有残留的 gunicorn 与 `manage.py send_reminders` / `sync_ldap_users` 进程：

```bash
ps -ef | grep -E "gunicorn|manage.py|flask --app" | grep -v grep || true
```

## 2. 备份数据库、媒体与配置

```bash
cd /opt/specialmgmt
mkdir -p backup/pre-flask-$(date +%F)
BK=backup/pre-flask-$(date +%F)
sqlite3 data/db.sqlite3 ".backup '$BK/db.sqlite3'"
tar -czf "$BK/media.tar.gz" media/
cp config.ini "$BK/config.ini"
cp /tmp/specialmgmt-crontab-backup.txt "$BK/crontab.txt"
sha256sum data/db.sqlite3 "$BK/db.sqlite3" "$BK/media.tar.gz" "$BK/config.ini" > "$BK/SHA256SUMS"
ls -lh "$BK"
```

检查备份可读：

```bash
sqlite3 "$BK/db.sqlite3" "PRAGMA integrity_check;"
```

## 3. 准备 Flask 目标库

确认代码版本、虚拟环境与 `config.ini`：

```bash
cd /opt/specialmgmt
.venv/bin/python --version
.venv/bin/pip install -r requirements.txt
.venv/bin/flask --app flask_app routes | head
```

在 `config.ini` 中设置**独立的目标库**（保留旧库备份/旧文件）：

```ini
[django]
SQLITE_PATH = data/flask.sqlite3
MEDIA_ROOT = media
# 其余 SECRET_KEY / SITE_URL / ALLOWED_HOSTS / 邮件与 LDAP 配置保持原值
```

创建空目标库并执行 Alembic 迁移：

```bash
cd /opt/specialmgmt
.venv/bin/flask --app flask_app db upgrade
.venv/bin/flask --app flask_app db current
sqlite3 data/flask.sqlite3 "PRAGMA integrity_check;"
```

> 注意：以上命令必须在设置 `SQLITE_PATH = data/flask.sqlite3` 后执行，避免把 Django 旧库当成目标库升级。

## 4. 演练迁移（dry-run）并审阅报告

```bash
cd /opt/specialmgmt
.venv/bin/flask --app flask_app migrate-from-django \
  --source data/db.sqlite3 \
  --media-root media \
  --dry-run \
  --report /tmp/migration-dry-run.json
```

审阅控制台摘要与 JSON 报告：

- 各表「源 -> 目标」行数是否符合预期；
- `orphans` 是否为空（非空时禁止执行，先修正源数据或确认归属）；
- `media.files_missing` / `media.thumbnails_missing`：缺失的附件或缩略图（不阻塞迁移，但需记录并在上线后修复/补传）；
- `password_hashes`：可用/不可用哈希数量及算法分布（旧 Django PBKDF2 哈希原样保留，可继续本地登录）。

## 5. 执行迁移并校验

```bash
cd /opt/specialmgmt
.venv/bin/flask --app flask_app migrate-from-django \
  --source data/db.sqlite3 \
  --media-root media \
  --execute \
  --report /tmp/migration-execute.json
```

要求退出码为 0、报告中 `ok: true`、`failures: []`，且导入行数与 dry-run 一致：

```bash
.venv/bin/python - <<'PY'
import json
r = json.load(open('/tmp/migration-execute.json', encoding='utf-8'))
assert r['ok'], r['failures']
print({k: v['source'] for k, v in r['tables'].items()})
print('media missing:', len(r['media']['files_missing']), len(r['media']['thumbnails_missing']))
print('hashes:', r['password_hashes'])
PY
sqlite3 data/flask.sqlite3 "PRAGMA foreign_key_check;"
```

- 若目标库非空，命令默认拒绝重复导入；只有确认覆盖时才使用 `--replace`（会先清空目标业务表再在单事务中导入，失败整体回滚）。
- 备份旧库与 `media/` 之后，目标库可随时删除并重新 `db upgrade` + `migrate-from-django --execute`。

## 6. 切换服务入口

### 6.1 gunicorn

将 systemd / 启动脚本中的 WSGI 入口从旧 Django 入口改为：

```text
flask_app.wsgi:app
```

示例（按服务器实际路径与端口调整）：

```ini
# /etc/systemd/system/specialmgmt-gunicorn.service
[Service]
WorkingDirectory=/opt/specialmgmt
Environment=SPECIALMGMT_CONFIG_FILE=/opt/specialmgmt/config.ini
ExecStart=/opt/specialmgmt/.venv/bin/gunicorn \
  --workers 2 --bind 127.0.0.1:8000 \
  "flask_app.wsgi:app"
```

> 配置也可以通过 `config.ini` 读取；`SPECIALMGMT_*` 环境变量优先级高于 `config.ini`，便于临时覆盖。
> 若使用 nginx 反向代理，保持原有转发地址与静态资源规则不变；Flask 自带 `/static` 路由，也可继续由 nginx 直出仓库根目录 `static/`。

启动并检查：

```bash
sudo systemctl daemon-reload
sudo systemctl start specialmgmt-gunicorn
sudo systemctl status specialmgmt-gunicorn --no-pager
curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/login/
```

### 6.2 crontab

用 Flask CLI 替换 Django `manage.py` 命令（`deploy/crontab.example` 已提供注释示例）：

```cron
*/10 * * * * cd /opt/specialmgmt && .venv/bin/flask --app flask_app send-reminders >> /var/log/specialmgmt-reminders.log 2>&1
0 7 * * * cd /opt/specialmgmt && .venv/bin/flask --app flask_app sync-ldap-users >> /var/log/specialmgmt-ldap-sync.log 2>&1
30 2 * * * cd /opt/specialmgmt && mkdir -p backup && sqlite3 data/flask.sqlite3 ".backup 'backup/db-$(date +\%F).sqlite3'"
30 2 * * * cd /opt/specialmgmt && mkdir -p backup && tar -czf backup/media-$(date +\%F).tar.gz media/
```

安装并核对：

```bash
sudo crontab -u specialmgmt deploy/crontab.example.new
sudo crontab -u specialmgmt -l
```

> `send-reminders` 在 `EMAIL_ENABLED=false` 时会输出跳过提示并退出 0；`sync-ldap-users` 在 `LDAP_ENABLED=false` 时同理。
> 备份路径从 `data/db.sqlite3` 改为 `data/flask.sqlite3`，并保留旧库备份至少一个发布周期。

## 7. 冒烟验收

使用真实账号（含本地管理员与至少一名 LDAP 用户，在 LDAP 可用环境）逐项检查：

1. 登录/退出；错误密码提示；LDAP 与本地登录路径（可在配置页确认 `LDAP_ENABLED`）。
2. 专项列表筛选；进入示例专项详情，确认开始/完成日期正确显示（`YYYY.MM.DD`）。
3. 任务列表筛选、看板拖拽更新状态/进度、日历切换、Excel 导出下载。
4. 打开任务抽屉：提交进展说明、上传图片并确认时间线与抽屉展示、评论/回复、关注切换、添加/删除提醒。
5. 会议纪要详情与遗留事项；目标/子目标删除弹窗；成员添加/移除；统计与管理页。
6. 附件上传、图片预览（Lightbox 上一张/下一张）、下载与删除。
7. `/manage/users/` 与 `/manage/config/`（staff）；`/admin/` 后台 10 个模型列表与中文列名。
8. 浏览器控制台无错误；1440px 与 1920px 下无横向溢出。
9. 手动执行一次 `flask --app flask_app send-reminders`（在 `EMAIL_ENABLED=true` 且邮件配置可用的演练环境）确认邮件发送日志；以及 `sync-ldap-users`。

## 8. 回滚

出现阻断问题时，按以下顺序回滚（预计 5 分钟内）：

```bash
cd /opt/specialmgmt
# 1) 停止 Flask 服务
sudo systemctl stop specialmgmt-gunicorn 2>/dev/null || pkill -f "gunicorn.*specialmgmt" || true
# 2) 清空 Flask 定时任务，恢复旧 cron
sudo crontab -u specialmgmt -r 2>/dev/null || true
sudo crontab -u specialmgmt /tmp/specialmgmt-crontab-backup.txt
# 3) 恢复配置与数据（如切换时修改过 config.ini / media）
# 如果 media/ 未改动，可跳过 media 恢复；否则：
# tar -xzf backup/pre-flask-YYYY-MM-DD/media.tar.gz -C /opt/specialmgmt
cp backup/pre-flask-YYYY-MM-DD/config.ini config.ini
# 4) 切回旧代码/旧入口（保留的 Django 版本）
git checkout <旧 Django 发布提交>
# 并按旧 systemd 配置启动 manage.py/gunicorn（wsgi:application），确认使用 data/db.sqlite3
```

回滚后立即验证：

- `curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/login/` 返回 200；
- 旧 Django 账号可登录，最近数据完整；
- crontab 中提醒/LDAP 命令恢复为旧 `manage.py` 命令；
- 记录回滚原因、时间、影响范围，并保留 `/tmp/migration-*.json` 报告用于复盘。

## 9. 旧 Django 代码下线检查（至少一个发布周期后）

- 确认 Flask 生产稳定、无阻断缺陷、备份与恢复演练完成；
- 确认不再需要回滚到 Django 版本（旧库备份仍保留归档）；
- 按后续清理任务移除 Django 应用与依赖、更新 README/部署文档，并清理旧 cron/wsgi 注释；
- 删除旧库前保留一份离线归档备份并登记保存期限。
