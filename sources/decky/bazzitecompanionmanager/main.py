"""Decky RPC with a separate unprivileged Steam worker."""
import asyncio
import json
import os
from pathlib import Path
import pwd
import subprocess

import decky

BRIDGE = Path(__file__).resolve().parent / 'bridge.py'
MAX_STDOUT = 250_000


class Plugin:
    def __init__(self):
        self._lock = asyncio.Lock()
        self._steam_lock = asyncio.Lock()
        self._worker = None
        self._reader = None
        self._context = None

    async def _main(self):
        decky.logger.info('Bazzite Companion: controller editor available')

    def _target_user(self):
        user_home = Path(decky.DECKY_USER_HOME).resolve()
        details = pwd.getpwuid(user_home.stat().st_uid)
        if details.pw_uid == 0 or Path(details.pw_dir).resolve() != user_home:
            raise ValueError('Cannot determine a non-root desktop account')
        return details

    @staticmethod
    def _call_bridge(operation, data, details):
        if operation not in ('get', 'save', 'reference'):
            raise ValueError('Unsupported RPC')
        if BRIDGE.is_symlink() or not BRIDGE.is_file():
            raise ValueError('Decky bridge file missing')
        payload = json.dumps(data, ensure_ascii=False)
        if len(payload.encode('utf-8')) > 98_000:
            raise ValueError('Request too large')
        env = {
            'HOME': details.pw_dir, 'USER': details.pw_name, 'LOGNAME': details.pw_name,
            'PATH': '/usr/local/bin:/usr/bin:/bin',
            'XDG_RUNTIME_DIR': f'/run/user/{details.pw_uid}',
            'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{details.pw_uid}/bus',
            'LANG': 'C.UTF-8',
        }
        identity = {}
        if os.geteuid() == 0:
            # Popen's native uid/gid drop avoids preexec_fn in a threaded host.
            identity = {
                'user': details.pw_uid,
                'group': details.pw_gid,
                'extra_groups': os.getgrouplist(details.pw_name, details.pw_gid),
            }
        elif os.geteuid() != details.pw_uid:
            raise ValueError('Plugin cannot access the desktop account')
        proc = subprocess.run(
            ['/usr/bin/python3', str(BRIDGE), operation],
            input=payload, text=True, capture_output=True, timeout=25,
            cwd=details.pw_dir, env=env, **identity,
        )
        if len(proc.stdout) > MAX_STDOUT:
            raise ValueError('Response exceeds limit')
        try:
            response = json.loads(proc.stdout)
        except (json.JSONDecodeError, ValueError):
            raise ValueError('Controller backend did not return valid data')
        if not isinstance(response, dict):
            raise ValueError('Controller backend did not return a JSON object')
        if not response.get('ok'):
            raise ValueError(str(response.get('error', 'Controller backend error'))[:500])
        return response['result']

    async def get_mappings(self, which: str | None = None):
        async with self._lock:
            return await asyncio.to_thread(self._call_bridge, 'get', {'which': which}, self._target_user())

    async def get_reference(self):
        async with self._lock:
            return await asyncio.to_thread(self._call_bridge, 'reference', {}, self._target_user())

    async def save_mappings(self, which: str, bindings: list, revision: str):
        async with self._lock:
            return await asyncio.to_thread(self._call_bridge, 'save',
                {'which': which, 'bindings': bindings, 'revision': revision}, self._target_user())

    async def _unload(self):
        if self._reader:
            self._reader.cancel()
        if self._worker and self._worker.returncode is None:
            self._worker.stdin.close()
            try:
                await asyncio.wait_for(self._worker.wait(),2)
            except asyncio.TimeoutError:
                self._worker.kill()
                await self._worker.wait()

    async def steam_state(self, packet):
        payload = json.dumps(packet,ensure_ascii=False).encode()+b'\n'
        if len(payload)>8<<20 or not isinstance(packet,dict):
            raise ValueError('Invalid Steam snapshot')
        async with self._steam_lock:
            if not self._worker or self._worker.returncode is not None:
                details = self._target_user()
                uid = details.pw_uid
                if os.geteuid() not in (0,uid):
                    raise PermissionError
                identity = dict(user=uid,group=details.pw_gid,extra_groups=[]) if not os.geteuid() else {}
                backend = Path(details.pw_dir)/'.local/share/bazzite-companion-manager/backend'
                self._worker = await asyncio.create_subprocess_exec(
                    '/usr/bin/python3','-E','-s','-B',str(backend/'steam_bridge.py'),'worker',
                    env={'HOME':details.pw_dir,'PATH':'/usr/bin:/bin','XDG_RUNTIME_DIR':f'/run/user/{uid}'},
                    stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,
                    cwd=details.pw_dir,umask=0o077,**identity)
                self._reader = None
                self._context = None
            if self._context!=packet['context'] and 'items' not in packet:
                return False
            self._context = packet['context']
            self._worker.stdin.write(payload)
            await self._worker.stdin.drain()
            return True

    async def steam_next(self, context):
        if self._context!=context or not self._worker or self._worker.returncode is not None:
            return False
        if not self._reader:
            self._reader = asyncio.create_task(self._worker.stdout.readline())
        reader = self._reader
        if not (await asyncio.wait([reader],timeout=5))[0]:
            return None
        if self._reader is not reader:
            return None
        self._reader = None
        raw = reader.result()
        if not raw:
            return False
        result = json.loads(raw)
        return result if result['context']==context else None
