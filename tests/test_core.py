import io
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dharma_scribe.cli import main
from dharma_scribe.project import create, read_config, FOLDERS
from scripts.check_assets import inspect, LIMIT


class TestCourse(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="法音录 验收 ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = self.root / "课程 一"
        self.b = self.root / "课程 二"

    def call(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = main(list(map(str, args)))
        return code, out.getvalue()

    def test_independent_courses(self):
        self.a.mkdir()
        self.assertEqual(self.call("init", self.a)[0], 0)
        self.assertEqual(self.call("init", self.b, "--demo")[0], 0)
        a, b = map(read_config, (self.a, self.b))
        self.assertNotEqual(a["course_id"], b["course_id"])
        self.assertEqual(a["lessons"], [])
        self.assertEqual(len(b["lessons"]), 2)
        self.assertTrue((self.b / "indexes/demo.json").is_file())
        for course in (self.a, self.b):
            self.assertTrue(all((course / d).is_dir() for d in FOLDERS))

    def test_no_overwrite(self):
        create(self.a)
        cfg = self.a / "project.yaml"
        cfg.write_bytes(b"custom")
        self.assertEqual(self.call("init", self.a, "--demo")[0], 1)
        self.assertEqual(cfg.read_bytes(), b"custom")
        self.assertEqual(self.call("doctor", self.a)[0], 1)

    def test_nonempty_and_nested(self):
        self.a.mkdir()
        (self.a / "notes").touch()
        with self.assertRaises(ValueError):
            create(self.a)
        create(self.b)
        with self.assertRaises(ValueError):
            create(self.b / "nested")

    def test_software_boundary(self):
        (self.root / "src/dharma_scribe").mkdir(parents=True)
        (self.root / "pyproject.toml").touch()
        with self.assertRaises(ValueError):
            create(self.a)
        self.assertFalse(self.a.exists())

    @patch("dharma_scribe.doctor.shutil.which", return_value=None)
    @patch("dharma_scribe.doctor.importlib.util.find_spec", return_value=None)
    def test_offline(self, *_):
        create(self.a)
        code, result = self.call("doctor", self.a, "--models", self.b, "--fonts", self.b, "--json")
        self.assertEqual(code, 0)
        data = json.loads(result)
        for key in ("models", "fonts", "asr", "publishing", "audio", "devices"):
            self.assertEqual(data[key]["status"], "WARN")
        self.assertEqual(self.call("doctor", self.b)[0], 1)
        self.assertFalse(self.b.exists())

    def test_missing_folder(self):
        create(self.a)
        (self.a / "review").rmdir()
        self.assertEqual(self.call("doctor", self.a)[0], 1)

    def test_scanner(self):
        for name in ("m.pt", "out.sqlite3", "project.yaml", "f.zip", "a.wav", "sources/a.json"):
            self.assertTrue(inspect(name, b"x"))
        for data in (b"\0", b"D" + b":/data", b"token=" + b"x"*20, b"x"*(LIMIT+1)):
            self.assertTrue(inspect("demo.md", data))
        self.assertFalse(inspect("README.md", b"safe"))
