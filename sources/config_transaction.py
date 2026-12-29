"""Crash-safe replacement of shared configuration files.

Importing this module registers the recovery that controller_config_lock runs before each change.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import os

import bcm_paths
import manager_core as core
import release_manager
import remote_access as access

JOURNAL = access.ROOT / 'remote-transaction.json'
PREFERENCE = access.ROOT / 'remote-controller-preference.json'
RECEIPTS = access.ROOT / 'remote-receipts.json'


def refresh_changed_controller_readers(kinds, strict=True):
    """Refresh each running reader once after an entire mapping transaction.

    Steam has its own service; Xbox/DualSense/DualShock4 share Gamepad.
    Do not wake intentionally stopped services or repeatedly restart them.
    """
    services=[]
    for kind in kinds:
        unit=bcm_paths.STEAM_UNIT if kind=='steam' else bcm_paths.GAMEPAD_UNIT
        if unit not in services:
            services.append(unit)
    for unit in services:
        # Always use fresh status; a recent cache entry could obscure a crash.
        if core._fresh_status(unit, user=True)!='active':
            continue
        result=core.script_check(['systemctl','--user','restart',unit],15)
        if result['code'] and strict:
            raise ValueError('Reader restart failed for '+unit+': '+result['output'])


def files():
    return {'steam': core.controller_path('steam')[0], 'generic': core.controller_path('xbox')[0],
            'hotkeys': core.CONF / 'hotkeys.json', 'displays': core.CONF / 'displays.json',
            'preferences': core.PREFERRED_CONTROLLER_FILE, 'sync': PREFERENCE,
            'aliasSettings': core.ALIASES.PREFERENCES, 'aliases': core.ALIASES.MANIFEST, 'receipts': RECEIPTS,
            'favorites': core.CONF/'action-favorites.json'}


def owned_links():
    return {p.name for p in core.BIN.iterdir() if core.ALIASES._owned_link(p.name)} if core.BIN.is_dir() else set()


@contextmanager
def alias_changes(*paths):
    originals=snapshot_files([*paths,core.ALIASES.MANIFEST,core.ALIASES.PREFERENCES])
    links=owned_links()
    try:
        yield
    except Exception:
        rollback_files(originals)
        restore_links(links)
        raise


def copy_files():
    originals = {}
    for key, path in files().items():
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('Configuration paths must be regular files')
        originals[key] = base64.b64encode(path.read_bytes()).decode() if path.exists() else None
    return {'files': originals, 'links': sorted(owned_links())}


def restore_links(links):
    current = owned_links()
    for name in current - links:
        if core.ALIASES._owned_link(name):
            (core.BIN / name).unlink()
    for name in links:
        path = core.BIN / name
        if not path.exists() and not path.is_symlink():
            path.symlink_to('bcm-action')


def restore(previous):
    restore_links(set(previous['links']))
    for key, path in files().items():
        if key in ('favorites','aliasSettings') and key not in previous['files']:
            continue
        data = previous['files'][key]
        if data is None:
            path.unlink(missing_ok=True)
        else:
            release_manager._atomic_bytes(path, base64.b64decode(data), 0o600)
    refresh_changed_controller_readers(core.CONTROLLER_KINDS, strict=False)


def sync_directories(*directories):
    for directory in set(directories):
        if directory.is_dir():
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)


def finish_transaction():
    sync_directories(core.BIN, *(path.parent for path in files().values()))
    JOURNAL.unlink()
    sync_directories(JOURNAL.parent)


def recover():
    previous = access.read(JOURNAL, None)
    if previous is not None:
        restore(previous)
        finish_transaction()


def snapshot_files(paths):
    originals = {}
    for path in paths:
        if path in originals:
            continue
        if path.is_symlink():
            raise ValueError('Configuration file must not be a symlink: ' + str(path))
        originals[path] = path.read_bytes() if path.is_file() else None
    return originals


def rollback_files(originals):
    for path, content in originals.items():
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            release_manager._atomic_bytes(path, content, 0o600)


core.transaction_recovery = recover
