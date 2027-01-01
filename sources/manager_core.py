"""Shared paths, host probes, locks and bundled toolkit modules for every Manager module.

This is the lowest Manager layer. It never imports another manager_* module."""
from __future__ import annotations

import fcntl
import functools
import hashlib
import importlib.util
import json
import os
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import bcm_paths
import release_manager
from components import FEATURE_FOR_COMPONENT, PACKAGE_REGISTRY, has_scripts
from service_maintenance import (
    SYSTEM_UNITS as MANAGED_SYSTEM_UNITS,
    USER_UNITS as MANAGED_USER_UNITS,
)

APP_VERSION = release_manager.VERSION
APP_VERSION_LABEL = release_manager.VERSION_LABEL
GITHUB_ISSUES_NEW_URL = release_manager.REPOSITORY_URL + '/issues/new'
HOME = Path.home()
BIN = bcm_paths.data_dir(HOME)/'bin'
CUSTOM_BIN = bcm_paths.data_dir(HOME)/'actions'
CONF = bcm_paths.config_dir(HOME)
UNIVERSAL_CONF = bcm_paths.config_dir(HOME)/'controllers'
CONFIG_KEYS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ') | {f'F{i}' for i in range(1, 13)}
CONFIG_MODS = {'CTRL', 'ALT', 'SHIFT'}
HOTKEY_DEFAULT = {'version':2, 'bindings':[
    {'id':'audio', 'name':'Cycle audio output', 'key':'A','modifiers':['CTRL','ALT'],'action':'target:builtin:AudioCycle','enabled':True},
    {'id':'steam-quit-game', 'name':'Force-close game', 'key':'Q','modifiers':['CTRL','ALT','SHIFT'],'action':'target:builtin:SteamQuitGame','enabled':True},
    {'id':'steam-refresh', 'name':'Recover Steam UI', 'key':'U','modifiers':['CTRL','ALT','SHIFT'],'action':'target:builtin:SteamRefresh','enabled':True},
    {'id':'steam-restart', 'name':'Restart Steam', 'key':'S','modifiers':['CTRL','ALT','SHIFT'],'action':'target:builtin:SteamRestart','enabled':True},
    {'id':'gamescope-restart', 'name':'Restart Gamescope', 'key':'G','modifiers':['CTRL','ALT','SHIFT'],'action':'target:builtin:GamescopeRestart','enabled':True},
    {'id':'plasma','name':'Switch to Desktop Mode','key':'P','modifiers':['CTRL','ALT'],'action':'target:builtin:PlasmaDesktop','enabled':True},
    {'id':'power-suspend', 'name':'Suspend PC', 'key':'Z','modifiers':['CTRL','ALT','SHIFT'],'action':'target:builtin:PowerSuspend','enabled':True},
    {'id':'power-reboot', 'name':'Reboot PC', 'key':'R','modifiers':['CTRL','ALT','SHIFT'],'action':'target:builtin:PowerReboot','enabled':True},
    {'id':'power-off', 'name':'Shut down PC', 'key':'O','modifiers':['CTRL','ALT','SHIFT'],'action':'target:builtin:PowerOff','enabled':True},
]}
HOST_SYSTEM_UNITS = (
    'sshd.service', 'sshd.socket', 'ydotool.service', 'plugin_loader.service',
    'display-manager.service', 'systemd-logind.service', 'firewalld.service',
    'NetworkManager.service', 'bluetooth.service', 'systemd-udevd.service',
    'dbus.service', 'steamos-manager.service',
)
HOST_USER_UNITS = (
    'pipewire.service', 'pipewire-pulse.service', 'wireplumber.service',
    'pulseaudio.service', 'plugin_loader.service', 'dbus.service',
    'plasma-kwin_wayland.service', 'plasma-kwin_x11.service',
)
SYSTEM_UNITS = frozenset((*HOST_SYSTEM_UNITS, *MANAGED_SYSTEM_UNITS))
SYSTEM_UNIT_DIR = Path('/etc/systemd/system')
BASE = Path(__file__).resolve().parent / 'BCM-Components'
if not BASE.is_dir():
    BASE = BASE.with_name('bcm-components')
