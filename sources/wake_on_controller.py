"""Discover Linux controller wake controls and apply reversible desktop settings."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from collections import Counter
from dataclasses import dataclass, field as dataclass_field
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path

import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

# Isolated Python (-I) omits the script directory from sys.path. Privileged
# helper invocations from temporary staging directories, the installed backend
# or an extracted payload must still import sibling backend modules.
try:
    _SCRIPT_DIRECTORY = str(Path(__file__).resolve().parent)
except (NameError, OSError, ValueError):
    _SCRIPT_DIRECTORY = ''
if _SCRIPT_DIRECTORY and _SCRIPT_DIRECTORY not in sys.path:
    sys.path.insert(0, _SCRIPT_DIRECTORY)

import controller_bt_audio

BLUEZ = 'org.bluez'
DEVICE = BLUEZ + '.Device1'
ADAPTER = BLUEZ + '.Adapter1'
KEY = re.compile(r'(bt|usb|adapter|hub)-[a-f0-9]{32}')
ADDRESS = re.compile(r'(?:[\da-f]{2}:){5}[\da-f]{2}', re.I)
RULE_PREFIX = '90-bazzite-companion-manager-wake-'
USB_STATE = Path('/var/lib/bazzite-companion-manager-wake')
UDEV_RULES = Path('/etc/udev/rules.d')
USB_ID = re.compile(r'[0-9a-f]{4}')
PORT = re.compile(r'[A-Za-z0-9_.:+-]{1,240}')
SERIAL = re.compile(r'[A-Za-z0-9_.:+-]{1,128}')
RECEIVER = 'Wireless receiver'
WAKE_VALUES = {'enabled': True, 'disabled': False}
RESUME_WINDOW = 6
CONTROLLER, GENERIC, UNCLASSIFIED = "Controller", "Generic Device", "Unclassified"
DEVICE_CLASSES = (CONTROLLER, GENERIC, UNCLASSIFIED)
DEVICE_CATEGORIES = (
    'Controllers',
    'Wireless Receivers',
    'Mice',
    'Keyboards',
    'Audio Devices',
    'Other Devices',
    'Uncategorized',
)
DEVICE_TYPE_OPTIONS = (
    'Automatic',
    'Controller',
    'Wireless Receiver',
    'Mouse',
    'Keyboard',
    'Audio Device',
    'Other Device',
)


DEVICE_TYPE_TO_CLASS = {
    'Controller': CONTROLLER,
    'Wireless Receiver': CONTROLLER,
    'Mouse': GENERIC,
    'Keyboard': GENERIC,
    'Audio Device': GENERIC,
    'Other Device': UNCLASSIFIED,
}
CATEGORY_TO_DEVICE_TYPE = {
    'Controllers': 'Controller',
    'Wireless Receivers': 'Wireless Receiver',
    'Mice': 'Mouse',
    'Keyboards': 'Keyboard',
    'Audio Devices': 'Audio Device',
    'Other Devices': 'Other Device',
    'Uncategorized': 'Uncategorized',
}


def categorize_device(row):
    """Map an inventory device row to its ordered Devices & Wake category."""
    override = str(row.get('deviceTypeOverride') or '').strip()
    mapping = {
        'Controller': 'Controllers',
        'Wireless Receiver': 'Wireless Receivers',
        'Mouse': 'Mice',
        'Keyboard': 'Keyboards',
        'Audio Device': 'Audio Devices',
        'Other Device': 'Other Devices',
    }
    if override in mapping:
        return mapping[override]
    if row.get('receiver') or row.get('steamReceiver') or row.get('kind') == RECEIVER or row.get('connection') == RECEIVER:
        return 'Wireless Receivers'
    if row.get('deviceClass') == CONTROLLER or row.get('classification') == CONTROLLER:
        return 'Controllers'
    return 'Uncategorized'
INPUT_EVENT = struct.Struct("@llHHi")
OBSERVED = {}
OBSERVED_LOCK = threading.Lock()
SYSFS = Path('/sys')
POWER_SUPPLY = SYSFS / 'class' / 'power_supply'
BATTERY_KEYWORDS = re.compile(
    r'dualsense|dualshock|playstation|sony|xbox|xpad|nintendo|joy-?con|switch|steam|hidpp|gamepad|controller',
    re.I)
MAC_TEXT = re.compile(r'(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}|(?:[0-9a-f]{2}_){5}[0-9a-f]{2}', re.I)
BATTERY_STATUS = {'charging':'Charging', 'discharging':'Discharging', 'full':'Full'}
HID_NODE = re.compile(r'^[0-9a-fA-F]{4}:[0-9a-fA-F]{4}:[0-9a-fA-F]{4}\.[0-9]+$')
BATTERY_DESCRIPTOR_STOPWORDS = frozenset({
    'wireless', 'controller', 'controllers', 'gamepad', 'gamepads', 'battery', 'batteries',
    'device', 'devices', 'bluetooth', 'receiver', 'adapter', 'usb', 'sony', 'microsoft',
    'nintendo', 'valve', 'gaming', 'game', 'pad', 'pads',
})
KNOWN_AUDIO_CONTROLLERS = frozenset({
    ('054c', '0ce6'), ('054c', '0df2'),
    ('054c', '05c4'), ('054c', '09cc'), ('054c', '0ba0'),
})
DUALSENSE_BLUETOOTH_PAIRS = frozenset({('054c', '0ce6'), ('054c', '0df2')})
DUALSHOCK_USB_ONLY_PAIRS = frozenset({
    ('054c', '05c4'), ('054c', '09cc'), ('054c', '0ba0'),
})
AUDIO_USB_ONLY_NOTE = 'Audio output is available over USB only (not supported over Bluetooth on Linux).'
AUDIO_DS4_BLUETOOTH_NOTE = 'DualShock 4 audio output is available over USB only (not supported over Bluetooth on Linux).'
AUDIO_BLUETOOTH_AVAILABLE_NOTE = (
    'Routes audio output (3.5 mm headphone jack or built-in speaker) '
    'over Bluetooth through a managed PipeWire output, without blocking gamepad input.')
AUDIO_BLUETOOTH_UNAVAILABLE_NOTE = (
    'The Bluetooth controller audio device was not detected. Reconnect the controller over Bluetooth.')
AUDIO_BLUETOOTH_OFFLINE_NOTE = 'Connect the controller over USB or Bluetooth to use controller audio output.'
AUDIO_OFFLINE_NOTE = 'Connect over USB to use controller audio output.'
AUDIO_UNAVAILABLE_USB_NOTE = 'No Linux audio output was detected for this USB controller.'
STEAM_VENDOR = '28de'
STEAM_WIRED_PRODUCTS = frozenset({'1102', '1302', '1303', '1305'})
STEAM_RECEIVER_PRODUCTS = frozenset({'1142', '1304'})
STEAM_POWER_SUPPLY_PREFIXES = ('steam-controller', 'steam_controller')


def _battery_read(path, limit=128):
    """Read one bounded regular sysfs file without following symlinks."""
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            return ''
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
        fd = os.open(path, flags)
        try:
            data = os.read(fd, max(1, limit))
        finally:
            os.close(fd)
        return data.decode('utf-8', 'replace').strip()
    except (OSError, ValueError):
        return ''


def _battery_text(value, limit=96):
    text = MAC_TEXT.sub(' ', value or '')
    text = re.sub(r'(?:/[A-Za-z0-9_.+-]+){2,}', ' ', text)
    text = ''.join(ch if ch.isprintable() and ch not in '\r\n\t' else ' ' for ch in text)
    return re.sub(r'\s+', ' ', text).strip()[:limit].strip()


def _battery_capacity(value):
    return int(value) if re.fullmatch(r'[0-9]{1,3}', value or '') and int(value) <= 100 else None


def _battery_status(value):
    return BATTERY_STATUS.get((value or '').strip().casefold(), 'Unknown')


def _within_guard(path, guard):
    try:
        return os.path.commonpath((str(guard), str(path))) == str(guard)
    except (OSError, ValueError):
        return False


def _safe_dir(path, guard):
    try:
        resolved = path.resolve(strict=True)
    except (OSError, ValueError):
        return None
    return resolved if resolved.is_dir() and _within_guard(resolved, guard) else None


def _path_ancestors(path, guard, limit=64):
    result = []
    current = path
    for _ in range(limit):
        if not _within_guard(current, guard):
            break
        result.append(current)
        if current == guard:
            break
        parent = current.parent
        if parent == current:
            break
        current = parent
    return result


def _battery_macs(*values):
    found = set()
    for value in values:
        if not value:
            continue
        for match in MAC_TEXT.findall(str(value)):
            found.add(match.lower().replace('_', ':'))
    return found


def _descriptor_sets(values):
    keys, tokens = set(), set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        key = re.sub(r'[^a-z0-9]+', '', value.casefold())[:96]
        if len(key) >= 4:
            keys.add(key)
        tokens.update(word for word in re.findall(r'[a-z0-9]+', value.casefold())
                      if len(word) >= 4 and word not in BATTERY_DESCRIPTOR_STOPWORDS)
    return keys, tokens


def _descriptor_match(left, right):
    left_keys, left_tokens = left
    right_keys, right_tokens = right
    if left_keys & right_keys:
        return True
    return bool(left_tokens & right_tokens)


def _device_match_evidence(host, devices, classes, monitor, objects, inputs, guard):
    """Build internal matching evidence without exposing addresses or paths."""
    input_info = []
    for node in sorted(inputs, key=str):
        resolved = _safe_dir(node, guard)
        if resolved is None:
            continue
        uniq = _battery_read(resolved / 'uniq') or _battery_read(node / 'uniq')
        name = _battery_read(resolved / 'name') or _battery_read(node / 'name')
        hid = next((parent for parent in _path_ancestors(resolved, guard)
                    if HID_NODE.fullmatch(parent.name)), None)
        usb = None
        try:
            usb = host.usb_parent(resolved)
        except (OSError, ValueError):
            usb = None
        if usb is not None:
            try:
                usb = usb.resolve(strict=True)
            except (OSError, ValueError):
                usb = None
            if usb is not None and not _within_guard(usb, guard):
                usb = None
        input_info.append((resolved, (uniq or '').lower(), name or '', hid, usb))
    result = {}
    aliases = monitor.get('aliases', {})
    for key, target in devices.items():
        macs, anchors, usb_ids, descriptors = set(), set(), set(), [
            target.name, monitor.get('aliases', {}).get(key) if isinstance(aliases, dict) else None,
            *target.names]
        target_path = None
        if isinstance(target.path, Path):
            try:
                target_path = target.path.resolve(strict=True)
            except (OSError, ValueError):
                target_path = target.path
        if target.connection == 'Bluetooth' or str(key).startswith('bt-'):
            props = {}
            if target.path is not None:
                candidate = objects.get(str(target.path), {})
                if isinstance(candidate, dict):
                    props = candidate.get(DEVICE, {})
            address = props.get('Address', '') if isinstance(props, dict) else ''
            if isinstance(address, str) and ADDRESS.fullmatch(address):
                macs.add(address.lower())
            match = re.search(r'dev_((?:[0-9a-f]{2}_){5}[0-9a-f]{2})', str(target.path or ''), re.I)
            if match:
                macs.add(match.group(1).lower().replace('_', ':'))
            if isinstance(props, dict):
                descriptors.extend(value for field in ('Alias', 'Name', 'Modalias')
                                   if isinstance((value := props.get(field)), str))
            for resolved, uniq, name, hid, _usb in input_info:
                if uniq and uniq in macs:
                    descriptors.append(name)
                    if hid is not None:
                        anchors.add(hid)
                    anchors.add(resolved)
        else:
            if target_path is not None and target_path.is_dir() and _within_guard(target_path, guard):
                anchors.add(target_path)
                for field in ('product', 'manufacturer'):
                    value = _battery_read(target_path / field)
                    if value:
                        descriptors.append(value)
            if target.usb:
                vendor, product, serial = target.usb[2], target.usb[3], target.usb[4]
                if (USB_ID.fullmatch(vendor or '') and USB_ID.fullmatch(product or '')
                        and serial and reliable_usb_serial(serial)):
                    usb_ids.add((vendor.lower(), product.lower(), serial.lower()))
            for resolved, _uniq, name, hid, usb in input_info:
                if target_path is not None and (
                        usb == target_path or resolved == target_path or target_path in resolved.parents):
                    descriptors.append(name)
                    if hid is not None:
                        anchors.add(hid)
                    anchors.add(resolved)
        result[key] = {
            'controller': classes.get(key) == CONTROLLER,
            'macs': macs,
            'anchors': {path for path in anchors if path is not None and _within_guard(path, guard)},
            'usb_ids': usb_ids,
            'descriptors': _descriptor_sets(descriptors),
        }
    return result


def _battery_entry_evidence(folder, device_path, guard, entry_name, raw_values, extra_paths):
    macs = _battery_macs(entry_name, *raw_values)
    for path in extra_paths:
        if path is not None:
            macs.update(_battery_macs(str(path.relative_to(guard)) if _within_guard(path, guard) else ''))
    ancestry = set(_path_ancestors(folder, guard))
    if device_path is not None:
        ancestry.update(_path_ancestors(device_path, guard))
    if _within_guard(folder, guard):
        macs.update(_battery_macs(str(folder.relative_to(guard))))
    if device_path is not None and _within_guard(device_path, guard):
        macs.update(_battery_macs(str(device_path.relative_to(guard))))
    for path in [device_path, *([folder] if folder != device_path else [])]:
        if path is None:
            continue
        for relative, limit in (('uniq', 128), ('address', 128)):
            value = _battery_read(path / relative, limit)
            if value:
                macs.update(_battery_macs(value))
    for path in sorted(ancestry, key=lambda item: len(item.parts))[:24]:
        for relative, limit in (('uniq', 128), ('address', 128)):
            value = _battery_read(path / relative, limit)
            if value:
                macs.update(_battery_macs(value))
    usb_ids = set()
    for path in ancestry:
        uevent_text = _battery_read(path / 'uevent', 512)
        if uevent_text:
            macs.update(_battery_macs(uevent_text))
        values = properties(uevent_text) if '=' in uevent_text else {}
        vendor = _battery_read(path / 'idVendor', 16)
        product = _battery_read(path / 'idProduct', 16)
        if values.get('DEVTYPE') == 'usb_device' or (vendor and product):
            if USB_ID.fullmatch(vendor or '') and USB_ID.fullmatch(product or ''):
                serial = _battery_read(path / 'serial', 128) or ''
                if serial:
                    usb_ids.add((vendor.lower(), product.lower(), serial.lower()))
    device_name = _battery_read(device_path / 'name') if device_path is not None else ''
    descriptors = _descriptor_sets([raw_values[0], raw_values[1], device_name, *raw_values[3:]])
    return {'macs': macs, 'ancestry': ancestry, 'usb_ids': usb_ids, 'descriptors': descriptors}


def _battery_matches(evidence, entry):
    strong = {key for key, values in evidence.items()
              if values['anchors'] & entry['ancestry'] or values['macs'] & entry['macs']
              or values['usb_ids'] & entry['usb_ids']}
    if strong:
        return strong
    return {key for key, values in evidence.items()
            if _descriptor_match(values['descriptors'], entry['descriptors'])}


def _battery_context(root=None, *, host=None, home=None):
    """Resolve the guarded power-supply tree and detected controller context."""
    base = Path((host.sysfs if host is not None else SYSFS) / 'class' / 'power_supply'
                if root is None else root)
    nested = base / 'class' / 'power_supply'
    if nested.is_dir():
        base, guard = nested, base
    elif base.name == 'power_supply' and base.parent.name == 'class':
        guard = base.parent.parent
    else:
        guard = base
    try:
        guard = guard.resolve(strict=True)
        entries = sorted(base.iterdir(), key=lambda path: path.name.casefold())[:64]
    except (OSError, ValueError):
        return None
    if host is None:
        candidate = Path(root) if root is not None else SYSFS
        if candidate.name == 'power_supply' and candidate.parent.name == 'class':
            candidate = candidate.parent.parent
        host = Host(sysfs=candidate)
    home = Path(home) if home is not None else Path.home()
    try:
        _, context = _detect(host, home, audio=False)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return {
        'base': base, 'guard': guard, 'entries': entries, 'host': host,
        'home': home, 'context': context,
    }


def _steam_runtime_battery_records(prepared, result):
    host = prepared['host']
    context = prepared['context']
    devices = context['devices']
    monitor = context['monitor']
    aliases = monitor.get('aliases', {}) if isinstance(monitor, dict) else {}
    readers = steam_runtime_state(prepared['home']).get('readers')
    if not isinstance(readers, dict):
        return
    recorded = {row.get('deviceId') for row in result if row.get('deviceId')}
    for node, entry in list(readers.items())[:32]:
        if not isinstance(node, str) or not isinstance(entry, dict) or entry.get('connected') is not True:
            continue
        name = Path(node).name
        if not re.fullmatch(r'hidraw[0-9]+', name):
            continue
        try:
            device = (host.sysfs/'class'/'hidraw'/name/'device').resolve(strict=True)
        except (OSError, ValueError):
            continue
        usb = host.usb_parent(device) or host.usb_parent(device.parent)
        if usb is None:
            continue
        matches = [key for key, target in devices.items()
                   if target.path == usb and target.runtime_node in (None, node)
                   and context['classes'].get(key) == CONTROLLER
                   and getattr(target, 'steam_role', None) != 'receiver'
                   and getattr(target, 'present', True)
                   and getattr(target, 'connected', None) is not False
                   and key not in recorded]
        if len(matches) != 1:
            continue
        key = matches[0]
        capacity = entry.get('capacity')
        capacity = capacity if isinstance(capacity, int) and not isinstance(capacity, bool) and 0 <= capacity <= 100 else None
        status = _battery_status(entry.get('status') if isinstance(entry.get('status'), str) else '')
        if capacity is None and status == 'Unknown':
            continue
        target = devices[key]
        alias = aliases.get(key) if isinstance(aliases, dict) else None
        result.append({
            'name': _battery_text(entry.get('name') if isinstance(entry.get('name'), str) and entry.get('name') else target.name),
            'capacity': capacity,
            'status': status,
            'model': '',
            'deviceId': key,
            'deviceName': alias or target.name,
            'originalName': target.name,
        })
        recorded.add(key)


def _controller_battery_records(prepared):
    guard, host = prepared['guard'], prepared['host']
    context = prepared['context']
    devices = context['devices']
    monitor = context['monitor']
    aliases = monitor.get('aliases', {}) if isinstance(monitor, dict) else {}
    evidence = _device_match_evidence(host, devices, context['classes'],
                                      monitor, context['objects'], context['inputs'], guard)
    result = []
    for entry in prepared['entries']:
        folder = _safe_dir(entry, guard)
        if folder is None:
            continue
        device_path = _safe_dir(folder / 'device', guard)
        name_raw = _battery_read(folder / 'name')
        model_raw = _battery_read(folder / 'model_name')
        if not name_raw and device_path is not None:
            name_raw = _battery_read(device_path / 'name')
        kind = _battery_read(folder / 'type').casefold()
        if entry.name.casefold().startswith('bat') or (name_raw or '').casefold().startswith('bat'):
            continue
        if kind and kind != 'battery':
            continue
        if (_battery_read(folder / 'present').casefold() in ('0', 'false')
                or _battery_read(folder / 'online') == '0'):
            continue
        capacity = _battery_capacity(_battery_read(folder / 'capacity'))
        status = _battery_status(_battery_read(folder / 'status'))
        if capacity is None and status == 'Unknown':
            continue
        driver = ''
        try:
            if (folder / 'driver').is_symlink():
                driver = Path(os.readlink(folder / 'driver')).name[:96]
        except OSError:
            pass
        uevent_raw = _battery_read(folder / 'uevent', 1024)
        device_uevent = _battery_read(device_path / 'uevent', 1024) if device_path is not None else ''
        raw_name = name_raw
        if not raw_name:
            raw_name = model_raw or ('Steam Controller' if entry.name.casefold().startswith(
                STEAM_POWER_SUPPLY_PREFIXES) else 'Controller battery')
        name = _battery_text(raw_name)
        model = _battery_text(model_raw)
        battery_evidence = _battery_entry_evidence(
            folder, device_path, guard, entry.name,
            [raw_name, model_raw or '', driver, uevent_raw, device_uevent],
            [folder, device_path])
        matches = _battery_matches(evidence, battery_evidence)
        matches = {key for key in matches
                   if getattr(devices.get(key), 'steam_role', None) != 'receiver'
                   and getattr(devices.get(key), 'connection', None) != RECEIVER}
        if not matches or any(not evidence[key]['controller'] for key in matches):
            continue
        present = [key for key in sorted(matches)
                   if devices.get(key) is not None and getattr(devices[key], 'present', True)
                   and getattr(devices[key], 'connected', None) is not False]
        if not present:
            continue
        device_id = present[0] if len(present) == 1 else None
        device_name = ''
        original_name = ''
        if device_id is not None:
            target = devices[device_id]
            alias = aliases.get(device_id) if isinstance(aliases, dict) else None
            original_name = target.name
            device_name = alias or target.name
        result.append({
            'name': name,
            'capacity': capacity,
            'status': status,
            'model': model,
            'deviceId': device_id,
            'deviceName': device_name,
            'originalName': original_name,
        })
    _steam_runtime_battery_records(prepared, result)
    return sorted(result, key=lambda item: (item['name'].casefold(), item['model'].casefold()))


def controller_batteries(root=None, *, host=None, home=None):
    """Return read-only battery records for detected devices classified as controllers."""
    prepared = _battery_context(root, host=host, home=home)
    if prepared is None:
        return []
    return _controller_battery_records(prepared)


def device_sources(home, *, host=None):
    # Share physical identity resolution without probing packages, audio or power policy.
    return _detect(host or Host(), Path(home), audio=False, sources_only=True)


class ResumeDevices:
    def __init__(self):
        self.previous = None
        self.unseen = set()
        self.types = {}
        self.reconnected = set()
        self.failed = False

    def sample(self, home, host):
        try:
            rows, failed = device_sources(home, host=host)
        except (OSError, ValueError, subprocess.SubprocessError):
            self.failed = True
            return
        self.failed |= bool(failed)
        current = {key: row['instance'] for key, row in rows.items() if row['connected']}
        self.types.update({key: row['deviceType'] for key, row in rows.items()})
        if self.previous is not None:
            for key, instance in current.items():
                if key.startswith(tuple(self.unseen)):
                    continue
                if key not in self.previous or (instance and self.previous[key] and self.previous[key] != instance):
                    self.reconnected.add(key)
        self.unseen = failed if self.previous is None else self.unseen & failed
        if failed:
            current.update({k:v for k,v in (self.previous or {}).items() if k.startswith(tuple(failed))})
        self.previous = current


def controller_status(home=None, *, host=None):
    """Return the shared controller identity and battery view used by Remote."""
    prepared = _battery_context(host=host, home=home)
    if prepared is None:
        return {'devices': [], 'batteries': []}
    context = prepared['context']
    monitor = context['monitor']
    aliases = monitor.get('aliases', {}) if isinstance(monitor, dict) else {}
    devices = []
    for key, target in context['devices'].items():
        selected = context['classes'].get(key)
        if selected != CONTROLLER:
            continue
        if getattr(target, 'steam_role', None) == 'receiver' or target.connection == RECEIVER:
            continue
        if not getattr(target, 'present', True) or getattr(target, 'connected', None) is False:
            continue
        alias = aliases.get(key) if isinstance(aliases, dict) else None
        devices.append({
            'id': key,
            'name': alias or target.name,
            'originalName': target.name,
            'connection': target.connection,
            'present': True,
            'classification': selected,
        })
    devices.sort(key=lambda item: (not item['present'], item['name'].casefold(), item['id']))
    return {
        'devices': devices,
        'batteries': _controller_battery_records(prepared),
    }

@dataclass(frozen=True)
class ResumeInput:
    key: str
    name: str
    transport: str
    path: Path
    wake_allowed: bool
    receiver: str | None = None
    peer: str | None = None
    slot: str = ''


def switch_on_wake_path(home):
    return home/'.config/bazzite-companion-manager'/'controller-wake-game-mode'


def controller_wake_irq(host, eligible=None):
    """Map only a directly assigned, unshared kernel IRQ to a controller."""
    if eligible is None:
        eligible = eligible_usb_wake(host, host.gamepad_inputs())
    irqs = {}
    for path in eligible:
        irq = read_text(path/'irq')
        if irq and irq.isdecimal() and int(irq) > 0:
            irqs.setdefault(irq, []).append(path)
    return {irq:paths[0] for irq, paths in irqs.items() if len(paths) == 1}


def switch_diagnostic(home):
    return home/'.config/bazzite-companion-manager'/'controller-wake-result'


def wake_monitor_path(home):
    return switch_diagnostic(home).with_name('controller-wake-devices.json')


def steam_runtime_path(home):
    return wake_monitor_path(home).with_name('controller-steam-runtime.json')


def steam_runtime_state(home):
    path = steam_runtime_path(home)
    try:
        if path.is_symlink() or not path.is_file() or path.lstat().st_size > 65536:
            return {}
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if data.get('version') == 2:
        pid = data.get('pid')
        if isinstance(pid, int) and pid > 0 and Path(f'/proc/{pid}').is_dir():
            return data
        return {}
    return data if data.get('version') == 1 else {}


def triton_slots(host, home, receiver):
    runtime = steam_runtime_state(home)
    readers = runtime.get('readers')
    if runtime.get('version') != 2 or not isinstance(readers, dict):
        return {}
    slots = {}
    for node, entry in list(readers.items())[:32]:
        if not (re.fullmatch(r'/dev/hidraw[0-9]+', node) and isinstance(entry, dict)
                and entry.get('connected') is True):
            continue
        try:
            device = (host.sysfs/'class/hidraw'/Path(node).name/'device').resolve(strict=True)
        except (OSError, ValueError):
            continue
        if host.usb_parent(device) == receiver:
            slots[device.parent.name.split(':')[-1]] = node
    return slots


def wake_monitor_settings(home):
    return load_json(wake_monitor_path(home), {})


@contextmanager
def edit_wake_monitor(home):
    path = wake_monitor_path(home)
    with locked_directory(path.parent):
        state = wake_monitor_settings(home)
        original = json.dumps(state)
        yield state
        state.pop("reconnect", None)
        encoded = json.dumps(state)
        if encoded != original:
            save_text(path, encoded, 0o600)


def pending_wake_test(state):
    test = state.get('test')
    return test if test and test['status'] == 'pending' else None


def classification(settings, key, automatic):
    override = settings.get('classifications', {}).get(key, {}).get('classification')
    return override if override in DEVICE_CLASSES else automatic


def usb_receiver_key(identity):
    if identity:
        prop, port, vendor, _, serial = identity
        return device_key('receiver',prop,port,vendor,serial)
    return None


def reliable_usb_serial(serial):
    return bool(SERIAL.fullmatch(serial) and len(serial) >= 4
                and len(set(serial.casefold())) > 2 and serial.casefold() not in
                ('none','unknown','default','1234','123456','12345678','123456789','0123456789','0123456789abcdef'))


def registered_usb_inventory(settings):
    return {key: item['device'] for key,item in settings.get('usbDevices',{}).items()}


def usb_device_instance(target):
    try:
        inode = target.path.stat().st_ino
        generation = read_text(target.path/'devnum')
        boot = read_text(Path('/proc/sys/kernel/random/boot_id'))
    except OSError:
        return None
    return device_key('instance',target.hardware_key,inode,generation,boot)


def bluetooth_instance(target, inputs):
    address = str(target.path).rsplit('/dev_',1)[-1].replace('_',':').lower()
    nodes = sorted(str(path) for path in inputs if read_text(path/'id/bustype') == '0005'
                   and (read_text(path/'uniq') or '').lower() == address)
    return device_key('instance',target.key,bool(target.connected),nodes)


def legacy_usb_keys(target, records):
    keys = [target.hardware_key]
    if target.serial_key and target.usb:
        keys += [key for key,record in records.items() if key.startswith('usb-') and
                 tuple(record.get('identity',[])[2:]) == tuple(target.usb[2:])]
    return list(dict.fromkeys(keys))


def migrate_usb_preferences(settings, key, legacy, receiver, records):
    candidates = [candidate for candidate in legacy if candidate != key]
    maps = ('classifications','aliases','wakeDesired','audioOutput','audioOutputTarget')
    for setting in maps:
        values = settings.get(setting,{})
        selected = [values[entry] for entry in (key,*candidates) if entry in values]
        comparable = [value['classification'] for value in selected] if setting == 'classifications' else selected
        if comparable and any(value != comparable[0] for value in comparable):
            return False
    desired = {record['desired'] for candidate in candidates if (record := records.get(candidate))}
    if len(desired) > 1:
        return False
    for field in (*maps,'observations','reconnections'):
        values = settings.get(field,{})
        for candidate in candidates:
            if candidate not in values:
                continue
            value = values.pop(candidate)
            if key not in values or (field in ('observations','reconnections') and
                    value.get('observed',0) > values[key].get('observed',0)):
                values[key] = value
    if desired and key not in settings.get('wakeDesired',{}):
        settings.setdefault('wakeDesired',{})[key] = desired.pop()
    legacy_receivers = {usb_receiver_key(records[candidate]['identity']) for candidate in candidates
                        if candidate in records}
    if receiver:
        legacy_receivers.add(receiver)
    if legacy_receivers.intersection(settings.get('wakeDisabledReceivers',[])):
        settings.setdefault('wakeDesired',{})[key] = False
    if (set(candidates).intersection(settings.get('excluded',[])) or
            legacy_receivers.intersection(settings.get('excludedReceivers',[]))):
        settings['excluded'] = sorted(set(settings.get('excluded',[])).difference(candidates) | {key})
    for field in ('wakeDisabledReceivers','excludedReceivers'):
        if field in settings:
            settings[field] = sorted(set(settings[field]).difference(legacy_receivers))
    test = settings.get('test')
    if test and test['id'] in candidates:
        test['id'] = key
    return True


def resolve_usb_targets(devices, settings, *, records=None):
    """Keep the saved device ID separate from the current hardware selector."""
    groups = Counter(target.serial_key or target.fingerprint for target in devices.values())
    ambiguous = set(settings.get('ambiguousUSB',[]))
    ambiguous.update(proof for proof,count in groups.items() if proof and count > 1)
    registry = settings.get('usbDevices',{})
    result, claimed = {}, set()
    for legacy, target in devices.items():
        proof = target.serial_key or target.fingerprint
        instance = usb_device_instance(target) if target.path else None
        key = device_key('usb',proof) if proof else legacy
        if records is None and proof and key not in registry and (
                any(legacy in settings.get(field,{}) for field in ('classifications','wakeDesired')) or
                legacy in settings.get('excluded',[])):
            key = legacy
        if proof in ambiguous:
            target.ambiguous = True
            key = device_key('usb','ambiguous',instance or legacy)
            target.note += ' Multiple devices share these identifiers. Saved settings are kept separate.'
        removed = settings.get('removedDevices',{})
        if instance and removed.get(key) == instance:
            claimed.add(legacy)
            continue
        if records is not None:
            removed.pop(key,None)
        if records is not None and proof and not target.ambiguous:
            aliases = legacy_usb_keys(target,records)
            previous = registry.get(key,{})
            evidence = 'hardware serial' if target.serial_key else 'distinctive USB descriptors'
            if not migrate_usb_preferences(settings,key,aliases,usb_receiver_key(target.usb),records):
                target.note += ' Conflicting saved preferences need review before consolidation.'
                key = legacy
                ambiguous.add(proof)
                target.ambiguous = True
            else:
                claimed.update(aliases)
                hardware = list(dict.fromkeys([legacy,*aliases,*previous.get('hardware',[])]))[:32]
                if key not in registry:
                    target.note += f' Registered using {evidence}.'
                elif previous.get('hardware',[None])[0] != legacy:
                    target.note += f' Matched the saved device using {evidence} on a different USB path.'
                stable_summary = {**target.remembered(),'usbReceiver':None}
                registry[key] = {'device':stable_summary,'hardware':hardware}
        target.key = key
        result[key] = target
    if records is not None:
        if registry:
            settings['usbDevices'] = registry
        if ambiguous:
            settings['ambiguousUSB'] = sorted(ambiguous)
    return result, claimed


def receiver_wake_enabled(settings, receiver):
    return receiver not in settings.get('wakeDisabledReceivers', [])


def allows_controller_wake(settings, key, receiver):
    desired = settings.get('wakeDesired', {}).get(key)
    return desired is not False and receiver_wake_enabled(settings,receiver)


def remember_hub_receiver(settings, row):
    settings.setdefault('hubReceivers', {})[row['usbReceiver']] = {'key':row['id'], 'device':{
        'name':row['originalName'], 'connection':row['connection'], 'names':row['names'],
        'usbModel':row['usbModel'], 'usbReceiver':row['usbReceiver'], 'automatic':row['automaticClassification'],
    }}


def set_receiver_wake_permission(home, row, enabled):
    receiver = row['usbReceiver']
    with edit_wake_monitor(home) as state:
        excluded = set(state.get('wakeDisabledReceivers', []))
        if enabled:
            excluded.discard(receiver)
        else:
            excluded.add(receiver)
        state['wakeDisabledReceivers'] = sorted(excluded)
        remember_hub_receiver(state,row)


def game_mode_enabled(settings, key, device_class, receiver=None):
    return bool(key and device_class == CONTROLLER and key not in settings.get('excluded', [])
                and (not receiver or receiver not in settings.get('excludedReceivers', [])))


def set_game_mode_permission(home, key, receiver, enabled, *, hub_receiver=None):
    with edit_wake_monitor(home) as state:
        excluded = set(state.get('excluded', []))
        receivers = set(state.get('excludedReceivers', []))
        if enabled:
            excluded.discard(key)
            receivers.discard(receiver)
        elif receiver:
            # A wireless receiver can change USB product ID as a pad connects.
            receivers.add(receiver)
        else:
            excluded.add(key)
        state['excluded'] = sorted(excluded)
        state['excludedReceivers'] = sorted(receivers)
        if hub_receiver:
            remember_hub_receiver(state,hub_receiver)


def _audio_env():
    uid = os.getuid()
    runtime = os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{uid}'
    env = os.environ.copy()
    env['XDG_RUNTIME_DIR'] = runtime
    env.setdefault('DBUS_SESSION_BUS_ADDRESS', f'unix:path={runtime}/bus')
    env.setdefault('PULSE_SERVER', f'unix:{runtime}/pulse/native')
    env['LC_ALL'] = 'C.UTF-8'
    env['LANG'] = 'C.UTF-8'
    return env


def _run_pactl(args, timeout=4):
    if not shutil.which('pactl'):
        return 1, '', 'pactl is not installed'
    try:
        proc = subprocess.run(['pactl', *args], capture_output=True, text=True,
                              encoding='utf-8', errors='replace', env=_audio_env(), timeout=timeout)
        return proc.returncode, proc.stdout, proc.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, '', str(exc)


def _audio_cards():
    rc, out, _err = _run_pactl(['--format=json', 'list', 'cards'], timeout=4)
    if rc != 0:
        return []
    try:
        cards = json.loads(out)
    except (ValueError, TypeError):
        return []
    return [card for card in cards if isinstance(card, dict)] if isinstance(cards, list) else []


def _normalize_usb_device_id(value):
    text = str(value or '').strip().lower()
    if text.startswith('0x'):
        text = text[2:]
    return text if USB_ID.fullmatch(text) else ''


def _audio_profile_available(profile):
    if not isinstance(profile, dict):
        return True
    available = profile.get('available', True)
    if isinstance(available, bool):
        return available
    if isinstance(available, int):
        return available != 0
    return str(available).strip().lower() not in (
        '0', 'false', 'no', 'not available', 'unavailable', 'non disponibile')


def _pick_controller_audio_profile(profiles):
    if not isinstance(profiles, dict):
        return ''
    candidates = []
    for name, profile in profiles.items():
        if not isinstance(name, str) or not name or name == 'off' or not isinstance(profile, dict):
            continue
        if not _audio_profile_available(profile):
            continue
        try:
            sinks = int(profile.get('sinks', 0) or 0)
            sources = int(profile.get('sources', 0) or 0)
        except (TypeError, ValueError):
            continue
        if sinks <= 0:
            continue
        candidates.append((name, sources))
    if not candidates:
        return ''

    def rank(item):
        name, sources = item
        low = name.casefold()
        is_pro = 'pro-audio' in low
        analog = 'analog-stereo' in low
        stereo = 'stereo' in low
        duplex = sources > 0 and '+input' in low
        return (1 if is_pro else 0, 0 if analog else 1, 0 if stereo else 1,
                0 if duplex else 1, len(name), name)

    return min(candidates, key=rank)[0]


def _normalize_audio_card(card):
    if not isinstance(card, dict):
        return None
    name = str(card.get('name') or '').strip()
    if not name:
        return None
    props = card.get('properties') if isinstance(card.get('properties'), dict) else {}
    sysfs = str(props.get('sysfs.path') or '').strip()
    if sysfs:
        if sysfs.startswith('/sys/'):
            sysfs = sysfs[4:]
        elif sysfs.startswith('/sys'):
            sysfs = sysfs[4:]
        if not sysfs.startswith('/'):
            sysfs = '/' + sysfs
        sysfs = sysfs.rstrip('/')
    profiles = card.get('profiles') if isinstance(card.get('profiles'), dict) else {}
    return {
        'name': name,
        'sysfs': sysfs,
        'vendor': _normalize_usb_device_id(props.get('device.vendor.id') or props.get('device.vendor')),
        'product': _normalize_usb_device_id(props.get('device.product.id') or props.get('device.product')),
        'bus': str(props.get('device.bus') or '').strip().lower(),
        'serial': str(props.get('device.serial') or '').strip()[:128],
        'profile': _pick_controller_audio_profile(profiles),
        'active_profile': str(card.get('active_profile') or '').strip(),
        'profiles': profiles,
    }


def _controller_audio_capable(key, target, summary=None, objects=None):
    if target.usb:
        pair = (target.usb[2].lower(), target.usb[3].lower())
        if pair in KNOWN_AUDIO_CONTROLLERS:
            return True
    if isinstance(summary, dict):
        model = summary.get('usbModel')
        if isinstance(model, (list, tuple)) and len(model) >= 2:
            pair = (str(model[0]).lower(), str(model[1]).lower())
            if pair in KNOWN_AUDIO_CONTROLLERS:
                return True
    texts = [target.name, *(target.names or [])]
    if isinstance(summary, dict):
        texts.extend([summary.get('name'), *(summary.get('names') or [])])
    props = {}
    if isinstance(objects, dict) and target.path is not None:
        candidate = objects.get(str(target.path))
        if isinstance(candidate, dict):
            props = candidate.get(DEVICE) if isinstance(candidate.get(DEVICE), dict) else {}
    if props:
        texts.extend(props.get(field) for field in ('Name', 'Alias', 'Modalias'))
    joined = ' '.join(str(value) for value in texts if isinstance(value, str)).casefold()
    if 'dualsense' in joined or 'dualshock' in joined:
        return True
    return bool(re.search(r'054c', joined) and
                re.search(r'(?:05c4|09cc|0ba0|0ce6|0df2)', joined))


def _volume_controller_props(target, objects=None):
    props = {}
    if isinstance(objects, dict) and target.path is not None:
        candidate = objects.get(str(target.path))
        if isinstance(candidate, dict) and isinstance(candidate.get(DEVICE), dict):
            props = candidate.get(DEVICE)
    return props


def _volume_controller_texts(target, summary=None, objects=None):
    texts = [target.name, *(target.names or [])]
    if isinstance(summary, dict):
        texts.extend([summary.get('name'), *(summary.get('names') or [])])
    props = _volume_controller_props(target, objects)
    if props:
        texts.extend(props.get(field) for field in ('Name', 'Alias', 'Modalias'))
    return [value for value in texts if isinstance(value, str)]


def _controller_audio_pair(target, summary=None, objects=None):
    if target.usb and len(target.usb) >= 4:
        return (target.usb[2].lower(), target.usb[3].lower())
    if isinstance(summary, dict):
        model = summary.get('usbModel')
        if isinstance(model, (list, tuple)) and len(model) >= 2:
            return (str(model[0]).lower(), str(model[1]).lower())
    joined = ' '.join(_volume_controller_texts(target, summary, objects)).casefold()
    match = re.search(r'054c[^0-9a-f]{0,12}(0ce6|0df2|05c4|09cc|0ba0)', joined)
    if match:
        return ('054c', match.group(1))
    if 'dualsense edge' in joined:
        return ('054c', '0df2')
    if 'dualsense' in joined:
        return ('054c', '0ce6')
    if 'dualshock' in joined:
        return ('054c', '09cc')
    return None


def _bluetooth_audio_capable(target, summary=None, objects=None):
    pair = _controller_audio_pair(target, summary, objects)
    if pair in DUALSENSE_BLUETOOTH_PAIRS:
        return True
    if pair in DUALSHOCK_USB_ONLY_PAIRS:
        return False
    joined = ' '.join(_volume_controller_texts(target, summary, objects)).casefold()
    return 'dualsense' in joined


def _controller_audio_identities(target, objects=None):
    values = [str(target.path)] if target.path is not None else []
    props = _volume_controller_props(target, objects)
    if props:
        values.extend(props.get(field) for field in ('Address', 'Serial', 'Modalias'))
    return [value for value in values if isinstance(value, str)]


def _controller_audio_bluetooth_sink(target, bt_device=None, objects=None):
    if isinstance(bt_device, dict) and bt_device.get('sink_name'):
        return bt_device['sink_name']
    macs = controller_bt_audio.mac_addresses(*_controller_audio_identities(target, objects))
    for mac in sorted(macs):
        name = controller_bt_audio.sink_name_for_mac(mac)
        if name:
            return name
    return ''


def _correlate_bluetooth_audio(devices, discovered, objects=None):
    matches = {}
    if not discovered:
        return matches
    for key, target in devices.items():
        if not (target.connection == 'Bluetooth' or str(key).startswith('bt-')):
            continue
        identities = _controller_audio_identities(target, objects)
        macs = controller_bt_audio.mac_addresses(*identities)
        if not macs:
            continue
        pair = _controller_audio_pair(target, None, objects)
        product = pair[1] if pair else None
        match = controller_bt_audio.match_device(discovered, *sorted(macs), product=product)
        if match is None and product:
            match = controller_bt_audio.match_device(discovered, *sorted(macs))
        if match is not None:
            matches[key] = match
    return matches


def _correlate_controller_audio(host, devices, cards):
    matches = {}
    usb_devices = {}
    for key, target in devices.items():
        if target.connection == 'Bluetooth' or str(key).startswith('bt-'):
            continue
        if not isinstance(target.path, Path):
            continue
        try:
            relative = '/' + str(target.path.relative_to(host.sysfs)).strip('/')
        except (ValueError, AttributeError):
            relative = ''
        usb_devices[key] = (target, relative)
    for key, (_target, relative) in usb_devices.items():
        if not relative:
            continue
        candidates = [
            card for card in cards
            if card.get('sysfs') and (
                card['sysfs'] == relative or card['sysfs'].startswith(relative + '/'))
        ]
        if candidates:
            candidates.sort(key=lambda card: (0 if card.get('profile') else 1, card['name']))
            matches[key] = candidates[0]
    by_pair = {}
    for key, (target, _relative) in usb_devices.items():
        if target.usb:
            pair = (target.usb[2].lower(), target.usb[3].lower())
            by_pair.setdefault(pair, []).append(key)
    cards_by_pair = {}
    for card in cards:
        if card.get('bus') == 'usb' and card.get('vendor') and card.get('product'):
            cards_by_pair.setdefault((card['vendor'], card['product']), []).append(card)
    for key, (target, _relative) in usb_devices.items():
        if key in matches or not target.usb:
            continue
        pair = (target.usb[2].lower(), target.usb[3].lower())
        candidates = cards_by_pair.get(pair, [])
        if not candidates:
            continue
        serial = target.usb[4].lower()
        if serial:
            exact = [card for card in candidates
                     if card.get('serial') and card['serial'].lower() == serial]
            if len(exact) == 1:
                matches[key] = exact[0]
                continue
            if any(card.get('serial') for card in candidates):
                continue
        if len(by_pair.get(pair, [])) == 1 and len(candidates) == 1:
            matches[key] = candidates[0]
    return matches


def _controller_audio_state(key, target, selected, card, monitor, summary=None,
                            objects=None, bt_device=None):
    unsupported = {'supported': False, 'available': False, 'enabled': False, 'note': ''}
    if selected != CONTROLLER:
        return unsupported
    prefs = monitor.get('audioOutput') if isinstance(monitor, dict) else {}
    saved = (bool(prefs.get(key)) if isinstance(prefs, dict) and type(prefs.get(key)) is bool else False)
    targets = monitor.get('audioOutputTarget') if isinstance(monitor, dict) else {}
    raw_target = targets.get(key) if isinstance(targets, dict) else None
    saved_target = controller_bt_audio.normalize_output_target(
        raw_target, default=controller_bt_audio.DEFAULT_OUTPUT_TARGET)
    if saved_target == 'off':
        saved_target = controller_bt_audio.DEFAULT_OUTPUT_TARGET
    capable = _controller_audio_capable(key, target, summary, objects)
    pair = _controller_audio_pair(target, summary, objects)
    bluetooth_capable = _bluetooth_audio_capable(target, summary, objects)
    bluetooth = target.connection == 'Bluetooth' or str(key).startswith('bt-')
    offline = (not target.present) or (target.connected is False)
    if offline:
        if capable:
            note = (AUDIO_BLUETOOTH_OFFLINE_NOTE if bluetooth_capable and bluetooth
                    else AUDIO_OFFLINE_NOTE)
            payload = {'supported': True, 'available': False, 'enabled': saved,
                       'transport': 'offline', 'note': note}
            if bluetooth_capable and bluetooth:
                payload['outputTarget'] = saved_target
                payload['outputTargets'] = ['auto', 'jack', 'speaker']
            return payload
        return unsupported
    if bluetooth:
        if bluetooth_capable:
            sink_name = _controller_audio_bluetooth_sink(target, bt_device, objects)
            common = {
                'supported': True, 'enabled': saved,
                'transport': 'bluetooth', 'mode': 'bluetooth_hid',
                'sink_name': sink_name,
                'outputTarget': saved_target,
                'outputTargets': ['auto', 'jack', 'speaker'],
            }
            if bt_device is None:
                return {**common, 'available': False, 'note': AUDIO_BLUETOOTH_UNAVAILABLE_NOTE}
            available, reason = controller_bt_audio.check_prerequisites(bt_device)
            if not available:
                return {**common, 'available': False, 'note': reason}
            return {**common, 'available': True, 'note': AUDIO_BLUETOOTH_AVAILABLE_NOTE}
        if capable:
            note = (AUDIO_DS4_BLUETOOTH_NOTE if pair in DUALSHOCK_USB_ONLY_PAIRS
                    else AUDIO_USB_ONLY_NOTE)
            return {'supported': True, 'available': False, 'enabled': saved,
                    'transport': 'bluetooth', 'note': note}
        return unsupported
    if card is not None and card.get('profile'):
        return {'supported': True, 'available': True, 'enabled': saved,
                'transport': 'usb', 'note': ''}
    if capable:
        return {'supported': True, 'available': False, 'enabled': saved,
                'transport': 'usb', 'note': AUDIO_UNAVAILABLE_USB_NOTE}
    return unsupported


def _bluetooth_active_devices(result, context, prefs, targets=None):
    active = []
    if not isinstance(prefs, dict):
        return active
    targets = targets if isinstance(targets, dict) else {}
    matches = context.get('audio_bt_matches') if isinstance(context, dict) else {}
    for row in result.get('devices', []):
        key = row.get('id')
        if not isinstance(key, str) or prefs.get(key) is not True:
            continue
        if row.get('classification') != CONTROLLER:
            continue
        audio = row.get('audio') or {}
        if not (audio.get('supported') and audio.get('available')
                and audio.get('transport') == 'bluetooth'
                and audio.get('mode') == 'bluetooth_hid'):
            continue
        device = (matches or {}).get(key)
        if device is not None:
            target = controller_bt_audio.normalize_output_target(
                targets.get(key), default=controller_bt_audio.DEFAULT_OUTPUT_TARGET)
            if target == 'off':
                target = controller_bt_audio.DEFAULT_OUTPUT_TARGET
            active.append({**device, 'output_target': target})
    return active


def _reconcile_bluetooth_service(home, result, context, prefs=None, targets=None):
    if prefs is None or targets is None:
        settings = wake_monitor_settings(home)
        if prefs is None:
            prefs = settings.get('audioOutput')
        if targets is None:
            targets = settings.get('audioOutputTarget')
    return controller_bt_audio.reconcile_service(
        home, _bluetooth_active_devices(result, context, prefs, targets))


def _audio_error_text(value, limit=200):
    text = ' '.join(str(value or '').split())
    return ''.join(ch for ch in text if ch.isprintable())[:limit]


def _apply_controller_audio_card(key, enabled, card, home, *, persist):
    profile = card.get('profile', '') if enabled else 'off'
    if enabled and not profile:
        raise ValueError('This controller audio card has no available playback profile.')
    rc, previous_out, _err = _run_pactl(['get-default-sink'], timeout=4)
    previous_default = previous_out.strip() if rc == 0 else ''
    rc, out, err = _run_pactl(['set-card-profile', card['name'], profile], timeout=5)
    if rc != 0:
        detail = _audio_error_text(err or out)
        raise ValueError('Could not update controller audio output.' + (' ' + detail if detail else ''))
    if persist:
        with edit_wake_monitor(home) as state:
            prefs = state.get('audioOutput')
            if not isinstance(prefs, dict):
                prefs = {}
                state['audioOutput'] = prefs
            prefs[key] = enabled
    restored = False
    if enabled and previous_default:
        rc_cur, current_out, _err = _run_pactl(['get-default-sink'], timeout=4)
        current_default = current_out.strip() if rc_cur == 0 else ''
        if current_default != previous_default:
            rc_sinks, sinks_out, _err = _run_pactl(['list', 'short', 'sinks'], timeout=4)
            available = set()
            if rc_sinks == 0:
                for line in sinks_out.splitlines():
                    columns = line.split('\t')
                    if len(columns) >= 2 and columns[1].strip():
                        available.add(columns[1].strip())
                    else:
                        parts = line.split()
                        if len(parts) >= 2:
                            available.add(parts[1])
            if previous_default in available:
                rc_restore, restore_out, restore_err = _run_pactl(
                    ['set-default-sink', previous_default], timeout=4)
                if rc_restore != 0:
                    detail = _audio_error_text(restore_err or restore_out)
                    raise ValueError('Controller audio output was enabled, but the previous default '
                                     'output could not be restored.' + (' ' + detail if detail else ''))
                restored = True
    return {'changed': True, 'enabled': enabled, 'profile': profile, 'restoredDefault': restored}


def set_controller_audio(home, key, enabled, *, output_target=None, host=None):
    home = Path(home)
    if not isinstance(key, str) or not KEY.fullmatch(key) or not key.startswith(('bt-', 'usb-')):
        raise ValueError('Choose a detected controller.')
    if type(enabled) is not bool:
        raise ValueError('Choose whether to enable controller audio output.')
    normalized_target = None
    if output_target is not None:
        normalized_target = controller_bt_audio.normalize_output_target(output_target, strict=True)
        if normalized_target == 'off' and enabled is True:
            raise ValueError('Disable audio output instead of selecting off while enabled.')
    host = host or Host()
    result, context = _detect(host, home)
    row = next((item for item in result['devices'] if item['id'] == key), None)
    if row is None:
        raise ValueError('Choose a detected controller.')
    if row.get('classification') != CONTROLLER:
        raise ValueError('Classify this device as a controller before changing its audio output.')
    audio = row.get('audio') or {}
    transport = audio.get('transport')
    if not audio.get('supported') or not audio.get('available') or transport not in ('usb', 'bluetooth'):
        raise ValueError(audio.get('note') or AUDIO_USB_ONLY_NOTE)
    if transport == 'bluetooth':
        if audio.get('mode') != 'bluetooth_hid':
            raise ValueError(audio.get('note') or AUDIO_DS4_BLUETOOTH_NOTE)
        current_settings = wake_monitor_settings(home)
        previous = current_settings.get('audioOutput')
        previous_value = previous.get(key) if isinstance(previous, dict) else None
        previous_targets = current_settings.get('audioOutputTarget')
        previous_target_value = previous_targets.get(key) if isinstance(previous_targets, dict) else None
        with edit_wake_monitor(home) as state:
            prefs = state.get('audioOutput')
            if not isinstance(prefs, dict):
                prefs = {}
                state['audioOutput'] = prefs
            prefs[key] = enabled
            if normalized_target in ('auto', 'jack', 'speaker'):
                targets = state.get('audioOutputTarget')
                if not isinstance(targets, dict):
                    targets = {}
                    state['audioOutputTarget'] = targets
                targets[key] = normalized_target
        try:
            service = _reconcile_bluetooth_service(home, result, context)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            with edit_wake_monitor(home) as state:
                for map_name, old_val, expected_type in (
                    ('audioOutput', previous_value, bool),
                    ('audioOutputTarget', previous_target_value, str),
                ):
                    mapping = state.get(map_name)
                    if isinstance(mapping, dict):
                        if isinstance(old_val, expected_type) and (
                                expected_type is not bool or type(old_val) is bool):
                            mapping[key] = old_val
                        else:
                            mapping.pop(key, None)
            detail = _audio_error_text(str(exc))
            message = ('Bluetooth controller audio could not be started.' if enabled
                       else 'Bluetooth controller audio could not be stopped.')
            raise ValueError(message + (' ' + detail if detail else '')) from exc
        saved_target = (normalized_target if normalized_target in ('auto', 'jack', 'speaker')
                        else controller_bt_audio.normalize_output_target(
                            previous_target_value, default=controller_bt_audio.DEFAULT_OUTPUT_TARGET))
        if saved_target == 'off':
            saved_target = controller_bt_audio.DEFAULT_OUTPUT_TARGET
        message = ('Controller audio output enabled over Bluetooth.' if enabled
                   else 'Controller audio output disabled over Bluetooth.')
        return {
            'changed': True, 'enabled': enabled, 'transport': 'bluetooth',
            'outputTarget': saved_target,
            'sink': audio.get('sink_name'),
            'service': service, 'message': message,
        }
    card = (context.get('audio_matches') or {}).get(key)
    if card is None or not card.get('profile'):
        raise ValueError('This controller audio card is not available.')
    applied = _apply_controller_audio_card(key, enabled, card, home, persist=True)
    try:
        _reconcile_bluetooth_service(home, result, context)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        pass
    message = ('Controller audio output enabled.' if enabled
               else 'Controller audio output disabled.')
    if applied.get('restoredDefault'):
        message += ' The previous default audio output was kept.'
    applied['message'] = message
    return applied


def reconcile_controller_audio(home, host=None):
    home = Path(home)
    settings = wake_monitor_settings(home)
    prefs = settings.get('audioOutput')
    if not isinstance(prefs, dict) or not any(type(value) is bool for value in prefs.values()):
        try:
            bridge = controller_bt_audio.reconcile_service(home, [])
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            bridge = {'changed': False}
        if bridge.get('changed'):
            return {'changed': True, 'keys': [], 'message': 'Controller audio output updated.'}
        return {'changed': False, 'keys': [], 'message': 'No saved controller audio preferences.'}
    host = host or Host()
    try:
        result, context = _detect(host, home)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {'changed': False, 'keys': [], 'message': 'Controller audio output could not be checked.'}
    matches = context.get('audio_matches') if isinstance(context, dict) else {}
    changed = []
    for row in result.get('devices', []):
        key = row.get('id')
        if not isinstance(key, str) or key not in prefs:
            continue
        enabled = prefs.get(key)
        if type(enabled) is not bool or row.get('classification') != CONTROLLER:
            continue
        audio = row.get('audio') or {}
        if not (audio.get('supported') and audio.get('available') and
                audio.get('transport') == 'usb'):
            continue
        card = (matches or {}).get(key)
        if not card:
            continue
        profile = card.get('profile', '') if enabled else 'off'
        if enabled and not profile:
            continue
        if card.get('active_profile') == profile:
            continue
        try:
            _apply_controller_audio_card(key, enabled, card, home, persist=False)
            changed.append(key)
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
    bt_changed = False
    try:
        bridge = _reconcile_bluetooth_service(
            home, result, context, prefs, settings.get('audioOutputTarget'))
        bt_changed = bool(bridge.get('changed'))
        if bt_changed and bridge.get('active'):
            for key in [row.get('id') for row in result.get('devices', [])
                        if row.get('id') in prefs and prefs.get(row.get('id')) is True]:
                if key not in changed:
                    changed.append(key)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        pass
    updated = bool(changed) or bt_changed
    message = ('Controller audio output updated.' if updated
               else 'Controller audio output is already up to date.')
    return {'changed': updated, 'keys': changed, 'message': message}


def physical_input(node):
    """BlueZ uses UHID for real Bluetooth devices; Steam Input uses virtual evdev."""
    parts = node.parts
    if not any(parts[i:i+2] == ('devices', 'virtual') for i in range(len(parts)-1)):
        return True
    return ('uhid' in parts and read_text(node/'id/bustype') == '0005'
            and ADDRESS.fullmatch(read_text(node/'uniq') or '') is not None)


def bluetooth_hid_profile(props):
    # Report advertised HID services, not an inferred live radio connection.
    uuids = {str(item).lower() for item in (props.get('UUIDs') or [])}
    profiles = [label for code,label in (('1812','HID over LE'),('1124','Classic HID'))
                if '0000'+code+'-0000-1000-8000-00805f9b34fb' in uuids]
    return ' / '.join(profiles)


def bluetooth_class(props, addresses):
    if is_bluetooth_gamepad(props, addresses):
        return CONTROLLER
    cod = props.get('Class') or 0
    appearance = props.get('Appearance') or 0
    if cod & 0xC0 and (cod & 0x1F00) == 0x0500:
        return GENERIC
    if appearance in (0x03C1, 0x03C2) or (cod & 0x1F00) in (0x0300, 0x0400):
        return GENERIC
    return UNCLASSIFIED


def usb_class(path):
    interfaces = list(path.glob('*:*'))
    classes = {read_text(node/'bInterfaceClass') for node in interfaces}
    if classes & {'03','ff'}:
        boot = [node for node in interfaces if read_text(node/'bInterfaceClass') == '03']
        if 'ff' not in classes and boot and all(read_text(node/'bInterfaceSubClass') == '01'
                and read_text(node/'bInterfaceProtocol') in ('01','02') for node in boot):
            return GENERIC
        return UNCLASSIFIED
    return GENERIC if (classes - {None}) or read_text(path/'bDeviceClass') in ('09','e0') else UNCLASSIFIED


def meaningful_input(data, earliest=0, latest=float("inf")):
    # Only gamepad buttons count. Axis jitter, keyboard events and releases do not.
    return any(kind == 1 and value == 1 and (0x120 <= code < 0x140 or
               0x2c0 <= code <= 0x2e7)
               for seconds, micros, kind, code, value in INPUT_EVENT.iter_unpack(data)
               if earliest <= seconds + micros/1e6 <= latest)


def resume_decision(candidates, conflicting):
    return next(iter(candidates)) if not conflicting and len(candidates) == 1 else None


def wake_count(device):
    value = read_text(device/'power/wakeup_count')
    return int(value) if value and value.isdecimal() else None


def transport_irqs(host, device):
    # USB peripherals normally share their parent PCI host's interrupt.
    for path in (device, *device.parents):
        if not path.is_relative_to(host.sysfs/'devices'):
            break
        if path != device and (path/'subsystem').resolve().name != 'pci':
            continue
        irq = read_text(path/'irq')
        irqs = {entry.name for entry in (path/'msi_irqs').glob('[0-9]*') if entry.name.isdecimal()}
        if irq and irq.isdecimal() and int(irq):
            irqs.add(irq)
        if irqs:
            return irqs
    return set()


def eligible_usb_wake(host, inputs, settings=None):
    settings = settings or {}
    paths = {}
    known = classification_inventory(settings) | registered_usb_inventory(settings)
    devices, _ = resolve_usb_targets(host.usb_targets(inputs,known),settings)
    for target in devices.values():
        path = target.path
        if (target.value is not True or path is None or target.ambiguous or
                classification(settings, target.key, target.automatic) != CONTROLLER):
            continue
        # A combined receiver can wake from a keyboard or mouse; its counter
        # cannot distinguish those inputs from a gamepad.
        if any(read_text(node/'bInterfaceSubClass') == '01' and
               read_text(node/'bInterfaceProtocol') in ('01','02') for node in path.glob('*:*')):
            continue
        paths[path] = target
    return paths


def usb_wake_evidence(host, eligible=None):
    if eligible is None:
        eligible = eligible_usb_wake(host, host.gamepad_inputs())
    counts = {device: count for device in host.usb_nodes() if (count := wake_count(device)) is not None}
    return {path: transport_irqs(host,path) for path in eligible if path in counts}, counts


def usb_descriptor(path):
    vendor, product = read_text(path/'idVendor'), read_text(path/'idProduct')
    return (vendor, product, read_text(path/'serial')) if vendor and product else None


def wake_event_counters(host, *, hubs=False):
    """Read the per-device USB counters used by Linux's wakeup class."""
    result = {}
    for entry in (host.sysfs/'class/wakeup').glob('wakeup*'):
        try:
            path = host.resolved_device(entry/'device')
            if path is None or properties(read_text(path/'uevent') or '').get('DEVTYPE') != 'usb_device':
                continue
            if (read_text(path/'bDeviceClass') == '09') != hubs:
                continue
            if hubs and read_text(path/'power/wakeup') != 'enabled':
                continue
            value = read_text(entry/'event_count')
            identity = usb_descriptor(path)
            if value and value.isdecimal() and identity:
                result[path] = (identity, int(value))
        except (OSError,ValueError):
            continue
    return result


