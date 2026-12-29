"""Manage the optional local Sunshine and Moonlight Web Stream integration."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection, HTTPException, HTTPSConnection
import ipaddress
import json
import math
import os
from pathlib import Path

import bcm_log
import bcm_paths
import host_dependencies
import platform
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import tarfile
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from host_dependencies import PORTABLE, SUNSHINE_VERSION
import release_manager as release
import remote_access as access
import remote_layout
import kwin_virtual
from streaming_provider import (APP_ID, ARTIFACT, ARTIFACTS, BRIDGE_ASSETS, BRIDGE_VERSION, EXTERNAL_UNITS, HOME,
                                NATIVE, ROOT, SETTINGS, SUNSHINE_ASSETS, BRIDGE_CONFIG, active, command,
                                download_verified, provider, settings)

HOST_UNIT = 'bcm-remote-sunshine.service'
BRIDGE_UNIT = bcm_paths.REMOTE_STREAMING_UNIT
PREFIX = '/bcm-streaming/'
WEBRTC = 'api/host/stream/webrtc'
BRIDGE_PORT = 48765
MEDIA_PORTS = (48950, 48955)
SUNSHINE_PORT = 47989
LEASE_SECONDS = 55
BACKGROUND_LEASE_SECONDS = 120
GPU_VENDORS = {'0x1002': 'AMD', '0x10de': 'NVIDIA', '0x8086': 'Intel'}
GPU_PRIORITY = {'NVIDIA': 3, 'AMD': 2, 'Intel': 1}
REQUIRED_COMMANDS = host_dependencies.STREAMING_REQUIRED_COMMANDS
ENCODERS = ('auto', 'nvenc', 'vaapi', 'vulkan', 'software')
ENCODER_LABELS = {'auto': 'Automatic', 'nvenc': 'NVIDIA NVENC', 'vaapi': 'VAAPI',
                  'vulkan': 'Vulkan', 'software': 'Software (CPU)'}
CAPTURE_METHODS = ('auto', 'kms', 'kwin', 'x11', 'wlr', 'portal', 'nvfbc')
CAPTURE_LABELS = {'auto': 'Automatic', 'kms': 'KMS (DRM)', 'kwin': 'KWin ScreenCast',
                  'x11': 'X11', 'wlr': 'wlroots', 'portal': 'XDG Portal', 'nvfbc': 'NvFBC'}
SOFTWARE_PRESETS = ('ultrafast', 'superfast', 'veryfast', 'faster', 'fast',
                    'medium', 'slow', 'slower', 'veryslow')
SOFTWARE_TUNES = ('film', 'animation', 'grain', 'stillimage', 'fastdecode', 'zerolatency')
NVENC_TWOPASS = ('disabled', 'quarter_res', 'full_res')
VAAPI_QUALITIES = ('auto', 'speed', 'balanced', 'quality')
VAAPI_RCS = ('auto', 'avbr', 'vbr', 'cbr', 'cqp', 'icq', 'qvbr')
VK_TUNES = ('auto', 'hq', 'll', 'ull')
VK_RC_MODES = ('auto', 'cqp', 'cbr', 'vbr')
VK_TUNE_VALUES = {'auto': '0', 'hq': '1', 'll': '2', 'ull': '3'}
VK_RC_VALUES = {'auto': '0', 'cqp': '1', 'cbr': '2', 'vbr': '4'}
PREFERENCE_DEFAULTS = {
    'encoder': 'auto',
    'adapter_name': 'auto',
    'capture': 'auto',
    'hevc_mode': 0,
    'av1_mode': 0,
    'qp': 28,
    'min_threads': 2,
    'fec_percentage': 20,
    'lan_encryption_mode': 0,
    'sw_preset': 'superfast',
    'sw_tune': 'zerolatency',
    'nvenc_preset': 1,
    'nvenc_twopass': 'quarter_res',
    'nvenc_spatial_aq': False,
    'nvenc_vbv_increase': 0,
    'nvenc_h264_cavlc': False,
    'vaapi_quality': 'auto',
    'vaapi_rc': 'auto',
    'vaapi_blbrc': False,
    'vaapi_strict_rc_buffer': False,
    'vk_tune': 'll',
    'vk_rc_mode': 'cbr',
}
PREFERENCE_KEYS = tuple(PREFERENCE_DEFAULTS)
PREFERENCE_LABELS = {
    'encoder': 'video encoder', 'adapter_name': 'graphics adapter',
    'capture': 'capture method', 'hevc_mode': 'HEVC mode', 'av1_mode': 'AV1 mode',
    'qp': 'quantization parameter', 'min_threads': 'minimum CPU thread count',
    'fec_percentage': 'FEC percentage', 'lan_encryption_mode': 'LAN encryption mode',
    'sw_preset': 'software preset', 'sw_tune': 'software tuning',
    'nvenc_preset': 'NVENC preset', 'nvenc_twopass': 'NVENC two-pass mode',
    'nvenc_spatial_aq': 'NVENC spatial AQ', 'nvenc_vbv_increase': 'NVENC VBV increase',
    'nvenc_h264_cavlc': 'NVENC H.264 CAVLC', 'vaapi_quality': 'VAAPI quality',
    'vaapi_rc': 'VAAPI rate control', 'vaapi_blbrc': 'VAAPI block-level bitrate control',
    'vaapi_strict_rc_buffer': 'VAAPI strict bitrate buffer',
    'vk_tune': 'Vulkan tuning', 'vk_rc_mode': 'Vulkan rate control',
}
DRM_SYSFS = Path('/sys/class/drm')
DRI_DEVICE_DIR = Path('/dev/dri')
NVIDIA_MODULE = Path('/sys/module/nvidia')
HDR_NOTE = ('Linux Sunshine advertises 10-bit HDR through HEVC or AV1 Main10 modes. '
            'HDR also depends on the client, codec and active session; Bazzite Companion Remote requests SDR.')
STATIC = re.compile(r'(?:stream\.html|config\.js|stream\.js|common\.js|[0-9]+\.js|moonlight\.svg|[a-f0-9]{20}\.(?:js|png|svg|wasm))')
STREAM = re.compile(WEBRTC + r'/[0-9]{1,10}')
COOKIE_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')


def successful(*args, timeout=20):
    try:
        result = command(*args, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f'{Path(args[0]).name} did not complete.') from error
    if result.returncode:
        raise ValueError(f'{Path(args[0]).name} failed (exit {result.returncode}).')
    return result.stdout.strip()


def start_unit(unit, argv, *, cwd=None, variables=()):
    if active(unit):
        return
    options = ['--unit='+unit, '--collect', '--quiet', '-p', 'UMask=0077', '-p', 'TimeoutStopSec=10s']
    options.extend('--setenv='+value for value in variables)
    if cwd is not None:
        options.append('--working-directory='+str(cwd))
    successful('systemd-run', '--user', *options, '--', *map(str, argv))


def default_preferences():
    return dict(PREFERENCE_DEFAULTS)


def _choice_preference(key, value, allowed):
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f'Choose a supported {PREFERENCE_LABELS.get(key, key)} option.')
    return value


def _int_preference(key, value, low, high):
    if isinstance(value, str) and re.fullmatch(r'-?[0-9]{1,6}', value):
        value = int(value)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'Choose a whole-number value between {low} and {high} for '
                         f'{PREFERENCE_LABELS.get(key, key)}.')
    return value


def _bool_preference(key, value):
    if type(value) is bool:
        return value
    if isinstance(value, str) and value in ('enabled', 'disabled', 'true', 'false'):
        return value in ('enabled', 'true')
    raise ValueError(f'Choose enabled or disabled for {PREFERENCE_LABELS.get(key, key)}.')


def _validate_preference(key, value):
    if key == 'encoder':
        if not isinstance(value, str) or value not in ENCODERS:
            raise ValueError('Choose Automatic, NVIDIA NVENC, VAAPI, Vulkan or Software (CPU) '
                             'for the managed Sunshine video encoder.')
        return value
    if key == 'adapter_name':
        if value == 'auto':
            return value
        if (not isinstance(value, str) or not re.fullmatch(r'/dev/dri/renderD[0-9]{1,4}', value)):
            raise ValueError('Choose Automatic or a detected /dev/dri/renderD* graphics adapter.')
        return value
    if key == 'capture':
        return _choice_preference(key, value, CAPTURE_METHODS)
    if key in ('hevc_mode', 'av1_mode'):
        return _int_preference(key, value, 0, 3)
    if key == 'qp':
        return _int_preference(key, value, 0, 51)
    if key == 'min_threads':
        return _int_preference(key, value, 1, 256)
    if key == 'fec_percentage':
        return _int_preference(key, value, 1, 255)
    if key == 'lan_encryption_mode':
        return _int_preference(key, value, 0, 2)
    if key == 'sw_preset':
        return _choice_preference(key, value, SOFTWARE_PRESETS)
    if key == 'sw_tune':
        return _choice_preference(key, value, SOFTWARE_TUNES)
    if key == 'nvenc_preset':
        return _int_preference(key, value, 1, 7)
    if key == 'nvenc_twopass':
        return _choice_preference(key, value, NVENC_TWOPASS)
    if key == 'nvenc_vbv_increase':
        return _int_preference(key, value, 0, 400)
    if key == 'vaapi_quality':
        return _choice_preference(key, value, VAAPI_QUALITIES)
    if key == 'vaapi_rc':
        return _choice_preference(key, value, VAAPI_RCS)
    if key == 'vk_tune':
        return _choice_preference(key, value, VK_TUNES)
    if key == 'vk_rc_mode':
        return _choice_preference(key, value, VK_RC_MODES)
    if key in ('nvenc_spatial_aq', 'nvenc_h264_cavlc', 'vaapi_blbrc', 'vaapi_strict_rc_buffer'):
        return _bool_preference(key, value)
    raise ValueError(f'Unknown Sunshine setting: {key}.')


def stored_preferences(config):
    prefs = default_preferences()
    stored = config.get('sunshine')
    if stored is None:
        stored = {}
    elif not isinstance(stored, dict):
        raise ValueError('The saved Sunshine settings are invalid.')
    if 'encoder' not in stored and config.get('encoder') is not None:
        stored = {**stored, 'encoder': config['encoder']}
    for key, value in stored.items():
        if key in PREFERENCE_DEFAULTS:
            prefs[key] = _validate_preference(key, value)
    return prefs


def _store_preferences(config, prefs):
    config['sunshine'] = {key: prefs[key] for key in PREFERENCE_KEYS}
    config.pop('encoder', None)


def validate_encoder(value):
    if not isinstance(value, str) or value not in ENCODERS:
        raise ValueError('Choose Automatic, NVIDIA NVENC, VAAPI, Vulkan or Software (CPU) '
                         'for the managed Sunshine video encoder.')
    return value


def encoder_preference(config=None):
    config = settings() if config is None else config
    if not config.get('managed'):
        return 'auto'
    return validate_encoder(stored_preferences(config)['encoder'])


def set_encoder(value):
    value = validate_encoder(value)
    config = settings()
    if not config.get('managed'):
        raise ValueError('Video encoder selection is only available for managed Sunshine.')
    prefs = stored_preferences(config)
    prefs['encoder'] = value
    _store_preferences(config, prefs)
    access.write(SETTINGS, config)
    return status(diagnostics=True)


def set_preferences(updates):
    if not isinstance(updates, dict):
        raise ValueError('Choose valid Sunshine settings.')
    unknown = sorted(set(updates) - set(PREFERENCE_KEYS))
    if unknown:
        raise ValueError('Unknown Sunshine setting: ' + ', '.join(unknown) + '.')
    config = settings()
    if not config.get('managed'):
        raise ValueError('Sunshine settings are only available for managed Sunshine.')
    prefs = stored_preferences(config)
    for key, value in updates.items():
        prefs[key] = _validate_preference(key, value)
    if 'adapter_name' in updates and prefs['adapter_name'] != 'auto':
        detected = {gpu['path'] for gpu in detect_gpus()}
        if prefs['adapter_name'] not in detected:
            raise ValueError('Choose Automatic or a detected /dev/dri/renderD* graphics adapter.')
    _store_preferences(config, prefs)
    access.write(SETTINGS, config)
    return status(diagnostics=True)


def restore_defaults():
    config = settings()
    if not config.get('managed'):
        raise ValueError('Sunshine settings are only available for managed Sunshine.')
    _store_preferences(config, default_preferences())
    access.write(SETTINGS, config)
    return status(diagnostics=True)


def installed():
    if not selected() or not (ARTIFACT/'web-server').is_file():
        return False
    try:
        config = settings()
        return not config.get('managed') or managed_executable(config).is_file()
    except (OSError,ValueError):
        return False


def streaming_enabled():
    # The standalone removal tool only stages capture and recovery modules.
    import component_state
    return component_state.enabled('remote-streaming',HOME)


def selected():
    return SETTINGS.is_file()


def local_app(config):
    endpoint = config.get('endpoint', '')
    if not (config.get('enabled') and endpoint and endpoint == config.get('origin') and config.get('staticDirectory')):
        return False
    scheme = urlsplit(endpoint).scheme
    kind, bind = access.mode(config), config.get('bind', '')
    if kind == 'http':
        return scheme == 'http' and access.same_lan(config, bind)
    if kind == 'tailscale':
        return scheme == 'https' and access.tail_ipv4(bind)
    return kind == 'https' and scheme == 'https' and access.private_ipv4(bind)


def gamescope_peer(path):
    # A compositor socket can survive the end of a Game Mode session.
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
        peer.settimeout(.25)
        try:
            peer.connect(str(path))
            pid,uid,_ = struct.unpack('=3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            if uid == os.getuid() and Path(f'/proc/{pid}/comm').read_text().strip() in ('gamescope','gamescope-wl'):
                return pid
        except OSError:
            return None


def live_gamescope(path):
    return gamescope_peer(path) is not None


def game_display():
    runtime = bcm_paths.runtime_dir()
    candidates = [path for path in runtime.glob('gamescope-*')
                  if path.name.removeprefix('gamescope-').isdecimal() and path.is_socket()
                  and live_gamescope(path)]
    return candidates[0] if len(candidates) == 1 else None


COMPOSITION = 'GAMESCOPE_COMPOSITE_FORCE'


def composition_path():
    return ROOT/'game-composition.json'


def composition_value(display):
    output = successful('env','LC_ALL=C','xprop','-display',display,'-root',
                        'GAMESCOPE_XWAYLAND_SERVER_ID',COMPOSITION,timeout=2)
    if 'GAMESCOPE_XWAYLAND_SERVER_ID(CARDINAL) = 0' not in output.splitlines():
        return None
    if match := re.search(r'^GAMESCOPE_COMPOSITE_FORCE\(CARDINAL\) = ([01])$',output,re.M):
        return match[1]
    if re.search(r'^GAMESCOPE_COMPOSITE_FORCE:\s+not found\.$',output,re.M):
        return 'absent'
    return None


def composition_target(wayland):
    """Match Gamescope's primary Xwayland to the compositor, never to a stale DISPLAY."""
    pid = gamescope_peer(wayland)
    if not pid:
        return None
    with open('/proc/net/unix',errors='replace') as sockets:
        numbers = {row[7].rsplit('X',1)[1] for line in sockets
                   if len(row := line.split()) == 8 and row[3] == '00010000'
                   and re.fullmatch(r'@/tmp/\.X11-unix/X[0-9]{1,5}',row[7])}
    for number in sorted(numbers)[:16]:
        if gamescope_peer('\0/tmp/.X11-unix/X'+number) != pid:
            continue
        display = ':'+number
        value = composition_value(display)
        if value is not None:
            return {'pid':pid,'socket':wayland.name,'created':wayland.stat().st_ctime_ns,
                    'display':display}, value
    return None


