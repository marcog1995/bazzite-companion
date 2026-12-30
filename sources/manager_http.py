"""Local desktop API. Serves the Manager page on the loopback interface only."""
from __future__ import annotations

import json
import os
import queue
import runpy
import secrets
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import bcm_log
import manager_components
import manager_core as core
import manager_files
import manager_preferences
import manager_reference
import manager_routes
import manager_updates
import release_feed
import release_manager
import update_install


def render_web_page(name):
    root=Path(__file__).parent
    if name=='ui.html' and not (root/name).exists():
        template=runpy.run_path(str(root.parent/'ui_build.py'))['assemble']()
    else:
        template=(root/name).read_text(encoding='utf-8')
    if '__DISPLAY_LAYOUT__' in template:
        layout=next(path for path in (root/'display-layout.js',root/'BCM-Remote/display-layout.js',
                    root.parent/'remote/public/display-layout.js') if path.is_file())
        template=template.replace('__DISPLAY_LAYOUT__',layout.read_text(encoding='utf-8'))
        template=template.replace('__COMPANION_TOOLS__',layout.with_name('companion.js').read_text(encoding='utf-8'))
        template=template.replace('__INTEGRATIONS__',layout.with_name('integrations.js').read_text(encoding='utf-8'))
        template=template.replace('/* SHARED_UI */',layout.with_name('styles.css').read_text().split('/* Shared guide and setup components */')[1])
    glyphs=json.dumps(manager_reference.controller_glyphs(),separators=(',',':')).replace('<',r'\u003c')
    return template.replace('__CONTROLLER_GLYPHS__',glyphs)