def wait_device_change():
    import socket

    with socket.socket(socket.AF_NETLINK,socket.SOCK_DGRAM | socket.SOCK_CLOEXEC,
                       getattr(socket,'NETLINK_KOBJECT_UEVENT',15)) as events:
        events.bind((0,1))
        deadline = time.monotonic()+15
        while (remaining := deadline-time.monotonic()) > 0:
            events.settimeout(remaining)
            try:
                packet, sender = events.recvfrom(16384)
            except TimeoutError:
                break
            if controller_uevent(packet,sender):
                return True
    return False


def controller_uevent(packet, sender):
    fields = packet.split(b'\0')
    return (sender[0] == 0 and any(b'SUBSYSTEM='+group in fields for group in
            (b'input',b'hid',b'usb',b'bluetooth')) and
            any(b'ACTION='+action in fields for action in (b'add',b'remove',b'bind',b'unbind')))


def controller_battery_uevent(packet, sender):
    fields = packet.split(b'\0')
    return (sender[0] == 0 and b'SUBSYSTEM=power_supply' in fields and
            any(b'ACTION='+action in fields for action in (b'add',b'remove',b'change')))


def non_controller_events(host):
    """Where exposed, a wake counter on networking or a local input vetoes inference."""
    counters = {}
    for entry in (host.sysfs/'class/wakeup').glob('wakeup*'):
        device = host.resolved_device(entry/'device')
        name = (read_text(entry/'name') or '').casefold()
        if device and (name in ('pwrb','power button','sleep button','lid0') or
                       name.startswith(('pnp0c0c','lnxpwrbn','pnp0c0d','pnp0c0e')) or
                       'serio' in str(device) or (device/'net').is_dir() or 'net' in device.parts):
            counters[device] = read_text(entry/'event_count')
    return counters