def focused_game_app():
    try:
        display = game_display()
        selected = composition_target(display) if display else None
        if selected:
            value = successful('env','LC_ALL=C','xprop','-display',selected[0]['display'],'-root',
                               'GAMESCOPE_FOCUSED_APP',timeout=1)
            match = re.search(r'GAMESCOPE_FOCUSED_APP\(CARDINAL\) = (\d+)',value)
            if match:
                return int(match[1])
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    return None


def set_composition(display, value):
    successful('xprop','-display',display,'-root','-f',COMPOSITION,'32c','-set',
               COMPOSITION,value,timeout=2)
    if composition_value(display) != value:
        raise ValueError('Gamescope did not confirm the capture setting.')


def prepare_composition(wayland):
    # Sunshine pins a KMS plane at startup. Direct scanout can retire that
    # plane when the Steam overlay changes. Composite before KMS enumeration.
    if composition_path().exists():
        restore_composition()
    target = composition_target(wayland)
    if not target:
        return
    identity, previous = target
    proc = Path('/proc')/str(identity['pid'])
    flags = (proc/'cmdline').read_bytes().partition(b'\0--\0')[0].split(b'\0')
    if previous == '1' or any(flag in (b'-c',b'--force-composition') for flag in flags):
        return
    access.write(composition_path(),{'owner':identity,'previous':previous})
    set_composition(identity['display'],'1')


def restore_composition():
    path = composition_path()
    if not path.exists():
        return
    saved = access.read(path,{})
    owner = saved.get('owner')
    if (not isinstance(owner,dict) or not re.fullmatch(r'gamescope-[0-9]+',str(owner.get('socket')))
            or type(owner.get('pid')) is not int or owner['pid'] <= 0
            or type(owner.get('created')) is not int or saved.get('previous') not in ('absent','0')):
        raise ValueError('The Game Mode capture record is invalid.')
    # Other nested Gamescope sessions may have started during this stream.
    wayland = bcm_paths.runtime_dir()/owner['socket']
    if wayland.exists() and wayland.stat().st_ctime_ns == owner.get('created'):
        pid = gamescope_peer(wayland)
        if pid is None and Path('/proc',str(owner['pid'])).exists():
            raise ValueError('Waiting for the Game Mode display connection.')
        if pid != owner['pid']:
            path.unlink(missing_ok=True)
            return
        target = composition_target(wayland)
        if not target:
            raise ValueError('Waiting for the Game Mode display connection.')
        if target == (owner,'1'):
            display = owner['display']
            set_composition(display,'0')
            if saved['previous'] == 'absent':
                successful('xprop','-display',display,'-root','-remove',COMPOSITION,timeout=2)
    path.unlink(missing_ok=True)


def session_kind(*, require_plasma=False):
    try:
        session = successful('loginctl', 'show-user', str(os.getuid()), '-p', 'Display', '--value', timeout=3)
        details = successful('loginctl', 'show-session', session, '-p', 'Desktop', '-p', 'Type',
                             '-p', 'Active', '-p', 'Remote', '-p', 'State', timeout=3)
    except ValueError:
        return 'unavailable'
    data = dict(line.split('=', 1) for line in details.splitlines() if '=' in line)
    if data.get('State') in ('opening','closing') and data.get('Remote') == 'no':
        return 'transition'
    if data.get('Active') != 'yes' or data.get('Remote') != 'no':
        return 'unavailable'
    desktop = data.get('Desktop','').lower()
    if 'gamescope' in desktop or desktop == 'steam' or (not desktop and
            command('pgrep','-u',str(os.getuid()),'-x','gamescope(-wl)?',timeout=2).returncode == 0):
        return 'game' if game_display() else 'transition'
    if require_plasma and desktop not in ('kde','plasma','plasmawayland'):
        return 'unavailable'
    if data.get('Type') in ('wayland', 'x11'):
        return data['Type']
    return 'unavailable'


@contextmanager
def extraction(target):
    ARTIFACTS.mkdir(mode=0o700, parents=True, exist_ok=True)
    if ARTIFACTS.is_symlink() or target.is_symlink() or ARTIFACTS.stat().st_mode & 0o077:
        raise ValueError('Unsafe streaming component directory.')
    if target.exists():
        raise ValueError('The pinned component directory is incomplete. Remove Remote Streaming and reinstall it.')
    with tempfile.TemporaryDirectory(dir=ARTIFACTS) as work:
        yield Path(work)


def download_bridge():
    arch = platform.machine()
    sha = BRIDGE_ASSETS[arch]
    if (ARTIFACT/'web-server').is_file() and (ARTIFACT/'.checksum').is_file() and (
            ARTIFACT/'.checksum').read_text() == sha:
        return
    url = (f'https://github.com/MrCreativ3001/moonlight-web-stream/releases/download/{BRIDGE_VERSION}/'
           f'moonlight-web-{arch}-unknown-linux-gnu.tar.gz')
    with extraction(ARTIFACT) as work:
        archive = work/'download.tar.gz'
        download_verified(url, archive, sha, 16_000_000)
        extracted = work/'package'
        with tarfile.open(archive, 'r:gz') as package:
            package.extractall(work, filter='data')
        if not (extracted/'static/stream.html').is_file() or not (extracted/'web-server').is_file():
            raise ValueError('The bridge package is incomplete.')
        (extracted/'web-server').chmod(0o700)
        (extracted/'.checksum').write_text(sha)
        extracted.replace(ARTIFACT)


