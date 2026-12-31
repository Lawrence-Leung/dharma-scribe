import io
import json
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path

from dharma_scribe.artifacts import load, write, sha
from dharma_scribe.audio import wav_bytes
from dharma_scribe.cli import main
from dharma_scribe.collation import collate
from dharma_scribe.evaluation import edits, normalize, references, Rules
from dharma_scribe.project import create, read_config


def part(i, start, end, audio="track"):
    return dict(id=str(i), audio=audio, start=start, end=end)


class Collation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="对读 试验 ")
        self.addCleanup(tmp.cleanup)
        self.course=create(Path(tmp.name)/"示例")
        self.uid=read_config(self.course)["course_id"]
        self.rules=self.course/"configs/rules.json"
        write(self.rules,dict(suspect={"雨林坊":"雨林房"},names=["云先生"],
                              homophones=[["原来","园来"]],quotes=["细雨落窗台，山间春意起。"]))
        self.bundle=self.course/"configs/inputs.json"
        self.data=dict(course_id=self.uid,parts=[],streams={
            k:dict(family=f,rows=[]) for k,f in (("a","nano"),("b","nano"),("c","para"))})

    def append(self,*texts):
        n=len(self.data["parts"])
        p=part(n,n*16000,(n+1)*16000)
        file=self.course/"sources/audio"/f"{n}.wav"
        file.write_bytes(wav_bytes(bytes(32000)))
        self.data["parts"].append(dict(p,file=str(file),wav_sha256=sha(file)))
        for stream,text in zip(self.data["streams"].values(),texts):
            if text is not None:
                stream["rows"].append(dict(p,text=text))

    def test_readonly_comparison(self):
        from dharma_scribe.regression import compare
        self.append("下雨了","下雨了","下雨了")
        write(self.bundle,self.data)
        ref=self.course/"configs/gold.json"
        write(ref,[dict(id="0",text="下雨了")])
        def build(**kw):
            return Path(collate(self.course,bundle=self.bundle,**kw)["output"])
        before=build(reference=ref)
        self.data["streams"]["a"]["rows"][0]["text"]="下雪了"
        self.bundle=self.course/"configs/new.json"
        write(self.bundle,self.data)
        after=build(reference=ref)
        result=compare(self.course,before,after)
        self.assertEqual(result["changed"],1)
        self.assertEqual(result["after"]["metrics"]["all"]["a"]["S"],1)
        self.assertNotIn("下雪了",str(result))
        with self.assertRaises(ValueError):
            compare(self.course,before,build())
        with self.assertRaises(ValueError):
            compare(self.course,before,build(reference=ref,seed=6))

    def test_search_tie(self):
        from dharma_scribe.evidence import Search
        index=Search({},[dict(title="随记",locator="一",text="春风吹过窗台，细雨落在山间")],[])
        terms=["春风吹过窗台","细雨落在山间"]
        self.assertEqual(index.find("01",terms),index.find("01",terms[::-1]))
        self.assertEqual(index.find("01",terms)[0]["match"],min(terms))

    def test_priority_and_replay(self):
        self.append(*(["到了雨林坊"]*3))
        self.append("看见了","看见了",None)
        self.append("可以","可以","不可以")
        for _ in range(12):
            self.append("窗外有雨","窗外有雨。","窗外有雨")
        write(self.bundle,self.data)
        buf=io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["collate",str(self.course),"--input",str(self.bundle),
                "--rules",str(self.rules),"--audit-rate","0.25"]),0)
        path=Path(json.loads(buf.getvalue())["output"])
        queue=load(path/"review.json")
        by_id={r["ids"][0]:r for r in queue}
        for i,tag in enumerate(["专名疑写","缺稿","否定词"]):
            item=by_id[str(i)]
            self.assertIn(tag,item["labels"])
            self.assertEqual(item["priority"],"P0")
            loc=item["locations"][0]
            self.assertEqual(sha(Path(loc["file"])),loc["wav_sha256"])
            with wave.open(loc["file"]) as f:
                self.assertEqual(f.getnframes(),loc["end"]-loc["start"])
        self.assertTrue(by_id["0"]["agreement"])
        self.assertIn("独立模型不足",by_id["1"]["labels"])
        self.assertEqual(load(path/"report.json")["metrics"],{})
        second=collate(self.course,bundle=self.bundle,rules=self.rules,audit_rate=.25)
        self.assertEqual(queue,load(Path(second["output"])/"review.json"))

    def test_sampling(self):
        for n in range(16):
            self.append(*([str(n)]*3))
        write(self.bundle,self.data)
        result=collate(self.course,bundle=self.bundle,audit_rate=.25)
        self.assertEqual((result["queue"],result["sampled"]),(4,4))

    def test_shared_error_not_used_for_sampling(self):
        self.append("细语","细语","细语")
        write(self.bundle,self.data)
        refs=self.course/"configs/gold.json"
        write(refs,[dict(id="0",text="细雨")])
        result=collate(self.course,bundle=self.bundle,reference=refs,audit_rate=0)
        self.assertEqual(result["queue"],0)
        mismatch,=load(Path(result["output"])/"agreement-differences.json")
        self.assertEqual(mismatch["ids"],["0"])

    def test_split_and_join(self):
        self.append("甲","甲","甲")
        self.append("乙","乙","乙")
        self.data["streams"]["a"]["rows"]=[dict(part("whole",0,32000),text="甲乙")]
        write(self.bundle,self.data)
        ref=self.course/"configs/ref.json"
        write(ref,[dict(id="0",text="甲"),dict(id="1",text="乙")])
        result=collate(self.course,bundle=self.bundle,reference=ref)
        path=Path(result["output"])
        group,=load(path/"aligned.json")
        self.assertEqual(group["ids"],["0","1"])
        self.assertIn("切分不同",group["labels"])
        self.assertEqual(group["drafts"]["b"]["normalized"],"甲乙")
        self.assertEqual(load(path/"report.json")["metrics"]["all"]["a"]["cer"],0)

    def test_offsets_and_tracks(self):
        for i in range(4):
            self.append("听雨落窗","听雨落窗","听雨落窗")
        for r in self.data["streams"]["a"]["rows"]:
            r["start"]+=2000
            r["end"]+=2000
        self.data["streams"]["b"]["rows"][0]["audio"]="elsewhere"
        write(self.bundle,self.data)
        result=collate(self.course,bundle=self.bundle)
        self.assertEqual(result["issues"],1)
        groups=load(Path(result["output"])/"aligned.json")
        self.assertEqual(len(groups),4)
        self.assertIn("缺稿",groups[0]["labels"])
        self.assertIn("时间错位",groups[1]["labels"])
        self.assertIn("跨段重复",groups[2]["labels"])

    def test_empty_not_missing(self):
        self.append("",None,"雨水")
        write(self.bundle,self.data)
        ref=self.course/"configs/ref.json"
        write(ref,[dict(id="0",text="雨")]*2)
        result=collate(self.course,bundle=self.bundle,reference=ref)
        scores=load(Path(result["output"])/"report.json")["metrics"]["all"]
        self.assertEqual(scores["a"]["D"],1)
        self.assertEqual(scores["c"]["I"],1)
        self.assertNotIn("b",scores)
        self.assertEqual(result["references"],1)

    def test_conflicting_gold(self):
        with self.assertRaises(ValueError):
            references([dict(id="a",text="a"),dict(id="a",text="b")],{"a"})

    def test_edit_counts(self):
        self.assertEqual(edits("甲乙丙丁","戊乙丁"),dict(S=1,D=1,I=0,N=4))
        self.assertEqual(edits("甲","雨甲"),dict(S=0,D=0,I=1,N=1))
        self.assertEqual(normalize("ＡＢ！ 12，雨。"),"ab12雨")

    def test_rule_categories(self):
        rules=Rules(load(self.rules))
        for a,b,tag in [("雨，来了","雨来了","标点或格式"),("原来","园来","同音候选"),
                        ("嗯来了","来了","口语"),("三天","二天","数字"),
                        ("云先生","芸先生","专名"),("细雨落窗台","细雨落床台","引文"),
                        ("今天下雨明天放晴","今天","疑似漏句")]:
            self.assertIn(tag,rules.compare(a,b)["labels"])
