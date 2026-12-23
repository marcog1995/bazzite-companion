#!/usr/bin/env python3
"""Manager: local-only user interface to the bundled installers.
Localhost-only desktop API; explicit installation runs in a visible Konsole window.
"""
from __future__ import annotations
import argparse
import base64
import binascii
import copy
from itertools import combinations
from collections import Counter
from contextlib import ExitStack, contextmanager
import fcntl
import importlib.util
import hashlib
import json
import os
from pathlib import Path

import bcm_paths
from components import (COMPONENTS, CONTROLLER_RUNTIME, SCRIPTS, FEATURES, FEATURE_FOR_COMPONENT,
                        PACKAGE_CHOICES, PACKAGE_REGISTRY, PACKAGE_REQUIREMENTS, SYSTEM_FEATURES, has_scripts, installation_changes, repair_inventory)
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import queue
import stat
import time
import uuid
import webbrowser
from urllib.parse import urlencode
import release_manager
import manager_preferences
import host_dependencies
import remote_acme
from release_manager import KEYBOARD_UNIT, KEYBOARD_UNITS
from service_maintenance import SYSTEM_UNITS as MANAGED_SYSTEM_UNITS, USER_UNITS as MANAGED_USER_UNITS
import update_install
import wake_on_controller
import wake_on_lan
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

