import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from release_packaging import build


class ReleasePackagingTests(unittest.TestCase):
    def test_first_installed_build_and_delta(self):
        with tempfile.TemporaryDirectory() as rootdir:
            root = Path(rootdir)
            app = root / "build"
            app.mkdir()
            (app / "RaceEngineer.exe").write_bytes(b"exe-v1")
            internal = app / "_internal"
            internal.mkdir()
            (internal / "library.dll").write_bytes(b"unchanged library")
            (internal / "changed.dll").write_bytes(b"before")
            old_out = root / "old"
            build(app, old_out, "0.8.0-beta")
            prior_manifest = json.loads((old_out / "RaceEngineer-manifest.json").read_text("utf-8"))
            self.assertIsNone(prior_manifest["base_version"])
            self.assertEqual(len(prior_manifest["changed"]), 3)
            (app / "RaceEngineer.exe").write_bytes(b"exe-v2")
            (internal / "changed.dll").write_bytes(b"after")
            next_out = root / "next"
            build(app, next_out, "0.8.1-beta",
                  old_out / "RaceEngineer-manifest.json", "0.8.0-beta")
            manifest = json.loads((next_out / "RaceEngineer-manifest.json").read_text("utf-8"))
            self.assertEqual(manifest["base_version"], "0.8.0-beta")
            self.assertEqual(set(manifest["changed"]),
                             {"RaceEngineer.exe", "_internal/changed.dll"})
            with zipfile.ZipFile(next_out / "RaceEngineer-patch.zip") as zf:
                self.assertEqual(set(zf.namelist()), set(manifest["changed"]))
            with zipfile.ZipFile(next_out / "RaceEngineer-full.zip") as zf:
                self.assertEqual(set(zf.namelist()), set(manifest["files"]))


if __name__ == "__main__":
    unittest.main()