TOOLKIT = BASE/('bcm-toolkit' if BASE.name=='bcm-components' else 'BCM-Toolkit')
CONTROLLER_ROOT = BASE/('bcm-controller-shortcuts' if BASE.name=='bcm-components' else 'BCM-Controller-Shortcuts')
COMPONENT_LABELS = {
    **{key: info['label'] for key, info in PACKAGE_REGISTRY.items()},
    'controller-runtime': 'Controller Input',
    'clipboard': 'Clipboard',
    'audio': 'Audio',
    'displays': 'Displays & HDR',
    'power': 'Power',
    'session': 'Session',
    'steam': 'Steam',
    'system': 'System Controls',
    'display-manager': 'Display Manager Recovery',
    'file-transfer': 'File Transfer',
    'remote-clipboard': 'Remote Clipboard',
    'remote-input': 'Remote Input',
    'remote-streaming': 'Remote Streaming',
    'system-audio': 'System Audio',
    'display-hdr': 'Displays & HDR',
    'system-power': 'System & Power',
    'system-session': 'System & Session Control',
    'system-controls': 'System Controls',
    'steam-controls': 'Steam Controls',
    'keyboard': 'Keyboard Shortcuts',
    'keyboard-shortcuts': 'Keyboard Shortcuts',
    'ssh': 'SSH Commands',
    'ssh-commands': 'SSH Commands',
    'manager': 'Manager core',
}


def catalog_action_id(group,name,command):
    return group+'-'+hashlib.sha256((name+'\0'+command).encode('utf-8')).hexdigest()[:12]


def script_check(args, timeout=12, *, input_text=None):
    try:
        p = subprocess.run(args, text=True, errors='replace', stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                           input=input_text, stdin=subprocess.DEVNULL if input_text is None else None,
                           env={**os.environ, 'LC_ALL':'C.UTF-8'})
        return {'code':p.returncode,'output':p.stdout[-24000:]}
    except (OSError, subprocess.TimeoutExpired) as e:
        return {'code':1,'output':str(e)}


_SERVICE_CACHE = {}
def serialized():
    lock = threading.RLock()
    def decorate(function):
        @functools.wraps(function)
        def guarded(*args, **kwargs):
            with lock:
                return function(*args, **kwargs)
        return guarded
    return decorate


_SERVICE_CACHE_LOCK = threading.Lock()
SERVICE_STATES = {
    'active', 'inactive', 'failed', 'activating', 'deactivating',
    'reloading', 'maintenance', 'refreshing',
}


def _fresh_status(unit, *, user):
    scope = ['--user'] if user else []
    result = script_check(['systemctl', *scope, 'show', '--property=LoadState,ActiveState', unit], 4)
    states = dict(line.split('=', 1) for line in result['output'].splitlines() if '=' in line)
    if states.get('LoadState') == 'not-found':
        return 'not-installed'
    if result['code'] or not states.get('LoadState'):
        return 'unknown'
    state = states.get('ActiveState')
    return state if state in SERVICE_STATES else 'unknown'


def status(unit, *, user=None):
    # Reuse recent service states across UI requests.
    if user is None:
        user = unit not in SYSTEM_UNITS
    key = unit, user
    with _SERVICE_CACHE_LOCK:
        record=_SERVICE_CACHE.get(key)
        if record is not None and time.monotonic()-record[0]<2.0:
            return record[1]
    result=_fresh_status(unit, user=user)
    with _SERVICE_CACHE_LOCK:
        _SERVICE_CACHE[key]=(time.monotonic(),result)
    return result


def visible_services():
    groups = {}
    for group, system_units, user_units in (
        ('dependencies', HOST_SYSTEM_UNITS, (*HOST_USER_UNITS, *STEAM_ACTIONS.gamescope_services())),
        ('managed', MANAGED_SYSTEM_UNITS, MANAGED_USER_UNITS),
    ):
        services = []
        for scope, units in (('system', system_units), ('user', user_units)):
            for unit in units:
                state = status(unit, user=scope == 'user')
                if state != 'not-installed':
                    services.append({'unit':unit, 'scope':scope, 'state':state})
        groups[group] = services
    return groups


def installed_core():
    return (CONF/'version').is_file()


def installed_core_version():
    try:
        v=(CONF/'version').read_text(encoding='utf-8').strip()
        release_manager.version_tuple(v)
        return v
    except (OSError,ValueError):
        return None


def installed_universal():
    return ((BIN/'steam_hid.py').is_file() and
            (BIN/'bcm-controller-gamepads.py').is_file() and
            (UNIVERSAL_CONF/'generic.json').is_file())


AUDIO_ACTIONS = ('cycle-output','volume-up','volume-down','volume-mute','microphone-cycle','microphone-mute','media-play-pause','media-next','media-previous')
OPTIONAL_ACTIONS = tuple('audio:'+a for a in AUDIO_ACTIONS)
CORE_INSTALLER = TOOLKIT/'install-components.py'
MANAGER = Path(__file__).resolve().with_name('manager.py')
DECKY_INSTALLER = Path(__file__).resolve().parent/'decky_installer.py'
SELECTIVE_UNINSTALLER = Path(__file__).resolve().parent/'selective_uninstall.py'
SERVICE_MAINTENANCE = Path(__file__).resolve().parent/'service_maintenance.py'
WAKE_HELPER = Path(__file__).resolve().with_name('wake_on_controller.py')
LAN_WAKE_HELPER = WAKE_HELPER.with_name('wake_on_lan.py')
DECKY_PATH = HOME/'homebrew/plugins'/bcm_paths.DECKY_FOLDER


