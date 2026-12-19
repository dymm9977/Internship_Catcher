"""Interactive CLI, scheduled Excel updates and machine-readable search."""

import argparse
import json
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path
from . import __version__
from .client import InternshipClient
from .models import beijing_now
from .storage import read_json
from importlib.metadata import PackageNotFoundError, version

from .config import Settings, load_settings
from .errors import LoginRequired, VerificationRequired
from .models import CollectionRequest, SearchRequest, SearchRequirements
from .scheduler import schedule_preview, register_schedule, catch_up_needed
from .service import ensure_service
from .workflow import build_application


def doctor(settings: Settings) -> int:
    dependencies = {}
    for name in ("httpx", "pydantic", "openpyxl", "python-dotenv", "filelock", "tzdata", "playwright"):
        try:
            dependencies[name] = version(name)
        except PackageNotFoundError:
            dependencies[name] = None
    report = {
        "version": __version__,
        "python": sys.version.split()[0],
        "interpreter": sys.executable,
        "isolated_environment": sys.prefix != sys.base_prefix,
        "project": str(settings.project_root),
        "excel": str(settings.excel_path),
        "excel_exists": settings.excel_path.is_file(),
        "model": settings.deepseek_model,
        "include_images": settings.include_images,
        "api_key_configured": bool(os.getenv("DEEPSEEK_API_KEY")),
        "browser_service": settings.xhs_base_url,
        "services_checked": False,
        "dependencies": dependencies,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all(dependencies.values()) else 1


def demo(settings: Settings) -> int:
    print("流程预览：本命令不调用模型、采集服务或写入 Excel。")
    print("默认需求：")
    print(SearchRequirements().model_dump_json(indent=2))
    print("\n终端路径：交互 Agent → 聊天 / 读表问答 / 修改需求 / 发起更新")
    print("更新路径：运行锁 → 当前需求 → 登录检查 → 搜索 Agent → 信息维护 Agent")
    print("          → 最多一轮补查（共享预算）→ 校验维护计划 → Excel 工具 → 运行记录")
    print(f"每 {settings.schedule_interval_days} 天：{settings.daily_time} {settings.timezone}；使用 schedule-install 注册或更新任务。")
    return 0


class Tee:
    def __init__(self, console, log):
        self.console, self.log = console, log
    def write(self, value):
        self.console.write(value)
        self.log.write(value)
        self.log.flush()
        return len(value)
    def flush(self):
        self.console.flush()
        self.log.flush()


def show_status(settings):
    from filelock import FileLock, Timeout
    running = False
    lock = settings.state_dir / 'update.lock'
    if lock.exists():
        try:
            with FileLock(str(lock), timeout=0):
                pass
        except Timeout:
            running = True
    runs = sorted((settings.state_dir / 'runs').glob('*.json'), key=lambda p: p.stat().st_mtime)
    latest = read_json(runs[-1], {}) if runs else None
    print(json.dumps({'running': running, 'latest_completed_run': latest,
        'progress_log': str(settings.state_dir / 'update.log')}, ensure_ascii=False, indent=2))
    return 0


def run_json(settings: Settings, args: argparse.Namespace) -> int:
    """Keep stdout exclusive to one successful result."""
    try:
        if args.command == "link":
            from .links import ID, recover_link
            if not ID.fullmatch(args.note_id) or not args.keyword.strip():
                raise ValueError("请提供 24 位小写十六进制笔记 ID 和原检索词或标题。")
        elif args.command == "collect":
            request = CollectionRequest(queries=args.queries, days=args.days, limit=args.limit)
        else:
            raw = sys.stdin.buffer.read() if args.request == "-" else Path(args.request).read_bytes()
            request = SearchRequest.model_validate_json(raw.decode("utf-8-sig"))
    except (OSError, ValueError) as exc:
        print(f"检索请求无效：{exc}", file=sys.stderr)
        return 2
    try:
        if args.command == "link":
            payload = recover_link(settings, args.note_id, args.keyword, args.title)
            print(json.dumps(payload, ensure_ascii=False))
            return 0
        client = InternshipClient(settings)
        if args.local_links:
            from .links import SkillSource, attach_links
            client.source = SkillSource(settings.xhs_base_url)
        result = client.collect(request) if isinstance(request, CollectionRequest) else client.search(request)
    except LoginRequired as exc:
        print(str(exc), file=sys.stderr)
        return 4
    except VerificationRequired as exc:
        print(str(exc), file=sys.stderr)
        return 5
    except Exception as exc:
        print(f"检索失败：{exc}", file=sys.stderr)
        return 1
    if args.local_links:
        payload = result.model_dump(mode="json")
        attach_links(payload, client.source.sources, settings)
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(result.model_dump_json())
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Internship Catcher 实习信息助手")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("doctor", "demo", "schedule-preview", "login", "schedule-install", "status"):
        commands.add_parser(command)
    search = commands.add_parser("search", help="只检索并输出 JSON，不读写 Excel")
    search.add_argument("request", help="UTF-8 JSON 请求文件，使用 - 从标准输入读取")
    collect = commands.add_parser("collect", help="按关键词采集笔记文本，不调用模型或 Excel")
    collect.add_argument("queries", nargs="+", help="1 到 6 个搜索词，每个词组单独传参")
    collect.add_argument("--days", type=int, default=30, help="检索最近天数，默认 30")
    collect.add_argument("--limit", type=int, default=8, help="最多读取的详情数，默认 8")
    for entry in (search, collect):
        entry.add_argument("--local-links", action="store_true", help="为本机查看原帖附加 open_url")
    link = commands.add_parser("link", help="按笔记 ID 恢复本机原帖链接，不读取其他笔记详情")
    link.add_argument("note_id")
    link.add_argument("keyword", help="原检索词或笔记标题")
    link.add_argument("--title", default="", help="首次查找未命中时再按标题查找")
    chat = commands.add_parser("chat")
    chat.add_argument("--no-catch-up", action="store_true", help="启动时跳过定时补跑")
    update = commands.add_parser("update-once")
    update.add_argument("--unattended", action="store_true", help="定时任务模式，不等待扫码")
    for entry in (search, chat, update):
        mode = entry.add_mutually_exclusive_group()
        mode.add_argument("--with-images", dest="include_images", action="store_true",
                          help="本次允许模型审核配图")
        mode.add_argument("--text-only", dest="include_images", action="store_false",
                          help="本次仅审核标题和正文（默认）")
        entry.set_defaults(include_images=None)
    args = parser.parse_args(argv)
    settings = load_settings()
    if getattr(args, "include_images", None) is not None:
        settings.include_images = args.include_images

    if args.command in {"search", "collect", "link"}:
        return run_json(settings, args)
    if args.command == "status":
        return show_status(settings)
    if args.command == "doctor":
        return doctor(settings)
    if args.command == "demo":
        return demo(settings)
    if args.command == "schedule-preview":
        print(json.dumps(schedule_preview(settings), ensure_ascii=False, indent=2))
        return 0

    if args.command == "schedule-install":
        register_schedule(settings)
        print(f"已注册每 {settings.schedule_interval_days} 天北京时间 {settings.daily_time} 任务，起始 {settings.schedule_start_date}。")
        return 0
    app = build_application(settings)
    try:
        if args.command == "update-once":
            settings.state_dir.mkdir(parents=True, exist_ok=True)
            with (settings.state_dir / 'update.log').open('a', encoding='utf-8') as log:
                with redirect_stdout(Tee(sys.stdout, log)):
                    print(f"\n[{beijing_now().isoformat()}] 开始更新", flush=True)
                    try:
                        report = app.update_once()
                        print(report.model_dump_json(indent=2))
                    except Exception as exc:
                        print(f"[{beijing_now().isoformat()}] 更新失败：{exc}", flush=True)
                        raise
                    if report.status == 'pending':
                        print("Excel 尚未写入，已保存待写入结果；请关闭 Excel 后重试。")
                        return 3
        elif args.command == "login":
            ensure_service(settings)
            if app.xhs.check_login(refresh=True):
                print("已登录。")
                return 0
            import base64, time, tempfile, webbrowser
            image = app.xhs.login_qr()
            if not image:
                print("已登录或二维码暂未返回，请执行 doctor 后重试。")
                return 0
            settings.state_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=settings.state_dir, ignore_cleanup_errors=True) as folder:
                path = Path(folder) / "login-qr.png"
                path.write_bytes(base64.b64decode(image.split(",", 1)[-1]))
                print(f"请扫码：{path}", flush=True)
                if os.name == "nt":
                    os.startfile(path)
                else:
                    webbrowser.open(path.resolve().as_uri())
                for _ in range(60):
                    time.sleep(5)
                    if app.xhs.check_login():
                        print("登录成功。")
                        return 0
            raise RuntimeError("扫码等待超时，请重新运行 login。")
        elif args.command == "chat":
            print("输入 exit 退出。输入自然语言聊天、查询表格或搜索更新。")
            if not args.no_catch_up and catch_up_needed(settings):
                try:
                    ensure_service(settings)
                    app.update_once()
                except Exception as exc:
                    print("补跑未完成：" + str(exc))
            while True:
                message = input("你：").strip()
                if message.lower() in {"exit", "quit"}:
                    break
                if message:
                    try:
                        # Service startup is cheap when already healthy; ordinary chat remains offline-capable.
                        print(f"助手：{app.chat(message)}")
                    except Exception as exc:
                        print("本次请求未完成：" + str(exc))
    except (EOFError, KeyboardInterrupt):
        print("\n已退出。")
    except VerificationRequired as exc:
        print(str(exc), file=sys.stderr)
        return 5
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0
