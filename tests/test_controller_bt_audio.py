"""Clean-room tests for Bluetooth DualSense headphone audio support."""

import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sources'))
import controller_bt_audio as audio


def make_hidraw(root, name, *, bus='0005', vendor='0000054C', product='00000CE6',
                mac='AA:BB:CC:DD:EE:01', hid_name='Sony DualSense Wireless Controller'):
    entry = root / 'class' / 'hidraw' / name
    uevent = entry / 'device' / 'uevent'
    uevent.parent.mkdir(parents=True, exist_ok=True)
    uevent.write_text(
        f'HID_ID={bus}:{vendor}:{product}\n'
        f'HID_UNIQ={mac}\n'
        f'HID_NAME={hid_name}\n',
        encoding='utf-8',
    )
    return entry


def pipewire_available():
    if not (shutil.which('pactl') and shutil.which('parec') and shutil.which('pacat')):
        return False
    try:
        result = subprocess.run(['pactl', 'info'], capture_output=True, text=True, timeout=3)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class ProtocolTests(unittest.TestCase):
    def test_headphone_report_has_expected_flags_volume_route_and_crc(self):
        for seq in (0, 1, 7, 15, 23):
            with self.subTest(seq=seq):
                packet = audio.build_audio_config_report(seq,output_target='jack')
                self.assertEqual(len(packet), 78)
                self.assertEqual(packet[0], 0x31)
                self.assertEqual(packet[1], (seq << 4) & 0xF0)
                self.assertEqual(packet[2], 0x10)
                self.assertEqual(packet[3], 0xB0)
                self.assertEqual(packet[4], 0x80)
                self.assertEqual(packet[7], audio.HEADPHONE_HARDWARE_VOLUME)
                self.assertEqual(packet[10], 0x00)
                self.assertEqual(packet[5:7], b'\x00\x00')
                self.assertEqual(packet[8:10], b'\x00\x00')
                self.assertEqual(packet[11:74], b'\x00' * 63)
                expected = zlib.crc32(b'\xA2' + packet[:74]) & 0xFFFFFFFF
                self.assertEqual(struct.unpack_from('<I', packet, 74)[0], expected)
                self.assertEqual(audio.crc32_seeded(packet[:74]), expected)

    def test_audio_config_report_supports_jack_speaker_and_off(self):
        jack = audio.build_audio_config_report(2, output_target='jack')
        self.assertEqual(len(jack), 78)
        self.assertEqual(jack[0], 0x31)
        self.assertEqual(jack[1], 0x20)
        self.assertEqual(jack[2], 0x10)
        self.assertEqual(jack[3], 0xB0)
        self.assertEqual(jack[4], 0x80)
        self.assertEqual(jack[7], audio.HEADPHONE_HARDWARE_VOLUME)
        self.assertEqual(jack[8], 0x00)
        self.assertEqual(jack[10], audio.AUDIO_CONTROL_OUTPUT_JACK)
        self.assertEqual(jack[40], 0x00)
        self.assertEqual(struct.unpack_from('<I', jack, 74)[0], audio.crc32_seeded(jack[:74]))

        speaker = audio.build_audio_config_report(3, output_target='speaker')
        self.assertEqual(len(speaker), 78)
        self.assertEqual(speaker[0], 0x31)
        self.assertEqual(speaker[1], 0x30)
        self.assertEqual(speaker[3], 0xB0)
        self.assertEqual(speaker[4], 0x80)
        self.assertEqual(speaker[7], 0x00)
        self.assertEqual(speaker[8], audio.SPEAKER_HARDWARE_VOLUME)
        self.assertEqual(speaker[10], audio.AUDIO_CONTROL_OUTPUT_SPEAKER)
        self.assertEqual(speaker[40], audio.SPEAKER_PRE_GAIN)
        self.assertEqual(struct.unpack_from('<I', speaker, 74)[0], audio.crc32_seeded(speaker[:74]))

        off = audio.build_audio_config_report(4, output_target='off')
        self.assertEqual(off[7], 0x00)
        self.assertEqual(off[8], 0x00)
        self.assertEqual(off[10], audio.AUDIO_CONTROL_OUTPUT_JACK)
        self.assertEqual(off[40], 0x00)
        self.assertEqual(struct.unpack_from('<I', off, 74)[0], audio.crc32_seeded(off[:74]))

        with self.assertRaises(ValueError):
            audio.build_audio_config_report(0, output_target='hdmi')

    def test_parse_jack_status_reads_0x31_status1_flags(self):
        report = bytearray(78)
        report[0] = 0x31
        report[1] = 0x01
        report[55] = audio.DS_STATUS1_HP_DETECT
        self.assertEqual(audio.parse_jack_status(report), {'headphone': True})
        report[55] = 0x00
        self.assertEqual(audio.parse_jack_status(report), {'headphone': False})
        report[1] = 0x02  # non-gamepad tag
        self.assertIsNone(audio.parse_jack_status(report))
        report[0] = 0x01
        report[1] = 0x01
        self.assertIsNone(audio.parse_jack_status(report))
        self.assertIsNone(audio.parse_jack_status(b'\x31' * 20))
        self.assertIsNone(audio.parse_jack_status(None))

    def test_mix_pcm_for_speaker_downmixes_and_applies_gain_without_clipping(self):
        left_only = struct.pack('<' + str(480 * 2) + 'h',
                                *[val for _ in range(480) for val in (20000, 0)])
        mixed = audio.mix_pcm_for_speaker(left_only, gain=0.75)
        self.assertEqual(len(mixed), 1920)
        samples = struct.unpack('<' + str(480 * 2) + 'h', mixed)
        self.assertEqual(samples[0], 7500)
        self.assertEqual(samples[1], 7500)

        hot = struct.pack('<' + str(480 * 2) + 'h',
                          *[val for _ in range(480) for val in (32767, 32767)])
        hot_mixed = audio.mix_pcm_for_speaker(hot, gain=2.0)
        hot_samples = struct.unpack('<' + str(480 * 2) + 'h', hot_mixed)
        self.assertEqual(hot_samples[0], 32767)
        self.assertEqual(hot_samples[1], 32767)

        with self.assertRaisesRegex(ValueError, '1920'):
            audio.mix_pcm_for_speaker(b'\x00' * 100)

    def test_audio_report_has_no_mic_duplex_and_stereo_jack_lane(self):
        frame = bytes(range(200))
        packet = audio.build_audio_report(5, 17, frame)
        self.assertEqual(len(packet), 334)
        self.assertEqual(packet[0], 0x35)
        self.assertEqual(packet[1], (5 << 4) & 0xF0)
        # Sub-packet 0x11: header 0x91 = (0x80 | 0x11), length 0x07, mask 0xFE (bit 0 cleared = mic off)
        self.assertEqual(packet[2:11], bytes((0x91, 0x07, 0xFE, 0, 0, 0, 0, 0xFF, 17)))
        self.assertEqual(packet[2] & 0x3F, 0x11)
        self.assertTrue(packet[2] & 0x80)
        self.assertFalse(packet[4] & 0x01)  # mic duplex OFF clears bit 0
        # Sub-packet 0x16: header 0x96 = (0x80 | 0x16), length 0xC8 (200 bytes Opus CBR frame)
        self.assertEqual(packet[11:13], b'\x96\xC8')
        self.assertEqual(packet[11] & 0x3F, 0x16)
        self.assertTrue(packet[11] & 0x80)
        self.assertEqual(packet[13:213], frame)
        self.assertEqual(packet[213:330], b'\x00' * 117)
        expected = zlib.crc32(b'\xA2' + packet[:330]) & 0xFFFFFFFF
        self.assertEqual(struct.unpack_from('<I', packet, 330)[0], expected)
        self.assertEqual(audio.crc32_seeded(packet[:330]), expected)
        with self.assertRaisesRegex(ValueError, 'exactly 200'):
            audio.build_audio_report(0, 0, b'x' * 199)

    def test_live_libopus_encoder_produces_exact_200_byte_cbr_frames(self):
        pcm = struct.pack(
            '<' + str(480 * 2) + 'h',
            *[int(8000 * math.sin(2 * math.pi * 440 * index / 48000))
              for index in range(480) for _channel in range(2)],
        )
        with audio.OpusEncoder() as encoder:
            first = encoder.encode(pcm)
            second = encoder.encode(bytes(1920))
        self.assertEqual(len(first), 200)
        self.assertEqual(len(second), 200)
        self.assertNotEqual(first, second)
        with self.assertRaisesRegex(ValueError, '1920'):
            audio.OpusEncoder().encode(b'bad')


