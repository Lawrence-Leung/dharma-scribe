"""Read-only handoff for the CLI and portable project guides."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import json
import sqlite3

from . import presets
from .artifacts import load,sha
from .project import read_config,check_location
from .review.store import readonly,validate,location,dec
from .asr.jobs import checked_plan,target,valid
from .asr.models import digest

GUIDES=Path(__file__).parent/"skills"
STAGES={"audio":"indexes","references":"indexes","glossary":"glossary","collation":"indexes",
        "edit":"manuscript","validation":"reports","publish":"dist"}


def register(sub):
    group=sub.add_parser("workflow",help="只读检查课程进度、配置和操作说明").add_subparsers(required=True)
    from . import regression
    regression.register(group)
    for key,handler in (("status",status),("settings",presets.settings)):
        cmd=group.add_parser(key)
        cmd.add_argument("course",type=Path)
        if key=="status":
            cmd.add_argument("--desk")
        cmd.set_defaults(handler=handler)
    guide=group.add_parser("guide")
    guide.add_argument("guide",nargs="?",choices=sorted(p.parent.name for p in GUIDES.glob("*/SKILL.md")))


def guide(name):
    if name:
        return (GUIDES/name/"SKILL.md").read_text("utf8")
    return "\n".join(sorted(p.parent.name for p in GUIDES.glob("*/SKILL.md")))


def recent(paths):
    return sorted(paths,key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True)


def changed(inputs):
    return [Path(name).name for name,value in inputs.items()
            if not Path(name).is_file() or sha(Path(name))!=value]


def inspect_run(root,path,cid):
    with closing(readonly(path/"state.sqlite3")) as db:
        db.row_factory=sqlite3.Row
        plan=checked_plan(db,path)
        if plan["course_id"]!=cid:
            raise ValueError("转写计划课程不符")
        rows=db.execute("SELECT * FROM tasks ORDER BY seq").fetchall()
        if len(rows)!=len(plan["parts"])*len(plan["profiles"]) or not rows:
            raise ValueError("转写台账数量不符")
        states=Counter(r["state"] for r in rows)
        env=db.execute("SELECT value FROM meta WHERE key='env'").fetchone()
        signature=digest([plan,json.loads(env[0]) if env else {}])
        damaged=[r["seq"] for r in rows if r["state"]=="success" and not valid(
            target(path,r["seq"]),r,digest([signature,r["profile"],r["part"]]))]
        return dict(path=path.relative_to(root).as_posix(),kind=plan["kind"],profiles=plan["profiles"],
                    settings=plan.get("settings"),simulated=plan.get("simulated",False),states=states,total=len(rows),damaged=len(damaged),
                    first_damaged=damaged[:5],changed=changed(plan["inputs"]),
                    settings_changed=sha(root/"project.yaml")!=plan.get("config_sha256"))


def status(course,desk=None):
    root=course.resolve()
    check_location(root)
    cfg=read_config(root)
    cid=cfg["course_id"]
    desk=desk or presets.resolve(root,"review")["effective"]["desk"]
    report=dict(course_id=cid,preset=cfg["profiles"].get("preset","blank"),
                synthetic=bool(cfg.get("synthetic")),artifacts={},runs=[],incomplete=[],issues=0)
    def next_step(action,guide,reason,manual=False,**extra):
        report["next"]=dict(action=action,guide="dharma-"+guide,reason=reason,manual=manual,**extra)
        return report
    def stop(reason):
        report["issues"]=1
        return next_step("inspect","scribe",reason,True)
    def relative(path):
        return path.relative_to(root).as_posix()
    paths={}
    unresolved=[]
    manifests={}
    for stage,folder in STAGES.items():
        directories=recent(p for p in (root/folder).glob(stage+"-*") if p.is_dir())
        choices=[]
        abandoned=[]
        for path in directories:
            if not (path/"manifest.json").exists():
                abandoned.append(path)
                report["incomplete"].append(relative(path))
            else:
                choices.append(path)
        completed=max((p.joinpath("manifest.json").stat().st_mtime_ns for p in choices),default=0)
        unresolved.extend(relative(p) for p in abandoned if p.stat().st_mtime_ns>completed)
        if choices:
            path=max(choices,key=lambda p:(p.joinpath("manifest.json").stat().st_mtime_ns,p.name))
            manifest=load(path/"manifest.json")
            meta=manifest["summary"]
            if meta["course_id"]!=cid:
                return stop("存在其他课程的产物，先检查目录")
            paths[stage]=path
            manifests[stage]=manifest
            report["artifacts"][stage]=dict(path=relative(path),issues=meta["issues"],
                **{k:meta[k] for k in ("segments","parts","precheck","pending","counts","scope","proof") if k in meta})
    def summary(stage):
        return manifests.get(stage,{}).get("summary",{})
    for run in recent(p for p in (root/"runs").glob("*") if p.is_dir()):
        if not (run/"plan.json").exists() or not (run/"state.sqlite3").exists():
            unresolved.append(relative(run))
            report["incomplete"].append(relative(run))
            continue
        try:
            report["runs"].append(inspect_run(root,run,cid))
        except (ValueError,OSError,sqlite3.Error,KeyError,TypeError) as exc:
            return stop(f"检查运行 {relative(run)}，暂不启动新任务。{exc}")
    full=[r for r in report["runs"] if r["kind"]=="transcribe"]
    benchmark=[r for r in report["runs"] if r["kind"]=="benchmark"]
    active=(full or benchmark or [None])[0]
    path=location(root,desk)
    notes={}
    if path.exists():
        try:
            with closing(readonly(path)) as db:
                validate(db,cid)
                notes={u:(dec(f),bool(d)) for u,f,d in db.execute("SELECT uid,final,draft FROM notes ORDER BY uid")}
        except (ValueError,sqlite3.Error) as exc:
            return stop(f"核听库使用中或不可用，请稍后重查。{exc}")
    flagged=[u for u,(f,_) in notes.items() if f and f["flag"]=="存疑"]
    drafts=[u for u,(_,d) in notes.items() if d]
    report["review"]=dict(desk=desk,submitted=sum(bool(f) for f,_ in notes.values()),
                          drafts=len(drafts),flagged=len(flagged))
    col=paths.get("collation")
    edit=paths.get("edit")
    checks=paths.get("validation")
    if unresolved:
        report["unresolved"]=unresolved
        return stop("有未完成的版本目录，请核实后续用已完成版本")
    if active:
        if len(full)>1:
            return stop("有多个全量运行，请按任务标识和配置人工选择，避免重复转写")
        if active["changed"] or active["settings_changed"]:
            return stop("转写输入或工程配置已变化，先检查版本影响")
        incomplete=active["states"].get("success",0)!=active["total"] or active["damaged"]
        if incomplete:
            job="transcribe" if full else "asr-benchmark"
            if (root/active["path"]/"pause.request").is_file():
                return next_step("paused",job,"已请求暂停，先检查写入状态，人工确认后再恢复",True,run=active["path"])
            if active["states"].get("running"):
                return next_step("check-worker",job,"先确认原任务是否仍在运行，已中断再续跑",True,run=active["path"])
            return next_step("resume",job,"复用原计划和已成功结果",run=active["path"])
    if drafts or flagged:
        return next_step("review","review","请人工完成草稿或存疑复评",True,segment=(drafts or flagged)[0])
    if col and benchmark and any(str(root/r["path"]/"plan.json") in manifests["collation"]["inputs"] for r in benchmark):
        report["artifacts"]["collation"]["sample_only"]=True
        col=None
    if col:
        if changed(manifests["collation"]["inputs"]):
            return stop("核对输入已变化，先核实词表、转写和文献版本")
        if full and str(root/full[0]["path"]/"plan.json") not in manifests["collation"]["inputs"]:
            return stop("核对版本与全量运行未关联，需人工核实")
        if summary("collation")["issues"]:
            return stop("核对目录有异常，请先核实缺稿或对齐问题")
        if not summary("collation").get("precheck"):
            return next_step("collate","collate","基于已完成的转写生成预校勘，不重跑识别")
        advice=load(col/"suggestions.json")
        pending=[uid for uid,s in advice.items() if s["reasons"] and not notes.get(uid,(None,))[0]]
        report["review"]["machine_pending"]=len(pending)
        if set(notes)-advice.keys():
            return stop("核听片段与当前时间轴不一致，先复核映射")
        if edit and (Path(summary("edit")["collation"])!=col or summary("edit").get("scope")):
            return next_step("edit","edit","请从当前核对版本生成全书底稿")
        if not edit and pending:
            return next_step("review","review","等待人工裁定，禁止自动提交",True,segment=pending[0])
        if not edit:
            return next_step("edit","edit","按当前核听结果逐讲整理")
    if edit:
        meta=summary("edit")
        if meta.get("desk") and meta["desk"]!=desk:
            return stop("底稿使用其他核听库，请指定相同的 --desk")
        if (changed(manifests["edit"]["inputs"]) or (path.exists() and not meta.get("desk"))
                or ((root/"configs/revisions.json").exists() and not any(
                Path(k).name=="revisions.json" for k in manifests["edit"]["inputs"]))):
            return next_step("edit","edit","核听或整理依据有变动，保留旧版本并重新整理")
        if meta["issues"]:
            return stop("底稿有未解决的结构或映射异常")
        if not checks or Path(summary("validation")["manuscript"])!=edit or changed(manifests["validation"]["inputs"]):
            return next_step("validate","edit","请校验当前底稿")
        counts=summary("validation")["counts"]
        if counts or meta.get("pending"):
            queue=load(edit/"queue.json")
            return next_step("resolve","edit","校验仍有检查项，需人工复核，保留旧修订",True,
                             segment=next(iter(queue),None))
    if "publish" in paths and (not edit or Path(summary("publish")["manuscript"])==edit):
        meta=summary("publish")
        if meta["issues"] or changed(manifests["publish"]["inputs"]):
            return stop("出版输入变化或部分预设失败，请查清单")
        for product in meta["products"].values():
            item=paths["publish"]/product["file"]
            if not item.is_file() or sha(item)!=product["sha256"]:
                return stop("读本缺失或已变动，请从同一底稿重新构建")
        return next_step("proof" if meta["proof"] else "complete","publish",
                         "内部校样保留未决项" if meta["proof"] else "本次读本已生成，检查交付清单",meta["proof"])
    if edit:
        return next_step("publish","publish","全书校验无待办，检查署名和版式配置")
    if full:
        return next_step("collate","collate","全量识别已完成，基于已有运行交叉核对",run=full[0]["path"])
    if benchmark:
        return next_step("evaluate","asr-benchmark","样本已完成，先评测并决定是否全量转写",True,run=benchmark[0]["path"])
    if notes or checks:
        return stop("仅有部分阶段的资料，先定位原核对目录")
    if "audio" not in paths:
        return next_step("inventory","project-init","检查工程与录音后清点")
    for stage in ("audio","references","glossary"):
        if stage in paths and (summary(stage)["issues"] or changed(manifests[stage]["inputs"])):
            return stop(f"{stage} 存在异常或输入变化，请核实")
    if "references" not in paths and any((root/"sources/references").rglob("*.*")):
        return next_step("references","reference-index","建立本课文献索引")
    if "glossary" not in paths:
        return next_step("glossary","reference-index","生成模型提示词，允许空词表")
    return next_step("benchmark","asr-benchmark","校验本地模型后先做抽样，已有外部结果可直接核对")
