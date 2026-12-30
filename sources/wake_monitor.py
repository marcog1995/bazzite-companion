"""Linux wake events, suspend evidence and controller activity."""
from __future__ import annotations

import json
from pathlib import Path
import struct
import threading
import time
from wake_sysfs_host import (
    read_text,
)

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


INPUT_EVENT = struct.Struct("@llHHi")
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


class TopologyMonitor:
    """Coalesce kernel device changes and retry reconciliation after resume."""

    def __init__(self, glib, sock, busy, reconcile):
        self.glib, self.sock = glib, sock
        self.busy, self.reconcile = busy, reconcile
        self.watch = self.timer = 0
        self.worker = None
        self.attempted = set()

    def start(self):
        if self.sock is not None:
            channel = self.glib.IOChannel.unix_new(self.sock.fileno())
            self.watch = self.glib.io_add_watch(channel, self.glib.PRIORITY_DEFAULT,
                                                self.glib.IO_IN, self.changed)
            self.queue()

    def queue(self):
        if self.sock is not None and not self.timer:
            self.timer = self.glib.timeout_add(850, self.when_idle)

    def when_idle(self):
        if self.busy() or (self.worker is not None and self.worker.is_alive()):
            return self.glib.SOURCE_CONTINUE
        self.timer = 0
        self.worker = threading.Thread(target=self.reconcile, args=(self.attempted,),
                                       name='bcm-usb-wake-reconcile', daemon=True)
        self.worker.start()
        return self.glib.SOURCE_REMOVE

    def changed(self, _channel, _condition):
        for _ in range(64):
            try:
                packet, sender = self.sock.recvfrom(16384)
            except BlockingIOError:
                break
            except OSError:
                self.watch = 0
                return self.glib.SOURCE_REMOVE
            if controller_uevent(packet, sender):
                self.queue()
        return self.glib.SOURCE_CONTINUE

    def cancel(self):
        if self.timer:
            self.glib.source_remove(self.timer)
            self.timer = 0

    def close(self):
        self.cancel()
        if self.watch:
            self.glib.source_remove(self.watch)
            self.watch = 0
        if self.sock is not None:
            self.sock.close()
            self.sock = None
        if self.worker is not None:
            self.worker.join(timeout=1)
