"""生成软件开发部门示例专项「管控软件性能提升专项」（可重复执行）。"""

from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from initiatives.models import Initiative, Priority, Task, TaskKind, TaskStatus
from initiatives.services.attachments import add_attachment
from initiatives.services.goals import create_goal
from initiatives.services.initiatives import create_initiative
from initiatives.services.meetings import save_meeting
from initiatives.services.members import add_member
from initiatives.services.tasks import create_task, update_task_progress

User = get_user_model()

EXAMPLE_NAME = "管控软件性能提升专项"
DEMO_PASSWORD = "Demo@2026!"


class Command(BaseCommand):
    help = (
        "生成软件开发部门示例专项「管控软件性能提升专项」："
        "包含研发/测试/运维演示成员、目标与子目标、会议纪要与遗留事项、任务进展和附件。"
        "可重复执行，示例已存在时跳过。"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default=DEMO_PASSWORD,
            help=f"新建演示用户的本地登录密码（默认 {DEMO_PASSWORD}）",
        )

    def handle(self, *args, **options):
        if Initiative.objects.filter(name=EXAMPLE_NAME).exists():
            self.stdout.write(f"示例「{EXAMPLE_NAME}」已存在，跳过。")
            return

        admin = User.objects.filter(is_staff=True, is_active=True).order_by("id").first()
        if admin is None:
            raise CommandError("未找到系统管理员账号，请先运行：python manage.py createsuperuser")

        password = options["password"]
        today = timezone.localdate()

        def day(offset):
            return today + timedelta(days=offset)

        def at(offset, hh, mm=0):
            return timezone.make_aware(datetime.combine(day(offset), time(hh, mm)))

        def ensure_user(username, display_name, real_name, department, email):
            """已有同名用户时保持原样（不改密码/资料），只新建演示用户。"""
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    display_name=display_name,
                    name=real_name,
                    department=department,
                )
                user.set_password(password)
                user.save()
            return user

        def progress(initiative, title, actor, status, value, note=""):
            task = Task.objects.get(initiative=initiative, title=title)
            update_task_progress(task=task, actor=actor, status=status, progress=value, note=note)
            return task

        with transaction.atomic():
            liuyang = ensure_user("liuyang", "刘洋", "刘洋", "研发一部", "liuyang@example.com")
            zhaomin = ensure_user("zhaomin", "赵敏", "赵敏", "研发一部", "zhaomin@example.com")
            sunhao = ensure_user("sunhao", "孙浩", "孙浩", "研发二部", "sunhao@example.com")
            wujing = ensure_user("wujing", "吴静", "吴静", "测试部", "wujing@example.com")
            zhoukai = ensure_user("zhoukai", "周凯", "周凯", "运维组", "zhoukai@example.com")
            zhangmin = User.objects.filter(username="zhangmin").first()

            init = create_initiative(
                actor=admin,
                name=EXAMPLE_NAME,
                background=(
                    "面向公司核心产品「管控软件」的性能专项：围绕接口响应、页面加载、大数据量渲染、并发承载与系统稳定性开展治理，"
                    "建立可复现的性能基线与自动化压测体系，解决客户现场反馈集中的卡顿、超时问题，"
                    "在 2027 年一季度前把核心链路性能提升到目标值，并沉淀性能看板与发布前性能门禁，防止问题回流。"
                    "专项由研发一部牵头，研发二部、测试部、运维组协同，每两周召开一次推进会，遗留事项统一在本系统跟踪。"
                ),
                start_date=day(-28),
                end_date=day(96),
                owner_ids=[liuyang.pk],
            )
            for user in (zhaomin, sunhao, wujing, zhoukai):
                add_member(initiative=init, actor=liuyang, user=user)
            if zhangmin is not None:
                add_member(initiative=init, actor=liuyang, user=zhangmin)

            # ---- 目标一：核心接口性能优化 ----
            g1 = create_goal(
                initiative=init, actor=liuyang, title="核心接口性能优化",
                description="聚焦设备实时数据查询、报表统计与公共接口，目标核心接口 P95 响应时间整体下降 50%，并统一缓存与限流策略。",
            )
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g1,
                title="实时数据查询接口 P95 降至 300ms 以内", assignee=zhaomin, priority=Priority.HIGH,
                due_date=day(7),
                description="排查设备实时数据查询的慢 SQL，补充复合索引并引入查询缓存，P95 由 850ms 降至 300ms 以内。",
            )
            progress(init, "实时数据查询接口 P95 降至 300ms 以内", zhaomin, TaskStatus.IN_PROGRESS, 45,
                     "已完成慢 SQL 排查，正在为设备状态表补充复合索引并优化查询缓存。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g1,
                title="报表统计接口改造为异步导出", assignee=zhaomin, priority=Priority.HIGH,
                due_date=day(21),
                description="大时间跨度报表统计改为异步导出与分页查询，避免同步查询占用请求线程。",
            )
            progress(init, "报表统计接口改造为异步导出", zhaomin, TaskStatus.IN_PROGRESS, 25,
                     "已完成接口梳理与方案评审，异步任务框架选型中。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g1,
                title="统一接口缓存与限流策略", assignee=liuyang, priority=Priority.MEDIUM,
                due_date=day(-2),
                description="梳理核心接口的缓存键与过期策略，为高频查询接口增加限流保护，防止突发流量打满服务。",
            )
            progress(init, "统一接口缓存与限流策略", liuyang, TaskStatus.IN_PROGRESS, 60,
                     "缓存中间件已接入测试环境，限流阈值待评审确认。")

            # ---- 目标二：前端与大屏体验优化 ----
            g2 = create_goal(
                initiative=init, actor=liuyang, title="前端与大屏体验优化",
                description="优化设备监控大屏与列表页的加载、图表渲染和长列表滚动，首屏加载时间缩短至 2 秒以内。",
            )
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g2,
                title="设备监控大屏首屏加载降至 2 秒以内", assignee=sunhao, priority=Priority.HIGH,
                due_date=day(10),
                description="改造图表按需加载、接口合并与首屏骨架屏，首屏加载由 4.6 秒降至 2 秒以内。",
            )
            progress(init, "设备监控大屏首屏加载降至 2 秒以内", sunhao, TaskStatus.IN_PROGRESS, 55,
                     "已完成图表按需加载改造，首屏由 4.6s 降至 2.8s。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g2,
                title="告警列表万级数据虚拟滚动改造", assignee=sunhao, priority=Priority.MEDIUM,
                due_date=day(18),
                description="告警列表改为虚拟滚动分页渲染，万级数据下列表滚动保持流畅。",
            )
            progress(init, "告警列表万级数据虚拟滚动改造", sunhao, TaskStatus.IN_PROGRESS, 35,
                     "虚拟滚动组件选型完成，正在接入告警列表页。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g2,
                title="静态资源压缩与构建产物优化", assignee=sunhao, priority=Priority.LOW,
                due_date=day(-8),
                description="开启构建压缩与资源指纹缓存，清理未使用的依赖与静态资源。",
            )
            progress(init, "静态资源压缩与构建产物优化", sunhao, TaskStatus.DONE, 100,
                     "已开启构建压缩与静态资源缓存策略，首包体积减少 38%。")

            # ---- 目标三：并发承载与稳定性提升 ----
            g3 = create_goal(
                initiative=init, actor=liuyang, title="并发承载与稳定性提升",
                description="完成 500 并发压测基线，消除内存泄漏与慢查询，核心服务可用性达到 99.9%。",
            )
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g3,
                title="搭建自动化压测环境与性能基线", assignee=wujing, priority=Priority.HIGH,
                due_date=day(5),
                description="搭建独立压测环境与脱敏测试数据，覆盖 12 个核心场景并产出首份性能基线报告。",
            )
            progress(init, "搭建自动化压测环境与性能基线", wujing, TaskStatus.IN_PROGRESS, 70,
                     "压测脚本已覆盖 12 个核心场景，基线报告初稿已完成。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g3,
                title="500 并发稳定性压测与瓶颈整改", assignee=wujing, priority=Priority.HIGH,
                due_date=day(30),
                description="开展 500 并发稳定性压测，输出瓶颈清单并推动各端整改闭环。",
            )
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g3,
                title="修复长时间运行内存持续增长问题", assignee=zhoukai, priority=Priority.HIGH,
                due_date=day(-4),
                description="定位并修复服务长时间运行后的内存增长问题，完成 72 小时稳定性观察。",
            )
            progress(init, "修复长时间运行内存持续增长问题", zhoukai, TaskStatus.IN_PROGRESS, 50,
                     "已定位到 WebSocket 连接对象未释放，修复补丁待验证。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g3,
                title="数据库慢查询治理与索引优化", assignee=zhoukai, priority=Priority.MEDIUM,
                due_date=day(12),
                description="梳理 Top 20 慢 SQL，逐条优化执行计划并补充缺失索引。",
            )
            progress(init, "数据库慢查询治理与索引优化", zhoukai, TaskStatus.IN_PROGRESS, 40,
                     "Top 20 慢 SQL 已梳理完成，已优化 8 条。")

            # ---- 目标四：性能度量与发布门禁 ----
            g4 = create_goal(
                initiative=init, actor=liuyang, title="性能度量与发布门禁",
                description="建立性能监控看板与发布前性能准入标准，形成常态化性能治理机制。",
            )
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g4,
                title="接入性能监控看板与告警阈值", assignee=liuyang, priority=Priority.MEDIUM,
                due_date=day(16),
                description="将核心接口 P95、错误率、大屏加载耗时接入监控看板，配置分级告警阈值。",
            )
            progress(init, "接入性能监控看板与告警阈值", liuyang, TaskStatus.IN_PROGRESS, 30,
                     "核心接口指标已接入监控，看板面板搭建中。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.SUBGOAL, goal=g4,
                title="制定性能验收标准并纳入发布流程", assignee=liuyang, priority=Priority.MEDIUM,
                due_date=day(26),
                description="明确各类需求的性能验收指标与压测要求，写入发布检查清单并在发布流程中执行。",
            )

            # ---- 会议纪要 ----
            save_meeting(
                actor=liuyang, initiative=init,
                fields={
                    "title": "管控软件性能提升专项启动会",
                    "held_at": at(-25, 9, 30),
                    "location": "研发中心 5 楼会议室",
                    "host": liuyang,
                    "attendees": [liuyang, zhaomin, sunhao, wujing, zhoukai],
                    "other_attendees": "产品部 何静",
                    "content": "会议通报了近期客户现场反馈的卡顿与超时问题，明确专项范围聚焦核心接口、监控大屏与并发稳定性三条主线，并确定性能基线采集方法与分工。",
                    "conclusions": (
                        "1. 第一批重点场景确定为设备实时数据查询、监控大屏与 500 并发承载；\n"
                        "2. 两周内完成性能基线采集脚本并产出首份基线报告；\n"
                        "3. 每两周召开推进会，遗留事项统一在本系统内跟踪。"
                    ),
                },
                leftovers=[
                    {"id": None, "title": "整理客户现场性能问题清单并分类", "description": "汇总近半年现场反馈的卡顿、超时问题并按场景分类。", "assignee_id": wujing.pk, "due_date": day(-18)},
                    {"id": None, "title": "申请压测环境与独立脱敏测试数据", "description": "准备独立压测环境与脱敏后的测试数据集。", "assignee_id": zhoukai.pk, "due_date": day(-15)},
                ],
            )
            progress(init, "整理客户现场性能问题清单并分类", wujing, TaskStatus.DONE, 100,
                     "已整理 3 类典型现场问题并归入基线场景清单。")
            progress(init, "申请压测环境与独立脱敏测试数据", zhoukai, TaskStatus.DONE, 100,
                     "压测环境已就绪，测试数据脱敏完成。")

            save_meeting(
                actor=liuyang, initiative=init,
                fields={
                    "title": "性能专项第一次推进会",
                    "held_at": at(-11, 14, 0),
                    "location": "研发中心 3 楼小会议室",
                    "host": liuyang,
                    "attendees": [liuyang, zhaomin, sunhao, wujing],
                    "other_attendees": "",
                    "content": "各负责人汇报基线采集与接口排查进展；监控大屏首屏加载时间和设备实时数据接口是当前最大瓶颈，慢 SQL 与 WebSocket 连接泄漏已完成初步定位。",
                    "conclusions": (
                        "1. 大屏首屏优先做图表按需加载与静态资源压缩；\n"
                        "2. 实时数据接口先补复合索引与查询缓存，再评估接口合并；\n"
                        "3. WebSocket 连接泄漏本周内提交修复补丁。"
                    ),
                },
                leftovers=[
                    {"id": None, "title": "补充设备状态表复合索引并观察慢查询", "description": "在测试环境上线复合索引，持续观察慢查询日志。", "assignee_id": zhoukai.pk, "due_date": day(-3)},
                    {"id": None, "title": "输出前端首屏优化清单并排序", "description": "按改造收益与成本给首屏优化项排序。", "assignee_id": sunhao.pk, "due_date": day(-1)},
                ],
            )
            progress(init, "补充设备状态表复合索引并观察慢查询", zhoukai, TaskStatus.IN_PROGRESS, 65,
                     "索引已上线测试环境，慢查询日志持续观察中。")
            progress(init, "输出前端首屏优化清单并排序", sunhao, TaskStatus.IN_PROGRESS, 80,
                     "清单已输出，优先级评审待安排。")

            m3 = save_meeting(
                actor=liuyang, initiative=init,
                fields={
                    "title": "性能专项第二次推进会",
                    "held_at": at(-1, 14, 0),
                    "location": "研发中心 5 楼会议室",
                    "host": liuyang,
                    "attendees": [liuyang, zhaomin, sunhao, wujing, zhoukai],
                    "other_attendees": "",
                    "content": "复盘两周整改进展：大屏首屏由 4.6 秒降至 2.8 秒，设备实时数据接口仍超出目标；压测环境已完成 12 个场景脚本，拟下周开展 500 并发预压测。",
                    "conclusions": (
                        "1. 下周开展 500 并发预压测，先暴露瓶颈再排优化优先级；\n"
                        "2. 实时数据接口继续优化慢查询，目标两周内 P95 降到 300ms 以内；\n"
                        "3. 性能看板与发布门禁标准纳入下一阶段重点。"
                    ),
                },
                leftovers=[
                    {"id": None, "title": "组织 500 并发预压测并输出瓶颈报告", "description": "覆盖核心场景完成预压测，输出瓶颈清单。", "assignee_id": wujing.pk, "due_date": day(4)},
                    {"id": None, "title": "评审接口缓存与限流策略方案", "description": "组织后端与运维评审缓存与限流阈值。", "assignee_id": liuyang.pk, "due_date": day(2)},
                    {"id": None, "title": "补充报表统计接口压测脚本", "description": "为大时间跨度报表查询场景补充压测脚本。", "assignee_id": wujing.pk, "due_date": day(8)},
                ],
            )
            progress(init, "评审接口缓存与限流策略方案", liuyang, TaskStatus.IN_PROGRESS, 20,
                     "已收集各端访问特征，方案评审会待安排。")

            # ---- 其他任务 ----
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.OTHER,
                title="整理月度性能专项进展简报", assignee=liuyang, priority=Priority.MEDIUM,
                due_date=day(3), description="汇总各主线当月进展、风险与下月计划，形成一页简报。",
            )
            progress(init, "整理月度性能专项进展简报", liuyang, TaskStatus.IN_PROGRESS, 50,
                     "已在收集各主线数据。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.OTHER,
                title="评审性能验收标准（草案）", assignee=wujing, priority=Priority.MEDIUM,
                due_date=day(9), description="组织产品、研发、测试评审性能验收标准草案并定稿。",
            )
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.OTHER,
                title="修复监控大屏水球图偶发卡顿", assignee=sunhao, priority=Priority.MEDIUM,
                due_date=day(-5), description="对大屏水球图的重绘逻辑做节流并减少无效渲染。",
            )
            progress(init, "修复监控大屏水球图偶发卡顿", sunhao, TaskStatus.DONE, 100,
                     "图表重绘节流已上线，卡顿现象消除。")
            create_task(
                initiative=init, actor=liuyang, kind=TaskKind.OTHER,
                title="与产品部确认现场性能验收口径", assignee=liuyang, priority=Priority.LOW,
                due_date=day(6), description="与产品部对齐典型客户现场的性能验收口径与测试方法。",
            )

            # ---- 附件 ----
            add_attachment(
                actor=liuyang, target=init,
                uploaded_file=SimpleUploadedFile(
                    "管控软件性能提升专项实施方案（V1）.txt",
                    (
                        "一、专项目标\n"
                        "核心接口 P95 响应时间下降 50%；大屏首屏加载时间降至 2 秒以内；核心服务支撑 500 并发稳定运行。\n\n"
                        "二、工作主线\n"
                        "1. 核心接口性能优化（研发一部）\n"
                        "2. 前端与大屏体验优化（研发二部）\n"
                        "3. 并发承载与稳定性提升（测试部 / 运维组）\n"
                        "4. 性能度量与发布门禁（研发一部牵头）\n"
                    ).encode("utf-8"),
                    content_type="text/plain",
                ),
            )
            add_attachment(
                actor=wujing,
                target=Task.objects.get(initiative=init, title="搭建自动化压测环境与性能基线"),
                uploaded_file=SimpleUploadedFile(
                    "性能基线采集说明.txt",
                    (
                        "覆盖场景：登录、设备列表、实时数据查询、历史曲线、报表统计、告警列表、监控大屏等 12 个核心场景。\n"
                        "采集指标：P50 / P95 / P99 响应时间、吞吐量、错误率、CPU 与内存占用。\n"
                    ).encode("utf-8"),
                    content_type="text/plain",
                ),
            )
            add_attachment(
                actor=liuyang, target=m3,
                uploaded_file=SimpleUploadedFile(
                    "第二次推进会性能数据摘要.txt",
                    (
                        "监控大屏首屏加载：4.6s -> 2.8s（目标 <= 2.0s）\n"
                        "设备实时数据查询 P95：850ms -> 620ms（目标 <= 300ms）\n"
                        "500 并发预压测：下周开展\n"
                    ).encode("utf-8"),
                    content_type="text/plain",
                ),
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"已生成示例「{EXAMPLE_NAME}」："
                f"{init.goals.count()} 个目标，{init.tasks.count()} 个任务，{init.meetings.count()} 次会议纪要。"
            )
        )
