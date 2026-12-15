import json
import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

import artifacts


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.revision = "a" * 40
        self.make_apps()

    def make_apps(self, platform="iPhoneSimulator", mode=0o755, bundle=None, devices=(1,)):
        hashes = {}
        for filename, (name, identifier) in artifacts.APPS.items():
            path = self.root / filename
            info = {
                "CFBundleIdentifier": bundle or identifier,
                "CFBundleSupportedPlatforms": [platform],
                "UIDeviceFamily": list(devices),
                "CFBundleExecutable": name,
            }
            with ZipFile(path, "w") as archive:
                archive.writestr(name + ".app/Info.plist", plistlib.dumps(info))
                binary = ZipInfo(f"{name}.app/{name}")
                binary.external_attr = mode << 16
                archive.writestr(binary, b"simulated")
            hashes[filename] = artifacts.checksum(path)
        (self.root / "build.json").write_text(
            json.dumps({"source": self.revision, "sha256": hashes})
        )

    def test_exact_commit(self):
        artifacts.validate(self.root, self.revision)
        with self.assertRaisesRegex(ValueError, "commit"):
            artifacts.validate(self.root, "b" * 40)

    def test_changed_download(self):
        (self.root / next(iter(artifacts.APPS))).write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "checksum"):
            artifacts.validate(self.root, self.revision)

    def test_platform_and_identity(self):
        for changes in ({"platform": "iPhoneOS"}, {"bundle": "example.wrong"}):
            self.make_apps(**changes)
            with self.assertRaisesRegex(ValueError, "platform or bundle"):
                artifacts.validate(self.root, self.revision)

    def test_unintended_ipad_support(self):
        self.make_apps(devices=(1, 2))
        with self.assertRaisesRegex(ValueError, "iPhone-only"):
            artifacts.validate(self.root, self.revision)

    def test_non_executable(self):
        self.make_apps(mode=0o644)
        with self.assertRaisesRegex(ValueError, "permissions"):
            artifacts.validate(self.root, self.revision)

    @patch("builtins.print")
    @patch.object(subprocess, "run")
    @patch.object(artifacts, "output")
    def test_failed_or_absent_run_never_downloads(self, output, run, _print):
        for result in (
            [],
            [
                {
                    "databaseId": 1,
                    "url": "test",
                    "headSha": self.revision,
                    "status": "completed",
                    "conclusion": "failure",
                }
            ],
        ):
            output.side_effect = ["", self.revision, json.dumps(result)]
            with self.assertRaises(ValueError):
                artifacts.fetch()
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
