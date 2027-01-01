"""config.ini 的配置项说明、读取与写入，供配置管理页使用。"""

import configparser
import os
import stat
import tempfile
from pathlib import Path

from flask import current_app, has_app_context

from flask_app.config import DEFAULT_CONFIG_FILE

SECTIONS = [
    {
        "key": "django",
        "label": "Django 与系统",
        "hint": "站点、数据库路径、上传限制与提醒",
        "fields": [
            {
                "key": "SECRET_KEY",
                "label": "应用密钥",
                "kind": "secret",
                "default": "dev-insecure-secret-key",
                "wide": True,
                "help": "用于签名会话与 CSRF；生产环境必须为随机长字符串（如 openssl rand -hex 32 的输出）。",
            },
            {
                "key": "DEBUG",
                "label": "调试模式",
                "kind": "bool",
                "default": "false",
                "help": "生产环境必须关闭。",
            },
            {
                "key": "ALLOWED_HOSTS",
                "label": "允许访问的主机",
                "kind": "list",
                "default": "localhost,127.0.0.1",
                "wide": True,
                "help": "允许访问的域名或 IP，逗号分隔。",
            },
            {
                "key": "SITE_URL",
                "label": "站点地址",
                "kind": "url",
                "default": "http://localhost:8000",
                "wide": True,
                "help": "用于邮件中任务链接的站点根地址。",
            },
            {
                "key": "SQLITE_PATH",
                "label": "数据库文件路径",
                "kind": "text",
                "default": "data/db.sqlite3",
                "help": "SQLite 数据库文件路径，可填相对项目根目录的路径或绝对路径。",
            },
            {
                "key": "MEDIA_ROOT",
                "label": "上传文件目录",
                "kind": "text",
                "default": "media",
                "help": "上传文件的保存目录，可填相对项目根目录的路径或绝对路径。",
            },
            {
                "key": "ATTACHMENT_MAX_MB",
                "label": "附件大小上限（MB）",
                "kind": "int",
                "default": "20",
                "min": 1,
                "max": 1024,
                "help": "单个附件的大小上限。",
            },
            {
                "key": "IMAGE_MAX_MB",
                "label": "图片大小上限（MB）",
                "kind": "int",
                "default": "5",
                "min": 1,
                "max": 1024,
                "help": "单张图片的大小上限。",
            },
            {
                "key": "REMINDER_DAYS_BEFORE",
                "label": "到期前提醒天数",
                "kind": "int",
                "default": "3",
                "min": 0,
                "max": 365,
                "help": "任务到期前默认提前多少天提醒。",
            },
        ],
    },
    {
        "key": "email",
        "label": "邮件",
        "hint": "SMTP 与通知邮件设置",
        "fields": [
            {
                "key": "EMAIL_ENABLED",
                "label": "启用邮件通知",
                "kind": "bool",
                "default": "false",
                "help": "关闭时不实际发送邮件，仅记录日志。",
            },
            {
                "key": "EMAIL_HOST",
                "label": "SMTP 服务器",
                "kind": "text",
                "default": "localhost",
                "help": "邮件服务器地址。",
            },
            {
                "key": "EMAIL_PORT",
                "label": "SMTP 端口",
                "kind": "int",
                "default": "25",
                "min": 1,
                "max": 65535,
                "help": "邮件服务器端口。",
            },
            {
                "key": "EMAIL_HOST_USER",
                "label": "SMTP 用户名",
                "kind": "text",
                "default": "",
                "help": "SMTP 登录账号，可留空。",
            },
            {
                "key": "EMAIL_HOST_PASSWORD",
                "label": "SMTP 密码",
                "kind": "secret",
                "default": "",
                "help": "SMTP 登录密码，可留空。",
            },
            {
                "key": "EMAIL_USE_TLS",
                "label": "使用 TLS",
                "kind": "bool",
                "default": "false",
                "help": "启用 STARTTLS。",
            },
            {
                "key": "EMAIL_USE_SSL",
                "label": "使用 SSL",
                "kind": "bool",
                "default": "false",
                "help": "启用 SSL 直连，不能与 TLS 同时开启。",
            },
            {
                "key": "DEFAULT_FROM_EMAIL",
                "label": "发件人地址",
                "kind": "text",
                "default": "noreply@localhost",
                "help": "通知邮件的发件人地址。",
            },
            {
                "key": "EMAIL_BACKEND",
                "label": "邮件后端",
                "kind": "text",
                "default": "django.core.mail.backends.smtp.EmailBackend",
                "wide": True,
                "help": "默认 SMTP；调试时可填 django.core.mail.backends.console.EmailBackend 将邮件输出到日志。",
            },
        ],
    },
    {
        "key": "ldap",
        "label": "LDAP",
        "hint": "LDAP 登录与用户同步（需先安装 requirements-ldap.txt）",
        "fields": [
            {
                "key": "LDAP_ENABLED",
                "label": "启用 LDAP 登录",
                "kind": "bool",
                "default": "false",
                "help": "启用前需确认服务器已安装 LDAP 依赖，否则服务将无法启动。",
            },
            {
                "key": "LDAP_SERVER_URI",
                "label": "LDAP 服务器地址",
                "kind": "text",
                "default": "",
                "wide": True,
                "help": "例如 ldap://ldap.example.com:389。",
            },
            {
                "key": "LDAP_BIND_DN",
                "label": "绑定账号 DN",
                "kind": "text",
                "default": "",
                "wide": True,
                "help": "查询用绑定账号的 DN，可留空表示匿名绑定。",
            },
            {
                "key": "LDAP_BIND_PASSWORD",
                "label": "绑定账号密码",
                "kind": "secret",
                "default": "",
                "wide": True,
                "help": "绑定账号密码。",
            },
            {
                "key": "LDAP_USER_SEARCH_BASE",
                "label": "用户搜索起始 DN",
                "kind": "text",
                "default": "",
                "wide": True,
                "help": "用户搜索的基准 DN。",
            },
            {
                "key": "LDAP_USER_SEARCH_FILTER",
                "label": "用户搜索过滤器",
                "kind": "text",
                "default": "(sAMAccountName=%(user)s)",
                "wide": True,
                "help": "%(user)s 会替换为登录用户名。",
            },
            {
                "key": "LDAP_USER_ATTR_DISPLAY_NAME",
                "label": "DisplayName 属性",
                "kind": "text",
                "default": "displayName",
                "help": "LDAP 中对应显示名称的属性名。",
            },
            {
                "key": "LDAP_USER_ATTR_EMAIL",
                "label": "电子邮件属性",
                "kind": "text",
                "default": "mail",
                "help": "LDAP 中对应电子邮件的属性名。",
            },
            {
                "key": "LDAP_USER_ATTR_NAME",
                "label": "姓名属性",
                "kind": "text",
                "default": "extensionAttribute1",
                "help": "LDAP 中对应姓名的属性名。",
            },
            {
                "key": "LDAP_USER_ATTR_DEPARTMENT",
                "label": "部门属性",
                "kind": "text",
                "default": "physicalDeliveryOfficeName",
                "help": "LDAP 中对应部门的属性名。",
            },
            {
                "key": "LDAP_USER_ATTR_USERNAME",
                "label": "用户名属性",
                "kind": "text",
                "default": "sAMAccountName",
                "help": "LDAP 中对应登录用户名的属性名。",
            },
            {
                "key": "LDAP_REQUIRED_GROUP",
                "label": "允许登录的组 DN",
                "kind": "text",
                "default": "",
                "wide": True,
                "help": "仅允许该组成员登录，留空表示不限。",
            },
            {
                "key": "LDAP_SYNC_USER_FILTER",
                "label": "批量同步过滤器",
                "kind": "text",
                "default": "(objectClass=person)",
                "wide": True,
                "help": "同步全部 LDAP 用户时使用的搜索过滤器。",
            },
        ],
    },
]

