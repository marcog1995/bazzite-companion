"""Private, per-user Decky worker and BC client. No network listener or command replay."""
import fcntl
import json
import os
from pathlib import Path
import secrets
import socket
import socketserver
import struct
import sys
import threading
import time

import component_state
from user_errors import UserError

LIMIT = 8 << 20
GLOBAL = {'pauseAll', 'resumeAll'}
DOWNLOAD = GLOBAL | {'pause', 'resume', 'queue', 'move', 'clear'}
DESTRUCTIVE = {'uninstall', 'cancel'}
SCOPES = {'install':'steam-install', 'uninstall':'steam-uninstall', 'cancel':'steam-uninstall'}
EVENTS = {'download+':'Steam Download started', 'finished+':'Steam Download completed',
          'allFinished+':'All Steam Downloads completed'}


def validate(cmd, scopes=None):
    if not isinstance(cmd,dict) or not isinstance(cmd.get('action'),str):
        raise UserError('Choose a Steam operation.')
    op = cmd['action']
    if op not in DOWNLOAD | DESTRUCTIVE | {'install'}:
        raise UserError('Unsupported Steam operation.')
    required = {'steam-view', SCOPES.get(op,'steam-downloads')}
    if op=='cancel':
        required.add('steam-downloads')
    if scopes is not None and not required.issubset(scopes):
        raise PermissionError
    fields = {'action'}
    if op not in GLOBAL:
        fields.add('id')
        if type(cmd.get('id')) is not int or not 0<cmd['id']<2**32:
            raise UserError('Choose a Steam game.')
    if op in ('install','move'):
        key = 'folder' if op=='install' else 'index'
        fields.add(key)
        if type(cmd.get(key)) is not int or not 0<=cmd[key]<65536:
            raise UserError('Select a destination or queue position.')
    if op in DESTRUCTIVE:
        fields.add('confirmed')
        if cmd.get('confirmed') is not True:
            raise UserError('Confirm removal first.')
    if set(cmd)!=fields:
        raise UserError('Unexpected Steam parameters.')
    return cmd


def directory():
    return Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))/'bcm-steam'


def peer(sock):
    _,uid,_ = struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    if uid!=os.getuid() or not uid:
        raise PermissionError


def request(cmd=None, *, full=False):
    if cmd is not None:
        validate(cmd)
    if not component_state.enabled('steam-controls'):
        if cmd is None:
            return {'status':'Steam Controls disabled'}
        raise UserError('Enable Steam Controls first.')
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(13 if cmd else 1)
            sock.connect(str(directory()/'bridge'))
            peer(sock)
            sock.sendall(json.dumps({'command':cmd,'full':full}).encode()+b'\n')
            with sock.makefile('rb') as stream:
                result = json.loads(stream.readline(LIMIT))
            if 'error' in result:
                raise UserError(result['error'])
            return result
    except (OSError,json.JSONDecodeError):
        if cmd:
            raise UserError('Steam disconnected. Check the result in Steam before retrying.') from None
        return {'status':'Reconnecting to Steam'}


class Queue:
    """Track only uninterrupted, observed transfers in this context."""
    def __init__(self):
        self.epoch = secrets.token_hex(12)
        self.events = {key:[] for key in EVENTS}
        self.active = set()
        self.pending = set()
        self.blocked = False
        self.finished = set()
        self.rows = None
        self.notices = []
        self.last_title = None
        self.last_download = 0
        self.completion = None

    def observe(self, data, installed):
        rows = data.get('downloads')
        if rows is None or data.get('status','Connected')!='Connected':
            self.__init__()
            return
        ids = {r['id'] for r in rows}
        if self.pending-ids:
            self.blocked = True
        pending = set()
        completed = []
        for row in rows:
            key = row['id']
            if row['error']:
                self.active.discard(key)
                self.blocked = True
            if row['complete'] and key in installed and not data['paused'] and not row['error']:
                if key in self.active and not row['error']:
                    self.emit('finished+')
                    self.finished.add(key)
                    completed.append(str(row.get('name') or 'Steam content')[:120])
                self.active.discard(key)
            else:
                pending.add(key)
                if row['working'] and not row['error'] and not data['paused'] and not row['complete']:
                    if key not in self.active and self.rows is not None:
                        self.emit('download+')
                    self.active.add(key)
        self.active.intersection_update(ids)
        if data.get('awaiting') and self.finished:
            self.blocked = True
        idle = not pending and data['idle'] and not data['paused'] and not data.get('awaiting')
        # Steam can report installation success one update before native idle.
        if self.last_title:
            completed.insert(0,self.last_title)
            self.last_title = None
        done = idle and bool(self.finished) and not self.blocked and self.finished<=ids
        if completed and not pending and not idle and not self.blocked:
            self.last_title = completed.pop()
        for index,title in enumerate(completed):
            both = done and index==len(completed)-1
            self.notices.append((secrets.token_hex(12),time.time(),title,both))
        self.notices = self.notices[-32:]
        # Keep evidence across bridge polls, including a short-lived addition.
        if any(not row['complete'] for row in rows) or data.get('awaiting'):
            self.last_download = time.monotonic()
        if not idle:
            self.completion = None
        if idle:
            if done:
                self.emit('allFinished+')
                self.completion = self.events['allFinished+'][-1]
            self.finished.clear()
            self.blocked = False
        data['lastDownload'] = self.last_download
        data['completion'] = self.completion
        self.pending = pending
        self.rows = rows
        data['activity'] = ('active' if any(r['working'] for r in rows) and not data['paused']
                            else 'inactive' if idle else 'pending')

    def emit(self,event):
        self.events[event] = (self.events[event]+[secrets.token_hex(12)])[-32:]


