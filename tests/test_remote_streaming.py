"""Regression tests for the local streaming lease and the optional component."""
from contextlib import contextmanager, nullcontext
from email.message import Message
from importlib import import_module
import io
from pathlib import Path

import sys
import tempfile
import time
import threading
import unittest
from unittest.mock import Mock, patch


def hardware_fixture(*, recommended='vaapi', session='wayland', codecs=None,
                     capture_methods=None, gpus=None, encoders=None):
    codecs = {'h264': True, 'hevc': True, 'hevc10': False, 'av1': False, 'av1_10': False} if codecs is None else codecs
    software = {'h264': True, 'hevc': False, 'hevc10': False, 'av1': False, 'av1_10': False}
    unavailable = {'h264': False, 'hevc': False, 'hevc10': False, 'av1': False, 'av1_10': False}
    encoders = {'auto': True, 'software': True, 'nvenc': False, 'vaapi': True,
                'vulkan': False} if encoders is None else encoders
    gpus = ([{'path': '/dev/dri/renderD128', 'vendor': 'AMD',
              'name': 'AMD Radeon RX 580 Series (amdgpu)', 'driver': 'amdgpu',
              'bootVga': True, 'active': True, 'encoders': ['vaapi'],
              'codecs': dict(codecs), 'probed': True}] if gpus is None else gpus)
    if capture_methods is None:
        capture_methods = [
            {'id': 'auto', 'label': 'Automatic', 'available': True, 'note': ''},
            {'id': 'kms', 'label': 'KMS (DRM)', 'available': True, 'note': ''},
            {'id': 'kwin', 'label': 'KWin ScreenCast', 'available': session == 'wayland', 'note': '' if session == 'wayland' else 'Requires KDE Plasma Wayland.'},
            {'id': 'x11', 'label': 'X11', 'available': session == 'x11', 'note': '' if session == 'x11' else 'Requires an X11 desktop session.'},
            {'id': 'wlr', 'label': 'wlroots', 'available': False, 'note': 'Requires a wlroots compositor.'},
            {'id': 'portal', 'label': 'XDG Portal', 'available': session in ('wayland', 'x11'), 'note': ''},
            {'id': 'nvfbc', 'label': 'NvFBC', 'available': False, 'note': 'Requires an NVIDIA GPU.'},
        ]
    return {
        'gpus': gpus, 'encoders': encoders,
        'encoderCodecs': {
            'auto': dict(codecs), 'nvenc': dict(unavailable), 'vaapi': dict(codecs),
            'vulkan': dict(unavailable), 'software': dict(software),
        },
        'codecs': dict(codecs), 'recommendedEncoder': recommended,
        'hdr': {'available': bool(codecs.get('hevc10') or codecs.get('av1_10')),
                'note': 'HDR depends on the client, codec and session.'},
        'captureMethods': capture_methods, 'session': session,
    }


