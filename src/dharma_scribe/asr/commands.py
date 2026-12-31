from argparse import SUPPRESS
from pathlib import Path

from . import jobs, models, planning


def register(sub):
    m = sub.add_parser("models",help="查看、校验或显式下载模型").add_subparsers(required=True)
    m.add_parser("list").set_defaults(handler=models.describe)
    for name, handler in [("verify",models.verify),("download",models.download)]:
        cmd=m.add_parser(name)
        cmd.add_argument("--models",type=Path)
        cmd.add_argument("--model",choices=["all",*models.REGISTRY],default="all")
        if name=="download":
            cmd.add_argument("--accept-license",action="store_true")
        cmd.set_defaults(handler=handler)
    bench=sub.add_parser("benchmark",help="分层抽样和试转写").add_subparsers(required=True)
    prepare=bench.add_parser("prepare")
    prepare.set_defaults(handler=jobs.prepare)
    prepare.add_argument("--count",type=int,required=True)
    prepare.add_argument("--seed",type=int,default=2026)
    prepare.add_argument("--features",type=Path)
    transcribe=sub.add_parser("transcribe",help="按指定配置新建并运行转写")
    transcribe.set_defaults(handler=jobs.transcribe)
    for cmd in (prepare,transcribe):
        cmd.add_argument("course",type=Path)
        cmd.add_argument("--index",type=Path,required=True)
        cmd.add_argument("--glossary",type=Path,required=True)
        cmd.add_argument("--clips",type=Path)
        cmd.add_argument("--segment-terms",type=Path,help="逐片段完整热词 JSON，仅覆盖两级配置")
        cmd.add_argument("--device",default=SUPPRESS)
        cmd.add_argument("--simulate",action="store_true",help="仅用于内置合成课程，不加载模型")
        cmd.add_argument("--profile",choices=["triple",*planning.PROFILES],default=SUPPRESS)
    run=bench.add_parser("run")
    run.set_defaults(handler=jobs.execute,benchmark=True)
    resume=sub.add_parser("resume",help="校验并恢复中断、失败或损坏任务")
    resume.set_defaults(handler=jobs.execute)
    status=sub.add_parser("status",help="查看运行台账")
    status.set_defaults(handler=jobs.status)
    for cmd in (run,resume,status):
        cmd.add_argument("run",type=Path)
    for cmd in (run,resume,transcribe):
        cmd.add_argument("--models",dest="models_dir",type=Path)
        cmd.add_argument("--limit",type=int,help="本次最多执行的任务数")