def download_sunshine():
    arch = platform.machine()
    sha = SUNSHINE_ASSETS[arch]
    if (PORTABLE/'usr/bin/sunshine').is_file() and (PORTABLE/'.checksum').is_file() and (
            PORTABLE/'.checksum').read_text() == sha:
        return
    base = f'https://github.com/SunshineStream/Sunshine/releases/download/v{SUNSHINE_VERSION}'
    with extraction(PORTABLE) as work:
        image = work/'sunshine.AppImage'
        download_verified(f'{base}/Sunshine_{SUNSHINE_VERSION}_{arch}.AppImage', image, sha, 70_000_000)
        image.chmod(0o700)
        result = subprocess.run([image,'--appimage-extract'], cwd=work, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
        extracted = work/'squashfs-root'
        if result.returncode or not (extracted/'usr/bin/sunshine').is_file():
            raise ValueError('The verified Sunshine AppImage could not be extracted.')
        (extracted/'.checksum').write_text(sha)
        extracted.replace(PORTABLE)


def sunshine_config():
    return ROOT/'sunshine-config/sunshine/sunshine.conf'


def portable_environment():
    return ('CONFIGURATION_DIRECTORY='+str(sunshine_config().parent.parent), 'SUNSHINE_MIGRATE_CONFIG=0')


def preflight():
    if platform.machine() not in BRIDGE_ASSETS:
        raise ValueError('Moonlight Web Stream is available on x86-64 and ARM64.')
    missing = [command for command in REQUIRED_COMMANDS if not shutil.which(command)]
    if missing:
        raise ValueError('Missing streaming dependencies: ' + ', '.join(missing))
    return provider()


def needs_native_package(provider_kind):
    return provider_kind is None and host_dependencies.sunshine_rpm() is not None


def managed_executable(config):
    if config.get('nativeCapture') and NATIVE.is_file():
        return NATIVE
    return PORTABLE/'usr/bin/sunshine'


def kms_permission(binary):
    # The upstream RPM carries permitted capabilities. Sunshine enables the
    # DRM capability only in its capture worker.
    try:
        caps = os.getxattr(binary,'security.capability')
        return bool(int.from_bytes(caps[4:8],'little') & (1 << 21))
    except OSError:
        return False


def private_native_profile(current, kind, scope, units):
    """Reuse the system binary independently of RPM ownership."""
    if kind != 'native' or scope != str(NATIVE) or not NATIVE.is_file():
        return False
    if current.get('managed') or current.get('nativeCapture'):
        return True
    if units or current.get('appId') or current.get('sunshinePort', SUNSHINE_PORT) != SUNSHINE_PORT:
        return False
    # An empty default profile can be left by first launch. Leave configured
    # hosts, custom state paths and other Moonlight clients with their owner.
    directory = sunshine_paths({'kind': 'native'})
    conf = directory/'sunshine.conf'
    state = directory/'sunshine_state.json'
    try:
        if directory.is_symlink() or conf.is_symlink() or state.is_symlink():
            return False
        if conf.exists() and conf.read_bytes().strip():
            return False
        return not state.exists() or json.loads(state.read_text()) == {}
    except (OSError, ValueError):
        return False


def install():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if ROOT.is_symlink() or ROOT.stat().st_mode & 0o077:
        raise ValueError('The Remote Streaming configuration directory must be private.')
    current = settings()
    kind, scope, units = preflight()
    download_bridge()
    if needs_native_package(kind):
        current['nativeCapture'] = True
    # Keep one private profile, certificate and bridge pairing when the
    # native package becomes available in the active deployment.
    managed_native = private_native_profile(current, kind, scope, units)
    if managed_native:
        current['nativeCapture'] = True
    managed = kind is None or bool(managed_native)
    if kind is None:
        print('Installing the verified Sunshine AppImage for the current desktop user.', flush=True)
        download_sunshine()
        kind = 'portable'
    if managed_native and kms_permission(NATIVE) and not PORTABLE.is_symlink():
        marker = PORTABLE/'.checksum'
        if marker.is_file() and not marker.is_symlink() and marker.read_text() == SUNSHINE_ASSETS[platform.machine()]:
            shutil.rmtree(PORTABLE)
    if current.get('kind') and current['kind'] != kind and not (current.get('managed') and managed):
        raise ValueError('The Sunshine provider changed. Remove and reinstall Remote Streaming to select it.')
    current.update(kind=kind, scope=scope, managed=managed)
    if managed:
        _store_preferences(current, stored_preferences(current))
    if 'bridgeHeader' not in current:
        current['bridgeHeader'] = 'X-bcm-Bridge-' + secrets.token_hex(18)
    access.write(SETTINGS, current)
    return current


def prepare_managed(config, *, renew=False):
    path = sunshine_config()
    apps = path.with_name('apps.json')
    state = path.with_name('sunshine_state.json')
    if any(item.is_symlink() for item in (path.parent.parent, path.parent, path, apps, state)):
        raise ValueError('Unsafe managed Sunshine profile path.')
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not apps.exists():
        access.write(apps, {'env': {}, 'apps': [{'name': 'Desktop', 'cmd': ''}]})
    if not path.exists():
        release._atomic_bytes(path, ('bind_address = 127.0.0.1\nupnp = disabled\nsystem_tray = disabled\n'
                                     'sunshine_name = Bazzite Companion Remote Streaming\n'
                                     'origin_web_ui_allowed = pc\n').encode(), 0o600)
    secret_path = ROOT/'sunshine-console.json'
    try:
        secret = access.read(secret_path, {})
    except json.JSONDecodeError:
        secret = {}
    # A failed first run can leave a state file with only the host identity.
    # Preserve its client records and let Sunshine update the console fields.
    initialized = False
    if state.is_file() and state.stat().st_size:
        try:
            profile = json.loads(state.read_bytes())
        except ValueError:
            raise ValueError('The private Sunshine state is unreadable. Check the saved profile before starting setup.') from None
        if not isinstance(profile, dict):
            raise ValueError('Invalid private Sunshine state.')
        initialized = bool(profile.get('username') and profile.get('password'))
    if (renew or not initialized or secret.get('username') != 'bcm-streaming'
            or not isinstance(secret.get('password'), str) or not secret['password']):
        secret = {'username': 'bcm-streaming', 'password': secrets.token_urlsafe(32)}
        try:
            process = subprocess.run(
                [managed_executable(config), path, '--creds', secret['username'], secret['password']],
                cwd=ROOT, env={**os.environ, **dict(v.split('=',1) for v in portable_environment())},
                umask=0o077, capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            raise ValueError('Could not initialize the private Sunshine profile.') from None
        if process.returncode or not state.is_file() or not state.stat().st_size:
            raise ValueError('Could not initialize the private Sunshine profile.')
        access.write(secret_path, secret)
    return secret


def start_host(config, mode, output=''):
    if mode in ('unavailable','transition'):
        raise ValueError('Wait for a local desktop or Game Mode session to open, then try again.')
    kind, executable, units = provider()
    if config.get('managed') and (kind is None or
            (kind == 'native' and executable == str(NATIVE) and config.get('nativeCapture'))):
        kind = config.get('kind')
    if kind != config.get('kind'):
        raise ValueError('The installed Sunshine provider changed. Reconfigure Remote Streaming.')
    variables = ()
    if mode == 'game':
        if issue := game_capture_issue(config,units=units):
            raise ValueError(issue)
        display = game_display()
        if not display:
            raise ValueError('Wait for the Game Mode session to finish starting.')
        variables = ('WAYLAND_DISPLAY='+display.name, 'XDG_RUNTIME_DIR='+str(display.parent),
                     'XDG_SESSION_TYPE=wayland')
    if config.get('managed'):
        if units:
            raise ValueError('Another Sunshine service is active. Stop it before using the managed instance.')
        prepare_managed(config)
        if tcp_open(config.get('sunshinePort', SUNSHINE_PORT)) and not active(HOST_UNIT):
            raise ValueError('Sunshine is already running on the managed port. Close the other instance on the PC.')
        options = managed_options(config, mode, output)
        binary = managed_executable(config)
        if mode == 'game':
            prepare_composition(display)
        starting = not active(HOST_UNIT)
        _START_MARKERS[_log_key(config)] = _log_marker(config) if starting else None
        start_unit(HOST_UNIT, [binary, sunshine_config(), *options],
                   cwd=ROOT if binary == NATIVE else PORTABLE, variables=portable_environment()+variables)
    elif mode == 'game' and not units:
        if tcp_open(config.get('sunshinePort', SUNSHINE_PORT)):
            raise ValueError('Another Sunshine instance is using the configured port.')
        # A paired, idle native installation can serve one transient lease.
        # Command line overrides leave the owner's saved settings intact.
        desktop_entry(config)
        start_unit(HOST_UNIT,[NATIVE,sunshine_paths(config)/'sunshine.conf',
                              'capture=kms','bind_address=127.0.0.1','upnp=disabled','system_tray=disabled'],
                   variables=variables)
    elif not tcp_open(config.get('sunshinePort', SUNSHINE_PORT)) and not units:
        for unit in EXTERNAL_UNITS:
            is_flatpak_unit = unit.startswith('app-')
            if is_flatpak_unit == (kind == 'flatpak') and command(
                    'systemctl', '--user', 'cat', unit, timeout=3).returncode == 0:
                successful('systemctl', '--user', 'start', unit)
                break
        else:
            raise ValueError('Start the existing Sunshine service on the PC and retry.')


def tcp_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=.4):
            return True
    except OSError:
        return False


def wait_port(port, unit=None, *, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if tcp_open(port) and (unit is None or active(unit)):
            return
        time.sleep(.25)
    raise ValueError('The local streaming service did not start. Check capture approval and the local Sunshine service.')


def start_bridge(config, bind):
    if active(bcm_paths.LEGACY_STREAM_UNIT):
        raise ValueError('Stop the active stream before starting another session.')
    desired = {'data_storage': {'type': 'json', 'path': str(ROOT/'bridge-data.json'),
                                'session_expiration_check_interval': {'secs': 300, 'nanos': 0}},
               'web_server': {'bind_address': f'127.0.0.1:{BRIDGE_PORT}', 'url_path_prefix': PREFIX.rstrip('/'),
                              'first_login_create_admin': False, 'first_login_assign_global_hosts': False,
                              'forwarded_header': {'username_header': config['bridgeHeader']}},
               'webrtc': {'ice_servers': [], 'port_range': dict(zip(('min','max'), MEDIA_PORTS)),
                          'nat_1to1': {'ice_candidate_type': 'host', 'ips': [bind]}}}
    if access.read(BRIDGE_CONFIG, {}) != desired:
        stop_unit(BRIDGE_UNIT)
        access.write(BRIDGE_CONFIG, desired)
    if tcp_open(BRIDGE_PORT) and not active(BRIDGE_UNIT):
        raise ValueError('The Moonlight Web Stream loopback port is in use.')
    start_unit(BRIDGE_UNIT, [ARTIFACT/'web-server', '--config-path', BRIDGE_CONFIG],
               cwd=ARTIFACT, variables=('RUST_LOG=warn',))
    wait_port(BRIDGE_PORT, BRIDGE_UNIT)


@contextmanager
def bridge(config, method, route, *, body=None, mime=None, etag=None):
    connection = HTTPConnection('127.0.0.1', BRIDGE_PORT, timeout=15)
    headers = {config['bridgeHeader']: 'bcm-local'}
    if mime:
        headers['Content-Type'] = mime
    if etag:
        headers['If-Match'] = etag
    try:
        connection.request(method, PREFIX + route, body=body, headers=headers)
        yield connection.getresponse()
    finally:
        connection.close()


def _bridge_failure_message(status: int) -> str:
    """Describe the next step without disclosing local service responses."""
    if status in (401, 403, 404):
        hint = 'Run Remote Streaming setup again in the Manager.'
    elif status >= 500:
        hint = 'Check that Sunshine is running, then retry Remote Streaming setup in the Manager.'
    else:
        hint = 'Check the local Sunshine service and Remote Streaming settings.'
    return f'The local streaming service could not complete the request (HTTP {status}). {hint}'


def bridge_json(config, method, route, data=None):
    body = json.dumps(data).encode() if data is not None else None
    with bridge(config, method, route, body=body, mime='application/json' if body else None) as response:
        if response.status != 200:
            bcm_log.record('streaming', f'bridge-http-{response.status}')
            raise ValueError(_bridge_failure_message(response.status))
        raw = response.readline(128_000)
    try:
        return json.loads(raw)
    except (ValueError, TypeError) as error:
        bcm_log.record('streaming', 'invalid-bridge-response', error)
        raise ValueError('The local streaming service returned an invalid response. Retry setup in the Manager.') from None


def bridge_pairing_status(config):
    """Return True/False when bridge data records pairing, or None if unavailable."""
    path = ROOT/'bridge-data.json'
    if not path.is_file():
        return None
    try:
        data = access.read(path, {})
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    hosts = data.get('hosts') if isinstance(data, dict) else None
    if not isinstance(hosts, dict):
        return False
    host_id = config.get('hostId')
    if host_id is None:
        return False
    host = hosts.get(str(host_id))
    if not isinstance(host, dict):
        return False
    pair = host.get('pair_info')
    return isinstance(pair, dict) and bool(pair)


def sunshine_paths(config):
    if config.get('managed'):
        return sunshine_config().parent
    if config.get('kind') == 'flatpak':
        return HOME/'.var/app'/APP_ID/'config/sunshine'
    return Path(os.environ.get('XDG_CONFIG_HOME', HOME/'.config'))/'sunshine'


def game_capture_issue(config, *, units=None):
    if units is None:
        units = [unit for unit in EXTERNAL_UNITS if active(unit)]
    if config.get('managed'):
        if units:
            return 'Another Sunshine service is running on the PC.'
        if managed_executable(config) != NATIVE:
            return 'Activate the staged Sunshine package at the next boot or repair Remote in the Manager.'
    elif config.get('kind') != 'native':
        return 'This Sunshine installation cannot capture Game Mode. Use Desktop Mode.'
    if not units:
        if not config.get('managed') and config.get('scope') != str(NATIVE):
            return 'Start the configured native Sunshine service in Game Mode.'
        if not NATIVE.is_file() or not kms_permission(NATIVE):
            return 'Repair the native Sunshine package in the Manager to restore DRM capture access.'
        if not any(os.access(card,os.R_OK | os.W_OK) for card in Path('/dev/dri').glob('card[0-9]*')):
            return 'Waiting for access to the Game Mode display device.'
        return ''
    if len(units) != 1 or (units[0].startswith('app-') and config.get('scope') != str(NATIVE)):
        return 'Start the configured native Sunshine service in Game Mode.'
    path = sunshine_paths(config)/'sunshine.conf'
    lines = ''
    if path.is_file():
        try:
            with path.open(encoding='utf-8',errors='replace') as source:
                lines = source.read(256 * 1024)
        except OSError:
            return 'Check access to the native Sunshine configuration.'
    capture = re.findall(r'^\s*capture\s*=\s*([a-z0-9_-]+)',lines,re.M)
    if capture and capture[-1] == 'kms':
        return ''
    if not capture and units[0] == 'sunshine-kms.service':
        return ''
    return 'Set the native Sunshine service to KMS capture for Game Mode.'


def active_kms_output(root=DRM_SYSFS):
    for connector in root.glob('card[0-9]*-*'):
        try:
            if ((connector/'enabled').read_text().strip() == 'enabled'
                    and (connector/'status').read_text().strip() == 'connected'):
                return True
        except OSError:
            continue
    return False


def transition_issue(mode, layouts):
    """Probe only the destination compositor, with the session lock held."""
    try:
        require_capture_idle()
        if mode == 'game':
            display = game_display()
            if display and composition_target(display) and active_kms_output():
                return ''
            reason = 'Waiting for Gamescope and an active KMS display.'
        elif mode == 'wayland':
            if layouts.get('adaptive') and session_kind(require_plasma=True) == mode:
                return ''
            reason = 'Waiting for KDE Plasma to report an active display.'
        elif mode == 'x11' and successful('xrandr','--current',timeout=3):
            return ''
        else:
            reason = 'Waiting for the graphical session.'
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        bcm_log.record('streaming','transition-probe',error)
        return 'Waiting for the previous capture to stop and the display to respond.'
    bcm_log.record('streaming',f'{mode}-display-wait')
    return reason


def stream_session_issue(mode, config):
    if mode == 'game':
        return game_capture_issue(config)
    if mode in ('transition','unavailable'):
        return 'Wait for a local desktop or Game Mode session to open.'
    return ''


class ManagedLoginRejected(ValueError):
    pass


def sunshine_api(config, secret, route, data=None):
    certificate = sunshine_paths(config)/'credentials/cacert.pem'
    if not certificate.is_file():
        raise ValueError('Sunshine has not created a local certificate at its standard location.')
    context = ssl.create_default_context(cafile=str(certificate))
    # Sunshine's self-signed certificate is trusted from the selected local installation.
    context.check_hostname = False
    connection = HTTPSConnection('127.0.0.1', config.get('sunshinePort', SUNSHINE_PORT)+1, context=context, timeout=12)
    auth = base64.b64encode(f'{secret["username"]}:{secret["password"]}'.encode()).decode()
    headers = {'Authorization': 'Basic ' + auth, 'Content-Type': 'application/json'}
    try:
        connection.request('POST' if data is not None else 'GET', '/api/'+route,
                           body=json.dumps(data).encode() if data is not None else None, headers=headers)
        with connection.getresponse() as response:
            if response.status == 401 and config.get('managed'):
                raise ManagedLoginRejected('Sunshine rejected the private streaming profile. Retry setup in the Manager.')
            if response.status != 200:
                raise ValueError('Sunshine rejected the local request. Check the existing credentials and port.')
            return json.loads(response.read(128_000))
    finally:
        connection.close()


def desktop_entry(config):
    path = sunshine_paths(config)/'apps.json'
    sunshine = path.with_name('sunshine.conf')
    conf = sunshine.read_text() if sunshine.is_file() else ''
    app_file = re.search(r'^\s*file_apps\s*=\s*(\S[^\r\n]*)', conf, re.M)
    if app_file:
        path = path.parent / app_file[1].strip()
    data = json.loads(path.read_text(encoding='utf-8'))
    choices = [item for item in data.get('apps', []) if item.get('name') == 'Desktop']
    if len(choices) != 1 or any(choices[0].get(key) for key in ('cmd', 'prep-cmd', 'detached')):
        raise ValueError('Sunshine needs one Desktop application entry without launch or preparation commands.')
    if not choices[0].get('exclude-global-prep-cmd') and re.search(
            r'^\s*global_prep_cmd\s*=\s*(?!\[\s*\]\s*$)\S', conf, re.M):
        raise ValueError('Exclude the Desktop entry from existing Sunshine global preparation commands.')


def configure(username='', password='', port=SUNSHINE_PORT):
    if not isinstance(username, str) or not isinstance(password, str) or len(username)>128 or len(password)>256:
        raise ValueError('Check the existing Sunshine credentials.')
    try:
        return configure_services(username, password, port)
    finally:
        stop()


def configure_services(username, password, port):
    if not installed():
        raise ValueError('Install Remote Streaming first.')
    if type(port) is not int or not 1025 <= port <= 65534:
        raise ValueError('Enter the local Sunshine HTTP port.')
    config = settings()
    if (config.get('kind') == 'native' and not config.get('managed') and not config.get('appId')
            and private_native_profile(config, *provider())):
        config.update(managed=True, nativeCapture=True)
        access.write(SETTINGS, config)
    if config['managed']:
        port = SUNSHINE_PORT
    if config.get('hostId') and config.get('sunshinePort') != port:
        raise ValueError('The saved streaming setup uses a different Sunshine port.')
    config['sunshinePort'] = port
    start_host(config, session_kind())
    verify_host(config, seconds=45)
    desktop_entry(config)
    start_bridge(config, '127.0.0.1')
    host = config.get('hostId')
    if host:
        data = bridge_json(config, 'GET', 'api/host?' + urlencode({'host_id':host}))['host']
    else:
        data = bridge_json(config, 'POST', 'api/host', {'address':'127.0.0.1','http_port':port})['host']
        host = config['hostId'] = data['host_id']
        access.write(SETTINGS, config)
    if data['paired'] != 'Paired':
        secret = prepare_managed(config) if config['managed'] else {'username':username, 'password':password}
        if not secret['username'] or not secret['password']:
            raise ValueError('Enter your existing Sunshine credentials to finish streaming setup.')
        try:
            pending = sunshine_api(config, secret, 'pin')['pairings']
        except ManagedLoginRejected:
            stop_unit(HOST_UNIT)
            secret = prepare_managed(config, renew=True)
            start_host(config, session_kind())
            verify_host(config, seconds=45)
            pending = sunshine_api(config, secret, 'pin')['pairings']
        if pending:
            raise ValueError('Finish or cancel any pending requests in Sunshine before continuing.')
        payload = json.dumps({'host_id':host}).encode()
        with bridge(config, 'POST', 'api/pair', body=payload, mime='application/json') as response:
            first = json.loads(response.readline(4096))
            pin = first.get('Pin') if isinstance(first, dict) else None
            if not isinstance(pin, str) or not re.fullmatch(r'[0-9]{4}', pin):
                raise ValueError('The local streaming service could not start setup.')
            for _ in range(25):
                requests = sunshine_api(config, secret, 'pin')['pairings']
                if requests:
                    break
                time.sleep(.15)
            if len(requests) != 1 or requests[0]['address'] != '127.0.0.1':
                raise ValueError('Sunshine could not identify a single local setup request.')
            if not sunshine_api(config, secret, 'pin', {'pairing_id':requests[0]['id'], 'pin':pin,
                                                       'name':'Bazzite Companion Remote Streaming'})['status']:
                raise ValueError('Sunshine did not confirm streaming setup.')
            result = json.loads(response.readline(128_000))
            if not isinstance(result, dict) or 'Paired' not in result:
                raise ValueError('The local streaming service did not confirm setup.')
    apps = bridge_json(config, 'GET', 'api/apps?' + urlencode({'host_id':host}))['apps']
    choices = [item['app_id'] for item in apps if item['title'] == 'Desktop']
    if len(choices) != 1:
        raise ValueError('Sunshine needs exactly one Desktop entry.')
    config['appId'] = choices[0]
    access.write(SETTINGS, config)
    return status(diagnostics=True)


def capture_log(config):
    log = sunshine_paths(config)/'sunshine.log'
    try:
        with log.open('rb') as source:
            source.seek(max(0, log.stat().st_size-128_000))
            return source.read(128_000).decode(errors='replace')
    except OSError:
        return ''


def _capture_info_from_text(tail):
    codecs = dict(re.findall(r'Found (H\.264|HEVC|H\.265|AV1) encoder: ([A-Za-z0-9_ .\[\]-]+)', tail))
    capture = re.findall(r'Screencasting with ([A-Za-z0-9 /()-]+)', tail)
    return codecs, capture[-1].strip() if capture else ''


def capture_info(config):
    return _capture_info_from_text(capture_log(config))


def _log_marker(config):
    path = sunshine_paths(config)/'sunshine.log'
    try:
        stat = path.stat()
        return (stat.st_ino, stat.st_size)
    except OSError:
        return None


def _fresh_log_since(config, marker):
    if marker is None:
        return capture_log(config)
    path = sunshine_paths(config)/'sunshine.log'
    try:
        stat = path.stat()
    except OSError:
        return ''
    inode, size = marker
    if stat.st_ino != inode or stat.st_size < size:
        return capture_log(config)
    if stat.st_size == size:
        return ''
    try:
        with path.open('rb') as source:
            source.seek(size)
            return source.read(128_000).decode(errors='replace')
    except OSError:
        return ''


_START_MARKERS = {}


def _log_key(config):
    return str(sunshine_paths(config)/'sunshine.log')


def encoder_failure_hint(config):
    if not config.get('managed') or stored_preferences(config)['encoder'] == 'software':
        return ''
    log = capture_log(config)
    failures = len(re.findall(r"Couldn't import RGB Image|Could not convert image", log))
    if failures >= 2:
        return ('Repeated Sunshine frame conversion errors were detected. '
                'Choose Software (CPU) for the managed Video encoder if streaming shows a black screen.')
    return ''


def _read_sysfs(path, limit=8192):
    try:
        with path.open(encoding='utf-8', errors='replace') as source:
            return source.read(limit).strip()
    except OSError:
        return ''


def _parse_uevent(text):
    values = {}
    for line in text.splitlines():
        if '=' in line:
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip()
    return values


def probe_vainfo(device):
    if not shutil.which('vainfo'):
        return None
    try:
        result = command('vainfo', '--display', 'drm', '--device', str(device), timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return None
    stdout = getattr(result, 'stdout', '') or ''
    stderr = getattr(result, 'stderr', '') or ''
    text = stdout + '\n' + stderr
    if getattr(result, 'returncode', 1) not in (0, None) and 'Supported profile' not in text:
        return None
    profiles = set()
    for line in text.splitlines():
        match = re.match(r'^\s*(VAProfile[A-Za-z0-9_]+)\s*:\s*(VAEntrypoint[A-Za-z0-9_]+)\s*$', line)
        if match and match[2] in ('VAEntrypointEncSlice', 'VAEntrypointEncSliceLP', 'VAEntrypointEncPicture'):
            profiles.add(match[1])
    driver = ''
    name = ''
    match = re.search(r'Driver version:\s*(.+)', text)
    if match:
        driver = match[1].strip()
        name_match = re.search(r'\bfor\s+(.+?)\s*\(', driver)
        if name_match:
            name = name_match.group(1).strip()
    return {'encoding': bool(profiles), 'profiles': sorted(profiles),
            'driver': driver, 'name': name}


def probe_nvidia():
    if not shutil.which('nvidia-smi'):
        return {'available': False, 'names': {}}
    try:
        result = command('nvidia-smi', '--query-gpu=name,pci.bus_id', '--format=csv,noheader', timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return {'available': False, 'names': {}}
    if getattr(result, 'returncode', 1):
        return {'available': False, 'names': {}}
    names = {}
    for line in (getattr(result, 'stdout', '') or '').splitlines():
        parts = [part.strip() for part in line.split(',')]
        if len(parts) >= 2 and parts[0] and parts[1]:
            names[parts[1].lower()] = parts[0]
    return {'available': bool(names), 'names': names}


def probe_vulkan():
    if not shutil.which('vulkaninfo'):
        return None
    try:
        result = command('vulkaninfo', timeout=4)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if getattr(result, 'returncode', 1):
        return None
    text = getattr(result, 'stdout', '') or ''
    codecs = {
        'h264': 'VK_KHR_video_encode_h264' in text,
        'hevc': 'VK_KHR_video_encode_h265' in text,
        'hevc10': 'VK_KHR_video_encode_h265' in text,
        'av1': 'VK_KHR_video_encode_av1' in text,
        'av1_10': 'VK_KHR_video_encode_av1' in text,
    }
    if not any(codecs.values()):
        return None
    return {'available': True, 'codecs': codecs}


def _gpu_av1_capable(name):
    return bool(re.search(r'(?:RTX\s*(?:40|50)[0-9]{2}|Ada|Blackwell|\bL4\b|\bL40\b|RTX\s+PRO)',
                          name or '', re.I))


def _nvidia_gpu_name(probe, slot, pci_id):
    names = probe.get('names', {}) if isinstance(probe, dict) else {}
    slot = (slot or '').lower()
    for key, value in names.items():
        if key == slot or (slot and (slot.endswith(key) or key.endswith(slot))):
            return value
    return ''


def _codec_result(value=True):
    return {'h264': bool(value), 'hevc': None, 'hevc10': None, 'av1': None, 'av1_10': None}


def detect_gpus():
    candidates = []
    seen = set()
    if DRM_SYSFS.is_dir():
        for node in DRM_SYSFS.glob('renderD*'):
            if re.fullmatch(r'renderD[0-9]{1,4}', node.name) and ('/dev/dri/' + node.name) not in seen:
                seen.add('/dev/dri/' + node.name)
                candidates.append(('/dev/dri/' + node.name, node))
    if DRI_DEVICE_DIR.is_dir():
        for node in DRI_DEVICE_DIR.glob('renderD*'):
            if not re.fullmatch(r'renderD[0-9]{1,4}', node.name):
                continue
            path = '/dev/dri/' + node.name
            if path in seen:
                continue
            seen.add(path)
            candidates.append((path, DRM_SYSFS / node.name))
    candidates.sort(key=lambda row: int(row[0].rsplit('renderD', 1)[1]))
    nvidia = probe_nvidia()
    vainfo_tool = shutil.which('vainfo') is not None
    gpus = []
    for path, node in candidates:
        device = node / 'device'
        vendor_raw = _read_sysfs(device / 'vendor').lower()
        if vendor_raw and not vendor_raw.startswith('0x'):
            vendor_raw = '0x' + vendor_raw
        vendor = GPU_VENDORS.get(vendor_raw, vendor_raw or 'Unknown')
        device_id = _read_sysfs(device / 'device')
        uevent = _parse_uevent(_read_sysfs(device / 'uevent'))
        driver = uevent.get('DRIVER', '')
        if not driver and (device / 'driver').exists():
            driver = Path(os.path.realpath(device / 'driver')).name
        pci_id = uevent.get('PCI_ID', '')
        slot = uevent.get('PCI_SLOT_NAME', '')
        boot_vga = _read_sysfs(device / 'boot_vga') == '1'
        real_node = os.path.realpath(node)
        active = False
        for card in DRM_SYSFS.glob('card[0-9]*'):
            if not re.fullmatch(r'card[0-9]+', card.name):
                continue
            if os.path.realpath(card).rsplit('/', 1)[0] != real_node.rsplit('/', 1)[0]:
                continue
            if any(_read_sysfs(status) == 'connected' for status in DRM_SYSFS.glob(card.name + '-*/status')):
                active = True
                break
        name = ''
        encoders = []
        codecs = _codec_result(False)
        probed = False
        if vendor == 'NVIDIA':
            nvidia_ready = bool(nvidia.get('available') or nvidia.get('names')
                                or driver == 'nvidia' or NVIDIA_MODULE.exists()
                                or Path('/dev/nvidia0').exists())
            name = _nvidia_gpu_name(nvidia, slot, pci_id) or 'NVIDIA GPU'
            if nvidia_ready:
                encoders.append('nvenc')
                codecs = {'h264': True, 'hevc': True, 'hevc10': True, 'av1': None, 'av1_10': None}
                if nvidia.get('names'):
                    av1 = _gpu_av1_capable(name)
                    codecs['av1'] = av1
                    codecs['av1_10'] = av1
                probed = bool(nvidia.get('available') or nvidia.get('names') or driver == 'nvidia')
        elif vendor in ('AMD', 'Intel'):
            codecs = _codec_result(True)
            if not vainfo_tool:
                encoders.append('vaapi')
                codecs['hevc'] = None
                codecs['hevc10'] = None
                codecs['av1'] = None
                codecs['av1_10'] = None
            else:
                info = probe_vainfo(path)
                if info is None:
                    encoders.append('vaapi')
                    codecs['hevc'] = None
                    codecs['hevc10'] = None
                    codecs['av1'] = None
                    codecs['av1_10'] = None
                else:
                    probed = True
                    if info.get('name'):
                        name = info['name']
                    profiles = set(info.get('profiles', []))
                    if info.get('encoding'):
                        encoders.append('vaapi')
                    codecs = {
                        'h264': any(profile in profiles for profile in
                                    ('VAProfileH264Main', 'VAProfileH264High', 'VAProfileH264ConstrainedBaseline')),
                        'hevc': 'VAProfileHEVCMain' in profiles,
                        'hevc10': 'VAProfileHEVCMain10' in profiles,
                        'av1': any(profile in profiles for profile in
                                   ('VAProfileAV1Profile0', 'VAProfileAV1Profile1')),
                        'av1_10': any(profile in profiles for profile in
                                      ('VAProfileAV1Profile0', 'VAProfileAV1Profile1')),
                    }
            if not name:
                name = vendor + ' GPU'
            if driver:
                name = f'{name} ({driver})' if driver not in name else name
        else:
            name = f'{vendor} GPU'
            if driver:
                name = f'{name} ({driver})'
        gpus.append({
            'path': path, 'vendor': vendor, 'name': name, 'driver': driver,
            'pciId': pci_id or (f'{vendor_raw}:{device_id}' if vendor_raw or device_id else ''),
            'bootVga': boot_vga, 'active': active,
            'encoders': encoders, 'codecs': codecs, 'probed': probed,
        })
    return gpus


def _merge_codecs(items):
    result = {}
    for key in ('h264', 'hevc', 'hevc10', 'av1', 'av1_10'):
        values = [item[key] for item in items if key in item]
        if any(value is True for value in values):
            result[key] = True
        elif values and all(value is False for value in values):
            result[key] = False
        else:
            result[key] = None
    result['h264'] = True
    return result


def capture_methods(session, gpus=None):
    gpus = gpus or []
    desktop = ' '.join(value or '' for value in
                       (os.environ.get('XDG_CURRENT_DESKTOP'), os.environ.get('XDG_SESSION_DESKTOP'))).lower()
    kde = 'kde' in desktop or 'plasma' in desktop
    kms_access = any(os.access(card, os.R_OK | os.W_OK)
                     for card in DRI_DEVICE_DIR.glob('card[0-9]*'))
    kms_native = NATIVE.is_file() and kms_permission(NATIVE)
    kms_ok = kms_access or kms_native
    kwin_ok = session == 'wayland' and kde
    x11_ok = session == 'x11' or (session == 'unavailable' and bool(os.environ.get('DISPLAY')))
    wlr_ok = session == 'wayland' and not kde
    portal_ok = session in ('wayland', 'x11')
    nvfbc_ok = any(gpu.get('vendor') == 'NVIDIA' for gpu in gpus)
    return [
        {'id': 'auto', 'label': CAPTURE_LABELS['auto'], 'available': True,
         'note': 'Uses KWin ScreenCast in KDE Wayland, X11 in X11 and KMS in Game Mode.'},
        {'id': 'kms', 'label': CAPTURE_LABELS['kms'], 'available': kms_ok,
         'note': '' if kms_ok else 'KMS capture requires the native Sunshine package with DRM (CAP_SYS_ADMIN) capabilities or access to /dev/dri/card*.'},
        {'id': 'kwin', 'label': CAPTURE_LABELS['kwin'], 'available': kwin_ok,
         'note': '' if kwin_ok else 'KWin ScreenCast requires a KDE Plasma Wayland session.'},
        {'id': 'x11', 'label': CAPTURE_LABELS['x11'], 'available': x11_ok,
         'note': '' if x11_ok else 'X11 capture requires an X11 desktop session.'},
        {'id': 'wlr', 'label': CAPTURE_LABELS['wlr'], 'available': wlr_ok,
         'note': '' if wlr_ok else 'wlroots capture requires a wlroots Wayland compositor.'},
        {'id': 'portal', 'label': CAPTURE_LABELS['portal'], 'available': portal_ok,
         'note': '' if portal_ok else 'XDG Portal capture requires an active desktop session and portal approval.'},
        {'id': 'nvfbc', 'label': CAPTURE_LABELS['nvfbc'], 'available': nvfbc_ok,
         'note': '' if nvfbc_ok else 'NvFBC capture requires an NVIDIA GPU with NvFBC support.'},
    ]


def _empty_encoder_codecs():
    unavailable = {'h264': False, 'hevc': False, 'hevc10': False, 'av1': False, 'av1_10': False}
    software = {'h264': True, 'hevc': False, 'hevc10': False, 'av1': False, 'av1_10': False}
    return {
        'auto': _merge_codecs([]),
        'nvenc': dict(unavailable),
        'vaapi': dict(unavailable),
        'vulkan': dict(unavailable),
        'software': dict(software),
    }


def empty_hardware(session='unavailable'):
    codecs = {'h264': True, 'hevc': None, 'hevc10': None, 'av1': None, 'av1_10': None}
    return {
        'gpus': [],
        'encoders': {'auto': True, 'software': True, 'nvenc': False, 'vaapi': False, 'vulkan': False},
        'encoderCodecs': _empty_encoder_codecs(),
        'codecs': codecs,
        'recommendedEncoder': 'software',
        'hdr': {'available': False, 'note': HDR_NOTE},
        'captureMethods': capture_methods(session, []),
        'session': session,
    }


def detect_hardware(config=None, *, session=None, log_codecs=None):
    if session is None:
        session = session_kind()
    gpus = detect_gpus()
    vulkan = probe_vulkan()
    vulkan_codecs = vulkan.get('codecs', {}) if vulkan and vulkan.get('available') else {}
    encoder_codecs = _empty_encoder_codecs()
    for encoder in ('nvenc', 'vaapi'):
        matching = [gpu['codecs'] for gpu in gpus if encoder in gpu.get('encoders', [])]
        if matching:
            encoder_codecs[encoder] = _merge_codecs(matching)
    if vulkan_codecs:
        encoder_codecs['vulkan'] = {**{'h264': True}, **vulkan_codecs}
    codec_items = [gpu['codecs'] for gpu in gpus]
    if vulkan_codecs:
        codec_items.append(vulkan_codecs)
    codecs = _merge_codecs(codec_items)
    encoders = {
        'auto': True, 'software': True,
        'nvenc': any('nvenc' in gpu.get('encoders', []) for gpu in gpus),
        'vaapi': any('vaapi' in gpu.get('encoders', []) for gpu in gpus),
        'vulkan': bool(vulkan_codecs),
    }
    if isinstance(log_codecs, dict):
        codec_keys = {'H.264': 'h264', 'HEVC': 'hevc', 'H.265': 'hevc', 'AV1': 'av1'}
        for codec, encoder_name in log_codecs.items():
            key = codec_keys.get(str(codec))
            if not key:
                continue
            codecs[key] = True
            lowered = str(encoder_name).lower()
            for encoder in ('nvenc', 'vaapi', 'vulkan', 'software'):
                if encoder in lowered:
                    encoders[encoder] = True
                    encoder_codecs[encoder][key] = True
                    if key in ('hevc', 'av1'):
                        encoder_codecs[encoder][key + '10'] = True
    recommended = 'software'
    if gpus:
        verified = []
        for gpu in gpus:
            if 'nvenc' in gpu.get('encoders', []):
                choice = 'nvenc'
            elif 'vaapi' in gpu.get('encoders', []):
                choice = 'vaapi'
            elif vulkan_codecs:
                choice = 'vulkan'
            else:
                choice = None
            if choice and gpu.get('probed'):
                score = (1 if gpu.get('bootVga') else 0, 1 if gpu.get('active') else 0,
                         GPU_PRIORITY.get(gpu.get('vendor'), 0))
                verified.append((score, choice))
        if verified:
            verified.sort(key=lambda row: row[0], reverse=True)
            top = verified[0][0]
            choices = {choice for score, choice in verified if score == top}
            recommended = verified[0][1] if len(choices) == 1 else 'auto'
        elif any(not gpu.get('probed') for gpu in gpus):
            recommended = 'auto'
        else:
            recommended = 'software'
    hdr_available = bool(codecs.get('hevc10') is True or codecs.get('av1_10') is True)
    return {
        'gpus': gpus,
        'encoders': encoders,
        'encoderCodecs': encoder_codecs,
        'codecs': codecs,
        'recommendedEncoder': recommended,
        'hdr': {'available': hdr_available, 'note': HDR_NOTE},
        'captureMethods': capture_methods(session, gpus),
        'session': session,
    }


def effective_encoder(config=None, capabilities=None):
    config = settings() if config is None else config
    if not config.get('managed'):
        return 'auto'
    prefs = stored_preferences(config)
    if prefs['encoder'] != 'auto':
        return prefs['encoder']
    capabilities = capabilities if capabilities is not None else detect_hardware(config)
    recommended = capabilities.get('recommendedEncoder', 'auto')
    return recommended if recommended in ('nvenc', 'vaapi', 'vulkan', 'software') else 'auto'


def _tuning_changed(prefs, keys):
    return any(prefs[key] != PREFERENCE_DEFAULTS[key] for key in keys)


def _selected_gpu(prefs, capabilities):
    if prefs['adapter_name'] == 'auto':
        return None
    return next((gpu for gpu in capabilities.get('gpus', [])
                 if gpu.get('path') == prefs['adapter_name']), None)


def _effective_encoder(prefs, capabilities):
    encoder = prefs['encoder']
    if encoder != 'auto':
        return encoder
    selected = _selected_gpu(prefs, capabilities)
    if selected:
        gpu_encoders = selected.get('encoders', [])
        if 'nvenc' in gpu_encoders:
            return 'nvenc'
        if 'vaapi' in gpu_encoders:
            return 'vaapi'
        if capabilities.get('encoders', {}).get('vulkan'):
            return 'vulkan'
        return 'software' if selected.get('probed') else 'auto'
    recommended = capabilities.get('recommendedEncoder', 'auto')
    return recommended if recommended in ('nvenc', 'vaapi', 'vulkan', 'software') else 'auto'


def compatibility_warnings(prefs, capabilities, config=None):
    warnings = []
    gpus = capabilities.get('gpus', [])
    paths = {gpu.get('path') for gpu in gpus}
    encoders = capabilities.get('encoders', {})
    encoder = prefs['encoder']
    selected = _selected_gpu(prefs, capabilities)
    if prefs['adapter_name'] != 'auto' and prefs['adapter_name'] not in paths:
        warnings.append(f"The selected graphics adapter {prefs['adapter_name']} is not detected. "
                        'Choose Automatic or a detected adapter.')
    if encoder != 'auto' and not encoders.get(encoder, False):
        warnings.append(f'{ENCODER_LABELS.get(encoder, encoder)} was selected, but no usable '
                        f'{ENCODER_LABELS.get(encoder, encoder)} encoder was detected on this PC. '
                        'Choose Automatic or Software (CPU).')
    elif selected and encoder in ('nvenc', 'vaapi') and encoder not in selected.get('encoders', []):
        label = ENCODER_LABELS.get(encoder, encoder)
        gpu_label = selected.get('name') or prefs['adapter_name']
        warnings.append(f'{label} is not supported by the selected graphics adapter ({gpu_label}). '
                        'Choose Automatic or a matching adapter.')
    effective = _effective_encoder(prefs, capabilities)
    if selected and effective in ('nvenc', 'vaapi') and isinstance(selected.get('codecs'), dict):
        caps = selected['codecs']
    else:
        caps = capabilities.get('encoderCodecs', {}).get(effective)
        if caps is None and effective == 'auto':
            caps = capabilities.get('codecs', {})
    caps = caps or {}
    if prefs['hevc_mode'] in (2, 3):
        hevc = caps.get('hevc')
        if hevc is False:
            warnings.append('HEVC was selected, but the chosen encoder cannot encode HEVC on this PC. '
                            'Sunshine will fall back to H.264.')
        elif hevc is None:
            warnings.append('HEVC support could not be verified for the chosen encoder. '
                            'Sunshine will probe it at startup.')
        elif prefs['hevc_mode'] == 3 and caps.get('hevc10') is False:
            warnings.append('HEVC Main10 (HDR) was selected, but this GPU or driver does not report '
                            '10-bit HEVC encoding. Sunshine may fall back to 8-bit HEVC or H.264.')
    if prefs['av1_mode'] in (2, 3):
        av1 = caps.get('av1')
        if av1 is False:
            warnings.append('AV1 was selected, but no AV1 encoder was detected for the chosen encoder. '
                            'Sunshine will fall back to H.264 or HEVC.')
        elif av1 is None:
            warnings.append('AV1 support could not be verified for the chosen encoder. '
                            'Sunshine will probe it at startup.')
        elif prefs['av1_mode'] == 3 and caps.get('av1_10') is False:
            warnings.append('AV1 Main10 (HDR) was selected, but this GPU or driver does not report '
                            '10-bit AV1 encoding.')
    if prefs['capture'] != 'auto':
        method = next((row for row in capabilities.get('captureMethods', [])
                       if row.get('id') == prefs['capture']), None)
        if method and not method.get('available'):
            warnings.append(method.get('note') or
                            f"The selected capture method ({prefs['capture']}) is not available on this session.")
        if capabilities.get('session') == 'game' and prefs['capture'] not in ('auto', 'kms'):
            warnings.append('Game Mode capture uses KMS. The selected capture method may fail until '
                            'Automatic or KMS is selected.')
    nvenc_keys = ('nvenc_preset', 'nvenc_twopass', 'nvenc_spatial_aq',
                  'nvenc_vbv_increase', 'nvenc_h264_cavlc')
    if _tuning_changed(prefs, nvenc_keys) and (encoder not in ('auto', 'nvenc') or not encoders.get('nvenc')):
        warnings.append('NVENC tuning applies only when NVIDIA NVENC is used on this PC.')
    vaapi_keys = ('vaapi_quality', 'vaapi_rc', 'vaapi_blbrc', 'vaapi_strict_rc_buffer')
    if _tuning_changed(prefs, vaapi_keys) and (encoder not in ('auto', 'vaapi') or not encoders.get('vaapi')):
        warnings.append('VAAPI tuning applies only when VAAPI is used on this PC.')
    vk_keys = ('vk_tune', 'vk_rc_mode')
    if _tuning_changed(prefs, vk_keys) and (encoder not in ('auto', 'vulkan') or not encoders.get('vulkan')):
        warnings.append('Vulkan tuning applies only when the Vulkan encoder is used on this PC.')
    if _tuning_changed(prefs, ('sw_preset', 'sw_tune')) and encoder in ('nvenc', 'vaapi', 'vulkan'):
        warnings.append('Software encoder settings apply only when Software (CPU) is used.')
    return warnings


def _sunshine_preference_args(prefs):
    args = []
    def add(key, value):
        args.append(f'{key}={value}')
    if prefs['adapter_name'] != 'auto':
        add('adapter_name', prefs['adapter_name'])
    if prefs['hevc_mode']:
        add('hevc_mode', prefs['hevc_mode'])
    if prefs['av1_mode']:
        add('av1_mode', prefs['av1_mode'])
    if prefs['qp'] != 28:
        add('qp', prefs['qp'])
    if prefs['min_threads'] != 2:
        add('min_threads', prefs['min_threads'])
    if prefs['fec_percentage'] != 20:
        add('fec_percentage', prefs['fec_percentage'])
    if prefs['lan_encryption_mode']:
        add('lan_encryption_mode', prefs['lan_encryption_mode'])
    if prefs['sw_preset'] != 'superfast':
        add('sw_preset', prefs['sw_preset'])
    if prefs['sw_tune'] != 'zerolatency':
        add('sw_tune', prefs['sw_tune'])
    if prefs['nvenc_preset'] != 1:
        add('nvenc_preset', prefs['nvenc_preset'])
    if prefs['nvenc_twopass'] != 'quarter_res':
        add('nvenc_twopass', prefs['nvenc_twopass'])
    if prefs['nvenc_spatial_aq']:
        add('nvenc_spatial_aq', 'enabled')
    if prefs['nvenc_vbv_increase']:
        add('nvenc_vbv_increase', prefs['nvenc_vbv_increase'])
    if prefs['nvenc_h264_cavlc']:
        add('nvenc_h264_cavlc', 'enabled')
    if prefs['vaapi_quality'] != 'auto':
        add('vaapi_quality', prefs['vaapi_quality'])
    if prefs['vaapi_rc'] != 'auto':
        add('vaapi_rc', prefs['vaapi_rc'])
    if prefs['vaapi_blbrc']:
        add('vaapi_blbrc', 'enabled')
    if prefs['vaapi_strict_rc_buffer']:
        add('vaapi_strict_rc_buffer', 'enabled')
    if prefs['vk_tune'] != 'll':
        add('vk_tune', VK_TUNE_VALUES[prefs['vk_tune']])
    if prefs['vk_rc_mode'] != 'cbr':
        add('vk_rc_mode', VK_RC_VALUES[prefs['vk_rc_mode']])
    return args


def managed_options(config, mode, output='', capabilities=None):
    prefs = stored_preferences(config)
    if capabilities is None and prefs['encoder'] != 'auto':
        capabilities = detect_hardware(config, session=mode)
    capabilities = capabilities or {}
    default_capture = {'game': 'kms', 'wayland': 'kwin', 'x11': 'x11'}.get(mode, 'kwin')
    capture = prefs['capture'] if prefs['capture'] != 'auto' else default_capture
    options = ['capture=' + capture]
    if output:
        options.append('output_name=' + output)
    # Automatic leaves encoder selection to Sunshine; only an explicit
    # preference overrides Sunshine's own startup probing. Forcing a probed
    # hardware encoder here previously broke Game Mode KMS capture.
    if prefs['encoder'] != 'auto':
        effective = _effective_encoder(prefs, capabilities)
        if effective in ('nvenc', 'vaapi', 'vulkan', 'software'):
            options.append('encoder=' + effective)
    options.extend(_sunshine_preference_args(prefs))
    return options


def _https_port(config):
    port = config.get('sunshinePort', SUNSHINE_PORT)
    return port - 5 if isinstance(port, int) and port > 1029 else port


def verify_host(config, *, seconds):
    port = config.get('sunshinePort', SUNSHINE_PORT)
    unit = HOST_UNIT if config['managed'] else None
    marker = _START_MARKERS.pop(_log_key(config), None)
    deadline = time.monotonic() + seconds
    port_open = False
    while True:
        port_open = tcp_open(port) and (unit is None or active(unit))
        tail = _fresh_log_since(config,marker) if marker is not None else ''
        if 'Unable to initialize capture method' in tail:
            raise ValueError('Sunshine could not initialize display capture.')
        if port_open:
            if not config['managed']:
                return
            https_ready = tcp_open(_https_port(config))
            if marker is None:
                tail = capture_log(config)
            codecs, _capture = _capture_info_from_text(tail)
            if https_ready and codecs:
                return
        if time.monotonic() >= deadline:
            break
        time.sleep(.25)
    if not tcp_open(port) or (unit is not None and not active(unit)):
        raise ValueError('The local streaming service did not start. Check capture approval and the local Sunshine service.')
    if config['managed']:
        log = capture_log(config)
        fresh = _fresh_log_since(config, marker) if marker is not None else log
        if 'Failed to gain CAP_SYS_ADMIN' in fresh or "Couldn't get handle for DRM Framebuffer" in fresh:
            raise ValueError('Sunshine could not read the DRM framebuffer. Check native package activation and device access.')
        if ("Couldn't find any working encoder" in fresh
                or 'Video failed to find working encoder' in fresh
                or 'Unable to find display or encoder during startup' in fresh):
            raise ValueError('Sunshine could not initialize screen capture or an encoder. Check the Sunshine log for the failing capture or encoder.')
        if not tcp_open(_https_port(config)):
            raise ValueError('Sunshine started but its local GameStream HTTPS service is not ready. Check the Sunshine log and retry.')
        raise ValueError('Sunshine could not initialize screen capture or an encoder. Check the approval on the PC.')


def service_status():
    bridge_active = active(BRIDGE_UNIT)
    sunshine_active = active(HOST_UNIT)
    return {'bridgeActive':bridge_active,'managedSunshineActive':sunshine_active,
            'canStop':bridge_active or sunshine_active,
            'recoveryPending':not bridge_active and not sunshine_active and remote_layout.journal_path().exists()}



def _unavailable_reason(config):
    if not selected():
        return 'Remote Streaming is not selected in the Manager.'
    if not (ARTIFACT/'web-server').is_file():
        return 'The Moonlight Web Stream bridge is missing. Install or repair Remote Streaming.'
    if config.get('managed') and not managed_executable(config).is_file():
        return ('Sunshine is not available. Install the verified Sunshine package or restart '
                'Bazzite to finish a pending package installation.')
    try:
        if not streaming_enabled():
            return 'Remote Streaming is disabled in Manager Settings.'
    except (OSError, ValueError):
        pass
    return 'Sunshine is unavailable.'


def _service_state(present, configured, host_configured, paired, config, config_error, reason):
    if config_error:
        return 'error', config_error
    if not present:
        return 'unavailable', reason or _unavailable_reason(config)
    if not streaming_enabled():
        return 'unavailable', 'Remote Streaming is disabled in Manager Settings.'
    if paired:
        return 'paired', 'Remote Streaming is ready.'
    if host_configured:
        return 'unpaired', 'Finish Remote Streaming setup in the Manager.'
    return 'unconfigured', 'Set up Remote Streaming in the Manager.'


def status(remote=None, *, diagnostics=False):
    if remote is None:
        remote = next((entry for entry in access.connections().values() if local_app(entry)),{})
    config_error = ''
    try:
        config = settings()
    except (OSError, ValueError):
        config = {}
        config_error = 'The saved Remote Streaming settings could not be read. Check the configuration and retry.'
    present = installed() if not config_error else False
    configured = bool(present and config.get('appId'))
    managed = bool(config.get('managed'))
    host_configured = bool(present and config.get('hostId'))
    pairing = bridge_pairing_status(config) if present else False
    paired = bool(configured and pairing is not False)
    try:
        encoder = stored_preferences(config)['encoder'] if managed else 'auto'
    except ValueError:
        encoder = 'auto'
        if present:
            config_error = 'The saved Sunshine settings are invalid. Restore recommended defaults.'
    service_state, service_message = _service_state(
        present, configured, host_configured, paired, config, config_error, '')
    result = {'installed': present, 'configured': configured, 'managed': managed,
              'paired': paired, 'hostConfigured': host_configured,
              'serviceState': service_state, 'serviceMessage': service_message,
              'available': configured and local_app(remote),
              'encoder': encoder}
    if diagnostics:
        mode = session_kind() if present else 'unavailable'
        if (present and not configured and not config.get('managed') and config.get('kind') == 'native'
                and private_native_profile(config, 'native', config.get('scope'),
                                           [u for u in EXTERNAL_UNITS if active(u)])):
            config = {**config, 'managed': True, 'nativeCapture': True}
        managed = bool(config.get('managed'))
        prefs = stored_preferences(config) if managed else default_preferences()
        codecs, capture = capture_info(config) if present else ({}, '')
        hardware = (detect_hardware(config, session=mode, log_codecs=codecs)
                    if present else empty_hardware(mode))
        warnings = compatibility_warnings(prefs, hardware, config) if managed and present else []
        provider_kind = config.get('kind', '')
        if managed:
            provider_kind = 'native' if managed_executable(config) == NATIVE else 'portable'
        effective = effective_encoder(config, hardware) if managed and present else 'auto'
        result.update(
            session=mode, provider=provider_kind, managed=managed,
            encoder=prefs['encoder'] if managed else 'auto',
            effectiveEncoder=effective,
            recommendedEncoder=hardware.get('recommendedEncoder', 'auto'),
            settings=prefs, hardware=hardware, warnings=warnings,
            encoderHint=encoder_failure_hint(config) if managed else '',
            **service_status(),
            gpu=sorted({gpu.get('vendor') for gpu in hardware.get('gpus', []) if gpu.get('vendor')}),
            codecs=codecs, capture=capture, sunshinePort=config.get('sunshinePort', SUNSHINE_PORT),
            inputReady=os.access('/dev/uinput', os.W_OK),
            captureIssue=stream_session_issue(mode, config))
    return result


def unit_state(unit):
    result = command('systemctl','--user','show','--property=LoadState,ActiveState,MainPID,ControlPID,ControlGroup',unit,timeout=4)
    values = dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
    if values.get('LoadState') == 'not-found':
        return 'inactive'
    if result.returncode or 'ActiveState' not in values:
        raise ValueError('Could not inspect the Manager streaming service.')
    if values['ActiveState'] in ('inactive','failed'):
        if any(values.get(key,'0') != '0' for key in ('MainPID','ControlPID')):
            raise ValueError('Streaming processes have not exited.')
        group = values.get('ControlGroup')
        if group:
            try:
                events = (Path('/sys/fs/cgroup')/group.lstrip('/')/'cgroup.events').read_text()
            except FileNotFoundError:
                pass  # The transient cgroup was already collected.
            else:
                if 'populated 0' not in events.splitlines():
                    raise ValueError('Streaming processes still own the capture group.')
    return values['ActiveState']


def require_capture_idle():
    if any(unit_state(unit) not in ('inactive','failed') for unit in (BRIDGE_UNIT,HOST_UNIT,bcm_paths.LEGACY_STREAM_UNIT)):
        raise ValueError('Stop Remote Streaming before changing or accepting the display layout.')


def stop_unit(unit):
    if unit_state(unit) not in ('inactive','failed'):
        successful('systemctl','--user','stop',unit)
        if unit_state(unit) not in ('inactive','failed'):
            raise ValueError('The streaming service has not released its resources.')


def stop():
    """Attempt both managed stops before allowing any desktop recovery."""
    try:
        stop_unit(BRIDGE_UNIT)
    finally:
        stop_unit(HOST_UNIT)
    if unit_state(bcm_paths.LEGACY_STREAM_UNIT) not in ('inactive','failed'):
        raise ValueError('A previous capture is still running.')
    try:
        restore_composition()
    finally:
        restore_audio_output()


def stop_and_restore():
    if remote_layout.journal_path().exists():
        layout = remote_layout.Layout(None,session_kind)
        if not layout.restore(stop):
            raise ValueError('Streaming stopped. Open a KDE Wayland desktop to finish display recovery.')
    else:
        stop()



def audio_recovery_path():
    return ROOT/'previous-audio-output.json'


def default_audio_output():
    return successful('pactl','get-default-sink',timeout=3)


def remember_audio_output():
    try:
        sink = default_audio_output()
        if sink and not sink.startswith('sink-sunshine-'):
            access.write(audio_recovery_path(),{'sink':sink})
    except (OSError,ValueError):
        pass


def restore_audio_output() -> None:
    """Keep the saved sink until PipeWire confirms recovery or the user takes over."""
    path = audio_recovery_path()
    if not path.is_file():
        return
    try:
        require_capture_idle()
        original = access.read(path,{}).get('sink')
        selected = default_audio_output()
        if not selected:
            return
        if original and selected.startswith('sink-sunshine-'):
            outputs = successful('pactl','list','short','sinks',timeout=3)
            if not any(row.split('\t')[1:2] == [original] for row in outputs.splitlines()):
                return
            # Sink discovery can race a user selecting a new output.
            require_capture_idle()
            selected = default_audio_output()
            if selected.startswith('sink-sunshine-'):
                successful('pactl','set-default-sink',original,timeout=3)
                selected = default_audio_output()
            if not selected or selected.startswith('sink-sunshine-'):
                return
        path.unlink(missing_ok=True)
    except (OSError,ValueError,subprocess.SubprocessError):
        # PipeWire may be starting after login. Keep the saved output for recovery.
        pass


def capture_permission_files(home):
    data = Path(os.environ.get('XDG_DATA_HOME', home/'.local/share'))
    artifacts = bcm_paths.streaming_dir(bcm_paths.data_dir(home))
    applications = data/'applications'
    if applications.is_symlink():
        return
    for path in applications.glob(APP_ID+'.kwin*.desktop'):
        if path.is_symlink() or not path.is_file() or path.stat().st_uid != os.getuid():
            continue
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        if 'X-KDE-Wayland-Interfaces=zkde_screencast_unstable_v1' not in lines or 'NoDisplay=true' not in lines:
            continue
        executable = next((Path(line.removeprefix('Exec=')) for line in lines if line.startswith('Exec=')), None)
        if executable and executable.name == 'sunshine' and executable.is_relative_to(artifacts.resolve()):
            yield path


def remove_capture_permissions(home=None):
    for path in capture_permission_files(home or HOME):
        path.unlink()


def remove(*, preserve_settings=False):
    stop_and_restore()
    remove_capture_permissions()
    for path in (ARTIFACTS,) if preserve_settings else (ARTIFACTS, ROOT):
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
    if not preserve_settings:
        access.clear_streaming_permissions()


def allowed_peer(remote, client):
    if access.mode(remote) == 'http':
        return access.same_lan(remote, client)
    if access.mode(remote) == 'tailscale':
        return access.tail_ipv4(client)
    try:
        address = ipaddress.IPv4Address(client)
        bind = ipaddress.IPv4Address(remote['bind'])
        interfaces = json.loads(successful('ip','-j','-4','address','show',timeout=3))
        return any(addr['local'] == str(bind) and address in ipaddress.IPv4Network(
            (bind, addr['prefixlen']), strict=False) for interface in interfaces for addr in interface['addr_info'])
    except (ValueError, KeyError):
        return False


PRESETS = {'720p':(1280,720),'1080p':(1920,1080),'1440p':(2560,1440),'4k':(3840,2160)}


def video_size(size):
    if isinstance(size,str):
        if size in PRESETS:
            return PRESETS[size]
        match = re.fullmatch(r'([1-9][0-9]{2,4})x([1-9][0-9]{2,4})',size)
        if match:
            width,height = map(int,match.groups())
            if min(width,height)>=128 and not (width%2 or height%2):
                return width,height
    raise ValueError('Enter an even width and height of at least 128 pixels.')


def quality(data):
    size, fps, bitrate = data.get('resolution'), data.get('fps'), data.get('bitrate')
    width,height = video_size(size)
    # AVC level 6.2 frame, axis, macroblock rate and main-profile bit rate.
    # This is an outer safety envelope, not a guarantee of encoder support.
    columns,rows = (width+15)//16,(height+15)//16
    if columns*rows > 139264 or max(columns,rows)**2 > 8*139264:
        raise ValueError('The resolution exceeds the video format limits.')
    # Sunshine's software RC buffer divides by floor(fps * 10 / 15).
    if type(fps) is not int or fps < 2:
        raise ValueError('Enter a whole frame rate of at least 2 fps.')
    if fps > 90000 or columns*rows*fps > 16711680:
        raise ValueError('Choose a lower frame rate or resolution.')
    if type(bitrate) is not int or not 1 <= bitrate <= 800000:
        raise ValueError('Enter a positive bitrate within the video format limit of 800 Mbps.')
    return size, fps, bitrate


def display_options(inventory):
    if not settings().get('managed') or session_kind() not in ('wayland','x11'):
        return []
    options = [{'id':row['output'], 'label':row.get('label') or row['output'], 'mode':row.get('mode', ''),
                'connector':row.get('name') or row['output'], 'primary':bool(row.get('primary')),
                'orientation':row.get('orientation','normal')}
            for row in inventory().get('connected', [])
            if row.get('enabled') and re.fullmatch(r'[A-Za-z0-9_-]{1,48}', row.get('output', ''))]
    return sorted(options,key=lambda row:(not row['primary'],row['id']))


def native_display_dimensions(display):
    mode = str(display.get('mode','')).split('@')[0]
    match = re.fullmatch(r'([1-9][0-9]{2,4})x([1-9][0-9]{2,4})',mode)
    if not match:
        raise ValueError('The capture display did not report a valid resolution.')
    width,height = (int(side)//2*2 for side in match.groups())
    video_size(f'{width}x{height}')
    if display.get('orientation') in ('left','right'):
        width,height = height,width
    return width,height


def display_dimensions(size, display=None):
    width, height = video_size(size)
    # Explicit encoder dimensions are independent of the output. Sunshine
    # supplies aspect padding. Only the presets follow the capture orientation.
    if size not in PRESETS:
        return width,height
    if not display or not (mode := re.match(r'^([0-9]{3,5})x([0-9]{3,5})(?:@|$)',display.get('mode',''))):
        return width,height
    physical_width, physical_height = map(int,mode.groups())
    if display.get('orientation') in ('left','right'):
        physical_width,physical_height = physical_height,physical_width
    if min(physical_width,physical_height) < 128:
        return width,height
    if physical_height > physical_width:
        width,height = height,width
    scale = min(width/physical_width,height/physical_height)
    dimensions = tuple(round(side*scale/2)*2 for side in (physical_width,physical_height))
    return dimensions if min(dimensions) >= 128 else (width,height)


def virtual_supported(config, mode):
    return bool(mode == 'wayland' and config.get('managed') and
                stored_preferences(config)['capture'] in ('auto','kwin') and
                session_kind(require_plasma=True) == 'wayland')


def bounded_stream_dimensions(dimensions):
    """Moonlight Web Stream v3.0.2 rejects video taller than 2160 pixels."""
    width,height = dimensions
    if height <= 2160:
        return dimensions
    width=2*int(width*2160/height/2)
    if width<128:
        raise ValueError('Choose a stream resolution with both sides at least 128 pixels.')
    return width,2160


def virtual_dimensions(size, automatic, viewport, orientation='auto'):
    width,height = video_size(size)
    if orientation not in ('auto','landscape','portrait'):
        raise ValueError('Choose a supported virtual display orientation.')
    if orientation=='auto' and viewport is not None:
        w,h,*_ = remote_layout.client_view(viewport)
        orientation = 'landscape' if w>=h else 'portrait'
    if automatic:
        width,height,dpr,*_ = remote_layout.client_view(viewport)
    if (orientation=='portrait' and width>height) or (orientation=='landscape' and height>width):
        width,height = height,width
    if automatic:
        # Keep the whole usable aspect ratio within KWin and the pinned
        # transport's vertical limit, including high-DPR portrait devices.
        scale = min(dpr,3840/width,2160/height,math.sqrt(3840*2160/(width*height)))
        width,height = (8*int(n*scale/8) for n in (width,height))
    if min(width,height)<128 or max(width,height)>3840 or width*height>3840*2160:
        raise ValueError('Choose a virtual resolution up to 3840 × 2160 with both sides at least 128 pixels.')
    return width,height


def start_capture(config, mode, display, alternatives):
    virtual = display and display.get('virtual')
    marker = _log_marker(config) if virtual else None
    output = display['id'] if display else ''

    def verify_output(output):
        log = _fresh_log_since(config,marker) if virtual else capture_log(config)
        if mode == 'x11':
            names = re.findall(r"Streaming display: ([A-Za-z0-9_-]+) with res |Couldn't get info for requested display",log)
        else:
            names = re.findall(r'\[kwingrab\] Screencasting output name ([A-Za-z0-9_-]+) ',log)
        if virtual and (not names or f"Streaming display '{output}'" not in log):
            raise ValueError('Sunshine could not verify the virtual capture target.')
        if names and names[-1] != output:
            raise ValueError('Sunshine could not capture the selected KDE output.')

    try:
        start_host(config,mode,output)
        verify_host(config,seconds=32 if alternatives else 45)
        if output:
            verify_output(output)
    except ValueError:
        if not alternatives:
            raise
        # Only the managed Sunshine service is restarted. The graphical session
        # and the display layout are outside this operation.
        stop_unit(HOST_UNIT)
        fallback = alternatives[0]
        start_host(config,mode,fallback['id'])
        verify_host(config,seconds=16)
        verify_output(fallback['id'])
        return fallback, 'The primary display could not be captured. Streaming a compatible display.'
    return display, ''


def cookie_name(kind):
    return 'bcmStreamingHttp' if kind == 'http' else 'bcmStreaming'


def cookie_token(header, kind='https'):
    name = cookie_name(kind)
    values = [value.strip().partition('=')[2] for value in header.split(';')
              if value.strip().partition('=')[0] == name]
    return values[0] if len(values) == 1 and COOKIE_TOKEN.fullmatch(values[0]) else None


def check_offer(body, config, stream_quality, dimensions=None):
    size, fps, bitrate = stream_quality
    width, height = dimensions or display_dimensions(size)
    expected = {'host-id': str(config['hostId']), 'app-id': str(config['appId']),
                'mode': f'{width}x{height}x{fps}', 'bitrate': str(bitrate), 'hdr': '0'}
    fields = {}
    for key, value in re.findall(r'^a=x-moonlight-([a-z-]+):([^\r\n]+)', body.decode(), re.M):
        if key in fields:
            raise PermissionError('Duplicate stream option.')
        fields[key] = value
    if any(fields.get(key) != value for key, value in expected.items()):
        raise PermissionError('Stream does not match the authorized streaming session.')


def local_ice(body, peer, *, replace_mdns=False):
    # The LAN signaling socket already identifies the approved client. Chrome
    # can advertise its host candidate as a .local name even when multicast
    # between client and bridge fails. Use that socket's peer IP and keep the
    # browser's UDP port. The answer and the tailnet path require exact IPs.
    output = []
    for line in body.decode().splitlines(keepends=True):
        if line.startswith('a=candidate:'):
            candidate = line.rstrip('\r\n')
            parts = candidate.split()
            if len(parts) < 8 or parts[2].lower() != 'udp':
                continue
            if parts[4] != peer:
                if not (replace_mdns and parts[6:8] == ['typ', 'host']
                        and re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\.local', parts[4], re.I)
                        and re.fullmatch(r'[1-9][0-9]{0,4}', parts[5]) and int(parts[5]) <= 65535):
                    continue
                parts[4] = peer
                line = ' '.join(parts) + line[len(candidate):]
        output.append(line)
    return ''.join(output).encode()


def stream_dimensions(options, preset, match_display, display, virtual_choice):
    """Choose the transmitted size and return it with any limit notice."""
    notice = ''
    virtual = virtual_choice is not None
    if virtual:
        virtual_size,independent,automatic = virtual_choice
        dimensions = virtual_size if match_display or not independent else display_dimensions(preset[0],display)
    elif match_display:
        if not display or not display.get('mode'):
            raise ValueError('The capture display did not report its resolution. Choose a stream resolution.')
        dimensions = native_display_dimensions(display)
    else:
        dimensions = display_dimensions(preset[0],display)
    if dimensions[1]>2160:
        if match_display or preset[0] in PRESETS or (virtual and not independent and automatic):
            dimensions=bounded_stream_dimensions(dimensions)
            notice = f" Stream limited to {dimensions[0]}×{dimensions[1]} by the viewer."
        else:
            raise ValueError('The current viewer supports stream heights up to 2160 pixels. Choose a lower Stream Resolution.')
    quality(dict(options,resolution='%dx%d'%dimensions,fps=preset[1]))
    return dimensions, notice


class Sessions:
    """One short-lived viewing lease for the physical PC."""

    def __init__(self, remote, inventory=lambda: {}, layout=None):
        self.remote = remote
        self.inventory = inventory
        self.layout = layout
        self.recovery_due = 0.0
        self.recovery_failures = 0
        self.recovery_event = None
        self.recovery_budget_blocked = False
        self.recovery_phase = 'pending'
        self.lock = threading.RLock()
        self.lease_changed = threading.Condition(self.lock)
        self.changed = lambda: None
        self.restoring = False
        self.current = None
        self.done = threading.Event()
        self.monitor = None

    def authorized(self, lease):
        device = access.devices().get(lease['device'], {})
        return (device.get('digest') == lease['digest'] and 'streaming' in device.get('scopes', [])
                and access.active_config(lease.get('remote',self.remote)) and installed()
                and streaming_enabled())

    def recover_layout(self, *, force=False, event=None, capture_stopped=False, reset_attempts=False,reconcile_only=False):
        if not remote_layout.journal_path().exists():
            self.recovery_due = self.recovery_failures = 0
            self.recovery_budget_blocked = False
            self.recovery_phase = 'clear'
            return True
        if not self.layout or self.current:
            return False
        now = time.monotonic()
        if event is not None and event != self.recovery_event:
            self.recovery_event = event
            self.recovery_budget_blocked = False
            self.recovery_failures = 0
            if not self.recovery_due or now >= self.recovery_due - 50:
                self.recovery_due = min(now+2,self.recovery_due)
        if not force and now < self.recovery_due:
            return False
        if session_kind() != 'wayland':
            self.recovery_phase = 'unavailable'
            self.recovery_due = now+15
            return False
        previously_blocked = self.recovery_budget_blocked and not reset_attempts
        self.recovery_due = now + min(60,15 * 2**min(2,self.recovery_failures))
        if not previously_blocked:
            self.recovery_phase = 'restoring'
        try:
            release_capture = require_capture_idle if capture_stopped or previously_blocked else stop
            if reset_attempts:
                complete = self.layout.retry_restore(release_capture)
            elif reconcile_only:
                complete = self.layout.restore(release_capture,reconcile_only=True)
            else:
                complete = self.layout.restore(release_capture)
            self.recovery_phase = 'clear' if complete else 'pending'
            if complete:
                self.recovery_failures = 0
                self.recovery_budget_blocked = False
            return complete
        except remote_layout.LIFECYCLE_ERRORS as error:
            self.recovery_failures += 1
            if isinstance(error,remote_layout.RecoveryBudgetExhausted):
                self.recovery_budget_blocked = True
            self.recovery_phase = 'failed'
            if self.recovery_failures == 1:
                bcm_log.record('streaming', 'display-recovery-pending', error)
            return False

    def capture_target(self, output, mode):
        if mode == 'game':
            if output:
                raise ValueError('Game Mode uses the display selected by Sunshine.')
            return None,[], ''
        displays = display_options(self.inventory)
        if not isinstance(output,str) or (output and output not in {row['id'] for row in displays}):
            raise ValueError('The selected capture display is no longer available.')
        chosen = next((row for row in displays if row['id'] == output),None) if output else next(iter(displays),None)
        if chosen:
            if output:
                return chosen,[], ''
            if chosen['primary']:
                return chosen,displays[1:], ''
            return chosen,[], 'KDE has no available primary capture target. Using a compatible display.'
        return None,[], 'Sunshine uses its configured capture target on this session.'

    def start_options(self, options):
        """Validate the display and capture choices of a start request."""
        match_display = options.get('resolution') == 'display'
        preset = quality(dict(options,resolution='720p') if match_display else options)
        selection = options.get('configuration','current')
        if selection not in ('adaptive','current','profile'):
            raise ValueError('Choose a supported display configuration.')
        output = options.get('display','')
        virtual = options.get('virtualDisplay',False)
        if type(virtual) is not bool or (virtual and (not self.layout or selection=='profile')):
            raise ValueError('Virtual Display requires Adaptive Streaming or Current Configuration.')
        virtual_refresh = options.get('virtualRefresh',60)
        if virtual and (type(virtual_refresh) is not int or virtual_refresh not in (60,90,120,144,165)):
            raise ValueError('Choose a supported virtual display refresh rate.')
        virtual_scale = options.get('virtualScale',100)
        if virtual and (type(virtual_scale) is not int or not 50 <= virtual_scale <= 300 or virtual_scale % 5):
            raise ValueError('Choose a virtual display scale from 50% to 300% in 5% steps.')
        replacement = options.get('replaceLease')
        isolate = options.get('turnOffMonitors',False)
        reuse = options.get('reuseCapture',False)
        if type(isolate) is not bool or type(reuse) is not bool:
            raise ValueError('Invalid display or capture preference.')
        custom = options.get('streamingProfile','')
        expected = 'custom' if custom else 'off' if isolate else 'keep'
        requested_mode = options.get('physicalMode',expected)
        allow_temp_custom = (replacement is not None and virtual and not isolate
                             and not custom and requested_mode == 'custom')
        if virtual and not allow_temp_custom and requested_mode != expected:
            raise ValueError('Check the physical display mode and streaming profile.')
        if (not isinstance(custom,str) or custom and
                (not virtual or isolate or not re.fullmatch('[a-f0-9]{32}',custom))):
            raise ValueError('Choose a valid streaming profile for Virtual Display.')
        return (match_display,preset,selection,output,virtual,virtual_refresh,virtual_scale,replacement,
                isolate,reuse)

    def verify_pairing(self, config, lease):
        host = bridge_json(config,'GET','api/host?'+urlencode({'host_id':config['hostId']}))['host']
        if not self.authorized(lease):
            raise PermissionError
        if host['paired'] != 'Paired':
            raise ValueError('Run Remote Streaming setup again in the Manager.')
        if host['current_game'] not in (0,config['appId']):
            raise ValueError('Sunshine is streaming a different application. Close that session first.')

    def waiting(self, device, client, remote):
        """Project one deadline without sharing viewer credentials or renewing it."""
        if self.restoring:
            return {'restoring':True}
        with self.lock:
            current = self.current
            if not current or not self.authorized(current):
                return None
            owner = current['device'] == device
            if owner:
                if current['client'] != client or current['remote'] != remote:
                    return None
            elif (not access.active_config(remote) or not local_app(remote)
                  or 'streaming' not in access.devices().get(device,{}).get('scopes',[])
                  or not allowed_peer(remote,client)):
                return None
            remaining = current['deadline'] - time.monotonic()
            # A killed browser may miss visibilitychange. Allow two missed heartbeats.
            if not current.get('background') and remaining > LEASE_SECONDS - 20:
                return {'busy':True}
            if remaining <= 0:
                return {'restoring':True}
            result = {'remainingMs':int(remaining*1000), 'owner':owner}
            if owner:
                result['inputId'] = current['inputId']
            else:
                if 'restoreId' not in current:
                    current['restoreId'] = secrets.token_urlsafe(18)
                result['restoreId'] = current['restoreId']
            return result

    def reconnect(self, device, client, remote, input_id, *, restore=False):
        with self.lock:
            pending = self.waiting(device,client,remote)
            if not input_id or not pending or not pending.get('remainingMs'):
                raise PermissionError
            current = self.current
            if restore:
                if input_id != pending.get('restoreId',pending.get('inputId')):
                    raise PermissionError
                self.end()
                return
            if not pending['owner'] or pending['inputId'] != input_id:
                raise PermissionError
            options = current['startOptions']
            result, token = self.begin(device,client,dict(options,replaceLease=current['id'],
                replaceInputId=input_id,reuseCapture=True),remote=remote)
            result['resumeOptions'] = options
            return result, token

    def begin(self, device, client, options, *, remote=None):
        remote = self.remote if remote is None else remote
        if self.done.is_set() or not local_app(remote) or not allowed_peer(remote, client):
            raise PermissionError
        (match_display,preset,selection,output,virtual,virtual_refresh,virtual_scale,replacement,
         isolate,reuse) = self.start_options(options)
        recovery_notice = ''
        with self.lock:
            approved = access.devices().get(device,{})
            if (self.done.is_set() or 'streaming' not in approved.get('scopes',[])
                    or not access.active_config(remote) or not streaming_enabled()):
                raise PermissionError
            current = self.current
            mode = session_kind()
            if mode in ('transition','unavailable'):
                raise ValueError(stream_session_issue(mode,{}))
            if 'expectedSession' in options:
                if options['expectedSession'] != mode:
                    raise ValueError('The graphical session changed before capture started.')
                require_capture_idle()
                if mode != 'game' and remote_layout.journal_path().exists():
                    raise ValueError('Waiting for desktop display recovery.')
            custom_id = options.get('streamingProfile','')
            custom = None
            if custom_id and replacement is None:
                custom = self.layout.profiles.load().get('streamingProfiles',{}).get(custom_id)
                if not custom or custom!=options.get('streamingSnapshot'):
                    raise ValueError('Streaming profile changed or unavailable. Synchronize before starting.')
            isolate = isolate or bool(custom_id) or (
                replacement is not None and virtual and options.get('physicalMode')=='custom')
            if virtual and mode != 'wayland':
                raise ValueError('Virtual Display requires KDE Plasma Wayland Desktop Mode.')
            if mode == 'game':
                if selection == 'profile':
                    raise ValueError('Display profiles require KDE Desktop Mode.')
                selection = 'current'
            if replacement is not None:
                if (not current or current['id'] != replacement or current['device'] != device
                        or current['client'] != client or current['remote'] != remote or not self.authorized(current)
                        or time.monotonic() >= current['deadline'] or mode != current['mode']
                        or options.get('replaceInputId',current['inputId'])!=current['inputId']):
                    raise PermissionError
                same_temp_custom = (virtual and options.get('physicalMode')=='custom'
                                    and current.get('physicalMode')=='custom'
                                    and custom_id==current.get('streamingProfile',''))
                if (bool(current.get('virtual')) != virtual
                        or (not same_temp_custom and custom_id!=current.get('streamingProfile',''))
                        or (virtual and isolate!=current.get('isolate',False))):
                    raise ValueError('Stop streaming before changing Virtual Display.')
                if virtual:
                    if output and output != current['virtual']['id']:
                        raise ValueError('Stop streaming before switching displays.')
                    targeted = current['virtual'],[],''
                else:
                    targeted = self.capture_target(output,mode)
            else:
                if current and self.authorized(current) and time.monotonic() < current['deadline']:
                    raise ValueError('Another approved device is already using Remote Streaming.')
                self.end()
                if virtual and not output and remote_layout.journal_path().exists() and self.layout:
                    with release.installation_lock():
                        self.recover_layout(force=True,capture_stopped=True,reconcile_only=True)
                if virtual and (output or remote_layout.journal_path().exists()):
                    raise ValueError('Resolve display recovery before starting Virtual Display.')
                if remote_layout.journal_path().exists():
                    if selection == 'profile':
                        raise ValueError('Resolve display recovery before streaming with a temporary profile.')
                    if selection == 'adaptive':
                        selection = 'current'
                        recovery_notice = 'Display recovery is pending. Streaming with the current layout.'
                targeted = self.capture_target(output,mode) if selection == 'current' and not virtual else None
            config = settings()
            if virtual:
                if not virtual_supported(config,mode):
                    raise ValueError('Virtual Display requires managed Sunshine with Automatic or KWin capture.')
                automatic = options.get('automaticResolution')
                if type(automatic) is not bool:
                    raise ValueError('Update Remote before using Virtual Display.')
                display_size=options.get('virtualResolution',preset[0])
                dimensions = virtual_dimensions(display_size,automatic,options.get('viewport') if automatic or 'orientation' in options else None,
                                                options.get('orientation','auto'))
                # Older clients tied stream resolution to virtual output size.
                independent = 'virtualResolution' in options
                virtual_size = dimensions
            if not config.get('appId'):
                raise ValueError('Configure Remote Streaming in the Manager first.')
            lease_id = replacement or secrets.token_urlsafe(18)
            layout_notice = current.get('layoutNotice','') if replacement is not None else recovery_notice
            layout_changed = current.get('layoutChanged',False) if replacement is not None else virtual
            with release.installation_lock():
                if replacement is None and (virtual or (
                        self.layout and mode == 'wayland' and selection != 'current' and config.get('managed'))):
                    require_capture_idle()
                try:
                    reused_capture = False
                    if replacement is not None:
                        current['restarting'] = True
                        resizing = virtual and (virtual_size!=current.get('virtualSize',current['dimensions'])
                            or virtual_refresh!=current.get('virtualRefresh',60)
                            or virtual_scale!=current.get('virtualScale',100) or current.get('modePending'))
                        same_target = virtual or targeted[0] == current.get('display')
                        if reuse and same_target and not current.get('realign') and active(BRIDGE_UNIT) and (not config['managed'] or active(HOST_UNIT)):
                            # Reuse the pinned bridge and managed host only after its old
                            # WebRTC resource has been explicitly released.
                            self.release_transport(current)
                            reused_capture = True
                            if resizing:
                                # Sunshine can retain the desktop application after the
                                # WebRTC resource is deleted. Stop only our managed capture
                                # before changing its KWin output; keep the layout journal.
                                self.stop_media(current)
                                reused_capture = False
                        else:
                            self.stop_media(current)
                            current['resource'] = None
                        if resizing:
                            require_capture_idle()
                            current['modePending'] = True
                            targeted = self.layout.change_virtual(lease_id,current['virtual'],virtual_size,virtual_refresh,virtual_scale/100),[],''
                    elif virtual:
                        targeted = self.layout.open_virtual(lease_id,dimensions,virtual_refresh,virtual_scale/100,
                                                            **({'custom':custom} if custom else
                                                               {'extend':True} if not isolate and options.get('physicalMode')=='keep' else {})),[],''
                    elif self.layout and mode != 'game' and selection != 'current':
                        if selection != 'current' and mode == 'wayland' and not config.get('managed'):
                            if selection == 'profile':
                                raise ValueError('Profile streaming requires Sunshine managed by Bazzite Companion.')
                            layout_notice = 'Sunshine uses an existing capture configuration. Keeping the current layout.'
                        else:
                            layout_notice = self.layout.apply(selection,{**options,'_layoutSession':lease_id}) or layout_notice
                            layout_changed = not layout_notice and remote_layout.journal_path().exists()
                    if targeted is None:
                        targeted = self.capture_target('',mode)
                    display,alternatives,notice = targeted
                    if virtual:
                        layout_notice = f"Virtual Display · {display['mode']} Hz · {virtual_scale}% scale · SDR"
                    if not display and mode == 'wayland' and selection != 'current' and remote_layout.journal_path().exists():
                        raise ValueError('Sunshine could not identify an output in the temporary KDE layout.')
                    if config.get('managed'):
                        remember_audio_output()
                    if not reused_capture:
                        display,fallback = start_capture(config,mode,display,alternatives)
                        notice = fallback or notice
                    if virtual:
                        virtual_choice = virtual_size,independent,automatic
                    else:
                        virtual_choice = None
                    dimensions,limit_notice = stream_dimensions(options,preset,match_display,display,virtual_choice)
                    layout_notice += limit_notice
                    desktop_entry(config)
                    start_bridge(config,remote['bind'])
                    self.verify_pairing(config,{'device':device,'digest':approved['digest'],'remote':remote})
                except (*remote_layout.LIFECYCLE_ERRORS,HTTPException,KeyError,ValueError,PermissionError) as error:
                    bcm_log.record('streaming', f'{mode}-capture-failed', error)
                    try:
                        stop()
                    finally:
                        if replacement is not None:
                            current['deadline'] = time.monotonic()+LEASE_SECONDS
                        elif selection != 'current' or virtual:
                            self.recover_layout(force=True)
                    raise
            token = secrets.token_urlsafe(32)
            input_id = secrets.token_urlsafe(18)
            applied_physical_mode = ('custom' if (custom_id or options.get('physicalMode')=='custom')
                                     else 'off' if isolate else 'keep')
            self.current = {'streamingProfile':custom_id,'physicalMode':applied_physical_mode,
                            'virtual':display if virtual else None,'virtualSize':virtual_size if virtual else None,
                            'display':display,'isolate':isolate,'virtualRefresh':virtual_refresh if virtual else None,
                            'virtualScale':virtual_scale if virtual else None,
                            'exclusive':bool(replacement and current.get('exclusive')),'device':device,'digest':approved['digest'],'token':token,'client':client,'id':lease_id,
                            'deadline':time.monotonic()+LEASE_SECONDS,'mode':mode,'quality':preset,'config':config,
                            'dimensions':dimensions,'resource':None,'probeUntil':time.monotonic()+35,'layoutNotice':layout_notice,'inputId':input_id,'remote':remote}
            self.current['layoutChanged'] = layout_changed
            self.current['startOptions'] = {key:options[key] for key in (
                'resolution','fps','bitrate','configuration','profile','virtualDisplay','virtualResolution',
                'virtualRefresh','virtualScale','automaticResolution','viewport','orientation','physicalMode',
                'turnOffMonitors','streamingProfile','streamingSnapshot') if key in options}
            self.current['startOptions']['display'] = display.get('id','') if display else ''
            if self.monitor is None:
                self.monitor = threading.Thread(target=self.watch,daemon=True,name='Bazzite Companion streaming leases')
                self.monitor.start()
            self.lease_changed.notify()
            self.changed()
        _,fps,bitrate = preset
        query = urlencode({'hostId':config['hostId'],'appId':config['appId'],'videoSize':'custom',
                           'videoSizeCustom.width':dimensions[0],'videoSizeCustom.height':dimensions[1],'fps':fps,
                           'bitrate':bitrate,'hdr':'false','dataTransport':'webrtc','language':'en'})
        return {'path':PREFIX+'stream.html?'+query,'lease':lease_id,'display':display,
                'captureNotice':' '.join(part for part in (layout_notice,notice) if part),'textMode':mode,
                'negotiated':{'width':dimensions[0],'height':dimensions[1],'fps':fps,'bitrate':bitrate},
                'virtualSize':virtual_size if virtual else None,
                'inputId':input_id},token

    def authorized_input(self, device, client, lease_id, insert, *, input_id=None, remote=None):
        with self.lock:
            current = self.current
            if (not current or current['device'] != device or current['client'] != client
                    or (remote is not None and current['remote'] != remote)
                    or current['id'] != lease_id or (input_id is not None and current['inputId'] != input_id)
                    or not current['resource'] or not self.authorized(current)
                    or time.monotonic() >= current['deadline'] or not active(BRIDGE_UNIT)
                    or session_kind() != current['mode']):
                raise PermissionError
            if current['mode'] not in ('wayland','game'):
                raise ValueError('Input requires KDE Wayland or a supported Game Mode session.')
            return insert()

    insert_text = authorized_input

    def update_layout(self, device, client, options, *, remote=None):
        """Change or edit the physical display layout during an active Virtual Display stream."""
        if not isinstance(options, dict):
            raise ValueError('Invalid layout update request.')
        lease_id = options.get('lease')
        input_id = options.get('inputId')
        physical_mode = options.get('physicalMode')
        if physical_mode not in ('keep', 'off', 'custom'):
            raise ValueError('Choose Keep Current Layout, Turn Off or Custom Layout.')
        custom_id = options.get('streamingProfile', '') or ''
        if not isinstance(custom_id, str) or (custom_id and not re.fullmatch('[a-f0-9]{32}', custom_id)):
            raise ValueError('Choose a valid streaming profile.')
        snapshot = options.get('streamingSnapshot')
        temporary = bool(options.get('temporary'))
        with self.lock:
            current = self.current
            if (not current or current['device'] != device or current['client'] != client
                    or (remote is not None and current['remote'] != remote)
                    or current['id'] != lease_id or (input_id is not None and current['inputId'] != input_id)
                    or not current['resource'] or not self.authorized(current)
                    or time.monotonic() >= current['deadline'] or not active(BRIDGE_UNIT)):
                raise PermissionError
            if not current.get('virtual') or current.get('mode') != 'wayland' or not self.layout:
                raise ValueError('Live layout changes require an active Virtual Display stream in KDE Plasma Wayland.')
            if not active(HOST_UNIT):
                raise ValueError('Sunshine closed before the display layout update.')
            custom = None
            if physical_mode == 'custom':
                if temporary:
                    if not isinstance(snapshot, dict) or not snapshot:
                        raise ValueError('Choose a valid temporary layout.')
                    custom = snapshot
                else:
                    custom = self.layout.profiles.load().get('streamingProfiles', {}).get(custom_id)
                    if not custom or (snapshot is not None and snapshot != custom):
                        raise ValueError('Streaming profile changed or unavailable. Review the saved layout and try again.')
            result = self.layout.update_virtual_layout(
                current['id'], current['virtual'], physical_mode, custom=custom)
            current.setdefault('startOptions',{}).update(physicalMode=physical_mode,turnOffMonitors=physical_mode=='off',
                streamingProfile=custom_id if physical_mode=='custom' and not temporary else '',
                streamingSnapshot=custom if physical_mode=='custom' else None)
            current['physicalMode'] = physical_mode
            current['streamingProfile'] = custom_id if (physical_mode == 'custom' and not temporary) else ''
            current['isolate'] = physical_mode in ('off', 'custom')
            current['exclusive'] = physical_mode in ('off', 'custom')
            current['realign'] = bool(result['realign'])
            current['realignFromLayout'] = bool(result['realign'])
            current['deadline'] = time.monotonic() + LEASE_SECONDS
            return {
                'ok': True,
                'realign': bool(result['realign']),
                'physicalMode': physical_mode,
                'streamingProfile': current['streamingProfile'],
                'temporary': temporary and physical_mode == 'custom',
            }

    def refresh(self, device, lease_id, *, client=None, remote=None, report=None, video=None, input_id=None, background=False):
        with self.lock:
            current = self.current
            if (not current or current['device'] != device or current['id'] != lease_id
                    or (client is not None and current['client'] != client)
                    or (remote is not None and current['remote'] != remote) or (input_id is not None and current['inputId']!=input_id)
                    or not self.authorized(current) or not active(BRIDGE_UNIT)
                    or time.monotonic() >= current['deadline']):
                raise PermissionError
            if background:
                if not current.get('background'):
                    current['background'] = True
                    current['deadline'] = time.monotonic()+BACKGROUND_LEASE_SECONDS
                    self.changed()
                return bool(current['resource'])
            if current.pop('missedHeartbeat',False) or current.get('background') or 'restoreId' in current:
                current.pop('restoreId',None)
                self.changed()
            current['background'] = False
            if current['resource']:
                current['deadline'] = time.monotonic()+LEASE_SECONDS
                if (current.get('virtual') and current.get('isolate') and not current.get('exclusive') and not current.get('restarting')
                        and video == [current['inputId'],*current['dimensions']]):
                    try:
                        if not active(HOST_UNIT):
                            raise ValueError('Sunshine closed before the display switch.')
                        current['realign'] = self.layout.change_virtual(lease_id,current['virtual']) is not False
                        current['exclusive'] = True
                    except remote_layout.LIFECYCLE_ERRORS:
                        self.end()
                        raise
                if current.get('exclusive') and report is not None:
                    report['exclusive'] = True
                    if not current.get('realignFromLayout'):
                        report['realign'] = current.get('realign',False)
                # Only inspect the managed host during Game Mode viewer startup.
                # Never expose raw logs or interpret an old disconnect as a fault.
                if (report is not None and current['mode'] == 'game' and current['config'].get('managed')
                        and time.monotonic() < current['probeUntil']):
                    _, connected, tail = capture_log(current['config']).rpartition('CLIENT CONNECTED')
                    if connected and 'CLIENT DISCONNECTED' not in tail and tail.count("Couldn't get drm fb for plane [0]") >= 30:
                        report['missingFramebuffer'] = True
            return bool(current['resource'])

    def release_transport(self, current):
        if current['resource']:
            with bridge(current['config'],'DELETE',current['resource']) as response:
                response.read(4096)
                if response.status >= 400 and response.status != 404:
                    raise ValueError('The previous viewer could not release its transport.')
            current['resource'] = None

    def stop_media(self, current):
        try:
            if current['resource'] and active(BRIDGE_UNIT):
                with bridge(current['config'],'DELETE',current['resource']) as response:
                    response.read(4096)
        except (OSError,HTTPException):
            pass
        finally:
            stop()

    def end(self, device=None, lease_id=None, *, client=None, remote=None, input_id=None):
        with self.lock:
            current = self.current
            if (not current or (remote is not None and current['remote'] != remote)
                    or (device is not None and (current['device'] != device or current['id'] != lease_id))
                    or (input_id is not None and current['inputId']!=input_id)):
                return
            if client is not None and current['client'] != client:
                raise PermissionError
            self._finish_session(current)

    def _finish_session(self, current):
        """Detach under the session lock and recover even if media shutdown fails."""
        self.restoring = True
        self.current = None
        self.changed()
        stopped = False
        try:
            self.stop_media(current)
            stopped = True
        finally:
            try:
                if current.get('layoutChanged'):
                    self.recover_layout(force=True,capture_stopped=stopped)
            finally:
                self.restoring = False
                self.changed()

    def layout_pending(self):
        with self.lock:
            return self.current is None and remote_layout.journal_path().exists()

    def recovery_status(self, mode=None):
        if self.restoring:
            return 'restoring'
        if not remote_layout.journal_path().exists():
            return 'clear'
        if self.current is not None:
            return 'temporary' if self.current.get('layoutChanged') else 'pending'
        if self.recovery_phase == 'restoring':
            return 'restoring'
        if mode is not None and mode != 'wayland':
            return 'unavailable'
        return 'failed' if self.recovery_phase == 'failed' else 'pending'

    def keep_current_layout(self):
        with self.lock, release.installation_lock():
            if self.current is not None:
                raise ValueError('Stop Remote Streaming before accepting the current display layout.')
            if self.layout and remote_layout.journal_path().exists():
                self.layout.keep_current(require_capture_idle)
                self.recovery_due = self.recovery_failures = 0
                self.recovery_phase = 'clear'

    def retry_layout_recovery(self):
        with self.lock, release.installation_lock():
            if self.current is not None:
                raise ValueError('Stop the active stream before restoring the saved display layout.')
            path = remote_layout.journal_path()
            if not path.exists():
                return False
            if not self.layout or session_kind() != 'wayland':
                raise ValueError('Open a KDE Wayland desktop to retry display recovery.')
            self.recovery_due = self.recovery_failures = 0
            # A user-requested retry gets a fresh bounded correction budget.
            # Keep the original snapshot intact until KDE verifies restoration.
            if not self.recover_layout(force=True,capture_stopped=True,reset_attempts=True):
                raise ValueError('KDE could not verify the saved layout. The recovery snapshot is still available for another retry.')
            return True

    def close(self):
        with self.lease_changed:
            self.done.set()
            self.lease_changed.notify()
        try:
            self.end()
        finally:
            self.recover_layout()

    def watch(self):
        while True:
            with self.lease_changed:
                self.lease_changed.wait_for(lambda: self.current is not None or self.done.is_set())
            if self.done.wait(4):
                return
            with self.lock:
                current = self.current
                if not current:
                    continue
                try:
                    if (time.monotonic() >= current['deadline'] or not self.authorized(current)
                            or (not current.get('restarting') and not active(BRIDGE_UNIT))
                            or (current['config']['managed'] and not current.get('restarting') and not active(HOST_UNIT))
                            or (current.get('virtual') and not kwin_virtual.alive(self.layout.virtual_socket))
                            or session_kind() != current['mode']):
                        self.end()
                    elif (not current.get('background') and not current.get('missedHeartbeat')
                          and current['deadline'] - time.monotonic() <= LEASE_SECONDS - 20):
                        current['missedHeartbeat'] = True
                        self.changed()
                except remote_layout.LIFECYCLE_ERRORS:
                    try:
                        self.end()
                    except remote_layout.LIFECYCLE_ERRORS:
                        pass

    def forward(self, token, client, method, path, headers, body, *, remote=None):
        with self.lock:
            lease = self.current
            if (not lease or not token or not secrets.compare_digest(lease['token'],token)
                    or lease['client'] != client or (remote is not None and lease['remote'] != remote)
                    or not self.authorized(lease)
                    or time.monotonic() >= lease['deadline']):
                raise PermissionError
            config = lease['config']
            tailnet = access.mode(lease['remote']) == 'tailscale'
            url = urlsplit(path)
            route = url.path.removeprefix(PREFIX)
            query = parse_qs(url.query, max_num_fields=24)
            static = method == 'GET' and STATIC.fullmatch(route)
            mime = headers.get('Content-Type','').split(';',1)[0]
            if static:
                upstream = route
            elif method == 'GET' and route in ('api/authenticate','api/user','api/role',
                                               'api/settings/default','api/settings/permissions'):
                if query:
                    raise PermissionError
                upstream = route
            elif method == 'OPTIONS' and route == WEBRTC:
                upstream = WEBRTC
            elif method == 'POST' and route == WEBRTC and mime == 'application/sdp':
                if lease['resource']:
                    raise PermissionError
                check_offer(body,config,lease['quality'],lease['dimensions'])
                body = local_ice(body, client, replace_mdns=not tailnet)
                upstream = WEBRTC
            elif method in ('PATCH','DELETE') and route == lease['resource'] and STREAM.fullmatch(route):
                if method == 'PATCH':
                    if mime != 'application/trickle-ice-sdpfrag':
                        raise PermissionError
                    body = local_ice(body, client, replace_mdns=not tailnet)
                upstream = route
            else:
                raise PermissionError
            etag = headers.get('If-Match') if method == 'PATCH' else None
            if etag and (len(etag) > 160 or '\r' in etag or '\n' in etag):
                raise PermissionError
            with bridge(config, method, upstream, body=body or None, mime=mime or None, etag=etag) as response:
                if response.status >= 400:
                    return response.status,b'Local streaming request failed.','text/plain',{}
                result = response.read(6_000_001)
                if len(result) > 6_000_000:
                    raise ValueError('Streaming response is too large.')
                code = response.status
                extra = {}
                if method == 'POST' and code == 201:
                    location = response.getheader('Location','')
                    if not location.startswith(PREFIX) or not STREAM.fullmatch(location[len(PREFIX):]):
                        stop_unit(BRIDGE_UNIT)
                        raise ValueError('Moonlight Web Stream returned an invalid session path.')
                    lease['resource'] = location[len(PREFIX):]
                    extra['Location'] = location
                    result = local_ice(result, lease['remote']['bind'])
                if method == 'DELETE' and code < 400:
                    lease['resource'] = None
                for header in ('Accept-Post','ETag'):
                    if value := response.getheader(header):
                        extra[header] = value
                for value in response.headers.get_all('Link', []):
                    if 'ice-server' in value:
                        raise ValueError('External ICE services are disabled.')
                if route == 'stream.html':
                    # The upstream viewer logs keyboard events and clipboard payloads via console.debug.
                    result = result.replace(b'<script src=stream.js>', (
                        # Keep the iframe dark before first paint,
                        # and let the parent sample standard pads once over the authenticated control stream.
                        b'<style>html,body,#root,video,canvas,.video-stream{background:var(--bg,#090a0f)!important}</style>'
                        b'<script>try{const p=window.parent&&window.parent!==window?window.parent.document.documentElement:null;'
                        b'const s=p&&getComputedStyle(p);const bg="#090a0f";'
                        b'if(bg){document.documentElement.style.setProperty("--bg",bg);'
                        b'document.documentElement.style.background=bg;}'
                        b'if(s&&s.colorScheme)document.documentElement.style.colorScheme=s.colorScheme;}catch{}'
                        b'console.debug=()=>{};'
                        b'Object.defineProperty(navigator,"getGamepads",{value:()=>[]});'
                        b'for(const t of ["gamepadconnected","gamepaddisconnected"])'
                        b'window.addEventListener(t,e=>e.stopImmediatePropagation(),true);'
                        b'if(window.RTCPeerConnection){'
                        b'window.RTCPeerConnection=new Proxy(window.RTCPeerConnection,{construct(target,args){'
                        b'return window.bcmStreamingPeer=new target(...args);}});}</script><script src=stream.js>'),1)
                    extra['Content-Security-Policy'] = stream_csp(result)
                return code,result,response.getheader('Content-Type','application/octet-stream'),extra


def stream_csp(html):
    scripts = re.findall(rb'<script>(.*?)</script>', html, re.S)
    hashes = ' '.join("'sha256-"+base64.b64encode(hashlib.sha256(script).digest()).decode()+"'" for script in scripts)
    return ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval' " + hashes + "; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; connect-src 'self'; media-src 'self' blob:; worker-src 'self' blob:; "
            "frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