class Handler(BaseHTTPRequestHandler):
    server_version='BazziteCompanion/'+core.APP_VERSION
    timeout=30
    def log_message(self, format, *args):
        pass

    def _json(self,status_code,value):
        data=json.dumps(value,ensure_ascii=False).encode('utf-8')
        try:
            self.send_response(status_code)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _host_allowed(self):
        return self.headers.get_all('Host') == [f'127.0.0.1:{self.server.server_port}']

    def _cookie_name(self):
        # Cookies ignore the port, so keep parallel Manager sessions apart.
        return f'bcm_manager_{self.server.server_port}'

    def _cookie_valid(self):
        if not self._host_allowed():
            return False
        prefix = self._cookie_name()+'='
        values = [part.strip().removeprefix(prefix) for part in ';'.join(self.headers.get_all('Cookie',[])).split(';')
                  if part.strip().startswith(prefix)]
        return len(values)==1 and secrets.compare_digest(values[0].encode(),self.server.secret.encode())

    def _authorized(self):
        if not self._host_allowed():
            return False
        if not secrets.compare_digest(self.headers.get('X-Bazzite-Token','').encode(),self.server.secret.encode()):
            return False
        origin=self.headers.get('Origin','')
        if origin not in ('',f'http://127.0.0.1:{self.server.server_port}'):
            return False
        return True

    def send_icon(self, path):
        name = 'bcm-icon.png' if path == '/icon.png' else 'favicon.png'
        data = (Path(__file__).parent/'assets'/name).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type','image/png')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-cache')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path=urlparse(self.path)
        if path.path=='/open':
            # An external browser receives a short-lived code, never the session token.
            if self._host_allowed() and self.server.redeem_browser_code(path.query.removeprefix('code=')):
                self.send_response(303)
                self.send_header('Location','/')
                self.send_header('Set-Cookie',f'{self._cookie_name()}={self.server.secret}; Path=/; HttpOnly; SameSite=Strict')
                self.send_header('Cache-Control','no-store')
                self.send_header('Referrer-Policy','no-referrer')
                self.send_header('Content-Length','0')
                self.end_headers()
                return
            return self._json(403,{'error':'This link has expired. Open the Manager again.'})
        if path.path=='/' and self._host_allowed() and (
                secrets.compare_digest(path.query.removesuffix('&mode=mini').encode(),('token='+self.server.secret).encode()) or
                              path.query in ('', 'mode=mini') and self._cookie_valid()):
            html=render_web_page('ui.html')
            html=html.replace('__SESSION_TOKEN__',self.server.secret)
            data=html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
            self.send_header('Referrer-Policy','no-referrer')
            self.end_headers()
            self.wfile.write(data)
            return
        if path.path in ('/icon.png','/favicon.png'):
            return self.send_icon(path.path)
        if not self._authorized():
            return self._json(403,{'error':'Unauthorized session'})
        route = manager_routes.GET_ROUTES.get(path.path)
        if route is None:
            return self._json(404,{'error':'Not found'})
        try:
            self._json(200,route(self.server,path.query))
        except (BrokenPipeError, ConnectionResetError):
            return
        except manager_routes.Unavailable as e:
            self._json(503,{'error':str(e)})
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, json.JSONDecodeError) as e:
            self._json(400,{'error':str(e)})
        except Exception as error:
            bcm_log.record('manager-api', path.path, error)
            self._json(500, {'error':'The Manager could not complete this request.'})

    def _upload_release(self,parsed):
        if self.headers.get('Content-Type','').split(';')[0] not in ('application/zip','application/octet-stream'):
            return self._json(415,{'error':'Choose a ZIP or PYZ package'})
        from urllib.parse import parse_qs
        query=parse_qs(parsed.query)
        kind=query.get('kind',['zip'])[0]
        if kind not in ('zip','pyz'):
            return self._json(400,{'error':'Choose a ZIP or PYZ package'})
        scope=query.get('scope',[''])[0]
        if scope != 'manager':
            return self._json(400,{'error':'Choose a complete Manager update'})
        try:
            size=int(self.headers.get('Content-Length','0'))
        except ValueError:
            size=0
        if not 1<=size<=release_manager.MAX_ARCHIVE_BYTES:
            return self._json(413,{'error':'Invalid package size; maximum is 24 MiB'})
        if not self.server.update_lock.acquire(blocking=False):
            return self._json(409,{'error':'Another update upload is in progress'})
        path=self.server.update_dir/('release-'+secrets.token_hex(12)+'.'+kind)
        try:
            if getattr(self.server, 'update_job_token', None):
                raise ValueError('A Manager update is already running.')
            with path.open('xb') as out:
                remaining=size
                while remaining:
                    chunk=self.rfile.read(min(131072,remaining))
                    if not chunk:
                        raise ValueError('Incomplete package upload')
                    out.write(chunk)
                    remaining-=len(chunk)
            path.chmod(0o600)
            plan=update_install.preview(path,scope)
            origin=release_feed.origin(path,plan,manager_preferences.settings()['updateCheck'])
            self._json(200, manager_updates.prepare_release(self.server, path, plan, origin))
        except (OSError,ValueError,TypeError,KeyError) as exc:
            path.unlink(missing_ok=True)
            self._json(400,{'error':str(exc)})
        finally:
            self.server.update_lock.release()

    def _upload_transfer(self, parsed):
        import file_transfer as files
        from urllib.parse import parse_qs
        if not manager_components.component_enabled('file-transfer'):
            return self._json(400,{'error':'File Transfer is disabled in System Management → Settings.'})
        if not manager_components.file_transfer_ready():
            return self._json(400,{'error':'Install Clipboard & File Transfer and update the installed Remote backend first.'})
        if self.headers.get('Content-Type','').split(';')[0] != 'application/octet-stream':
            return self._json(415,{'error':'Binary upload required'})
        try:
            query = parse_qs(parsed.query, max_num_fields=1, strict_parsing=False)
            values = query.get('name', [])
            if len(values) != 1 or len(parsed.query) > 1024:
                raise ValueError('Choose a file with a valid name.')
            name = files.filename(values[0])
        except (ValueError, UnicodeError) as exc:
            return self._json(400,{'error':str(exc) or 'Choose a file with a valid name.'})
        try:
            size = int(self.headers.get('Content-Length','0'))
        except ValueError:
            return self._json(400,{'error':'Invalid upload size.'})
        if not 0 <= size <= files.MAX_FILE:
            return self._json(413,{'error':'Each file must be at most 8 GiB.'})
        if not self.server.transfer_upload.acquire(blocking=False):
            return self._json(409,{'error':'Other files are being added. Try again shortly.'})
        transfers = files.Transfers()
        directory = path = None
        key = uuid.uuid4().hex
        try:
            if self.server.closing:
                raise ValueError('The Manager is closing.')
            with files.maintenance_gate():
                with self.server.transfer_lock:
                    self.server.uploading.add(key)
                    active = set(self.server.transfer_paths) | self.server.uploading
                root = manager_files.transfer_upload_storage(transfers)
                manager_files.prune_transfer_uploads(root, active)
                directory = root / key
                os.mkdir(directory, 0o700)
                path = directory / name
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as destination:
                    transfers.verify_space(destination.fileno(), size)
                    remaining = size
                    while remaining:
                        chunk = self.rfile.read(min(remaining, files.CHUNK))
                        if not chunk:
                            raise ValueError('The upload ended before the file was complete.')
                        destination.write(chunk)
                        remaining -= len(chunk)
                    destination.flush()
                    os.fsync(destination.fileno())
            with self.server.transfer_lock:
                if self.server.closing:
                    raise ValueError('The Manager is closing.')
                self.server.transfer_paths[key] = path
                self.server.transfer_uploads[key] = directory
            self._json(200,{'files':[{'id':key,'name':name,'size':size}]})
        except (OSError, ValueError) as exc:
            if path is not None and directory is not None:
                manager_files.remove_transfer_upload(path, directory)
            self._json(400,{'error':str(exc) or 'Could not add the dropped file.'})
        finally:
            with self.server.transfer_lock:
                self.server.uploading.discard(key)
            self.server.transfer_upload.release()

    def do_POST(self):
        if not self._authorized():
            return self._json(403,{'error':'Unauthorized session'})
        parsed=urlparse(self.path)
        if parsed.path=='/api/update/upload':
            return self._upload_release(parsed)
        if parsed.path=='/api/file-transfer/upload':
            return self._upload_transfer(parsed)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':
            return self._json(415,{'error':'JSON required'})
        try:
            path=urlparse(self.path).path
            size=int(self.headers.get('Content-Length',0))
            limit=(1100000 if path in ('/api/backup/preview','/api/backup/restore') else
                   600000 if path in ('/api/actions/import','/api/profile/import') else 120000)
            if not 2<=size<=limit:
                return self._json(413,{'error':'Request too large'})
            def _reject_nonfinite(value):
                raise ValueError('Invalid non-finite number in JSON')
            data=json.loads(self.rfile.read(size).decode('utf-8'),parse_constant=_reject_nonfinite)
            if not isinstance(data,dict):
                raise ValueError('Invalid request data')
            path=urlparse(self.path).path
            route = manager_routes.POST_ROUTES.get(path)
            if route is None:
                return self._json(404,{'error':'Unknown operation'})
            out = route(self.server,data)
            self._json(200,out)
            if path == '/api/stop':
                self.server.stop_requested=True
                threading.Thread(target=self.server.shutdown,daemon=True).start()
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, json.JSONDecodeError) as e:
            self._json(400,{'error':str(e)})
        except Exception as e:
            bcm_log.record('manager-api',path,e)
            self._json(500,{'error':'Internal error: '+type(e).__name__})


