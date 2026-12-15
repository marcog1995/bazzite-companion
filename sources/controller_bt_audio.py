#!/usr/bin/env python3
"""Bluetooth 3.5 mm headphone audio for DualSense and DualSense Edge controllers.

This module is self-contained and uses only the Python standard library,
PipeWire/PulseAudio command-line tools, libopus through ctypes and the Linux
hidraw interface. It never uses shell command strings or elevated privileges.
"""
from __future__ import annotations

# Isolated Python (-I) omits the script directory from sys.path. Keep helper
# script discovery reliable from temporary staging directories.
import sys as _bootstrap_sys
from pathlib import Path as _BootstrapPath
try:
    _script_directory = str(_BootstrapPath(__file__).resolve().parent)
except (NameError, OSError, ValueError):
    _script_directory = ''
if _script_directory and _script_directory not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, _script_directory)

import argparse
from contextlib import contextmanager
import ctypes
import errno
import json
import logging
import os
from pathlib import Path
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib

UNIT = 'bcm-controller-bt-audio.service'
UNIT_NAME = 'bcm-controller-bt-audio'
SINK_PREFIX = 'bcm_dualsense_bt_'
STATE_FILENAME = 'controller-bt-audio.json'
CONFIG_DIRNAME = 'bazzite-companion-manager'
DEV_ROOT = Path('/dev')
SYSFS_ROOT = Path('/sys')
SUPPORTED = {
    ('054c', '0ce6'): {
        'model': 'DualSense',
        'description': 'DualSense Wireless Controller (Bluetooth Headphones)',
    },
    ('054c', '0df2'): {
        'model': 'DualSense Edge',
        'description': 'DualSense Edge Wireless Controller (Bluetooth Headphones)',
    },
}
USB_ONLY_HINTS = frozenset({'05c4', '09cc', '0ba0'})
MAC_SEPARATED = re.compile(
    r'(?i)(?<![0-9a-f])[0-9a-f]{2}(?:[:-][0-9a-f]{2}){5}(?![0-9a-f])')
HID_ID = re.compile(r'^([0-9a-f]{4}):([0-9a-f]{8}):([0-9a-f]{8})$', re.I)
SINK_NAME = re.compile(r'^bcm_dualsense_bt_[0-9a-f]{12}$')
SEED = b'\xA2'
HEADPHONE_REPORT_LENGTH = 78
AUDIO_REPORT_LENGTH = 334
OPUS_FRAME_BYTES = 200
OPUS_PCM_BYTES = 1920
OPUS_FRAME_SAMPLES = 480
OPUS_CHANNELS = 2
OPUS_SAMPLE_RATE = 48000
OPUS_APPLICATION_AUDIO = 2049
OPUS_SET_BITRATE = 4002
OPUS_SET_VBR = 4006
CAPTURE_RATE = 45000
CAPTURE_LATENCY_MS = 11
SILENCE_GATE_SECONDS = 1.5
HEADPHONE_REFRESH_SECONDS = 5.0
REQUEST_TIMEOUT = 5
CAPTURE_CHUNK = OPUS_PCM_BYTES * 4


def user_audio_env():
    """Return the desktop user runtime environment for PipeWire tools."""
    uid = os.getuid()
    runtime = os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{uid}'
    env = os.environ.copy()
    env['XDG_RUNTIME_DIR'] = runtime
    env.setdefault('DBUS_SESSION_BUS_ADDRESS', f'unix:path={runtime}/bus')
    env.setdefault('PULSE_SERVER', f'unix:{runtime}/pulse/native')
    env['LC_ALL'] = 'C.UTF-8'
    env['LANG'] = 'C.UTF-8'
    return env


def runtime_env_values():
    env = user_audio_env()
    return (
        'XDG_RUNTIME_DIR=' + env['XDG_RUNTIME_DIR'],
        'DBUS_SESSION_BUS_ADDRESS=' + env['DBUS_SESSION_BUS_ADDRESS'],
        'PULSE_SERVER=' + env['PULSE_SERVER'],
    )


def state_file(home=None):
    return (Path(home) if home is not None else Path.home()) / '.config' / CONFIG_DIRNAME / STATE_FILENAME


def normalize_mac(value):
    text = str(value or '').strip().lower()
    if re.fullmatch(r'[0-9a-f]{12}', text):
        return ':'.join(text[i:i + 2] for i in range(0, 12, 2))
    text = text.replace('-', ':').replace('_', ':')
    if re.fullmatch(r'[0-9a-f]{2}(?::[0-9a-f]{2}){5}', text):
        return text
    return ''


