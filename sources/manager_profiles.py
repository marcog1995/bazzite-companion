"""Portable profile import and export, and default mappings."""
from __future__ import annotations

import copy
import json

import config_transaction
import manager_actions
import manager_controllers
import manager_core as core
import manager_displays
import manager_keyboard
import release_manager

# Desktop configuration archives contain only settings, never executable paths,
# LAN credentials, passwords, session tokens or arbitrary commands.
PROFILE_FORMAT = 'bazzite-companion-manager-profile'
PROFILE_SCHEMA = 1
PROFILE_KINDS = ('displays', 'controllers', 'keyboard')


def export_portable_profile(kind):
    if kind not in PROFILE_KINDS:
        raise ValueError('Unknown configuration section')
    if kind == 'displays':
        payload = manager_displays.get_screens()['doc']
    elif kind == 'controllers':
        payload = {name: manager_controllers.controller_bindings(name) for name in core.CONTROLLER_KINDS}
    else:
        payload = manager_keyboard.get_hotkeys()
    return {'format': PROFILE_FORMAT, 'schema': PROFILE_SCHEMA,
            'section': kind, 'data': copy.deepcopy(payload)}


@core.controller_config_lock()
def import_portable_profile(kind, document):
    """Replace one section with validated content and rollback partial writes.

    Import only display settings and validated bindings to registered actions.
    """
    if kind not in PROFILE_KINDS or not isinstance(document, dict):
        raise ValueError('Invalid configuration file')
    if (document.get('format') != PROFILE_FORMAT or
            type(document.get('schema')) is not int or
            document['schema'] != PROFILE_SCHEMA or
            document.get('section') != kind):
        raise ValueError('File format or section does not match this import')
    payload = document.get('data')
    if kind == 'displays':
        if not isinstance(payload, dict):
            raise ValueError('Invalid display profiles')
        result = manager_displays.save_screens(payload)
        return {'message': 'Display profiles imported. No display changes were applied. '+result['message']}
    if kind == 'keyboard':
        if not isinstance(payload, dict):
            raise ValueError('Invalid keyboard shortcuts')
        result = manager_keyboard.save_hotkeys(payload)
        return {'message': 'Keyboard shortcuts imported. '+result['message'],
                'conflicts': result.get('conflicts', [])}
    if not isinstance(payload, dict) or set(payload) != set(core.CONTROLLER_KINDS):
        raise ValueError('Controller file must contain Steam, DualSense, DualShock 4 and Xbox mappings')
    eligible = manager_actions.aliased_target_ids()
    # Reject malformed or unavailable actions before modifying any configuration.
    for kind_name, rows in payload.items():
        if not isinstance(rows, list) or len(rows) > 80:
            raise ValueError('Invalid number of '+kind_name+' mappings')
        for binding in rows:
            if not isinstance(binding,dict) or binding.get('action') not in eligible:
                raise ValueError('An imported '+kind_name+' action is missing its assigned alias. Configure Aliases & SSH first.')
            if not isinstance(binding.get('name'),str) or len(binding['name'])>100:
                raise ValueError('Invalid mapping name')
            if not isinstance(binding.get('enabled',True),bool):
                raise ValueError('Invalid enabled state')
        path,fallback,service,reader=core.controller_path(kind_name)
        doc=json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
        for binding in rows:
            action=binding['action']
            if action not in doc['actions']:
                command=manager_actions.action_command(action)
                if command is None:
                    raise ValueError('Unknown action: '+action)
                doc['actions'][action]=command
        if kind_name=='steam':
            doc['bindings']=rows
        else:
            doc['profiles'][kind_name]=rows
        core.CONTROLLER.validate_basic(doc, kind_name)
        if reader.is_file():
            core.CONTROLLER.validate_with_reader(doc,kind_name,reader)
    # A sync ID describes the SAME logical action across controller profiles.
    # Reject inconsistent imported identities rather than allowing a later
    # synchronized edit to unexpectedly overwrite a different action.
    identities = {}
    for kind_name, rows in payload.items():
        for row in rows:
            uid = row.get('sync_id')
            if not uid:
                continue
            previous_action = identities.setdefault(uid, row['action'])
            if previous_action != row['action']:
                raise ValueError('Conflicting synchronized mapping identity across controller profiles')
    # One transaction across the Steam JSON and shared generic JSON. Use
    # existing save functions to honor live reader restart and hold checks.
    with core.controller_config_lock():
        originals = {}
        for kind_name in core.CONTROLLER_KINDS:
            path=core.controller_path(kind_name)[0]
            if path not in originals:
                if path.is_symlink():
                    raise ValueError('Controller configuration must not be a symlink')
                originals[path]=path.read_bytes() if path.is_file() else None
        try:
            for kind_name in core.CONTROLLER_KINDS:
                manager_controllers.save_controller(kind_name, copy.deepcopy(payload[kind_name]), sync=False, restart_reader=False)
            config_transaction.refresh_changed_controller_readers(core.CONTROLLER_KINDS)
        except Exception:
            for path, content in originals.items():
                if content is None:
                    path.unlink(missing_ok=True)
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    release_manager._atomic_bytes(path,content,0o600)
            # Restore live readers only once after the JSON rollback.
            config_transaction.refresh_changed_controller_readers(core.CONTROLLER_KINDS,strict=False)
            raise
    return {'message':'All four controller configurations imported successfully.'}


def restore_default_controllers(confirmed=False):
    """Restore bundled button mappings only; preserve custom actions and all other settings.

    The existing multi-controller import validates every profile and rolls back
    a partial write or failed reader restart. No mapped action is executed.
    """
    if confirmed is not True:
        raise ValueError('Confirm restoration of default controller mappings')
    steam_doc=json.loads((core.BASE/'BCM-Controller-Shortcuts/src/steam.json').read_text(encoding='utf-8'))
    generic_doc=json.loads((core.BASE/'BCM-Controller-Shortcuts/src/generic.json').read_text(encoding='utf-8'))
    defaults={'steam':copy.deepcopy(steam_doc['bindings'])}
    defaults.update({kind:copy.deepcopy(generic_doc['profiles'][kind])
                     for kind in ('dualsense','dualshock4','xbox')})
    try:
        import_portable_profile('controllers',{
            'format':PROFILE_FORMAT,'schema':PROFILE_SCHEMA,
            'section':'controllers','data':defaults})
    except ValueError as exc:
        if 'alias' in str(exc).lower():
            raise ValueError('A default action is missing its alias. Restore default aliases first. '+str(exc)) from exc
        raise
    return {'message':'Default controller mappings restored for all four controller profiles. Personal custom actions and other settings are unchanged.'}


def restore_default_keyboard(confirmed=False):
    """Restore only the built-in keyboard shortcuts; keep aliases and services."""
    if confirmed is not True:
        raise ValueError('Confirm restoration of default keyboard shortcuts')
    try:
        result=manager_keyboard.save_hotkeys(copy.deepcopy(core.HOTKEY_DEFAULT))
    except ValueError as exc:
        if 'alias' in str(exc).lower():
            raise ValueError('A default action is missing its alias. Restore default aliases first. '+str(exc)) from exc
        raise
    return {'message':'Default keyboard shortcuts restored. Other settings are unchanged.',
            'conflicts':result.get('conflicts',[])}
