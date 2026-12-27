"""Gunicorn 配置：由 deploy/specialmgmt.service 通过 -c 引用。"""

# 仅监听本机，由 nginx 反向代理对外提供服务
bind = "127.0.0.1:8000"

# SQLite 单写者，内网小规模（≤ 50 用户、≤ 10 专项）3 个 worker 足够
workers = 3

# 单请求超时（秒）
timeout = 60

# 访问日志与错误日志输出到 stdout/stderr，由 systemd 收集到 journald
accesslog = "-"
errorlog = "-"
