"""USB and Bluetooth controller audio matching and capability reporting."""
from __future__ import annotations

from pathlib import Path
import re
from wake_sysfs_host import (
    CONTROLLER,
    DEVICE,
    USB_ID,
)
import controller_bt_audio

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
