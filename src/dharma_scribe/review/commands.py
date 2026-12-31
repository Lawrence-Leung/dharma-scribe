from argparse import SUPPRESS
from pathlib import Path
from .legacy import migrate
from .store import export,restore,verify
from .server import serve


def register(sub):
    review=sub.add_parser("review",help="本地核听、旧记录预检及备份").add_subparsers(required=True)
    check=review.add_parser("verify",help="只读核验备份目录、课程和统计")
    check.add_argument("course",type=Path)
    check.add_argument("snapshot",type=Path,help="导出目录内的 review.sqlite3")
    check.set_defaults(handler=verify)
    for name,handler in [("serve",serve),("import",migrate),("export",export),("restore",restore)]:
        cmd=review.add_parser(name)
        cmd.add_argument("course",type=Path)
        cmd.add_argument("--desk",required=name=="restore",default=SUPPRESS)
        cmd.set_defaults(handler=handler)
        if name in ("import","restore"):
            cmd.add_argument("snapshot",type=Path)
        if name=="import":
            cmd.add_argument("--mapping",type=Path)
            cmd.add_argument("--apply",action="store_true",help="不带此选项时只预检")
        if name=="serve":
            cmd.add_argument("--collation",type=Path,required=True)
            cmd.add_argument("--mode",choices=["blind","compare"],default=SUPPRESS)
            cmd.add_argument("--references",type=Path)
            cmd.add_argument("--manuscript",type=Path)
            cmd.add_argument("--validation",type=Path)
            cmd.add_argument("--profiles",nargs="+",default=SUPPRESS)
            cmd.add_argument("--port",type=int,default=SUPPRESS)
            cmd.add_argument("--open",dest="open_browser",action="store_true")