class HardwareDiscoveryTests(unittest.TestCase):
    def test_hotplug_invalidates_cached_hid_descriptors(self):
        with tempfile.TemporaryDirectory() as work, patch.object(audio,'SYSFS_ROOT',Path(work)), \
                patch.object(audio,'_read_uevent',wraps=audio._read_uevent) as read:
            entry = make_hidraw(Path(work),'hidraw0')
            discover = audio.service_discovery()
            for _ in range(5):
                self.assertEqual(len(discover()),1)
            self.assertEqual(read.call_count,1)
            entry.rename(entry.parent/'removed')
            self.assertEqual(discover(),[])
            make_hidraw(Path(work),'hidraw0',mac='AA:BB:CC:DD:EE:02')
            self.assertTrue(discover()[0]['mac'].endswith('02'))

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.sysfs = self.base / 'sys'
        self.dev = self.base / 'dev'
        self.dev.mkdir()

    def test_discovers_only_bluetooth_dualsense_and_edge_hidraw_nodes(self):
        make_hidraw(self.sysfs, 'hidraw0', product='00000CE6',
                    mac='AA:BB:CC:DD:EE:01', hid_name='Sony DualSense Wireless Controller')
        make_hidraw(self.sysfs, 'hidraw1', bus='0003', product='00000CE6',
                    mac='AA:BB:CC:DD:EE:02')
        make_hidraw(self.sysfs, 'hidraw2', product='000005C4',
                    mac='AA:BB:CC:DD:EE:03', hid_name='DualShock 4')
        make_hidraw(self.sysfs, 'hidraw3', product='00000DF2',
                    mac='AA:BB:CC:DD:EE:04', hid_name='DualSense Edge Wireless Controller')
        for index in range(4):
            (self.dev / f'hidraw{index}').write_text('', encoding='utf-8')
        devices = audio.discover_devices(self.sysfs, self.dev)
        self.assertEqual([device['hidraw'] for device in devices], ['hidraw0', 'hidraw3'])
        self.assertEqual(devices[0]['product'], '0ce6')
        self.assertEqual(devices[0]['model'], 'DualSense')
        self.assertEqual(devices[0]['mac'], 'aa:bb:cc:dd:ee:01')
        self.assertEqual(devices[0]['sink_name'], 'bcm_dualsense_bt_aabbccddee01')
        self.assertEqual(devices[0]['description'],
                         'DualSense Wireless Controller (Bluetooth Headphones)')
        self.assertEqual(devices[0]['node'], str(self.dev / 'hidraw0'))
        self.assertEqual(devices[1]['product'], '0df2')
        self.assertEqual(devices[1]['description'],
                         'DualSense Edge Wireless Controller (Bluetooth Headphones)')

    def test_matches_controller_identity_by_bluetooth_mac(self):
        make_hidraw(self.sysfs, 'hidraw7', product='00000DF2', mac='01:02:03:04:05:06')
        (self.dev / 'hidraw7').write_text('', encoding='utf-8')
        devices = audio.discover_devices(self.sysfs, self.dev)
        matched = audio.match_device(
            devices, '/org/bluez/hci0/dev_01_02_03_04_05_06', product='0df2')
        self.assertIsNotNone(matched)
        self.assertEqual(matched['hidraw'], 'hidraw7')
        self.assertIsNone(audio.match_device(devices, '01:02:03:04:05:07'))
        self.assertIsNone(audio.match_device(devices, '01:02:03:04:05:06', product='0ce6'))
        self.assertEqual(audio.normalize_mac('01_02_03_04_05_06'), '01:02:03:04:05:06')
        self.assertEqual(audio.mac_addresses('dev_01_02_03_04_05_06'),
                         {'01:02:03:04:05:06'})

    def test_prerequisite_checks_report_exact_plain_english_reasons(self):
        make_hidraw(self.sysfs, 'hidraw0', mac='AA:BB:CC:DD:EE:01')
        node = self.dev / 'hidraw0'
        node.write_text('', encoding='utf-8')
        device = audio.discover_devices(self.sysfs, self.dev)[0]
        tools = {'pactl': '/usr/bin/pactl', 'parec': '/usr/bin/parec',
                 'systemd-run': '/usr/bin/systemd-run'}
        ok, reason = audio.check_prerequisites(
            device, which=lambda name: tools.get(name), access=lambda path, mode: True,
            opus_loader=lambda: object())
        self.assertTrue(ok)
        self.assertEqual(reason, '')
        ok, reason = audio.check_prerequisites(
            device, which=lambda name: tools.get(name), access=lambda path, mode: False,
            opus_loader=lambda: object())
        self.assertFalse(ok)
        self.assertIn('not writable', reason)
        ok, reason = audio.check_prerequisites(
            device, which=lambda name: tools.get(name), access=lambda path, mode: True,
            opus_loader=lambda: (_ for _ in ()).throw(OSError('missing')))
        self.assertFalse(ok)
        self.assertIn('libopus.so.0', reason)
        for missing, fragment in (('pactl', 'pactl'), ('parec', 'parec'),
                                  ('systemd-run', 'systemd-run')):
            with self.subTest(missing=missing):
                subset = dict(tools)
                subset.pop(missing)
                ok, reason = audio.check_prerequisites(
                    device, which=lambda name, values=subset: values.get(name),
                    access=lambda path, mode: True, opus_loader=lambda: object())
                self.assertFalse(ok)
                self.assertIn(fragment, reason)
        node.unlink()
        ok, reason = audio.check_prerequisites(
            device, which=lambda name: tools.get(name), access=lambda path, mode: True,
            opus_loader=lambda: object())
        self.assertFalse(ok)
        self.assertIn('unavailable', reason)


