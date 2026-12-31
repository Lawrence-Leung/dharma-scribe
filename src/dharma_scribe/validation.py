"""Validate the editable data, rendered lesson and external inputs independently."""
from collections import Counter
from pathlib import Path
import re

from .artifacts import Run, load, sha, write
from .asr.models import digest
from .asr.planning import wave_data
from .editorial import pairs, render
from .evaluation import normalize
from .evidence import Search, describe, table


def check(course,manuscript):
    out = Run(course,"validation")
    manifest = load(out.record(manuscript/"manifest.json"))
    meta = manifest["summary"]
    if meta["course_id"]!=out.cfg["course_id"]:
        raise ValueError("底稿课程不符")
    for name,checksum in manifest["inputs"].items():
        path = Path(name)
        if not path.is_file() or sha(path)!=checksum:
            out.issue("stale_input",file=name)
    book = load(out.record(manuscript/"book.json"))
    folder = Path(meta["collation"])
    materials = load(out.record(folder/"materials.json"))
    suggestions = load(out.record(folder/"suggestions.json"))
    previous = load(out.record(folder/"manifest.json"))
    for name,checksum in previous["inputs"].items():
        path = Path(name)
        if not path.is_file() or sha(path)!=checksum:
            out.issue("stale_collation",file=name)
    refs = materials["refs"]
    search = Search(refs,materials["books"],materials["terms"])
    plan = {r["id"]:r for r in out.cfg["lessons"]} or {s["lesson"]:{} for s in suggestions.values()}
    scope = meta["scope"]
    expected = [k for k in plan if not scope or k in scope]
    actual = [c["lesson"] for c in book["chapters"]]
    if expected!=actual or book["chapters"]!=meta["chapters"]:
        out.issue("lesson_order",expected=expected,actual=actual)
    if not scope:
        linked = {k for lesson in plan for k in refs.get("lessons",{}).get(lesson,[])}
        for key in refs.get("units",{}).keys()-linked:
            out.issue("unassigned_unit",unit=key)
        for lid in {s["lesson"] for s in suggestions.values()}-plan.keys():
            out.issue("unknown_lesson",lesson=lid)
    pending = {}
    questions = {}
    traces = []
    for i,lid in enumerate(plan,1):
        if lid not in expected:
            continue
        key = f"lesson-{i:02}"
        source = manuscript/(key+".json")
        if not source.is_file():
            out.issue("missing_lesson",lesson=lid)
            continue
        ch = load(out.record(source))
        if ch["lesson"]!=lid or not any(e["key"]==key and e["checksum"]==digest(ch) for e in meta["chapters"]):
            out.issue("chapter_changed",lesson=lid)
        md = manuscript/(key+".md")
        if not md.is_file() or out.record(md).read_text("utf8")!=render(ch,materials["rules"]):
            out.issue("reading_changed",lesson=lid)
        if ch["pairs"]!=pairs(refs,lid):
            out.issue("verse_or_outline",lesson=lid)
        for pair in ch["pairs"]:
            u = pair["unit"]
            if not u.get("text") or u.get("paragraph") not in refs["paragraphs"]:
                out.issue("verse_source",lesson=lid,unit=pair["id"])
            if u.get("paragraph") in refs["paragraphs"] and normalize(u["text"])!=normalize(refs["paragraphs"][u["paragraph"]]["text"]):
                out.issue("verse_variant",lesson=lid,unit=pair["id"])
            if u.get("section") and not pair["path"]:
                out.issue("outline",lesson=lid,unit=pair["id"])
        rows = ch["rows"]
        wanted = {k:s for k,s in suggestions.items() if s["lesson"]==lid}
        if not rows or wanted.keys()!=rows.keys():
            out.issue("segment_coverage",lesson=lid)
        tracks = plan[lid].get("tracks",out.cfg["tracks"])
        for track in set(tracks)-{r["track"] for r in rows.values()}:
            out.issue("missing_track",lesson=lid,track=track)
        def sequence(uid):
            s = wanted[uid]
            t = s["track"]
            return (tracks.index(t) if t in tracks else len(tracks),s["source"]["audio"],s["source"]["start"])
        if list(rows)!=sorted(wanted,key=sequence):
            out.issue("segment_order",lesson=lid)
        order = {}
        for n,(uid,r) in enumerate(rows.items()):
            order[uid] = n
            p = r["source"]
            if p!=wanted.get(uid,{}).get("source") or p["id"]!=uid:
                out.issue("source_mismatch",lesson=lid,id=uid)
            try:
                wave_data(p)
            except (OSError,KeyError,TypeError,RuntimeError,ValueError) as exc:
                out.issue("audio_source",lesson=lid,id=uid,error=str(exc))
            if r["pending"]:
                pending[uid]=r["pending"]
                out.issue("pending",lesson=lid,id=uid,reasons=r["pending"])
            for alias,target in r["variants"].items():
                if alias in r["text"] and alias not in materials["rules"]["addresses"]:
                    out.issue("term_variant",lesson=lid,id=uid,word=alias,target=target)
        if not ch["blocks"] and any(r["text"].strip() for r in rows.values()):
            out.issue("empty_reading",lesson=lid)
        last = -1
        for number,b in enumerate(ch["blocks"],1):
            ids = b["ids"]
            if not ids or any(uid not in rows or rows[uid]["source"]["audio"]!=b["audio"] for uid in ids):
                out.issue("block_source",lesson=lid,block=number)
                continue
            ranks = [order[u] for u in ids]
            if number!=b["number"] or ranks!=sorted(ranks) or ranks[0]<last:
                out.issue("block_order",lesson=lid,block=number)
            last = ranks[-1]
            hits = search.find(lid,[b["text"]])
            if hits!=b["hits"]:
                out.issue("evidence_changed",lesson=lid,block=number)
            for addr,target in materials["rules"]["addresses"].items():
                if addr in b["text"]:
                    for uid in ids:
                        questions.setdefault(uid,[]).append(dict(kind="称谓需结合语境",block=number,text=b["text"]))
                    out.issue("address_context",lesson=lid,block=number,word=addr,target=target)
            for hit in hits:
                if hit["kind"]=="确认词表" and hit["match"]!=hit["excerpt"]:
                    out.issue("term_in_reading",lesson=lid,block=number,word=hit["match"])
            quotes = re.findall(r"“([^”]+)”|「([^」]+)」",b["text"])
            passages = [a or c for a,c in quotes]
            if b["text"].startswith("> ") and not passages:
                passages = [b["text"][2:]]
            for passage in passages:
                if not any(h["kind"]!="确认词表" and normalize(passage) in h["match"]
                           for h in search.find(lid,[passage])):
                    for uid in ids:
                        questions.setdefault(uid,[]).append(dict(kind="引语未找到连续同文",block=number,text=passage))
                    out.issue("quote_unverified",lesson=lid,block=number,ids=ids,text=passage)
            for uid in ids:
                p = rows[uid]["source"]
                traces.append([lid,number,uid,p["audio"],p["start"]/16,p["end"]/16,
                               p.get("file") or p.get("source"),b["text"],describe(hits)])
    if pending!=load(out.record(manuscript/"queue.json")):
        out.issue("queue_changed")
    table(out.path/"trace.csv",["讲次","段号","片段","音轨","起毫秒","止毫秒","回听路径","阅读段落","候选出处"],traces)
    table(out.path/"checks.csv",["讲次","类型","片段","段号","详情"],
          ([x.get("lesson",""),x["kind"],x.get("id",""),x.get("block",""),str(x)] for x in out.issues))
    write(out.path/"questions.json",questions)
    table(out.path/"quotations.csv",["讲次","段号","可能涉及的片段","未找到连续同文的引语"],
          ([x["lesson"],x["block"],"、".join(x["ids"]),x["text"]] for x in out.issues if x["kind"]=="quote_unverified"))
    return out.finish(manuscript=str(manuscript.resolve()),lessons=len(expected),pending=len(pending),links=len(traces),
                      counts=Counter(x["kind"] for x in out.issues))
