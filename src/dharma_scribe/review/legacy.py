"""Read closed snapshots only. Import each distinct snapshot once, retaining source evidence."""
from contextlib import closing
from datetime import datetime

from .store import connect, readonly, stats, enc, dec, state, put, now
from ..artifacts import read_rows, sha
from ..asr.models import digest


def canonical(record,origin):
    if not record:
        return None
    item=dict(record,origin=origin)
    item.setdefault("flag","存疑" if item.get("kind")=="待复核" else "通过")
    item.setdefault("action","submit")
    item.setdefault("mode","blind" if origin=="v2" else "compare")
    if item.get("at"):
        item["at"]=datetime.fromisoformat(item["at"]).isoformat(timespec="microseconds")
    return item


def read_snapshot(path):
    records=[]
    history=[]
    if path.suffix.lower()==".csv":
        rows=read_rows(path)
        if not rows or "片段ID" not in rows[0]:
            raise ValueError("请使用旧版逐段正式导出 CSV")
        if {"片段ID","核听稿","版本","保存时间","状态"} <= rows[0].keys():
            raise ValueError("本软件导出的 CSV 仅供查阅。请用 review restore 恢复 SQLite 备份")
        origin="v3" if "本轮结论" in rows[0] else "v2"
        for r in rows:
            if origin=="v3":
                final=dict(kind=r["分类"],flag=r["本轮结论"],text=r["核听稿"],memo=r["备注"],
                           who=r["核听人"],at=r["保存时间"],method=r.get("处理方式",""))
            else:
                correction=r.get("核听人确认校正","")
                reviewed=r["核听状态"]=="已复核"
                final=dict(text=correction or (r["复核稿"] if reviewed else r["独立核听原文"]),
                           kind=r["片段类型"],who=r["核听人"],memo=r["备注"],at=r["最后保存时间"],
                           correction=bool(correction),action="recheck" if reviewed else "submit",
                           mode="compare" if reviewed else "blind")
                if r["核听状态"] in ("未填写","草稿","已看提示"):
                    final=None
            records.append((r["片段ID"],final,None,r))
    else:
        with closing(readonly(path)) as db:
            if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise ValueError("旧快照完整性异常")
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if {"meta","notes","evidence","legacy_history","conflicts"} <= tables:
                raise ValueError("这是法音录核听库，请用 review verify 和 review restore 恢复同一课程的备份")
            cols={r[1] for r in db.execute("PRAGMA table_info(notes)")}
            if {"id","payload"}<=cols:
                origin="v2"
                for uid,raw in db.execute("SELECT id,payload FROM notes"):
                    r=dec(raw)
                    final=r["review"] or r["blind"]
                    if r["review"]:
                        final=dict(final,action="recheck",mode="compare")
                    records.append((uid,final,r["draft"],r))
                history=list(db.execute("SELECT seq,id,action,at,payload FROM history"))
            elif {"uid","final","draft"}<=cols:
                origin="v3"
                for uid,rev,f,d in db.execute("SELECT uid,rev,final,draft FROM notes"):
                    records.append((uid,dec(f),dec(d),dict(rev=rev,final=dec(f),draft=dec(d))))
                history=list(db.execute("SELECT seq,uid,rev,payload FROM history"))
            else:
                raise ValueError("无法识别旧版数据库")
    return origin,records,history


def preview(snapshot,mapping=None):
    token=sha(snapshot)
    origin,records,history=read_snapshot(snapshot)
    if sha(snapshot)!=token:
        raise ValueError("预检期间源文件发生变化")
    lookup={}
    if origin=="v2" and mapping:
        for r in read_rows(mapping):
            old,new=r["试验ID"],r["全量ID"]
            if old in lookup or not new or new in lookup.values():
                raise ValueError("片段映射须为一对一")
            lookup[old]=new
    def resolve(uid):
        if origin=="v2" and mapping and uid not in lookup:
            raise ValueError(f"找不到片段映射 {uid}")
        return lookup.get(uid,uid)
    entries=[(resolve(uid),uid,canonical(f,origin),canonical(d,origin),r) for uid,f,d,r in records]
    if len(set(x[0] for x in entries))!=len(entries) or any(not x[0] for x in entries):
        raise ValueError("快照内片段标识空缺或重复")
    summary=dict(source=origin,file=snapshot.name,sha256=token,records=len(entries),
                 completed=sum(bool(f) for _,_,f,_,_ in entries),drafts=sum(bool(d) for _,_,_,d,_ in entries),
                 flagged=sum(bool(f) and f["flag"]=="存疑" for _,_,f,_,_ in entries),
                 history=len(history),csv_draft_markers=sum(r.get("另有草稿")=="是" for *_,r in entries))
    return summary,entries,[(resolve(r[1]),r) for r in history]


def choose(db,uid,old,new):
    if not old or not new:
        return new or old
    same=all(old.get(k,"")==new.get(k,"") for k in ("text","flag","kind","memo"))
    reason=None
    if old["origin"]=="local":
        winner=old
        reason="本地编辑优先"
    elif old["origin"]!=new["origin"]:
        winner=new if new["origin"]=="v3" else old
        reason="跨版本差异，采用后期核听"
    elif old.get("at") and new.get("at") and old["at"]!=new["at"]:
        winner=max((old,new),key=lambda v:v["at"])
    elif bool(old.get("correction"))!=bool(new.get("correction")):
        winner=new if new.get("correction") else old
        reason="人工确认校正优先"
    else:
        winner=old
        reason="同一时间或时间缺失，保留在先记录"
    if reason and not same:
        key=digest([uid,reason,sorted([enc(old),enc(new)])])
        db.execute("INSERT OR IGNORE INTO conflicts VALUES(?,?,?,?,?)",(key,uid,reason,enc(old),enc(new)))
    return winner


def migrate(course,snapshot,mapping=None,desk="main",apply=False):
    report,entries,history=preview(snapshot,mapping)
    if not apply:
        return dict(preview=report,issues=0)
    token=report["sha256"]
    source=report["source"]
    with connect(course,desk) as db:
        before=stats(db)
        if db.execute("SELECT 1 FROM imports WHERE hash=?",(token,)).fetchone():
            return dict(skipped=True,changed=0,stats=before,issues=0)
        changed=0
        for uid,original,final,draft,raw in entries:
            db.execute("INSERT INTO evidence VALUES(?,?,?,?)",(token,uid,original,enc(raw)))
            old=state(db,uid)
            final=choose(db,uid,old["final"],final)
            draft=choose(db,uid,old["draft"],draft)
            if draft and final and draft.get("origin")!="local" and draft.get("at") and final.get("at"):
                if final["origin"]=="local" or draft["at"]<=final["at"]:
                    draft=None
            if old["final"]!=final or old["draft"]!=draft:
                put(db,uid,old["rev"]+1,final,draft)
                changed+=1
        for uid,r in history:
            db.execute("INSERT OR IGNORE INTO legacy_history VALUES(?,?,?,?,?)",
                       (digest([source,uid,r]),source,uid,r[0],enc(r)))
        db.execute("INSERT INTO imports VALUES(?,?,?,?)",(token,source,snapshot.name,now()))
        after=stats(db)
        return dict(skipped=False,changed=changed,stats=after,
                    conflicts_added=after["conflicts"]-before["conflicts"],issues=0)
