"""Tests for the shared Remote Microphone backend, WebSocket endpoint, and version ordering."""
from __future__ import annotations

import base64
import ctypes
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'sources'
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import release_manager  # noqa: E402
import remote_access  # noqa: E402
import remote_mic  # noqa: E402


class RemoteMicVersionTests(unittest.TestCase):
    def test_experimental_subtag_version_ordering(self):
        self.assertEqual(release_manager.version_channel('1.6.7-experimental.3-mic-test.1'), 'experimental')
        self.assertEqual(release_manager.version_tuple('1.6.7-experimental.3-mic-test.1'), (1, 6, 7))
        self.assertLess(
            release_manager.version_order('1.6.7-experimental.3'),
            release_manager.version_order('1.6.7-experimental.3-mic-test.1'),
        )
        self.assertLess(
            release_manager.version_order('1.6.7-experimental.3-mic-test.1'),
            release_manager.version_order('1.6.7-experimental.4'),
        )
        self.assertLess(
            release_manager.version_order('1.6.7-experimental.3-mic-test.1'),
            release_manager.version_order('1.6.7'),
        )

    def test_scope_registered_as_sensitive(self):
        self.assertIn(remote_mic.SCOPE, remote_access.PAIR_SCOPES)
        self.assertIn(remote_mic.SCOPE, remote_access.SENSITIVE_SCOPES)


class RemoteMicBackendTests(unittest.TestCase):
    def test_rms_level(self):
        self.assertEqual(remote_mic.rms_level(b''), 0.0)
        loud = struct.pack('<4h', 16384, -16384, 16384, -16384)
        self.assertAlmostEqual(remote_mic.rms_level(loud), 1.0, places=3)

    def test_opus_decoder_roundtrip_or_invalid_handling(self):
        if not remote_mic.has_libopus():
            self.skipTest('libopus.so.0 not installed')
        dec = remote_mic.OpusDecoder()
        try:
            # Oversized packet is safely rejected without crashing.
            self.assertEqual(dec.decode(b'\x00' * (remote_mic.MAX_FRAME_BYTES + 1)), b'')
            # Empty packet is rejected.
            self.assertEqual(dec.decode(b''), b'')
            # Encode a valid 10ms mono frame using libopus directly and decode it.
            lib = ctypes.CDLL('libopus.so.0')
            err = ctypes.c_int(0)
            lib.opus_encoder_create.restype = ctypes.c_void_p
            lib.opus_encoder_create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
            lib.opus_encode.restype = ctypes.c_int
            lib.opus_encode.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
            lib.opus_encoder_destroy.argtypes = [ctypes.c_void_p]
            enc = lib.opus_encoder_create(remote_mic.RATE, 1, 2051, ctypes.byref(err))
            self.assertEqual(err.value, 0)
            try:
                pcm_in = struct.pack('<' + 'h' * remote_mic.FRAME_SAMPLES, *([1000] * remote_mic.FRAME_SAMPLES))
                out = ctypes.create_string_buffer(2000)
                n = lib.opus_encode(enc, pcm_in, remote_mic.FRAME_SAMPLES, out, len(out))
                self.assertGreater(n, 0)
                pcm_out = dec.decode(out.raw[:n])
                self.assertEqual(len(pcm_out), remote_mic.FRAME_SAMPLES * 2)
            finally:
                lib.opus_encoder_destroy(enc)
        finally:
            dec.close()

    def test_virtual_mic_session_preserves_defaults_and_bounds_queue(self):
        calls = []

        def fake_pactl(args, timeout=4):
            calls.append(list(args))
            if args == ['get-default-sink']:
                return 0, 'orig-sink\n', ''
            if args == ['get-default-source']:
                return 0, 'orig-source\n', ''
            if args == ['list', 'short', 'sources']:
                return 0, f'123\t{remote_mic.SOURCE_NAME}\tPipeWire\n', ''
            return 0, '', ''

        fake_proc = MagicMock()
        fake_proc.poll.return_value = None
        fake_proc.stdin = MagicMock()
        popen = MagicMock(return_value=fake_proc)

        session = remote_mic.VirtualMicSession(pactl=fake_pactl, popen=popen, cleanup=False)
        session.start()
        try:
            # Verify pw-loopback was invoked with node.virtual=false for KDE visibility
            argv = popen.call_args_list[0].args[0]
            self.assertEqual(argv[0], 'pw-loopback')
            self.assertIn('node.virtual=false', argv[2])
            self.assertIn('node.virtual=true', argv[1])
            self.assertIn(remote_mic.SOURCE_DESCRIPTION, argv[2])
            # Overflow bounded queue -> drops oldest frames cleanly
            frame = b'\x00' * 960
            for _ in range(remote_mic.MAX_QUEUE_FRAMES + 20):
                session.write(frame)
            self.assertGreater(session.dropped_frames, 0)
        finally:
            session.close()
        self.assertTrue(fake_proc.terminate.called)

    def test_virtual_mic_restores_default_if_shifted(self):
        restored = []
        sink_reads = 0

        def fake_pactl(args, timeout=4):
            nonlocal sink_reads
            if args == ['get-default-sink']:
                sink_reads += 1
                return 0, ('orig-sink\n' if sink_reads == 1 else 'shifted-sink\n'), ''
            if args == ['get-default-source']:
                return 0, 'orig-source\n', ''
            if args == ['set-default-sink', 'orig-sink']:
                restored.append('sink')
                return 0, '', ''
            if args == ['list', 'short', 'sources']:
                return 0, f'123\t{remote_mic.SOURCE_NAME}\tPipeWire\n', ''
            return 0, '', ''

        fake_proc = MagicMock()
        fake_proc.poll.return_value = None
        fake_proc.stdin = MagicMock()
        session = remote_mic.VirtualMicSession(pactl=fake_pactl, popen=MagicMock(return_value=fake_proc), cleanup=False)
        session.start()
        session.close()
        self.assertIn('sink', restored)


if __name__ == '__main__':
    unittest.main()
