"""Hardware probes and encoder capabilities."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
from streaming_provider import (NATIVE, command)

GPU_VENDORS = {'0x1002': 'AMD', '0x10de': 'NVIDIA', '0x8086': 'Intel'}
CAPTURE_LABELS = {'auto': 'Automatic', 'kms': 'KMS (DRM)', 'kwin': 'KWin ScreenCast',
                  'x11': 'X11', 'wlr': 'wlroots', 'portal': 'XDG Portal', 'nvfbc': 'NvFBC'}
DRM_SYSFS = Path('/sys/class/drm')
DRI_DEVICE_DIR = Path('/dev/dri')
NVIDIA_MODULE = Path('/sys/module/nvidia')
HDR_NOTE = ('Linux Sunshine advertises 10-bit HDR through HEVC or AV1 Main10 modes. '
            'HDR also depends on the client, codec and active session; Bazzite Companion Remote requests SDR.')
def kms_permission(binary):
    # The upstream RPM carries permitted capabilities. Sunshine enables the
    # DRM capability only in its capture worker.
    try:
        caps = os.getxattr(binary,'security.capability')
        return bool(int.from_bytes(caps[4:8],'little') & (1 << 21))
    except OSError:
        return False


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
