"""Cross-check drafts, retain all evidence and prepare a replayable review queue."""
from collections import Counter
import csv
from itertools import combinations
import math
from pathlib import Path

from .alignment import align, from_run
from .artifacts import Run, load, write
from .asr.models import digest
from .evaluation import Rules, normalize, references as gold_references, score


def register(sub):
    cmd = sub.add_parser("collate",help="多稿交叉核对、人工参考评测及核听队列")
    cmd.add_argument("course",type=Path)
    src=cmd.add_mutually_exclusive_group(required=True)
    src.add_argument("--run",type=Path)
    src.add_argument("--input",dest="bundle",type=Path)
    cmd.add_argument("--reference",type=Path)
    cmd.add_argument("--rules",type=Path)
    for name in ("references","glossary","books","editorial"):
        cmd.add_argument("--"+name,type=Path)
    cmd.add_argument("--precheck",action="store_true",help="检索出处并生成预校勘建议")
    cmd.add_argument("--seed",type=int,default=2026)
    cmd.add_argument("--audit-rate",type=float,default=0.125)
    cmd.add_argument("--tolerance-ms",type=int,default=100)
    cmd.set_defaults(handler=collate)


def classify(group, families, rules):
    drafts = group["drafts"]
    labels = set(group["alignment"])
    comparisons = []
    for a,b in combinations(drafts,2):
        result = rules.compare(drafts[a]["text"],drafts[b]["text"])
        labels.update(result["labels"])
        comparisons.append(dict(profiles=[a,b],same_family=families[a]==families[b],**result))
    unique = {d["normalized"] for d in drafts.values()}
    suspects = {word:expected for word,expected in rules.aliases.items()
                if any(word in text for text in unique)}
    if suspects:
        labels.add("专名疑写")
    represented = {families[p] for p in drafts}
    if len(represented)<2:
        labels.add("独立模型不足")
    same = len(unique)==1 and len(drafts)==len(families) and len(represented)>=2
    if not any(unique):
        labels.add("全空待辨")
    if labels & {"否定词","数字","专名","专名疑写","引文","缺稿","时间错位","区间缺口"}:
        priority = "P0"
    elif labels & {"跨段重复","时间重叠","切分不同","单稿空白","疑似漏句","独立模型不足","全空待辨"}:
        priority = "P1"
    elif not same:
        priority = "P2"
    else:
        priority = "P3"
    group.update(labels=sorted(labels),priority=priority,agreement=same,comparisons=comparisons,
                 families=sorted(represented),suspects=suspects)


def queue(groups,seed,rate):
    pool = [g for g in groups if g["priority"]=="P3"]
    pool.sort(key=lambda g:digest([seed,g["audio"],g["ids"]]))
    for group in pool[:math.ceil(len(pool)*rate)]:
        group["labels"].append("一致段抽查")
    ordered = sorted(groups,key=lambda g:(g["priority"],g["audio"],g["start"]))
    for g in ordered:
        if g["priority"]=="P3" and "一致段抽查" not in g["labels"]:
            continue
        item = {k:g[k] for k in ("ids","audio","start_ms","end_ms","priority","labels","agreement")}
        item["locations"] = [{k:p[k] for k in ("id","file","wav_sha256","source","start","end",
                             "clip_start","clip_end","original_sha256") if k in p} for p in g["parts"]]
        yield item


def safe(v):
    return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v


def csv_queue(path, entries):
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["级别","轨道","起点毫秒","终点毫秒","片段","理由","回听文件或原音","人工记录"])
        for e in entries:
            paths = [p.get("file") or p.get("source") or "" for p in e["locations"]]
            writer.writerow([e["priority"],safe(e["audio"]),e["start_ms"],e["end_ms"],
                             safe(" | ".join(e["ids"])),"、".join(e["labels"]),safe(" | ".join(paths)),
                             safe(e.get("reference_status",""))])