class SinkTests(unittest.TestCase):
    def test_null_sink_preserves_default_sink_and_uses_monitor_volume_properties(self):
        sink = 'bcm_dualsense_bt_aabbccddee01'
        description = audio.SUPPORTED[('054c', '0ce6')]['description']
        calls = []
        state = {'loaded': False, 'default': 'alsa_output.analog-stereo', 'module': None}

        def pactl(args, timeout=4):
            calls.append(list(args))
            if args == ['get-default-sink']:
                return 0, state['default'] + '\n', ''
            if args[:2] == ['load-module', 'module-null-sink']:
                state['loaded'] = True
                state['module'] = '501'
                state['default'] = sink  # simulate a desktop switching default on hotplug
                return 0, '501\n', ''
            if args[:1] == ['set-default-sink']:
                if args[1] == 'alsa_output.analog-stereo':
                    state['default'] = args[1]
                    return 0, '', ''
                return 1, '', 'No such sink'
            if args[:1] == ['unload-module']:
                state['loaded'] = False
                return 0, '', ''
            return 1, '', 'Unexpected pactl arguments'

        result = audio.load_null_sink(sink, description, pactl=pactl)
        self.assertEqual(result['module'], '501')
        self.assertTrue(result['restored_default'])
        self.assertEqual(state['default'], 'alsa_output.analog-stereo')
        load = next(call for call in calls if call[:2] == ['load-module', 'module-null-sink'])
        properties = next(part for part in load if part.startswith('sink_properties='))
        self.assertIn('device.icon_name=input-gaming', properties)
        self.assertIn('media.class=Audio/Sink', properties)
        self.assertIn('monitor.channel-volumes=true', properties)
        self.assertIn('DualSense\\ Wireless\\ Controller\\ \\(Bluetooth\\ Headphones\\)', properties)
        self.assertIn(['set-default-sink', 'alsa_output.analog-stereo'], calls)
        self.assertTrue(audio.unload_module('501', pactl=pactl))

    def test_null_sink_does_not_change_default_when_pipewire_keeps_it(self):
        calls = []

        def pactl(args, timeout=4):
            calls.append(list(args))
            if args == ['get-default-sink']:
                return 0, 'alsa_output.analog-stereo\n', ''
            if args[:2] == ['load-module', 'module-null-sink']:
                return 0, '777\n', ''
            return 1, '', 'Unexpected pactl arguments'

        result = audio.load_null_sink(
            'bcm_dualsense_bt_0df201020304',
            'DualSense Edge Wireless Controller (Bluetooth Headphones)', pactl=pactl)
        self.assertEqual(result['module'], '777')
        self.assertFalse(result['restored_default'])
        self.assertFalse(any(call[:1] == ['set-default-sink'] for call in calls))

    def test_cleanup_unloads_only_managed_stale_null_sink_modules(self):
        modules = (
            '101\tmodule-null-sink\tsink_name=bcm_dualsense_bt_aabbccddee01 '
            'sink_properties=device.description=Fixture\n'
            '102\tmodule-null-sink\tsink_name=other_sink\n'
            '103\tmodule-echo-cancel\tsink_name=bcm_dualsense_bt_ignored\n'
            '104\tmodule-null-sink\tsink_name=bcm_dualsense_bt_001122334455\n'
            '105\tmodule-pipe-source\tsource_name=bcm_dualsense_bt_mic_aabbccddee01\n'
            '106\tmodule-pipe-source\tsource_name=other_mic\n'
        )
        calls = []

        def pactl(args, timeout=4):
            calls.append(list(args))
            if args == ['list', 'short', 'modules']:
                return 0, modules, ''
            if args[:1] == ['unload-module']:
                return 0, '', ''
            return 1, '', 'Unexpected'

        removed = audio.cleanup_stale_modules(pactl=pactl)
        self.assertEqual(removed, ['101', '104', '105'])
        self.assertEqual([call for call in calls if call[0] == 'unload-module'],
                         [['unload-module', '101'], ['unload-module', '104'], ['unload-module', '105']])

