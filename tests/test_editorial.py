import json
import tempfile
import unittest
from pathlib import Path

from dharma_scribe.artifacts import load,write,sha
from dharma_scribe.audio import wav_bytes
from dharma_scribe.collation import collate
from dharma_scribe.editorial import prepare
from dharma_scribe.evidence import policy,polish
from dharma_scribe.glossary import build
from dharma_scribe.project import create,read_config
from dharma_scribe.review.server import Desk
from dharma_scribe.validation import check


class EditorialTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.course=create(root/"雨声 练习",demo=True)
        self.cid=read_config(self.course)["course_id"]
        self.wav=root/"样本.wav"
        self.wav.write_bytes(wav_bytes(bytes(32000)))
        self.bundle=root/"input.json"
        self.refs=root/"refs.json"
        self.books=root/"books.json"
        self.edit=root/"rules.json"
        self.changes=self.course/"configs/revisions.json"
        lines=["细雨落在屋檐上。","檐下又有新声音。","那么，那么，呃，天晴了，，"]
        parts=[dict(audio=lesson+"-talk",lesson=lesson,track="talk",id=str(i),
                    start=i*16000,end=(i+1)*16000,file=str(self.wav),wav_sha256=sha(self.wav))
               for i,lesson in enumerate(["L01","L01","L02"])]
        self.data=dict(course_id=self.cid,parts=parts,streams={
            key:dict(family=key,rows=[dict(p,text=t) for p,t in zip(parts,lines)]) for key in "ab"})
        write(self.refs,dict(course_id=self.cid,lessons={"L01":["V","W"],"L02":[]},
              sections={"s":{"path":"前言 → 观察"}},units={k:dict(text=t,section="s",paragraph=k)
                for k,t in zip("VW",lines)},paragraphs={k:dict(text=t,page=3) for k,t in zip("VW",lines)}))
        write(self.books,[dict(title="听雨记",locator="卷一第八段",text=lines[0])])
        terms=root/"local.csv"
        terms.write_text("term,status,aliases,source,lesson\n屋檐,confirmed,屋严,校样,L01\n天晴,confirmed,天气,校样,L01\n","utf8")
        global_file=root/"all.csv"
        global_file.write_text("term,status\n檐下,candidate\n","utf8")
        self.gloss=Path(build(self.course,global_file,terms)["output"])

    def index(self,**rules):
        write(self.bundle,self.data)
        write(self.edit,rules)
        self.col=Path(collate(self.course,bundle=self.bundle,glossary=self.gloss,
                       references=self.refs,books=self.books,editorial=self.edit)["output"])
        return load(self.col/"suggestions.json")

    def make(self,**kw):
        return Path(prepare(self.course,self.col,**kw)["output"])

    def test_sources_and_scope(self):
        s=self.index()
        self.assertEqual({h["kind"] for h in s["0"]["hits"]},{"讲义","原颂","确认词表","参考书"})
        self.assertNotIn("确认词表",str(s["1"]["hits"]+s["2"]["hits"]))
        limited=self.make(lessons=["L01"])
        self.assertFalse((limited/"lesson-02.md").exists())
        self.assertEqual(len(load(limited/"lesson-01.json")["pairs"]),2)
        self.assertNotIn("科判",(self.make()/"lesson-02.md").read_text("utf8"))

    def test_conservative_rules(self):
        raw="那么，那么，呃，天晴了，，"
        self.assertEqual(polish(raw,policy(dict(punctuation=False)))[0],raw)
        self.assertEqual(polish(raw,policy(dict(repetition=True,fillers=["呃"])))[0],"那么，天晴了，")
        self.assertEqual(polish("呃这里呃呃听雨",policy(dict(repetition=True,fillers=["呃"])))[0],"这里呃听雨")
        self.assertEqual(polish("呃这里呃呃听雨",policy({}))[0],"呃这里呃呃听雨")
        for text in ["不，不，不能去","三三两两","好好学习","“呃，天晴了，，”"]:
            self.assertEqual(polish(text,policy(dict(repetition=True,fillers=["呃"])))[0],text)
        with self.assertRaises(ValueError):
            policy({"fillers":["不"]})

    def test_no_auto_resolution(self):
        self.data["streams"]["b"]["rows"][0]["text"]="“屋严上没有三滴雨。”"
        s=self.index()
        self.assertEqual(s["0"]["variants"]["屋严"],"屋檐")
        self.assertTrue({"否定词","数字","术语异写","引语边界"}<=set(s["0"]["reasons"]))
        self.assertEqual(s["0"]["original"],s["0"]["proposed"])
        self.assertIn("0",load(self.make()/"queue.json"))

    def test_review_round_trip(self):
        self.index()
        d=Desk(self.course,self.col)
        self.assertTrue(d.listing()["rows"][0]["editorial"])
        self.assertIn("听雨记",str(d.detail("0")["advice"]))
        blind=Desk(self.course,self.col,"blind","fresh")
        self.assertNotIn("advice",blind.detail("0"))
        self.assertNotIn("editorial",blind.listing()["rows"][0])
        def save(i,rev,text,flag="通过",action="submit",kind="普通话讲解"):
            d.update(dict(id=i,rev=rev,action=action,values=dict(text=text,kind=kind,flag=flag)))
        save("0",0,"真有雨声。","存疑")
        save("1",0,"",kind="藏语念诵")
        save("2",0,"",kind="静默")
        a=self.make(desk="main")
        self.assertEqual(load(a/"queue.json"),{"0":["核听存疑"]})
        self.assertIn("〔藏语念诵〕",(a/"lesson-01.md").read_text("utf8"))
        self.assertIn("〔停顿〕",(a/"lesson-02.md").read_text("utf8"))
        save("0",1,"窗外的雨声。",action="recheck")
        save("0",2,"未提交内容",action="draft")
        b=self.make(desk="main")
        self.assertEqual(check(self.course,b)["issues"],0)
        self.assertNotIn("未提交内容",str(load(b/"lesson-01.json")))
        self.assertIn("真有雨声",(a/"lesson-01.md").read_text("utf8"))
        self.assertIn("stale_input",check(self.course,a)["counts"])

    def test_approved_change_replay_and_rebase(self):
        self.index()
        d=Desk(self.course,self.col)
        path=self.make(desk="main")
        basis=load(path/"lesson-01.json")["rows"]["0"]["basis"]
        write(self.changes,{"0":dict(basis=basis,status="approved",text="细雨轻轻。",reason="已听辨")})
        a,b=self.make(desk="main"),self.make(desk="main")
        self.assertNotEqual(a,b)
        self.assertEqual(sha(a/"lesson-01.json"),sha(b/"lesson-01.json"))
        self.assertIn("细雨轻轻。",(a/"lesson-01.md").read_text("utf8"))
        self.assertNotIn("0",load(a/"queue.json"))
        d.update(dict(id="0",rev=0,action="submit",values=dict(text="新记录")))
        c=self.make(desk="main")
        self.assertIn("修订依据已变化",load(c/"queue.json")["0"])
        self.assertIn("新记录",(c/"lesson-01.md").read_text("utf8"))
        self.assertTrue(Desk(self.course,self.col,manuscript=c).listing()["rows"][0]["editorial"])

    def test_damaged_manuscript(self):
        self.index()
        path=self.make()
        def update(name,fn):
            p=path/name
            data=load(p)
            fn(data)
            p.write_text(json.dumps(data),"utf8")
        update("book.json",lambda x:x["chapters"].reverse())
        update("lesson-01.json",lambda x:x["pairs"].pop())
        update("lesson-01.json",lambda x:x["blocks"][0].update(ids=[]))
        (path/"lesson-02.json").unlink()
        self.wav.write_bytes(b"changed")
        counts=check(self.course,path)["counts"]
        for key in ("lesson_order","missing_lesson","verse_or_outline","block_source","audio_source","reading_changed"):
            self.assertIn(key,counts)

    def test_cross_course_rejected(self):
        self.index()
        other=create(self.course.parent/"另一门")
        with self.assertRaises(ValueError):
            prepare(other,self.col)
        with self.assertRaises(ValueError):
            check(other,self.make())

    def test_quotation_review_and_manual_priority(self):
        self.index()
        d=Desk(self.course,self.col)
        d.update(dict(id="0",rev=0,action="submit",values=dict(text="“远处有鸣笛的声音。”")))
        manuscript=self.make()
        report=check(self.course,manuscript)
        self.assertEqual(report["counts"]["quote_unverified"],1)
        desk=Desk(self.course,self.col,manuscript=manuscript,validation=Path(report["output"]))
        self.assertTrue(desk.listing()["rows"][0]["citation"])
        self.assertIn("鸣笛",str(desk.detail("0")["advice"]["questions"]))
        with self.assertRaises(ValueError):
            Desk(self.course,self.col,manuscript=self.make(),validation=Path(report["output"]))

    def test_context_and_chant(self):
        for stream in self.data["streams"].values():
            stream["rows"][2]["text"]="学校的老师来了。"
        s=self.index(addresses={"老师":"师父"})
        self.assertIn("称谓依语境",s["2"]["reasons"])
        self.assertIn("老师",s["2"]["proposed"])
        d=Desk(self.course,self.col)
        for uid,kind,text in [("0","藏语念诵",""),("1","汉藏混合","随后授课。")]:
            d.update(dict(id=uid,rev=0,action="submit",values=dict(kind=kind,text=text)))
        book=self.make()
        content=(book/"lesson-01.md").read_text("utf8")
        self.assertEqual(content.count("〔藏语念诵〕"),1)
        self.assertIn("随后授课。",content)
        self.assertEqual(check(self.course,book)["counts"]["address_context"],1)

    def test_merge_trace(self):
        self.index()
        d=Desk(self.course,self.col)
        for uid in ("0","1"):
            d.update(dict(id=uid,rev=0,action="submit",values=dict(text="雨声。")))
        path=self.make(desk="main")
        self.assertEqual(load(path/"lesson-01.json")["blocks"][0]["ids"],["0","1"])
        self.assertEqual(check(self.course,path)["issues"],0)
