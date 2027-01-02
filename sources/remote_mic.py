"""Shared Remote Microphone backend (Opus/PCM16 over WSS -> PipeWire pw-loopback).

Leaf module: imports only Python standard library modules.
Reuses Bazzite Companion's existing audio selector for input switching when
provided, NEVER touches output sinks, and never records or persists audio data.
"""
from __future__ import annotations

import array
import ctypes
import math
import os
import queue
import shutil
import subprocess
import threading
import time

SCOPE = 'remote-mic'
SUBPROTOCOL = 'bcm-remote-mic-v1'
SOURCE_NAME = 'bcm_remote_mic'
INTERNAL_SINK_NAME = 'bcm_remote_mic_in'
SOURCE_DESCRIPTION = 'BC Remote Mic'

RATE = 48000
CHANNELS = 1
FRAME_SAMPLES = 480  # 10 ms at 48 kHz
MAX_FRAME_BYTES = 16384
MAX_QUEUE_FRAMES = 32  # ~320 ms hard ceiling to avoid latency buildup
IDLE_TIMEOUT = 15.0
PONG_TIMEOUT = 6.0
AUTHORIZATION_INTERVAL = 20.0
CAPTURE_LATENCY_MS = 15
SELECT_RETRIES = 6
SELECT_RETRY_DELAY = 0.25

FRAME_PCM16 = 0x02
FRAME_PING = 0x03
FRAME_PONG = 0x04
FRAME_OPUS = 0x06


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


def has_libopus():
    try:
        ctypes.CDLL('libopus.so.0')
        return True
    except OSError:
        return False


def missing_dependencies():
    missing = [tool for tool in ('pw-loopback', 'pacat', 'pactl') if not shutil.which(tool)]
    if not has_libopus():
        missing.append('libopus.so.0')
    return missing


def available():
    return not missing_dependencies()


def rms_level(pcm_s16le):
    """Return normalized RMS level in [0.0, 1.0] for mono s16le PCM."""
    count = len(pcm_s16le) // 2
    if count <= 0:
        return 0.0
    samples = array.array('h')
    samples.frombytes(pcm_s16le[:count * 2])
    total = sum(sample * sample for sample in samples)
    return min(1.0, math.sqrt(total / count) / 16384.0)


def _run_pactl(args, timeout=4):
    try:
        result = subprocess.run(
            ['pactl', *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=user_audio_env(),
        )
        return result.returncode, result.stdout or '', result.stderr or ''
    except (OSError, subprocess.TimeoutExpired):
        return 1, '', ''


def cleanup_stale():
    """Stop any orphaned pw-loopback or pacat owned by Remote Microphone."""
    if not shutil.which('pkill'):
        return
    for pattern in (f'pw-loopback.*node\\.name={SOURCE_NAME}( |\"|$)',
                    f'pacat.*--device={INTERNAL_SINK_NAME}( |$)'):
        try:
            subprocess.run(
                ['pkill', '-TERM', '-f', pattern],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass


def _source_exists(pactl, source_name):
    rc, sources, _ = pactl(['list', 'short', 'sources'], timeout=2)
    if rc != 0:
        return False
    for line in sources.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == source_name:
            return True
    return False


class OpusDecoder:
    """Bounded ctypes wrapper around libopus.so.0 for 48 kHz mono decoding."""

    def __init__(self, rate=RATE, channels=CHANNELS):
        if rate not in (8000, 12000, 16000, 24000, 48000) or channels not in (1, 2):
            raise ValueError('Unsupported Opus decoder configuration.')
        self.lib = ctypes.CDLL('libopus.so.0')
        self.channels = channels
        self._max_samples = FRAME_SAMPLES * 6  # up to 60 ms Opus frame
        err = ctypes.c_int(0)
        self.lib.opus_decoder_create.restype = ctypes.c_void_p
        self.lib.opus_decoder_create.argtypes = [
            ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int),
        ]
        self.lib.opus_decode.restype = ctypes.c_int
        self.lib.opus_decode.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        ]
        self.lib.opus_decoder_destroy.argtypes = [ctypes.c_void_p]
        self._decoder = self.lib.opus_decoder_create(rate, channels, ctypes.byref(err))
        if err.value != 0 or not self._decoder:
            raise RuntimeError('Could not initialize the Opus audio decoder.')
        self._pcm_buf = (ctypes.c_int16 * (self._max_samples * channels))()

    def decode(self, packet):
        if not self._decoder or not packet or len(packet) > MAX_FRAME_BYTES:
            return b''
        count = self.lib.opus_decode(
            self._decoder, packet, len(packet), self._pcm_buf, self._max_samples, 0,
        )
        if count <= 0:
            return b''
        return bytes(memoryview(self._pcm_buf)[:count * self.channels])

    def close(self):
        if self._decoder:
            self.lib.opus_decoder_destroy(self._decoder)
            self._decoder = None