def mac_addresses(*values):
    found = set()
    for value in values:
        if value is None:
            continue
        text = str(value).replace('_', ':').replace('-', ':')
        for match in MAC_SEPARATED.findall(text):
            normalized = normalize_mac(match)
            if normalized:
                found.add(normalized)
    return found


def sink_name_for_mac(mac):
    normalized = normalize_mac(mac)
    if not normalized:
        return ''
    return SINK_PREFIX + normalized.replace(':', '')


def description_for_product(product):
    product = str(product or '').strip().lower()
    for (vendor, known), meta in SUPPORTED.items():
        if vendor == '054c' and known == product:
            return meta['description']
    return ''


def model_for_product(product):
    product = str(product or '').strip().lower()
    for (vendor, known), meta in SUPPORTED.items():
        if vendor == '054c' and known == product:
            return meta['model']
    return ''


def supported_pair(vendor, product):
    pair = (str(vendor or '').strip().lower(), str(product or '').strip().lower())
    return pair if pair in SUPPORTED else None


def _read_uevent(path, limit=4096):
    try:
        if not path.is_file():
            return ''
        with path.open(encoding='utf-8', errors='replace') as stream:
            return stream.read(limit)
    except (OSError, UnicodeError):
        return ''


def _parse_uevent(text):
    result = {}
    for line in text.splitlines():
        if '=' not in line:
            continue
        key, value = line.split('=', 1)
        result[key.strip()] = value.strip()
    return result


def discover_devices(sysfs=None, dev_root=None):
    """Return supported Bluetooth DualSense/Edge hidraw nodes from sysfs."""
    root = Path(sysfs) if sysfs is not None else SYSFS_ROOT
    devices_root = Path(dev_root) if dev_root is not None else DEV_ROOT
    class_dir = root / 'class' / 'hidraw'
    try:
        entries = sorted(class_dir.glob('hidraw[0-9]*'), key=lambda path: path.name)
    except OSError:
        return []
    devices = []
    for entry in entries:
        if not re.fullmatch(r'hidraw[0-9]+', entry.name):
            continue
        props = _parse_uevent(_read_uevent(entry / 'device' / 'uevent'))
        match = HID_ID.fullmatch(props.get('HID_ID', ''))
        if not match:
            continue
        bus, vendor_raw, product_raw = match.groups()
        if bus.lower() != '0005':
            continue
        vendor = vendor_raw[-4:].lower()
        product = product_raw[-4:].lower()
        pair = supported_pair(vendor, product)
        if pair is None:
            continue
        mac = normalize_mac(props.get('HID_UNIQ', ''))
        if not mac:
            continue
        meta = SUPPORTED[pair]
        devices.append({
            'hidraw': entry.name,
            'node': str(devices_root / entry.name),
            'sysfs': str(entry),
            'bus': '0005',
            'vendor': vendor,
            'product': product,
            'model': meta['model'],
            'description': meta['description'],
            'name': props.get('HID_NAME', '')[:160],
            'mac': mac,
            'mac_hex': mac.replace(':', ''),
            'sink_name': sink_name_for_mac(mac),
        })
    return devices


def match_device(devices, *identities, product=None):
    """Find a discovered hidraw device matching a controller identity."""
    macs = mac_addresses(*identities)
    if not macs:
        return None
    product = str(product or '').strip().lower()
    for device in devices:
        if device.get('mac') not in macs:
            continue
        if product and device.get('product') != product:
            continue
        return device
    return None


def _opus_loader():
    return ctypes.CDLL('libopus.so.0')


def check_prerequisites(device=None, *, which=None, access=None,
                        opus_loader=None, dev_root=None):
    """Return (available, plain-English reason) for the Bluetooth bridge."""
    which = which or shutil.which
    access = access or os.access
    if device is None:
        return False, 'Connect a DualSense or DualSense Edge controller over Bluetooth to use controller audio output.'
    node = device.get('node') if isinstance(device, dict) else None
    if not node:
        root = Path(dev_root) if dev_root is not None else DEV_ROOT
        hidraw = (device.get('hidraw') if isinstance(device, dict) else '') or ''
        if not re.fullmatch(r'hidraw[0-9]+', hidraw):
            return False, 'The Bluetooth controller audio device was not detected. Reconnect the controller over Bluetooth.'
        node = str(root / hidraw)
    if not os.path.exists(node):
        return False, 'The Bluetooth controller audio device is unavailable. Reconnect the controller over Bluetooth.'
    if not access(node, os.W_OK):
        return False, 'The Bluetooth controller audio device is not writable by this user.'
    try:
        (opus_loader or _opus_loader)()
    except (OSError, AttributeError):
        return False, 'The Opus audio library (libopus.so.0) is not installed.'
    if which('pactl') is None:
        return False, 'The PipeWire command pactl is not installed.'
    if which('parec') is None:
        return False, 'The PipeWire capture command parec is not installed.'
    if which('systemd-run') is None:
        return False, 'The systemd-run command is not installed.'
    return True, ''


