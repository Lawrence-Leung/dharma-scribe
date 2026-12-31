"""One effective submission per segment. Drafts never replace submitted work."""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import csv
import json
import os
import re
import sqlite3
import tempfile

from ..project import read_config, check_location
from ..artifacts import write, sha

from .. import __version__ as VERSION, REVIEW_SCHEMA, BACKUP_SCHEMA

BACKUP_FILES=("review.sqlite3","submitted.csv","conflicts.csv")
SCHEMA="""
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE notes(uid TEXT PRIMARY KEY,rev INTEGER NOT NULL,final TEXT,draft TEXT);
CREATE TABLE history(seq INTEGER PRIMARY KEY,uid TEXT,rev INTEGER,action TEXT,at TEXT,payload TEXT);
CREATE TABLE imports(hash TEXT PRIMARY KEY,origin TEXT,name TEXT,at TEXT);
CREATE TABLE evidence(hash TEXT,uid TEXT,original TEXT,payload TEXT,PRIMARY KEY(hash,original));
CREATE TABLE legacy_history(key TEXT PRIMARY KEY,origin TEXT,uid TEXT,seq INTEGER,payload TEXT);
CREATE TABLE conflicts(key TEXT PRIMARY KEY,uid TEXT,reason TEXT,existing TEXT,incoming TEXT);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def enc(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")) if obj is not None else None


def dec(text):
    return json.loads(text) if text else None


def folder(course):
    course=Path(course).resolve()
    check_location(course)
    path=course/"review"
    if not path.is_dir() or path.resolve()!=path:
        raise ValueError("请使用独立课程的 review 目录")
    return path


def location(course,desk):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",desk):
        raise ValueError("核听库名称须为英文、数字、短横线或下划线")
    path=folder(course)/(desk+".sqlite3")
    if path.is_symlink() or path.resolve()!=path:
        raise ValueError("数据库路径异常")
    return path


def validate(db,cid):
    data=dict(db.execute("SELECT key,value FROM meta"))
    if data.get("schema")!=str(REVIEW_SCHEMA) or data.get("course")!=cid:
        raise ValueError("核听库版本或课程不匹配")


@contextmanager
def connect(course,desk="main"):
    path=location(course,desk)
    cid=read_config(Path(course))["course_id"]
    exists=path.exists()
    with closing(sqlite3.connect(path,timeout=10)) as db:
        if not exists:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO meta VALUES(?,?)",[("schema",str(REVIEW_SCHEMA)),("course",cid),("software",VERSION)])
            db.commit()
        validate(db,cid)
        db.execute("BEGIN IMMEDIATE")
        with db:
            yield db


def state(db,uid):
    rev,final,draft=db.execute("SELECT rev,final,draft FROM notes WHERE uid=?",(uid,)).fetchone() or (0,None,None)
    return dict(rev=rev,final=dec(final),draft=dec(draft))


def put(db,uid,rev,final,draft):
    db.execute("INSERT OR REPLACE INTO notes VALUES(?,?,?,?)",(uid,rev,enc(final),enc(draft)))


def save(db,uid,rev,action,values,mode):
    old=state(db,uid)
    if old["rev"]!=rev:
        raise ValueError("其他窗口已修改本段，请保留文字后重新载入")
    if action not in ("draft","submit","recheck","discard"):
        raise ValueError("未知操作")
    record={k:str(values.get(k,"")).strip() for k in ("text","memo","kind","who")}
    final,draft=old["final"],old["draft"]
    if action=="recheck" and not final:
        raise ValueError("首次核听请先提交")
    record.update(flag="存疑" if values.get("flag")=="存疑" else "通过",
                  mode=mode,origin="local",at=now(),action=action)
    if action=="draft":
        draft=record
    elif action=="discard":
        draft=None
    else:
        if not record["text"] and record["kind"] not in ("静默","非语音环境声","藏语念诵","其他非正文"):
            raise ValueError("请填写核听稿，或选择非正文分类")
        final,draft=record,None
    put(db,uid,rev+1,final,draft)
    db.execute("INSERT INTO history(uid,rev,action,at,payload) VALUES(?,?,?,?,?)",
               (uid,rev+1,action,record["at"],enc(dict(before=old,final=final,draft=draft))))
    return state(db,uid)


def stats(db):
    rows=list(db.execute("SELECT final,draft FROM notes"))
    return dict(completed=sum(bool(f) for f,d in rows),drafts=sum(bool(d) for f,d in rows),
                flagged=sum(bool(f) and dec(f)["flag"]=="存疑" for f,d in rows),
                **{t:db.execute("SELECT COUNT(*) FROM "+t).fetchone()[0]
                   for t in ("history","legacy_history","conflicts","imports")})


def readonly(path):
    path=Path(path).resolve(strict=True)
    if any(Path(str(path)+s).exists() for s in ("-wal","-journal")):
        raise ValueError("请先用原应用导出完整、关闭的 SQLite 快照")
    db=sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA query_only=ON")
    return db


def export(course,desk="main"):
    source=location(course,desk)
    if not source.is_file():
        raise ValueError("核听库不存在，请检查 --desk，尚未导出")
    cid=read_config(course)["course_id"]
    dest=folder(course)/("export-"+uuid4().hex[:12])
    dest.mkdir()
    snapshot=dest/"review.sqlite3"
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(snapshot)) as db:
        src.backup(db)
        validate(db,cid)
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise ValueError("备份完整性检查失败")
        result=stats(db)
        headers=["片段ID","版本","分类","核听稿","备注","核听人","状态","操作","来源","模式","保存时间","另有草稿"]
        with (dest/"submitted.csv").open("x",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f)
            w.writerow(headers)
            for uid,rev,raw,draft in db.execute("SELECT * FROM notes WHERE final IS NOT NULL ORDER BY uid"):
                item=dec(raw)
                fields=[uid,rev]+[item.get(k,"") for k in ("kind","text","memo","who","flag","action","origin","mode","at")]
                w.writerow([safe(v) for v in fields]+["是" if draft else "否"])
        with (dest/"conflicts.csv").open("x",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f)
            w.writerow(["片段ID","原因","原记录","导入记录"])
            for row in db.execute("SELECT uid,reason,existing,incoming FROM conflicts ORDER BY uid"):
                w.writerow([safe(v) for v in row])
    write(dest/"manifest.json",dict(version=VERSION,backup_schema=BACKUP_SCHEMA,
         review_schema=REVIEW_SCHEMA,course_id=cid,desk=desk,stats=result,
         files={name:sha(dest/name) for name in BACKUP_FILES}))
    return dict(output=str(dest),**result,issues=0)


def safe(v):
    return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v


def manifest_check(snapshot,cid,full):
    manifest=snapshot.parent/"manifest.json"
    if not manifest.exists():
        if full:
            raise ValueError("缺少 manifest.json，无法完整核验导出目录")
        return None
    info=json.loads(manifest.read_text("utf8"))
    if "backup_schema" in info:
        for field,expected in (("backup_schema",BACKUP_SCHEMA),("review_schema",REVIEW_SCHEMA)):
            if type(info.get(field)) is not int or info[field]!=expected:
                raise ValueError("不支持的备份格式 "+field)
        if info.get("course_id")!=cid:
            raise ValueError("备份课程不匹配")
    elif not str(info.get("version","")).startswith("0.") or "review_schema" in info:
        raise ValueError("未识别的备份版本")
    if full and (snapshot.name!="review.sqlite3" or set(info["files"])!=set(BACKUP_FILES)):
        raise ValueError("请传入完整导出目录中的 review.sqlite3")
    for name in BACKUP_FILES if full else BACKUP_FILES[:1]:
        path=snapshot if name=="review.sqlite3" else snapshot.parent/name
        if not path.is_file() or sha(path)!=info["files"][name]:
            raise ValueError("备份文件缺失或哈希不符 "+name)
    return info


@contextmanager
def checked_snapshot(course,snapshot,full=False):
    cid=read_config(course)["course_id"]
    info=manifest_check(snapshot,cid,full)
    with closing(readonly(snapshot)) as src:
        validate(src,cid)
        if src.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise ValueError("备份损坏")
        counts=stats(src)
        if info is not None and counts!=info["stats"]:
            raise ValueError("备份统计与清单不符")
        yield src,counts,info


def verify(course,snapshot):
    """Read all three exported files without creating a desk."""
    with checked_snapshot(course,snapshot,full=True) as (_,counts,info):
        return dict(version=info["version"],backup_schema=info.get("backup_schema",0),
                    files_checked=len(BACKUP_FILES),**counts,issues=0)


def restore(course,snapshot,desk):
    path=location(course,desk)
    if path.exists():
        raise ValueError("目标库已存在，请使用新的 --desk 名称")
    with checked_snapshot(course,snapshot) as (src,counts,info):
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            temp=Path(tmp)/"restore.db"
            with closing(sqlite3.connect(temp)) as db:
                src.backup(db)
                if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or stats(db)!=counts:
                    raise ValueError("恢复后的完整性或统计不符")
            if os.name=="nt":
                temp.rename(path)
            else:
                os.link(temp,path)
    return dict(output=str(path),manifest_checked=info is not None,**counts,issues=0)
