"""Private dependency ownership ledger."""
from __future__ import annotations

import json
from release_manager import _atomic_bytes

EXTERNAL_SERVICES = {'tailscaled.service':'tailscale'}
SHARED_LEGACY_SERVICES = {'plugin_loader.service','ydotool.service'}


def ledger_path(home):
    return home/'.local/state/bazzite-companion-manager/host-dependencies.json'


def read(home):
    path = ledger_path(home)
    if path.is_symlink() or path.parent.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('Unsafe Manager dependency ledger.')
    if not path.exists():
        return {}
    if path.stat().st_mode & 0o077:
        raise ValueError('The Manager dependency ledger must be private.')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Invalid Manager dependency ledger.')
    for key in ('packages','preexisting'):
        values = data.get(key,[])
        if not isinstance(values,list) or any(not isinstance(package,str) for package in values):
            raise ValueError('Invalid Manager dependency ledger.')
    if not isinstance(data.get('ssh',{}),dict) or not isinstance(data.get('firewall',[]),list):
        raise ValueError('Invalid Manager dependency ledger.')
    services = data.get('services',{})
    if not isinstance(services,dict) or any(
            unit not in (EXTERNAL_SERVICES.keys() | SHARED_LEGACY_SERVICES) or not isinstance(state,dict)
            for unit,state in services.items()):
        raise ValueError('Invalid Manager service ownership record.')
    # Legacy records of starting a shared service cannot make it BCM-owned.
    for unit in SHARED_LEGACY_SERVICES:
        services.pop(unit,None)
    return data


def write(home, data):
    _atomic_bytes(ledger_path(home),json.dumps(data,sort_keys=True).encode()+b'\n',0o600)
