"""Course presets are materialized once. CLI flags override local values."""
from pathlib import Path
import re

from .artifacts import load,write
from .project import read_config

ROOT=Path(__file__).parent
NAMES=("blank","single","paired")


def load_profile(name):
    if name not in NAMES:
        raise ValueError("未知课程预设")
    preset=load(ROOT/"profiles/courses.json")[name]
    data=load(ROOT/"profiles/defaults.json")
    for key,values in preset.items():
        if key!="tracks":
            data[key].update(values)
    return dict(tracks=preset["tracks"],**data)


def initialize(root,cfg,demo):
    folder=root/"configs"
    profile=load_profile(cfg["profiles"]["preset"])
    if demo:
        profile["publishing"].update(author="示例讲授者",edition="虚构课程演练")
    profile["publishing"]["title"]=cfg["title"]
    for key in ("audio","asr","review","editorial","publishing"):
        file="publishing.template.json" if key=="publishing" and not demo else key+".json"
        write(folder/file,profile[key])
    for key,header in load(ROOT/"templates/tables.json").items():
        with (folder/(key+".csv")).open("x",encoding="utf-8",newline="") as f:
            f.write(header+"\n")
    write(folder/"mapping.template.json",{})
    write(folder/"revisions.template.json",{})
    write(folder/"books.template.json",[])


def resolve(course,key):
    cfg=read_config(course)
    name=cfg["profiles"].get("preset","blank")
    base=load_profile(name)[key]
    path=course/"configs"/(key+".json")
    if key=="publishing":
        base["title"]=cfg["title"]
    local=load(path) if path.exists() else {}
    if not isinstance(local,dict):
        raise ValueError("课程参数应为对象 "+key)
    if key in ("audio","review","asr") and local.keys()-base.keys():
        raise ValueError("未知课程参数 "+key)
    values=base|local
    if key=="audio":
        if (type(values["target"]) not in (int,float) or type(values["clips"])!=bool or type(values["overlap"])!=int or
                not 2<=values["target"]<=180 or not 0<=values["overlap"]<=values["target"]*250):
            raise ValueError("音频参数异常")
    if key=="asr":
        from .asr.planning import PROFILES
        if values["profile"] not in ("triple",*PROFILES) or not re.fullmatch(r"cpu|cuda:\d+",values["device"]):
            raise ValueError("ASR 参数异常")
    if key=="review" and (not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",values["desk"]) or
                          values["mode"] not in ("blind","compare") or type(values["port"])!=int or
                          not 0<=values["port"]<=65535):
        raise ValueError("核听参数异常")
    if key=="editorial":
        from .evidence import policy
        policy(values)
    return dict(file=path.name,configured=path.exists(),effective=values,
                overrides={k:v for k,v in local.items() if k not in base or base[k]!=v})


def settings(course):
    cfg=read_config(course)
    name=cfg["profiles"].get("preset","blank")
    baseline=load_profile(name)
    return dict(preset=name,tracks=cfg["tracks"],tracks_changed=baseline["tracks"]!=cfg["tracks"],
                sections={k:resolve(course,k) for k in baseline if k!="tracks"},issues=0)


def snapshot(course,key,**actual):
    section=resolve(course,key)
    return dict(preset=read_config(course)["profiles"].get("preset","blank"),
                overrides=section["overrides"],
                invocation={k:v for k,v in actual.items() if v!=section["effective"][k]})


def apply(handler,options):
    course=options.get("course")
    if not course:
        return
    from .audio import inventory
    from .asr.jobs import prepare,transcribe
    from .review.server import serve
    from .review.legacy import migrate
    from .review.store import export
    group={inventory:"audio",prepare:"asr",transcribe:"asr",
           serve:"review",migrate:"review",export:"review"}.get(handler)
    if not group:
        return
    defaults=resolve(course,group)["effective"]
    if group=="review" and handler is not serve:
        defaults={"desk":defaults["desk"]}
    for key,value in defaults.items():
        options.setdefault(key,value)
