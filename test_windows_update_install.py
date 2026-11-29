"""Exercise the actual detached PowerShell patch installer on Windows CI.

Uses a temporary fake Race Engineer installation, never the runner's real apps.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import zipfile

from app_updater import _INSTALL_SCRIPT


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run():
    if os.name != "nt":
        print("Windows installer smoke test skipped on non-Windows")
        return
    with tempfile.TemporaryDirectory(prefix="re-updater-smoke-", ignore_cleanup_errors=True) as temp:
        root = Path(temp)
        install = root / "Programs" / "RaceEngineer"
        updates = root / "updates"
        internals = install / "_internal"
        internals.mkdir(parents=True)
        updates.mkdir()
        target = install / "RaceEngineer.exe"
        # Both files are actual Windows executables and can be launched.
        shutil.copyfile(Path(os.environ["WINDIR"]) / "System32" / "whoami.exe", target)
        replacement = (Path(os.environ["WINDIR"]) / "System32" / "hostname.exe").read_bytes()
        old_exe = target.read_bytes()
        data_file = internals / "test-data.bin"
        data_file.write_bytes(b"old-content")
        (install / "Uninstall.exe").write_bytes(b"fake uninstaller")
        old_files = {
            "RaceEngineer.exe": {"sha256": sha(old_exe), "size": len(old_exe)},
            "_internal/test-data.bin": {"sha256": sha(b"old-content"), "size": len(b"old-content")},
        }
        original_manifest = {"schema": 1, "version": "0.8.5-beta", "base_version": "0.8.4-beta",
                             "files": old_files, "changed": list(old_files)}
        (install / "RaceEngineer-manifest.json").write_text(json.dumps(original_manifest), "utf-8")
        updated_files = {
            "RaceEngineer.exe": {"sha256": sha(replacement), "size": len(replacement)},
            "_internal/test-data.bin": {"sha256": sha(b"new-content"), "size": len(b"new-content")},
        }
        manifest = {"schema": 1, "version": "0.8.6-beta", "base_version": "0.8.5-beta",
                    "files": updated_files, "changed": list(updated_files)}
        manifest_path = updates / "RaceEngineer-manifest.json"
        manifest_path.write_text(json.dumps(manifest), "utf-8")
        archive = updates / "RaceEngineer-patch.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipped:
            zipped.writestr("RaceEngineer.exe", replacement)
            zipped.writestr("_internal/test-data.bin", b"new-content")
        script_dir = root / "installer-script"
        script_dir.mkdir()
        script = script_dir / "install.ps1"
        script.write_text(_INSTALL_SCRIPT, encoding="utf-8-sig")
        log = updates / "RaceEngineer-update-error.txt"
        command = [
            "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(script), "-ParentPid", "9999999", "-Target", str(target),
            "-Archive", str(archive), "-ManifestFile", str(manifest_path),
            "-Kind", "patch", "-LogFile", str(log),
        ]
        result = subprocess.run(command, cwd=str(script_dir), capture_output=True, text=True, timeout=90)
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert not log.exists(), log.read_text("utf-8-sig") if log.exists() else "unknown"
        assert target.read_bytes() == replacement, "Executable not replaced"
        assert data_file.read_bytes() == b"new-content", "Changed data file not replaced"
        assert (install / "Uninstall.exe").exists(), "Installer file was lost"
        assert json.loads((install / "RaceEngineer-manifest.json").read_text("utf-8"))["version"] == "0.8.6-beta"
        assert (updates / "rollback" / "RaceEngineer.exe").read_bytes() == old_exe
        print("PowerShell patch smoke succeeded: EXE + data updated in place; rollback retained")
        time.sleep(2)  # Windows can retain a launched EXE handle briefly.


if __name__ == "__main__":
    run()