def wake_event_changes(before, after):
    changed = set()
    for path, (identity, count) in after.items():
        if path not in before:
            if count > 0:
                return None
            continue
        previous_identity, previous_count = before[path]
        if identity != previous_identity or count < previous_count:
            return None
        if count > previous_count:
            changed.add(path)
    return changed


def event_wake_device(before, after):
    changed = wake_event_changes(before, after)
    return next(iter(changed)) if changed and len(changed) == 1 else None


def advanced_usb_counters(before, after):
    """Only samples of the same device can confirm an increase."""
    return {path for path, (identity, count) in after.items()
            if path in before and identity == before[path][0] and count > before[path][1]}


def advanced_local_counters(before, after):
    return {path for path,value in after.items() if (previous := before.get(path)) is not None
            and value is not None and value.isdecimal() and previous.isdecimal() and int(value) > int(previous)}


def usb_hub_ports(host, hubs):
    return {path: identity for path in host.usb_nodes() if any(hub in path.parents for hub in hubs)
            if (identity := usb_descriptor(path)) is not None}


def reconnected_usb_gamepad(host, hub, ports):
    previous = {path: identity for path, identity in ports.items() if hub in path.parents}
    current = usb_hub_ports(host, (hub,))
    changed = {path for path in previous.keys() | current.keys() if previous.get(path) != current.get(path)}
    if len(changed) != 1:
        return None
    path = changed.pop()
    before, after = previous.get(path), current.get(path)
    # Some 2.4 GHz receivers enumerate with a different product ID when
    # the controller powers on. A USB reset with the same ID is insufficient.
    if not before or not after or before[0] != after[0] or before[2] != after[2]:
        return None
    return path if path in host.usb_gamepads(host.gamepad_inputs()) else None


def bluetooth_device_key(objects, adapter, remote):
    address = objects.get(adapter, {}).get(ADAPTER, {}).get('Address', '')
    if ADDRESS.fullmatch(address) and ADDRESS.fullmatch(remote):
        return device_key('bt', address.lower(), remote.lower())
    return None


def bluetooth_connections(host, inputs, objects, settings=None):
    addresses = bluetooth_addresses(inputs)
    transports = {}
    result = {}
    for key, interfaces in objects.items():
        props = interfaces.get(DEVICE, {})
        adapter = props.get('Adapter', '')
        if not re.fullmatch(r'/org/bluez/hci[0-9]+', adapter) or not (props.get('Paired') or props.get('Bonded')):
            continue
        if adapter not in transports:
            transports[adapter] = host.adapter_transport(adapter)[0]
        if transports[adapter] is not None:
            result[key] = (transports[adapter], props.get('Connected') is True,
                           props.get('WakeAllowed') is True,
                           classification(settings or {}, bluetooth_device_key(objects, adapter, props.get('Address','')),
                                          bluetooth_class(props, addresses)) == CONTROLLER)
    return result


def bluetooth_wake_candidates(previous, transport):
    peers = {path: values for path, values in previous.items() if values[0] == transport}
    # A connected non-gamepad with wake permission can explain the adapter
    # event. Another already-connected gamepad is not a new connection.
    if any(connected and allowed and not gamepad for _, connected, allowed, gamepad in peers.values()):
        return set()
    # BlueZ class information can be unavailable until the gamepad reconnects
    # and Linux creates its input device.
    return {path for path, (_, connected, allowed, _) in peers.items() if not connected and allowed}


def identified_usb_wake(before, after, irq):
    candidates, counts = before
    still_present, current = after
    changed = {path for path, count in current.items() if path not in counts or count > counts[path]}
    if len(changed) != 1:
        return False
    device = changed.pop()
    return device in counts and irq in candidates.get(device,()) and irq in still_present.get(device,())


def management_event(packet):
    if len(packet) < 6:
        return None
    event, index, length = struct.unpack_from('<HHH',packet)
    if len(packet) != 6+length:
        return None
    if event == 0x002d and length == 1 and packet[6] in (1,2):
        return 'suspend',index,None
    if event == 0x002e and length == 8 and packet[6] == 2 and packet[13] in (0,1,2):
        address = ':'.join(f'{value:02x}' for value in packet[7:13][::-1])
        return 'resume',index,address
    return None


def bluetooth_wake_peers(host, objects, inputs, settings=None):
    addresses = bluetooth_addresses(inputs)
    peers = {}
    for interfaces in objects.values():
        props = interfaces.get(DEVICE,{})
        adapter = props.get('Adapter','')
        match = re.fullmatch(r'/org/bluez/hci([0-9]+)',adapter)
        address = props.get('Address','')
        if (not match or not ADDRESS.fullmatch(address) or props.get('WakeAllowed') is not True or
                not (props.get('Paired') or props.get('Bonded')) or
                classification(settings or {}, bluetooth_device_key(objects,adapter,address),
                               bluetooth_class(props,addresses)) != CONTROLLER):
            continue
        transport, _ = host.adapter_transport(adapter)
        if transport is not None:
            peers[int(match[1]),address.lower()] = transport_irqs(host,transport)
    return peers


def bluetooth_sleep_detail(packet):
    # The controller state describes adapter preparation. Only a separate
    # resume event with a matching identity can attribute physical wake.
    if len(packet) < 7:
        return None
    event,index,length = struct.unpack_from('<HHH',packet)
    if len(packet) != 6+length:
        return None
    detail = None
    if event == 0x2d and length == 1:
        detail = {1:'disconnected for sleep',2:'configured for wake'}.get(packet[6])
    if event == 0x2e and length == 8:
        detail = {0:'no Bluetooth wake reported',1:'unexpected wake event',2:'remote wake reported'}.get(packet[6])
    return f'hci{index} {detail}' if detail else None


def management_events(sock, details=None):
    events = []
    if sock is not None:
        for _ in range(512):
            try:
                packet = sock.recv(4096)
            except BlockingIOError:
                break
            if details is not None and (detail := bluetooth_sleep_detail(packet)):
                details.add(detail)
            if (event := management_event(packet)) is not None:
                events.append(event)
    return events


def identified_bluetooth_wake(peers, events, irq):
    suspended = set()
    resumed = set()
    for kind, index, address in events:
        if kind == 'suspend':
            suspended.add(index)
        elif index in suspended:
            resumed.add((index, address))
            suspended.remove(index)
        else:
            return False
    if len(resumed) != 1:
        return False
    peer = resumed.pop()
    return peer in peers and (irq is None or irq in peers[peer])


def wake_source(host, irq, direct, usb, peers, events, eligible=None):
    # A peer report takes precedence over a shared USB transport interrupt.
    # An unidentified peer still rules out an independent USB classification.
    if identified_bluetooth_wake(peers, events, irq):
        index, address = next((index, address) for kind, index, address in events if kind == 'resume')
        return f'Bluetooth gamepad on hci{index} (kernel Bluetooth Management)', (index, address)
    if any(kind == 'resume' for kind, _, _ in events) or not irq:
        return None
    actions = (read_text(host.sysfs/'kernel/irq'/irq/'actions') or '').split(',')
    if len(actions) != 1 or not actions[0]:
        return None
    if irq in direct and controller_wake_irq(host, eligible).get(irq) == direct[irq]:
        return f'USB controller {direct[irq].name} (dedicated IRQ {irq})', direct[irq]
    after = usb_wake_evidence(host, eligible)
    if identified_usb_wake(usb, after, irq):
        device = next(path for path, count in after[1].items() if count > usb[1].get(path, count))
        return f'USB controller {device.name} (device wake counter and IRQ {irq})', device
    return None


def active_desktop_session(switch=None):
    if switch is not None and command(str(switch),'status').strip() != 'Plasma: 1 | Game Mode: 0':
        return None
    session = command('loginctl','show-user',str(os.getuid()),'-p','Display','--value').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]+',session):
        return None
    info = properties(command('loginctl','show-session',session,'-p','Active','-p','Remote',
                              '-p','LockedHint','-p','Type'))
    if info.get('Active') != 'yes' or info.get('Remote') != 'no' or info.get('Type') not in ('wayland','x11'):
        return None
    locked = info.get('LockedHint')
    return (session,locked == 'yes') if locked in ('yes','no') else None



