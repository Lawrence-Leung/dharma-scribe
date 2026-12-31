"""Compatibility and failure paths for the Windows release candidate."""
from pathlib import Path
from contextlib import closing
import json
import sqlite3
import tempfile
import tomllib
import unittest

from dharma_scribe import __version__
from dharma_scribe.cli import interfaces
from dharma_scribe.project import create,read_config
from dharma_scribe.review.store import connect,save,export,verify,restore
from dharma_scribe.review.legacy import migrate
from dharma_scribe.asr.jobs import checked_plan
from scripts.interface_snapshot import snapshot

ROOT=Path(__file__).resolve().parents[1]


class Release(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.c=create(self.root/"demo",demo=True)

    def backup(self):
        with connect(self.c) as db:
            save(db,"x",0,"submit",dict(text="一",flag="存疑"),"blind")
            save(db,"x",1,"draft",dict(text="二"),"compare")
        return Path(export(self.c)["output"])/"review.sqlite3"

    def test_contract(self):
        self.assertEqual(tomllib.loads((ROOT/"pyproject.toml").read_text("utf8"))["project"]["version"],__version__)
        self.assertEqual(interfaces()["cli"],1)
        self.assertEqual(snapshot(),json.loads((ROOT/"tests/cli-v1.json").read_text("utf8")))

    def test_missing_desk(self):
        with self.assertRaises(ValueError): export(self.c,"typo")
        self.assertEqual(list((self.c/"review").iterdir()),[])

    def test_verify_and_restore(self):
        f=self.backup()
        stats=verify(self.c,f)
        self.assertEqual([stats[k] for k in ("completed","flagged","drafts","history","files_checked")],[1,1,1,2,3])
        out=restore(self.c,f,"copy")
        self.assertTrue(out["manifest_checked"])
        with closing(sqlite3.connect(out["output"])) as db:
            self.assertEqual(db.execute("select count(*) from history").fetchone()[0],2)
        with self.assertRaises(ValueError): restore(self.c,f,"copy")
        with self.assertRaises(ValueError): verify(create(self.root/"another"),f)

    def test_no_reimport_of_native_backups(self):
        f=self.backup()
        for path in (f,f.with_name("submitted.csv")):
            with self.assertRaisesRegex(ValueError,"restore"):
                migrate(self.c,path,desk="wrong",apply=True)
        self.assertFalse((self.c/"review/wrong.sqlite3").exists())

    def test_verify_csv_separately(self):
        f=self.backup()
        f.with_name("submitted.csv").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"submitted.csv"): verify(self.c,f)
        self.assertEqual(restore(self.c,f,"intact")["completed"],1)

    def test_bad_backup(self):
        f=self.backup()
        m=f.with_name("manifest.json")
        data=json.loads(m.read_text("utf8"))
        for field,value in (("backup_schema",2),("review_schema",True),("course_id","other"),("stats",{})):
            m.write_text(json.dumps({**data,field:value}),encoding="utf8")
            with self.assertRaises(ValueError): restore(self.c,f,"broken")
        m.write_text(json.dumps(data),encoding="utf8")
        f.write_bytes(b"broken")
        with self.assertRaises(ValueError): restore(self.c,f,"broken")
        self.assertFalse((self.c/"review/broken.sqlite3").exists())

    def test_unmarked_manifest(self):
        f=self.backup()
        m=f.with_name("manifest.json")
        data=json.loads(m.read_text("utf8"))
        m.write_text(json.dumps(dict(version="0.9.0",stats=data["stats"],files=data["files"])),encoding="utf8")
        self.assertEqual(verify(self.c,f)["backup_schema"],0)
        self.assertEqual(restore(self.c,f,"fromold")["drafts"],1)

    def test_future_schema(self):
        p=self.c/"project.yaml"
        cfg=read_config(self.c)
        for v in (2,True,1.0):
            p.write_text(json.dumps({**cfg,"schema_version":v}),encoding="utf8")
            with self.assertRaises(ValueError): read_config(self.c)
        (self.root/"plan.json").write_text('{"plan_schema":2}',encoding="utf8")
        with self.assertRaisesRegex(ValueError,"计划版本"): checked_plan(None,self.root)
