import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from threading import Thread
from urllib.request import urlopen,Request
from urllib.error import HTTPError

from dharma_scribe.artifacts import read_rows,sha,write
from dharma_scribe.audio import wav_bytes
from dharma_scribe.project import create,read_config
from dharma_scribe.review.store import connect,save,state,stats,restore,export
from dharma_scribe.review.legacy import migrate
from dharma_scribe.review.server import Desk,make_server,differences
from scripts.check_assets import inspect


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.course=create(self.root/"独立 课程")
        self.cid=read_config(self.course)["course_id"]
        self.audio=self.root/"tone.wav"
        self.audio.write_bytes(wav_bytes(bytes(32000)))
        self.collation=self.course/"indexes"
        p=dict(id="a",audio="L01",start=0,end=16000,file=str(self.audio),wav_sha256=sha(self.audio))
        drafts={str(i):dict(text="candidate"+str(i)) for i in range(6)}
        write(self.collation/"manifest.json",dict(summary=dict(course_id=self.cid,profiles=list(drafts))))
        write(self.collation/"aligned.json",[dict(parts=[p],ids=["a"],priority="P3",drafts=drafts,labels=["一致段抽查"])])
        write(self.collation/"review.json",[dict(ids=["a"])])
        self.form=dict(text="雨停了",kind="普通话讲解",flag="存疑",who="甲")

    def test_blind_state(self):
        d=Desk(self.course,self.collation,"blind")
        for obj in (d.listing(),d.detail("a")):
            self.assertNotIn("candidate",str(obj))
            self.assertNotIn("priority",str(obj))
        d.update(dict(id="a",action="draft",values=self.form,rev=0))
        self.assertNotIn("drafts",d.detail("a"))
        d.update(dict(id="a",action="submit",values=self.form,rev=1))
        self.assertEqual(len(d.detail("a")["drafts"]),6)
        self.assertTrue(d.listing()["rows"][0]["flag"])
        d.update(dict(id="a",action="recheck",values=dict(self.form,flag="通过"),rev=2))
        with connect(self.course) as db:
            self.assertEqual(stats(db)["completed"],1)
            self.assertEqual(stats(db)["history"],3)
            self.assertEqual(stats(db)["flagged"],0)

    def test_draft_export_and_restore(self):
        with connect(self.course) as db:
            save(db,"a",0,"submit",self.form,"blind")
            save(db,"a",1,"draft",dict(self.form,text="尚未提交"),"compare")
            save(db,"b",0,"draft",self.form,"compare")
        out=export(self.course)
        dest=Path(out["output"])
        self.assertEqual((out["completed"],out["drafts"],out["flagged"]),(1,2,1))
        row,=read_rows(dest/"submitted.csv")
        self.assertEqual((row["状态"],row["核听稿"]),("存疑","雨停了"))
        backup=dest/"review.sqlite3"
        restore(self.course,backup,"copy")
        with connect(self.course,"copy") as db:
            self.assertEqual(state(db,"a")["draft"]["text"],"尚未提交")
            self.assertEqual(stats(db)["history"],3)
        with self.assertRaises(ValueError):
            restore(self.course,backup,"main")
        with self.assertRaises(ValueError):
            Desk(self.course,self.collation,"blind")
        with self.assertRaises(ValueError):
            restore(create(self.root/"其他课"),backup,"copy")

    def test_stale_and_invalid(self):
        with connect(self.course) as db:
            save(db,"a",0,"draft",self.form,"blind")
            with self.assertRaises(ValueError):
                save(db,"a",0,"submit",self.form,"blind")
            save(db,"a",1,"discard",{},"blind")
            with self.assertRaises(ValueError):
                save(db,"a",2,"submit",{},"blind")
            save(db,"a",2,"submit",dict(kind="静默"),"blind")
            self.assertEqual(stats(db)["drafts"],0)

    def test_reverse_sqlite(self):
        for n in [2,1]:
            path=self.root/f"{n}.sqlite3"
            with closing(sqlite3.connect(path)) as db,db:
                db.executescript("create table notes(uid,rev,final,draft);create table history(seq,uid,rev,payload);")
                raw=json.dumps(dict(self.form,at=f"2026-02-0{n} 10:00:00",flag="通过" if n==2 else "存疑"))
                db.execute("insert into notes values(?,?,?,NULL)",("a",n,raw))
                db.execute("insert into history values(?,?,?,?)",(n,"a",n,raw))
            before=sha(path)
            migrate(self.course,path,apply=True)
            self.assertTrue(migrate(self.course,path,apply=True)["skipped"])
            self.assertEqual(before,sha(path))
        with connect(self.course) as db:
            self.assertEqual(stats(db)["legacy_history"],2)
            self.assertEqual(stats(db)["flagged"],0)

    def test_csv_preview_and_local_priority(self):
        path=self.root/"v3.csv"
        path.write_text("片段ID,分类,本轮结论,核听稿,备注,核听人,保存时间\na,普通话讲解,存疑,旧稿,,甲,2026-12-01 12:00:00\n","utf8")
        report=migrate(self.course,path)
        self.assertEqual(report["preview"]["completed"],1)
        self.assertFalse(any((self.course/"review").iterdir()))
        with connect(self.course) as db:
            save(db,"a",0,"submit",dict(self.form,flag="通过"),"compare")
        result=migrate(self.course,path,apply=True)
        self.assertEqual(result["conflicts_added"],1)
        self.assertEqual(result["stats"]["flagged"],0)

    def test_http(self):
        d=Desk(self.course,self.collation,profiles=["1","3","5"])
        self.assertEqual(len(d.detail("a")["drafts"]),3)
        with make_server(d) as server:
            base=f"http://127.0.0.1:{server.server_port}"
            worker=Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                with urlopen(Request(base+"/audio?id=a",headers={"Range":"bytes=3-7"})) as response:
                    self.assertEqual(response.status,206)
                    self.assertEqual(response.read(),self.audio.read_bytes()[3:8])
                with self.assertRaises(HTTPError) as e:
                    urlopen(Request(base+"/export",data=b"{}"))
                self.assertEqual(e.exception.code,403)
                with urlopen(base+"/desk.js") as f:
                    self.assertIn(b"onkeydown",f.read())
            finally:
                server.shutdown()
                worker.join()

    def test_deletion(self):
        self.assertIn(["没","delete"],differences("窗台上没有雨","窗台上有雨"))

    def test_import_header_scope(self):
        name="src/dharma_scribe/review/legacy.py"
        header="独立核听"+"原文"
        lookup=f'r["{header}"]'
        self.assertFalse(inspect(name,lookup.encode()))
        self.assertIn("private data",inspect(name,(lookup+" "+header+"，测试").encode()))
        self.assertIn("private data",inspect("demo.md",lookup.encode()))