class BridgeLogicTests(unittest.TestCase):
    class FakeEncoder:
        def __init__(self):
            self.closed = False

        def encode(self, pcm):
            self.closed = False
            return bytes([0x5A]) * 200

        def close(self):
            self.closed = True

    def make_bridge(self, packets):
        device = {
            'node': '/dev/null', 'sink_name': 'bcm_dualsense_bt_aabbccddee01',
            'description': 'DualSense Wireless Controller (Bluetooth Headphones)',
            'model': 'DualSense', 'product': '0ce6', 'mac': 'aa:bb:cc:dd:ee:01',
        }
        bridge = audio.AudioBridge(device, writer=packets.append,
                                   encoder_factory=self.FakeEncoder)
        bridge.encoder = self.FakeEncoder()
        bridge._last_headphone_sent = 0.0
        return bridge

    def test_silence_gate_stops_audio_reports_and_resends_routing_on_resume(self):
        packets = []
        bridge = self.make_bridge(packets)
        zero = b'\x00' * 1920
        tone = b'\x01' * 1920
        self.assertTrue(bridge.process_frame(tone, 0.0))
        self.assertEqual(packets[-1][0], 0x35)
        self.assertTrue(bridge.process_frame(zero, 0.1))
        self.assertTrue(bridge.process_frame(zero, 1.0))
        sent_before_gate = len(packets)
        self.assertFalse(bridge.process_frame(zero, 1.61))
        self.assertEqual(len(packets), sent_before_gate)
        self.assertFalse(bridge.process_frame(zero, 2.5))
        self.assertEqual(len(packets), sent_before_gate)
        self.assertTrue(bridge.process_frame(tone, 2.6))
        self.assertEqual([packet[0] for packet in packets[-2:]], [0x31, 0x35])
        self.assertFalse(bridge.silence_gate_active)
        self.assertTrue(bridge.process_frame(zero, 2.7))
        self.assertEqual(packets[-1][0], 0x35)

    def test_headphone_report_refreshes_periodically(self):
        packets = []
        bridge = self.make_bridge(packets)
        self.assertTrue(bridge.maybe_refresh_headphone(5.0))
        self.assertEqual(packets[-1][0], 0x31)
        sent = len(packets)
        self.assertFalse(bridge.maybe_refresh_headphone(9.9))
        self.assertEqual(len(packets), sent)
        self.assertTrue(bridge.maybe_refresh_headphone(10.0))
        self.assertEqual(packets[-1][0], 0x31)
        self.assertEqual(len(packets), sent + 1)

    def test_invalid_frame_size_is_rejected(self):
        bridge = self.make_bridge([])
        with self.assertRaisesRegex(ValueError, '1920'):
            bridge.process_frame(b'\x00' * 1919, 0.0)

    def test_hot_swap_output_target_and_auto_jack_detection(self):
        packets = []
        encoded_inputs = []

        class RecordingEncoder:
            def encode(self, pcm):
                encoded_inputs.append(pcm)
                return bytes([0x5A]) * 200

            def close(self):
                pass

        device = {
            'node': '/dev/null', 'sink_name': 'bcm_dualsense_bt_aabbccddee01',
            'description': 'DualSense Wireless Controller (Bluetooth Headphones)',
            'model': 'DualSense', 'product': '0ce6', 'mac': 'aa:bb:cc:dd:ee:01',
            'output_target': 'jack',
        }
        bridge = audio.AudioBridge(device, writer=packets.append,
                                   encoder_factory=RecordingEncoder)
        bridge.encoder = RecordingEncoder()
        stereo = struct.pack('<' + str(480 * 2) + 'h',
                             *[val for _ in range(480) for val in (16000, -4000)])

        self.assertTrue(bridge.process_frame(stereo, 0.0))
        self.assertEqual(packets[0][0], 0x31)
        self.assertEqual(packets[0][10], audio.AUDIO_CONTROL_OUTPUT_JACK)
        self.assertEqual(packets[1][0], 0x35)
        self.assertEqual(encoded_inputs[-1], stereo)

        # Hot-swap to built-in speaker without restarting.
        self.assertTrue(bridge.set_output_target('speaker'))
        self.assertTrue(bridge.process_frame(stereo, 0.01))
        self.assertEqual(packets[2][0], 0x31)
        self.assertEqual(packets[2][10], audio.AUDIO_CONTROL_OUTPUT_SPEAKER)
        self.assertEqual(packets[2][8], audio.SPEAKER_HARDWARE_VOLUME)
        self.assertEqual(packets[2][40], audio.SPEAKER_PRE_GAIN)
        self.assertEqual(packets[3][0], 0x35)
        self.assertEqual(packets[3][11], audio.AUDIO_SUBPACKET_SPEAKER)
        expected_speaker_pcm = audio.mix_pcm_for_speaker(stereo)
        self.assertEqual(encoded_inputs[-1], expected_speaker_pcm)

        # Switch to auto with jack unplugged -> speaker.
        unplugged = bytearray(78)
        unplugged[0] = 0x31
        unplugged[1] = 0x01
        unplugged[55] = 0x00
        bridge.update_jack_status(unplugged)
        bridge.set_output_target('auto')
        self.assertEqual(bridge.effective_output_target(), 'speaker')
        self.assertTrue(bridge.process_frame(stereo, 0.02))
        self.assertEqual(packets[-2][10], audio.AUDIO_CONTROL_OUTPUT_SPEAKER)

        # Plugging in 3.5 mm jack in auto mode flips routing to jack.
        plugged = bytearray(78)
        plugged[0] = 0x31
        plugged[1] = 0x01
        plugged[55] = audio.DS_STATUS1_HP_DETECT
        bridge.update_jack_status(plugged)
        self.assertEqual(bridge.effective_output_target(), 'jack')
        self.assertTrue(bridge.process_frame(stereo, 0.03))
        self.assertEqual(packets[-2][10], audio.AUDIO_CONTROL_OUTPUT_JACK)
        self.assertEqual(encoded_inputs[-1], stereo)

        # Off suppresses 0x35 streaming and sends muted 0x31 routing.
        bridge.set_output_target('off')
        self.assertFalse(bridge.process_frame(stereo, 0.04))
        self.assertEqual(packets[-1][0], 0x31)
        self.assertEqual(packets[-1][7], 0x00)
        self.assertEqual(packets[-1][8], 0x00)

    def test_start_pins_parec_to_dualsense_monitor(self):
        spawned = []

        class FakeProc:
            stdout = None

            def terminate(self):
                pass

            def wait(self, timeout=None):
                return 0

            def kill(self):
                pass

        def fake_popen(cmd, **kwargs):
            spawned.append(list(cmd))
            return FakeProc()

        def fake_pactl(args, timeout=4):
            if args == ['get-default-sink']:
                return 0, 'alsa_output.default\n', ''
            if args[:2] == ['load-module', 'module-null-sink']:
                return 0, '777\n', ''
            return 0, '', ''

        sink = 'bcm_dualsense_bt_aabbccddee01'
        device = {
            'node': '/dev/null', 'sink_name': sink,
            'description': 'DualSense Wireless Controller (Bluetooth Headphones)',
            'model': 'DualSense', 'product': '0ce6', 'mac': 'aa:bb:cc:dd:ee:01',
        }
        bridge = audio.AudioBridge(
            device, writer=lambda pkt: None, pactl=fake_pactl,
            popen=fake_popen, encoder_factory=self.FakeEncoder,
        )
        bridge.start()
        try:
            self.assertEqual(len(spawned), 1)
            cmd = spawned[0]
            self.assertIn(f'--device={sink}.monitor', cmd)
            self.assertIn('--client-name=bcm-controller-bt-audio', cmd)
            self.assertIn(f'--stream-name={sink}', cmd)
            self.assertIn('--property=node.dont-move=true', cmd)
            self.assertIn('--property=node.dont-reconnect=true', cmd)
            self.assertIn('--property=stream.dont-move=true', cmd)
        finally:
            bridge.stop()

class ServiceReconcileTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.base / 'home'
        self.script = self.base / 'controller_bt_audio.py'
        self.script.write_text('#!/usr/bin/env python3\n', encoding='utf-8')
        self.active = False
        self.calls = []

    def runner(self, args, **kwargs):
        self.calls.append(list(args))
        if args[:3] == ['systemctl', '--user', 'is-active']:
            return subprocess.CompletedProcess(args, 0 if self.active else 3, '', '')
        if args[:3] == ['systemctl', '--user', 'stop']:
            self.active = False
            return subprocess.CompletedProcess(args, 0, '', '')
        if args[:1] == ['systemd-run']:
            self.active = True
            return subprocess.CompletedProcess(args, 0, '', '')
        return subprocess.CompletedProcess(args, 1, '', 'unexpected')

    def test_starts_once_writes_private_state_and_stops_when_none_active(self):
        devices = [{'mac': 'aa:bb:cc:dd:ee:01', 'product': '0ce6'}]
        result = audio.reconcile_service(self.home, devices, runner=self.runner,
                                         script=self.script)
        self.assertTrue(result['started'])
        self.assertTrue(result['active'])
        path = audio.state_file(self.home)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(path.read_text()),
                         {'devices': [{'mac': 'aa:bb:cc:dd:ee:01', 'model': 'DualSense',
                                       'product': '0ce6'}]})
        launch = next(call for call in self.calls if call[0] == 'systemd-run')
        self.assertEqual(launch[:5], [
            'systemd-run', '--user', '--unit=bcm-controller-bt-audio.service',
            '--collect', '--quiet'])
        self.assertIn('UMask=0077', launch)
        self.assertIn('TimeoutStopSec=10s', launch)
        self.assertTrue(any(value.startswith('--setenv=XDG_RUNTIME_DIR=')
                            for value in launch))
        self.assertIn('--serve', launch)
        self.assertIn(str(path), launch)
        self.assertEqual(launch[-4:-2], [str(self.script), '--serve'])
        self.calls.clear()
        again = audio.reconcile_service(self.home, devices, runner=self.runner,
                                        script=self.script)
        self.assertFalse(again['started'])
        self.assertFalse(again['changed'])
        self.assertFalse(any(call[0] == 'systemd-run' for call in self.calls))
        self.calls.clear()
        stopped = audio.reconcile_service(self.home, [], runner=self.runner,
                                          script=self.script)
        self.assertTrue(stopped['stopped'])
        self.assertTrue(stopped['changed'])
        self.assertFalse(path.exists())
        self.assertFalse(self.active)
        self.calls.clear()
        idle = audio.reconcile_service(self.home, [], runner=self.runner,
                                       script=self.script)
        self.assertFalse(idle['changed'])
        self.assertFalse(any(call[0] == 'systemd-run' for call in self.calls))

    def test_cleanup_stops_service_removes_state_and_unloads_sinks(self):
        audio.reconcile_service(
            self.home, [{'mac': 'aa:bb:cc:dd:ee:01', 'product': '0df2'}],
            runner=self.runner, script=self.script)
        self.assertTrue(self.active)
        pactl_calls = []

        def pactl(args, timeout=4):
            pactl_calls.append(list(args))
            if args == ['list', 'short', 'modules']:
                return 0, ('201\tmodule-null-sink\tsink_name=bcm_dualsense_bt_aabbccddee01\n'
                           '202\tmodule-null-sink\tsink_name=unrelated\n'), ''
            if args[:1] == ['unload-module']:
                return 0, '', ''
            return 1, '', 'unexpected'

        self.assertTrue(audio.cleanup(self.home, runner=self.runner, pactl=pactl))
        self.assertFalse(self.active)
        self.assertFalse(audio.state_file(self.home).exists())
        self.assertIn(['unload-module', '201'], pactl_calls)
        self.assertNotIn(['unload-module', '202'], pactl_calls)

    def test_run_service_stops_bridge_on_disconnect_even_when_desired(self):
        state = audio.state_file(self.home)
        audio._write_private_json(state, {
            'devices': [{'mac': 'aa:bb:cc:dd:ee:01', 'product': '0ce6', 'model': 'DualSense'}],
        })
        events = []
        started = threading.Event()
        stopped = threading.Event()
        stop_service = threading.Event()
        present = {'value': True}

        class FakeBridge:
            def __init__(self, device, stop_event):
                self.device = device
                self.stop_event = stop_event

            def run(self):
                events.append(('start', self.device['node']))
                started.set()
                self.stop_event.wait(3.0)

            def stop(self):
                events.append(('stop', self.device['node']))
                stopped.set()

        def discover():
            if not present['value']:
                return []
            return [{
                'mac': 'aa:bb:cc:dd:ee:01', 'product': '0ce6', 'model': 'DualSense',
                'node': '/dev/hidraw9', 'sink_name': 'bcm_dualsense_bt_aabbccddee01',
                'description': audio.SUPPORTED[('054c','0ce6')]['description'],
            }]

        with patch.object(audio, 'check_prerequisites', return_value=(True, '')):
            worker = threading.Thread(
                target=audio.run_service, args=(state,),
                kwargs={
                    'stop_event': stop_service, 'discover': discover,
                    'bridge_factory': FakeBridge,
                    'pactl': lambda args, timeout=4: (0, '', ''),
                },
                daemon=True,
            )
            worker.start()
            self.assertTrue(started.wait(2.0))
            present['value'] = False
            self.assertTrue(stopped.wait(2.0))
            stop_service.set()
            worker.join(timeout=2.0)
        self.assertIn(('start', '/dev/hidraw9'), events)
        self.assertIn(('stop', '/dev/hidraw9'), events)

    def test_run_service_hot_reloads_output_target_without_restart(self):
        state = audio.state_file(self.home)
        audio._write_private_json(state, {
            'devices': [{'mac': 'aa:bb:cc:dd:ee:01', 'product': '0ce6',
                         'model': 'DualSense', 'output_target': 'jack'}],
        })
        events = []
        started = threading.Event()
        switched = threading.Event()
        stop_service = threading.Event()

        class FakeBridge:
            def __init__(self, device, stop_event):
                self.device = device
                self.stop_event = stop_event
                self.target = device.get('output_target')

            def set_output_target(self, target):
                if target != self.target:
                    self.target = target
                    events.append(('target', target))
                    switched.set()
                    return True
                return False

            def run(self):
                events.append(('start', self.target))
                started.set()
                self.stop_event.wait(3.0)

            def stop(self):
                events.append(('stop', self.target))

        def discover():
            return [{
                'mac': 'aa:bb:cc:dd:ee:01', 'product': '0ce6', 'model': 'DualSense',
                'node': '/dev/hidraw9', 'sink_name': 'bcm_dualsense_bt_aabbccddee01',
                'description': audio.SUPPORTED[('054c','0ce6')]['description'],
            }]

        with patch.object(audio, 'check_prerequisites', return_value=(True, '')):
            worker = threading.Thread(
                target=audio.run_service, args=(state,),
                kwargs={
                    'stop_event': stop_service, 'discover': discover,
                    'bridge_factory': FakeBridge,
                    'pactl': lambda args, timeout=4: (0, '', ''),
                },
                daemon=True,
            )
            worker.start()
            self.assertTrue(started.wait(2.0))
            audio._write_private_json(state, {
                'devices': [{'mac': 'aa:bb:cc:dd:ee:01', 'product': '0ce6',
                             'model': 'DualSense', 'output_target': 'speaker'}],
            })
            self.assertTrue(switched.wait(2.0))
            stop_service.set()
            worker.join(timeout=2.0)
        self.assertEqual([item for item in events if item[0] == 'start'], [('start', 'jack')])
        self.assertIn(('target', 'speaker'), events)
        self.assertEqual([item for item in events if item[0] == 'stop'], [('stop', 'speaker')])


