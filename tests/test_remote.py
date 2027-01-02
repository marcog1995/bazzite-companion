"""Remote config transactions and authenticated HTTPS, with isolated state."""
from collections import deque
from base64 import urlsafe_b64decode
from contextlib import ExitStack, closing
from copy import deepcopy
from http.client import HTTPConnection, HTTPResponse, HTTPSConnection
from io import BytesIO, StringIO
import errno
import importlib
import json
import os
from pathlib import Path
import runpy
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlsplit
from zipfile import ZipFile

from build_release import SRC_DIR, build_pyz, current_version

sys.path.insert(0, str(SRC_DIR))
import release_manager


class FakeDNSResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit=-1):
        return self.body if limit < 0 else self.body[:limit]


class FakeDNSOpener:
    def __init__(self, respond):
        self.respond = respond
        self.requests = []

    def open(self, request, timeout=None):
        headers = {key.lower(): value for key, value in request.header_items()}
        payload = request.data
        record = {'method':request.get_method(), 'url':request.full_url,
                  'path':urlsplit(request.full_url).path, 'headers':headers,
                  'data':json.loads(payload.decode('utf-8')) if payload else None,
                  'timeout':timeout}
        self.requests.append(record)
        status, body = self.respond(record)
        if status >= 400:
            raise HTTPError(request.full_url, status, 'fixture error', None, None)
        return FakeDNSResponse(body)


class RemoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        archive = build_pyz(current_version(), directory)
        payload = directory / 'payload'
        release_manager.extract_payload(archive, payload)
        cls.payload = payload
        sys.path.insert(0, str(payload))
        cls.addClassCleanup(sys.path.remove, str(payload))
        cls.backend = importlib.import_module('remote_server')
        cls.manager = importlib.import_module('manager')
        cls.transaction = importlib.import_module('config_transaction')
        cls.access = cls.backend.access
        cls.acme = cls.backend.remote_acme
        cls.sync = cls.backend.sync
        cls.certificate = directory / 'cert.pem'
        cls.key = directory / 'key.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-keyout', str(cls.key), '-out', str(cls.certificate), '-days', '1',
                        '-subj', '/CN=pc.example.test', '-addext', 'subjectAltName=DNS:pc.example.test'],
                       check=True, capture_output=True)
        cls.key.chmod(0o600)

    def setUp(self):
        stack = self.enterContext(ExitStack())
        home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(Path, 'home', return_value=home))
        metadata = home/'.local/share/bazzite-companion-manager/backend/release.json'
        metadata.parent.mkdir(parents=True)
        metadata.write_text(json.dumps({'app_id': release_manager.APP_ID, 'format':2,
                                        'channel':release_manager.CHANNEL,'version':current_version()}),encoding='utf-8')
        self.backend_metadata = metadata
        cfg = home / 'settings'
        cfg.mkdir()
        bin_dir = home / 'bin'
        bin_dir.mkdir()
        bcm, access, sync = self.manager, self.access, self.sync
        for obj, values in (
            (bcm.core, {'HOME': home, 'CONF': cfg, 'UNIVERSAL_CONF': cfg/'controllers', 'BIN': bin_dir,
                   'CUSTOM_BIN': home/'actions', 'PREFERRED_CONTROLLER_FILE': cfg/'preferences.json'}),
            (bcm.core.ALIASES, {'CONF': cfg, 'BIN': bin_dir, 'MANIFEST': cfg/'ssh-aliases.json',
                           'PREFERENCES': cfg/'action-aliases.json', 'DISPATCHER': bin_dir/'bcm-action'}),
            (access, {'ROOT': cfg, 'SETTINGS': cfg/'remote-settings.json', 'DEVICES': cfg/'remote-devices.json',
                      'INVITE': cfg/'remote-invite.json'}),
            (sync, {'BACKUP': cfg/'remote-last-backup.json'}),
            (self.transaction, {'JOURNAL': cfg/'remote-transaction.json',
                    'PREFERENCE': cfg/'remote-controller-preference.json', 'RECEIPTS': cfg/'remote-receipts.json'}),
        ):
            for key, value in values.items():
                stack.enter_context(patch.object(obj, key, value))
        self.runtime = stack.enter_context(patch.object(bcm.core.release_manager, 'runtime_dir', return_value=home))
        self.status = stack.enter_context(patch.object(bcm.core, '_fresh_status', return_value='inactive'))
        self.detector = stack.enter_context(patch.object(bcm.manager_displays, 'detect_displays', return_value={'displays': []}))
        self.config = {'enabled': True, 'endpoint':'https://pc.example.test:8766',
                       'app':'https://app.example.test/', 'origin':'https://app.example.test',
                       'bind':'127.0.0.1', 'certificate':str(self.certificate), 'key':str(self.key),
                       'name':'Test PC'}
        access.save_connections({'https':self.config})

    def start_https(self):
        app = self.access.app_directory()
        app.mkdir(parents=True,exist_ok=True)
        for name in ('index.html','sw.js','file-transfer.js'):
            (app/name).touch()
        self.backend_metadata.with_name('file_transfer.py').touch()
        # Exercise TLS and HTTP parsing without opening a listening socket.
        self.server = SimpleNamespace(config=self.config, attempts={'pair':deque(),'auth':deque(),'automation':{},'management':{},'push':{},'companion':{},'steamRead':{}},
                                      session_lock=threading.RLock(), action_gate=threading.BoundedSemaphore(1))
        self.server.rate = lambda *args: self.backend.RemoteServer.rate(self.server, *args)
        self.server.application = SimpleNamespace(transfers=self.backend.transfers.Transfers(),
            idle_connections=threading.BoundedSemaphore(4),
            transfer_slots=threading.BoundedSemaphore(3), mic_slot=threading.BoundedSemaphore(1), input_slot=threading.BoundedSemaphore(1),
            download_tickets={}, session_lock=self.server.session_lock)
        self.server.finished = threading.Event()
        (self.manager.core.BIN/'gamescope_keyboard.py').touch()
        return 8766

    def test_remote_wake_writes_manager_preferences_without_desktop_prompts(self):
        port = self.start_https()
        authorized, _ = self.pair(port, configuration=True)
        restricted, _ = self.pair(port, control=True, configuration=False)
        wake = self.backend.wake_on_controller
        rows = [dict(id=key, classification=wake.CONTROLLER, present=True, canToggle=True, requiresWakeConfirmation=False)
                for key in ('bt-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'bt-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb')]
        def update(host, home, key, action, **kwargs):
            next(d for d in rows if d['id']==key).update(enabled=action=='enable',hardwareEnabled=action=='enable')
            return 'Updated'
        with (patch.object(wake, 'inventory', return_value={'devices': rows}),
              patch.object(wake, 'change_bluetooth', side_effect=update) as radio,
              patch.object(self.backend.manager_wake, 'wake_terminal') as terminal):
            def toggle(key, action, auth=authorized):
                return self.send(port, 'device-action', dict(id=key, action=action, confirmed=True), auth=auth)
            self.assertEqual(toggle('bt-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'enable', restricted)[0], 403)
            radio.assert_not_called()
            for key, enabled in [('bt-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', True), ('bt-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb', True), ('bt-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', False)]:
                status, result, _ = toggle(key, 'enable' if enabled else 'disable')
                self.assertEqual((status, result), (200, {'message': 'Updated', 'enabled': enabled}))
                self.assertFalse(radio.call_args.kwargs['elevated'])
                self.assertIs(wake.wake_monitor_settings(self.manager.core.HOME)['wakeDesired'][key], enabled)
            self.assertEqual(toggle('bt-cccccccccccccccccccccccccccccccc', 'enable')[0], 422)
            usb = 'usb-'+'a'*32
            rows.append(dict(id=usb,hardwareId=usb,classification=wake.CONTROLLER,canToggle=True,present=True))
            for enabled in (False,True):
                rows[-1].update(enabled=enabled,hardwareEnabled=enabled)
                self.assertEqual(toggle(usb,'disable' if enabled else 'enable')[0],422)
                self.assertNotIn(usb,wake.wake_monitor_settings(self.manager.core.HOME)['wakeDesired'])
            radio.side_effect = wake.PermissionNeeded('Denied')
            status, result, _ = toggle('bt-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'enable')
            self.assertEqual(status, 422)
            self.assertIn('Devices & Wake', result['error'])
            self.assertFalse(wake.wake_monitor_settings(self.manager.core.HOME)['wakeDesired']['bt-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'])
            terminal.assert_not_called()

    def test_public_installation_resources_on_https(self):
        import struct
        port = self.start_https()
        self.config.update(staticDirectory=str(self.payload/'BCM-Remote'))
        self.access.save_connections({'https':self.config})
        def get(path):
            status, data, headers = self.send(port,path,origin=None,raw_response=True)
            self.assertEqual(status,200,path)
            status,empty,head = self.send(port,path,origin=None,raw_response=True,method='HEAD')
            self.assertEqual((status,empty,head['Content-Length']),(200,b'',str(len(data))))
            return data,headers['Content-Type']
        self.assertIn(b'rel="manifest" href="manifest.webmanifest"',get('/')[0])
        raw, mime = get('/manifest.webmanifest')
        self.assertEqual(mime,'application/manifest+json')
        manifest = json.loads(raw)
        self.assertEqual(manifest['name'],'Remote')
        self.assertEqual(manifest['short_name'],'Remote')
        self.assertEqual([manifest[k] for k in ('id','start_url','scope','display')],
                         ['./bcm-remote','./','./','standalone'])
        self.assertEqual(get('/remote-worker.js')[0],get('/sw.js')[0])
        self.assertEqual([s['name'] for s in manifest['shortcuts']],
                         ['Remote Streaming','Remote Input','Virtual Pad','Clipboard','Actions'])
        for shortcut,target in zip(manifest['shortcuts'],['streaming','remote-input','virtual-pad','clipboard','actions']):
            self.assertEqual(shortcut['url'],'./#launch/'+target)
            data,mime = get('/'+shortcut['icons'][0]['src'])
            self.assertEqual((mime,struct.unpack('>II',data[16:24])),('image/png',(96,96)))
        sizes = set()
        for icon in manifest['icons']:
            png,mime = get('/'+icon['src'])
            self.assertEqual(mime,'image/png')
            self.assertEqual(png[:4],bytes.fromhex('89504e47'))
            width,height = struct.unpack('>II',png[16:24])
            self.assertEqual(icon['sizes'],f'{width}x{height}')
            if icon['purpose'] == 'maskable':
                self.assertIn(png[25],(0,2,3))
                self.assertNotIn(b'tRNS',png)
            sizes.add((icon['purpose'],width,height))
        self.assertTrue({('any',192,192),('any',512,512),('maskable',512,512)} <= sizes)
        for private in ('/bcm/v1/config','/remote-devices.json','/bcm-streaming/stream.html'):
            self.assertEqual(self.send(port,private,method='HEAD')[0],404)

    def test_streaming_transition_does_not_probe_desktop_in_game_mode(self):
        port=self.start_https()
        authorized,_=self.pair(port,streaming=True)
        capture=self.backend.capture
        sessions=Mock(current=None,lock=threading.RLock())
        sessions.waiting.return_value=None
        sessions.layout_pending.return_value=True
        sessions.recovery_status.return_value='unavailable'
        with (patch.object(self.server,'streaming',sessions,create=True),
              patch.object(self.manager.manager_components,'component_enabled',return_value=True),
              patch.object(capture,'status',return_value={'available':True}),
              patch.object(capture,'settings',return_value={'managed':True}),
              patch.object(capture,'session_kind',return_value='game'),
              patch.object(capture,'game_capture_issue',return_value=''),
              patch.object(capture,'transition_issue',return_value='Waiting for KMS') as probe):
            status,data,_=self.send(port,'streaming-displays?handoff=1',auth=authorized)
            self.assertEqual(status,200)
            self.assertEqual(data['transitionIssue'],'Waiting for KMS')
            self.assertTrue(data['recoveryPending'])
            probe.assert_called_once_with('game',data['layouts'])
            sessions.layout.options.assert_not_called()
            sessions.inventory.assert_not_called()

    def test_busy_streaming_operations_do_not_start_or_mutate(self):
        port = self.start_https()
        auth,_ = self.pair(port,streaming=True)
        sessions = Mock()
        with patch.object(self.server,'streaming',sessions,create=True), \
                patch.object(self.backend.capture,'local_app',return_value=True), \
                patch.object(self.manager.manager_components,'component_enabled',return_value=True), \
                self.server.action_gate:
            for route in ('streaming-start','streaming-layout','streaming-recover','streaming-keep-layout'):
                status,error,_ = self.send(port,route,{},auth=auth)
                self.assertEqual((status,error.get('code')),(409,'action_busy'),route)
            self.assertFalse(sessions.method_calls)

    def test_streaming_lifecycle_routes_forward_the_peer_and_reject_mismatch(self):
        port = self.start_https()
        authorized, _ = self.pair(port,streaming=True)
        sessions = SimpleNamespace(refresh=Mock(side_effect=PermissionError),end=Mock(side_effect=PermissionError))
        with patch.object(self.server,'streaming',sessions,create=True), \
                patch.object(self.backend.capture,'local_app',return_value=True), \
                patch.object(self.manager.manager_components,'component_enabled',return_value=True):
            for route, operation in [('streaming-refresh',sessions.refresh),('streaming-stop',sessions.end)]:
                self.assertEqual(self.send(port,route,{'lease':'fixture'},auth=authorized)[0],403)
                self.assertEqual(operation.call_args.kwargs['client'],'127.0.0.1')

    def test_paired_stream_wait_and_restore_use_the_change_feed(self):
        port=self.start_https()
        owner,_=self.pair(port,streaming=True)
        other,_=self.pair(port,streaming=True)
        device=owner.split('.')[0].split()[1]
        capture=self.backend.capture
        sessions=self.server.streaming=capture.Sessions(self.config)
        changes=self.server.changes=self.sync.ConfigurationChanges()
        self.addCleanup(changes.close)
        sessions.changed=changes.streaming_changed
        sessions.current=dict(device=device,client='127.0.0.1',remote=self.config,
            digest=self.access.devices()[device]['digest'],id='lease',inputId='viewer',
            deadline=time.monotonic()+55,resource='video')
        with (patch.object(self.manager.manager_components,'component_enabled',return_value=True),
              patch.object(capture,'status',return_value={'available':True}),
              patch.object(capture,'installed',return_value=True),
              patch.object(capture,'streaming_enabled',return_value=True),
              patch.object(capture,'active',return_value=True),
              patch.object(capture,'local_app',return_value=True),
              patch.object(capture,'allowed_peer',return_value=True),
              patch.object(sessions,'stop_media') as stop):
            def status(auth):
                code,data,_=self.send(port,'status',auth=auth)
                self.assertEqual(code,200)
                return data
            before=status(other)
            self.assertTrue(before['waitingStream']['busy'])
            self.assertEqual(self.send(port,'streaming-refresh',{'lease':'lease','inputId':'viewer',
                'background':True},auth=owner)[0],200)
            self.assertNotEqual(before['cursor'],changes.cursor)
            original,shared=status(owner),status(other)
            self.assertEqual(original['waitingStream']['inputId'],'viewer')
            self.assertNotIn('inputId',shared['waitingStream'])
            restore=shared['waitingStream']['restoreId']
            self.assertEqual(self.send(port,'streaming-start',{'resumeInputId':'viewer'},auth=other)[0],403)
            self.assertEqual(self.send(port,'streaming-stop',{'restoreInputId':restore},auth=other)[0],200)
            stop.assert_called_once()
            for client,prior in ((owner,original),(other,shared)):
                self.assertNotEqual(prior['cursor'],changes.cursor)
                code,update,_=self.send(port,'changes?since='+prior['cursor'],auth=client)
                self.assertEqual(code,200)
                self.assertNotEqual(update['cursor'],prior['cursor'])
                self.assertIsNone(status(client)['waitingStream'])
            self.assertEqual(self.send(port,'streaming-start',{'resumeInputId':'viewer'},auth=owner)[0],403)

    def test_keep_display_layout_requires_streaming_scope_and_confirmation(self):
        port = self.start_https()
        authorized, _ = self.pair(port,streaming=True)
        regular, _ = self.pair(port)
        self.server.streaming = SimpleNamespace(keep_current_layout=Mock(),layout_pending=lambda: False,
                                               recovery_status=lambda: 'clear')
        with patch.object(self.backend.capture,'local_app',return_value=True), \
                patch.object(self.manager.manager_components,'component_enabled',return_value=True):
            self.assertEqual(self.send(port,'streaming-stop',{'restoreInputId':'previous'},auth=regular)[0],403)
            route = 'streaming-keep-layout'
            self.assertEqual(self.send(port,route,{'confirmed':True},auth=regular)[0],403)
            self.assertEqual(self.send(port,route,{},auth=authorized)[0],422)
            self.server.streaming.keep_current_layout.assert_not_called()
            status, reply, _ = self.send(port,route,{'confirmed':True},auth=authorized)
            self.assertEqual(status,200,reply)
            self.assertEqual(reply['displayRecovery'],'clear')
            self.server.streaming.keep_current_layout.assert_called_once_with()

    def run_input_websocket(self, auth, *, event=None, revoke=False, abrupt=False, idle=False, deactivate=False, mic=False, origin=None):
        import base64
        import socket
        import remote_input
        helper=self.manager.core.BIN/'remote-input'
        helper.write_text('#!/bin/sh\n',encoding='utf-8')
        created=[]
        class Worker:
            def __init__(worker,_directory):
                worker.events=[]
                worker.closed=False
                created.append(worker)
            def send(worker,value):worker.events.append(value)
            def close(worker):worker.closed=True
        device,token=auth.removeprefix('Bearer ').split('.')
        key=base64.b64encode(b'0123456789abcdef').decode()
        request=(f'GET /bcm/v1/remote-input-socket HTTP/1.1\r\n'
                 f'Host: pc.example.test:8766\r\nOrigin: https://app.example.test\r\n'
                 'Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n'
                 f'Sec-WebSocket-Key: {key}\r\n'
                 f'Sec-WebSocket-Protocol: bcm-remote-input-v1, bcm-auth.{device}.{token}\r\n\r\n').encode()
        if mic:
            request=request.replace(b'remote-input',b'remote-mic')
            if origin:
                request=request.replace(b'https://app.example.test',origin)
        client,server=socket.socketpair()
        client.settimeout(3)
        failure=[]
        def serve():
            try:
                self.backend.RemoteHandler(server,('127.0.0.1',12345),self.server)
            except BaseException as error:
                failure.append(error)
        from unittest.mock import patch
        with patch.object(remote_input,'socket_available',return_value=True), \
             patch.object(remote_input,'AUTHORIZATION_INTERVAL',10 if deactivate else 0), \
             patch.object(remote_input,'IDLE_TIMEOUT',0.15 if idle else remote_input.IDLE_TIMEOUT), \
             patch.object(remote_input,'InputWorker',Worker):
            thread=threading.Thread(target=serve,daemon=True)
            thread.start()
            client.sendall(request)
            incoming=client.makefile('rb')
            headers=[]
            while line:=incoming.readline():
                headers.append(line)
                if line==b'\r\n':
                    break
            if headers and b'101 Switching Protocols' in headers[0]:
                # The worker announces readiness before it accepts input.
                first=incoming.read(2)
                self.assertEqual(first[0]&0x0f,1)
                length=first[1]&0x7f
                ready=json.loads(incoming.read(length))
                if mic:
                    self.assertEqual(ready['type'],'ready')
                    self.assertEqual(ready['source'],'BC Remote Mic')
                    self.assertEqual(ready['frameSamples'],480)
                else:
                    self.assertEqual(ready,{'type':'ready','buttonHold':True})
                if idle:
                    def send_frame(opcode, payload):
                        mask = b'abcd'
                        client.sendall(bytes((0x80|opcode,0x80|len(payload)))+mask+
                                       bytes(value^mask[index%4] for index,value in enumerate(payload)))
                    for _ in range(4):
                        self.assertEqual(incoming.read(2),b'\x89\x08')
                        send_frame(10,incoming.read(8))
                        send_frame(1,b'{"type":"keepalive"}')
                        header = incoming.read(2)
                        self.assertEqual(header[0],0x81)
                        self.assertEqual(json.loads(incoming.read(header[1])),{'type':'heartbeat'})
                incoming.close()
                if revoke:
                    self.access.revoke(device)
                if deactivate:
                    import component_state
                    import time
                    component_state.set_enabled('remote-input',False,self.manager.core.HOME)
                    time.sleep(.3)
                for value in (event if isinstance(event,list) else [event] if event is not None else []):
                    if mic and isinstance(value,bytes):
                        mask=b'abcd'
                        client.sendall(b'\x82\xfe'+len(value).to_bytes(2,'big')+mask+
                                       bytes(b^mask[i%4] for i,b in enumerate(value)))
                        continue
                    payload=json.dumps(value,separators=(',',':')).encode()
                    mask=b'abcd'
                    client.sendall(bytes((0x81,0x80|len(payload)))+mask+
                                   bytes(value^mask[index%4] for index,value in enumerate(payload)))
                if abrupt:
                    client.shutdown(socket.SHUT_RDWR)
                    client.close()
                else:
                    client.sendall(bytes((0x88,0x80))+b'efgh')
            else:
                # Drain the HTTP error before closing the socket pair.
                for header in headers:
                    if header.lower().startswith(b'content-length:'):
                        incoming.read(int(header.split(b':',1)[1]))
                incoming.close()
                client.close()
            thread.join(3)
            client.close()
            self.assertFalse(thread.is_alive(),'Remote Input handler did not close')
            server.close()
        if failure:
            raise failure[0]
        return b''.join(headers),created

    def test_remote_mic_owner_origin_scope_mute_and_revocation(self):
        from unittest.mock import patch
        import remote_mic
        port=self.start_https()
        auth,_=self.pair(port,**{'remote-mic':True})
        other,_=self.pair(port,control=True)
        frame=b'\x02'+bytes(12+960)
        with patch.object(remote_mic,'available',return_value=True), patch.object(remote_mic,'AUTHORIZATION_INTERVAL',0), \
             patch.object(remote_mic,'VirtualMicSession') as factory:
            session=factory.return_value
            for key,origin in [(other,None),(auth,b'https://wrong.invalid')]:
                self.assertIn(b'403',self.run_input_websocket(key,mic=True,origin=origin)[0])
            with self.server.application.mic_slot:
                self.assertIn(b'409',self.run_input_websocket(auth,mic=True)[0])
            factory.assert_not_called()
            for payload,revoke in [([frame,{'type':'mute','muted':True},frame],False),([frame[:-2]],False),([frame],True)]:
                self.assertIn(b'101 Switching Protocols',self.run_input_websocket(auth,mic=True,event=payload,revoke=revoke)[0])
                self.assertFalse(self.server.application.mic_active)
            session.write.assert_called_once_with(bytes(960))
            self.assertEqual(session.close.call_count,3)

    def test_remote_input_idle_ping_leaves_the_socket_usable(self):
        port = self.start_https()
        auth,_ = self.pair(port,**{'remote-input':True})
        event = {'type':'click','button':'left'}
        response,workers = self.run_input_websocket(auth,event=event,idle=True)
        self.assertIn(b'101 Switching Protocols',response)
        self.assertEqual(workers[0].events,[event])
        self.assertTrue(workers[0].closed)

    def test_disabled_remote_features_reject_stale_requests_and_keep_pairing(self):
        import component_state
        port = self.start_https()
        auth,_ = self.pair(port,**{'file-transfer':True,'remote-input':True})
        component_state.set_enabled('file-transfer',False,self.manager.core.HOME)
        self.assertEqual(self.send(port,'files',auth=auth)[0],409)
        self.assertFalse(self.send(port,'status',auth=auth)[1]['fileTransfer'])
        component_state.set_enabled('file-transfer',True,self.manager.core.HOME)
        self.assertEqual(self.send(port,'files',auth=auth)[0],200)
        component_state.set_enabled('remote-input',False,self.manager.core.HOME)
        response,workers = self.run_input_websocket(auth,event={'type':'click','button':'left'})
        self.assertIn(b'409 Conflict',response)
        self.assertEqual(workers,[])

    def test_new_pairing_registry_preserves_old_grants(self):
        port = self.start_https()
        old,_ = self.pair(port,**{'steam-view':True})
        previous = self.access.devices()
        auth,_ = self.pair(port,**dict.fromkeys(self.access.PAIR_SCOPES,True))
        key = auth.split()[1].split('.')[0]
        self.assertCountEqual(self.access.devices()[key]['scopes'],self.access.PAIR_SCOPES)
        self.access.set_device_permission(key,False,'steam-install')
        self.pair(port,**dict.fromkeys(self.access.PAIR_SCOPES,True))
        self.assertNotIn('steam-install',self.access.devices()[key]['scopes'])
        old_key = old.split()[1].split('.')[0]
        self.assertEqual(self.access.devices()[old_key],previous[old_key])

    def test_steam_pairing_revocation_and_command_boundary(self):
        import steam_bridge
        import pc_status
        port = self.start_https()
        auth,_ = self.pair(port,**{'steam-view':True})
        device = auth.split()[1].split('.')[0]
        def call(op='steam',**params):
            return self.send(port,'pc-status',dict(op=op,**params),auth=auth)
        with (patch.object(self.manager.manager_components,'decky_plugin_installed',return_value=True),
              patch.object(pc_status,'steam_running',return_value=True),
              patch.object(pc_status,'sample',return_value={}),
              patch.object(steam_bridge,'request',side_effect=lambda cmd=None,**kw:
                           {'message':'Confirmed'} if cmd else {'caps':['pauseAll','install','uninstall'],'items':[]}) as send):
            code, payload, _ = call()
            self.assertEqual(code,200,payload)
            self.assertEqual(payload['caps'],[])
            with patch.object(pc_status,'launch_steam',return_value={'pending':True}) as launch:
                self.assertEqual(call('launchSteam')[0],403)
                launch.assert_not_called()
                self.access.set_device_permission(device,True,'control')
                self.assertEqual(call('launchSteam')[0],200)
                launch.assert_called_once_with()
            pause = dict(action='pauseAll')
            self.assertEqual(call('steamCommand',command=pause)[0],403)
            self.access.set_device_permission(device,True,'steam-downloads')
            self.assertEqual(call()[1]['caps'],['pauseAll'])
            send.reset_mock()
            self.assertEqual(call('steamCommand',command=pause)[0],200)
            send.assert_called_once_with(pause)
            send.reset_mock()
            self.assertEqual(call('steamCommand',command=dict(action='install',id=42,folder=0))[0],403)
            self.assertEqual(call('steamCommand',command=dict(action='uninstall',id=42,confirmed=True))[0],403)
            for cmd in [dict(action='eval'),dict(action='pause',id=0),dict(pause,javascript='invalid')]:
                self.assertGreaterEqual(call('steamCommand',command=cmd)[0],400)
            self.access.set_device_permission(device,False,'steam-downloads')
            self.assertEqual(call('steamCommand',command=pause)[0],403)
            self.access.set_device_permission(device,False,'steam-view')
            self.assertEqual(call()[0],403)
            send.assert_not_called()

    def test_clipboard_activation_and_remote_permission_are_independent(self):
        import component_state
        port = self.start_https()
        for name in ('clipboard-ssh','clipboard_bridge.py'):
            (self.manager.core.BIN/name).touch()
        auth,_ = self.pair(port,clipboard=True)
        home = self.manager.core.HOME
        component_state.set_enabled('remote-clipboard',False,home)
        (self.manager.core.BIN/'gamescope_keyboard.py').touch()
        self.assertTrue(self.manager.manager_components.component_enabled('clipboard'))
        self.assertEqual(self.send(port,'clipboard',{'operation':'read'},auth=auth)[0],409)
        component_state.set_enabled('remote-clipboard',True,home)
        component_state.set_enabled('clipboard',False,home)
        self.assertEqual(self.send(port,'clipboard',{'operation':'read'},auth=auth)[0],409)
        component_state.set_enabled('clipboard',True,home)
        with patch.object(self.backend,'clipboard',return_value={'text':'fixture'}):
            self.assertEqual(self.send(port,'clipboard',{'operation':'read'},auth=auth)[0],200)

    def test_reviewed_read_only_action_results(self):
        catalog=self.manager.manager_catalog
        for component,command in [('session','session-switch'),('displays','display-profiles')]:
            path=self.manager.core.BIN/command
            path.write_text('#!/bin/sh\nprintf "first\\nsecond\\n"\n')
            path.chmod(0o755)
            resolved=({'component':component,'name':'Status'},[str(path),'status'],False,False)
            with patch.object(catalog,'resolve_test_action',return_value=resolved), \
                    patch.object(catalog.manager_components,'require_component_enabled'), \
                    patch.object(self.backend,'action_entry',return_value={'confirm':'','custom':False}):
                result=self.backend.run_action({'action':'fixture'},['control'])
                self.assertTrue(result['informational'])
                self.assertEqual(result['output'],'first\nsecond')
                path.write_text('#!/bin/sh\nexit 0\n')
                self.assertEqual(self.backend.run_action({'action':'fixture'},['control'])['output'],'No information returned.')
                path.write_text('#!/bin/sh\necho private >&2\nexit 1\n')
                with self.assertRaisesRegex(ValueError,'^The PC could not read this information.$'):
                    self.backend.run_action({'action':'fixture'},['control'])

    def test_action_route_enforces_remote_clipboard_scope_and_activation(self):
        import component_state
        port = self.start_https()
        for name in ('clipboard-ssh','clipboard_bridge.py'):
            (self.manager.core.BIN/name).touch()
        control,_ = self.pair(port,control=True)
        allowed,_ = self.pair(port,control=True,clipboard=True)
        action = {'id':'clipboard-fixture','component':'clipboard','runnable':True,'custom':False,'confirm':''}
        with (patch.object(self.sync,'catalog',return_value={'groups':[{'entries':[action]}]}),
              patch.object(self.manager.manager_catalog,'run_test_action',return_value={'message':'simulated'}) as runner):
            payload = {'action':action['id']}
            self.assertEqual(self.send(port,'action',payload,auth=control)[0],403)
            component_state.set_enabled('remote-clipboard',False,self.manager.core.HOME)
            self.assertEqual(self.send(port,'action',payload,auth=allowed)[0],403)
            runner.assert_not_called()
            component_state.set_enabled('remote-clipboard',True,self.manager.core.HOME)
            self.assertEqual(self.send(port,'action',payload,auth=allowed)[0],200)
            runner.assert_called_once()

    def test_gamepad_uses_only_remote_input_authorization(self):
        port=self.start_https()
        event={'type':'gamepad','buttons':1,'axes':[0,0,20,-42],'triggers':[100,0]}
        for scope,peer_event,revoke,expected in [(False,event,False,None),(True,event,False,[event]),
                    (True,{**event,'buttons':1<<22},False,[]),(True,event,True,[])]:
            auth,_=self.pair(port,**{'remote-input':scope,'configuration':False})
            response,workers=self.run_input_websocket(auth,event=peer_event,revoke=revoke)
            if expected is None:
                self.assertIn(b'403 Forbidden',response)
                self.assertFalse(workers)
            else:
                self.assertIn(b'101 Switching Protocols',response)
                self.assertEqual(workers[0].events,expected)
                self.assertTrue(workers[0].closed)

    def test_standalone_qam_leaves_the_authorized_input_worker_alive(self):
        import remote_input
        port=self.start_https()
        auth,_=self.pair(port,**{'remote-input':True,'configuration':False})
        neutral={'type':'gamepad','buttons':0,'axes':[0,0,0,0],'triggers':[0,0]}
        pressed={**neutral,'buttons':1}
        events=[neutral,{'type':'qam'},pressed,{'type':'qam'},neutral]
        with patch.object(remote_input,'send_qam',side_effect=[{'ok':True},ValueError('Menu unavailable')]) as qam:
            response,workers=self.run_input_websocket(auth,event=events)
        self.assertIn(b'101 Switching Protocols',response)
        self.assertEqual(len(workers),1)
        self.assertEqual(workers[0].events,[neutral,{'type':'gamepad-neutral'},pressed,
                                           {'type':'gamepad-neutral'},neutral])
        self.assertTrue(workers[0].closed)
        self.assertEqual(qam.call_count,2)

    def test_remote_input_rechecks_activation_between_token_checks(self):
        port=self.start_https()
        allowed,_=self.pair(port,**{'remote-input':True,'configuration':False})
        _,workers=self.run_input_websocket(allowed,event={'type':'move','dx':1,'dy':1},deactivate=True)
        self.assertEqual(workers[0].events,[])
        self.assertTrue(workers[0].closed)

    def test_remote_input_websocket_scope_events_and_revocation(self):
        port=self.start_https()
        allowed,_=self.pair(port,**{'remote-input':True,'configuration':False})
        response,workers=self.run_input_websocket(allowed,event={'type':'move','dx':12,'dy':-4})
        self.assertIn(b'101 Switching Protocols',response)
        self.assertEqual(workers[0].events,[{'type':'move','dx':12,'dy':-4}])
        self.assertTrue(workers[0].closed)

        disconnected,_=self.pair(port,**{'remote-input':True,'configuration':False})
        response,workers=self.run_input_websocket(disconnected,event={'type':'click','button':'left'},abrupt=True)
        self.assertIn(b'101 Switching Protocols',response)
        self.assertEqual(workers[0].events,[{'type':'click','button':'left'}])
        self.assertTrue(workers[0].closed)

        no_scope,_=self.pair(port,configuration=False)
        response,workers=self.run_input_websocket(no_scope,event={'type':'click','button':'left'})
        self.assertIn(b'403 Forbidden',response)
        self.assertEqual(workers,[])

        authorized,_=self.pair(port,**{'remote-input':True,'configuration':False})
        self.server.application.input_slot.acquire()
        try:
            response,workers=self.run_input_websocket(authorized,event={'type':'click','button':'left'})
        finally:
            self.server.application.input_slot.release()
        self.assertIn(b'409 Conflict',response)
        self.assertEqual(workers,[])

        malformed,_=self.pair(port,**{'remote-input':True,'configuration':False})
        response,workers=self.run_input_websocket(malformed,event={'type':'move','dx':999999,'dy':0})
        self.assertIn(b'101 Switching Protocols',response)
        self.assertEqual(workers[0].events,[])
        self.assertTrue(workers[0].closed)

        revoked,_=self.pair(port,**{'remote-input':True,'configuration':False})
        response,workers=self.run_input_websocket(revoked,event={'type':'key','keys':['LEFTCTRL','C']},revoke=True)
        self.assertIn(b'101 Switching Protocols',response)
        self.assertEqual(workers[0].events,[])
        self.assertTrue(workers[0].closed)

    def send(self, port, route, body=None, *, auth='', origin='https://app.example.test', raw_body=None, raw_response=False, **headers):
        values = {'Host': f'pc.example.test:{port}', 'X-BCM-Remote':'1'}
        if origin is not None:
            values['Origin'] = origin
        if auth:
            values['Authorization'] = auth
        payload = json.dumps(body).encode() if body is not None else b''
        if payload:
            values.update({'Content-Type':'application/json','Content-Length':len(payload)})
        if raw_body is not None:
            payload = raw_body
            values['Content-Length'] = len(payload)
        values.update(headers)
        method = values.pop('method', 'GET' if body is None else 'POST')
        path = route if route.startswith('/') else '/bcm/v1/'+route
        raw = f'{method} {path} HTTP/1.1\r\n'
        raw += ''.join(f'{key}: {value}\r\n' for key, value in values.items()) + '\r\n'
        if self.access.mode(self.config) == 'https':
            client_in, client_out, server_in, server_out = (ssl.MemoryBIO() for _ in range(4))
            client = ssl.create_default_context(cafile=str(self.certificate)).wrap_bio(
                client_in, client_out, server_hostname='pc.example.test')
            server = self.access.tls_context(self.config).wrap_bio(server_in, server_out, server_side=True)
            for side, outgoing, incoming in ((client,client_out,server_in),(server,server_out,client_in)) * 3:
                try:
                    side.do_handshake()
                except ssl.SSLWantReadError:
                    pass
                incoming.write(outgoing.read())

            def received(peer):
                response = bytearray()
                while True:
                    try:
                        response.extend(peer.read())
                    except ssl.SSLWantReadError:
                        return bytes(response)

            client.write(raw.encode() + payload)
            server_in.write(client_out.read())
            request = received(server)
        else:
            request = raw.encode() + payload
        reply = BytesIO()

        class Streams(self.backend.RemoteHandler):
            def setup(handler):
                handler.rfile = BytesIO(request)
                handler.connection = SimpleNamespace(settimeout=lambda seconds: None)
                handler.wfile = reply

            def finish(handler):
                pass

        Streams(None, ('127.0.0.1',12345), self.server)
        result = reply.getvalue()
        if self.access.mode(self.config) == 'https':
            server.write(result)
            client_in.write(server_out.read())
            result = received(client)
        response = HTTPResponse(SimpleNamespace(makefile=lambda *_: BytesIO(result)),method=method)
        response.begin()
        raw = response.read()
        return response.status, raw if raw_response else json.loads(raw) if raw else {}, dict(response.getheaders())

    def pair(self, port, **scopes):
        code = self.access.invite(scopes)
        response, device, _ = self.send(port,'pair',{'code':code['code'],'deviceName':'Test Phone'},origin=self.config['origin'])
        self.assertEqual(response, 200, device)
        return 'Bearer ' + device['device'] + '.' + device['token'], code

    def test_integration_lifecycle_and_https_boundary(self):
        port = self.start_https()
        origin = self.config['endpoint']
        self.config.update(origin=origin,app=origin+'/')
        self.access.save_connections({'https':self.config})
        auth,_ = self.pair(port,control=True,configuration=True)
        device = auth.split('.')[0].split()[1]
        def manage(op, **fields):
            return self.send(port,'integrations',dict(op=op,**fields),auth=auth,origin=origin)
        self.assertEqual(manage('list')[0],403)
        self.access.set_device_permission(device,True,'integrations')
        (self.manager.core.BIN/'audio-control').touch(mode=0o700)
        self.enterContext(patch.object(self.manager.manager_components,'component_enabled',return_value=True))
        execute = self.enterContext(patch.object(self.manager.manager_catalog,'run_test_action',return_value={'message':'private'}))
        status,data,_ = manage('list')
        self.assertEqual(status,200,data)
        self.assertFalse(data['enabled'])
        action = next(c['id'] for c in data['choices'] if c['name']=='Volume +5%')
        import remote_integrations
        self.assertEqual(manage('global',enabled=True)[0],403)
        remote_integrations.manage(dict(op='global',enabled=True))
        fields = dict(name='My automation',platform='Apple Shortcuts',actions=[action])
        self.assertEqual(manage('create',**dict(fields,actions=[]))[0],422)
        status,grant,_ = manage('create',**fields)
        self.assertEqual(status,200,grant)
        token = 'Bearer '+grant['secret']
        key = grant['key']
        self.assertNotIn(grant['secret'],(self.access.ROOT/'remote-integrations.json').read_text())
        self.assertNotIn(grant['secret'],str(manage('list')))
        def post(op,body,credential=token,origin=None):
            return self.send(port,'integrations/'+op,body,auth=credential,origin=origin)
        self.assertEqual(post('test',{},auth)[0],403)
        self.assertEqual(post('test',{},origin='https://untrusted.example')[0],403)
        self.assertEqual(post('test',{})[1],{'ok':True})
        self.assertEqual(post('actions',{})[1]['actions'],[dict(id=action,name='Volume +5%')])
        self.assertEqual(post('execute',{'action':action,'command':'ignored'})[0],422)
        self.assertEqual(post('execute',{'action':'unknown'})[0],403)
        execute.assert_not_called()
        with patch.object(self.manager.manager_components,'component_enabled',side_effect=lambda name,*a:name!='audio'):
            self.assertEqual(post('execute',{'action':action})[0],409)
        execute.assert_not_called()
        with self.server.action_gate:
            status,error,_ = post('execute',{'action':action})
            self.assertEqual((status,error.get('code')),(409,'action_busy'))
            execute.assert_not_called()
        # Recheck delegation after the catalog lookup, before accepting a request.
        with patch.object(remote_integrations,'authority',side_effect=[['control'],PermissionError]):
            self.assertEqual(post('execute',{'action':action})[0],403)
        execute.assert_not_called()
        payload = dict(action=action,requestId='sample_00001')
        self.assertEqual(post('execute',payload)[1],{'ok':True})
        self.assertEqual(post('execute',payload)[0],409)
        execute.assert_called_once_with(action,'',True,'',registered=self.backend.start_registered)
        self.assertEqual(post('execute/'+action,{})[0],200)
        self.assertEqual(post('execute/'+action,{'action':action})[0],422)
        self.assertEqual(manage('toggle',id=key,enabled=False)[0],200)
        self.assertEqual(post('test',{})[0],403)
        manage('toggle',id=key,enabled=True)
        replacement = next(c['id'] for c in data['choices'] if c['name']=='Volume -5%')
        self.assertEqual(manage('edit',id=key,**dict(fields,actions=[replacement],platform='Tasker'))[0],200)
        self.assertEqual(post('execute',payload)[0],403)
        rotated = 'Bearer '+manage('rotate',id=key)[1]['secret']
        self.assertEqual(post('test',{})[0],403)
        self.assertEqual(post('test',{},rotated)[0],200)
        self.assertEqual(manage('global',enabled=False)[0],403)
        self.assertEqual(post('test',{},rotated)[0],200)
        remote_integrations.manage(dict(op='global',enabled=False))
        self.assertEqual(post('test',{},rotated)[0],403)
        remote_integrations.manage(dict(op='global',enabled=True))
        manage('revoke',id=key)
        self.assertEqual(post('test',{},rotated)[0],403)
        grant = manage('create',**fields)[1]
        self.access.set_device_permission(device,False,'integrations')
        self.access.set_device_permission(device,True,'integrations')
        self.assertEqual(post('test',{},'Bearer '+grant['secret'])[0],403)
        self.assertFalse(manage('list')[1]['items'])
        self.server.rate = lambda *_:False
        self.assertEqual(post('test',{})[0],429)
        self.config['mode']='http'
        self.assertEqual(post('test',{})[0],403)

    def test_push_dependency_requested(self):
        import host_dependencies
        push = self.backend.remote_push
        self.access.write(self.access.DEVICES,{'a':{'realm':'https','scopes':[]}})
        with patch.object(push,'available',return_value=False):
            def manage(op):
                return push.manage('a',{'op':op},'https://example.test')
            self.assertFalse(manage('status')['requested'])
            self.assertFalse(host_dependencies.remote_requires('python3-cryptography'))
            self.assertTrue(manage('prepare')['requested'])
            self.assertTrue(host_dependencies.remote_requires('python3-cryptography'))
            manage('remove')
            self.assertFalse(host_dependencies.remote_requires('python3-cryptography'))

    def test_private_push_lifecycle_and_encrypted_record(self):
        push = self.backend.remote_push
        if not push.available():
            self.skipTest('PyCA unavailable')
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec,utils
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        port = self.start_https()
        origin = self.config['endpoint']
        self.config.update(origin=origin,app=origin+'/')
        self.access.save_connections({'https':self.config})
        auth,_ = self.pair(port,control=True,configuration=False)
        device = auth.split('.')[0].split()[1]
        other,_ = self.pair(port,control=False,configuration=True)
        def manage(op,token=auth,**fields):
            return self.send(port,'notifications',dict(op=op,**fields),auth=token,origin=origin)
        key = manage('status')[1]['publicKey']
        self.assertEqual(key,manage('status',other)[1]['publicKey'])
        client = ec.generate_private_key(ec.SECP256R1())
        public = push.public(client)
        salt = os.urandom(16)
        sub = dict(endpoint='https://fcm.googleapis.com/fcm/send/'+'a'*60,
                   keys=dict(auth=push.encode(salt),p256dh=push.encode(public)))
        for invalid in ('http://fcm.googleapis.com/fcm/send/','https://localhost/', 'https://web.push.apple.com@localhost/',
                        'https://fcm.googleapis.com/other/', 'https://127.0.0.1/'):
            with self.assertRaises(ValueError):
                push.validate(dict(sub,endpoint=invalid+'a'*50))
        settings = dict(subscription=sub,threshold=20,categories=['timer'])
        self.assertEqual(manage('save',other,**settings)[0],422)
        self.assertEqual(manage('save',**settings)[0],200)
        self.assertEqual(manage('save',other,**dict(settings,categories=['startup']))[0],422)
        self.assertFalse(manage('status',other)[1]['subscribed'])
        self.assertNotIn(sub['endpoint'],str(self.access.public_devices()))
        message = {'body':'encrypted'}
        record,authorization = push.payload(sub,message,origin)
        self.assertNotIn(b'encrypted',record)
        jwt = authorization.split('t=',1)[1].split(',')[0]
        data,signature = jwt.rsplit('.',1)
        raw = push.decode(signature,64)
        def point(encoded):
            return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),encoded)
        point(push.decode(key,65)).verify(utils.encode_dss_signature(
            int.from_bytes(raw[:32],'big'),int.from_bytes(raw[32:],'big')),data.encode(),ec.ECDSA(hashes.SHA256()))
        sender = record[21:86]
        shared = client.exchange(ec.ECDH(),point(sender))
        ikm = HKDF(hashes.SHA256(),32,salt,b'WebPush: info\0'+public+sender).derive(shared)
        def derive(label,length):
            return HKDF(hashes.SHA256(),length,record[:16],b'Content-Encoding: '+label+b'\0').derive(ikm)
        clear = AESGCM(derive(b'aes128gcm',16)).decrypt(derive(b'nonce',12),record[86:],None)
        self.assertEqual(json.loads(clear[:-1]),message)
        self.assertEqual(clear[-1],2)
        with patch.object(push,'deliver',return_value=400):
            self.assertEqual(push.send(device,self.access.devices()[device]['push'],
                                       ('test','body','settings','test')),400)
        status = push.manage(device,{'op':'status'},origin)
        self.assertTrue(status['subscribed'])
        self.assertEqual(status['lastDelivery']['code'],400)
        self.assertNotIn(sub['endpoint'],str(status))
        with patch.object(push,'deliver',return_value=410):
            self.assertEqual(manage('test')[0],422)
        self.assertFalse(manage('status')[1]['subscribed'])
        manage('save',**settings)
        self.assertEqual(manage('remove')[0],200)
        self.assertFalse(manage('status')[1]['subscribed'])
        manage('save',**settings)
        with patch.object(push,'deliver',return_value=429) as delivery:
            self.assertEqual(manage('test')[0],422)
            self.assertEqual(manage('test')[0],422)
            delivery.assert_called_once()
        previous = self.access.devices()[device]['push']
        self.access.revoke(device)
        with patch.object(push,'deliver') as send:
            push.send(device,previous,('test','body','settings','test'))
            send.assert_not_called()

    def test_steam_delivery_without_open_views(self):
        push = self.backend.remote_push
        origin='https://example.test'
        paired=dict(origin=origin,sub={'endpoint':'fixture'},since=time.time()-5,
                    categories=['steam'],state={},threshold=15)
        self.access.write(self.access.DEVICES,{'phone':dict(scopes=['steam-view'],push=paired)})
        worker=push.steam_bridge.Worker()
        def update(done):
            worker.update(dict(context='one',items=[dict(id=12,installed=True,ready=done)],
                state=dict(status='Connected',idle=done,paused=False,downloads=[
                    dict(id=12,name='Game',error=False,working=not done,complete=done)])))
        def cycle():
            notifications=push.Notifications()
            notifications.desktop=dict(notify=True,categories=['steam'])
            notifications.collect({origin},False,None)
        with (patch.object(self.access,'addon_installed',return_value=True),
              patch.object(self.manager.manager_components,'component_enabled',return_value=True),
              patch.object(push.steam_bridge,'request',side_effect=lambda:worker.handle({})),
              patch.object(push.desktop_tools,'notify') as desktop,
              patch.object(push,'deliver',return_value=201) as provider):
            update(False)
            cycle()
            update(True)
            cycle()
            cycle()
            desktop.assert_called_once_with('Game downloaded. Steam queue complete.','steam-library')
            self.assertEqual(provider.call_count,1)
            self.assertEqual(provider.call_args.args[1]['body'],desktop.call_args.args[0])
            self.assertNotIn('Game downloaded',self.access.DEVICES.read_text())
            self.access.write(self.access.DEVICES,{'phone':dict(scopes=['control'],push=paired)})
            update(False)
            update(True)
            cycle()
            self.assertEqual(provider.call_count,1)

    def test_push_events_are_scoped_and_deduplicated(self):
        push = self.backend.remote_push
        settings = dict(state={'boot':'old'},since=1,threshold=15)
        facts = dict(boot='new',session='Desktop Mode',deadline=160,timerId='timer-1',warning=True,
                     batteries=[dict(deviceId='id',deviceName='Gamepad',capacity=12,status='Discharging')],
                     files=[dict(id='1',name='private',device='one',updated=99,state='ready',direction='sent'),
                            dict(id='2',device='other',updated=99,state='failed')])
        def collect():
            return list(push.events('one',settings,set(push.CATEGORIES),100,facts))
        for flags in ({'stale':True},{'connected':False},{'receiver':True}):
            facts['batteries'].append(dict(facts['batteries'][0],deviceId=str(flags),**flags))
        notices = collect()
        self.assertEqual([e[0] for e in notices],['startup','battery','timer','warnings','files'])
        self.assertNotIn('private',str(notices))
        self.assertIn('Gamepad',notices[1][1])
        self.assertEqual(collect(),[])
        facts.update(deadline=160.002)
        self.assertEqual(collect(),[])
        facts.update(timerUnknown=True,deadline=None)
        self.assertEqual(collect(),[])
        self.assertEqual(settings['state']['deadline'],160.002)
        facts.update(timerUnknown=False,session='Game Mode',deadline=None,batteries=[])
        self.assertEqual([e[0] for e in collect()],['session','timer'])
        self.assertEqual(list(push.events('one',settings,set(),100,facts)),[])
        runtime = push.Notifications()
        runtime.tick(None)
        self.assertIsNone(runtime.worker)

    def test_file_upload_download_and_scope_are_enforced_on_same_origin_https(self):
        port = self.start_https()
        origin = f'https://pc.example.test:{port}'
        self.config.update(origin=origin,app=origin+'/')
        self.access.save_connections({'https':self.config})
        fixture_root = self.access.ROOT.parent
        self.server.application.transfers.set_folder(fixture_root)
        self.assertFalse((self.manager.core.BIN/'clipboard-ssh').exists())

        def linked(scopes):
            invite = self.access.invite(scopes,config=self.config)
            reply, result, _ = self.send(port,'pair',{'code':invite['code'],'deviceName':'Test device'},origin=origin)
            self.assertEqual(reply,200)
            return 'Bearer '+result['device']+'.'+result['token'],result['device']

        allowed, device = linked({'file-transfer':True,'configuration':False})
        other, _ = linked({'file-transfer':True})
        prior, prior_id = linked({'clipboard':True})
        self.assertEqual(self.send(port,'files',auth=prior,origin=origin)[0],403)
        self.assertEqual(self.send(port,'snapshot',auth=allowed,origin=origin)[0],403)
        _, state, _ = self.send(port,'status',auth=allowed,origin=origin)
        self.assertTrue(state['fileTransfer'])
        self.assertFalse(state['clipboard'])
        self.assertFalse(state['components']['clipboard'])
        self.access.set_device_permission(prior_id,True,'file-transfer')
        self.assertEqual(self.send(port,'files',auth=prior,origin=origin)[0],200)

        updates = self.sync.ConfigurationChanges(local=True)
        self.addCleanup(updates.close)
        cursor = updates.cursor
        with patch.object(self.backend.transfers.bcm_paths,'runtime_dir',return_value=fixture_root):
            route = 'file-upload?id='+'9'*32+'&name=Example.txt'
            response, result, _ = self.send(port,route,auth=allowed,origin=origin,method='POST',raw_body=b'sample',
                                            **{'Content-Type':'application/octet-stream'})
            self.assertEqual((response,result['name']),(200,'Example.txt'))
            self.assertEqual((fixture_root/'Example.txt').read_bytes(),b'sample')
            deadline = time.monotonic() + 2
            while 'file-transfer-changes.json' not in updates.recent and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertIn('file-transfer-changes.json', updates.recent)
            self.assertIn('file-transfer-progress.json', updates.local_changes(cursor)['keys'])
            self.assertEqual(self.server.application.transfers.activity()['recent'][0]['state'],'completed')
            source = fixture_root/'staged.txt'
            source.write_bytes(b'only this device')
            key = self.server.application.transfers.enqueue('7'*32,device,source)
            self.assertEqual(self.send(port,'files',auth=other,origin=origin)[1],{'files':[]})
            self.assertEqual(self.send(port,'file-ticket',{'id':key},auth=other,origin=origin)[0],403)
            status, _, preview = self.send(port,'file-ticket',{'id':key,'purpose':'preview'},auth=allowed,origin=origin)
            self.assertEqual(status,200)
            preview_cookie = preview['Set-Cookie'].split(';')[0]
            self.assertEqual(self.send(port,'file-download/'+key,origin=None,raw_response=True,Cookie=preview_cookie)[0],200)
            self.assertEqual(self.server.application.transfers.count(device),1)
            status, _, headers = self.send(port,'file-ticket',{'id':key},auth=allowed,origin=origin)
            self.assertEqual(status,200)
            self.assertIn('HttpOnly',headers['Set-Cookie'])
            self.assertIn('Secure',headers['Set-Cookie'])
            cookie = headers['Set-Cookie'].split(';')[0]
            status, body, headers = self.send(port,'file-download/'+key,origin=None,raw_response=True,Cookie=cookie)
            self.assertEqual((status,body),(200,b'only this device'))
            self.assertIn('attachment',headers['Content-Disposition'])
            self.assertIn('no-store',headers['Cache-Control'])
            self.access.revoke(device)
            self.assertEqual(self.send(port,'file-download/'+key,origin=None,Cookie=cookie)[0],403)

    def test_file_flow_on_local_http_and_tailscale_proxy(self):
        port = self.start_https()
        fixture_root = self.access.ROOT.parent
        self.server.application.transfers.set_folder(fixture_root)
        self.assertFalse((self.manager.core.BIN/'clipboard-ssh').exists())
        with patch.object(self.backend.transfers.bcm_paths,'runtime_dir',return_value=fixture_root):
            for mode,key in (('http','1'),('tailscale','2')):
                with self.subTest(mode=mode):
                    origin = f'{"http" if mode == "http" else "https"}://pc.example.test:{port}'
                    self.config.update(mode=mode,endpoint=origin,origin=origin,app=origin+'/')
                    self.access.save_connections({mode:self.config})
                    if mode == 'http':
                        with self.assertRaisesRegex(ValueError,'unencrypted connection'):
                            self.access.invite({'file-transfer':True},config=self.config)
                    invitation = self.access.invite({'file-transfer':True,'unencryptedConfirmed':True},config=self.config)
                    headers = ({'X-Forwarded-Proto':'https','X-Forwarded-For':'100.100.4.2'} if mode == 'tailscale' else {})
                    code, device, _ = self.send(port,'pair',{'code':invitation['code'],'deviceName':'Test device'},
                                                origin=origin,**headers)
                    self.assertEqual(code,200)
                    auth = 'Bearer '+device['device']+'.'+device['token']
                    route = f'file-upload?id={key*32}&name={mode}.txt'
                    code, _, _ = self.send(port,route,auth=auth,origin=origin,method='POST',raw_body=b'sample',
                                           **headers,**{'Content-Type':'application/octet-stream'})
                    self.assertEqual(code,200)
                    source = fixture_root/(mode+'.txt')
                    self.assertEqual(source.read_bytes(),b'sample')
                    file = self.server.application.transfers.enqueue(key*31+'3',device['device'],source)
                    code, _, reply = self.send(port,'file-ticket',{'id':file},auth=auth,origin=origin,**headers)
                    self.assertEqual(code,200)
                    self.assertEqual('Secure' in reply['Set-Cookie'],mode != 'http')
                    cookie = reply['Set-Cookie'].split(';')[0]
                    code, data, _ = self.send(port,'file-download/'+file,origin=None,raw_response=True,
                                              Cookie=cookie,**headers)
                    self.assertEqual((code,data),(200,b'sample'))

    def test_scoped_live_catalog_and_safe_full_commands_on_partial_install(self):
        import shlex
        port = self.start_https()
        phone, _ = self.pair(port, control=True, configuration=False)
        clipboard, _ = self.pair(port, clipboard=True, configuration=False)
        denied, _ = self.pair(port, configuration=False)
        self.assertEqual(self.send(port,'catalog',auth=denied)[0],403)
        self.assertEqual(self.send(port,'catalog',auth=phone)[1],{'groups':[]})
        (self.manager.core.BIN/'audio-control').touch()
        self.assertEqual(self.send(port,'catalog',auth=clipboard)[1],{'groups':[]})
        groups = self.send(port,'catalog',auth=phone)[1]['groups']
        self.assertTrue(groups)
        self.assertTrue(all(entry['component']=='audio' for group in groups for entry in group['entries']))
        args = ('semi; colon','name with "quotes"','price $5','È già pronto')
        command = self.manager.manager_catalog.ssh_target_command(('custom','example.sh',*args))
        self.assertEqual(shlex.split(command),[str(self.manager.core.CUSTOM_BIN/'example.sh'),*args])
        target = self.manager.manager_catalog.ssh_target_command(('profile','Living Room'))
        self.assertTrue(target.startswith('~/.local/'))
        self.assertEqual(shlex.split(target)[1:],['apply','Living Room'])

    def test_host_info_distinguishes_controller_installation_and_activation(self):
        import component_state

        port = self.start_https()
        authorized, _ = self.pair(port, configuration=True)
        denied, _ = self.pair(port, control=True, configuration=False)
        self.assertEqual(self.send(port,'host-info',auth=denied)[0],403)
        absent = self.send(port,'host-info',auth=authorized)[1]
        self.assertFalse(absent['controllers'])
        self.assertFalse(absent['componentEnabled']['controller-input'])
        bcm = self.manager
        bcm.core.UNIVERSAL_CONF.mkdir(exist_ok=True)
        (bcm.core.UNIVERSAL_CONF/'generic.json').touch()
        for name in ('steam_hid.py','bcm-controller-gamepads.py'):
            (bcm.core.BIN/name).touch()
        services = {'managed':[{'unit':'bcm-controller-gamepads.service','scope':'user','state':'inactive'}]}
        with patch.object(bcm.core,'visible_services',return_value=services), patch.object(bcm.manager_wake,'wake_inventory',return_value={}):
            for enabled in (True, False):
                component_state.set_enabled('controller-input',enabled,bcm.core.HOME)
                status, info, headers = self.send(port,'host-info',auth=authorized)
                self.assertEqual(status,200,info)
                self.assertTrue(info['controllers'])
                self.assertEqual(info['componentEnabled']['controller-input'],enabled)
                self.assertEqual(info['services'],services)
                self.assertEqual(headers['Cache-Control'],'no-store')

    def test_companion_dashboard_and_automation_scopes(self):
        port = self.start_https()
        limited, _ = self.pair(port, configuration=True)
        control, _ = self.pair(port, control=True, configuration=False)
        self.assertEqual(self.send(port,'pc-status',{'metrics':True},auth=limited)[0],403)
        self.assertEqual(self.send(port,'pc-status',{'metrics':False},auth=control)[:2],
                         (200,{'rows':[],'game':None}))
        for token in (limited,control):
            self.assertEqual(self.send(port,'automation',{'op':'apps'},auth=token)[0],403)

        privileged, _ = self.pair(port,control=True,custom=True,configuration=True)
        device = privileged.split('.')[0].split()[1]
        self.access.set_device_permission(device,True,'automation')
        for scope in ('custom','control','configuration'):
            with self.assertRaises(PermissionError):
                self.access.set_device_permission(device,False,scope)
        with patch.object(self.manager.manager_components,'component_enabled',return_value=True):
            self.assertEqual(self.send(port,'automation',{'op':'list'},auth=privileged)[0],200)
            status,reply,*_ = self.send(port,'automation',{'op':'save','kind':'routine','name':''},auth=privileged)
            self.assertEqual(status,422)
            self.assertIn('Enter a name',reply['error'])
            self.assertEqual(self.send(port,'pc-status',{'op':'quitGame'},auth=control)[0],422)
            with patch('automation.manage',side_effect=ValueError('private output')):
                self.assertNotIn('private output',self.send(port,'automation',{'op':'list'},auth=privileged)[1]['error'])
            self.access.set_device_permission(device,False,'automation')
            self.assertEqual(self.send(port,'automation',{'op':'list'},auth=privileged)[0],403)

    def test_controller_batteries_in_status_and_host_info_require_scope(self):
        port = self.start_https()
        batteries = [{'name':'DualSense Wireless Controller', 'capacity':73,
                      'status':'Charging', 'model':'Sony DualSense',
                      'deviceId':'usb-' + '1' * 32, 'deviceName':'Bedroom Controller',
                      'originalName':'DualSense Wireless Controller'}]
        devices = [{'id':'usb-' + '1' * 32, 'name':'Bedroom Controller',
                    'originalName':'DualSense Wireless Controller', 'connection':'USB',
                    'present':True, 'classification':'Controller'}]
        status_value = {'devices':devices, 'batteries':batteries}
        authorized, _ = self.pair(port, configuration=True)
        control, _ = self.pair(port, control=True, configuration=False)
        other, _ = self.pair(port, configuration=False)
        with patch.object(self.backend.wake_on_controller, 'controller_status', return_value=status_value):
            code, status, _ = self.send(port, 'status', auth=authorized)
            self.assertEqual((code, status.get('controllerBatteries')), (200, batteries))
            self.assertEqual(status.get('controllerDevices'), devices)
            code, status, _ = self.send(port, 'status', auth=control)
            self.assertEqual((code, status.get('controllerBatteries')), (200, batteries))
            code, status, _ = self.send(port, 'status', auth=other)
            self.assertEqual(code, 200)
            self.assertNotIn('controllerBatteries', status)
            self.assertNotIn('controllerDevices', status)
            code, info, _ = self.send(port, 'host-info', auth=authorized)
            self.assertEqual((code, info.get('controllerBatteries')), (200, batteries))
            self.assertEqual(info.get('controllerDevices'), devices)
            self.assertEqual(self.send(port, 'host-info', auth=control)[0], 403)
            self.assertEqual(self.send(port, 'host-info', auth=other)[0], 403)

    def test_controller_classification_change_notifies_remote_clients(self):
        port = self.start_https()
        auth, _ = self.pair(port, control=True, configuration=False)
        wake_file = self.backend.wake_on_controller.wake_monitor_path(self.manager.core.HOME)
        wake_file.parent.mkdir(parents=True, exist_ok=True)
        with ExitStack() as cleanup:
            updates = self.sync.ConfigurationChanges()
            cleanup.callback(updates.close)
            self.server.changes = updates
            _, status, _ = self.send(port, 'status', auth=auth)
            self.assertIn('controllerBatteries', status)
            wake_file.write_text(json.dumps({
                'classifications': {'usb-' + '0' * 32: {'classification': 'Generic Device'}}}), encoding='utf-8')
            deadline = time.monotonic() + 2
            while updates.cursor == status['cursor'] and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertNotEqual(updates.cursor, status['cursor'])
            code, change, _ = self.send(port, 'changes?since=' + status['cursor'], auth=auth)
            self.assertEqual(code, 200)
            self.assertNotEqual(change['cursor'], status['cursor'])
            code, latest, _ = self.send(port, 'status', auth=auth)
            self.assertEqual(code, 200)
            self.assertIn('controllerBatteries', latest)
            self.assertIn('controllerDevices', latest)

    def test_controller_rename_notifies_remote_clients(self):
        port = self.start_https()
        auth, _ = self.pair(port, control=True, configuration=False)
        wake_file = self.backend.wake_on_controller.wake_monitor_path(self.manager.core.HOME)
        wake_file.parent.mkdir(parents=True, exist_ok=True)
        key = 'usb-' + '2' * 32
        with ExitStack() as cleanup:
            updates = self.sync.ConfigurationChanges()
            cleanup.callback(updates.close)
            self.server.changes = updates
            _, status, _ = self.send(port, 'status', auth=auth)
            wake_file.write_text(json.dumps({'aliases': {key: 'Bedroom Controller'}}), encoding='utf-8')
            deadline = time.monotonic() + 2
            while updates.cursor == status['cursor'] and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertNotEqual(updates.cursor, status['cursor'])
            code, change, _ = self.send(port, 'changes?since=' + status['cursor'], auth=auth)
            self.assertEqual(code, 200)
            self.assertNotEqual(change['cursor'], status['cursor'])

    def test_gamescope_socket_creation_and_removal_notify_existing_clients(self):
        import bcm_paths
        import socket
        runtime = self.manager.core.HOME/'runtime-fixture'
        runtime.mkdir()
        with patch.object(bcm_paths,'runtime_dir',return_value=runtime):
            updates = self.sync.ConfigurationChanges()
            self.addCleanup(updates.close)
            cursor = updates.cursor
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as compositor:
                path=runtime/'gamescope-99'
                compositor.bind(str(path))
                with updates.lock:
                    self.assertTrue(updates.lock.wait_for(lambda: updates.cursor!=cursor,timeout=2))
                    changed=updates.cursor
                self.assertNotEqual(changed,cursor)
                path.unlink()
                with updates.lock:
                    self.assertTrue(updates.lock.wait_for(lambda: updates.cursor!=changed,timeout=2))

    def test_manager_state_reports_controller_batteries(self):
        batteries = [{'name':'Xbox Wireless Controller', 'capacity':55,
                      'status':'Discharging', 'model':''}]
        with patch.object(self.backend.wake_on_controller, 'controller_batteries', return_value=batteries):
            self.assertEqual(self.manager.manager_state.response_state()['controllerBatteries'], batteries)

    def test_sleep_timer_delays_start_replace_cancel_and_stale_cleanup(self):
        manager = self.manager
        power = manager.core.BIN/'power-ssh'
        power.write_text('#!/bin/sh\n', encoding='utf-8')
        power.chmod(0o755)
        path = manager.core.CONF/'sleep-timer.json'
        clock = [1_700_000_000.0]
        calls = []
        active = [True]
        def fake_run(args, **kwargs):
            args = list(args)
            calls.append(args)
            if args[:4] == ['systemctl','--user','is-active',manager.manager_wake.SLEEP_TIMER_UNIT]:
                return subprocess.CompletedProcess(args, 0 if active[0] else 3,
                                                   stdout='active\n' if active[0] else 'inactive\n')
            return subprocess.CompletedProcess(args, 0, stdout='')
        with patch.object(manager.core.subprocess, 'run', side_effect=fake_run), \
             patch.object(manager.core.time, 'time', side_effect=lambda: clock[0]):
            status = manager.manager_wake.start_sleep_timer(15)
            previous_calls = len(calls)
            with self.assertRaisesRegex(manager.manager_wake.UserError,'already active'):
                manager.manager_wake.start_sleep_timer(1440,automatic=True)
            self.assertFalse(any('stop' in call or 'systemd-run' in call for call in calls[previous_calls:]))
            identity=status.pop('timerId')
            self.assertEqual(status, {'active':True, 'deadline':clock[0] + 900, 'minutes':15, 'origin':'manual'})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            record=json.loads(path.read_text(encoding='utf-8'))
            self.assertGreater(record.pop('monotonicDeadline'),0)
            self.assertEqual(record,
                             {'deadline':clock[0] + 900, 'minutes':15, 'origin':'manual'})
            # Automation cancel MUST protect manual timers.
            protected = manager.manager_wake.cancel_sleep_timer(automatic=True, owner_id='steam-idle-1')
            self.assertIs(protected.get('protected'), True)
            self.assertIs(protected.get('cancelled'), False)
            self.assertTrue(protected.get('active'))
            launch = [call for call in calls if call[0] == 'systemd-run'][-1]
            self.assertEqual(launch[:7], [
                'systemd-run','--user','--unit=bcm-sleep-timer','--collect','-p','RuntimeMaxSec=1020s','--'])
            self.assertEqual(launch[7:11], [sys.executable, '-c', manager.manager_wake.SLEEP_TIMER_WORKER, '900'])
            self.assertEqual(launch[11:], [str(manager.core.BIN/'power-ssh'), 'suspend'])
            for invalid in (0, -1, 1441, 60.0, '15', True, None):
                before = len([call for call in calls if call[0] == 'systemd-run'])
                with self.assertRaisesRegex(ValueError, 'Choose 1 to 1440'):
                    manager.manager_wake.start_sleep_timer(invalid)
                self.assertEqual(len([call for call in calls if call[0] == 'systemd-run']), before)
            clock[0] += 60
            replaced = manager.manager_wake.start_sleep_timer(30)
            self.assertNotEqual(replaced.pop('timerId'),identity)
            self.assertEqual(replaced, {'active':True, 'deadline':clock[0] + 1800, 'minutes':30, 'origin':'manual'})
            launches = [index for index, call in enumerate(calls) if call[0] == 'systemd-run']
            self.assertTrue(any(call[:4] == ['systemctl','--user','stop',manager.manager_wake.SLEEP_TIMER_UNIT]
                                for call in calls[:launches[-1]]))
            launch = calls[launches[-1]]
            self.assertEqual(launch[5], 'RuntimeMaxSec=1920s')
            self.assertEqual(launch[10], '1800')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['minutes'], 30)
            cancelled = manager.manager_wake.cancel_sleep_timer()
            self.assertEqual(cancelled, {'active':False, 'deadline':None, 'minutes':None})
            self.assertFalse(path.exists())
            self.assertEqual(calls[-1], ['systemctl','--user','stop',manager.manager_wake.SLEEP_TIMER_UNIT])
            active[0] = False
            clock[0] += 10
            path.write_text(json.dumps({'deadline':clock[0] + 900, 'minutes':15}), encoding='utf-8')
            self.assertEqual(manager.manager_wake.sleep_timer_status(),
                             {'active':False, 'deadline':None, 'minutes':None})
            self.assertFalse(path.exists())
            path.write_text(json.dumps({'deadline':clock[0] - 1, 'minutes':15}), encoding='utf-8')
            self.assertFalse(manager.manager_wake.sleep_timer_status()['active'])
            self.assertFalse(path.exists())
            path.write_text('{broken', encoding='utf-8')
            self.assertFalse(manager.manager_wake.sleep_timer_status()['active'])
            self.assertFalse(path.exists())

    def test_sleep_timer_missing_record_and_failed_replacement(self):
        wake = self.manager.manager_wake
        path = wake._sleep_timer_path()
        power = self.manager.core.BIN/'power-ssh'
        power.write_text('#!/bin/sh\nexit 0\n')
        power.chmod(0o700)
        active = dict(code=0,output='active')
        inactive = dict(code=3,output='inactive')
        failed = dict(code=1,output='')
        with patch.object(self.manager.core,'script_check') as check:
            check.return_value = active
            self.assertEqual(wake.sleep_timer_status(),
                             dict(active=True,unknown=True,minutes=None,deadline=None))
            check.side_effect = [active, failed, active]
            with self.assertRaisesRegex(ValueError,'stopped'):
                wake.start_sleep_timer(30,'shutdown')
            self.assertFalse(path.exists())
            check.side_effect = [failed]
            with self.assertRaises(ValueError):
                wake.start_sleep_timer(30,'shutdown')
            check.side_effect = [inactive,failed,inactive]
            with self.assertRaisesRegex(ValueError,'could not start'):
                wake.start_sleep_timer(30,'shutdown')
            self.assertFalse(path.exists())
            check.side_effect = [active,dict(code=0,output=''),failed,active,active]
            with self.assertRaisesRegex(ValueError,'could not start'):
                wake.start_sleep_timer(30,'shutdown')
            self.assertEqual(wake.sleep_timer_status(),
                             dict(active=True,unknown=True,minutes=None,deadline=None))
            check.side_effect = [failed,active]
            with self.assertRaises(ValueError):
                wake.cancel_sleep_timer()
            check.side_effect = [dict(code=0,output=''),inactive]
            self.assertFalse(wake.cancel_sleep_timer()['active'])
            self.assertFalse(wake.sleep_timer_status()['active'])
            check.side_effect = [failed]
            self.assertTrue(wake.sleep_timer_status()['unknown'])
            check.side_effect = [inactive,dict(code=0,output=''),active]
            self.assertEqual(wake.start_sleep_timer(15)['minutes'],15)

    def test_sleep_timer_failed_record_commit_recovers(self):
        wake = self.manager.manager_wake
        power = self.manager.core.BIN/'power-ssh'
        power.write_text('#!/bin/sh\nexit 0\n')
        power.chmod(0o700)
        save = self.manager.core.backup_atomic
        def fail_commit(path, data):
            if 'minutes' in data:
                raise OSError
            save(path,data)
        inactive = dict(code=3,output='inactive')
        active = dict(code=0,output='active')
        success = dict(code=0,output='')
        failed = dict(code=1,output='')
        with (patch.object(self.manager.core,'backup_atomic',side_effect=fail_commit),
              patch.object(self.manager.core,'script_check') as check):
            check.side_effect = [inactive,success,success]
            with self.assertRaises(OSError):
                wake.start_sleep_timer(15)
            self.assertEqual(check.call_args.args[0],['systemctl','--user','stop',wake.SLEEP_TIMER_UNIT])
            self.assertFalse(wake._sleep_timer_path().exists())
            check.side_effect = [inactive,success,failed,active,active,success]
            with self.assertRaisesRegex(ValueError,'stopped'):
                wake.start_sleep_timer(30,'shutdown')
            self.assertEqual(wake.sleep_timer_status(),
                             dict(active=True,unknown=True,minutes=None,deadline=None))
            wake.cancel_sleep_timer()
            self.assertFalse(wake._sleep_timer_path().exists())

    def test_sleep_timer_uncertain_and_resume(self):
        wake=self.manager.manager_wake
        path=wake._sleep_timer_path()
        path.write_text(json.dumps(dict(deadline=1,minutes=15,monotonicDeadline=500)))
        with patch.object(self.manager.core,'script_check',return_value=dict(code=1,output='')) as check:
            with self.assertRaises(ValueError):
                wake.cancel_sleep_timer()
            self.assertTrue(wake.sleep_timer_status()['unknown'])
            self.assertTrue(path.exists())
            check.return_value=dict(code=0,output='active')
            with patch.object(wake.time,'monotonic',return_value=400), patch.object(wake.time,'time',return_value=200):
                self.assertEqual(wake.sleep_timer_status()['deadline'],300)
            wake.cancel_sleep_timer()
            self.assertFalse(path.exists())

    def test_sleep_timer_write_failure_and_disable(self):
        manager=self.manager
        wake=manager.manager_wake
        components=manager.manager_components
        power=manager.core.BIN/'power-ssh'
        power.write_text('#!/bin/sh\nexit 0\n')
        power.chmod(0o700)
        with patch.object(manager.core,'backup_atomic',side_effect=OSError), \
             patch.object(manager.core,'script_check',return_value=dict(code=3,output='inactive')) as run:
            with self.assertRaises(OSError):
                wake.start_sleep_timer(15)
            self.assertFalse(any(c.args[0][0]=='systemd-run' for c in run.call_args_list))
        path=wake._sleep_timer_path()
        path.write_text('{"minutes":15,"deadline":5}')
        health={'system-power':dict(installed=True,health='healthy')}
        with patch.object(components,'component_health',return_value=health), \
             patch.object(manager.core.subprocess,'run',return_value=subprocess.CompletedProcess([],1,stdout='')) as run:
            with self.assertRaises(ValueError):
                components.set_component_activation('system-power',False)
            self.assertTrue(path.exists())
            run.return_value=subprocess.CompletedProcess([],0,stdout='')
            components.set_component_activation('system-power',False)
            self.assertFalse(path.exists())
            self.assertEqual(run.call_args.args[0],['systemctl','--user','stop',wake.SLEEP_TIMER_UNIT])

    def test_sleep_timer_requires_enabled_power_component(self):
        import component_state

        manager = self.manager
        power = manager.core.BIN/'power-ssh'
        calls = []
        def fake_run(args, **kwargs):
            calls.append(list(args))
            return subprocess.CompletedProcess(args, 0, stdout='active\n')
        with patch.object(manager.core.subprocess, 'run', side_effect=fake_run):
            with self.assertRaises(ValueError):
                manager.manager_wake.start_sleep_timer(15)
            self.assertEqual(calls, [])
        power.write_text('#!/bin/sh\n', encoding='utf-8')
        power.chmod(0o755)
        component_state.set_enabled('system-power', False, manager.core.HOME)
        with patch.object(manager.core.subprocess, 'run', side_effect=fake_run):
            with self.assertRaises(ValueError):
                manager.manager_wake.start_sleep_timer(15)
            self.assertEqual(calls, [])

    def test_media_system_volume_reuses_the_audio_backend(self):
        with patch.object(self.manager.core,'script_check') as run:
            run.side_effect = [{'code':0,'output':'Volume: front-left: 20972 /  32% / -29.69 dB'},
                               {'code':0,'output':'Mute: yes'}]
            self.assertEqual(self.backend.media_audio(),{'volume':.32,'muted':True})
            run.side_effect = None
            run.return_value = {'code':0}
            self.backend.media_audio('SystemVolume',.42)
            run.assert_called_with([str(self.manager.core.BIN/'audio-control'),'volume-set','42'],5)
            self.backend.media_audio('SystemMute')
            run.assert_called_with([str(self.manager.core.BIN/'audio-control'),'volume-mute'],5)
            for value in (True, -1, 1.01, '42%'):
                with self.assertRaises(ValueError):
                    self.backend.media_audio('SystemVolume',value)

    def test_now_playing_requires_control_and_enabled_audio(self):
        import component_state
        port = self.start_https()
        (self.manager.core.BIN/'audio-control').touch()
        control, _ = self.pair(port, control=True, configuration=False)
        config, _ = self.pair(port, configuration=True)
        self.server.changes = self.sync.ConfigurationChanges()
        self.addCleanup(self.server.changes.close)
        media = self.server.application.media = Mock(revision=7)
        media.snapshot.return_value = {'revision':'7','players':[{'title':'Live only'}]}
        media.command.return_value = {'ok':True}
        path = 'changes?since=0&media=0'
        self.assertNotIn('media',self.send(port,path,auth=config)[1])
        self.assertEqual(self.send(port,'media',{'action':'Play'},auth=config)[0],403)
        self.assertNotIn('media',self.send(port,path+'&volume=only',auth=config)[1])
        self.assertEqual(self.send(port,'media',{'action':'SystemMute'},auth=config)[0],403)
        media.start.assert_not_called()
        for mode in ('only','both'):
            self.assertEqual(self.send(port,path+'&volume='+mode,auth=control)[0],200)
            media.snapshot.assert_called_with(volume=True,players=mode=='both')
        self.assertEqual(self.send(port,path,auth=control)[1]['media'],media.snapshot.return_value)
        self.assertEqual(self.send(port,'media',{'action':'Play'},auth=control)[0],200)
        _, status, _ = self.send(port,'status',auth=control)
        self.assertTrue(status['nowPlaying'])
        self.assertNotIn('Live only',str(status))
        component_state.set_enabled('system-audio',False,self.manager.core.HOME)
        self.assertNotIn('media',self.send(port,path,auth=control)[1])
        self.assertEqual(self.send(port,'media',{'action':'Play'},auth=control)[0],409)
        media.command.assert_called_once()

    def test_sleep_timer_remote_scope_feature_and_action_gate(self):
        import component_state

        port = self.start_https()
        power = self.manager.core.BIN/'power-ssh'
        power.write_text('#!/bin/sh\n', encoding='utf-8')
        power.chmod(0o755)
        control, _ = self.pair(port, control=True, configuration=False)
        configuration, _ = self.pair(port, configuration=True)
        other, _ = self.pair(port, configuration=False)
        timer = {'active':True, 'deadline':1234, 'minutes':15,'action':'shutdown'}
        started = {'active':True, 'deadline':2234, 'minutes':30}
        cancelled = {'active':False, 'deadline':None, 'minutes':None}
        with patch.object(self.manager.manager_wake, 'sleep_timer_status', return_value=timer), \
             patch.object(self.manager.manager_wake, 'start_sleep_timer', return_value=started) as start, \
             patch.object(self.manager.manager_wake, 'cancel_sleep_timer', return_value=cancelled) as cancel:
            self.assertEqual(self.send(port, 'sleep-timer', auth=control)[:2], (200, timer))
            self.assertEqual(self.send(port, 'sleep-timer', auth=configuration)[0], 403)
            self.assertEqual(self.send(port, 'sleep-timer', auth=other)[0], 403)
            self.assertEqual(self.send(port, 'sleep-timer', {'minutes':30}, auth=control)[:2],
                             (200, started))
            start.assert_called_once_with(30)
            self.assertEqual(self.send(port, 'sleep-timer', {'minutes':30}, auth=configuration)[0], 403)
            self.assertEqual(self.send(port, 'sleep-timer', {'cancel':True}, auth=control)[:2],
                             (200, cancelled))
            cancel.assert_called_once_with()
            _, status, _ = self.send(port, 'status', auth=control)
            self.assertEqual(status.get('sleepTimer'), 1234)
            self.assertEqual(status.get('sleepTimerAction'),'shutdown')
            _, status, _ = self.send(port, 'status', auth=configuration)
            self.assertNotIn('sleepTimer', status)
            self.assertTrue(self.server.action_gate.acquire(blocking=False))
            try:
                start.reset_mock()
                status, error, _ = self.send(port,'sleep-timer',{'minutes':15},auth=control)
                self.assertEqual((status,error.get('code')),(409,'action_busy'))
                self.assertIn('Another action',error['error'])
                start.assert_not_called()
            finally:
                self.server.action_gate.release()
        component_state.set_enabled('system-power', False, self.manager.core.HOME)
        self.assertEqual(self.send(port, 'sleep-timer', auth=control)[0], 409)

    def test_keep_alive_reauthenticates_and_closes_bounded_connections(self):
        import socket
        port = self.start_https()
        auth,_ = self.pair(port)
        def request(extra=''):
            return (f'GET /bcm/v1/status HTTP/1.1\r\nHost: pc.example.test:{port}\r\n'
                    f'Origin: https://app.example.test\r\nAuthorization: {auth}\r\n'
                    f'X-BCM-Remote: 1\r\n{extra}\r\n').encode()
        def connect():
            client,server = socket.socketpair()
            self.addCleanup(client.close)
            client.settimeout(4)
            def serve():
                with server:
                    self.backend.RemoteHandler(server,('127.0.0.1',12345),self.server)
            worker = threading.Thread(target=serve,daemon=True)
            worker.start()
            return client
        def get(client,extra=''):
            client.sendall(request(extra))
            response = HTTPResponse(client)
            response.begin()
            payload = response.read()
            self.assertEqual(len(payload),int(response.getheader('Content-Length')))
            return response.status,response.will_close
        clients = [connect() for _ in range(5)]
        for i,client in enumerate(clients):
            self.assertEqual(get(client),(200,i==4))
        self.assertEqual(get(clients[0]),(200,False))
        self.assertEqual(get(clients[1],'Connection: close\r\n'),(200,True))
        self.assertEqual(get(clients[2],'Content-Length: 0\r\n'),(200,True))
        self.access.revoke(auth.split()[1].split('.')[0])
        self.assertEqual(get(clients[0]),(401,True))
        self.assertEqual(clients[3].recv(1),b'')
        self.assertEqual(get(connect()),(401,True))

    def test_https_origin_auth_replay_revocation_and_cache_headers(self):
        port = self.start_https()
        auth, code = self.pair(port)
        self.assertEqual(self.send(port,'pair',{'code':code['code'],'deviceName':'Repeat'})[0],403)
        if self.access.qr_library():
            self.assertGreater(len(code['qr']), 20)
        self.assertEqual(self.send(port,'status',auth=auth,origin='https://other.example.test')[0],403)
        self.assertEqual(self.send(port,'status',auth=auth,Host='other.example.test')[0],403)
        self.assertEqual(self.send(port,'status',auth=auth,**{'X-BCM-Remote':'0'})[0],403)
        self.assertEqual(self.send(port,'status')[0],401)
        self.assertEqual(self.send(port,'clipboard',{'operation':'read'},auth=auth)[0],403)
        self.assertEqual(self.send(port,'status',method='OPTIONS',**{'Access-Control-Request-Method':'GET',
                         'Access-Control-Request-Headers':'authorization, x-bcm-remote'})[0],204)
        result, status, headers = self.send(port,'status',auth=auth)
        self.assertEqual((result,status['protocol']), (200,1))
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertEqual(headers['Access-Control-Allow-Origin'],'https://app.example.test')
        device_id, token = auth.removeprefix('Bearer ').split('.')
        self.assertNotIn(token,self.access.DEVICES.read_text())
        self.access.revoke(device_id)
        self.assertEqual(self.send(port,'status',auth=auth)[0],401)

    def test_dynamic_sources_exclude_monitors_and_hidden_nodes(self):
        audio = self.manager.core.DISPLAY_AUDIO
        sources = [dict(name='voice',description='Virtual input'),dict(name='output.monitor'),
                   dict(name='monitor',monitor_of_sink=4),dict(name='internal',properties={'node.hidden':'true'})]
        with patch.object(audio,'_pactl_json',side_effect=[[],sources,[]]):
            self.assertEqual(audio.microphone_inventory(),[])
            self.assertEqual(audio.microphone_inventory(),[dict(id='voice',label='Virtual input')])
            self.assertEqual(audio.microphone_inventory(),[])

    def test_audio_inventory_includes_virtual_sinks(self):
        audio = self.manager.core.DISPLAY_AUDIO
        physical = {'name':'physical-output','index':3,'description':'Test speakers'}
        virtual = {'name':'sink-sunshine-stereo','index':4,'description':'Test streaming sink'}
        with patch.object(audio,'_pactl_available',return_value=True), \
                patch.object(audio,'_run_pactl',return_value=(0,'physical-output','')), \
                patch.object(audio,'_pactl_json',side_effect=[[physical,virtual],[]]), \
                patch.object(audio,'drm_display_edids',return_value={}), \
                patch.object(audio,'alsa_eld_entries',return_value=[]):
            inventory = audio.inventory()
        self.assertEqual([row['target']['sink_name'] for row in inventory['outputs']], ['physical-output','sink-sunshine-stereo'])
        self.assertEqual(inventory['current']['target']['sink_name'], 'physical-output')

    def test_audio_inventory_includes_active_controller_sink_and_hides_disabled_controller_card(self):
        audio = self.manager.core.DISPLAY_AUDIO
        controller_props = {
            'device.name': 'alsa_card.usb-Sony_DualSense-00',
            'device.description': 'DualSense Wireless Controller',
            'device.product.name': 'DualSense Wireless Controller',
            'device.vendor.id': '0x054c', 'device.product.id': '0x0ce6',
            'device.bus': 'usb', 'device.serial': 'SERIAL1234',
            'sysfs.path': '/devices/pci0000:00/usb1/1-3/sound/card2',
        }
        controller_sink = {
            'name': 'alsa_output.usb-Sony_DualSense-00.analog-stereo', 'index': 5,
            'description': 'DualSense Wireless Controller', 'active_port': 'analog-output-speaker',
            'properties': dict(controller_props),
        }
        bluetooth_sink = {
            'name': 'bcm_dualsense_bt_aabbccddee01', 'index': 7,
            'description': 'DualSense Wireless Controller (Bluetooth Headphones)',
            'properties': {
                'device.description': 'DualSense Wireless Controller (Bluetooth Headphones)',
                'device.icon_name': 'input-gaming', 'media.class': 'Audio/Sink',
                'monitor.channel-volumes': 'true',
            },
        }
        sunshine_sink = {'name': 'sink-sunshine-stereo', 'index': 6, 'description': 'Streaming sink'}
        active_card = {
            'name': 'alsa_card.usb-Sony_DualSense-00', 'properties': controller_props,
            'profiles': {'off': {'sinks': 0, 'sources': 0, 'available': True},
                         'output:analog-stereo': {'sinks': 1, 'sources': 0, 'available': True}},
            'active_profile': 'output:analog-stereo', 'ports': {},
        }
        disabled_props = {
            'device.name': 'alsa_card.usb-Sony_DualShock-00',
            'device.description': 'DualShock 4 Wireless Controller',
            'device.vendor.id': '0x054c', 'device.product.id': '0x09cc',
            'device.bus': 'usb',
            'sysfs.path': '/devices/pci0000:00/usb1/1-4/sound/card3',
        }
        disabled_card = {
            'name': 'alsa_card.usb-Sony_DualShock-00', 'properties': disabled_props,
            'profiles': {'off': {'sinks': 0, 'sources': 0, 'available': True},
                         'output:analog-stereo': {'sinks': 1, 'sources': 0, 'available': True}},
            'active_profile': 'off',
            'ports': {'analog-output-speaker': {
                'description': 'Speaker', 'availability': 'yes',
                'profiles': ['output:analog-stereo'], 'properties': {'port.type': 'speaker'}}},
        }
        with patch.object(audio, '_pactl_available', return_value=True), \
                patch.object(audio, '_run_pactl',
                             return_value=(0, 'alsa_output.usb-Sony_DualSense-00.analog-stereo', '')), \
                patch.object(audio, '_pactl_json',
                             side_effect=[[controller_sink, bluetooth_sink, sunshine_sink],
                                          [active_card, disabled_card]]), \
                patch.object(audio, 'drm_display_edids', return_value={}), \
                patch.object(audio, 'alsa_eld_entries', return_value=[]):
            inventory = audio.inventory()
        names = [row['target'].get('sink_name') for row in inventory['outputs']]
        self.assertIn('alsa_output.usb-Sony_DualSense-00.analog-stereo', names)
        self.assertIn('bcm_dualsense_bt_aabbccddee01', names)
        self.assertIn('sink-sunshine-stereo', names)
        bluetooth_controller = next(
            row for row in inventory['outputs']
            if row['target'].get('sink_name') == 'bcm_dualsense_bt_aabbccddee01')
        self.assertEqual(bluetooth_controller['label'],
                         'DualSense Wireless Controller (Bluetooth Headphones)')
        self.assertEqual(bluetooth_controller['target']['bus'], 'bluetooth')
        self.assertEqual(bluetooth_controller['target']['port_type'], 'bluetooth')
        self.assertFalse(any(row['target'].get('card_name') == 'alsa_card.usb-Sony_DualShock-00'
                             for row in inventory['outputs']))
        controller = next(row for row in inventory['outputs']
                          if row['target'].get('sink_name') ==
                          'alsa_output.usb-Sony_DualSense-00.analog-stereo')
        self.assertEqual(controller['target']['bus'], 'usb')
        self.assertEqual(controller['target']['vendor_id'], '0x054c')
        self.assertEqual(controller['target']['product_id'], '0x0ce6')
        self.assertEqual(inventory['current']['target']['sink_name'],
                         'alsa_output.usb-Sony_DualSense-00.analog-stereo')

    def test_pairing_link_requires_separate_code_and_leaving_invalidates_only_that_invite(self):
        first = self.access.invite({}, owner='desktop-session')
        second = self.access.invite({}, owner='other-session')
        fragment = second['link'].split('#pair=')[1]
        payload = json.loads(urlsafe_b64decode(fragment + '=' * (-len(fragment) % 4)))
        self.assertNotIn('code', payload)
        self.assertEqual(payload['endpoint'], self.config['endpoint'])
        self.access.cancel_invite(first['code'])
        self.access.clear_invite('owner', 'desktop-session')
        self.assertTrue(self.access.INVITE.exists())
        self.access.cancel_invite(second['code'])
        self.assertFalse(self.access.INVITE.exists())
        with self.assertRaises(PermissionError):
            self.access.redeem(second['code'], 'Test phone')
        expired = self.access.invite({})
        with patch.object(self.access.time, 'time', return_value=time.time()+301):
            with self.assertRaises(self.access.ExpiredInvitation):
                self.access.redeem(expired['code'], 'Test phone')
            self.assertEqual(self.send(self.start_https(),'pair',{'code':expired['code'],'deviceName':'Test Phone'})[0],410)

    def test_change_watches_follow_replaced_directories_without_rearming_on_writes(self):
        core = self.manager.core
        directory = core.UNIVERSAL_CONF
        directory.mkdir()
        with patch.object(self.sync.socket,'socket',side_effect=OSError):
            updates = self.sync.ConfigurationChanges(local=True)
        self.addCleanup(updates.close)
        def change(operation, key):
            before = int(updates.cursor)
            operation()
            with updates.lock:
                self.assertTrue(updates.lock.wait_for(lambda: updates.recent.get(key,0)>before,2),key)

        initial = len(updates.watches)
        with patch.object(updates,'watch_directories',wraps=updates.watch_directories) as refresh:
            change(lambda: (core.CONF/'displays.json').write_text('{}'), 'displays.json')
            refresh.assert_not_called()
        for index in range(3):
            old = core.HOME/f'old-{index}'
            change(lambda: directory.rename(old),'controllers')
            change(directory.mkdir,'controllers')
            change(lambda: (directory/'steam.json').write_text('{}'),'steam.json')
            self.assertEqual(len(updates.watches),initial)
        updates.close()
        self.assertFalse(updates.worker.is_alive())
        self.assertIsNone(updates.wait(updates.cursor,owner='fixture'))
        self.assertFalse(updates.owners)

    def test_listener_failures_do_not_skip_other_cleanup(self):
        runtime = self.backend.Listeners.__new__(self.backend.Listeners)
        runtime.notifications = Mock()
        runtime.route_events = Mock()
        first, second = Mock(), Mock()
        runtime.listeners = {'http':first,'https':second}
        first.shutdown.side_effect = OSError('fixture')
        application = runtime.application = self.backend.RemoteApplication.__new__(self.backend.RemoteApplication)
        application.media, application.streaming = Mock(), Mock()
        changes = application.changes = Mock()
        application.media.close.side_effect = ValueError('fixture')
        with self.assertRaises(ValueError):
            runtime.close()
        for listener in (first,second):
            listener.shutdown.assert_called_once_with()
            listener.server_close.assert_called_once_with()
        self.assertEqual(runtime.listeners,{})
        self.assertIsNone(runtime.route_events)
        application.streaming.close.assert_called_once_with()
        changes.close.assert_called_once_with()

    def test_failed_remote_request_releases_capacity_and_logs_no_peer(self):
        server = self.backend.RemoteServer.__new__(self.backend.RemoteServer)
        server.tls = None
        server.application = SimpleNamespace(peer_lock=threading.Lock(),peers={})
        server.slots = threading.BoundedSemaphore(1)
        self.assertTrue(server.slots.acquire(False))
        self.assertTrue(server.acquire_peer('fixture'))
        with (patch.object(server,'finish_request',side_effect=AssertionError('private')),
              patch.object(server,'shutdown_request',side_effect=OSError('fixture')),
              patch.object(self.backend.bcm_log,'record') as record):
            server.process_request_thread(Mock(),('fixture',1))
        self.assertEqual([call.args[:2] for call in record.call_args_list],
                         [('remote-api','request-failed'),('remote-api','request-close-failed')])
        self.assertEqual(server.application.peers,{})
        self.assertTrue(server.slots.acquire(False))

    def test_sync_revision_and_shared_file_change_notification(self):
        port = self.start_https()
        auth, _ = self.pair(port)
        with ExitStack() as cleanup:
            updates = self.sync.ConfigurationChanges()
            cleanup.callback(updates.close)
            self.server.changes = updates
            _, snapshot, _ = self.send(port,'snapshot',auth=auth)
            _, status, _ = self.send(port,'status',auth=auth)
            self.assertEqual(status['revision'], snapshot['revision'])
            self.assertEqual(status['catalogStamp'], snapshot['catalogStamp'])
            self.manager.manager_controllers.set_preferred_controller('xbox')
            deadline = time.monotonic() + 2
            while updates.cursor == status['cursor'] and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertNotEqual(updates.cursor, status['cursor'])
            status_code, change, _ = self.send(port,'changes?since='+status['cursor'],auth=auth)
            self.assertEqual(status_code, 200)
            self.assertNotEqual(change['cursor'], status['cursor'])
            _, changed, _ = self.send(port,'status',auth=auth)
            self.assertNotEqual(changed['revision'], status['revision'])

    def test_action_favorites_share_revisions_and_keep_older_clients_compatible(self):
        port = self.start_https()
        auth, _ = self.pair(port)
        (self.manager.core.BIN/'audio-control').touch()
        accept = {'Accept':self.backend.FAVORITES_ACCEPT}
        action, other = (item['id'] for item in self.manager.manager_catalog.actions_test_catalog()['groups'][0]['entries'][:2])
        _, before, _ = self.send(port,'snapshot',auth=auth,**accept)
        with self.enterContext(ExitStack()) as cleanup:
            updates = self.sync.ConfigurationChanges()
            cleanup.callback(updates.close)
            self.server.changes = updates
            cursor = updates.cursor
            self.manager.manager_catalog.toggle_action_favorite(action,True)
            _, change, _ = self.send(port,'changes?since='+cursor,auth=auth)
            self.assertNotEqual(change['cursor'],cursor)
            _, saved, _ = self.send(port,'snapshot',auth=auth,**accept)
            self.assertEqual(saved['configuration']['favorites'],{action:''})
            self.assertNotEqual(before['revision'],saved['revision'])
            config = {**saved['configuration'],'favorites':{other:'Preferred'}}
            code, reply, _ = self.send(port,'sync',{'revision':saved['revision'],'configuration':config,
                                                   'transaction':'c'*32},auth=auth,**accept)
            self.assertEqual(code,200)
            self.assertEqual(reply['configuration']['favorites'],{other:'Preferred'})
            self.assertEqual(self.manager.manager_catalog.action_favorites(),{other:'Preferred'})
            _, old, _ = self.send(port,'snapshot',auth=auth)
            self.assertNotIn('favorites',old['configuration'])
            code, _, _ = self.send(port,'sync',{'revision':old['revision'],'configuration':old['configuration'],
                                               'transaction':'d'*32},auth=auth)
            self.assertEqual(code,200)
            self.assertEqual(self.manager.manager_catalog.action_favorites(),{other:'Preferred'})

    def test_overview_reports_shared_backend_and_disabled_connections(self):
        with patch.object(self.access,'addon_installed',return_value=True), \
             patch.object(self.manager.core,'_fresh_status',return_value='active'):
            self.assertEqual(self.manager.manager_remote.interface_states(),{'bcm-remote':'Running'})
            self.access.save_connections({'https':{**self.config,'enabled':False}})
            self.assertEqual(self.manager.manager_remote.interface_states(),{'bcm-remote':'Disabled'})

    def test_listener_can_retry_when_the_lan_address_is_unavailable_at_startup(self):
        access = self.access
        config = access.http_config({'address':'127.0.0.1','interface':'fixture','prefix':8})
        unavailable = OSError(errno.EADDRNOTAVAIL, 'Address is not available yet')
        with patch.object(access,'listener',return_value=('127.0.0.1',0)):
            with patch.object(self.backend.RemoteServer,'server_bind',side_effect=unavailable), \
                    patch.object(self.backend.capture,'Sessions') as sessions:
                with self.assertRaises(OSError) as error:
                    self.backend.RemoteServer(config)
                self.assertEqual(error.exception.errno,errno.EADDRNOTAVAIL)
                sessions.assert_not_called()
            recovered = self.backend.RemoteServer(config)
            self.addCleanup(recovered.server_close)
            self.assertGreater(recovered.server_port,0)

    def test_path_grant_requires_https_and_automation(self):
        access = self.access
        for realm in ('http','https'):
            access.write(access.DEVICES,{'fixture':dict(scopes=['control','configuration','custom'],realm=realm)})
            with self.assertRaises(PermissionError):
                access.set_device_permission('fixture',True,'open-path')
            access.set_device_permission('fixture',True,'automation')
            if realm=='http':
                with self.assertRaises(PermissionError):
                    access.set_device_permission('fixture',True,'open-path',unencrypted_confirmed=True)
            else:
                access.set_device_permission('fixture',True,'open-path')
                self.assertIn('open-path',access.devices()['fixture']['scopes'])

    def test_http_scope_changes_require_consent(self):
        access=self.access
        for realm in ('http','https','tailscale'):
            for scope in ('streaming','file-transfer','remote-input','custom','clipboard','steam-view'):
                access.write(access.DEVICES,{'fixture':dict(scopes=['control'],realm=realm)})
                if realm=='http':
                    with self.assertRaises(PermissionError):
                        access.set_device_permission('fixture',True,scope)
                    self.assertNotIn(scope,access.devices()['fixture']['scopes'])
                    access.set_device_permission('fixture',True,scope,unencrypted_confirmed=True)
                access.set_device_permission('fixture',True,scope)
                self.assertIn(scope,access.devices()['fixture']['scopes'])
                access.set_device_permission('fixture',False,scope)
                self.assertNotIn(scope,access.devices()['fixture']['scopes'])

    def test_http_pairing_and_token_survive_listener_restart_and_isolate_https(self):
        access = self.access
        _, secure_device = self._device(self.config)
        with closing(access.socket.socket()) as probe:
            probe.bind(('127.0.0.1',0))
            port = probe.getsockname()[1]
        network = {'interface':'fixture','address':'127.0.0.1','prefix':24}
        with patch.object(access,'HTTP_PORT',port), patch.object(access,'same_lan',return_value=True):
            config = access.http_config(network)
            access.save_connections({access.mode(config):config})
            for confirmed in (True,False):
                with self.assertRaisesRegex(ValueError,'requires HTTPS'):
                    access.invite({'remote-mic':True,'unencryptedConfirmed':confirmed})
            for scope in set(access.SENSITIVE_SCOPES)-{'remote-mic'}:
                with self.subTest(scope=scope), self.assertRaisesRegex(ValueError,'Confirm'):
                    access.invite({scope:True})
            for request in ({}, {'connection':'http'}):
                invitation = access.invite({**request,'integrations':True})
                self.assertNotIn('integrations',access.read(access.INVITE,{})['scopes'])
                access.cancel_invite(invitation['code'])
            # Light permissions need no extra step on an unencrypted connection.
            access.cancel_invite(access.invite({'control':True})['code'])
            code = access.invite({'streaming':True,'unencryptedConfirmed':True})['code']
            local = config['origin']

            def check(server, method, route, payload=None, auth=None, origin=local, extra=None):
                headers = {'Host':local.split('//')[1],'Origin':origin,'X-BCM-Remote':'1'}
                headers.update(extra or {})
                if auth:
                    headers['Authorization'] = auth
                if payload is not None:
                    headers['Content-Type'] = 'application/json'
                with closing(HTTPConnection('127.0.0.1',server.server_port,timeout=3)) as connection:
                    connection.request(method,route,json.dumps(payload) if payload is not None else None,headers)
                    reply = connection.getresponse()
                    return reply.status, json.loads(reply.read()), reply.getheader('Set-Cookie')

            def serve():
                server = self.backend.RemoteServer(config)
                thread = threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True)
                thread.start()
                return server

            server = serve()
            try:
                status, result, _ = check(server,'POST','/bcm/v1/pair',{'code':code,'deviceName':'Browser'})
                self.assertEqual(status,200,result)
                auth = 'Bearer '+result['device']+'.'+result['token']
                with self.assertRaisesRegex(PermissionError,'requires HTTPS'):
                    access.set_device_permission(result['device'],True,'remote-mic',unencrypted_confirmed=True)
                self.assertEqual(check(server,'GET','/bcm/v1/status',auth=secure_device)[0],401)
                self.assertEqual(check(server,'GET','/bcm/v1/status',auth=auth,origin='http://elsewhere.test')[0],403)
                self.assertEqual(check(server,'GET','/api/state',auth=auth)[0],404)
                self.assertEqual(check(server,'GET','/bcm-streaming/stream.html',auth=auth)[0],403)
                lease = 'a'*43
                # The test supplies a simulated installed streaming provider.
                self.enterContext(patch.object(access,'addon_installed',return_value=True))
                self.enterContext(patch.object(self.backend.capture,'installed',return_value=True))
                with patch.object(server.streaming,'begin',return_value=({'lease':'id'},lease)) as begin:
                    route = '/bcm/v1/streaming-start'
                    self.assertEqual(check(server,'POST',route,{},secure_device)[0],401)
                    self.assertEqual(check(server,'POST',route,{},auth,origin='http://elsewhere.test')[0],403)
                    begin.assert_not_called()
                    status, result, cookie = check(server,'POST',route,{},auth)
                    self.assertEqual(status,200)
                    self.assertEqual(cookie,f'bcmStreamingHttp={lease}; Path=/bcm-streaming/; HttpOnly; SameSite=Strict')
                with patch.object(server.streaming,'update_layout',return_value={'ok':True,'realign':False,'physicalMode':'keep','streamingProfile':'','temporary':False}) as upd:
                    layout_route = '/bcm/v1/streaming-layout'
                    status, result, _ = check(server,'POST',layout_route,{'lease':'id','physicalMode':'keep'},auth)
                    self.assertEqual(status,200,result)
                    self.assertFalse(result['realign'])
                    upd.assert_called_once()
                    upd.side_effect = ValueError('Live layout changes require an active Virtual Display stream.')
                    status, result, _ = check(server,'POST',layout_route,{'lease':'id','physicalMode':'keep'},auth)
                    self.assertEqual(status,422)
                    self.assertIn('Virtual Display',result['error'])
                with patch.object(server.streaming,'forward',return_value=(200,{},'application/json',{})) as forward:
                    route = '/bcm-streaming/stream.html'
                    check(server,'GET',route,extra={'Cookie':'bcmStreaming='+lease})
                    self.assertIsNone(forward.call_args.args[0])
                    self.assertEqual(check(server,'GET',route,extra={'Cookie':cookie.split(';')[0]})[0],200)
                    self.assertEqual(forward.call_args.args[0],lease)
                    forward.reset_mock()
                    self.assertEqual(check(server,'GET',route,origin='https://other.test',extra={'Cookie':cookie})[0],403)
                    forward.assert_not_called()
                with self.assertRaises(PermissionError):
                    access.authorize(auth)
            finally:
                server.shutdown()
                server.server_close()
            server = serve()
            try:
                status,result,_ = check(server,'GET','/bcm/v1/status',auth=auth)
                self.assertEqual((status,result['mode']),(200,'http'))
                access.revoke(auth.removeprefix('Bearer ').split('.')[0])
                self.assertEqual(check(server,'GET','/bcm/v1/status',auth=auth)[0],401)
            finally:
                server.shutdown()
                server.server_close()

    def _device(self, config):
        self.access.save_connections({self.access.mode(config):config})
        invitation = self.access.invite({})
        device = self.access.redeem(invitation['code'],'Fixture')
        return device, 'Bearer '+device['device']+'.'+device['token']

    def test_independent_listeners_cover_all_combinations_and_share_pairing(self):
        access = self.access
        with ExitStack() as sockets:
            ports = {}
            for kind in access.CONNECTIONS:
                probe = sockets.enter_context(closing(access.socket.socket()))
                probe.bind(('127.0.0.1',0))
                ports[kind] = probe.getsockname()[1]
        tls_context = ssl._create_unverified_context()
        http = access.http_config({'address':'127.0.0.1','interface':'fixture','prefix':8})
        def config(mode, endpoint, data):
            return {**data,'enabled':True,'mode':mode,'endpoint':endpoint,'origin':endpoint,'app':endpoint+'/'}
        configs = {
            'http':config('http',f'http://127.0.0.1:{ports["http"]}',http),
            'https':config('https',f'https://pc.example.test:{ports["https"]}',self.config),
            'tailscale':config('tailscale','https://pc.fixture.ts.net:8443',{**self.config,'bind':'100.100.1.1'}),
        }
        def request(kind, route, body=None, auth=None):
            origin = configs[kind]['origin']
            headers = {'Host':origin.split('//')[1],'Origin':origin,'X-BCM-Remote':'1'}
            if kind == 'tailscale':
                headers.update({'X-Forwarded-Proto':'https','X-Forwarded-For':'100.100.1.2'})
            if auth:
                headers['Authorization'] = auth
            if body is not None:
                headers['Content-Type'] = 'application/json'
            conn = (HTTPSConnection('127.0.0.1',ports[kind],context=tls_context,timeout=3) if kind == 'https'
                    else HTTPConnection('127.0.0.1',ports[kind],timeout=3))
            with closing(conn):
                conn.request('POST' if body is not None else 'GET',route,
                             json.dumps(body) if body is not None else None,headers)
                reply = conn.getresponse()
                content = reply.read()
                return reply.status, json.loads(content) if content else {}

        runtime = self.backend.Listeners()
        try:
            with patch.object(access,'TAIL_PROXY_PORT',ports['tailscale']), patch.object(access,'same_lan',return_value=True):
                for combination in (0,1,3,2,6,7,5,4):
                    enabled = {kind for index,kind in enumerate(access.CONNECTIONS) if combination & (1<<index)}
                    access.save_connections({kind:{**cfg,'enabled':kind in enabled} for kind,cfg in configs.items()})
                    previous = dict(runtime.listeners)
                    runtime.reconcile(access.connections())
                    self.assertEqual(set(runtime.listeners),enabled)
                    for kind in enabled:
                        server = runtime.listeners[kind]
                        self.assertIs(server.streaming,runtime.application.streaming)
                        self.assertIs(server.session_lock,runtime.application.session_lock)
                        if kind in previous:
                            self.assertIs(server,previous[kind])
                        self.assertEqual(request(kind,'/.well-known/bcm-remote')[0],204)
                    for kind in set(configs)-enabled:
                        with self.assertRaises(ConnectionRefusedError):
                            request(kind,'/.well-known/bcm-remote')
                    if combination == 7:
                        code = access.invite({'connection':'https'})['code']
                        pair = '/bcm/v1/pair'
                        body = {'code':code,'deviceName':'Secure fixture'}
                        self.assertEqual(request('http',pair,body)[0],403)
                        self.assertEqual(request('tailscale',pair,body)[0],403)
                        status, device = request('https',pair,body)
                        self.assertEqual(status,200)
                        auth = f"Bearer {device['device']}.{device['token']}"
                        self.assertEqual(request('https','/bcm/v1/status',auth=auth)[0],200)
                        self.assertEqual(request('tailscale','/bcm/v1/status',auth=auth)[0],200)
                        self.assertEqual(request('http','/bcm/v1/status',auth=auth)[0],401)
                        self.assertEqual(request('https',pair,body)[0],403)
                        access.revoke(device['device'])
                        self.assertEqual(request('tailscale','/bcm/v1/status',auth=auth)[0],401)
        finally:
            runtime.close()

    def test_local_http_rechecks_network_on_events_with_a_bounded_fallback(self):
        runtime = self.backend.Listeners()
        self.addCleanup(runtime.close)
        entries = {'http':{'mode':'http','enabled':True}}
        with (patch.object(runtime,'network_changed',side_effect=[False,False,True,False,False]),
              patch.object(self.backend.time,'monotonic',side_effect=[0,2,4,32,34]),
              patch.object(self.backend,'refresh_address',side_effect=lambda config: config) as probe):
            for _ in range(5):
                self.assertEqual(runtime.refresh_network(entries),entries)
            self.assertEqual(probe.call_count,3)
            runtime.refresh_network({'http':{'enabled':False}})
            self.assertIsNone(runtime.http_config)

    def test_tailnet_proxy_still_requires_bcm_authorization(self):
        access = self.access
        url = 'https://pc.fixture.ts.net:8443'
        config = {**self.config,'mode':'tailscale','endpoint':url,'origin':url,'app':url+'/',
                  'bind':'100.100.1.1'}
        _, auth = self._device(config)
        with closing(access.socket.socket()) as probe:
            probe.bind(('127.0.0.1',0))
            port = probe.getsockname()[1]
        with patch.object(access,'TAIL_PROXY_PORT',port):
            server = self.backend.RemoteServer(config)
        thread = threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True)
        thread.start()
        try:
            headers = {'Host':'pc.fixture.ts.net:8443','X-BCM-Remote':'1','X-Forwarded-For':'100.100.1.2'}
            def status(extra):
                with closing(HTTPConnection('127.0.0.1',port,timeout=3)) as connection:
                    connection.request('GET','/bcm/v1/status',headers={**headers,**extra})
                    reply = connection.getresponse()
                    reply.read()
                    return reply.status
            self.assertEqual(status({'Authorization':auth}),403)
            self.assertEqual(status({'X-Forwarded-Proto':'https'}),401)
            self.assertEqual(status({'X-Forwarded-Proto':'https','Authorization':auth}),200)
            self.assertEqual(status({'X-Forwarded-Proto':'https','Authorization':auth,'X-Forwarded-For':'192.168.10.2'}),403)
            self.assertEqual(status({'X-Forwarded-Proto':'https','Authorization':auth,'Tailscale-Funnel-Request':'?1'}),403)
            self.assertEqual(status({'X-Forwarded-Proto':'https','Authorization':auth,'Origin':'https://wrong.test'}),403)
        finally:
            server.shutdown()
            server.server_close()

    def test_tailscale_only_changes_its_own_serve_route(self):
        ts = importlib.import_module('remote_tailscale')
        info = {'ready':True,'domain':'pc.fixture.ts.net','address':'100.100.1.1'}
        key = f"{info['domain']}:{ts.PORT}"
        owned = {'TCP':{str(ts.PORT):{'HTTPS':True}}, 'Web':{key:{'Handlers':{'/':{'Proxy':ts.TARGET}}}}}
        unrelated = {'TCP':{'443':{'HTTPS':True}},'Web':{'pc.fixture.ts.net:443':{'Handlers':{'/':{'Proxy':'http://127.0.0.1:99'}}}}}
        with patch.object(ts,'status',return_value=info), patch.object(ts,'local_tailscale_address',return_value=info['address']), \
                patch.object(ts,'_serve') as command:
            with patch.object(ts,'_serve_status',side_effect=[unrelated,owned]):
                config,created = ts.configuration({})
            self.assertTrue(created)
            self.assertEqual(config['endpoint'],'https://'+key)
            command.assert_called_once_with('--bg',f'--https={ts.PORT}','--yes',ts.TARGET,interactive=False)
            command.reset_mock()
            with patch.object(ts,'_serve_status',return_value=owned):
                with self.assertRaisesRegex(ValueError,'already uses port'):
                    ts.configuration({})
                ts.remove(config)
            command.assert_called_once_with(f'--https={ts.PORT}','off',interactive=False)
            command.reset_mock()
            with patch.object(ts,'_serve_status',return_value={**owned,'AllowFunnel':{key:True}}):
                ts.remove(config)
            command.assert_not_called()

    def test_unrecognized_backend_keeps_saved_connections(self):
        access, manager = self.access, self.manager
        self.backend_metadata.write_text(json.dumps({'app_id':'org.example.OtherManager','format':2,'channel':'stable','version':'1.0.0'}), encoding='utf-8')
        original = access.SETTINGS.read_bytes()
        with patch.object(access,'addon_installed',return_value=True):
            with self.assertRaisesRegex(ValueError,'Update the installed Manager'):
                manager.manager_remote.apply_remote_config({**self.config,'enabled':False})
            self.assertFalse(manager.manager_remote.connection_statuses()['compatible'])
        self.assertEqual(access.SETTINGS.read_bytes(),original)

    def test_failed_serve_setup_preserves_saved_connections(self):
        access, manager = self.access, self.manager
        ts = importlib.import_module('remote_tailscale')
        domain = 'pc.fixture.ts.net'
        endpoint = f'https://{domain}:8766'
        previous = {'mode':'tailscale','enabled':False,'endpoint':endpoint,'app':endpoint+'/',
                    'origin':endpoint,'bind':'100.100.10.2'}
        candidate = {**previous,'enabled':True}
        local = {**self.config,'mode':'https'}
        access.save_connections({'https':local,'tailscale':previous})
        self.status.return_value = 'active'
        with patch.object(access,'addon_installed',return_value=True), \
                patch.object(ts,'configuration',return_value=(candidate,True)), \
                patch.object(ts,'remove') as remove, \
                patch.object(manager.manager_remote,'verify_remote_https',side_effect=ValueError('Fixture TLS failure')):
            with self.assertRaisesRegex(ValueError,'Fixture TLS failure'):
                manager.manager_remote.apply_tailscale_connection()
        remove.assert_called_once_with(candidate,interactive=False)
        self.assertEqual(access.connection('tailscale'),previous)
        self.assertEqual(access.connection('https'),local)

    def test_reconfigure_signs_out_and_preserves_local_connections(self):
        manager, access = self.manager, self.access
        ts = importlib.import_module('remote_tailscale')
        old = {'mode':'tailscale','enabled':True,'tailscaleOwned':True,
               'endpoint':'https://pc.fixture.ts.net:8443','bind':'100.100.10.2'}
        local = {**self.config,'mode':'https'}
        candidate = {**old,'endpoint':'https://new.changed.ts.net:8443','bind':'100.100.10.9'}
        candidate['origin'] = candidate['endpoint']
        candidate['app'] = candidate['endpoint']+'/'
        access.save_connections({'https':local,'tailscale':old})
        self.status.return_value = 'active'
        with patch.object(access,'addon_installed',return_value=True), \
                patch.object(ts.shutil,'which',return_value='/usr/bin/tailscale'), \
                patch.object(ts,'status',return_value={'state':'Running','nodeDomain':'pc.fixture.ts.net'}), \
                patch.object(ts,'remove',return_value=True) as remove, \
                patch.object(ts,'configuration',return_value=(candidate,True)) as setup, \
                patch.object(ts,'enable_service') as login, patch.object(ts,'enable_https'), \
                patch.object(ts,'open',create=True) as tty, \
                patch.object(ts.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(manager.manager_remote,'verify_remote_https'):
            manager.manager_remote.configure_tailscale(reconfigure=True)
        remove.assert_called_once_with(old,interactive=True)
        setup.assert_called_once_with({**old,'enabled':False},interactive=True)
        login.assert_called_once_with(sign_in=True)
        self.assertEqual(run.call_args.args[0],['sudo','tailscale','logout'])
        tty.assert_called_once_with('/dev/tty','w')
        self.assertEqual(access.connections(),{'https':local,'tailscale':candidate})

    def test_tailscale_logout_failure_keeps_local_routes_and_skips_sign_in(self):
        manager, access = self.manager,self.access
        ts = importlib.import_module('remote_tailscale')
        old = {'mode':'tailscale','enabled':True,'tailscaleOwned':True,
               'endpoint':'https://pc.fixture.ts.net:8443','bind':'100.100.10.2'}
        local = {**self.config,'mode':'https'}
        access.save_connections({'https':local,'tailscale':old})
        self.status.return_value = 'active'
        with patch.object(access,'addon_installed',return_value=True), \
                patch.object(ts.shutil,'which',return_value='/usr/bin/tailscale'), \
                patch.object(ts,'status',return_value={'state':'Running','nodeDomain':'pc.fixture.ts.net'}), \
                patch.object(ts,'remove') as remove, patch.object(ts,'enable_service') as login, \
                patch.object(ts,'open',create=True), \
                patch.object(ts.subprocess,'run',return_value=SimpleNamespace(returncode=1)):
            with self.assertRaisesRegex(ValueError,'Could not sign out'):
                manager.manager_remote.configure_tailscale(reconfigure=True)
        remove.assert_called_once_with(old,interactive=True)
        login.assert_not_called()
        self.assertEqual(access.connections(),{'https':local,'tailscale':{**old,'enabled':False}})

    def test_tailscale_prelogin_null_fields_and_missing_prerequisites(self):
        ts = importlib.import_module('remote_tailscale')
        info = {'BackendState':'NeedsLogin','TailscaleIPs':None,'CertDomains':None,'CurrentTailnet':None,
                'Self':{'DNSName':'','TailscaleIPs':None}}
        with patch.object(ts.shutil,'which',return_value='/usr/bin/tailscale'), \
                patch.object(ts,'_json',return_value=info), patch.object(ts,'_serve_status',return_value={}) as serve:
            status = ts.status()
            self.assertEqual(status['state'],'NeedsLogin')
            self.assertTrue(status['daemon'])
            self.assertFalse(status['ready'])
            serve.assert_not_called()
            with self.assertRaisesRegex(ValueError,'Sign in'):
                ts.configuration({})
            info.update(BackendState='NeedsMachineAuth')
            with self.assertRaisesRegex(ValueError,'Approve this PC'):
                ts.configuration({})
            info.update(BackendState='Running', TailscaleIPs=[None, '100.100.1.1'],
                        Self={'DNSName':'test.fixture.ts.net.','TailscaleIPs':None})
            with self.assertRaisesRegex(ValueError,'MagicDNS'):
                ts.configuration({})
            info.update(CurrentTailnet={'MagicDNSEnabled':True})
            with self.assertRaisesRegex(ValueError,'HTTPS Certificates'):
                ts.configuration({})
            info.update(CertDomains=[None,'TEST.fixture.ts.net.'])
            status = ts.status()
            self.assertTrue(status['ready'])
            self.assertFalse(status['serving'])
            self.assertEqual(status['address'],'100.100.1.1')

    def test_tailscale_ambiguous_serve_state_does_not_change_existing_routes(self):
        ts = importlib.import_module('remote_tailscale')
        info = {'ready':True,'domain':'pc.fixture.ts.net','address':'100.100.1.1'}
        with patch.object(ts,'status',return_value=info), patch.object(ts,'local_tailscale_address',return_value=info['address']), \
                patch.object(ts,'_serve') as command:
            for value in (False, [], {'TCP':[]}, {'Web':{'pc.fixture.ts.net:8443':None}},
                          {'Foreground':{'session':{'AllowFunnel':[]}}}):
                with self.subTest(value=value), patch.object(ts,'_json',return_value=value):
                    with self.assertRaisesRegex(ValueError,'Could not inspect'):
                        ts.configuration({})
            with patch.object(ts,'_json',return_value={'TCP':None,'Web':None,'Foreground':None,'AllowFunnel':None}):
                self.assertFalse(ts._occupied(ts._serve_status()))
            command.assert_not_called()

    def test_tailscale_https_approval_opens_only_the_official_url_and_stops_serve(self):
        ts = importlib.import_module('remote_tailscale')
        approved = 'https://login.tailscale.com/fixture-approval'
        start_process = subprocess.Popen
        children = []

        def launch(args, **options):
            self.assertEqual(args[:2],['tailscale','serve'])
            self.assertRegex(args[2],r'^--https=\d+$')
            self.assertEqual(args[3],'text:Bazzite Companion Remote is preparing HTTPS.')
            code = ('import time; print("https://login.tailscale.com.invalid/redirect",flush=True); '
                    f'print({approved!r},flush=True); time.sleep(60)')
            child = start_process([sys.executable,'-c',code],**options)
            children.append(child)
            return child

        with patch.object(ts,'_open_consent') as consent, \
                patch.object(ts,'_serve_status',return_value={}), \
                patch.object(ts,'status',side_effect=lambda: {'running':True,'ready':consent.called}), \
                patch.object(ts.subprocess,'Popen',side_effect=launch):
            ts._request_https_consent()
        consent.assert_called_once_with(approved)
        self.assertEqual(len(children),1)
        self.assertIsNotNone(children[0].poll())

    def test_tailscale_https_requests_only_missing_prerequisites(self):
        ts = importlib.import_module('remote_tailscale')
        incomplete = {'running':True,'magicDNS':False,'certificates':False,'ready':False}
        enabled = {**incomplete,'magicDNS':True}
        with patch.object(ts,'status',return_value=incomplete), patch.object(ts,'_open_consent') as consent, \
                patch.object(ts,'_wait_for_settings',return_value=enabled), patch.object(ts,'_request_https_consent') as request:
            ts.enable_https()
        consent.assert_called_once_with(ts.CONSOLE)
        request.assert_called_once()
        with patch.object(ts,'status',return_value={**enabled,'ready':True,'certificates':True}), \
                patch.object(ts,'_request_https_consent') as request:
            ts.enable_https()
        request.assert_not_called()

    def test_tailscale_initial_setup_enables_then_logs_in_only_when_needed(self):
        ts = importlib.import_module('remote_tailscale')
        inactive = {'state':'Inactive','running':False}
        login = {'state':'NeedsLogin','running':False}
        running = {'state':'Running','running':True}
        with patch.object(ts.shutil,'which',return_value='/usr/bin/tailscale'), \
                patch.object(ts,'status',side_effect=[inactive,login,running, running]), \
                patch.object(ts,'_run') as inspect, patch.object(ts.subprocess,'run') as run, \
                patch('builtins.open') as terminal:
            inspect.return_value.returncode = 0
            inspect.return_value.stdout = '    tailscale ACTION=""'
            run.return_value.returncode = 0
            ts.enable_service()
            ts.enable_service()
            self.assertEqual([call.args[0] for call in run.call_args_list],
                             [['ujust','tailscale','enable'],['sudo','tailscale','login','--timeout=2m']])
            terminal.assert_called_once_with('/dev/tty','w')

    def test_saved_tailnet_reuses_its_serve_origin(self):
        ts = importlib.import_module('remote_tailscale')
        info = {'ready':True,'domain':'pc.fixture.ts.net','address':'100.100.1.1'}
        port = 8766
        key = f"{info['domain']}:{port}"
        owned = {'TCP':{str(port):{'HTTPS':True}},'Web':{key:{'Handlers':{'/':{'Proxy':ts.TARGET}}}}}
        previous = {'mode':'tailscale','name':'Saved PC','endpoint':'https://'+key}
        with patch.object(ts,'status',return_value=info), \
                patch.object(ts,'local_tailscale_address',return_value=info['address']), \
                patch.object(ts,'_serve_status',side_effect=[{},owned]), patch.object(ts,'_serve') as serve:
            config,created = ts.configuration(previous,interactive=True)
        self.assertTrue(created)
        self.assertEqual(self.access.listener(config),('127.0.0.1',self.access.TAIL_PROXY_PORT))
        self.assertEqual(config['endpoint'],previous['endpoint'])
        self.assertEqual(config['name'],'Saved PC')
        self.assertNotIn('certificate',config)
        serve.assert_called_once_with('--bg',f'--https={port}','--yes',ts.TARGET,interactive=True)

    def test_dns_rebinding_diagnosis_and_public_resolver_fallback(self):
        acme = self.acme
        dns = acme.remote_dns
        name,address = 'example.duckdns.org','192.168.10.2'
        replies = [b'{"Status":0,"Answer":42}',b'{"Status":0,"Answer":[{"type":1,"data":"192.168.10.2"}]}']
        with patch.object(dns,'_request',side_effect=replies) as request:
            self.assertEqual(dns.public_ipv4_records(name),{address})
            self.assertEqual(request.call_count,2)
            self.assertNotIn('authorization',request.call_args.kwargs)
        with patch.object(acme.time,'monotonic',side_effect=[0,36]), \
                patch.object(acme.socket,'socket'), \
                patch.object(acme,'local_address',side_effect=acme.SetupError('Local resolution failed.')), \
                patch.object(dns,'publish') as publish, \
                patch.object(dns,'public_ipv4_records',return_value={address}), \
                self.assertRaisesRegex(acme.SetupError,'rebinding protection'):
            acme._publish_address('duckdns',name,address,'test-token')
            acme._check_published_address(name,address)
        publish.assert_called_once_with('duckdns',name,address,'test-token')

    def test_tailscale_probe_checks_the_page_after_the_tls_handshake(self):
        config = {'mode':'tailscale','endpoint':'https://pc.fixture.ts.net:8443','bind':'100.100.1.1'}
        unavailable = b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n'
        page = b'HTTP/1.1 204 No Content\r\nX-BCM-Connection: tailscale\r\nContent-Length: 0\r\n\r\n'
        with patch('socket.create_connection') as connect, patch('ssl.create_default_context') as tls, patch('time.sleep'):
            secure = tls.return_value.wrap_socket.return_value.__enter__.return_value
            secure.makefile.side_effect = [BytesIO(unavailable),BytesIO(page)]
            self.manager.manager_remote.verify_remote_https(config)
            self.assertEqual(connect.call_count,2)
            self.assertIn(b'Host: pc.fixture.ts.net:8443',secure.sendall.call_args.args[0])

    def test_dns_update_publishes_only_explicit_private_ipv4(self):
        from urllib.parse import parse_qs, urlsplit
        dns = self.acme.remote_dns
        with patch.object(dns,'_request',return_value=b'OK') as request:
            dns.publish('duckdns','pc.duckdns.org','192.168.10.2','fixture-dns-token')
            self.assertEqual(parse_qs(urlsplit(request.call_args.args[0]).query),
                             {'domains':['pc'],'token':['fixture-dns-token'],'ip':['192.168.10.2']})
            request.reset_mock()
            with self.assertRaises(ValueError):
                dns.publish('duckdns','pc.duckdns.org','8.8.8.8','fixture-dns-token')
            request.assert_not_called()
        with patch.object(dns,'_json',side_effect=[
                {'success':True,'result':[]}, {'success':True,'result':[{'id':'zone'}]},
                {'success':True,'result':[{'id':'record','type':'A','content':'192.168.10.1'}]},
                {'success':True,'result':{'id':'record','content':'192.168.10.2','proxied':False}}]) as api:
            dns.publish('cloudflare','pc.example.net','192.168.10.2','fixture-dns-token')
            self.assertEqual(api.call_args.kwargs['method'],'PATCH')
            self.assertEqual(api.call_args.kwargs['data']['content'],'192.168.10.2')
            self.assertFalse(api.call_args.kwargs['data']['proxied'])

    def test_hetzner_dns_publish_restore_and_errors(self):
        dns = self.acme.remote_dns
        token = 'fixture-hetzner-token-never-log'
        host = 'pc.example.net'
        zones = {'example.net': {'id':7, 'name':'example.net'}}
        rrsets = {}
        state = {'fail':None, 'leak':False}
        def respond(request):
            if state['fail']:
                url = request['url'] + (('?token='+token) if state['leak'] else '')
                raise HTTPError(url, state['fail'], 'fixture', None, None)
            path = request['path']
            if not path.startswith('/v1/zones/'):
                raise AssertionError(request)
            parts = path[len('/v1/zones/'):].split('/')
            zone = unquote(parts[0])
            if zone not in zones:
                return 404, b''
            if len(parts) == 1 and request['method'] == 'GET':
                return 200, json.dumps({'zone':zones[zone]}).encode()
            if len(parts) == 2 and parts[1] == 'rrsets' and request['method'] == 'POST':
                data = request['data']
                item = {'id':'pc/A', 'name':data['name'], 'type':data['type'],
                        'ttl':data.get('ttl'), 'records':data['records']}
                rrsets[(zone,data['name'],data['type'])] = item
                return 201, json.dumps({'rrset':item,'action':{'id':1,'status':'running'}}).encode()
            if len(parts) == 4 and parts[1] == 'rrsets':
                name, kind = unquote(parts[2]), parts[3]
                key = (zone,name,kind)
                if request['method'] == 'GET':
                    item = rrsets.get(key)
                    if item is None:
                        return 404, b''
                    return 200, json.dumps({'rrset':item}).encode()
                if request['method'] == 'DELETE' and kind == 'A':
                    rrsets.pop(key,None)
                    return 201, json.dumps({'action':{'id':3,'status':'running'}}).encode()
            if (len(parts) == 6 and parts[1] == 'rrsets' and parts[5] == 'set_records'
                    and request['method'] == 'POST'):
                name, kind = unquote(parts[2]), parts[3]
                rrsets[(zone,name,kind)]['records'] = request['data']['records']
                return 201, json.dumps({'action':{'id':2,'status':'running'}}).encode()
            raise AssertionError(request)
        opener = FakeDNSOpener(respond)
        with patch.object(dns, 'build_opener', return_value=opener):
            ownership = dns.publish('hetzner', host, '192.168.10.2', token)
            self.assertEqual(ownership, {'previous':None, 'applied':{'address':'192.168.10.2'}})
            key = ('example.net','pc','A')
            self.assertEqual(rrsets[key]['records'], [{'value':'192.168.10.2'}])
            created = [row for row in opener.requests
                       if row['method'] == 'POST' and row['path'].endswith('/rrsets')][-1]
            self.assertEqual(created['headers']['authorization'], 'Bearer '+token)
            self.assertEqual(created['data'], {'name':'pc', 'type':'A', 'ttl':120,
                                               'records':[{'value':'192.168.10.2'}]})
            self.assertNotIn(token, created['url'])
            rrsets[key] = {'id':'pc/A', 'name':'pc', 'type':'A', 'ttl':600,
                           'records':[{'value':'192.168.10.1'}]}
            ownership = dns.publish('hetzner', host, '192.168.10.2', token)
            self.assertEqual(ownership, {'previous':{'address':'192.168.10.1'},
                                         'applied':{'address':'192.168.10.2'}})
            self.assertEqual(rrsets[key]['records'], [{'value':'192.168.10.2'}])
            changed = [row for row in opener.requests
                       if row['path'].endswith('/actions/set_records')][-1]
            self.assertEqual(changed['data'], {'records':[{'value':'192.168.10.2'}]})
            rrsets[key]['records'] = [{'value':'192.168.10.9'}]
            before = len(opener.requests)
            self.assertIsNone(dns.restore('hetzner', host, token, ownership))
            self.assertEqual(rrsets[key]['records'], [{'value':'192.168.10.9'}])
            self.assertFalse(any(row['method'] != 'GET' for row in opener.requests[before:]))
            rrsets[key]['records'] = [{'value':'192.168.10.2'}]
            dns.restore('hetzner', host, token, ownership)
            self.assertEqual(rrsets[key]['records'], [{'value':'192.168.10.1'}])
            rrsets.clear()
            created_record = dns.publish('hetzner', host, '192.168.10.2', token)
            self.assertIn(key, rrsets)
            dns.restore('hetzner', host, token, created_record)
            self.assertNotIn(key, rrsets)
            self.assertEqual(opener.requests[-1]['method'], 'DELETE')
            rrsets.clear()
            rrsets[('example.net','pc','CNAME')] = {
                'id':'pc/CNAME', 'name':'pc', 'type':'CNAME',
                'records':[{'value':'target.example.net'}]}
            with self.assertRaisesRegex(ValueError, 'CNAME'):
                dns.publish('hetzner', host, '192.168.10.2', token)
            rrsets.clear()
            rrsets[key] = {'id':'pc/A', 'name':'pc', 'type':'A', 'ttl':120,
                           'records':[{'value':'192.168.10.1'},{'value':'192.168.10.2'}]}
            with self.assertRaisesRegex(ValueError, 'multiple IPv4'):
                dns.publish('hetzner', host, '192.168.10.3', token)
            rrsets.clear()
            state['fail'] = 429
            with self.assertRaisesRegex(ValueError, 'limiting requests') as error:
                dns.publish('hetzner', host, '192.168.10.2', token)
            self.assertNotIn(token, str(error.exception))
            state.update(fail=403, leak=True)
            with self.assertRaisesRegex(ValueError, 'HTTP 403') as error:
                dns.publish('hetzner', host, '192.168.10.2', token)
            self.assertNotIn(token, str(error.exception))
            self.assertNotIn(token, repr(opener.requests[-1]['url']))

    def test_gandiv5_dns_publish_restore_and_errors(self):
        dns = self.acme.remote_dns
        token = 'fixture-gandi-token-never-log'
        host = 'pc.example.net'
        zones = {'example.net': {'fqdn':'example.net',
                                 'domain_href':'https://api.gandi.net/v5/livedns/domains/example.net'}}
        rrsets = {}
        state = {'fail':None, 'leak':False}
        def respond(request):
            if state['fail']:
                url = request['url'] + (('?token='+token) if state['leak'] else '')
                raise HTTPError(url, state['fail'], 'fixture', None, None)
            path = request['path']
            prefix = '/v5/livedns/'
            if not path.startswith(prefix):
                raise AssertionError(request)
            parts = path[len(prefix):].split('/')
            if len(parts) == 2 and parts[0] == 'domains' and request['method'] == 'GET':
                zone = unquote(parts[1])
                if zone not in zones:
                    return 404, b''
                return 200, json.dumps(zones[zone]).encode()
            if len(parts) == 5 and parts[0] == 'domains' and parts[2] == 'records':
                zone, name, kind = unquote(parts[1]), unquote(parts[3]), parts[4]
                if zone not in zones:
                    return 404, b''
                key = (zone,name,kind)
                if request['method'] == 'GET':
                    item = rrsets.get(key)
                    if item is None:
                        return 404, b''
                    return 200, json.dumps(item).encode()
                if request['method'] == 'PUT':
                    data = request['data']
                    rrsets[key] = {'rrset_name':name, 'rrset_type':kind,
                                   'rrset_ttl':data['rrset_ttl'],
                                   'rrset_values':data['rrset_values']}
                    return 200, json.dumps({'message':'ok'}).encode()
                if request['method'] == 'DELETE':
                    rrsets.pop(key,None)
                    return 204, b''
            raise AssertionError(request)
        opener = FakeDNSOpener(respond)
        with patch.object(dns, 'build_opener', return_value=opener):
            ownership = dns.publish('gandiv5', host, '192.168.10.2', token)
            self.assertEqual(ownership, {'previous':None,
                                         'applied':{'address':'192.168.10.2', 'ttl':300}})
            key = ('example.net','pc','A')
            self.assertEqual(rrsets[key]['rrset_values'], ['192.168.10.2'])
            created = [row for row in opener.requests if row['method'] == 'PUT'][-1]
            self.assertEqual(created['headers']['authorization'], 'Bearer '+token)
            self.assertEqual(created['data'], {'rrset_ttl':300, 'rrset_values':['192.168.10.2']})
            self.assertNotIn(token, created['url'])
            rrsets[key] = {'rrset_name':'pc', 'rrset_type':'A', 'rrset_ttl':600,
                           'rrset_values':['192.168.10.1']}
            ownership = dns.publish('gandiv5', host, '192.168.10.2', token)
            self.assertEqual(ownership, {'previous':{'address':'192.168.10.1', 'ttl':600},
                                         'applied':{'address':'192.168.10.2', 'ttl':600}})
            self.assertEqual(rrsets[key]['rrset_values'], ['192.168.10.2'])
            updated = [row for row in opener.requests if row['method'] == 'PUT'][-1]
            self.assertEqual(updated['data'], {'rrset_ttl':600, 'rrset_values':['192.168.10.2']})
            rrsets[key]['rrset_values'] = ['192.168.10.9']
            before = len(opener.requests)
            self.assertIsNone(dns.restore('gandiv5', host, token, ownership))
            self.assertEqual(rrsets[key]['rrset_values'], ['192.168.10.9'])
            self.assertFalse(any(row['method'] != 'GET' for row in opener.requests[before:]))
            rrsets[key]['rrset_values'] = ['192.168.10.2']
            dns.restore('gandiv5', host, token, ownership)
            self.assertEqual(rrsets[key]['rrset_values'], ['192.168.10.1'])
            self.assertEqual(rrsets[key]['rrset_ttl'], 600)
            rrsets.clear()
            created_record = dns.publish('gandiv5', host, '192.168.10.2', token)
            self.assertIn(key, rrsets)
            dns.restore('gandiv5', host, token, created_record)
            self.assertNotIn(key, rrsets)
            self.assertEqual(opener.requests[-1]['method'], 'DELETE')
            rrsets.clear()
            rrsets[('example.net','pc','CNAME')] = {
                'rrset_name':'pc', 'rrset_type':'CNAME', 'rrset_ttl':300,
                'rrset_values':['target.example.net']}
            with self.assertRaisesRegex(ValueError, 'CNAME'):
                dns.publish('gandiv5', host, '192.168.10.2', token)
            rrsets.clear()
            rrsets[key] = {'rrset_name':'pc', 'rrset_type':'A', 'rrset_ttl':300,
                           'rrset_values':['192.168.10.1','192.168.10.2']}
            with self.assertRaisesRegex(ValueError, 'multiple IPv4'):
                dns.publish('gandiv5', host, '192.168.10.3', token)
            rrsets.clear()
            state['fail'] = 429
            with self.assertRaisesRegex(ValueError, 'limiting requests') as error:
                dns.publish('gandiv5', host, '192.168.10.2', token)
            self.assertNotIn(token, str(error.exception))
            state.update(fail=403, leak=True)
            with self.assertRaisesRegex(ValueError, 'HTTP 403') as error:
                dns.publish('gandiv5', host, '192.168.10.2', token)
            self.assertNotIn(token, str(error.exception))
            self.assertNotIn(token, repr(opener.requests[-1]['url']))

    def test_new_provider_registry_and_lego_environment(self):
        acme = self.acme
        info = acme.status()
        self.assertEqual(info['providers']['hetzner'], 'Hetzner')
        self.assertEqual(info['providers']['gandiv5'], 'Gandi LiveDNS')
        for provider in ('hetzner','gandiv5'):
            self.assertEqual(info['domains'][provider], {'suffixes':(), 'custom':True})
        token_file = Path.home()/'provider-token'
        token_file.write_text('fixture-token', encoding='utf-8')
        token_file.chmod(0o600)
        for provider, var, prefix in (
            ('hetzner','HETZNER_API_TOKEN','HETZNER'),
            ('gandiv5','GANDIV5_PERSONAL_ACCESS_TOKEN','GANDIV5'),
        ):
            with patch.dict(os.environ, {var:'user-value', prefix+'_HTTP_TIMEOUT':'999',
                                         prefix+'_OTHER':'x', 'LEGO_PATH':'strip', 'OTHER_SETTING':'keep'}):
                env = acme._environment(provider, token_file)
            self.assertEqual(env[var+'_FILE'], str(token_file))
            self.assertEqual(env[prefix+'_HTTP_TIMEOUT'], str(acme.HTTP_TIMEOUT))
            self.assertEqual(env[prefix+'_PROPAGATION_TIMEOUT'], str(acme.PROPAGATION_TIMEOUT))
            self.assertEqual(env['OTHER_SETTING'], 'keep')
            self.assertNotIn(var, env)
            self.assertNotIn(prefix+'_OTHER', env)
            self.assertNotIn('LEGO_PATH', env)
            self.assertNotIn('fixture-token', env.values())

    def test_install_all_selects_only_missing_compatible_modules(self):
        manager = self.manager
        streaming = importlib.import_module('remote_streaming')
        decky = importlib.import_module('decky_installer')
        with (patch.object(manager.manager_components,'installed_components',return_value={
                part:part in ('ssh','displays','bcm-remote','remote-streaming') for part in manager.manager_install.COMPONENTS}),
              patch.object(manager.core,'installed_universal',return_value=True),
              patch.object(manager.manager_components,'component_health',return_value={}),
              patch.object(streaming,'preflight',return_value=(None,'',[])),
              patch.object(decky,'installed_loader',return_value=False),
              patch.object(manager.manager_install,'install_start',return_value={'jobToken':'test'}) as install):
            self.assertEqual(manager.manager_install.install_all(True),{'jobToken':'test'})
        parts,choice,confirmed = install.call_args.args
        self.assertEqual(parts,['system-features','bcm-remote','input-keyboard'])
        self.assertEqual((choice,confirmed),('none',True))

    def test_fresh_clipboard_selection_events_and_stale_rejection(self):
        import runpy
        toolkit = self.manager.core.TOOLKIT/'bin'
        operation = runpy.run_path(str(toolkit/'clipboard_bridge.py'))['copy_selection_text']
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            data = root/'text'
            generation = root/'generation'
            helper = root/'wl-paste'
            data.write_bytes(b'OLD CONTENT')
            generation.write_text('0')
            helper.write_text(
                '#!/usr/bin/python3\nimport os,subprocess,sys,time\n'
                'from pathlib import Path\n'
                'root=Path(os.environ["FIXTURE_ROOT"])\n'
                'if "--list-types" in sys.argv:\n'
                '    print((root/"types").read_text() if (root/"types").exists() else "text/plain");sys.exit()\n'
                'if "--watch" not in sys.argv:\n'
                '    sys.stdout.buffer.write((root/"text").read_bytes());sys.exit()\n'
                'previous=None\n'
                'while True:\n'
                '    current=(root/"generation").read_text()\n'
                '    if current!=previous:\n'
                '        if previous is not None: print("nil",flush=True)\n'
                '        subprocess.run(sys.argv[sys.argv.index("--watch")+1:],input=b"",check=True)\n'
                '        previous=current\n'
                '    time.sleep(.02)\n')
            helper.chmod(0o700)
            new = 'NEW CONTENT\nÉté 😀'.encode()
            def copy(*args):
                data.write_bytes(new)
                generation.write_text(str(int(generation.read_text())+1))
            globals_ = operation.__globals__
            globals_.update(mode=lambda:'plasma',session_environment=lambda:{**os.environ,'FIXTURE_ROOT':work},
                            plasma_wayland=lambda env:'fixture',ydo=copy)
            with patch.object(globals_['shutil'],'which',return_value=str(helper)):
                self.assertEqual(operation(),new)
                self.assertEqual(operation(),new)
                (root/'types').write_text('text/plain\nx-kde-passwordManagerHint')
                with self.assertRaisesRegex(RuntimeError,'Sensitive'):
                    operation()
                (root/'types').write_text('text/plain\napplication/x-kde-onlyReplaceEmpty')
                with self.assertRaisesRegex(RuntimeError,'No fresh clipboard'):
                    operation()
                (root/'types').unlink()
                globals_['ydo'] = lambda *args: None
                with self.assertRaisesRegex(RuntimeError,'No fresh clipboard'):
                    operation()

    def test_x11_clipboard_repeat_requires_owner_event(self):
        import runpy
        toolkit = self.manager.core.TOOLKIT/'bin'
        operation = runpy.run_path(str(toolkit/'clipboard_bridge.py'))['copy_selection_text']
        formats = b'TIMESTAMP\nUTF8_STRING'
        def run(args,env,timeout):
            self.assertEqual(env['DISPLAY'],':9')
            return subprocess.CompletedProcess(args,0,{'TARGETS':formats,'UTF8_STRING':b'same'}[args[-1]])
        operation.__globals__.update(mode=lambda:'game',session_environment=dict,ydo=lambda *args:None,
            get_pc_clipboard=lambda:(b'same','X11 :9'),run=run,x_copy_event=lambda display:display==':9')
        self.assertEqual(operation(),b'same')
        formats = b'x-kde-passwordManagerHint'
        with self.assertRaisesRegex(RuntimeError,'Sensitive'):
            operation()
        formats = b'UTF8_STRING'
        operation.__globals__['x_copy_event'] = lambda display:False
        with self.assertRaisesRegex(RuntimeError,'Could not verify'):
            operation()

    def test_clipboard_reads_and_sends_through_active_session(self):
        manager = self.manager
        bin_dir = manager.core.HOME/'.local/share/bazzite-companion-manager/bin'
        bin_dir.mkdir(parents=True)
        toolkit = manager.core.TOOLKIT/'bin'
        command = bin_dir/'clipboard-ssh'
        command.write_bytes((toolkit/'clipboard-ssh').read_bytes())
        command.chmod(0o700)
        clipboard = manager.core.HOME/'selection'
        injected = manager.core.HOME/'injected'
        keys = manager.core.HOME/'keypresses'
        env = dict(os.environ, HOME=str(manager.core.HOME), PATH=f"{bin_dir}:{os.environ['PATH']}",
                   BCM_FIXTURE_MODE='plasma', BCM_FIXTURE_SELECTION=str(clipboard), BCM_FIXTURE_INPUT=str(injected),
                   BCM_FIXTURE_KEYS=str(keys))
        bridge = bin_dir/'clipboard_bridge.py'
        bridge.write_text(
            "import os, runpy, sys\n"
            f"sys.path.insert(0,{str(toolkit)!r})\n"
            "import gamescope_keyboard\n"
            "gamescope_keyboard.insert_edits = lambda *args, **kwargs: False  # No compositor text protocol\n"
            f"main = runpy.run_path({str(toolkit/'clipboard_bridge.py')!r})['main']\n"
            "main.__globals__.update(mode=lambda: os.environ['BCM_FIXTURE_MODE'], "
            "session_environment=lambda: dict(os.environ), plasma_wayland=lambda env=None: 'fixture', "
            "game_chords=lambda: {'?': (42,12), '-': (53,)})\n"
            "main()\n")
        for binary, code in {
            'busctl':'printf "b true\\n"',
            'wl-copy':'''
                if test "$1" = --foreground; then
                    test "$*" = "--foreground --sensitive --type text/plain"
                    cat > "$BCM_FIXTURE_SELECTION.pending"
                    mv "$BCM_FIXTURE_SELECTION.pending" "$BCM_FIXTURE_SELECTION.live"
                    test "$WAYLAND_DEBUG" = client
                    while test -f "$BCM_FIXTURE_SELECTION.live"; do sleep 0.005; done
                    echo 'zwlr_data_control_source_v1#7.send("text/plain", fd 5)' >&2
                    echo 'zwlr_data_control_source_v1#7.send("text/plain", fd 6)' >&2
                    exec sleep 1
                else
                    cat > "$BCM_FIXTURE_SELECTION"
                fi
            ''',
            'wl-paste':'''
                if test "$1" = --list-types; then
                    if test -f "$BCM_FIXTURE_SELECTION.live"; then echo x-kde-passwordManagerHint; fi
                else
                    cat "$BCM_FIXTURE_SELECTION"
                fi
            ''',
            'xclip':'test "$*" = "-selection clipboard -out -target UTF8_STRING" && printf "X11 text"',
            'ydotool':'''
                test "${BCM_FIXTURE_FAIL:-0}" != 1 || exit 1
                test "$1" = key
                printf '%s\n' "$*" >> "$BCM_FIXTURE_KEYS"
                if test "$*" = "key 29:1 47:1 47:0 29:0"; then
                    if test -f "$BCM_FIXTURE_SELECTION.live"; then
                        mv "$BCM_FIXTURE_SELECTION.live" "$BCM_FIXTURE_INPUT"
                    else
                        cat "$BCM_FIXTURE_SELECTION" > "$BCM_FIXTURE_INPUT"
                    fi
                fi
            ''',
            'sg':'exit 1',
        }.items():
            path = bin_dir/binary
            path.write_text('#!/bin/sh\nset -eu\n' + code)
            path.chmod(0o700)
        real_run = subprocess.run
        forwarded = []

        def relay(argv, **kwargs):
            if argv[0] != 'systemd-run':
                return real_run(argv, **kwargs)
            self.assertEqual(argv[1:6], ['--user','--pipe','--wait','--collect','--quiet'])
            self.assertEqual(argv[argv.index('--') + 1], str(command))
            forwarded.append(kwargs['input'])
            return real_run(argv[argv.index('--') + 1:], env=env, **kwargs)

        with patch.object(manager.core, 'BIN', bin_dir), patch.object(subprocess, 'run', side_effect=relay):
            port = self.start_https()
            auth, _ = self.pair(port,clipboard=True)
            clipboard.write_text('Read from PC ✓\nmore')
            code, reply, headers = self.send(port,'clipboard',{'operation':'read'},auth=auth)
            self.assertEqual((code,reply['text'],headers['Cache-Control']), (200,'Read from PC ✓\nmore','no-store'))
            # A fresh selection operation uses its own fixed command and the
            # same authenticated Clipboard scope as the ordinary read route.
            with patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'NEW CONTENT',b'')) as fresh:
                code,reply,headers = self.send(port,'clipboard',{'operation':'copy-selection-read'},auth=auth)
                self.assertEqual((code,reply['text'],headers['Cache-Control']),(200,'NEW CONTENT','no-store'))
                self.assertEqual(fresh.call_args.args[0][-1],'--copy-read')
            literal = '<html>Été + 42</html>\n\n--copy'
            code,reply,_ = self.send(port,'clipboard',{'operation':'insert-plain','text':literal},auth=auth)
            self.assertEqual(code,200)
            self.assertEqual(injected.read_bytes(),literal.encode())

            value = 'Über \n--copy $HOME & "quoted" 😀'
            real_run([str(command)], input=value.encode(), env=env, check=True, capture_output=True)
            self.assertEqual(injected.read_bytes(), value.encode())
            injected.unlink()
            status, result, _ = self.send(port,'clipboard',{'operation':'insert','text':value},auth=auth)
            self.assertEqual((status,result['message']), (200,'Text sent to the focused field.'))
            self.assertEqual(forwarded[-1],value.encode())
            self.assertEqual(injected.read_bytes(),value.encode())
            literal = '<html>Été + 42</html>\n\n--copy'
            self.backend.clipboard({'operation':'insert','text':literal},plain=True)
            self.assertEqual(injected.read_bytes(),literal.encode())
            keys.write_text('')
            env['BCM_FIXTURE_MODE'] = 'game'
            code, reply, _ = self.send(port,'clipboard',{'operation':'read'},auth=auth)
            self.assertEqual((code,reply['text']), (200,'X11 text'))
            status, result, _ = self.send(port,'clipboard',{'operation':'insert','text':'?-'},auth=auth)
            self.assertEqual((status,result['message']),(200,'Text sent to the focused field.'))
            self.assertEqual(forwarded[-1],b'?-')
            self.assertEqual(keys.read_text(),'key --key-delay 0 42:1 12:1 12:0 42:0 53:1 53:0\n')
            self.assertEqual(self.send(port,'clipboard',{'operation':'insert','text':'😀'},auth=auth)[0],422)
            self.assertEqual(self.send(port,'clipboard',{'operation':'insert','text':''},auth=auth)[0],422)
            env['BCM_FIXTURE_MODE']='plasma'
            keys.write_text('')
            literal = 'Été 42\n😀'
            clipboard.write_text('Original selection')
            edits = [{'erase':2,'text':literal},{'key':'Enter'},{'key':'Delete'}]
            self.backend.clipboard({'operation':'live-edits','edits':edits},plain=True)
            self.assertEqual(json.loads(forwarded[-1]),edits)
            self.assertEqual(injected.read_bytes(),literal.encode())
            self.assertEqual(clipboard.read_text(),'Original selection')
            expected = ['key 14:1 14:0 14:1 14:0','key 29:1 47:1 47:0 29:0','key 28:1 28:0','key 111:1 111:0']
            self.assertEqual(keys.read_text().splitlines(),expected)
            for invalid in ({'erase':257},{'key':'F12'},{'text':'invalid\0text'}):
                with self.assertRaises(self.backend.ClipboardError):
                    self.backend.clipboard({'operation':'live-edits','edits':[{'text':'should not be typed'},invalid]},plain=True)
                self.assertEqual(keys.read_text().splitlines(),expected)
            env.update(BCM_FIXTURE_MODE='plasma', BCM_FIXTURE_FAIL='1')
            injected.unlink()
            status, result, _ = self.send(port,'clipboard',{'operation':'insert','text':'fixture'},auth=auth)
            self.assertEqual(status,422)
            self.assertIn('did not confirm text insertion',result['error'])
            self.assertFalse(injected.exists())

    def test_output_profile_cannot_remove_the_input(self):
        audio = self.manager.core.DISPLAY_AUDIO
        candidate = dict(target=dict(card_name='card',port_name='speakers'),profiles=['output:stereo'])
        card = dict(name='card',active_profile='input:mic',ports={'speakers':dict(profiles=['output:stereo'])},profiles={'output:stereo':dict(sinks=1)})
        with (patch.object(audio,'_pactl_json',return_value=[card]),
              patch.object(audio,'_run_pactl') as command):
            with self.assertRaisesRegex(ValueError,'preserves the current input'):
                audio._activate_candidate(candidate,exact=True)
            command.assert_not_called()

    def test_manager_game_display_saves_only_the_verified_connector(self):
        displays = self.manager.manager_displays
        monitor = dict(name='DP-1',output='DP-1',id='card0-DP-1',enabled=False)
        live = dict(connected=[monitor],sessionMode='game',gameModeDisplay='',message='',canSelect=True)
        with (patch.object(displays,'connected_displays',return_value=live),
              patch.object(displays,'save_gamemode_display',return_value={'selected':'DP-1'}) as save,
              patch.object(self.manager.core,'script_check') as shell):
            choice = displays.selection_inventory('gameDisplay')['display'][0]
            result = displays.apply_selection('gameDisplay',{'display':choice['id']})
            self.assertEqual(result['selected'],'DP-1')
            save.assert_called_once_with('DP-1')
            shell.assert_not_called()
            live['connected'].append(dict(monitor,id='card1-DP-1'))
            with self.assertRaisesRegex(ValueError,'ambiguous'):
                displays.apply_selection('gameDisplay',{'display':choice['id']})
            save.assert_called_once()

    def test_missing_port_does_not_redirect_to_another_output(self):
        audio = self.manager.core.DISPLAY_AUDIO
        candidate = dict(target=dict(sink_name='sink',port_name='headphones'))
        with (patch.object(audio,'_pactl_json',return_value=[dict(name='sink',ports=[dict(name='line-out')])]),
              patch.object(audio,'_set_default_sink') as switch):
            with self.assertRaisesRegex(ValueError,'port'):
                audio._activate_candidate(candidate,exact=True)
            switch.assert_not_called()

    def test_live_and_saved_audio_output_selection(self):
        from components import SCRIPTS
        bcm = self.manager
        target = {'sink_name':'fixture_sink','label':'Fixture output'}
        item = {'id':'fixture_sink','label':'Fixture output','available':True,'target':target}
        port = self.start_https()
        auth, _ = self.pair(port, control=True)
        edit_only, _ = self.pair(port)
        self.assertEqual(self.send(port,'audio-outputs',auth=edit_only)[0],409)
        (bcm.core.BIN/'audio-control').touch()
        with patch.object(bcm.core.DISPLAY_AUDIO,'inventory',return_value={'outputs':[item]}), \
             patch.object(bcm.core.DISPLAY_AUDIO,'_activate_candidate',return_value={'message':'Switched'}) as activate:
            self.assertEqual(self.send(port,'audio-outputs',auth=edit_only)[:2],(200,{'outputs':[item]}))
            self.assertEqual(self.send(port,'select-audio-output',{'id':item['id']},auth=edit_only)[0],403)
            self.assertEqual(self.send(port,'select-audio-output',{'id':'gone'},auth=auth)[0],422)
            activate.assert_not_called()
            self.assertEqual(self.send(port,'select-audio-output',{'id':item['id']},auth=auth)[:2],
                             (200,{'message':'Switched'}))
            activate.assert_called_once_with(item,True,exact=True)
            with (patch.object(bcm.core.DISPLAY_AUDIO,'microphone_inventory',return_value=[dict(id='mic',label='Mic')]),
                  patch.object(bcm.core.DISPLAY_AUDIO,'select_microphone') as mic,
                  patch.object(bcm.core.DISPLAY_AUDIO,'_run_pactl',return_value=(0,'mic',''))):
                choices = self.send(port,'audio',auth=auth)[1]['selection']
                params = {field:rows[0]['id'] for field,rows in choices.items()}
                self.assertEqual(self.send(port,'select-audio-output',{'params':params},auth=edit_only)[0],403)
                self.assertEqual(self.send(port,'select-audio-output',{'params':params},auth=auth)[0],200)
                mic.assert_called_once_with('mic')
                self.assertEqual(activate.call_count,2)
        _, initial, _ = self.send(port,'snapshot',auth=auth)
        config = deepcopy(initial['configuration'])
        profile = {'description':'Portrait on left','audio':{'mode':'device','move_streams':True,'target':target},
                   'outputs':{'DP-1':{'enabled':True,'mode':'2560x1440@60','orientation':'left',
                                      'scale':1.5,'position':'-960,-314'},
                              'DP-2':{'enabled':True,'mode':'1920x1080@60','position':'0,0'},
                              'DP-3':{'enabled':True,'mode':'1920x1080@60','position':'1920,200'}}}
        label = 'Living Room'
        config['displays'][label] = profile
        with patch.dict(os.environ, {'PATH':'/usr/bin:/bin'}):
            code, reply, _ = self.send(port,'sync',{'transaction':'f'*32,'revision':initial['revision'],
                                                    'configuration':config},auth=edit_only)
        self.assertEqual(code,200,reply)
        self.assertEqual(self.send(port,'snapshot',auth=auth)[1]['configuration']['displays'][label],profile)
        with patch.object(bcm.core,'script_check',return_value={'code':0,'output':'fixture'}) as run:
            self.assertEqual(self.send(port,'apply-display',{'name':label,'confirmed':True,'profile':profile},auth=auth)[0],409)
            for name in SCRIPTS['displays']:
                (bcm.core.BIN/name).touch()
            self.assertEqual(self.send(port,'apply-display',{'name':label,'confirmed':True,'profile':{}},auth=auth)[0],422)
            run.assert_not_called()
            self.assertEqual(self.send(port,'apply-display',{'name':label,'confirmed':True,'profile':profile},auth=auth)[0],200)
            run.assert_called_once_with([str(bcm.core.BIN/'display-profiles'),'apply',label],20)

    def test_remote_display_draft_requires_both_scopes_and_never_saves(self):
        from components import SCRIPTS
        bcm=self.manager
        port=self.start_https()
        for name in SCRIPTS['displays']:
            (bcm.core.BIN/name).touch()
        profile={'description':'Test','outputs':{'DP-1':{'enabled':True,'scale':1.25}}}
        payload={'draft':{'name':'Unsaved','profile':profile},'confirmed':True}
        before=self.sync.snapshot()['configuration']['displays']
        with patch.object(bcm.core,'script_check',return_value={'code':0,'output':'fixture'}) as run:
            for control in (True,False):
                limited,_=self.pair(port,control=control,configuration=not control)
                self.assertEqual(self.send(port,'apply-display',payload,auth=limited)[0],403)
            auth,_=self.pair(port,control=True,configuration=True)
            for change in ({'confirmed':False},{'draft':{'name':'Test','profile':{}}},{'name':'Test'}):
                self.assertEqual(self.send(port,'apply-display',{**payload,**change},auth=auth)[0],422)
            run.assert_not_called()
            self.assertEqual(self.send(port,'apply-display',payload,auth=auth)[0],200)
            run.assert_called_once_with([str(bcm.core.BIN/'display-profiles'),'apply','Unsaved','--stdin'],20,
                                        input_text=json.dumps(profile))
        self.assertEqual(self.sync.snapshot()['configuration']['displays'],before)

    def test_select_microphone_checks_live_sources_and_control_scope(self):
        bcm = self.manager
        port = self.start_https()
        auth, _ = self.pair(port, control=True)
        edit_only, _ = self.pair(port)
        (bcm.core.BIN/'audio-control').touch()
        sources = [{'name':'mic','description':'Headset'},
                   {'name':'sink.monitor'},
                   {'name':'unplugged','ports':[{'availability':'not available'}]}]
        with patch.object(bcm.core.DISPLAY_AUDIO,'_pactl_json',return_value=sources), \
             patch.object(bcm.core.DISPLAY_AUDIO,'_run_pactl',side_effect=[
                 (0,'',''),(0,'mic',''),(0,'1 mic\n2 sink.monitor',''),
                 (0,'7 2\n8 1',''),(0,'','')]) as run:
            self.assertEqual(bcm.core.DISPLAY_AUDIO.microphone_inventory(),[{'id':'mic','label':'Headset'}])
            self.assertEqual(self.send(port,'select-microphone',{'id':'mic'},auth=edit_only)[0],403)
            self.assertEqual(self.send(port,'select-microphone',{'id':'sink.monitor'},auth=auth)[0],422)
            run.assert_not_called()
            self.assertEqual(self.send(port,'select-microphone',{'id':'mic'},auth=auth)[0],200)
            run.assert_any_call(['set-default-source','mic'])
            self.assertEqual(run.call_args.args[0],['move-source-output','8','mic'])
            self.assertEqual(run.call_count,5)

    def test_cec_refresh_and_commands_respect_device_scopes(self):
        from components import SCRIPTS
        for name in SCRIPTS['displays']:
            (self.manager.core.BIN/name).touch()
        port = self.start_https()
        limited, _ = self.pair(port,configuration=False)
        config, _ = self.pair(port,configuration=True)
        control, _ = self.pair(port,configuration=False,control=True)
        displays = self.manager.manager_displays
        with (patch.object(displays,'cec_state',return_value={'status':'enabled'}) as probe,
              patch.object(displays,'cec_command',return_value={'ok':True}) as command):
            self.assertEqual(self.send(port,'hdmi-cec?rescan=1',auth=limited)[0],403)
            probe.assert_not_called()
            self.assertEqual(self.send(port,'hdmi-cec?rescan=1',auth=config)[0],200)
            probe.assert_called_once_with(force=True)
            self.assertEqual(self.send(port,'hdmi-cec',auth=control)[0],200)
            probe.assert_called_with(force=False)
            for action,authorized,denied in [('mute',control,config),('disable',config,control)]:
                command.reset_mock()
                self.assertEqual(self.send(port,'hdmi-cec',{'action':action},auth=denied)[0],403)
                command.assert_not_called()
                self.assertEqual(self.send(port,'hdmi-cec',{'action':action},auth=authorized)[0],200)
                command.assert_called_once_with(action,None,None)

    def test_direct_display_switch_is_scoped_verified_and_restores_on_error(self):
        from components import SCRIPTS
        backend = self.manager.manager_displays.display_backend()
        target, original = 'card0-DP-2','card0-HDMI-A-1'
        old = {'id':original,'output':'HDMI-A-1','enabled':True,'primary':True,'position':'0,0'}
        new = {'id':target,'output':'DP-2','enabled':False,'primary':False,'mode':'2560x1440@120'}
        selected = {**new,'enabled':True,'primary':True}
        original_layout = {'canSelect':True,'message':'','connected':[old,new]}
        enabled_layout = {'canSelect':True,'message':'','connected':[old,{**new,'enabled':True}]}
        final = {'canSelect':True,'message':'','connected':[{**old,'enabled':False,'primary':False},selected]}
        import remote_streaming as capture
        import remote_layout
        with (patch.object(capture,'require_capture_idle'),patch.object(capture,'session_kind',return_value='x11'),
              patch.object(remote_layout,'journal_path',return_value=self.manager.core.CONF/'fixture-recovery.json'),
              patch.object(self.manager.manager_displays,'connected_displays',side_effect=[original_layout,original_layout,enabled_layout,
                   enabled_layout,final]), patch.object(self.manager.core,'script_check',return_value={'code':0}) as shell):
            for name in SCRIPTS['displays']:
                (self.manager.core.BIN/name).touch()
            port = self.start_https()
            limited, _ = self.pair(port)
            authorized, _ = self.pair(port,control=True)
            self.assertEqual(self.send(port,'select-display',{'id':target},auth=limited)[0],403)
            self.assertEqual(self.send(port,'select-display',{'id':target},auth=authorized)[:2],(200,final))
        self.assertEqual([call.args[0][1:] for call in shell.call_args_list], [
            ['output.DP-2.enable','output.DP-2.position.0,0'],
            ['output.DP-2.enable','output.DP-2.position.0,0','output.DP-2.primary','output.HDMI-A-1.disable']])
        commands = []
        def apply(commands_to_run):
            commands.append(commands_to_run)
            if 'output.HDMI-A-1.disable' in commands_to_run:
                raise ValueError('KDE rejected the layout')
        snapshots = iter([original_layout,enabled_layout,enabled_layout,enabled_layout,enabled_layout])
        with self.assertRaisesRegex(ValueError,'previously active'):
            backend.select_display(target, lambda: next(snapshots), apply)
        self.assertEqual(commands[-1],['output.DP-2.disable'])
        with self.assertRaisesRegex(ValueError,'Game Mode'):
            backend.select_display(target, lambda: backend.connected_displays({}, {}, game=True), apply)

    def test_display_inventory_matches_physical_connected_devices(self):
        backend = self.manager.manager_displays.display_backend()
        root = self.manager.core.HOME/'drm'
        for name, state, active in [('card1-DP-2','connected','disabled'),('card1-HDMI-A-1','connected','enabled'),
                                    ('card1-Virtual-1','connected','enabled'),('card1-DP-3','disconnected','disabled')]:
            port = root/name
            port.mkdir(parents=True)
            (port/'status').write_text(state)
            (port/'enabled').write_text(active)
        ports = backend.physical_displays(root)
        data = backend.connected_displays(ports,{'available':True,'displays':[
            {'name':'DP-2','enabled':False},
            {'name':'HDMI-1','enabled':True,'label':'Fixture Display'}]})
        self.assertEqual([(row['name'],row['enabled']) for row in data['connected']],
                         [('DP-2',False),('HDMI-A-1',True)])
        self.assertEqual(data['connected'][1]['output'],'HDMI-1')
        self.assertTrue(self.sync.ConfigurationChanges.drm_change(b'ACTION=change\0SUBSYSTEM=drm\0HOTPLUG=1\0',(0,1)))
        self.assertFalse(self.sync.ConfigurationChanges.drm_change(b'SUBSYSTEM=drm\0HOTPLUG=1\0',(10,1)))
        self.assertTrue(self.sync.ConfigurationChanges.controller_change(
            b'ACTION=add\0SUBSYSTEM=input\0',(0,1)))
        self.assertTrue(self.sync.ConfigurationChanges.controller_change(
            b'ACTION=change\0SUBSYSTEM=power_supply\0POWER_SUPPLY_NAME=steam-controller-1\0',(0,1)))
        self.assertFalse(self.sync.ConfigurationChanges.controller_change(
            b'ACTION=add\0SUBSYSTEM=input\0',(10,1)))
        self.assertFalse(self.sync.ConfigurationChanges.controller_change(
            b'ACTION=change\0SUBSYSTEM=hid\0',(0,1)))
        self.assertFalse(self.sync.ConfigurationChanges.controller_change(
            b'ACTION=add\0SUBSYSTEM=net\0',(0,1)))

    def test_apply_display_draft_uses_only_confirmed_snapshot(self):
        manager=self.manager
        screens=manager.core.SCREENS
        profile={'outputs':{'DP-1':{'enabled':True,'position':'40,0','scale':1.25}}}
        with patch.object(manager.core,'script_check') as run, \
             patch.object(manager.manager_displays,'get_screens',side_effect=AssertionError), \
             patch.object(screens,'load',side_effect=AssertionError), patch.object(screens,'apply_verified_profile',return_value=True) as apply:
            (manager.core.BIN/'display-profiles').touch()
            run.return_value={'code':0,'output':'ok'}
            with self.assertRaises(ValueError):
                manager.manager_displays.apply_screen('Draft',False,profile=profile)
            with self.assertRaises(ValueError):
                manager.manager_displays.apply_screen('Draft',True,profile={'outputs':{}})
            run.assert_not_called()
            self.assertEqual(manager.manager_displays.apply_screen('Draft',True,profile=profile)['exit'],0)
            args=run.call_args.args[0][1:]
            self.assertEqual(args,['apply','Draft','--stdin'])
            with patch.object(sys,'stdin',StringIO(run.call_args.kwargs['input_text'])):
                self.assertEqual(screens.main(args),0)
            apply.assert_called_once_with(profile)

    def test_apply_named_preview_uses_translated_logical_positions(self):
        screens = self.manager.core.SCREENS
        positions = {'DP-1':'-960,-314','DP-2':'0,0'}
        profile = {'outputs':{name:{'enabled':True,'position':pos} for name,pos in positions.items()}}
        live = ('Output: 1 DP-1\n connected\n enabled\n Geometry: 0,0 960x1707\n'
                'Output: 2 DP-2\n connected\n enabled\n Geometry: 960,314 1920x1080\n'
                'Output: 3 DP-3\n connected\n enabled\n Geometry: 1920,200 1920x1080\n')
        with patch.object(screens,'load',return_value={'profiles':{'preview':profile}}), \
             patch.object(screens,'apply_verified_profile',return_value=False), \
             patch.object(screens,'status',return_value=SimpleNamespace(returncode=0,stdout=live)), \
             patch.object(screens.subprocess,'call',return_value=1) as run:
            self.assertEqual(screens.main(['apply','preview']),1)
        self.assertEqual(run.call_args.args[0][1:], ['output.DP-1.enable','output.DP-1.position.0,0',
            'output.DP-2.enable','output.DP-2.position.960,314','output.DP-3.position.2880,514'])
        self.assertEqual(profile['outputs']['DP-1']['position'],positions['DP-1'])
        with self.assertRaisesRegex(ValueError,'Duplicate profile name'):
            screens.validate({'profiles':{'Living Room':profile,'living room':profile}})

    def test_live_layout_reads_profile_committed_by_sync(self):
        port = self.start_https()
        auth, _ = self.pair(port, streaming=True, configuration=True)
        _, first, _ = self.send(port, 'snapshot', auth=auth)
        profile = dict(name='Couch', outputs={'DP-1':dict(enabled=True, primary=True)},
                       identities={'DP-1':'a'*64}, virtualPrimary=False,
                       anchor=dict(reference='DP-1', side='right', align='start', offset=0))
        key = 'b'*32
        config = deepcopy(first['configuration'])
        config['streamingProfiles'][key] = profile
        self.enterContext(patch.object(self.manager.core.SCREENS, 'CONF', self.manager.core.CONF/'displays.json'))
        layout = SimpleNamespace(profiles=self.manager.core.SCREENS,
                                 update_virtual_layout=Mock(return_value={'realign':False}))
        capture = self.backend.capture
        sessions = capture.Sessions({}, layout=layout)
        self.server.streaming = sessions
        sessions.current = dict(id='lease', device=auth.split('.')[0].split()[1], client='127.0.0.1',
                                remote=self.config, inputId='input', resource='viewer', mode='wayland',
                                deadline=time.monotonic()+60, virtual={'id':'Virtual-fixture'})
        body = dict(lease='lease', inputId='input', physicalMode='custom',
                    streamingProfile=key, streamingSnapshot=profile, temporary=False)
        with (patch.object(capture, 'local_app', return_value=True),
              patch.object(capture, 'active', return_value=True),
              patch.object(sessions, 'authorized', return_value=True),
              patch.object(self.manager.manager_components, 'component_enabled', return_value=True)):
            self.assertEqual(self.send(port, 'streaming-layout', body, auth=auth)[0], 422)
            code, saved, _ = self.send(port, 'sync', dict(configuration=config,
                revision=first['revision'], transaction='c'*32), auth=auth)
            self.assertEqual(code, 200, saved)
            self.assertEqual(saved['configuration']['streamingProfiles'][key], profile)
            stale = dict(body, streamingSnapshot=dict(profile, name='Stale'))
            self.assertEqual(self.send(port, 'streaming-layout', stale, auth=auth)[0], 422)
            layout.update_virtual_layout.assert_not_called()
            code, result, _ = self.send(port, 'streaming-layout', body, auth=auth)
            self.assertEqual(code, 200, result)
            self.assertEqual(result['streamingProfile'], key)
            layout.update_virtual_layout.assert_called_once_with(
                'lease', sessions.current['virtual'], 'custom', custom=profile)

    def test_shared_streaming_profiles_and_legacy_configuration(self):
        port=self.start_https()
        auth,_=self.pair(port)
        _,first,_=self.send(port,'snapshot',auth=auth)
        config=deepcopy(first['configuration'])
        profiles=config['streamingProfiles']
        profiles['d'*32]=dict(name='Tablet',outputs={'DP-1':{'enabled':True}},
            identities={'DP-1':'a'*64},virtualPrimary=True,
            anchor=dict(reference='DP-1',side='right',align='center',offset=0))
        for index in range(4):
            request={'configuration':config,'revision':first['revision'],'transaction':str(index+1)*32}
            code,response,_=self.send(port,'sync',request,auth=auth)
            self.assertEqual(code,200,response)
            _,first,_=self.send(port,'snapshot',auth=auth)
            self.assertEqual(first['configuration']['streamingProfiles'],profiles)
            self.assertEqual(first['configuration']['displays'],config['displays'])
            if index==0:
                profiles['d'*32]['name']='Renamed'
            elif index==1:
                del config['streamingProfiles']
            else:
                profiles.clear()
                config['streamingProfiles']=profiles

    def test_atomic_write_revision_receipt_and_offline_retry(self):
        port = self.start_https()
        auth, _ = self.pair(port)
        code, first, _ = self.send(port,'snapshot',auth=auth)
        self.assertEqual(code,200,first)
        config = deepcopy(first['configuration'])
        row = next(iter(config['controllers']['steam'].values()))
        row['hold_ms'] += 100
        config['preferred'] = 'xbox'
        write = {'revision':first['revision'],'configuration':config,'transaction':'a'*32}
        self.assertEqual(self.send(port,'sync',write,auth=auth)[0],200)
        # Discard the first response as if a connection had dropped after commit.
        _, final, _ = self.send(port,'snapshot',auth=auth)
        self.assertEqual(final['receipt'],'a'*32)
        self.assertEqual(final['configuration'],config)
        self.assertEqual(self.send(port,'sync',write,auth=auth)[0],200)
        status,error,_ = self.send(port,'sync',{**write,'transaction':'b'*32},auth=auth)
        self.assertEqual((status,error.get('code')),(409,'revision_conflict'))
        self.assertTrue(self.sync.BACKUP.exists())

    def test_profile_exchange_roundtrip(self):
        port=self.start_https()
        auth,_=self.pair(port)
        for section in ('keyboard','controllers'):
            code,doc,_=self.send(port,'profile-exchange',dict(section=section),auth=auth)
            self.assertEqual(code,200,doc)
            self.assertEqual(doc['section'],section)
            row=doc['data']['bindings' if section=='keyboard' else 'steam'][0]
            row['hold_ms']+=23
            row['name']='😀'*(70 if section=='keyboard' else 100)
            code,result,_=self.send(port,'profile-exchange',dict(section=section,document=doc),auth=auth)
            self.assertEqual(code,200,result)
            code,again,_=self.send(port,'profile-exchange',dict(section=section),auth=auth)
            saved=again['data']['bindings' if section=='keyboard' else 'steam'][0]
            self.assertEqual((row['hold_ms'],row['name']),(saved['hold_ms'],saved['name']))
            row['name']+='!'
            code,result,_=self.send(port,'profile-exchange',dict(section=section,document=doc),auth=auth)
            self.assertEqual(code,422,result)

    def test_profile_limits_and_references(self):
        manager=self.manager
        profiles=manager.manager_profiles
        for size in (70,71,100,101):
            doc=profiles.export_portable_profile('controllers')
            doc['data']['steam'][0]['name']='😀'*size
            if size>100:
                with self.assertRaisesRegex(ValueError,'name'):
                    profiles.import_portable_profile('controllers',doc)
            else:
                profiles.import_portable_profile('controllers',doc)
                self.assertEqual(next(iter(self.sync.model()['controllers']['steam'].values()))['name'],'😀'*size)
        displays=manager.manager_displays
        doc=dict(profiles={'Test':dict(description='😀'*300,outputs={'DP-1':dict(enabled=True,mode='1920x1080@60')})})
        displays.save_screens(doc)
        if shutil.which('node'):
            snapshot=self.sync.snapshot()
            subprocess.run(['node','--input-type=module','-e',
                "import {validateConfig} from './remote/public/model.js';"
                "import {readFileSync} from 'node:fs';const s=JSON.parse(readFileSync(0,'utf8'));"
                "validateConfig(s.configuration,s,s.configuration);"],
                cwd=Path(__file__).resolve().parents[1],input=json.dumps(snapshot),text=True,check=True)
        doc['profiles']['Test']['description']+='x'
        with self.assertRaisesRegex(ValueError,'description'):
            displays.save_screens(doc)
        row=dict(manager.core.HOTKEY_DEFAULT['bindings'][0],action='target:profile:Test',hold_ms=2000)
        manager.manager_keyboard.save_hotkeys(dict(bindings=[row]))
        previous=self.sync.snapshot()
        baseline=displays.get_screens()['doc']
        updated=deepcopy(baseline)
        updated['profiles']['Test']['outputs']={'DP-2':dict(enabled=True,mode='1920x1080@60')}
        displays.save_screens(updated,baseline=baseline)
        self.assertEqual(self.sync.model()['displays']['Test']['outputs'],updated['profiles']['Test']['outputs'])
        self.assertEqual(self.sync.model()['keyboard'],previous['configuration']['keyboard'])
        first=self.sync.snapshot()
        config=first['configuration']
        config['displays']={}
        with self.assertRaisesRegex(ValueError,'keyboard'):
            self.sync.apply(dict(revision=first['revision'],configuration=config,transaction='e'*32),'fixture')
        config['keyboard']={}
        result=self.sync.apply(dict(revision=first['revision'],configuration=config,transaction='e'*32),'fixture')
        self.assertEqual(result['configuration']['keyboard'],{})
        self.assertEqual(result['configuration']['displays'],{})

    def test_failed_response_rolls_back_receipt(self):
        first=self.sync.snapshot()
        config=deepcopy(first['configuration'])
        config['controllerSync']=not config['controllerSync']
        with patch.object(self.sync,'catalog',side_effect=ValueError('bad catalog')):
            with self.assertRaises(ValueError):
                self.sync.apply(dict(revision=first['revision'],configuration=config,transaction='c'*32),'fixture')
        restored=self.sync.snapshot('fixture')
        self.assertIsNone(restored['receipt'])
        self.assertEqual(first['configuration'],restored['configuration'])

    def test_rollback_on_validation_after_a_configuration_write(self):
        port = self.start_https()
        auth, _ = self.pair(port)
        _, first, _ = self.send(port,'snapshot',auth=auth)
        config = deepcopy(first['configuration'])
        next(iter(config['controllers']['steam'].values()))['hold_ms'] += 100
        next(iter(config['keyboard'].values()))['key'] = '?'
        write = {'revision':first['revision'],'configuration':config,'transaction':'b'*32}
        result, reply, _ = self.send(port,'sync',write,auth=auth)
        self.assertEqual(result,422,reply)
        _, restored, _ = self.send(port,'snapshot',auth=auth)
        self.assertEqual(first['revision'],restored['revision'])
        self.assertIsNone(restored['receipt'])
        self.assertFalse(self.transaction.JOURNAL.exists())

    def test_same_origin_and_recovery_before_next_snapshot(self):
        self.config['app'] = self.config['endpoint'] + '/'
        self.config['origin'] = self.config['endpoint']
        self.access.save_connections({'https':self.config})
        port = self.start_https()
        invite = self.access.invite({})
        pair = {'code':invite['code'],'deviceName':'Same Origin'}
        response, device, _ = self.send(port,'pair',pair,origin=None)
        self.assertEqual(response,403)
        response, device, _ = self.send(port,'pair',pair,origin=self.config['origin'])
        self.assertEqual(response,200)
        auth = 'Bearer ' + device['device'] + '.' + device['token']
        _, first, _ = self.send(port,'snapshot',auth=auth,origin=None)
        previous = self.transaction.copy_files()
        self.access.write(self.transaction.JOURNAL,previous)
        self.manager.core.backup_atomic(self.manager.core.PREFERRED_CONTROLLER_FILE,{'preferred_controller':'xbox'})
        _, recovered, _ = self.send(port,'snapshot',auth=auth,origin=None)
        self.assertEqual(recovered['revision'],first['revision'])
        self.assertFalse(self.transaction.JOURNAL.exists())

    def test_keyboard_roundtrip_and_concurrent_edit(self):
        manager=self.manager
        profiles=manager.manager_profiles
        stale=self.sync.snapshot()
        exported=profiles.export_portable_profile('keyboard')
        bindings=exported['data']['bindings']
        for row in bindings:
            row.pop('hold_ms')
        bindings[0]['hold_ms']=825
        profiles.import_portable_profile('keyboard',exported)
        with self.assertRaises(self.sync.RevisionConflict):
            self.sync.apply(dict(revision=stale['revision'],configuration=stale['configuration'],
                                 transaction='d'*32),'fixture')
        self.assertEqual(self.sync.model()['keyboard']['audio']['hold_ms'],825)
        self.assertEqual(self.sync.model()['keyboard']['power-off']['hold_ms'],7200)
        profiles.restore_default_keyboard(True)
        self.assertEqual(self.sync.model()['keyboard']['audio']['hold_ms'],500)
        path=manager.core.CONF/'hotkeys.json'
        path.unlink()
        (manager.core.CONF/'components.json').write_text(json.dumps({'components':['keyboard']}))
        self.assertEqual(self.sync.model()['keyboard'],{})
        profiles.restore_default_keyboard(True)
        self.assertEqual(len(self.sync.model()['keyboard']),9)

    def test_hotkeys_and_local_preference(self):
        manager=self.manager
        hot=manager.manager_keyboard
        doc=hot.get_hotkeys()
        self.assertEqual(len(doc['bindings']),9)
        first=doc['bindings'][0]
        first['hold_ms']=815
        hot.save_hotkeys(doc)
        self.assertEqual(self.sync.model()['keyboard'][first['id']]['hold_ms'],815)
        first['id']=doc['bindings'][1]['id']
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            hot.save_hotkeys(doc)
        first.update(key='F1',modifiers=['CTRL','ALT'])
        kde=manager.core.HOME/'.config/kglobalshortcutsrc'
        kde.parent.mkdir(exist_ok=True)
        kde.write_text('a=Ctrl+Alt+F10,Ctrl+Alt+F1,description\nb=none,Ctrl+Alt+F1,test\nc=Meta+Ctrl+Alt+F1,,test')
        self.assertFalse(hot.keyboard_conflicts(dict(bindings=[first])))
        kde.parent.mkdir(exist_ok=True)
        kde.write_text('a=Ctrl+Alt+F10\\tAlt+Control+f1,none,test')
        self.assertTrue(hot.keyboard_conflicts(dict(bindings=[first])))
        controllers=manager.manager_controllers
        with patch.object(self.access,'connections',return_value={}):
            controllers.save_controller_sync_preference(False)
            before=self.sync.model()
            self.assertFalse(before['controllerSync'])
            rows=controllers.controller_bindings('xbox')
            rows[0]['name']='Xbox only'
            controllers.save_controller('xbox',rows)
            after=self.sync.model()
            for kind in manager.core.CONTROLLER_KINDS:
                self.assertEqual(before['controllers'][kind]==after['controllers'][kind],kind!='xbox')

    def test_desktop_controller_editor_retains_remote_identity_and_preference(self):
        kind = 'steam'
        first = self.manager.manager_controllers.controller_bindings(kind)
        initial = self.manager.manager_controllers.remote_controller_id(kind,first[0])
        first[0]['name'] = 'Edited in the desktop Manager'
        first[0]['hold_ms'] += 100
        self.manager.manager_controllers.save_controller(kind,first)
        after = self.manager.manager_controllers.controller_bindings(kind)
        self.assertEqual(after[0]['remote_id'],initial)
        self.manager.manager_controllers.save_controller_sync_preference(False)
        self.assertFalse(self.manager.manager_controllers.get_controller(kind)['syncControllers'])
        self.assertFalse(self.sync.snapshot()['configuration']['controllerSync'])

    def test_setup_defaults_detect_local_files_without_saving_settings(self):
        access = self.access
        access.SETTINGS.unlink()
        bundle = access.app_directory()
        bundle.mkdir(parents=True)
        for name in ('index.html', 'sw.js', 'manifest.webmanifest'):
            (bundle / name).touch()
        with patch.object(access.socket, 'gethostname', return_value='bazzite'), \
             patch.object(access, 'LETS_ENCRYPT_LIVE', Path.home() / 'empty-live'):
            response = access.public_settings(lan_ip='192.168.10.15')
        defaults = response['defaults']
        self.assertEqual(defaults, {
            'name': 'bazzite', 'bind': '192.168.10.15',
            'endpoint': 'https://<dns-name>:8766', 'app': 'https://<dns-name>:8766/',
            'certificate': str(access.ROOT / 'remote-tls/fullchain.pem'),
            'key': str(access.ROOT / 'remote-tls/privkey.pem'), 'staticDirectory': str(bundle),
        })
        self.assertEqual(len(response['setupHints']), 2)
        self.assertFalse(access.SETTINGS.exists())
        with self.assertRaises(ValueError):
            access.https_url(defaults['endpoint'], origin=True)

    def test_setup_defaults_read_certificate_name_and_keep_saved_values(self):
        access = self.access
        tls = access.ROOT / 'remote-tls'
        tls.mkdir()
        (tls / 'fullchain.pem').write_bytes(self.certificate.read_bytes())
        (tls / 'privkey.pem').write_bytes(self.key.read_bytes())
        self.assertEqual(access.certificate_names(tls / 'fullchain.pem'), ('pc.example.test',))
        with patch.object(access, 'certificate_names', return_value=('pc.example.net',)), \
             patch.object(access.socket, 'gethostname', return_value='bazzite.local'), \
             patch.object(access, 'LETS_ENCRYPT_LIVE', Path.home() / 'empty-live'):
            defaults, hints = access.setup_defaults('127.0.0.1')
        self.assertEqual(defaults['endpoint'], 'https://pc.example.net:8766')
        self.assertEqual(defaults['certificate'], str(tls / 'fullchain.pem'))
        self.assertEqual(defaults['bind'], '')
        self.assertNotIn('mac', defaults)
        self.assertEqual(len(hints), 2)

        saved = self.config | {'staticDirectory': ''}
        access.save_connections({'https':saved})
        with patch.object(access, 'setup_defaults') as detect:
            response = access.public_settings(lan_ip='192.168.10.15')
        detect.assert_not_called()
        self.assertEqual(response['connections']['https'], saved)
        bundled = self.payload/'BCM-Remote'
        with patch.object(access,'import_addon_tls',return_value={}):
            access.install_addon(bundled)
        self.assertEqual(access.connection('https'),saved)

    def test_desktop_setup_guide_is_in_the_packaged_docs(self):
        guide = (self.payload/'BCM-Components/BCM-Toolkit/docs/REMOTE_GUIDE.txt').read_text(encoding='utf-8')
        self.assertIn('Install Remote and enable access', guide)
        self.assertIn('Tailscale HTTPS', guide)
        self.assertIn('Let’s Encrypt limits and renewals', guide)
        bundle = self.payload/'BCM-Remote'
        remote_guide = (bundle/'guide.txt').read_text(encoding='utf-8')
        self.assertIn('# Remote app guide',remote_guide)
        self.assertIn('**Preview**',remote_guide)
        self.assertIn('**Continue on failure**',remote_guide)
        self.assertIn('Search Actions',remote_guide)
        self.assertNotIn('Let’s Encrypt',remote_guide)
        self.assertNotIn('Install Remote and enable access',remote_guide)
        self.assertIn('guide-content',(bundle/'ui.js').read_text(encoding='utf-8'))

    def test_bundled_component_imports_local_tls_and_preserves_original(self):
        access = self.access
        access.SETTINGS.unlink()
        live = Path.home() / 'certbot-live'
        lineage = live / 'pc.example.net'
        lineage.mkdir(parents=True)
        original_chain, original_key = lineage/'fullchain.pem', lineage/'privkey.pem'
        original_chain.write_bytes(self.certificate.read_bytes())
        original_key.write_bytes(self.key.read_bytes())
        original_key.chmod(0o600)
        bundled = self.payload/'BCM-Remote'
        core = runpy.run_path(str(self.manager.core.CORE_INSTALLER))
        steps, choice = self.manager.manager_install.plan_install(['bcm-remote'],'none')
        self.assertEqual(choice, 'none')
        self.assertEqual(set(core['expand'](steps)), set(importlib.import_module('components').SYSTEM_FEATURES) | {'bcm-remote','remote-input','remote-streaming'})
        with patch.object(access, 'LETS_ENCRYPT_LIVE', live):
            self.assertTrue(access.install_addon(bundled))
        self.assertTrue(access.addon_installed())
        self.assertEqual((access.app_directory()/'sw.js').read_bytes(), (bundled/'sw.js').read_bytes())
        copied_key = access.ROOT/'remote-tls/imported/privkey.pem'
        self.assertEqual(copied_key.read_bytes(), original_key.read_bytes())
        self.assertEqual(copied_key.stat().st_mode & 0o777, 0o600)
        self.assertTrue(original_chain.is_file() and original_key.is_file())
        self.assertFalse(access.SETTINGS.exists())

    def test_clean_remote_service_preserves_connected_configuration_on_update(self):
        manager, access = self.manager, self.access
        setup = runpy.run_path(str(manager.core.CORE_INSTALLER))['setup_remote_service']
        home = Path.home()
        access.SETTINGS.unlink()
        network = {'address':'192.168.10.2','interface':'fixture','prefix':24}
        with patch.dict(setup.__globals__,{'HOME':home,'run':lambda *_:None}), \
             patch.object(access,'network_for',return_value=network):
            setup()
            unit = home/'.config/systemd/user'/access.UNIT
            self.assertIn('remote_server.py',unit.read_text())
            self.assertTrue(importlib.import_module('selective_uninstall').unit_identity(unit))
            self.assertEqual(access.connection('http')['endpoint'],'http://192.168.10.2:8765')
            self.assertFalse(access.connection('http')['enabled'])
            self.assertFalse(access.DEVICES.exists())
            _, auth = self._device(self.config)
            setup()
            self.assertEqual(access.connection('https'),self.config)
            self.assertIn('configuration',access.authorize(auth)[1])

    def test_unrelated_remote_unit_is_never_replaced_or_removed(self):
        manager, access = self.manager, self.access
        setup = runpy.run_path(str(manager.core.CORE_INSTALLER))['setup_remote_service']
        unit = Path.home()/'.config/systemd/user'/access.UNIT
        unit.parent.mkdir(parents=True,exist_ok=True)
        other = '[Unit]\nDescription=Bazzite Companion Remote\n[Service]\nExecStart=/usr/bin/true\n'
        unit.write_text(other)
        with self.assertRaisesRegex(ValueError,'unverified Remote service'):
            setup()
        self.assertEqual(unit.read_text(),other)
        self.assertFalse(importlib.import_module('selective_uninstall').unit_identity(unit))
        self.assertFalse(importlib.import_module('service_maintenance').owned_unit(unit))

    def test_certificate_setup_checks_provider_and_local_address(self):
        acme = self.acme
        request = {'provider':'duckdns','hostname':'PC.DuckDNS.org.','token':'fixture-api-token-123','confirmed':True}
        self.assertEqual(acme.request(request),('duckdns','pc.duckdns.org',request['token']))
        self.assertEqual(acme.request({**request,'hostname':'  PC '}),('duckdns','pc.duckdns.org',request['token']))
        for provider in ('cloudflare','desec','digitalocean','hetzner','gandiv5'):
            self.assertEqual(acme.request({**request,'provider':provider,'hostname':'pc.example.net'})[0],provider)
        self.assertEqual(acme.request({**request,'hostname':'https://PC.DuckDNS.org:8766/'})[1],'pc.duckdns.org')
        self.assertEqual(acme.request({**request,'provider':'desec','hostname':'PC','suffix':'dedyn.io'})[1],'pc.dedyn.io')
        self.assertEqual(acme.request({**request,'provider':'desec','hostname':'http://pc.example.net/','suffix':''})[1],'pc.example.net')
        self.assertEqual(acme.request({**request,'provider':'desec','hostname':'https://pc.dedyn.io/'})[1],'pc.dedyn.io')
        for change in ({'hostname':'pc.example.net'}, {'hostname':'pc.duckdns.org.duckdns.org'},
                       {'hostname':'https://pc.duckdns.org/path'}, {'provider':'unsupported'},
                       {'hostname':'https://user@pc.duckdns.org'}, {'hostname':'https://pc.duckdns.org?token=no'},
                       {'hostname':'pc.duckdns.org:65536'}, {'provider':'cloudflare','hostname':'pc'},
                       {'token':'fixture\ninvalid'}, {'confirmed':False}):
            with self.assertRaises(acme.SetupError):
                acme.request({**request,**change})
        address = '192.168.10.15'
        with patch.object(acme.socket,'getaddrinfo',return_value=[(None,None,None,None,(address,0))]), \
             patch.object(acme.socket,'socket') as sock:
            bind = sock.return_value.__enter__.return_value.bind
            self.assertEqual(acme.local_address('pc.example.net'),address)
            bind.assert_called_once_with((address,0))
            bind.side_effect = OSError('not a local interface')
            with self.assertRaisesRegex(acme.SetupError,'on this PC'):
                acme.local_address('pc.example.net')

    def start_manager(self):
        manager = self.manager
        server = manager.manager_http.LocalServer(('127.0.0.1',0),manager.manager_http.Handler)
        server.secret = 'fixture-local-session'
        worker = threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.05},daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        return server

    def test_manager_streaming_settings_and_defaults_routes(self):
        server = self.start_manager()
        streaming = self.backend.capture

        def call(body, token=server.secret):
            headers = {'X-Bazzite-Token': token, 'Content-Type': 'application/json'}
            with closing(HTTPConnection('127.0.0.1', server.server_port, timeout=3)) as connection:
                connection.request('POST', '/api/lan/remote', json.dumps(body), headers)
                reply = connection.getresponse()
                return reply.status, json.load(reply)

        settings_result = {'settings': {'encoder': 'nvenc'}, 'warnings': ['fixture warning']}
        defaults_result = {'settings': streaming.default_preferences(), 'warnings': []}
        with patch.object(streaming, 'set_preferences', return_value=settings_result) as save, \
             patch.object(streaming, 'restore_defaults', return_value=defaults_result) as restore, \
             patch.object(streaming, 'set_encoder', return_value={'encoder': 'software'}) as encoder:
            status, body = call({'operation': 'streaming-settings',
                                 'settings': {'encoder': 'nvenc', 'capture': 'kms'}})
            self.assertEqual((status, body), (200, settings_result))
            save.assert_called_once_with({'encoder': 'nvenc', 'capture': 'kms'})
            status, body = call({'operation': 'streaming-defaults'})
            self.assertEqual((status, body), (200, defaults_result))
            restore.assert_called_once_with()
            status, body = call({'operation': 'streaming-encoder', 'encoder': 'software'})
            self.assertEqual((status, body), (200, {'encoder': 'software'}))
            encoder.assert_called_once_with('software')
            self.assertEqual(call({'operation': 'streaming-settings'}, token='wrong')[0], 403)
            save.side_effect = ValueError('Sunshine settings are only available for managed Sunshine.')
            status, body = call({'operation': 'streaming-settings', 'settings': {'encoder': 'auto'}})
            self.assertEqual(status, 400)
            self.assertIn('managed Sunshine', body['error'])
            save.side_effect = None
            save.return_value = settings_result
            status, body = call({'operation': 'streaming-settings', 'settings': {'encoder': 'auto'}})
            self.assertEqual((status, body), (200, settings_result))
            self.assertEqual(save.call_args.args, ({'encoder': 'auto'},))

    def test_manager_dropped_file_upload_stages_bounded_files_for_send(self):
        import file_transfer as files
        manager = self.manager
        server = self.start_manager()
        recipient = 'c' * 32
        upload_path = '/api/file-transfer/upload?name='
        payload = b'dropped content'

        def raw_upload(name, body, *, token=server.secret,
                       content_type='application/octet-stream', content_length=None):
            headers = {'X-Bazzite-Token': token, 'Content-Type': content_type}
            with closing(HTTPConnection('127.0.0.1', server.server_port, timeout=3)) as connection:
                if content_length is None:
                    connection.request('POST', upload_path + quote(name), body=body, headers=headers)
                else:
                    connection.putrequest('POST', upload_path + quote(name))
                    for key, value in headers.items():
                        connection.putheader(key, value)
                    connection.putheader('Content-Length', str(content_length))
                    connection.endheaders()
                reply = connection.getresponse()
                return reply.status, json.loads(reply.read() or b'{}')

        def send_file(key):
            body = json.dumps({'operation': 'send', 'device': recipient, 'id': key})
            headers = {'X-Bazzite-Token': server.secret, 'Content-Type': 'application/json'}
            with closing(HTTPConnection('127.0.0.1', server.server_port, timeout=3)) as connection:
                connection.request('POST', '/api/file-transfer', body=body, headers=headers)
                reply = connection.getresponse()
                return reply.status, json.loads(reply.read() or b'{}')

        with patch.object(manager.manager_components, 'file_transfer_ready', return_value=True), \
             patch.object(manager.manager_components, 'component_enabled', return_value=True), \
             patch.object(files, 'authorized', return_value=True), \
             patch.object(files.bcm_paths, 'runtime_dir', return_value=manager.core.HOME):
            self.assertEqual(raw_upload('Drop.txt', payload, token='wrong')[0], 403)
            self.assertEqual(raw_upload('Drop.txt', payload, content_type='application/json')[0], 415)
            status, error = raw_upload('../outside', payload)
            self.assertEqual(status, 400)
            self.assertIn('valid name', error['error'])
            status, error = raw_upload('Large.bin', b'', content_length=files.MAX_FILE + 1)
            self.assertEqual(status, 413)
            status, result = raw_upload('Drop Test.txt', payload)
            self.assertEqual(status, 200, result)
            uploaded = result['files'][0]
            self.assertEqual((uploaded['name'], uploaded['size']), ('Drop Test.txt', len(payload)))
            self.assertRegex(uploaded['id'], r'[0-9a-f]{32}')
            transfers = files.Transfers()
            incoming = transfers.root / 'incoming' / uploaded['id']
            self.assertTrue((incoming / 'Drop Test.txt').is_file())
            self.assertEqual((incoming / 'Drop Test.txt').read_bytes(), payload)
            status, sent = send_file(uploaded['id'])
            self.assertEqual((status, sent), (200, {}))
            rows = transfers.rows()
            self.assertEqual((rows[0]['id'], rows[0]['name'], rows[0]['state']),
                             (uploaded['id'], 'Drop Test.txt', 'ready'))
            staged = transfers.root / uploaded['id']
            self.assertEqual(staged.read_bytes(), payload)
            self.assertFalse(incoming.exists())
            self.assertEqual(staged.stat().st_mode & 0o777, 0o600)

    def test_manager_dns_completion_through_local_http(self):
        server = self.start_manager()

        def preview(provider, hostname, suffix, token=server.secret):
            with closing(HTTPConnection('127.0.0.1',server.server_port,timeout=3)) as connection:
                data = {'provider':provider,'hostname':hostname,'suffix':suffix,'infer':True}
                connection.request('POST','/api/lan/remote/hostname',json.dumps(data),
                    {'X-Bazzite-Token':token,'Content-Type':'application/json'})
                reply = connection.getresponse()
                return reply.status,json.load(reply)

        for provider, address, suffix, expected, chosen in (
            ('duckdns','Example','duckdns.org','example.duckdns.org','duckdns.org'),
            ('duckdns','https://Example.DuckDNS.org:8766/','duckdns.org','example.duckdns.org','duckdns.org'),
            ('desec','Example','dedyn.io','example.dedyn.io','dedyn.io'),
            ('desec','https://Example.Dedyn.io/','', 'example.dedyn.io','dedyn.io'),
            ('desec','https://pc.example.net/','dedyn.io','pc.example.net',''),
            ('cloudflare','pc.example.net','','pc.example.net',''),
            ('digitalocean','pc.example.net','','pc.example.net',''),
            ('hetzner','pc.example.net','','pc.example.net',''),
            ('gandiv5','pc.example.net','','pc.example.net',''),
            ('duckdns','example.duckdns.org.duckdns.org','duckdns.org','',None),
        ):
            with self.subTest(provider=provider,address=address):
                self.assertEqual(preview(provider,address,suffix),(200,{'hostname':expected,'suffix':chosen}))
        self.assertEqual(preview('duckdns','example','duckdns.org',token='wrong')[0],403)

    def test_manager_enables_https_after_certificate_issuance_without_wake_settings(self):
        manager, access = self.manager, self.access
        server = self.start_manager()
        app = access.app_directory()
        app.mkdir(parents=True)
        for name in ('index.html','manifest.webmanifest','sw.js'):
            (app/name).touch()
        unit = manager.core.HOME/'.config/systemd/user'/access.UNIT
        unit.parent.mkdir(parents=True)
        unit.touch()
        access.save_connections({'https':{'enabled':False,'name':'Saved PC name'}})
        pem = manager.core.HOME/'issued.pem'
        pem.write_bytes(self.certificate.read_bytes()+self.key.read_bytes())
        pem.chmod(0o600)

        def call(method, path, body=None):
            headers = {'X-Bazzite-Token':server.secret,'Content-Type':'application/json'}
            with closing(HTTPConnection('127.0.0.1',server.server_port,timeout=3)) as connection:
                connection.request(method,path,json.dumps(body) if body else None,headers)
                reply = connection.getresponse()
                return reply.status,json.load(reply)

        with patch.object(manager.manager_jobs, 'terminal_action', return_value={'jobToken':'fixture'}) as install, \
                patch.object(self.acme,'status',return_value={'available':False,'state':'missing'}):
            status, result = call('POST','/api/lan/remote',{'operation':'certificate-support'})
            self.assertEqual(status, 200, result)
            install.assert_called_once()
            self.assertEqual(self.acme.setup_draft(),{'requested':True})
            status, result = call('POST','/api/lan/remote',{'operation':'certificate-draft',
                'provider':'duckdns','hostname':'example','suffix':'duckdns.org',
                'token':'fixture-api-token-123','confirmed':True, 'manageDns':False})
            self.assertEqual(status,200,result)
            self.assertNotIn('fixture-api-token', str(install.call_args))
            self.assertEqual(self.acme.setup_draft(), {'requested':True,'provider':'duckdns',
                'hostname':'example.duckdns.org','suffix':'duckdns.org','interface':'','manageDns':False})

        # Older Managers saved the same fields without an explicit pending flag.
        previous = self.acme.setup_draft()
        previous.pop('requested')
        access.write(access.ROOT/'https-setup-draft.json',previous)
        self.assertTrue(self.acme.setup_draft()['requested'])

        # A staged dependency and the subsequent boot reuse the same draft.
        for state,available in [('restart',False),('ready',True)]:
            with patch.object(manager.manager_jobs,'terminal_action') as install, \
                    patch.object(self.acme,'status',return_value={'available':available,'state':state}):
                status,result=call('POST','/api/lan/remote',{'operation':'certificate-support'})
                self.assertEqual(status,200,result)
                self.assertEqual(result['support']['state'],state)
                self.assertEqual(result['draft']['hostname'],'example.duckdns.org')
                install.assert_not_called()

        with closing(self.acme.socket.socket()) as probe:
            probe.bind(('127.0.0.1',0))
            test_port = probe.getsockname()[1]
        with patch.object(manager.manager_remote,'_REMOTE_SETUP',{}), patch.object(access,'DEFAULT_PORT',test_port), \
             patch.object(access,'private_ipv4',return_value=True), \
             patch.object(self.acme,'status',return_value={'available':True}), \
             patch.object(self.acme,'resolve_address',return_value='127.0.0.1'), \
             patch.object(self.acme,'provision',return_value=pem) as issue, \
             patch.object(manager.core,'script_check',return_value={'code':0,'output':'disabled'}) as systemd, \
             patch.object(manager.manager_remote,'verify_remote_https') as verify:
            status, state = call('POST','/api/lan/remote',{'operation':'provision','provider':'duckdns',
                'hostname':'example','suffix':'duckdns.org','token':'fixture-api-token-123','confirmed':True})
            self.assertEqual(status,200,state)
            for _ in range(50):
                status, state = call('GET','/api/lan/remote/setup')
                if not state['running']:
                    break
                time.sleep(.02)
            self.assertEqual((status,state['running'],state['success']),(200,False,True),state)
            config = access.connection('https')
            self.assertEqual(config['endpoint'],f'https://example.duckdns.org:{test_port}')
            self.assertEqual(config['name'],'Saved PC name')
            self.assertEqual(config['certificate'],str(pem))
            self.assertEqual(config['key'],str(pem))
            self.assertEqual(config['acmeProvider'],'duckdns')
            self.assertNotIn('mac',config)
            self.assertEqual(issue.call_args.args,('duckdns','example.duckdns.org','fixture-api-token-123'))
            self.assertTrue(callable(issue.call_args.kwargs['progress']))
            systemd.assert_any_call(['systemctl','--user','enable','--now',access.UNIT],12)
            verify.assert_called_once_with(config)
            self.assertEqual(self.acme.setup_draft(),{})

        with patch.object(self.acme,'status',return_value={'state':'ready','available':True}):
            self.assertEqual(call('POST','/api/lan/remote',{'operation':'certificate-support'})[0],200)
        self.assertTrue(self.acme.setup_draft()['requested'])
        self.assertEqual(call('POST','/api/lan/remote',{'operation':'certificate-draft','requested':False})[0],200)
        self.assertEqual(self.acme.setup_draft(),{})

    def test_manager_opens_only_the_official_agreement(self):
        manager = self.manager
        server = self.start_manager()

        def send(token):
            connection = HTTPConnection('127.0.0.1',server.server_port,timeout=3)
            try:
                body = json.dumps({'url':'https://example.test/ignored'})
                connection.request('POST','/api/lan/remote/agreement',body,
                    {'X-Bazzite-Token':token,'Content-Type':'application/json'})
                reply = connection.getresponse()
                reply.read()
                return reply.status
            finally:
                connection.close()

        with patch.object(manager.manager_diagnostics.webbrowser,'open',return_value=True) as launch:
            self.assertEqual(send('wrong'),403)
            launch.assert_not_called()
            self.assertEqual(send(server.secret),200)
            launch.assert_called_once_with('https://letsencrypt.org/repository/#let-s-encrypt-subscriber-agreement',new=2)

    def test_certificate_support_distinguishes_staged_and_active_packages(self):
        acme = self.acme
        booted = {'booted':True,'requested-packages':[]}
        staged = {'booted':False,'staged':True,'requested-packages':['lego']}
        executables = {'rpm-ostree':'/usr/bin/rpm-ostree'}

        def commands(deployments):
            output = json.dumps({'deployments':deployments})
            return subprocess.CompletedProcess(['rpm-ostree','status','--json'],0,stdout=output)

        with patch.object(acme.shutil,'which',side_effect=executables.get), \
             patch.object(acme.subprocess,'run',return_value=commands([booted,staged])) as run:
            missing = acme.status()
            self.assertEqual((missing['state'],missing['available']),('missing',False))
            run.return_value = commands([staged,booted])
            pending = acme.status()
            self.assertEqual((pending['state'],pending['available']),('restart',False))
            self.assertIn('Restart Bazzite',pending['message'])
            with patch.object(acme.access,'addon_installed',return_value=True), \
                 self.assertRaisesRegex(ValueError,'Restart Bazzite'):
                self.manager.manager_remote.start_remote_setup({'provider':'duckdns','hostname':'fixture.duckdns.org',
                                                 'token':'fixture-api-token-123','confirmed':True})

            executables['lego'] = '/usr/bin/lego'
            run.reset_mock()
            run.return_value = subprocess.CompletedProcess(['lego','--version'],0,stdout='lego version v5.5.1')
            active = acme.status()
            self.assertEqual((active['state'],active['available']),('ready',True))
            self.assertEqual(run.call_args_list[0].args[0],['/usr/bin/lego','--version'])
            self.assertEqual(run.call_args.args[0],['rpm-ostree','status','--json'])

            run.side_effect = [subprocess.CompletedProcess([],0,stdout='lego version v4.35.2'),commands([booted])]
            unsupported = acme.status()
            self.assertEqual((unsupported['state'],unsupported['available']),('update',False))

    def test_automatic_certificate_is_verified_private_and_preserved_on_update(self):
        access, acme = self.access, self.acme
        host, token = 'pc.example.net','fixture-api-token-123'
        fixture_dir = Path.home()
        cert, key = fixture_dir/'tls-test.pem', fixture_dir/'tls-test.key'
        certificate_command = ['openssl','req','-x509','-newkey','rsa:2048','-nodes',
                               '-keyout',str(key),'-out',str(cert),'-days','1',
                               '-subj','/CN='+host,'-addext','subjectAltName=DNS:'+host]
        subprocess.run(certificate_command,check=True,capture_output=True)
        real_run = subprocess.run
        directory = acme.profile_dir('cloudflare',host)
        calls = []

        def fake_resolver(args, **opts):
            if args[0] != '/bin/mock-lego':
                return real_run(args,**opts)
            self.assertEqual(args[1],'--version')
            return subprocess.CompletedProcess(args,0,stdout='lego version v5.5.1 linux/amd64')

        def fake_issue(args, env, _directory, _progress):
            self.assertEqual(args[1],'run')
            self.assertIn(host,args)
            self.assertEqual(args[args.index('--http-timeout')+1],str(acme.HTTP_TIMEOUT))
            secret = Path(env['CF_DNS_API_TOKEN_FILE'])
            calls.append(secret)
            self.assertNotIn(token,' '.join(args))
            self.assertNotIn(token,env.values())
            self.assertEqual(secret.read_text(),token)
            self.assertEqual(secret.stat().st_mode & 0o777,0o600)
            files = directory/'lego/certificates'
            files.mkdir(exist_ok=True)
            (files/(host+'.crt')).write_bytes(cert.read_bytes())
            (files/(host+'.key')).write_bytes(key.read_bytes())
            (files/(host+'.json')).write_text('{}')

        with patch.dict(os.environ,{'SSL_CERT_FILE':str(cert),'CF_DNS_API_TOKEN':'ignore-other-token'}), \
             patch.object(acme.shutil,'which',return_value='/bin/mock-lego'), \
             patch.object(subprocess,'run',side_effect=fake_resolver), \
             patch.object(acme,'_run_lego',side_effect=fake_issue):
            pem = acme.provision('cloudflare',host,token)
        self.assertEqual(len(calls),1)
        self.assertFalse(calls[0].exists())
        self.assertEqual(pem.stat().st_mode & 0o777,0o600)
        self.assertEqual(pem.read_bytes(),cert.read_bytes()+key.read_bytes())
        self.assertEqual((directory/'dns-token').read_text(),token)
        self.assertEqual((directory/'dns-token').stat().st_mode & 0o777,0o600)

        managed = {**self.config,'endpoint':f'https://{host}:8766',
                   'acmeProvider':'cloudflare','certificate':str(pem),'key':str(pem)}
        access.save_connections({'https':managed})
        old_pem = pem.read_bytes()
        subprocess.run(certificate_command,check=True,capture_output=True)
        with patch.dict(os.environ,{'SSL_CERT_FILE':str(cert)}), \
             patch.object(acme.shutil,'which',return_value='/bin/mock-lego'), \
             patch.object(subprocess,'run',side_effect=fake_resolver), \
             patch.object(acme,'_run_lego',side_effect=fake_issue):
            self.assertTrue(acme.renew(managed))
        self.assertEqual(calls[-1],directory/'dns-token')
        self.assertNotEqual(pem.read_bytes(),old_pem)
        self.assertEqual(pem.read_bytes(),cert.read_bytes()+key.read_bytes())

        bundled = self.payload/'BCM-Remote'
        with patch.object(access,'import_addon_tls') as manual:
            self.assertTrue(access.install_addon(bundled))
        manual.assert_not_called()
        self.assertEqual(access.connection('https'),managed)

    def test_acme_progress_and_provider_error_never_expose_credential(self):
        acme = self.acme
        token = 'fixture-token-kept-out-of-status'
        output = ("dns01: preparing to solve the challenge.\n"
                  "dns01: cleaning DNS-01 challenge.\n"
                  "DuckDNS returned result (KO) at https://www.duckdns.org/update?token=" + token)
        messages = []
        args = [sys.executable,'-c','import sys; sys.stderr.write(sys.argv[1]); sys.exit(1)',output]
        with self.assertRaisesRegex(acme.SetupError,'token belongs to this DuckDNS subdomain') as error:
            acme._run_lego(args,dict(os.environ),Path.home(),messages.append)
        self.assertEqual(messages,[acme.CONTACTING,acme.PUBLISHING])
        self.assertNotIn(token,str(error.exception))

    def test_acme_timeout_reports_the_dns_stage_and_releases_the_process(self):
        acme = self.acme
        directory = Path.home()/'acme'
        directory.mkdir()
        script = ("import subprocess, sys, time; "
                  "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
                  "open('pid','w').write(str(child.pid)); "
                  "print('dns01: waiting for record propagation',flush=True); time.sleep(30)")
        with patch.object(acme,'REQUEST_TIMEOUT',.5), self.assertRaisesRegex(acme.SetupError,'did not propagate'):
            acme._run_lego([sys.executable,'-c',script],dict(os.environ),directory,None)
        self.assertGreater(self.access.read(directory/'interrupted.json',{})['until'],time.time())
        pid = (directory/'pid').read_text()
        status = Path('/proc')/pid/'status'
        for _ in range(50):
            try:
                if '\nState:\tZ' in status.read_text():
                    break
            except FileNotFoundError:
                break
            time.sleep(.02)
        else:
            self.fail('Certificate request left its child running')

    def test_acme_phase_timeout_and_retry_after(self):
        acme = self.acme
        directory = Path.home()/'acme'
        directory.mkdir()
        command = [sys.executable,'-c',
                   "import time; print('dns01: preparing to solve the challenge.',flush=True); time.sleep(30)"]
        with patch.dict(acme.PHASE_TIMEOUTS,{acme.PUBLISHING:.2}), \
                self.assertRaisesRegex(acme.SetupError,'DNS provider did not respond'):
            acme._run_lego(command,dict(os.environ),directory,None)
        with patch.object(acme,'_lego_supported',return_value=True), patch.object(acme,'_run_lego') as run:
            with self.assertRaisesRegex(acme.SetupError,'interrupted certificate order'):
                acme._lego_certificate('lego','duckdns','test.duckdns.org',directory,directory/'token')
            run.assert_not_called()
        command[-1] = "import sys; print('rateLimited\\nRetry-After: 500'); sys.exit(1)"
        with self.assertRaisesRegex(acme.SetupError,'request limit'):
            acme._run_lego(command,dict(os.environ),directory,None)
        self.assertGreater(self.access.read(directory/'retry-after.json',{})['until'],time.time()+495)
        command[-1] = "import sys; print('urn:ietf:params:acme:error:unauthorized'); sys.exit(1)"
        with self.assertRaisesRegex(acme.SetupError,'could not verify the DNS'):
            acme._run_lego(command,dict(os.environ),directory,None)


    def test_full_uninstall_removes_bundled_app_tls_copies_and_pairing_state(self):
        reset = importlib.import_module('reset_tool')
        self.enterContext(patch.object(reset.release_manager,'timer_state',return_value=False))
        home = Path.home()
        user_config = home/'.config/bazzite-companion-manager'
        data_dir = self.access.app_directory()
        permanent = home/'.local/opt/bazzite-companion-manager/Bazzite-Companion-Manager.pyz'
        unit = home/'.config/systemd/user/bcm-remote.service'
        for path in (data_dir/'index.html',user_config/'remote-devices.json',
                     user_config/'remote-acme/cloudflare/pc.example.net/dns-token',
                     user_config/'lan-http-component',
                     user_config/'remote-tls/imported/privkey.pem',user_config/'remote-last-backup.json',
                     home/'.cache/bazzite-companion-manager/payload/web',unit,permanent):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()
        unit.write_text('[Unit]\nDescription=Bazzite Companion Manager - BCM Remote\n[Service]\nExecStart=/usr/bin/python3 "%h/.local/share/bazzite-companion-manager/backend/remote_server.py"\n')
        with ZipFile(permanent, 'w') as archive:
            archive.writestr('release.json',json.dumps({'app_id':reset.APP_ID}))
        original = home/'untouched-original-key.pem'
        original.touch()
        reset.host_dependencies.write(home,{'packages':['lego']})
        with patch.object(reset,'admin_removals',return_value=[]), \
             patch.object(reset,'execute',return_value=True) as command, \
             patch.object(reset.wake_on_controller,'cleanup'), \
             patch.object(reset.controller_bt_audio,'cleanup'), \
             patch.object(reset.host_dependencies,'remove') as external:
            with patch.object(reset,'remaining_managed_units',return_value=[]):
                self.assertEqual(reset.apply('complete',home,'example'),0)
                self.assertEqual(reset.apply('complete',home,'example'),0)
        external.assert_not_called()
        command.assert_any_call('systemctl','--user','disable','--now',unit.name)
        for path in (data_dir,user_config,permanent,unit,home/'.cache/bazzite-companion-manager'):
            self.assertFalse(path.exists(),path)
        self.assertTrue(original.is_file())
        self.assertTrue(reset.host_dependencies.ledger_path(home).exists())

    def test_standard_uninstall_keeps_user_configuration_and_certificate(self):
        reset = importlib.import_module('reset_tool')
        self.enterContext(patch.object(reset.release_manager,'timer_state',return_value=False))
        home = Path.home()
        config = home/'.config/bazzite-companion-manager'
        data = home/'.local/share/bazzite-companion-manager'
        saved = (config/'remote-acme/certificate.pem',data/'actions/imported.sh')
        runtime = data/'remote-app/index.html'
        for path in (*saved,runtime):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('fixture')
        with patch.object(reset,'admin_removals',return_value=[]), \
             patch.object(reset,'execute',return_value=True), \
             patch.object(reset.wake_on_controller,'cleanup'), \
             patch.object(reset.controller_bt_audio,'cleanup'):
            self.assertEqual(reset.apply('uninstall',home,'example'),0)
            self.assertEqual(reset.apply('uninstall',home,'example'),0)
        self.assertTrue(all(path.is_file() for path in saved))
        self.assertFalse(runtime.exists())

    def test_rate_limit_retry_after_and_certificate_reuse(self):
        acme = self.acme
        now = 1760000000
        self.assertEqual(acme._retry_after(['rateLimited','Retry-After: 500'],now),now+500)
        self.assertGreater(acme._retry_after(['rateLimited, retry after 2030-01-02 12:00:00 UTC.'],now),now)
        with patch.object(acme,'_valid_certificate',return_value=True), \
             patch.object(acme,'_lego_certificate') as issue:
            self.assertEqual(acme.provision('cloudflare','pc.example.net','fixture-token'),
                             acme.profile_dir('cloudflare','pc.example.net')/'server.pem')
            issue.assert_not_called()

    def test_dns_cleanup_restores_only_an_unchanged_owned_record(self):
        dns = self.acme.remote_dns
        prior = {'id':'fixture','address':'192.168.10.1','proxied':True}
        current = {'id':'fixture','address':'192.168.10.2','proxied':False}
        with patch.object(dns,'_json'), patch('builtins.print'):
            writes, deletes = [], []
            def write(value,existing):
                writes.append((value,existing))
                return {**value,'id':'fixture'}
            record = dns._reconcile_record(prior,current['address'],None,write=write,delete=deletes.append)
            self.assertEqual(record,{'previous':prior,'applied':current})
            dns._reconcile_record({**current,'address':'192.168.10.3'},None,record,write=write,delete=deletes.append)
            self.assertEqual(len(writes),1)
            dns._reconcile_record(current,None,record,write=write,delete=deletes.append)
            self.assertEqual(writes[-1],(prior,current))
            dns._reconcile_record(current,None,{'previous':None,'applied':current},write=write,delete=deletes.append)
            self.assertEqual(deletes,[current])

    def test_staged_uninstaller_contains_the_streaming_import_chain(self):
        with tempfile.TemporaryDirectory() as work:
            staged = Path(work)
            self.manager.manager_install.stage_cleanup_modules(staged)
            script = (
                'import sys; sys.path.insert(0,sys.argv[1]); '
                'import remote_streaming, remote_tailscale; '
                'assert remote_streaming.remote_layout.discovery.__file__.startswith(sys.argv[1])'
            )
            result = subprocess.run([sys.executable,'-I','-c',script,str(staged)],
                                    text=True,capture_output=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_external_failure_leaves_retry_ledger_but_removes_app_data(self):
        reset = importlib.import_module('reset_tool')
        self.enterContext(patch.object(reset.release_manager,'timer_state',return_value=False))
        home = Path.home()
        data = home/'.local/share/bazzite-companion-manager'
        data.mkdir(parents=True,exist_ok=True)
        reset.host_dependencies.write(home,{'packages':['lego']})
        with (patch.object(reset,'admin_removals',return_value=[]),
              patch.object(reset,'execute',return_value=True),
              patch.object(reset.wake_on_controller,'cleanup'),
              patch.object(reset.controller_bt_audio,'cleanup'),
              patch.object(reset.host_dependencies,'remove',side_effect=ValueError('External removal failed')) as external):
            with patch.object(reset,'remaining_managed_units',return_value=[]):
                self.assertEqual(reset.apply('complete',home,'example',dependencies={}),1)
        external.assert_called_once()
        self.assertFalse(data.exists())
        self.assertTrue(reset.host_dependencies.ledger_path(home).is_file())

    def test_clipboard_and_operational_scope_uses_fixed_interfaces(self):
        port = self.start_https()
        for name in ('clipboard-ssh','clipboard_bridge.py','power-ssh'):
            (self.manager.core.BIN/name).touch()
        auth, _ = self.pair(port,clipboard=True,control=True)
        with patch.object(self.backend,'clipboard',return_value={'text':'Über\nhttps://example.test'}) as bridge:
            reply = self.send(port,'clipboard',{'operation':'read'},auth=auth)
            self.assertEqual(reply[:2],(200,{'text':'Über\nhttps://example.test'}))
            bridge.assert_called_once_with({'operation':'read'})
        action = {'id':'power-fixture','component':'power','runnable':True,'custom':False,'confirm':'EXECUTE'}
        with patch.object(self.sync,'catalog',return_value={'groups':[{'entries':[action]}]}), \
             patch.object(self.manager.manager_catalog,'run_test_action',return_value={'message':'simulated'}) as runner:
            self.assertEqual(self.send(port,'action',{'action':action['id']},auth=auth)[0],422)
            self.assertEqual(self.send(port,'action',{'action':'unknown'},auth=auth)[0],403)
            runner.assert_not_called()
            self.assertEqual(self.send(port,'action',{'action':action['id'],'confirmation':'EXECUTE'},auth=auth)[0],200)
            runner.assert_called_once()

    def test_rate_limits_isolate_peers_and_cover_remote_input_websocket(self):
        import base64
        server = self.backend.RemoteServer(self.config)
        self.addCleanup(server.server_close)
        for _ in range(40):
            self.assertTrue(server.rate('auth', 40, 60, '192.168.1.10'))
        self.assertFalse(server.rate('auth', 40, 60, '192.168.1.10'))
        # A second peer on the LAN must not be locked out by the first peer.
        self.assertTrue(server.rate('auth', 40, 60, '192.168.1.11'))

        port = self.start_https()
        key = base64.b64encode(b'0123456789abcdef').decode('ascii')
        ws_headers = {
            'Upgrade': 'websocket',
            'Connection': 'Upgrade',
            'Sec-WebSocket-Version': '13',
            'Sec-WebSocket-Key': key,
            'Sec-WebSocket-Protocol': 'bcm-remote-input-v1, bcm-auth.' + ('0' * 32) + '.' + ('A' * 43),
        }
        for attempt in range(41):
            code, _, _ = self.send(port, 'remote-input-socket', origin='https://app.example.test', **ws_headers)
            expected = 403 if attempt < 40 else 429
            self.assertEqual(code, expected)

    def test_static_cache_headers_immutable_only_for_versioned_assets(self):
        port = self.start_https()
        self.config.update(staticDirectory=str(self.payload / 'BCM-Remote'))
        self.access.save_connections({'https': self.config})
        def fetch(path):
            code, _, headers = self.send(port, path, origin=None, raw_response=True)
            return code, headers['Cache-Control']
        self.assertEqual(fetch('/app.js?b=0123456789abcdef'), (200, 'public, max-age=31536000, immutable'))
        self.assertEqual(fetch('/app.js'), (200, 'no-store'))
        self.assertEqual(fetch('/index.html?b=0123456789abcdef'), (200, 'no-store'))
        self.assertEqual(fetch('/sw.js?b=0123456789abcdef'), (200, 'no-store'))
        previous = '2.0.0' if release_manager.CHANNEL == 'experimental' else '2.0.0-experimental.2'
        receipt = self.manager.core.BIN.parent/'backend/channel-switch.json'
        receipt.parent.mkdir(exist_ok=True)
        for old in (current_version(), previous):
            receipt.write_text(json.dumps({'from':old, 'to':current_version()}))
            _, _, headers = self.send(port,'/index.html',origin=None,raw_response=True)
            self.assertEqual(headers.get('X-BCM-Switch-From'), previous if old==previous else None)

    def test_https_manage_dns_uses_netlink_without_overlapping_refreshes(self):
        runtime = self.backend.Listeners()
        self.addCleanup(runtime.close)
        real_monotonic = time.monotonic
        started = threading.Event()
        release = threading.Event()
        calls = []
        def slow_refresh(cfg):
            calls.append(cfg)
            started.set()
            release.wait(2)
            return cfg
        https_entry = {'https': {'mode': 'https', 'enabled': True, 'manageDns': True, 'bind': '192.168.1.20'}}
        with (patch.object(runtime, 'network_changed', side_effect=[False, True, True]) as net,
              patch.object(self.backend.time, 'monotonic', side_effect=[10, 12, 14]),
              patch.object(self.backend, 'refresh_address', side_effect=slow_refresh)):
            runtime.refresh_network(https_entry)
            self.assertTrue(started.wait(2))
            # While the first refresh is still in flight, a route event must not spawn a second thread.
            runtime.refresh_network(https_entry)
            self.assertEqual(len(calls), 1)
            release.set()
            deadline = real_monotonic() + 2
            while runtime.dns_refresh_lock.locked() and real_monotonic() < deadline:
                time.sleep(0.01)
            runtime.refresh_network(https_entry)
            deadline = real_monotonic() + 2
            while len(calls) < 2 and real_monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(len(calls), 2)
            self.assertEqual(net.call_count, 3)
        with patch.object(runtime, 'close_route_events') as closer:
            runtime.refresh_network({'https': {'mode': 'https', 'enabled': False, 'manageDns': True}})
            closer.assert_called_once()
            self.assertIsNone(runtime.https_config)

    def test_acme_renewal_uses_wall_clock_records_status_and_surfaces_in_host_info(self):
        port = self.start_https()
        host = 'pc.fixture.org'
        acme_config = {
            **self.config,
            'endpoint': f'https://{host}:{port}',
            'app': f'https://{host}:{port}/',
            'origin': f'https://{host}:{port}',
            'acmeProvider': 'cloudflare',
            'bind': '127.0.0.1',
        }
        self.config.update(acme_config)
        self.access.save_connections({'https': self.config})
        profile = self.acme.profile_dir('cloudflare', host)
        profile.mkdir(parents=True, exist_ok=True)
        clock = [1_700_000_000.0]
        attempts = []
        failed_once = threading.Event()
        done = threading.Event()
        def fake_renew(cfg):
            attempts.append(clock[0])
            if len(attempts) == 1:
                failed_once.set()
                raise self.acme.SetupError('DNS provider unreachable.')
            done.set()
            return True
        with (patch.object(self.backend, 'RENEWAL_INITIAL_DELAY', 0),
              patch.object(self.backend, 'RENEWAL_POLL_SECONDS', 0.01),
              patch.object(self.backend.time, 'time', side_effect=lambda: clock[0]),
              patch.object(self.acme, 'renew', side_effect=fake_renew),
              patch.object(self.access, 'listener', return_value=('127.0.0.1', 0))):
            server = self.backend.start(acme_config)
            try:
                self.assertTrue(failed_once.wait(3))
                deadline = time.monotonic() + 2
                while (self.acme.renewal_status(self.config) or {}).get('outcome') != 'failed' and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertEqual(self.acme.renewal_status(self.config)['outcome'], 'failed')
                clock[0] += self.backend.RENEWAL_RETRY_SECONDS + 10
                self.assertTrue(done.wait(3))
            finally:
                server.shutdown()
                server.server_close()
        self.assertEqual(len(attempts), 2)
        info = self.acme.renewal_status(self.config)
        self.assertTrue(info['automatic'])
        self.assertEqual(info['outcome'], 'renewed')
        self.assertTrue(info['expires'])
        _, authorized = self._device(self.config)
        code, host_info, _ = self.send(port, 'host-info', auth=authorized,
                                       Host=f'{host}:{port}', origin=f'https://{host}:{port}')
        self.assertEqual(code, 200)
        self.assertEqual(host_info['httpsCertificate']['outcome'], 'renewed')
        self.assertTrue(host_info['httpsCertificate']['automatic'])


if __name__ == '__main__':
    unittest.main()
