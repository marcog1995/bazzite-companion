"""Tests for the shared Remote Microphone backend, input auto-selection, and version ordering."""
from __future__ import annotations

import ctypes
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'sources'
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import release_manager  # noqa: E402
import remote_access  # noqa: E402
import remote_mic  # noqa: E402


class RemoteMicVersionTests(unittest.TestCase):
    def test_experimental_subtag_version_ordering(self):
        self.assertEqual(release_manager.version_channel('1.6.7-experimental.3-mic-test.2'), 'experimental')
        self.assertEqual(release_manager.version_channel('1.6.7-experimental.3-antigravity.1'), 'experimental')
        self.assertEqual(release_manager.version_channel('1.6.7-experimental.3-antigravity.4'), 'experimental')
        self.assertEqual(release_manager.version_tuple('1.6.7-experimental.3-antigravity.4'), (1, 6, 7))
        order = [
            '1.6.7-experimental.3',
            '1.6.7-experimental.3-mic-test.1',
            '1.6.7-experimental.3-mic-test.2',
            '1.6.7-experimental.3-antigravity.1',
            '1.6.7-experimental.3-antigravity.2',
            '1.6.7-experimental.3-antigravity.3',
            '1.6.7-experimental.3-antigravity.4',
            '1.6.7-experimental.4',
            '1.6.7',
        ]
        self.assertEqual(sorted(order, key=release_manager.version_order), order)

    def test_pwa_version_ranking_and_compact_svg_guard(self):
        sw = (ROOT / 'remote' / 'public' / 'sw.js').read_text(encoding='utf-8')
        upd = (ROOT / 'remote' / 'public' / 'app-update.js').read_text(encoding='utf-8')
        comp = (ROOT / 'remote' / 'public' / 'companion.js').read_text(encoding='utf-8')
        self.assertIn("'mic-test': 1, 'antigravity': 2", sw)
        self.assertIn("'mic-test': 1, 'antigravity': 2", upd)
        self.assertIn("ranked:true", upd)
        self.assertIn("event.data?.type === 'bcm-update-version'", sw)
        self.assertIn("glyph instanceof Node", comp)
        self.assertIn("const rowToggle=(!quick&&kind!=='launch')?activation(item,op):null;", comp)

    def test_scope_registered_as_sensitive(self):
        self.assertIn(remote_mic.SCOPE, remote_access.PAIR_SCOPES)
        self.assertIn(remote_mic.SCOPE, remote_access.SENSITIVE_SCOPES)

    def test_visible_source_description_renamed(self):
        self.assertEqual(remote_mic.SOURCE_DESCRIPTION, 'BC Remote Mic')
        self.assertEqual(remote_mic.SOURCE_NAME, 'bcm_remote_mic')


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
            self.assertEqual(dec.decode(b'\x00' * (remote_mic.MAX_FRAME_BYTES + 1)), b'')
            self.assertEqual(dec.decode(b''), b'')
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

    def _make_fake_proc(self):
        proc = MagicMock()
        proc.poll.return_value = None
        proc.stdin = MagicMock()
        return proc

    def test_auto_selects_input_and_restores_previous_never_touching_sink(self):
        current_source = 'orig-mic'
        selected = []
        sink_calls = []

        def fake_pactl(args, timeout=4):
            if 'sink' in args[0]:
                sink_calls.append(list(args))
            if args == ['get-default-source']:
                return 0, current_source + '\n', ''
            if args == ['list', 'short', 'sources']:
                return 0, f'1\torig-mic\tPipeWire\n2\t{remote_mic.SOURCE_NAME}\tPipeWire\n', ''
            return 0, '', ''

        def fake_select(source_id):
            nonlocal current_source
            selected.append(source_id)
            current_source = source_id

        proc = self._make_fake_proc()
        popen = MagicMock(return_value=proc)
        session = remote_mic.VirtualMicSession(
            pactl=fake_pactl, popen=popen, select_microphone=fake_select, cleanup=False,
        )
        session.start()
        try:
            argv = popen.call_args_list[0].args[0]
            self.assertEqual(argv[0], 'pw-loopback')
            self.assertIn('node.virtual=false', argv[2])
            self.assertIn('node.virtual=true', argv[1])
            self.assertIn('node.description="BC Remote Mic"', argv[2])
            self.assertTrue(session.input_selected)
            self.assertEqual(current_source, remote_mic.SOURCE_NAME)
            # Overflow bounded queue -> drops oldest frames cleanly
            frame = b'\x00' * 960
            for _ in range(remote_mic.MAX_QUEUE_FRAMES + 20):
                session.write(frame)
            self.assertGreater(session.dropped_frames, 0)
        finally:
            session.close()
        self.assertEqual(selected, [remote_mic.SOURCE_NAME, 'orig-mic'])
        self.assertEqual(current_source, 'orig-mic')
        self.assertEqual(sink_calls, [], 'VirtualMicSession must NEVER touch output sinks')

    def test_respects_manual_input_change_on_close(self):
        current_source = 'orig-mic'
        selected = []

        def fake_pactl(args, timeout=4):
            if args == ['get-default-source']:
                return 0, current_source + '\n', ''
            if args == ['list', 'short', 'sources']:
                return 0, f'1\torig-mic\tPipeWire\n2\tuser-usb-mic\tPipeWire\n3\t{remote_mic.SOURCE_NAME}\tPipeWire\n', ''
            return 0, '', ''

        def fake_select(source_id):
            nonlocal current_source
            selected.append(source_id)
            current_source = source_id

        session = remote_mic.VirtualMicSession(
            pactl=fake_pactl, popen=MagicMock(return_value=self._make_fake_proc()),
            select_microphone=fake_select, cleanup=False,
        )
        session.start()
        # User manually switches to another mic while Remote Mic is active
        current_source = 'user-usb-mic'
        session.close()
        self.assertEqual(selected, [remote_mic.SOURCE_NAME])
        self.assertEqual(current_source, 'user-usb-mic')

    def test_skips_restore_if_previous_input_disappeared(self):
        current_source = 'bt-headset-mic'
        selected = []
        bt_present = True

        def fake_pactl(args, timeout=4):
            if args == ['get-default-source']:
                return 0, current_source + '\n', ''
            if args == ['list', 'short', 'sources']:
                rows = [f'2\t{remote_mic.SOURCE_NAME}\tPipeWire']
                if bt_present:
                    rows.append('1\tbt-headset-mic\tPipeWire')
                return 0, '\n'.join(rows) + '\n', ''
            return 0, '', ''

        def fake_select(source_id):
            nonlocal current_source
            selected.append(source_id)
            current_source = source_id

        session = remote_mic.VirtualMicSession(
            pactl=fake_pactl, popen=MagicMock(return_value=self._make_fake_proc()),
            select_microphone=fake_select, cleanup=False,
        )
        session.start()
        bt_present = False
        session.close()
        self.assertEqual(selected, [remote_mic.SOURCE_NAME])

    def test_delayed_source_availability_retries(self):
        current_source = 'orig-mic'
        calls = 0

        def fake_pactl(args, timeout=4):
            if args == ['get-default-source']:
                return 0, current_source + '\n', ''
            if args == ['list', 'short', 'sources']:
                return 0, f'1\torig-mic\tPipeWire\n2\t{remote_mic.SOURCE_NAME}\tPipeWire\n', ''
            return 0, '', ''

        def flaky_select(source_id):
            nonlocal calls, current_source
            calls += 1
            if calls < 2:
                raise ValueError('Not ready yet')
            current_source = source_id

        session = remote_mic.VirtualMicSession(
            pactl=fake_pactl, popen=MagicMock(return_value=self._make_fake_proc()),
            select_microphone=flaky_select, cleanup=False,
        )
        session.start()
        try:
            self.assertTrue(session.input_selected)
            self.assertEqual(calls, 2)
        finally:
            session.close()


if __name__ == '__main__':
    unittest.main()
