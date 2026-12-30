"""Physical Linux device classification and sysfs identity."""
from __future__ import annotations

import errno
import re
from wake_bt_scan_helper import (
    ADDRESS,
)

BLUEZ = 'org.bluez'
DEVICE = BLUEZ + '.Device1'
ADAPTER = BLUEZ + '.Adapter1'
USB_ID = re.compile(r'[0-9a-f]{4}')
PORT = re.compile(r'[A-Za-z0-9_.:+-]{1,240}')
SERIAL = re.compile(r'[A-Za-z0-9_.:+-]{1,128}')
RECEIVER = 'Wireless receiver'
CONTROLLER, GENERIC, UNCLASSIFIED = "Controller", "Generic Device", "Unclassified"
def is_bluetooth_gamepad(props, controller_addresses):
    # Bluetooth SIG HID Appearance and Classic Peripheral minor classes.
    cod = props.get('Class') or 0
    return (props.get('Appearance') in (0x03C3, 0x03C4)
            or ((cod & 0x1F00) == 0x0500 and ((cod >> 2) & 0x0F) in (1, 2))
            or props.get('Address', '').lower() in controller_addresses)


def read_text(path):
    try:
        return path.read_text(encoding='utf-8', errors='replace').strip()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        if error.errno == errno.ENODATA:
            return None
        raise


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


def reliable_usb_serial(serial):
    return bool(SERIAL.fullmatch(serial) and len(serial) >= 4
                and len(set(serial.casefold())) > 2 and serial.casefold() not in
                ('none','unknown','default','1234','123456','12345678','123456789','0123456789','0123456789abcdef'))


def properties(text):
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)
