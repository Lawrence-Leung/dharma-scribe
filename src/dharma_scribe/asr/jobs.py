"""One writer per run. Results are atomic; an interrupted commit is recoverable."""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import json
import errno
import os
import sqlite3
import time
import importlib.metadata as metadata

from .. import simulation, presets, __version__, PLAN_SCHEMA
from ..artifacts import write, load, sha
from ..project import check_location, read_config
from . import engine, models, planning
from .models import digest


@contextmanager
def writer(root):
    with (root/"worker.lock").open("a+b") as f:
        f.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("已有任务正在写入此运行目录") from exc
        yield


def prepare(course, index, glossary, clips=None, profile="triple", device="cpu",
            count=None, seed=2026, features=None, simulate=False, segment_terms=None):
    course = course.resolve()
    check_location(course)
    config = read_config(course)
    plan = planning.inputs(index,glossary,clips,count,seed,features,segment_terms)
    if config["course_id"] != plan["course_id"]:
        raise ValueError("不能跨课程使用索引")
    if simulate:
        simulation.verify(config,plan["parts"])
    settings=presets.snapshot(course,"asr",profile=profile,device=device)
    runs = course/"runs"
    if runs.resolve()!=runs or not runs.is_dir():
        raise ValueError("运行目录不存在或不是本地课程目录")
    kind = "benchmark" if count is not None else "transcribe"
    tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    root = runs/f"{kind}-{tag}-{uuid4().hex[:8]}"
    root.mkdir()
    (root/"results").mkdir()
    (root/"history").mkdir()
    profiles = list(planning.PROFILES) if profile=="triple" else [profile]
    plan.update(kind=kind,settings=settings,profiles=profiles,version=__version__,device=device,simulated=simulate,
                plan_schema=PLAN_SCHEMA,
                registry={k:digest(models.REGISTRY[k]) for k in {planning.PROFILES[p] for p in profiles}},
                adapter=sha(Path(engine.__file__)), config_sha256=sha(course/"project.yaml"))
    write(root/"plan.json",plan)
    with closing(sqlite3.connect(root/"state.sqlite3")) as db, db:
        db.executescript("""
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE tasks(seq INTEGER PRIMARY KEY,profile TEXT,part INTEGER,state TEXT,
          attempts INTEGER DEFAULT 0,reason TEXT,seconds REAL,checksum TEXT, UNIQUE(profile,part));
        CREATE TABLE events(time REAL,seq INTEGER,event TEXT,detail TEXT);
        """)
        db.execute("INSERT INTO meta VALUES ('plan',?)",(digest(plan),))
        db.executemany("INSERT INTO tasks(profile,part,state) VALUES (?,?,'pending')",
                       ((p,i) for p in profiles for i in range(len(plan["parts"]))))
    return status(root)


def open_run(root):
    if not (root/"state.sqlite3").is_file():
        raise ValueError("运行目录不存在")
    db = sqlite3.connect(root/"state.sqlite3",timeout=10)
    db.row_factory = sqlite3.Row
    return db


def checked_plan(db,root):
    plan = load(root/"plan.json")
    schema = plan.get("plan_schema", 1)  # Unmarked v0.x plans retain their exact fingerprint.
    if type(schema) is not int or schema != PLAN_SCHEMA:
        raise ValueError("不支持的运行计划版本，请使用创建任务的软件")
    if digest(plan)!=db.execute("SELECT value FROM meta WHERE key='plan'").fetchone()[0]:
        raise ValueError("运行快照被修改，请恢复原件或新建运行")
    return plan


def target(root,seq):
    return root/"results"/f"{seq:08}.json"


def event(db,seq,action,detail=""):
    db.execute("INSERT INTO events VALUES (?,?,?,?)",(time.time(),seq,action,detail))


def valid(path, row, fingerprint):
    try:
        obj = load(path)
        checksum = obj.pop("checksum")
        if (checksum == digest(obj) and obj["fingerprint"] == fingerprint
                and isinstance(obj["raw"]["text"],str)
                and (row["checksum"] is None or row["checksum"] == checksum)):
            return checksum, float(obj["seconds"])
    except (OSError,ValueError,TypeError,AttributeError,KeyError):
        pass
    return None


def status(run):
    root = run.resolve()
    with closing(open_run(root)) as db:
        plan = checked_plan(db,root)
        counts = dict.fromkeys(("pending","running","success","failed"),0)
        by_profile = {}
        for p,s,n in db.execute("SELECT profile,state,count(*) FROM tasks GROUP BY profile,state"):
            counts[s] += n
            by_profile.setdefault(p,{})[s] = n
        def examples(state):
            return [dict(seq=r["seq"],profile=r["profile"],segment=plan["parts"][r["part"]]["id"],
                         attempts=r["attempts"],reason=r["reason"]) for r in db.execute(
                "SELECT * FROM tasks WHERE state=? ORDER BY seq LIMIT 10",(state,))]
        elapsed = db.execute("SELECT sum(seconds) FROM tasks WHERE state='success'").fetchone()[0]
        return dict(output=str(root),kind=plan["kind"],device=plan["device"],total=sum(counts.values()),
                    samples=len(plan["parts"]),states=counts,profiles=by_profile,simulated=plan.get("simulated",False),
                    inference_seconds=round(elapsed or 0,4),failures=examples("failed"),
                    running=examples("running"),issues=counts["failed"])


