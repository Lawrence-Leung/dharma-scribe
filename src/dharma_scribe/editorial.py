"""Prepare versioned lessons. Human decisions are read-only inputs."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from .artifacts import Run, load, write
from .asr.models import digest
from .evidence import Search, table, describe, polish
from .review.store import location, readonly, validate, dec


def register(sub):
    from .validation import check
    for name, action, handler in [("edit","prepare",prepare),("validate","manuscript",check)]:
        cmd = sub.add_parser(name).add_subparsers(required=True).add_parser(action)
        cmd.add_argument("course",type=Path)
        cmd.set_defaults(handler=handler)
        if name=="edit":
            cmd.add_argument("--collation",type=Path,required=True)
            cmd.add_argument("--desk")
            cmd.add_argument("--lesson",action="append",dest="lessons")
            cmd.add_argument("--revisions",type=Path)
        else:
            cmd.add_argument("manuscript",type=Path)


def notes(out,desk):
    if not desk:
        return {}
    path = out.record(location(out.root,desk))
    with closing(readonly(path)) as db:
        validate(db,out.cfg["course_id"])
        return {k:dec(f) for k,f in db.execute("SELECT uid,final FROM notes WHERE final IS NOT NULL")}


def pairs(refs,lesson):
    result = []
    for key in refs.get("lessons",{}).get(lesson,[]):
        unit = refs["units"].get(key,{})
        sec = refs["sections"].get(unit.get("section"),{})
        result.append(dict(id=key,path=sec.get("path") or sec.get("title"),unit=unit))
    return result


def basis(s,final):
    p = s["source"]
    return digest([p["id"],p["audio"],p["start"],p["end"],p.get("wav_sha256"),
                   p.get("original_sha256"),final or s["original"]])


def resolve(s,final,revision,rules):
    kind = final["kind"] if final else ""
    current = basis(s,final)
    pending = list(s["reasons"]) if not final else []
    text = s["proposed"]
    layer = "机器建议"
    changes = list(s["changes"])
    if final:
        layer = "核听"
        changes = []
        text = final["text"]
        if final["flag"]=="存疑":
            pending.append("核听存疑")
        elif kind=="藏语念诵":
            text = rules["chant"]
        elif kind=="静默":
            text = rules["pause"]
        elif kind in ("其他非正文","非语音环境声"):
            text = ""
        elif kind=="汉藏混合":
            text = rules["chant"]+text
        elif kind!="普通话颂词、教证" and not set(s["reasons"])-{"口语","其他字词","同音候选"}:
            text,changes = polish(text,rules)
    if revision:
        if revision["basis"]!=current:
            pending.append("修订依据已变化")
        elif not revision["reason"].strip() or revision["status"] not in ("approved","archive"):
            raise ValueError("修订缺少依据或状态无效")
        elif "核听存疑" not in pending:
            if revision["status"]=="approved":
                pending = []
                layer = "人工修订"
            else:
                layer = "历史阅读稿"
            text = revision["text"]
            changes = [revision["reason"]]
            if kind=="藏语念诵":
                text = rules["chant"]
            elif kind=="汉藏混合":
                text = rules["chant"]+text
    return dict(basis=current,final=final,kind=kind,layer=layer,text=text,
                changes=changes,pending=pending,revision=revision)


def paragraphs(rows,rules,search,lesson):
    blocks = []
    boundary = True
    previous_chant = False
    for uid,row in rows.items():
        p = row["source"]
        archive = row["layer"]=="历史阅读稿"
        marker = row["kind"] in ("静默","藏语念诵","非语音环境声","其他非正文")
        text = row["text"]
        if (previous_chant and blocks and blocks[-1]["audio"]==p["audio"]
                and row["kind"] in ("藏语念诵","汉藏混合") and text.startswith(rules["chant"])):
            text = text.removeprefix(rules["chant"])
            if not text:
                blocks[-1]["ids"].append(uid)
        previous_chant = row["kind"]=="藏语念诵" and text in ("",rules["chant"])
        for i,line in enumerate(text.split("\n")):
            if i:
                boundary = True
            if not line:
                continue
            if not boundary and blocks[-1]["audio"]==p["audio"] and (
                    archive and blocks[-1]["archive"] or
                    not archive and not marker and not blocks[-1]["archive"] and
                    not row["pending"] and len(blocks[-1]["text"])+len(line)<=rules["join"]):
                b = blocks[-1]
                b["text"] += line
                b["ids"].append(uid)
            else:
                blocks.append(dict(audio=p["audio"],track=row["track"],text=line,ids=[uid],archive=archive))
            boundary = False
        if not archive and (marker or row["pending"] or not row["text"]):
            boundary = True
    for n,b in enumerate(blocks,1):
        b.update(number=n,hits=search.find(lesson,[b["text"]]))
    return blocks


def render(chapter,rules):
    lines = ["# "+chapter["title"]]
    if chapter["pairs"]:
        lines.append("## 本讲科判与颂词")
    for pair in chapter["pairs"]:
        unit = pair["unit"]
        if pair["path"]:
            lines.append(pair["path"].replace(" → ","  \n"))
        text = unit.get("text","")
        if rules.get("verse_lines"):
            import re
            text = re.sub(r"([，。！？])(?=[^\s])",r"\1  \n",text)
        lines.extend(["### "+pair["id"],text])
    previous = None
    for b in chapter["blocks"]:
        if b["audio"]!=previous:
            lines.append("## "+rules["headings"].get(b["track"],b["track"] or b["audio"]))
            previous = b["audio"]
        lines.append(b["text"])
    if chapter.get("annotations"):
        lines.extend(["## 编注",*chapter["annotations"]])
    return "\n\n".join(lines)+"\n"


def compare(path,rows,blocks):
    numbers = defaultdict(list)
    for b in blocks:
        for uid in b["ids"]:
            numbers[uid].append(str(b["number"]))
    table(path,["片段","音轨","起毫秒","止毫秒","原稿","建议","核听","阅读稿","采用层","处理","未决","段号","候选出处","修订基准"],
          ([uid,r["source"]["audio"],r["source"]["start"]/16,r["source"]["end"]/16,
            r["original"],r["proposed"],(r["final"] or {}).get("text",""),r["text"],
            r["layer"],"、".join(r["changes"]),"、".join(r["pending"]),"、".join(numbers[uid]),
            describe(r["hits"]),r["basis"]] for uid,r in rows.items()))


def prepare(course,collation,desk=None,revisions=None,lessons=None):
    if desk is None:
        from .presets import resolve as preset
        configured=preset(course,"review")["effective"]["desk"]
        if location(course.resolve(),configured).exists():
            desk=configured
    out = Run(course,"edit")
    meta = load(out.record(collation/"manifest.json"))["summary"]
    if meta["course_id"]!=out.cfg["course_id"] or not meta.get("precheck"):
        raise ValueError("请先在同课程执行 collate --precheck")
    materials = load(out.record(collation/"materials.json"))
    suggestions = load(out.record(collation/"suggestions.json"))
    if len(suggestions)!=meta["parts"]:
        raise ValueError("预校勘片段数不符")
    refs,rules = materials["refs"],materials["rules"]
    search = Search(refs,materials["books"],materials["terms"])
    finals = notes(out,desk)
    local = out.root/"configs/revisions.json"
    revisions = revisions or (local if local.exists() else None)
    edits = load(out.record(revisions)) if revisions else {}
    for uid in (edits.keys()|finals.keys())-suggestions.keys():
        out.issue("unknown_decision",id=uid)
    plan = {x["id"]:x for x in out.cfg["lessons"]}
    if not plan:
        plan = {s["lesson"]:{} for s in suggestions.values()}
    if len(plan)!=len(out.cfg["lessons"]) and out.cfg["lessons"]:
        raise ValueError("课程讲次重复")
    for lid in {s["lesson"] for s in suggestions.values()}-plan.keys():
        out.issue("unknown_lesson",lesson=lid)
    if lessons and set(lessons)-plan.keys():
        raise ValueError("未知讲次")
    chapters,queue = [],{}
    overview = ["# "+out.cfg["title"]+" · 逐讲整理","",
                "阅读稿与逐段对照分开保存。待裁定数仅统计尚未解决的机器提示和核听存疑。","",
                "| 讲次 | 科颂组 | 片段 | 核听提交 | 待裁定 | 修订记录 |",
                "|---|---:|---:|---:|---:|---|"]
    for n,(lesson,info) in enumerate(plan.items(),1):
        if lessons and lesson not in lessons:
            continue
        tracks = info.get("tracks",out.cfg["tracks"])
        def order(item):
            s = item[1]
            t = s["track"]
            return (tracks.index(t) if t in tracks else len(tracks),s["source"]["audio"],s["source"]["start"])
        rows = {}
        for uid,s in sorted(suggestions.items(),key=order):
            if s["lesson"]!=lesson:
                continue
            result = resolve(s,finals.get(uid),edits.get(uid),rules)
            rows[uid] = s | result
            if result["pending"]:
                queue[uid] = result["pending"]
        if not rows:
            out.issue("empty_lesson",lesson=lesson)
        blocks = paragraphs(rows,rules,search,lesson)
        chapter = dict(lesson=lesson,title=info.get("title") or f"第{lesson}讲",
                       pairs=pairs(refs,lesson),rows=rows,blocks=blocks,
                       annotations=info.get("annotations",[]))
        key = f"lesson-{n:02}"
        write(out.path/(key+".json"),chapter)
        (out.path/(key+".md")).write_text(render(chapter,rules),encoding="utf8")
        compare(out.path/(key+".csv"),rows,blocks)
        reviewed = sum(bool(row["final"]) for row in rows.values())
        count = sum(bool(row["pending"]) for row in rows.values())
        overview.append(f'| [{chapter["title"]}]({key}.md) | {len(chapter["pairs"])} | {len(rows)} | {reviewed} | {count} | [逐段对照]({key}.csv) |')
        chapters.append(dict(key=key,lesson=lesson,checksum=digest(chapter)))
    (out.path/"index.md").write_text("\n".join(overview)+"\n",encoding="utf8")
    write(out.path/"queue.json",queue)
    table(out.path/"queue.csv",["片段","音轨","起毫秒","止毫秒","待裁定","建议","候选出处"],
          ([uid,s["source"]["audio"],s["source"]["start"]/16,s["source"]["end"]/16,
            "、".join(queue[uid]),s["proposed"],describe(s["hits"])]
           for uid,s in suggestions.items() if uid in queue))
    write(out.path/"book.json",dict(chapters=chapters,lessons=lessons,collation=str(collation.resolve()),
                                   rules=rules,desk=desk))
    return out.finish(lessons=len(chapters),pending=len(queue),desk=desk,scope=lessons,
                      collation=str(collation.resolve()),chapters=chapters)