def crc32_seeded(payload):
    return zlib.crc32(SEED + bytes(payload)) & 0xFFFFFFFF


def build_headphone_report(seq=0):
    """Build the 78-byte report 0x31 enabling 3.5 mm headphone output."""
    packet = bytearray(HEADPHONE_REPORT_LENGTH)
    packet[0] = 0x31
    packet[1] = (int(seq) << 4) & 0xF0
    packet[2] = 0x10
    packet[3] = 0x90
    packet[4] = 0x00
    packet[7] = 0x7F
    packet[10] = 0x00
    struct.pack_into('<I', packet, 74, crc32_seeded(packet[:74]))
    return bytes(packet)


def build_audio_report(bt_seq, frame_seq, opus_frame):
    """Build the 334-byte report 0x35 carrying one 200-byte Opus frame."""
    if not isinstance(opus_frame, (bytes, bytearray, memoryview)):
        raise ValueError('The Opus frame must be bytes.')
    frame = bytes(opus_frame)
    if len(frame) != OPUS_FRAME_BYTES:
        raise ValueError('The Opus frame must be exactly 200 bytes.')
    packet = bytearray(AUDIO_REPORT_LENGTH)
    packet[0] = 0x35
    packet[1] = (int(bt_seq) << 4) & 0xF0
    # Sub-packet 0x11 (audio/session config): header 0x91 = (0x80 | 0x11), length 0x07.
    # Byte 0xFE clears bit 0 (mic duplex OFF) so input reports stay clean for gamepads.
    packet[2:11] = bytes((
        0x91, 0x07, 0xFE, 0x00, 0x00, 0x00, 0x00, 0xFF, int(frame_seq) & 0xFF,
    ))
    # Sub-packet 0x16 (3.5 mm stereo headphone jack): header 0x96 = (0x80 | 0x16), length 0xC8 (200).
    packet[11:213] = b'\x96\xC8' + frame
    # bytes 213..329 stay zero padding
    struct.pack_into('<I', packet, 330, crc32_seeded(packet[:330]))
    return bytes(packet)


class OpusEncoder:
    """Minimal libopus wrapper producing 200-byte hard-CBR stereo frames."""

    def __init__(self, library=None, *, sample_rate=OPUS_SAMPLE_RATE,
                 channels=OPUS_CHANNELS, bitrate=160000,
                 application=OPUS_APPLICATION_AUDIO):
        self._lib = library or _opus_loader()
        self._handle = None
        try:
            create = self._lib.opus_encoder_create
            create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               ctypes.POINTER(ctypes.c_int)]
            create.restype = ctypes.c_void_p
            error = ctypes.c_int(0)
            handle = create(int(sample_rate), int(channels), int(application),
                            ctypes.byref(error))
            if not handle or error.value != 0:
                raise ValueError(f'The Opus encoder could not be created (error {error.value}).')
            self._handle = handle
            control = self._lib.opus_encoder_ctl
            control.restype = ctypes.c_int
            result = control(ctypes.c_void_p(self._handle), ctypes.c_int(OPUS_SET_BITRATE),
                             ctypes.c_int32(int(bitrate)))
            if result < 0:
                raise ValueError(f'The Opus bitrate could not be configured (error {result}).')
            result = control(ctypes.c_void_p(self._handle), ctypes.c_int(OPUS_SET_VBR),
                             ctypes.c_int32(0))
            if result < 0:
                raise ValueError(f'The Opus CBR mode could not be configured (error {result}).')
            self._encode = self._lib.opus_encode
            self._encode.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_int,
                ctypes.POINTER(ctypes.c_ubyte), ctypes.c_int32,
            ]
            self._encode.restype = ctypes.c_int
            self._destroy = self._lib.opus_encoder_destroy
            self._destroy.argtypes = [ctypes.c_void_p]
            self._destroy.restype = None
        except Exception:
            self._destroy_handle()
            raise

    def _destroy_handle(self):
        handle, self._handle = self._handle, None
        destroy = getattr(self, '_destroy', None)
        if handle and destroy is not None:
            try:
                destroy(ctypes.c_void_p(handle))
            except (OSError, ValueError):
                pass

    def encode(self, pcm):
        if self._handle is None:
            raise ValueError('The Opus encoder is closed.')
        data = bytes(pcm)
        if len(data) != OPUS_PCM_BYTES:
            raise ValueError('Opus input must be 480 stereo 16-bit samples (1920 bytes).')
        samples = (ctypes.c_int16 * (OPUS_FRAME_SAMPLES * OPUS_CHANNELS)).from_buffer_copy(data)
        output = (ctypes.c_ubyte * OPUS_FRAME_BYTES)()
        written = self._encode(
            ctypes.c_void_p(self._handle), samples, OPUS_FRAME_SAMPLES,
            output, OPUS_FRAME_BYTES,
        )
        if written < 0:
            raise ValueError(f'Opus encoding failed (error {written}).')
        if written != OPUS_FRAME_BYTES:
            raise ValueError(f'Opus produced {written} bytes instead of 200 bytes.')
        return bytes(output)

    def close(self):
        self._destroy_handle()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()
        return False

    def __del__(self):
        try:
            self._destroy_handle()
        except (AttributeError, OSError, ValueError):
            pass


