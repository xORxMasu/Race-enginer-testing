import unittest
import os
from pathlib import Path
from unittest.mock import patch
import app_updater
from app_updater import (
    version_key, valid_asset, select_update, UpdateError,
    REPO, ASSET_NAME,
)


def asset(tag, digest="sha256:" + "a" * 64, size=13_200_000):
    return {
        "name": ASSET_NAME,
        "browser_download_url": f"https://github.com/{REPO}/releases/download/{tag}/{ASSET_NAME}",
        "digest": digest,
        "size": size,
    }


class UpdateTests(unittest.TestCase):
    def test_beta_versions_ordered_numerically(self):
        self.assertLess(version_key("v0.7.3-beta"), version_key("v0.7.4-beta"))
        self.assertLess(version_key("v0.7.4-beta"), version_key("v0.7.4-beta.1"))
        self.assertLess(version_key("v0.7.4-beta.1"), version_key("v0.7.4"))
        self.assertIsNone(version_key("v0.7.4-beta;rm -rf"))

    def test_select_highest_newer_verified_release(self):
        options = [
            {"tag_name": "v0.7.4-beta", "draft": False, "assets": [asset("v0.7.4-beta")]},
            {"tag_name": "v0.7.3-beta", "draft": False, "assets": [asset("v0.7.3-beta")]},
            {"tag_name": "v0.8.0-beta", "draft": True, "assets": [asset("v0.8.0-beta")]},
            {"tag_name": "v0.7.5-beta", "draft": False, "assets": [asset("v0.7.5-beta")]},
        ]
        update = select_update(options, "0.7.3-beta")
        self.assertEqual(update["tag"], "v0.7.5-beta")
        self.assertIsNone(select_update(options, "0.7.5-beta"))

    def test_refuse_unverified_or_wrong_origin(self):
        self.assertTrue(valid_asset(asset("v0.7.4-beta")["browser_download_url"],
                                    "sha256:" + "a" * 64, 12345, "v0.7.4-beta"))
        self.assertFalse(valid_asset(
            "https://not-github.example/installer.exe",
            "sha256:" + "a" * 64, 12345, "v0.7.4-beta",
        ))
        self.assertFalse(valid_asset(
            asset("v0.7.4-beta")["browser_download_url"],
            "", 12345, "v0.7.4-beta",
        ))
        self.assertFalse(valid_asset(
            asset("v0.7.4-beta")["browser_download_url"],
            "sha256:" + "a" * 64, 1_000_000_000, "v0.7.4-beta",
        ))

    def test_windows_renamed_download_allowed(self):
        # Windows often saves a second copy as RaceEngineer (1).exe.
        with patch.object(app_updater.os, "name", "nt"), \\
             patch.object(app_updater.sys, "frozen", True, create=True), \\
             patch.object(app_updater.sys, "executable", "C:/Users/Test/Downloads/RaceEngineer (1).exe"):
            self.assertEqual(app_updater.current_executable().name, "RaceEngineer (1).exe")

    def test_non_exe_path_rejected(self):
        with patch.object(app_updater.os, "name", "nt"), \\
             patch.object(app_updater.sys, "frozen", True, create=True), \\
             patch.object(app_updater.sys, "executable", "C:/Users/Test/Desktop/readme.txt"):
            with self.assertRaises(UpdateError):
                app_updater.current_executable()

    def test_reject_unknown_local_version(self):
        with self.assertRaises(UpdateError):
            select_update([], "development")


if __name__ == "__main__":
    unittest.main()