class RemoteStreamingTests(unittest.TestCase):
    def test_close_releases_idle_lease_monitor(self):
        monitor = threading.Thread(target=self.sessions.watch,daemon=True)
        self.sessions.monitor = monitor
        monitor.start()
        self.sessions.close()
        self.assertFalse(monitor.is_alive())

    def test_transition_checks_destination_and_idle_capture(self):
        with (patch.object(streaming,'unit_state',return_value='inactive') as unit,
              patch.object(streaming,'game_display',return_value=Path('gamescope-0')),
              patch.object(streaming,'composition_target',return_value=({},'1')),
              patch.object(streaming,'active_kms_output',return_value=False) as kms,
              patch.object(streaming,'session_kind',return_value='wayland') as plasma):
            self.assertIn('KMS',streaming.transition_issue('game',{}))
            kms.return_value=True
            self.assertFalse(streaming.transition_issue('game',{}))
            plasma.assert_not_called()
            self.assertIn('KDE',streaming.transition_issue('wayland',{}))
            self.assertFalse(streaming.transition_issue('wayland',{'adaptive':True}))
            plasma.assert_called_once_with(require_plasma=True)
            unit.return_value='deactivating'
            self.assertIn('stop',streaming.transition_issue('game',{}))

    def test_transition_rejects_stale_session_and_pending_desktop_recovery(self):
        with patch.object(streaming,'unit_state',return_value='inactive'):
            with self.assertRaisesRegex(ValueError,'session changed'):
                self.sessions.begin('device','192.168.10.3',dict(self.preset,expectedSession='game'))
            streaming.remote_layout.journal_path().touch()
            with self.assertRaisesRegex(ValueError,'display recovery'):
                self.sessions.begin('device','192.168.10.3',dict(self.preset,expectedSession='wayland'))
            streaming.start_host.assert_not_called()

    def test_kms_output_requires_enabled_connected_display(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            port=root/'card1-DP-1'
            port.mkdir()
            (port/'status').write_text('connected\n')
            self.assertFalse(streaming.active_kms_output(root))
            (port/'enabled').write_text('enabled\n')
            self.assertTrue(streaming.active_kms_output(root))
            (port/'status').write_text('disconnected\n')
            self.assertFalse(streaming.active_kms_output(root))

    def test_quality_requests_independent_of_physical_output(self):
        for size,fps,rate in [('4k',120,150000),('1440p',144,90000),('2304x1536',90,65001),
                              ('1280x800',24,1800),('7680x4320',60,300000)]:
            self.assertEqual(streaming.quality(dict(resolution=size,fps=fps,bitrate=rate)),(size,fps,rate))
        self.assertEqual(streaming.display_dimensions('2304x1536',{'mode':'1920x1080@60'}),(2304,1536))
        for size,fps,rate in [('999x720',60,1000),('7680x4320',240,10),('4k',True,10),
                              ('4k',120,800001),('1080p',1,4000),('1080p',0,1),('1024x128;bad',90,1000)]:
            with self.assertRaises(ValueError):
                streaming.quality(dict(resolution=size,fps=fps,bitrate=rate))

    def test_legacy_activation_and_storage_survive_upgrade(self):
        import component_state
        import bcm_paths
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            path = component_state.state_path(root)
            path.parent.mkdir(parents=True)
            path.write_text('{"disabled":["remote-desktop","remote-streaming","remote-input"]}')
            path.chmod(0o600)
            self.assertFalse(component_state.enabled('remote-streaming',root))
            self.assertEqual(bcm_paths.streaming_dir(root),root/'remote-streaming')
            old = root/'remote-desktop'
            old.mkdir()
            self.assertEqual(bcm_paths.streaming_dir(root),old)
            with patch.object(Path,'home',return_value=root):
                component_state.set_enabled('remote-input',False,root)
                self.assertFalse(component_state.enabled('remote-streaming',root))
                self.assertNotIn('remote-desktop',path.read_text())
                component_state.set_enabled('remote-streaming',True,root)
            self.assertTrue(component_state.enabled('remote-streaming',root))
            self.assertFalse(component_state.enabled('remote-input',root))
            self.assertNotIn('remote-desktop',path.read_text())

    @classmethod
    def setUpClass(cls):
        global streaming
        directory = str(Path(__file__).resolve().parents[1] / 'sources')
        sys.path.append(directory)
        cls.addClassCleanup(sys.path.remove,directory)
        streaming = import_module('remote_streaming')

    def setUp(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path.home())))
        self.enterContext(patch.object(streaming.remote_layout,'journal_path',return_value=work/'layout.json'))
        self.enterContext(patch.object(streaming,'HOME',work))
        self.enterContext(patch.object(streaming,'ROOT',work/'private'))
        self.preset = {'resolution':'720p', 'fps':30, 'bitrate':4000}
        self.config = {'kind':'native', 'managed':False, 'hostId':8, 'appId':30, 'sunshinePort':47989}
        self.remote = {'enabled':True, 'bind':'192.168.10.2', 'endpoint':'https://pc.example.test',
                       'origin':'https://pc.example.test', 'staticDirectory':'/local/app'}
        self.device = {'digest':'device-digest', 'scopes':['configuration','streaming']}
        self.sessions = streaming.Sessions(self.remote)
        self.peer_check = streaming.allowed_peer
        self.enterContext(patch.object(streaming.access,'devices',return_value={'device':self.device}))
        self.enterContext(patch.object(streaming.access,'settings',side_effect=lambda: {
            'connections':{streaming.access.mode(self.remote): self.remote}}))
        self.enterContext(patch.object(streaming,'settings',return_value=self.config))
        self.enterContext(patch.object(streaming,'allowed_peer',return_value=True))
        self.enterContext(patch.object(streaming,'installed',return_value=True))
        self.enterContext(patch.object(streaming,'active',return_value=True))
        self.session_detector = streaming.session_kind
        self.enterContext(patch.object(streaming,'session_kind',return_value='wayland'))
        self.enterContext(patch.object(streaming.release,'installation_lock',side_effect=nullcontext))
        self.start_capture_host = streaming.start_host
        self.enterContext(patch.object(streaming,'start_host'))
        self.verify_host_original = streaming.verify_host
        self.enterContext(patch.object(streaming,'verify_host'))
        self.capture_log_original = streaming.capture_log
        self.enterContext(patch.object(streaming,'capture_log',return_value=''))
        self.enterContext(patch.object(streaming,'desktop_entry'))
        self.enterContext(patch.object(streaming,'start_bridge'))
        self.bridge_json_original = streaming.bridge_json
        self.enterContext(patch.object(streaming,'bridge_json',return_value={
            'host':{'paired':'Paired','current_game':0}}))
        self.stop_original = streaming.stop
        self.stop = self.enterContext(patch.object(streaming,'stop',return_value=None))
        self.enterContext(patch.object(streaming,'remember_audio_output'))
        self.addCleanup(self.sessions.close)

    def test_virtual_audio_default_is_restored_only_when_sunshine_still_owns_it(self):
        with tempfile.TemporaryDirectory() as work, patch.object(streaming,'ROOT',Path(work)), \
                patch.object(streaming,'unit_state',return_value='inactive'), \
                patch.object(streaming,'default_audio_output',return_value='sink-sunshine-stereo') as selected, \
                patch.object(streaming,'successful',return_value='1\tphysical-sink\tdriver\n') as command:
            path = streaming.audio_recovery_path()
            path.write_text('{"sink":"physical-sink"}')
            path.chmod(0o600)
            selected.side_effect = ['sink-sunshine-stereo','sink-sunshine-stereo','physical-sink']
            streaming.restore_audio_output()
            command.assert_called_with('pactl','set-default-sink','physical-sink',timeout=3)
            self.assertFalse(path.exists())
            command.reset_mock()
            path.touch(mode=0o600)
            path.write_text('{"sink":"physical-sink"}')
            selected.side_effect = None
            selected.return_value = 'user-selected-sink'
            streaming.restore_audio_output()
            command.assert_not_called()
            self.assertFalse(path.exists())

    def test_audio_recovery_waits_for_the_original_sink_and_verified_default(self):
        path = streaming.audio_recovery_path()
        streaming.access.write(path,{'sink':'physical-sink'})
        with (patch.object(streaming,'unit_state',return_value='inactive'),
              patch.object(streaming,'default_audio_output',return_value='sink-sunshine-stereo') as selected,
              patch.object(streaming,'successful',return_value='') as command):
            streaming.restore_audio_output()
            self.assertTrue(path.exists())
            command.assert_called_once_with('pactl','list','short','sinks',timeout=3)
            command.return_value = '1\tphysical-sink\tdriver\n'
            streaming.restore_audio_output()
            command.assert_called_with('pactl','set-default-sink','physical-sink',timeout=3)
            self.assertTrue(path.exists())
            command.reset_mock()
            selected.side_effect = ['sink-sunshine-stereo','physical-sink']
            streaming.restore_audio_output()
            command.assert_called_once_with('pactl','list','short','sinks',timeout=3)
            self.assertFalse(path.exists())

    def test_audio_recovery_preserves_a_manual_change_during_sink_discovery(self):
        path = streaming.audio_recovery_path()
        streaming.access.write(path,{'sink':'physical-sink'})
        with (patch.object(streaming,'unit_state',return_value='inactive'),
              patch.object(streaming,'default_audio_output',side_effect=['sink-sunshine-stereo','headphones']),
              patch.object(streaming,'successful',return_value='1\tphysical-sink\tdriver\n') as command):
            streaming.restore_audio_output()
            command.assert_called_once_with('pactl','list','short','sinks',timeout=3)
            self.assertFalse(path.exists())

    def test_bridge_stop_failure_still_stops_host_and_defers_recovery(self):
        with (patch.object(streaming,'stop_unit',side_effect=[ValueError('bridge busy'),None]) as stop,
              patch.object(streaming,'restore_composition') as composition,
              patch.object(streaming,'restore_audio_output') as audio):
            with self.assertRaisesRegex(ValueError,'bridge busy'):
                self.stop_original()
            self.assertEqual([call.args[0] for call in stop.call_args_list],
                             [streaming.BRIDGE_UNIT,streaming.HOST_UNIT])
            composition.assert_not_called()
            audio.assert_not_called()

    def test_audio_recovery_defers_when_capture_status_is_unknown(self):
        path = streaming.audio_recovery_path()
        streaming.access.write(path,{'sink':'physical-sink'})
        with (patch.object(streaming,'unit_state',side_effect=ValueError),
              patch.object(streaming,'default_audio_output') as selected):
            streaming.restore_audio_output()
            selected.assert_not_called()
            self.assertTrue(path.exists())

    def test_refresh_and_stop_are_bound_to_the_signaling_peer(self):
        peer = '192.168.10.3'
        other = '192.168.10.4'
        data,_ = self.sessions.begin('device',peer,self.preset)
        lease = data['lease']
        self.sessions.current['resource'] = 'webrtc'
        deadline = self.sessions.current['deadline']
        try:
            with self.assertRaises(PermissionError):
                self.sessions.refresh('device',lease,client=other,remote=self.remote)
            self.assertEqual(self.sessions.current['deadline'],deadline)
            with self.assertRaises(PermissionError):
                self.sessions.end('device',lease,client=other,remote=self.remote)
            self.stop.assert_not_called()
            self.assertTrue(self.sessions.refresh('device',lease,client=peer,remote=self.remote,background=True))
            self.assertGreater(self.sessions.current['deadline'],deadline+50)
            self.assertTrue(self.sessions.refresh('device',lease,client=peer,remote=self.remote))
            self.assertLess(self.sessions.current['deadline'],deadline+5)
            self.assertEqual(self.sessions.current['resource'],'webrtc')
        finally:
            self.sessions.current['resource'] = None
        self.sessions.end('device',lease,client=peer,remote=self.remote)
        self.stop.assert_called_once()

    def test_background_owner_reconnect_and_restore(self):
        peer = '192.168.10.3'
        owner = ('device',peer,self.remote)
        result,_ = self.sessions.begin('device',peer,self.preset)
        self.assertTrue(self.sessions.waiting(*owner)['busy'])
        self.sessions.current['resource']='webrtc/1'
        for _ in range(2):
            self.sessions.refresh('device',result['lease'],client=peer,background=True)
            pending=self.sessions.waiting(*owner)
            self.assertTrue(119000 < pending['remainingMs'] <= 120000)
        self.assertIsNone(self.sessions.waiting('other',peer,self.remote))
        self.assertIsNone(self.sessions.waiting('device','192.168.10.4',self.remote))
        with patch.object(self.sessions,'release_transport') as release:
            resumed,_=self.sessions.reconnect(*owner,pending['inputId'])
            release.assert_called_once()
        self.assertEqual(resumed['lease'],result['lease'])
        self.assertNotEqual(resumed['inputId'],pending['inputId'])
        self.assertEqual(resumed['resumeOptions']['fps'],30)
        with self.assertRaises(PermissionError):
            self.sessions.reconnect(*owner,pending['inputId'],restore=True)
        self.sessions.refresh('device',resumed['lease'],client=peer,background=True)
        self.sessions.current['layoutChanged']=True
        with patch.object(self.sessions,'recover_layout') as restore:
            self.sessions.reconnect(*owner,resumed['inputId'],restore=True)
            restore.assert_called_once()
        self.assertIsNone(self.sessions.waiting(*owner))

    def test_shared_waiting_restore_serializes_with_resume(self):
        owner=('device','192.168.10.3',self.remote)
        other=('other','192.168.10.4',self.remote)
        records=streaming.access.devices.return_value
        records['other']={'scopes':['streaming'],'digest':'other'}
        records['limited']={'scopes':['control']}
        events=[]
        self.sessions.changed=lambda: events.append(self.sessions.recovery_status())
        started,_=self.sessions.begin(*owner[:2],self.preset)
        self.assertTrue(self.sessions.waiting(*other)['busy'])
        self.sessions.refresh(owner[0],started['lease'],client=owner[1],background=True)
        self.sessions.current['layoutChanged']=True
        deadline=self.sessions.current['deadline']
        with patch.object(time,'monotonic',return_value=deadline-37):
            original=self.sessions.waiting(*owner)
            shared=self.sessions.waiting(*other)
        self.assertEqual(original['remainingMs'],shared['remainingMs'])
        self.assertEqual(shared['remainingMs'],37000)
        self.assertFalse(shared['owner'])
        self.assertNotIn('inputId',shared)
        self.assertEqual(self.sessions.current['deadline'],deadline)
        for key in (original['inputId'],shared['restoreId']):
            with self.assertRaises(PermissionError):
                self.sessions.reconnect(*other,key)
        with self.assertRaises(PermissionError):
            self.sessions.reconnect('limited',other[1],self.remote,shared['restoreId'],restore=True)
        with self.assertRaises(ValueError):
            self.sessions.begin(*other[:2],self.preset)
        entered,finish=threading.Event(),threading.Event()
        def restore(**kwargs):
            entered.set()
            finish.wait(3)
        with patch.object(self.sessions,'recover_layout',side_effect=restore) as recovery:
            worker=threading.Thread(target=self.sessions.reconnect,args=(*other,shared['restoreId']),kwargs={'restore':True})
            worker.start()
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.sessions.waiting(*owner),{'restoring':True})
            threading.Timer(.05,finish.set).start()
            with self.assertRaises(PermissionError):
                self.sessions.reconnect(*owner,original['inputId'])
            worker.join(2)
            with self.assertRaises(PermissionError):
                self.sessions.reconnect(*other,shared['restoreId'],restore=True)
            recovery.assert_called_once()
        self.assertEqual(events,['clear','clear','restoring','clear'])
        for client in (owner,other):
            self.assertIsNone(self.sessions.waiting(*client))
        self.sessions.begin(*other[:2],self.preset)

    def test_shared_restore_failure_keeps_recovery_snapshot(self):
        owner=('device','192.168.10.3',self.remote)
        other=('other','192.168.10.4',self.remote)
        streaming.access.devices.return_value['other']={'scopes':['streaming']}
        started,_=self.sessions.begin(*owner[:2],self.preset)
        self.sessions.refresh(owner[0],started['lease'],client=owner[1],background=True)
        self.sessions.current['layoutChanged']=True
        self.sessions.layout=Mock()
        self.sessions.layout.restore.side_effect=ValueError
        streaming.remote_layout.journal_path().touch()
        self.sessions.reconnect(*other,self.sessions.waiting(*other)['restoreId'],restore=True)
        self.assertIsNone(self.sessions.current)
        self.assertTrue(self.sessions.layout_pending())
        self.assertEqual(self.sessions.recovery_status(),'failed')

    def test_background_expiration(self):
        peer='192.168.10.3'
        result,_=self.sessions.begin('device',peer,self.preset)
        self.sessions.refresh('device',result['lease'],client=peer,background=True)
        self.sessions.current['layoutChanged']=True
        self.sessions.current['deadline']=time.monotonic()-1
        with self.assertRaises(PermissionError):
            self.sessions.reconnect('device',peer,self.remote,result['inputId'])
        with patch.object(self.sessions,'recover_layout') as restore:
            for _ in range(60):
                if restore.called:
                    break
                time.sleep(.1)
            restore.assert_called_once()
        self.assertIsNone(self.sessions.current)

    def test_device_scope_and_lease_lifecycle(self):
        self.device['scopes'].remove('streaming')
        with self.assertRaises(PermissionError):
            self.sessions.begin('device','192.168.10.3',self.preset)
        self.device['scopes'].append('streaming')
        data, cookie = self.sessions.begin('device','192.168.10.3',self.preset)
        self.assertIn('hostId=8',data['path'])
        self.assertNotIn(cookie,data['path'])
        self.assertEqual(cookie,streaming.cookie_token('bcmStreaming='+cookie))
        self.assertIsNone(streaming.cookie_token(f'bcmStreaming={cookie}; bcmStreaming={cookie}'))
        with self.assertRaises(ValueError):
            self.sessions.begin('device','192.168.10.3',self.preset)
        with self.assertRaises(PermissionError):
            self.sessions.refresh('device','old-lease')
        self.sessions.end('device','old-lease')
        self.assertIsNotNone(self.sessions.current)
        self.sessions.end('device',data['lease'])
        self.assertIsNone(self.sessions.current)
        self.stop.assert_called_once()

    def test_explicit_display_recovery_retries_saved_snapshot_without_active_stream(self):
        layout = Mock()
        layout.retry_restore.return_value = True
        self.sessions.layout = layout
        with patch.object(streaming.remote_layout,'journal_path') as journal:
            journal.return_value.exists.return_value = True
            self.assertTrue(self.sessions.retry_layout_recovery())
            layout.retry_restore.assert_called_once_with(streaming.require_capture_idle)

    def test_explicit_recovery_does_not_stop_a_busy_capture(self):
        manager = self.sessions.layout = Mock()
        manager.retry_restore.side_effect = lambda capture_idle: capture_idle() or True
        path = streaming.remote_layout.journal_path()
        path.touch()
        with (patch.object(streaming,'unit_state',return_value='active'),
              self.assertRaisesRegex(ValueError,'could not verify')):
            self.sessions.retry_layout_recovery()
        self.stop.assert_not_called()
        self.assertTrue(path.exists())
        path.unlink()

    def test_disabled_listener_cannot_acquire_a_stream(self):
        with patch.object(streaming.access,'active_config',return_value=False):
            with self.assertRaises(PermissionError):
                self.sessions.begin('device','192.168.10.3',self.preset)
        streaming.start_bridge.assert_not_called()
        self.assertIsNone(self.sessions.current)
        self.stop.assert_not_called()

    def test_rejects_revoked_expired_cross_address_and_non_streaming_routes(self):
        data, cookie = self.sessions.begin('device','192.168.10.3',self.preset)
        for address, route in [
                ('192.168.10.4','/bcm-streaming/stream.js'),
                ('192.168.10.3','/bcm-streaming/api/host'),
                ('192.168.10.3','/bcm-streaming/api/settings/permissions?host_id=1')]:
            with self.assertRaises(PermissionError):
                self.sessions.forward(cookie,address,'GET',route,{},b'')
        self.device['scopes'].remove('streaming')
        with self.assertRaises(PermissionError):
            self.sessions.refresh('device',data['lease'])
        with self.assertRaises(PermissionError):
            self.sessions.forward(cookie,'192.168.10.3','GET','/bcm-streaming/stream.js',{},b'')
        self.device['scopes'].append('streaming')
        self.sessions.current['deadline'] = time.monotonic() - 1
        with self.assertRaises(PermissionError):
            self.sessions.refresh('device',data['lease'])

    def test_validates_offer_and_removes_nonlocal_media_candidates(self):
        _, cookie = self.sessions.begin('device','192.168.10.3',self.preset)
        offer = (b'a=x-moonlight-host-id:8\r\na=x-moonlight-app-id:30\r\n'
                 b'a=x-moonlight-mode:1280x720x30\r\na=x-moonlight-bitrate:4000\r\na=x-moonlight-hdr:0\r\n')
        local = b'a=candidate:1 1 udp 100 192.168.10.3 50000 typ host\r\n'
        elsewhere = b'a=candidate:2 1 udp 100 192.0.2.3 50000 typ host\r\n'

        @contextmanager
        def bridge(_config, method, route, *, body=None, **_kwargs):
            if method == 'POST':
                self.assertEqual(streaming.WEBRTC,route)
                self.assertEqual(offer + local,body)
                response = io.BytesIO(b'v=0\r\n')
                response.status = 201
                response.getheader = lambda key, default=None: {
                    'Location':'/bcm-streaming/api/host/stream/webrtc/12', 'Content-Type':'application/sdp'
                }.get(key,default)
                response.headers = Message()
                yield response

        route = streaming.PREFIX + streaming.WEBRTC
        headers = {'Content-Type':'application/sdp'}
        with patch.object(streaming,'bridge',side_effect=bridge):
            for forged in (offer.replace(b'app-id:30',b'app-id:31'),offer + b'a=x-moonlight-hdr:1\r\n'):
                with self.assertRaises(PermissionError):
                    self.sessions.forward(cookie,'192.168.10.3','POST',route,headers,forged)
            code, _, _, extra = self.sessions.forward(cookie,'192.168.10.3','POST',route,headers,offer+local+elsewhere)
            self.assertEqual(201,code)
            self.assertEqual(route+'/12',extra['Location'])
            with self.assertRaises(PermissionError):
                self.sessions.forward(cookie,'192.168.10.3','POST',route,headers,offer)
        self.sessions.current['resource'] = None

    def test_capture_display_is_scoped_to_the_active_outputs_of_a_managed_host(self):
        display = {'label':'TV','enabled':True,'output':'HDMI-A-1','mode':'1920x1080@60'}
        self.sessions.inventory = lambda: {'connected':[display,{**display,'output':'DP-1','enabled':False}]}
        with self.assertRaises(ValueError):
            self.sessions.begin('device','192.168.10.3',{**self.preset,'display':'HDMI-A-1'})
        self.config['managed'] = True
        with self.assertRaises(ValueError):
            self.sessions.begin('device','192.168.10.3',{**self.preset,'display':'DP-1'})
        self.sessions.begin('device','192.168.10.3',{**self.preset,'display':'HDMI-A-1'})
        streaming.start_host.assert_called_once_with(self.config,'wayland','HDMI-A-1')

    def test_game_composition_ownership_and_recovery(self):
        self.enterContext(patch.object(Path,'home',return_value=streaming.HOME))
        streaming.ROOT.mkdir()
        path = streaming.ROOT/'gamescope-7'
        path.touch()
        identity = {'pid':streaming.os.getpid(),'socket':path.name,'display':':12','created':path.stat().st_ctime_ns}
        with (patch.object(streaming.access,'ROOT',streaming.ROOT),
              patch.object(streaming,'composition_target',return_value=(identity,'absent')) as target,
              patch.object(streaming.bcm_paths,'runtime_dir',return_value=path.parent),
              patch.object(streaming,'gamescope_peer',return_value=identity['pid']) as peer,
              patch.object(streaming,'set_composition') as setting,
              patch.object(streaming,'successful') as command):
            streaming.prepare_composition(path)
            self.assertEqual(streaming.composition_path().stat().st_mode & 0o777,0o600)
            setting.assert_called_once_with(':12','1')
            target.return_value = (identity,'1')
            streaming.restore_composition()
            setting.assert_called_with(':12','0')
            command.assert_called_once_with('xprop','-display',':12','-root','-remove',streaming.COMPOSITION,timeout=2)
            setting.reset_mock()
            streaming.prepare_composition(path)
            streaming.restore_composition()
            setting.assert_not_called()
            self.assertFalse(streaming.composition_path().exists())
            target.return_value = (identity,'0')
            streaming.prepare_composition(path)
            peer.return_value = None
            with self.assertRaisesRegex(ValueError,'Waiting'):
                streaming.restore_composition()
            self.assertTrue(streaming.composition_path().exists())
            peer.return_value = identity['pid'] + 1
            streaming.restore_composition()
            setting.assert_called_once_with(':12','1')

    def test_game_framebuffer_diagnostic_is_private_and_session_scoped(self):
        self.config['managed'] = True
        with patch.object(streaming,'session_kind',return_value='game'):
            data,_ = self.sessions.begin('device','192.168.10.3',self.preset)
            self.sessions.current['resource'] = 'connected'
            failures = 'CLIENT CONNECTED' + "Couldn't get drm fb for plane [0]"*60
            for suffix,expected in [('',True),('CLIENT DISCONNECTED',False),('CLIENT CONNECTED',False)]:
                report = {}
                streaming.capture_log.return_value = failures + suffix
                self.assertTrue(self.sessions.refresh('device',data['lease'],report=report))
                self.assertEqual(report,{'missingFramebuffer':True} if expected else {})
            with patch.object(streaming,'streaming_enabled',return_value=False):
                with self.assertRaises(PermissionError):
                    self.sessions.refresh('device',data['lease'])
            self.sessions.current['resource'] = None

    def test_disable_while_starting_stops_capture(self):
        with patch.object(streaming,'streaming_enabled',side_effect=[True,False]):
            with self.assertRaises(PermissionError):
                self.sessions.begin('device','192.168.10.3',self.preset)
            self.stop.assert_called_once()
            self.assertIsNone(self.sessions.current)

    def test_virtual_display_session_boundaries(self):
        self.sessions.layout = Mock()
        options = dict(self.preset,virtualDisplay=True)
        for mode in ('game','x11','wayland'):
            with patch.object(streaming,'session_kind',return_value=mode), self.assertRaises(ValueError):
                self.sessions.begin('device','192.168.10.3',options)
        self.config['managed'] = True
        for extra in ({'configuration':'profile'},{'virtualDisplay':'true'},{'display':'custom'},
                      *({'virtualScale':value} for value in (True,49,301,126,125.0,'125'))):
            with self.assertRaises(ValueError):
                self.sessions.begin('device','192.168.10.3',{**options,**extra})
        self.sessions.layout.open_virtual.assert_not_called()
        streaming.start_host.assert_not_called()

    def test_virtual_target_reuse_and_adaptive_orientation(self):
        self.config['managed'] = True
        manager = self.sessions.layout = Mock()
        peer = '192.168.10.3'
        self.enterContext(patch.object(streaming,'unit_state',return_value='inactive'))
        self.enterContext(patch.object(streaming.kwin_virtual,'supported',return_value=True))
        self.enterContext(patch.object(streaming,'_log_marker',return_value=None))
        manager.open_virtual.return_value = dict(id='Virtual-unique',virtual=True,refresh=60,mode='776x1688@60')
        streaming.capture_log.return_value = ("[kwingrab] Screencasting output name Virtual-unique position "
                                              "[pipewire] Streaming display 'Virtual-unique'")
        options = dict(self.preset,virtualDisplay=True,configuration='adaptive',turnOffMonitors=True,
                       automaticResolution=True,fps=90,resolution='1080p',
                       viewport=dict(width=390,height=844,screenWidth=390,screenHeight=844,dpr=2))
        result,_ = self.sessions.begin('device',peer,options)
        self.assertIn('fps=90',result['path'])
        self.assertIn('videoSizeCustom.width=776',result['path'])
        self.assertTrue(self.sessions.current['layoutChanged'])
        with self.assertRaises(ValueError):
            self.sessions.begin('device',peer,options)
        self.sessions.current['resource'] = 'webrtc'
        proof = [result['inputId'],776,1688]
        self.sessions.refresh('device',result['lease'],video=['stale',776,1688])
        self.sessions.refresh('device',result['lease'],video=[result['inputId'],1688,776])
        manager.change_virtual.assert_not_called()
        report = {}
        self.sessions.refresh('device',result['lease'],video=proof,report=report)
        self.sessions.refresh('device',result['lease'],video=proof)
        manager.change_virtual.assert_called_once_with(result['lease'],result['display'])
        self.assertTrue(report['realign'])
        self.sessions.current['resource'] = None
        options.update(replaceLease=result['lease'],bitrate=8500)
        self.sessions.begin('device',peer,options)
        manager.open_virtual.assert_called_once_with(result['lease'],(776,1688),60,1)
        manager.change_virtual.return_value = manager.open_virtual.return_value
        options.update(automaticResolution=False,resolution='1080p')
        changed,_ = self.sessions.begin('device',peer,options)
        manager.change_virtual.assert_called_with(result['lease'],result['display'],(1920,1080),60,1)
        self.assertIn('videoSizeCustom.width=1920',changed['path'])
        self.assertTrue(self.sessions.current['exclusive'])
        manager.apply.assert_not_called()
        streaming.start_host.assert_called_with(self.config,'wayland','Virtual-unique')
        with self.assertRaises(ValueError):
            self.sessions.begin('device',peer,dict(options,virtualDisplay=False))
        with self.assertRaises(ValueError):
            streaming.virtual_dimensions('5120x2880',False,None)

    def test_virtual_start_reconciles_a_stale_journal_before_new_lease(self):
        self.config['managed'] = True
        manager = self.sessions.layout = Mock()
        self.enterContext(patch.object(streaming,'unit_state',return_value='inactive'))
        self.enterContext(patch.object(streaming.kwin_virtual,'supported',return_value=True))
        self.enterContext(patch.object(streaming,'_log_marker',return_value=None))
        manager.open_virtual.return_value = dict(id='Virtual-unique',virtual=True,refresh=60,mode='1280x720@60')
        streaming.capture_log.return_value = ("[kwingrab] Screencasting output name Virtual-unique position "
                                              "[pipewire] Streaming display 'Virtual-unique'")
        journal=streaming.remote_layout.journal_path()
        journal.touch()
        options=dict(self.preset,virtualDisplay=True,automaticResolution=False)
        manager.restore.return_value=False
        with self.assertRaisesRegex(ValueError,'Resolve display recovery'):
            self.sessions.begin('device','192.168.10.3',options)
        manager.open_virtual.assert_not_called()
        manager.restore.assert_called_once_with(streaming.require_capture_idle,reconcile_only=True)
        def reconcile(*args,**kwargs):
            journal.unlink()
            return True
        manager.restore.side_effect=reconcile
        result,_=self.sessions.begin('device','192.168.10.3',options)
        self.assertEqual(result['virtualSize'],(1280,720))
        manager.open_virtual.assert_called_once_with(result['lease'],(1280,720),60,1)
        self.assertFalse(journal.exists())
        # A client that supplied no isolation preference must leave monitors on.
        self.sessions.current['resource'] = 'webrtc'
        try:
            self.sessions.refresh('device',result['lease'],video=[result['inputId'],1280,720])
            manager.change_virtual.assert_not_called()
        finally:
            self.sessions.current['resource'] = None
        with (patch.object(streaming,'unit_state',return_value='active'),
              self.assertRaisesRegex(ValueError,'Stop Remote Streaming')):
            self.sessions.begin('device','192.168.10.3',dict(options,replaceLease=result['lease'],
                replaceInputId=result['inputId'],virtualScale=150,reuseCapture=False))
        manager.change_virtual.assert_not_called()

    def test_custom_layout_requires_current_profile_and_decoded_frame(self):
        self.config['managed'] = True
        manager = self.sessions.layout = Mock()
        profile = {'name':'Desk'}
        manager.profiles.load.return_value = {'streamingProfiles':{'a'*32:profile}}
        self.enterContext(patch.object(streaming,'unit_state',return_value='inactive'))
        self.enterContext(patch.object(streaming.kwin_virtual,'supported',return_value=True))
        self.enterContext(patch.object(streaming,'_log_marker',return_value=None))
        manager.open_virtual.return_value = dict(id='Virtual-unique',virtual=True,refresh=60,mode='1280x720@60')
        streaming.capture_log.return_value = ("[kwingrab] Screencasting output name Virtual-unique position "
                                              "[pipewire] Streaming display 'Virtual-unique'")
        options = dict(self.preset,virtualDisplay=True,automaticResolution=False,virtualResolution='720p',
                       streamingProfile='a'*32,turnOffMonitors=False)
        with self.assertRaisesRegex(ValueError,'changed or unavailable'):
            self.sessions.begin('device','peer',options)
        manager.open_virtual.assert_not_called()
        result,_ = self.sessions.begin('device','peer',dict(options,streamingSnapshot=profile))
        manager.open_virtual.assert_called_once_with(result['lease'],(1280,720),60,1,custom=profile)
        self.sessions.current['resource']='webrtc'
        self.sessions.refresh('device',result['lease'],video=['stale',1280,720])
        manager.change_virtual.assert_not_called()
        self.sessions.refresh('device',result['lease'],video=[result['inputId'],*self.sessions.current['dimensions']])
        manager.change_virtual.assert_called_once_with(result['lease'],result['display'])
        self.sessions.current['resource']=None

    def test_virtual_isolation_keeps_transport_for_unchanged_capture_geometry(self):
        self.config['managed'] = True
        manager = self.sessions.layout = Mock()
        peer = '192.168.10.3'
        self.enterContext(patch.object(streaming,'unit_state',return_value='inactive'))
        self.enterContext(patch.object(streaming.kwin_virtual,'supported',return_value=True))
        self.enterContext(patch.object(streaming,'_log_marker',return_value=None))
        manager.open_virtual.return_value = dict(id='Virtual-unique',virtual=True,refresh=60,mode='1280x720@60')
        manager.change_virtual.return_value = False
        streaming.capture_log.return_value = ("[kwingrab] Screencasting output name Virtual-unique position "
                                              "[pipewire] Streaming display 'Virtual-unique'")
        options = dict(self.preset,virtualDisplay=True,configuration='adaptive',automaticResolution=False,
                       virtualResolution='720p',turnOffMonitors=True)
        result,_ = self.sessions.begin('device',peer,options)
        self.sessions.current['resource'] = 'webrtc'
        report = {}
        self.sessions.refresh('device',result['lease'],video=[result['inputId'],*self.sessions.current['dimensions']],report=report)
        self.assertTrue(report['exclusive'])
        self.assertFalse(report['realign'])
        self.assertEqual(self.sessions.current['resource'],'webrtc')
        self.assertEqual(self.sessions.current['inputId'],result['inputId'])
        manager.change_virtual.assert_called_once_with(result['lease'],result['display'])
        streaming.start_host.assert_called_once()
        self.sessions.current['resource'] = None

    def test_independent_virtual_mode_and_generation_preserve_capture(self):
        self.config['managed'] = True
        manager = self.sessions.layout = Mock()
        self.enterContext(patch.object(streaming,'unit_state',return_value='inactive'))
        self.enterContext(patch.object(streaming,'_log_marker',return_value=None))
        manager.open_virtual.return_value = dict(id='Virtual-unique',virtual=True,refresh=60,mode='1080x1920@60')
        streaming.capture_log.return_value = ("[kwingrab] Screencasting output name Virtual-unique position "
                                              "[pipewire] Streaming display 'Virtual-unique'")
        options = dict(self.preset,virtualDisplay=True,automaticResolution=False,
                       virtualResolution='1080p',orientation='portrait',turnOffMonitors=False,reuseCapture=True,virtualRefresh=120,
                       resolution='720p')
        initial,_ = self.sessions.begin('device','192.168.10.3',options)
        manager.open_virtual.assert_called_once_with(initial['lease'],(1080,1920),120,1)
        self.assertEqual(initial['negotiated']['width'],720)
        self.assertEqual(initial['negotiated']['height'],1280)
        self.sessions.current['resource']='webrtc/1'
        with patch.object(self.sessions,'release_transport',side_effect=lambda current:current.update(resource=None)):
            response,_ = self.sessions.begin('device','192.168.10.3',dict(options,bitrate=10000,
                replaceLease=initial['lease'],replaceInputId=initial['inputId']))
        streaming.start_host.assert_called_once()
        manager.change_virtual.assert_not_called()
        self.assertNotEqual(initial['inputId'],response['inputId'])
        self.sessions.end('device',initial['lease'],input_id=initial['inputId'])
        self.assertEqual(self.sessions.current['inputId'],response['inputId'])
        with self.assertRaises(PermissionError):
            self.sessions.refresh('device',response['lease'],input_id=initial['inputId'])
        self.sessions.refresh('device',response['lease'],background=True)
        response,_=self.sessions.reconnect('device','192.168.10.3',self.remote,response['inputId'])
        manager.open_virtual.assert_called_once()
        streaming.start_host.assert_called_once()
        self.sessions.current['resource']='webrtc/2'
        self.sessions.refresh('device',response['lease'],input_id=response['inputId'],
                              video=[response['inputId'],720,1280])
        manager.change_virtual.assert_not_called()
        self.sessions.current['resource']=None

    def test_current_physical_display_match_preserves_layout(self):
        self.config['managed']=True
        self.sessions.layout=Mock()
        self.sessions.inventory=lambda:{'connected':[{'enabled':True,'output':'Output-A','primary':True,'mode':'1920x1080@119.99'}]}
        result,_=self.sessions.begin('device','192.168.10.3',dict(self.preset,resolution='display',fps=60))
        self.assertEqual(result['negotiated'],{'width':1920,'height':1080,'fps':60,'bitrate':4000})
        self.sessions.layout.apply.assert_not_called()

    def test_virtual_rotation_releases_retained_sunshine_application(self):
        self.config['managed'] = True
        manager = self.sessions.layout = Mock()
        self.enterContext(patch.object(streaming,'unit_state',return_value='inactive'))
        self.enterContext(patch.object(streaming,'_log_marker',return_value=None))
        manager.open_virtual.return_value = dict(id='Virtual-unique',virtual=True,refresh=60,mode='720x1280@60')
        manager.change_virtual.return_value = dict(id='Virtual-unique',virtual=True,refresh=60,mode='1280x720@60')
        streaming.capture_log.return_value = ("[kwingrab] Screencasting output name Virtual-unique position "
                                              "[pipewire] Streaming display 'Virtual-unique'")
        options = dict(self.preset,virtualDisplay=True,automaticResolution=True,orientation='auto',
                       virtualResolution='720p',turnOffMonitors=False,reuseCapture=True,resolution='display',virtualScale=175,
                       viewport=dict(width=360,height=640,screenWidth=360,screenHeight=640,dpr=2))
        first,_ = self.sessions.begin('device','192.168.10.3',options)
        self.sessions.current['resource']='webrtc/1'
        trace = []
        self.stop.side_effect=lambda:trace.append('capture stopped')
        manager.change_virtual.side_effect=lambda *args:trace.append('resized') or manager.change_virtual.return_value
        streaming.start_host.side_effect=lambda *args:trace.append('capture started')
        streaming.bridge_json.return_value={'host':{'paired':'Paired','current_game':self.config['appId']}}
        with patch.object(self.sessions,'release_transport',side_effect=lambda current: current.update(resource=None)):
            second,_ = self.sessions.begin('device','192.168.10.3',dict(options,replaceLease=first['lease'],
                replaceInputId=first['inputId'],viewport=dict(width=640,height=360,screenWidth=640,screenHeight=360,dpr=2)))
        self.assertEqual(trace,['capture stopped','resized','capture started'])
        self.assertEqual(second['virtualSize'],(1280,720))
        self.assertEqual(second['negotiated']['width'],1280)
        self.assertEqual(second['negotiated']['height'],720)
        self.assertEqual(second['lease'],first['lease'])
        manager.open_virtual.assert_called_once_with(first['lease'],(720,1280),60,1.75)
        manager.change_virtual.assert_called_once_with(first['lease'],first['display'],(1280,720),60,1.75)
        trace.clear()
        self.sessions.current['resource']='webrtc/2'
        with patch.object(self.sessions,'release_transport',side_effect=lambda current: current.update(resource=None)):
            third,_ = self.sessions.begin('device','192.168.10.3',dict(options,replaceLease=second['lease'],
                replaceInputId=second['inputId'],viewport=dict(width=640,height=360,screenWidth=640,screenHeight=360,dpr=2),
                virtualScale=125))
        self.assertEqual(trace,['capture stopped','resized','capture started'])
        manager.change_virtual.assert_called_with(second['lease'],second['display'],(1280,720),60,1.25)
        self.assertEqual(third['negotiated'],second['negotiated'])
        self.assertEqual(self.sessions.current['virtualScale'],125)
        self.assertEqual(streaming.virtual_dimensions('1080p',False,options['viewport'],'auto'),(1080,1920))
        self.assertEqual(streaming.virtual_dimensions('1080p',False,options['viewport'],'landscape'),(1920,1080))
        high_dpr=dict(width=390,height=844,screenWidth=390,screenHeight=844,dpr=3)
        self.assertEqual(streaming.virtual_dimensions('720p',True,high_dpr),(992,2160))
        self.assertEqual(streaming.virtual_dimensions('720p',True,high_dpr,'landscape'),(2528,1168))
        self.assertEqual(streaming.bounded_stream_dimensions((1168,2528)),(996,2160))


    def test_virtual_capture_requires_fresh_positive_evidence(self):
        display = dict(id='Virtual-target',virtual=True)
        with patch.object(streaming,'_log_marker',return_value=(2,100)), patch.object(
                streaming,'_fresh_log_since',return_value='') as tail:
            with self.assertRaisesRegex(ValueError,'virtual capture target'):
                streaming.start_capture(self.config,'wayland',display,[])
            tail.assert_called_once_with(self.config,(2,100))

    def test_game_mode_adapts_video_without_a_display_transaction(self):
        self.sessions.layout = Mock()
        self.sessions.inventory = Mock(side_effect=AssertionError('Game Mode does not inspect the KDE layout'))
        address = '192.168.10.3'
        with patch.object(streaming,'session_kind',return_value='game'):
            with self.assertRaisesRegex(ValueError,'require KDE'):
                self.sessions.begin('device',address,{**self.preset,'configuration':'profile'})
            with self.assertRaisesRegex(ValueError,'selected by Sunshine'):
                self.sessions.begin('device',address,{**self.preset,'display':'DP-1'})
            data,_ = self.sessions.begin('device',address,{**self.preset,'configuration':'adaptive','fps':60})
            self.assertIn('fps=60',data['path'])
            self.assertIn('hdr=false',data['path'])
            self.assertFalse(self.sessions.current['layoutChanged'])
            self.sessions.end('device',data['lease'])
        self.sessions.inventory.assert_not_called()
        self.assertFalse(self.sessions.layout.mock_calls)
        streaming.start_host.assert_called_once_with(self.config,'game','')

    def test_game_mode_requires_a_configured_native_kms_provider(self):
        with tempfile.TemporaryDirectory() as work, patch.object(streaming,'sunshine_paths',return_value=Path(work)):
            self.assertTrue(streaming.game_capture_issue({**self.config,'managed':True},units=[]))
            self.assertTrue(streaming.game_capture_issue(self.config,units=[]))
            self.assertTrue(streaming.game_capture_issue(self.config,units=['sunshine.service']))
            self.assertFalse(streaming.game_capture_issue(self.config,units=['sunshine-kms.service']))
            settings = Path(work)/'sunshine.conf'
            settings.write_text('capture = kwin\n',encoding='utf-8')
            self.assertTrue(streaming.game_capture_issue(self.config,units=['sunshine-kms.service']))
            settings.write_text('capture = kms\n',encoding='utf-8')
            self.assertFalse(streaming.game_capture_issue(self.config,units=['homebrew.sunshine.service']))
            self.assertTrue(streaming.game_capture_issue(self.config,units=['app-'+streaming.APP_ID+'.service']))

    def test_native_profile_selection_after_cleanup_and_interrupted_pairing(self):
        self.enterContext(patch.object(Path,'home',return_value=streaming.HOME))
        native = streaming.HOME/'sunshine'
        native.touch()
        default = streaming.HOME/'config/sunshine'
        default.mkdir(parents=True)
        (default/'sunshine.conf').touch()
        profile = default/'sunshine_state.json'
        with (patch.dict(streaming.os.environ, {'XDG_CONFIG_HOME':str(default.parent)}),
              patch.object(streaming,'NATIVE',native),
              patch.object(streaming,'preflight',return_value=('native',str(native),[])),
              patch.object(streaming,'download_bridge'),patch.object(streaming,'kms_permission',return_value=False),
              patch.object(streaming.access,'ROOT',streaming.HOME),
              patch.object(streaming,'SETTINGS',streaming.ROOT/'settings.json')):
            for current in ({}, {'kind':'native','managed':False,'hostId':8}):
                with patch.object(streaming,'settings',return_value=current):
                    config=streaming.install()
                self.assertTrue(config['managed'])
                self.assertEqual(streaming.managed_executable(config),native)
            self.assertFalse(streaming.private_native_profile(self.config,'native',str(native),[]))
            self.assertFalse(streaming.private_native_profile({},'native',str(native),['sunshine.service']))
            profile.write_text('{"username":"fixture","root":{"devices":[{}]}}')
            original=profile.read_bytes()
            with patch.object(streaming,'settings',return_value={}):
                self.assertFalse(streaming.install()['managed'])
            self.assertEqual(profile.read_bytes(),original)

    def test_private_profile_repair_and_reinstall(self):
        self.enterContext(patch.object(Path,'home',return_value=streaming.HOME))
        streaming.ROOT.mkdir(mode=0o700)
        state=streaming.sunshine_config().with_name('sunshine_state.json')
        secret=streaming.ROOT/'sunshine-console.json'
        def initialize(*args,**kwargs):
            state.write_text('{"username":"fixture","password":"fixture"}')
            return Mock(returncode=0)
        with (patch.object(streaming.access,'ROOT',streaming.HOME),
              patch.object(streaming.subprocess,'run',side_effect=initialize) as run):
            first=streaming.prepare_managed({})
            self.assertEqual(secret.stat().st_mode & 0o777,0o600)
            self.assertEqual(streaming.prepare_managed({}),first)
            self.assertEqual(run.call_count,1)
            for path in (secret,state):
                path.unlink()
                self.assertNotEqual(streaming.prepare_managed({}),first)
            secret.write_text('{')
            self.assertTrue(streaming.prepare_managed({})['password'])
            self.assertEqual(run.call_count,4)
            state.write_text('{"root":{}}')
            streaming.prepare_managed({})
            self.assertEqual(run.call_count,5)
            state.write_text('{')
            with self.assertRaisesRegex(ValueError, 'unreadable'):
                streaming.prepare_managed({})
            self.assertEqual(state.read_text(),'{')

    def test_native_activation_retains_the_managed_configuration_and_pairing(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            native = root/'sunshine'
            portable = root/'portable'
            config = {**self.config,'kind':'portable','managed':True,'bridgeHeader':'fixture'}
            original = config.copy()
            with (patch.object(streaming,'ROOT',root),patch.object(streaming,'NATIVE',native),
                  patch.object(streaming,'PORTABLE',portable),patch.object(streaming,'settings',return_value=config),
                  patch.object(streaming,'download_bridge'),patch.object(streaming,'download_sunshine') as download,
                  patch.object(streaming.host_dependencies,'sunshine_rpm',return_value=('rpm','hash')),
                  patch.object(streaming,'preflight',return_value=(None,'',[])) as provider,
                  patch.object(streaming.access,'write'),patch.object(streaming,'kms_permission',return_value=True)):
                streaming.install()
                self.assertTrue(config['nativeCapture'])
                self.assertEqual(streaming.managed_executable(config),portable/'usr/bin/sunshine')
                native.touch()
                self.assertEqual(streaming.managed_executable(config),native)
                provider.return_value = ('native',str(native),[])
                streaming.install()
                download.assert_called_once()
                self.assertEqual(config['kind'],'native')
                for key in ('managed','hostId','appId','bridgeHeader','sunshinePort'):
                    self.assertEqual(config[key],original[key])

    def mock_drm_card(self, work):
        # Exercise the launch options with a writable fixture on headless CI.
        card = Path(work)/'card0'
        card.touch()
        glob = Path.glob

        def cards(path, pattern, **kwargs):
            if path == Path('/dev/dri') and pattern == 'card[0-9]*':
                return iter([card])
            return glob(path, pattern, **kwargs)

        return patch.object(Path, 'glob', cards)

    def test_deployed_provider_launches_kms_and_kwin_with_one_private_profile(self):
        config = {**self.config,'managed':True,'nativeCapture':True,'kind':'portable'}
        hardware = hardware_fixture()
        with tempfile.TemporaryDirectory() as work:
            native = Path(work)/'sunshine'
            native.touch()
            with (patch.object(streaming,'NATIVE',native),
                  patch.object(streaming,'provider',return_value=('native',str(native),[])),
                  patch.object(streaming,'prepare_managed'),
                  patch.object(streaming,'kms_permission',return_value=True),
                  self.mock_drm_card(work),
                  patch.object(streaming,'detect_hardware',return_value=hardware),
                  patch.object(streaming,'game_display',return_value=Path(work)/'gamescope-3'),
                  patch.object(streaming,'prepare_composition') as compose,
                  patch.object(streaming,'tcp_open',return_value=False),
                  patch.object(streaming,'start_unit') as start):
                for session,method in [('game','kms'),('wayland','kwin')]:
                    self.start_capture_host(config,session)
                    self.assertEqual(start.call_args.args,
                        (streaming.HOST_UNIT,[native,streaming.sunshine_config(),
                                              'capture='+method]))
                    variables = streaming.portable_environment()
                    if session == 'game':
                        variables += ('WAYLAND_DISPLAY=gamescope-3','XDG_RUNTIME_DIR='+work,'XDG_SESSION_TYPE=wayland')
                    self.assertEqual(start.call_args.kwargs['variables'],variables)
                compose.assert_called_once_with(Path(work)/'gamescope-3')
                self.assertEqual(start.call_count,2)
                with patch.object(streaming,'kms_permission',return_value=False):
                    with self.assertRaisesRegex(ValueError,'DRM capture'):
                        self.start_capture_host(config,'game')
                self.assertEqual(start.call_count,2)

    def test_managed_encoder_launch_options_and_invalid_values(self):
        config = {**self.config,'managed':True,'nativeCapture':True,'kind':'portable'}
        software_hardware = hardware_fixture(recommended='software')
        unknown_hardware = hardware_fixture(recommended='auto')
        with tempfile.TemporaryDirectory() as work:
            native = Path(work)/'sunshine'
            native.touch()
            with (patch.object(streaming,'NATIVE',native),
                  patch.object(streaming,'provider',return_value=('native',str(native),[])),
                  patch.object(streaming,'prepare_managed'),
                  patch.object(streaming,'kms_permission',return_value=True),
                  self.mock_drm_card(work),
                  patch.object(streaming,'game_display',return_value=Path(work)/'gamescope-3'),
                  patch.object(streaming,'prepare_composition'),
                  patch.object(streaming,'tcp_open',return_value=False),
                  patch.object(streaming,'start_unit') as start):
                for session,method in [('wayland','kwin'),('game','kms')]:
                    for encoder,expected in [
                        ('auto',[native,streaming.sunshine_config(),'capture='+method]),
                        ('software',[native,streaming.sunshine_config(),'capture='+method,'encoder=software']),
                        ('vaapi',[native,streaming.sunshine_config(),'capture='+method,'encoder=vaapi']),
                    ]:
                        config['sunshine'] = {**streaming.default_preferences(),'encoder':encoder}
                        self.start_capture_host(config,session)
                        self.assertEqual(start.call_args.args,(streaming.HOST_UNIT,expected))
                config['sunshine'] = streaming.default_preferences()
                with patch.object(streaming,'detect_hardware',return_value=software_hardware):
                    self.start_capture_host(config,'wayland')
                    self.assertEqual(start.call_args.args,
                        (streaming.HOST_UNIT,[native,streaming.sunshine_config(),
                                              'capture=kwin']))
                with patch.object(streaming,'detect_hardware',return_value=unknown_hardware):
                    self.start_capture_host(config,'wayland')
                    self.assertEqual(start.call_args.args,
                        (streaming.HOST_UNIT,[native,streaming.sunshine_config(),'capture=kwin']))
                before = start.call_count
                config['sunshine']['encoder'] = 'quicksync'
                with self.assertRaisesRegex(ValueError,'Choose Automatic'):
                    self.start_capture_host(config,'wayland')
                self.assertEqual(start.call_count,before)
                for invalid in ('quicksync','Software',True,None,'wgc'):
                    with self.assertRaisesRegex(ValueError,'Choose Automatic'):
                        streaming.validate_encoder(invalid)
                self.assertEqual(streaming.effective_encoder(
                    {'managed':True,'encoder':'vaapi'}),'vaapi')
                self.assertEqual(streaming.effective_encoder(
                    {'managed':False,'encoder':'quicksync'}),'auto')

    def test_encoder_preference_persists_and_preserves_external_configuration(self):
        root = streaming.ROOT / 'encoder-case'
        root.mkdir(mode=0o700, parents=True)
        settings = root/'settings.json'
        original = {'kind':'native','managed':True,'hostId':8,'appId':30,
                    'sunshinePort':47989,'bridgeHeader':'fixture'}
        hardware = hardware_fixture()
        def read_settings():
            return streaming.access.read(settings,{})
        with (patch.object(Path,'home',return_value=streaming.HOME),
              patch.object(streaming,'ROOT',root), patch.object(streaming,'SETTINGS',settings),
              patch.object(streaming.access,'ROOT',root),
              patch.object(streaming,'settings',side_effect=read_settings),
              patch.object(streaming,'installed',return_value=True),
              patch.object(streaming,'session_kind',return_value='wayland'),
              patch.object(streaming,'detect_hardware',return_value=hardware),
              patch.object(streaming,'capture_log',return_value='')):
            streaming.access.write(settings,original)
            self.assertEqual(streaming.stored_preferences(streaming.settings())['encoder'],'auto')
            result = streaming.set_encoder('software')
            self.assertEqual(result['encoder'],'software')
            saved = streaming.settings()
            self.assertEqual(saved['sunshine']['encoder'],'software')
            self.assertNotIn('encoder',saved)
            self.assertEqual({key:value for key,value in saved.items() if key!='sunshine'},original)
            self.assertEqual(settings.stat().st_mode & 0o777,0o600)
            for invalid in ('quicksync','Software',True,None,'wgc'):
                with self.assertRaisesRegex(ValueError,'Choose Automatic'):
                    streaming.set_encoder(invalid)
            self.assertEqual(streaming.settings()['sunshine']['encoder'],'software')
            result = streaming.set_encoder('auto')
            self.assertEqual(result['encoder'],'auto')
            self.assertEqual(streaming.settings()['sunshine']['encoder'],'auto')
            self.assertEqual({key:value for key,value in streaming.settings().items() if key!='sunshine'},original)
        with (patch.object(streaming,'settings',return_value={'kind':'native','managed':False}),
              patch.object(streaming.access,'write') as write):
            with self.assertRaisesRegex(ValueError,'managed Sunshine'):
                streaming.set_encoder('software')
            with self.assertRaisesRegex(ValueError,'managed Sunshine'):
                streaming.set_preferences({'encoder':'software'})
            with self.assertRaisesRegex(ValueError,'managed Sunshine'):
                streaming.restore_defaults()
            write.assert_not_called()
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            external = root/'sunshine'
            external.mkdir()
            conf = external/'sunshine.conf'
            conf.write_text('encoder = vaapi\ncapture = kwin\n',encoding='utf-8')
            original_conf = conf.read_bytes()
            native = root/'sunshine-bin'
            native.touch()
            config = {**self.config,'kind':'native','managed':False,'scope':str(native),
                      'encoder':'software'}
            with (patch.object(streaming,'NATIVE',native),
                  patch.object(streaming,'sunshine_paths',return_value=external),
                  patch.object(streaming,'provider',return_value=('native',str(native),[])),
                  patch.object(streaming,'game_capture_issue',return_value=''),
                  patch.object(streaming,'game_display',return_value=root/'gamescope-3'),
                  patch.object(streaming,'desktop_entry'),
                  patch.object(streaming,'tcp_open',return_value=False),
                  patch.object(streaming,'start_unit') as start):
                self.start_capture_host(config,'game')
                self.assertEqual(conf.read_bytes(),original_conf)
                self.assertNotIn('encoder=software',start.call_args.args[1])
                self.assertEqual(start.call_args.args[0],streaming.HOST_UNIT)

    def test_encoder_diagnostics_detect_repeated_frame_import_failures(self):
        self.config['managed'] = True
        hardware = hardware_fixture()
        with patch.object(streaming,'detect_hardware',return_value=hardware):
            cases = [
                ('',False),
                ("Couldn't import RGB Image: 0000300C\nCould not convert image\n",True),
                ("Couldn't import RGB Image: 0000300C\n"*2,True),
                ('Could not convert image\n',False),
            ]
            for log,expected in cases:
                with self.subTest(log=log), patch.object(streaming,'capture_log',return_value=log):
                    result = streaming.status(diagnostics=True)
                    self.assertEqual(result['encoder'],'auto')
                    self.assertEqual(bool(result['encoderHint']),expected)
                    if expected:
                        self.assertIn('Software (CPU)',result['encoderHint'])
            self.config['encoder'] = 'software'
            with patch.object(streaming,'capture_log',return_value="Couldn't import RGB Image\n"*2):
                self.assertEqual(streaming.status(diagnostics=True)['encoderHint'],'')

    def _gpu_node(self, root, name, vendor, *, device='0x0000', boot=False, driver='', slot='0000:01:00.0'):
        device_dir = root/name/'device'
        device_dir.mkdir(parents=True)
        (device_dir/'vendor').write_text(vendor)
        (device_dir/'device').write_text(device)
        (device_dir/'uevent').write_text(f'DRIVER={driver}\nPCI_ID={vendor[2:]}:1234\nPCI_SLOT_NAME={slot}\n')
        if boot:
            (device_dir/'boot_vga').write_text('1')
        return device_dir

    def test_gpu_detection_vendor_probes_and_recommendations(self):
        import streaming_hardware as probes
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            sysfs = root/'drm'
            sysfs.mkdir()
            missing = root/'missing'
            with (patch.object(probes,'DRM_SYSFS',sysfs),
                  patch.object(probes,'DRI_DEVICE_DIR',root/'dev-dri'),
                  patch.object(probes,'NVIDIA_MODULE',missing),
                  patch.object(probes,'NATIVE',missing/'sunshine')):
                # AMD Radeon RX 580: H.264 + HEVC Main, no HEVC Main10 or AV1 encode.
                self._gpu_node(sysfs,'renderD128','0x1002',boot=True,driver='amdgpu')
                vainfo = {'encoding': True, 'name': 'AMD Radeon RX 580 Series',
                          'profiles': ['VAProfileH264Main','VAProfileHEVCMain'], 'driver': 'Mesa'}
                with patch.object(streaming.shutil,'which',return_value='/usr/bin/tool'), \
                     patch.object(probes,'probe_vainfo',return_value=vainfo), \
                     patch.object(probes,'probe_nvidia',return_value={'available':False,'names':{}}), \
                     patch.object(probes,'probe_vulkan',return_value=None):
                    hardware = streaming.detect_hardware(session='wayland')
                self.assertEqual([gpu['path'] for gpu in hardware['gpus']], ['/dev/dri/renderD128'])
                self.assertEqual(hardware['gpus'][0]['vendor'],'AMD')
                self.assertIn('Radeon RX 580',hardware['gpus'][0]['name'])
                self.assertEqual(hardware['gpus'][0]['encoders'],['vaapi'])
                self.assertNotIn('quicksync',hardware['encoders'])
                self.assertEqual(hardware['recommendedEncoder'],'vaapi')
                self.assertTrue(hardware['codecs']['h264'])
                self.assertTrue(hardware['codecs']['hevc'])
                self.assertFalse(hardware['codecs']['hevc10'])
                self.assertFalse(hardware['codecs']['av1'])
                self.assertFalse(hardware['hdr']['available'])
                kms = next(row for row in hardware['captureMethods'] if row['id']=='kms')
                self.assertFalse(kms['available'])
                # NVIDIA NVENC with AV1-capable RTX 40 series.
                for child in list(sysfs.iterdir()):
                    if child.is_dir() and not child.is_symlink():
                        import shutil as _shutil
                        _shutil.rmtree(child)
                self._gpu_node(sysfs,'renderD129','0x10de',driver='nvidia')
                nvidia = {'available': True, 'names': {'0000:01:00.0':'NVIDIA GeForce RTX 4080'}}
                with patch.object(streaming.shutil,'which',return_value='/usr/bin/tool'), \
                     patch.object(probes,'probe_vainfo',return_value=None), \
                     patch.object(probes,'probe_nvidia',return_value=nvidia), \
                     patch.object(probes,'probe_vulkan',return_value=None):
                    hardware = streaming.detect_hardware(session='x11')
                self.assertEqual(hardware['gpus'][0]['encoders'],['nvenc'])
                self.assertIn('RTX 4080',hardware['gpus'][0]['name'])
                self.assertEqual(hardware['recommendedEncoder'],'nvenc')
                self.assertTrue(hardware['codecs']['av1'])
                self.assertTrue(hardware['codecs']['hevc10'])
                self.assertTrue(hardware['encoders']['nvenc'])
                self.assertFalse(hardware['encoders']['vaapi'])
                # Intel uses VAAPI on Linux Sunshine, not QuickSync.
                import shutil as _shutil
                _shutil.rmtree(sysfs/'renderD129')
                self._gpu_node(sysfs,'renderD128','0x8086',boot=True,driver='i915')
                intel = {'encoding': True, 'name': 'Intel Arc A770',
                         'profiles': ['VAProfileH264Main','VAProfileHEVCMain','VAProfileHEVCMain10',
                                      'VAProfileAV1Profile0'], 'driver': 'Mesa'}
                with patch.object(streaming.shutil,'which',return_value='/usr/bin/tool'), \
                     patch.object(probes,'probe_vainfo',return_value=intel), \
                     patch.object(probes,'probe_nvidia',return_value={'available':False,'names':{}}), \
                     patch.object(probes,'probe_vulkan',return_value=None):
                    hardware = streaming.detect_hardware(session='wayland')
                self.assertEqual(hardware['gpus'][0]['encoders'],['vaapi'])
                self.assertEqual(hardware['recommendedEncoder'],'vaapi')
                self.assertTrue(hardware['codecs']['hevc10'])
                self.assertTrue(hardware['codecs']['av1'])
                self.assertTrue(hardware['hdr']['available'])
                # Multi-GPU: both render nodes are listed and the active boot GPU is recommended.
                self._gpu_node(sysfs,'renderD129','0x10de',driver='nvidia')
                with patch.object(streaming.shutil,'which',return_value='/usr/bin/tool'), \
                     patch.object(probes,'probe_vainfo',return_value=intel), \
                     patch.object(probes,'probe_nvidia',return_value={'available':True,
                         'names':{'0000:01:00.0':'NVIDIA GeForce RTX 4080'}}), \
                     patch.object(probes,'probe_vulkan',return_value=None):
                    hardware = streaming.detect_hardware(session='wayland')
                self.assertEqual(sorted(gpu['path'] for gpu in hardware['gpus']),
                                 ['/dev/dri/renderD128','/dev/dri/renderD129'])
                self.assertTrue(hardware['encoders']['nvenc'])
                self.assertTrue(hardware['encoders']['vaapi'])
                self.assertEqual(hardware['recommendedEncoder'],'vaapi')
                # Missing probe tools degrade without inventing hardware capabilities.
                import shutil as _shutil
                _shutil.rmtree(sysfs/'renderD129')
                with patch.object(streaming.shutil,'which',return_value=None), \
                     patch.object(probes,'probe_vulkan',return_value=None):
                    hardware = streaming.detect_hardware(session='wayland')
                self.assertEqual(len(hardware['gpus']),1)
                self.assertFalse(hardware['gpus'][0]['probed'])
                self.assertEqual(hardware['recommendedEncoder'],'auto')
                import shutil as _shutil
                _shutil.rmtree(sysfs/'renderD128')
                with patch.object(streaming.shutil,'which',return_value=None), \
                     patch.object(probes,'probe_vulkan',return_value=None):
                    hardware = streaming.detect_hardware(session='wayland')
                self.assertEqual(hardware['gpus'],[])
                self.assertEqual(hardware['recommendedEncoder'],'software')
                self.assertFalse(hardware['encoders']['vaapi'])
                self.assertTrue(hardware['encoders']['software'])
                options = streaming.managed_options(
                    {'managed':True,'sunshine':streaming.default_preferences()},'wayland')
                self.assertNotIn('encoder=software',options)
                self.assertIn('capture=kwin',options)
                explicit = streaming.managed_options(
                    {'managed':True,'sunshine':{**streaming.default_preferences(),
                                                'encoder':'software'}},'wayland')
                self.assertIn('encoder=software',explicit)

    def test_preference_validation_migration_defaults_and_warnings(self):
        root = streaming.ROOT / 'settings-case'
        root.mkdir(mode=0o700, parents=True)
        settings = root/'settings.json'
        original = {'kind':'native','managed':True,'hostId':8,'appId':30,
                    'sunshinePort':47989,'bridgeHeader':'fixture','encoder':'software'}
        hardware = hardware_fixture()
        gpus = hardware['gpus']
        def read_settings():
            return streaming.access.read(settings,{})
        with (patch.object(Path,'home',return_value=streaming.HOME),
              patch.object(streaming,'ROOT',root), patch.object(streaming,'SETTINGS',settings),
              patch.object(streaming.access,'ROOT',root),
              patch.object(streaming,'settings',side_effect=read_settings),
              patch.object(streaming,'installed',return_value=True),
              patch.object(streaming,'session_kind',return_value='wayland'),
              patch.object(streaming,'detect_hardware',return_value=hardware),
              patch.object(streaming,'detect_gpus',return_value=gpus),
              patch.object(streaming,'capture_log',return_value='')):
            streaming.access.write(settings,original)
            self.assertEqual(streaming.stored_preferences(streaming.settings())['encoder'],'software')
            updated = streaming.set_preferences({'qp':30,'min_threads':3})
            self.assertEqual(updated['settings']['encoder'],'software')
            self.assertEqual(updated['settings']['qp'],30)
            self.assertEqual(updated['settings']['min_threads'],3)
            self.assertEqual(updated['warnings'],[])
            saved = streaming.settings()
            self.assertNotIn('encoder',saved)
            self.assertEqual(saved['sunshine']['encoder'],'software')
            for key,value in original.items():
                if key!='encoder':
                    self.assertEqual(saved[key],value)
            self.assertEqual(settings.stat().st_mode & 0o777,0o600)
            self.assertEqual(streaming.stored_preferences(streaming.settings())['encoder'],'software')
            # Reload preserves explicit preferences and fills missing fields with defaults.
            partial = {**saved,'sunshine':{'encoder':'software','qp':30}}
            streaming.access.write(settings,partial)
            loaded = streaming.stored_preferences(streaming.settings())
            self.assertEqual(loaded['qp'],30)
            self.assertEqual(loaded['sw_preset'],'superfast')
            self.assertEqual(loaded['adapter_name'],'auto')
            before = streaming.settings()
            invalid_updates = [
                {'unknown':1}, {'encoder':'quicksync'}, {'encoder':'wgc'},
                {'capture':'wgc'}, {'hevc_mode':4}, {'av1_mode':-1}, {'qp':52},
                {'min_threads':0}, {'min_threads':257}, {'fec_percentage':0},
                {'fec_percentage':256}, {'lan_encryption_mode':3},
                {'sw_preset':'bad'}, {'sw_tune':'bad'}, {'nvenc_preset':0},
                {'nvenc_preset':8}, {'nvenc_twopass':'bad'}, {'vaapi_quality':'bad'},
                {'vaapi_rc':'bad'}, {'vk_tune':'bad'}, {'vk_rc_mode':3},
                {'nvenc_spatial_aq':'yes'}, {'adapter_name':'/etc/passwd'},
                {'adapter_name':'/dev/dri/renderD999'},
            ]
            for update in invalid_updates:
                with self.subTest(update=update):
                    with self.assertRaises(ValueError):
                        streaming.set_preferences(update)
            self.assertEqual(streaming.settings(),before)
            valid = {'adapter_name':'/dev/dri/renderD128','qp':31,'min_threads':4,
                     'fec_percentage':25,'lan_encryption_mode':2,'sw_preset':'fast',
                     'sw_tune':'film','nvenc_preset':5,'nvenc_twopass':'full_res',
                     'nvenc_spatial_aq':True,'nvenc_vbv_increase':150,'nvenc_h264_cavlc':True,
                     'vaapi_quality':'quality','vaapi_rc':'cbr','vaapi_blbrc':True,
                     'vaapi_strict_rc_buffer':True,'vk_tune':'ull','vk_rc_mode':'vbr'}
            result = streaming.set_preferences(valid)
            for key,value in valid.items():
                self.assertEqual(result['settings'][key],value)
            # Unsupported overrides produce clear compatibility warnings.
            result = streaming.set_preferences({'encoder':'nvenc','av1_mode':2})
            self.assertTrue(any('NVIDIA NVENC' in warning for warning in result['warnings']))
            self.assertTrue(any('AV1' in warning for warning in result['warnings']))
            result = streaming.set_preferences({'encoder':'vaapi','av1_mode':3,'hevc_mode':3})
            self.assertTrue(any('Main10' in warning for warning in result['warnings']))
            self.assertTrue(any('AV1' in warning for warning in result['warnings']))
            result = streaming.set_preferences({
                'encoder':'vaapi','av1_mode':0,'hevc_mode':0,
                'nvenc_preset':1,'nvenc_twopass':'quarter_res','nvenc_spatial_aq':False,
                'nvenc_vbv_increase':0,'nvenc_h264_cavlc':False,
                'sw_preset':'superfast','sw_tune':'zerolatency','vk_tune':'ll','vk_rc_mode':'cbr'})
            self.assertEqual(result['warnings'],[])
            result = streaming.set_preferences({'encoder':'software','hevc_mode':2})
            self.assertTrue(any('cannot encode HEVC' in warning for warning in result['warnings']))
            result = streaming.restore_defaults()
            self.assertEqual(result['settings'],streaming.default_preferences())
            self.assertEqual(result['warnings'],[])
            saved = streaming.settings()
            self.assertEqual(saved['sunshine'],streaming.default_preferences())
            self.assertNotIn('encoder',saved)
            for key,value in original.items():
                if key!='encoder':
                    self.assertEqual(saved[key],value)
            # Restore defaults and saves never touch an external Sunshine configuration.
            external = root/'external'
            external.mkdir()
            conf = external/'sunshine.conf'
            conf.write_text('capture = kms\nencoder = vaapi\n',encoding='utf-8')
            original_conf = conf.read_bytes()
            external_config = {**original,'managed':False}
            streaming.access.write(settings,external_config)
            with self.assertRaisesRegex(ValueError,'managed Sunshine'):
                streaming.set_preferences({'encoder':'nvenc'})
            with self.assertRaisesRegex(ValueError,'managed Sunshine'):
                streaming.restore_defaults()
            self.assertEqual(conf.read_bytes(),original_conf)
            self.assertEqual(streaming.settings(),external_config)

    def test_effective_encoder_matches_recommendation_and_manual_override(self):
        config = {'managed': True, 'sunshine': streaming.default_preferences()}
        self.assertEqual(streaming._effective_encoder(streaming.stored_preferences(config),
            hardware_fixture(recommended='vaapi')), 'vaapi')
        self.assertEqual(streaming._effective_encoder(streaming.stored_preferences(config),
            hardware_fixture(recommended='nvenc')), 'nvenc')
        self.assertEqual(streaming._effective_encoder(streaming.stored_preferences(config),
            hardware_fixture(recommended='software')), 'software')
        self.assertEqual(streaming._effective_encoder(streaming.stored_preferences(config),
            hardware_fixture(recommended='auto')), 'auto')
        selected = hardware_fixture(recommended='vaapi')
        selected['gpus'][0]['encoders'] = ['vulkan']
        selected['encoders']['vulkan'] = True
        prefs = {**streaming.default_preferences(), 'adapter_name': '/dev/dri/renderD128'}
        self.assertEqual(streaming._effective_encoder(prefs, selected), 'vulkan')
        prefs['encoder'] = 'software'
        self.assertEqual(streaming._effective_encoder(prefs, selected), 'software')

    def test_managed_options_auto_and_overrides_preserve_capture_defaults(self):
        config = {'kind':'portable','managed':True,'nativeCapture':True}
        hardware = hardware_fixture()
        defaults = {'managed':True,'sunshine':streaming.default_preferences()}
        self.assertEqual(streaming.managed_options(defaults,'wayland','DP-1',hardware),
                         ['capture=kwin','output_name=DP-1'])
        self.assertEqual(streaming.managed_options(defaults,'game','',hardware),
                         ['capture=kms'])
        self.assertEqual(streaming.managed_options(defaults,'x11','',hardware),
                         ['capture=x11'])
        software = hardware_fixture(recommended='software')
        self.assertEqual(streaming.managed_options(defaults,'wayland','',software),
                         ['capture=kwin'])
        explicit = {'managed':True,'sunshine':{**streaming.default_preferences(),'encoder':'software'}}
        self.assertEqual(streaming.managed_options(explicit,'wayland','',hardware),
                         ['capture=kwin','encoder=software'])
        unknown = hardware_fixture(recommended='auto')
        self.assertEqual(streaming.managed_options(defaults,'wayland','',unknown),
                         ['capture=kwin'])
        overrides = {
            **streaming.default_preferences(),
            'encoder':'software','adapter_name':'/dev/dri/renderD128','capture':'x11',
            'hevc_mode':3,'av1_mode':2,'qp':30,'min_threads':4,'fec_percentage':25,
            'lan_encryption_mode':1,'sw_preset':'fast','sw_tune':'film',
            'nvenc_preset':5,'nvenc_twopass':'full_res','nvenc_spatial_aq':True,
            'nvenc_vbv_increase':150,'nvenc_h264_cavlc':True,
            'vaapi_quality':'quality','vaapi_rc':'cbr','vaapi_blbrc':True,
            'vaapi_strict_rc_buffer':True,'vk_tune':'ull','vk_rc_mode':'vbr',
        }
        config['sunshine'] = overrides
        self.assertEqual(streaming.managed_options(config,'wayland','DP-1',hardware), [
            'capture=x11','output_name=DP-1','encoder=software',
            'adapter_name=/dev/dri/renderD128','hevc_mode=3','av1_mode=2','qp=30',
            'min_threads=4','fec_percentage=25','lan_encryption_mode=1',
            'sw_preset=fast','sw_tune=film','nvenc_preset=5','nvenc_twopass=full_res',
            'nvenc_spatial_aq=enabled','nvenc_vbv_increase=150','nvenc_h264_cavlc=enabled',
            'vaapi_quality=quality','vaapi_rc=cbr','vaapi_blbrc=enabled',
            'vaapi_strict_rc_buffer=enabled','vk_tune=3','vk_rc_mode=4',
        ])
        # Start host still applies KMS/KWin defaults and Gamescope composition when capture is Automatic.
        config['sunshine'] = streaming.default_preferences()
        with tempfile.TemporaryDirectory() as work:
            native = Path(work)/'sunshine'
            native.touch()
            with (patch.object(streaming,'NATIVE',native),
                  patch.object(streaming,'provider',return_value=('native',str(native),[])),
                  patch.object(streaming,'prepare_managed'),
                  patch.object(streaming,'kms_permission',return_value=True),
                  self.mock_drm_card(work),
                  patch.object(streaming,'detect_hardware',return_value=hardware),
                  patch.object(streaming,'game_display',return_value=Path(work)/'gamescope-3'),
                  patch.object(streaming,'prepare_composition') as compose,
                  patch.object(streaming,'tcp_open',return_value=False),
                  patch.object(streaming,'start_unit') as start):
                self.start_capture_host(config,'game','')
                self.assertEqual(start.call_args.args,
                    (streaming.HOST_UNIT,[native,streaming.sunshine_config(),
                                          'capture=kms']))
                compose.assert_called_once_with(Path(work)/'gamescope-3')
                self.start_capture_host(config,'wayland','DP-1')
                self.assertEqual(start.call_args.args,
                    (streaming.HOST_UNIT,[native,streaming.sunshine_config(),
                                          'capture=kwin','output_name=DP-1']))

    def test_stale_gamescope_socket_is_not_ready(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'gamescope-0'
            with streaming.socket.socket(streaming.socket.AF_UNIX) as stale:
                stale.bind(str(path))
            self.assertTrue(path.is_socket())
            self.assertFalse(streaming.live_gamescope(path))

    def test_session_transition_cannot_start_capture_or_change_displays(self):
        self.sessions.layout = Mock()
        with patch.object(streaming,'session_kind',return_value='transition'):
            with self.assertRaisesRegex(ValueError,'Wait for'):
                self.sessions.begin('device','192.168.10.3',self.preset)
        streaming.start_host.assert_not_called()
        self.assertFalse(self.sessions.layout.mock_calls)

    def test_graphical_session_detection_waits_for_the_gamescope_socket(self):
        explicit = 'Type=wayland\nActive=yes\nRemote=no\nState=active\nDesktop='
        with patch.object(streaming,'successful',side_effect=['5',explicit+'KDE']) as login:
            self.assertEqual(self.session_detector(),'wayland')
            self.assertEqual(login.call_count,2)
        game_socket = Mock(name='compositor socket')
        game_socket.name = 'gamescope-0'
        for ready,expected in ((False,'transition'),(True,'game')):
            game_socket.is_socket.return_value = ready
            with patch.object(streaming,'successful',side_effect=['5',explicit+'gamescope']), \
                    patch.object(streaming.Path,'glob',return_value=[game_socket]), \
                    patch.object(streaming,'live_gamescope',return_value=ready):
                self.assertEqual(self.session_detector(),expected)

    def test_primary_capture_and_rotated_video_dimensions(self):
        landscape = {'enabled':True,'output':'DP-1','mode':'3440x1440@60'}
        portrait = {'enabled':True,'output':'DP-2','mode':'1920x1080@60','orientation':'left','primary':True}
        self.sessions.inventory = lambda: {'connected':[landscape,portrait]}
        self.config['managed'] = True
        data,_ = self.sessions.begin('device','192.168.10.3',self.preset)
        self.assertEqual(data['display']['id'],'DP-2')
        self.assertIn('videoSizeCustom.width=720&videoSizeCustom.height=1280',data['path'])
        streaming.start_host.assert_called_once_with(self.config,'wayland','DP-2')
        width,height = streaming.display_dimensions('720p',landscape)
        self.assertEqual((width,height),(1280,536))
        self.assertEqual(streaming.display_dimensions('1080p'),(1920,1080))
        self.sessions.end('device',data['lease'])
        data,_ = self.sessions.begin('device','192.168.10.3',{**self.preset,'display':'DP-1'})
        self.assertEqual(self.sessions.current['dimensions'],(1280,536))
        self.assertEqual(data['display']['id'],'DP-1')

    def test_primary_capture_falls_back_to_another_managed_output(self):
        self.config['managed'] = True
        output = {'enabled':True,'output':'DP-1','mode':'1920x1080@60'}
        self.sessions.inventory = lambda: {'connected':[output,{**output,'output':'DP-2','primary':True}]}
        streaming.verify_host.side_effect = [ValueError('Capture failed'),None]
        with patch.object(streaming,'stop_unit') as stop_unit:
            data,_ = self.sessions.begin('device','192.168.10.3',self.preset)
        self.assertEqual(data['display']['id'],'DP-1')
        self.assertIn('primary display could not be captured',data['captureNotice'])
        self.assertEqual([call.args[-1] for call in streaming.start_host.call_args_list],['DP-2','DP-1'])
        stop_unit.assert_called_once_with(streaming.HOST_UNIT)

    def test_replacement_failure_detaches_and_recovers(self):
        peer = '192.168.10.3'
        initial,_ = self.sessions.begin('device',peer,self.preset)
        old = self.sessions.current
        old['layoutChanged'] = True
        with (patch.object(streaming,'start_bridge',side_effect=ValueError('bridge failed')),
              patch.object(self.sessions,'recover_layout') as recover):
            with self.assertRaisesRegex(ValueError,'bridge failed'):
                self.sessions.begin('device',peer,dict(self.preset,replaceLease=initial['lease']))
            self.assertIsNone(self.sessions.current)
            self.assertFalse(old.get('restarting'))
            recover.assert_called_once_with(force=True,capture_stopped=True)

    def test_heartbeat_during_clipboard_operation(self):
        peer = '192.168.10.3'
        data,_ = self.sessions.begin('device',peer,self.preset)
        self.sessions.current['resource'] = streaming.WEBRTC+'/9'
        def insert():
            finished = threading.Event()
            def heartbeat():
                self.sessions.refresh('device',data['lease'],client=peer,remote=self.remote)
                finished.set()
            worker = threading.Thread(target=heartbeat)
            worker.start()
            self.assertTrue(finished.wait(2))
            worker.join()
        self.sessions.authorized_input('device',peer,data['lease'],insert)
        self.sessions.current['resource'] = None

    def test_text_insertion_requires_an_authorized_live_stream_and_matching_peer(self):
        address = '192.168.10.3'
        data,_ = self.sessions.begin('device',address,self.preset)
        with self.assertRaises(PermissionError):
            self.sessions.insert_text('device',address,data['lease'],lambda: self.fail('Unconnected stream'))
        self.sessions.current['resource'] = streaming.WEBRTC+'/9'
        try:
            self.assertEqual(self.sessions.insert_text('device',address,data['lease'],lambda: 'sent'),'sent')
            self.assertEqual(self.sessions.insert_text('device',address,data['lease'],lambda: 'sent',
                                                       input_id=data['inputId']),'sent')
            with self.assertRaises(PermissionError):
                self.sessions.insert_text('device',address,data['lease'],lambda: self.fail('Destroyed viewer'),
                                          input_id='older-viewer')
            for device,peer,lease in [('other',address,data['lease']),('device','192.168.10.4',data['lease']),
                                      ('device',address,'old-lease')]:
                with self.assertRaises(PermissionError):
                    self.sessions.insert_text(device,peer,lease,lambda: self.fail('Unauthorized text'))
            self.device['scopes'].remove('streaming')
            with self.assertRaises(PermissionError):
                self.sessions.insert_text('device',address,data['lease'],lambda: self.fail('Revoked access'))
        finally:
            self.sessions.current['resource'] = None

    def test_failed_capture_with_remaining_processes_blocks_recovery(self):
        status = Mock(returncode=0,stdout='LoadState=loaded\nActiveState=failed\nControlGroup=/fake')
        with patch.object(streaming,'command',return_value=status), patch.object(Path,'read_text') as read:
            read.return_value='populated 1\n'
            with self.assertRaisesRegex(ValueError,'capture group'):
                streaming.require_capture_idle()
            read.return_value='populated 0\n'
            streaming.require_capture_idle()

    def test_quality_reconnect_preserves_the_layout_lease(self):
        self.enterContext(patch.object(streaming,'unit_state',return_value='inactive'))
        self.config['managed'] = True
        self.sessions.inventory = lambda: {'connected':[
            {'enabled':True,'output':'DP-1','primary':True,'mode':'1920x1080@60'}]}
        manager = self.sessions.layout = Mock()
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal'
            manager.apply.side_effect = lambda *_: path.touch() or ''
            manager.restore.side_effect = lambda release_capture: release_capture() or path.unlink() or True
            with patch.object(streaming.remote_layout,'journal_path',return_value=path):
                address = '192.168.10.3'
                initial,token = self.sessions.begin('device',address,{**self.preset,'configuration':'adaptive'})
                replacement = {**self.preset,'resolution':'1080p','replaceLease':initial['lease']}
                with self.assertRaises(PermissionError):
                    self.sessions.begin('device','192.168.10.8',replacement)
                data,new_token = self.sessions.begin('device',address,replacement)
                self.assertEqual(data['lease'],initial['lease'])
                self.assertNotEqual(token,new_token)
                self.assertTrue(path.exists())
                manager.restore.assert_not_called()
                manager.apply.assert_called_once()
                self.sessions.end('device',data['lease'])
                manager.restore.assert_called_once()
                self.assertFalse(path.exists())

    def test_viewer_limit_notice_does_not_skip_physical_layout_restoration(self):
        self.config['managed'] = True
        self.sessions.inventory = lambda: {'connected':[
            {'enabled':True,'output':'DP-1','primary':True,'mode':'2160x3840@60'}]}
        manager = self.sessions.layout = Mock()
        path = streaming.remote_layout.journal_path()
        manager.apply.side_effect = lambda *_: path.touch() or ''
        manager.restore.side_effect = lambda release_capture: release_capture() or path.unlink() or True
        with patch.object(streaming,'unit_state',return_value='inactive'):
            data,_ = self.sessions.begin('device','192.168.10.3',
                dict(self.preset,configuration='profile',resolution='display'))
            self.assertIn('Stream limited',data['captureNotice'])
            self.assertEqual(self.sessions.recovery_status(),'temporary')
            self.sessions.end('device',data['lease'])
            manager.restore.assert_called_once_with(streaming.require_capture_idle)
            self.assertFalse(path.exists())

    def test_physical_layout_changes_require_idle_capture_before_start(self):
        self.config['managed'] = True
        manager = self.sessions.layout = Mock()
        with patch.object(streaming,'unit_state',return_value='active'):
            manager.apply.return_value = ''
            for selection in ('adaptive','profile'):
                with self.assertRaisesRegex(ValueError,'Stop Remote Streaming'):
                    self.sessions.begin('device','192.168.10.3',dict(self.preset,configuration=selection))
        manager.apply.assert_not_called()
        streaming.start_host.assert_not_called()
        self.stop.assert_not_called()

    def test_pending_recovery_allows_streaming_without_display_changes(self):
        self.sessions.layout = Mock()
        self.sessions.layout.restore.return_value = False
        self.sessions.layout.apply.return_value = ''
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal'
            path.touch()
            with patch.object(streaming.remote_layout,'journal_path',return_value=path):
                with self.assertRaisesRegex(ValueError,'Resolve display recovery'):
                    self.sessions.begin('device','192.168.10.3',{**self.preset,'configuration':'profile'})
                self.sessions.layout.apply.assert_not_called()
                self.assertIsNone(self.sessions.current)
                reply,_ = self.sessions.begin('device','192.168.10.3',{**self.preset,'configuration':'adaptive'})
                self.sessions.layout.apply.assert_not_called()
                self.assertIn('Streaming with the current layout',reply['captureNotice'])
                self.assertEqual(self.sessions.recovery_status(),'pending')
                self.sessions.end('device',reply['lease'])
                self.sessions.layout.restore.assert_not_called()
                self.assertTrue(path.is_file())

    def test_exhausted_recovery_still_reconciles_a_verified_layout(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal'
            path.touch()
            self.sessions.layout = Mock()
            self.sessions.layout.restore.return_value = True
            self.sessions.recovery_budget_blocked = True
            with patch.object(streaming.remote_layout,'journal_path',return_value=path):
                self.assertTrue(self.sessions.recover_layout())
                self.sessions.layout.restore.assert_called_once_with(streaming.require_capture_idle)
                self.stop.assert_not_called()

    def test_recovery_waits_for_desktop_and_retries_readiness_without_a_client(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal'
            path.touch()
            self.sessions.layout = Mock()
            self.sessions.layout.restore.side_effect = [
                ValueError('KScreen is still loading'),ValueError('KScreen is still loading'),
                ValueError('KScreen is still loading'),True]
            with (patch.object(streaming.remote_layout,'journal_path',return_value=path),
                  patch.object(streaming,'session_kind',side_effect=['game','wayland','wayland','wayland','wayland']),
                  patch.object(streaming.bcm_log,'record') as record,
                  patch.object(streaming.time,'monotonic',side_effect=[0,15,30,60,120])):
                self.assertFalse(self.sessions.recover_layout())
                self.sessions.layout.restore.assert_not_called()
                for _ in range(3):
                    self.assertFalse(self.sessions.recover_layout())
                self.assertTrue(self.sessions.recover_layout())
                self.assertEqual(self.sessions.layout.restore.call_count,4)
                self.assertEqual(record.call_count,1)
                self.assertFalse(self.sessions.recovery_budget_blocked)

    def test_twenty_stream_cycles_recover_layout_across_connection_modes(self):
        self.enterContext(patch.object(streaming,'unit_state',return_value='inactive'))
        self.config['managed'] = True
        self.sessions.inventory = lambda: {'connected':[
            {'enabled':True,'output':'DP-1','primary':True,'mode':'1920x1080@60'}]}
        layout = self.sessions.layout = Mock()
        original = b'original layout'
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal'
            def apply(selection, _):
                if selection != 'current':
                    path.write_bytes(original)
                return ''
            layout.apply.side_effect = apply
            def restore(release_capture):
                release_capture()
                self.assertEqual(path.read_bytes(),original)
                path.unlink()
                return True
            layout.restore.side_effect = restore
            with patch.object(streaming.remote_layout,'journal_path',return_value=path):
                previous = None
                for cycle in range(20):
                    config = ('adaptive','profile','current')[cycle%3]
                    mode = ('https','tailscale','http')[(cycle//3)%3]
                    bind, peer, endpoint = {
                        'https':('192.168.10.2','192.168.10.3','https://pc.example.test'),
                        'tailscale':('100.100.10.2','100.100.10.3','https://pc.fixture.ts.net:8766'),
                        'http':('192.168.10.2','192.168.10.3','http://192.168.10.2:8765'),
                    }[mode]
                    self.remote.update(mode=mode,bind=bind,endpoint=endpoint,origin=endpoint,prefix=24)
                    data = {**self.preset,'configuration':config,'profile':'Fixture'}
                    with self.subTest(cycle=cycle,mode=mode,configuration=config):
                        if cycle%5 == 4:
                            with patch.object(streaming,'start_bridge',side_effect=ValueError('bridge failed')), \
                                    self.assertRaisesRegex(ValueError,'bridge failed'):
                                self.sessions.begin('device',peer,data)
                        else:
                            reply,_ = self.sessions.begin('device',peer,data)
                            self.assertEqual(path.exists(),config != 'current')
                            if previous is not None:
                                self.sessions.end('device',previous)
                                self.assertIsNotNone(self.sessions.current)
                            previous = reply['lease']
                            if cycle%5 == 3:
                                self.sessions.close()
                                self.sessions = streaming.Sessions(self.remote,self.sessions.inventory,layout)
                                self.addCleanup(self.sessions.close)
                            else:
                                self.sessions.end('device',previous)
                        self.assertIsNone(self.sessions.current)
                        self.assertFalse(path.exists())

    def test_disabling_another_connection_preserves_the_active_stream(self):
        https = self.remote
        http = {'mode':'http','enabled':True,'prefix':24,'bind':'192.168.10.2',
                'endpoint':'http://192.168.10.2:8765','origin':'http://192.168.10.2:8765',
                'staticDirectory':'/local/app'}
        entries = {'https':https,'http':http}
        with patch.object(streaming.access,'settings',return_value={'connections':entries}):
            reply,_ = self.sessions.begin('device','192.168.10.3',self.preset,remote=https)
            lease = reply['lease']
            entries['http'] = {**http,'enabled':False}
            self.sessions.end('device',lease,remote=http)
            self.assertEqual(self.sessions.current['id'],lease)
            self.assertTrue(self.sessions.authorized(self.sessions.current))
            with self.assertRaises(PermissionError):
                self.sessions.refresh('device',lease,remote=http)
            self.stop.assert_not_called()
            self.sessions.end(remote=https)
            self.stop.assert_called_once()

    def test_tailnet_peer_and_media_candidates_are_separate_from_https_proxy(self):
        config = {**self.remote,'mode':'tailscale','bind':'100.100.10.2',
                  'endpoint':'https://pc.fixture.ts.net:8443','origin':'https://pc.fixture.ts.net:8443'}
        self.assertTrue(streaming.local_app(config))
        self.assertTrue(streaming.access.tail_ipv4('100.100.10.3'))
        self.assertFalse(streaming.access.tail_ipv4('127.0.0.1'))
        self.assertFalse(streaming.local_app({**config,'mode':'http'}))
        self.enterContext(patch.object(streaming.access,'settings',return_value={'connections':{'tailscale':config}}))
        _, cookie = self.sessions.begin('device','100.100.10.3',self.preset,remote=config)
        fr = (b'a=x-moonlight-host-id:8\r\na=x-moonlight-app-id:30\r\n'
              b'a=x-moonlight-mode:1280x720x30\r\na=x-moonlight-bitrate:4000\r\na=x-moonlight-hdr:0\r\n')
        peer = b'a=candidate:1 1 udp 100 100.100.10.3 50000 typ host\r\n'
        host = b'a=candidate:1 1 udp 100 100.100.10.2 48950 typ host\r\n'
        lan = b'a=candidate:2 1 udp 100 192.168.10.3 50000 typ host\r\n'
        mdns = b'a=candidate:3 1 udp 100 6b21b649-7759-4973-89a8-88dbb5d174f6.local 50000 typ host\r\n'

        @contextmanager
        def bridge(_config, method, route, *, body=None, **_kwargs):
            self.assertEqual((method,route,body),('POST',streaming.WEBRTC,fr+peer))
            response = io.BytesIO(b'v=0\r\n'+lan+host)
            response.status = 201
            response.getheader = lambda key, default=None: {
                'Location':'/bcm-streaming/api/host/stream/webrtc/12', 'Content-Type':'application/sdp'
            }.get(key,default)
            response.headers = Message()
            yield response

        with patch.object(streaming,'bridge',side_effect=bridge):
            code, answer, _, _ = self.sessions.forward(cookie,'100.100.10.3','POST',
                streaming.PREFIX+streaming.WEBRTC,{'Content-Type':'application/sdp'},fr+lan+mdns+peer,remote=config)
        self.assertEqual((201,b'v=0\r\n'+host),(code,answer))
        self.sessions.current['resource'] = None

    def test_lan_signaling_maps_browser_mdns_candidates_to_the_approved_client(self):
        offer = (b'a=x-moonlight-host-id:8\r\na=x-moonlight-app-id:30\r\n'
                 b'a=x-moonlight-mode:1280x720x30\r\na=x-moonlight-bitrate:4000\r\na=x-moonlight-hdr:0\r\n')
        host = b'a=candidate:1 1 udp 100 192.168.10.2 48950 typ host\r\n'
        mdns = b'a=candidate:2 1 udp 100 6b21b649-7759-4973-89a8-88dbb5d174f6.local 50000 typ host\r\n'
        mapped = b'a=candidate:2 1 udp 100 192.168.10.3 50000 typ host\r\n'
        ignored = (b'a=candidate:3 1 udp 100 192.168.10.4 50000 typ host\r\n'
                   + mdns.replace(b'50000',b'65536')
                   + mdns.replace(b'typ host',b'typ relay')
                   + mdns.replace(b'udp',b'tcp')
                   + mdns.replace(b'.local',b'.example'))
        end = b'a=end-of-candidates\r\n'

        @contextmanager
        def bridge(_config, method, route, *, body=None, **_kwargs):
            if method == 'POST':
                self.assertEqual((route,body),(streaming.WEBRTC,offer+mapped+end))
                response = io.BytesIO(host+mdns)
            elif method == 'PATCH':
                self.assertEqual((route,body),(streaming.WEBRTC+'/12',mapped+end))
                response = io.BytesIO()
            else:
                self.assertEqual((method,route,body),('DELETE',streaming.WEBRTC+'/12',None))
                response = io.BytesIO()
            response.status = 201 if method == 'POST' else 204
            response.getheader = lambda key, default=None: {
                'Location':'/bcm-streaming/api/host/stream/webrtc/12', 'Content-Type':'application/sdp'
            }.get(key,default)
            response.headers = Message()
            yield response

        for mode, origin in [('http','http://192.168.10.2:8765'),
                             ('https','https://pc.example.test')]:
            with self.subTest(mode=mode):
                config = {**self.remote, 'mode':mode, 'prefix':24, 'endpoint':origin, 'origin':origin}
                with (patch.object(streaming.access,'settings',return_value={'connections':{mode:config}}),
                      patch.object(streaming,'bridge',side_effect=bridge)):
                    _, cookie = self.sessions.begin('device','192.168.10.3',self.preset,remote=config)
                    with self.assertRaises(PermissionError):
                        self.sessions.forward(cookie,'192.168.10.4','POST',streaming.PREFIX+streaming.WEBRTC,
                                              {'Content-Type':'application/sdp'},offer+mdns,remote=config)
                    code, answer, _, _ = self.sessions.forward(
                        cookie,'192.168.10.3','POST',streaming.PREFIX+streaming.WEBRTC,
                        {'Content-Type':'application/sdp'},offer+mdns+ignored+end,remote=config)
                    self.assertEqual((201,host),(code,answer))
                    code, _, _, _ = self.sessions.forward(
                        cookie,'192.168.10.3','PATCH',streaming.PREFIX+streaming.WEBRTC+'/12',
                        {'Content-Type':'application/trickle-ice-sdpfrag'},mdns+ignored+end,remote=config)
                    self.assertEqual(code,204)
                    self.sessions.end(remote=config)

    def test_local_http_enforces_lan_and_keeps_its_cookie_separate(self):
        url = 'http://192.168.10.2:8765'
        config = {**self.remote,'mode':'http','prefix':24,'endpoint':url,'origin':url}
        self.assertTrue(streaming.local_app(config))
        self.assertFalse(streaming.local_app({**config,'origin':'http://elsewhere.test:8765'}))
        self.assertFalse(streaming.local_app({**config,'staticDirectory':None}))
        self.assertTrue(self.peer_check(config,'192.168.10.3'))
        self.assertFalse(self.peer_check(config,'192.168.11.3'))
        token = 'a'*43
        self.assertEqual(streaming.cookie_token('bcmStreamingHttp='+token,'http'),token)
        self.assertIsNone(streaming.cookie_token('bcmStreaming='+token,'http'))
        self.assertIsNone(streaming.cookie_token('bcmStreamingHttp='+token))

    def test_streaming_removal_keeps_data_when_display_recovery_fails(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            settings = root/'settings.json'
            settings.touch()
            with (patch.object(streaming,'ROOT',root),
                  patch.object(streaming,'stop_and_restore',side_effect=ValueError('Reconnect displays')),
                  patch.object(streaming,'remove_capture_permissions') as remove_permissions):
                with self.assertRaisesRegex(ValueError,'Reconnect displays'):
                    streaming.remove()
            self.assertTrue(settings.is_file())
            remove_permissions.assert_not_called()

    def test_removal_preserves_existing_sunshine_data(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            config = root/'configuration'
            package = root/'bridge'/'version'
            existing = root/'sunshine'
            config.mkdir()
            package.mkdir(parents=True)
            existing.mkdir()
            preferences = existing/'sunshine.conf'
            preferences.write_text('existing installation')
            with (patch.object(streaming,'ROOT',config), patch.object(streaming,'ARTIFACTS',package.parent),
                  patch.object(streaming.access,'clear_streaming_permissions') as clear):
                streaming.remove()
            self.assertFalse(config.exists())
            self.assertFalse(package.parent.exists())
            self.assertEqual(preferences.read_text(),'existing installation')
            clear.assert_called_once()

    def test_verify_host_requires_fresh_log_and_https_readiness(self):
        self.enterContext(patch.object(streaming,'capture_log',self.capture_log_original))
        config = {**self.config, 'managed': True, 'kind': 'portable'}
        root = streaming.sunshine_config().parent
        root.mkdir(parents=True, exist_ok=True)
        log = root/'sunshine.log'
        log.write_text('old run\nFound H.264 encoder: libx264 [software]\n')
        key = streaming._log_key(config)
        try:
            # A stale log from an earlier run cannot satisfy the new startup.
            streaming._START_MARKERS[key] = streaming._log_marker(config)
            with patch.object(streaming,'tcp_open',return_value=True), \
                 patch.object(streaming,'time') as clock:
                clock.monotonic.side_effect = [0, 100]
                clock.sleep.return_value = None
                with self.assertRaisesRegex(ValueError,'initialize screen capture or an encoder'):
                    self.verify_host_original(config,seconds=1)
            streaming._START_MARKERS[key] = streaming._log_marker(config)
            with log.open('a') as output:
                output.write('Unable to initialize capture method\n')
            with patch.object(streaming,'tcp_open',return_value=False), self.assertRaisesRegex(ValueError,'display capture'):
                self.verify_host_original(config,seconds=0)
            # A rotated fresh log with an encoder and the HTTPS port reaches ready.
            log.unlink()
            log.write_text('current run\nFound H.264 encoder: libx264 [software]\n')
            streaming._START_MARKERS[key] = (0, 0)
            with patch.object(streaming,'tcp_open',return_value=True):
                self.verify_host_original(config,seconds=1)
            # Missing GameStream HTTPS readiness is reported separately.
            streaming._START_MARKERS[key] = (0, 0)
            with patch.object(streaming,'tcp_open',side_effect=lambda port: port == 47989), \
                 patch.object(streaming,'time') as clock:
                clock.monotonic.side_effect = [0, 100]
                clock.sleep.return_value = None
                with self.assertRaisesRegex(ValueError,'GameStream HTTPS'):
                    self.verify_host_original(config,seconds=1)
        finally:
            streaming._START_MARKERS.pop(key, None)

    def test_viewer_errors_do_not_forward_local_response_data(self):
        peer = '192.168.10.3'
        _, cookie = self.sessions.begin('device',peer,self.preset)
        response = io.BytesIO(b'private fixture')
        response.status = 503
        with patch.object(streaming,'bridge',return_value=nullcontext(response)):
            result = self.sessions.forward(cookie,peer,'GET',streaming.PREFIX+'stream.html',{},b'')
        self.assertEqual(result,(503,b'Local streaming request failed.','text/plain',{}))

    def test_viewer_html_bootstraps_theme_background_with_valid_csp(self):
        peer = '192.168.10.3'
        _, cookie = self.sessions.begin('device',peer,self.preset)
        html = b'<!doctype html><html><head></head><body><div id=root></div><script src=stream.js></script></body></html>'
        response = io.BytesIO(html)
        response.status = 200
        response.headers = Mock()
        response.headers.get_all.return_value = []
        response.getheader = lambda name, default=None: 'text/html' if name == 'Content-Type' else default
        with patch.object(streaming,'bridge',return_value=nullcontext(response)):
            status, body, mime, extra = self.sessions.forward(cookie,peer,'GET',streaming.PREFIX+'stream.html',{},b'')
        self.assertEqual(status,200)
        self.assertEqual(mime,'text/html')
        self.assertIn(b'background:var(--bg,#090a0f)!important',body)
        self.assertIn(b'const bg="#090a0f"',body)
        self.assertIn('Content-Security-Policy',extra)
        self.assertEqual(extra['Content-Security-Policy'],streaming.stream_csp(body))
        self.assertIn("'sha256-",extra['Content-Security-Policy'])

    def test_bridge_errors_keep_service_responses_out_of_setup_and_logs(self):
        for status in (200,401,403,404,500):
            with self.subTest(status=status):
                response = io.BytesIO(b'Moonlight error: token=super-secret-value pairing failed')
                response.status = status
                response.reason = 'Pairing failed'
                with (patch.object(streaming,'bridge',return_value=nullcontext(response)),
                      patch.object(streaming.bcm_log,'record') as record,
                      self.assertRaises(ValueError) as caught):
                    self.bridge_json_original(self.config,'GET','api/host?host_id=8')
                message = str(caught.exception)
                self.assertIn('setup',message)
                if status != 200:
                    self.assertIn(f'HTTP {status}',message)
                    record.assert_called_once_with('streaming',f'bridge-http-{status}')
                else:
                    self.assertEqual(record.call_args.args[:2],('streaming','invalid-bridge-response'))
                for text in (message,str(record.call_args)):
                    self.assertNotIn('pairing',text.lower())
                    self.assertNotIn('host_id',text)
                    self.assertNotIn('super-secret-value',text)

    def test_game_mode_start_failure_stops_services_and_records_error(self):
        self.config['managed'] = True
        self.sessions.layout = Mock()
        self.sessions.inventory = Mock(side_effect=AssertionError('Game Mode does not inspect layout'))
        streaming.bridge_json.return_value = {'host':{'paired':'NotPaired','current_game':0}}
        with (patch.object(streaming,'session_kind',return_value='game'),
              patch.object(streaming.bcm_log,'record') as record,
              self.assertRaisesRegex(ValueError,'Run Remote Streaming setup again') as caught):
            self.sessions.begin('device','192.168.10.3',{**self.preset,'configuration':'adaptive'})
        self.stop.assert_called_once()
        self.assertFalse(self.sessions.layout.mock_calls)
        record.assert_called_once_with('streaming','game-capture-failed',caught.exception)

    def test_setup_requires_external_credentials_and_rejects_pending_requests(self):
        streaming.bridge_json.return_value = {'host':{'paired':'NotPaired'}}
        with (patch.object(streaming,'sunshine_api') as api,
              patch.object(streaming,'bridge') as bridge):
            with self.assertRaisesRegex(ValueError,'existing Sunshine credentials to finish streaming setup'):
                streaming.configure_services('','',streaming.SUNSHINE_PORT)
            api.assert_not_called()
            api.return_value = {'pairings':[{'id':'other'}]}
            with self.assertRaisesRegex(ValueError,'pending requests in Sunshine'):
                streaming.configure_services('name','password',streaming.SUNSHINE_PORT)
            bridge.assert_not_called()

    def test_sunshine_service_management_five_states(self):
        settings = {'managed': True, 'kind': 'portable'}
        with patch.object(streaming,'installed',return_value=False), \
             patch.object(streaming,'settings',return_value=settings), \
             patch.object(streaming,'selected',return_value=True), \
             patch.object(streaming,'streaming_enabled',return_value=True):
            result = streaming.status(remote={})
        self.assertEqual(result['serviceState'],'unavailable')
        self.assertTrue(result['serviceMessage'])
        with patch.object(streaming,'installed',return_value=True), \
             patch.object(streaming,'settings',return_value=settings), \
             patch.object(streaming,'streaming_enabled',return_value=True), \
             patch.object(streaming,'bridge_pairing_status',return_value=None):
            result = streaming.status(remote={})
        self.assertEqual(result['serviceState'],'unconfigured')
        self.assertEqual(result['serviceMessage'],'Set up Remote Streaming in the Manager.')
        unpaired_settings = {**settings, 'hostId': 7}
        with patch.object(streaming,'installed',return_value=True), \
             patch.object(streaming,'settings',return_value=unpaired_settings), \
             patch.object(streaming,'streaming_enabled',return_value=True), \
             patch.object(streaming,'bridge_pairing_status',return_value=False):
            result = streaming.status(remote={})
        self.assertEqual(result['serviceState'],'unpaired')
        self.assertEqual(result['serviceMessage'],'Finish Remote Streaming setup in the Manager.')
        self.assertTrue(result['hostConfigured'])
        self.assertFalse(result['paired'])
        paired_settings = {**settings, 'hostId': 7, 'appId': 30}
        with patch.object(streaming,'installed',return_value=True), \
             patch.object(streaming,'settings',return_value=paired_settings), \
             patch.object(streaming,'streaming_enabled',return_value=True), \
             patch.object(streaming,'bridge_pairing_status',return_value=True):
            result = streaming.status(remote={})
        self.assertEqual(result['serviceState'],'paired')
        self.assertEqual(result['serviceMessage'],'Remote Streaming is ready.')
        self.assertTrue(result['configured'])
        self.assertTrue(result['paired'])
        with patch.object(streaming,'settings',side_effect=ValueError('broken settings')):
            result = streaming.status(remote={})
        self.assertEqual(result['serviceState'],'error')
        self.assertIn('could not be read',result['serviceMessage'])

    def test_update_layout_live_virtual_and_rejects_physical_or_game_mode(self):
        calls = []

        class FakeLayout:
            class FakeProfiles:
                def load(self):
                    return {'streamingProfiles': {'a' * 32: {'name': 'Saved'}}}
            profiles = FakeProfiles()

            def update_virtual_layout(self, session, display, physical_mode, custom=None):
                calls.append((session, display['id'], physical_mode, custom))
                return {'realign': physical_mode == 'custom', 'physicalMode': physical_mode, 'virtualPhase': physical_mode}

        sessions = streaming.Sessions({}, layout=FakeLayout())
        sessions.current = {
            'id': 'lease-1',
            'device': 'dev-1',
            'client': '127.0.0.1',
            'remote': None,
            'inputId': 'inp-1',
            'resource': 'res-1',
            'deadline': streaming.time.monotonic() + 60,
            'mode': 'wayland',
            'virtual': {'id': 'Virtual-BCM1'},
            'physicalMode': 'keep',
            'streamingProfile': '',
            'isolate': False,
            'exclusive': False,
        }
        with (patch.object(sessions, 'authorized', return_value=True),
              patch.object(streaming, 'active', return_value=True)):
            # Live temporary custom layout works without altering saved profile ID
            res = sessions.update_layout('dev-1', '127.0.0.1', {
                'lease': 'lease-1', 'inputId': 'inp-1', 'physicalMode': 'custom',
                'streamingSnapshot': {'name': 'Temporary'}, 'temporary': True,
            })
            self.assertTrue(res['ok'])
            self.assertTrue(res['realign'])
            self.assertTrue(res['temporary'])
            self.assertEqual(sessions.current['physicalMode'], 'custom')
            self.assertEqual(sessions.current['streamingProfile'], '')
            self.assertTrue(sessions.current['isolate'])
            self.assertTrue(sessions.current['realign'])
            self.assertTrue(sessions.current['realignFromLayout'])
            self.assertEqual(len(calls), 1)
            # Subsequent heartbeat must NOT duplicate realign already returned by update_layout.
            report = {}
            self.assertTrue(sessions.refresh('dev-1', 'lease-1', client='127.0.0.1', report=report, input_id='inp-1'))
            self.assertTrue(report['exclusive'])
            self.assertNotIn('realign', report)

            # Reject on physical display stream
            sessions.current['virtual'] = None
            with self.assertRaisesRegex(ValueError, 'Virtual Display'):
                sessions.update_layout('dev-1', '127.0.0.1', {
                    'lease': 'lease-1', 'inputId': 'inp-1', 'physicalMode': 'keep',
                })

            # Reject in Game Mode
            sessions.current['virtual'] = {'id': 'Virtual-BCM1'}
            sessions.current['mode'] = 'game'
            with self.assertRaisesRegex(ValueError, 'KDE Plasma Wayland'):
                sessions.update_layout('dev-1', '127.0.0.1', {
                    'lease': 'lease-1', 'inputId': 'inp-1', 'physicalMode': 'keep',
                })

            # Unauthorized caller rejected
            sessions.current['mode'] = 'wayland'
            with self.assertRaises(PermissionError):
                sessions.update_layout('other', '127.0.0.1', {
                    'lease': 'lease-1', 'inputId': 'inp-1', 'physicalMode': 'keep',
                })
