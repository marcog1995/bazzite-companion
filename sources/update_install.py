#!/usr/bin/env python3
"""Apply a locally selected, validated full release update in a visible terminal.

The KDE application copy is placed in ~/.local/opt/bazzite-companion-manager.
"""
from __future__ import annotations
import argparse
from http.client import HTTPException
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


def preview(path, mode, *, newer_only=False, switch_from=None):
    if mode!='manager':
        raise ValueError('Only full Manager updates are supported')
    info=inspect_package(path)
    current=release.check_update_version(info, newer_only=newer_only,
                                         switch_from=switch_from)
    if switch_from is not None:
        if not newer_only or info['kind'] != 'pyz' or release.VERSION != switch_from:
            raise ValueError('Switch channels from the installed Manager using a verified GitHub release.')
        with zipfile.ZipFile(path) as archive:
            if json.loads(archive.read('release.json')).get('switchCompatibility') != 2:
                raise ValueError('This release lacks compatible configuration and return-channel support. '
                                 'Keep your current channel until a compatible release is available.')
    parts=set(installed_components()).union(SYSTEM_FEATURES)
    if 'bcm-remote' in parts:
        parts.update(PACKAGE_CHOICES['bcm-remote'])
    operation = 'Refresh' if current == info['version'] else 'Update'
    return {'operation':operation,'version':info['version'],'channel':info['channel'],'currentVersion':current,'scope':'manager',
            'switchFrom':switch_from,'fullUpdate':True,'components':sorted(required_modules(parts)),'kind':info.get('kind','zip'),'sha256':info['sha256'],
            'description':operation+' the permanent KDE app, required System Features and installed options.'}


def apply(package, mode, **options):
    if os.geteuid()==0:
        raise ValueError('Launch the update as your desktop user, not root')
    with release.installation_lock():
        return apply_locked(package, mode, **options)


def verify_switch_offer(plan):
    # Only switch jobs stage the feed and logging modules.
    import release_feed
    try:
        offer = release_feed.newest(release_feed.fetch(), plan['channel'])
    except (OSError, ValueError, HTTPException) as exc:
        raise ValueError('Could not reconfirm the channel release on GitHub. No changes made.') from exc
    if not offer or any(offer[key] != plan[key] for key in ('version', 'channel', 'sha256')):
        raise ValueError('The selected channel release changed. Check for updates again.')


