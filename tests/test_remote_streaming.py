"""Regression tests for the local streaming lease and the optional component."""
from contextlib import contextmanager, nullcontext
from email.message import Message
from importlib import import_module
import io
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

class RemoteStreamingTests(unittest.TestCase):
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
        import component_state, bcm_paths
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
            backend = bcm_paths.data_dir(root)/'backend'
            backend.mkdir(parents=True)
            (backend/'remote_desktop.py').touch()
            with patch.object(Path,'home',return_value=root):
                component_state.set_enabled('remote-input',False,root)
                self.assertIn('remote-desktop',path.read_text())
                self.assertNotIn('remote-streaming',path.read_text())
                self.assertFalse(component_state.enabled('remote-streaming',root))
                (backend/'remote_streaming.py').touch()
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
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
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
        self.enterContext(patch.object(streaming,'verify_host'))
        self.enterContext(patch.object(streaming,'capture_log',return_value=''))
        self.enterContext(patch.object(streaming,'desktop_entry'))
        self.enterContext(patch.object(streaming,'start_bridge'))
        self.enterContext(patch.object(streaming,'bridge_json',return_value={
            'host':{'paired':'Paired','current_game':0}}))
        self.stop = self.enterContext(patch.object(streaming,'stop',return_value=None))
        self.enterContext(patch.object(streaming,'remember_audio_output'))
        self.addCleanup(self.sessions.close)

    def test_virtual_audio_default_is_restored_only_when_sunshine_still_owns_it(self):
        with tempfile.TemporaryDirectory() as work, patch.object(streaming,'ROOT',Path(work)), \
                patch.object(streaming,'active',return_value=False), \
                patch.object(streaming,'default_audio_output',return_value='sink-sunshine-stereo') as selected, \
                patch.object(streaming,'successful',return_value='1\tphysical-sink\tdriver\n') as command:
            path = streaming.audio_recovery_path()
            path.write_text('{"sink":"physical-sink"}')
            path.chmod(0o600)
            streaming.restore_audio_output()
            command.assert_called_with('pactl','set-default-sink','physical-sink',timeout=3)
            self.assertFalse(path.exists())
            command.reset_mock()
            path.touch(mode=0o600)
            path.write_text('{"sink":"physical-sink"}')
            selected.return_value = 'user-selected-sink'
            streaming.restore_audio_output()
            command.assert_not_called()
            self.assertFalse(path.exists())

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
            layout.retry_restore.assert_called_once()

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

    def test_deployed_provider_launches_kms_and_kwin_with_one_private_profile(self):
        config = {**self.config,'managed':True,'nativeCapture':True,'kind':'portable'}
        with tempfile.TemporaryDirectory() as work:
            native = Path(work)/'sunshine'
            native.touch()
            with (patch.object(streaming,'NATIVE',native),
                  patch.object(streaming,'provider',return_value=('native',str(native),[])),
                  patch.object(streaming,'prepare_managed'),
                  patch.object(streaming,'kms_permission',return_value=True),
                  patch.object(streaming,'game_display',return_value=Path(work)/'gamescope-3'),
                  patch.object(streaming,'prepare_composition') as compose,
                  patch.object(streaming.Path,'glob',return_value=[Path(work)]),
                  patch.object(streaming,'tcp_open',return_value=False),
                  patch.object(streaming,'start_unit') as start):
                for session,method in [('game','kms'),('wayland','kwin')]:
                    self.start_capture_host(config,session)
                    self.assertEqual(start.call_args.args,
                        (streaming.HOST_UNIT,[native,streaming.sunshine_config(),'capture='+method]))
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
        with tempfile.TemporaryDirectory() as work:
            native = Path(work)/'sunshine'
            native.touch()
            with (patch.object(streaming,'NATIVE',native),
                  patch.object(streaming,'provider',return_value=('native',str(native),[])),
                  patch.object(streaming,'prepare_managed'),
                  patch.object(streaming,'kms_permission',return_value=True),
                  patch.object(streaming,'game_display',return_value=Path(work)/'gamescope-3'),
                  patch.object(streaming,'prepare_composition'),
                  patch.object(streaming.Path,'glob',return_value=[Path(work)]),
                  patch.object(streaming,'tcp_open',return_value=False),
                  patch.object(streaming,'start_unit') as start):
                for session,method in [('wayland','kwin'),('game','kms')]:
                    for encoder,expected in [
                        ('auto',[native,streaming.sunshine_config(),'capture='+method]),
                        ('software',[native,streaming.sunshine_config(),'capture='+method,'encoder=software']),
                    ]:
                        config['encoder'] = encoder
                        self.start_capture_host(config,session)
                        self.assertEqual(start.call_args.args,(streaming.HOST_UNIT,expected))
                before = start.call_count
                config['encoder'] = 'vaapi'
                with self.assertRaisesRegex(ValueError,'Automatic or Software'):
                    self.start_capture_host(config,'wayland')
                self.assertEqual(start.call_count,before)
                for invalid in ('vaapi','Software','nvenc',True,None):
                    with self.assertRaisesRegex(ValueError,'Automatic or Software'):
                        streaming.validate_encoder(invalid)
                with self.assertRaisesRegex(ValueError,'Automatic or Software'):
                    streaming.encoder_preference({'managed':True,'encoder':'vaapi'})
                self.assertEqual(streaming.encoder_preference({'managed':False,'encoder':'vaapi'}),'auto')

    def test_encoder_preference_persists_and_preserves_external_configuration(self):
        root = streaming.ROOT / 'encoder-case'
        root.mkdir(mode=0o700, parents=True)
        settings = root/'settings.json'
        original = {'kind':'native','managed':True,'hostId':8,'appId':30,
                    'sunshinePort':47989,'bridgeHeader':'fixture'}
        def read_settings():
            return streaming.access.read(settings,{})
        with (patch.object(Path,'home',return_value=streaming.HOME),
              patch.object(streaming,'ROOT',root), patch.object(streaming,'SETTINGS',settings),
              patch.object(streaming.access,'ROOT',root),
              patch.object(streaming,'settings',side_effect=read_settings),
              patch.object(streaming,'installed',return_value=True),
              patch.object(streaming,'capture_log',return_value='')):
            streaming.access.write(settings,original)
            self.assertEqual(streaming.encoder_preference(),'auto')
            result = streaming.set_encoder('software')
            self.assertEqual(result['encoder'],'software')
            self.assertEqual(streaming.settings(),{**original,'encoder':'software'})
            self.assertEqual(settings.stat().st_mode & 0o777,0o600)
            for invalid in ('vaapi','Software',True,None,'nvenc'):
                with self.assertRaisesRegex(ValueError,'Automatic or Software'):
                    streaming.set_encoder(invalid)
            self.assertEqual(streaming.settings()['encoder'],'software')
            result = streaming.set_encoder('auto')
            self.assertEqual(result['encoder'],'auto')
            self.assertEqual({key:value for key,value in streaming.settings().items() if key!='encoder'},original)
        with (patch.object(streaming,'settings',return_value={'kind':'native','managed':False}),
              patch.object(streaming.access,'write') as write):
            with self.assertRaisesRegex(ValueError,'managed Sunshine'):
                streaming.set_encoder('software')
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

    def test_quality_reconnect_preserves_the_layout_lease(self):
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
                self.assertEqual(self.sessions.layout.apply.call_args.args[0],'current')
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
                  patch.object(streaming.time,'monotonic',side_effect=[0,15,30,60,120])):
                self.assertFalse(self.sessions.recover_layout())
                self.sessions.layout.restore.assert_not_called()
                for _ in range(3):
                    self.assertFalse(self.sessions.recover_layout())
                self.assertTrue(self.sessions.recover_layout())
                self.assertEqual(self.sessions.layout.restore.call_count,4)
                self.assertFalse(self.sessions.recovery_budget_blocked)

    def test_twenty_stream_cycles_recover_layout_across_connection_modes(self):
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
