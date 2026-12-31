import argparse
import json
from pathlib import Path
import sys
import sqlite3

from .project import create
from . import __version__, PROJECT_SCHEMA, REVIEW_SCHEMA, PLAN_SCHEMA, BACKUP_SCHEMA, CLI_VERSION
from . import publishing, workflow, presets
from .doctor import diagnose
from . import audio, references, glossary, collation, editorial
from .asr.commands import register
from .review.commands import register as review_commands


def interfaces():
    return dict(version=__version__, cli=CLI_VERSION, project=PROJECT_SCHEMA,
                review=REVIEW_SCHEMA, backup=BACKUP_SCHEMA, plan=PLAN_SCHEMA,
                legacy_import=["v2","v3"], issues=0)


def build_parser():
    parser = argparse.ArgumentParser(prog="dharma-scribe", description="法音录 · 本地课程管理")
    parser.add_argument("--version", action="version", version="%(prog)s "+__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("interfaces",help="显示软件及支持的格式版本").set_defaults(handler=interfaces)
    register(sub)
    review_commands(sub)
    collation.register(sub)
    editorial.register(sub)
    workflow.register(sub)
    publishing.register(sub)
    init = sub.add_parser("init", help="在空目录创建独立课程")
    init.add_argument("path", type=Path)
    init.add_argument("--title")
    init.add_argument("--preset", choices=presets.NAMES, default="blank")
    init.add_argument("--demo", action="store_true", help="生成虚构的两讲测试课程")
    doctor = sub.add_parser("doctor", help="离线检查环境，可选检查课程")
    doctor.add_argument("path", nargs="?", type=Path)
    doctor.add_argument("--models", type=Path, help="外部模型目录")
    doctor.add_argument("--fonts", type=Path, help="字体目录")
    doctor.add_argument("--json", action="store_true")
    inv = sub.add_parser("inventory", help="清点及分段，传入旧时间轴时同时生成差异表")
    inv.add_argument("course", type=Path)
    inv.add_argument("--source", type=Path)
    inv.add_argument("--mapping", type=Path)
    inv.add_argument("--baseline", type=Path)
    inv.add_argument("--target", type=float, default=argparse.SUPPRESS, help="目标秒数")
    inv.add_argument("--overlap", type=int, default=argparse.SUPPRESS, help="两侧各扩展的毫秒数")
    inv.add_argument("--clips", action=argparse.BooleanOptionalAction, default=argparse.SUPPRESS)
    inv.set_defaults(handler=audio.inventory)
    for name, handler, paths in (
        ("references", references.build, ("source","outline","verses","links")),
        ("glossary", glossary.build, ("global-file","local-file","references")),
    ):
        build = sub.add_parser(name).add_subparsers(required=True).add_parser("build")
        build.add_argument("course", type=Path)
        for opt in paths:
            build.add_argument("--" + opt, type=Path)
        if name == "glossary":
            build.add_argument("--candidates", action="store_true")
        build.set_defaults(handler=handler)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if hasattr(args,"guide"):
            print(workflow.guide(args.guide))
            return 0
        if hasattr(args, "handler"):
            options = vars(args).copy()
            handler = options.pop("handler")
            options.pop("command")
            presets.apply(handler,options)
            report = handler(**options)
            if report is None:
                return 0
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 3 if report["issues"] else 0
        if args.command == "init":
            print("已创建", create(args.path, args.title, args.demo, args.preset))
            return 0
        results = diagnose(args.path, args.models, args.fonts)
        if args.json:
            print(json.dumps(results, indent=2, ensure_ascii=False))
        else:
            for key, item in results.items():
                print(f"[{item['status']}] {key}  {item['detail']}")
        return int(any(v["status"] == "ERROR" for v in results.values()))
    except KeyboardInterrupt:
        print("已中断。转写任务可用 resume 继续。", file=sys.stderr)
        return 130
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, sqlite3.Error) as exc:
        print(f"操作未完成，请检查输入、配置及路径。{exc}", file=sys.stderr)
        return 1