class VirtualMicSession:
    """Expose a non-virtual PipeWire Audio/Source via pw-loopback and select it as input.

    Strictly manages ONLY the default audio input source: never reads, caches, or
    modifies the default output sink.
    """

    def __init__(self, *, name=SOURCE_NAME, description=SOURCE_DESCRIPTION,
                 pactl=None, popen=None, select_microphone=None, cleanup=True):
        self.name = name
        self.in_name = f'{name}_in'
        self.description = description
        self._pactl = pactl or _run_pactl
        self._popen = popen or subprocess.Popen
        self._select_microphone = select_microphone
        self._cleanup = cleanup
        self._loopback = None
        self._pacat = None
        self._orig_source = ''
        self.input_selected = False
        self._queue = queue.Queue(maxsize=MAX_QUEUE_FRAMES)
        self._stop = threading.Event()
        self._thread = None
        self._closed = False
        self.dropped_frames = 0
        self.written_frames = 0

    def start(self):
        if self._cleanup:
            cleanup_stale()
        rc_i, out_i, _ = self._pactl(['get-default-source'], timeout=3)
        current_source = out_i.strip() if rc_i == 0 else ''
        # Remember the previous input only if it is a different source.
        self._orig_source = current_source if (current_source and current_source != self.name) else ''
        env = user_audio_env()
        self._loopback = self._popen(
            [
                'pw-loopback',
                f'--capture-props=node.name={self.in_name} media.class=Audio/Sink '
                'node.virtual=true node.passive=true audio.channels=1 audio.position=[MONO]',
                f'--playback-props=node.name={self.name} media.class=Audio/Source '
                f'node.virtual=false device.class=sound device.icon-name=audio-input-microphone '
                f'node.description="{self.description}" audio.channels=1 audio.position=[MONO]',
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        # Wait boundedly for PipeWire to register the Audio/Source node.
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if self._loopback.poll() is not None:
                raise RuntimeError('Virtual microphone service exited unexpectedly.')
            if _source_exists(self._pactl, self.name):
                break
            time.sleep(0.1)
        self.input_selected = self._select_input_verified(self.name)
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._writer_loop, daemon=True, name='bcm-remote-mic-writer',
        )
        self._thread.start()

    def _apply_input(self, source_id):
        if callable(self._select_microphone):
            self._select_microphone(source_id)
            return True
        rc, _, _ = self._pactl(['set-default-source', source_id], timeout=3)
        return rc == 0

    def _select_input_verified(self, source_id):
        for attempt in range(SELECT_RETRIES):
            try:
                if self._apply_input(source_id):
                    rc, cur, _ = self._pactl(['get-default-source'], timeout=2)
                    if rc == 0 and cur.strip() == source_id:
                        return True
            except (OSError, ValueError, RuntimeError):
                pass
            if attempt + 1 < SELECT_RETRIES:
                time.sleep(SELECT_RETRY_DELAY)
        return False

    def _restore_previous_input(self):
        if not self._orig_source or not self.input_selected:
            return
        rc, cur, _ = self._pactl(['get-default-source'], timeout=2)
        if rc != 0 or cur.strip() != self.name:
            # User switched input manually while Remote Mic was active; respect it.
            return
        if not _source_exists(self._pactl, self._orig_source):
            # Previous input is no longer available; let OS audio policy decide.
            return
        try:
            self._apply_input(self._orig_source)
        except (OSError, ValueError, RuntimeError):
            pass

    def write(self, pcm_s16le):
        if self._closed or not pcm_s16le or (len(pcm_s16le) % 2):
            return
        try:
            self._queue.put_nowait(pcm_s16le)
        except queue.Full:
            # Drop oldest queued frame to keep latency bounded under congestion.
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            self.dropped_frames += 1
            try:
                self._queue.put_nowait(pcm_s16le)
            except queue.Full:
                pass

    def _writer_loop(self):
        env = user_audio_env()
        while not self._stop.is_set():
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if item is None:
                break
            if self._pacat is None or self._pacat.poll() is not None:
                try:
                    self._pacat = self._popen(
                        [
                            'pacat',
                            f'--device={self.in_name}',
                            f'--rate={RATE}',
                            '--channels=1',
                            '--format=s16le',
                            f'--latency-msec={CAPTURE_LATENCY_MS}',
                            '--client-name=bcm-remote-mic',
                        ],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        env=env,
                    )
                except OSError:
                    continue
            try:
                if self._pacat.stdin is not None:
                    self._pacat.stdin.write(item)
                    self._pacat.stdin.flush()
                    self.written_frames += 1
            except (BrokenPipeError, OSError):
                self._stop_process(self._pacat, close_stdin=True)
                self._pacat = None
        self._stop_process(self._pacat, close_stdin=True)
        self._pacat = None

    @staticmethod
    def _stop_process(proc, *, close_stdin=False):
        if proc is None:
            return
        try:
            if close_stdin and proc.stdin is not None:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=1.0)
        except OSError:
            pass

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._stop.set()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
        self._stop_process(self._pacat, close_stdin=True)
        self._pacat = None
        self._restore_previous_input()
        self._stop_process(self._loopback)
        self._loopback = None
