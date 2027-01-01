"""Flask CLI commands replacing Django management commands."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import click
from flask import current_app
from flask.cli import with_appcontext

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import (
    Attachment,
    Goal,
    Initiative,
    Membership,
    Meeting,
    Role,
    Task,
    TaskKind,
    TaskStatus,
    User,
)
from flask_app.models.common import local_today, utcnow
from flask_app.services.accounts import add_ldap_user, sync_ldap_users
from flask_app.services.goals import create_goal
from flask_app.services.initiatives import create_initiative
from flask_app.services.members import add_member
from flask_app.services.notifications import send_reminders
from flask_app.services.tasks import create_task, update_task_progress

EXAMPLE_NAME = "管控软件性能提升专项"
DEMO_PASSWORD = "Demo@2026!"


@click.command("send-reminders")
@with_appcontext
def send_reminders_command():
    if not current_app.config.get("EMAIL_ENABLED", False):
        click.echo("EMAIL_ENABLED=false，跳过提醒发送。")
        return
    sent = send_reminders()
    click.echo(f"已发送 {sent} 封提醒邮件。")


@click.command("sync-ldap-users")
@with_appcontext
def sync_ldap_users_command():
    if not current_app.config.get("LDAP_ENABLED", False):
        click.echo("LDAP 未启用（LDAP_ENABLED=false），跳过用户同步。")
        return
    result = sync_ldap_users()
    click.echo(
        f"已同步：新增 {','.join(result['created'])}，"
        f"更新 {','.join(result['updated'])}，"
        f"冲突跳过 {','.join(result['conflicts'])}"
    )


@click.command("add-ldap-user")
@click.argument("username")
@with_appcontext
def add_ldap_user_command(username):
    try:
        user, created = add_ldap_user(username)
    except ValidationError as exc:
        raise click.ClickException(exc.message)
    action = "已添加" if created else "已更新"
    click.echo(f"{action} LDAP 用户 {user.label}（{user.username}）")


@click.command("seed-performance-demo")
@click.option("--password", default=DEMO_PASSWORD, help=f"演示用户密码（默认 {DEMO_PASSWORD}）")
@with_appcontext
def seed_performance_demo_command(password):
    if db.session.scalar(db.select(Initiative.id).where(Initiative.name == EXAMPLE_NAME)):
        click.echo(f"示例「{EXAMPLE_NAME}」已存在，跳过。")
        return
    admin = db.session.scalar(
        db.select(User)
        .where(User.is_staff == True, User.is_active == True)  # noqa: E712
        .order_by(User.id)
        .limit(1)
    )
    if admin is None:
        raise click.ClickException("未找到系统管理员账号，请先创建管理员。")
    today = local_today()

    def ensure_user(username, display, department, email):
        user = db.session.scalar(db.select(User).where(User.username == username))
        if user is None:
            user = User(
                username=username,
                display_name=display,
                name=display,
                department=department,
                email=email,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
        return user

    liuyang = ensure_user("liuyang", "刘洋", "研发一部", "liuyang@example.com")
    zhaomin = ensure_user("zhaomin", "赵敏", "研发一部", "zhaomin@example.com")
    sunhao = ensure_user("sunhao", "孙浩", "研发二部", "sunhao@example.com")
    wujing = ensure_user("wujing", "吴静", "测试部", "wujing@example.com")
    zhoukai = ensure_user("zhoukai", "周凯", "运维组", "zhoukai@example.com")
    db.session.commit()
    initiative = create_initiative(
        actor=admin,
        name=EXAMPLE_NAME,
        background=(
            "面向公司核心产品「管控软件」的性能专项：围绕接口响应、页面加载、大数据量渲染、"
            "并发承载与系统稳定性开展治理，建立性能基线与自动化压测体系，"
            "在 2027 年一季度前把核心链路性能提升到目标值。"
        ),
        start_date=today - timedelta(days=28),
        end_date=today + timedelta(days=96),
        owner_ids=[liuyang.id],
    )
    for user in (zhaomin, sunhao, wujing, zhoukai):
        add_member(initiative=initiative, actor=liuyang, user=user)
    goals = [
        create_goal(
            initiative=initiative,
            actor=liuyang,
            title="核心接口性能优化",
            description="核心接口 P95 响应时间整体下降 50%。",
        ),
        create_goal(
            initiative=initiative,
            actor=liuyang,
            title="前端与大屏体验优化",
            description="设备监控大屏首屏加载降至 2 秒以内。",
        ),
        create_goal(
            initiative=initiative,
            actor=liuyang,
            title="并发承载与稳定性提升",
            description="完成 500 并发压测基线，核心服务可用性达到 99.9%。",
        ),
        create_goal(
            initiative=initiative,
            actor=liuyang,
            title="性能度量与发布门禁",
            description="建立性能监控看板与发布前准入标准。",
        ),
    ]
    subgoal_specs = [
        (goals[0], "实时数据查询接口 P95 降至 300ms 以内", zhaomin, "high", 45),
        (goals[0], "报表统计接口改造为异步导出", zhaomin, "high", 25),
        (goals[0], "统一接口缓存与限流策略", liuyang, "medium", 60),
        (goals[1], "设备监控大屏首屏加载降至 2 秒以内", sunhao, "high", 55),
        (goals[1], "告警列表万级数据虚拟滚动改造", sunhao, "medium", 35),
        (goals[1], "静态资源压缩与构建产物优化", sunhao, "low", 100),
        (goals[2], "搭建自动化压测环境与性能基线", wujing, "high", 70),
        (goals[2], "500 并发稳定性压测与瓶颈整改", wujing, "high", 40),
        (goals[2], "数据库慢查询治理与索引优化", zhoukai, "medium", 50),
        (goals[3], "接入性能监控看板与告警阈值", zhoukai, "medium", 60),
        (goals[3], "制定性能验收标准并纳入发布流程", liuyang, "medium", 30),
        (goals[3], "整理月度性能专项进展简报", liuyang, "low", 20),
    ]
    for goal, title, assignee, priority, progress in subgoal_specs:
        task = create_task(
            initiative=initiative,
            actor=liuyang,
            kind=TaskKind.SUBGOAL,
            goal=goal,
            title=title,
            assignee=assignee,
            priority=priority,
            due_date=today + timedelta(days=14),
        )
        if progress > 0:
            status = TaskStatus.DONE if progress == 100 else TaskStatus.IN_PROGRESS
            update_task_progress(
                task=task, actor=assignee, status=status, progress=progress, note="示例进展"
            )

    meetings = [
        Meeting(
            initiative=initiative,
            title=f"管控软件性能提升专项推进会 {index}",
            held_at=utcnow() - timedelta(days=14 * index),
            location="研发中心会议室",
            host=liuyang,
            conclusions="推进核心接口优化与大屏性能治理。",
            created_by=liuyang,
        )
        for index in range(1, 4)
    ]
    db.session.add_all(meetings)
    db.session.flush()
    for index, title in enumerate(
        [
            "整理客户现场性能问题清单并分类",
            "申请压测环境与独立脱敏测试数据",
            "补充设备状态表复合索引并观察慢查询",
            "输出前端首屏优化清单并排序",
            "组织 500 并发预压测并输出瓶颈报告",
            "评审接口缓存与限流策略方案",
            "补充报表统计接口压测脚本",
        ]
    ):
        create_task(
            initiative=initiative,
            actor=liuyang,
            kind=TaskKind.LEFTOVER,
            meeting=meetings[index % 3],
            title=title,
            assignee=[zhaomin, sunhao, wujing, zhoukai][index % 4],
            due_date=today + timedelta(days=7 + index),
        )
    for title in [
        "整理月度性能专项进展简报",
        "评审性能验收标准（草案）",
        "修复监控大屏水球图偶发卡顿",
        "与产品部确认现场性能验收口径",
    ]:
        create_task(
            initiative=initiative,
            actor=liuyang,
            kind=TaskKind.OTHER,
            title=title,
            assignee=liuyang,
        )
    click.echo(
        f"已生成示例「{EXAMPLE_NAME}」：{len(goals)} 个目标，"
        f"{len(subgoal_specs)} 个子目标。"
    )


@click.command("migrate-from-django")
@click.option(
    "--source",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=str),
    help="Django 旧 SQLite 数据库路径（只读打开）",
)
@click.option("--execute", is_flag=True, help="执行导入（默认仅演练）")
@click.option("--dry-run", is_flag=True, help="演练模式，不写入目标库")
@click.option("--replace", is_flag=True, help="目标库非空时清空并覆盖导入")
@click.option("--media-root", default=None, help="旧媒体文件根目录（默认使用当前 MEDIA_ROOT）")
@click.option("--report", "report_path", default=None, help="写入 JSON 报告文件路径")
@with_appcontext
def migrate_from_django_command(source, execute, dry_run, replace, media_root, report_path):
    from flask_app.migration.migrate import migrate_from_django

    if execute and dry_run:
        raise click.UsageError("--execute 与 --dry-run 不能同时使用")
    dry = not execute
    media = media_root or current_app.config.get("MEDIA_ROOT")
    target_path = current_app.config.get("SQLITE_PATH")
    report = migrate_from_django(
        session=db.session,
        source_path=source,
        target_path=target_path,
        media_root=media,
        dry_run=dry,
        replace=replace,
        report_path=report_path,
    )
    click.echo(f"模式：{'演练（不写入目标库）' if dry else '执行导入'}")
    click.echo(f"源库：{report['source']}")
    click.echo(f"目标库：{report['target']}")
    click.echo("各表行数（源 -> 目标）：")
    for table, info in report["tables"].items():
        target_count = report.get("target_counts", {}).get(table)
        target_display = "—" if target_count is None else target_count
        click.echo(f"  {table}: 源 {info['source']} -> 目标 {target_display}")
    if report.get("replaced"):
        click.echo("已清空目标库原有数据（--replace）")
    if report.get("orphans"):
        click.echo(f"外键孤儿：{len(report['orphans'])} 条")
        for orphan in report["orphans"][:20]:
            click.echo(
                f"  {orphan['table']}#{orphan['row']} {orphan['field']}={orphan['value']}"
                f" -> {orphan['missing_table']} 不存在"
            )
    if report.get("entity_orphans"):
        click.echo(f"动态关联孤儿（仅提示）：{len(report['entity_orphans'])} 条")
    media_report = report.get("media", {})
    click.echo(
        f"附件检查：文件 {media_report.get('files_checked', 0)} 个，"
        f"缺失 {len(media_report.get('files_missing', []))} 个；"
        f"缩略图 {media_report.get('thumbnails_checked', 0)} 个，"
        f"缺失 {len(media_report.get('thumbnails_missing', []))} 个"
    )
    for missing in media_report.get("files_missing", [])[:20]:
        click.echo(f"  缺少文件：{missing}")
    for missing in media_report.get("thumbnails_missing", [])[:20]:
        click.echo(f"  缺少缩略图：{missing}")
    password_stats = report.get("password_hashes", {})
    click.echo(
        f"密码哈希：总计 {password_stats.get('total', 0)}，"
        f"可用 {password_stats.get('usable', 0)}，"
        f"不可用 {password_stats.get('unusable', 0)}，"
        f"空 {password_stats.get('empty', 0)}"
    )
    if report.get("failures"):
        click.echo(f"失败明细：{len(report['failures'])} 条")
        for failure in report["failures"]:
            click.echo(
                f"  {failure.get('table')}#{failure.get('row')}: {failure.get('error')}"
            )
    if report_path:
        path = Path(report_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        sanitized = {
            key: value
            for key, value in report.items()
            if key not in ("source_rows", "content_types")
        }
        path.write_text(
            json.dumps(sanitized, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        click.echo(f"报告已写入：{report_path}")
    if not report.get("ok"):
        raise click.ClickException("迁移未完成，请查看失败明细与报告")
    click.echo("迁移完成" if not dry else "演练完成（未写入目标库）")


def register_cli(app):
    app.cli.add_command(send_reminders_command)
    app.cli.add_command(sync_ldap_users_command)
    app.cli.add_command(add_ldap_user_command)
    app.cli.add_command(seed_performance_demo_command)
    app.cli.add_command(migrate_from_django_command)
