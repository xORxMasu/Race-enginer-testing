import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import app_updater
from app_updater import (
    version_key, valid_asset, select_update, validate_manifest,
    UpdateError, REPO, MANIFEST_ASSET, PATCH_ASSET, FULL_ASSET,
)


def asset(tag, name, digest="sha256:" + "a" * 64, size=13_200_000):
    return {
        "name": name,
        "browser_download_url": f"https://github.com/{REPO}/releases/download/{tag}/{name}",
        "digest": digest,
        "size": size,
    }


def release(tag, draft=False):
    return {"tag_name": tag, "draft": draft,
            "assets": [asset(tag, name) for name in
                       (MANIFEST_ASSET, FULL_ASSET, PATCH_ASSET)]}


class UpdateTests(unittest.TestCase):
    def test_beta_versions_ordered_numerically(self):
        self.assertLess(version_key("v0.8.0-beta"), version_key("v0.8.1-beta"))
        self.assertLess(version_key("v0.8.1-beta"), version_key("v0.8.1-beta.1"))
        self.assertLess(version_key("v0.8.1-beta.1"), version_key("v0.8.1"))
        self.assertIsNone(version_key("v0.8.1-beta;rm -rf"))

    def test_selects_latest_supported_update(self):
        found = select_update([
            release("v0.8.0-beta"), release("v0.8.2-beta", draft=True),
            release("v0.8.1-beta")], "0.8.0-beta")
        self.assertEqual(found["tag"], "v0.8.1-beta")
        self.assertIn(PATCH_ASSET, found["assets"])
        self.assertIsNone(select_update([release("v0.8.1-beta")], "0.8.1-beta"))

    def test_refuse_wrong_origin_or_checksum(self):
        self.assertTrue(valid_asset(
            asset("v0.8.0-beta", MANIFEST_ASSET)["browser_download_url"],
            "sha256:" + "a" * 64, 12345, "v0.8.0-beta", MANIFEST_ASSET))
        self.assertFalse(valid_asset(
            "https://bad.example/bad.zip",
            "sha256:" + "a" * 64, 12345, "v0.8.0-beta", FULL_ASSET))
        self.assertFalse(valid_asset(
            asset("v0.8.0-beta", FULL_ASSET)["browser_download_url"],
            "", 12345, "v0.8.0-beta", FULL_ASSET))

    def test_manifest_rejects_path_traversal(self):
        valid = {
            "schema": 1, "version": "0.8.1-beta", "base_version": "0.8.0-beta",
            "changed": ["RaceEngineer.exe"],
            "files": {"RaceEngineer.exe": {"sha256": "a" * 64, "size": 100}},
        }
        self.assertEqual(validate_manifest(valid, "0.8.1-beta"), valid)
        invalid = {**valid, "files": {"../RaceEngineer.exe": {"sha256": "a" * 64, "size": 100}}}
        with self.assertRaises(UpdateError):
            validate_manifest(invalid, "0.8.1-beta")

    def test_portable_executable_is_rejected_before_download(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "RaceEngineer.exe"
            exe.write_bytes(b"old portable exe")
            with patch.object(app_updater, "current_executable", return_value=exe):
                with self.assertRaises(UpdateError) as error:
                    app_updater.require_installed_application()
                self.assertIn(str(exe), str(error.exception))
                self.assertIn("Start Menu", str(error.exception))

    def test_valid_installer_in_custom_folder_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "My Custom Racing Tools"
            folder.mkdir()
            exe = folder / "RaceEngineer.exe"
            exe.write_bytes(b"application")
            (folder / "Uninstall.exe").write_bytes(b"uninstaller")
            (folder / MANIFEST_ASSET).write_text(
                json.dumps({"version": "0.8.2-beta", "schema": 1}), encoding="utf-8"
            )
            with patch.object(app_updater, "current_executable", return_value=exe):
                target, version = app_updater.require_installed_application()
                self.assertEqual(target, exe)
                self.assertEqual(version, "0.8.2-beta")

    def test_installer_never_renames_or_removes_installation(self):
        script = app_updater._INSTALL_SCRIPT
        self.assertIn("Copy-WithRetry", script)
        self.assertIn("$updatedFiles", script)
        self.assertIn("Get-FileDigest", script)
        self.assertIn("rollback", script.lower())
        self.assertNotIn("Move-Item -LiteralPath $install", script)
        self.assertNotIn("Remove-Item -LiteralPath $install", script)

    def test_unknown_version_rejected(self):
        with self.assertRaises(UpdateError):
            select_update([], "dev")


if __name__ == "__main__":
    unittest.main()