APP_VERSION = release_manager.VERSION
APP_VERSION_LABEL = release_manager.VERSION_LABEL
GITHUB_ISSUES_NEW_URL = 'https://github.com/marcog1995/bazzite-companion/issues/new'
HOME = Path.home()
BIN = bcm_paths.data_dir(HOME)/'bin'
CUSTOM_BIN = bcm_paths.data_dir(HOME)/'actions'
CONF = bcm_paths.config_dir(HOME)
UNIVERSAL_CONF = bcm_paths.config_dir(HOME)/'controllers'
CONFIG_KEYS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ') | {f'F{i}' for i in range(1, 13)}
CONFIG_MODS = {'CTRL', 'ALT', 'SHIFT'}
HOTKEY_DEFAULT = {'version':2, 'bindings':[
    {'id':'audio', 'name':'Audio cycle', 'key':'A','modifiers':['CTRL','ALT'],'action':'target:builtin:AudioCycle','enabled':True},
    {'id':'plasma','name':'Desktop mode','key':'P','modifiers':['CTRL','ALT'],'action':'target:builtin:PlasmaDesktop','enabled':True}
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


def script_check(args, timeout=12):
    try:
        p = subprocess.run(args, text=True, errors='replace', stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                           stdin=subprocess.DEVNULL, env={**os.environ, 'LC_ALL':'C.UTF-8'})
        return {'code':p.returncode,'output':p.stdout[-24000:]}
    except (OSError, subprocess.TimeoutExpired) as e:
        return {'code':1,'output':str(e)}


_SERVICE_CACHE = {}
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
CORE_INSTALLER = BASE/'BCM-Toolkit/install-components.py'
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


def file_transfer_ready():
    import remote_access
    backend = bcm_paths.data_dir(HOME)/'backend'
    return (remote_access.addon_installed() and (remote_access.app_directory()/'file-transfer.js').is_file()
            and (backend/'file_transfer.py').is_file()
            and installed_backend_at_least((1, 0, 4))
            and (installed_backend_at_least((1, 0, 6)) or has_scripts(BIN,'clipboard')))


def file_transfer_state():
    import file_transfer as files
    import remote_access
    transfers = files.Transfers()
    folder = transfers.folder()
    warning = ''
    try:
        if folder.exists() or transfers.settings.exists():
            with transfers.receive_directory(folder):
                pass
    except (OSError, ValueError):
        warning = 'The receive folder is unavailable or not writable.'
    devices = remote_access.devices()
    names = {key:device['name'] for key,device in devices.items()}
    recipients = [{'id':key,'name':device['name'],'realm':device.get('realm','https')}
                  for key,device in devices.items() if files.SCOPE in device['scopes']]
    return {'available': file_transfer_ready() and component_enabled('file-transfer'), 'folder': str(folder), 'warning': warning,
            'recipients': recipients, 'names': names, 'retention': transfers.retention(), **transfers.activity()}


def manage_file_transfer(server, data):
    import file_transfer as files
    transfers = files.Transfers()
    if not component_enabled('file-transfer'):
        raise ValueError('File Transfer is disabled in System Management → Settings.')
    operation = data.get('operation')
    if operation == 'retention':
        transfers.set_retention(data.get('seconds'))
        return {}
    if operation == 'clear-activity':
        transfers.clear_activity()
        return {}
    if operation == 'clear-staged' and data.get('confirmed') is True:
        transfers.clear_staged()
        return {}
    if operation == 'cancel':
        transfers.remove(data.get('id'))
        return {}
    if not file_transfer_ready():
        raise ValueError('Install Clipboard & File Transfer and update the installed Remote backend first.')
    if operation == 'open':
        with transfers.receive_directory():
            subprocess.Popen(['xdg-open', str(transfers.folder())], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        return {}
    if operation in ('directory', 'choose'):
        if not server.transfer_picker.acquire(blocking=False):
            raise ValueError('Finish choosing files in the open dialog first.')
        try:
            paths = server.choose_transfer_files(operation == 'directory')
            if operation == 'directory':
                if paths:
                    transfers.set_folder(paths[0])
                return {}
            picked = {}
            rows = []
            for entry in dict.fromkeys(paths[:64]):
                path = Path(entry)
                try:
                    info = path.lstat()
                    if not stat.S_ISREG(info.st_mode):
                        continue
                    files.filename(path.name)
                except (OSError, ValueError):
                    continue
                key = uuid.uuid4().hex
                picked[key] = path
                rows.append({'id': key, 'name': path.name, 'size': info.st_size})
            with server.transfer_lock:
                server.transfer_paths = picked
            return {'files': rows}
        finally:
            server.transfer_picker.release()
    if operation != 'send':
        raise ValueError('Choose a file transfer action.')
    key = files.identifier(data.get('id'))
    recipient = files.identifier(data.get('device'))
    with server.transfer_lock:
        path = server.transfer_paths.get(key)
    if path is None:
        raise ValueError('Choose this file again.')
    if not files.authorized(recipient):
        raise ValueError('This device can no longer receive files.')
    if not server.transfer_send.acquire(blocking=False):
        raise ValueError('Other files are being prepared. Try again shortly.')
    upload_dir = None
    try:
        with files.maintenance_gate():
            if not file_transfer_ready():
                raise ValueError('File Transfer is unavailable during maintenance.')
            transfers.enqueue(key, recipient, path)
        with server.transfer_lock:
            server.transfer_paths.pop(key, None)
            upload_dir = server.transfer_uploads.pop(key, None)
        if upload_dir is not None:
            remove_transfer_upload(path, upload_dir)
    except PermissionError:
        raise ValueError('This device or file is no longer available.') from None
    finally:
        server.transfer_send.release()
    return {}


def transfer_upload_storage(transfers):
    root = transfers.root / 'incoming'
    transfers.root.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = transfers.root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('Bazzite Companion transfer storage must be a private directory.')
    try:
        root.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = root.lstat()
    if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
            or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError('Bazzite Companion dropped-file storage must be a private directory.')
    return root


def prune_transfer_uploads(root, active):
    import file_transfer as files
    now = time.time()
    try:
        entries = list(root.iterdir())
    except OSError:
        return
    for entry in entries:
        if entry.name in active:
            continue
        try:
            info = entry.lstat()
            if (not stat.S_ISDIR(info.st_mode) or entry.is_symlink()
                    or info.st_uid != os.getuid() or now - info.st_mtime < files.STALE):
                continue
            for child in entry.iterdir():
                child_info = child.lstat()
                if stat.S_ISREG(child_info.st_mode) or stat.S_ISLNK(child_info.st_mode):
                    child.unlink()
            entry.rmdir()
        except OSError:
            continue


def remove_transfer_upload(path, directory):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return
    try:
        directory.rmdir()
    except OSError:
        pass


def external_transfer_picker(folder):
    title = 'Choose a receive folder' if folder else 'Choose files to send'
    if shutil.which('kdialog'):
        mode = ['--getexistingdirectory'] if folder else ['--getopenfilename', '--multiple', '--separate-output']
        command = ['kdialog', '--title', title, *mode, str(HOME)]
    else:
        raise ValueError('Open the Manager in its desktop window to choose files.')
    result = subprocess.run(command, capture_output=True, text=True, timeout=300)
    return result.stdout.splitlines() if result.returncode == 0 else []

def connection_statuses(entries=None, tailscale=None):
    import remote_access as access
    import remote_tailscale
    from http.client import HTTPException
    import ssl

    entries = access.connections() if entries is None else entries
    installed = access.addon_installed()
    backend = _fresh_status(access.UNIT,user=True) if installed else 'not-installed'
    compatible = not installed or connections_backend_ready()
    routes = {}
    for kind in access.CONNECTIONS:
        config = entries.get(kind,{})
        enabled = config.get('enabled') is True
        endpoint = config.get('endpoint','')
        state, message, certificate = 'Not Configured', '', ''
        if config:
            state = 'Disabled' if endpoint else 'Not Configured'
        if kind == 'tailscale':
            tailscale = remote_tailscale.status(config) if tailscale is None else tailscale
            message = tailscale['message']
            if endpoint and tailscale['serving']:
                certificate = 'Managed by Tailscale Serve'
        if kind == 'https' and endpoint:
            import remote_acme
            renewal = 'Automatic renewal' if config.get('acmeProvider') else 'Provided certificate'
            cert_info = remote_acme.renewal_status(config) or {}
            expiry = cert_info.get('expires') or access.certificate_expiry(config)
            certificate = renewal + (f' · Expires {expiry}' if expiry else '')
            if cert_info.get('outcome') == 'failed' and cert_info.get('message'):
                certificate += ' · Last renewal failed: ' + cert_info['message']
        if enabled:
            if backend == 'activating':
                state = 'Starting'
            elif backend == 'deactivating':
                state = 'Stopping'
            elif backend != 'active' or not endpoint:
                state, message = 'Unavailable', 'The shared backend or configured network is unavailable.'
            elif kind == 'tailscale' and not (
                    tailscale['ready'] and tailscale['serving'] and
                    urlparse(endpoint).hostname == tailscale['domain']):
                state = 'Unavailable'
            else:
                try:
                    healthy = access.probe(config,timeout=.7)
                    state = 'Active' if healthy else 'Unavailable'
                    if kind == 'https' and healthy:
                        certificate = 'Trusted · ' + certificate
                    if not healthy:
                        message = 'The configured address did not respond as this connection.'
                except ssl.SSLCertVerificationError:
                    state, message = 'Error', 'The certificate could not be verified for this address.'
                    certificate = 'Certificate verification failed'
                except (OSError,ValueError,TypeError,KeyError,HTTPException):
                    state, message = 'Unavailable', 'The configured address did not respond on this PC.'
        routes[kind] = {'enabled':enabled,'configured':bool(endpoint),'state':state,
                        'address':config.get('app',''),'interface':config.get('interface',''),'certificate':certificate,
                        'message':message}
    return {'status':routes,'backend':backend,'installed':installed,'compatible':compatible,'tailscale':tailscale}


def interface_states(tailscale=None):
    import remote_access as access
    if not access.addon_installed():
        return {'bcm-remote':'Not installed'}
    try:
        enabled = any(config.get('enabled') for config in access.connections().values())
        backend = _fresh_status(access.UNIT,user=True)
        return {'bcm-remote':('Disabled' if not enabled else 'Running' if backend == 'active'
                              else 'Starting' if backend == 'activating' else 'Unavailable')}
    except (OSError,ValueError,TypeError,KeyError):
        return {'bcm-remote':'Error'}


def apply_remote_config(config, *, verify_https=False):
    import remote_access as access
    require_connections_backend()
    kind = access.mode(config)
    entries = access.connections()
    if config.get('enabled'):
        for other, saved in entries.items():
            if other != kind and saved.get('enabled') and saved.get('endpoint') and access.listener(saved) == access.listener(config):
                raise ValueError('Two Remote connections cannot listen on the same address and port.')
    access.save_connections({**entries,kind:config})
    try:
        from service_maintenance import remote_paused
        if remote_paused(HOME):
            if config.get('enabled'):
                raise ValueError('Enable Remote in System Management → Settings before changing its connections.')
        elif _fresh_status(access.UNIT,user=True) != 'active':
            result = script_check(['systemctl','--user','enable','--now',access.UNIT],12)
            if result['code']:
                raise ValueError('Could not start the shared Remote backend.')
        if verify_https:
            verify_remote_https(config)
    except Exception:
        current = access.connections()
        if current.get(kind) == config:
            if kind in entries:
                current[kind] = entries[kind]
            else:
                current.pop(kind,None)
            access.save_connections(current)
        raise
    old = entries.get(kind,{})
    if old.get('endpoint') != config.get('endpoint') or not config.get('enabled'):
        access.clear_invite('endpoint',old.get('endpoint'))
    return config


def change_remote_https(data, *, enabled, acme_provider=None):
    import remote_access as access
    old = access.connection('https')
    if not enabled:
        return apply_remote_config({**old,'mode':'https','enabled':False})
    config = access.configure(data)
    if acme_provider:
        config['acmeProvider'] = acme_provider
        for key in ('interface','manageDns'):
            if key in data:
                config[key] = data[key]
    elif old.get('acmeProvider') and all(config[key] == old.get(key) for key in ('certificate','key','endpoint')):
        config = {**old,**config}
    return apply_remote_config(config,verify_https=True)


def apply_tailscale_connection(*, interactive=False):
    import remote_access as access
    import remote_tailscale
    old = access.connection('tailscale')
    created = False
    try:
        config, created = remote_tailscale.configuration(old,interactive=interactive)
        apply_remote_config(config,verify_https=True)
    except Exception:
        if created:
            remote_tailscale.remove(config,interactive=interactive)
        raise
    return config


def configure_tailscale(*, reconfigure=False):
    import remote_access as access
    import remote_tailscale
    require_connections_backend()
    if reconfigure:
        with release_manager.installation_lock():
            saved = access.connection('tailscale')
            remote_tailscale.prepare_reauthentication(saved,lambda: apply_remote_config({**saved,'enabled':False}))
    remote_tailscale.enable_service(sign_in=reconfigure)
    remote_tailscale.enable_https()
    with release_manager.installation_lock():
        config = apply_tailscale_connection(interactive=True)
    print('Remote is available at '+config['app'],flush=True)


def select_remote_connection(operation, interface='', *, interactive=False):
    import remote_access as access
    import remote_tailscale
    with release_manager.installation_lock():
        if operation.startswith('disable-'):
            kind = operation.removeprefix('disable-')
            old = access.connection(kind)
            if not old or not old.get('enabled'):
                return old
            disabled = apply_remote_config({**old,'enabled':False})
            if kind == 'tailscale':
                try:
                    remote_tailscale.remove(old,interactive=interactive)
                except ValueError as error:
                    raise ValueError(f'Tailscale access is disabled in Remote. Its Serve route could not be removed: {error}') from None
            return disabled
        if operation == 'connection-http':
            old = access.connection('http')
            network = access.network_for(interface or old.get('interface',''))
            if not network:
                raise ValueError('Choose an active Ethernet or Wi-Fi connection with a private IPv4 address.')
            return apply_remote_config(access.http_config(network,old=old))
        if operation == 'connection-https':
            saved = access.connection('https')
            if not saved:
                raise ValueError('Configure Local HTTPS first.')
            access.tls_context(saved)
            return apply_remote_config({**saved,'enabled':True},verify_https=True)
        raise ValueError('Choose a Remote connection.')


def verify_remote_https(config):
    import remote_access as access
    from http.client import HTTPException
    tail = access.mode(config) == 'tailscale'
    deadline = time.monotonic()+(35 if tail else 9)
    while time.monotonic() < deadline:
        try:
            if access.probe(config):
                return
        except (OSError, HTTPException):
            pass
        time.sleep(.25)
    if tail:
        raise ValueError('Tailscale Serve did not deliver the Remote listener over trusted HTTPS.')
    raise ValueError('The Local HTTPS listener did not respond with a trusted certificate. Check the address and port.')


_REMOTE_SETUP_LOCK = threading.Lock()
_REMOTE_SETUP = {}


def remote_setup_status():
    with _REMOTE_SETUP_LOCK:
        return dict(_REMOTE_SETUP)


def enable_remote_certificate(provider, hostname, bind, certificate, network=None):
    """Enable the LAN listener for a certificate already obtained by the Manager."""
    import remote_access

    defaults, _ = remote_access.setup_defaults(bind)
    endpoint = f'https://{hostname}:{remote_access.https_port(bind)}'
    fields = {'name':remote_access.connection('https').get('name') or defaults['name'],
              'bind':bind,'endpoint':endpoint,'app':endpoint+'/',
              'staticDirectory':str(remote_access.app_directory()),
              'certificate':str(certificate),'key':str(certificate)}
    if network:
        fields.update(interface=network['interface'],manageDns=True)
    return change_remote_https(fields,enabled=True,acme_provider=provider)


def lan_wake_change(profile, action):
    if not isinstance(profile, str) or not wake_on_lan.UUID.fullmatch(profile):
        raise ValueError('Choose an active Ethernet profile.')
    if action not in ('enable', 'restore'):
        raise ValueError('Choose a valid Wake-on-LAN operation.')
    adapter = next((row for row in wake_on_lan.inventory(HOME)['adapters'] if row['id'] == profile), None)
    if not adapter or not adapter['canEnable' if action == 'enable' else 'canRestore']:
        raise ValueError('This Wake-on-LAN setting is unavailable. Refresh the Ethernet connections and try again.')
    result = terminal_action([sys.executable, str(LAN_WAKE_HELPER), action, profile],
                             'Wake-on-LAN', track_completion=True)
    return {**result, 'message': 'Complete any authorization prompts in Konsole.'}


def start_remote_setup(data):
    import remote_access
    provider, hostname, token=remote_acme.request(data)
    require_connections_backend()
    with _REMOTE_SETUP_LOCK:
        if _REMOTE_SETUP.get('running'):
            raise ValueError('HTTPS setup is already running.')
        remote_acme.save_setup_draft({**data,'hostname':hostname,'requested':True})
        support=remote_acme.status()
        if not support['available']:
            raise ValueError(support['message'])
        first = 'Checking the local DNS address…'
        _REMOTE_SETUP.update(running=True,success=False,message=first,output=first,
                             operation=secrets.token_urlsafe(12),timeout=remote_acme.SETUP_STATUS_TIMEOUT)

    def complete():
        def progress(message):
            with _REMOTE_SETUP_LOCK:
                if _REMOTE_SETUP['message'] != message:
                    _REMOTE_SETUP['message']=message
                    _REMOTE_SETUP['output']+='\n'+message
        try:
            with release_manager.installation_lock():
                network = None
                if data.get('manageDns') is True:
                    network = remote_access.network_for(data.get('interface',''))
                    if not network:
                        raise ValueError('Choose an active Ethernet or Wi-Fi interface with a private IPv4 address.')
                    bind = network['address']
                    progress('Publishing this PC’s private IPv4 address through the DNS provider…')
                    remote_acme.configure_dns(provider,hostname,bind,token,progress)
                else:
                    bind=remote_acme.resolve_address(hostname)
                pem=remote_acme.provision(provider,hostname,token,progress=progress)
                progress('Enabling HTTPS and checking the connection…')
                enable_remote_certificate(provider,hostname,bind,pem,network)
                (remote_access.ROOT/'https-setup-draft.json').unlink(missing_ok=True)
            message = 'Local HTTPS is ready. Open the access address in a browser and create a pairing code.'
            result={'success':True,'message':message}
        except ValueError as exc:
            result={'success':False,'message':str(exc)}
        except Exception:
            result={'success':False,'message':'HTTPS setup could not finish. Check the local certificate files and LAN service, then retry.'}
        with _REMOTE_SETUP_LOCK:
            _REMOTE_SETUP['output']+='\n'+result['message']
            _REMOTE_SETUP.update(running=False,**result)

    threading.Thread(target=complete,daemon=True).start()
    return remote_setup_status()


def decky_plugin_installed():
    """Only treat this application's plugin directory as an installed plugin."""
    path=DECKY_PATH/'plugin.json'
    if (DECKY_PATH.is_symlink() or path.is_symlink() or not path.is_file() or
        any(not (DECKY_PATH/name).is_file() or (DECKY_PATH/name).is_symlink()
            for name in ('main.py','bridge.py','dist/index.js'))):
        return False
    try:
        info=json.loads(path.read_text(encoding='utf-8'))
        return isinstance(info,dict) and info.get('name') in bcm_paths.DECKY_NAMES
    except (ValueError, OSError):
        return False


def installed_components():
    import remote_access
    import remote_streaming
    return {
      **{component:has_scripts(BIN,component) for component in SCRIPTS if component != CONTROLLER_RUNTIME},
      # Legacy installations without a component list can use the owned shell block.
      'ssh': release_manager.managed_ssh_installed(),
      'keyboard': any(status(unit) not in ('unknown','not-installed') for unit in KEYBOARD_UNITS),
      'display-manager': display_manager_installed(),
      'decky': decky_plugin_installed(),
      'bcm-remote': remote_access.addon_installed(),
      'remote-streaming': remote_access.addon_installed() and remote_streaming.installed(),
    }


def component_enabled(component, states=None, disabled=None):
    """Effective activation state, distinct from whether module files exist."""
    import component_state
    states = states if states is not None else installed_components()
    key = component if component in FEATURES else FEATURE_FOR_COMPONENT.get(component)
    if component in FEATURES:
        present = all((installed_universal() if provider == CONTROLLER_RUNTIME else states.get(provider, False))
                      for provider in FEATURES[component])
        if component == 'file-transfer':
            present = present and file_transfer_ready()
    elif component == CONTROLLER_RUNTIME:
        present = installed_universal()
    else:
        present = bool(states.get(component, False))
    if key is None:
        return component in (None, 'other', 'custom') or present
    if not present:
        return present
    if disabled is None:
        disabled = set(component_state.read(HOME)['disabled'])
    if key == 'bcm-remote':
        from service_maintenance import remote_paused
        return key not in disabled and not remote_paused(HOME)
    if key in disabled:
        return False
    for provider in FEATURES.get(key,()):
        provider_key=FEATURE_FOR_COMPONENT.get(provider)
        if provider == 'bcm-remote':
            from service_maintenance import remote_paused
            if remote_paused(HOME) or provider_key in disabled:
                return False
        elif provider_key and provider_key != key and provider_key in disabled:
            return False
    return True


def require_component_enabled(component):
    """Reject an operation at its execution boundary if its feature is paused."""
    if not component_enabled(component):
        raise ValueError('This feature is disabled in System Management → Settings.')


def _component_runtime_failed(key):
    units = []
    if key == 'bcm-remote':
        units = [bcm_paths.REMOTE_UNIT]
    elif key == 'controller-input':
        units = [bcm_paths.STEAM_UNIT, bcm_paths.GAMEPAD_UNIT]
    elif key == 'keyboard-shortcuts':
        units = list(KEYBOARD_UNITS)
    for unit in units:
        try:
            if status(unit) == 'failed':
                return True
        except (OSError, ValueError):
            continue
    return False


def _component_configuration_required(key):
    if key == 'remote-streaming':
        try:
            import remote_streaming
            return not bool(remote_streaming.settings().get('appId'))
        except (OSError, ValueError, ImportError):
            return False
    if key == 'bcm-remote':
        try:
            import remote_access
            return not any(bool(config.get('enabled'))
                           for config in remote_access.connections().values()
                           if isinstance(config, dict))
        except (OSError, ValueError, TypeError, ImportError):
            return False
    return False


def component_health(states=None, *, cache=None):
    import component_state
    from service_maintenance import remote_paused
    states = states if states is not None else installed_components()
    entries = {}
    disabled = set(component_state.read(HOME)['disabled'])
    missing_map = host_dependencies.missing_by_feature(FEATURES.keys(), cache=cache)
    pending_map = host_dependencies.pending_by_feature(FEATURES.keys(), cache=cache)
    pending_removal_map = host_dependencies.pending_removal_by_feature(
        FEATURES.keys(), cache=cache)
    for key, providers in FEATURES.items():
        installed = all((installed_universal() if provider == CONTROLLER_RUNTIME else states.get(provider, False))
                        for provider in providers)
        if key == 'file-transfer':
            installed = installed and file_transfer_ready()
        enabled = installed and component_enabled(key,states,disabled)
        desired = key not in disabled and (key != 'bcm-remote' or not remote_paused(HOME))
        pending_removal = pending_removal_map.get(key, [])
        missing = [name for name in missing_map.get(key, [])
                   if name not in set(pending_removal)]
        pending = pending_map.get(key, [])
        if not installed:
            state = 'missing'
            health = 'not-installed'
        elif not enabled or not desired:
            state = 'disabled'
            health = 'disabled'
        elif pending:
            state = 'pending-install'
            health = 'pending-reboot'
        elif pending_removal:
            state = 'pending-removal'
            health = 'pending-removal'
        elif missing:
            state = 'missing'
            health = 'missing-dependencies'
        elif _component_runtime_failed(key):
            state = 'failed'
            health = 'failed'
        elif _component_configuration_required(key):
            state = 'configuration-required'
            health = 'configuration-required'
        else:
            state = 'installed'
            health = 'healthy'
        entries[key] = {'installed': installed, 'enabled': enabled, 'desired': desired,
                        'health': health,
                        'state': state,
                        'stateLabel': host_dependencies.STATE_LABELS.get(state, state),
                        'missing': missing, 'pending': pending,
                        'pendingRemoval': pending_removal}
    return entries


def visible_category(category, states=None):
    """Central module visibility shared by desktop, LAN and Decky APIs."""
    states=states if states is not None else installed_components()
    category={'sessions':'session','display':'displays','screen':'displays','controllers':CONTROLLER_RUNTIME}.get(category,category)
    if category in ('custom','other',None): return True
    present = installed_universal() if category == CONTROLLER_RUNTIME else bool(states.get(category,False))
    if not present:return False
    key = FEATURE_FOR_COMPONENT.get(category)
    if key is None:return True
    import component_state
    return component_state.enabled(key, HOME)


_COMPONENT_ACTIVATION_LOCK = threading.RLock()


def set_component_activation(feature, enabled):
    """Change a feature's desired state after verifying its installed owner."""
    with _COMPONENT_ACTIVATION_LOCK:
        return _set_component_activation(feature,enabled)


def _set_component_activation(feature, enabled):
    import component_state
    import service_maintenance
    if type(enabled) is not bool:
        raise ValueError('Choose an enabled or disabled state.')
    current = component_health().get(feature)
    if current is None or not current['installed']:
        raise ValueError('This feature is not installed or its dependencies are unavailable.')
    if enabled and current['health'] == 'missing-dependencies':
        raise ValueError('Install or restore the missing dependencies before enabling this feature.')
    if feature in ('decky', 'bcm-remote'):
        if feature == 'decky':
            raise ValueError('Decky Loader is shared with other plugins and cannot be paused by Bazzite Companion.')
        return service_maintenance.set_enabled(bcm_paths.REMOTE_UNIT, enabled, HOME)
    if feature == 'keyboard-shortcuts':
        prior = component_state.enabled(feature, HOME)
        if not enabled:
            component_state.set_enabled(feature, False, HOME)
        def finish(result):
            try:component_state.set_enabled(feature, enabled if result.get('success') else prior, HOME)
            except (OSError,ValueError):pass
        return terminal_action([sys.executable, str(SERVICE_MAINTENANCE),
                                '--enable' if enabled else '--disable', KEYBOARD_UNITS[0]],
                               'Change keyboard shortcut service', track_completion=True,
                               on_completion=finish)
    if feature == 'controller-input':
        units=(bcm_paths.STEAM_UNIT,bcm_paths.GAMEPAD_UNIT)
        before={unit:service_maintenance.unit_info(unit,HOME) for unit in units}
        before={unit:info for unit,info in before.items() if info['installed']}
        if not before:
            raise ValueError('Controller input services are not installed.')
        desired_before={unit:info['enablement']=='enabled' for unit,info in before.items()}
        prior = component_state.enabled(feature,HOME)
        if not enabled:
            component_state.set_enabled(feature,False,HOME)
        changed=[]
        try:
            for unit in before:
                service_maintenance.set_enabled(unit,enabled,HOME)
                changed.append(unit)
        except (OSError,ValueError,RuntimeError):
            for unit in reversed(changed):
                try:service_maintenance.set_enabled(unit,desired_before[unit],HOME)
                except (OSError,ValueError,RuntimeError):pass
            if not enabled:component_state.set_enabled(feature,prior,HOME)
            raise
        component_state.set_enabled(feature,enabled,HOME)
        return {'feature':feature,'enabled':enabled,'services':list(before)}
    previous = component_state.enabled(feature, HOME)
    if feature == 'remote-streaming' and not enabled:
        import remote_streaming
        with release_manager.installation_lock():
            component_state.set_enabled(feature,False,HOME)
            try:
                remote_streaming.stop_and_restore()
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                component_state.set_enabled(feature,previous,HOME)
                raise
    elif feature == 'file-transfer':
        import file_transfer
        with file_transfer.maintenance_gate(exclusive=True):
            component_state.set_enabled(feature,enabled,HOME)
    else:
        component_state.set_enabled(feature,enabled,HOME)
    return {'feature':feature,'enabled':enabled}


def visible_target(target,category,states=None):
    states=states if states is not None else installed_components()
    # These actions depend on their provider even when grouped under System.
    if target=='builtin:DisplayManagerRestart':return component_enabled('display-manager',states)
    if target=='builtin:SteamScreenLock':return component_enabled('steam',states)
    return visible_category(category,states)


def selectable_actions():
    """Selectable aliases only. Do not delete dormant saved shortcuts."""
    available=installed_components()
    catalog=ALIASES.alias_listing(outputs=installed_display_names() if available['displays'] else [])
    return sorted('target:'+t['target'] for t in catalog['targets']
                  if t.get('aliases') and visible_target(t['target'],t.get('category'),available))

_REBOOT_RECONCILE_LOCK = threading.RLock()
_LAST_RECONCILIATION = {}


def _boot_marker_path():
    return HOME/'.local/state/bazzite-companion-manager/last-boot-id'


def _read_boot_marker():
    path = _boot_marker_path()
    try:
        if path.is_symlink() or not path.is_file():
            return ''
        return path.read_text(encoding='ascii').strip()[:64]
    except OSError:
        return ''


def _write_boot_marker(boot_id):
    if not boot_id:
        return
    path = _boot_marker_path()
    try:
        if path.parent.is_symlink() or path.is_symlink():
            return
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix='.last-boot-', dir=path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='ascii') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(boot_id+'\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            Path(temp).unlink(missing_ok=True)
    except OSError:
        return


def _start_owned_service(unit, *, user):
    prefix = ['systemctl','--user'] if user else ['systemctl']
    current = script_check([*prefix,'is-active','--quiet',unit], 4)
    if current['code'] == 0:
        return {'unit':unit,'user':user,'result':'already-running','success':True}
    result = script_check([*prefix,'start',unit], 8)
    if result['code'] and not user:
        result = script_check(['sudo','-n',*prefix,'start',unit], 8)
    return {'unit':unit,'user':user,
            'result':'started' if result['code'] == 0 else 'failed',
            'success':result['code'] == 0}


def activate_owned_services_after_reboot():
    """Verify and start enabled owned services without overriding pauses."""
    import component_state
    from service_maintenance import remote_paused
    outcomes = []

    def start(unit, *, user, feature=None, condition=None, label=''):
        path = (HOME/'.config/systemd/user'/unit if user
                else SYSTEM_UNIT_DIR/unit)
        if not path.is_file() or not bcm_paths.owns_unit(path):
            return
        if feature is not None and not component_state.enabled(feature, HOME):
            outcomes.append({'unit':unit,'user':user,'result':'disabled','success':False,
                             'label':label})
            return
        if condition is not None and not condition():
            outcomes.append({'unit':unit,'user':user,'result':'unavailable','success':False,
                             'label':label})
            return
        if feature == 'bcm-remote' and remote_paused(HOME):
            outcomes.append({'unit':unit,'user':user,'result':'paused','success':False,
                             'label':label})
            return
        outcome = _start_owned_service(unit, user=user)
        outcome['label'] = label
        outcomes.append(outcome)

    def ydotool_ready():
        return bool(host_dependencies.command_available('ydotoold')
                    or Path('/usr/bin/ydotoold').is_file())

    def ydotool_enabled():
        return (component_state.enabled('clipboard', HOME)
                or component_state.enabled('remote-input', HOME))

    start(bcm_paths.REMOTE_UNIT, user=True, feature='bcm-remote', label='Remote')
    start(bcm_paths.STEAM_UNIT, user=True, feature='controller-input',
          label='Steam Controller shortcuts')
    start(bcm_paths.GAMEPAD_UNIT, user=True, feature='controller-input',
          label='Gamepad shortcuts')
    start(bcm_paths.YDOTOOL_UNIT, user=False, condition=lambda: ydotool_ready() and ydotool_enabled(),
          label='ydotool input daemon')
    for unit in KEYBOARD_UNITS:
        start(unit, user=False, feature='keyboard-shortcuts', label='Keyboard shortcuts')
    return outcomes


def _reconcile_after_reboot_snapshot(snapshot):
    global _LAST_RECONCILIATION
    with _REBOOT_RECONCILE_LOCK:
        if not isinstance(snapshot, dict) or not snapshot.get('available'):
            return {}
        changes = host_dependencies.pending_package_changes(snapshot)
        pending = bool(changes['pendingInstall'] or changes['pendingRemoval'])
        boot_id = host_dependencies.current_boot_id()
        previous_boot_id = _read_boot_marker()
        try:
            saved = host_dependencies.read_reboot_state(HOME)
        except (OSError, ValueError):
            saved = {}
        config_present = bcm_paths.config_dir(HOME).is_dir()
        if pending:
            if config_present and previous_boot_id != boot_id:
                _write_boot_marker(boot_id)
            _LAST_RECONCILIATION = {}
            return {'performed':False,'pending':True,'services':[]}
        should_reconcile = bool(saved) or bool(
            previous_boot_id and boot_id and previous_boot_id != boot_id)
        if config_present and previous_boot_id != boot_id:
            _write_boot_marker(boot_id)
        if not should_reconcile:
            return {'performed':False,'pending':False,'services':[]}
        services = activate_owned_services_after_reboot()
        try:
            host_dependencies.clear_reboot_state(HOME)
        except OSError:
            pass
        with _SERVICE_CACHE_LOCK:
            _SERVICE_CACHE.clear()
        verification_cache = {'__rpm_ostree_state__': snapshot}
        components = installed_components()
        feature_states = component_health(components, cache=verification_cache)
        verification = host_dependencies.dependency_report(
            components, feature_states, cache=verification_cache)
        outcome = {
            'performed': True,
            'pending': False,
            'reason': 'saved-reboot-state-resolved' if saved else 'boot-id-changed',
            'bootId': boot_id,
            'services': services,
            'verified': True,
            'dependenciesVerified': True,
            'missingDependencies': [entry['name'] for entry in verification['missingRequired']],
            'pendingDependencies': [entry['name']
                                    for entry in verification['pendingInstallRequired']],
            'componentStates': {key: info['stateLabel']
                                for key, info in feature_states.items()
                                if info.get('installed')},
            'completedAt': int(time.time()),
        }
        _LAST_RECONCILIATION = outcome
        return outcome


def reconcile_after_reboot(snapshot=None):
    """Run post-reboot verification and owned-service activation."""
    snapshot = snapshot if snapshot is not None else host_dependencies.rpm_ostree_state()
    return _reconcile_after_reboot_snapshot(snapshot)


def _component_label(value):
    value = FEATURE_FOR_COMPONENT.get(value, value)
    return COMPONENT_LABELS.get(value, str(value).replace('-', ' ').title())


def _reboot_notice(report, snapshot, feature_states):
    runtime = host_dependencies.live_reboot_status(HOME, snapshot=snapshot, report=report)
    packages = set(runtime.get('packages', []))
    affected_ids = set()
    capabilities = {host_dependencies.PACKAGE_CAPABILITIES[package] for package in packages
                    if package in host_dependencies.PACKAGE_CAPABILITIES}
    for entry in report.get('entries', []):
        if entry.get('package') not in packages or entry.get('package') in host_dependencies.PACKAGE_CAPABILITIES:
            continue
        if entry.get('status') not in ('pending-install', 'pending-removal'):
            continue
        for item in entry.get('features', entry.get('components', [])):
            key = FEATURE_FOR_COMPONENT.get(item, item)
            info = feature_states.get(key, {})
            if not (info.get('installed') and info.get('enabled', True) and info.get('desired', True)):
                continue
            if entry.get('requirement') == 'optional':
                capabilities.add(entry['name'] + ' support')
            elif entry['name'] in info.get('pending', []) or entry['name'] in info.get('pendingRemoval', []):
                affected_ids.add(key)
    affected = sorted(capabilities | {_component_label(item) for item in affected_ids})
    available = []
    if packages and runtime.get('snapshotAvailable'):
        # Advertise only capabilities with a positive live check.
        for key, units in (('controller-input', (bcm_paths.STEAM_UNIT, bcm_paths.GAMEPAD_UNIT)),
                           ('keyboard-shortcuts', KEYBOARD_UNITS)):
            info = feature_states.get(key, {})
            if (info.get('health') == 'healthy' and info.get('enabled') and info.get('desired')
                    and key not in affected_ids and units and all(status(unit) == 'active' for unit in units)):
                available.append(_component_label(key))
        remote = feature_states.get('bcm-remote', {})
        if remote.get('health') == 'healthy' and remote.get('enabled') and remote.get('desired'):
            try:
                for kind, route in connection_statuses()['status'].items():
                    if route['state'] == 'Active':
                        available.append({'http':'Local HTTP', 'https':'Local HTTPS',
                                          'tailscale':'Tailscale'}[kind] + ' connection')
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                pass
    pending_install = list(runtime.get('pendingInstall', []))
    pending_removal = list(runtime.get('pendingRemoval', []))
    if pending_install and pending_removal:
        summary = 'Restart Bazzite to activate staged packages and complete scheduled package removals.'
    elif pending_install:
        summary = 'Restart Bazzite to activate staged packages.'
    elif pending_removal:
        summary = 'Restart Bazzite to complete scheduled package removals.'
    else:
        summary = ''
    return {
        'required': bool(runtime.get('required')),
        'pendingInstall': pending_install,
        'pendingRemoval': pending_removal,
        'packages': sorted(packages),
        'affectedPackages': sorted(packages),
        'affectedComponents': affected,
        'components': affected,
        'affectedComponentIds': sorted(affected_ids),
        'availableNow': sorted(available),
        'summary': summary,
        'live': bool(runtime.get('snapshotAvailable')),
        'savedState': bool(runtime.get('saved')),
    }


def cleanup_recovery():
    import reset_tool
    try:
        return reset_tool.read_recovery(HOME)
    except (OSError, ValueError):
        return None


def response_state():
    path=Path('/usr/local/libexec/bazzite-companion-manager/keyboard_hotkeys.py')
    hotkey_ready = path.exists() and 'CONFIGURABLE_HOTKEYS' in path.read_text(errors='replace')
    app_state=release_manager.launcher_state()
    core_ver=installed_core_version()
    source_pyz=os.environ.get('BCM_SOURCE_PYZ','')
    can_self_update=bool(source_pyz and Path(source_pyz).is_file())
    has_install=bool(installed_core() or app_state.get('installed'))
    needs_self_update=bool(can_self_update and has_install and (
        app_state.get('version')!=APP_VERSION or (installed_core() and core_ver!=APP_VERSION)))
    components = installed_components()
    probe_cache = {}
    snapshot = host_dependencies.rpm_ostree_state()
    probe_cache['__rpm_ostree_state__'] = snapshot
    try:
        reconciliation = _reconcile_after_reboot_snapshot(snapshot)
    except (OSError, ValueError, subprocess.SubprocessError):
        reconciliation = {}
    feature_states = component_health(components, cache=probe_cache)
    report = host_dependencies.dependency_report(components, feature_states, cache=probe_cache)
    for entry in report['entries']:
        entry['featureLabels'] = sorted({_component_label(key) for key in entry['features']})
    reboot = _reboot_notice(report, snapshot, feature_states)
    available = {entry['name']: bool(entry['available']) for entry in report['entries']
                 if entry['kind'] in ('command', 'alternative')}
    dependency_references = host_dependencies.references(
        [key for key, present in components.items() if present])
    missing_dependencies = {}
    pending_dependencies = {}
    for entry in report['entries']:
        if entry['requirement'] != 'required':
            continue
        if entry['status'] in ('missing', 'pending-removal'):
            for component in entry['components']:
                missing_dependencies.setdefault(component, []).append(entry['name'])
        elif entry['status'] == 'pending-install':
            for component in entry['components']:
                pending_dependencies.setdefault(component, []).append(entry['name'])
    missing_dependencies = {component: sorted(set(names))
                            for component, names in missing_dependencies.items()}
    pending_dependencies = {component: sorted(set(names))
                            for component, names in pending_dependencies.items()}
    try:
        custom = bool(available_custom_commands())
    except (OSError,ValueError):
        custom = False
    package_states = {}
    controller_installed = installed_universal()
    for package, requirements in PACKAGE_REQUIREMENTS.items():
        detected = [module for module in requirements
                    if (controller_installed if module == CONTROLLER_RUNTIME else components.get(module,False))]
        present = len(detected) == len(requirements)
        module_states = [feature_states.get(FEATURE_FOR_COMPONENT.get(module, ''), {})
                         for module in requirements]
        missing = sorted({name for info in module_states for name in info.get('missing', [])})
        pending_install = sorted({name for info in module_states for name in info.get('pending', [])})
        pending_removal = sorted({name for info in module_states
                                  for name in info.get('pendingRemoval', [])})
        failed_runtime = any(info.get('state') == 'failed' for info in module_states)
        configuration = any(info.get('state') == 'configuration-required'
                            for info in module_states)
        disabled_features = any(info.get('installed') and info.get('enabled') is False
                                for info in module_states)
        if not present:
            state = 'missing'
        elif pending_install:
            state = 'pending-install'
        elif pending_removal:
            state = 'pending-removal'
        elif missing:
            state = 'missing'
        elif failed_runtime:
            state = 'failed'
        elif configuration:
            state = 'configuration-required'
        elif disabled_features:
            state = 'disabled'
        else:
            state = 'installed'
        package_info = PACKAGE_REGISTRY[package]
        package_states[package] = {
            **{key: package_info[key] for key in ('label', 'group', 'description')},
            'required': package == 'system-features',
            'installed': present,
            'partial': bool(set(detected).intersection(PACKAGE_CHOICES[package])) and not present,
            'enabled': present and all(feature_states.get(FEATURE_FOR_COMPONENT.get(module, ''), {}).get('enabled')
                                       for module in PACKAGE_CHOICES[package]),
            'health': ('not-installed' if not present else
                       'pending-reboot' if pending_install else
                       'pending-removal' if pending_removal else
                       'missing-dependencies' if missing else
                       'failed' if failed_runtime else
                       'configuration-required' if configuration else
                       'disabled' if disabled_features else 'healthy'),
            'state': state,
            'stateLabel': host_dependencies.STATE_LABELS.get(state, state),
            'missing': missing,
            'pendingInstall': pending_install,
            'pendingRemoval': pending_removal,
        }
    try:
        setup_pending = bool(components.get('bcm-remote') and remote_acme.setup_draft().get('requested'))
    except (OSError,ValueError):
        setup_pending = False
    import decky_installer
    return {'version':APP_VERSION,'versionLabel':APP_VERSION_LABEL,'application':app_state,
            'deckyLoader':bool(decky_installer.installed_loader()),
            'installedCoreVersion':core_ver,
            'httpsSetupPending':setup_pending,
            'canSelfUpdate':can_self_update,
            'needsSelfUpdate':needs_self_update,
            'installed':{'core':installed_core(), 'controllers':controller_installed},
            'components':components,
            'componentState':feature_states,
            'packages':package_states,
            'fileTransfer':file_transfer_ready() and component_enabled('file-transfer',components),
            'customActions':custom,
            'preferredController':preferred_controller(),
            'controllerOrder':controller_order(),
            'controllerBatteries':wake_on_controller.controller_batteries(home=HOME),
            'services':visible_services(),
            'interfaces':interface_states(),
            'dependencies':available,
            'dependencyReferences':dependency_references,
            'missingDependencies':missing_dependencies,
            'pendingDependencies':pending_dependencies,
            'systemDependencies':report,
            'reboot': reboot,
            'rebootRequired': reboot['required'],
            'reconciliation': reconciliation or _LAST_RECONCILIATION,
            'cleanupRecovery': cleanup_recovery(),
            'hotkeysReady':hotkey_ready,
            'session': script_check([str(BIN/'session-switch'),'status'],4)['output'].strip()
            if (BIN/'session-switch').is_file() else 'Not installed'}


def load_py(name, location):
    src=BASE/'BCM-Toolkit/bin'/location
    spec=importlib.util.spec_from_file_location(name,str(src))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod



SCREENS = load_py('bazzite_screen_profiles', 'display_profiles.py')
DISPLAY_AUDIO = load_py('bazzite_display_audio', 'display_audio.py')
ALIASES = load_py('bazzite_action_registry', 'bcm_action_registry.py')
CONTROLLER = load_py('bazzite_controller_configurator','controller_configurator.py')
STEAM_ACTIONS = load_py('bazzite_steam_actions', 'steam-actions.py')


def display_backend():
    module=Path(__file__).resolve().parent/'display_discovery.py'
    spec=importlib.util.spec_from_file_location('bazzite_display_discovery',str(module))
    discovery=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(discovery)
    return discovery


def detect_displays():
    return display_backend().discover()


def connected_displays():
    discovery = display_backend()
    game = STEAM_ACTIONS.gamescope_active()
    physical = discovery.physical_displays(parse_edid=DISPLAY_AUDIO._parse_edid)
    result = discovery.connected_displays(physical, {} if game else discovery.discover(), game=game)
    if result['canSelect'] and not (BIN/'display-ssh').is_file():
        result.update(canSelect=False,message='Install Display Profiles in the Manager to switch outputs.')
    return result


@release_manager.installation_lock()
def select_display(device_id):
    import remote_streaming as capture
    import remote_layout
    display = BIN/'display-ssh'
    if not display.is_file():
        raise ValueError('Install Display Profiles in the Manager.')
    capture.require_capture_idle()
    if remote_layout.journal_path().exists():
        raise ValueError('Resolve display recovery before switching displays.')
    live = connected_displays()
    target = next((row for row in live['connected'] if row['id']==device_id and row.get('output')),None)
    if not live['canSelect'] or not target:
        raise ValueError(live['message'] or 'This display is no longer available for selection.')
    if capture.session_kind()=='wayland':
        physical = {row['output'] for row in live['connected'] if row.get('output')}
        remote_layout.Layout(None,capture.session_kind).select_physical(target['output'],physical,capture.require_capture_idle)
        return connected_displays()
    def apply(args):
        capture.require_capture_idle()
        if remote_layout.journal_path().exists():
            raise ValueError('Display recovery is pending.')
        result = script_check([str(display),*args], 8)
        if result['code']:
            raise ValueError('KDE rejected the layout change.')
    return display_backend().select_display(device_id, connected_displays, apply)


def recover_legacy_display_modes(document, live_displays):
    """Replace non-portable numeric mode IDs with the attached monitor's
    currently active resolution/refresh. No display configuration is applied.
    Disconnected or ambiguous outputs are deliberately left untouched.
    """
    converted=copy.deepcopy(document)
    by_name={d['name']:d for d in live_displays
             if d.get('connected') and d.get('enabled')}
    changes=[]
    for profile_name,profile in converted.get('profiles',{}).items():
        for output_name,settings in profile.get('outputs',{}).items():
            raw=str(settings.get('mode',''))
            if not settings.get('enabled') or not re.fullmatch(r'\d+',raw):continue
            device=by_name.get(output_name)
            if not device:continue
            selected=device.get('currentMode','')
            if selected and any(m.get('value')==selected and m.get('current') for m in device.get('modes',[])):
                settings['mode']=selected
                changes.append(f'{profile_name}/{output_name}: {raw} -> {selected}')
    return converted,changes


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
                    import remote_sync
                    remote_sync.recover()
                yield
            finally:
                _CONTROLLER_LOCK_STATE.held=False


_CONTROLLER_LOCK = threading.RLock()
_CONTROLLER_LOCK_STATE = threading.local()


@controller_config_lock()
def get_screens():
    f=CONF/'displays.json'
    from_default=not f.exists()
    if from_default:
        f=BASE/'BCM-Toolkit/config/displays.json'
    data=json.loads(f.read_text(encoding='utf-8'))
    SCREENS.validate(data)
    changes=[]
    if any(re.fullmatch(r'\d+',str(opt.get('mode','')))
           for profile in data.get('profiles',{}).values()
           for opt in profile.get('outputs',{}).values() if opt.get('enabled')):
        try:
            live=detect_displays().get('displays',[])
            candidate,changes=recover_legacy_display_modes(data,live)
            if changes:
                SCREENS.validate(candidate)
                if not from_default:
                    backup_atomic(f,candidate)
                    data=candidate
                else:
                    changes=[]  # Package defaults are read-only; do not claim a saved migration.
        except (OSError,RuntimeError,ValueError,KeyError):
            # Keep old values unchanged when discovery is unavailable. Never
            # guess a refresh rate or overwrite a disconnected monitor profile.
            changes=[]
    return {'doc':data,'installed':not from_default,'recoveredModes':changes}


def backup_atomic(path, obj):
    """Save validated configuration atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():raise ValueError('Configuration path must not be a symlink')
    f=tempfile.NamedTemporaryFile('w',dir=path.parent,prefix='.bazzite-',suffix='.json',delete=False,encoding='utf-8')
    tmp=Path(f.name)
    try:
        with f:
            json.dump(obj,f,indent=2,ensure_ascii=False)
            f.write('\n')
        os.chmod(tmp,0o600)
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)
    return ''

@controller_config_lock()
def save_screens(data, baseline=None):
    if baseline is not None and baseline != get_screens()['doc']:
        raise ValueError('The saved display profiles changed. Keep this editor open to review your edits before reloading.')
    data=SCREENS.canonical_document(data)
    ALIASES.validate_aliases(profiles=data)
    backup=backup_atomic(CONF/'displays.json',data)
    aliases=ALIASES.sync_aliases(profiles=data)
    return {'message':'Screen profiles saved. No display settings were applied. '+aliases['message'],'backup':backup,'doc':data}


# Desktop configuration archives contain only settings, never executable paths,
# LAN credentials, passwords, session tokens or arbitrary commands.
PROFILE_FORMAT = 'bazzite-companion-manager-profile'
PROFILE_SCHEMA = 1
PROFILE_KINDS = ('displays', 'controllers', 'keyboard')
CONTROLLER_KINDS = ('steam', 'dualsense', 'dualshock4', 'xbox')

# Presentation preference only. Never reorder saved bindings or alter reader
# configuration; one setting is shared by KDE, Remote, Decky and PDF.
PREFERRED_CONTROLLER_FILE = CONF/'preferences.json'
CONTROLLER_LABELS = {'steam':'Steam Controller','dualsense':'DualSense',
                     'dualshock4':'DualShock 4','xbox':'Xbox'}


def preferred_controller():
    try:
        if PREFERRED_CONTROLLER_FILE.is_symlink():
            return 'steam'
        doc=json.loads(PREFERRED_CONTROLLER_FILE.read_text(encoding='utf-8'))
        kind=doc.get('preferred_controller') if isinstance(doc,dict) else None
        return kind if kind in CONTROLLER_KINDS else 'steam'
    except (OSError,ValueError,TypeError):
        return 'steam'


def controller_order():
    selected=preferred_controller()
    return [selected,*[kind for kind in CONTROLLER_KINDS if kind!=selected]]


@controller_config_lock()
def set_preferred_controller(kind):
    if kind not in CONTROLLER_KINDS or not isinstance(kind,str):
        raise ValueError('Choose a supported preferred controller')
    CONF.mkdir(mode=0o700,parents=True,exist_ok=True)
    if PREFERRED_CONTROLLER_FILE.is_symlink():
        raise ValueError('Preferences path must not be a symbolic link')
    # Preserve any future non-controller settings in the same file.
    try:
        current=json.loads(PREFERRED_CONTROLLER_FILE.read_text(encoding='utf-8'))
        if not isinstance(current,dict):current={}
    except (OSError,ValueError,TypeError):current={}
    current['preferred_controller']=kind
    fd,temporary=tempfile.mkstemp(prefix='.preferences-',dir=CONF)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            json.dump(current,stream,indent=2,ensure_ascii=False)
            stream.write('\n')
        os.chmod(temporary,0o600)
        os.replace(temporary,PREFERRED_CONTROLLER_FILE)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)
    return {'preferredController':kind,'controllerOrder':controller_order(),
            'message':'Preferred controller updated.'}



def export_portable_profile(kind):
    if kind not in PROFILE_KINDS:
        raise ValueError('Unknown configuration section')
    if kind == 'displays':
        payload = get_screens()['doc']
    elif kind == 'controllers':
        payload = {name: controller_bindings(name) for name in CONTROLLER_KINDS}
    else:
        payload = get_hotkeys()
    return {'format': PROFILE_FORMAT, 'schema': PROFILE_SCHEMA,
            'section': kind, 'data': copy.deepcopy(payload)}


@controller_config_lock()
def import_portable_profile(kind, document):
    """Replace one section with validated content and rollback partial writes.

    Import only display settings and validated bindings to registered actions.
    """
    if kind not in PROFILE_KINDS or not isinstance(document, dict):
        raise ValueError('Invalid configuration file')
    if (document.get('format') != PROFILE_FORMAT or
            type(document.get('schema')) is not int or
            document['schema'] != PROFILE_SCHEMA or
            document.get('section') != kind):
        raise ValueError('File format or section does not match this import')
    payload = document.get('data')
    if kind == 'displays':
        if not isinstance(payload, dict):
            raise ValueError('Invalid display profiles')
        result = save_screens(payload)
        return {'message': 'Display profiles imported. No display changes were applied. '+result['message']}
    if kind == 'keyboard':
        if not isinstance(payload, dict):
            raise ValueError('Invalid keyboard shortcuts')
        result = save_hotkeys(payload)
        return {'message': 'Keyboard shortcuts imported. '+result['message'],
                'conflicts': result.get('conflicts', [])}
    if not isinstance(payload, dict) or set(payload) != set(CONTROLLER_KINDS):
        raise ValueError('Controller file must contain Steam, DualSense, DualShock 4 and Xbox mappings')
    eligible = aliased_target_ids()
    # Reject malformed or unavailable actions before modifying any configuration.
    for kind_name, rows in payload.items():
        if not isinstance(rows, list) or len(rows) > 80:
            raise ValueError('Invalid number of '+kind_name+' mappings')
        for binding in rows:
            if not isinstance(binding,dict) or binding.get('action') not in eligible:
                raise ValueError('An imported '+kind_name+' action is missing its assigned alias. Configure Aliases & SSH first.')
            if not isinstance(binding.get('name'),str) or len(binding['name'])>100:
                raise ValueError('Invalid mapping name')
            if not isinstance(binding.get('enabled',True),bool):
                raise ValueError('Invalid enabled state')
        path,fallback,service,reader=controller_path(kind_name)
        doc=json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
        for binding in rows:
            action=binding['action']
            if action not in doc['actions']:
                command=action_command(action)
                if command is None:
                    raise ValueError('Unknown action: '+action)
                doc['actions'][action]=command
        if kind_name=='steam':
            doc['bindings']=rows
        else:
            doc['profiles'][kind_name]=rows
        CONTROLLER.validate_basic(doc, kind_name)
        if reader.is_file():
            CONTROLLER.validate_with_reader(doc,kind_name,reader)
    # A sync ID describes the SAME logical action across controller profiles.
    # Reject inconsistent imported identities rather than allowing a later
    # synchronized edit to unexpectedly overwrite a different action.
    identities = {}
    for kind_name, rows in payload.items():
        for row in rows:
            uid = row.get('sync_id')
            if not uid:
                continue
            previous_action = identities.setdefault(uid, row['action'])
            if previous_action != row['action']:
                raise ValueError('Conflicting synchronized mapping identity across controller profiles')
    # One transaction across the Steam JSON and shared generic JSON. Use
    # existing save functions to honor live reader restart and hold checks.
    with controller_config_lock():
        originals = {}
        for kind_name in CONTROLLER_KINDS:
            path=controller_path(kind_name)[0]
            if path not in originals:
                if path.is_symlink():
                    raise ValueError('Controller configuration must not be a symlink')
                originals[path]=path.read_bytes() if path.is_file() else None
        try:
            for kind_name in CONTROLLER_KINDS:
                save_controller(kind_name, copy.deepcopy(payload[kind_name]), sync=False, restart_reader=False)
            refresh_changed_controller_readers(CONTROLLER_KINDS)
        except Exception:
            for path, content in originals.items():
                if content is None:
                    path.unlink(missing_ok=True)
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    release_manager._atomic_bytes(path,content,0o600)
            # Restore live readers only once after the JSON rollback.
            refresh_changed_controller_readers(CONTROLLER_KINDS,strict=False)
            raise
    return {'message':'All four controller configurations imported successfully.'}


def installed_display_names():
    """Get connected KDE output names at runtime; never use stored machine IDs."""
    try:
        discovered=detect_displays()
        return [d['name'] for d in discovered.get('displays',[]) if d.get('connected',True)]
    except (OSError,ValueError,RuntimeError):
        return []


def custom_action_names(aliases=None):
    """Display names are independent of stored action identities and arguments."""
    import remote_access
    aliases = aliases if aliases is not None else ALIASES.alias_listing()
    primary = {row['target']:row['name'] for row in aliases['aliases']}
    try:
        records = remote_access.read(CONF/'automations.json',{})
    except (OSError,ValueError):
        records = {}
    names = {}
    for action,entry in load_custom_actions()['actions'].items():
        filename,args = custom_action_entry(entry)
        row = records.get(args[0],{}) if filename=='bcm-automation.py' and len(args)==2 else {}
        fallback = row.get('name')
        if not fallback:
            label = action.removeprefix('user-')
            if label.startswith('bcm-'):
                label = re.sub(r'-[a-f0-9]{8}-[a-f0-9]{6}$','',label.removeprefix('bcm-'))
            fallback = label.replace('-',' ').title() or 'Custom action'
        names[action] = primary.get('custom:'+action) or fallback
    return names


def get_aliases(*, commands=False):
    result=ALIASES.alias_listing(outputs=installed_display_names())
    state=installed_components()
    descriptors=ALIASES.available_targets() if commands else {}
    custom={f'custom:{name}' for name in available_custom_commands()}
    result['targets']=[t for t in result['targets']
                       if visible_target(t['target'],t.get('category'),state)
                       and (not t['target'].startswith('custom:') or t['target'] in custom)]
    names=custom_action_names(result)
    for target in result['targets']:
        if target['target'].startswith('custom:'):
            target['label']=names.get(target['target'][7:],'Custom action')
        target['minHoldMs']=CONTROLLER.minimum_hold_ms('target:'+target['target'])
        target['defaultAlias']=ALIASES.default_alias(target['target'])
        if commands:
            descriptor=descriptors.get(target['target']) or ALIASES._hdr_target(target['target'])
            if descriptor:
                target['command']=ssh_target_command(descriptor)
    visible={t['target'] for t in result['targets']}
    result['aliases']=[a for a in result['aliases'] if a['target'] in visible]
    return result


def ssh_target_arguments(descriptor):
    kind, name, *args = descriptor
    prefix = '~/.local/share/bazzite-companion-manager/bin/'
    if kind == 'builtin':
        return [prefix+name, *args]
    if kind == 'custom':
        return [str(CUSTOM_BIN/name), *args]
    operation = {'profile':'apply', 'profile-preview':'preview', 'profile-show':'show', 'hdr':'hdr'}[kind]
    return [prefix+'display-profiles', operation, name, *args]


def ssh_target_command(descriptor):
    executable, *args = ssh_target_arguments(descriptor)
    # Keep tilde expansion for the managed bin prefix and quote every argument.
    prefix = '~/' + shlex.quote(executable[2:]) if executable.startswith('~/') else shlex.quote(executable)
    return ' '.join((prefix, *map(shlex.quote,args)))


@controller_config_lock()
def save_alias_settings(doc):
    if not isinstance(doc,dict) or set(doc)-{'version','overrides','extra'} or doc.get('version')!=1:
        raise ValueError('Invalid alias configuration')
    if not isinstance(doc.get('overrides'),dict) or not isinstance(doc.get('extra'),dict):
        raise ValueError('Invalid alias settings')
    if len(doc['overrides'])>256 or len(doc['extra'])>256:
        raise ValueError('Too many aliases')
    # Changing an alias name is safe (bindings use stable IDs). Removing the last
    # alias from an assigned action is not: never leave active mappings orphaned.
    future={ 'target:'+t for t in ALIASES._registry(preferences=doc)[1].values() }
    current=aliased_target_ids()
    removed=current-future
    if removed:
        for which in ('steam','dualsense','dualshock4','xbox'):
            for binding in controller_bindings(which):
                if binding.get('action') in removed:
                    raise ValueError('Cannot remove the last alias from an assigned controller action: '+binding['action'])
        for binding in get_hotkeys()['bindings']:
            if binding.get('action') in removed:
                raise ValueError('Cannot remove the last alias from an assigned keyboard action: '+binding['action'])
    # Full collision checking includes filesystem and system commands.
    ALIASES.validate_aliases(preferences=doc)
    backup=backup_atomic(ALIASES.PREFERENCES,{'version':1,'overrides':doc['overrides'],'extra':doc['extra']})
    result=ALIASES.sync_aliases()
    return {'message':result['message'],'backup':backup,**get_aliases()}


def screen_preview(name, doc=None):
    obj=(SCREENS.validate(doc) if doc is not None else get_screens()['doc'])['profiles'].get(name)
    if not obj:raise ValueError('Screen profile not found')
    cmd=shlex.join(SCREENS.command(obj))
    audio_note=DISPLAY_AUDIO.preview_profile_audio(obj)
    return {'command':cmd+'\n'+audio_note,'audioPreview':audio_note,'profile':obj}


def screen_audio_outputs():
    return DISPLAY_AUDIO.inventory()


def screen_test_audio(name, doc=None):
    obj=(SCREENS.validate(doc) if doc is not None else get_screens()['doc'])['profiles'].get(name)
    if not obj:raise ValueError('Screen profile not found')
    return DISPLAY_AUDIO.apply_profile_audio(obj, wait_seconds=1.5, settle_seconds=0.0)


def apply_screen(name, confirmed):
    if not confirmed:raise ValueError('Confirmation required to apply display settings')
    if not (BIN/'display-profiles').is_file():raise ValueError('Toolkit not installed: install the core component first')
    if not isinstance(name,str) or not SCREENS.PROFILE.fullmatch(name):raise ValueError('Invalid profile name')
    if name not in get_screens()['doc']['profiles']:raise ValueError('Screen profile does not exist')
    out=script_check([str(BIN/'display-profiles'),'apply',name],20)
    return {'message':out['output'], 'exit':out['code']}


def controller_path(which):
    if which=='steam':
        return (UNIVERSAL_CONF/'steam.json', BASE/'BCM-Controller-Shortcuts/src/steam.json',
                bcm_paths.STEAM_UNIT, BIN/'steam_hid.py')
    if which in ('dualsense','dualshock4','xbox'):
        return (UNIVERSAL_CONF/'generic.json', BASE/'BCM-Controller-Shortcuts/src/generic.json',
                bcm_paths.GAMEPAD_UNIT, BIN/'bcm-controller-gamepads.py')
    raise ValueError('Unknown controller')


def custom_actions_path():
    return CONF/'custom-actions.json'


CUSTOM_FILE_RE = r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,100}'
CUSTOM_ID_RE = r'user-[a-z][a-z0-9-]{1,40}'
CUSTOM_MAX_FILE_BYTES = 384 * 1024


def custom_action_entry(value):
    """Support filename-based and argument-based custom actions.

    Arguments are an argv array, never a string evaluated by a shell.
    """
    if isinstance(value, str):
        name, argv = value, []
    elif isinstance(value, dict) and {'script','args'} <= set(value) <= {'script','args','category'}:
        name, argv = value['script'], value['args']
    else:
        raise ValueError('Invalid custom action: expected a script filename and arguments')
    if not isinstance(name,str) or not re.fullmatch(CUSTOM_FILE_RE,name) or name.startswith('.'):
        raise ValueError('Invalid custom action script filename')
    if (not isinstance(argv,list) or len(argv)>16 or
            any(not isinstance(arg,str) or not arg or len(arg.encode('utf-8'))>512 or
                any(ord(c)<32 or ord(c)==127 for c in arg) for arg in argv) or
            sum(len(arg.encode('utf-8')) for arg in argv)>2048):
        raise ValueError('Invalid custom action arguments (maximum 16 plain-text arguments)')
    category=value.get('category','custom') if isinstance(value,dict) else 'custom'
    if category not in ('custom','audio','clipboard','displays','power','session','steam','system'):
        raise ValueError('Invalid custom action category')
    return name,list(argv)


def parse_custom_args(args):
    if isinstance(args,str):
        try:args=shlex.split(args,posix=True)
        except ValueError as e:raise ValueError('Invalid quoted arguments: '+str(e)) from e
    # A missing arguments list uses an empty argument vector.
    return custom_action_entry({'script':'placeholder.sh','args':args if args is not None else []})[1]


def load_custom_actions():
    f=custom_actions_path()
    if f.is_symlink():raise ValueError('Custom actions registry must not be a symlink')
    doc=json.loads(f.read_text(encoding='utf-8')) if f.exists() else {'actions':{}}
    if not isinstance(doc,dict) or not isinstance(doc.get('actions'),dict) or len(doc['actions'])>64:
        raise ValueError('Invalid custom actions registry')
    for action,value in doc['actions'].items():
        if not isinstance(action,str) or not re.fullmatch(CUSTOM_ID_RE,action):
            raise ValueError('Invalid custom action ID')
        custom_action_entry(value)
    return doc


def valid_custom_script(filename):
    if not isinstance(filename,str) or not re.fullmatch(CUSTOM_FILE_RE,filename) or filename.startswith('.'):
        raise ValueError('Specify only an imported script filename')
    if CUSTOM_BIN.is_symlink() or not CUSTOM_BIN.is_dir():
        raise ValueError('Custom actions directory is not installed')
    path=CUSTOM_BIN/filename
    if path.is_symlink() or not path.is_file() or not os.access(path,os.X_OK) or path.resolve().parent!=CUSTOM_BIN.resolve():
        raise ValueError('Custom action script must be an executable regular file in the actions directory')
    return path


def custom_script_command(action):
    value=load_custom_actions()['actions'].get(action)
    if value is None:return None
    name,args=custom_action_entry(value)
    return [str(valid_custom_script(name)),*args]


def available_custom_commands():
    commands = {}
    for action,value in load_custom_actions()['actions'].items():
        name, args = custom_action_entry(value)
        try:
            path = valid_custom_script(name)
        except ValueError:
            continue
        commands[action] = [str(path), *args]
    return commands


@controller_config_lock()
def register_custom_action(slug,filename,args=None,category='custom'):
    if not isinstance(slug,str) or not re.fullmatch(r'[a-z][a-z0-9-]{1,40}',slug):
        raise ValueError('Action name must use 2–41 lowercase letters, numbers or hyphens')
    args=parse_custom_args(args)
    if category not in ('custom','audio','clipboard','displays','power','session','steam','system'):
        raise ValueError('Invalid action category')
    valid_custom_script(filename)
    action='user-'+slug
    data=load_custom_actions()
    if action in data['actions']:raise ValueError('Action ID already registered; choose another name')
    if len(data['actions'])>=64:raise ValueError('Maximum 64 custom actions')
    data['actions'][action]={'script':filename,'args':args,'category':category}
    # Reject collisions with display profiles, built-in actions and PATH commands
    # BEFORE writing registry or creating any SSH alias links.
    ALIASES.validate_aliases(actions=data)
    backup=backup_atomic(custom_actions_path(),data)
    result=ALIASES.sync_aliases(actions=data)
    return {'message':'Custom action registered with an automatically assigned alias. '+result['message'],
            'backup':backup,'actions':data['actions']}


@controller_config_lock()
def import_custom_action(slug,filename,content_b64,args=None,category='custom'):
    """Import via the desktop browser file picker; no user-provided paths are followed."""
    if not isinstance(filename,str) or not re.fullmatch(CUSTOM_FILE_RE,filename) or filename.startswith('.'):
        raise ValueError('Unsupported filename; rename the script to use letters, numbers, dots, _ or -')
    if not isinstance(content_b64,str) or len(content_b64)>((CUSTOM_MAX_FILE_BYTES+2)//3)*4+16:
        raise ValueError('Script exceeds the 384 KiB import limit')
    try:content=base64.b64decode(content_b64,validate=True)
    except (binascii.Error,ValueError) as e:raise ValueError('Invalid uploaded file') from e
    if not content or len(content)>CUSTOM_MAX_FILE_BYTES or b'\x00' in content:
        raise ValueError('Choose a nonempty text script (maximum 384 KiB)')
    if not content.startswith(b'#!') or b'\n' not in content[:256]:
        raise ValueError('The file must be a script with a shebang (e.g. #!/usr/bin/env bash)')
    # Check action registry requirements before writing managed executables.
    if not isinstance(slug,str) or not re.fullmatch(r'[a-z][a-z0-9-]{1,40}',slug):
        raise ValueError('Custom action name must use lowercase letters, digits and hyphens')
    args=parse_custom_args(args)
    if category not in ('custom','audio','clipboard','displays','power','session','steam','system'):
        raise ValueError('Invalid action category')
    data=load_custom_actions()
    if 'user-'+slug in data['actions']:raise ValueError('Action already exists; create a variant instead')
    if len(data['actions'])>=64:raise ValueError('Maximum 64 custom actions')
    actions = {**data['actions'],'user-'+slug:{'script':filename,'args':args,'category':category}}
    aliases = ALIASES.validate_aliases(actions={'actions':actions})
    if filename in aliases or filename in ('bcm-action','bcm_action_registry.py'):
        raise ValueError('Script filename conflicts with an internal SSH command; choose a different filename')
    if CUSTOM_BIN.is_symlink():raise ValueError('Custom actions directory must not be a symlink')
    CUSTOM_BIN.mkdir(mode=0o700,parents=True,exist_ok=True)
    destination=CUSTOM_BIN/filename
    if destination.is_symlink():raise ValueError('A symlink with this filename already exists; refusing to replace it')
    if destination.exists():
        if not destination.is_file() or destination.read_bytes()!=content:
            raise ValueError('A different script with this name is already imported. No file was overwritten.')
        # Reuse byte-for-byte identical scripts, preserving one executable for variants.
        if not os.access(destination,os.X_OK):
            raise ValueError('An identical imported script but is not executable; enable its executable permission')
        created=False
    else:
        # Atomic create without following symlinks or overwriting other files.
        fd=None
        try:
            flags=os.O_CREAT|os.O_EXCL|os.O_WRONLY
            if hasattr(os,'O_NOFOLLOW'):flags|=os.O_NOFOLLOW
            fd=os.open(destination,flags,0o700)
            with os.fdopen(fd,'wb') as out:
                fd=None
                out.write(content)
                out.flush()
                os.fsync(out.fileno())
        finally:
            if fd is not None:os.close(fd)
        created=True
    try:
        result=register_custom_action(slug,filename,args,category)
    except Exception:
        if created and destination.is_file() and not destination.is_symlink() and destination.read_bytes()==content:
            destination.unlink()
        raise
    result['message']=('Script imported into the dedicated actions directory and action registered.' if created
                       else 'Matching imported script reused and action registered.')
    result['script']=filename
    return result

@controller_config_lock()
def delete_custom_action(action):
    doc=load_custom_actions()
    if action not in doc['actions']:raise ValueError('Unknown custom action')
    # Do not silently break existing bindings.
    for which in ('steam','dualsense','dualshock4','xbox'):
        if any(b['action'] in (action, 'target:custom:'+action) for b in controller_bindings(which)):
            raise ValueError('Remove this action from controller bindings before unregistering')
    if any(b['action'] in (action, 'target:custom:'+action) for b in get_hotkeys()['bindings']):
        raise ValueError('Remove this action from keyboard bindings before unregistering')
    script,_=custom_action_entry(doc['actions'][action])
    # Only remove an executable once the last registered variant referencing
    # its filename is deleted. Never traverse or unlink arbitrary paths.
    del doc['actions'][action]
    in_use=any(custom_action_entry(value)[0]==script for value in doc['actions'].values())
    candidate=CUSTOM_BIN/script
    if not in_use and candidate.is_symlink():
        raise ValueError('Managed action path is a symlink; remove it manually')
    if not in_use and candidate.exists():
        if not candidate.is_file() or candidate.resolve().parent!=CUSTOM_BIN.resolve():
            raise ValueError('Script is outside the managed actions directory')
    ALIASES.validate_aliases(actions=doc)
    backup=backup_atomic(custom_actions_path(),doc)
    aliases=ALIASES.sync_aliases(actions=doc)
    removed=False
    if not in_use and candidate.is_file():
        try:
            candidate.unlink()
            removed=True
        except OSError as exc:
            # The registry is already saved; report the leftover file clearly.
            raise OSError('Action unregistered, but its script could not be deleted: '+str(exc)) from exc
    message=('Action unregistered and unused managed script removed. ' if removed else
             'Action unregistered; shared script retained. ' if in_use else
             'Action unregistered; script was already absent. ')
    return {'message':message+aliases['message'],
            'backup':backup,'actions':doc['actions'],'scriptDeleted':removed}


# Old saved IDs are transparently mapped to stable registry targets. Aliases are
# the eligibility gate for new choices across both shortcut editors.
LEGACY_TARGETS = {
    'copy':'builtin:ClipboardCopy','paste':'builtin:ClipboardPaste',
    'force-quit-game':'builtin:SteamQuitGame','refresh-steam-ui':'builtin:SteamRefresh',
    'restart-steam':'builtin:SteamRestart','restart-gamescope':'builtin:GamescopeRestart',
    'poweroff':'builtin:PowerOff','reboot':'builtin:PowerReboot',
    'suspend':'builtin:PowerSuspend','desktop-mode':'builtin:PlasmaDesktop',
    'session-plasma':'builtin:PlasmaDesktop','session-game':'builtin:SteamGameMode',
    'steam:screen-lock':'builtin:SteamScreenLock',
    'steam:refresh-ui':'builtin:SteamRefresh','steam:force-quit-game':'builtin:SteamQuitGame',
    'steam:restart-steam':'builtin:SteamRestart',
    'steam:restart-gamescope':'builtin:GamescopeRestart',
}
LEGACY_TARGETS.update({'audio:'+x:'builtin:'+{
    'cycle-output':'AudioCycle','volume-up':'VolumeUp','volume-down':'VolumeDown',
    'volume-mute':'VolumeMute','microphone-cycle':'MicrophoneCycle',
    'microphone-mute':'MicrophoneMute','media-play-pause':'MediaPlayPause',
    'media-next':'MediaNext','media-previous':'MediaPrevious'}[x] for x in AUDIO_ACTIONS})

def aliased_target_ids():
    return {'target:'+a['target'] for a in ALIASES.alias_listing()['aliases']}

def normalize_alias_action(action):
    if not isinstance(action,str):return action
    if action=='target:builtin:'+'Clipboard'+'Receive':return 'target:builtin:ClipboardSend'
    if action.startswith('target:'):return action
    if action.startswith('screen:'):target='profile:'+action.split(':',1)[1]
    elif action.startswith('user-'):target='custom:'+action
    else:target=LEGACY_TARGETS.get(action)
    result='target:'+target if target else action
    return result if result in aliased_target_ids() else action

def supported_actions():
    # Only show actions with explicitly assigned aliases.
    return sorted(aliased_target_ids())


def action_command(name):
    if name.startswith('target:'):
        if name not in aliased_target_ids():raise ValueError('Action has no assigned alias')
        ALIASES.target_descriptor(name[7:])
        return [str(BIN/'bcm-action'),'--target',name[7:]]
    if name.startswith('user-'):
        return custom_script_command(name)
    if name in OPTIONAL_ACTIONS:
        return [str(BIN/'audio-control'), name.split(':',1)[1]]
    if name in ('session-plasma','session-game'):
        return [str(BIN/'session-switch'), 'plasma' if name=='session-plasma' else 'game']
    if name.startswith('steam:') and name[6:] in ('refresh-ui','restart-steam','restart-gamescope','force-quit-game','screen-lock'):
        return [str(BIN/'steam-ssh'),name[6:]]
    if name.startswith('screen:') and SCREENS.PROFILE.fullmatch(name[7:]):
        profile=name.split(':',1)[1]
        if profile not in get_screens()['doc']['profiles']:
            raise ValueError('Screen profile not found')
        return [str(BIN/'display-profiles'),'apply',profile]
    return None



def controller_bindings(which):
    path,fallback,_,_=controller_path(which)
    doc=json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
    bindings=doc['bindings'] if which=='steam' else doc['profiles'][which]
    for binding in bindings:binding['action']=normalize_alias_action(binding.get('action'))
    return bindings


def controller_sync_preference():
    import remote_access
    try:
        return remote_access.read(CONF/'remote-controller-preference.json',{}).get('sync') is not False
    except (ValueError,OSError):
        return True


def save_controller_sync_preference(enabled):
    import remote_access
    path = CONF/'remote-controller-preference.json'
    if any(config.get('enabled') for config in remote_access.connections().values()) or path.is_file():
        remote_access.write(path,{'sync':enabled})


def get_controller(which):
    path,_,service,reader=controller_path(which)
    return {'which':which,'bindings':controller_bindings(which),'buttons':(list(CONTROLLER.STEAM_BUTTONS) if which=='steam' else list(CONTROLLER.GENERIC_BUTTONS)),
            'actions':selectable_actions(),'syncControllers':controller_sync_preference(),
            'installed':path.exists(),'reader':reader.is_file(),'service':service}


@controller_config_lock()
def save_controller(which,bindings,new_action=None,sync=False,restart_reader=True):
    path,fallback,service,reader=controller_path(which)
    doc=json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
    if not isinstance(bindings,list) or len(bindings)>80:raise ValueError('Invalid number of bindings (maximum 80)')
    eligible=aliased_target_ids()
    for b in bindings:
        if not isinstance(b,dict) or b.get('action') not in eligible:
            raise ValueError('Assign an action with an alias in Aliases & SSH before saving controller mappings')
    if new_action:
        slug=str(new_action.get('slug','')).strip()
        filename=str(new_action.get('script','')).strip()
        if not re.fullmatch(r'[a-z][a-z0-9-]{1,40}',slug):raise ValueError('Invalid action name')
        key='user-'+slug
        if key in doc['actions']:raise ValueError('Action already exists')
        if not filename or '/' in filename or filename.startswith('.'):
            raise ValueError('Select an imported executable filename')
        target=CUSTOM_BIN/filename
        if target.is_symlink() or not target.is_file() or not os.access(target,os.X_OK):
            raise ValueError('Script must exist and be executable in the actions directory')
        if target.resolve().parent != CUSTOM_BIN.resolve():raise ValueError('Script is outside the actions directory')
        register_custom_action(slug,filename)
        doc['actions'][key]=[str(target)]
    for b in bindings:
        act=str(b.get('action','')) if isinstance(b,dict) else ''
        if act in doc['actions']:continue
        cmd=action_command(act)
        if cmd is None:raise ValueError('Action not available: '+act)
        # Only exact whitelisted scripts, never a shell command from input.
        doc['actions'][act]=cmd
    bindings=retain_remote_controller_ids(which, bindings)
    if which=='steam':doc['bindings']=bindings
    else:doc['profiles'][which]=bindings
    CONTROLLER.validate_basic(doc,which)
    if reader.is_file():CONTROLLER.validate_with_reader(doc,which,reader)
    original=path.read_bytes() if path.is_file() else None
    backup=backup_atomic(path,doc)
    if not restart_reader:
        return {'message':'Controller bindings saved; reader refresh pending.','backup':backup}
    if reader.is_file() and status(service)=='active':
        out=script_check(['systemctl','--user','restart',service],12)
        if out['code']:
            # Restore the exact prior configuration if restarting the reader fails.
            if original is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(original)
                path.chmod(0o600)
            script_check(['systemctl','--user','restart',service],10)
            raise ValueError('Reader restart failed; previous configuration restored. '+out['output'])
        return {'message':'Controller bindings saved and reader restarted.','backup':backup}
    return {'message':'Controller bindings saved; they will take effect on reader start or installation.','backup':backup}



# Shared logical actions, device-specific physical buttons. No device IDs are
# persisted. Synchronization is opt-in per save and is validated before writes.
SYNC_BUTTON_CANDIDATES = {
    'steam': [
        ('VIEW','A'), ('VIEW','B'), ('VIEW','X'), ('VIEW','Y'),
        ('L4','A'), ('R4','A'), ('L5','B'), ('R5','B'),
        ('VIEW','LB'), ('VIEW','RB'), ('MENU','LB'), ('MENU','RB'),
        ('VIEW','LT'), ('VIEW','RT'), ('VIEW','L3'), ('VIEW','R3'),
        ('VIEW','DPAD_UP'), ('VIEW','DPAD_DOWN'),
        ('L4','L5','VIEW'), ('R4','R5','VIEW'),
    ],
    'dualsense': [
        ('MOD','L1'), ('MOD','R1'), ('MOD','L2'), ('MOD','R2'),
        ('MOD','A'), ('MOD','B'), ('MOD','X'), ('MOD','Y'),
        ('MOD','DPAD_UP'), ('MOD','DPAD_DOWN'),
        ('MOD','DPAD_LEFT'), ('MOD','DPAD_RIGHT'),
        ('MOD','L1','L2'), ('MOD','R1','R2'),
        ('MOD','L1','R1'), ('MOD','L2','R2'),
    ],
        'dualshock4': [
        ('MOD','L1'), ('MOD','R1'), ('MOD','L2'), ('MOD','R2'),
        ('MOD','A'), ('MOD','B'), ('MOD','X'), ('MOD','Y'),
        ('MOD','DPAD_UP'), ('MOD','DPAD_DOWN'),
        ('MOD','DPAD_LEFT'), ('MOD','DPAD_RIGHT'),
        ('MOD','L1','R1'), ('MOD','L2','R2'),
    ],
    'xbox': [
        ('MOD','L1'), ('MOD','R1'), ('MOD','L2'), ('MOD','R2'),
        ('MOD','A'), ('MOD','B'), ('MOD','X'), ('MOD','Y'),
        ('MOD','DPAD_UP'), ('MOD','DPAD_DOWN'),
        ('MOD','DPAD_LEFT'), ('MOD','DPAD_RIGHT'),
        ('MOD','L1','L2'), ('MOD','R1','R2'),
        ('MOD','L1','R1'), ('MOD','L2','R2'),
    ],
}


def _chord(binding):
    return frozenset(binding['buttons'])


def _translate_chord(buttons, source, target):
    """Preserve real button equivalents; never invent a rear-button equivalent."""
    if source == 'steam' and target != 'steam':
        mapping = {'VIEW':'MOD', 'MENU':'MENU', 'LB':'L1', 'RB':'R1', 'LT':'L2', 'RT':'R2'}
        if any(k in {'L4','L5','R4','R5','QAM'} for k in buttons):
            return None
    elif source != 'steam' and target == 'steam':
        mapping = {'MOD':'VIEW', 'MENU':'MENU', 'L1':'LB', 'R1':'RB', 'L2':'LT', 'R2':'RT'}
    else:
        mapping = {}
    result = [mapping.get(k,k) for k in buttons]
    allowed = set(CONTROLLER.STEAM_BUTTONS if target == 'steam' else CONTROLLER.GENERIC_BUTTONS)
    if len(result) not in (2,3) or len(set(result)) != len(result) or not set(result) <= allowed:
        return None
    return result


def _match_source_rows(before, after, kind):
    """Associate edited bindings before comparing actions or button counts.

    Stable sync_id is preferred. Fresh configurations also work using
    action+chord, action occurrence, chord and finally unchanged row order.
    """
    assigned = {}
    old_free = set(range(len(before)))
    for heuristic, matches in enumerate((
        lambda new,old: new.get('remote_id') and new['remote_id'] == remote_controller_id(kind,old),
        lambda new,old: new.get('sync_id') and new.get('sync_id') == old.get('sync_id'),
        lambda new,old: new['action'] == old['action'] and _chord(new)==_chord(old),
        lambda new,old: new['action'] == old['action'],
        lambda new,old: _chord(new)==_chord(old),
    )):
        for index,row in enumerate(after):
            if index in assigned or (heuristic >= 2 and row.get('remote_id')):continue
            selected = next((j for j in sorted(old_free) if matches(row,before[j])),None)
            if selected is not None:
                assigned[index]=selected
                old_free.remove(selected)
    # A renamed action with edited buttons still corresponds to the same
    # existing row if its position has not been repurposed.
    if len(after)==len(before):
        for index in range(len(after)):
            if index not in assigned and index in old_free and not after[index].get('remote_id'):
                assigned[index]=index
                old_free.remove(index)
    return assigned, old_free


def remote_controller_id(kind, row):
    identity = row.get('remote_id') or row.get('sync_id')
    if isinstance(identity, str) and re.fullmatch(r'[0-9a-f]{32}', identity):
        return identity
    return hashlib.sha256((kind + ':' + '+'.join(sorted(row['buttons']))).encode()).hexdigest()[:32]


def retain_remote_controller_ids(kind, rows):
    """Preserve Remote identities when older editors submit mapping fields only."""
    import remote_access
    try:
        remote_enabled = any(config.get('enabled') for config in remote_access.connections().values())
    except (OSError,ValueError):
        remote_enabled = False
    if not remote_enabled and not any('remote_id' in row for row in rows):
        return rows
    previous = controller_bindings(kind)
    matches, _ = _match_source_rows(previous, rows, kind)
    retained = []
    ids = [row['remote_id'] for row in rows if 'remote_id' in row]
    if any(not isinstance(key,str) or not re.fullmatch(r'[0-9a-f]{32}',key) for key in ids) or len(set(ids))!=len(ids):
        raise ValueError('Invalid or duplicate Remote controller identity')
    used = set(ids)
    for index, row in enumerate(rows):
        if 'remote_id' not in row:
            key = remote_controller_id(kind, previous[matches[index]]) if index in matches else uuid.uuid4().hex
            if key in used:
                key = uuid.uuid4().hex
            used.add(key)
            row = {**row, 'remote_id': key}
        retained.append(row)
    return retained


def _controller_doc_with_bindings(kind, rows):
    path,fallback,_,reader=controller_path(kind)
    doc=json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
    for row in rows:
        action=row['action']
        if action not in doc['actions']:
            command=action_command(action)
            if command is None:raise ValueError('Unknown action: '+action)
            doc['actions'][action]=command
    if kind=='steam':doc['bindings']=rows
    else:doc['profiles'][kind]=rows
    CONTROLLER.validate_basic(doc,kind)
    if reader.is_file():CONTROLLER.validate_with_reader(doc,kind,reader)
    return doc


def _choose_synced_buttons(kind, rows, candidate, intended=None, existing=None):
    """Use identical physical buttons if available, otherwise a safe free chord.

    Existing assigned buttons are preferred to a random fallback whenever an
    edit cannot be translated exactly (for example Steam rear paddles).
    """
    occupied={_chord(b) for b in rows}
    available=set(CONTROLLER.STEAM_BUTTONS if kind=='steam' else CONTROLLER.GENERIC_BUTTONS)
    options=[]
    for proposal in (intended,existing):
        if proposal and len(proposal) in (2,3) and len(proposal)==len(set(proposal)) and set(proposal)<=available:
            if _chord({'buttons':proposal}) not in occupied:
                options.append(list(proposal))
    # Favor useful, comfortable chords before exhaustive fallback choices.
    options.extend([list(c) for c in SYNC_BUTTON_CANDIDATES[kind]])
    remaining=[list(c) for size in (2,3) for c in combinations(sorted(available),size)]
    remaining.sort(key=lambda c:(int(kind=='steam' and 'QAM' in c),
                                 -len(set(c)&set(intended or ())),
                                 abs(len(c)-len(intended or c)),c))
    options.extend(remaining)
    tried=set()
    for option in options:
        key=frozenset(option)
        if key in tried or key in occupied:continue
        tried.add(key)
        proposed=rows+[dict(candidate,buttons=option)]
        try:_controller_doc_with_bindings(kind,proposed)
        except (ValueError,TypeError):continue
        return option
    raise ValueError('No safe, conflict-free button combination available on '+kind+
                     ' for '+str(candidate['action']))


def sync_controller_plan(which, bindings):
    """Synchronize every mapping edit, not only additions and removals.

    Action, name, hold time, cooldown and enabled state are logical properties.
    Physical buttons are translated only when possible and never collide.
    A sync_id tracks mapping identity even if action and chord both change.
    """
    if which not in SYNC_BUTTON_CANDIDATES or not isinstance(bindings,list):
        raise ValueError('Unknown controller or invalid bindings')
    previous=controller_bindings(which)
    # Validate BEFORE planning or touching installed JSON files.
    _controller_doc_with_bindings(which,bindings)
    match,deleted=_match_source_rows(previous,bindings,which)
    new_source=copy.deepcopy(bindings)
    used_ids=set()
    for new_index,row in enumerate(new_source):
        old_index=match.get(new_index)
        if old_index is not None and previous[old_index].get('sync_id'):
            row['sync_id']=previous[old_index]['sync_id']
        else:
            row['sync_id']=row.get('sync_id') or uuid.uuid4().hex
        if row['sync_id'] in used_ids:
            raise ValueError('Duplicate synchronized mapping identity')
        used_ids.add(row['sync_id'])
    # Identify existing target bindings BEFORE modifying any actions.
    changes={}
    added=Counter(new_source[i]['action'] for i in range(len(new_source)) if i not in match)
    removed=Counter(previous[i]['action'] for i in deleted)
    for target in SYNC_BUTTON_CANDIDATES:
        if target==which:continue
        old_target=controller_bindings(target)
        target_rows=copy.deepcopy(old_target)
        paired={}
        consumed=set()
        for old_index,old_binding in enumerate(previous):
            uid=old_binding.get('sync_id')
            target_index=next((j for j,item in enumerate(old_target)
                               if j not in consumed and uid and item.get('sync_id')==uid),None)
            if target_index is None:
                # Work with profiles created before stable IDs: pair by the
                # occurrence of the SAME old action, never by current chord.
                peers=[j for j,b in enumerate(old_target) if b['action']==old_binding['action']
                       and j not in consumed]
                target_index=peers[0] if peers else None
            if target_index is not None:
                consumed.add(target_index)
                paired[old_index]=target_index
        # Rebuild in place so an edited mapping retains its relative order.
        remove_target={paired[i] for i in deleted if i in paired}
        target_rows=[b for i,b in enumerate(target_rows) if i not in remove_target]
        for new_index,source in enumerate(new_source):
            old_index=match.get(new_index)
            prior=previous[old_index] if old_index is not None else None
            old_target_index=paired.get(old_index)
            # target_rows can shift after deletions: locate the exact original
            # item by identity of its original list position.
            prior_dest=old_target[old_target_index] if old_target_index is not None else None
            current_idx=next((i for i,row in enumerate(target_rows)
                              if row is not None and prior_dest is not None and
                              row == prior_dest),None)
            if current_idx is None and prior_dest is not None:
                # A previously edited entry may differ by value. The unique
                # stable identity is the strongest fallback.
                current_idx=next((i for i,row in enumerate(target_rows)
                                  if row.get('sync_id') and row.get('sync_id')==prior_dest.get('sync_id')),None)
            new_dest=copy.deepcopy(prior_dest) if current_idx is not None else {}
            new_dest.update({k:copy.deepcopy(source[k]) for k in
                             ('sync_id','name','action','hold_ms','cooldown_ms','enabled') if k in source})
            if current_idx is not None:
                target_rows.pop(current_idx)
            edited_buttons = prior is None or _chord(prior) != _chord(source)
            intended=_translate_chord(source['buttons'],which,target) if edited_buttons else None
            existing=prior_dest['buttons'] if prior_dest is not None else None
            if current_idx is not None and not edited_buttons:
                # Keep device-specific input if buttons have not changed.
                new_dest['buttons']=list(existing)
                _controller_doc_with_bindings(target,target_rows+[new_dest])
            else:
                new_dest['buttons']=_choose_synced_buttons(target,target_rows,new_dest,intended,existing)
            if current_idx is None:target_rows.append(new_dest)
            else:target_rows.insert(min(current_idx,len(target_rows)),new_dest)
        _controller_doc_with_bindings(target,target_rows)
        if target_rows!=old_target:changes[target]=target_rows
    return {'changes':changes,'source':new_source,'added':dict(added),'removed':dict(removed)}


def refresh_changed_controller_readers(kinds, strict=True):
    """Refresh each running reader once after an entire mapping transaction.

    Steam has its own service; Xbox/DualSense/DualShock4 share Gamepad.
    Do not wake intentionally stopped services or repeatedly restart them.
    """
    services=[]
    for kind in kinds:
        unit=bcm_paths.STEAM_UNIT if kind=='steam' else bcm_paths.GAMEPAD_UNIT
        if unit not in services:services.append(unit)
    for unit in services:
        # Always use fresh status; a recent cache entry could obscure a crash.
        if _fresh_status(unit, user=True)!='active':continue
        result=script_check(['systemctl','--user','restart',unit],15)
        if result['code'] and strict:
            raise ValueError('Reader restart failed for '+unit+': '+result['output'])


def save_controller_synchronized(which,bindings):
    """Apply synchronized changes with rollback of installed configuration.

    Writes to both generic controller profiles share one JSON file. All
    changed files are snapshotted before any write and restored on failure.
    """
    with controller_config_lock():
        plan=sync_controller_plan(which,bindings)
        edits=[(which,plan['source']),*plan['changes'].items()]
        snapshots={}
        for kind,_ in edits:
            path=controller_path(kind)[0]
            if path not in snapshots:
                snapshots[path]=path.read_bytes() if path.exists() else None
        try:
            for kind,rows in edits:
                save_controller(kind,rows,sync=False,restart_reader=False)
            refresh_changed_controller_readers([kind for kind,_ in edits])
        except Exception:
            for path,old in snapshots.items():
                if old is None:path.unlink(missing_ok=True)
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    release_manager._atomic_bytes(path,old,0o600)
            refresh_changed_controller_readers([kind for kind,_ in edits],strict=False)
            raise
        count=len(plan['changes'])
        return {'message':f'Bindings saved; synchronized {count} other controller profiles.',
                'added':plan['added'],'removed':plan['removed'],
                'updated':list(plan['changes'])}


def restore_default_controllers(confirmed=False):
    """Restore bundled button mappings only; preserve custom actions and all other settings.

    The existing multi-controller import validates every profile and rolls back
    a partial write or failed reader restart. No mapped action is executed.
    """
    if confirmed is not True:
        raise ValueError('Confirm restoration of default controller mappings')
    steam_doc=json.loads((BASE/'BCM-Controller-Shortcuts/src/steam.json').read_text(encoding='utf-8'))
    generic_doc=json.loads((BASE/'BCM-Controller-Shortcuts/src/generic.json').read_text(encoding='utf-8'))
    defaults={'steam':copy.deepcopy(steam_doc['bindings'])}
    defaults.update({kind:copy.deepcopy(generic_doc['profiles'][kind])
                     for kind in ('dualsense','dualshock4','xbox')})
    try:
        import_portable_profile('controllers',{
            'format':PROFILE_FORMAT,'schema':PROFILE_SCHEMA,
            'section':'controllers','data':defaults})
    except ValueError as exc:
        if 'alias' in str(exc).lower():
            raise ValueError('A default action is missing its alias. Restore default aliases first. '+str(exc)) from exc
        raise
    return {'message':'Default controller mappings restored for all four controller profiles. Personal custom actions and other settings are unchanged.'}


def restore_default_keyboard(confirmed=False):
    """Restore only the built-in keyboard shortcuts; keep aliases and services."""
    if confirmed is not True:
        raise ValueError('Confirm restoration of default keyboard shortcuts')
    try:
        result=save_hotkeys(copy.deepcopy(HOTKEY_DEFAULT))
    except ValueError as exc:
        if 'alias' in str(exc).lower():
            raise ValueError('A default action is missing its alias. Restore default aliases first. '+str(exc)) from exc
        raise
    return {'message':'Default keyboard shortcuts restored. Other settings are unchanged.',
            'conflicts':result.get('conflicts',[])}


def restore_default_aliases(confirmed=False):
    """Restore registry defaults, with the same orphan-protection as alias editing."""
    if confirmed is not True:
        raise ValueError('Confirm restoration of default action aliases')
    try:
        result=save_alias_settings({'version':1,'overrides':{},'extra':{}})
    except ValueError as exc:
        if 'Cannot remove the last alias' in str(exc):
            raise ValueError('An active shortcut uses a non-default alias. Reassign or restore that shortcut before restoring default aliases. '+str(exc)) from exc
        raise
    return {'message':'Default action aliases restored. Other settings are unchanged.',
            **{k:v for k,v in result.items() if k in ('aliases','targets','preferences')}}

def get_hotkeys():
    f=CONF/'hotkeys.json'
    obj=json.loads(f.read_text(encoding='utf8')) if f.is_file() else copy.deepcopy(HOTKEY_DEFAULT)
    # Normalize two-binding keyboard configuration objects if present.
    if isinstance(obj,dict) and 'bindings' not in obj:
        obj={'version':2,'bindings':[
            {'id':a,**obj[a], 'action':'target:builtin:AudioCycle' if a=='audio' else 'session-plasma','enabled':True}
            for a in ('audio','plasma')
        ]}
    if not isinstance(obj,dict) or not isinstance(obj.get('bindings'),list):
        raise ValueError('Invalid keyboard configuration')
    for binding in obj['bindings']:
        if not isinstance(binding,dict):raise ValueError('Invalid keyboard binding')
        if binding.get('action')=='audio-cycle':binding['action']='audio:cycle-output'
        binding['action']=normalize_alias_action(binding.get('action'))
        binding.setdefault('name',binding.get('id','Shortcut'))
    validate_hotkeys(obj)
    return obj


def validate_hotkeys(h, *, aliases=None, custom_actions=None, screen_profiles=None):
    if not isinstance(h,dict) or not isinstance(h.get('bindings'),list):
        raise ValueError('Invalid keyboard configuration')
    binds=h['bindings']
    if len(binds)>64:raise ValueError('Maximum 64 keyboard shortcuts')
    seen=set()
    allowed={'session-plasma','session-game','steam:refresh-ui','steam:restart-steam',
             'steam:restart-gamescope','steam:force-quit-game','steam:screen-lock'}
    allowed.update(OPTIONAL_ACTIONS)
    allowed.update(load_custom_actions()['actions'] if custom_actions is None else custom_actions)
    aliases=aliased_target_ids() if aliases is None else aliases
    if any(isinstance(b,dict) and str(b.get('action','')).startswith('screen:') for b in binds):
        profiles = get_screens()['doc']['profiles'] if screen_profiles is None else screen_profiles
        allowed.update('screen:'+p for p in profiles)
    for binding in binds:
        if not isinstance(binding,dict):raise ValueError('Invalid keyboard binding')
        if str(binding.get('action','')).startswith('target:'):
            ALIASES.target_descriptor(binding['action'][7:])
            if binding['action'] not in aliases:
                raise ValueError('This action has no alias. Assign an alias before using it as a keyboard shortcut.')
            allowed.add(binding['action'])
        label=binding.get('name',binding.get('id',''))
        if (not isinstance(label,str) or len(label)>70 or
                any(ord(c)<32 or ord(c)==127 for c in label)):
            raise ValueError('Invalid keyboard shortcut name')
        key=str(binding.get('key','')).upper()
        mods=binding.get('modifiers')
        if key not in CONFIG_KEYS or not isinstance(mods,list) or len(mods)<2 or len(mods)>3 or len(set(mods))!=len(mods) or set(mods)-CONFIG_MODS:
            raise ValueError('Select one letter or F1–F12 and at least two different modifiers')
        if binding.get('action') not in allowed:raise ValueError('Unsupported shortcut action')
        if not isinstance(binding.get('enabled',True),bool):raise ValueError('Invalid enabled flag')
        if not re.fullmatch(r'[a-z][a-z0-9-]{0,40}',str(binding.get('id',''))):raise ValueError('Invalid shortcut ID')
        combo=(key,frozenset(mods))
        if combo in seen:raise ValueError('Duplicate key combination')
        seen.add(combo)


@controller_config_lock()
def save_hotkeys(h):
    validate_hotkeys(h)
    aliases=aliased_target_ids()
    if any(b.get('action') not in aliases for b in h['bindings']):
        raise ValueError('Keyboard shortcuts require an action with an assigned alias')
    backup=backup_atomic(CONF/'hotkeys.json',h)
    ready=(Path('/usr/local/libexec/bazzite-companion-manager/keyboard_hotkeys.py').exists() and
           'CONFIGURABLE_HOTKEYS' in Path('/usr/local/libexec/bazzite-companion-manager/keyboard_hotkeys.py').read_text(errors='replace'))
    return {'message':('Shortcuts saved; the running listener reloads the configuration automatically.' if ready
                       else 'Shortcuts saved. Install or update the core Toolkit to activate them.'),
            'backup':backup,'listenerReady':ready,'conflicts':keyboard_conflicts(h)}


def keyboard_conflicts(h):
    f=HOME/'.config/kglobalshortcutsrc'
    if not f.is_file():return []
    raw=f.read_text(encoding='utf-8',errors='replace')
    result=[]
    for b in h['bindings']:
        if not b.get('enabled',True):continue
        mods='+'.join(x.title() for x in ('CTRL','ALT','SHIFT') if x in b['modifiers'])
        candidate=mods+'+'+b['key']
        for line in raw.splitlines():
            if candidate.casefold() in line.casefold() and not line.startswith('#'):
                result.append({'action':b['action'],'combination':candidate,'line':line[:170]})
                break
    return result


def selected_installer(which):
    return {'core':BASE/'BCM-Toolkit/install.sh',
            'universal':BASE/'BCM-Controller-Shortcuts/install.sh'}[which]


def module_for_action(action):
    # Resolve installed module requirements through the shared action registry.
    if not isinstance(action,str):return None
    if action.startswith('target:'):
        desc=ALIASES.target_descriptor(action[7:])
        if desc[0]=='builtin':return ALIASES.MODULE.get(desc[1])
        if desc[0] in ('profile','profile-preview','profile-show','hdr'):return 'displays'
        return None  # Imported user scripts define their own external requirements.
    if action in OPTIONAL_ACTIONS:return 'audio'
    if action.startswith('screen:'):return 'displays'
    if action.startswith('steam:'):return 'steam'
    if action.startswith('session-') or action=='desktop-mode':return 'session'
    if action in ('copy','paste'):return 'clipboard'
    if action in ('poweroff','reboot','suspend'):return 'power'
    if action in ('force-quit-game','refresh-steam-ui','restart-steam','restart-gamescope'):return 'steam'
    return None


def installation_inventory():
    current = installed_components()
    current[CONTROLLER_RUNTIME] = installed_universal()
    return repair_inventory(BIN, current) if installed_core() else current


def plan_install(components,choice):
    if choice not in ('none','universal'):
        raise ValueError('Invalid controller selection')
    if not isinstance(components,list) or not all(isinstance(x,str) for x in components):
        raise ValueError('Component selections must be a list')
    known=set(COMPONENTS)|set(PACKAGE_CHOICES)
    if len(components)!=len(set(components)) or not set(components)<=known:
        raise ValueError('Unknown or repeated component')
    selected=set()
    for component in components:
        selected.update(PACKAGE_CHOICES.get(component,(component,)))
    if choice!='none':
        selected.add(CONTROLLER_RUNTIME)
    current = installation_inventory()
    steps = installation_changes(selected, current, component_health(current, cache={}))
    return steps, 'universal' if CONTROLLER_RUNTIME in steps else 'none'


def unchanged_install():
    return {'components': [], 'controller': 'none',
            'output': 'No installation or repair needed. Check Diagnostics for pending restarts or setup.',
            'message': 'No installation or repair needed.'}


_COMPONENT_JOBS = {}
_COMPONENT_JOB_LOCK = threading.Lock()


def _prune_component_jobs(now):
    for token, job in list(_COMPONENT_JOBS.items()):
        if 'result' in job:
            if now-job['finished']>120:
                del _COMPONENT_JOBS[token]
            continue
        if (now-job['created']>3600 and job['process'].poll() is not None
                and (job['path'].exists() or not _terminal_child_alive(job['path']))):
            del _COMPONENT_JOBS[token]
            shutil.rmtree(job['path'].parent,ignore_errors=True)


def _terminal_child_alive(path):
    try:
        pid,start = path.with_name('started').read_text(encoding='ascii').split()
        if not pid.isdecimal() or not start.isdecimal():
            return False
        fields=(Path('/proc')/pid/'stat').read_text().rsplit(')',1)[1].split()
        return fields[0]!='Z' and fields[19]==start
    except (OSError,ValueError,IndexError):
        return False


def _maintenance_still_running():
    # A cancelled terminal must not interrupt another already running package
    # transaction or allow a retry to race the installation lock.
    try:
        with release_manager.installation_lock():
            pass
    except ValueError:
        return True
    if not shutil.which('rpm-ostree'):
        return False
    try:
        result=subprocess.run(['rpm-ostree','status','--json'],capture_output=True,timeout=3,check=True)
        return bool(json.loads(result.stdout).get('transaction'))
    except (OSError,ValueError,subprocess.SubprocessError):
        return False


def safe_operation_output(output):
    output = re.sub(r'-----BEGIN [^-]+-----.*?(?:-----END [^-]+-----|$)','[private data removed]',output,flags=re.S)
    output = re.sub(r'https://login\.tailscale\.com/[^\s]+','[Tailscale authorization link]',output)
    return re.sub(r'(?i)((?:token|password|secret|api[_-]?key|#pair)[=:]\s*)[^\s&]+',r'\1[redacted]',output)



def _job_output(path):
    try:
        with path.with_name('output').open('rb') as log:
            log.seek(max(0, os.fstat(log.fileno()).st_size - 24000))
            return safe_operation_output(log.read().decode('utf-8',errors='replace'))
    except OSError:
        return ''


def component_job_status(token, *, peek=False, process_exit=None):
    if not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{32}',token):
        raise ValueError('Invalid installation job token')
    with _COMPONENT_JOB_LOCK:
        _prune_component_jobs(time.monotonic())
        job=_COMPONENT_JOBS.get(token)
        if job is None:
            raise ValueError('Installation job not found or expired')
        if 'result' in job:
            return dict(job['result'])
        path=job['path']
        output=_job_output(path)
        if peek:
            return {'finished':False,'output':output}
        if path.exists():
            try:
                code=int(path.read_text(encoding='ascii').strip())
            except (OSError,ValueError):
                raise ValueError('Invalid job completion status')
        else:
            exit_code=job['process'].poll() if process_exit is None else process_exit
            if _terminal_child_alive(path) or (exit_code is None and not path.with_name('started').exists()):
                return {'finished':False,'output':output}
            if not path.with_name('started').exists():
                # Allow a detached Konsole to start the actual child. This is
                # only a launch handshake, never an authentication timeout.
                closed=job.setdefault('launcherExited',time.monotonic())
                if time.monotonic()-closed<2:
                    return {'finished':False,'output':output}
            code=exit_code if exit_code not in (None,0) else 129
        abandoned=not path.exists()
        cancelled=code in (129,130,143,-1,-2,-15) or bool(code and re.search(
            r'(?im)^(?:sudo: (?:a password is required|no password was provided|authentication failure)|.*authentication (?:was )?cancell?ed)',output))
        if (cancelled or abandoned) and _maintenance_still_running():
            return {'finished':False,'cancelling':True,'output':output+'\nWaiting for the running package operation to finish safely.'}
        result={'finished':True,'success':code==0,'cancelled':cancelled,'exitCode':code,'output':output}
        job.update(result=result,finished=time.monotonic())
        shutil.rmtree(path.parent,ignore_errors=True)
    with _SERVICE_CACHE_LOCK:
        _SERVICE_CACHE.clear()
    return result


def terminal(script, title, *, track_completion=False, on_completion=None):
    konsole=shutil.which('konsole')
    if not konsole:raise ValueError('Konsole is required to display authentication prompts. Open KDE Plasma.')
    tracked=track_completion or on_completion is not None
    token=None
    jobdir=None
    options=['--hold']
    command=['bash',str(script)]
    if tracked:
        with _COMPONENT_JOB_LOCK:
            _prune_component_jobs(time.monotonic())
            if sum('result' not in job for job in _COMPONENT_JOBS.values())>=48:
                raise ValueError('Too many active terminal operations. Finish an operation before retrying.')
        token=secrets.token_hex(16)
        jobdir=Path(tempfile.mkdtemp(prefix='bcm-component-job-'))
        jobdir.chmod(0o700)
        status_path=jobdir/'exit-status'
        options=['--separate']
        # The real shell publishes its process identity independently of
        # Konsole's launcher, then its exit status after the output drains.
        body = r"""
trap 'code=$?; printf "%s\n" "$code" > "$2/.exit-status" && mv -- "$2/.exit-status" "$2/exit-status"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
owner=$BASHPID
printf "%s %s\n" "$owner" "$(awk '{print $22}' "/proc/$owner/stat")" > "$2/.started"
mv -- "$2/.started" "$2/started"
PYTHONUNBUFFERED=1 bash "$1" 2>&1 | tee >(sed -u -E 's#https://login\.tailscale\.com/[^[:space:]]+#[Tailscale authorization link]#g' > "$2/output")
code=${PIPESTATUS[0]}
wait
exit "$code"
"""
        command=['bash','-c',body,'bash',str(script),str(jobdir)]
    try:
        process=subprocess.Popen([konsole,*options,'-p','tabtitle='+title,'-e',*command],
                                 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                 start_new_session=True)
    except Exception:
        if jobdir:shutil.rmtree(jobdir,ignore_errors=True)
        raise
    if token:
        with _COMPONENT_JOB_LOCK:
            _COMPONENT_JOBS[token]={'path':status_path,'created':time.monotonic(),'process':process}
    if on_completion is not None:
        def finish():
            while True:
                try:
                    result=component_job_status(token)
                except ValueError as exc:
                    result={'finished':True,'success':False,'exitCode':1,'output':str(exc)}
                if result['finished']:
                    on_completion(result)
                    return
                time.sleep(.25)
        threading.Thread(target=finish,daemon=True).start()
    message = ('Konsole opened for any prompts. The result will appear in Install & Updates.'
               if token else 'Konsole opened. Follow the prompts and review the result there.')
    return {'message':message,**({'jobToken':token} if token else {})}


def install_preview(components,choice):
    steps,controller=plan_install(components,choice)
    return preview_steps(steps, controller)


def preview_steps(steps, controller):
    if not steps:
        return unchanged_install()
    report=[]
    args=[sys.executable,str(CORE_INSTALLER),'--components',','.join(steps),'--resolved','--dry-run']
    out=script_check(args,22)
    if out['code']:
        raise ValueError('Installation preview failed: '+out['output'])
    core_output=out['output']
    report.append('=== SELECTED MODULES AND REQUIRED DEPENDENCIES ===\n'+core_output)
    if controller!='none':
        p=selected_installer(controller)
        test=script_check(['bash',str(p),'--dry-run'],18)
        if test['code']:
            raise ValueError('Controller package test failed: '+test['output'])
        report.append('=== '+controller.upper()+' CONTROLLER READER ===\n'+test['output'])
    if 'decky' in steps:
        test=script_check([sys.executable,str(DECKY_INSTALLER),'--dry-run'],18)
        if test['code']:
            raise ValueError('Decky plugin preflight failed: '+test['output'])
        report.append('=== DECKY PLUGIN ===\n'+test['output'])
    report.append('System Features are included. Unselected optional components and saved settings are kept.')
    packages=[]
    for line in core_output.splitlines():
        # The dry-run is already the authoritative dependency plan.
        if line.startswith(('Missing system packages:', 'System packages scheduled for removal and to be restored:')):
            packages.extend(name.strip() for name in line.split(':',1)[1].split(',') if name.strip()!='(none)')
    services=[]
    for key,label in (('bcm-remote','Remote backend'),('controller-runtime','Controller input'),
                      ('keyboard','Keyboard shortcuts'),('ssh','SSH commands'),
                      ('remote-streaming','Sunshine on demand'),('decky','Decky plugin integration')):
        if key in steps:
            services.append(label)
    return {'components':steps,'controller':controller,'dependencies':sorted(set(packages)),
            'services':services,'output':'\n\n'.join(report)}


def install_start(components,choice,confirm,preferred=None):
    if confirm is not True:raise ValueError('Confirm installation before continuing')
    steps,controller=plan_install(components,choice)
    if not steps:
        return unchanged_install()
    if preferred is not None and preferred not in CONTROLLER_KINDS:
        raise ValueError('Choose a supported preferred controller')
    # Preference is configured under Controller shortcuts, not Install.
    # Respect the saved value (Steam for a fresh installation) if the caller
    # does not supply one. This never modifies existing mapping assignments.
    if controller!='none' and preferred is None:
        preferred = preferred_controller()
    runner=Path(__file__).with_name('install_selected.py')
    command=[sys.executable,str(runner),'--components',','.join(steps)]
    if preferred is not None and controller!='none':
        command.extend(['--preferred-controller',preferred])
    return terminal_action(command,'Install selected Bazzite components',track_completion=True)


def install_all(confirmed=False):
    import decky_installer
    import remote_streaming
    current = installation_inventory()
    health = component_health(current, cache={})
    changes = set(installation_changes(COMPONENTS, current, health))
    components=[]
    loader = decky_installer.installed_loader()
    for choice,modules in PACKAGE_CHOICES.items():
        if choice=='decky' and not loader:
            continue
        if changes.intersection(modules):
            components.append(choice)
    skipped = []
    if not loader and not current.get('decky'):
        skipped.append('Decky Plugin requires an existing Decky Loader installation.')
    if 'bcm-remote' in components:
        try:
            remote_streaming.preflight()
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            components.remove('bcm-remote')
            skipped.append('Remote could not be installed: '+str(error))
    controller = 'none'
    if not components:
        return {'components':[],'controller':controller,'output':'\n'.join([
            'All compatible components are installed.',*skipped])}
    if confirmed:
        return install_start(components,controller,True)
    plan = install_preview(components,controller)
    plan['output'] += '\n'+'\n'.join(skipped)
    return plan

def install_kde_launcher():
    source=os.environ.get('BCM_SOURCE_PYZ','')
    if not source or not Path(source).is_file():
        raise ValueError('Cannot locate the running application. Open the extracted Manager application in KDE and try again.')
    meta=release_manager.inspect_pyz(source)
    if meta['version']!=APP_VERSION:
        raise ValueError('The running package version does not match the Manager interface')
    with release_manager.installation_lock():
        current = installation_inventory()
        if not all(current.get(module) for module in SYSTEM_FEATURES):
            raise ValueError('Install required System Features before adding the KDE launcher.')
        return release_manager.install_launcher(source)


UPDATE_LOG_LIFETIME = 300


def manager_update_status(http):
    with http.update_lock:
        if http.update_job_token:
            try:
                progress = component_job_status(http.update_job_token, peek=True)
            except ValueError:
                progress = {}
            return {'running': True, 'operation': http.update_job_token, 'output': progress.get('output', '')}
        report = http.update_report
        if report and report['expires'] > time.time():
            return {**report, 'restarting':http.restart_after_shutdown}
        http.update_report = None
        return {}


def finish_manager_update(http, status):
    with http.update_lock:
        operation = http.update_job_token
        http.update_job_token = None
        http.update_report = {**status, 'operation':operation, 'expires': time.time() + UPDATE_LOG_LIFETIME}
        restart = status['success'] and release_manager.APP_FILE.is_file() and not http.stop_requested
        if restart:
            http.restart_after_shutdown = True
            http.stop_requested = True
    if restart:
        http.shutdown()


def launch_manager_update(http, package, plan):
    if http.update_job_token:
        raise ValueError('A Manager update is already running')
    jobdir = Path(tempfile.mkdtemp(prefix='bcm-update-job-'))
    jobdir.chmod(0o700)
    try:
        staged = jobdir / ('release.pyz' if plan['kind'] == 'pyz' else 'release.zip')
        shutil.copyfile(package, staged)
        for script in ('update_install.py','release_manager.py','bcm_paths.py','components.py','install_selected.py','decky_installer.py'):
            shutil.copy2(Path(__file__).parent / script, jobdir / script)
        launcher = jobdir / 'run-update.sh'
        command = shlex.join([sys.executable,str(jobdir / 'update_install.py'),
                             '--apply',str(staged),'--mode',plan['scope']])
        launcher.write_text('#!/usr/bin/env bash\nset -euo pipefail\n'
            + 'trap ' + shlex.quote('rm -rf -- ' + shlex.quote(str(jobdir))) + ' EXIT\n'
            + command + '\n', encoding='utf-8')
        launcher.chmod(0o700)
        result = terminal(launcher, 'Manager — update',
                          on_completion=lambda status: finish_manager_update(http,status))
    except Exception:
        shutil.rmtree(jobdir,ignore_errors=True)
        raise
    http.update_report = None
    http.update_job_token = result['jobToken']
    return {**result, 'plan': plan}


def start_self_update(http,confirmed):
    """One-click full update directly from the currently running Manager PYZ."""
    if confirmed is not True:
        raise ValueError('Confirm the Manager update')
    source=os.environ.get('BCM_SOURCE_PYZ','')
    if not source or not Path(source).is_file():
        raise ValueError('Cannot locate the running Manager package (.pyz). Use Choose Release ZIP / PYZ instead.')
    package=Path(source).resolve()
    plan=update_install.preview(package,'manager')
    with http.update_lock:
        return launch_manager_update(http, package, plan)


def start_release_update(http,token,confirmed):
    if confirmed is not True:raise ValueError('Confirm the release update')
    with http.update_lock:
        record=http.pending_update
        if not record or token!=record['token'] or time.monotonic()-record['created']>900:
            raise ValueError('The selected release has expired. Choose the package again.')
        package=Path(record['path'])
        # Verify the staged package immediately before use; do not use paths
        # received from the browser as executable commands.
        plan=update_install.preview(package,record['scope'])
        result=launch_manager_update(http,package,plan)
        http.pending_update=None
        package.unlink(missing_ok=True)
        return result


def restart_all_managed_services():
    """Visible, privileged maintenance for our own services only.

    It never restarts SSH, Steam, display-manager, or unrelated host units.
    """
    helper=SERVICE_MAINTENANCE
    if not helper.is_file():raise ValueError('Service maintenance helper missing')
    return terminal_action([sys.executable,str(helper),'--restart-managed'],
                           'Restart Bazzite Companion services',track_completion=True)


def selective_remove_preview(components,choice):
    if choice not in ('none','universal'):
        raise ValueError('Invalid controller selection')
    if not isinstance(components,list) or not all(isinstance(item,str) for item in components):
        raise ValueError('Choose valid installed components to uninstall')
    known=set(COMPONENTS)|set(PACKAGE_CHOICES)
    if len(components)!=len(set(components)) or not set(components)<=known:
        raise ValueError('Invalid component selection')
    selected=set()
    current=installed_components()
    for item in components:
        if item in PACKAGE_CHOICES:
            for module in PACKAGE_CHOICES[item]:
                if module == CONTROLLER_RUNTIME:
                    if installed_universal(): selected.add('controllers')
                elif current.get(module): selected.add(module)
        elif item == CONTROLLER_RUNTIME:
            if installed_universal(): selected.add('controllers')
        elif current.get(item): selected.add(item)
    if choice=='universal' and installed_universal(): selected.add('controllers')
    if 'system-features' in components or selected.intersection(SYSTEM_FEATURES):
        raise ValueError('System Features are required. Disable individual features in Settings or uninstall the Manager.')
    ids=sorted(selected)
    if not ids:raise ValueError('Select at least one installed package')
    result=script_check([sys.executable,str(SELECTIVE_UNINSTALLER),'--preview',
                         '--components',','.join(ids)],20)
    if result['code']:raise ValueError(result['output'] or 'Removal preview failed')
    return {'output':result['output'], 'components':ids, 'selection':sorted(components), 'choice':choice}


def stage_cleanup_modules(directory):
    """Stage every sibling Manager module for cleanup helpers.

    Cleanup now runs from temporary directories under isolated Python (-I),
    where the script directory is not on sys.path. Copying the complete top-
    level module set keeps controller_bt_audio.py and every transitive import
    available from PYZ payloads, installed backends and temporary staging.
    """
    source = Path(__file__).parent
    names = sorted(path.name for path in source.glob('*.py')
                   if path.is_file() and not path.is_symlink())
    if 'controller_bt_audio.py' not in names:
        raise ValueError('Missing Bluetooth controller audio cleanup module.')
    for name in names:
        shutil.copy2(source/name,directory/name)
    for name in ('release.json', 'button_glyphs.json'):
        resource = source/name
        if resource.is_file() and not resource.is_symlink():
            shutil.copy2(resource,directory/name)


def selective_remove_start(components,choice,confirmed):
    if confirmed is not True:raise ValueError('Confirm selective removal before continuing')
    plan=selective_remove_preview(components,choice)
    tmp=Path(tempfile.mkdtemp(prefix='bcm-remove-selected-'))
    tmp.chmod(0o700)
    helper=tmp/'selective_uninstall.py'
    shutil.copy2(SELECTIVE_UNINSTALLER,helper)
    helper.chmod(0o700)
    launcher=tmp/'run-selected-remove.sh'
    stage_cleanup_modules(tmp)
    cleanup='rm -rf -- '+shlex.quote(str(tmp))
    command=shlex.join([sys.executable,str(helper),'--apply',
                         '--components',','.join(plan['components'])])
    launcher.write_text('#!/usr/bin/env bash\nset -euo pipefail\ntrap '+shlex.quote(cleanup)+' EXIT\n'+command+'\n',encoding='utf-8')
    launcher.chmod(0o700)
    return {**terminal(launcher,'Uninstall selected Bazzite components',track_completion=True),
            'components':plan['components']}


def reset_preview(mode,remove_dependencies=False):
    if mode not in ('reset','uninstall','complete') or (remove_dependencies and mode!='complete'):
        raise ValueError('Choose a valid cleanup mode')
    helper=Path(__file__).parent/'reset_tool.py'
    result=script_check([sys.executable,str(helper),'--preview','--mode',mode,
                         *(['--remove-dependencies'] if remove_dependencies else [])],25)
    if result['code']:raise ValueError(result['output'] or 'Cleanup preview failed')
    return {'output':result['output'],'mode':mode}


def reset_start(mode,confirmed,remove_dependencies=False):
    if confirmed is not True or mode not in ('reset','uninstall','complete') or (remove_dependencies and mode!='complete'):
        raise ValueError('Explicit confirmation and valid cleanup mode required')
    # The helper is copied outside the installation directories: it must keep
    # running even when a complete uninstall deletes the permanent KDE app.
    helper=Path(__file__).parent/'reset_tool.py'
    tmp=Path(tempfile.mkdtemp(prefix='bcm-reset-'))
    tmp.chmod(0o700)
    script=tmp/'reset_tool.py'
    shutil.copy2(helper,script)
    script.chmod(0o700)
    launcher=tmp/'run-reset.sh'
    stage_cleanup_modules(tmp)
    cleanup='rm -rf -- '+shlex.quote(str(tmp))
    operation={'uninstall':'--uninstall','complete':'--complete-cleanup','reset':'--reset'}[mode]
    launcher.write_text('#!/usr/bin/env bash\nset -euo pipefail\n' +
                        'trap '+shlex.quote(cleanup)+' EXIT\n' +
                        shlex.join([sys.executable,str(script),operation,'--confirmed',
                                    *(['--remove-dependencies'] if remove_dependencies else [])])+'\n',encoding='utf8')
    launcher.chmod(0o700)
    return terminal(launcher, {'uninstall':'Uninstall Manager','complete':'Complete Cleanup','reset':'Reset Components'}[mode],track_completion=True)


def reset_retry_start(confirmed):
    if confirmed is not True:
        raise ValueError('Confirm retrying the incomplete cleanup operation.')
    import reset_tool
    try:
        recovery = reset_tool.read_recovery(HOME)
    except (OSError, ValueError) as error:
        raise ValueError(str(error))
    if not recovery:
        raise ValueError('No incomplete cleanup operation is available to retry.')
    return reset_start(recovery['mode'], True, recovery['removeDependencies'])


def system_reboot(confirmed):
    """Restart the PC through the existing safe power action after confirmation."""
    if confirmed is not True:
        raise ValueError('Confirm restarting this PC before continuing.')
    power = BIN/'power-ssh'
    if power.is_file() and not power.is_symlink() and os.access(power, os.X_OK) and component_enabled('power'):
        args = [str(power), 'reboot']
    else:
        args = [shutil.which('systemctl') or '/usr/bin/systemctl',
                '--no-ask-password', '--no-block', 'reboot']
    try:
        confined = re.search(r'^NoNewPrivs:\s*1\s*$',
                             Path('/proc/self/status').read_text(), re.M) is not None
    except OSError:
        confined = False
    if confined:
        outcome = script_check(args, 6)
        if outcome['code']:
            raise ValueError('Restart request failed ('+str(outcome['code'])+'): '
                             + outcome['output'][-1500:])
    else:
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    return {'message': 'Restart requested.', 'output': 'The system is restarting now.'}


def wake_inventory(*, rescan=False):
    inventory = wake_on_controller.inventory(wake_on_controller.Host(), HOME, rescan=rescan)
    path = wake_on_controller.switch_on_wake_path(HOME)
    status_path = wake_on_controller.switch_diagnostic(HOME)
    last = ''
    if status_path.is_file() and not status_path.is_symlink():
        try:
            with status_path.open(encoding='utf-8',errors='replace') as status_file:
                last = status_file.read(450).strip()
        except OSError:
            pass
    inventory['sessionSwitch'] = {'enabled':path.is_file(), 'available':wake_switch_available(),
                                  'canTest':wake_reader_available(),
                                  'last':last}
    return inventory


SLEEP_TIMER_DELAYS = (15, 30, 60, 90, 120)
SLEEP_TIMER_UNIT = 'bcm-sleep-timer.service'
SLEEP_TIMER_WORKER = (
    'import subprocess, sys, time\n'
    'time.sleep(int(sys.argv[1]))\n'
    'subprocess.run(sys.argv[2:], check=False)\n'
)


def _sleep_timer_path():
    return CONF/'sleep-timer.json'


def _sleep_timer_unit_active():
    result = script_check(['systemctl','--user','is-active',SLEEP_TIMER_UNIT],4)
    return result['code'] == 0 and result['output'].strip() == 'active'


def _power_suspend_command():
    action = ALIASES.BUILTIN.get('PowerSuspend')
    if not action or action[0] != 'power-ssh' or action[1] != 'suspend':
        raise ValueError('The suspend action is unavailable.')
    return [str(BIN/action[0]), *action[1:]]


def sleep_timer_status():
    path = _sleep_timer_path()
    inactive = {'active':False, 'deadline':None, 'minutes':None}
    if path.is_symlink():
        try:path.unlink(missing_ok=True)
        except OSError:pass
        return inactive
    if not path.is_file():
        return inactive
    deadline = minutes = None
    active = False
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data,dict):
            deadline = data.get('deadline')
            minutes = data.get('minutes')
            active = (isinstance(deadline,(int,float)) and not isinstance(deadline,bool)
                      and time.time() < deadline < 10**12
                      and isinstance(minutes,int) and not isinstance(minutes,bool)
                      and minutes in SLEEP_TIMER_DELAYS)
    except (OSError, ValueError, TypeError):
        active = False
    if active and _sleep_timer_unit_active():
        return {'active':True, 'deadline':deadline, 'minutes':minutes}
    try:path.unlink(missing_ok=True)
    except OSError:pass
    return inactive


def start_sleep_timer(minutes):
    if isinstance(minutes,bool) or not isinstance(minutes,int) or minutes not in SLEEP_TIMER_DELAYS:
        raise ValueError('Choose 15, 30, 60, 90 or 120 minutes.')
    require_component_enabled('power')
    suspend = _power_suspend_command()
    if not Path(suspend[0]).is_file() or not os.access(suspend[0], os.X_OK):
        raise ValueError('Install the power module first.')
    script_check(['systemctl','--user','stop',SLEEP_TIMER_UNIT],4)
    path = _sleep_timer_path()
    path.unlink(missing_ok=True)
    delay = minutes * 60
    result = script_check([
        'systemd-run','--user','--unit=bcm-sleep-timer','--collect',
        '-p',f'RuntimeMaxSec={delay + 120}s','--',
        sys.executable,'-c',SLEEP_TIMER_WORKER,str(delay),*suspend,
    ],8)
    if result['code']:
        raise ValueError('The sleep timer could not start. '+result['output'][-500:])
    deadline = time.time() + delay
    backup_atomic(path, {'deadline':deadline, 'minutes':minutes})
    return sleep_timer_status()


def cancel_sleep_timer():
    result = script_check(['systemctl','--user','stop',SLEEP_TIMER_UNIT],4)
    if result['code'] and _sleep_timer_unit_active():
        raise ValueError('The sleep timer could not be stopped.')
    try:_sleep_timer_path().unlink(missing_ok=True)
    except OSError:pass
    return {'active':False, 'deadline':None, 'minutes':None}


def wake_reader_available():
    from importlib.util import find_spec
    return installed_universal() and find_spec('gi') is not None


def wake_switch_available():
    return ((BIN/'session-switch').is_file() and wake_reader_available()
            and (Path('/sys/power/pm_wakeup_irq').is_file() or Path('/sys/class/wakeup').is_dir())
            and (shutil.which('steamosctl') or shutil.which('steamos-session-select')) is not None)


def set_wake_switch(enabled, confirmed):
    if type(enabled) is not bool or (enabled and confirmed is not True):
        raise ValueError('Confirm switching to Game Mode after a controller wake.')
    if enabled and not wake_switch_available():
        raise ValueError('Install Controller support and Desktop / Game Mode Switch and check kernel support.')
    unit = bcm_paths.GAMEPAD_UNIT
    path = wake_on_controller.switch_on_wake_path(HOME)
    with release_manager.installation_lock():
        before = path.is_file()
        if enabled:
            release_manager._atomic_bytes(path,b'enabled\n',0o600)
        else:
            path.unlink(missing_ok=True)
        if _fresh_status(unit,user=True)=='active':
            result = script_check(['systemctl','--user','restart',unit],8)
            if result['code']:
                if before:
                    release_manager._atomic_bytes(path,b'enabled\n',0o600)
                else:
                    path.unlink(missing_ok=True)
                raise ValueError('Could not reload the controller reader.')
    return {'enabled':enabled}


def wake_device_action(key, action, enabled=None, name=None, confirmed=False):
    row = next((row for row in wake_inventory()['devices'] if row['id'] == key), None)
    if row is None:
        raise ValueError('Choose a detected controller or receiver.')
    if action in ('retry','remove'):
        return wake_device_setup(key,action,confirmed)
    if action == 'rename':
        if not isinstance(name,str):
            raise ValueError('Enter a controller name.')
        name = name.strip()
        if len(name) > 64 or (name and not name.isprintable()):
            raise ValueError('Use up to 64 printable characters for the controller name.')
        with wake_on_controller.edit_wake_monitor(HOME) as state:
            aliases = state.setdefault('aliases',{})
            if name:
                aliases[key] = name
            else:
                aliases.pop(key,None)
        return {'message':'Controller name saved.' if name else 'Original controller name restored.'}
    if action == 'classify':
        if not row['canClassify'] or name not in (*wake_on_controller.DEVICE_CLASSES,'Automatic'):
            raise ValueError('Choose a classification for this device.')
        with wake_on_controller.edit_wake_monitor(HOME) as state:
            saved = state.setdefault('classifications', {})
            if name == 'Automatic':
                saved.pop(key,None)
            else:
                saved[key] = {'classification':name,'device':{
                    'name':row['originalName'],'connection':row['connection'],'names':row['names'],
                    'automatic':row['automaticClassification'],'usbModel':row['usbModel'],
                    'usbReceiver':row.get('usbReceiver')}}
        return {'message':'Device classification saved.'}
    if action == 'session':
        if row['classification'] != wake_on_controller.CONTROLLER or type(enabled) is not bool or not wake_switch_available():
            raise ValueError('Game Mode switching is unavailable for this controller.')
        receiver = row.get('usbReceiver') if row.get('hardwareId') in (None,key) else None
        wake_on_controller.set_game_mode_permission(HOME,key,receiver,enabled,
                                                     hub_receiver=row if row.get('hubWake') else None)
        return {'message':'Game Mode preference saved for this controller.'}
    if action != 'test' or not row['canTest'] or not wake_reader_available():
        raise ValueError('Enable a supported wake path and install controller support to test this device.')
    unit = bcm_paths.GAMEPAD_UNIT
    if _fresh_status(unit,user=True) != 'active':
        raise ValueError('Start the controller reader before verifying wake.')
    test = {'id':key, 'status':'pending', 'started':time.time_ns(),
            'device':{'name':row.get('originalName',row['name']), 'connection':row['connection'],
                      'names':row['names']}}
    with release_manager.installation_lock():
        with wake_on_controller.edit_wake_monitor(HOME) as settings:
            previous = settings.get('test')
            settings['test'] = test
        if script_check(['systemctl','--user','restart',unit],8)['code']:
            with wake_on_controller.edit_wake_monitor(HOME) as settings:
                if settings.get('test') == test:
                    settings['test'] = previous
            raise ValueError('Could not reload the controller reader for the wake test.')
    return {'message':'Wake test ready. Save your work, suspend the PC, and turn on this controller. Refresh Devices after resuming.'}


def controller_audio_action(key, enabled):
    if not isinstance(key, str) or not wake_on_controller.KEY.fullmatch(key) or not key.startswith(('bt-', 'usb-')):
        raise ValueError('Choose a detected controller.')
    if type(enabled) is not bool:
        raise ValueError('Choose whether to enable controller audio output.')
    return wake_on_controller.set_controller_audio(HOME, key, enabled)


def wake_change(key, action, confirmed=False, interval=None):
    if not isinstance(key, str) or not wake_on_controller.KEY.fullmatch(key):
        raise ValueError('Choose a detected controller or receiver.')
    if key.startswith('adapter-') and action in ('interval','default','setup'):
        if action == 'interval':
            wake_on_controller.scan_ticks(interval)
        field = 'setupControllers' if action == 'setup' else 'interval'
        if not any(row['id'] == key and row.get(field) for row in wake_inventory()['adapters']):
            raise ValueError('Enable wake for a Bluetooth controller first.')
        return wake_terminal([sys.executable,str(WAKE_HELPER),'--desktop-scan',key,
                              str(interval) if action == 'interval' else action])
    if action not in ('enable', 'disable', 'restore'):
        raise ValueError('Choose a valid wake operation.')
    adapter = key.startswith('adapter-')
    if not adapter:
        return wake_device_setup(key,action,confirmed)
    if adapter and (action == 'disable' or (action == 'enable' and confirmed is not True)):
        raise ValueError('Confirm enabling wake on the selected shared device, or restore its previous setting.')
    row = next((device for device in wake_inventory()['adapters'] if device['id'] == key),None)
    if not row or not row['canRestore' if action == 'restore' else 'canEnable']:
        raise ValueError('This Bluetooth adapter wake setting is unavailable.')
    return wake_terminal([sys.executable,str(WAKE_HELPER),'--desktop-usb',key,action])


def wake_device_setup(key, action, confirmed):
    try:
        with release_manager.installation_lock():
            return {'message':wake_on_controller.change_device(HOME,key,action,confirmed=confirmed is True)}
    except wake_on_controller.PermissionNeeded:
        return wake_terminal([sys.executable,str(WAKE_HELPER),'--desktop-device',key,action,
                              *(['--confirm-shared'] if confirmed is True else [])])


def wake_terminal(argv):
    result = terminal_action(argv, 'Wake-on-Controller', track_completion=True)
    return {**result, 'message': 'Complete any authorization prompts in Konsole.'}


def wake_install_dependencies():
    if not wake_inventory()['packages']:
        return {'message': 'No additional Wake-on-Controller packages are needed.'}
    return wake_terminal([sys.executable, str(CORE_INSTALLER), '--wake-dependencies'])


def test_controller(which,sec):
    if which not in ('steam','universal'):raise ValueError('Unknown controller test')
    sec=int(sec)
    if not 10<=sec<=120:raise ValueError('Test duration must be 10–120 seconds')
    path=bcm_paths.data_dir(HOME)/'controllers/controller-dry-run.sh'
    if not path.is_file():raise ValueError('Controller reader not installed yet')
    return terminal_action(['bash',str(path),str(sec)],'Controller dry-run test')


def terminal_action(args, title, track_completion=False, on_completion=None):
    """Run verified argv in Konsole; optionally observe its exit status."""
    if track_completion or on_completion is not None:
        # No shell interpolation of user-provided arguments.
        tmp=Path(tempfile.mkdtemp(prefix='bcm-action-launch-'))
        tmp.chmod(0o700)
        runner=tmp/'run.sh'
        runner.write_text('#!/usr/bin/env bash\nset -euo pipefail\n'
                          + 'trap '+shlex.quote('rm -f -- '+shlex.quote(str(runner))+'; rmdir -- '+shlex.quote(str(tmp))+' 2>/dev/null || true')+' EXIT\n'
                          +shlex.join(args)+'\n',encoding='utf-8')
        runner.chmod(0o700)
        # Cleanup the short-lived script after Konsole has finished.
        # Keep it separate from the completion marker used by the UI.
        try:
            return terminal(runner,title,track_completion=True,on_completion=on_completion)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True)
            raise
    konsole=shutil.which('konsole')
    if not konsole:raise ValueError('Konsole is required to run actions in a visible terminal.')
    subprocess.Popen([konsole,'--hold','-p','tabtitle='+title,'-e',*args],
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return {'message':'Action opened in Konsole. Review the result in that window.'}


def diagnose():
    commands = [
        ('Desktop session', [str(BIN/'session-switch'),'status']) if (BIN/'session-switch').is_file() else ('Desktop session', ['bash','-c','echo Toolkit is not installed']),
        ('ydotool socket', ['bash','-c','test -S /run/ydotool/socket && echo SOCKET OK || echo SOCKET MISSING']),
    ]
    keyboard = [unit for unit in KEYBOARD_UNITS if status(unit) not in ('unknown','not-installed')]
    commands.append(('Keyboard shortcuts', ['systemctl','is-active',*(keyboard or [KEYBOARD_UNIT])]))
    if (BIN/'power-ssh').is_file():commands.append(('Power commands authorization',[str(BIN/'power-ssh'),'--check']))
    if (BIN/'controller-shortcuts-config').is_file():commands.append(('Controller configuration validation',[str(BIN/'controller-shortcuts-config'),'--check']))
    # Read-only host dependency scan; never layer packages from Diagnostics.
    try:
        installed=installed_components()
        probe_cache={}
        feature_states=component_health(installed,cache=probe_cache)
        report=host_dependencies.dependency_report(installed,feature_states,cache=probe_cache)
        checks=[]
        for entry in report['entries']:
            state_label = entry.get('stateLabel') or host_dependencies.STATE_LABELS.get(
                entry.get('state'), entry.get('status', 'Missing'))
            if entry['status'] == 'installed':
                state = 'INSTALLED'
            elif entry['status'] == 'optional-available':
                state = 'INSTALLED (OPTIONAL)'
            elif entry['status'] == 'pending-install':
                state = 'PENDING INSTALLATION — REBOOT REQUIRED'
            elif entry['status'] == 'pending-removal':
                state = 'PENDING REMOVAL — REBOOT REQUIRED'
            elif entry.get('state') == 'configuration-required':
                state = 'CONFIGURATION REQUIRED'
            elif entry.get('state') == 'failed':
                state = 'FAILED'
            elif entry.get('state') == 'disabled':
                state = 'DISABLED'
            elif entry['status'] == 'missing':
                label = 'MISSING OPTIONAL' if entry['requirement'] == 'optional' else 'MISSING'
                state = label + (f' ({entry["package"]})' if entry['package'] else '')
            else:
                state = 'NOT REQUIRED'
            capability = entry.get('capability')
            name = entry['name'] + (f' ({capability})' if capability else '')
            checks.append(f'{entry["requirement"]}: {name} -> {state}')
        if report['summary'].get('pendingInstall'):
            checks.append('PENDING INSTALLATION — REBOOT REQUIRED: some dependencies are staged for the next deployment.')
        if report['summary'].get('pendingRemoval'):
            checks.append('PENDING REMOVAL — REBOOT REQUIRED: some dependencies are scheduled for removal in the next deployment.')
        for group, services in visible_services().items():
            checks.extend(f'{group}: {row["unit"]} ({row["scope"]}) → {row["state"]}' for row in services)
        summary='\n'.join(checks) if checks else 'No host dependencies to check'
    except (OSError,ValueError,TypeError) as exc:
        summary=str(exc)
    text=['=== System dependencies ===\n'+summary+'\n']
    host_checks=[]
    check_specs={
        'Desktop session':('desktop-session','displays-session'),
        'ydotool socket':('ydotool-socket','controllers-input'),
        'Keyboard shortcuts':('keyboard-shortcuts-service','controllers-input'),
        'Power commands authorization':('power-authorization','dependencies'),
        'Controller configuration validation':('controller-configuration','controllers-input'),
    }
    for name,cmd in commands:
        result=script_check(cmd,12)
        text.append('=== '+name+' ===\n'+result['output']+'\n')
        spec=check_specs.get(name)
        if not spec:
            continue
        identifier,category=spec
        output=(result.get('output') or '').strip()
        code=result.get('code',1)
        detail=' '.join(line.strip() for line in output.splitlines() if line.strip())[:400] or 'No output.'
        if name=='ydotool socket':
            if 'SOCKET OK' in output:
                status_value,detail='passed','ydotool socket is available.'
            elif 'SOCKET MISSING' in output:
                status_value,detail='failed','ydotool socket is missing.'
            else:
                status_value='unavailable'
        elif name=='Desktop session':
            if 'Toolkit is not installed' in output:
                status_value,detail='unavailable','The desktop session helper is not installed.'
            else:
                status_value='passed' if code==0 else 'failed'
        elif name=='Keyboard shortcuts':
            lowered=output.lower()
            if code==0 or lowered.strip()=='active':
                status_value='passed'
            elif 'failed' in lowered:
                status_value='failed'
            else:
                status_value='unavailable'
        else:
            status_value='passed' if code==0 else 'failed'
        host_checks.append({'id':identifier,'category':category,'label':name,
                            'status':status_value,'detail':detail})
    return {'output':'\n'.join(text),'checks':host_checks}


_DIAGNOSTIC_REDACTIONS = (
    (re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----'), '[REDACTED PRIVATE KEY]'),
    (re.compile(r'(?i)\b(Bearer|Token)\s+[A-Za-z0-9._~+/=-]{8,}'), r'\1 [REDACTED]'),
    (re.compile(r'(?i)(bcm-auth\.)[0-9a-f]{32}\.[A-Za-z0-9_-]{16,}'), r'\1[REDACTED]'),
    (re.compile(r'(?i)(#pair=|\b(?:token|code|password|secret|api[_-]?key)\s*[=:]\s*)[^\s&"\']+'), r'\1[REDACTED]'),
    (re.compile(r'https://login\.tailscale\.com/\S+'), 'https://login.tailscale.com/[REDACTED]'),
    (re.compile(r'(?i)\b(DUCKDNS_TOKEN|CF_DNS_API_TOKEN|DESEC_TOKEN|DO_AUTH_TOKEN|X-Bazzite-Token)\s*[:=]\s*\S+'), r'\1=[REDACTED]'),
)


def sanitize_diagnostic_text(text, *, home=None):
    """Strip credentials, tokens, keys, pairing links and home paths from diagnostic text."""
    cleaned = str(text or '')
    for pattern, replacement in _DIAGNOSTIC_REDACTIONS:
        cleaned = pattern.sub(replacement, cleaned)
    user_home = str(HOME if home is None else home)
    if user_home and user_home != '/':
        cleaned = cleaned.replace(user_home, '$HOME')
    return cleaned


def _bug_report_system_info():
    import platform
    try:
        os_info = platform.freedesktop_os_release()
        host = f"{os_info.get('PRETTY_NAME', os_info.get('ID', 'Linux'))} ({platform.machine()}, kernel {platform.release()})"
    except OSError:
        host = f"Linux ({platform.machine()}, kernel {platform.release()})"
    session = f"{os.environ.get('XDG_SESSION_TYPE', 'unknown')} / {os.environ.get('XDG_CURRENT_DESKTOP', 'unknown')}"
    return sanitize_diagnostic_text(host), sanitize_diagnostic_text(session)


def bug_report_context():
    """Return compact, sanitized, read-only context for the local bug report form."""
    import component_state

    host, session = _bug_report_system_info()
    installed = sorted(key for key, value in installed_components().items() if value)
    disabled = component_state.read(HOME)['disabled']
    installed_text = ', '.join(installed) if installed else 'None detected'
    disabled_text = ', '.join(disabled) if disabled else 'None'
    summary = '\n'.join([
        '### System summary',
        f'- Bazzite Companion: {APP_VERSION_LABEL}',
        f'- Host: {host}',
        f'- Session: {session}',
        f'- Installed modules: {installed_text}',
        f'- Disabled features: {disabled_text}',
    ])
    return {
        'version': APP_VERSION_LABEL,
        'host': host,
        'session': session,
        'installed': installed,
        'disabled': list(disabled),
        'issueUrl': GITHUB_ISSUES_NEW_URL,
        'summaryMarkdown': sanitize_diagnostic_text(summary),
    }


BUG_REPORT_URL_LIMIT = 6500
BUG_REPORT_TRUNCATION_NOTE = ('\n\n_Report truncated to fit the GitHub URL. '
                              'Paste the copied report or attach the exported Support Bundle for full diagnostics._')


def _build_bug_report_url(title, body, labels=('bug',)):
    cleaned_title = ' '.join(sanitize_diagnostic_text(title).split())[:140].strip() or 'Bug report'
    cleaned_body = sanitize_diagnostic_text(body).strip()
    safe_labels = ','.join(label for label in labels if re.fullmatch(r'[a-z0-9-]{1,40}', str(label)))
    def encode(text):
        params = {'title': cleaned_title, 'body': text}
        if safe_labels:
            params['labels'] = safe_labels
        return GITHUB_ISSUES_NEW_URL + '?' + urlencode(params)
    url = encode(cleaned_body)
    if len(url) <= BUG_REPORT_URL_LIMIT:
        return url, False
    note = BUG_REPORT_TRUNCATION_NOTE
    low, high = 0, len(cleaned_body)
    best = encode(note)
    while low <= high:
        mid = (low + high) // 2
        candidate = encode(cleaned_body[:mid].rstrip() + note)
        if len(candidate) <= BUG_REPORT_URL_LIMIT:
            best = candidate
            low = mid + 1
        else:
            high = mid - 1
    return best, True


def build_bug_report_url(title, body, labels=('bug',)):
    """Build an allowlisted GitHub new-issue URL with sanitized, length-bounded fields."""
    return _build_bug_report_url(title, body, labels)[0]


def open_bug_report(data):
    """Open the GitHub issue form for sanitized local bug report fields."""
    if not isinstance(data, dict):
        raise ValueError('Bug report data must be an object.')
    title = data.get('title')
    body = data.get('body')
    if not isinstance(title, str) or not isinstance(body, str):
        raise ValueError('Enter a short summary and describe the problem.')
    url, truncated = _build_bug_report_url(title, body)
    opened = bool(webbrowser.open(url, new=2))
    if opened:
        message = 'Opened the GitHub issue form in your browser.'
        if truncated:
            message += ' The report was shortened for the URL; paste the copied report or attach the Support Bundle for full details.'
    else:
        message = 'Could not open your browser. Copy the report and open a GitHub issue manually.'
    return {'opened': opened, 'url': url, 'truncated': truncated, 'message': message}


def support_bundle():
    """Build a read-only, sanitized diagnostic report safe to share in issue reports."""
    import component_state
    import platform
    import remote_access as access
    import remote_acme
    import remote_layout
    import remote_streaming

    try:
        os_info = platform.freedesktop_os_release()
        os_summary = f"{os_info.get('PRETTY_NAME', os_info.get('ID', 'Linux'))} ({platform.machine()}, kernel {platform.release()})"
    except OSError:
        os_summary = f"Linux ({platform.machine()}, kernel {platform.release()})"

    installed = installed_components()
    disabled = component_state.read(HOME)['disabled']
    connections_summary = {}
    for kind, cfg in access.connections().items():
        if not isinstance(cfg, dict):
            continue
        row = {
            'enabled': bool(cfg.get('enabled')),
            'configured': bool(cfg.get('endpoint')),
            'manageDns': bool(cfg.get('manageDns')) if kind == 'https' else None,
            'acmeProvider': cfg.get('acmeProvider') if kind == 'https' else None,
        }
        if kind == 'https' and cfg.get('endpoint'):
            row['certificate'] = remote_acme.renewal_status(cfg)
        connections_summary[kind] = {k: v for k, v in row.items() if v is not None}

    saved_layout = remote_layout.Layout(SCREENS, remote_streaming.session_kind).saved()
    layout_pending = (
        {'pending': True, 'version': saved_layout.get('version'),
         'outputs': sorted((saved_layout.get('original') or {}).keys())}
        if isinstance(saved_layout, dict) else {'pending': False}
    )
    journal_cmd = ['journalctl', '--user', '-n', '80', '--no-pager', '-o', 'short-iso',
                   '-u', bcm_paths.REMOTE_UNIT, '-u', 'bcm-controller-steam.service',
                   '-u', 'bcm-controller-gamepads.service', '-u', 'bcm-controller-bt-audio.service',
                   '-u', bcm_paths.REMOTE_STREAMING_UNIT]
    journal = script_check(journal_cmd, 5)
    journal_text = journal['output'] if journal['code'] == 0 else 'User service logs unavailable.'

    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    sections = [
        f'Bazzite Companion Support Bundle ({APP_VERSION_LABEL})',
        f'Generated: {stamp}',
        f'Host: {os_summary}',
        f'Desktop session: {os.environ.get("XDG_SESSION_TYPE", "unknown")} / {os.environ.get("XDG_CURRENT_DESKTOP", "unknown")}',
        '',
        '=== Installed components ===',
        json.dumps({'installed': installed, 'disabled': disabled}, indent=2, sort_keys=True),
        '',
        '=== Remote connections (sanitized) ===',
        json.dumps(connections_summary, indent=2, sort_keys=True),
        '',
        '=== Display recovery state ===',
        json.dumps(layout_pending, indent=2, sort_keys=True),
        '',
        diagnose()['output'].strip(),
        '',
        '=== Recent user service logs (sanitized, max 80 lines) ===',
        journal_text.strip(),
        '',
    ]
    body = sanitize_diagnostic_text('\n'.join(sections))
    filename = 'bazzite-companion-diagnostics-' + datetime.now(timezone.utc).strftime('%Y%m%d') + '.txt'
    return {'filename': filename, 'content': body}




def open_document(key):
    allowed={'iphone':BASE/'BCM-Toolkit/docs/IOS_SSH_GUIDE.txt',
             'android':BASE/'BCM-Toolkit/docs/ANDROID_SSH_GUIDE.txt',
             'controllers':BASE/'BCM-Controller-Shortcuts/docs/CONTROLLER_GUIDE.txt',
             'remote':BASE/'BCM-Toolkit/docs/REMOTE_GUIDE.txt',
             'start':BASE/'QUICK_START.txt'}
    if key not in allowed:raise ValueError('Unknown guide')
    return {'text':allowed[key].read_text(encoding='utf-8')}



def catalog_action_id(group,name,command):
    return group+'-'+hashlib.sha256((name+'\0'+command).encode('utf-8')).hexdigest()[:12]


def ssh_command_catalog(known=None):
    """Single-source SSH command inventory; refreshes saved display profiles and custom actions.

    Entries document a literal command to paste into an SSH client's script
    field. Never execute untrusted text supplied by the browser.
    """
    groups=[]
    state=installed_components()
    def add(group, title, commands):
        commands=[entry for entry in commands if visible_category(entry[3],state)]
        if not commands:return
        groups.append({'id':group, 'title':title, 'entries':[
            {'id':catalog_action_id(group,name,command), 'name':name, 'command':command,
             'description':help_text, 'component':component,
             'input':input_type, 'risk':risk}
            for i,(name,command,help_text,component,input_type,risk) in enumerate(commands)]})
    def item(name,cmd,note,component,stdin='',risk=''):
        return (name,cmd,note,component,stdin,risk)
    add('audio','Audio actions',[
        item('Cycle audio output','~/.local/share/bazzite-companion-manager/bin/audio-control cycle-output','Select the next audio sink.','audio'),
        item('Volume +5%','~/.local/share/bazzite-companion-manager/bin/audio-control volume-up','Raise default output volume by 5%.','audio'),
        item('Volume -5%','~/.local/share/bazzite-companion-manager/bin/audio-control volume-down','Lower default output volume by 5%.','audio'),
        item('Mute/unmute speakers','~/.local/share/bazzite-companion-manager/bin/audio-control volume-mute','Toggle mute for the default output.','audio'),
        item('Cycle microphone','~/.local/share/bazzite-companion-manager/bin/audio-control microphone-cycle','Cycle only available microphone inputs; skip unplugged analog ports and verify the actual change.','audio'),
        item('Mute/unmute microphone','~/.local/share/bazzite-companion-manager/bin/audio-control microphone-mute','Toggle mute for the default microphone.','audio'),
        item('Play/pause media','~/.local/share/bazzite-companion-manager/bin/audio-control media-play-pause','Requires an MPRIS-compatible player and playerctl.','audio'),
        item('Next media track','~/.local/share/bazzite-companion-manager/bin/audio-control media-next','Requires an MPRIS-compatible player and playerctl.','audio'),
        item('Previous media track','~/.local/share/bazzite-companion-manager/bin/audio-control media-previous','Requires an MPRIS-compatible player and playerctl.','audio'),
    ])
    display=[
        item('Display status','~/.local/share/bazzite-companion-manager/bin/display-profiles status','Read the current KDE output status. Desktop Mode is required.','displays'),
        item('List saved layouts','~/.local/share/bazzite-companion-manager/bin/display-profiles list','Show all saved layout names.','displays'),
        item('Audio outputs','~/.local/share/bazzite-companion-manager/bin/display-profiles audio-list','List active and available PipeWire/PulseAudio outputs with matched displays.','displays'),
        item('Edit layouts on PC','~/.local/share/bazzite-companion-manager/bin/display-profiles configure','Interactive editor in the local terminal (or use display-profiles capture NAME over SSH to capture layout + audio automatically).','displays'),
    ]
    for name,desc in sorted(get_screens()['doc']['profiles'].items()):
        display.extend([
            item('Apply: '+name,'~/.local/share/bazzite-companion-manager/bin/display-profiles apply '+shlex.quote(name),'Activate saved display layout. '+str(desc.get('description','')).strip()+' Requires KDE Plasma and connected outputs.','displays','', 'Changes monitor configuration'),
            item('Preview: '+name,'~/.local/share/bazzite-companion-manager/bin/display-profiles preview '+shlex.quote(name),'Dry run: show the KScreen operation without changing outputs.','displays'),
            item('Show: '+name,'~/.local/share/bazzite-companion-manager/bin/display-profiles show '+shlex.quote(name),'Read this layout configuration.','displays'),
        ])
    for output in installed_display_names():
        for operation in ('enable','disable'):
            display.append(item('HDR '+operation.title()+': '+output,
                '~/.local/share/bazzite-companion-manager/bin/display-profiles hdr '+output+' '+operation,
                'Set HDR on this detected display when supported by KDE.','displays','',
                'Changes HDR configuration'))
    add('displays','Display profiles and HDR',display)
    add('steam','Steam management',[
        item('Refresh Steam UI','~/.local/share/bazzite-companion-manager/bin/steam-ssh refresh-ui','Refresh the Steam interface.','steam'),
        item('Quit active game','~/.local/share/bazzite-companion-manager/bin/steam-ssh force-quit-game','Terminate the detected active game.','steam','', 'May lose unsaved game data'),
        item('Restart Steam','~/.local/share/bazzite-companion-manager/bin/steam-ssh restart-steam','Restart the Steam client.','steam','', 'May close running Steam games'),
        item('Restart Gamescope','~/.local/share/bazzite-companion-manager/bin/steam-ssh restart-gamescope','Restart the Gamescope session.','steam','', 'May terminate active session'),
        item('Dry-run Steam action','~/.local/share/bazzite-companion-manager/bin/steam-ssh restart-steam --dry-run','Example preview; replace restart-steam with a supported operation.','steam'),
    ])
    add('system','System actions',[
        item('Screen Lock','~/.local/share/bazzite-companion-manager/bin/steam-ssh screen-lock','Lock the KDE desktop session when supported. Game Mode may not show a lock screen.','steam'),
        item('Bluetooth on','~/.local/share/bazzite-companion-manager/bin/system-control bluetooth on','Enable Bluetooth.','system'),
        item('Bluetooth off','~/.local/share/bazzite-companion-manager/bin/system-control bluetooth off','Disable Bluetooth and disconnect Bluetooth devices.','system','', 'Disconnects Bluetooth devices'),
        item('Bluetooth toggle','~/.local/share/bazzite-companion-manager/bin/system-control bluetooth toggle','Toggle Bluetooth power.','system','', 'May disconnect Bluetooth devices'),
        item('Wi-Fi on','~/.local/share/bazzite-companion-manager/bin/system-control wifi on','Enable Wi-Fi networking.','system'),
        item('Wi-Fi off','~/.local/share/bazzite-companion-manager/bin/system-control wifi off','Disable Wi-Fi networking.','system','', 'Disconnects Wi-Fi connections'),
        item('Wi-Fi toggle','~/.local/share/bazzite-companion-manager/bin/system-control wifi toggle','Toggle Wi-Fi networking.','system','', 'May disconnect Wi-Fi connections'),
        item('Restart Display Manager','~/.local/share/bazzite-companion-manager/bin/system-control display-manager restart',
             'Optional advanced system recovery action. Requires administrator authorization.',
             'display-manager','', 'Immediately ends the graphical session'),
    ])
    add('power','Power management',[
        item('Power off PC','~/.local/share/bazzite-companion-manager/bin/power-ssh off','Turn off the computer.','power','', 'Powers off immediately'),
        item('Reboot PC','~/.local/share/bazzite-companion-manager/bin/power-ssh reboot','Restart the computer.','power','', 'Reboots immediately'),
        item('Suspend PC','~/.local/share/bazzite-companion-manager/bin/power-ssh suspend','Suspend the computer.','power','', 'Suspends immediately'),
    ])
    add('sessions','Sessions',[
        item('Check session','~/.local/share/bazzite-companion-manager/bin/session-switch status','Report whether Plasma and/or Game Mode is active.','session'),
        item('Switch to KDE Plasma','~/.local/share/bazzite-companion-manager/bin/session-switch plasma','Go from Game Mode to KDE Plasma without restarting Display Manager.','session','', 'Ends the Game Mode session'),
        item('Switch to Game Mode','~/.local/share/bazzite-companion-manager/bin/session-switch game','Go from KDE Plasma to Game Mode without restarting Display Manager.','session','', 'Ends the desktop session'),
        item('Session dry-run','~/.local/share/bazzite-companion-manager/bin/session-switch --dry-run','Explain supported transitions; no session change.','session'),
    ])
    add('clipboard','Clipboard / mobile text',[
        item('Send phone clipboard text','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh','iPhone/iPad: Run Script over SSH. Script: ClipboardSend. Input: Clipboard. Pass Input: stdin.','clipboard','iOS/iPadOS: clipboard text sent to SSH stdin (arguments also supported)'),
        item('Send Android clipboard (stdin)','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh','Android Termux: termux-clipboard-get | ssh USER@PC ~/.local/share/bazzite-companion-manager/bin/clipboard-ssh. SSH stdin contains the clipboard text.','clipboard','Android: pipe phone clipboard to SSH stdin'),
        item('Send phone text (--text)','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --text TEXT','Optional explicit text argument; TEXT is a placeholder. If using a shell, quote literal text safely. Never interpolate untrusted clipboard text into shell code.','clipboard','Text passed as the single --text argument'),
        item('Copy PC selection','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --copy','Send Ctrl+C to the focused PC application. This does NOT transfer the PC clipboard to the phone.','clipboard'),
        item('Paste PC clipboard','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --paste','Paste the PC clipboard into the focused field: direct typing in Game Mode, clipboard + keyboard in Plasma.','clipboard'),
        item('Read PC clipboard over SSH','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --read','Print current PC text clipboard to SSH stdout. Avoid reading sensitive clipboard contents in untrusted terminals.','clipboard'),
        item('Safe clipboard probe','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --probe','Check tools/session and whether clipboard text exists; does not print the text.','clipboard'),
    ])
    custom=[]
    for action,argv in sorted(available_custom_commands().items()):
        cmd=shlex.join(argv)
        custom.append(item(action,cmd,'Your registered executable and fixed arguments. Run only trusted scripts.','custom'))
    add('custom','Custom Actions',custom)
    if known is None:
        known=ALIASES.alias_listing(outputs=installed_display_names())
    names=custom_action_names(known)
    for group in groups:
        if group['id']=='custom':
            for entry in group['entries']:
                action=entry['name']
                entry['customAction']=action
                entry['name']=names[action]
                entry['generated']=shlex.split(entry['command'])[0]==str(CUSTOM_BIN/'bcm-automation.py')
    by_target={t['target']:t for t in known['targets']}
    alias_commands=[]
    for entry in known['aliases']:
        alias=entry['name'];target=entry['target']
        desc=by_target.get(target)
        if not visible_target(target,desc['category'] if desc else 'custom',state):continue
        alias_commands.append(item(alias,'~/.local/share/bazzite-companion-manager/bin/'+alias,
            names.get(target[7:], 'Custom action') if target.startswith('custom:') else (desc['label'] if desc else target),
            desc['category'] if desc else 'custom','',
            'May change system state' if desc and desc['risk'] else ''))
    add('aliases','Aliases & SSH',alias_commands)
    # Keep full commands and aliases in the same source for SSH and Run Actions.
    # Keep underlying commands available for local Run Actions, alongside
    # one-word SSH aliases where configured.
    descriptors=ALIASES.available_targets()
    by_command={}
    for entry in known['aliases']:
        target=entry['target']
        descriptor=descriptors.get(target) or ALIASES._hdr_target(target)
        if descriptor:
            by_command[shlex.join(ssh_target_arguments(descriptor))]=entry['name']
    # Prefer exact argv matching over shell-string comparisons.
    for group in groups:
        for entry in group['entries']:
            words=shlex.split(entry['command'])
            key=shlex.join(words)
            entry['shortCommand']=entry['name'] if group['id']=='aliases' else by_command.get(key,'')
            if group['id']=='custom':
                entry['shortCommand']=next((a['name'] for a in known['aliases'] if a['target']=='custom:'+entry['customAction']),'')
    # Phone clipboard has two entries with the same command; both may share
    # the single ClipboardSend alias and retain their input descriptions.
    return {'groups':groups,'generated':time.strftime('%Y-%m-%d %H:%M')}

# These flags are UI hints ONLY. They never gate SSH commands or the
# authenticated Run Actions API. The allowlist, authentication and argument
# validation remain independent security checks. Only the browser displays a
# simple prompt for operations that can abruptly terminate the PC session.
HIGH_RISK_TESTS = {
    ('system','Restart Display Manager'),
    ('power','Power off PC'), ('power','Reboot PC'),
}
HIGH_RISK_ALIAS_TARGETS = {
    'builtin:DisplayManagerRestart',
    'builtin:PowerOff', 'builtin:PowerReboot',
}


def test_action_requires_confirmation(group,item):
    if (group['id'],item['name']) in HIGH_RISK_TESTS:
        return True
    if group['id']=='aliases':
        return any(a['name']==item['name'] and a['target'] in HIGH_RISK_ALIAS_TARGETS
                   for a in ALIASES.alias_listing()['aliases'])
    return False


def test_action_confirmation_phrase(item):
    return 'RESTART DISPLAY MANAGER' if is_display_manager_action(item) else 'EXECUTE'


TEXT_TEST_ENTRIES = {
    ('clipboard','Send phone clipboard text'),
    ('clipboard','Send Android clipboard (stdin)'),
    ('clipboard','Send phone text (--text)'),
}


def is_display_manager_action(item):
    if not item.get('customAction') and item['name']=='Restart Display Manager':return True
    return not item.get('customAction') and any(a['name']==item['name'] and a['target']=='builtin:DisplayManagerRestart'
               for a in ALIASES.alias_listing()['aliases'])


ACTIONS_FAVORITE_ID = re.compile(r'[a-z]+-[a-f0-9]{12}')


def action_favorites():
    import remote_access
    return remote_access.read(CONF/'action-favorites.json', {})


def save_action_favorites(favorites):
    import remote_access
    if (not isinstance(favorites, dict) or len(favorites) > 256 or any(
            not isinstance(key, str) or not ACTIONS_FAVORITE_ID.fullmatch(key) or not isinstance(label, str) or
            len(label) > 64 or any(ord(char) < 32 or ord(char) == 127 for char in label)
            for key, label in favorites.items())):
        raise ValueError('Invalid action favorites.')
    remote_access.write(CONF/'action-favorites.json', favorites)


@controller_config_lock()
def toggle_action_favorite(action, enabled):
    if not isinstance(action, str) or not ACTIONS_FAVORITE_ID.fullmatch(action) or type(enabled) is not bool:
        raise ValueError('Choose an action and a favorite setting.')
    favorites = action_favorites()
    if enabled and action not in favorites:
        if not any(item['id'] == action for group in actions_test_catalog()['groups'] for item in group['entries']):
            raise ValueError('Choose an action from the menu.')
        favorites[action] = ''
        save_action_favorites(favorites)
    elif not enabled and action in favorites:
        del favorites[action]
        save_action_favorites(favorites)
    return {'favorites':favorites}


def actions_test_catalog(source=None):
    groups=[]
    for group in ssh_command_catalog()['groups'] if source is None else source:
        entries=[]
        for item in group['entries']:
            if ((item['component']=='clipboard' and item['name']=='Read PC clipboard over SSH') or
                (group['id']=='aliases' and any(a['name']==item['name'] and a['target']=='builtin:ClipboardRead'
                       for a in ALIASES.alias_listing()['aliases']))):
                continue  # Read sensitive clipboard contents only via an SSH terminal.
            high_risk=test_action_requires_confirmation(group,item)
            entries.append({k:item[k] for k in ('id','name','command','description','component','input','risk')}
                           |{'requiresText':((group['id'],item['name']) in TEXT_TEST_ENTRIES or
                                             (group['id']=='aliases' and ALIASES.accepts_clipboard_arguments(item['name']))),
                             'highRisk':high_risk,
                             'confirmPhrase':test_action_confirmation_phrase(item) if high_risk else ''})
        groups.append({'id':group['id'],'title':group['title'],'entries':entries})
    return {'groups':groups}


def resolve_test_action(action_id, text_value=''):
    if not isinstance(action_id,str) or not re.fullmatch(r'[a-z]+-[a-f0-9]{12}',action_id):
        raise ValueError('Choose an action from the menu')
    # Authorize by the Run Actions allowlist, not the broader SSH catalog.
    # This also prevents a caller guessing the ID of a clipboard-read command.
    catalog=ssh_command_catalog()['groups']
    allowed={e['id'] for g in actions_test_catalog(catalog)['groups'] for e in g['entries']}
    if action_id not in allowed:
        raise ValueError('This action cannot be run from the Run Actions page.')
    matches=[(g,e) for g in catalog for e in g['entries'] if e['id']==action_id]
    if len(matches)!=1:raise ValueError('Action no longer exists. Refresh the menu.')
    group,item=matches[0]
    action_name=item['name']
    is_text=(group['id'],action_name) in TEXT_TEST_ENTRIES or (
        group['id']=='aliases' and ALIASES.accepts_clipboard_arguments(action_name))
    if not isinstance(text_value,str) or len(text_value.encode('utf-8'))>32768:
        raise ValueError('Text must be at most 32 KiB')
    if is_text and not text_value:
        raise ValueError('Enter test text for this clipboard action')
    if not is_text and text_value:raise ValueError('This action does not accept text input')
    if group['id']=='custom':
        # A registry entry must still exist, be executable and not be a symlink.
        args=custom_script_command(item['customAction'])
        if not args:raise ValueError('Custom action no longer exists')
    else:
        raw=shlex.split(item['command'])
        prefix='~/.local/share/bazzite-companion-manager/bin/'
        if (not raw or not raw[0].startswith(prefix) or
                not re.fullmatch(r'[A-Za-z][A-Za-z0-9._-]{0,100}',raw[0][len(prefix):])):
            raise ValueError('Unsafe action catalog command')
        args=[str(BIN/raw[0][len(prefix):]),*raw[1:]]
        if 'TEXT' in args:args=[t for t in args if t!='TEXT']
        if is_text:
            # Clipboard transfer with text as literal argv, not through a shell
            # with text as a fixed argv value (not through shell quoting).
            if group['id']=='aliases':args=[str(BIN/'clipboard-ssh')]
            args+=['--text',text_value]
    # Never evaluate a shell command received from the browser.
    safe_names={'bcm-action','audio-control','clipboard-ssh','display-profiles','steam-ssh',
                'power-ssh','session-switch','system-control'}
    if group['id']=='aliases':
        if action_name not in ALIASES.validate_aliases(check_files=False) or (str(BIN/action_name)!=args[0] and not is_text):
            raise ValueError('Unknown action alias')
    elif group['id']!='custom' and Path(args[0]).name not in safe_names:
        raise ValueError('Unrecognized executable')
    high=test_action_requires_confirmation(group,item)
    return item,args,high,is_text


def preview_test_action(action_id, text_value=''):
    item,args,high,is_text=resolve_test_action(action_id,text_value)
    # In previews, never print or store test clipboard contents.
    preview=[*args]
    if is_text:preview=preview[:-2]+['--text','[text from input field]']
    return {'name':item['name'], 'command':shlex.join(preview).replace(str(HOME), '~'),
            'description':item['description'], 'component':item['component'],
            'installed':Path(args[0]).is_file() and os.access(args[0],os.X_OK),
            'risk':item['risk'], 'highRisk':high,'requiresText':is_text,
            'confirmPhrase':test_action_confirmation_phrase(item) if high else '',
            'output':'PREVIEW ONLY — no command executed.\nCommand: '+shlex.join(preview).replace(str(HOME),'~')+
              '\nModule: '+item['component']+'\n'+item['description']+
              ('\nWARNING: '+item['risk'] if item['risk'] else '')+
              ('\nExecutable is not installed. Open Install to add its module.' if not Path(args[0]).is_file() else '')}


def run_test_action(action_id,text_value,confirmed=None,confirmation=None):
    # Browser confirmation is a UI-only courtesy. Never require it here:
    # SSH and other registered action paths must not depend on an interactive
    # browser prompt. Enforce the authenticated allowlist and safe argv below.
    item,args,high,is_text=resolve_test_action(action_id,text_value)
    is_dm_restart=is_display_manager_action(item)
    require_component_enabled(item['component'])
    if is_dm_restart:
        require_component_enabled('display-manager')
    if not Path(args[0]).is_file() or not os.access(args[0],os.X_OK):
        raise ValueError('Install the '+item['component']+' module first')
    if is_text:
        # Never write clipboard text into temporary scripts or the application log.
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,start_new_session=True)
        return {'message':'Clipboard test action started; check the focused field on your PC.'}
    if is_dm_restart:
        # The action itself checks the separate narrow sudo permission.
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,start_new_session=True)
        return {'message':'Display Manager restart explicitly requested.'}
    if item['component']=='power':
        # Sandboxed LAN clients (NoNewPrivileges=1) use a transient systemd
        # user unit via power-ssh. Check relay-start errors immediately; do not
        # block waiting for suspension or shutdown to complete. For desktop
        # callers preserve the existing fire-and-forget behavior.
        try:
            confined = re.search(r'^NoNewPrivs:\s*1\s*$',
                                 Path('/proc/self/status').read_text(), re.M) is not None
        except OSError:
            confined = False
        if confined:
            outcome=script_check(args,6)
            if outcome['code']:
                raise ValueError('Power request failed ('+str(outcome['code'])+'): '+outcome['output'][-1500:])
            return {'message':'Power request submitted.',
                    'output':'The system is processing the requested power action.'}
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,start_new_session=True)
        return {'message':'Power request started.',
                'output':'The system is processing the requested power action.'}
    automation_args = args
    if Path(args[0]).parent==BIN and item['component']=='custom':
        target = next((a['target'] for a in ALIASES.alias_listing()['aliases']
                       if a['name']==item['name'] and a['target'].startswith('custom:')),None)
        if target:
            automation_args = custom_script_command(target[7:]) or args
    if Path(automation_args[0])==CUSTOM_BIN/'bcm-automation.py':
        import automation
        if Path(automation_args[0]).read_bytes()==automation.WRAPPER:
            automation.execute_registered(automation_args[1:],wait=False)
            return {'message':'Started. See Apps & Automation for the result.'}
    if high or item['component'] in ('session','steam','system'):
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,start_new_session=True)
        return {'message':'Action started.','output':'Command launched without opening a terminal.'}
    result=script_check(args,18)
    if result['code']:
        raise ValueError('Action failed ('+str(result['code'])+'): '+result['output'][-3000:])
    return {'message':'Action completed.', 'output':result['output'][-10000:] or 'Completed successfully (no text output).'}



def _catalog_command_tokens(command):
    """Parse a local command as argv; never delegate text to a shell.

    Exact matching against commands issued by our own catalog means neither
    arbitrary executables nor arbitrary arguments are accepted here.
    """
    if not isinstance(command,str) or len(command)>1024 or not command.strip():
        raise ValueError('Enter a complete registered command or alias')
    if any(ord(c)<32 or ord(c)==127 for c in command):
        raise ValueError('Commands must be a single line')
    try:parts=shlex.split(command, posix=True)
    except ValueError as exc:raise ValueError('Invalid command quoting: '+str(exc)) from exc
    if not parts or len(parts)>20:raise ValueError('Invalid command')
    first=parts[0]
    if first.startswith('~/.local/share/bazzite-companion-manager/bin/'):
        parts[0]=str(BIN/first[len('~/.local/share/bazzite-companion-manager/bin/'):])
    elif first.startswith(str(BIN)+'/'):
        pass
    elif first.startswith('/') and len(parts)>0 and Path(first).resolve().parent==BIN.resolve():
        parts[0]=str(BIN/Path(first).name)
    elif re.fullmatch(r'[A-Za-z][A-Za-z0-9-]{0,70}',first) and len(parts)==1:
        if first not in ALIASES.validate_aliases(check_files=False):
            raise ValueError('Unknown alias. Choose an available action alias.')
        parts[0]=str(BIN/first)
    else:
        raise ValueError('Use ~/.local/share/bazzite-companion-manager/bin/<registered-command> or a valid action alias')
    # Redirections and pipelines cannot match any registered command. Explicitly
    # reject them for clearer feedback (including cases embedded in an argument).
    if any(x in ('|','||','&&',';','>','>>','<','2>','&') for x in parts):
        raise ValueError('Shell operators are not allowed')
    return parts


def resolve_typed_action(command):
    candidate=_catalog_command_tokens(command)
    matches=[]
    for group in ssh_command_catalog()['groups']:
        for entry in group['entries']:
            if entry['input'] and entry['command'].endswith(' --text TEXT'):
                continue  # No pasted private text in logs or process list.
            tokens=shlex.split(entry['command'])
            if tokens and tokens[0].startswith('~/.local/share/bazzite-companion-manager/bin/'):
                tokens[0]=str(BIN/tokens[0][len('~/.local/share/bazzite-companion-manager/bin/'):])
            if tokens==candidate:
                matches.append(entry)
    if not matches:raise ValueError('Command is not registered. Use the catalog or create a Custom Action variant.')
    if any(item['name']=='Read PC clipboard over SSH' or
           (item['name'] in ALIASES.validate_aliases(check_files=False) and
            any(a['name']==item['name'] and a['target']=='builtin:ClipboardRead'
                for a in ALIASES.alias_listing()['aliases'])) for item in matches):
        raise ValueError('Read the PC clipboard in an SSH terminal, not the Run Actions page.')
    # Two phone input formats use the same clipboard transfer command.
    # Preview uses the first deterministic matching action.
    action=matches[0]
    if (action['component']=='clipboard' and
        (action['name'].startswith('Send ') or action['name']=='Send phone clipboard text'
         or (action['name'] in ALIASES.validate_aliases(check_files=False)
             and ALIASES.accepts_clipboard_arguments(action['name'])))):
        raise ValueError('Clipboard receive requires input. Use the action menu with test text or a phone SSH client.')
    return action['id']


def preview_typed_action(command):
    return preview_test_action(resolve_typed_action(command))


def run_typed_action(command,confirmed,confirmation):
    return run_test_action(resolve_typed_action(command),'',confirmed,confirmation)


def controller_reference_entries(which, live_actions, *, include_inactive=False):
    rows=[]
    for binding in controller_bindings(which):
        enabled=binding.get('enabled',True)
        available=binding.get('action') in live_actions
        if not include_inactive and not (enabled and available):
            continue
        buttons=list(binding['buttons'])
        row={'buttons':' + '.join(buttons),'tokens':buttons,
             'action':binding['name'] or binding['action'],
             'hold':f"{int(binding.get('hold_ms',0)) / 1000:.2f}s"}
        if include_inactive:
            row.update(enabled=enabled,available=available)
        rows.append(row)
    return rows


def shortcut_reference():
    """Saved enabled bindings only, with hardware-independent button identities."""
    sections=[]
    live_actions=set(selectable_actions())
    hot=get_hotkeys()
    keyboard=[]
    for binding in hot['bindings']:
        if binding.get('enabled',True) and binding.get('action') in live_actions:
            mods=[m.title() for m in ('CTRL','ALT','SHIFT') if m in binding['modifiers']]
            keyboard.append({'buttons':' + '.join([*mods,binding['key']]),
                             'tokens':[], 'action':binding.get('name') or binding['action'], 'hold':'—'})
    state=installed_components()
    if state['keyboard']:sections.append({'id':'keyboard','title':'Keyboard','entries':keyboard})
    for which in controller_order() if installed_universal() else ():
        sections.append({'id':which,'title':CONTROLLER_LABELS[which],
                         'entries':controller_reference_entries(which,live_actions)})
    ssh=ssh_command_catalog() if state['ssh'] else {'groups':[]}
    ssh_entries=[]
    for group in ssh['groups']:
        for entry in group['entries']:
            ssh_entries.append({'buttons':entry.get('shortCommand') or entry['command'], 'tokens':[],
                'action':group['title']+' · '+entry['name'], 'hold':'',
                'group':group['title'], 'description':entry['description'],
                'input':entry['input'], 'risk':entry['risk'],
                'fallback': entry['command'] if entry.get('shortCommand') else ''})
    if state['ssh']:sections.append({'id':'ssh','title':'SSH Commands', 'entries':ssh_entries})
    return {'title':'Bazzite Companion — Current Configuration','sections':sections,
            'generated':time.strftime('%Y-%m-%d %H:%M')}


def select_reference_sections(doc,keys):
    allowed={s['id'] for s in doc['sections']}
    if (not isinstance(keys,list) or not keys
            or any(not isinstance(k,str) or k not in allowed for k in keys)
            or len(keys)!=len(set(keys))):
        raise ValueError('Select one or more valid, unique reference sections')
    return {**doc,'sections':[s for s in doc['sections'] if s['id'] in keys]}


def controller_glyphs():
    return json.loads(Path(__file__).with_name('button_glyphs.json').read_text(encoding='utf-8'))


def render_web_page(name):
    root=Path(__file__).parent
    template=(root/name).read_text(encoding='utf-8')
    if '__DISPLAY_LAYOUT__' in template:
        layout=next(path for path in (root/'display-layout.js',root/'BCM-Remote/display-layout.js',
                    root.parent/'remote/public/display-layout.js') if path.is_file())
        template=template.replace('__DISPLAY_LAYOUT__',layout.read_text(encoding='utf-8'))
        template=template.replace('__COMPANION_TOOLS__',layout.with_name('companion.js').read_text(encoding='utf-8'))
        template=template.replace('__INTEGRATIONS__',layout.with_name('integrations.js').read_text(encoding='utf-8'))
        template=template.replace('/* SHARED_UI */',layout.with_name('styles.css').read_text().split('/* Shared guide and setup components */')[1])
    glyphs=json.dumps(controller_glyphs(),separators=(',',':')).replace('<',r'\u003c')
    return template.replace('__CONTROLLER_GLYPHS__',glyphs)


def reference_pdf(doc):
    """Produce a printable, searchable A4 PDF using only Python's stdlib."""
    import unicodedata

    def ascii_text(value):
        chars=unicodedata.normalize('NFKD',str(value))
        return ''.join(c if 32<=ord(c)<127 else '-' for c in chars)

    def pdf_string(value):
        return (ascii_text(value).replace('\\','\\\\')
                .replace('(','\\(').replace(')','\\)'))

    streams=[]
    commands=[]
    y=0
    page_num=0
    def txt(text,x,y,size=10,bold=False,rgb=(0.10,0.17,0.28)):
        col=' '.join(f'{n:.3f}' for n in rgb)
        font='F2' if bold else 'F1'
        commands.extend([f'{col} rg',f'BT /{font} {size} Tf 1 0 0 1 {x:.1f} {y:.1f} Tm ({pdf_string(text)}) Tj ET'])

    def rect(x,y,w,h,rgb):
        col=' '.join(f'{n:.3f}' for n in rgb)
        commands.append(f'{col} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f')

    def stroke_line(x1,y1,x2,y2,rgb=(0.10,0.23,0.39),width=1.6):
        col=' '.join(f'{n:.3f}' for n in rgb)
        commands.append(f'{col} RG {width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S')

    def circle(cx,cy,r,filled=False):
        # Four cubic arcs; no external fonts or image assets required.
        c=r*0.552284749831
        commands.append((f'{cx+r:.2f} {cy:.2f} m '
            f'{cx+r:.2f} {cy+c:.2f} {cx+c:.2f} {cy+r:.2f} {cx:.2f} {cy+r:.2f} c '
            f'{cx-c:.2f} {cy+r:.2f} {cx-r:.2f} {cy+c:.2f} {cx-r:.2f} {cy:.2f} c '
            f'{cx-r:.2f} {cy-c:.2f} {cx-c:.2f} {cy-r:.2f} {cx:.2f} {cy-r:.2f} c '
            f'{cx+c:.2f} {cy-r:.2f} {cx+r:.2f} {cy-c:.2f} {cx+r:.2f} {cy:.2f} c '+('f' if filled else 'S')))

    # Use the exact 32x32 vectors exported to both browser interfaces.
    # PDF uses the same controller symbols as the KDE and Remote previews.
    glyph_catalog=controller_glyphs()

    def glyph(which,token,x,y):
        ops=glyph_catalog.get(which,{}).get(token)
        if ops is None:
            ops=[['r',5,9,22,14],['t',str(token)]]
        width=28
        rect(x,y-7,width,21,(0.88,0.93,0.99))
        commands.append('0.08 0.22 0.40 RG 0.08 0.22 0.40 rg 1.45 w')
        xx=lambda n:x+2+float(n)/32*24
        yy=lambda n:y+13-float(n)/32*20
        for op in ops:
            if op[0]=='l':
                stroke_line(xx(op[1]),yy(op[2]),xx(op[3]),yy(op[4]),width=1.5)
            elif op[0]=='r':
                commands.append(f'{xx(op[1]):.2f} {yy(op[2]+op[4]):.2f} {op[3]/32*24:.2f} {op[4]/32*20:.2f} re S')
            elif op[0]=='c':
                circle(xx(op[1]),yy(op[2]),op[3]/32*20,False)
            elif op[0]=='p':
                points=[(xx(op[i]),yy(op[i+1])) for i in range(1,len(op),2)]
                commands.append(' '.join(([f'{points[0][0]:.2f} {points[0][1]:.2f} m'] +
                            [f'{px:.2f} {py:.2f} l' for px,py in points[1:]] + ['h S'])))
            elif op[0]=='t':
                text=str(op[1]);sz=6 if len(text)>2 else 8
                # Helvetica Bold is embedded in the reference PDF resource table.
                txt(text,x+width/2-len(text)*sz*.32,y+1,sz,True)
        return width

    def button_chord(row,which,x,y):
        if which=='keyboard' or not row.get('tokens'):
            txt(row['buttons'][:36],x,y,10,True)
            return
        for index,token in enumerate(row.get('tokens',[])):
            if index:
                txt('+',x+2,y,10,True);x+=14
            x+=glyph(which,token,x,y)+4

    def new_page():
        nonlocal page_num, commands, y
        if commands:
            streams.append(('\n'.join(commands)+'\n').encode('ascii'))
        page_num+=1
        commands=[]
        rect(0,769,595,73,(0.10,0.17,0.28))
        txt('BAZZITE COMPANION',42,805,17,True,(1,1,1))
        txt('Current saved configuration  |  '+doc['generated'],42,785,9,False,(0.73,0.85,0.99))
        txt('Page '+str(page_num),522,785,9,False,(0.73,0.85,0.99))
        y=743

    new_page()
    for section in doc['sections']:
        rows=section['entries'] or [{'buttons':'No shortcuts assigned','tokens':[], 'action':'','hold':''}]
        if section['id']=='ssh':
            # SSH commands are not controller chords. Print full commands on
            # separate lines; never truncate arguments or substitute glyphs.
            import textwrap
            if y<112:new_page()
            rect(42,y-13,511,28,(0.85,0.91,0.98))
            txt(section['title'],52,y-4,12,True,(0.11,0.27,0.48));y-=43
            for row_index,row in enumerate(rows):
                command=str(row['buttons'])
                input_note=str(row.get('input','')).strip()
                # Full literal command, plus explicit phone input mode (iOS vs Android).
                # Wrapping avoids clipping long user-customized display commands.
                lines=textwrap.wrap(command,width=87,break_long_words=True,break_on_hyphens=False) or ['']
                note_lines=textwrap.wrap('Input: '+input_note,width=98,break_long_words=True,break_on_hyphens=False) if input_note else []
                if row.get('fallback'):
                    note_lines+=textwrap.wrap('Full command: '+row['fallback'],width=98,break_long_words=True,break_on_hyphens=False)
                height=21+(len(lines)+len(note_lines))*12
                if y-height<54:
                    new_page()
                    rect(42,y-13,511,26,(0.85,0.91,0.98))
                    txt(section['title']+' (continued)',52,y-4,11,True,(0.11,0.27,0.48));y-=39
                if row_index%2==0:rect(42,y-height+12,511,height+5,(0.967,0.976,0.992))
                txt(row['action'][:78],52,y-3,9,True,(0.11,0.27,0.48))
                y-=13
                for line in lines:
                    txt(line,59,y-3,8,False)
                    y-=12
                for line in note_lines:
                    txt(line,59,y-3,7,False,(0.34,0.43,0.54))
                    y-=12
                y-=8
            y-=9
            continue
        if y - (42 + len(rows)*23 + 12) < 54:
            new_page()
        rect(42,y-13,511,28,(0.85,0.91,0.98))
        txt(section['title'],52,y-4,12,True,(0.11,0.27,0.48))
        y-=42
        for i,row in enumerate(rows):
            if y-19<54:
                new_page()
                rect(42,y-13,511,26,(0.85,0.91,0.98))
                txt(section['title']+' (continued)',52,y-4,11,True,(0.11,0.27,0.48))
                y-=40
            if i%2==0:rect(42,y-10,511,21,(0.967,0.976,0.992))
            button_chord(row,section['id'],52,y-3)
            txt(row['action'][:42],245,y-3,10,False)
            txt(row['hold'],517,y-3,9,False,(0.35,0.43,0.53))
            y-=23
        y-=12
    streams.append(('\n'.join(commands)+'\n').encode('ascii'))

    objects=[]
    def obj(data):objects.append(data);return len(objects)
    obj(b'<< /Type /Catalog /Pages 2 0 R >>')
    pages_id=obj(b'')
    regular_id=obj(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    bold_id=obj(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>')
    page_numbers=[]
    for stream in streams:
        content_id=obj(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'endstream')
        page_id=obj((f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] '
                     f'/Resources << /Font << /F1 {regular_id} 0 R /F2 {bold_id} 0 R >> >> '
                     f'/Contents {content_id} 0 R >>').encode())
        page_numbers.append(page_id)
    objects[pages_id-1]=(f'<< /Type /Pages /Count {len(page_numbers)} /Kids ['.encode()+
                        b' '.join(str(i).encode()+b' 0 R' for i in page_numbers)+b'] >>')
    pdf=bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n');offsets=[]
    for i,item in enumerate(objects,1):
        offsets.append(len(pdf));pdf.extend(f'{i} 0 obj\n'.encode()+item+b'\nendobj\n')
    xref=len(pdf)
    pdf.extend(f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode())
    for pos in offsets:pdf.extend(f'{pos:010d} 00000 n \n'.encode())
    pdf.extend(f'trailer << /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(pdf)


class Handler(BaseHTTPRequestHandler):
    server_version='BazziteCompanion/'+APP_VERSION
    timeout=30
    def log_message(self, format, *args):
        pass

    def _json(self,status_code,value):
        data=json.dumps(value,ensure_ascii=False).encode('utf-8')
        self.send_response(status_code)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self):
        if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':return False
        if self.headers.get('X-Bazzite-Token')!=self.server.secret: return False
        origin=self.headers.get('Origin','')
        if origin not in ('',f'http://127.0.0.1:{self.server.server_port}'):
            return False
        return True

    def send_icon(self, path):
        name = 'bcm-icon.png' if path == '/icon.png' else 'favicon.png'
        data = (Path(__file__).parent/'assets'/name).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type','image/png')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-cache')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers();self.wfile.write(data)

    def do_GET(self):
        path=urlparse(self.path)
        if path.path=='/' and path.query=='token='+self.server.secret:
            html=render_web_page('ui.html')
            html=html.replace('__SESSION_TOKEN__',self.server.secret)
            data=html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
            self.send_header('Referrer-Policy','no-referrer')
            self.end_headers();self.wfile.write(data);return
        if path.path in ('/icon.png','/favicon.png'):
            return self.send_icon(path.path)
        if not self._authorized():return self._json(403,{'error':'Unauthorized session'})
        try:
            if path.path=='/api/state':data=response_state()
            elif path.path=='/api/install/job':
                from urllib.parse import parse_qs
                token=parse_qs(path.query).get('token',[''])[0]
                data=component_job_status(token)
            elif path.path=='/api/update/log':data=manager_update_status(self.server)
            elif path.path=='/api/file-transfer':data=file_transfer_state()
            elif path.path=='/api/manager/changes':
                from urllib.parse import parse_qs
                cursor = parse_qs(path.query,max_num_fields=1).get('since',[''])[0]
                if not re.fullmatch(r'[0-9]{0,24}',cursor):
                    raise ValueError('Invalid Manager change cursor.')
                watcher = self.server.change_watcher()
                data = watcher.local_changes(cursor) if watcher else None
                if data is None:
                    return self._json(503,{'error':'Change notifications are temporarily unavailable.'})
            elif path.path=='/api/manager/guides':
                manual = Path(__file__).with_name('guides.json')
                data=json.loads(manual.read_text(encoding='utf-8'))
            elif path.path=='/api/manager/settings':data=manager_preferences.settings()
            elif path.path=='/api/manager/remote-setup':data=manager_preferences.remote_setup()
            elif path.path=='/api/manager/services':
                import service_maintenance
                data={'services':[service_maintenance.unit_info(unit,HOME)
                                  for unit in (*MANAGED_USER_UNITS,*MANAGED_SYSTEM_UNITS)]}
            elif path.path=='/api/manager/devices':
                import remote_access
                data={'fileTransfer':file_transfer_ready(),'devices':remote_access.public_devices()}
            elif path.path=='/api/lan/wake':data=wake_on_lan.inventory(HOME)
            elif path.path=='/api/lan/remote':
                import remote_access
                import remote_streaming
                report = connection_statuses()
                data={**remote_access.public_settings(lan_ip=_detect_lan_ip()),**report,
                      'automaticSetup':{**remote_acme.status(),
                          'draft':remote_acme.setup_draft()},'fileTransfer':file_transfer_ready(),
                      'streaming':remote_streaming.status(diagnostics=True)}
                if data['streaming']['installed']:
                    data['streaming']['displays']=connected_displays().get('connected', [])
                    audio=screen_audio_outputs()
                    data['streaming']['audioAvailable']=audio['available']
                    data['streaming']['audioOutputs']=len(audio['outputs'])
            elif path.path=='/api/lan/remote/status':
                data=connection_statuses()
                if path.query == 'streaming=1':
                    import remote_access
                    try:
                        data['devices']=remote_access.public_devices()
                        data['guidedSetup']=manager_preferences.remote_setup()
                    except (OSError,ValueError,TypeError):
                        # Keep listener and service diagnostics available when setup records cannot be read.
                        pass
                    import remote_streaming
                    data['streamingServices']=remote_streaming.service_status()
                    try:
                        data['streaming']=remote_streaming.status()
                    except (OSError,ValueError,TypeError) as exc:
                        data['streaming']={'installed':False,'configured':False,'available':False,'error':str(exc)}
            elif path.path=='/api/lan/remote/setup':data=remote_setup_status()
            elif path.path=='/api/profile/export':
                from urllib.parse import parse_qs
                kind=parse_qs(path.query).get('section',[''])[0]
                data=export_portable_profile(kind)
            elif path.path=='/api/backup/export':
                import config_backup
                data=config_backup.export_backup(sys.modules[__name__])
            elif path.path=='/api/diagnostics/bundle':
                data=support_bundle()
            elif path.path=='/api/diagnostics/bug-report':
                data=bug_report_context()
            elif path.path=='/api/screens':data=get_screens()
            elif path.path=='/api/screens/detect':data=detect_displays()
            elif path.path=='/api/screens/audio':data=screen_audio_outputs()
            elif path.path=='/api/sleep-timer':data=sleep_timer_status()
            elif path.path=='/api/controller/preference':data={'preferredController':preferred_controller(),'controllerOrder':controller_order()}
            elif path.path=='/api/controller/wake':data=wake_inventory(rescan=path.query=='rescan=1')
            elif path.path=='/api/controller/wake/changes':data={'changed':wake_on_controller.wait_device_change()}
            elif path.path=='/api/controllers':
                from urllib.parse import parse_qs
                which=parse_qs(path.query).get('which',['steam'])[0]
                data=get_controller(which)
            elif path.path=='/api/hotkeys':
                h=get_hotkeys();data={'hotkeys':h,'conflicts':keyboard_conflicts(h)}
            elif path.path=='/api/actions':data={**load_custom_actions(),'names':custom_action_names()}
            elif path.path=='/api/aliases':
                data=get_aliases(commands=path.query == 'commands=1')
                if path.query == 'commands=1':
                    data['commands']=ssh_command_catalog(data)['groups']
            elif path.path=='/api/supported-actions':data={'actions':supported_actions()}
            elif path.path=='/api/reference':data=shortcut_reference()
            elif path.path=='/api/ssh-commands':data=ssh_command_catalog()
            elif path.path=='/api/actions-test':data={**actions_test_catalog(),'favorites':action_favorites()}
            elif path.path=='/api/action-favorites':data={'favorites':action_favorites()}
            else: return self._json(404,{'error':'Not found'})
            self._json(200,data)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, json.JSONDecodeError) as e:
            self._json(400,{'error':str(e)})

    def _upload_release(self,parsed):
        if self.headers.get('Content-Type','').split(';')[0] not in ('application/zip','application/octet-stream'):
            return self._json(415,{'error':'Choose a ZIP or PYZ package'})
        from urllib.parse import parse_qs
        query=parse_qs(parsed.query)
        kind=query.get('kind',['zip'])[0]
        if kind not in ('zip','pyz'):
            return self._json(400,{'error':'Choose a ZIP or PYZ package'})
        scope=query.get('scope',[''])[0]
        if scope != 'manager':
            return self._json(400,{'error':'Choose a complete Manager update'})
        try:size=int(self.headers.get('Content-Length','0'))
        except ValueError:size=0
        if not 1<=size<=release_manager.MAX_ARCHIVE_BYTES:
            return self._json(413,{'error':'Invalid package size; maximum is 24 MiB'})
        if not self.server.update_lock.acquire(blocking=False):
            return self._json(409,{'error':'Another update upload is in progress'})
        path=self.server.update_dir/('release-'+secrets.token_hex(12)+'.'+kind)
        try:
            with path.open('xb') as out:
                remaining=size
                while remaining:
                    chunk=self.rfile.read(min(131072,remaining))
                    if not chunk:raise ValueError('Incomplete package upload')
                    out.write(chunk)
                    remaining-=len(chunk)
            path.chmod(0o600)
            plan=update_install.preview(path,scope)
            old=self.server.pending_update
            self.server.pending_update={'path':str(path),'scope':scope,
                                        'token':secrets.token_urlsafe(24),
                                        'created':time.monotonic()}
            if old:Path(old['path']).unlink(missing_ok=True)
            labels = dict.fromkeys(_component_label('system-features' if part in SYSTEM_FEATURES else part)
                                   for part in plan['components'])
            self._json(200,{**plan,'componentLabels':list(labels),'token':self.server.pending_update['token']})
        except (OSError,ValueError,TypeError,KeyError) as exc:
            path.unlink(missing_ok=True)
            self._json(400,{'error':str(exc)})
        finally:self.server.update_lock.release()

    def _upload_transfer(self, parsed):
        import file_transfer as files
        from urllib.parse import parse_qs
        if not component_enabled('file-transfer'):
            return self._json(400,{'error':'File Transfer is disabled in System Management → Settings.'})
        if not file_transfer_ready():
            return self._json(400,{'error':'Install Clipboard & File Transfer and update the installed Remote backend first.'})
        if self.headers.get('Content-Type','').split(';')[0] != 'application/octet-stream':
            return self._json(415,{'error':'Binary upload required'})
        try:
            query = parse_qs(parsed.query, max_num_fields=1, strict_parsing=False)
            values = query.get('name', [])
            if len(values) != 1 or len(parsed.query) > 1024:
                raise ValueError('Choose a file with a valid name.')
            name = files.filename(values[0])
        except (ValueError, UnicodeError) as exc:
            return self._json(400,{'error':str(exc) or 'Choose a file with a valid name.'})
        try:
            size = int(self.headers.get('Content-Length','0'))
        except ValueError:
            return self._json(400,{'error':'Invalid upload size.'})
        if not 0 <= size <= files.MAX_FILE:
            return self._json(413,{'error':'Each file must be at most 8 GiB.'})
        if not self.server.transfer_upload.acquire(blocking=False):
            return self._json(409,{'error':'Other files are being added. Try again shortly.'})
        transfers = files.Transfers()
        directory = path = None
        try:
            if self.server.closing:
                raise ValueError('The Manager is closing.')
            with files.maintenance_gate():
                with self.server.transfer_lock:
                    active = set(self.server.transfer_paths)
                root = transfer_upload_storage(transfers)
                prune_transfer_uploads(root, active)
                key = uuid.uuid4().hex
                directory = root / key
                os.mkdir(directory, 0o700)
                path = directory / name
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as destination:
                    transfers.verify_space(destination.fileno(), size)
                    remaining = size
                    while remaining:
                        chunk = self.rfile.read(min(remaining, files.CHUNK))
                        if not chunk:
                            raise ValueError('The upload ended before the file was complete.')
                        destination.write(chunk)
                        remaining -= len(chunk)
                    destination.flush()
                    os.fsync(destination.fileno())
            with self.server.transfer_lock:
                self.server.transfer_paths[key] = path
                self.server.transfer_uploads[key] = directory
            self._json(200,{'files':[{'id':key,'name':name,'size':size}]})
        except (OSError, ValueError) as exc:
            if path is not None and directory is not None:
                remove_transfer_upload(path, directory)
            self._json(400,{'error':str(exc) or 'Could not add the dropped file.'})
        finally:
            self.server.transfer_upload.release()

    def do_POST(self):
        if not self._authorized():return self._json(403,{'error':'Unauthorized session'})
        parsed=urlparse(self.path)
        if parsed.path=='/api/update/upload':return self._upload_release(parsed)
        if parsed.path=='/api/file-transfer/upload':return self._upload_transfer(parsed)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':
            return self._json(415,{'error':'JSON required'})
        try:
            path=urlparse(self.path).path
            size=int(self.headers.get('Content-Length',0))
            limit=(1100000 if path in ('/api/backup/preview','/api/backup/restore') else
                   600000 if path in ('/api/actions/import','/api/profile/import') else 120000)
            if not 2<=size<=limit:return self._json(413,{'error':'Request too large'})
            def _reject_nonfinite(value):
                raise ValueError('Invalid non-finite number in JSON')
            data=json.loads(self.rfile.read(size).decode('utf-8'),parse_constant=_reject_nonfinite)
            if not isinstance(data,dict):raise ValueError('Invalid request data')
            path=urlparse(self.path).path
            if path=='/api/file-transfer':out=manage_file_transfer(self.server,data)
            elif path=='/api/components/activation':
                if data.get('confirmed') is not True:
                    raise ValueError('Confirm the component state change.')
                out=set_component_activation(data.get('feature'),data.get('enabled'))
            elif path=='/api/manager/settings':out=manager_preferences.save(data)
            elif path=='/api/manager/remote-setup':out=manager_preferences.save_remote_setup(data)
            elif path=='/api/pc-status':
                import pc_status
                out=pc_status.sample(data.get('metrics') is True,data.get('game') is True,data.get('artKey'))
            elif path=='/api/automation':
                import automation
                out=automation.manage(data)
            elif path=='/api/desktop':
                import desktop_tools
                out=desktop_tools.manage(data)
            elif path=='/api/manager/services':
                import service_maintenance
                unit,enabled = data.get('unit'),data.get('enabled')
                if unit not in service_maintenance.TOGGLE_UNITS or type(enabled) is not bool or data.get('confirmed') is not True:
                    raise ValueError('Confirm the change to a managed Bazzite Companion service.')
                feature = ('bcm-remote' if unit == bcm_paths.REMOTE_UNIT else
                           'keyboard-shortcuts' if unit in KEYBOARD_UNITS else 'controller-input')
                out=set_component_activation(feature,enabled)
            elif path=='/api/lan/remote':
                import remote_access
                operation=data.get('operation')
                if operation=='integrations':
                    import remote_integrations
                    out=remote_integrations.manage(data)
                elif operation=='automation-permission':
                    remote_access.set_device_permission(data.get('id'),data.get('enabled'),'automation')
                    out={}
                elif operation=='integrations-permission':
                    remote_access.set_device_permission(data.get('id'),data.get('enabled'),'integrations')
                    out={}
                elif operation=='enable':
                    with release_manager.installation_lock():
                        change_remote_https(data, enabled=True)
                    out=remote_access.public_settings()
                elif operation in ('disable-http','disable-https','disable-tailscale','connection-http','connection-https'):
                    interface = data.get('interface','')
                    if not isinstance(interface,str) or len(interface)>64:
                        raise ValueError('Choose a valid local network interface.')
                    if operation == 'disable-tailscale':
                        out=terminal_action([sys.executable,str(Path(__file__).resolve()),
                                             '--remote-connection',operation,'--network-interface',interface],
                                            'Change Remote connection',track_completion=True)
                    else:
                        select_remote_connection(operation,interface)
                        out=remote_access.public_settings()
                elif operation in ('connection-tailscale','reconfigure-tailscale'):
                    if operation == 'reconfigure-tailscale' and data.get('confirmed') is not True:
                        raise ValueError('Confirm signing this PC out of its current Tailscale account.')
                    require_connections_backend()
                    out=terminal_action([sys.executable,str(Path(__file__).resolve()),'--setup-tailscale',*(['--reconfigure-tailscale'] if operation=='reconfigure-tailscale' else [])],
                                        'Set up Remote on Tailscale',track_completion=True)
                elif operation in ('certificate-support','certificate-draft'):
                    require_connections_backend()
                    with _REMOTE_SETUP_LOCK:
                        if _REMOTE_SETUP.get('running'):
                            raise ValueError('HTTPS setup is already running.')
                        if operation=='certificate-draft':
                            if data.get('requested') is False or remote_acme.setup_draft().get('requested'):
                                out={'draft':remote_acme.save_setup_draft(data)}
                            else:
                                out={'draft':remote_acme.setup_draft()}
                        else:
                            draft=remote_acme.save_setup_draft({**data,'requested':True})
                            support=remote_acme.status()
                            if support['state']=='missing':
                                out=terminal_action([sys.executable,str(CORE_INSTALLER),'--certificate-support'],
                                                    'Install Remote certificate support',track_completion=True)
                            else:
                                out={'support':support,'draft':draft}
                elif operation=='provision':
                    out=start_remote_setup(data)
                elif operation=='invite':
                    require_connections_backend()
                    with self.server.invite_lock:
                        if self.server.closing:
                            raise ValueError('The Manager is closing.')
                        kind = data.get('connection')
                        config = remote_access.connection(kind)
                        if connection_statuses({kind:config})['status'].get(kind,{}).get('state') != 'Active':
                            raise ValueError('Choose an active connection for pairing.')
                        if not file_transfer_ready():
                            data.pop('file-transfer',None)
                        if not has_scripts(BIN,'clipboard'):
                            data['clipboard']=False
                        if not has_scripts(BIN,'remote-input'):
                            data['remote-input']=False
                        out=remote_access.invite(data,owner=self.server.secret,config=config)
                        self.server.created_invite=True
                elif operation=='cancel-invite':
                    remote_access.cancel_invite(data.get('code'))
                    out={}
                elif operation=='revoke':
                    remote_access.revoke(data.get('id'))
                    import file_transfer
                    file_transfer.Transfers().cleanup()
                    out=remote_access.public_settings()
                elif operation=='file-transfer-permission':
                    if data.get('enabled') is True and not file_transfer_ready():
                        raise ValueError('Install or update Remote to use File Transfer.')
                    remote_access.set_device_permission(data.get('id'),data.get('enabled'),'file-transfer')
                    import file_transfer
                    file_transfer.Transfers().cleanup()
                    out={}
                elif operation=='remote-input-permission':
                    if data.get('enabled') is True and not has_scripts(BIN,'remote-input'):
                        raise ValueError('Install the Remote Input component to enable this permission.')
                    remote_access.set_device_permission(data.get('id'),data.get('enabled'),'remote-input')
                    out={}
                elif operation=='streaming-permission':
                    remote_access.streaming_permission(data.get('id'),data.get('enabled'))
                    out={}
                elif operation in ('streaming-configure','streaming-restart','streaming-stop',
                                   'streaming-encoder','streaming-settings','streaming-defaults'):
                    import remote_streaming
                    with release_manager.installation_lock():
                        if operation=='streaming-stop':
                            remote_streaming.stop_and_restore()
                            out=remote_streaming.service_status()
                        elif operation=='streaming-encoder':
                            out=remote_streaming.set_encoder(data.get('encoder'))
                        elif operation=='streaming-settings':
                            out=remote_streaming.set_preferences(data.get('settings'))
                        elif operation=='streaming-defaults':
                            out=remote_streaming.restore_defaults()
                        else:
                            if operation=='streaming-configure':
                                remote_streaming.require_capture_idle()
                            if operation=='streaming-restart':
                                remote_streaming.stop()
                            out=remote_streaming.configure(data.get('username',''),data.get('password',''),
                                                         data.get('port',remote_streaming.SUNSHINE_PORT))
                else: raise ValueError('Unknown Remote operation')
            elif path=='/api/lan/wake':out=lan_wake_change(data.get('id'),data.get('action'))
            elif path=='/api/profile/import':out=import_portable_profile(data.get('section'),data.get('document'))
            elif path=='/api/screens/save':out=save_screens(data['doc'], data.get('baseline'))
            elif path=='/api/screens/preview':
                require_component_enabled('display-hdr')
                out=screen_preview(data['name'],data.get('doc'))
            elif path=='/api/screens/audio/test':
                require_component_enabled('system-audio')
                out=screen_test_audio(data['name'],data.get('doc'))
            elif path=='/api/screens/apply':
                require_component_enabled('display-hdr')
                out=apply_screen(data['name'],data.get('confirmed'))
            elif path=='/api/screens/status':out={'output':script_check([str(BIN/'display-ssh'),'-o'],15)['output']} if (BIN/'display-ssh').exists() else {'output':'Toolkit is not installed'}
            elif path=='/api/controller/save':
                sync = data.get('sync',controller_sync_preference()) is True
                with controller_config_lock():
                    out=(save_controller_synchronized(data['which'],data['bindings'])
                         if sync and not data.get('newAction')
                         else save_controller(data['which'],data['bindings'],data.get('newAction')))
                    save_controller_sync_preference(sync)
            elif path=='/api/sleep-timer':
                out=(cancel_sleep_timer() if data.get('cancel') is True
                     else start_sleep_timer(data.get('minutes')))
            elif path=='/api/controller/preference':out=set_preferred_controller(data.get('which'))
            elif path=='/api/controller/wake':out=wake_change(data.get('id'),data.get('action'),data.get('confirmed'),data.get('interval'))
            elif path=='/api/controller/wake/dependencies':out=wake_install_dependencies()
            elif path=='/api/controller/wake/session':out=set_wake_switch(data.get('enabled'),data.get('confirmed'))
            elif path=='/api/controller/wake/device':out=wake_device_action(data.get('id'),data.get('action'),data.get('enabled'),data.get('name'),data.get('confirmed'))
            elif path=='/api/controller/audio':out=controller_audio_action(data.get('id'),data.get('enabled'))
            elif path=='/api/controller/defaults':out=restore_default_controllers(data.get('confirmed'))
            elif path=='/api/controller/test':out=test_controller(data['which'],data.get('seconds',30))
            elif path=='/api/hotkeys/save':out=save_hotkeys(data['hotkeys'])
            elif path=='/api/hotkeys/defaults':out=restore_default_keyboard(data.get('confirmed'))
            elif path=='/api/actions/register':out=register_custom_action(data.get('slug',''),data.get('script',''),data.get('args',[]),data.get('category','custom'))
            elif path=='/api/actions/import':out=import_custom_action(data.get('slug',''),data.get('filename',''),data.get('content_b64',''),data.get('args',[]),data.get('category','custom'))
            elif path=='/api/actions/delete':out=delete_custom_action(str(data.get('action','')))
            elif path=='/api/aliases/save':out=save_alias_settings(data.get('doc'))
            elif path=='/api/aliases/defaults':out=restore_default_aliases(data.get('confirmed'))
            elif path=='/api/reference/pdf':
                import base64
                selected=select_reference_sections(shortcut_reference(),data.get('sections'))
                slug='-'.join(s['id'] for s in selected['sections'])
                out={'base64':base64.b64encode(reference_pdf(selected)).decode('ascii'),
                     'filename':'bcm-'+slug+'.pdf'}
            elif path=='/api/services/restart':out=restart_all_managed_services()
            elif path=='/api/install/uninstall/preview':
                out=selective_remove_preview(data.get('components'),data.get('choice'))
                self.server.selected_removal_token=secrets.token_urlsafe(24)
                self.server.selected_removal_components=out['selection']
                self.server.selected_removal_choice=out['choice']
                self.server.selected_removal_created=time.monotonic()
                out['removalToken']=self.server.selected_removal_token
            elif path=='/api/install/uninstall/start':
                # A preview is optional. Never trust an earlier preview: the
                # actual operation independently rebuilds the removal plan.
                # A supplied preview token must still match the same selection.
                token=data.get('removalToken')
                if token is not None and (not getattr(self.server,'selected_removal_token',None) or
                    token!=self.server.selected_removal_token or
                    sorted(data.get('components') or [])!=self.server.selected_removal_components or
                    data.get('choice')!=self.server.selected_removal_choice or
                    time.monotonic()-self.server.selected_removal_created>600):
                    raise ValueError('Selection changed since the removal preview. Preview again or remove without a preview.')
                out=selective_remove_start(data.get('components'),data.get('choice'),data.get('confirmed'))
                self.server.selected_removal_token=None
            elif path=='/api/install/preview':out=install_preview(data['components'],data['choice'])
            elif path=='/api/install/start':out=install_start(data['components'],data['choice'],data.get('confirmed'),data.get('preferredController'))
            elif path=='/api/install/all':out=install_all(data.get('confirmed') is True)
            elif path=='/api/launcher/install':out=install_kde_launcher()
            elif path=='/api/launcher/refresh':out=release_manager.refresh_kde_menu()
            elif path=='/api/update/self':out=start_self_update(self.server,data.get('confirmed'))
            elif path=='/api/update/start':out=start_release_update(self.server,data.get('token'),data.get('confirmed'))
            elif path=='/api/diagnose':out=diagnose()
            elif path=='/api/diagnostics/bug-report/open':out=open_bug_report(data)
            elif path=='/api/backup/preview':
                import config_backup
                out=config_backup.preview_backup(sys.modules[__name__],data.get('document'))
            elif path=='/api/backup/restore':
                import config_backup
                out=config_backup.restore_prepared(sys.modules[__name__],data.get('document'),confirmed=data.get('confirmed') is True)
            elif path=='/api/action-favorites':out=toggle_action_favorite(data['action'],data['enabled'])
            elif path=='/api/actions-test/preview':out=preview_test_action(data['action'],data.get('text',''))
            elif path=='/api/actions-test/run':out=run_test_action(data['action'],data.get('text',''),data.get('confirmed'),data.get('confirmation'))
            elif path=='/api/actions-test/command/preview':out=preview_typed_action(data.get('command',''))
            elif path=='/api/actions-test/command/run':out=run_typed_action(data.get('command',''),data.get('confirmed'),data.get('confirmation'))
            elif path=='/api/reset/preview':
                mode=data.get('mode','reset')
                remove_dependencies=data.get('removeDependencies') is True
                out=reset_preview(mode,remove_dependencies)
                self.server.reset_token=secrets.token_urlsafe(24)
                self.server.reset_mode=mode
                self.server.reset_dependencies=remove_dependencies
                self.server.reset_created=time.monotonic()
                out['resetToken']=self.server.reset_token
            elif path=='/api/reset/start':
                mode=data.get('mode')
                remove_dependencies=data.get('removeDependencies') is True
                if (data.get('resetToken') != getattr(self.server,'reset_token',None) or
                    not getattr(self.server,'reset_token',None) or
                    mode!=getattr(self.server,'reset_mode',None) or
                    remove_dependencies!=getattr(self.server,'reset_dependencies',False) or
                    time.monotonic()-getattr(self.server,'reset_created',0)>600):
                    raise ValueError('Start with a fresh preview for the selected cleanup mode')
                required={'uninstall':'UNINSTALL','complete':'CLEANUP','reset':'RESET'}[mode]
                if data.get('confirmation')!=required or data.get('confirmed') is not True:
                    raise ValueError('Type '+required+' and confirm irreversible cleanup')
                self.server.reset_token=None
                out=reset_start(mode,True,remove_dependencies)
            elif path=='/api/reset/retry':out=reset_retry_start(data.get('confirmed'))
            elif path=='/api/system/reboot':out=system_reboot(data.get('confirmed'))
            elif path=='/api/document':out=open_document(data['key'])
            elif path=='/api/lan/remote/hostname':out=remote_acme.preview(data)
            elif path=='/api/lan/remote/agreement':
                if not webbrowser.open(remote_acme.AGREEMENT_URL,new=2):
                    raise ValueError('Could not open your browser. Copy the agreement link and open it there.')
                out={}
            elif path=='/api/lan/remote/tailnet-dns':
                import remote_tailscale
                if not webbrowser.open(remote_tailscale.CONSOLE,new=2):
                    raise ValueError('Could not open your browser. Copy the Tailnet DNS settings link and open it there.')
                out={}
            elif path=='/api/stop':
                out={'message':'Manager shutting down.'}
            else:return self._json(404,{'error':'Unknown operation'})
            self._json(200,out)
            if path == '/api/stop':
                self.server.stop_requested=True
                threading.Thread(target=self.server.shutdown,daemon=True).start()
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, json.JSONDecodeError) as e:
            self._json(400,{'error':str(e)})
        except Exception as e:
            self._json(500,{'error':'Internal error: '+type(e).__name__})


class LocalServer(ThreadingHTTPServer):
    """Bound concurrent GUI requests to avoid unbounded thread growth."""
    daemon_threads = True
    block_on_close = False
    request_queue_size = 16

    def __init__(self, *args, **kwargs):
        self._slots = threading.BoundedSemaphore(12)
        self.invite_lock = threading.Lock()
        self.closing = False
        self.created_invite = False
        self.choose_transfer_files = external_transfer_picker
        self.transfer_picker = threading.Lock()
        self.transfer_lock = threading.Lock()
        self.transfer_send = threading.BoundedSemaphore(2)
        self.transfer_upload = threading.BoundedSemaphore(2)
        self.transfer_paths = {}
        self.transfer_uploads = {}
        self._changes = None
        self._changes_lock = threading.Lock()
        super().__init__(*args, **kwargs)

    def change_watcher(self):
        with self._changes_lock:
            if self._changes is None and not self.closing:
                from remote_sync import ConfigurationChanges
                try:
                    self._changes = ConfigurationChanges(local=True)
                except OSError:
                    return None
            return self._changes

    def server_close(self):
        with self._changes_lock:
            self.closing = True
            if self._changes is not None:
                self._changes.close()
        super().server_close()

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


@contextmanager
def _serve_desktop_window(http):
    server_thread = threading.Thread(target=http.serve_forever, kwargs={'poll_interval': 0.2}, daemon=True)
    server_thread.start()
    try:
        yield
    finally:
        http.shutdown()
        server_thread.join()


def _run_qt_dedicated_window(http, url):
    """Open Bazzite Companion in a native Qt6 (PySide6 / PyQt6) desktop window."""
    try:
        from PySide6.QtCore import QTimer, QUrl
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow
        from PySide6.QtWebEngineCore import QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView
    except ImportError:
        from PyQt6.QtCore import QTimer, QUrl  # type: ignore
        from PyQt6.QtGui import QIcon  # type: ignore
        from PyQt6.QtWidgets import QApplication, QFileDialog, QMainWindow  # type: ignore
        from PyQt6.QtWebEngineCore import QWebEngineSettings  # type: ignore
        from PyQt6.QtWebEngineWidgets import QWebEngineView  # type: ignore

    qt_argv = [sys.argv[0]]
    app = QApplication.instance() or QApplication(qt_argv)
    app.setApplicationName('Bazzite Companion Manager')
    app.setApplicationDisplayName('Manager')
    if hasattr(app, 'setDesktopFileName'):
        app.setDesktopFileName(release_manager.WINDOW_CLASS)
    icon_file = Path(__file__).resolve().parent / 'assets/bcm-icon.png'
    if icon_file.is_file():
        app.setWindowIcon(QIcon(str(icon_file)))

    win = QMainWindow()
    win.setWindowTitle(f'Manager {APP_VERSION_LABEL}')
    if icon_file.is_file():
        win.setWindowIcon(QIcon(str(icon_file)))
    screen = app.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        minimum, (w,h) = manager_preferences.window_size(avail.width(),avail.height())
        win.setMinimumSize(*minimum)
        win.resize(w,h)
        win.move(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2)
    else:
        win.setMinimumSize(manager_preferences.MIN_WIDTH,manager_preferences.MIN_HEIGHT)
        win.resize(1280,840)

    view = QWebEngineView(win)
    view.page().setBackgroundColor(app.palette().window().color())
    settings = view.settings()
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)

    def on_download(download):
        suggested = download.downloadFileName() or 'bcm'
        downloads_dir = HOME / 'Downloads'
        base_dir = downloads_dir if downloads_dir.is_dir() else HOME
        chosen, _ = QFileDialog.getSaveFileName(win, 'Save File', str(base_dir / suggested))
        if chosen:
            target = Path(chosen)
            download.setDownloadDirectory(str(target.parent))
            download.setDownloadFileName(target.name)
            download.accept()
        else:
            download.cancel()

    view.page().profile().downloadRequested.connect(on_download)
    win.setCentralWidget(view)

    picker_request = queue.Queue()

    def choose_transfer_files(folder):
        result = queue.Queue(1)
        picker_request.put((folder, result))
        return result.get(timeout=300)

    http.choose_transfer_files = choose_transfer_files
    stop_timer = QTimer(win)
    def check_server_stopped():
        try:
            folder, result = picker_request.get_nowait()
        except queue.Empty:
            pass
        else:
            if folder:
                path = QFileDialog.getExistingDirectory(win, 'Choose a receive folder')
                paths = [path] if path else []
            else:
                paths, _ = QFileDialog.getOpenFileNames(win, 'Choose files to send')
            result.put(paths)
        if getattr(http, 'stop_requested', False):
            stop_timer.stop()
            win.close()
            app.quit()
    stop_timer.timeout.connect(check_server_stopped)
    stop_timer.start(150)

    with _serve_desktop_window(http):
        view.load(QUrl(url))
        win.showMaximized() if manager_preferences.settings()['startMaximized'] else win.show()
        app.exec()
    return True


