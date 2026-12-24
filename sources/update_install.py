#!/usr/bin/env python3
"""Apply a locally selected, validated full release update in a visible terminal.

The KDE application copy is placed in ~/.local/opt/bazzite-companion-manager.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

# Isolated Python (-I) omits the script directory from sys.path.
try:
    _SCRIPT_DIRECTORY = str(Path(__file__).resolve().parent)
except (NameError, OSError, ValueError):
    _SCRIPT_DIRECTORY = ''
if _SCRIPT_DIRECTORY and _SCRIPT_DIRECTORY not in sys.path:
    sys.path.insert(0, _SCRIPT_DIRECTORY)

import bcm_paths
from components import component_id, COMPONENTS, CONTROLLER_RUNTIME, PACKAGE_CHOICES, SYSTEM_FEATURES, SCRIPTS, required_modules
import release_manager as release
from install_selected import check_remote_maintenance, component_transaction, stop_controller_audio

HOME=Path.home()
CONF=bcm_paths.config_dir(HOME)
APP=bcm_paths.data_dir(HOME)
ALLOWED={*COMPONENTS, CONTROLLER_RUNTIME}


def installed_components():
    """Reconcile the component manifest and files/units actually installed."""
    manifest=CONF/'components.json'
    try:
        data=json.loads(manifest.read_text(encoding='utf-8')) if manifest.is_file() else {}
    except (OSError,ValueError,TypeError):
        data={}
    recorded=data.get('components',[]) if isinstance(data,dict) else []
    selection={component_id(c) for c in recorded if isinstance(c,str) and component_id(c) in ALLOWED} if isinstance(recorded,list) else set()
    # An installation manifest can become stale when a user removes optional
    # modules manually. Never reactivate LAN, Decky or hotkey readers solely
    # because their old manifest entries remain.
    observed_optional = {
        'keyboard': any((Path('/etc/systemd/system')/unit).is_file()
                        for unit in release.KEYBOARD_UNITS),
        'decky': False,
        'controller-runtime': False,
        'display-manager': (CONF/'display-manager-installed.json').is_file(),
    }
    selection={c for c in selection if c not in observed_optional or observed_optional[c]}
    # A leftover input command or streaming bridge cannot establish that Remote is installed.
    remote = PACKAGE_CHOICES['bcm-remote']
    selection.difference_update(remote)
    if (APP/'remote-app/index.html').is_file() or release.lan_web_installed(HOME):
        selection.add('bcm-remote')
    for component, names in SCRIPTS.items():
        if component == CONTROLLER_RUNTIME or component in remote:
            continue
        command = APP/'bin'/names[0]
        if command.is_file() and not command.is_symlink():
            selection.add(component)
        else:
            selection.discard(component)
    if observed_optional['keyboard']:
        selection.add('keyboard')
    controller=(APP/'bin/steam_hid.py').is_file() and (APP/'bin/bcm-controller-gamepads.py').is_file()
    controller|=(HOME/'.config/systemd/user/bcm-controller-steam.service').is_file()
    if controller:
        selection.add('controller-runtime')
    if release.managed_ssh_installed():
        selection.add('ssh')
    else:
        selection.discard('ssh')
    decky=HOME/'homebrew/plugins'/bcm_paths.DECKY_FOLDER
    identity=decky/'plugin.json'
    try:
        if (not decky.is_symlink() and not identity.is_symlink() and
            (metadata:=json.loads(identity.read_text(encoding='utf-8'))) and
            isinstance(metadata,dict) and metadata.get('name') in bcm_paths.DECKY_NAMES):
            selection.add('decky')
            selection.add('controller-runtime')
    except (OSError,ValueError,TypeError):
        pass
    return sorted(selection)


def inspect_package(path):
    """Accept either a complete release ZIP or a verified Manager PYZ."""
    path = Path(path)
    if path.suffix.casefold() == '.pyz':
        meta = release.inspect_pyz(path)
        return {**meta, 'kind': 'pyz', 'member': path.name, 'size': path.stat().st_size}
    return {**release.inspect_archive(path), 'kind': 'zip'}


def preview(path, mode, *, allow_legacy=False, newer_only=False):
    if mode!='manager':
        raise ValueError('Only full Manager updates are supported')
    info=inspect_package(path)
    current=release.check_update_version(info, allow_legacy=allow_legacy, newer_only=newer_only)
    parts=set(installed_components()).union(SYSTEM_FEATURES)
    if 'bcm-remote' in parts:
        parts.update(PACKAGE_CHOICES['bcm-remote'])
    return {'version':info['version'],'channel':info['channel'],'currentVersion':current,'scope':'manager',
            'fullUpdate':True,'components':sorted(required_modules(parts)),'kind':info.get('kind','zip'),'sha256':info['sha256'],
            'description':'Update the permanent KDE app, required System Features and installed options.'}


def apply(package, mode, **options):
    if os.geteuid()==0:
        raise ValueError('Launch the update as your desktop user, not root')
    with release.installation_lock():
        return apply_locked(package, mode, **options)


def apply_locked(package, mode, *, expected_sha256=None, allow_legacy=False, newer_only=False):
    plan=preview(package, mode, allow_legacy=allow_legacy, newer_only=newer_only)
    if expected_sha256 and plan['sha256'] != expected_sha256:
        raise ValueError('The selected release changed after verification. Select it again.')
    parts=set(plan['components'])
    check_remote_maintenance(parts)
    print('Manager update',flush=True)
    print('Current version:',plan['currentVersion'],'New version:',plan['version'])
    print('Mode:',plan['description'])
    print('SHA-256:',plan['sha256'])
    print('Required and installed modules:',', '.join(plan['components']) or '(none)')
    print('Saved configuration, actions and custom scripts are preserved.')
    with tempfile.TemporaryDirectory(prefix='bcm-release-') as workspace:
        directory=Path(workspace)
        candidate=directory/'candidate.pyz'
        if plan.get('kind')=='pyz':
            import shutil
            shutil.copyfile(package,candidate)
            metadata=release.inspect_pyz(candidate)
        else:
            metadata=release.extract_app_from_archive(package,candidate)
        if metadata['sha256']!=plan['sha256']:
            raise ValueError('Selected release changed during the update. Select it again.')
        source=directory/'source'
        release.extract_payload(candidate,source)
        with zipfile.ZipFile(candidate) as archive:
            _,icon_path=release.icon_identity(archive.read('assets/bcm-icon.png'))
        launcher_paths=(release.APP_FILE,release.DESKTOP_FILE,icon_path)
        with component_transaction(parts,extra_paths=launcher_paths) as attempted:
            if CONTROLLER_RUNTIME in parts:
                stop_controller_audio()
            core=source/'BCM-Components/BCM-Toolkit/install-components.py'
            print('\n=== Update installed action modules and dependencies ===',flush=True)
            command = [sys.executable, str(core), '--components', ','.join(sorted(parts)), '--upgrade']
            if allow_legacy:
                command.append('--migrate-legacy-experimental')
            subprocess.run(command, check=True)
            if CONTROLLER_RUNTIME in parts:
                print('\n=== Update existing controller readers ===',flush=True)
                subprocess.run(['bash',str(source/'BCM-Components/BCM-Controller-Shortcuts/install.sh'),'--upgrade'],check=True)
            if 'decky' in parts:
                attempted.add('decky')
                print('\n=== Update installed Decky plugin ===',flush=True)
                subprocess.run([sys.executable,str(source/'decky_installer.py'),'--upgrade','--strict'],check=True)
            print('\n=== Install/update permanent KDE application ===',flush=True)
            installed=release.install_launcher(candidate, allow_legacy=allow_legacy)
            print(installed['path'],flush=True)
    print('\nSUCCESS: version',plan['version'],'installed.',flush=True)
    return 0


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--apply',type=Path,required=True)
    ap.add_argument('--mode',choices=['manager'],required=True)
    ap.add_argument('--expected-sha256')
    ap.add_argument('--newer-only', action='store_true')
    ap.add_argument('--migrate-legacy-experimental', action='store_true')
    args=ap.parse_args()
    try:
        return apply(args.apply, args.mode, expected_sha256=args.expected_sha256,
                     newer_only=args.newer_only, allow_legacy=args.migrate_legacy_experimental)
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as exc:
        print('UPDATE FAILED:',exc,file=sys.stderr)
        print('Existing user configuration was not intentionally cleared. Review the error and retry after resolving it.',file=sys.stderr)
        return 1

if __name__=='__main__':
    sys.exit(main())
