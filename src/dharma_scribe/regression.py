"""Read-only comparison of two completed collation directories."""
from collections import Counter
from pathlib import Path

from .artifacts import load
from .project import read_config


def register(sub):
    p=sub.add_parser("compare",help="核对同课程两版交叉校勘的覆盖、误差和核听差异")
    p.add_argument("course",type=Path)
    p.add_argument("--before",required=True,type=Path)
    p.add_argument("--after",required=True,type=Path)
    p.set_defaults(handler=compare)


def snapshot(path,cid):
    m=load(path/"manifest.json")["summary"]
    if m["course_id"]!=cid or m["issues"]:
        raise ValueError("课程不符或核对版本尚有异常")
    report=load(path/"report.json")
    aligned=load(path/"aligned.json")
    refs=load(path/"references.json")
    queue=load(path/"review.json")
    expected=set(m["profiles"])
    if (len(aligned)!=m["windows"] or len(refs)!=m["references"] or
            len(queue)!=m["queue"] or set(report["profiles"])!=expected):
        raise ValueError("汇总与明细不符")
    windows={}
    parts={}
    coverage=Counter()
    for row in aligned:
        key=tuple(row["ids"])
        if not key or key in windows or list(key)!=[p["id"] for p in row["parts"]]:
            raise ValueError("核对窗口标识异常")
        windows[key]=row["drafts"]
        for p in row["parts"]:
            uid=p["id"]
            if uid in parts:
                raise ValueError("发现重复片段")
            parts[uid]=tuple(p[k] for k in ("audio","start","end","wav_sha256"))
        for name in row["drafts"]:
            coverage[name]+=len(key)
    if len(parts)!=m["parts"] or not refs.keys()<=parts.keys():
        raise ValueError("片段覆盖异常")
    seconds=sum(e["end_ms"]-e["start_ms"] for e in queue)/1000
    examples=Counter((r["profile"],r["category"]) for r in load(path/"examples.json"))
    stats=dict(segments=len(parts),windows=len(windows),coverage={k:coverage[k] for k in sorted(expected)},
               metrics=report["metrics"],examples={k:{tag:examples[k,tag] for tag in ("专名","引文")}
               for k in sorted(expected)},review=dict(windows=len(queue),seconds=round(seconds,3),
               priority=report["queued"],focus=report["focus"],pending=m.get("pending")))
    return parts,windows,refs,report,stats


def compare(course,before,after):
    cid=read_config(course)["course_id"]
    a,wa,ra,ma,left=snapshot(before,cid)
    b,wb,rb,mb,right=snapshot(after,cid)
    if a!=b or wa.keys()!=wb.keys():
        raise ValueError("音频、时间轴或窗口不一致，不能直接比较")
    if ra!=rb or ma["profiles"]!=mb["profiles"] or ma["sampling"]!=mb["sampling"]:
        raise ValueError("人工参考、模型配置或抽查设置不一致")
    differences=[]
    for key in sorted(wa):
        for name in ma["profiles"]:
            x,y=wa[key].get(name),wb[key].get(name)
            if x is None or y is None:
                raise ValueError("发现缺稿，不能比较")
            if x["text"]!=y["text"]:
                differences.append(dict(ids=list(key),profile=name,normalized_changed=x["normalized"]!=y["normalized"]))
    for scope in ma["metrics"].keys()|mb["metrics"].keys():
        for name in ma["profiles"]:
            x=ma["metrics"].get(scope,{}).get(name)
            y=mb["metrics"].get(scope,{}).get(name)
            if not x or not y or (x["N"],x["segments"])!=(y["N"],y["segments"]):
                raise ValueError("评测分母不一致")
    return dict(before=left,after=right,changed=len(differences),differences=differences,issues=0)