def suspend_mode(session):
    """Classify the verified local session without assuming Plasma on probe failure."""
    try:
        desktop = command('loginctl','show-session',session,'-p','Desktop','--value').strip().lower()
    except (OSError,ValueError,subprocess.SubprocessError):
        return None
    if desktop in ('kde','plasma','plasmawayland'):
        return 'desktop'
    if 'gamescope' in desktop or desktop == 'steam':
        return 'game'
    return None


def steam_game_mode_ready(proc=Path('/proc')):
    """Check that the Gamescope compositor has started and Steam is using it."""
    uid = os.getuid()
    runtime = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{uid}')
    try:
        pids = command('pgrep','-u',str(uid),'-x','steam').splitlines()
    except (OSError,ValueError,subprocess.SubprocessError):
        return False
    for pid in pids:
        if not pid.isdecimal():
            continue
        try:
            if b'-gamepadui' not in (proc/pid/'cmdline').read_bytes().split(b'\0'):
                continue
            environment = (proc/pid/'environ').read_bytes().split(b'\0')
        except OSError:
            continue
        for entry in environment:
            if entry.startswith(b'GAMESCOPE_WAYLAND_DISPLAY='):
                display = entry.partition(b'=')[2]
                if re.fullmatch(rb'[A-Za-z0-9_.-]+',display) and (runtime/os.fsdecode(display)).is_socket():
                    return True
    return False


def _wake_event_sockets():
    """Open optional passive wake monitors independently."""
    import socket
    bluetooth = None
    try:
        # Management events are passive. Hardened kernels may restrict the
        # resume notification to privileged peers; do not grant capabilities.
        bluetooth = socket.socket(socket.AF_BLUETOOTH,socket.SOCK_RAW,socket.BTPROTO_HCI)
        bluetooth.bind((0xffff,3))
        bluetooth.setblocking(False)
    except (OSError,ValueError,TypeError):
        if bluetooth is not None:
            bluetooth.close()
        bluetooth = None
    topology_socket = None
    try:
        topology_socket = socket.socket(socket.AF_NETLINK,socket.SOCK_DGRAM | socket.SOCK_CLOEXEC,
                                        getattr(socket,'NETLINK_KOBJECT_UEVENT',15))
        topology_socket.bind((0,1))
        topology_socket.setblocking(False)
    except OSError:
        if topology_socket is not None:
            topology_socket.close()
        topology_socket = None
    return bluetooth, topology_socket


