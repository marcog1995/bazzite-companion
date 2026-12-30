"""Authenticated WebSocket transport for Remote Input."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import secrets
import socket
import subprocess
import time
import component_state
import manager_components
import manager_core as core
from components import has_scripts
import remote_access as access
import remote_input


class InputSocketHandler:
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
        if (self.path != access.API_PREFIX+'remote-input-socket' or not self.host_allowed() or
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
        app.input_active = True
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
            # The handshake checked activation. Bound further file reads independently
            # of pointer frequency and keep the existing token revalidation deadline.
            next_activation_check = last_auth_check + 0.25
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
                    if now >= next_activation_check:
                        next_activation_check = now + 0.25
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
            try:
                if worker is not None:
                    worker.close()
            finally:
                app.input_active = False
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
