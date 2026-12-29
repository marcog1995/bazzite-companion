#!/usr/bin/env python3
"""One-shot, user-mode bridge to the installed Manager.

No web port, daemon or alternative configuration is created. Decky calls this
program only when a user opens or saves the controller panel. All writes go
through the Manager's own synchronized save and reader validation.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import sys

KINDS = ('steam', 'dualsense', 'dualshock4', 'xbox')
MAX_INPUT = 100_000


def manager_module():
    # Never import the source from the Decky plugin directory as a writable
    # stand-in for the installed Manager: the latter is the authoritative API.
    base = Path.home() / '.local/share/bazzite-companion-manager/backend'
    source = base / 'manager.py'
    if base.is_symlink() or source.is_symlink() or not source.is_file():
        raise ValueError('Install the Manager core components first (Desktop Mode > Install).')
    sys.path.insert(0, str(base))
    import manager  # type: ignore
    return manager


def fingerprint(manager):
    # Recheck *all* controllers because edits are synchronized across profiles.
    profiles = {kind: manager.manager_controllers.controller_bindings(kind) for kind in KINDS}
    compact = json.dumps(profiles, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(compact.encode('utf-8')).hexdigest()


def controller_options(manager, actions):
    # Do not probe KDE displays from Game Mode just to render action labels.
    registry = manager.core.ALIASES.alias_listing()
    targets = registry.get('targets', [])
    kinds = {}
    names = manager.manager_actions.custom_action_names(registry, app_kinds=kinds) if any(
        item.get('target','').startswith('custom:') for item in targets) else {}
    labels = {}
    for item in targets:
        if isinstance(item, dict) and item.get('target'):
            alias = (item.get('aliases') or [None])[0]
            label = str(item.get('label', item['target']))
            key = item['target'].removeprefix('custom:')
            if key in names:
                label = names[key]
                if key in kinds:
                    label = ('🎮 ' if kinds[key]=='Game' else '▣ ')+label
                alias = None
            labels['target:' + item['target']] = {
                'name': label,
                'label': label + (f' ({alias})' if alias else ''),
            }
    return [{'id': action, 'minHoldMs': manager.core.CONTROLLER.minimum_hold_ms(action),
             **labels.get(action, {'name': action, 'label': action})}
            for action in actions]


def snapshot(manager, which):
    if which is None:
        which = manager.manager_controllers.preferred_controller()
    if which not in KINDS:
        raise ValueError('Unsupported controller')
    data = manager.manager_controllers.get_controller(which)
    # Saving without installed readers would bypass the full hardware-specific
    # checks; plugin edits deliberately require an installed runtime.
    ready = bool(data['installed'] and data['reader'] and manager.core.installed_core())
    actions = controller_options(manager, data["actions"])
    active_actions = {item['id'] for item in actions}
    dormant = sorted({item['action'] for item in data['bindings']
                      if item.get('action') and item['action'] not in active_actions})
    return {
        'syncControllers': data['syncControllers'],
        'dormantActions': dormant,
        'dormantHoldMs': {action: manager.core.CONTROLLER.minimum_hold_ms(action) for action in dormant},
        'which': which,
        'controllerOrder': manager.manager_controllers.controller_order(),
        'bindings': data['bindings'],
        'buttons': data['buttons'],
        'actions': actions,
        'installed': ready,
        'service': data['service'],
        'revision': fingerprint(manager),
    }


def mapping_reference(manager):
    """Read all saved controller mappings with their availability and glyphs."""
    installed=manager.core.installed_universal()
    live_actions=set(manager.manager_actions.selectable_actions()) if installed else set()
    sections={kind:{'title':manager.manager_controllers.CONTROLLER_LABELS[kind],
                    'entries':manager.manager_reference.controller_reference_entries(kind,live_actions,include_inactive=True)
                    if installed else []}
              for kind in KINDS}
    return {'preferredController':manager.manager_controllers.preferred_controller(),
            'controllerOrder':manager.manager_controllers.controller_order(),
            'sections':sections, 'glyphs':manager.manager_reference.controller_glyphs()}


def apply(manager, request):
    with manager.core.controller_config_lock():
        return save_mappings(manager, request)


def save_mappings(manager, request):
    which = request.get('which')
    if which not in KINDS:
        raise ValueError('Unsupported controller')
    if not isinstance(request.get('revision'), str) or request['revision'] != fingerprint(manager):
        raise ValueError('Mappings changed elsewhere. Reload before saving to avoid overwriting changes.')
    current = manager.manager_controllers.get_controller(which)
    if not (current['installed'] and current['reader'] and manager.core.installed_core()):
        raise ValueError('Install the core and controller readers in the desktop Manager before editing.')
    incoming = request.get('bindings')
    if not isinstance(incoming, list) or len(incoming) > 80:
        raise ValueError('Invalid mapping list')
    allowed = {'remote_id', 'sync_id', 'name', 'buttons', 'action', 'hold_ms', 'cooldown_ms', 'enabled'}
    supported = set(manager.manager_actions.supported_actions())
    selectable = set(current["actions"])
    bindings = []
    for item in incoming:
        if not isinstance(item, dict) or not set(item) <= allowed:
            raise ValueError('Invalid mapping fields')
        # No commands or scripts are accepted from Decky. Action IDs are
        # checked against the same central alias registry as the desktop UI.
        if item.get('action') not in supported:
            raise ValueError('Unknown action alias')
        # A dormant mapping may be retained or edited, but it must not be
        # possible to bind a different shortcut to an uninstalled feature.
        if item.get('action') not in selectable and not any(
            previous.get('sync_id') == item.get('sync_id') and
            previous.get('action') == item.get('action')
            for previous in current['bindings']):
            raise ValueError('Install the required feature before assigning this action')
        bindings.append({key: value for key, value in item.items() if key in allowed})
    result = (manager.manager_controllers.save_controller_synchronized(which, bindings)
              if manager.manager_controllers.controller_sync_preference() else manager.manager_controllers.save_controller(which, bindings))
    return {'message': result['message'], 'state': snapshot(manager, which)}


def run(op, request):
    if os.geteuid() == 0:
        raise ValueError('Decky bridge must run as the desktop user, never as root.')
    manager = manager_module()
    if op == 'reference':
        with manager.core.controller_config_lock():
            return mapping_reference(manager)
    if op == 'get':
        with manager.core.controller_config_lock():
            return snapshot(manager, request.get('which'))
    if op == 'save':
        with manager.core.controller_config_lock():
            return apply(manager, request)
    raise ValueError('Unsupported operation')


def main():
    try:
        if len(sys.argv) != 2:
            raise ValueError('Expected get or save operation')
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        if len(raw) > MAX_INPUT:
            raise ValueError('Request too large')
        obj = json.loads(raw or b'{}')
        if not isinstance(obj, dict):
            raise ValueError('Expected JSON object')
        result = {'ok': True, 'result': run(sys.argv[1], obj)}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ImportError, json.JSONDecodeError) as exc:
        result = {'ok': False, 'error': str(exc)[:500]}
    except Exception as exc:
        result = {'ok': False, 'error': 'Manager error: ' + type(exc).__name__}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
