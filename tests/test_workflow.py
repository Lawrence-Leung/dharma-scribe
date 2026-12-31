from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
import os
import shutil
import tempfile
import unittest

from dharma_scribe import audio, presets, simulation, workflow
from dharma_scribe.artifacts import load, sha
from dharma_scribe.project import create
from scripts.rehearse import ORDER, call, compare


def identity(root):
    return {p.relative_to(root):(p.stat().st_mtime_ns,sha(p)) for p in root.rglob("*") if p.is_file()}


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"短课 A"

    def test_guide_contract(self):
        names=workflow.guide(None).splitlines()
        self.assertEqual(len(names),10)
        self.assertCountEqual(names,["dharma-"+k for k in ["scribe",*ORDER]])
        for name in names:
            text=workflow.guide(name)
            self.assertTrue(text.startswith("---\nname: "+name+"\ndescription: "))
            for heading in ("输入","命令","输出与验收","人工判断","异常恢复","虚构微型课演练"):
                self.assertIn("## "+heading+"\n",text)
            self.assertIn("workflow status",text)

    def test_readonly(self):
        course=create(self.root)
        before=identity(course)
        self.assertEqual(workflow.status(course)["next"]["action"],"inventory")
        self.assertEqual(presets.settings(course)["preset"],"blank")
        self.assertEqual(identity(course),before)
        self.assertFalse(list((course/"review").iterdir()))

    def test_paired_overrides(self):
        course=create(self.root,preset="paired")
        settings=presets.settings(course)
        self.assertEqual(settings["tracks"],["course","meditation"])
        self.assertTrue(settings["sections"]["audio"]["effective"]["clips"])
        self.assertTrue(settings["sections"]["editorial"]["effective"]["verse_lines"])
        file=course/"configs/audio.json"
        file.write_text('{"target": 12}',encoding="utf8")
        options=dict(course=course,clips=False)
        presets.apply(audio.inventory,options)
        self.assertEqual(options,dict(course=course,clips=False,target=12,overlap=0))
        saved=presets.snapshot(course,"audio",clips=False)
        self.assertEqual(saved,dict(preset="paired",overrides={"target":12},invocation={"clips":False}))
        file.write_text('{"clip": true}',encoding="utf8")
        with self.assertRaises(ValueError):
            presets.settings(course)

    def test_no_simulation_for_external_audio(self):
        part=dict(lesson="L01",track="talk",start=0,end=35200,wav_sha256="wrong")
        with self.assertRaises(ValueError):
            simulation.verify({},[part])
        with self.assertRaises(ValueError):
            simulation.verify({"synthetic":"rain-v1"},[part])
        with self.assertRaises(ValueError):
            simulation.infer(part,"para",b"unexpected")
        with self.assertRaises(ValueError):
            create(self.root,demo=True,preset="paired")
        self.assertFalse(self.root.exists())

    @unittest.skipUnless(audio.decoder() and find_spec("numpy"),"needs FFmpeg and NumPy")
    def test_documented_handoffs_and_damage(self):
        with redirect_stdout(StringIO()):
            compare(self.root)
        with self.assertRaises(FileExistsError):
            compare(self.root)
        course=self.root/"操作说明"
        before=identity(course)
        self.assertEqual(workflow.status(course)["next"]["action"],"complete")
        self.assertEqual(identity(course),before)
        old=course/"dist/publish-old"
        old.mkdir()
        os.utime(old,(1000000000,1000000000))
        state=workflow.status(course)
        self.assertIn("dist/publish-old",state["incomplete"])
        self.assertEqual(state["next"]["action"],"complete")
        run=next((course/"runs").glob("transcribe-*"))
        self.assertEqual(load(run/"plan.json")["settings"]["preset"],"single")
        next((run/"results").glob("*.json")).write_text("{}",encoding="utf8")
        state=workflow.status(course)
        self.assertEqual(state["next"]["action"],"resume")
        self.assertEqual(state["next"]["run"],run.relative_to(course).as_posix())
        self.assertEqual(sum(r["damaged"] for r in state["runs"]),1)
        shutil.copytree(run,run.with_name("transcribe-copy"))
        state=workflow.status(course)
        self.assertEqual(state["next"]["action"],"inspect")
        self.assertTrue(state["next"]["manual"])

        # An alternate desk must never silently import submissions from main.
        col=course/state["artifacts"]["collation"]["path"]
        conf=course/"configs/review.json"
        conf.write_text('{"desk": "pilot"}',encoding="utf8")
        edit=["edit","prepare",str(course),"--collation",str(col)]
        self.assertIsNone(call(edit)["desk"])
        shutil.copyfile(course/"review/main.sqlite3",course/"review/pilot.sqlite3")
        self.assertEqual(call(edit)["desk"],"pilot")
        self.assertEqual(call(edit+["--desk","main"])["desk"],"main")