class Worker:
    def __init__(self):
        self.lock = threading.Condition()
        self.context = None
        self.pending = None
        self.updated = 0
        self.data = {}
        self.games = {}
        self.queue = Queue()

    def update(self,packet):
        with self.lock:
            if packet['context']!=self.context or not self.fresh():
                self.context = packet['context']
                self.queue = Queue()
                self.games.clear()
                self.pending = None
            self.updated = time.monotonic()
            if 'items' in packet:
                self.games = {r['id']:r for r in packet['items']}
            data = packet['state']
            self.queue.observe(data,{k for k,r in self.games.items() if r['installed'] and r.get('ready') is True})
            self.data = data
            if self.pending and packet.get('reply')==self.pending['ticket']:
                self.pending['result'] = packet.get('error') if isinstance(packet.get('error'),str) else 'unknown'
            self.lock.notify_all()

    def fresh(self):
        return time.monotonic()-self.updated<12

    def handle(self,query):
        with self.lock:
            if not self.fresh() or not self.data or not component_state.enabled('steam-controls'):
                raise UserError('Steam connection unavailable.')
            cmd = query.get('command')
            if cmd is None:
                result = dict(self.data,notices=list(self.queue.notices),events=self.queue.events.copy(),epoch=self.queue.epoch)
                if query.get('full'):
                    result['items'] = list(self.games.values())
                return result
            validate(cmd)
            op = cmd['action']
            key = cmd.get('id')
            game = self.games.get(key)
            row = next((r for r in self.data.get('downloads') or [] if r['id']==key),None)
            if op not in self.data.get('caps',[]) or (op not in GLOBAL and not (game or row)):
                raise UserError('Steam operation unavailable.')
            if op=='install' and not any(f['index']==cmd['folder'] and f['mounted'] for f in self.data.get('folders',[])):
                raise UserError('Select an available Steam drive.')
            if op=='move' and not any(r['index']==cmd['index'] for r in self.data['downloads']):
                raise UserError('Queue position unavailable.')
            if op in DESTRUCTIVE | {'install'}:
                if not game or game['running'] or (op=='install' and (game['installed'] or row and not row['complete'])):
                    raise UserError('Game state changed. Refresh Steam.')
                if op=='cancel' and not (row and row['cancelable'] and not row['complete'] and not game.get('ready')):
                    raise UserError('Only a new installation can be cancelled.')
                if op=='uninstall' and (not game['installed'] or row and not row['complete']):
                    raise UserError('Finish the current operation first.')
            if self.pending:
                raise UserError('Another Steam request is in progress.')
            if op=='cancel':
                self.queue.blocked = True
                self.queue.active.discard(key)
            pending = self.pending = {'ticket':secrets.token_hex(16)}
            try:
                print(json.dumps(dict(pending,context=self.context,expires=int(time.time()*1000)+1800,command=cmd)),flush=True)
                self.lock.wait_for(lambda:self.pending is not pending or 'result' in pending,timeout=11)
                if self.pending is not pending or 'result' not in pending:
                    raise UserError('Steam did not confirm the change. Check Steam before retrying.')
                if pending['result']:
                    raise UserError({'busy':'Finish the open installation dialog in Steam first.',
                                     'failed':'Steam could not start the installation.',
                                     'cancelled':'Installation cancelled in Steam.',
                                     'license':'Awaiting license acceptance. Review each agreement in Steam on the PC.',
                                     'wizard':'Review the license or prerequisites in Steam.',
                                     'space':'Insufficient space on the selected Steam drive.',
                                     'paused':'Resume the paused download explicitly first.'}.get(
                                         pending['result'],'Change not verified. Check Steam and the selected drive.'))
                if op=='install':
                    return {'outcome':'accepted','message':'Steam accepted the installation. Check Downloads for progress.'}
                return {'outcome':'confirmed','message':'Steam confirmed the change.'}
            finally:
                if self.pending is pending:
                    self.pending = None


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        peer(self.request)
        self.request.settimeout(14)
        try:
            result = self.server.worker.handle(json.loads(self.rfile.readline(2048)))
        except (ValueError,TypeError,KeyError,UserError) as error:
            result = {'error':str(error) if isinstance(error,UserError) else 'Invalid Steam request.'}
        self.wfile.write(json.dumps(result,ensure_ascii=False).encode()+b'\n')


def serve():
    root = directory()
    root.mkdir(mode=0o700,exist_ok=True)
    if root.is_symlink() or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:
        raise PermissionError
    path = root/'bridge'
    with (root/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        path.unlink(missing_ok=True)
        try:
            with socketserver.ThreadingUnixStreamServer(str(path),Handler) as server:
                path.chmod(0o600)
                server.worker = Worker()
                threading.Thread(target=server.serve_forever,daemon=True).start()
                for line in sys.stdin.buffer:
                    if len(line)>LIMIT:
                        break
                    server.worker.update(json.loads(line))
        finally:
            path.unlink(missing_ok=True)


if __name__=='__main__':
    if sys.argv[1:]==['worker']:
        serve()
    elif sys.argv[1:] in (['pauseAll'],['resumeAll']):
        print(request({'action':sys.argv[1]})['message'])
