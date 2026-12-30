"""Authorized HTTP file uploads and downloads."""
from __future__ import annotations

from http.cookies import CookieError, SimpleCookie
import hashlib
import re
import secrets
import time
from urllib.parse import urlsplit, parse_qs, quote
import file_transfer as transfers
import manager_components
import remote_access as access

DOWNLOAD = access.API_PREFIX + "file-download/"

class FileHandler:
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
            header = '; '.join(self.headers.get_all('Cookie', []))
            if sum(part.partition('=')[0].strip()=='bcm_file' for part in header.split(';')) != 1:
                raise PermissionError
            cookies = SimpleCookie(header)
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