def _run_webkit_desktop_window(http, url):
    """Use GTK WebKit for native tray integration and application activation."""
    import gi

    gi.require_version('Gtk', '4.0')
    gi.require_version('WebKit', '6.0')
    gi.require_version('Gdk', '4.0')
    from gi.repository import GLib

    # GDK uses the program name as the Wayland app ID without a D-Bus ID.
    # Match the existing KDE desktop entry, including already pinned launchers.
    GLib.set_prgname(release_manager.WINDOW_CLASS)
    GLib.set_application_name('Manager')
    from gi.repository import Gdk, Gio, Gtk, WebKit

    if not Gtk.init_check():
        return False
    app = Gtk.Application(application_id=bcm_paths.APP_ID,flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    import desktop_tools
    desktop_session = desktop_tools.plasma_session()
    login_start = getattr(http,'login',False)
    # The user bus can outlive Plasma. Release the application ID when the
    # compositor or the graphical session that owns this window disappears.
    Gdk.Display.get_default().connect('closed',lambda *_: app.quit())
    if desktop_session:
        try:
            system_bus = Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
            system_bus.signal_subscribe('org.freedesktop.login1','org.freedesktop.login1.Manager',
                'SessionRemoved','/org/freedesktop/login1',desktop_session,Gio.DBusSignalFlags.NONE,
                lambda *_: app.quit())
        except GLib.Error:
            pass
    session = WebKit.NetworkSession.new_ephemeral()
    view = WebKit.WebView(network_session=session)
    view.get_settings().set_javascript_can_access_clipboard(True)

    def choose_download_destination(download, suggested_name):
        downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        folder = Path(downloads) if downloads else HOME
        dialog = Gtk.FileChooserDialog(title='Save File', modal=True,
                                       transient_for=app.get_active_window(),
                                       destroy_with_parent=True,
                                       action=Gtk.FileChooserAction.SAVE)
        dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
        dialog.add_button('Save', Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        dialog.set_current_folder(Gio.File.new_for_path(str(folder if folder.is_dir() else HOME)))
        dialog.set_current_name(suggested_name)

        def finish_save(chooser, response):
            selected = chooser.get_file() if response == Gtk.ResponseType.ACCEPT else None
            destination = selected.get_path() if selected else None
            chooser.destroy()
            if destination:
                download.set_allow_overwrite(True)
                download.set_destination(destination)
            else:
                download.cancel()

        dialog.connect('response', finish_save)
        dialog.present()
        return True

    def on_download(_session, download):
        download.connect('decide-destination', choose_download_destination)

    session.connect('download-started', on_download)

    def choose_transfer_files(folder):
        paths = queue.Queue(1)

        def open_picker():
            dialog = Gtk.FileChooserDialog(
                title='Choose a receive folder' if folder else 'Choose files to send',
                modal=True, transient_for=app.get_active_window(), destroy_with_parent=True,
                action=Gtk.FileChooserAction.SELECT_FOLDER if folder else Gtk.FileChooserAction.OPEN)
            dialog.set_select_multiple(not folder)
            dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
            dialog.add_button('Choose', Gtk.ResponseType.ACCEPT)

            def finish(chooser, response):
                selected = []
                if response == Gtk.ResponseType.ACCEPT:
                    model = chooser.get_files()
                    selected = [model.get_item(i).get_path() for i in range(model.get_n_items())]
                chooser.destroy()
                paths.put([path for path in selected if path])

            dialog.connect('response', finish)
            dialog.present()
            return GLib.SOURCE_REMOVE

        GLib.idle_add(open_picker)
        return paths.get(timeout=300)

    http.choose_transfer_files = choose_transfer_files

    def activate(application):
        if application.get_windows():
            application.get_windows()[0].present()
            return
        window = Gtk.ApplicationWindow(application=application,
                                       title=f'Manager {APP_VERSION_LABEL}')
        icon = Path(__file__).resolve().parent/'assets/bcm-icon.png'
        if icon.is_file():
            theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
            theme.add_search_path(str(icon.parent))
            installed = release_manager.installed_icon_identity()
            window.set_icon_name(installed[0] if installed and installed[1].is_file() else icon.stem)
        # Keep the D-Bus singleton ID independent of KDE's desktop file basename.
        if 'Wayland' in type(window.get_display()).__name__:
            gi.require_version('GdkWayland','4.0')
            from gi.repository import GdkWayland
            window.connect_after('map',lambda win: GdkWayland.WaylandToplevel.set_application_id(
                win.get_surface(),release_manager.WINDOW_CLASS))
        monitor = Gdk.Display.get_default().get_monitors().get_item(0)
        workarea = getattr(monitor,'get_workarea',None)
        geometry = workarea() if workarea else monitor.get_geometry() if monitor else None
        minimum, initial = manager_preferences.window_size(
            geometry.width if geometry else 1440,geometry.height if geometry else 960)
        window.set_size_request(*minimum)
        window.set_default_size(*initial)
        window.set_child(view)
        view.load_uri(url)
        if manager_preferences.settings()['startMaximized']:
            window.maximize()
        def show(page):
            window.present()
            if page:
                view.evaluate_javascript('tab('+json.dumps(page)+')',-1,None,None,None,None)
        try:
            import desktop_tools
            tray = desktop_tools.Tray(application.get_dbus_connection(),show,application.quit,icon)
            def closing(*_):
                if tray.ready and desktop_tools.settings()['closeToTray']:
                    window.hide()
                    return True
                return False
            window.connect('close-request',closing)
        except Exception:
            pass
        if login_start and desktop_tools.settings()['minimized']:
            # Plasma may register its StatusNotifier host after autostart.
            # Tray observes the host registration without showing a window.
            # The normal launcher still activates this application.
            return
        window.present()

    def check_server_stopped():
        if getattr(http, 'stop_requested', False):
            app.quit()
        return GLib.SOURCE_CONTINUE

    def command_line(application,command):
        import desktop_tools
        args = command.get_arguments()[1:]
        existing = bool(application.get_windows())
        if existing and args and args[0]=='login':
            return 0
        application.activate()
        if existing and args and args[0] in desktop_tools.PAGES:
            view.evaluate_javascript('tab('+json.dumps(args[0])+')',-1,None,None,None,None)
        return 0

    app.connect('command-line',command_line)
    app.connect('activate', activate)
    timer = GLib.timeout_add(150, check_server_stopped)
    try:
        with _serve_desktop_window(http):
            return app.run(['manager','login' if login_start else url.partition('#')[2]]) == 0
    finally:
        GLib.source_remove(timer)


def _run_app_mode_browser_window(http, url):
    """Use a separate browser window when the embedded engines are unavailable."""
    profile_dir = bcm_paths.cache_dir(HOME)/'window-profile'
    profile_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    common_flags = [
        f'--app={url}',
        f'--class={release_manager.WINDOW_CLASS}',
        f'--user-data-dir={profile_dir}',
        '--no-first-run',
        '--no-default-browser-check',
        '--window-size=1320,860',
    ]
    if manager_preferences.settings()['startMaximized']:
        common_flags.append('--start-maximized')
    if os.environ.get('DISPLAY'):
        # Flatpak's Wayland identity may group this window under the browser.
        common_flags.append('--ozone-platform=x11')
    candidates = []
    for binary in ('chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable', 'brave-browser', 'microsoft-edge'):
        found = shutil.which(binary)
        if found:
            candidates.append([found, *common_flags])
    if shutil.which('flatpak'):
        for app_id in ('com.google.Chrome', 'com.brave.Browser', 'org.chromium.Chromium', 'com.microsoft.Edge'):
            chk = subprocess.run(['flatpak', 'info', app_id], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if chk.returncode == 0:
                candidates.append(['flatpak', 'run', app_id, *common_flags])
    if not candidates:
        return False
    with _serve_desktop_window(http):
        proc = subprocess.Popen(candidates[0], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            while proc.poll() is None and not getattr(http, 'stop_requested', False):
                time.sleep(0.25)
        finally:
            if proc.poll() is None:
                proc.terminate()
    return True


def _launch_dedicated_window(http, url):
    if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        return False
    import desktop_tools
    launchers = (_run_webkit_desktop_window,) if getattr(http,'login',False) and desktop_tools.settings()['minimized'] else (
        _run_webkit_desktop_window, _run_qt_dedicated_window, _run_app_mode_browser_window)
    for launch_window in launchers:
        try:
            if launch_window(http, url):
                return True
        except Exception:
            continue
    return False


def inherit_update_report():
    descriptor = os.environ.pop('BCM_UPDATE_REPORT_FD', '')
    if not descriptor.isdecimal():
        return None
    try:
        with os.fdopen(int(descriptor), 'rb') as report:
            result = json.loads(report.read(200_000))
        if isinstance(result,dict) and result.get('expires',0) > time.time():
            return result
    except (OSError,ValueError,TypeError):
        pass
    return None


def restart_installed_manager(http,dedicated_window):
    command=[sys.executable,str(release_manager.APP_FILE)]
    environment=os.environ.copy()
    descriptors=[]
    with ExitStack() as stack:
        if http.update_report:
            report=stack.enter_context(tempfile.TemporaryFile())
            report.write(json.dumps(http.update_report,ensure_ascii=False).encode())
            report.seek(0)
            environment['BCM_UPDATE_REPORT_FD']=str(report.fileno())
            descriptors.append(report.fileno())
        if not dedicated_window:
            # Keep the existing browser tab connected to the same loopback origin.
            read_fd,write_fd=os.pipe()
            stack.callback(os.close,read_fd)
            with os.fdopen(write_fd,'wb') as stream:
                stream.write(http.secret.encode('ascii'))
            descriptors.append(read_fd)
            command.extend(['--no-browser','--port',str(http.server_port),'--restart-fd',str(read_fd)])
        subprocess.Popen(command,pass_fds=descriptors,env=environment,
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         start_new_session=True)


def serve(no_browser=False, port=0, restart_fd=-1, force_browser=False, page='',login=False):
    addr=('127.0.0.1', port)
    http=LocalServer(addr,Handler)
    http.login=login
    http.secret=secrets.token_urlsafe(32)
    if restart_fd >= 0:
        # The token is inherited through a one-time, private pipe rather than
        # exposed on the process command line or saved in a persistent file.
        try:
            inherited=os.read(restart_fd,128).decode('ascii')
        finally:
            os.close(restart_fd)
        if not re.fullmatch(r'[A-Za-z0-9_-]{24,80}',inherited):
            raise ValueError('Invalid Manager update handoff token')
        http.secret=inherited
    http.update_lock=threading.Lock()
    http.pending_update=None
    http.update_job_token=None
    http.update_report=inherit_update_report()
    http.restart_after_shutdown=False
    http.stop_requested=False
    try:
        with controller_config_lock():
            ALIASES.sync_aliases()
    except (OSError,ValueError):
        pass
    try:
        reconcile_after_reboot()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    cache=bcm_paths.cache_dir(HOME)
    cache.mkdir(parents=True,exist_ok=True)
    http.update_dir=Path(tempfile.mkdtemp(prefix='staging-',dir=cache))
    http.update_dir.chmod(0o700)
    url=f'http://127.0.0.1:{http.server_port}/?token={http.secret}'
    if page:
        url += '#'+page
    if no_browser and restart_fd < 0 and sys.stdout.isatty():
        print('Manager - local interface: '+url,flush=True)
    else:
        print(f'Manager listening on 127.0.0.1:{http.server_port}',flush=True)
    dedicated_window=False
    try:
        if not no_browser and not force_browser:
            dedicated_window=_launch_dedicated_window(http,url)
        if not dedicated_window:
            if login:
                return
            if not no_browser:
                threading.Timer(0.6,lambda:webbrowser.open(url)).start()
            http.serve_forever(poll_interval=.2)
    except KeyboardInterrupt:pass
    finally:
        http.server_close()
        with http.invite_lock:
            http.closing=True
            if http.created_invite:
                import remote_access
                try:
                    remote_access.clear_invite('owner',http.secret)
                except (OSError,ValueError):
                    pass
        shutil.rmtree(http.update_dir,ignore_errors=True)
        if http.restart_after_shutdown and release_manager.APP_FILE.is_file():
            restart_installed_manager(http,dedicated_window)


if __name__=='__main__':
    # Share the extracted Manager with lazy backend imports in a PYZ launch.
    # Importing it a second time from the archive cannot open the bundled toolkit paths.
    sys.modules['manager'] = sys.modules[__name__]
    ap=argparse.ArgumentParser(description='Portable Manager')
    ap.add_argument('--set-preferred-controller',choices=CONTROLLER_KINDS,help=argparse.SUPPRESS)
    import desktop_tools
    ap.add_argument('--page',choices=desktop_tools.PAGES,default=None,help=argparse.SUPPRESS)
    ap.add_argument('--login',action='store_true',help=argparse.SUPPRESS)
    ap.add_argument('--no-browser',action='store_true')
    ap.add_argument('--browser',action='store_true',help='Open in the system web browser instead of the dedicated desktop window')
    ap.add_argument('--update',action='store_true',help='Update the installed KDE application and all installed components from this package')
    ap.add_argument('--port',type=int,default=0)
    ap.add_argument('--restart-fd',type=int,default=-1,help=argparse.SUPPRESS)
    ap.add_argument('--setup-tailscale',action='store_true',help=argparse.SUPPRESS)
    ap.add_argument('--reconfigure-tailscale',action='store_true',help=argparse.SUPPRESS)
    ap.add_argument('--remote-connection',choices=['disable-http','disable-https','disable-tailscale','connection-http','connection-https'],help=argparse.SUPPRESS)
    ap.add_argument('--network-interface',default='',help=argparse.SUPPRESS)
    args=ap.parse_args()
    if args.setup_tailscale:
        try:
            configure_tailscale(reconfigure=args.reconfigure_tailscale)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(str(error),file=sys.stderr)
            raise SystemExit(1)
    elif args.remote_connection:
        try:
            select_remote_connection(args.remote_connection,args.network_interface,interactive=True)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            print(str(error),file=sys.stderr)
            raise SystemExit(1)
    elif args.set_preferred_controller:
        set_preferred_controller(args.set_preferred_controller)
    elif args.update:
        source=os.environ.get('BCM_SOURCE_PYZ','')
        if not source or not Path(source).is_file():
            raise SystemExit('Run --update from the Bazzite Companion .pyz package.')
        raise SystemExit(update_install.apply(Path(source),'manager'))
    else:
        if args.login:
            prefs=desktop_tools.settings()
            if not prefs['autostart'] or not desktop_tools.plasma_session():
                raise SystemExit(0)
        if desktop_tools.settings()['autostart'] and release_manager.APP_FILE.is_file():
            try:
                desktop_tools.startup(True)
            except (OSError,ValueError):
                pass
        serve(no_browser=args.no_browser,port=args.port,restart_fd=args.restart_fd,force_browser=args.browser,page=args.page,login=args.login)