def display_manager_installed():
    # The sudo privileges of this account can come from outside Bazzite Companion.
    marker=CONF/'display-manager-installed.json'
    return marker.is_file() and not marker.is_symlink() and has_scripts(BIN,'system')


def _detect_lan_ip():
    import remote_access
    network = remote_access.network_for()
    return network['address'] if network else ''


def installed_backend_at_least(minimum):
    metadata = bcm_paths.data_dir(HOME)/'backend/release.json'
    try:
        info = json.loads(metadata.read_text(encoding='utf-8'))
        release_manager.release_channel(info)
        return release_manager.version_tuple(info['version']) >= minimum
    except (OSError,ValueError,TypeError,KeyError):
        return False


def connections_backend_ready():
    return installed_backend_at_least((1, 0, 0))


def require_connections_backend():
    import remote_access as access
    if not access.addon_installed():
        raise ValueError('Install Remote under Additional Interfaces first.')
    if not connections_backend_ready():
        raise ValueError('Update the installed Manager from Install & Updates to manage connections.')


def _component_label(value):
    value = FEATURE_FOR_COMPONENT.get(value, value)
    return COMPONENT_LABELS.get(value, str(value).replace('-', ' ').title())


def load_py(name, location):
    src=TOOLKIT/'bin'/location
    spec=importlib.util.spec_from_file_location(name,str(src))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SCREENS = load_py('bazzite_screen_profiles', 'display_profiles.py')
DISPLAY_AUDIO = load_py('bazzite_display_audio', 'display_audio.py')
ALIASES = load_py('bazzite_action_registry', 'bcm_action_registry.py')
CONTROLLER = load_py('bazzite_controller_configurator','controller_configurator.py')
for binding in HOTKEY_DEFAULT['bindings']:
    binding['hold_ms'] = CONTROLLER.default_hold_ms(binding['action'])
STEAM_ACTIONS = load_py('bazzite_steam_actions', 'steam-actions.py')


@contextmanager
def controller_config_lock():
    """Serialize shared settings writes from desktop, LAN and Decky."""
    with _CONTROLLER_LOCK:
        if getattr(_CONTROLLER_LOCK_STATE,'held',False):
            yield
            return
        runtime=release_manager.runtime_dir()
        with (runtime/'bcm-controller.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            _CONTROLLER_LOCK_STATE.held=True
            try:
                if (CONF/'remote-transaction.json').is_file():
                    if transaction_recovery is None:
                        raise RuntimeError('Configuration recovery is unavailable in this process.')
                    transaction_recovery()
                yield
            finally:
                _CONTROLLER_LOCK_STATE.held=False


_CONTROLLER_LOCK = threading.RLock()
_CONTROLLER_LOCK_STATE = threading.local()
# config_transaction registers its recovery here. Keep this layer free of upward imports.
transaction_recovery = None


def backup_atomic(path, obj):
    """Save validated configuration atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError('Configuration path must not be a symlink')
    f=tempfile.NamedTemporaryFile('w',dir=path.parent,prefix='.bazzite-',suffix='.json',delete=False,encoding='utf-8')
    tmp=Path(f.name)
    try:
        with f:
            json.dump(obj,f,indent=2,ensure_ascii=False)
            f.write('\n')
        os.chmod(tmp,0o600)
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
    return ''


CONTROLLER_KINDS = ('steam', 'dualsense', 'dualshock4', 'xbox')
# Presentation preference only. Never reorder saved bindings or alter reader
# configuration; one setting is shared by KDE, Remote, Decky and PDF.
PREFERRED_CONTROLLER_FILE = CONF/'preferences.json'


def controller_path(which):
    if which=='steam':
        return (UNIVERSAL_CONF/'steam.json', CONTROLLER_ROOT/'src/steam.json',
                bcm_paths.STEAM_UNIT, BIN/'steam_hid.py')
    if which in ('dualsense','dualshock4','xbox'):
        return (UNIVERSAL_CONF/'generic.json', CONTROLLER_ROOT/'src/generic.json',
                bcm_paths.GAMEPAD_UNIT, BIN/'bcm-controller-gamepads.py')
    raise ValueError('Unknown controller')