SENSITIVE_KEYS = {
    field["key"]
    for section in SECTIONS
    for field in section["fields"]
    if field["kind"] == "secret"
}


def config_path(path=None) -> Path:
    if path:
        return Path(path)
    if has_app_context():
        configured = current_app.config.get("CONFIG_FILE")
        if configured:
            return Path(configured)
    return DEFAULT_CONFIG_FILE


def _load_parser(path=None) -> configparser.RawConfigParser:
    parser = configparser.RawConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(config_path(path), encoding="utf-8")
    return parser


def read_values(path=None) -> dict[str, dict[str, str]]:
    """按配置项定义读取当前值；文件中缺少的项回退到默认值。"""
    parser = _load_parser(path)
    values: dict[str, dict[str, str]] = {}
    for section in SECTIONS:
        sec = section["key"]
        values[sec] = {}
        for field in section["fields"]:
            raw = parser.get(sec, field["key"], fallback=None)
            if raw is None:
                raw = field["default"]
            values[sec][field["key"]] = raw.strip()
    return values


def _serialize(values: dict[str, dict[str, str]], existing: configparser.RawConfigParser) -> str:
    lines = [
        "# 专项管理系统配置文件",
        "# 由「配置管理」页面或手工维护；config.ini 已被 .gitignore 忽略，不要提交到 Git。",
        "# 文件不存在或某项留空时使用 settings.py 中的默认值。",
        "",
    ]
    known_sections = [section["key"] for section in SECTIONS]
    for section in SECTIONS:
        sec = section["key"]
        lines.append(f"# ---- {section['label']} ----")
        lines.append(f"[{sec}]")
        for field in section["fields"]:
            value = values[sec][field["key"]]
            if "\n" in value or "\r" in value:
                raise ValueError(f"配置项 {field['key']} 不能包含换行符")
            lines.append(f"# {field['label']}：{field['help']}" if field["help"] else f"# {field['label']}")
            lines.append(f"{field['key']}={value}")
        if existing.has_section(sec):
            known_keys = {field["key"] for field in section["fields"]}
            for key, raw in existing.items(sec):
                if key not in known_keys:
                    lines.append(f"{key}={raw}")
        lines.append("")
    for sec in existing.sections():
        if sec in known_sections:
            continue
        lines.append(f"[{sec}]")
        for key, raw in existing.items(sec):
            lines.append(f"{key}={raw}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_values(values: dict[str, dict[str, str]], path=None) -> None:
    """把全部配置项写回 config.ini，保留原文件权限与其他未识别的配置项。"""
    target = config_path(path)
    existing = _load_parser(path)
    text = _serialize(values, existing)
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else None
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".config-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, target)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
