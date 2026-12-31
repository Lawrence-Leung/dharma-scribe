import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from zipfile import ZipFile

from dharma_scribe.artifacts import load,write,sha
from dharma_scribe.asr.models import digest
from dharma_scribe.project import create,read_config
from dharma_scribe.publishing import publish,settings
from dharma_scribe.publishing.reading import compose
from dharma_scribe.publishing.digital import verify


class Editions(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.course=create(Path(tmp.name)/"独立 小课")
        self.m=self.course/"manuscript"
        self.v=self.course/"reports"
        self.cfg=dict(title="雨声 & 花园",subtitle="讲授",author="甲",notice="内部学习",edition="一",headings={"talk":"讲授"})
        write(self.course/"configs/publishing.json",self.cfg)
        self.lesson=dict(lesson="L",title="雨来",pairs=[],annotations=["① 编者说明。"],rows={"private":"不公开的核听信息"},
            blocks=[dict(number=1,track="talk",text="听见雨声了吗？①",ids=["a","b"]),
                    dict(number=2,track="meditation",text="请安坐。",ids=["c"])])
        write(self.m/"lesson-01.json",self.lesson)
        chapters=[dict(key="lesson-01",lesson="L",checksum=digest(self.lesson))]
        write(self.m/"book.json",dict(chapters=chapters))
        cid=read_config(self.course)["course_id"]
        write(self.m/"manifest.json",dict(inputs={},summary=dict(scope=None,course_id=cid,issues=0,pending=0,chapters=chapters)))
        write(self.v/"manifest.json",dict(inputs={},summary=dict(manuscript=str(self.m.resolve()),course_id=cid,issues=0,counts={})))
        write(self.v/"issues.json",[])

    def build(self,key,**options):
        return publish(self.course,self.m,self.v,key,**options)

    def test_epub_reader_boundary(self):
        for key in ("epub-reflowable","epub-meditation"):
            run=self.build(key)
            self.assertEqual(run["issues"],0)
            product=Path(run["output"])/run["products"][key]["file"]
            with ZipFile(product) as z:
                text="".join(z.read(n).decode() for n in z.namelist())
                self.assertNotIn("不公开",text)
                self.assertNotIn(str(self.course),text)
                self.assertIn("请安坐",text)
                self.assertIn("雨声 &amp; 花园",text)
                self.assertEqual("听见雨声" in text,key=="epub-reflowable")
                self.assertEqual("noteref" in text,key=="epub-reflowable")
            self.assertEqual(sha(product),run["products"][key]["sha256"])

    def test_proof_gate(self):
        def issue(reason):
            v=load(self.v/"manifest.json")
            v["summary"].update(issues=1,counts={reason:1})
            (self.v/"manifest.json").write_text(json.dumps(v),"utf8")
            (self.v/"issues.json").write_text(json.dumps([dict(kind=reason)]),"utf8")
        issue("pending")
        with self.assertRaises(ValueError):
            self.build("epub-meditation")
        result=self.build("epub-meditation",proof=True)
        with ZipFile(next(Path(result["output"]).rglob("*.epub"))) as z:
            self.assertIn("内部试读",z.read("EPUB/intro.xhtml").decode())
        issue("audio_source")
        with self.assertRaises(ValueError):
            self.build("epub-meditation",proof=True)

    def test_tampered_chapter(self):
        (self.m/"lesson-01.json").write_text("{}","utf8")
        with self.assertRaises(ValueError):
            self.build("epub-reflowable",proof=True)

    def test_no_meditation_and_repeated_unit(self):
        chapter=dict(self.lesson,blocks=self.lesson["blocks"][:1])
        opt=settings("epub-reflowable",{})
        unit=dict(id="v",path="甲 → 乙",unit=dict(text="雨，晴。"))
        chapter["pairs"]=[unit]
        b=compose([chapter,chapter],self.cfg,False,False,opt)
        self.assertEqual(b["units"],1)
        self.assertEqual(b["lessons"],2)
        self.assertEqual(len(b["trace"]),2)
        self.assertNotIn("shortcut",str(b["sections"][1]))
        self.assertIn("雨，\n晴。",[x["text"] for x in b["sections"][2]["items"]])

    def test_missing_font_never_publishes(self):
        run=self.build("pdf-b5-print")
        self.assertEqual(run["issues"],1)
        self.assertFalse(list(Path(run["output"]).rglob("*.pdf")))

    def test_bad_geometry(self):
        with self.assertRaises(ValueError):
            settings("pdf-small",dict(profiles={"pdf-small":{"inner":-1}}))

    @skipUnless(importlib.util.find_spec("reportlab") and importlib.util.find_spec("pypdf"),"publishing extra")
    def test_font_preflight_and_verify(self):
        from dharma_scribe.publishing.paper import register,wrap
        from dharma_scribe.artifacts import Run
        from pathlib import Path
        import reportlab
        base=Path(reportlab.__file__).parent/"fonts"
        font=base/"Vera.ttf"
        if not font.is_file():
            self.skipTest("no bundled Vera font")
        run=Run(self.course,"publish")
        spec={"body":dict(path=font.name,sha256=sha(font))}
        with self.assertRaises(ValueError):
            register(spec,base,run)
        spec["body"].update(embedding="subset",basis="Vera license")
        name=register(spec,base,run)["body"]
        self.assertEqual("".join(wrap("Rain falls.",name,12,50)),"Rain falls.")
        cfg=dict(self.cfg,fonts={"body":dict(spec["body"],path=str(font))})
        file=self.course/"configs/test.json"
        write(file,cfg)
        bad=self.build("pdf-b5-print",config=file)
        self.assertIn("缺字",load(Path(bad["output"])/"issues.json")[0]["reason"])
        self.assertFalse(list(Path(bad["output"]).rglob("*.pdf")))
