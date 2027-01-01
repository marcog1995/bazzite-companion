#!/usr/bin/env python3
"""Build and verify the portable Manager and complete release ZIP."""
from __future__ import annotations
import argparse
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import zipfile

from remote.build import icon, site_files
from guide_build import build_guides
import ui_build

HERE = Path(__file__).resolve().parent
SRC_DIR = HERE / "sources"
MAP_FILE = HERE / "canonical_pyz_paths.json"
SHEBANG = b"#!/usr/bin/env python3\n"
RELEASE_IMAGES = ('controller-devices.png', 'mini.png', 'automation.png', 'remote.png')
RELEASE_DOCS = (
    "GAMEMODE", "automation", "steam", "action_aliases", "android_ssh", "remote", "remote_app", "configuration_files",
    "devices", "shortcuts", "custom_actions", "decky_loader", "dependencies", "desktop",
    "displays_and_audio", "installation_and_updates", "ios_ssh", "maintenance",
    "readme", "remote_streaming", "remote_input", "quick_start",
)

def release_rules():
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))
    import release_manager

    return release_manager


def bump_version(new_version: str) -> None:
    data = release_metadata()
    data.update(version=new_version, channel=release_rules().version_channel(new_version))
    (SRC_DIR / "release.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def release_metadata() -> dict:
    return json.loads((SRC_DIR / "release.json").read_text(encoding="utf-8"))


def current_version() -> str:
    return release_metadata()["version"]


def fixed_entry(name: str, mode: int = 0o100644) -> zipfile.ZipInfo:
    """Give every archive member the same timestamp so equal sources build equal bytes."""
    info = zipfile.ZipInfo(name)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = mode << 16
    return info


def build_pyz(version: str, output_dir: Path = HERE) -> Path:
    metadata = {**release_metadata(), "version": version,
                "channel": release_rules().version_channel(version)}
    canonical_map = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        docs = ('readme.md', *(f'documentation/{name}.md' for name in RELEASE_DOCS), 'changelog.md')
        manual = build_guides(HERE, docs, version)
        zf.writestr(fixed_entry('guides.json'),json.dumps(manual,ensure_ascii=False))
        zf.writestr(fixed_entry('ui.html'),ui_build.assemble())
        for rel, arcname in sorted(canonical_map.items()):
            root = HERE if Path(rel).parts[0] in ("assets", "documentation") else SRC_DIR
            file_path = root / rel
            if not file_path.is_file() or file_path.is_symlink():
                raise ValueError(f"Missing or unsafe release source: {rel}")
            info = fixed_entry(arcname, 0o100755 if file_path.suffix in ("", ".sh", ".py") else 0o100644)
            data = file_path.read_bytes()
            if arcname == 'release.json':
                data = (json.dumps(metadata, indent=2) + '\n').encode()
            if arcname == 'release_manager.py':
                # Older stable Managers inspect the bundled literal version.
                data, count = re.subn(
                    rb'(?m)^_SOURCE_RELEASE = .*\nVERSION, CHANNEL = .*$',
                    f"VERSION = {version!r}\nCHANNEL = {metadata['channel']!r}".encode(), data)
                if count != 1:
                    raise ValueError('Missing source manifest binding in release_manager.py')
            if arcname == 'Decky/BazziteCompanionManager/package.json':
                plugin = json.loads(data)
                plugin['version'] = version
                data = (json.dumps(plugin, indent=2) + '\n').encode()
            if arcname == 'Decky/BazziteCompanionManager/dist/index.js':
                from base64 import b64encode
                data = data.replace(b'__COMPANION_DECKY_ICON__', b'data:image/png;base64,' + b64encode(icon(48)))
            if arcname == 'assets/bcm-icon.png':
                data = icon(256)
            zf.writestr(info, data)
        # Required by the installed 1.0.13 payload validator, never staged as a backend.
        zf.writestr(fixed_entry('remote_desktop.py'), 'from remote_streaming import *  # compatibility for older launchers\n')
        zf.writestr(fixed_entry('assets/favicon.png'), icon(32))
        for name, data in site_files(version).items():
            zf.writestr(fixed_entry('BCM-Remote/' + name), data)

    pyz_bytes = SHEBANG + buf.getvalue()
    pyz_out = output_dir / f"bazzite-companion-{version}.pyz"
    pyz_out.write_bytes(pyz_bytes)
    pyz_out.chmod(0o755)
    return pyz_out


def build_release_zip(version: str, pyz_path: Path, output_dir: Path = HERE.parent) -> Path:
    parent_zip = output_dir / f"bazzite-companion-{version}.zip"
    with zipfile.ZipFile(parent_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        def add(source: Path, name: str, mode: int = 0o100644) -> None:
            if not source.is_file() or source.is_symlink() or source.resolve() != source:
                raise ValueError(f"Missing or unsafe release file: {source}")
            zf.writestr(fixed_entry(name, mode), source.read_bytes())

        add(pyz_path, f"Bazzite-Companion-{version}.pyz", 0o100755)
        # Keep the README usable in an extracted ZIP without copying arbitrary images.
        zf.writestr(fixed_entry("assets/bcm-icon.png"), icon(128))
        for name in RELEASE_IMAGES:
            entry = f"documentation/images/{name}"
            add(HERE / entry, entry)
        for name in ("readme.md", "changelog.md", "LICENSE", "SECURITY.md"):
            add(HERE / name, name)
        for name in RELEASE_DOCS:
            entry = f"documentation/{name}.md"
            add(HERE / entry, entry)
        entry = "profiles/controller-defaults.json"
        add(HERE / entry, entry)
    return parent_zip


def verify_build(pyz_path: Path, zip_path: Path, version: str) -> dict:
    release_manager = release_rules()
    with zipfile.ZipFile(pyz_path) as bundle:
        if bundle.testzip() is not None:
            raise ValueError("Manager PYZ contains a corrupt member")
        remote_assets = {name.removeprefix('BCM-Remote/') for name in bundle.namelist()
                         if name.startswith('BCM-Remote/')}
        if remote_assets != {*release_manager.REMOTE_ASSETS, 'LICENSE'}:
            raise ValueError("Remote package contains an unexpected asset or is incomplete")
        manifest = json.loads(bundle.read('BCM-Remote/manifest.webmanifest'))
        if (manifest.get('id'), manifest.get('start_url'), manifest.get('scope')) != ('./bcm-remote', './', './'):
            raise ValueError("Remote manifest identity changed")
    pyz_meta = release_manager.inspect_pyz(pyz_path)
    zip_meta = release_manager.inspect_archive(zip_path)
    if (pyz_meta != {key: zip_meta[key] for key in pyz_meta}
            or pyz_meta["channel"] != release_manager.version_channel(version)
            or pyz_meta["version"] != version):
        raise ValueError("Build artifacts do not match the requested release metadata")
    with zipfile.ZipFile(zip_path) as bundle:
        if bundle.testzip() is not None:
            raise ValueError("Release ZIP contains a corrupt member")
    return {"pyz": pyz_meta, "zip": zip_meta, "label": version}


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Bazzite Companion .pyz and release .zip from unpacked sources/")
    ap.add_argument("--version", help="Update the source manifest before building")
    channels = ap.add_mutually_exclusive_group()
    channels.add_argument("--experimental", action="store_true", help="Build an Experimental package")
    channels.add_argument("--stable", action="store_true", help="Build a Stable package")
    ap.add_argument("--pyz-dir", type=Path, default=HERE, help="PYZ output directory")
    ap.add_argument("--zip-dir", type=Path, default=HERE.parent, help="ZIP output directory")
    ap.add_argument("--install", action="store_true", help="Also update the local Bazzite Companion installation")
    args = ap.parse_args()

    version = args.version or current_version()
    rules = release_rules()
    channel = rules.version_channel(version)
    if args.experimental and channel == 'stable':
        version += '-experimental.1'
    if args.stable:
        version = version.partition('-')[0]
    if args.version:
        bump_version(version)
    pyz_dir = args.pyz_dir.resolve(strict=True)
    zip_dir = args.zip_dir.resolve(strict=True)
    with (
        tempfile.TemporaryDirectory(prefix=".bcm-build-", dir=pyz_dir) as pyz_stage,
        tempfile.TemporaryDirectory(prefix=".bcm-build-", dir=zip_dir) as zip_stage,
    ):
        staged_pyz = build_pyz(version, Path(pyz_stage))
        staged_zip = build_release_zip(version, staged_pyz, Path(zip_stage))
        verified = verify_build(staged_pyz, staged_zip, version)
        pyz_path = pyz_dir / staged_pyz.name
        zip_path = zip_dir / staged_zip.name
        os.replace(staged_zip, zip_path)
        os.replace(staged_pyz, pyz_path)

    print(f"OK! Bazzite Companion {verified['label']} built and verified successfully:")
    print(f"  - Executable PYZ: {pyz_path} (SHA-256: {verified['pyz']['sha256'][:12]}...)")
    print(f"  - Release ZIP:    {zip_path} ({verified['zip']['size']} bytes)")
    if args.install:
        import subprocess
        with tempfile.TemporaryDirectory(prefix="bcm-local-update-") as work:
            rules.extract_payload(pyz_path, Path(work))
            subprocess.run([sys.executable, str(Path(work) / "update_install.py"),
                            "--apply", str(pyz_path), "--mode", "manager"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
