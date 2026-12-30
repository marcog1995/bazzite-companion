"""Bounded sysfs battery readings and physical identity correlation."""
from __future__ import annotations

from wake_monitor import steam_runtime_state
import os
from pathlib import Path
import re
import stat
from wake_bt_scan_helper import (
    ADDRESS,
)
from wake_sysfs_host import (
    CONTROLLER,
    DEVICE,
    RECEIVER,
    properties,
    reliable_usb_serial,
    USB_ID,
)

STEAM_POWER_SUPPLY_PREFIXES = ('steam-controller', 'steam_controller')


MAC_TEXT = re.compile(r'(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}|(?:[0-9a-f]{2}_){5}[0-9a-f]{2}', re.I)
BATTERY_STATUS = {'charging':'Charging', 'discharging':'Discharging', 'full':'Full'}
HID_NODE = re.compile(r'^[0-9a-fA-F]{4}:[0-9a-fA-F]{4}:[0-9a-fA-F]{4}\.[0-9]+$')
BATTERY_DESCRIPTOR_STOPWORDS = frozenset({
    'wireless', 'controller', 'controllers', 'gamepad', 'gamepads', 'battery', 'batteries',
    'device', 'devices', 'bluetooth', 'receiver', 'adapter', 'usb', 'sony', 'microsoft',
    'nintendo', 'valve', 'gaming', 'game', 'pad', 'pads',
})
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
        if matches.intersection(monitor.get('hidden',{})) or not matches or any(not evidence[key]['controller'] for key in matches):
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
    return sorted((item for item in result if item.get('deviceId') not in monitor.get('hidden',{})),
                  key=lambda item: (item['name'].casefold(), item['model'].casefold()))