def run_wake_switch(home, log, *, wake_automation_check=None, on_resume_cycle=None):
    """Watch logind from the existing controller reader."""
    from gi.repository import Gio, GLib

    switch = home/'.local/share/bazzite-companion-manager'/'bin/session-switch'
    host = Host()
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
    before_sleep = None
    bluetooth, topology_socket = _wake_event_sockets()

    def record(message):
        log.info('Controller wake: %s',message)
        try:
            private = switch_diagnostic(home)
            with tempfile.NamedTemporaryFile(dir=private.parent,delete=False) as file:
                file.write((message+'\n').encode())
            Path(file.name).replace(private)
        except OSError:
            pass

    def sleep_offset():
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()

    inhibitor = None
    wake_timer = game_timer = 0
    topology_watch = topology_timer = 0
    reconciling = threading.Lock()
    attempted = set()
    armed_test = None
    resume_inputs, resume_activity = {}, {}
    refused, conflicts = set(), set()

    def run_reconciliation():
        try:
            reconcile_usb_wake(host,home,log,attempted)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            log.info('Controller wake: Could not refresh the saved USB wake configuration: %s',error)
        finally:
            reconciling.release()

    def reconcile_when_idle():
        nonlocal topology_timer
        if wake_timer or before_sleep is not None:
            return GLib.SOURCE_CONTINUE
        topology_timer = 0
        if reconciling.acquire(blocking=False):
            threading.Thread(target=run_reconciliation,name='bcm-usb-wake-reconcile',daemon=True).start()
        return GLib.SOURCE_REMOVE

    def queue_reconciliation():
        nonlocal topology_timer
        if topology_socket is not None and not topology_timer:
            topology_timer = GLib.timeout_add(850,reconcile_when_idle)

    def topology_changed(_channel,_condition):
        nonlocal topology_watch
        for _ in range(64):
            try:
                packet, sender = topology_socket.recvfrom(16384)
            except BlockingIOError:
                break
            except OSError:
                topology_watch = 0
                return GLib.SOURCE_REMOVE
            if controller_uevent(packet,sender):
                queue_reconciliation()
        return GLib.SOURCE_CONTINUE

    def monitoring():
        return (switch_on_wake_path(home).is_file()
                or pending_wake_test(wake_monitor_settings(home))
                or bool(wake_automation_check and wake_automation_check()))

    def hold_sleep():
        try:
            handle, files = bus.call_with_unix_fd_list_sync('org.freedesktop.login1','/org/freedesktop/login1',
                'org.freedesktop.login1.Manager','Inhibit',GLib.Variant('(ssss)',
                ('sleep','Manager','Capture wake evidence','delay')),
                GLib.VariantType.new('(h)'),Gio.DBusCallFlags.NONE,1200,None,None)
            return files.get(handle.unpack()[0])
        except (OSError,ValueError,GLib.Error):
            return None

    resume_cancel = threading.Event()
    reconnected_cycle = set()
    sources = ResumeDevices()
    collect_cycle = False
    switch_candidates = {}
    detection_failed = False

    pre_mode = None
    switch_eligible = False

    def trigger_wake_automations(then):
        ids = reconnected_cycle | sources.reconnected
        options = dict(pre_mode=pre_mode, device_types=dict(sources.types),
                       detection_failed=detection_failed or sources.failed, cancel_event=resume_cancel)

        def dispatch():
            try:
                on_resume_cycle(ids, **options)
            finally:
                GLib.idle_add(then)

        threading.Thread(target=dispatch, name='bcm-wake-automations', daemon=True).start()

    def cancel_pending():
        nonlocal wake_timer, game_timer, resume_cancel
        resume_cancel.set()
        resume_cancel = threading.Event()
        reconnected_cycle.clear()
        switch_candidates.clear()
        for timer in (wake_timer, game_timer):
            if timer:
                GLib.source_remove(timer)
        wake_timer = game_timer = 0
        close_resume_inputs()
        resume_activity.clear()
        refused.clear()
        conflicts.clear()

    def observation(key, result, observed, *, reconnected=False):
        if not key and not armed_test:
            return
        try:
            with edit_wake_monitor(home) as settings:
                if key:
                    reports = settings.setdefault('reconnections' if reconnected else 'observations', {})
                    reports.pop(key, None)
                    reports[key] = {'observed':observed, 'gameMode':result}
                    if len(reports) > 32:
                        del reports[next(iter(reports))]
                # An excluded controller can reconnect before the one being
                # tested. Keep the test armed for the rest of the window.
                if (armed_test and pending_wake_test(settings) == armed_test
                        and (key == armed_test['id'] or result not in ('disabled','wake-disabled'))):
                    settings['test']['status'] = (
                        ('inferred' if reconnected else 'verified') if key == armed_test['id'] else 'unverified')
        except (OSError,ValueError) as error:
            log.warning('Controller wake: Could not save the verification result: %s', error)

    game_starting = False

    def check_game_mode(key, observed, deadline, session, reconnected=False):
        nonlocal game_timer, game_starting
        result, message = None, None
        try:
            status = command(str(switch),'status').strip()
            if status == 'Plasma: 0 | Game Mode: 1':
                game_starting = True
                # A session launcher can be active while it runs Bazzite's recovery
                # and returns to Plasma before even starting the compositor.
                if steam_game_mode_ready():
                    result = 'confirmed'
                    message = 'Steam Game Mode started in Gamescope after the controller wake request.'
            elif status == 'Plasma: 1 | Game Mode: 0':
                current = active_desktop_session()
                if current is not None and (game_starting or current[0] != session):
                    result = 'returned'
                    message = 'Bazzite returned to Desktop Mode before Steam Game Mode started. Check the Gamescope journal.'
        except (OSError,ValueError,subprocess.SubprocessError):
            pass
        if result is None and time.monotonic() < deadline:
            return GLib.SOURCE_CONTINUE
        if result is None:
            result = 'unconfirmed'
            message = 'Bazzite accepted the controller wake request, but Steam Game Mode startup could not be confirmed.'
        game_timer = 0
        observation(key,result,observed,reconnected=reconnected)
        record(message)
        return GLib.SOURCE_REMOVE

    def request_switch(session, source, key, *, receiver=None, reconnected=False):
        nonlocal game_timer, game_starting
        observed = int(time.time())
        settings = wake_monitor_settings(home)
        origin = 'manual' if key in settings.get('classifications', {}) else 'automatic'
        source += f' [{origin} controller classification]'
        if not allows_controller_wake(settings,key,receiver):
            if key not in refused:
                observation(key, 'wake-disabled', observed, reconnected=reconnected)
                record(source + '. Wake is disabled for this controller.')
                refused.add(key)
            return False
        if armed_test and armed_test.get('kind') == 'practice':
            if armed_test['id'] != key:
                return False
            observation(key, 'skipped', observed, reconnected=reconnected)
            record(source + '. Wake practice complete. Session left unchanged.')
            return True
        enabled = switch_eligible and switch_on_wake_path(home).is_file()
        permitted = game_mode_enabled(settings, key, classification(settings, key, CONTROLLER), receiver)
        if not (enabled and permitted):
            if key not in refused:
                observation(key, 'disabled', observed, reconnected=reconnected)
                reason = 'Wake on Controller is off' if not enabled else 'Game Mode switching is disabled for this controller'
                record(source + f'. {reason}.')
                refused.add(key)
            return False
        current = active_desktop_session(switch)
        if current is None or current[0] != session[0]:
            observation(key, 'skipped', observed, reconnected=reconnected)
            record(source + '. The original active Plasma session could not be verified after resume. No switch requested.')
            return True
        context = source + '. Plasma after resume: ' + ('locked' if current[1] else 'unlocked') + '. '
        if current[1] and not shutil.which('steamosctl'):
            observation(key, 'skipped', observed, reconnected=reconnected)
            record(context + 'Supported Bazzite session switch unavailable while locked. Session left unchanged.')
            return True
        record(context + 'Requesting Game Mode through session-switch.')
        try:
            command(str(switch), 'wake-game')
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            observation(key, 'failed', observed, reconnected=reconnected)
            record(context + 'Bazzite session switch failed: ' + str(error).strip()[-200:])
            return True
        observation(key, 'requested', observed, reconnected=reconnected)
        record(context + 'Bazzite accepted the session switch request. Game Mode startup is managed by the system.')
        if key:
            game_starting = False
            game_timer = GLib.timeout_add(500,check_game_mode,key,observed,time.monotonic()+30,session[0],reconnected)
        return True

    def consider_switch(session, source, key, *, receiver=None, reconnected=False):
        if not collect_cycle:
            return request_switch(session, source, key, receiver=receiver, reconnected=reconnected)
        # Keep the first evidence for each controller until the window closes.
        switch_candidates.setdefault(key, (source, receiver, reconnected))
        return False

    def close_resume_inputs():
        for fd, _ in resume_inputs.values():
            os.close(fd)
        resume_inputs.clear()

    def finish_resume():
        nonlocal wake_timer
        wake_timer = 0
        close_resume_inputs()
        return GLib.SOURCE_REMOVE

    def evidence(read, fallback, *args, **kwargs):
        try:
            return read(*args,**kwargs)
        except (OSError,ValueError,subprocess.SubprocessError):
            conflicts.add('Some hardware wake evidence was unavailable')
            return fallback

    def check_resume_activity(session, prior, retained_inputs, connections, counters, hubs, blockers,
                              adapter, possible, hub, ports, deadline, earliest, latest):
        nonlocal detection_failed
        if collect_cycle and time.monotonic() <= deadline:
            sources.sample(home, host)
        current_counters, advanced, peer_wake = None, set(), False
        live = {}
        try:
            current_counters = wake_event_counters(host)
            transports = {values[0] for values in connections.values()}
            advanced = advanced_usb_counters(counters,current_counters)
            peer_wake = any(kind == 'resume' for kind, _, _ in management_events(bluetooth))
            if peer_wake:
                conflicts.add('Bluetooth reported another wake peer')
            hub_changes = advanced_usb_counters(hubs,wake_event_counters(host,hubs=True))
            local = advanced_local_counters(blockers,non_controller_events(host))
            competing = (advanced-transports) | (hub_changes-{hub}) | local
            if competing:
                details = ', '.join(sorted({path.name for path in competing})[:6])
                conflicts.add(f'competing hardware wake counters ({details})')
        except (OSError,ValueError):
            conflicts.add('Wake counters could not be checked')

        try:
            settings = wake_monitor_settings(home)
            if (hub is not None and current_counters is not None and not peer_wake
                    and wake_event_changes(counters,current_counters) == set()):
                device = reconnected_usb_gamepad(host,hub,ports)
                identity = host.usb_identity(device) if device is not None else None
                if identity is not None and time.monotonic() <= deadline:
                    key = host.resume_usb_key(device,identity,settings)
                    source = 'USB gamepad (hub wake event and receiver re-enumeration)'
                    if conflicts:
                        elapsed = time.monotonic() - (deadline-RESUME_WINDOW)
                        source = f'USB controller reconnected {elapsed:.2f} s after resume and took priority over '
                        source += ', '.join(sorted(conflicts))
                    if key and classification(settings,key,CONTROLLER) == CONTROLLER:
                        receiver = usb_receiver_key(identity)
                        if allows_controller_wake(settings,key,receiver):
                            reconnected_cycle.add(key)
                        if consider_switch(session, prior + source,key,receiver=receiver,reconnected=True):
                            return finish_resume()

            try:
                objects = host.bluez()
            except (OSError,ValueError,subprocess.SubprocessError):
                detection_failed = True
                objects = {}
            inputs = host.gamepad_inputs()
            live = host.resume_devices(objects,settings,inputs)
            current_connections = bluetooth_connections(host,inputs,objects,settings)
            adapter_peers = {path for path, (transport, connected, _, _) in current_connections.items()
                             if transport == adapter and connected and not connections.get(path,(None,False))[1]}
            addresses = bluetooth_addresses(inputs)
            if any(connected and allowed and not gamepad and
                   bluetooth_class(objects[path][DEVICE],addresses) == GENERIC and
                   (not connections.get(path,(None,False))[1] or advanced == {transport})
                   for path, (transport, connected, allowed, gamepad) in current_connections.items()):
                conflicts.add('A competing Bluetooth device connected')

            # Keep only inputs that have stayed present since suspend, even
            # when Linux reuses an evdev number for a new input instance.
            for path, item in tuple(retained_inputs.items()):
                props = objects.get(item.peer, {}).get(DEVICE, {}) if item else {}
                if path not in inputs or props.get('Connected') is False:
                    del retained_inputs[path]
            connected_slots = {(item.key,item.slot) for item in retained_inputs.values() if item is not None}
            for item in live.values():
                now = time.monotonic()
                if now > deadline:
                    break
                if (not item.wake_allowed or item.path in retained_inputs or
                        (item.key,item.slot) in connected_slots):
                    continue
                if item.key and allows_controller_wake(settings,item.key,item.receiver):
                    reconnected_cycle.add(item.key)
                elapsed = now - (deadline-RESUME_WINDOW)
                source = f'{item.name} reconnected via {item.transport} {elapsed:.2f} s after resume'
                if item.peer and (profile := bluetooth_hid_profile(objects.get(item.peer,{}).get(DEVICE,{}))):
                    before = connections.get(item.peer)
                    link = ('connected' if before[1] else 'disconnected') if before else 'unknown'
                    source += f' ({profile}, {link} before suspend)'
                if item.peer in possible and adapter_peers == {item.peer}:
                    source += ' (Bluetooth adapter wake event counter)'
                if conflicts:
                    source += ' and took priority over ' + ', '.join(sorted(conflicts))
                if consider_switch(session,prior + source,item.key,receiver=item.receiver,reconnected=True):
                    return finish_resume()

            for node, (fd, path) in tuple(resume_inputs.items()):
                if node not in live or live[node].path != path:
                    os.close(fd)
                    del resume_inputs[node]
            if not conflicts:
                for node, item in live.items():
                    try:
                        if node not in resume_inputs:
                            fd = os.open(node,os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
                            resume_inputs[node] = (fd, item.path)
                        fd, _ = resume_inputs[node]
                        for _ in range(8):
                            data = os.read(fd,INPUT_EVENT.size*64)
                            if not data:
                                break
                            if meaningful_input(data,earliest,latest):
                                resume_activity[item.key] = item
                    except OSError as error:
                        if error.errno not in (errno.EAGAIN,errno.EWOULDBLOCK) and node in resume_inputs:
                            os.close(resume_inputs.pop(node)[0])
        except (OSError,ValueError,subprocess.SubprocessError):
            detection_failed = True
            conflicts.add('Wake evidence became unavailable')
        if time.monotonic() < deadline:
            return GLib.SOURCE_CONTINUE

        key = resume_decision(resume_activity, bool(conflicts))
        if collect_cycle and callable(on_resume_cycle):
            cycle = resume_cancel

            def after_actions():
                if not cycle.is_set():
                    decide(session, prior, live, key)
                return GLib.SOURCE_REMOVE

            finish_resume()
            trigger_wake_automations(after_actions)
            return GLib.SOURCE_REMOVE
        return decide(session, prior, live, key)

    def decide(session, prior, live, key):
        for candidate, (source, receiver, reconnected) in switch_candidates.items():
            if request_switch(session,source,candidate,receiver=receiver,reconnected=reconnected):
                return finish_resume()
        item = next((entry for entry in live.values() if entry.key == key), None)
        if item is not None and request_switch(
                session, prior + f'Inferred controller wake: {item.name} via {item.transport} (gamepad button activity)',
                item.key, receiver=item.receiver, reconnected=True):
            return finish_resume()
        if not refused or armed_test:
            observation(None,None,None)
        if not refused:
            reason = ', '.join(sorted(conflicts)) or 'No eligible controller reconnected or provided unique button activity'
            record(prior + f'{reason}. Session left unchanged.')
        return finish_resume()

    def on_sleep(_bus, _sender, _path, _interface, _member, args, _data=None):
        nonlocal sources, before_sleep, inhibitor, wake_timer, armed_test, topology_timer, collect_cycle, detection_failed
        nonlocal pre_mode, switch_eligible
        sleeping, = args.unpack()
        try:
            if sleeping:
                if topology_timer:
                    GLib.source_remove(topology_timer)
                    topology_timer = 0
                cancel_pending()
                before_sleep = None
                preferences = wake_monitor_settings(home)
                armed_test = pending_wake_test(preferences)
                detection_failed = False
                collect_cycle = bool(not armed_test and wake_automation_check and wake_automation_check())
                if collect_cycle:
                    sources = ResumeDevices()
                    sources.sample(home, host)
                if not switch_on_wake_path(home).is_file() and not armed_test and not collect_cycle:
                    log.info('Controller wake: Wake on Controller is off. Session left unchanged.')
                    return
                offset = sleep_offset()
                switch_eligible = switch_on_wake_path(home).is_file()
                session = active_desktop_session(switch if switch_eligible and not collect_cycle else None)
                pre_mode = suspend_mode(session[0]) if session and collect_cycle else None
                if collect_cycle:
                    switch_eligible = (switch_eligible and pre_mode == 'desktop'
                                       and evidence(active_desktop_session,None,switch) == session)
                if session is None:
                    observation(None,None,None)
                    record('No local active Plasma session before suspend. Session switching skipped.')
                    return
                evidence(management_events,[],bluetooth)
                inputs = host.gamepad_inputs()
                eligible = evidence(eligible_usb_wake,{},host,inputs,preferences)
                objects = {}
                try:
                    objects = host.bluez()
                except (OSError,ValueError,subprocess.SubprocessError):
                    detection_failed = True
                    log.info('Controller wake: BlueZ inventory unavailable.')
                counters = evidence(wake_event_counters,{},host)
                hubs = evidence(wake_event_counters,{},host,hubs=True)
                original = host.resume_devices(objects,preferences,inputs)
                retained_inputs = dict.fromkeys(inputs)
                for node, item in original.items():
                    retained_inputs[item.path] = item
                    try:
                        fd = os.open(node,os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
                        resume_inputs[node] = (fd, item.path)
                    except OSError:
                        continue
                before_sleep = (
                    offset,time.time(),session,evidence(controller_wake_irq,{},host,eligible),
                    evidence(usb_wake_evidence,({},{}),host,eligible),
                    evidence(bluetooth_wake_peers,{},host,objects,inputs,preferences),counters,eligible,
                    evidence(bluetooth_connections,{},host,inputs,objects,preferences),objects,hubs,
                    evidence(usb_hub_ports,{},host,hubs),retained_inputs,evidence(non_controller_events,{},host))
                return

            previous, before_sleep = before_sleep,None
            queue_reconciliation()
            if previous is None or not monitoring():
                close_resume_inputs()
                if previous is None and monitoring():
                    log.info('Controller wake: Resume received without a saved suspend snapshot. No switch requested.')
                return
            resume_time = time.monotonic()
            wall = time.time()
            after = evidence(wake_event_counters,{},host)
            (offset, prepared, session, direct, usb, peers, counters, eligible, connections, objects, hubs,
             ports, retained_inputs, blockers) = previous
            label = {None:'Unknown', 'desktop':'Plasma', 'game':'Game Mode'}[pre_mode] if collect_cycle else 'Plasma'
            prior = 'Before suspend: ' + label + ' (' + ('locked' if session[1] else 'unlocked') + '). '
            if sleep_offset()-offset < .02:
                close_resume_inputs()
                observation(None,None,None)
                record(prior + 'No completed suspend cycle was observed.')
                return
            irq = evidence(read_text,None,host.sysfs/'power/pm_wakeup_irq')
            irq = irq if irq and irq.isdecimal() and int(irq) else None
            details = set()
            events = evidence(management_events,[],bluetooth,details)
            if details:
                prior += ', '.join(sorted(details)) + '. '
            peer_report = any(kind == 'resume' for kind, _, _ in events)
            detected = {} if peer_report else evidence(eligible_usb_wake,{},host,host.gamepad_inputs(),wake_monitor_settings(home))
            source = evidence(wake_source,None,host,irq,direct,usb,peers,events,detected)
            if source:
                label, device = source
                if isinstance(device,Path):
                    key = eligible[device].key
                else:
                    index, address = device
                    key = bluetooth_device_key(objects,f'/org/bluez/hci{index}',address)
                receiver = usb_receiver_key(eligible[device].usb) if isinstance(device,Path) else None
                if consider_switch(session,prior + label,key,receiver=receiver):
                    close_resume_inputs()
                    return

            adapter = hub = None
            possible = set()
            if not peer_report:
                device = event_wake_device(counters, after)
                if irq is None and device in eligible and device in detected:
                    target = eligible[device]
                    if consider_switch(session, prior + 'USB controller (unique device wake event counter)',
                                      target.key,receiver=usb_receiver_key(target.usb)):
                        close_resume_inputs()
                        return
                if device is not None and (irq is None or irq in transport_irqs(host,device)):
                    if any(transport == device for transport, _, _, _ in connections.values()):
                        adapter = device
                        if not any(transport == adapter and active and allowed
                                   for transport, active, allowed, _ in connections.values()):
                            possible = bluetooth_wake_candidates(connections,adapter)
                if ports and wake_event_changes(counters,after) == set():
                    candidate = event_wake_device(hubs,evidence(wake_event_counters,{},host,hubs=True))
                    if candidate is not None and (irq is None or irq in transport_irqs(host,candidate)):
                        hub = candidate
            if peer_report:
                conflicts.add('Bluetooth reported a wake peer')
            elif irq is not None and adapter is None:
                conflicts.add(f'Kernel wake IRQ {irq} did not identify an eligible controller')
            args = (session,prior,retained_inputs,connections,counters,hubs,blockers,adapter,possible,hub,ports,
                    resume_time+RESUME_WINDOW,max(prepared,wall-1),wall+RESUME_WINDOW)
            if check_resume_activity(*args):
                wake_timer = GLib.timeout_add(250,check_resume_activity,*args)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            observation(None,None,None)
            close_resume_inputs()
            record('Wake evidence could not be checked. Session left unchanged.')
            log.warning('Controller wake monitor failed: %s', error)
        finally:
            if sleeping and inhibitor is not None:
                os.close(inhibitor)
                inhibitor = None
            elif not sleeping and inhibitor is None:
                inhibitor = hold_sleep()

    bus.signal_subscribe('org.freedesktop.login1','org.freedesktop.login1.Manager',
        'PrepareForSleep','/org/freedesktop/login1',None,Gio.DBusSignalFlags.NONE,on_sleep)
    # A rule may be enabled immediately before the first PrepareForSleep.
    # Release the delay fd in on_sleep even when there is nothing to collect.
    inhibitor = hold_sleep()
    if topology_socket is not None:
        channel = GLib.IOChannel.unix_new(topology_socket.fileno())
        topology_watch = GLib.io_add_watch(channel,GLib.PRIORITY_DEFAULT,GLib.IO_IN,topology_changed)
        queue_reconciliation()
    record('Watching logind suspend and resume events. Bluetooth Management socket: ' +
           ('open.' if bluetooth is not None else 'unavailable.'))
    try:
        GLib.MainLoop().run()
    finally:
        cancel_pending()
        if topology_timer:
            GLib.source_remove(topology_timer)
        if topology_watch:
            GLib.source_remove(topology_watch)
        if topology_socket is not None:
            topology_socket.close()
        if inhibitor is not None:
            os.close(inhibitor)
        if bluetooth is not None:
            bluetooth.close()


class PermissionNeeded(ValueError):
    """Retry an authorized operation through the visible terminal."""


def command(*args, interactive=False):
    env = {**os.environ, 'LC_ALL': 'C'}
    env.pop('DBUS_SYSTEM_BUS_ADDRESS', None)
    if interactive:
        # Keep sudo's terminal prompt and let the job wrapper capture errors.
        result = subprocess.run(args, stdout=subprocess.PIPE, text=True, env=env)
    else:
        result = subprocess.run(args, capture_output=True, text=True, errors='replace',
                                stdin=subprocess.DEVNULL, env=env, timeout=8)
    if result.returncode:
        reason = (result.stderr or result.stdout or '').strip()
        if any(s in reason.lower() for s in (
                'accessdenied', 'access denied', 'permission denied', 'not authorized',
                'notauthorized', 'not permitted', 'rejected send message', 'authentication required',
                'insufficient privileges')):
            raise PermissionNeeded(reason)
        raise ValueError(reason or f'{Path(args[0]).name} failed (exit {result.returncode}).')
    return result.stdout


def read_text(path):
    try:
        return path.read_text(encoding='utf-8', errors='replace').strip()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        if error.errno == errno.ENODATA:
            return None
        raise


def properties(text):
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def device_key(kind, *identity):
    data = json.dumps(identity, separators=(',', ':')).encode()
    return kind + '-' + hashlib.sha256(data).hexdigest()[:32]


def native_dependencies():
    return {
        'systemd': shutil.which('systemctl') is not None,
        'D-Bus': shutil.which('busctl') is not None,
        'udev': shutil.which('udevadm') is not None,
        'bluetoothctl': shutil.which('bluetoothctl') is not None,
        'BlueZ': any(path.is_file() for path in (
            Path('/usr/lib/systemd/system/bluetooth.service'), Path('/usr/libexec/bluetooth/bluetoothd'),
            Path('/usr/lib/bluetooth/bluetoothd'), Path('/usr/sbin/bluetoothd'))),
        'sysfs': Path('/sys/devices').is_dir(),
    }


def missing_packages(*, bluez_available=False, sysfs=Path('/sys'), deployment=None):
    """Only BlueZ may be layered. Core Bazzite components are host prerequisites."""
    deps = native_dependencies()
    if bluez_available or deps['BlueZ'] or not all(deps[key] for key in ('systemd', 'D-Bus', 'sysfs')):
        return []
    if not any((hci/'device').exists() for hci in (sysfs/'class/bluetooth').glob('hci[0-9]*')):
        return []
    rpm = shutil.which('rpm')
    if rpm is None:
        return []
    try:
        query = subprocess.run([rpm, '-q', '--quiet', 'bluez'], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return []
    present = query.returncode == 0
    missing = query.returncode == 1 and not query.stderr
    if not present and not missing:
        return []
    if deployment is not None:
        import host_dependencies
        state = host_dependencies.package_deployment_state(
            'bluez', available=present, snapshot=deployment)
        if state == 'pending-install':
            return []
        if state in ('missing', 'pending-removal'):
            return ['bluez']
        return []
    return ['bluez'] if missing else []


@dataclass
class Target:
    key: str
    name: str
    connection: str
    value: bool | None
    status: str
    note: str
    present: bool = True
    connected: bool | None = None
    paired: bool | None = None
    names: list[str] = dataclass_field(default_factory=list)
    location: str | None = None
    usb: tuple[str, ...] | None = None
    path: Path | None = None
    adapter: str | None = None
    automatic: str = CONTROLLER
    hardware_key: str | None = None
    fingerprint: str | None = None
    serial_key: str | None = None
    ambiguous: bool = False
    index: str | None = None
    steam_role: str | None = None
    runtime_node: str | None = None

    def summary(self):
        return {'name': self.name, 'connection': self.connection, 'names': self.names}

    def remembered(self):
        return {**self.summary(), 'usbModel': list(self.usb[2:4]) if self.usb else None,
                'usbReceiver':usb_receiver_key(self.usb), 'automatic': self.automatic,
                **({'steamRole': self.steam_role} if self.steam_role else {})}

    def public(self, record, uid):
        owned = bool(record and record.get('owner', uid) == uid)
        status, note = self.status, self.note
        if record and not owned:
            note += ' This wake setting is managed by another desktop account.'
        if owned and self.value is not None and record['desired'] != self.value:
            status = 'Requires Configuration'
            note += ' The current setting differs from the saved preference.'
        if owned and self.usb and not record['desired']:
            note += ' The disabled USB setting applies to this connection. The host can reset it on reconnect or reboot.'
        can_toggle = self.present and self.value is not None and (
            self.status in ('Enabled', 'Disabled') or self.value is True
        ) and (self.paired is True or self.usb is not None) and (owned or not record)
        return {
            **self.summary(), 'id': self.key, 'state': status, 'enabled': self.value,
            'present': self.present, 'connected': self.connected, 'diagnostic': note.strip(),
            'canToggle': can_toggle, 'canRestore': owned, 'managed': owned,
            'wakeVerified': False, 'location': self.location,
        }


def configured_status(value):
    return 'Enabled' if value else 'Disabled'


def unavailable(key, summary):
    return Target(key, summary['name'], summary['connection'], None, 'Disconnected',
                  'Device is unavailable. Reconnect it and select Refresh Devices.',
                  present=False, names=summary.get('names', []), automatic=summary.get('automatic', CONTROLLER))


def is_bluetooth_gamepad(props, controller_addresses):
    # Bluetooth SIG HID Appearance and Classic Peripheral minor classes.
    cod = props.get('Class') or 0
    return (props.get('Appearance') in (0x03C3, 0x03C4)
            or ((cod & 0x1F00) == 0x0500 and ((cod >> 2) & 0x0F) in (1, 2))
            or props.get('Address', '').lower() in controller_addresses)


class Host:
    def __init__(self, sysfs=Path('/sys'), rules=UDEV_RULES, usb_state=USB_STATE):
        self.sysfs = sysfs
        self.rules = rules
        self.usb_state = usb_state
        self.scan_available = sysfs == Path('/sys') and Path('/usr/bin/btmgmt').is_file()

    def sleep(self):
        try:
            states = read_text(self.sysfs/'power/state')
            modes = (read_text(self.sysfs/'power/mem_sleep') or '').split()
        except OSError:
            return {'states': [], 'modes': [], 'active': None, 'supported': None}
        suspend = [v for v in ('freeze', 'standby', 'mem') if v in (states or '').split()]
        return {'states': suspend, 'modes': [v.strip('[]') for v in modes],
                'active': next((v[1:-1] for v in modes if v.startswith('[')), None),
                'supported': bool(suspend) if states is not None else None}

    def dbus(self, *args, elevated=False):
        prefix = ['/usr/bin/sudo', '--'] if elevated else []
        return command(*prefix, '/usr/bin/busctl', '--system', '--auto-start=no',
                       '--allow-interactive-authorization=no', '--timeout=5s', '--json=short',
                       *args, interactive=elevated)

    def bluez(self):
        reply = json.loads(self.dbus('call', BLUEZ, '/', 'org.freedesktop.DBus.ObjectManager',
                                     'GetManagedObjects'))
        try:
            return {path: {interface: {key: value['data'] for key, value in props.items()}
                           for interface, props in interfaces.items()}
                    for path, interfaces in reply['data'][0].items()}
        except (KeyError, AttributeError, IndexError, TypeError) as exc:
            raise ValueError('BlueZ returned an unexpected device list.') from exc

    def bluez_value(self, path):
        reply = json.loads(self.dbus('get-property', BLUEZ, path, DEVICE, 'WakeAllowed'))
        value = reply['data']
        if reply.get('type') != 'b' or type(value) is not bool:
            raise ValueError('BlueZ returned an invalid WakeAllowed value.')
        return value

    def set_bluetooth(self, path, value, *, elevated=False):
        self.dbus('set-property', BLUEZ, path, DEVICE, 'WakeAllowed', 'b',
                  'true' if value else 'false', elevated=elevated)
        if self.bluez_value(path) != value:
            raise ValueError('BlueZ did not apply the requested WakeAllowed setting.')

    def resolved_device(self, link):
        try:
            path = link.resolve(strict=True)
        except (FileNotFoundError, NotADirectoryError):
            return None
        return path if path.is_relative_to(self.sysfs/'devices') else None

    def usb_parent(self, path):
        return next((p for p in (path, *path.parents) if p.is_relative_to(self.sysfs/'devices')
                     and properties(read_text(p/'uevent') or '').get('DEVTYPE') == 'usb_device'), None)

    def adapter_transport(self, path):
        adapter = self.resolved_device(self.sysfs/'class/bluetooth'/path.rsplit('/', 1)[-1]/'device')
        if adapter is None:
            return None, None
        transport = self.usb_parent(adapter)
        if transport is not None:
            return transport, 'USB'
        transport = next((p for p in (adapter, *adapter.parents) if p.is_relative_to(self.sysfs/'devices')
                          and (p/'subsystem').resolve().name == 'pci'), None)
        if transport is not None:
            return transport, 'PCI'
        # SoC, SDIO and UART transports may expose their own wake controls.
        transport = next((p for p in (adapter,*adapter.parents) if p.is_relative_to(self.sysfs/'devices')
                          and (p/'power/wakeup').is_file()), None)
        return transport, (transport/'subsystem').resolve().name if transport else None

    def adapter_status(self, path, props):
        if not props.get('Powered'):
            return 'Requires Configuration', 'The Bluetooth adapter is powered off.'
        transport, _ = self.adapter_transport(path)
        if transport is None:
            return 'Unknown', 'The wake path for this Bluetooth adapter could not be determined.'
        wake = read_text(transport/'power/wakeup')
        if wake in (None, ''):
            return 'Unsupported', 'The kernel exposes no system wake control for this Bluetooth adapter.'
        if wake == 'disabled':
            return 'Requires Configuration', 'Wake is disabled on the Bluetooth adapter shared by its devices.'
        if wake != 'enabled':
            return 'Unknown', 'The Bluetooth adapter returned an unexpected wake state.'
        return self.upstream_status(transport)

    def suspend_scan(self,index,radio):
        if not self.scan_available or index is None:
            return None
        try:
            if scan_radio(index) == radio:
                return scan_values(index)
        except (OSError,ValueError,subprocess.TimeoutExpired):
            return None

    def adapter_wake_targets(self, objects):
        adapters = {}
        for path, interfaces in objects.items():
            props = interfaces.get(ADAPTER, {})
            address = props.get('Address', '')
            if not ADDRESS.fullmatch(address):
                continue
            transport, bus = self.adapter_transport(path)
            identity, value, note = None, None, ''
            if bus == 'USB' and read_text(transport/'bDeviceClass') == '09':
                status = 'Unsupported'
                note = 'The Bluetooth wake path ends at a shared USB hub.'
            elif bus == 'USB':
                identity = self.usb_identity(transport)
                status, note, value = self.usb_status(transport, identity)
                if status in ('Enabled', 'Disabled'):
                    note = 'Kernel wake policy for this Bluetooth adapter.'
            elif bus == 'PCI':
                value = WAKE_VALUES.get(read_text(transport/'power/wakeup'))
                status = 'Unsupported' if value is None else configured_status(value)
                note = 'The Manager can configure adapter wake when Linux identifies a dedicated USB device.'
            else:
                status = 'Unknown'
                note = 'Linux did not identify a USB or PCI wake path for this adapter.'
            key = device_key('adapter', *identity) if identity else device_key('adapter', address.lower())
            adapter = path.rsplit('/', 1)[-1]
            location = f'{bus} · {adapter}' if bus else adapter
            product = read_text(transport/'product') if bus == 'USB' else None
            target = Target(key, product or 'Bluetooth adapter', 'Bluetooth adapter', value, status, note,
                            usb=identity, path=transport, location=location,
                            adapter=device_key('bt',address.lower()),
                            index=adapter[3:] if re.fullmatch(r'hci[0-9]+',adapter) and props.get('Powered') else None)
            if key in adapters and adapters[key].path != transport:
                target.value = None
                target.usb = None
                target.status = 'Unknown'
                target.note = 'Linux reported multiple Bluetooth adapters with the same USB wake identity.'
            adapters[key] = target
        return adapters

    def upstream_status(self, device):
        # PCI host controllers may gate the wake request. USB hub wake policy
        # can refer to hub events, so it alone does not establish a blocked path.
        host = self.usb_host(device)
        if host is not None and read_text(host/'power/wakeup') == 'disabled':
            return 'Requires Configuration', 'Wake is disabled on the upstream PCI controller.'
        return None, ''

    def usb_host(self, device):
        return next((p for p in device.parents if p.is_relative_to(self.sysfs/'devices')
                     and (p/'subsystem').resolve().name == 'pci'), None)

    def host_identity(self, path):
        if path is None or not re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]',path.name):
            return None
        if not (read_text(path/'class') or '').startswith('0x0c03'):
            return None
        values = [read_text(path/name) for name in ('vendor','device','subsystem_vendor','subsystem_device')]
        return [path.name,*values] if all(re.fullmatch(r'0x[0-9a-f]{4}',value or '') for value in values) else None

    def set_host_wake(self, identity, value):
        path = self.resolved_device(self.sysfs/'bus/pci/devices'/identity[0])
        if self.host_identity(path) != identity:
            raise ValueError('The USB host controller changed before wake could be verified.')
        fd = os.open(path,os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            wake = Path(f'/proc/self/fd/{fd}/power/wakeup')
            current = read_text(wake)
            if self.host_identity(path) != identity or not os.path.samestat(os.fstat(fd),path.stat()):
                raise ValueError('The USB host controller changed before wake could be written.')
            if current not in WAKE_VALUES:
                raise ValueError('Linux exposes no writable wake control on the current USB host.')
            if WAKE_VALUES[current] != value:
                wake.write_text('enabled\n' if value else 'disabled\n',encoding='ascii')
            if WAKE_VALUES.get(read_text(wake)) != value:
                raise ValueError('Linux did not apply the USB host wake setting.')
        finally:
            os.close(fd)

    def usb_hub_targets(self, devices):
        hubs = {}
        for device in devices:
            path = device.path
            if not isinstance(path,Path) or device.status != 'Unsupported' or device.value is not None or not device.present:
                continue
            for hub in path.parents:
                if not hub.is_relative_to(self.sysfs/'devices'):
                    break
                if (read_text(hub/'bDeviceClass') != '09'
                        or read_text(hub/'power/wakeup') not in WAKE_VALUES):
                    continue
                identity = self.usb_identity(hub)
                if identity is None:
                    continue
                if hub not in hubs:
                    key = device_key('hub',*identity)
                    status, note, value = self.usb_status(hub,identity)
                    hubs[hub] = Target(key,read_text(hub/'product') or 'USB hub','USB hub',value,status,
                                       note,usb=identity,path=hub,
                                       location=hub.name)
                break
        return hubs

    def dedicated_usb_hub(self, hub, receiver):
        # A multi-port hub can also serve a peripheral that is temporarily unplugged.
        return (not hub.name.startswith('usb') and receiver.parent == hub and read_text(hub/'maxchild') == '1'
                and {path for path in self.usb_nodes() if hub in path.parents} == {receiver})

    def bluetooth_targets(self, objects, addresses, known):
        devices, adapters = {}, set()
        for path, interfaces in objects.items():
            props = interfaces.get(ADAPTER, {})
            address = props.get('Address', '')
            if ADDRESS.fullmatch(address):
                adapters.add(device_key('bt', address.lower()))
        for path, interfaces in objects.items():
            props = interfaces.get(DEVICE)
            if not props:
                continue
            paired = bool(props.get('Paired') or props.get('Bonded'))
            if not (paired or props.get('Connected')):
                continue
            adapter_path = props.get('Adapter', '')
            adapter_props = objects.get(adapter_path, {}).get(ADAPTER, {})
            address = adapter_props.get('Address', '')
            key = bluetooth_device_key(objects, adapter_path, props.get('Address', ''))
            if key is None:
                continue
            auto = bluetooth_class(props, addresses)
            if auto == UNCLASSIFIED and known.get(key,{}).get('automatic') == CONTROLLER:
                auto = CONTROLLER
            value = props.get('WakeAllowed')
            if type(value) is not bool:
                value = None
            try:
                status, note = self.adapter_status(adapter_path, adapter_props)
            except PermissionError:
                status, note = 'Requires Configuration', 'Permission is required to read the Bluetooth wake path.'
            if status is None:
                if value is None:
                    status, note = 'Unsupported', 'BlueZ does not expose WakeAllowed for this device.'
                else:
                    status = configured_status(value)
                    note = ('Bluetooth wake is allowed. Physical wake depends on the controller, adapter and sleep mode.'
                            if value else 'Bluetooth wake is disabled for this device.')
            if profile := bluetooth_hid_profile(props):
                note = profile + '. ' + note
            if not paired:
                status, note = 'Requires Configuration', 'Pair this Bluetooth controller to save a wake setting.'
            elif not props.get('Connected'):
                note += ' Paired and disconnected.'
            devices[key] = Target(
                key, props.get('Alias') or props.get('Name') or 'Bluetooth device',
                'Bluetooth', value, status, note, connected=bool(props.get('Connected')), paired=paired,
                location=f"Adapter {adapter_path.rsplit('/', 1)[-1]}", path=path,
                adapter=device_key('bt', address.lower()), automatic=auto,
            )
        return devices, adapters

    def gamepad_inputs(self):
        paths = set()
        # udev identifies joystick interfaces. The physical sysfs ancestry
        # below excludes virtual Steam Input devices from USB configuration.
        try:
            database = command('/usr/bin/udevadm', 'info', '--export-db', '--subsystem-match=input',
                               '--property-match=ID_INPUT_JOYSTICK=1')
            for line in database.splitlines():
                if line.startswith('P: /devices/'):
                    path = self.resolved_device(self.sysfs/line[4:])
                    if path is not None and path.parent.parent.name == 'input':
                        paths.add(path.parent)
            return {path for path in paths if physical_input(path)}
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        for link in (self.sysfs/'class/input').glob('js[0-9]*'):
            path = self.resolved_device(link)
            if path is not None and gamepad_buttons(path.parent):
                paths.add(path.parent)
        return {path for path in paths if physical_input(path)}

    def resume_devices(self, objects, settings, inputs=None):
        """Map evdev nodes to physical input instances and wake preferences."""
        if inputs is None:
            inputs = self.gamepad_inputs()
        bluetooth = {}
        for peer, interfaces in objects.items():
            props = interfaces.get(DEVICE,{})
            address = props.get('Address','')
            if (props.get('Connected') and (props.get('Paired') or props.get('Bonded'))
                    and props.get('WakeAllowed') is not False):
                key = bluetooth_device_key(objects,props.get('Adapter',''),address)
                if key:
                    bluetooth[address.lower()] = (key,props,peer)
        usb = self.usb_gamepads(inputs)
        known = classification_inventory(settings) | registered_usb_inventory(settings)
        known.update({entry['key']:entry['device'] for entry in settings.get('hubReceivers', {}).values()})
        devices, _ = resolve_usb_targets(self.usb_targets(inputs,known),settings)
        result = {}
        for key, target in devices.items():
            nodes = usb.get(target.path)
            if not nodes or classification(settings,key,target.automatic) != CONTROLLER:
                continue
            receiver = usb_receiver_key(target.usb)
            allowed = not target.ambiguous or settings.get('wakeDesired',{}).get(key) is True
            for node, name in nodes.items():
                slot = read_text(node/'uniq') or ''
                for entry in node.glob('event[0-9]*'):
                    result[Path('/dev/input')/entry.name] = ResumeInput(
                        key,name,target.connection,node,allowed,receiver=receiver,slot=slot)
        for node in inputs:
            if read_text(node/'id/bustype') != '0005' or not physical_input(node):
                continue
            peer = bluetooth.get((read_text(node/'uniq') or '').lower())
            if not peer:
                continue
            key, props, peer_path = peer
            if classification(settings,key,CONTROLLER) == CONTROLLER:
                for entry in node.glob('event[0-9]*'):
                    result[Path('/dev/input')/entry.name] = ResumeInput(
                        key,props.get('Alias') or props.get('Name') or 'Bluetooth controller','Bluetooth',
                        node,True,peer=peer_path)
        return result

    def resume_usb_key(self, device, identity, settings):
        legacy = device_key('usb',*identity)
        serial, fingerprint = self.usb_fingerprint(device)
        proof = serial or fingerprint
        if not proof:
            return legacy
        if proof in settings.get('ambiguousUSB',[]):
            return None
        return device_key('usb',proof)

    def usb_identity(self, path, *, property_name=None):
        vendor, product = read_text(path/'idVendor'), read_text(path/'idProduct')
        serial = read_text(path/'serial')
        if (not USB_ID.fullmatch(vendor or '') or not USB_ID.fullmatch(product or '')
                or (serial is not None and not SERIAL.fullmatch(serial))):
            return None
        if serial is not None and (path/'serial').read_bytes() != (serial + '\n').encode():
            return None
        try:
            data = properties(command('/usr/bin/udevadm', 'test-builtin', 'path_id', str(path)))
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None
        prop = property_name or ('ID_PATH_WITH_USB_REVISION' if data.get('ID_PATH_WITH_USB_REVISION') else 'ID_PATH')
        port = data.get(prop, '')
        if not PORT.fullmatch(port):
            return None
        return (prop, port, vendor, product, serial or '')

    def usb_fingerprint(self, path):
        vendor, product = read_text(path/'idVendor'), read_text(path/'idProduct')
        if not (USB_ID.fullmatch(vendor or '') and USB_ID.fullmatch(product or '')):
            return None, None
        serial = read_text(path/'serial') or ''
        if reliable_usb_serial(serial):
            return device_key('serial',vendor,product,serial), None
        manufacturer, name = read_text(path/'manufacturer'), read_text(path/'product')
        revision = read_text(path/'bcdDevice')
        device_class = read_text(path/'bDeviceClass')
        if not (name and (manufacturer or revision)):
            return None, None
        return None, device_key('descriptor',vendor,product,revision,device_class,manufacturer,name)

    def usb_nodes(self):
        for link in (self.sysfs/'bus/usb/devices').glob('*'):
            path = self.resolved_device(link)
            if path is not None and properties(read_text(path/'uevent') or '').get('DEVTYPE') == 'usb_device':
                yield path

    def usb_gamepads(self, inputs):
        grouped = {}
        for node in inputs:
            if read_text(node/'id/bustype') != '0003':
                continue
            path = self.usb_parent(node)
            if path is None or 'virtual' in node.relative_to(self.sysfs/'devices').parts:
                continue
            # Some boot keyboards and mice also advertise joystick buttons.
            if any(read_text(p/'bInterfaceClass') == '03' and read_text(p/'bInterfaceSubClass') == '01'
                   for p in node.parents if p != path):
                continue
            grouped.setdefault(path, {})[node] = read_text(node/'name') or 'Controller'
        return grouped

    def steam_role_for_usb(self, path):
        vendor = (read_text(path/'idVendor') or '').lower()
        product = (read_text(path/'idProduct') or '').lower()
        if vendor != STEAM_VENDOR:
            return None
        if product in STEAM_RECEIVER_PRODUCTS:
            return 'receiver'
        if product in STEAM_WIRED_PRODUCTS:
            return 'controller'
        return None

    def steam_power_supplies(self):
        entries = []
        root = self.sysfs/'class'/'power_supply'
        try:
            listed = sorted(root.iterdir(), key=lambda item: item.name.casefold())[:64]
        except OSError:
            return entries
        for entry in listed:
            name = entry.name.casefold()
            if not (name == 'steam-controller' or name.startswith(STEAM_POWER_SUPPLY_PREFIXES)):
                continue
            try:
                resolved = entry.resolve(strict=True)
            except (OSError, ValueError):
                resolved = entry
            if resolved.is_dir():
                if (_battery_read(resolved/'present').casefold() in ('0', 'false')
                        or _battery_read(resolved/'online') == '0'):
                    continue
            usb = self.usb_parent(resolved)
            if usb is None and resolved.is_dir():
                usb = self.usb_parent(resolved/'device')
            entries.append((entry.name, resolved, usb))
        return entries

    def steam_receiver_inputs(self, path, grouped, inputs):
        nodes = dict(grouped.get(path, {}))
        for node in sorted(inputs, key=str):
            if node in nodes:
                continue
            try:
                if self.usb_parent(node) != path:
                    continue
            except (OSError, ValueError):
                continue
            name = read_text(node/'name') or ''
            if 'steam' in name.casefold() or 'controller' in name.casefold():
                nodes[node] = name or 'Steam Controller'
        return nodes

    def steam_controller_attached(self, path, grouped, supplies=None):
        if grouped.get(path):
            return True
        if supplies is None:
            supplies = self.steam_power_supplies()
        return any(usb == path or (usb is not None and usb == path)
                   or (folder == path or path in folder.parents)
                   for _name, folder, usb in supplies)

    def usb_targets(self, inputs, known, *, discover=False):
        grouped = self.usb_gamepads(inputs)
        steam_interfaces = {}
        for link in (self.sysfs/'bus/hid/devices').glob('*'):
            node = self.resolved_device(link)
            if (node is None or (node/'driver').resolve().name != 'hid-steam'
                    or not (read_text(node/'modalias') or '').startswith('hid:b0003')):
                continue
            path = self.usb_parent(node)
            if path is not None:
                steam_interfaces.setdefault(path, set()).add(node.parent)
        receivers = set()
        for link in (self.sysfs/'bus/usb/devices').glob('*:*'):
            node = self.resolved_device(link)
            if node is None:
                continue
            driver = (node/'driver').resolve().name
            # The xpad wireless protocol is an interface descriptor, not a
            # vendor/product allowlist. Dongle drivers can exist without pads.
            if ('dongle' in driver or (driver == 'xpad' and read_text(node/'bInterfaceProtocol') == '81')):
                path = self.usb_parent(node)
                if path is not None:
                    receivers.add(path)
        receivers.update(path for path, interfaces in steam_interfaces.items() if len(interfaces) > 1)
        models = {tuple(summary['usbModel']) for key, summary in known.items()
                  if key.startswith('usb-') and summary.get('usbModel')}
        steam_supplies = self.steam_power_supplies()
        devices = {}
        for path in self.usb_nodes():
            product = read_text(path/'product')
            names = sorted(grouped.get(path, {}).values(), key=str.casefold)
            model = (read_text(path/'idVendor'), read_text(path/'idProduct'))
            steam_role = self.steam_role_for_usb(path)
            if steam_role == 'receiver':
                identity = self.usb_identity(path)
                key = device_key('usb', *identity) if identity is not None else device_key('usb', str(path))
                status, note, value = self.usb_status(path, identity)
                note += ' One wake setting applies to the receiver. Steam Controller connection and battery are reported separately.'
                receiver_target = Target(key, product or 'Steam Controller Wireless Receiver', RECEIVER,
                                         value, status, note, names=[], usb=identity, path=path,
                                         location=identity[1] if identity else path.name,
                                         automatic=CONTROLLER, hardware_key=key, steam_role='receiver')
                receiver_target.serial_key, receiver_target.fingerprint = self.usb_fingerprint(path)
                if key in devices:
                    receiver_target.value = None
                    receiver_target.usb = None
                    receiver_target.status = 'Unknown'
                    receiver_target.note = 'Linux reported multiple USB devices with the same wake identity.'
                devices[key] = receiver_target
                if model[1] == '1304':
                    continue  # Puck input interfaces persist even with the controller off.
                controller_nodes = self.steam_receiver_inputs(path, grouped, inputs)
                attached = bool(controller_nodes) or any(
                    usb == path or folder == path or path in folder.parents
                    for _name, folder, usb in steam_supplies)
                if attached:
                    controller_names = sorted(controller_nodes.values(), key=str.casefold)
                    slot = ''
                    for node in sorted(controller_nodes, key=str):
                        uniq = read_text(node/'uniq') or ''
                        if uniq:
                            slot = uniq
                            break
                    if not slot:
                        for supply_name, _folder, usb in steam_supplies:
                            if usb == path and '-' in supply_name:
                                slot = supply_name.rsplit('-', 1)[-1]
                                break
                    base_identity = identity if identity is not None else (str(path),)
                    controller_key = device_key('usb', 'steam-wireless-controller', *base_identity, slot)
                    controller_name = controller_names[0] if controller_names else 'Steam Controller'
                    controller_target = Target(
                        controller_key, controller_name, 'Wireless', None, 'Unsupported',
                        'The Steam Controller is connected through its wireless receiver. Wake is configured on the receiver row.',
                        present=True, connected=True, names=controller_names, usb=identity, path=path,
                        location=identity[1] if identity else path.name, automatic=CONTROLLER,
                        steam_role='controller')
                    devices[controller_key] = controller_target
                continue
            receiver = path in receivers or (
                bool(names) and re.search(r'\b(receiver|dongle|wireless adapter)\b', product or '', re.I))
            auto = CONTROLLER if names or path in steam_interfaces or receiver or steam_role == 'controller' else usb_class(path)
            if steam_role == 'controller':
                receiver = False
            device_class = read_text(path/'bDeviceClass')
            candidate = (bool(product) and device_class is not None and device_class not in ('09','e0') and
                         (auto == UNCLASSIFIED or any(read_text(node/'bInterfaceClass') == '03'
                                                     for node in path.glob('*:*'))))
            if not (auto == CONTROLLER or model in models or (discover and candidate)):
                continue
            identity = self.usb_identity(path)
            if identity is not None:
                key = device_key('usb', *identity)
            else:
                key = device_key('usb', str(path))
            if not (auto == CONTROLLER or key in known or (discover and candidate)):
                continue
            if key in known and known[key]['connection'] == RECEIVER:
                receiver = True
            name = (product if receiver or not names else names[0]) or ('Steam Controller' if steam_role == 'controller' else 'USB device')
            status, note, value = self.usb_status(path, identity)
            if receiver:
                note += ' One wake setting applies to the receiver and all of its controllers.'
            elif len(names) > 1:
                note += ' One wake setting applies to all inputs on this USB device.'
            target = Target(key, name, RECEIVER if receiver else 'USB', value, status, note,
                            names=names if receiver or len(names) > 1 else [], usb=identity, path=path,
                            location=identity[1] if identity else path.name, automatic=auto, hardware_key=key,
                            steam_role=steam_role)
            target.serial_key, target.fingerprint = self.usb_fingerprint(path)
            if key in devices:
                target.value = None
                target.usb = None
                target.status = 'Unknown'
                target.note = 'Linux reported multiple USB devices with the same wake identity.'
            devices[key] = target
        return devices

    def usb_wake_control(self, path):
        nodes = [path]
        if read_text(path/'bDeviceClass') != '09':
            for interface in sorted(path.glob(path.name+':*')):
                nodes.append(interface)
                nodes.extend(sorted(node for node in interface.glob('0003:*') if node.is_dir()))
        for node in nodes:
            raw = read_text(node/'power/wakeup')
            if raw in WAKE_VALUES:
                return node, WAKE_VALUES[raw]
        return None, None

    def usb_status(self, path, identity):
        try:
            node, value = self.usb_wake_control(path)
            if value is None:
                if not path.is_dir():
                    return 'Detecting', 'The USB device was disconnected during detection.', None
                if read_text(path/'bConfigurationValue') == '0':
                    return 'Detecting', 'Linux is still configuring the USB device.', None
                return 'Unsupported', 'Linux exposes no wake control on this USB device or its input interfaces.', None
            if identity is None:
                return 'Requires Configuration', 'A stable USB port and device identity could not be verified.', value
            status, note = self.upstream_status(path)
            source = 'the USB device' if node == path else 'a USB or HID interface'
            return status or configured_status(value), note or f'Linux wake policy was read from {source}.', value
        except PermissionError:
            return 'Requires Configuration', 'Permission is required to read the USB wake control.', None

    def current_usb_node(self, identity, *, portable=False):
        matches = [p for p in self.usb_nodes()
                   if read_text(p/'idVendor') == identity[2] and read_text(p/'idProduct') == identity[3]
                   and ((read_text(p/'serial') == identity[4]) if portable else
                        self.usb_identity(p, property_name=identity[0]) == tuple(identity))]
        if len(matches) > 1:
            raise ValueError('The USB device identity is ambiguous.')
        return matches[0] if matches else None

    def set_usb(self, path, identity, value):
        # Keep an open reference to the enumerated device so a replacement at
        # the same USB address cannot receive a write intended for this one.
        node, _ = self.usb_wake_control(path)
        if node is None:
            raise ValueError('The USB wake control disappeared before it could be configured.')
        fd = os.open(node, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            wake = Path(f'/proc/self/fd/{fd}/power/wakeup')
            inode = os.fstat(fd)
            if (self.usb_identity(path, property_name=identity[0]) != tuple(identity)
                    or not os.path.samestat(inode, node.stat())):
                raise ValueError('The USB device changed before the wake setting could be written.')
            wake.write_text('enabled\n' if value else 'disabled\n', encoding='ascii')
            if WAKE_VALUES.get(read_text(wake)) != value:
                raise ValueError('The kernel did not apply the requested USB wake setting.')
        finally:
            os.close(fd)

    def reload_rules(self):
        command('/usr/bin/udevadm', 'control', '--reload-rules')


def gamepad_buttons(node):
    words = (read_text(node/'capabilities/key') or '').split()
    if not words:
        return False
    width = struct.calcsize('L') * 8
    try:
        bits = sum(int(word, 16) << (width * i) for i, word in enumerate(reversed(words)))
    except ValueError:
        return False
    # Linux BTN_JOYSTICK through BTN_GAMEPAD, or BTN_DPAD_*.
    return bool((bits >> 0x120) & 0xFFFFFFFF or (bits >> 0x220) & 0xF)


def state_file(home):
    return home/'.config/bazzite-companion-manager'/'wake-bluetooth.json'


def load_json(path, fallback):
    if path.is_symlink():
        raise ValueError(f'Wake settings path is a symbolic link: {path}')
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return fallback


def save_text(path, text, mode):
    fd, temp = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


@contextmanager
def locked_directory(path, *, system=False):
    while True:
        path.mkdir(mode=0o755 if system else 0o700, parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
        except FileNotFoundError:
            continue
        try:
            actual = os.fstat(fd)
            if actual.st_uid != os.geteuid() or (system and actual.st_mode & 0o022):
                raise ValueError('Unsafe ownership or permissions on the wake settings directory.')
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                current = path.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if os.path.samestat(actual, current):
                yield
                return
        finally:
            os.close(fd)


def valid_identity(identity):
    return (isinstance(identity, (list, tuple)) and len(identity) == 5
            and all(isinstance(part, str) for part in identity)
            and identity[0] in ('ID_PATH', 'ID_PATH_WITH_USB_REVISION')
            and PORT.fullmatch(identity[1]) and USB_ID.fullmatch(identity[2])
            and USB_ID.fullmatch(identity[3]) and (not identity[4] or SERIAL.fullmatch(identity[4])))


def usb_records(host):
    if host.usb_state.is_symlink():
        raise ValueError('The system wake settings directory is a symbolic link.')
    records = {}
    for path in host.usb_state.glob('*.json'):
        kind = path.stem.partition('-')[0]
        if kind not in ('usb', 'adapter', 'hub'):
            continue
        record = load_json(path, None)
        if record is None:
            continue
        identity = record.get('identity', [])
        if (not valid_identity(identity) or path.stem != device_key(kind, *identity)
                or type(record.get('owner')) is not int
                or any(type(record.get(key)) is not bool for key in ('original', 'desired'))):
            raise ValueError(f'Invalid USB wake record: {path.name}')
        records[path.stem] = record
    return records


def bt_records(home):
    return load_json(state_file(home), {})


def known_targets(records, *, include_observed):
    if include_observed:
        with OBSERVED_LOCK:
            known = dict(OBSERVED)
    else:
        known = {}
    known.update({key: record['summary'] for key, record in records.items()})
    return known


def remember(targets):
    with OBSERVED_LOCK:
        for key, target in targets.items():
            OBSERVED[key] = target.remembered()
        while len(OBSERVED) > 128:
            del OBSERVED[next(iter(OBSERVED))]


def bluetooth_addresses(inputs):
    return {(read_text(node/'uniq') or '').lower() for node in inputs
            if read_text(node/'id/bustype') == '0005'}


def classification_inventory(settings):
    return {key: value['device'] for key, value in settings.get('classifications', {}).items()
            if isinstance(value, dict) and isinstance(value.get('device'), dict)}


def inventory(host, home, *, uid=None, rescan=False):
    result, _context = _detect(host, home, uid=uid, rescan=rescan)
    return result


def _usb_devices_with_slots(host, home, inputs, known):
    """Add each live Steam Controller slot of a wireless receiver as its own device."""
    usb_devices = host.usb_targets(inputs,known,discover=True)
    receiver_ids = Counter(item.serial_key or item.fingerprint or item.key
                           for item in usb_devices.values() if item.connection == RECEIVER)
    for receiver in list(usb_devices.values()):
        if receiver.steam_role != 'receiver' or read_text(receiver.path/'idProduct') != '1304':
            continue
        for slot, node in triton_slots(host, home, receiver.path).items():
            identity = receiver.serial_key or receiver.fingerprint or receiver.key
            if receiver_ids[identity] > 1:
                # Identical descriptors cannot identify a controller across ports.
                identity = usb_device_instance(receiver) or receiver.key
            key = device_key('usb', 'triton', identity, slot)
            controller = Target(key, 'Steam Controller', 'Wireless', None, 'Unsupported',
                                'Configure wake on the wireless receiver.', present=True,
                                connected=True, path=receiver.path, automatic=CONTROLLER,
                                steam_role='controller', runtime_node=node)
            usb_devices[key] = controller
    return usb_devices


def _receiver_links(devices, adapters, known):
    """Map wireless controllers to the receiver that carries them."""
    # Associate only interfaces on the same live USB parent. Retain the
    # association in the observation cache only for this plug-in instance.
    receivers = {}
    for target in devices.values():
        if target.connection == RECEIVER and target.present and target.path is not None:
            receivers[target.path] = target if target.path not in receivers else None
    remember(devices | adapters)
    links = {}
    with OBSERVED_LOCK:
        for target in devices.values():
            receiver = receivers.get(target.path)
            if receiver and target.connection == 'Wireless' and target.connected:
                links[target.key] = receiver.key
                if target.key in OBSERVED:
                    OBSERVED[target.key]['receiverInstance'] = usb_device_instance(receiver)
        instances = {usb_device_instance(r): r.key for r in receivers.values() if r}
        for key in known.keys() - devices.keys():
            instance = OBSERVED.get(key, {}).get('receiverInstance')
            if instance and instance in instances:
                links[key] = instances[instance]
    return links


def _restore_standby_receivers(host, monitor, devices, adapters, known):
    """Keep the rows of known receivers and add saved devices that are not present."""
    # A standby receiver may re-enumerate without gamepad interfaces. Retain its
    # row once known, using only the verified USB port, vendor and optional serial.
    # This display association never enters the resume evidence classifier.
    known.update({entry['key']:entry['device'] for entry in monitor.get('hubReceivers', {}).values()})
    known_receivers = {summary['usbReceiver']:key for key, summary in known.items()
                       if summary.get('usbReceiver') and summary.get('connection') != 'Wireless'
                       and classification(monitor,key,summary.get('automatic')) == CONTROLLER}
    standby = {}
    for key, target in devices.items():
        if target.connection == 'Wireless':
            continue
        previous_key = known_receivers.get(usb_receiver_key(target.usb))
        if (previous_key and previous_key not in devices and target.automatic == UNCLASSIFIED
                and key not in monitor.get('classifications', {}) and target.value is None):
            standby[key] = previous_key
    hubs = host.usb_hub_targets(target for key, target in devices.items()
                               if key in standby or classification(monitor,key,target.automatic) == CONTROLLER)
    hub_receivers, restored_rows = set(), set()
    for key, target in tuple(devices.items()):
        if target.connection == 'Wireless':
            continue
        if not (target.usb and isinstance(target.path, Path) and target.value is None
                and any(path in hubs for path in target.path.parents)):
            continue
        hub_receivers.add(usb_receiver_key(target.usb))
        if key in standby:
            previous_key = standby[key]
            summary = known[previous_key]
            devices.pop(key)
            target.key, target.name = previous_key, summary['name']
            target.connection, target.automatic = summary['connection'], summary['automatic']
            devices[previous_key] = target
            restored_rows.add(previous_key)
    for key, summary in known.items():
        if not key.startswith('hub-') and summary.get('usbReceiver') not in hub_receivers:
            targets = adapters if key.startswith('adapter-') else devices
            targets.setdefault(key, unavailable(key, summary))
    return hubs, restored_rows


def _audio_inventory(host, devices, classes, objects):
    """Find USB cards and Bluetooth devices for controllers that are present."""
    audio_cards = []
    audio_matches = {}
    audio_bt_devices = []
    audio_bt_matches = {}
    usb_audio_needed = any(
        classes.get(key) == CONTROLLER and target.present and
        target.connection != 'Bluetooth' and not str(key).startswith('bt-')
        for key, target in devices.items())
    bluetooth_audio_needed = any(
        classes.get(key) == CONTROLLER and target.present and
        (target.connection == 'Bluetooth' or str(key).startswith('bt-'))
        for key, target in devices.items())
    if usb_audio_needed:
        audio_cards = [card for card in (_normalize_audio_card(raw) for raw in _audio_cards()) if card]
        audio_matches = _correlate_controller_audio(host, devices, audio_cards)
    if bluetooth_audio_needed:
        try:
            audio_bt_devices = controller_bt_audio.discover_devices(sysfs=host.sysfs)
        except (OSError, ValueError):
            audio_bt_devices = []
        audio_bt_matches = _correlate_bluetooth_audio(devices, audio_bt_devices, objects)
    return audio_cards, audio_matches, audio_bt_devices, audio_bt_matches


def _adapter_rows(adapters, records, counters, scans, uid):
    adapter_rows = []
    radios = {}
    for target in sorted(adapters.values(), key=lambda item: (not item.present, item.location or '', item.key)):
        row = target.public(records.get(target.hardware_key or target.key), uid)
        row['canEnable'] = target.status == 'Disabled' and row['canToggle']
        if target.path in counters:
            row['diagnostic'] += ' Kernel event counter readable.'
        scan = scans.get(target.adapter)
        if scan:
            row['canRestore'] = False
            if scan.get('ticks') and scan['owner'] == uid and target.index is not None:
                row['interval'] = scan['ticks'] * 5 // 8
            elif not scan.get('ticks'):
                row['diagnostic'] += ' Suspend scan timing is unavailable on this adapter.'
        if target.adapter and target.index is not None:
            radios[target.adapter] = row
        adapter_rows.append(row)
    return adapter_rows, radios


def device_override(target, monitor, selected):
    saved_cls = monitor.get('classifications', {}).get(target.key, {})
    device_type_override = saved_cls.get('deviceType', '') if isinstance(saved_cls, dict) else ''
    if not device_type_override and target.key in monitor.get('classifications', {}):
        if selected == CONTROLLER:
            device_type_override = 'Wireless Receiver' if target.connection == RECEIVER or target.steam_role == 'receiver' else 'Controller'
        elif selected == UNCLASSIFIED:
            device_type_override = 'Other Device'
    return device_type_override


def _device_row(target, view):
    """Describe one controller or receiver for the Manager and Remote."""
    row = target.public(view.records.get(target.hardware_key or target.key), view.uid)
    if target.key in view.links:
        row['receiverId'] = view.links[target.key]
    if target.steam_role == 'receiver':
        row['steamReceiver'] = True
    selected = view.classes[target.key]
    device_type_override = device_override(target, view.monitor, selected)
    wake_eligible = selected == CONTROLLER or bool(device_type_override)
    if not wake_eligible:
        row.update(state='Disabled', enabled=False, canToggle=False)
        row['diagnostic'] = 'Classify this device in Devices to allow hardware wake.'
    path = target.path
    if target.connection == 'Bluetooth' and path is not None:
        adapter = view.objects.get(str(path), {}).get(DEVICE, {}).get('Adapter', '')
        path = view.host.adapter_transport(adapter)[0] if adapter else None
    if path in view.counters:
        row['diagnostic'] += ' Kernel event counter readable.'
    hub = next((view.hubs[parent] for parent in path.parents if parent in view.hubs),None) if (
        wake_eligible and target.connection != 'Wireless' and isinstance(path, Path)
        and target.key.startswith('usb-') and target.value is None) else None
    receiver = usb_receiver_key(target.usb) or view.known.get(target.key,{}).get('usbReceiver')
    allowed = game_mode_enabled(view.monitor,target.key,selected,receiver)
    hub_wake = None
    wake_allowed = allows_controller_wake(view.monitor,target.key,receiver)
    if hub and receiver and view.sleep['supported'] is True:
        shared = not view.host.dedicated_usb_hub(hub.path,path)
        control = hub.public(view.records.get(hub.key),view.uid)
        hub_wake = {'id':hub.key, 'name':hub.name, 'location':hub.location,
                    'hardwareId':device_key('usb',*target.usb), 'enabled':hub.value is True,
                    'shared':shared, 'canChange':control['canToggle'],
                    'requiresUpstream':hub.status == 'Requires Configuration'}
        row.update(enabled=bool(hub.value and wake_allowed),
                   canToggle=hub.value is True or control['canToggle'],
                   canRestore=control['canRestore'] and not shared, managed=control['managed'])
        if hub.value:
            root = hub.path.name.startswith('usb')
            row['state'] = ('Via USB root hub' if root else 'Via USB hub') if hub.status == 'Enabled' else hub.status
            row['diagnostic'] = ('The USB root hub can report wake events. Verify whether this receiver wakes the PC.'
                                 if root else 'Wake uses the shared USB hub.' if shared else
                                 'Wake uses the dedicated USB hub.')
            if not wake_allowed:
                row['state'] = 'Disabled for this controller'
                row['diagnostic'] += ' The hub may still wake the PC, but the Manager ignores this receiver.'
            elif hub.status != 'Enabled':
                row['diagnostic'] += ' ' + hub.note
        else:
            row['state'] = hub.status
            row['diagnostic'] = hub.note
    observed = view.observations.get(target.key)
    alias = view.monitor.get('aliases',{}).get(target.key)
    usb_model = (view.known[target.key]['usbModel'] if target.key in view.restored_rows else
                 list(target.usb[2:4]) if target.usb else view.known.get(target.key,{}).get('usbModel'))
    if not wake_allowed and selected == CONTROLLER:
        row.update(state='Disabled for this controller',enabled=False)
    if any(view.records.get(hardware,{}).get('owner') == view.uid for hardware in
           view.monitor.get('usbDevices',{}).get(target.key,{}).get('hardware',[])):
        row['canRestore'] = True
    row.update(name=alias or target.name, originalName=target.name, alias=alias or '',
               classification=selected, automaticClassification=target.automatic,
               manualClassification=target.key in view.monitor.get('classifications',{}),
               usbModel=usb_model,
               canClassify=not target.key.startswith('usb-') or bool(target.usb) or
                           target.key in view.monitor.get('classifications',{}),
               lastReconnection=view.monitor.get('reconnections', {}).get(target.key),
               wakeVerified=bool(observed), lastWake=observed, hubWake=hub_wake,
               canTest=bool(selected == CONTROLLER and view.sleep['supported'] and target.present and wake_allowed and
                            (target.status == 'Enabled' or (hub and hub.status == 'Enabled'))),
               gameModeEnabled=allowed, usbReceiver=receiver, hardwareId=target.hardware_key,
               hardwareEnabled=hub.value if hub else target.value,
               requiresWakeConfirmation=bool(target.key.startswith('usb-') and target.path is not None and
                   ((hub and hub.value is False and hub_wake and hub_wake['shared']) or
                    view.host.upstream_status(target.path)[0])),
               wakeDesired=view.monitor.get('wakeDesired',{}).get(target.key),
               canRetry=wake_eligible and target.connection != 'Wireless',
               instance=(bluetooth_instance(target,view.inputs) if target.connection == 'Bluetooth'
                         else usb_device_instance(target) if target.path else None),
               testStatus=view.test.get('status') if view.test.get('id') == target.key else None,
               testKind=view.test.get('kind') if view.test.get('id') == target.key else None)
    if view.audio:
        row['audio'] = _controller_audio_state(
            target.key, target, selected, view.audio_matches.get(target.key), view.monitor,
            view.known.get(target.key), view.objects, view.audio_bt_matches.get(target.key))
    if target.key in view.managed:
        row.update(usesAdapter=True,canRestore=True)
    row['deviceTypeOverride'] = device_type_override
    row['detectedCategory'] = categorize_device({**row, 'deviceTypeOverride': ''})
    row['category'] = categorize_device(row)
    row['deviceType'] = device_type_override or CATEGORY_TO_DEVICE_TYPE.get(row['category'], 'Other Device')
    if target.adapter and wake_eligible:
        adapter = view.radios.get(target.adapter,{})
        scan = view.scans.get(target.adapter,{})
        if adapter.get('canEnable') and target.paired and target.value is not None:
            row.update(canToggle=True,enabled=False,hardwareEnabled=False)
        row['adapterSetup'] = bool(adapter.get('canEnable') or scan or
                                   (adapter.get('enabled') and view.host.scan_available))
        if not scan and row['adapterSetup'] and row['enabled'] and row['canToggle'] and adapter.get('state') == 'Enabled':
            adapter.setdefault('setupControllers',[]).append(target.key)
        if scan and scan['owner'] != view.uid:
            row.update(canToggle=False,canRetry=False,adapterSetup=False)
            row['diagnostic'] += ' Another desktop account manages wake on this adapter.'
    return row


def _detect(host, home, *, uid=None, rescan=False, audio=True, sources_only=False):
    if uid is None:
        uid = os.getuid()
    records = bt_records(home) | usb_records(host)
    known = known_targets(records, include_observed=True)
    monitor = wake_monitor_settings(home)
    known.update(classification_inventory(monitor) | registered_usb_inventory(monitor))
    known.update(monitor.get('pairedDevices',{}))
    test = monitor.get('test') or {}
    if test.get('device'):
        known.setdefault(test['id'],test['device'])
    inputs = host.gamepad_inputs()
    diagnostics = []
    deps = native_dependencies()
    bluez_available = False
    try:
        objects = host.bluez()
        bluez_available = True
        deps['BlueZ'] = True
        devices, _ = host.bluetooth_targets(objects, bluetooth_addresses(inputs), known)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        devices = {}
        objects = {}
        diagnostics.append('Bluetooth: Requires Configuration. BlueZ could not be queried on the system bus. ' + str(exc))
    try:
        adapters = host.adapter_wake_targets(objects)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        adapters = {}
        diagnostics.append('Bluetooth adapters: Unknown. The kernel wake policy could not be read. ' + str(exc))
    try:
        usb_devices = _usb_devices_with_slots(host,home,inputs,known)
        with edit_wake_monitor(home) as monitor:
            if rescan:
                monitor.pop('removedDevices',None)
            resolved, claimed = resolve_usb_targets(usb_devices,monitor,records=records)
            known.update(registered_usb_inventory(monitor))
        for key in claimed - resolved.keys():
            known.pop(key,None)
        devices.update(resolved)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        diagnostics.append('USB: Unknown. Linux USB devices could not be read. ' + str(exc))
    removed = monitor.get('removedDevices',{})
    removed_pairs = []
    for key in tuple(devices):
        target = devices[key]
        if target.connection != 'Bluetooth' or key not in removed:
            continue
        if removed[key] == bluetooth_instance(target,inputs):
            devices.pop(key)
            known.pop(key,None)
        else:
            removed_pairs.append(key)
    paired = {key:target.remembered() for key,target in devices.items()
              if target.paired and target.connection == 'Bluetooth'}
    if removed_pairs or any(monitor.get('pairedDevices',{}).get(key) != info for key,info in paired.items()):
        with edit_wake_monitor(home) as monitor:
            for key in removed_pairs:
                monitor.get('removedDevices',{}).pop(key,None)
            monitor.setdefault('pairedDevices',{}).update(paired)
    links = _receiver_links(devices,adapters,known)
    hubs, restored_rows = _restore_standby_receivers(host,monitor,devices,adapters,known)
    if sources_only:
        rows = {}
        for key, target in devices.items():
            selected = classification(monitor, key, target.automatic)
            category = categorize_device(dict(classification=selected, connection=target.connection,
                steamReceiver=target.steam_role == 'receiver', deviceTypeOverride=device_override(target, monitor, selected)))
            rows[key] = dict(name=monitor.get('aliases', {}).get(key) or target.name,
                             deviceType=CATEGORY_TO_DEVICE_TYPE[category],
                             connected=target.present and target.connected is not False,
                             instance=usb_device_instance(target) if isinstance(target.path, Path) else None)
        failed = {prefix for prefix, label in [('bt-', 'Bluetooth:'), ('usb-', 'USB:')]
                  if any(message.startswith(label) for message in diagnostics)}
        return rows, failed
    counters = wake_event_counters(host)
    classes = {key: classification(monitor, key, target.automatic) for key, target in devices.items()}
    audio_cards, audio_matches, audio_bt_devices, audio_bt_matches = (
        _audio_inventory(host,devices,classes,objects) if audio else ([],{},[],{}))
    observations = monitor.get('observations', {})
    diagnostics.append(('Wake source evidence: ' + str(len(counters)) +
                        ' readable device event counters. ' if counters else 'Wake source evidence: no readable device event counters. ') +
                       'Kernel IRQ and Bluetooth Management evidence are checked during resume when available.')
    sleep = host.sleep()
    if not sleep['supported']:
        diagnostics.append('Suspend: Unsupported. The kernel reports no suspend state.' if sleep['supported'] is False
                           else 'Suspend: Unknown. Kernel suspend states could not be read.')
        for target in (devices | adapters).values():
            if target.present and target.status in ('Enabled', 'Disabled'):
                target.status = 'Unsupported' if sleep['supported'] is False else 'Unknown'
                target.note += ' Kernel suspend is unavailable or could not be confirmed.'
    missing = [key for key, available in deps.items() if not available and key != 'bluetoothctl']
    if missing:
        diagnostics.append('Requires Configuration. Host components not found: ' + ', '.join(missing) + '.')
    try:
        import host_dependencies
        deployment = host_dependencies.deployment_snapshot()
    except (ImportError, OSError, ValueError):
        deployment = None
    packages = missing_packages(bluez_available=bluez_available, sysfs=host.sysfs, deployment=deployment)
    scans = scan_records(host)
    managed = {key for scan in scans.values() if scan['owner'] == uid for key in scan['members']}
    adapter_rows, radios = _adapter_rows(adapters,records,counters,scans,uid)
    view = SimpleNamespace(host=host, uid=uid, inputs=inputs, objects=objects, records=records, known=known, monitor=monitor, classes=classes, links=links, counters=counters, hubs=hubs, restored_rows=restored_rows, observations=observations, sleep=sleep, test=test, audio=audio, audio_matches=audio_matches, audio_bt_matches=audio_bt_matches, managed=managed, radios=radios, scans=scans)
    device_rows = [_device_row(target,view) for target in sorted(
        devices.values(), key=lambda item: (not item.present, item.name.casefold(), item.key))]
    # Resume evidence identifies the USB parent. Keep existing parent exclusions
    # effective on the linked controller without changing its hardware wake policy.
    by_id = {row['id']:row for row in device_rows}
    for child, parent in links.items():
        if child in by_id and by_id.get(parent,{}).get('steamReceiver'):
            by_id[child]['gameModeEnabled'] &= by_id[parent]['gameModeEnabled']
    result = {
        'devices': device_rows,
        'adapters': adapter_rows, 'sleep': sleep, 'diagnostics': diagnostics, 'dependencies': deps, 'packages': packages,
    }
    context = {
        'devices': devices, 'classes': classes, 'monitor': monitor,
        'objects': objects, 'inputs': inputs,
        'audio_cards': audio_cards, 'audio_matches': audio_matches,
        'audio_bt_devices': audio_bt_devices, 'audio_bt_matches': audio_bt_matches,
    }
    return result, context


def write_bt_records(home, records):
    path = state_file(home)
    if records:
        save_text(path, json.dumps(records, indent=2) + '\n', 0o600)
    else:
        path.unlink(missing_ok=True)


def change_bluetooth(host, home, key, action, *, elevated=False):
    with locked_directory(state_file(home).parent):
        records = bt_records(home)
        record = records.get(key)
        if action == 'restore' and record is None:
            return 'Previous Bluetooth wake setting is already restored.'
        known = known_targets(records, include_observed=True)
        settings = wake_monitor_settings(home)
        known.update(classification_inventory(settings))
        devices, adapters = host.bluetooth_targets(
            host.bluez(), bluetooth_addresses(host.gamepad_inputs()), known)
        target = devices.get(key)
        if target is None or not target.paired:
            if action == 'restore' and record['adapter'] in adapters:
                # The adapter is present and BlueZ no longer has the pairing.
                records.pop(key)
                write_bt_records(home, records)
                return 'BlueZ no longer has this pairing. Removed the saved wake preference.'
            raise ValueError('The Bluetooth controller or its adapter is unavailable. Reconnect it and try again.')
        saved_type = (settings.get('classifications', {}).get(key, {}) or {}).get('deviceType', '')
        wake_eligible = classification(settings,key,target.automatic) == CONTROLLER or bool(saved_type)
        if action != 'restore' and not wake_eligible:
            raise ValueError('Classify this device as a controller or supported peripheral before changing its wake policy.')
        if target.value is None:
            raise ValueError('BlueZ WakeAllowed is unavailable for this controller.')
        if action == 'enable' and (target.status not in ('Enabled', 'Disabled') or host.sleep()['supported'] is not True):
            raise ValueError(target.note or 'Kernel suspend support could not be confirmed.')
        current = host.bluez_value(target.path)
        original = record['original'] if record else current
        desired = original if action == 'restore' else action == 'enable'
        if current == original == desired and not record:
            return f'Bluetooth wake permission is already {configured_status(desired).lower()}.'
        records[key] = {'original': original, 'desired': desired, 'summary': target.summary(),
                        'adapter': target.adapter}
        write_bt_records(home, records)
        try:
            if current != desired:
                host.set_bluetooth(target.path, desired, elevated=elevated)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            # Keep the new journal if verification itself fails: BlueZ may
            # have applied the write before the connection was interrupted.
            try:
                unchanged = host.bluez_value(target.path) == current
            except (OSError, ValueError, subprocess.TimeoutExpired):
                raise exc
            if unchanged:
                if record:
                    records[key] = record
                else:
                    records.pop(key)
                write_bt_records(home, records)
            raise
        if original == desired:
            records.pop(key)
            write_bt_records(home, records)
        return ('Previous Bluetooth wake setting restored.' if action == 'restore'
                else f'Bluetooth WakeAllowed is {configured_status(desired).lower()}.')


def rule_text(identity, portable=False):
    prop, port, vendor, product, serial = identity
    serial_match = f'ATTR{{serial}}=="{serial}"' if serial else 'TEST!="serial"'
    return (
        '# Managed by Bazzite Companion Manager for Wake-on-Controller.\n'
        'ACTION=="add|bind", SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", '
        + ('' if portable else f'IMPORT{{builtin}}="path_id", ENV{{{prop}}}=="{port}", ')
        + f'ATTR{{idVendor}}=="{vendor}", ATTR{{idProduct}}=="{product}", '
        f'{serial_match}, TEST=="power/wakeup", ATTR{{power/wakeup}}="enabled"\n'
    )


def change_rule(host, path, text, previous):
    if text == previous:
        return
    if text is None:
        path.unlink(missing_ok=True)
    else:
        save_text(path, text, 0o644)
    host.reload_rules()


def hub_requires_admin(hub, action):
    return (action == 'restore' or action == 'enable' and (not hub['enabled'] or hub.get('requiresUpstream'))
                       or action == 'disable' and hub['enabled'] and hub['canChange'] and not hub['shared'])


def remote_requires_admin(row, action, settings, records):
    enable = action == 'enable'
    key = row['id']
    if key.startswith('bt-'):
        return bool(row.get('usesAdapter') or (enable and row.get('adapterSetup')))
    if not enable:
        hardware = set(settings.get('usbDevices', {}).get(key, {}).get('hardware', []))
        hardware.update((key, row.get('hardwareId')))
        if any(record.get('owner') == os.getuid() and record.get('uses_rule')
               for item, record in records.items() if item in hardware):
            return True
    if row.get('hubWake'):
        return hub_requires_admin(row['hubWake'], action)
    return row.get('hardwareEnabled') is not enable or (enable and row.get('requiresWakeConfirmation'))


def change_controller_hub_wake(home, row, action, *, confirmed=False, interactive=False):
    """Use the controller permission on shared hubs and hardware control when safe."""
    hub = row['hubWake']
    if action == 'restore' and not row['canRestore']:
        raise ValueError('No saved dedicated USB hub wake setting to restore.')
    if action != 'restore' and not row['canToggle'] and not (action == 'enable' and hub.get('requiresUpstream')):
        raise ValueError('This controller wake setting is unavailable.')
    hardware_change = hub_requires_admin(hub, action)
    if hardware_change:
        if action == 'enable' and hub['shared'] and not confirmed:
            raise ValueError('Confirm enabling wake on the shared USB hub.')
        if not interactive:
            raise PermissionNeeded('Changing USB hub wake requires administrator authorization.')
        cmd = privileged_usb_command(hub['id'],action,controller=hub['hardwareId'],confirmed=confirmed)
        if subprocess.run(cmd).returncode:
            raise ValueError('The USB hub wake setting could not be changed.')
    set_receiver_wake_permission(home,row,action != 'disable')
    if action == 'restore':
        return 'Previous USB hub wake setting restored.'
    if action == 'disable' and hub['enabled'] and not hardware_change:
        return 'Wake is disabled for this controller in Bazzite Companion. Hardware wake remains enabled on the USB hub.'
    return f'Wake for this controller is {configured_status(action == "enable").lower()}.'


# The kernel stores the LE suspend scan interval and window in 0.625 ms units.
# Only the interval (0x000f) is writable here. The window belongs to the host.
SCAN_DEFAULT_MS = 160
SCAN_UNIT = 'bcm-controller-wake-scan.service'
SCAN_DIR = Path('/etc/systemd/system')
SCAN_SERVICE = f"""# Bazzite Companion Manager
[Unit]
Description=Prepare Bluetooth controller wake
Before=sleep.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -ISB {USB_STATE}/wake-scan.py --prepare-sleep
TimeoutStartSec=5
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW
ProtectSystem=strict
ProtectHome=yes
"""


def scan_ticks(ms):
    if type(ms) is not int or not 5 <= ms <= 10240 or ms % 5:
        raise ValueError('Enter a scan interval from 5 to 10240 ms in steps of 5.')
    return ms * 8 // 5


def scan_radio(index):
    info = command('/usr/bin/btmgmt','-i',index,'info')
    address = re.search(r'^\s*addr ([0-9a-fA-F:]{17})\s',info,re.M)
    settings = re.search(r'current settings: (.*)',info)
    if address and settings and 'le' in settings[1].split() and ADDRESS.fullmatch(address[1]):
        return device_key('bt', address[1].lower())


def scan_values(index):
    text = command('/usr/bin/btmgmt','-i',index,'read-sysconfig')
    fields = {int(k,16): int.from_bytes(bytes.fromhex(v),'little') for k,v in re.findall(
        r'Type: 0x([\da-fA-F]+)\s+Length: 0?2\s+Value: ([\da-fA-F]{4})\b',text)}
    interval, window = fields.get(15,0), fields.get(16,0)
    if 4 <= window <= interval <= 0x4000:
        return interval, window
    raise ValueError('Suspend scanning is unavailable on this Bluetooth adapter.')


def set_scan(index, radio, ticks, before):
    if not before[1] <= ticks <= 0x4000:
        raise ValueError('Choose an interval at least as long as the adapter scan window.')
    if ticks == before[0]:
        return
    if scan_radio(index) != radio or scan_values(index) != before:
        raise ValueError('Bluetooth settings changed. Refresh devices and try again.')
    try:
        command('/usr/bin/btmgmt','-i',index,'set-sysconfig','-v','000f:2:'+ticks.to_bytes(2,'little').hex())
    except (OSError,ValueError,subprocess.TimeoutExpired):
        raise ValueError('Could not set the Bluetooth suspend scan interval.') from None
    if scan_radio(index) != radio or scan_values(index) != (ticks,before[1]):
        raise ValueError('The adapter did not confirm the requested scan interval.')


def scan_records(host):
    records = {}
    for path in host.usb_state.glob('scan-bt-*.json'):
        radio = path.stem[5:]
        row = load_json(path,None)
        if row is None:
            continue
        if (not KEY.fullmatch(radio) or not isinstance(row,dict) or type(row.get('owner')) is not int
                or not isinstance(row.get('members'),list) or not row['members']
                or not all(isinstance(k,str) and k.startswith('bt-') and KEY.fullmatch(k) for k in row['members'])
                or any(type(row.get(field)) is not int or not 4 <= row[field] <= 0x4000
                       for field in ('ticks','original') if 'ticks' in row)):
            raise ValueError('Invalid Bluetooth wake record. Check the saved adapter settings.')
        records[radio] = row
    return records


def prepare_sleep(host):
    # The kernel can reset an adapter on reboot or hotplug. Never rely on an old hci number.
    with locked_directory(host.usb_state,system=True):
        records = scan_records(host)
        for path in (host.sysfs/'class/bluetooth').glob('hci*'):
            index = path.name[3:]
            if not index.isdecimal():
                continue
            try:
                radio = scan_radio(index)
                record = records.get(radio)
                if record and record.get('ticks'):
                    before = scan_values(index)
                    if before[0] == record['original']:
                        set_scan(index,radio,record['ticks'],before)
            except (OSError,ValueError,subprocess.TimeoutExpired):
                print('Could not verify Bluetooth suspend scanning on '+path.name,file=sys.stderr)


def sync_scan_hook(host):
    # Run a root-owned snapshot only at suspend. Never execute a user's installed Manager as root.
    unit = SCAN_DIR/SCAN_UNIT
    link = SCAN_DIR/'sleep.target.wants'/SCAN_UNIT
    script = host.usb_state/'wake-scan.py'
    helper = host.usb_state/'controller_bt_audio.py'
    present = load_rule(unit)
    if present not in (None,SCAN_SERVICE) or (os.path.lexists(link) and (
            not link.is_symlink() or link.readlink() != unit)):
        raise ValueError('The Bluetooth wake service is managed outside Bazzite Companion.')
    marker = '# BCM Bluetooth suspend helper\n'
    saved = load_rule(script)
    if saved is not None and not saved.startswith(marker):
        raise ValueError('The Bluetooth wake helper is managed outside Bazzite Companion.')
    if helper.is_symlink() or (helper.exists() and not helper.is_file()):
        raise ValueError('The Bluetooth wake helper is managed outside Bazzite Companion.')
    if any(row.get('ticks') for row in scan_records(host).values()):
        content = marker + Path(__file__).read_text(encoding='utf-8')
        if saved != content:
            save_text(script,content,0o644)
        source = Path(controller_bt_audio.__file__).resolve()
        helper_content = source.read_text(encoding='utf-8')
        if load_rule(helper) != helper_content:
            save_text(helper,helper_content,0o644)
        if present and link.is_symlink():
            return
        if not present:
            save_text(unit,SCAN_SERVICE,0o644)
        link.parent.mkdir(exist_ok=True)
        if not link.is_symlink():
            link.symlink_to(unit)
    else:
        script.unlink(missing_ok=True)
        helper.unlink(missing_ok=True)
        if not present and not link.is_symlink():
            return
        link.unlink(missing_ok=True)
        unit.unlink(missing_ok=True)
    command('/usr/bin/systemctl','daemon-reload')


def change_radio(host,uid,key,action,*,authorized=()):
    with locked_directory(host.usb_state,system=True):
        records = scan_records(host)
        objects = host.bluez()
        adapters = host.adapter_wake_targets(objects)
        if key.startswith('adapter-'):
            adapter = adapters.get(key)
            radio = adapter.adapter if adapter else None
        elif action == 'release':
            radio = next((r for r,item in records.items() if key in item['members']),None)
            if not radio:
                return
        else:
            device = host.bluetooth_targets(objects,set(),{})[0].get(key)
            radio = device.adapter if device and device.paired else None
        adapter = next((a for a in adapters.values() if radio and a.adapter == radio),None)
        old = records.get(radio)
        if old and old['owner'] != uid:
            raise ValueError('Another desktop account manages wake on this adapter.')
        path = host.usb_state/f'scan-{radio}.json'
        row = dict(old or {},owner=uid)
        members = set(row.get('members',[]))
        if action == 'release':
            members.discard(key)
            if members:
                row['members'] = sorted(members)
                save_text(path,json.dumps(row),0o644)
                return
        elif (not adapter or adapter.index is None or adapter.status not in ('Enabled','Disabled')
              or not host.sleep()['supported']):
            raise ValueError('Reconnect the Bluetooth adapter and check its wake support.')
        elif action in ('acquire','setup'):
            if action == 'setup':
                # Adopt existing permissions without writing any paired device's policy.
                paired = host.bluetooth_targets(objects,set(),{})[0]
                members.update(k for k in authorized if k in paired and paired[k].adapter == radio
                               and paired[k].paired and paired[k].value)
                if old or not members or not adapter.value:
                    raise ValueError('Bluetooth wake settings changed. Refresh devices and try again.')
            else:
                members.add(key)
            row['adapter'] = adapter.key
        elif not members or not old.get('ticks'):
            raise ValueError('Enable wake for a Bluetooth controller first.')
        index = adapter.index if adapter else None
        before = host.suspend_scan(index,radio) if index is not None else None
        if before is None and action == 'setup':
            raise ValueError('Suspend scanning is unavailable on this Bluetooth adapter.')
        if before is None and old and old.get('ticks') and adapter and index is not None:
            raise ValueError('Cannot read the adapter scan interval. Check Bluetooth and retry.')
        if before:
            current,window = before
            if old and old.get('ticks') and current not in (old['original'],old['ticks']):
                if members:
                    raise ValueError('Another application changed the scan interval. Restore wake settings first.')
                before = None  # External change. Leave it intact.
            else:
                row.setdefault('original',current)
                minimum = ((window+7)//8)*5
                default = scan_ticks(max(SCAN_DEFAULT_MS,minimum))
                if not members:
                    row['ticks'] = row['original']
                elif action in ('acquire','setup'):
                    row.setdefault('ticks',default)
                else:
                    row['ticks'] = default if action == 'default' else scan_ticks(int(action))
                if row['ticks'] < window:
                    raise ValueError(f'Choose a scan interval of at least {minimum} ms.')
        row['members'] = sorted(members)
        enable = action == 'acquire' and adapter.value is False
        automatic = enable and adapter.key not in usb_records(host)
        if automatic:
            row['automatic'] = adapter.key
        if members and row != old:
            save_text(path,json.dumps(row),0o644)
        try:
            if enable:
                change_usb_locked(host,uid,adapter.key,'enable')
            if before:
                try:
                    set_scan(index,radio,row['ticks'],before)
                except ValueError:
                    # Some kernels expose the timing fields but reject a write.
                    # Retain ordinary wake only if the untouched state is verifiable.
                    if action != 'acquire' or old or host.suspend_scan(index,radio) != before:
                        raise
                    row.pop('ticks')
                    row.pop('original')
                    save_text(path,json.dumps(row),0o644)
                    before = None
            if not members:
                path.unlink()
            if row.get('ticks'):
                sync_scan_hook(host)
            if not members and row.get('automatic'):
                change_usb_locked(host,uid,row['automatic'],'restore')
        except (OSError,ValueError,subprocess.TimeoutExpired):
            if before and host.suspend_scan(index,radio) == (row['ticks'],before[1]):
                set_scan(index,radio,before[0],(row['ticks'],before[1]))
            if automatic:
                change_usb_locked(host,uid,row['automatic'],'restore')
            if old:
                save_text(path,json.dumps(old),0o644)
            else:
                path.unlink(missing_ok=True)
            if row.get('ticks'):
                sync_scan_hook(host)
            raise


def privileged_radio_command(key,action):
    return ['/usr/bin/sudo','--','/usr/bin/python3','-I','-B',str(Path(__file__).resolve()),
            '--radio',key,action]


def dormant_bluetooth_controllers(host, home, key, settings):
    """Find implicit BlueZ grants hidden by a disabled adapter, before enabling it."""
    objects = host.bluez()
    records = bt_records(home)
    devices, _ = host.bluetooth_targets(objects, bluetooth_addresses(host.gamepad_inputs()),
                                         known_targets(records, include_observed=True))
    target = devices.get(key)
    if not target or not any(a.adapter == target.adapter and a.value is False
                             for a in host.adapter_wake_targets(objects).values()):
        return []
    return [peer for peer, device in devices.items()
            if peer != key and device.adapter == target.adapter and device.paired and device.value is True
            and classification(settings,peer,device.automatic) == CONTROLLER
            and peer not in records and settings.get('wakeDesired',{}).get(peer) is not True]


def change_device(home, key, action, *, host=None, confirmed=False, interactive=False, apply_usb=None, remote=False):
    host = host or Host()
    row = next((item for item in inventory(host,home)['devices'] if item['id'] == key),None)
    if row is None:
        raise ValueError('This controller is unavailable. Refresh devices and choose it again.')
    if action == 'remove' and not confirmed:
        raise ValueError('Confirm removing the saved wake settings for this device.')
    settings = wake_monitor_settings(home)
    if remote:
        if action not in ('enable', 'disable') or not row.get('canToggle') or not row.get('present'):
            raise ValueError('Wake is unavailable for this device. Refresh Devices & Wake.')
        if remote_requires_admin(row, action, settings, usb_records(host)):
            raise PermissionNeeded('Change this hardware setting in Manager.')
    previous_hardware = set(settings.get('usbDevices',{}).get(key,{}).get('hardware',[]))
    previous_hardware.update((key,row.get('hardwareId')))
    if apply_usb is None:
        def apply_usb(hardware, operation):
            if not interactive:
                raise PermissionNeeded('Changing USB wake requires administrator authorization.')
            if subprocess.run(privileged_usb_command(hardware,operation,confirmed=confirmed)).returncode:
                raise ValueError('The USB wake setting could not be changed.')

    if not interactive and (row.get('usesAdapter') or
                            (row.get('adapterSetup') and action in ('enable','retry'))):
        raise PermissionNeeded('Bluetooth adapter wake requires administrator authorization.')

    def radio(operation):
        if subprocess.run(privileged_radio_command(key,operation)).returncode:
            raise ValueError('The Bluetooth adapter setting could not be changed. Check the adapter and retry.')

    if action in ('restore','remove'):
        if key.startswith('bt-'):
            if key in bt_records(home):
                change_bluetooth(host,home,key,'restore',elevated=interactive)
            if row.get('usesAdapter'):
                radio('release')
        else:
            records = usb_records(host)
            for entry in sorted(previous_hardware.intersection(records)):
                if records[entry]['owner'] == os.getuid():
                    apply_usb(entry,'restore')
            hub = row.get('hubWake')
            if hub and row['canRestore'] and not hub['shared']:
                change_controller_hub_wake(home,row,'restore',confirmed=confirmed,interactive=interactive)
        with edit_wake_monitor(home) as state:
            state.get('wakeDesired',{}).pop(key,None)
            receiver = row.get('usbReceiver')
            state['wakeDisabledReceivers'] = [item for item in state.get('wakeDisabledReceivers',[]) if item != receiver]
            if action == 'remove':
                for setting in ('classifications','aliases','observations','reconnections',
                                'usbDevices','pairedDevices','audioOutput','audioOutputTarget',
                                'audioInput','audioInputSource','audioMuteSync'):
                    state.get(setting,{}).pop(key,None)
                state.get('hubReceivers',{}).pop(receiver,None)
                state['excluded'] = [item for item in state.get('excluded',[]) if item != key]
                state['excludedReceivers'] = [item for item in state.get('excludedReceivers',[]) if item != receiver]
                if (state.get('test') or {}).get('id') == key:
                    state.pop('test')
                if row.get('instance'):
                    state.setdefault('removedDevices',{})[key] = row['instance']
        if action == 'remove':
            with OBSERVED_LOCK:
                OBSERVED.pop(key,None)
            return 'Device removed from Wake on Controller. Shared wake controls were kept.'
        return 'Previous wake policy restored for this device.'

    if row['classification'] != CONTROLLER and not row.get('deviceTypeOverride'):
        raise ValueError('Classify this device as a controller before changing its wake policy.')
    desired = action != 'disable'
    if desired and row['requiresWakeConfirmation'] and not confirmed:
        raise ValueError('Confirm enabling the shared USB wake path.')
    if key.startswith('bt-') and row['present']:
        if row.get('canRetry') is False:
            raise ValueError(row['diagnostic'])
        acquire = desired and row.get('adapterSetup')
        isolated = []
        acquired = False
        try:
            if acquire:
                for peer in dormant_bluetooth_controllers(host, home, key, settings):
                    change_bluetooth(host,home,peer,'disable',elevated=interactive)
                    isolated.append(peer)
                radio('acquire')
                acquired = True
            result = change_bluetooth(host,home,key,'enable' if desired else 'disable',elevated=interactive)
        except (OSError,ValueError,subprocess.TimeoutExpired):
            if acquired and not row.get('usesAdapter'):
                radio('release')
            for peer in reversed(isolated):
                change_bluetooth(host,home,peer,'restore',elevated=interactive)
            raise
        if not desired and row.get('usesAdapter'):
            radio('release')
        with edit_wake_monitor(home) as state:
            state.setdefault('wakeDesired',{})[key] = desired
        return result
    with edit_wake_monitor(home) as state:
        state.setdefault('wakeDesired',{})[key] = desired
    direction = 'enable' if desired else 'disable'
    if not row['present']:
        raise ValueError('The controller is disconnected. Its desired wake setting is saved.')
    active_hardware = row.get('hardwareId')
    owned_rules = {hardware for hardware,record in usb_records(host).items()
                   if hardware in previous_hardware and record['owner'] == os.getuid() and record.get('uses_rule')}
    if not desired:
        for old in sorted(owned_rules - {active_hardware}):
            apply_usb(old,'restore')
    if row.get('hubWake'):
        return change_controller_hub_wake(home,row,direction,confirmed=confirmed,interactive=interactive)
    if active_hardware and row['hardwareEnabled'] is not None:
        if (row['hardwareEnabled'] != desired or (desired and row['requiresWakeConfirmation']) or
                (not desired and active_hardware in owned_rules)):
            apply_usb(active_hardware,direction)
        return f'USB wake is {configured_status(desired).lower()} on the current connection.'
    if desired:
        raise ValueError(row['diagnostic']+' The desired wake setting is saved.')
    return 'Wake is disabled for this controller in Bazzite Companion.'


def reconcile_usb_wake(host, home, log, attempted, *, apply_usb=None):
    settings = wake_monitor_settings(home)
    if not any(settings.get('wakeDesired',{}).values()):
        return
    rows = inventory(host,home)['devices']
    if apply_usb is None:
        def apply_usb(key):
            privilege, *argv = privileged_usb_command(key,'enable')
            return subprocess.run([privilege,'-n',*argv],capture_output=True,timeout=8).returncode == 0
    present = {row['instance'] for row in rows if row.get('instance')}
    attempted.intersection_update(present)
    for row in rows:
        instance = row.get('instance')
        hardware = row.get('hardwareId')
        if (not hardware or not instance or instance in attempted or not row['canRetry'] or
                row['wakeDesired'] is not True or row['hardwareEnabled'] is True):
            continue
        attempted.add(instance)
        if row.get('hubWake') or row['requiresWakeConfirmation'] or row['hardwareEnabled'] is None:
            log.info('Controller wake: Saved USB wake preference retained. %s Use Retry Wake Setup to verify this path.',
                     row['diagnostic'])
        elif wake_monitor_settings(home).get('wakeDesired',{}).get(row['id']) is True and apply_usb(hardware):
            log.info('Controller wake: Verified the saved device wake setting on its current USB connection.')
        else:
            log.info('Controller wake: USB wake could not be reapplied automatically. Use Retry Wake Setup.')


def change_usb(host, uid, key, action, *, controller=None, confirmed=False):
    if action == 'disable' and (key.startswith('adapter-') or key.startswith('hub-') and not controller):
        raise ValueError('A shared USB wake setting cannot be disabled for an individual device.')
    if action == 'restore' and not host.usb_state.exists():
        return 'Previous USB wake setting is already restored.'
    with locked_directory(host.usb_state, system=True):
        try:
            if action == 'restore' and key.startswith('adapter-') and any(
                    row.get('adapter') == key for row in scan_records(host).values()):
                raise ValueError('Disable wake for the controllers using this adapter first.')
            return change_usb_locked(host, uid, key, action,controller=controller,confirmed=confirmed)
        finally:
            # Empty after a completed restore. Other callers recheck the inode.
            if not any(host.usb_state.iterdir()):
                host.usb_state.rmdir()


def change_usb_locked(host, uid, key, action, *, controller=None, confirmed=False):
    records = usb_records(host)
    record = records.get(key)
    if record and record['owner'] != uid:
        raise ValueError('This USB wake setting is managed by another desktop account.')
    if action == 'restore' and not record:
        return 'Previous USB wake setting is already restored.'
    kind = key.split('-',1)[0]
    label = {'adapter':'Bluetooth adapter', 'hub':'USB hub', 'usb':'USB'}[kind]
    if kind != 'usb' and (action == 'enable' or controller):
        if controller and kind != 'hub':
            raise ValueError('Choose a USB hub associated with this controller.')
        if kind == 'adapter':
            target = host.adapter_wake_targets(host.bluez()).get(key)
        else:
            devices = host.usb_targets(host.gamepad_inputs(),{},discover=True)
            receiver = devices.get(controller)
            candidates = ([receiver] if receiver else []) if controller else devices.values()
            target = next((hub for hub in host.usb_hub_targets(candidates).values() if hub.key == key),None)
            if receiver and target and not host.dedicated_usb_hub(target.path,receiver.path):
                if action != 'enable' or not confirmed:
                    raise ValueError('The USB hub is shared. Only its per-controller wake permission can be disabled.')
        if target is None or target.usb is None or target.value is None:
            raise ValueError(f'Refresh devices and select a {label} with a verified USB wake control.')
        if action == 'enable' and target.status not in ('Enabled', 'Disabled') and not (controller and confirmed):
            raise ValueError(target.note)
    path = None
    portable = False
    if record:
        identity = tuple(record['identity'])
        portable = record.get('portable') is True
        path = host.current_usb_node(identity,portable=True) if portable else host.current_usb_node(identity)
        node,current = host.usb_wake_control(path) if path else (None,None)
        if node is not None and bool(node != path) != record.get('interface',False):
            raise ValueError('The saved USB wake control changed. Reconnect its original interface and retry.')
        summary = record['summary']
    else:
        # Rediscover under the transaction lock. The caller supplies only an
        # opaque ID, never a sysfs path, serial or udev rule.
        if kind == 'usb':
            target = host.usb_targets(host.gamepad_inputs(),{},discover=True).get(key)
        if target is None or target.usb is None or target.value is None:
            raise ValueError('Reconnect the USB controller or receiver and refresh its wake identity.')
        identity, path, current, summary = target.usb, target.path, target.value, target.remembered()
        node, _ = host.usb_wake_control(path)
        if kind == 'usb' and node == path and reliable_usb_serial(identity[4]):
            prior = [candidate for candidate,item in records.items() if candidate.startswith('usb-') and
                     item.get('portable') and tuple(item['identity'][2:]) == tuple(identity[2:])]
            if len(prior) > 1:
                raise ValueError('Multiple saved wake controls share this hardware serial.')
            if prior:
                return change_usb_locked(host,uid,prior[0],action)
            portable = host.current_usb_node(identity,portable=True) == path
    if controller and path != target.path:
        raise ValueError('The USB hub changed before its wake setting could be applied.')
    if action != 'restore' and any(device_key(other,*identity) in records for other in ('usb','adapter','hub') if other != kind):
        raise ValueError('The Manager already controls wake for this physical USB device.')
    if action != 'restore' and current is None:
        raise ValueError('Reconnect the USB controller or receiver and refresh its wake state.')
    old_upstream = record.get('upstream',[]) if record else []
    upstream = list(old_upstream) if action == 'enable' else []
    enable_host = None
    referenced = [item for other,entry in records.items() if other != key for item in entry.get('upstream',[])]
    if action == 'enable':
        status, note = host.upstream_status(path)
        parent = host.usb_host(path)
        parent_identity = host.host_identity(parent)
        if host.sleep()['supported'] is not True:
            raise ValueError(note or 'Kernel suspend support could not be confirmed.')
        if status is not None:
            if not (confirmed and parent_identity and (kind == 'usb' or controller)):
                raise ValueError(note)
            enable_host = parent_identity
        if parent_identity and (enable_host or parent_identity in referenced) and parent_identity not in upstream:
            upstream.append(parent_identity)
    original = record['original'] if record else current
    desired = original if action == 'restore' else action == 'enable'
    if not record and current == desired and not upstream:
        return f'{label} wake is already {configured_status(desired).lower()}.'
    rule_dir = host.rules.stat(follow_symlinks=False)
    if (not stat.S_ISDIR(rule_dir.st_mode) or rule_dir.st_uid != os.geteuid()
            or rule_dir.st_mode & 0o022):
        raise ValueError('Unsafe ownership or permissions on the udev rule directory.')
    rule = host.rules/(RULE_PREFIX + key + '.rules')
    state = host.usb_state/(key + '.json')
    existing_rule = load_rule(rule)
    canonical = rule_text(identity,portable)
    if existing_rule is not None and (not record or existing_rule != canonical):
        raise ValueError('The udev rule at this path was created or modified outside the Manager.')
    desired_rule = canonical if desired and not original and action != 'restore' and node == path else None
    uses_rule = bool(desired_rule or existing_rule or (record and record.get('uses_rule')))
    interface = bool(node is not None and node != path) if not record else record.get('interface',False)
    save_text(state, json.dumps({'owner': uid, 'identity': identity, 'original': original,
                                 'desired': desired, 'summary': summary, 'uses_rule': uses_rule,
                                 'portable':portable,'interface':interface,
                                 'upstream':upstream if action == 'enable' else old_upstream}) + '\n', 0o644)
    live_identity = host.usb_identity(path,property_name=identity[0]) if path and portable else identity
    released = []
    try:
        if enable_host:
            host.set_host_wake(enable_host,True)
        change_rule(host, rule, desired_rule, existing_rule)
        if uses_rule and desired_rule is None and existing_rule is None:
            # Complete a removal interrupted before udev reloaded its rules.
            host.reload_rules()
        if path is not None and current is not None and current != desired:
            if live_identity is None:
                raise ValueError('The controller moved again before its wake control could be verified.')
            host.set_usb(path, live_identity, desired)
        for parent_identity in old_upstream:
            if parent_identity not in upstream and parent_identity not in referenced:
                host.set_host_wake(parent_identity,False)
                released.append(parent_identity)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        try:
            for parent_identity in released:
                host.set_host_wake(parent_identity,True)
            if enable_host and enable_host not in old_upstream and enable_host not in referenced:
                host.set_host_wake(enable_host,False)
            if path is not None and live_identity and current is not None and host.usb_wake_control(path)[1] != current:
                if path == host.current_usb_node(live_identity):
                    host.set_usb(path, live_identity, current)
            found = load_rule(rule)
            if found not in (None, canonical):
                raise ValueError('The udev rule changed during rollback.')
            change_rule(host, rule, existing_rule, found)
            if record:
                save_text(state, json.dumps(record) + '\n', 0o644)
            else:
                state.unlink(missing_ok=True)
        except (OSError, ValueError, subprocess.TimeoutExpired) as rollback:
            raise ValueError(f'{exc} USB wake rollback needs attention: {rollback}') from exc
        raise
    if desired == original and not upstream:
        state.unlink(missing_ok=True)
    elif old_upstream and not upstream:
        saved = load_json(state,{})
        saved['upstream'] = []
        save_text(state,json.dumps(saved)+'\n',0o644)
    if action == 'restore':
        return f'Previous {label} wake setting restored and the Manager rule removed.'
    if not desired and original:
        return 'USB wake is disabled for this connection. The host can reset it on reconnect or reboot.'
    return f'{label} wake is {configured_status(desired).lower()}.' + (
        ' Wake was also enabled and verified on its USB host controller.' if enable_host else '')


def load_rule(path):
    if path.is_symlink():
        raise ValueError('The wake rule path is a symbolic link.')
    try:
        return path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return None


def cleanup_pending(host, home, uid):
    return bool(bt_records(home) or any(row['owner'] == uid for row in
                                        (*scan_records(host).values(),*usb_records(host).values())))


def privileged_usb_command(key, action, *, controller=None, confirmed=False):
    cmd = ['/usr/bin/sudo', '--', '/usr/bin/python3', '-I', '-B', str(Path(__file__).resolve()),
           '--usb', key, action]
    if controller:
        cmd.extend(['--controller',controller])
    if confirmed:
        cmd.append('--confirm-shared')
    return cmd


def cleanup(home, *, host=None, continue_on_error=False, include_audio=True):
    host = host or Host()
    errors = []
    try:
        if include_audio and controller_bt_audio.state_file(home).exists():
            controller_bt_audio.cleanup(home)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if not continue_on_error:
            raise
        errors.append(str(error))
    for key in bt_records(home):
        try:
            try:
                print(change_bluetooth(host, home, key, 'restore'), flush=True)
            except PermissionNeeded:
                print(change_bluetooth(host, home, key, 'restore', elevated=True), flush=True)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            if not continue_on_error:
                raise
            errors.append(str(error))
    for record in scan_records(host).values():
        if record['owner'] == os.getuid():
            for member in record['members']:
                try:
                    subprocess.run(privileged_radio_command(member,'release'),check=True)
                except (OSError,subprocess.SubprocessError) as error:
                    if not continue_on_error:
                        raise
                    errors.append(str(error))
    owned = [key for key, value in usb_records(host).items() if value['owner'] == os.getuid()]
    for key in owned:
        try:
            subprocess.run(privileged_usb_command(key, 'restore'), check=True)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            if not continue_on_error:
                raise
            errors.append(str(error))
    if errors:
        raise ValueError('\n'.join(dict.fromkeys(errors)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare-sleep',action='store_true')
    mode.add_argument('--radio',nargs=2)
    mode.add_argument('--desktop-scan',nargs=2)
    mode.add_argument('--usb', nargs=2, metavar=('DEVICE', 'ACTION'))
    mode.add_argument('--desktop-usb', nargs=2, metavar=('DEVICE', 'ACTION'))
    mode.add_argument('--desktop-hub', nargs=2, metavar=('CONTROLLER', 'ACTION'))
    mode.add_argument('--desktop-device', nargs=2, metavar=('CONTROLLER', 'ACTION'))
    mode.add_argument('--bluetooth', nargs=2, metavar=('DEVICE', 'ACTION'))
    parser.add_argument('--controller')
    parser.add_argument('--authorized',nargs='+',default=[])
    parser.add_argument('--confirm-shared',action='store_true')
    opts = parser.parse_args()
    if opts.prepare_sleep:
        if os.geteuid() != 0:
            parser.error('This operation requires system privileges.')
        prepare_sleep(Host())
        return 0
    key, action = opts.radio or opts.desktop_scan or opts.usb or opts.desktop_usb or opts.desktop_hub or opts.desktop_device or opts.bluetooth
    valid_target = key.startswith(('bt-','usb-')) if opts.desktop_device else (
        key.startswith('bt-') if opts.bluetooth else key.startswith(('usb-', 'adapter-', 'hub-')))
    actions = ('enable','disable','restore','retry','remove') if opts.desktop_device else ('enable','disable','restore')
    if opts.radio or opts.desktop_scan:
        if key.startswith('adapter-'):
            valid_target = True
            actions = ('default','setup') if not re.fullmatch('[0-9]{1,5}',action) else (action,)
        else:
            valid_target = opts.radio and key.startswith('bt-')
            actions = ('acquire','release')
    if not KEY.fullmatch(key) or not valid_target or action not in actions:
        parser.error('Invalid controller wake operation')
    if opts.controller and (not opts.usb or not key.startswith('hub-') or
                            not KEY.fullmatch(opts.controller) or not opts.controller.startswith('usb-')):
        parser.error('Invalid controller link for USB hub wake')
    try:
        if opts.usb or opts.radio:
            uid = os.environ.get('SUDO_UID', '')
            if os.geteuid() != 0 or not uid.isdecimal() or int(uid) == 0:
                raise ValueError('Controller wake changes require authorization from the desktop user through sudo.')
            if opts.radio:
                change_radio(Host(),int(uid),key,action,authorized=opts.authorized)
                return 0
            message = change_usb(Host(),int(uid),key,action,controller=opts.controller,confirmed=opts.confirm_shared)
        elif os.geteuid() != 0:
            from release_manager import installation_lock
            with installation_lock():
                if opts.desktop_scan:
                    cmd = privileged_radio_command(key,action)
                    if action == 'setup':
                        adapters = inventory(Host(),Path.home())['adapters']
                        ids = next((a.get('setupControllers') for a in adapters if a['id']==key),None)
                        if not ids:
                            raise ValueError('Refresh devices and choose an enabled Bluetooth adapter.')
                        cmd.extend(['--authorized',*ids])
                    return subprocess.run(cmd).returncode
                if opts.desktop_usb:
                    return subprocess.run(privileged_usb_command(key, action)).returncode
                host, home = Host(), Path.home()
                if opts.desktop_device:
                    message = change_device(home,key,action,host=host,confirmed=opts.confirm_shared,interactive=True)
                elif opts.desktop_hub:
                    row = next((row for row in inventory(host,home)['devices'] if row['id'] == key and row['hubWake']),None)
                    if row is None:
                        raise ValueError('Reconnect the receiver and refresh its USB hub association.')
                    message = change_controller_hub_wake(home,row,action,confirmed=opts.confirm_shared,interactive=True)
                else:
                    message = change_bluetooth(host,home,key,action,elevated=True)
        else:
            raise ValueError('Run this wake operation as the desktop user.')
        print(message, flush=True)
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f'Wake-on-Controller: {exc}', file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