def collate(course,run=None,bundle=None,reference=None,rules=None,seed=2026,audit_rate=0.125,tolerance_ms=100,
            references=None,glossary=None,books=None,editorial=None,precheck=False):
    if not 0<=audit_rate<=1 or not 0<=tolerance_ms<=1000:
        raise ValueError("抽查比例应在 0 至 1 之间，时间容差为 0 至 1000 毫秒")
    out=Run(course,"collation")
    data=from_run(run,out) if run else load(out.record(bundle))
    if data["course_id"]!=out.cfg["course_id"]:
        raise ValueError("输入包课程标识不匹配")
    families={name:s["family"] for name,s in data["streams"].items()}
    policy=Rules(load(out.record(rules)) if rules else {})
    ref_rows=load(out.record(reference)) if reference else []
    refs=gold_references(ref_rows,{r["id"] for r in data["parts"]})
    groups=list(align(data,normalize,out.issue,tolerance_ms*16))
    consensus=[]
    for group in groups:
        classify(group,families,policy)
        gold=[refs.get(k) for k in group["ids"]]
        if group["agreement"] and all(r and r.get("score",True) and normalize(r["text"]) for r in gold):
            reftext="".join(r["text"] for r in gold)
            hyp=next(iter(group["drafts"].values()))["text"]
            if normalize(reftext)!=normalize(hyp):
                consensus.append(dict(ids=group["ids"],audio=group["audio"],start_ms=group["start_ms"],
                                      reference=reftext,hypothesis=hyp,detail=policy.compare(reftext,hyp)))
    entries=list(queue(groups,seed,audit_rate))
    for entry in entries:
        records = [refs[k] for k in entry["ids"] if k in refs]
        entry["reference_status"] = "、".join(sorted({r.get("kind","已核听") for r in records}))
    focus=[e for e in entries if e["priority"]!="P2" and not all(k in refs for k in e["ids"])]
    excluded=[]
    for group in groups:
        for uid in group["ids"]:
            ref = refs.get(uid)
            if ref and (not ref.get("score",True) or not normalize(ref["text"])):
                excluded.append(dict(id=uid,kind=ref.get("kind","不计分"),window=group["ids"],
                    nonempty=[p for p,d in group["drafts"].items() if d["normalized"]]))
    report,scores,examples=score(groups,refs,policy,families)
    report.update(profiles=families,agreement_differences=len(consensus),
                  labels=Counter(l for g in groups for l in g["labels"]),
                  priority=Counter(g["priority"] for g in groups),
                  queued=Counter(g["priority"] for g in entries),
                  missing_references=len(data["parts"])-len(refs),focus=len(focus),
                  example_counts=Counter(e["category"] for e in examples),
                  sampling=dict(seed=seed,audit_rate=audit_rate,tolerance_ms=tolerance_ms))
    for key,obj in (("report",report),("aligned",groups),("review",entries),("scores",scores),
                    ("examples",examples),("references",refs),("excluded",excluded),
                    ("agreement-differences",consensus)):
        write(out.path/(key+".json"),obj)
    csv_queue(out.path/"review.csv",entries)
    csv_queue(out.path/"focus.csv",focus)
    with (out.path/"metrics.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["范围","配置","片段数","窗口数","替换","删除","插入","参考字数","CER"])
        for scope,values in report["metrics"].items():
            for profile,s in values.items():
                writer.writerow([safe(scope),safe(profile),s["segments"],s["windows"],s["S"],s["D"],s["I"],s["N"],s["cer"]])
    extra={}
    if precheck or any((references,glossary,books,editorial)):
        from .evidence import suggest
        extra=suggest(out,groups,references,glossary,books,editorial)
    return out.finish(**extra,parts=len(data["parts"]),windows=len(groups),references=len(refs),
                      profiles=families,queue=len(entries),sampled=report["queued"]["P3"],
                      seed=seed,audit_rate=audit_rate,tolerance_ms=tolerance_ms)