class LocalServer(ThreadingHTTPServer):
    """Bound concurrent GUI requests to avoid unbounded thread growth."""
    daemon_threads = True
    block_on_close = False
    request_queue_size = 16

    def __init__(self, *args, **kwargs):
        self._slots = threading.BoundedSemaphore(12)
        self.invite_lock = threading.Lock()
        self.closing = False
        self.created_invite = False
        self.choose_transfer_files = manager_files.external_transfer_picker
        self.transfer_picker = threading.Lock()
        self.transfer_lock = threading.Lock()
        self.transfer_send = threading.BoundedSemaphore(2)
        self.transfer_upload = threading.BoundedSemaphore(2)
        self.transfer_paths = {}
        self.transfer_uploads = {}
        self.uploading = set()
        self.window_commands = queue.Queue()
        self._changes = None
        self._changes_lock = threading.Lock()
        super().__init__(*args, **kwargs)

    def change_watcher(self):
        with self._changes_lock:
            if self._changes is None and not self.closing:
                from remote_sync import ConfigurationChanges
                try:
                    self._changes = ConfigurationChanges(local=True)
                except OSError:
                    return None
            return self._changes

    def browser_url(self, url):
        """Replace the session token with a code that works once within a minute."""
        code = secrets.token_urlsafe(32)
        with self._changes_lock:
            self._browser_code = code, time.monotonic()+60
        fragment = url.partition('#')[2]
        return f'http://127.0.0.1:{self.server_port}/open?code={code}'+('#'+fragment if fragment else '')

    def redeem_browser_code(self, offered):
        with self._changes_lock:
            code, expires = getattr(self,'_browser_code',None) or ('',0)
            if not code or time.monotonic()>=expires or not secrets.compare_digest(offered.encode(),code.encode()):
                return False
            self._browser_code = None
            return True

    def server_close(self):
        with self._changes_lock:
            self.closing = True
            watcher, self._changes = self._changes, None
        try:
            if watcher is not None:
                watcher.close()
        finally:
            with self.transfer_lock:
                for key in list(self.transfer_uploads):
                    manager_files.discard_transfer(self,key)
            super().server_close()

    def handle_error(self, request, client_address):
        bcm_log.record('manager-api', 'request-failed', sys.exc_info()[1])

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()
