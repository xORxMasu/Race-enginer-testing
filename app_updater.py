"""Opt-in GitHub release updater for the frozen Windows Race Engineer executable.

Checks the official repository's prereleases, downloads only the exact
RaceEngineer.exe release asset, and requires GitHub's sha256 asset digest.
The update is staged beside the running executable and installed after exit
by a detached PowerShell process. No installer or extra dependencies needed.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

REPO = "xORxMasu/Race-enginer-testing"
RELEASES_API = "https://api.github.com/repos/" + REPO + "/releases?per_page=20"
RELEASES_PAGE = "https://github.com/" + REPO + "/releases"
ASSET_NAME = "RaceEngineer.exe"
MAX_BYTES = 90 * 1024 * 1024


class UpdateError(RuntimeError):
    pass


def version_key(value):
    """Only compare known numeric beta versions; no arbitrary remote tags."""
    v = str(value).removeprefix("v")
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-beta(?:\.(\d+))?)?", v)
    if not match:
        return None
    major, minor, patch, beta_n = match.groups()
    # A final release ranks after a prerelease with matching numeric version.
    stable = "-beta" not in v
    return tuple(map(int, (major, minor, patch))) + (1 if stable else 0, int(beta_n or 0))


def select_update(releases, current_version):
    current_key = version_key(current_version)
    if current_key is None:
        raise UpdateError("This build has an unrecognized version tag.")
    selected = None
    for release in releases:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        tag = release.get("tag_name")
        key = version_key(tag)
        if key is None or key <= current_key:
            continue
        for asset in release.get("assets", ()):
            if asset.get("name") != ASSET_NAME:
                continue
            url = str(asset.get("browser_download_url", ""))
            digest = str(asset.get("digest", ""))
            size = asset.get("size")
            if not valid_asset(url, digest, size, tag):
                continue
            item = {"tag": tag, "url": url, "sha256": digest.split(":", 1)[1].lower(), "size": size}
            if selected is None or key > selected[0]:
                selected = (key, item)
    return selected[1] if selected else None


def valid_asset(url, digest, size, tag):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "github.com":
        return False
    if parsed.query or parsed.fragment or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        return False
    if not isinstance(size, int) or not 10_000 <= size <= MAX_BYTES:
        return False
    expected = f"/{REPO}/releases/download/{tag}/{ASSET_NAME}"
    return parsed.path == expected


def get_update(current_version):
    req = urllib.request.Request(
        RELEASES_API,
        headers={"User-Agent": "RaceEngineer/" + current_version,
                 "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            releases = json.load(response)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        raise UpdateError("Could not check GitHub releases. " + str(exc)) from exc
    if not isinstance(releases, list):
        raise UpdateError("GitHub release API returned an unexpected response.")
    return select_update(releases, current_version)


def current_executable():
    if os.name != "nt" or not getattr(sys, "frozen", False):
        raise UpdateError("Automatic install works only from the packaged Windows RaceEngineer.exe.")
    target = Path(sys.executable).resolve()
    if target.suffix.lower() != ".exe":
        raise UpdateError("The application path is not a Windows .exe.")
    return target


def download_verified(update, progress=None):
    """Downloads to same directory as current exe, ready for replacement."""
    target = current_executable()
    staging_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RaceEngineer" / "updates"
    staging_dir.mkdir(parents=True, exist_ok=True)
    staged = staging_dir / "RaceEngineer.update.exe"
    try:
        req = urllib.request.Request(
            update["url"], headers={"User-Agent": "RaceEngineer-Updater/1"}
        )
        digest = hashlib.sha256()
        total = 0
        with urllib.request.urlopen(req, timeout=40) as response, staged.open("wb") as output:
            # urllib can follow Github's asset CDN redirects, but the requested
            # origin is pinned to the canonical Github asset URL.
            while True:
                block = response.read(262144)
                if not block:
                    break
                total += len(block)
                if total > MAX_BYTES or total > update["size"]:
                    raise UpdateError("Downloaded file exceeds the expected size.")
                digest.update(block)
                output.write(block)
                if progress:
                    progress(min(100, int(total * 100 / update["size"])))
        if total != update["size"] or digest.hexdigest().lower() != update["sha256"]:
            raise UpdateError("Download checksum or size did not match GitHub's release metadata.")
        return staged
    except Exception as exc:
        try:
            staged.unlink(missing_ok=True)
        except OSError:
            pass
        if isinstance(exc, UpdateError):
            raise
        raise UpdateError(f"Could not download or save update: {exc}") from exc


# The installer is intentionally narrow and only acts on the two fixed file paths.
# It waits for the running process to exit, saves the previous exe as a backup,
# installs the verified staged file, then starts the replacement. On failed
# replacement it restores the backup and leaves a readable error log.
_INSTALL_SCRIPT = r'''
param(
    [Parameter(Mandatory=$true)][int]$ParentPid,
    [Parameter(Mandatory=$true)][string]$Target,
    [Parameter(Mandatory=$true)][string]$Staged,
    [Parameter(Mandatory=$true)][string]$LogFile
)
$ErrorActionPreference = "Stop"
$backup = "$Target.previous"
try {
    try { Wait-Process -Id $ParentPid -Timeout 90 -ErrorAction SilentlyContinue } catch {}
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Force }
            Move-Item -LiteralPath $Target -Destination $backup -ErrorAction Stop
            break
        } catch {
            if ($attempt -eq 29) { throw }
            Start-Sleep -Seconds 1
        }
    }
    try {
        Move-Item -LiteralPath $Staged -Destination $Target -ErrorAction Stop
        Start-Process -FilePath $Target -WorkingDirectory (Split-Path -Parent $Target)
    } catch {
        if (Test-Path -LiteralPath $Target) { Remove-Item -LiteralPath $Target -Force }
        if (Test-Path -LiteralPath $backup) {
            Move-Item -LiteralPath $backup -Destination $Target -Force
        }
        throw
    }
} catch {
    ("Update failed: " + $_.Exception.Message) | Out-File -LiteralPath $LogFile -Encoding utf8
}
'''


def launch_install(staged):
    target = current_executable()
    staged = Path(staged).resolve()
    staging_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RaceEngineer" / "updates"
    if staged != (staging_dir / "RaceEngineer.update.exe").resolve() or not staged.is_file():
        raise UpdateError("Cannot install an unexpected update file.")
    script_dir = Path(tempfile.mkdtemp(prefix="race-engineer-update-"))
    script = script_dir / "install.ps1"
    script.write_text(_INSTALL_SCRIPT, encoding="utf-8-sig")
    log_file = staging_dir / "RaceEngineer-update-error.txt"
    try:
        subprocess.Popen(
            [
                "powershell.exe", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-File", str(script),
                "-ParentPid", str(os.getpid()),
                "-Target", str(target), "-Staged", str(staged),
                "-LogFile", str(log_file),
            ],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True,
        )
    except OSError as exc:
        raise UpdateError("Could not launch the Windows updater: " + str(exc)) from exc
