"""Shared Remote application and independent connection listeners."""
from __future__ import annotations

from collections import deque
from contextlib import ExitStack
import base64
import binascii
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import CookieError, SimpleCookie
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import sys
import socket
import ssl
import subprocess
import threading
import time
import release_manager
from urllib.parse import urlsplit, parse_qs, quote

import bcm_log
import file_transfer as transfers
import config_transaction
import manager_catalog
import manager_components
import manager_core as core
import manager_diagnostics
import manager_displays
import manager_profiles
import manager_wake
import wake_on_lan
from components import FEATURE_FOR_COMPONENT, FEATURES, has_scripts
import remote_access as access
import remote_acme
import remote_media
import remote_integrations as integrations
import remote_push
import remote_tailscale
import remote_streaming as capture
import remote_layout
import remote_input
import remote_sync as sync
import wake_on_controller

PREFIX = '/bcm/v1/'
DOWNLOAD = PREFIX + 'file-download/'
FAVORITES_ACCEPT = 'application/json; bcm-favorites=1'
STATIC = access.STATIC
VERSIONED_STATIC = re.compile(r'^(?:b|v)=[a-f0-9]{16}$')
IMMUTABLE_STATIC_TYPES = ('text/javascript', 'text/css', 'image/png')
MAX_RATE_PEERS = 64
# Long polls hold a request. Leave room for other devices when one is busy.
MAX_REQUESTS = 24
MAX_PEER_REQUESTS = 12
RENEWAL_INITIAL_DELAY = 45
RENEWAL_POLL_SECONDS = 15 * 60
RENEWAL_INTERVAL_SECONDS = 12 * 60 * 60
RENEWAL_RETRY_SECONDS = 30 * 60
ROUTES = {
    'GET': {'status', 'snapshot', 'audio', 'audio-outputs', 'displays', 'connected-displays', 'gamemode-display', 'hdmi-cec', 'devices-wake', 'changes',
            'streaming-displays', 'aliases', 'host-info', 'wake-on-lan', 'files', 'catalog', 'sleep-timer'},
    'POST': {'pc-status','automation','notifications','integrations','pair', 'sync', 'action', 'clipboard', 'apply-display', 'custom-details', 'select-audio-output', 'select-microphone', 'select-display', 'gamemode-display', 'hdmi-cec', 'device-action',
             'streaming-start', 'streaming-refresh', 'streaming-stop', 'streaming-layout', 'streaming-recover', 'streaming-keep-layout', 'streaming-text', 'streaming-qam', 'aliases-update', 'profile-exchange',
             'file-upload', 'file-ticket', 'file-decline', 'diagnostics', 'action-preview', 'display-preview', 'display-audio-test','keyboard-defaults','sleep-timer','media'},
}
# Scope needed before a route looks at its input. Other routes check their own.
ROUTE_SCOPES = {
    **dict.fromkeys(('snapshot','sync','displays','audio-outputs','connected-displays','gamemode-display','devices-wake','device-action'),'configuration'),
    **dict.fromkeys(('media','audio','select-audio-output','select-microphone','select-display','apply-display',
                     'display-preview','display-audio-test','sleep-timer'),'control'),
    'clipboard': 'clipboard',
    **dict.fromkeys(('files','file-upload','file-ticket','file-decline'),transfers.SCOPE),
}
ROUTE_PROVIDERS = {
    'media': ('audio',), 'audio': ('audio',), 'audio-outputs': ('audio','displays'),
    'select-audio-output': ('audio','displays'),
    'select-microphone': ('audio',),
    'displays': ('displays',), 'connected-displays': ('displays',),
    'gamemode-display': ('displays',), 'hdmi-cec': ('displays',),
    'select-display': ('displays',), 'apply-display': ('displays',),
    'display-preview': ('displays',), 'display-audio-test': ('displays',),
    'sleep-timer': ('power',),
}
ROUTE_FEATURES = {
    'sleep-timer':'power',
    'clipboard':'remote-clipboard','files':'file-transfer','file-upload':'file-transfer',
    'file-ticket':'file-transfer','file-decline':'file-transfer',
    'streaming-displays':'remote-streaming','streaming-start':'remote-streaming',
    'streaming-refresh':'remote-streaming','streaming-stop':'remote-streaming','streaming-layout':'remote-streaming',
    'streaming-recover':'remote-streaming','streaming-keep-layout':'remote-streaming','streaming-text':'remote-streaming','streaming-qam':'remote-streaming',
    'media':'system-audio','audio':'system-audio','select-audio-output':'system-audio','select-microphone':'system-audio',
    'displays':'display-hdr','connected-displays':'display-hdr','gamemode-display':'display-hdr','hdmi-cec':'display-hdr','select-display':'display-hdr',
    'apply-display':'display-hdr','display-preview':'display-hdr','display-audio-test':'display-hdr',
}


def action_entry(action, scopes):
    entry = next((entry for group in sync.catalog()['groups'] for entry in group['entries']
                  if entry['id'] == action and entry['runnable']), None)
    if entry is None or 'control' not in scopes or (entry['custom'] and 'custom' not in scopes):
        raise PermissionError
    component = entry['component']
    if component == 'clipboard':
        if 'clipboard' not in scopes:
            raise PermissionError
        component = 'remote-clipboard'
    if not manager_components.component_enabled(component):
        raise PermissionError
    return entry


def media_enabled():
    return manager_components.component_enabled('system-audio', {'audio':has_scripts(core.BIN,'audio')})


def component_enablement(components):
    import component_state

    disabled = set(component_state.read(core.HOME)['disabled'])
    return {key:manager_components.component_enabled(key, components, disabled)
            for key in (*FEATURES, *FEATURE_FOR_COMPONENT)}


def scoped_groups(scopes, groups):
    """Expose commands only to devices authorized to use their kind of action."""
    import component_state

    installed = manager_components.installed_components()
    disabled = set(component_state.read(core.HOME)['disabled'])
    availability = {}

    def available(component):
        if component not in availability:
            feature = 'remote-clipboard' if component == 'clipboard' else component
            availability[component] = manager_components.component_enabled(feature,installed,disabled)
        return availability[component]

    for group in groups:
        entries = [action for action in group['entries']
                   if (not action['custom'] or 'custom' in scopes)
                   and ('clipboard' if action['component'] == 'clipboard' else 'control') in scopes
                   and available(action['component'])]
        if entries:
            yield {**group, 'entries': entries}


class RemoteApplication:
    def __init__(self):
        self.streaming = capture.Sessions({},manager_displays.connected_displays,remote_layout.Layout(core.SCREENS,capture.session_kind))
        self.attempts = {'pair':{},'auth':{},'automation':{},'management':{},'push':{},'companion':{}}
        self.slots = threading.BoundedSemaphore(MAX_REQUESTS)
        self.peers = {}
        self.peer_lock = threading.Lock()
        self.action_gate = threading.BoundedSemaphore(1)
        self.session_lock = threading.Lock()
        self.transfers = transfers.Transfers()
        self.transfer_slots = threading.BoundedSemaphore(3)
        self.input_slot = threading.BoundedSemaphore(1)
        self.download_tickets = {}
        import desktop_tools
        self.visits = desktop_tools.Connections()
        try:
            self.changes = sync.ConfigurationChanges()
            self.streaming.changed = self.changes.streaming_changed
        except OSError:
            self.changes = None
        try:
            self.media = remote_media.Media(self.changes, media_audio)
        except Exception:
            if self.changes is not None:
                self.changes.close()
            raise

    def close(self):
        with ExitStack() as cleanup:
            if self.changes is not None:
                cleanup.callback(self.changes.close)
                self.changes = None
            cleanup.callback(self.streaming.close)
            cleanup.callback(self.media.close)


class RemoteServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    request_queue_size = 16
    allow_reuse_address = True

    def __init__(self, config, application=None):
        self.config = config
        kind = access.mode(config)
        if kind not in ('http','https','tailscale') or urlsplit(config['endpoint']).scheme != (
                'http' if kind == 'http' else 'https'):
            raise ValueError('The Remote connection mode and address do not match.')
        self.tls = access.tls_context(config) if kind == 'https' else None
        self.finished = threading.Event()
        self.application = None
        self.owns_application = application is None
        # socketserver can call server_close() before the listener has started.
        super().__init__(access.listener(config), RemoteHandler)
        if application is None:
            try:
                application = RemoteApplication()
            except Exception:
                self.server_close()
                raise
        self.application = application
        self.streaming = application.streaming
        self.changes = application.changes
        self.attempts = application.attempts
        self.slots = application.slots
        self.action_gate = application.action_gate
        self.session_lock = application.session_lock

    def server_close(self):
        self.finished.set()
        try:
            if self.application is not None:
                if self.owns_application:
                    self.application.close()
                else:
                    self.streaming.end(remote=self.config)
        finally:
            super().server_close()

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(8)
            if self.tls is None:
                self.finish_request(request, client_address)
            else:
                with self.tls.wrap_socket(request, server_side=True) as secure:
                    self.finish_request(secure, client_address)
        except (OSError, ssl.SSLError):
            pass
        except Exception:
            self.handle_error(request, client_address)
        finally:
            try:
                self.shutdown_request(request)
            except OSError as error:
                bcm_log.record('remote-api', 'request-close-failed', error)
            finally:
                self.release_peer(client_address[0])
                self.slots.release()

    def handle_error(self, request, client_address):
        bcm_log.record('remote-api', 'request-failed', sys.exc_info()[1])

    def acquire_peer(self, address):
        # Tailscale Serve proxies every device through loopback.
        if address == '127.0.0.1':
            return True
        with self.application.peer_lock:
            active = self.application.peers.get(address, 0)
            if active >= MAX_PEER_REQUESTS:
                return False
            self.application.peers[address] = active + 1
            return True

    def release_peer(self, address):
        if address == '127.0.0.1':
            return
        with self.application.peer_lock:
            active = self.application.peers.get(address, 0) - 1
            if active > 0:
                self.application.peers[address] = active
            else:
                self.application.peers.pop(address, None)

    def process_request(self,request,client_address):
        config = self.config
        kind = access.mode(config)
        if ((kind == 'http' and not access.same_lan(config, client_address[0]))
                or (kind == 'tailscale' and client_address[0] != '127.0.0.1')
                or not self.slots.acquire(blocking=False)):
            self.shutdown_request(request)
            return
        if not self.acquire_peer(client_address[0]):
            self.slots.release()
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except Exception:
            self.release_peer(client_address[0])
            self.slots.release()
            raise

    def rate(self, key, limit, seconds, peer=None):
        with self.session_lock:
            now = time.monotonic()
            buckets = self.attempts[key]
            if isinstance(buckets, deque):
                buckets = self.attempts[key] = {'': buckets}
            for name in tuple(buckets):
                entries = buckets[name]
                while entries and now - entries[0] >= seconds:
                    entries.popleft()
                if not entries and name:
                    del buckets[name]
            if peer is None:
                bucket = buckets.setdefault('', deque())
                if len(bucket) >= limit:
                    return False
                bucket.append(now)
                return True
            if sum(len(entries) for entries in buckets.values()) >= limit * 4:
                return False
            tag = str(peer)[:64]
            bucket = buckets.get(tag)
            if bucket is None:
                while len(buckets) >= MAX_RATE_PEERS:
                    oldest = min(buckets, key=lambda name: buckets[name][0] if buckets[name] else 0)
                    del buckets[oldest]
                bucket = buckets[tag] = deque()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True


def audio_read(*args):
    result = core.script_check(args, 3)
    return result['output'].strip() if result['code'] == 0 else None


def output_levels():
    return {'volume': audio_read('pactl', 'get-sink-volume', '@DEFAULT_SINK@'),
            'mute': audio_read('pactl', 'get-sink-mute', '@DEFAULT_SINK@')}


def media_audio(action=None, value=None):
    if action:
        if action == 'SystemVolume' and remote_media.number(value) and value <= 1:
            args = ['volume-set', str(round(value * 100))]
        elif action == 'SystemMute':
            args = ['volume-mute']
        else:
            raise ValueError('Invalid audio control')
        result = core.script_check([str(core.BIN/'audio-control'), *args], 5)
        if result['code']:
            raise ValueError('System audio control failed')
        return
    output = output_levels()
    levels = re.findall(r'(\d+)%', output['volume'] or '')
    if levels and output['mute'] in ('Mute: yes','Mute: no'):
        return {'volume':max(map(int,levels))/100, 'muted':output['mute'] == 'Mute: yes'}
    return None


def audio():
    inventory = manager_displays.screen_audio_outputs()
    microphones = core.DISPLAY_AUDIO.microphone_inventory()
    source = audio_read('pactl', 'get-default-source')
    return {'selection': manager_displays.audio_choices(inventory, microphones, source), 'output': audio_read('pactl', 'get-default-sink'), **output_levels(),
            'inventory': inventory, 'microphones': microphones, 'microphone': source,
            'micMute': audio_read('pactl', 'get-source-mute', '@DEFAULT_SOURCE@'),
            'media': audio_read('playerctl', 'status')}


class ActionBusy(Exception):
    payload = {'error':'Another action is running. Wait for it to finish.', 'code':'action_busy'}


class ClipboardError(ValueError):
    pass


_clipboard_lock = threading.Lock()


def clipboard(data, *, plain=False):
    command = core.BIN / 'clipboard-ssh'
    if not has_scripts(core.BIN,'clipboard'):
        raise ClipboardError('Install the Clipboard component in the Manager.')
    operation = data.get('operation')
    read = operation == 'read' or (operation == 'copy-selection-read' and not plain)
    direct = {'copy-selection': ('--copy','Copy requested on the PC.'),
              'paste-pc': ('--paste','Paste requested on the PC.'),
              'probe': ('--probe','The PC clipboard is available.')}.get(operation) if isinstance(operation,str) and not plain else None
    encoded = b''
    if plain and operation == 'live-edits':
        edits = data.get('edits')
        if not isinstance(edits,list) or not 1 <= len(edits) <= 32:
            raise ClipboardError('Invalid remote keyboard batch.')
        try:
            encoded = json.dumps(edits,ensure_ascii=False,allow_nan=False).encode('utf-8')
        except (UnicodeEncodeError,ValueError) as error:
            raise ClipboardError('Invalid remote keyboard input.') from error
        if len(encoded) > 65536:
            raise ClipboardError('The remote keyboard batch is too large.')
    elif not read and direct is None:
        if operation not in ('insert', 'insert-plain', 'type', 'send', 'paste'):
            raise ClipboardError('Unknown clipboard operation.')
        value = data.get('text')
        if not isinstance(value, str) or not value or chr(0) in value:
            raise ClipboardError('Enter plain text to send.')
        try:
            encoded = value.encode('utf-8')
        except UnicodeEncodeError as error:
            raise ClipboardError('The text contains invalid Unicode.') from error
        if len(encoded) > 32768:
            raise ClipboardError('Send up to 32 KiB of plain text at a time.')
    # The web unit isolates /tmp and cannot acquire the ydotool group through
    # sg. Run the fixed SSH command in the user's service manager. Keep its
    # clipboard owner alive after the command exits, as in an SSH session.
    argv = ['systemd-run', '--user', '--pipe', '--wait', '--collect', '--quiet',
            '-p', 'RuntimeMaxSec=25s', '-p', 'KillMode=process', '--', str(command)]
    failure = ('Could not read the active PC clipboard. Copy plain text on the PC and try again.' if read else
               'The PC did not confirm text insertion. Check the Clipboard component and the active text field.')
    if operation == 'copy-selection-read':
        failure = 'Could not verify newly copied PC text. Select supported text and try again.'
    if direct:
        failure = 'The PC did not complete the clipboard action.'
    try:
        if direct:
            option = [direct[0]]
        elif read:
            option = ['--copy-read' if operation == 'copy-selection-read' else '--read']
        elif operation == 'live-edits':
            option = ['--live-edits']
        else:
            option = ['--plain'] if plain or operation == 'insert-plain' else []
        if not _clipboard_lock.acquire(timeout=3):
            raise ClipboardError('Another clipboard operation is still in progress.')
        try:
            result = subprocess.run(argv + option, input=encoded,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=27)
        finally:
            _clipboard_lock.release()
        if result.returncode == 0:
            return {'text': result.stdout.decode('utf-8')} if read else {
                'message': direct[1] if direct else 'Text sent to the focused field.'}
    except (OSError, UnicodeDecodeError, subprocess.TimeoutExpired) as error:
        raise ClipboardError(failure) from error
    raise ClipboardError(failure)


def start_registered(argv):
    import automation
    return automation.start_registered(argv)


def run_action(data, scopes):
    action = data.get('action')
    entry = action_entry(action,scopes)
    if entry['confirm'] and data.get('confirmation') != entry['confirm']:
        raise ValueError('Explicit confirmation required')
    result = manager_catalog.run_test_action(action, '', True, data.get('confirmation'),
                                             registered=start_registered)
    return {'message': result['message']} if entry['custom'] else result