def versions():
    return {k:metadata.version(k) for k in ("torch","funasr","numpy","transformers","torchaudio")}


def execute(run, models_dir=None, limit=None, benchmark=False):
    root = run.resolve()
    if limit is not None and limit<1:
        raise ValueError("limit 必须为正整数")
    started = time.perf_counter()
    with writer(root), closing(open_run(root)) as db:
        plan = checked_plan(db,root)
        simulated=plan.get("simulated",False)
        if simulated:
            simulation.verify(read_config(root.parent.parent),plan["parts"])
        else:
            cache = models.model_root(models_dir)
        if benchmark and plan["kind"]!="benchmark":
            raise ValueError("不是试转写计划")
        if sha(Path(engine.__file__))!=plan["adapter"]:
            raise ValueError("模型适配器已变化，请另建运行")
        for key,expected in plan["registry"].items():
            if digest(models.REGISTRY[key])!=expected:
                raise ValueError("模型注册表已变化")
        try:
            env = {"simulated":"rain-v1"} if simulated else versions()
        except metadata.PackageNotFoundError as e:
            raise ValueError(f"缺 ASR 依赖 {e.name}") from e
        previous = db.execute("SELECT value FROM meta WHERE key='env'").fetchone()
        if previous and json.loads(previous[0])!=env:
            raise ValueError("运行依赖已变化，请新建运行")
        with db:
            db.execute("INSERT OR IGNORE INTO meta VALUES ('env',?)",(json.dumps(env),))
        signature = digest([plan,env])
        pending = []
        with db:
            for row in db.execute("SELECT * FROM tasks ORDER BY seq").fetchall():
                seq = row["seq"]
                fp = digest([signature,row["profile"],row["part"]])
                path = target(root,seq)
                result = valid(path,row,fp) if path.exists() else None
                if result:
                    if row["state"]!="success":
                        db.execute("UPDATE tasks SET state='success',checksum=?,seconds=?,reason=NULL WHERE seq=?",
                                   (*result,seq))
                        event(db,seq,"recovered")
                    continue
                if path.exists():
                    path.rename(root/"history"/f"{seq}-{uuid4().hex}.json")
                    event(db,seq,"quarantined")
                if row["state"] in ("running","success"):
                    db.execute("UPDATE tasks SET state='pending',checksum=NULL,seconds=NULL WHERE seq=?",(seq,))
                    event(db,seq,"reset")
                pending.append((row,fp))
        if limit is not None:
            pending=pending[:limit]
        current = model = None
        try:
            for row,fp in pending:
                if (root/"pause.request").exists():
                    with db:
                        event(db,0,"pause_requested")
                    break
                seq,profile = row["seq"],row["profile"]
                key = planning.PROFILES[profile]
                part = plan["parts"][row["part"]]
                global_terms = plan["terms"]["*"]
                terms = global_terms if profile=="nano-global" else part.get("hotwords",plan["terms"].get(part["lesson"],global_terms))
                with db:
                    db.execute("UPDATE tasks SET state='running',attempts=attempts+1,reason=NULL WHERE seq=?",(seq,))
                    event(db,seq,"running")
                initializing = current != key
                try:
                    if initializing and not simulated:
                        model = None
                        engine.release()
                        checked = models.verify(cache,key)
                        if checked["issues"]:
                            raise ValueError("模型文件异常 "+str(checked["problems"]))
                        model = engine.Engine(key,cache/key,plan["device"])
                        current = key
                        initializing = False
                    wave = planning.wave_data(part)
                    record = simulation.infer(part,key,wave) if simulated else model.infer(wave,terms)
                    record = json.loads(json.dumps(record,ensure_ascii=False,allow_nan=False,
                                                    default=lambda x:x.tolist()))
                    record.update(fingerprint=fp,profile=profile,segment=part["id"],model=key,
                                  wav_sha256=part["wav_sha256"],terms=terms)
                    record["checksum"] = digest(record)
                    path = target(root,seq)
                    tmp = path.with_suffix("."+uuid4().hex+".tmp")
                    write(tmp,record)
                    if not valid(tmp,dict(checksum=None),fp):
                        raise ValueError("写入校验失败")
                    os.replace(tmp,path)
                    with db:
                        db.execute("UPDATE tasks SET state='success',checksum=?,seconds=? WHERE seq=?",
                                   (record["checksum"],record["seconds"],seq))
                        event(db,seq,"success")
                except Exception as exc:
                    reason = f"{type(exc).__name__} {exc}"[:1500]
                    with db:
                        db.execute("UPDATE tasks SET state='failed',reason=? WHERE seq=?",(reason,seq))
                        event(db,seq,"failed",reason)
                    if (initializing or isinstance(exc,OSError) and
                            (exc.errno==errno.ENOSPC or getattr(exc,"winerror",None) in (39,112))):
                        break
        finally:
            model = None
            engine.release()
            planning.stream.cache_clear()
            with db:
                event(db,0,"session_seconds",str(round(time.perf_counter()-started,4)))
    return status(root)


def transcribe(models_dir=None,limit=None,**kwargs):
    run = Path(prepare(**kwargs)["output"])
    return execute(run,models_dir,limit)
