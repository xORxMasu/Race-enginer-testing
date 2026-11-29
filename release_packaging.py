"""Build manifests and delta packages for a PyInstaller onedir Windows release.

A patch contains only changed or new files from the immediately previous
manifest. Older installations are offered the full package as fallback.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import zipfile

MAX_FILES = 2500


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def list_files(root):
    root = Path(root)
    entries = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if rel in ("RaceEngineer-manifest.json", "RaceEngineer-patch.zip"):
            continue
        entries[rel] = {"sha256": digest(path), "size": path.stat().st_size}
    if not entries or len(entries) > MAX_FILES or "RaceEngineer.exe" not in entries:
        raise ValueError("Invalid or unexpectedly large packaged application.")
    return entries


def build(root, output, version, previous=None, previous_version=None):
    root, output = Path(root), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    files = list_files(root)
    prev = json.loads(Path(previous).read_text("utf-8")) if previous else None
    base = None
    if prev and prev.get("version") == previous_version and isinstance(prev.get("files"), dict):
        base = previous_version
        changed = [p for p in files if files[p] != prev["files"].get(p)]
    else:
        changed = list(files)
    # Remove obsolete files by cleanly replacing the install folder with
    # the new release; delta staging copies previous install then removes extras.
    manifest = {
        "schema": 1, "version": version, "base_version": base,
        "files": files, "changed": changed,
    }
    (output / "RaceEngineer-manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", "utf-8"
    )
    with zipfile.ZipFile(output / "RaceEngineer-full.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zipf:
        for name in files:
            zipf.write(root / name, name)
    with zipfile.ZipFile(output / "RaceEngineer-patch.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zipf:
        for name in changed:
            zipf.write(root / name, name)
    print(f"Built {version}: {len(files)} app files, {len(changed)} patched files, base={base or 'none'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--previous")
    parser.add_argument("--previous-version")
    args = parser.parse_args()
    build(args.root, args.output, args.version, args.previous, args.previous_version)