class RemoteHandler(BaseHTTPRequestHandler):
    server_version = 'BazziteCompanionRemote'
    timeout = 8

    def log_message(self, fmt, *args):
        pass

    def send(self, code, payload=b'', mime='application/json; charset=utf-8', extra=None, *, embedded=False):
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(payload)))
        if not extra or not any(key.lower() == 'cache-control' for key in extra):
            self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'SAMEORIGIN' if embedded else 'DENY')
        if embedded:
            self.send_header('Permissions-Policy', 'camera=(), microphone=()')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Vary', 'Origin')
        origin = self.headers.get('Origin')
        if origin == self.server.config['origin']:
            self.send_header('Access-Control-Allow-Origin', origin)
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()
        if payload and self.command != 'HEAD':
            self.wfile.write(payload)

    def host_allowed(self):
        config = self.server.config
        hosts = self.headers.get_all('Host') or []
        if len(hosts) != 1:
            return False
        kind = access.mode(config)
        if kind == 'tailscale':
            peers = self.headers.get_all('X-Forwarded-For') or []
            if (self.client_address[0] != '127.0.0.1' or self.headers.get_all('X-Forwarded-Proto') != ['https']
                    or self.headers.get_all('Tailscale-Funnel-Request')
                    or len(peers) != 1 or not access.tail_peer(peers[0])):
                return False
        port = urlsplit(config['endpoint']).port
        if kind == 'http' and hosts[0].lower() in [f'{name}:{port}' for name in config.get('aliases', ())]:
            return True
        return hosts[0] == urlsplit(config['endpoint']).netloc

    def request_origin(self):
        if access.mode(self.server.config) == 'http':
            return 'http://' + self.headers['Host']
        return self.server.config['origin']

    def media_peer(self):
        config = self.server.config
        if access.mode(config) == 'tailscale':
            peers = self.headers.get_all('X-Forwarded-For') or []
            return remote_tailscale.peer_ipv4(peers[0]) if len(peers) == 1 else ''
        return self.client_address[0]

    def rate_peer(self):
        return self.media_peer() or self.client_address[0]

    def request_origin_allowed(self):
        origin = self.headers.get_all('Origin') or []
        if origin == [self.request_origin()]:
            return True
        return not origin and self.server.config['origin'] == self.server.config['endpoint'] and self.command == 'GET'

    def do_OPTIONS(self):
        if self.path.startswith(capture.PREFIX):
            return self.streaming_proxy()
        if access.mode(self.server.config) in ('http','tailscale'):
            return self.send(403, {'error': 'Cross-origin access is unavailable in this connection mode'})
        method = self.headers.get('Access-Control-Request-Method')
        headers = {h.strip().lower() for h in self.headers.get('Access-Control-Request-Headers', '').split(',')}
        route = urlsplit(self.path).path.removeprefix(PREFIX)
        if (not self.host_allowed() or not self.request_origin_allowed() or not self.path.startswith(PREFIX) or
                route not in ROUTES.get(method, ()) or not headers <= {'authorization', 'content-type', 'x-bcm-remote'} or
                'x-bcm-remote' not in headers):
            return self.send(403, {'error': 'Request denied'})
        self.send(204, extra={'Access-Control-Allow-Methods': method, 'Access-Control-Max-Age': '300',
                              'Access-Control-Allow-Headers': 'Authorization, Content-Type, X-BCM-Remote'})

    def content(self):
        sizes = self.headers.get_all('Content-Length') or []
        if (self.headers.get('Transfer-Encoding') or len(sizes) != 1 or not re.fullmatch(r'[0-9]{1,6}', sizes[0]) or
                not 2 <= int(sizes[0]) <= 512_000 or
                self.headers.get('Content-Type', '').split(';')[0] != 'application/json'):
            raise ValueError('Bounded JSON body required')
        def reject_nonfinite(value):
            raise ValueError('Non-finite JSON values are not accepted')
        data = json.loads(self.rfile.read(int(sizes[0])).decode('utf-8'), parse_constant=reject_nonfinite)
        if not isinstance(data, dict):
            raise ValueError('JSON object required')
        return data

    def do_GET(self):
        if self.path == PREFIX + 'remote-input-socket':
            return self.remote_input_socket()
        if self.path.startswith(DOWNLOAD):
            return self.file_download()
        if self.path.startswith(capture.PREFIX):
            return self.streaming_proxy()
        if self.path.startswith(PREFIX):
            return self.dispatch()
        return self.static_resource()

    def do_HEAD(self):
        # Only the public application shell supports installation probes.
        return self.static_resource()

    def static_resource(self):
        if not self.host_allowed():
            return self.send(403, {'error': 'Request denied'})
        config = self.server.config
        if not access.active_config(config):
            return self.send(503, {'error':'This connection is disabled or restarting'})
        parsed = urlsplit(self.path)
        route = parsed.path.removeprefix('/') or 'index.html'
        if route == '.well-known/bcm-remote':
            kind = access.mode(config)
            return self.send(204, extra={'X-BCM-Connection':kind})
        root = config.get('staticDirectory')
        if not root or route not in STATIC:
            return self.send(404, {'error': 'Not found'})
        directory = Path(root).resolve()
        target = (directory / route).resolve()
        if not target.is_relative_to(directory) or not target.is_file() or target.stat().st_size > 1_000_000:
            return self.send(404, {'error': 'Not found'})
        try:
            data = target.read_bytes()
        except OSError:
            return self.send(503, {'error':'Application update in progress. Try again.'})
        mime = STATIC[route]
        immutable = (
            route not in ('sw.js', 'remote-worker.js', 'index.html', 'manifest.webmanifest')
            and mime.split(';')[0] in IMMUTABLE_STATIC_TYPES
            and bool(VERSIONED_STATIC.fullmatch(parsed.query))
        )
        extra = {'Cache-Control': 'public, max-age=31536000, immutable'} if immutable else None
        if route == 'index.html':
            # Only a completed channel switch can authorize a lower PWA version.
            try:
                receipt = json.loads((core.BIN.parent/'backend/channel-switch.json').read_text())
                source, target = receipt['from'], receipt['to']
                if (release_manager.version_channel(source) != release_manager.CHANNEL
                        and release_manager.version_channel(target) == release_manager.CHANNEL
                        and release_manager.version_order(target) <= release_manager.version_order(core.APP_VERSION)):
                    extra = {'X-BCM-Switch-From': source, 'X-BCM-Switch-To': core.APP_VERSION}
            except (OSError, KeyError, ValueError, TypeError):
                pass
        self.send(200, data, mime, extra)

    def do_POST(self):
        if self.path.startswith(capture.PREFIX):
            return self.streaming_proxy()
        self.dispatch()

    def _websocket_read(self):
        original_timeout = self.connection.gettimeout()

        def exact(size):
            data = bytearray()
            while len(data) < size:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ValueError('WebSocket frame took too long.')
                self.connection.settimeout(remaining)
                try:
                    part = self.connection.recv(size-len(data))
                except socket.timeout as error:
                    raise ValueError('Incomplete WebSocket frame.') from error
                if not part:
                    raise EOFError
                data.extend(part)
            return bytes(data)
        # A buffered HTTP reader cannot be reused after a socket timeout.
        # Browser clients begin sending frames only after the upgrade reply.
        first_byte = self.connection.recv(1)
        if not first_byte:
            raise EOFError
        deadline = time.monotonic()+3
        try:
            first, second = first_byte[0], exact(1)[0]
            final, opcode = bool(first & 0x80), first & 0x0f
            if first & 0x70 or not final or not second & 0x80:
                raise ValueError('Invalid WebSocket frame.')
            length = second & 0x7f
            if length == 126:
                length = int.from_bytes(exact(2),'big')
            elif length == 127:
                length = int.from_bytes(exact(8),'big')
            if length > remote_input.MAX_EVENT_BYTES or opcode >= 8 and length > 125:
                raise ValueError('Oversized WebSocket frame.')
            mask = exact(4)
            payload = bytearray(exact(length))
        finally:
            self.connection.settimeout(original_timeout)
        for index in range(length):
            payload[index] ^= mask[index & 3]
        return opcode, bytes(payload)

    def _websocket_send(self, opcode, payload=b''):
        if len(payload) > 125:
            raise ValueError('WebSocket control frame is too large.')
        self.connection.sendall(bytes((0x80|opcode,len(payload)))+payload)

    def _websocket_close(self, code=1000):
        self._websocket_send(8,code.to_bytes(2,'big'))

    def remote_input_socket(self):
        config = self.server.config
        origins = self.headers.get_all('Origin') or []
        keys = self.headers.get_all('Sec-WebSocket-Key') or []
        protocols = self.headers.get_all('Sec-WebSocket-Protocol') or []
        connection = {part.strip().lower() for value in self.headers.get_all('Connection') or []
                      for part in value.split(',')}
        upgrade = self.headers.get_all('Upgrade') or []
        offered = [part.strip() for value in protocols for part in value.split(',')]
        auth_values = [value for value in offered if value.startswith('bcm-auth.')]
        match = re.fullmatch(r'bcm-auth\.([0-9a-f]{32})\.([A-Za-z0-9_-]{43})',auth_values[0]) if len(auth_values)==1 else None
        device = token = None
        try:
            valid_key = len(keys)==1 and len(base64.b64decode(keys[0],validate=True))==16
        except (ValueError,binascii.Error):
            valid_key = False
        try:
            if match:
                device,token = match.groups()
                authenticated,scopes = access.authorize(f'Bearer {device}.{token}',mode=access.mode(config))
            else:
                authenticated,scopes = None,()
        except (ValueError,PermissionError):
            authenticated,scopes = None,()
        if (self.path != PREFIX+'remote-input-socket' or not self.host_allowed() or
                not access.active_config(config) or origins != [self.request_origin()] or
                self.headers.get('Sec-WebSocket-Version') != '13' or upgrade != ['websocket'] or
                'upgrade' not in connection or 'bcm-remote-input-v1' not in offered or not valid_key):
            return self.send(403,{'error':'Remote Input access denied'})
        if authenticated != device:
            if not self.server.rate('auth', 40, 60, self.rate_peer()):
                return self.send(429, {'error': 'Wait before retrying authentication'})
            return self.send(403,{'error':'Remote Input access denied'})
        if remote_input.SCOPE not in scopes:
            return self.send(403,{'error':'Remote Input access denied'})
        if not manager_components.component_enabled('remote-input'):
            return self.send(409,{'error':'Remote Input is disabled in Manager Settings.'})
        if not has_scripts(core.BIN,'remote-input'):
            return self.send(409,{'error':'Install the Remote Input component in the Manager.'})
        if not remote_input.socket_available():
            return self.send(503,{'error':'Remote Input is unavailable. Check the ydotool input service.'})
        app = self.server.application
        if not app.input_slot.acquire(blocking=False):
            return self.send(409,{'error':'Another device is controlling Remote Input.'})
        worker = None
        try:
            worker = remote_input.InputWorker(core.BIN)
            accept = base64.b64encode(hashlib.sha1(
                (keys[0]+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode('ascii')).digest()).decode('ascii')
            self.wfile.write(('HTTP/1.1 101 Switching Protocols\r\n'
                'Upgrade: websocket\r\nConnection: Upgrade\r\n'
                f'Sec-WebSocket-Accept: {accept}\r\n'
                'Sec-WebSocket-Protocol: bcm-remote-input-v1\r\n'
                'Cache-Control: no-store\r\n\r\n').encode('ascii'))
            self.wfile.flush()
            self.connection.settimeout(remote_input.IDLE_TIMEOUT)
            self._websocket_send(1,b'{"type":"ready","buttonHold":true}')
            ping_sent = False
            last_auth_check = time.monotonic()
            interval_start = time.monotonic()
            interval_count = pad_count = 0
            while not self.server.finished.is_set():
                try:
                    opcode,payload = self._websocket_read()
                except socket.timeout:
                    if ping_sent:
                        break
                    if not self._remote_input_still_authorized(device,token,config):
                        self._websocket_close(1008)
                        break
                    self._websocket_send(9,secrets.token_bytes(8))
                    ping_sent = True
                    self.connection.settimeout(remote_input.PONG_TIMEOUT)
                    continue
                now = time.monotonic()
                if now-last_auth_check >= remote_input.AUTHORIZATION_INTERVAL:
                    if not self._remote_input_still_authorized(device,token,config):
                        self._websocket_close(1008)
                        break
                    last_auth_check = now
                if opcode == 8:
                    self._websocket_send(8,payload[:125])
                    break
                if opcode == 9:
                    self._websocket_send(10,payload)
                    continue
                if opcode == 10:
                    ping_sent = False
                    self.connection.settimeout(remote_input.IDLE_TIMEOUT)
                    continue
                if opcode != 1:
                    self._websocket_close(1003)
                    break
                try:
                    event = json.loads(payload.decode('utf-8'),parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
                    remote_input.event_arguments(event)
                    import component_state
                    if not component_state.enabled('remote-input', core.HOME):
                        self._websocket_close(1008)
                        break
                    now = time.monotonic()
                    if now-interval_start >= 1:
                        interval_start,interval_count,pad_count = now,0,0
                    if event['type'] == 'gamepad':
                        pad_count += 1
                    else:
                        interval_count += 1
                    # Keep pointer/keyboard limits intact. Pad axis samples are
                    # coalesced by the client and may coincide with pointer input.
                    if interval_count > 100 or pad_count > 240:
                        self._websocket_close(1013)
                        break
                    if event.get('type') == 'keepalive':
                        self._websocket_send(1,b'{"type":"heartbeat"}')
                    elif event['type'] == 'qam':
                        # Use the same host context as streaming QAM. The
                        # transient uinput worker and its device stay alive.
                        try:
                            worker.send({'type':'gamepad-neutral'})
                            remote_input.send_qam()
                        except (ValueError,OSError,RuntimeError,ImportError,subprocess.SubprocessError):
                            self._websocket_send(1,b'{"type":"qam-unavailable"}')
                    else:
                        worker.send(event)
                except remote_input.TextUnavailable:
                    self._websocket_send(1,b'{"type":"text-unavailable"}')
                except RuntimeError:
                    self._websocket_close(1011)
                    break
                except (UnicodeDecodeError,ValueError,TypeError,RecursionError):
                    self._websocket_close(1008)
                    break
        except (EOFError,OSError,ValueError,RuntimeError,subprocess.SubprocessError):
            # Before switching protocols, report a normal HTTP failure.
            if worker is None:
                return self.send(503,{'error':'The Remote Input worker could not start.'})
        finally:
            if worker is not None:
                worker.close()
            app.input_slot.release()

    def _remote_input_still_authorized(self,device,token,config):
        if (self.server.finished.is_set() or not access.active_config(config) or
                not remote_input.available(core.BIN) or not manager_components.component_enabled('remote-input')):
            return False
        try:
            key,scopes = access.authorize(f'Bearer {device}.{token}',mode=access.mode(config))
            return key == device and remote_input.SCOPE in scopes
        except (OSError,ValueError,PermissionError):
            return False

    def do_PATCH(self):
        self.streaming_proxy()

    def do_DELETE(self):
        self.streaming_proxy()

    def streaming_proxy(self):
        origin = self.headers.get_all('Origin') or []
        config = self.server.config
        if (not access.active_config(config) or not capture.local_app(config)
                or not manager_components.component_enabled('remote-streaming')
                or not self.path.startswith(capture.PREFIX) or not self.host_allowed()
                or (origin and origin != [self.request_origin()])
                or self.headers.get('Sec-Fetch-Site', 'same-origin') != 'same-origin'
                or (self.command in ('POST','PATCH','DELETE') and not origin)):
            return self.send(403, {'error':'Request denied'})
        sizes = self.headers.get_all('Content-Length') or ['0']
        if self.headers.get('Transfer-Encoding') or len(sizes) != 1 or not re.fullmatch(r'[0-9]{1,6}', sizes[0]):
            return self.send(400, {'error':'Invalid signaling request'})
        size = int(sizes[0])
        if size > 96_000:
            return self.send(413, {'error':'Signaling request is too large'})
        token = capture.cookie_token('; '.join(self.headers.get_all('Cookie') or []), access.mode(config))
        try:
            code, result, mime, headers = self.server.streaming.forward(
                token, self.media_peer(), self.command, self.path, self.headers, self.rfile.read(size),remote=config)
        except PermissionError:
            return self.send(403, {'error':'Remote Streaming session unavailable'})
        except (OSError, ValueError, RuntimeError, HTTPException):
            return self.send(503, {'error':'Remote Streaming signaling unavailable'})
        return self.send(code,result,mime,headers,embedded=True)

    def external(self):
        config = self.server.config
        origin = self.headers.get_all('Origin') or []
        if (access.mode(config) not in ('https','tailscale') or not config['endpoint'].startswith('https://')
                or not self.host_allowed() or origin and origin!=[config['endpoint']]
                or self.headers.get('Sec-Fetch-Site','none') not in ('none','same-origin')
                or len(self.headers.get_all('Authorization') or [])!=1):
            return self.send(403,{'error':'Trusted HTTPS and a dedicated credential are required.'})
        operation = self.path.removeprefix(integrations.PATH)
        target = re.fullmatch(r'execute/([a-z]+-[a-f0-9]{12})',operation)
        if target:
            operation = 'execute'
        if operation not in ('test','actions','execute'):
            return self.send(404,{'error':'Unknown integration operation.'})
        if not self.server.rate('automation',60,60,self.rate_peer()):
            return self.send(429,{'error':'Wait before retrying.'})
        try:
            if target and self.headers.get_all('Content-Length') in (None,['0']) and not self.headers.get('Transfer-Encoding'):
                data = {}
            else:
                data = self.content()
            if target:
                if set(data)-{'requestId'}:
                    raise ValueError
                data['action'] = target[1]
            if not access.active_config(config) or not manager_components.component_enabled('bcm-remote',{'bcm-remote':access.addon_installed()}):
                return self.send(409,{'error':'Remote is disabled.'})
            if not self.server.action_gate.acquire(blocking=False):
                raise ActionBusy
            try:
                allowed,scopes = integrations.authorize(self.headers['Authorization'],operation,data)
                result = {'ok':True}
                if operation=='actions':
                    result['actions'] = [{'id':k,'name':v['name']} for k,v in allowed.items()]
                if operation=='execute':
                    action = data['action']
                    # Disruptive commands require explicit approval at grant time.
                    run_action(dict(action=action,confirmation='EXECUTE' if allowed[action]['risk'] else ''),scopes)
            finally:
                self.server.action_gate.release()
        except ActionBusy:
            return self.send(409,ActionBusy.payload)
        except PermissionError:
            return self.send(403,{'error':'Invalid credential or action not authorized.'})
        except (ValueError,TypeError,RecursionError):
            return self.send(422,{'error':'Check JSON fields and action availability.'})
        except (LookupError,OSError,RuntimeError,subprocess.SubprocessError):
            return self.send(409,{'error':'Action unavailable or request already used.'})
        return self.send(200,result)

    def dispatch(self):
        if self.command=='POST' and self.path.startswith(integrations.PATH):
            return self.external()
        if not self.host_allowed() or not self.request_origin_allowed() or self.headers.get('X-BCM-Remote') != '1':
            return self.send(403, {'error': 'Request denied'})
        route = urlsplit(self.path).path.removeprefix(PREFIX)
        # A previous viewer cannot use the new cookie path. Fail before
        # starting capture and let the existing release check reload the PWA.
        if self.path.startswith(PREFIX+'desktop-'):
            return self.send(409, {'error':'Update Remote before starting a stream.'})
        if not self.path.startswith(PREFIX) or route not in ROUTES[self.command]:
            return self.send(404, {'error': 'Unknown API route', 'protocol': 1})
        try:
            # Honor Disable immediately, including while the process is restarting.
            config = self.server.config
            if not access.active_config(config):
                return self.send(503, {'error': 'Remote is disabled or restarting'})
            if route == 'pair':
                return self._pair(config)
            try:
                device, scopes = access.authorize(self.headers.get('Authorization', ''),mode=access.mode(config))
            except PermissionError:
                if not self.server.rate('auth', 40, 60, self.rate_peer()):
                    return self.send(429, {'error': 'Wait before retrying authentication'})
                return self.send(401, {'error': 'Pair this device again in the Manager'})
            if route in ('status','snapshot','changes') and hasattr(self.server.application,'visits'):
                self.server.application.visits.visit(device)
            if route in ('pc-status','automation'):
                return self._companion(route,device,scopes)
            if route in ROUTE_SCOPES and ROUTE_SCOPES[route] not in scopes:
                raise PermissionError
            if route in ROUTE_PROVIDERS and not any(has_scripts(core.BIN,name) for name in ROUTE_PROVIDERS[route]):
                return self.send(409, {'error':'Install the required component in the Manager.'})
            feature=ROUTE_FEATURES.get(route)
            if feature and not manager_components.component_enabled(feature):
                return self.send(409, {'error':'This feature is disabled in Manager Settings.'})
            if route in {'files', 'file-upload', 'file-ticket', 'file-decline'}:
                return self.file_request(route, device)
            if route in ('notifications','integrations'):
                return self._managed(route,device,scopes)
            if route == 'media':
                return self.send(200, self.server.application.media.command(self.content()))
            if route == 'streaming-displays':
                return self._streaming_displays(scopes,device)
            if route.startswith('streaming-'):
                return self._streaming(route,device,scopes)
            if self.command == 'GET':
                result = self.read_route(route, scopes, device)
            elif route == 'sync':
                changes = getattr(self.server, 'changes', None)
                cursor = changes.cursor if changes else None
                result = sync.apply(self.content(), device)
                result['catalog']['groups'] = list(scoped_groups(scopes,result['catalog']['groups']))
                result.update(self.host_state(scopes, device, result['components']), cursor=cursor)
            else:
                result = self.run_route(route, scopes, self.content())
        except PermissionError:
            return self.send(403, {'error': 'Action or pairing request denied'})
        except transfers.TransferError as error:
            return self.send(422, {'error': str(error)})
        except ClipboardError as error:
            return self.send(422, {'error': str(error), 'feature': 'clipboard'})
        except ActionBusy:
            return self.send(409,ActionBusy.payload)
        except sync.RevisionConflict:
            return self.send(409, {'error':'Configuration changed. Read the latest revision.', 'code':'revision_conflict'})
        except (ValueError, KeyError, TypeError, RecursionError, RuntimeError) as error:
            message = str(error)[:350] if route in {'sync', 'select-audio-output', 'select-microphone', 'apply-display', 'select-display',
                'streaming-start','streaming-stop','streaming-layout','streaming-recover','streaming-keep-layout','streaming-text','streaming-qam','aliases-update','profile-exchange','action-preview','display-preview',
                'display-audio-test','device-action'} and isinstance(error, ValueError) else 'Manager rejected the request. Check the action, session and configuration.'
            return self.send(422, {'error': message})
        except (OSError, HTTPException) as error:
            bcm_log.record('remote-api',route,error)
            return self.send(503, {'error': 'The Manager could not access a required resource'})
        if route in {'snapshot', 'sync'} and self.headers.get('Accept') != FAVORITES_ACCEPT:
            result['configuration'] = {key:value for key,value in result['configuration'].items() if key != 'favorites'}
        return self.send(200, result)

    def _pair(self, config):
        if not self.server.rate('pair', 8, 60, self.rate_peer()):
            return self.send(429, {'error': 'Wait before pairing again'})
        data = self.content()
        try:
            result = access.redeem(data.get('code'), data.get('deviceName'), config)
        except access.ExpiredInvitation:
            return self.send(410,{'error':'This pairing invitation expired. Create a new code in the Manager.'})
        return self.send(200, {**result, 'protocol': 1, 'manager': core.APP_VERSION})

    def _companion(self, route, device, scopes):
        if not self.server.rate('companion',48,60,device):
            return self.send(429,{'error':'Wait before retrying.'})
        data = self.content()
        if route=='pc-status':
            if 'control' not in scopes:
                raise PermissionError
            import pc_status
            return self.send(200,pc_status.sample(data.get('metrics') is True,data.get('game') is True,data.get('artKey'),include_apps=True))
        import automation
        if not automation.SCOPES.issubset(scopes):
            raise PermissionError
        return self.send(200,automation.manage(data,device))

    def _managed(self, route, device, scopes):
        config = self.server.config
        if (access.mode(config)=='http' or config['origin']!=config['endpoint']
                or self.headers.get_all('Origin')!=[config['endpoint']]):
            raise PermissionError
        data = self.content()
        if not self.server.rate('management',24,60,device):
            return self.send(429,{'error':'Wait before retrying.'})
        if route=='integrations':
            if not integrations.ADMIN.issubset(scopes):
                raise PermissionError
            result = integrations.manage(data,device,config['endpoint'])
        else:
            if data.get('op') in ('save','test') and not remote_push.available():
                return self.send(409,{'error':'Web Push requires python3-cryptography on the PC.'})
            if data.get('op')=='test' and not self.server.rate('push',3,60,device):
                return self.send(429,{'error':'Wait before sending another test.'})
            try:
                result = remote_push.manage(device,data,config['endpoint'])
            except (ValueError,HTTPException,OSError):
                return self.send(422,{'error':'Check the browser subscription, push provider and internet connection.'})
        return self.send(200,result)

    def _streaming_displays(self, scopes, device):
        streaming = capture.status(self.server.config,diagnostics=False)
        if 'streaming' not in scopes or not streaming['available']:
            raise PermissionError
        session = self.server.streaming
        changes = getattr(self.server,'changes',None)
        cursor = changes.cursor if changes else None
        switching = urlsplit(self.path).query == 'handoff=1'
        with session.lock:
            mode = capture.session_kind()
            config = capture.settings()
            layouts = None
            if not session.current:
                if mode == 'wayland' and (config.get('managed') or switching):
                    layouts = session.layout.options(probe_virtual=bool(config.get('managed') and capture.virtual_supported(config,mode)))
                else:
                    layouts = {'adaptive':False,'profiles':[]}
            live = {}
            current = session.current
            if (current and current.get('virtual') and current['device']==device
                    and current['client']==self.media_peer() and current['remote']==self.server.config and mode=='wayland'):
                inventory = []
                try:
                    _, outputs, _ = session.layout.snapshot(inventory=inventory)
                    virtual = outputs[current['virtual']['id']]
                    live = {'physical':inventory,'position':virtual['position'],'primary':virtual['priority']==1}
                except (KeyError, OSError, RuntimeError, ValueError):
                    pass
            result = {'liveLayout':live,'desktopReady':mode=='wayland' and not config.get('managed'),
                      'displays':capture.display_options(session.inventory),'layouts':layouts,'cursor':cursor,
                      'session':mode,'captureIssue':capture.stream_session_issue(mode,config),
                      'recoveryPending':session.layout_pending(),
                      'displayRecovery':session.recovery_status(mode),
                      'waitingStream':session.waiting(device,self.media_peer(),self.server.config)}
            if switching and layouts is not None:
                if result['captureIssue']:
                    bcm_log.record('streaming',f'{mode}-capture-wait')
                else:
                    result['transitionIssue'] = capture.transition_issue(mode,layouts)
                if not config.get('managed'):
                    result['layouts'] = {'adaptive':False,'profiles':[]}
        return self.send(200,result)

    def _streaming(self, route, device, scopes):
        config = self.server.config
        data = self.content()
        if 'streaming' not in scopes or not capture.local_app(self.server.config):
            raise PermissionError
        if route in {'streaming-recover','streaming-keep-layout'}:
            if not self.server.action_gate.acquire(blocking=False):
                raise ActionBusy
            try:
                if route == 'streaming-keep-layout':
                    if data.get('confirmed') is not True:
                        raise ValueError('Confirm that the current display layout should be kept.')
                    self.server.streaming.keep_current_layout()
                else:
                    self.server.streaming.retry_layout_recovery()
            finally:
                self.server.action_gate.release()
            return self.send(200,{'active':False,'recoveryPending':self.server.streaming.layout_pending(),
                                  'displayRecovery':self.server.streaming.recovery_status()})
        if route == 'streaming-start':
            if not self.server.action_gate.acquire(blocking=False):
                raise ActionBusy
            try:
                if 'resumeInputId' in data:
                    result, cookie = self.server.streaming.reconnect(device,self.media_peer(),config,data['resumeInputId'])
                else:
                    result, cookie = self.server.streaming.begin(device,self.media_peer(),data,remote=config)
            finally:
                self.server.action_gate.release()
            kind = access.mode(config)
            flags = '; Secure' if kind != 'http' else ''
            result['textAvailable'] = has_scripts(core.BIN,'clipboard') and result.get('textMode') in ('wayland','game')
            result['qamAvailable'] = result.get('textMode')=='game' and remote_input.socket_available()
            return self.send(200,result,extra={'Set-Cookie':
                f'{capture.cookie_name(kind)}={cookie}; Path=/bcm-streaming/; HttpOnly; SameSite=Strict{flags}'})
        if route == 'streaming-qam':
            if not isinstance(data.get('inputId'),str):
                raise PermissionError
            return self.send(200,self.server.streaming.authorized_input(device,self.media_peer(),data.get('lease'),
                remote_input.send_qam,input_id=data['inputId'],remote=config))
        if route == 'streaming-text':
            live = 'edits' in data
            if live and not isinstance(data.get('inputId'),str):
                raise PermissionError
            payload = {'operation':'live-edits','edits':data['edits']} if live else {
                'operation':'insert','text':data.get('text')}
            result = self.server.streaming.insert_text(device,self.media_peer(),data.get('lease'),
                lambda: clipboard(payload,plain=True),input_id=data.get('inputId'),remote=config)
            return self.send(200,result)
        if route == 'streaming-layout':
            if not self.server.action_gate.acquire(blocking=False):
                raise ActionBusy
            try:
                result = self.server.streaming.update_layout(
                    device, self.media_peer(), data, remote=config)
            finally:
                self.server.action_gate.release()
            return self.send(200, result)
        if route == 'streaming-refresh':
            report = {}
            active = self.server.streaming.refresh(device,data.get('lease'),client=self.media_peer(),
                remote=config,report=report,video=data.get('video'),input_id=data.get('inputId'),
                background=data.get('background') is True)
            changes = getattr(self.server,'changes',None)
            return self.send(200,{**report,'active':active,'cursor':changes.cursor if changes else None})
        else:
            if 'restoreInputId' in data:
                self.server.streaming.reconnect(device,self.media_peer(),config,data['restoreInputId'],restore=True)
            else:
                self.server.streaming.end(device,data.get('lease'),client=self.media_peer(),
                    remote=config,input_id=data.get('inputId'))
            return self.send(200,{'active':False,'recoveryPending':self.server.streaming.layout_pending(),
                                  'displayRecovery':self.server.streaming.recovery_status()})

    def verify_transfer(self, device):
        if (self.server.finished.is_set() or not access.active_config(self.server.config)
                or not transfers.authorized(device) or not manager_components.component_enabled('file-transfer')):
            raise PermissionError

    def file_request(self, route, device):
        app = self.server.application
        queue = app.transfers
        if route == 'files':
            return self.send(200, {'files': queue.rows(device)})
        if route == 'file-upload':
            query = parse_qs(urlsplit(self.path).query, max_num_fields=2, errors='strict')
            lengths = self.headers.get_all('Content-Length') or []
            if (self.headers.get('Transfer-Encoding') or len(lengths) != 1
                    or not re.fullmatch(r'[0-9]{1,11}', lengths[0])
                    or self.headers.get('Content-Type') != 'application/octet-stream'
                    or set(query) != {'id','name'} or any(len(values) != 1 for values in query.values())):
                raise transfers.TransferError('Send a single file with its name and size.')
            if not app.transfer_slots.acquire(blocking=False):
                return self.send(429, {'error':'Other files are being transferred. Try again shortly.'})
            try:
                with transfers.maintenance_gate():
                    self.verify_transfer(device)
                    result = queue.receive(query['id'][0], device, query['name'][0], int(lengths[0]),
                                           self.rfile, lambda: self.verify_transfer(device))
            finally:
                app.transfer_slots.release()
            return self.send(200, result)
        payload = self.content()
        key = transfers.identifier(payload.get('id'))
        if route == 'file-decline':
            saved = payload.get('saved') is True
            queue.remove(key, device=device, saved=saved)
            return self.send(200, {'state':'completed' if saved else 'declined'})
        if self.headers.get('Origin') != self.request_origin() or not self.media_peer():
            raise transfers.TransferError('Open Remote directly from the paired PC to download files.')
        with queue.download(key, device):
            pass
        preview = payload.get('purpose') == 'preview'
        now = time.monotonic()
        ticket = secrets.token_urlsafe(32)
        with app.session_lock:
            app.download_tickets = {value: entry for value, entry in app.download_tickets.items()
                                    if entry[0] > now}
            if len(app.download_tickets) >= 96:
                return self.send(429, {'error':'Too many pending downloads. Try again shortly.'})
            app.download_tickets[ticket] = (now + 90, device, key, self.request_origin(), self.media_peer(), preview)
        flags = '; Secure' if access.mode(self.server.config) != 'http' else ''
        cookie = f'bcm_file={ticket}; Path={DOWNLOAD}{key}; Max-Age=90; HttpOnly; SameSite=Strict{flags}'
        return self.send(200, {'path':DOWNLOAD + key}, extra={'Set-Cookie':cookie})

    def file_download(self):
        started = False
        reporting = False
        app = self.server.application
        try:
            if not self.host_allowed() or self.headers.get('Sec-Fetch-Site') not in (None, 'same-origin', 'none'):
                raise PermissionError
            key = transfers.identifier(self.path.removeprefix(DOWNLOAD))
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            ticket = cookies.get('bcm_file')
            with app.session_lock:
                entry = app.download_tickets.get(ticket.value) if ticket else None
                if not entry or entry[0] <= time.monotonic() or entry[2:5] != (
                        key, self.request_origin(), self.media_peer()):
                    raise PermissionError
            device = entry[1]
            preview = entry[5]
            self.verify_transfer(device)
            if not app.transfer_slots.acquire(blocking=False):
                return self.send(429, {'error':'Other files are being transferred. Try again shortly.'})
            try:
                with transfers.maintenance_gate(), app.transfers.download(key, device,exclusive=True) as (source, row):
                    self.verify_transfer(device)
                    try:
                        if not preview:
                            app.transfers.download_progress(key,device,0)
                            reporting = True
                        self.send_response(200)
                        self.send_header('Content-Type', 'application/octet-stream')
                        self.send_header('Content-Length', str(row['size']))
                        encoded = quote(row['name'], safe='')
                        fallback = re.sub(r'[^A-Za-z0-9._ -]','_',row['name']).strip('.') or 'download'
                        self.send_header('Content-Disposition', f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{encoded}")
                        self.send_header('Cache-Control', 'private, no-store')
                        self.send_header('X-Content-Type-Options', 'nosniff')
                        self.send_header('Referrer-Policy', 'no-referrer')
                        self.end_headers()
                        started = True
                        last = time.monotonic()
                        digest = hashlib.sha256()
                        remaining = row['size']
                        while content := source.read(transfers.CHUNK):
                            digest.update(content)
                            remaining -= len(content)
                            if remaining == 0 and digest.hexdigest() != row['digest']:
                                raise transfers.TransferError('The download failed its integrity check.')
                            now = time.monotonic()
                            if now - last >= 1:
                                self.verify_transfer(device)
                                app.transfers.check_download(key, device)
                                if not preview:
                                    app.transfers.download_progress(key,device,row['size']-remaining)
                                last = now
                            self.wfile.write(content)
                        if remaining or digest.hexdigest() != row['digest']:
                            raise transfers.TransferError('The download failed its integrity check.')
                        if not preview:
                            app.transfers.delivered(key, device)
                            reporting = False
                    finally:
                        if reporting:
                            app.transfers.download_progress(key,device,None)
            finally:
                app.transfer_slots.release()
        except (CookieError, OSError, ValueError):
            if not started:
                self.send(403, {'error':'This download is unavailable. Open Incoming Files again.'})

    def host_state(self, scopes, device=None, components=None):
        files = transfers.SCOPE in scopes
        if components is None:
            components = {**manager_components.installed_components(),'controllers':core.installed_universal()}
        enabled = component_enablement(components)
        files=files and enabled['file-transfer']
        session = capture.session_kind()
        streaming = 'streaming' in scopes and enabled['remote-streaming']
        controller = getattr(self.server,'streaming',None)
        state = {'scopes':scopes, 'fileTransfer':files, 'components':components,'componentEnabled':enabled,
                'gamepadReady':bool(remote_input.SCOPE in scopes and enabled['remote-input']
                                      and components.get('remote-input') and remote_input.pad_available()),
                'remoteInputReady':bool(components.get('remote-input') and enabled['remote-input'] and remote_input.available(core.BIN)),
                'clipboard':'clipboard' in scopes and components['clipboard'] and enabled['remote-clipboard'],
                'incomingCount':self.server.application.transfers.count(device) if files else 0, 'mode':access.mode(self.server.config),'session':session,
                'streaming':streaming and capture.status(self.server.config)['available'],
                'displayRecovery':controller.recovery_status(session) if streaming and controller else 'clear'}
        if state['streaming'] and controller and (controller.current or controller.restoring):
            state['waitingStream'] = controller.waiting(device,self.media_peer(),self.server.config)
        else:
            state['waitingStream'] = None
        state['secureTools'] = access.mode(self.server.config)!='http' and self.server.config['origin']==self.server.config['endpoint']
        state['nowPlaying'] = bool('control' in scopes and enabled.get('system-audio') and getattr(self.server, 'changes', None))
        if {'control', 'configuration'}.intersection(scopes):
            controller_status = wake_on_controller.controller_status(home=core.HOME)
            state['controllerDevices'] = controller_status['devices']
            state['controllerBatteries'] = controller_status['batteries']
        return state

    def read_route(self, route, scopes, device):
        changes = getattr(self.server, 'changes', None)
        cursor = changes.cursor if changes else None
        if route == 'changes':
            change_scopes = {'configuration','control','clipboard','streaming',remote_input.SCOPE,transfers.SCOPE}
            if not change_scopes.intersection(scopes):
                raise PermissionError
            query = parse_qs(urlsplit(self.path).query, max_num_fields=3)
            since = query.get('since', [''])[0]
            revision = query.get('media', [''])[0]
            if not changes or not re.fullmatch(r'[0-9]{1,24}', since):
                raise ValueError('Change notifications are unavailable.')
            media = None
            if (revision and re.fullmatch(r'[0-9]{1,24}', revision) and 'control' in scopes
                    and media_enabled()):
                media = self.server.application.media
                mode = query.get('volume', [''])[0]
                options = dict(volume=mode in ('only', 'both'), players=mode != 'only')
                media.start(**options)
            cursor = changes.wait(since, media, revision, self.request, owner=device)
            if cursor is None:
                raise ValueError('Change notifications are busy.')
            snapshot = media.snapshot(**options) if media else None
            config = self.server.config
            _, current_scopes = access.authorize(self.headers['Authorization'],mode=access.mode(config))
            if not access.active_config(config) or not change_scopes.intersection(current_scopes):
                raise PermissionError
            result = {'protocol':1, 'cursor':cursor}
            if media and 'control' in current_scopes and media_enabled():
                result['media'] = snapshot
            return result
        if route == 'status':
            result = {'protocol': 1, 'manager': core.APP_VERSION, 'scopes': scopes,
                      **self.host_state(scopes, device),
                      'features': ['clipboard-send','clipboard-paste','clipboard-insert','display-audio','remote-input'],
                      'cursor':cursor, **sync.version_info(device)}
            if 'control' in scopes:
                timer = manager_wake.sleep_timer_status()
                result['timerUnknown'] = timer.get('unknown',False)
                result['sleepTimerAction'] = timer.get('action','suspend')
                result['sleepTimer'] = timer.get('deadline') if timer.get('active') else None
            return result
        if route == 'snapshot':
            result = sync.snapshot(device)
            result['catalog']['groups'] = list(scoped_groups(scopes,result['catalog']['groups']))
            return {**result, **self.host_state(scopes, device, result['components']), 'cursor':cursor}
        if route == 'catalog':
            if not {'control', 'clipboard', 'configuration'}.intersection(scopes):
                raise PermissionError
            catalog = sync.catalog()
            result = {'groups':list(scoped_groups(scopes,catalog['groups']))}
            if 'configuration' in scopes:
                result.update({key:catalog[key] for key in ('selectable','targets','supported','minHoldMs')})
            return result
        if route == 'displays':
            return manager_displays.detect_displays()
        if route == 'connected-displays':
            return manager_displays.connected_displays()
        if route == 'gamemode-display':
            return manager_displays.gamemode_display_state()
        if route == 'hdmi-cec':
            if not {'configuration', 'control'}.intersection(scopes):
                raise PermissionError
            return manager_displays.cec_state(force=urlsplit(self.path).query == 'rescan=1')
        if route == 'devices-wake':
            if 'configuration' not in scopes:
                raise PermissionError
            query = parse_qs(urlsplit(self.path).query, max_num_fields=3)
            rescan = query.get('rescan', ['0'])[0] == '1'
            inventory = manager_wake.remote_wake_inventory(rescan=rescan)
            controller_status = wake_on_controller.controller_status(home=core.HOME)
            return {
                **inventory,
                'controllerBatteries': controller_status['batteries'],
                'wakeOnLan': wake_on_lan.public_inventory(home=core.HOME),
            }
        if route == 'aliases':
            return self.aliases(scopes)
        if route == 'wake-on-lan':
            if 'configuration' not in scopes:
                raise PermissionError
            return wake_on_lan.public_inventory(home=core.HOME)
        if route == 'sleep-timer':
            if 'control' not in scopes:
                raise PermissionError
            return manager_wake.sleep_timer_status()
        if route == 'host-info':
            if 'configuration' not in scopes:
                raise PermissionError
            components = manager_components.installed_components()
            controllers = core.installed_universal()
            https_config = access.connection('https')
            certificate = remote_acme.renewal_status(https_config) if https_config else None
            controller_status = wake_on_controller.controller_status(home=core.HOME)
            return {'components':components, 'controllers':controllers,
                    'componentEnabled':component_enablement(components), 'services':core.visible_services(),
                    'controllerWake':manager_wake.wake_inventory() if controllers else {},
                    'controllerDevices':controller_status['devices'],
                    'controllerBatteries':controller_status['batteries'],
                    'httpsCertificate':certificate}
        if route == 'audio-outputs':
            return manager_displays.screen_audio_outputs()
        if 'control' not in scopes:
            raise PermissionError
        return audio()

    def aliases(self, scopes):
        if 'configuration' not in scopes:
            raise PermissionError
        data = manager_catalog.get_aliases()
        return {'revision':sync.revision(data['preferences']),
                'targets':[{'id':row['target'],'label':row['label'],'aliases':row['aliases'],
                            'defaultAlias':row['defaultAlias'],'category':row['category']}
                           for row in data['targets'] if not row['target'].startswith('custom:') or 'custom' in scopes]}

    def run_route(self, route, scopes, data):
        if not self.server.action_gate.acquire(blocking=False):
            raise ActionBusy
        try:
            if route == 'keyboard-defaults':
                if 'configuration' not in scopes:
                    raise PermissionError
                return manager_profiles.restore_default_keyboard(data.get('confirmed'))
            if route == 'diagnostics':
                if 'control' not in scopes:
                    raise PermissionError
                return manager_diagnostics.diagnose()
            if route == 'sleep-timer':
                if 'control' not in scopes:
                    raise PermissionError
                if data.get('cancel') is True:
                    return manager_wake.cancel_sleep_timer()
                if 'action' in data:
                    return manager_wake.start_sleep_timer(data.get('minutes'), data.get('action'))
                return manager_wake.start_sleep_timer(data.get('minutes'))
            if route == 'action-preview':
                action_entry(data.get('action'),scopes)
                return manager_catalog.preview_test_action(data['action'])
            if route in ('display-preview','display-audio-test'):
                if 'control' not in scopes:
                    raise PermissionError
                with core.controller_config_lock():
                    if route == 'display-preview':
                        return manager_displays.screen_preview(data.get('name'))
                    return manager_displays.screen_test_audio(data.get('name'))
            if route == 'profile-exchange':
                if 'configuration' not in scopes:
                    raise PermissionError
                if 'document' in data:
                    return manager_profiles.import_portable_profile(data.get('section'),data['document'])
                return manager_profiles.export_portable_profile(data.get('section'))
            if route == 'aliases-update':
                with core.controller_config_lock():
                    aliases = self.aliases(scopes)
                    if aliases['revision'] != data.get('revision'):
                        raise ValueError('Aliases changed on the PC. Load the latest aliases before saving.')
                    current = core.ALIASES.load_preferences()
                    changes = data.get('changes')
                    known = {row['id']:row for row in aliases['targets']}
                    if not isinstance(changes,dict) or not changes.keys() <= known.keys():
                        raise ValueError('Choose an editable alias target.')
                    for target, name in changes.items():
                        if not isinstance(name,str):
                            raise ValueError('Enter an alias name.')
                        if target.startswith('hdr:'):
                            current['extra'] = {key:value for key,value in current['extra'].items() if value != target}
                            if name:
                                if name in current['extra']:
                                    raise ValueError('This alias name is already assigned.')
                                current['extra'][name] = target
                        else:
                            current['overrides'][target] = name
                    manager_catalog.save_alias_settings(current)
                    return self.aliases(scopes)
            if route == 'clipboard':
                if 'clipboard' not in scopes:
                    raise PermissionError
                return clipboard(data)
            if route == 'select-display':
                if 'control' not in scopes:
                    raise PermissionError
                with core.controller_config_lock():
                    return manager_displays.select_display(data.get('id'))
            if route == 'gamemode-display':
                if 'configuration' not in scopes:
                    raise PermissionError
                return manager_displays.save_gamemode_display(data.get('output', ''))
            if route == 'hdmi-cec':
                action = data.get('action', '')
                if action in ('enable', 'disable', 'setting'):
                    if 'configuration' not in scopes:
                        raise PermissionError
                elif 'control' not in scopes:
                    raise PermissionError
                return manager_displays.cec_command(action, data.get('setting'), data.get('value'))
            if route == 'device-action':
                if 'configuration' not in scopes:
                    raise PermissionError
                action = data.get('action', '')
                if action == 'wake-session':
                    return manager_wake.set_wake_switch(data.get('enabled'), data.get('confirmed') is True)
                if action == 'audio':
                    return manager_wake.controller_audio_action(
                        data.get('id'), data.get('enabled'), output_target=data.get('outputTarget'))
                if action in ('rename', 'classify', 'session', 'test'):
                    return manager_wake.wake_device_action(
                        data.get('id'), action, data.get('enabled'), data.get('name'), data.get('confirmed') is True)
                if action in ('enable', 'disable'):
                    return manager_wake.wake_device_setup(
                        data.get('id'), action, data.get('confirmed') is True, desktop=False)
                raise ValueError('Unsupported device operation.')
            if route == 'select-microphone':
                if 'control' not in scopes:
                    raise PermissionError
                return core.DISPLAY_AUDIO.select_microphone(data.get('id'))
            if route == 'select-audio-output':
                if 'control' not in scopes:
                    raise PermissionError
                if 'params' in data:
                    return manager_displays.apply_selection('audio', data['params'])
                return core.DISPLAY_AUDIO.select_output(data.get('id'))
            with core.controller_config_lock():
                config_transaction.recover()
                if route == 'custom-details':
                    if 'custom' not in scopes:
                        raise PermissionError
                    for group in manager_catalog.ssh_command_catalog()['groups']:
                        if group['id'] != 'custom':
                            continue
                        for item in group['entries']:
                            if item['id'] == data.get('action'):
                                return {'command': item['command']}
                    raise PermissionError
                if route == 'apply-display':
                    if 'control' not in scopes:
                        raise PermissionError
                    name = data.get('name')
                    if 'profile' in data:
                        profiles = sync.display_profiles(manager_displays.get_screens()['doc'])
                        if not isinstance(name, str) or profiles.get(name) != data['profile']:
                            raise ValueError('This display profile changed on the PC. Sync and review it before applying.')
                    result = manager_displays.apply_screen(name, data.get('confirmed') is True)
                    if result['exit']:
                        raise ValueError('The display mode could not be applied')
                    return result
                return run_action(data, scopes)
        finally:
            self.server.action_gate.release()


def start(config, application=None):
    if not config.get('enabled') or not config.get('endpoint'):
        return None
    server = RemoteServer(config,application)
    server.listen_thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval':.25}, daemon=True)
    server.listen_thread.start()
    if config.get('acmeProvider'):
        def renew_certificate():
            next_due = time.time() + RENEWAL_INITIAL_DELAY
            while not server.finished.is_set():
                now = time.time()
                if now < next_due:
                    if server.finished.wait(min(RENEWAL_POLL_SECONDS, max(1.0, next_due - now))):
                        return
                    continue
                try:
                    if remote_acme.renew(config):
                        server.tls = access.tls_context(config)
                        remote_acme.record_renewal_status(config, 'renewed', 'Certificate renewed automatically.')
                        print('Remote Local HTTPS certificate renewed.',flush=True)
                    else:
                        remote_acme.record_renewal_status(config, 'ok')
                    next_due = time.time() + RENEWAL_INTERVAL_SECONDS
                except (OSError,ValueError) as error:
                    safe = str(error) if isinstance(error, remote_acme.SetupError) else 'Check the DNS provider in the Manager.'
                    remote_acme.record_renewal_status(config, 'failed', safe)
                    print('Remote could not renew its Local HTTPS certificate. Check the DNS provider in the Manager.',flush=True)
                    next_due = time.time() + RENEWAL_RETRY_SECONDS
        threading.Thread(target=renew_certificate,daemon=True).start()
    return server


def refresh_address(config):
    kind = access.mode(config)
    if not config.get('enabled') or not (kind == 'http' or config.get('manageDns')):
        return config
    network = access.network_for(config.get('interface',''))
    if not network or (network['address'] == config.get('bind')
                       and (kind != 'http' or network['prefix'] == config.get('prefix'))):
        return config
    with release_manager.installation_lock():
        entries = access.connections()
        if entries.get(kind) != config:
            return config
        if kind == 'http':
            updated = access.http_config(network,old=config)
        else:
            remote_acme.refresh_lan_dns(config,network['address'])
            updated = {**config,'bind':network['address']}
        entries[kind] = updated
        access.save_connections(entries)
    return updated


class Listeners:
    def __init__(self):
        self.application = RemoteApplication()
        self.notifications = remote_push.Notifications()
        import automation
        self.triggers = automation.Triggers()
        self.listeners = {}
        self.errors = {}
        self.dns_refresh_due = 0
        self.dns_refresh_lock = threading.Lock()
        self.http_refresh_due = 0
        self.http_config = None
        self.https_config = None
        self.route_events = None

    def network_changed(self):
        if self.route_events is None:
            try:
                # RTMGRP_LINK, RTMGRP_IPV4_IFADDR and RTMGRP_IPV4_ROUTE.
                self.route_events = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW | socket.SOCK_NONBLOCK,
                                                  socket.NETLINK_ROUTE)
                self.route_events.bind((0, 0x1 | 0x10 | 0x40))
            except OSError:
                self.close_route_events()
                return True
        changed = False
        for _ in range(32):
            try:
                self.route_events.recv(4096)
            except BlockingIOError:
                break
            except OSError:
                self.close_route_events()
                return True
            changed = True
        return changed

    def close_route_events(self):
        if self.route_events is not None:
            self.route_events.close()
            self.route_events = None

    def close_listener(self, kind):
        listener = self.listeners.pop(kind)
        try:
            listener.shutdown()
        finally:
            listener.server_close()

    def reconcile(self, entries):
        effective = {kind: config for kind,config in entries.items() if config.get('enabled') and config.get('endpoint')}
        # Close stale endpoints before binding their replacements. Each close
        # can end the viewing lease only if it belongs to that listener.
        for kind, listener in tuple(self.listeners.items()):
            if listener.config != effective.get(kind):
                self.close_listener(kind)
        previous, self.errors = self.errors, {}
        for kind,config in effective.items():
            if kind in self.listeners:
                continue
            try:
                self.listeners[kind] = start(config,self.application)
            except (OSError,ValueError,TypeError,KeyError) as error:
                message = str(error) if isinstance(error,OSError) else 'Invalid connection or certificate settings.'
                self.errors[kind] = message
                if previous.get(kind) != message:
                    print(f'Remote {kind}: {message}',flush=True)

    def refresh_network(self, entries):
        https = entries.get('https',{})
        http = entries.get('http',{})
        https_dns = bool(https.get('enabled') and https.get('manageDns'))
        http_enabled = bool(http.get('enabled'))
        if http_enabled or https_dns:
            changed = self.network_changed()
            now = time.monotonic()
        else:
            self.close_route_events()
            self.http_config = None
            self.https_config = None
            return entries
        if https_dns:
            if changed or https != self.https_config or now >= self.dns_refresh_due:
                if self.dns_refresh_lock.acquire(blocking=False):
                    self.https_config = https
                    self.dns_refresh_due = now + 120
                    def refresh_https(config):
                        try:
                            refresh_address(config)
                        except (OSError,ValueError):
                            print('Remote could not update the LAN DNS address. Check the provider and network settings.',flush=True)
                        finally:
                            self.dns_refresh_lock.release()
                    threading.Thread(target=refresh_https,args=(https,),daemon=True).start()
                elif changed:
                    self.dns_refresh_due = min(self.dns_refresh_due, now + 5)
        else:
            self.https_config = None
        if http_enabled:
            if changed or http != self.http_config or now >= self.http_refresh_due:
                self.http_config = http
                self.http_refresh_due = now + 30
                try:
                    if refresh_address(http) != http:
                        return access.connections()
                except (OSError,ValueError):
                    self.http_refresh_due = now
        else:
            self.http_config = None
        return entries

    def close(self):
        self.notifications.closed.set()
        with ExitStack() as cleanup:
            cleanup.callback(self.application.close)
            for kind in reversed(self.listeners):
                cleanup.callback(self.close_listener, kind)
            self.close_route_events()


def main():
    if os.geteuid() == 0:
        raise SystemExit('Run Remote as the desktop user.')
    stopping = threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:stopping.set())
    with core.controller_config_lock():
        config_transaction.recover()
        try:
            core.ALIASES.sync_aliases()
        except (OSError,ValueError) as error:
            bcm_log.record('remote','alias-sync-failed',error)
    runtime = Listeners()
    session = runtime.application.streaming
    events = runtime.application.changes
    next_cleanup = 0
    # A crashed viewer cannot retain a Game Mode composition override.
    composition_retry = audio_retry = 0
    try:
        while not stopping.is_set():
            try:
                entries = runtime.refresh_network(access.connections())
                runtime.reconcile(entries)
                if time.monotonic() >= next_cleanup:
                    next_cleanup = time.monotonic() + 60
                    runtime.application.transfers.cleanup()
            except (OSError,ValueError,TypeError,KeyError) as error:
                # A pending configuration write or network change can recover.
                bcm_log.record('remote','reconcile-failed',error)
            try:
                runtime.triggers.tick(runtime.application)
                runtime.notifications.tick(runtime)
            except (OSError,ValueError,TypeError,KeyError) as error:
                bcm_log.record('remote','triggers-failed',error)
            try:
                with session.lock:
                    if session.current is None and capture.composition_path().exists() and time.monotonic() >= composition_retry:
                        composition_retry = time.monotonic() + 60
                        with release_manager.installation_lock():
                            capture.stop()
                    session.recover_layout(event=events.hotplug_cursor if events else None)
                    if session.current is None and time.monotonic() >= audio_retry and capture.audio_recovery_path().exists():
                        audio_retry = time.monotonic() + 30
                        with release_manager.installation_lock():
                            capture.restore_audio_output()
            except (OSError,ValueError,TypeError,KeyError) as error:
                bcm_log.record('remote','recovery-failed',error)
            stopping.wait(2)
    finally:
        runtime.close()


if __name__ == '__main__':
    main()