def _run_pactl(args, timeout=REQUEST_TIMEOUT):
    if shutil.which('pactl') is None:
        return 1, '', 'pactl is not installed'
    try:
        result = subprocess.run(
            ['pactl', *args], capture_output=True, text=True,
            encoding='utf-8', errors='replace', env=user_audio_env(),
            timeout=timeout, stdin=subprocess.DEVNULL,
        )
        return result.returncode, result.stdout, result.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, '', str(exc)


def _pactl_call(pactl, args, timeout=REQUEST_TIMEOUT):
    if pactl is not None:
        return pactl(list(args), timeout)
    return _run_pactl(list(args), timeout)


def _error_text(value, limit=180):
    text = ' '.join(str(value or '').split())
    return ''.join(ch for ch in text if ch.isprintable())[:limit]


def _escape_sink_description(description):
    text = str(description or '').replace('\\', '\\\\').replace('"', '\\"')
    return (text.replace(' ', '\\ ').replace('(', '\\(').replace(')', '\\)'))


def sink_properties_argument(description):
    escaped = _escape_sink_description(description)
    return (
        f'sink_properties=device.description="{escaped}" '
        'device.icon_name=input-gaming media.class=Audio/Sink monitor.channel-volumes=true'
    )


def load_null_sink(sink_name, description, *, pactl=None):
    """Create the managed PipeWire sink and preserve the user's default sink."""
    if not isinstance(sink_name, str) or not SINK_NAME.fullmatch(sink_name):
        raise ValueError('Unsafe Bluetooth controller audio sink name.')
    description = str(description or '')
    if not description or len(description) > 120 or any(ord(ch) < 32 for ch in description):
        raise ValueError('Invalid Bluetooth controller audio sink description.')
    rc, previous_out, _err = _pactl_call(pactl, ['get-default-sink'], timeout=4)
    previous = previous_out.strip() if rc == 0 else ''
    rc, out, err = _pactl_call(pactl, [
        'load-module', 'module-null-sink', f'sink_name={sink_name}',
        sink_properties_argument(description),
    ], timeout=6)
    if rc != 0:
        detail = _error_text(err or out)
        raise RuntimeError('Could not create the Bluetooth controller audio output.' +
                           (' ' + detail if detail else ''))
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    module_id = lines[-1] if lines and lines[-1].isdigit() else ''
    if not module_id:
        raise RuntimeError('The Bluetooth controller audio output module did not return an identifier.')
    restored = False
    try:
        if previous:
            rc_cur, cur_out, _ = _pactl_call(pactl, ['get-default-sink'], timeout=4)
            current = cur_out.strip() if rc_cur == 0 else ''
            if current and current != previous:
                rc_set, set_out, set_err = _pactl_call(
                    pactl, ['set-default-sink', previous], timeout=4)
                if rc_set != 0:
                    detail = _error_text(set_err or set_out)
                    raise RuntimeError('The previous default audio output could not be restored.' +
                                       (' ' + detail if detail else ''))
                restored = True
    except Exception:
        _pactl_call(pactl, ['unload-module', module_id], timeout=4)
        raise
    return {
        'module': module_id,
        'previous_default': previous,
        'restored_default': restored,
    }


