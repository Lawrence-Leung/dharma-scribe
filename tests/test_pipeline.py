import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from dharma_scribe import audio, glossary, references
from dharma_scribe.artifacts import load, write, sha
from dharma_scribe.project import create
from dharma_scribe.cli import main


class Pipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = create(Path(temp.name)/"微型 课程", demo=True)
        self.folder = self.root/"sources/audio"

    def table(self, name, text):
        path = self.root/"configs"/(name+".csv")
        path.write_text(text, "utf8")
        return path

    def test_energy(self):
        sr = audio.SR
        # Single short phrase, long silence, continuous voice and a rest around 4 s.
        for pcm in [b"\0\0"*200, b"\0\0"*sr*55, b"\x00\x20"*sr*50,
                    b"\x00\x20"*sr*4+b"\0\0"*sr*2+b"\x00\x20"*sr*6]:
            spans = list(audio.boundaries(pcm, 4))
            self.assertEqual(b"".join(pcm[2*a:2*b] for a,b in spans), pcm)
            self.assertTrue(all(0<b-a<=6*sr for a,b in spans))
        self.assertTrue(4*sr < spans[0][1] < 5*sr)

    @unittest.skipUnless(audio.decoder(), "requires FFmpeg")
    def test_decode_and_replay(self):
        for i,n in [(1,8),(2,2)]:
            (self.folder/f"L0{i}.wav").write_bytes(audio.wav_bytes(b"\x00\x20"*16000*n))
        (self.folder/"._L01.wav").write_bytes(b"ignored")
        out = audio.inventory(self.root,target=2,overlap=150,clips=True)
        self.assertEqual(out["issues"],0)
        path = Path(out["output"])
        rows = load(path/"segments.json")
        self.assertEqual(rows[0]["clip_end"] - rows[0]["end"],2400)
        self.assertTrue(all(sha(path/r["file"])==r["wav_sha256"] for r in rows))
        again = audio.inventory(self.root, baseline=path/"segments.json",target=4)
        self.assertEqual(again["issues"],0)
        mapped = load(Path(again["output"])/"diff.json")
        self.assertEqual(len(mapped),len(rows))
        self.assertTrue(all(r["new"] for r in mapped))
        self.assertTrue(any(not r["reusable"] for r in mapped))

    @patch("dharma_scribe.audio.decoder",return_value="mock")
    @patch("dharma_scribe.audio.decode")
    def test_anomalies(self, decode, _):
        for f in ["a.mp3","b.mp3","c.wav"]:
            (self.folder/f).write_bytes(b"duplicate")
        write(self.root/"configs/mapping.json",{
            "a.mp3":{"lesson":"L02","track":"talk"},
            "b.mp3":{"lesson":"L01","track":"talk"}})
        decode.side_effect=[(48000,b"\0\0"*400)]*2+[ValueError("corrupt")]
        buf=io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["inventory", str(self.root)]),3)
        output=Path(json.loads(buf.getvalue())["output"])
        self.assertEqual({r["kind"] for r in load(output/"issues.json")},{"duplicate","decode","order"})

    @patch("dharma_scribe.audio.decoder",return_value="mock")
    @patch("dharma_scribe.audio.decode",return_value=(8000,b"\0\0"*800))
    def test_missing_and_conflict(self,*_):
        for i in range(2):
            (self.folder/f"01-{i}.wav").write_bytes(bytes([i]))
        result=audio.inventory(self.root)
        self.assertEqual({r["kind"] for r in load(Path(result["output"])/"issues.json")},
                         {"conflict","missing_track"})

    def test_invalid_timeline(self):
        p=self.root/"bad.json"
        write(p,[dict(id="a",audio="b",start=2,end=3,wav_sha256="bad")])
        with self.assertRaises(ValueError):
            audio.read_timeline(p)
        with self.assertRaises(ValueError):
            audio.timeline("a",bytes(8),[(0,4)],0,prior=[dict(id="b",wav_sha256="wrong")])

    def test_many_and_none(self):
        p=self.table("paragraphs","id,text,page,page_end,pdf_page,note\np1,云起,8,9,11,原注 2 天空\np2,雨来,10,10,13,\n")
        outline=self.table("outline","id,parent,title\ns,,雨天\n")
        units=self.table("units","id,text,section,paragraph\nv1,云起,s,\nv2,雨来,s,p2\n")
        links=self.table("links","lesson,unit\nL01,v1\nL01,v2\nL02,\n")
        result=references.build(self.root,p,outline,units,links)
        self.assertEqual(result["issues"],0)
        idx=Path(result["output"])/"references.json"
        data=load(idx)
        self.assertEqual(data["lessons"],{"L01":["v1","v2"],"L02":[]})
        self.assertEqual(data["units"]["v1"]["paragraph"],"p1")
        self.assertEqual(data["paragraphs"]["p1"]["page_end"],"9")
        self.table("global","term,status,aliases\n云,enabled,雲\n雨,candidate,\n")
        self.table("local","term,unit,status,paragraph\n天空,v1,confirmed,原注2\n云,v2,exclude,p1\n")
        out=glossary.build(self.root,references=idx)
        self.assertEqual(out["issues"],0)
        path=Path(out["output"])
        prompts=load(path/"prompts.json")
        self.assertEqual(prompts["L01"]["nano"]["hotwords"],["天空"])
        self.assertEqual(prompts["L02"]["seaco"]["hotword"],"云")
        self.assertEqual(load(path/"evidence.json")[2]["paragraph"],"p1")

    def test_ambiguous_and_variants(self):
        p=self.table("paragraphs","id,text\np1,雨\np2,雨\n")
        v=self.table("verses","id,text,paragraph\nv1,雨,\nv2,雪,p1\n")
        out=references.build(self.root,p,verses=v)
        self.assertEqual({r["kind"] for r in load(Path(out["output"])/"issues.json")},
                         {"unresolved","variant","unassigned_unit"})

    def test_conflicting_terms(self):
        g=self.table("global","term,status\n山,enabled\n山,exclude\n风,candidate\n")
        out=glossary.build(self.root,g,candidates=True)
        self.assertEqual(out["issues"],1)
        self.assertEqual(load(Path(out["output"])/"prompts.json")["*"]["nano"]["hotwords"],["风"])

    def test_demo_markdown(self):
        result=references.build(self.root)
        self.assertEqual(result["paragraphs"],3)
        self.assertEqual(result["units"],0)
        self.assertEqual(result["issues"],0)
