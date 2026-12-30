"""Sunshine detection, paths and verified downloads shared by streaming and dependency checks.

This layer never imports remote_streaming or host_dependencies.
"""
from __future__ import annotations

import hashlib
import platform
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

import bcm_paths
import remote_access as access

APP_ID = 'dev.lizardbyte.app.Sunshine'
BRIDGE_VERSION = 'v3.0.2'
BRIDGE_ASSETS = {
    'x86_64': '4b6de5c1c35553e9d35bd67a3343ebd01f67d0a4216116c09b78b12adccc03df',
    'aarch64': '0a358a0b44e42cd15a77d42c193c518f19d35e4423b77499745afd78f803ae73',
}
NATIVE = Path('/usr/bin/sunshine')
SUNSHINE_ASSETS = {
    'x86_64': '6f80297a853bcf8cda114ff131b5c0a8c9a4d96a2a9c3dee1f04c39c54206846',
    'aarch64': 'd352134d9e6161ac1e3d7d1699fb0e5eff0a3460eee4d5cc131d52b04cb91152',
}
HOME = Path.home()
ROOT = bcm_paths.streaming_dir(access.ROOT)
SETTINGS = ROOT / 'settings.json'
BRIDGE_CONFIG = ROOT / 'bridge.json'
ARTIFACTS = bcm_paths.streaming_dir(bcm_paths.data_dir(HOME))
ARTIFACT = ARTIFACTS / BRIDGE_VERSION
EXTERNAL_UNITS = (f'app-{APP_ID}.service', 'sunshine.service', 'sunshine-kms.service',
                  'homebrew.sunshine.service', 'homebrew.sunshine-beta.service')


# Official Sunshine Fedora RPMs ship the KMS worker and its file capabilities.
# Keep the release aligned with the managed desktop runtime.
SUNSHINE_VERSION = '2026.914.233613'
PORTABLE = ARTIFACTS / ('sunshine-' + SUNSHINE_VERSION)
SUNSHINE_RPMS = {
    ('43','x86_64'): 'e44612e6e85458a183dc47a535c93c367ecf7f260b05daeac54bf0f4f5637080',
    ('43','aarch64'): 'c57db800dc688b52fa2237ca1ceee55b76f5caa057c27d44b6888d3cfd783889',
    ('44','x86_64'): '2abb16033ecde677f5c45322b39b6d6ae4cf297ac3e36707aa90bd3911d0e00f',
    ('44','aarch64'): '1b2782828cc998c160eb5545082783e278df2f94d72b603a92143ffc7295f50c',
    ('45','x86_64'): 'a46b83e8c8e6c8fc2e0601464b43e9c3fd2f67907a23b537ea64ff58ba4fadf3',
    ('45','aarch64'): 'b46d98b0f675833814e61372c26faf35f128e137a4f4763d1b083dfbca87a7e2',
    ('46','x86_64'): '451c6c1ccee6edaa8734f12cd3fb9b0ffe2ce3d21cfe2681c9e9fd8c17c859c1',
    ('46','aarch64'): '92e1b0cadfb2055fe5c8a52e3b9082147d20d951f21aac7efa50e89a9873b4ac',
}


def sunshine_rpm():
    if not Path('/run/ostree-booted').exists() or not shutil.which('gamescope'):
        return None
    if not any(Path('/usr/share/wayland-sessions').glob('gamescope*.desktop')):
        return None
    try:
        host = platform.freedesktop_os_release()
    except OSError:
        return None
    version = host.get('VERSION_ID','').split('.')[0]
    arch = platform.machine()
    digest = SUNSHINE_RPMS.get((version,arch))
    if host.get('ID') == 'bazzite' and digest:
        return f'Sunshine-{SUNSHINE_VERSION}-1.fc{version}.{arch}',digest
    return None


def command(*args, timeout=8):
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)


def active(unit):
    try:
        return command('systemctl', '--user', 'is-active', '--quiet', unit, timeout=3).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def settings():
    return access.read(SETTINGS, {})


def flatpak_locations():
    if not shutil.which('flatpak'):
        return []
    return [scope for scope in ('--user', '--system')
            if command('flatpak', 'info', scope, APP_ID).returncode == 0]


def provider():
    flats = flatpak_locations()
    native = shutil.which('sunshine')
    units = [unit for unit in EXTERNAL_UNITS if active(unit)]
    brew_units = [unit for unit in EXTERNAL_UNITS if unit.startswith('homebrew.') and
                  command('systemctl','--user','cat',unit,timeout=3).returncode == 0]
    if len(units) > 1 or len(flats) > 1 or (flats and (native or brew_units)):
        raise ValueError('Multiple Sunshine installations or services were detected. Keep one active installation.')
    if flats:
        return 'flatpak', flats[0], units
    if native or units or brew_units:
        return 'native', native or '', units
    return None, '', []


def download_verified(url, target, sha, limit):
    opener = build_opener(ProxyHandler({}))
    with opener.open(url, timeout=25) as source, target.open('wb') as file:
        if urlsplit(source.geturl()).scheme != 'https':
            raise ValueError('Streaming component downloads require HTTPS.')
        digest = hashlib.sha256()
        while chunk := source.read(64 * 1024):
            limit -= len(chunk)
            if limit < 0:
                raise ValueError('The streaming component download is too large.')
            digest.update(chunk)
            file.write(chunk)
        if digest.hexdigest() != sha:
            raise ValueError('The streaming component download checksum is invalid.')