@unittest.skipUnless(pipewire_available(), 'PipeWire/PulseAudio runtime is not available')
class LivePipeWireTests(unittest.TestCase):
    SINK = 'bcm_dualsense_bt_aabbccddeeff'
    DESCRIPTION = audio.SUPPORTED[('054c', '0df2')]['description']

    def test_parec_monitor_tracks_sink_volume_and_mute_on_pipewire(self):
        audio.cleanup_stale_modules()
        module = None
        try:
            loaded = audio.load_null_sink(self.SINK, self.DESCRIPTION)
            module = loaded['module']
            time.sleep(0.2)
            listed = subprocess.run(
                ['pactl', '--format=json', 'list', 'sinks'], capture_output=True,
                text=True, timeout=5, env=audio.user_audio_env())
            self.assertEqual(listed.returncode, 0, listed.stderr)
            sinks = json.loads(listed.stdout)
            sink = next(item for item in sinks if item.get('name') == self.SINK)
            self.assertEqual(sink.get('description'), self.DESCRIPTION)
            properties = sink.get('properties') or {}
            self.assertEqual(properties.get('device.icon_name'), 'input-gaming')
            self.assertEqual(properties.get('media.class'), 'Audio/Sink')
            self.assertEqual(properties.get('monitor.channel-volumes'), 'true')
            mono_samples = [
                int(9000 * math.sin(2 * math.pi * 440 * index / 48000))
                for index in range(48000)
            ]
            stereo_pcm = struct.pack('<' + str(48000 * 2) + 'h',
                                     *[value for sample in mono_samples
                                       for value in (sample, sample)])

            def measure(volume, mute):
                subprocess.run(['pactl', 'set-sink-volume', self.SINK, volume],
                               capture_output=True, timeout=5, env=audio.user_audio_env())
                subprocess.run(['pactl', 'set-sink-mute', self.SINK, mute],
                               capture_output=True, timeout=5, env=audio.user_audio_env())
                play = subprocess.Popen(
                    ['pacat', '--playback', f'--device={self.SINK}', '--rate=48000',
                     '--channels=2', '--format=s16le'], stdin=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, env=audio.user_audio_env())
                record = subprocess.Popen(
                    audio.build_parec_command(self.SINK),
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=audio.user_audio_env())
                def feed():
                    try:
                        for _ in range(3):
                            play.stdin.write(stereo_pcm)
                            play.stdin.flush()
                    except (BrokenPipeError, OSError):
                        pass
                feeder = threading.Thread(target=feed, daemon=True)
                feeder.start()
                try:
                    time.sleep(0.35)
                    so_res = subprocess.run(
                        ['pactl', '--format=json', 'list', 'source-outputs'],
                        capture_output=True, text=True, timeout=5, env=audio.user_audio_env())
                    src_res = subprocess.run(
                        ['pactl', '--format=json', 'list', 'sources'],
                        capture_output=True, text=True, timeout=5, env=audio.user_audio_env())
                    if so_res.returncode == 0 and src_res.returncode == 0:
                        sources = json.loads(src_res.stdout)
                        expected_src = next(
                            (s for s in sources if s.get('name') == f'{self.SINK}.monitor'), None)
                        self.assertIsNotNone(expected_src)
                        outputs = json.loads(so_res.stdout)
                        mine = next(
                            (o for o in outputs
                             if (o.get('properties') or {}).get('application.name') == 'bcm-controller-bt-audio'),
                            None)
                        self.assertIsNotNone(mine)
                        self.assertEqual(mine.get('source'), expected_src.get('index'))
                    data = record.stdout.read(90000)
                finally:
                    play.terminate()
                    record.terminate()
                    for process in (play, record):
                        try:
                            process.wait(timeout=1)
                        except (OSError, subprocess.TimeoutExpired):
                            process.kill()
                    for pipe in (play.stdin, record.stdout):
                        try:
                            pipe.close()
                        except (OSError, ValueError):
                            pass
                if not data:
                    return 0.0
                samples = struct.unpack('<' + str(len(data) // 2) + 'h',
                                        data[:len(data) // 2 * 2])
                return (sum(value * value for value in samples) / len(samples)) ** 0.5

            full = measure('100%', '0')
            quarter = measure('25%', '0')
            muted = measure('25%', '1')
            self.assertGreater(full, 100.0)
            self.assertGreater(full, quarter * 2.0)
            self.assertLess(muted, 1.0)
        finally:
            if module:
                audio.unload_module(module)
            audio.cleanup_stale_modules()



if __name__ == '__main__':
    unittest.main()