def unload_module(module_id, *, pactl=None):
    if not module_id:
        return True
    rc, _out, _err = _pactl_call(pactl, ['unload-module', str(module_id)], timeout=4)
    return rc == 0


def cleanup_stale_modules(*, pactl=None, keep=(), strict=False):
    """Unload managed bcm_dualsense_bt_* null-sink modules."""
    keep = set(keep)
    rc, out, _err = _pactl_call(pactl, ['list', 'short', 'modules'], timeout=4)
    if rc != 0:
        if strict:
            raise ValueError('Managed Bluetooth audio modules could not be inspected.')
        return []
    removed = []
    failed = []
    for line in out.splitlines():
        parts = line.split('\t')
        if len(parts) < 2:
            parts = line.split()
        if len(parts) < 2:
            continue
        module_id, module_name = parts[0].strip(), parts[1].strip()
        if not module_id.isdigit() or module_name != 'module-null-sink':
            continue
        arguments = ' '.join(parts[2:])
        match = re.search(r'sink_name=(bcm_dualsense_bt_[A-Za-z0-9_]+)', arguments)
        if not match:
            if 'bcm_dualsense_bt_' not in arguments:
                continue
            sink_name = ''
        else:
            sink_name = match.group(1)
        if sink_name and sink_name in keep:
            continue
        rc_unload, _out, _err = _pactl_call(pactl, ['unload-module', module_id], timeout=4)
        if rc_unload == 0:
            removed.append(module_id)
        else:
            failed.append(module_id)
    if failed and strict:
        raise ValueError('Managed Bluetooth audio sinks could not be removed: ' + ', '.join(failed) + '.')
    return removed


