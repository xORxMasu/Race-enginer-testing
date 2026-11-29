"""Opt-in installed Race Engineer updates from official GitHub releases.

Full install uses PyInstaller onedir and NSIS (no per-launch extraction).
Later updates download a verified per-file patch when the installed manifest is
the exact base; older versions fall back to a verified full onedir archive.
A detached Windows PowerShell helper installs files after Race Engineer exits.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse

REPO = "xORxMasu/Race-enginer-testing"
RELEASES_API = "https://api.github.com/repos/" + REPO + "/releases?per_page=20"
RELEASES_PAGE = "https://github.com/" + REPO + "/releases"
ASSET_NAME = "RaceEngineer.exe"
MANIFEST_ASSET = "RaceEngineer-manifest.json"
FULL_ASSET = "RaceEngineer-full.zip"
PATCH_ASSET = "RaceEngineer-patch.zip"
MAX_BYTES = 250 * 1024 * 1024
MAX_FILES = 2500


class UpdateError(RuntimeError):
    pass


def version_key(value):
    v = str(value).removeprefix("v")
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-beta(?:\.(\d+))?)?", v)
    if not m:
        return None
    a, b, c, beta = m.groups()
    return (int(a), int(b), int(c), 1 if "-beta" not in v else 0, int(beta or 0))


def valid_asset(url, digest, size, tag, name):
    parsed = urlparse(url)
    return (
        parsed.scheme == "https" and parsed.netloc == "github.com"
        and not parsed.query and not parsed.fragment
        and parsed.path == f"/{REPO}/releases/download/{tag}/{name}"
        and bool(re.fullmatch(r"sha256:[a-fA-F0-9]{64}", str(digest)))
        and isinstance(size, int) and 16 <= size <= MAX_BYTES
    )


def select_update(releases, current_version):
    key = version_key(current_version)
    if key is None:
        raise UpdateError("Current version is not a supported release.")
    choices = []
    for release in releases:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        tag = str(release.get("tag_name", ""))
        release_key = version_key(tag)
        if release_key is None or release_key <= key:
            continue
        assets = {}
        for asset in release.get("assets", ()):
            name = asset.get("name")
            if name not in (MANIFEST_ASSET, FULL_ASSET, PATCH_ASSET):
                continue
            url, checksum, size = (
                asset.get("browser_download_url"), asset.get("digest"), asset.get("size")
            )
            if valid_asset(url, checksum, size, tag, name):
                assets[name] = {"url": url, "sha256": checksum.split(":", 1)[1].lower(), "size": size}
        if MANIFEST_ASSET in assets and FULL_ASSET in assets:
            choices.append((release_key, {"tag": tag, "assets": assets}))
    return max(choices, key=lambda item: item[0])[1] if choices else None


def get_update(current_version):
    req = urllib.request.Request(
        RELEASES_API,
        headers={"User-Agent": "RaceEngineer/" + current_version,
                 "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            releases = json.load(response)
    except Exception as exc:
        raise UpdateError(f"Couldn't check GitHub releases: {exc}") from exc
    if not isinstance(releases, list):
        raise UpdateError("Unexpected GitHub release response.")
    return select_update(releases, current_version)


def current_executable():
    if os.name != "nt" or not getattr(sys, "frozen", False):
        raise UpdateError("Updates require the installed Windows release.")
    target = Path(sys.executable).resolve()
    if target.suffix.lower() != ".exe":
        raise UpdateError("The app is not running from an executable.")
    return target


def require_installed_application():
    """Allow any installer-selected directory, but never update a loose EXE.

    The Windows installer lays down both an uninstaller and a release manifest.
    A standalone PyInstaller file in Downloads is not an installed application
    and must never trigger a recursive replacement of its parent folder.
    """
    target = current_executable()
    manifest_path = target.parent / MANIFEST_ASSET
    uninstaller = target.parent / "Uninstall.exe"
    if not manifest_path.is_file() or not uninstaller.is_file():
        raise UpdateError(
            "This copy of Race Engineer is running outside the Windows installation.\n\n"
            f"Running file: {target}\n\n"
            "Open Race Engineer from the Windows Start Menu instead. "
            "If it is not installed, run RaceEngineer-Setup.exe from the "
            "official GitHub Releases page once."
        )
    try:
        data = json.loads(manifest_path.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise UpdateError("The installed application's update manifest is unreadable.") from exc
    version = data.get("version") if isinstance(data, dict) else None
    if version_key(version) is None:
        raise UpdateError("Installed update manifest contains an invalid version.")
    return target, version


def installed_version():
    _, version = require_installed_application()
    return version


def _valid_path(name):
    p = Path(name.replace("\\", "/"))
    parts = name.replace("\\", "/").split("/")
    return (
        bool(name) and len(name) < 260 and not name.startswith(("/", "\\"))
        and all(part not in ("", ".", "..") for part in parts)
        and ":" not in name and "\x00" not in name
        and not p.is_absolute()
    )


def validate_manifest(manifest, release_version):
    if not isinstance(manifest, dict) or manifest.get("schema") != 1:
        raise UpdateError("Invalid release manifest schema.")
    if manifest.get("version") != release_version:
        raise UpdateError("Manifest version differs from release tag.")
    files = manifest.get("files")
    changed = manifest.get("changed")
    if not isinstance(files, dict) or not isinstance(changed, list):
        raise UpdateError("Incomplete file manifest.")
    if not 1 <= len(files) <= MAX_FILES or "RaceEngineer.exe" not in files:
        raise UpdateError("Invalid number of application files.")
    for path, meta in files.items():
        if not _valid_path(path) or not isinstance(meta, dict):
            raise UpdateError("Unsafe application file path.")
        if not re.fullmatch(r"[0-9a-f]{64}", str(meta.get("sha256", ""))):
            raise UpdateError("Missing per-file checksum.")
        if not isinstance(meta.get("size"), int) or meta["size"] < 0:
            raise UpdateError("Invalid file size.")
    if len(changed) != len(set(changed)) or any(name not in files for name in changed):
        raise UpdateError("Invalid patch file list.")
    return manifest


def _fetch_asset(asset, path, progress=None):
    digest = hashlib.sha256()
    total = 0
    req = urllib.request.Request(
        asset["url"], headers={"User-Agent": "RaceEngineer-Updater/2"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as response, path.open("wb") as out:
            while True:
                block = response.read(256 * 1024)
                if not block:
                    break
                total += len(block)
                if total > asset["size"] or total > MAX_BYTES:
                    raise UpdateError("Update asset exceeds its published size.")
                digest.update(block)
                out.write(block)
                if progress:
                    progress(min(100, int(total * 100 / asset["size"])))
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise UpdateError(f"Download failed: {exc}") from exc
    if total != asset["size"] or digest.hexdigest() != asset["sha256"]:
        path.unlink(missing_ok=True)
        raise UpdateError("Downloaded file does not match GitHub's SHA-256 checksum.")
    return path


def download_verified(update, progress=None):
    target, _installed = require_installed_application()
    stage = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RaceEngineer" / "updates"
    stage.mkdir(parents=True, exist_ok=True)
    # Version is a validated numeric release tag before reaching this function.
    if version_key(update["tag"]) is None:
        raise UpdateError("Unexpected version in update metadata.")
    manifest_path = stage / MANIFEST_ASSET
    _fetch_asset(update["assets"][MANIFEST_ASSET], manifest_path)
    manifest = validate_manifest(json.loads(manifest_path.read_text("utf-8")), update["tag"].removeprefix("v"))
    base = installed_version()
    patch_eligible = (
        base == manifest.get("base_version")
        and PATCH_ASSET in update["assets"]
        and base is not None
    )
    kind = "patch" if patch_eligible else "full"
    asset_name = PATCH_ASSET if patch_eligible else FULL_ASSET
    archive = stage / asset_name
    _fetch_asset(update["assets"][asset_name], archive, progress=progress)
    expected = set(manifest["changed"] if patch_eligible else manifest["files"])
    try:
        with zipfile.ZipFile(archive) as zf:
            archive_files = [f for f in zf.infolist() if not f.is_dir()]
            if len(archive_files) != len(expected):
                raise UpdateError("Update archive has an unexpected number of files.")
            if any(not _valid_path(item.filename) or item.file_size > MAX_BYTES
                   for item in archive_files):
                raise UpdateError("Unsafe path or size in the downloaded archive.")
            if {f.filename for f in archive_files} != expected:
                raise UpdateError("Update archive contents do not match the manifest.")
            # Verify every changed/full file before executing the installer.
            for item in archive_files:
                h = hashlib.sha256()
                total = 0
                with zf.open(item) as content:
                    while True:
                        block = content.read(256 * 1024)
                        if not block:
                            break
                        h.update(block)
                        total += len(block)
                meta = manifest["files"][item.filename]
                if h.hexdigest() != meta["sha256"] or total != meta["size"]:
                    raise UpdateError("An application file failed SHA-256 verification.")
    except (zipfile.BadZipFile, OSError) as exc:
        raise UpdateError(f"Invalid update archive: {exc}") from exc
    return {"archive": archive, "manifest": manifest_path, "kind": kind, "stage": stage}


_INSTALL_SCRIPT = r'''
param(
    [Parameter(Mandatory=$true)][int]$ParentPid,
    [Parameter(Mandatory=$true)][string]$Target,
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][string]$ManifestFile,
    [Parameter(Mandatory=$true)][string]$Kind,
    [Parameter(Mandatory=$true)][string]$LogFile
)
$ErrorActionPreference = "Stop"
$install = Split-Path -Parent $Target
$updates = Split-Path -Parent $ManifestFile
$stage = Join-Path $updates "install-stage"
$backup = Join-Path $updates "rollback"
$installedManifest = Join-Path $install "RaceEngineer-manifest.json"
$updatedFiles = New-Object System.Collections.Generic.List[string]
$manifestWasChanged = $false

function Get-FileDigest([string]$path) {
    $stream = [System.IO.File]::OpenRead($path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return [System.BitConverter]::ToString($sha.ComputeHash($stream)).Replace("-", "").ToLowerInvariant()
    } finally {
        $stream.Dispose()
        $sha.Dispose()
    }
}

function Copy-WithRetry([string]$source, [string]$destination) {
    $lastError = $null
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            Copy-Item -LiteralPath $source -Destination $destination -Force -ErrorAction Stop
            return
        } catch {
            $lastError = $_
            Start-Sleep -Milliseconds 500
        }
    }
    throw ("Could not replace file: " + $destination + " -- " + $lastError.Exception.Message)
}

try {
    try { Wait-Process -Id $ParentPid -Timeout 120 -ErrorAction SilentlyContinue } catch {}
    if (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue) {
        throw "Race Engineer is still running. Close all Race Engineer windows and retry."
    }

    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Recurse -Force }
    New-Item -ItemType Directory -Path $stage -Force | Out-Null
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($Archive, $stage)

    $manifest = Get-Content -LiteralPath $ManifestFile -Raw | ConvertFrom-Json
    if ($Kind -ne "patch" -and $Kind -ne "full") { throw "Unknown update mode." }
    $wanted = @{}
    foreach ($entry in $manifest.files.PSObject.Properties) {
        $name = [string]$entry.Name
        if ($name.StartsWith("/") -or $name.StartsWith("\") -or $name.Contains("..") -or $name.Contains(":")) {
            throw "Unsafe manifest path."
        }
        $wanted[$name.Replace("/", "\")] = $entry.Value
    }
    $changes = if ($Kind -eq "patch") {
        @($manifest.changed)
    } else {
        @($manifest.files.PSObject.Properties | ForEach-Object { $_.Name })
    }

    # Verify everything before altering existing application files.
    foreach ($entry in $manifest.files.PSObject.Properties) {
        $relative = ([string]$entry.Name).Replace("/", "\")
        $isChanged = @($changes) -contains [string]$entry.Name
        $file = if ($isChanged) { Join-Path $stage $relative } else { Join-Path $install $relative }
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
            throw "Required file unavailable: $relative"
        }
        $hash = Get-FileDigest $file
        if ($hash -ne [string]$entry.Value.sha256) {
            throw "Checksum mismatch: $relative"
        }
    }

    # Replace individual files in place. Never move the entire install folder.
    foreach ($name in $changes) {
        $relative = ([string]$name).Replace("/", "\")
        if (-not $wanted.ContainsKey($relative)) { throw "Unexpected patch file." }
        $source = Join-Path $stage $relative
        $destination = Join-Path $install $relative
        $old = Join-Path $backup $relative
        $directory = Split-Path -Parent $destination
        if (-not (Test-Path -LiteralPath $directory)) {
            New-Item -ItemType Directory -Path $directory -Force | Out-Null
        }
        if (Test-Path -LiteralPath $destination) {
            $oldDir = Split-Path -Parent $old
            if (-not (Test-Path -LiteralPath $oldDir)) {
                New-Item -ItemType Directory -Path $oldDir -Force | Out-Null
            }
            Copy-Item -LiteralPath $destination -Destination $old -Force -ErrorAction Stop
        }
        $updatedFiles.Add($relative)
        Copy-WithRetry $source $destination
    }

    if (Test-Path -LiteralPath $installedManifest) {
        Copy-Item -LiteralPath $installedManifest -Destination (Join-Path $backup "RaceEngineer-manifest.json") -Force
    }
    $manifestWasChanged = $true
    Copy-WithRetry $ManifestFile $installedManifest

    foreach ($entry in $manifest.files.PSObject.Properties) {
        $relative = ([string]$entry.Name).Replace("/", "\")
        $hash = Get-FileDigest (Join-Path $install $relative)
        if ($hash -ne [string]$entry.Value.sha256) {
            throw "Post-install checksum mismatch: $relative"
        }
    }
    Start-Process -FilePath $Target -WorkingDirectory $install -ErrorAction Stop
    if (Test-Path -LiteralPath $LogFile) { Remove-Item -LiteralPath $LogFile -Force }
} catch {
    $failure = $_.Exception.Message
    $rollbackErrors = @()
    for ($i = $updatedFiles.Count - 1; $i -ge 0; $i--) {
        $relative = $updatedFiles[$i]
        $old = Join-Path $backup $relative
        $destination = Join-Path $install $relative
        try {
            if (Test-Path -LiteralPath $old -PathType Leaf) {
                Copy-WithRetry $old $destination
            } elseif (Test-Path -LiteralPath $destination) {
                Remove-Item -LiteralPath $destination -Force
            }
        } catch {
            $rollbackErrors += $relative
        }
    }
    if ($manifestWasChanged) {
        $previousManifest = Join-Path $backup "RaceEngineer-manifest.json"
        try {
            if (Test-Path -LiteralPath $previousManifest) {
                Copy-WithRetry $previousManifest $installedManifest
            }
        } catch {
            $rollbackErrors += "RaceEngineer-manifest.json"
        }
    }
    $message = "Update failed: " + $failure
    if ($rollbackErrors.Count -gt 0) {
        $message += [Environment]::NewLine + "Rollback incomplete: " + ($rollbackErrors -join ", ")
    } else {
        $message += [Environment]::NewLine + "Existing application restored."
    }
    $message | Out-File -LiteralPath $LogFile -Encoding utf8
}
'''


def launch_install(download):
    target, _ = require_installed_application()
    archive = Path(download["archive"]).resolve()
    manifest = Path(download["manifest"]).resolve()
    stage = Path(download["stage"]).resolve()
    if (archive.parent != stage or manifest.parent != stage
            or archive.name not in (FULL_ASSET, PATCH_ASSET)
            or manifest.name != MANIFEST_ASSET):
        raise UpdateError("Unexpected staged update paths.")
    script_dir = Path(tempfile.mkdtemp(prefix="race-engineer-update-"))
    script = script_dir / "install.ps1"
    script.write_text(_INSTALL_SCRIPT, encoding="utf-8-sig")
    log_file = stage / "RaceEngineer-update-error.txt"
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
         "Bypass", "-File", str(script), "-ParentPid", str(os.getpid()),
         "-Target", str(target), "-Archive", str(archive), "-ManifestFile",
         str(manifest), "-Kind", download["kind"], "-LogFile", str(log_file)],
        cwd=str(script_dir),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        close_fds=True,
    )
