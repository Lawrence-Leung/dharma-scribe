"""Versioned local publishing. Only the whitelisted reading model reaches renderers."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from ..artifacts import Run, load, write, sha
from ..asr.models import digest
from ..evidence import table
from .reading import compose

# Width and height in mm, margins from the binding outwards, type in points.
SIZES = {
    "pdf-b5-print": (176,250,26,22,24,24,12.5,22),
    "pdf-a5-print": (148,210,23,19,21,22,12,21),
    "pdf-small": (103.72,138.29,6,6,12,11,12,19.5),
    "pdf-a6-meditation": (105,148,13,10,15,14,11.6,19.7)
}
PROFILES = [*SIZES,"epub-reflowable","epub-meditation"]


def register(sub):
    cmd=sub.add_parser("publish",help="由逐讲底稿生成内部读本和校验记录")
    cmd.add_argument("course",type=Path)
    for opt in ("manuscript","validation","config"):
        cmd.add_argument("--"+opt,type=Path,required=opt!="config")
    cmd.add_argument("--profile",choices=PROFILES+["all"],required=True)
    cmd.add_argument("--proof",action="store_true",help="内容有待复核时仅生成带内部试读标志的校样")
    cmd.set_defaults(handler=publish)


def source(out,manuscript,validation,proof):
    meta=load(out.record(manuscript/"manifest.json"))
    checked=load(out.record(validation/"manifest.json"))
    data=meta["summary"]
    summary=checked["summary"]
    if any(x["course_id"]!=out.cfg["course_id"] for x in (data,summary)):
        raise ValueError("跨课程出版")
    if Path(summary["manuscript"])!=manuscript.resolve():
        raise ValueError("校验与底稿版本不符")
    if data["scope"] or data["issues"]:
        raise ValueError("请先准备完整、无结构异常的全书底稿")
    for inputs in [meta["inputs"],checked["inputs"]]:
        for name,value in inputs.items():
            if sha(Path(name))!=value:
                raise ValueError("输入已变，请重新整理和校验 "+Path(name).name)
    issues=load(out.record(validation/"issues.json"))
    if len(issues)!=summary["issues"] or any(item["kind"] not in
            ("pending","quote_unverified","address_context","term_variant","term_in_reading") for item in issues):
        raise ValueError("请先处理来源、正文或结构校验异常")
    if (issues or data["pending"]) and not proof:
        raise ValueError("仍有未决项，只可使用 --proof 导出内部校样")
    book=load(out.record(manuscript/"book.json"))
    if not book["chapters"] or book["chapters"]!=data["chapters"]:
        raise ValueError("无有效讲次或顺序不符")
    chapters=[]
    for n,item in enumerate(book["chapters"],1):
        if item["key"]!=f"lesson-{n:02}":
            raise ValueError("讲次序号异常")
        ch=load(out.record(manuscript/(item["key"]+".json")))
        if digest(ch)!=item["checksum"] or item["lesson"]!=ch["lesson"]:
            raise ValueError("讲次摘要不符")
        chapters.append(ch)
    return chapters,summary["counts"]


def settings(profile,cfg):
    vals=dict(heading=1.42,subheading=1.12,verse=1.08,pause=1.45,breaks="，。！？；",
              binding="single" if profile=="pdf-small" else "duplex")
    if profile in SIZES:
        vals.update(zip(("width","height","inner","outer","top","bottom","size","leading"),SIZES[profile]))
    changes=cfg.get("profiles",{}).get(profile,{})
    if changes.keys()-vals.keys():
        raise ValueError("未知排版参数")
    vals.update(changes)
    if vals["binding"] not in ("duplex","single") or any(
            not isinstance(v,(float,int)) or not 0<v<1000 for k,v in vals.items() if k not in ("breaks","binding")):
        raise ValueError("排版参数无效")
    return vals


def publish(course,manuscript,validation,profile,config=None,proof=False):
    out=Run(course,"publish")
    config=config or out.root/"configs/publishing.json"
    cfg=load(out.record(config))
    if not all(cfg.get(k) for k in ("title","author","notice","edition")):
        raise ValueError("出版配置需含书名、署名、内部说明和版次")
    chapters,warnings=source(out,manuscript,validation,proof)
    outputs={}
    choices=PROFILES if profile=="all" else [profile]
    med=cfg.get("meditation_track","meditation")
    has_med=any(b["track"]==med for ch in chapters for b in ch["blocks"])
    for key in choices:
        only=key.endswith("meditation")
        if only and not has_med:
            if profile=="all":
                continue
            raise ValueError("课程没有指定禅修轨")
        options=settings(key,cfg)
        model=compose(chapters,cfg,only,proof,options)
        folder=out.path/key
        folder.mkdir()
        ext=key.split("-")[0]
        filename=cfg.get("filenames",{}).get(key,key)
        if not re.fullmatch(r"[\w·（）-]+",filename):
            raise ValueError("文件名仅可包含文字、数字、间隔号、括号及连接符")
        target=folder/(filename+"."+ext)
        try:
            with TemporaryDirectory(dir=folder) as staging:
                draft=Path(staging)/target.name
                if ext=="pdf":
                    from .paper import build
                    result=build(draft,model,options,cfg.get("fonts",{}),config.resolve().parent,out)
                else:
                    from .digital import build
                    result=build(draft,model,options)
                draft.rename(target)
        except (ValueError,ImportError,OSError,RuntimeError) as exc:
            out.issue("build",profile=key,reason=str(exc))
            continue
        write(folder/"checks.json",result)
        outputs[key]=dict(file=str(target.relative_to(out.path)),sha256=sha(target),bytes=target.stat().st_size,
                          options=options,reading_hash=digest(model),blocks=len(model["trace"]),
                          **result["summary"])
        write(folder/"sources.json",model["trace"])
    table(out.path/"feedback.csv",["预设","设备或纸张","软件与版本","字号或装订","位置","检查内容","状态","实测记录"],
          ([key,"墨水屏" if key.startswith("epub") else "手机" if key=="pdf-small" else "原尺寸双面纸样",
            "","","讲首、深层科判、颂词、禅修","重排、导航、字体" if key.startswith("epub") else "内侧空间、字重、翻页","待测",""]
           for key in outputs))
    write(out.path/"settings.json",cfg)
    return out.finish(profile=profile,proof=proof,edition=cfg["edition"],warnings=warnings,
                      manuscript=str(manuscript.resolve()),products=outputs)