def validate_switch_settings(source, backup, parts):
    # Use the verified destination's own configuration reader before touching installed files.
    probe = (
        "import sys,json;sys.path.insert(0,sys.argv[1]);"
        "import config_backup,update_install;"
        "config_backup.preview_backup(json.load(sys.stdin));"
        "sys.exit(0 if set(sys.argv[2:]) <= update_install.ALLOWED else 1)"
    )
    with backup.open('rb') as settings:
        result = subprocess.run([sys.executable, '-I', '-B', '-c', probe, str(source), *sorted(parts)],
                                stdin=settings, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    if result.returncode:
        raise ValueError('The target Manager could not validate the settings or installed components. No changes made.')


def settings_snapshot():
    # Report only files actually observed. Pairing data stays with the backend.
    files = {'Favorites':'action-favorites.json', 'Display and streaming profiles':'displays.json',
             'Automations':'automations.json', 'Aliases':'action-aliases.json',
             'Steam mappings':'controllers/steam.json', 'Gamepad mappings':'controllers/generic.json',
             'Keyboard shortcuts':'hotkeys.json', 'Remote settings':'remote-settings.json',
             'Custom actions':'custom-actions.json'}
    observed = {}
    for label, name in files.items():
        path = CONF/name
        try:
            if path.is_file() and not path.is_symlink():
                stat = path.stat()
                observed[label] = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
        except OSError:
            continue
    return observed


def verify_installed(source, parts, version):
    if release.installed_versions() != [version]*3:
        raise ValueError('Installed component versions do not match the target release.')
    if 'decky' in parts:
        plugin = HOME/'homebrew/plugins'/bcm_paths.DECKY_FOLDER/'package.json'
        if json.loads(plugin.read_bytes()).get('version') != version:
            raise ValueError('The Decky plugin does not match the target release.')
    if CONTROLLER_RUNTIME in parts:
        for reader in ('steam_hid.py','bcm-controller-gamepads.py'):
            if (APP/'bin'/reader).read_bytes() != (source/'BCM-Components/BCM-Controller-Shortcuts/src'/reader).read_bytes():
                raise ValueError('Installed controller readers do not match the target release.')
    if 'bcm-remote' in parts:
        for asset in release.REMOTE_ASSETS:
            if (APP/'remote-app'/asset).read_bytes() != (source/'BCM-Remote'/asset).read_bytes():
                raise ValueError('Installed Remote files do not match the target release.')


def apply_locked(package, mode, *, expected_sha256=None, newer_only=False,
                 switch_from=None, backup=None):
    plan=preview(package, mode, newer_only=newer_only, switch_from=switch_from)
    if switch_from and (not expected_sha256 or not backup):
        raise ValueError('A verified download and configuration backup are required to switch channels.')
    if expected_sha256 and plan['sha256'] != expected_sha256:
        raise ValueError('The selected release changed after verification. Select it again.')
    if switch_from:
        verify_switch_offer(plan)
    parts=set(plan['components'])
    check_remote_maintenance(parts)
    before = settings_snapshot()
    operation = plan['operation']
    print('Manager',operation,flush=True)
    print('Current version:',plan['currentVersion'],'New version:',plan['version'])
    print('Mode:',plan['description'])
    print('SHA-256:',plan['sha256'])
    print('Required and installed modules:',', '.join(plan['components']) or '(none)')
    print('Keeping existing configuration, actions and custom scripts.')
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
        if switch_from:
            validate_switch_settings(source, backup, parts)
        with zipfile.ZipFile(candidate) as archive:
            _,icon_path=release.icon_identity(archive.read('assets/bcm-icon.png'))
        launcher_paths=(release.APP_FILE,release.DESKTOP_FILE,icon_path)
        with component_transaction(parts,extra_paths=launcher_paths) as attempted:
            if CONTROLLER_RUNTIME in parts:
                stop_controller_audio()
            core=source/'BCM-Components/BCM-Toolkit/install-components.py'
            print('\n===',operation,'installed action modules and dependencies ===',flush=True)
            command = [sys.executable, str(core), '--components', ','.join(sorted(parts)), '--upgrade']
            if switch_from:
                command.extend(['--switch-from', switch_from])
            subprocess.run(command, check=True)
            if CONTROLLER_RUNTIME in parts:
                print('\n===',operation,'existing controller readers ===',flush=True)
                subprocess.run(['bash',str(source/'BCM-Components/BCM-Controller-Shortcuts/install.sh'),'--upgrade'],check=True)
            if 'decky' in parts:
                attempted.add('decky')
                print('\n===',operation,'installed Decky plugin ===',flush=True)
                subprocess.run([sys.executable,str(source/'decky_installer.py'),'--upgrade','--strict'],check=True)
            print('\n===',operation,'permanent KDE application ===',flush=True)
            installed=release.install_launcher(candidate, switch_from=switch_from)
            verify_installed(source, parts, plan['version'])
            if switch_from and 'bcm-remote' in parts:
                # The backend directory belongs to the same rollback transaction.
                receipt = {'from': switch_from, 'to': plan['version']}
                release._atomic_bytes(APP/'backend/channel-switch.json', json.dumps(receipt).encode(), 0o600)
            print(installed['path'],flush=True)
    print('\n===',operation,'summary ===')
    print('Verified version:',plan['version'])
    print('Components:',', '.join(sorted(parts)))
    after = settings_snapshot()
    unchanged = [key for key, stamp in before.items() if after.get(key)==stamp]
    if unchanged:
        print('Unchanged settings files:',', '.join(unchanged))
    if len(unchanged)!=len(before):
        print('WARNING: Review changed or unavailable settings:',', '.join(sorted(before.keys()-set(unchanged))))
    print('Review the service checks and any reboot notices in the operation log.',flush=True)
    return 0


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--apply',type=Path,required=True)
    ap.add_argument('--mode',choices=['manager'],required=True)
    ap.add_argument('--expected-sha256')
    ap.add_argument('--switch-from')
    ap.add_argument('--backup', type=Path)
    ap.add_argument('--newer-only', action='store_true')
    args=ap.parse_args()
    try:
        return apply(args.apply, args.mode, expected_sha256=args.expected_sha256,
                     switch_from=args.switch_from, backup=args.backup,
                     newer_only=args.newer_only)
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as exc:
        print('UPDATE FAILED:',exc,file=sys.stderr)
        print('Existing user configuration was not intentionally cleared. Review the error and retry after resolving it.',file=sys.stderr)
        return 1

if __name__=='__main__':
    sys.exit(main())
