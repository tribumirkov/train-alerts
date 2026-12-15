import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from architecture import baseline, compare, measure, source


class Ratchet(unittest.TestCase):
    def test_boundaries(self):
        for code in [
            "from rn import api",
            "import rn.jobs",
            "from .db import Account",
            "import httpx",
            "from . import static",
            "import importlib as i",
            "__import__('rn.api')",
            "pass # noqa",
        ]:
            with self.subTest(code=code):
                self.assertTrue(measure({"api/rn/core.py": code})[1])
        errors = measure(
            {
                "api/rn/core.py": "from . import api",
                "api/rn/api.py": "from . import core",
            }
        )[1]
        self.assertIn("cycle:", str(errors))
        for name, code in [
            ("Core", "import SwiftUI"),
            ("Lab", "import StoreKit"),
            ("Lab", "Client.shared"),
            ("Production", "URLSession.shared"),
        ]:
            self.assertTrue(measure({f"ios/{name}/X.swift": code})[1])

    def test_ratchet(self):
        def debt(lines, fn="test", label=""):
            return measure({"api/rn/core.py": f"def {fn}():\n" + "  pass\n" * lines + label})[0]

        base = debt(90)
        self.assertFalse(list(compare(base, base)))
        self.assertFalse(list(compare(base, debt(89))))
        self.assertFalse(list(compare(base, {})))
        for changed in [debt(91), debt(90, label="#changed"), debt(88, "new")]:
            self.assertTrue(list(compare(base, changed)))
        self.assertTrue(list(compare({}, base)))

    def test_git_sources(self):
        def run(*args):
            return subprocess.check_output(["git", *args]).decode().strip()

        home = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                run("init", "-q", "-b", "main")
                run("config", "user.name", "Test")
                run("config", "user.email", "test@example.invalid")
                d = Path("api/rn")
                d.mkdir(parents=True)
                (d / "core.py").write_text("pass")
                run("add", ".")
                run("-c", "commit.gpgsign=false", "commit", "-qm", "base")
                base = run("rev-parse", "HEAD")
                run("switch", "-qc", "topic")
                (d / "core.py").write_text("import rn.api")
                run("add", ".")
                (d / "new.py").write_text("pass")
                self.assertEqual(baseline("main"), base)
                self.assertEqual(source(base), {"api/rn/core.py": "pass"})
                self.assertEqual(len(measure(source())[1]), 2)
                with self.assertRaises(subprocess.CalledProcessError):
                    baseline("unknown")
            finally:
                os.chdir(home)


if __name__ == "__main__":
    unittest.main()