class AudioBridge:
    """Encode PCM from a virtual sink into DualSense Bluetooth HID reports."""

    def __init__(self, device, *, stop_event=None, writer=None, pactl=None,
                 popen=None, encoder_factory=None, clock=None, log=None):
        self.device = dict(device)
        self.stop_event = stop_event or threading.Event()
        self._writer = writer
        self._pactl = pactl
        self._popen = popen or subprocess.Popen
        self._encoder_factory = encoder_factory or OpusEncoder
        self._clock = clock or time.monotonic
        self.log = log or logging.getLogger(__name__)
        self.fd = None
        self.module_id = None
        self.previous_default = ''
        self.restored_default = False
        self.parec = None
        self.encoder = None
        self.headphone_seq = 0
        self.bt_seq = 0
        self.frame_seq = 0
        self.silence_started = None
        self.silence_gate_active = False
        self._last_headphone_sent = None
        self._closed = False

    def _write_all(self, packet):
        if self._writer is not None:
            self._writer(packet)
            return
        if self.fd is None:
            raise OSError(errno.EBADF, 'The controller audio device is not open.')
        view = memoryview(packet)
        while view:
            written = os.write(self.fd, view)
            if written <= 0:
                raise OSError(errno.EIO, 'The controller audio device did not accept the audio report.')
            view = view[written:]

    def _send_headphone_report(self):
        self._write_all(build_headphone_report(self.headphone_seq))
        self.headphone_seq = (self.headphone_seq + 1) & 0x0F
        self._last_headphone_sent = self._clock()
        return True

    def maybe_refresh_headphone(self, now=None):
        now = self._clock() if now is None else now
        if (self._last_headphone_sent is None
                or now - self._last_headphone_sent >= HEADPHONE_REFRESH_SECONDS):
            self._send_headphone_report()
            self._last_headphone_sent = now
            return True
        return False

    def process_frame(self, pcm, now=None):
        """Process one 1920-byte stereo frame; return True if a 0x35 was sent."""
        data = bytes(pcm)
        if len(data) != OPUS_PCM_BYTES:
            raise ValueError('Captured audio frames must contain 480 stereo 16-bit samples (1920 bytes).')
        now = self._clock() if now is None else now
        silent = not any(data)
        if silent:
            if not self.silence_gate_active:
                if self.silence_started is None:
                    self.silence_started = now
                if now - self.silence_started > SILENCE_GATE_SECONDS:
                    self.silence_gate_active = True
                    self.silence_started = None
            if self.silence_gate_active:
                return False
        else:
            if self.silence_gate_active:
                self.silence_gate_active = False
                self.silence_started = None
                self._send_headphone_report()
            else:
                self.silence_started = None
        if self.encoder is None:
            raise RuntimeError('The Opus audio encoder is not ready.')
        frame = self.encoder.encode(data)
        packet = build_audio_report(self.bt_seq, self.frame_seq, frame)
        self._write_all(packet)
        self.bt_seq = (self.bt_seq + 1) & 0x0F
        self.frame_seq = (self.frame_seq + 1) & 0xFF
        return True

    def start(self):
        if self._writer is None:
            if not os.path.exists(self.device['node']):
                raise OSError(errno.ENODEV, 'The controller audio device is unavailable.')
            flags = os.O_WRONLY | getattr(os, 'O_CLOEXEC', 0) | getattr(os, 'O_NOCTTY', 0)
            self.fd = os.open(self.device['node'], flags)
        try:
            sink = load_null_sink(
                self.device['sink_name'], self.device['description'], pactl=self._pactl)
            self.module_id = sink['module']
            self.previous_default = sink['previous_default']
            self.restored_default = sink['restored_default']
            self.parec = self._popen(
                ['parec', f"--device={self.device['sink_name']}.monitor",
                 f'--rate={CAPTURE_RATE}', '--channels=2', '--format=s16le',
                 f'--latency-msec={CAPTURE_LATENCY_MS}'],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, bufsize=0, env=user_audio_env(),
                close_fds=True,
            )
            self.encoder = self._encoder_factory()
            self._send_headphone_report()
            self.log.info('Bluetooth controller audio started for %s.', self.device.get('model', 'controller'))
        except Exception:
            self.stop()
            raise
        return self

    def _drain_parec(self):
        buffer = bytearray()
        stdout = self.parec.stdout if self.parec is not None else None
        if stdout is None:
            return
        fd = stdout.fileno()
        try:
            while not self.stop_event.is_set():
                now = self._clock()
                if not self.silence_gate_active:
                    self.maybe_refresh_headphone(now)
                ready, _, _ = select.select([fd], [], [], 0.2)
                if not ready:
                    continue
                chunk = os.read(fd, CAPTURE_CHUNK)
                if not chunk:
                    raise OSError(errno.ENODEV, 'The Bluetooth controller audio capture ended.')
                buffer.extend(chunk)
                max_backlog = OPUS_PCM_BYTES * 6
                if len(buffer) > max_backlog:
                    keep = OPUS_PCM_BYTES * 2
                    drop = ((len(buffer) - keep) // OPUS_PCM_BYTES) * OPUS_PCM_BYTES
                    if drop > 0:
                        del buffer[:drop]
                while len(buffer) >= OPUS_PCM_BYTES and not self.stop_event.is_set():
                    frame = bytes(buffer[:OPUS_PCM_BYTES])
                    del buffer[:OPUS_PCM_BYTES]
                    self.process_frame(frame, self._clock())
        finally:
            try:
                stdout.close()
            except OSError:
                pass

    def run(self):
        self.start()
        try:
            self._drain_parec()
        finally:
            self.stop()

    def stop(self):
        if self._closed:
            return
        self._closed = True
        parec, self.parec = self.parec, None
        if parec is not None:
            try:
                parec.terminate()
            except OSError:
                pass
            try:
                parec.wait(timeout=1.0)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    parec.kill()
                    parec.wait(timeout=1.0)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if getattr(parec, 'stdout', None) is not None:
                try:
                    parec.stdout.close()
                except OSError:
                    pass
        fd, self.fd = self.fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        encoder, self.encoder = self.encoder, None
        if encoder is not None:
            try:
                encoder.close()
            except (OSError, ValueError):
                pass
        module_id, self.module_id = self.module_id, None
        if module_id:
            unload_module(module_id, pactl=self._pactl)


def _run_command(args, *, timeout=6, runner=None, env=None):
    runner = runner or subprocess.run
    try:
        result = runner(list(args), capture_output=True, text=True,
                        encoding='utf-8', errors='replace', timeout=timeout,
                        stdin=subprocess.DEVNULL, env=env or user_audio_env())
        return result.returncode, result.stdout or '', result.stderr or ''
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, '', str(exc)


def service_active(*, runner=None):
    rc, _out, _err = _run_command(
        ['systemctl', '--user', 'is-active', '--quiet', UNIT], timeout=3, runner=runner)
    return rc == 0


def stop_service(*, runner=None):
    if not service_active(runner=runner):
        return False
    rc, _out, _err = _run_command(
        ['systemctl', '--user', 'stop', UNIT], timeout=6, runner=runner)
    return rc == 0


def worker_script(home=None):
    candidates = [Path(__file__).resolve()]
    main_file = getattr(sys.modules.get('__main__'), '__file__', None)
    if main_file:
        try:
            candidates.append(Path(main_file).resolve().with_name('controller_bt_audio.py'))
        except (OSError, ValueError):
            pass
    if home is not None:
        candidates.append(
            Path(home) / '.local/share' / CONFIG_DIRNAME / 'backend' / 'controller_bt_audio.py')
    candidates.append(
        Path.home() / '.local/share' / CONFIG_DIRNAME / 'backend' / 'controller_bt_audio.py')
    for candidate in candidates:
        try:
            if candidate.is_file() and not candidate.is_symlink():
                return candidate
        except OSError:
            continue
    return candidates[0]


def _normalize_service_devices(devices):
    normalized = {}
    for device in devices or []:
        if not isinstance(device, dict):
            continue
        mac = normalize_mac(device.get('mac') or device.get('address') or '')
        product = str(device.get('product') or '').strip().lower()
        pair = supported_pair('054c', product)
        if not mac or pair is None:
            continue
        normalized[(mac, product)] = {
            'mac': mac,
            'product': product,
            'model': SUPPORTED[pair]['model'],
        }
    return [normalized[key] for key in sorted(normalized)]


def _read_private_json(path, fallback):
    try:
        if path.is_symlink() or not path.is_file():
            return fallback
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        return fallback


def _write_private_json(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(json.dumps(data, indent=2, sort_keys=True) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def read_service_state(home_or_path):
    path = Path(home_or_path)
    if path.is_dir() or not path.suffix:
        path = state_file(path)
    data = _read_private_json(path, {})
    if not isinstance(data, dict):
        return []
    return _normalize_service_devices(data.get('devices'))


def reconcile_service(home, active_devices, *, runner=None, script=None):
    """Start or stop the transient Bluetooth controller audio service."""
    home = Path(home)
    desired = _normalize_service_devices(active_devices)
    path = state_file(home)
    existing = _read_private_json(path, {})
    existing_devices = _normalize_service_devices(
        existing.get('devices') if isinstance(existing, dict) else [])
    changed_state = desired != existing_devices or (bool(desired) and not path.is_file())
    if not desired:
        active = service_active(runner=runner)
        stopped = False
        if active:
            stopped = stop_service(runner=runner)
            if not stopped and service_active(runner=runner):
                raise RuntimeError('The Bluetooth controller audio service could not be stopped.')
        removed_state = False
        if not active or stopped:
            if path.exists() or path.is_symlink():
                try:
                    path.unlink()
                    removed_state = True
                except OSError:
                    removed_state = False
        if stopped:
            try:
                cleanup_stale_modules()
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        return {
            'active': False, 'started': False, 'stopped': stopped,
            'changed': bool(stopped or removed_state or changed_state),
        }
    if changed_state:
        _write_private_json(path, {'devices': desired})
    if service_active(runner=runner):
        return {
            'active': True, 'started': False, 'stopped': False,
            'changed': bool(changed_state),
        }
    script_path = Path(script) if script is not None else worker_script(home)
    if not script_path.is_file():
        raise RuntimeError('The Bluetooth controller audio worker is not installed.')
    command = [
        'systemd-run', '--user', f'--unit={UNIT}', '--collect', '--quiet',
        '-p', 'UMask=0077', '-p', 'TimeoutStopSec=10s', '-p', 'KillMode=control-group',
        *(f'--setenv={value}' for value in runtime_env_values()),
        '--', sys.executable, str(script_path), '--serve', '--state', str(path),
    ]
    rc, out, err = _run_command(command, timeout=8, runner=runner)
    if rc != 0:
        detail = _error_text(err or out)
        raise RuntimeError('The Bluetooth controller audio service could not start.' +
                           (' ' + detail if detail else ''))
    return {'active': True, 'started': True, 'stopped': False, 'changed': True}


def cleanup(home=None, *, runner=None, pactl=None):
    """Stop the transient service, unload managed sinks and remove runtime state.

    Restoration data is retained whenever a stop or sink cleanup step fails so
    the Manager can show an incomplete operation and retry it safely.
    """
    errors = []
    path = state_file(home) if home is not None else None
    state_present = bool(path is not None and (path.exists() or path.is_symlink()))
    active = False
    stopped = False
    try:
        active = service_active(runner=runner)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        errors.append('The Bluetooth controller audio service could not be checked: ' + str(exc))
    if active:
        try:
            stopped = stop_service(runner=runner)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            stopped = False
            errors.append('The Bluetooth controller audio service could not be stopped: ' + str(exc))
        if not stopped and service_active(runner=runner):
            errors.append('The Bluetooth controller audio service is still running.')
    try:
        cleanup_stale_modules(pactl=pactl, strict=bool(active or state_present))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        errors.append(str(exc))
    if path is not None and not errors:
        try:
            if path.exists() or path.is_symlink():
                path.unlink()
        except OSError as exc:
            errors.append('Bluetooth controller audio state could not be removed: ' + str(exc))
    if errors:
        raise ValueError('Bluetooth controller audio cleanup incomplete: ' +
                         ' '.join(dict.fromkeys(errors)))
    return stopped


def _start_bridge_thread(device, stop_event, log, bridge_factory=None):
    factory = bridge_factory or (lambda value, event: AudioBridge(value, stop_event=event, log=log))
    bridge = factory(device, stop_event)
    def runner():
        try:
            bridge.run()
        except (OSError, ValueError, RuntimeError) as exc:
            log.info('Bluetooth controller audio stopped: %s', exc)
        finally:
            try:
                bridge.stop()
            except (OSError, ValueError, RuntimeError):
                pass
    thread = threading.Thread(target=runner, name='bcm-bt-audio', daemon=True)
    thread.start()
    return thread


def run_service(state_path, *, stop_event=None, log=None, discover=None,
                bridge_factory=None, pactl=None):
    """Run the managed transient bridge for the current desired device set."""
    state_path = Path(state_path)
    stop_event = stop_event or threading.Event()
    log = log or logging.getLogger(__name__)
    discover = discover or (lambda: discover_devices())
    cleanup_stale_modules(pactl=pactl)
    bridges = {}
    last_attempt = {}
    try:
        while not stop_event.is_set():
            desired = {(item['mac'], item['product']): item
                       for item in read_service_state(state_path)}
            for key in list(bridges):
                if key not in desired:
                    entry = bridges.pop(key)
                    entry['stop'].set()
                    entry['thread'].join(timeout=2.0)
            if not desired:
                break
            discovered = {}
            for device in discover():
                key = (device.get('mac'), device.get('product'))
                if key in desired and key not in discovered:
                    discovered[key] = device
            for key in list(bridges):
                current = bridges[key]
                live = discovered.get(key)
                if live is None or live.get('node') != current.get('node'):
                    bridges.pop(key)
                    current['stop'].set()
                    current['thread'].join(timeout=2.0)
            now = time.monotonic()
            for key, spec in desired.items():
                current = bridges.get(key)
                if current is not None:
                    if current['thread'].is_alive():
                        continue
                    bridges.pop(key, None)
                device = discovered.get(key)
                if device is None:
                    continue
                if now - last_attempt.get(key, -999.0) < 1.0:
                    continue
                last_attempt[key] = now
                available, reason = check_prerequisites(device)
                if not available:
                    log.info('Bluetooth controller audio unavailable for %s: %s',
                             spec.get('model', 'controller'), reason)
                    continue
                bridge_stop = threading.Event()
                thread = _start_bridge_thread(device, bridge_stop, log, bridge_factory)
                bridges[key] = {
                    'stop': bridge_stop, 'thread': thread, 'node': device.get('node'),
                }
            if stop_event.wait(0.35):
                break
    finally:
        for key in list(bridges):
            entry = bridges.pop(key)
            entry['stop'].set()
            entry['thread'].join(timeout=2.0)
        cleanup_stale_modules(pactl=pactl)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--state', type=Path, default=state_file())
    parser.add_argument('--cleanup', action='store_true')
    args = parser.parse_args(argv)
    if args.cleanup:
        cleanup(args.state.parents[2] if len(args.state.parents) > 2 else None)
        return 0
    if not args.serve:
        parser.error('Choose --serve or --cleanup')
    logging.basicConfig(level=logging.INFO, format='bcm-controller-bt-audio: %(message)s')
    stop = threading.Event()
    def handle(_signum, _frame):
        stop.set()
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(signum, handle)
        except (OSError, ValueError):
            pass
    run_service(args.state, stop_event=stop)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
