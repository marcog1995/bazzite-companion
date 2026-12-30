"""Self-contained Bluetooth suspend scan policy and isolated sleep hook."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

KEY = re.compile(r'(bt|usb|adapter|hub)-[a-f0-9]{32}')
ADDRESS = re.compile(r'(?:[\da-f]{2}:){5}[\da-f]{2}', re.I)
USB_STATE = Path('/var/lib/bazzite-companion-manager-wake')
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


def device_key(kind, *identity):
    data = json.dumps(identity, separators=(',', ':')).encode()
    return kind + '-' + hashlib.sha256(data).hexdigest()[:32]


def load_json(path, fallback):
    if path.is_symlink():
        raise ValueError(f'Wake settings path is a symbolic link: {path}')
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return fallback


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


if __name__ == '__main__':
    import argparse
    from types import SimpleNamespace

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-sleep', action='store_true', required=True)
    parser.parse_args()
    if os.geteuid() != 0:
        parser.error('Run through the system sleep service.')
    prepare_sleep(SimpleNamespace(sysfs=Path('/sys'), usb_state=USB_STATE))
