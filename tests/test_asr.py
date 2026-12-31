import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dharma_scribe.artifacts import write, load
from dharma_scribe.asr import jobs, planning, models
from dharma_scribe.audio import wav_bytes
from dharma_scribe.project import create, read_config


class FixtureEngine:
    def __init__(self, key, folder, device):
        self.key=key

    def infer(self, data, terms):
        return dict(raw={"text":"窗台上的雨"},seconds=0.1,peak_mib=0)


class JobTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.course = create(self.root/"课程 甲")
        self.index = self.course/"indexes"/"audio"
        self.glossary = self.course/"glossary"/"demo"
        for path in [self.index,self.glossary]:
            path.mkdir()
            write(path/"manifest.json",{"summary":dict(course_id=read_config(self.course)["course_id"],
                                                      issues=0,source=tmp.name,segments=2)})
        wav = wav_bytes(bytes(640))
        (self.index/"sample.wav").write_bytes(wav)
        write(self.index/"segments.json",[dict(id=str(i),audio=str(i),file="sample.wav",
              wav_sha256=hashlib.sha256(wav).hexdigest()) for i in (1,2)])
        write(self.index/"inventory.json",[dict(id=str(i),lesson=str(i),track="talk",path="sample.wav",
                                                 sha256="unused") for i in (1,2)])
        write(self.glossary/"prompts.json",{k:dict(nano=dict(hotwords=v),seaco=dict(hotword=" ".join(v)))
                  for k,v in [("*",["云"]),("1",["云","雨"])]})
        self.args = dict(course=self.course,index=self.index,glossary=self.glossary)
        for mock in (patch.object(jobs.engine,"Engine",FixtureEngine),
                     patch.object(jobs,"versions",return_value={"fixture":"1"}),
                     patch.object(models,"verify",return_value={"issues":0})):
            mock.start()
            self.addCleanup(mock.stop)

    def test_triple_and_idempotency(self):
        first=jobs.transcribe(**self.args,models_dir=self.root,limit=2)
        run=Path(first["output"])
        self.assertEqual(first["states"]["pending"],4)
        before=jobs.target(run,1).stat().st_mtime_ns
        saved=jobs.execute(run,self.root)
        self.assertEqual(saved["states"]["success"],6)
        self.assertEqual(load(jobs.target(run,1))["terms"],["云"])
        self.assertEqual(load(jobs.target(run,3))["terms"],["云","雨"])
        self.assertEqual(load(jobs.target(run,5))["terms"],["云","雨"])
        jobs.target(run,4).write_bytes(b"bad")
        jobs.target(run,6).unlink()
        self.assertEqual(jobs.execute(run,self.root)["states"]["success"],6)
        self.assertEqual(before,jobs.target(run,1).stat().st_mtime_ns)
        self.assertEqual(len(list((run/"history").glob("*.json"))),1)
        with patch.object(FixtureEngine,"infer",side_effect=AssertionError):
            self.assertEqual(jobs.execute(run,self.root)["issues"],0)

    def test_interruption_and_retry(self):
        run=Path(jobs.prepare(**self.args,profile="seaco-two")["output"])
        with patch.object(FixtureEngine,"infer",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                jobs.execute(run,self.root)
        self.assertEqual(jobs.status(run)["states"]["running"],1)
        with patch.object(FixtureEngine,"infer",side_effect=ValueError("retry")):
            self.assertEqual(jobs.execute(run,self.root,limit=1)["states"]["failed"],1)
        self.assertEqual(jobs.execute(run,self.root)["states"]["success"],2)

    def test_changed_audio(self):
        run=Path(jobs.prepare(**self.args,profile="nano-global")["output"])
        (self.index/"sample.wav").write_bytes(b"bad")
        self.assertEqual(jobs.execute(run,self.root)["issues"],2)
        self.assertFalse(list((run/"results").iterdir()))

    def test_lock_and_plan(self):
        run=Path(jobs.prepare(**self.args)["output"])
        with jobs.writer(run):
            with self.assertRaises(RuntimeError):
                jobs.execute(run,self.root)
        (run/"plan.json").write_text("{}","utf8")
        with self.assertRaises(ValueError):
            jobs.execute(run,self.root)

    def test_sampling(self):
        r1=Path(jobs.prepare(**self.args,count=1)["output"])
        r2=Path(jobs.prepare(**self.args,count=1)["output"])
        self.assertEqual(load(r1/"plan.json"),load(r2/"plan.json"))
        self.assertEqual(jobs.execute(r1,self.root,benchmark=True)["states"]["success"],3)
        with self.assertRaises(ValueError):
            jobs.prepare(**self.args,count=3)

    def test_pause_then_resume(self):
        run=Path(jobs.prepare(**self.args)["output"])
        jobs.execute(run,self.root,limit=1)
        flag=run/"pause.request"
        flag.touch()
        self.assertEqual(jobs.execute(run,self.root)["states"]["pending"],5)
        from dharma_scribe.workflow import status
        self.assertEqual(status(self.course)["next"]["action"],"paused")
        flag.unlink()
        self.assertEqual(jobs.execute(run,self.root)["states"]["success"],6)

    def test_disk_full(self):
        import errno
        run=Path(jobs.prepare(**self.args)["output"])
        jobs.execute(run,self.root,limit=1)
        existing=jobs.target(run,1).read_bytes()
        with patch.object(jobs,"write",side_effect=OSError(errno.ENOSPC,"disk full")):
            result=jobs.execute(run,self.root)
        self.assertEqual(result["states"],dict(success=1,failed=1,pending=4,running=0))
        self.assertFalse(jobs.target(run,2).exists())
        self.assertEqual(jobs.execute(run,self.root)["states"]["success"],6)
        self.assertEqual(existing,jobs.target(run,1).read_bytes())

    def test_segment_terms(self):
        path=self.root/"terms.json"
        write(path,{"1":["云","雷"],"2":["云"]})
        run=Path(jobs.prepare(**self.args,segment_terms=path)["output"])
        path.write_text("{}",encoding="utf8")
        self.assertEqual(jobs.execute(run,self.root)["states"]["success"],6)
        for seq in range(1,7):
            words=load(jobs.target(run,seq))["terms"]
            self.assertEqual(words,["云","雷"] if seq in (3,5) else ["云"])
        for data in ({},{"1":["雨"],"2":["云"]},{"1":["云","云"],"2":["云"]}):
            path.write_text(json.dumps(data),encoding="utf8")
            with self.assertRaises(ValueError):
                jobs.prepare(**self.args,segment_terms=path)

    def test_path(self):
        with self.assertRaises(ValueError):
            planning.under(self.index,"../other")


class ModelTests(unittest.TestCase):
    def test_registry(self):
        for model in models.REGISTRY.values():
            for f in model["files"].values():
                self.assertRegex(f["revision"],r"^[a-f0-9]{40}$")
                self.assertRegex(f["sha256"],r"^[a-f0-9]{64}$")

    def test_download_and_verify(self):
        data=b"fixture"
        spec=dict(url="https://example.invalid",files={"weights":dict(size=len(data),
                 revision="fixed",sha256=hashlib.sha256(data).hexdigest())})
        with TemporaryDirectory() as tmp, patch.dict(models.REGISTRY,{"nano":spec},clear=True), \
                patch.object(models,"urlopen",return_value=io.BytesIO(data)) as get:
            self.assertEqual(models.verify(tmp)["issues"],1)
            with self.assertRaises(ValueError):
                models.download(tmp)
            get.assert_not_called()
            self.assertEqual(models.download(tmp,accept_license=True)["issues"],0)
            self.assertEqual(models.download(tmp,accept_license=True)["issues"],0)
            get.assert_called_once()
            damaged=Path(tmp)/"nano/weights"
            damaged.write_bytes(b"invalid")
            self.assertEqual(models.verify(tmp)["problems"][0]["reason"],"sha256")
            with self.assertRaises(ValueError):
                models.download(tmp,accept_license=True)
            self.assertEqual(damaged.read_bytes(),b"invalid")
