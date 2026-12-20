"""Portable full-configuration backup, preview and transactional restore for the Manager.

Excludes paired devices, invitations, TLS certificates/keys, DNS tokens,
hardware wake ledgers, dependency ledgers and file-transfer staging.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import os
from urllib.parse import urlsplit
import re

import component_state
from components import FEATURES, PACKAGE_CHOICES, CONTROLLER_RUNTIME, component_id
import release_manager

FORMAT = 'bazzite-companion-backup'
SCHEMA = 1
MAX_BACKUP_BYTES = 1_048_576
SECTIONS = frozenset({
    'displays', 'controllers', 'keyboard', 'aliases',
    'favorites', 'customActions', 'componentState','appearance','desktop','automations','streaming','inventory',
})
FORBIDDEN_KEYS = frozenset({
    'connections', 'devices', 'invite', 'token', 'tokens',
    'certificate', 'key', 'privateKey', 'dnsToken', 'transfers',
})


def _controller_inventory(home):
    """Provide a review list without exporting hardware addresses or wake ownership."""
    import wake_on_controller
    state = wake_on_controller.wake_monitor_settings(home)
    mappings = {name:state.get(name,{}) for name in ('aliases','wakeDesired','audioOutput','classifications')}
    keys = sorted(set().union(*mappings.values(),state.get('excluded',[])))
    return [dict(name=mappings['aliases'].get(key) or mappings['classifications'].get(key,{}).get('name','Controller'),
                 classification=mappings['classifications'].get(key,{}).get('classification'),
                 wake=mappings['wakeDesired'].get(key),audio=mappings['audioOutput'].get(key),
                 gameModeExcluded=key in state.get('excluded',[])) for key in keys]


def _installation(bcm):
    import remote_access, service_maintenance
    installed = [k for k,v in bcm.installed_components().items() if v]
    if bcm.installed_universal():
        installed.append(CONTROLLER_RUNTIME)
    connections = remote_access.connections()
    https = connections.get('https',{})
    return dict(installed=installed,remotePaused=service_maintenance.remote_paused(bcm.HOME),
                connections=[k for k,v in connections.items() if v.get('enabled')],
                httpInterface=connections.get('http',{}).get('interface',''),
                httpsHost=urlsplit(https.get('endpoint','')).hostname or '',
                provider=https.get('acmeProvider',''))


def _requirements(sections):
    import remote_acme, remote_access
    inventory = sections.get('inventory',{})
    if not isinstance(inventory,dict):
        raise ValueError('Invalid installation inventory.')
    installed = inventory.get('installed',[])
    connections = inventory.get('connections',[])
    if (not isinstance(installed,list) or not all(isinstance(k,str) for k in installed)
            or not isinstance(connections,list) or not all(isinstance(k,str) and k in remote_access.CONNECTIONS for k in connections)):
        raise ValueError('Invalid component or connection selection.')
    modules = set(map(component_id,installed))
    if connections or 'streaming' in sections:
        modules.add('bcm-remote')
    packages = [k for k,v in PACKAGE_CHOICES.items() if k!='system-features' and modules.intersection(v)]
    disabled = sections.get('componentState',{}).get('disabled',[])
    services = {}
    if 'bcm-remote' in packages:
        services['bcm-remote'] = inventory.get('remotePaused',False) is False and 'bcm-remote' not in disabled
    for package,feature in [('input-keyboard','keyboard-shortcuts'),('input-controller','controller-input')]:
        if package in packages:
            services[feature] = feature not in disabled
    interface = inventory.get('httpInterface','')
    host = inventory.get('httpsHost','')
    provider = inventory.get('provider','')
    if (not isinstance(interface,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{0,64}',interface)
            or not isinstance(host,str) or host and not remote_access.HOST.fullmatch(host)
            or not isinstance(provider,str) or provider and provider not in remote_acme.PROVIDERS):
        raise ValueError('Invalid network settings in backup.')
    return dict(components=packages,services=services,connections=sorted(set(connections)),
                interface=interface,hostname=host,provider=provider,
                streaming='streaming' in sections and 'remote-streaming' not in disabled
                and inventory.get('streamingConfigured',True) is True)


def restore_prepared(bcm,document,confirmed):
    """Manager entry point. Recheck installed resources after the interactive installer."""
    import remote_streaming
    if not confirmed:
        raise ValueError('Confirm the restore first.')
    preview = preview_backup(bcm,document)
    required = preview['requirements']
    with release_manager.installation_lock():
        state = bcm.response_state()
        for key in ['system-features',*required['components']]:
            package = state['packages'][key]
            if package['pendingInstall'] or package['pendingRemoval']:
                raise ValueError('Restart Bazzite, then select the same backup to resume. No settings were replaced.')
            if not package['installed'] or package['missing']:
                raise ValueError('Repair '+key+' in Install & Updates before restoring. No settings were replaced.')
        if 'bcm-remote' in required['components']:
            remote_streaming.require_capture_idle()
        if 'streaming' in preview['sections']:
            if not remote_streaming.settings().get('managed'):
                raise ValueError('Set up managed Sunshine before restoring. External Sunshine settings were kept.')
        if preview['skippedCustomActions']:
            raise ValueError('Import the missing custom scripts listed in the preview and retry. No settings were replaced.')
        if any(entry.get('script')=='bcm-automation.py' for entry in
               document['sections'].get('customActions',{}).get('actions',{}).values() if isinstance(entry,dict)):
            backend = bcm.BIN.parent/'backend/automation.py'
            if not backend.is_file() or backend.is_symlink():
                raise ValueError('Repair System Features to install the automation backend before restoring.')
        result = restore_backup(bcm,document,confirmed=True)
    import remote_access, service_maintenance, bcm_paths
    units = {'bcm-remote':[bcm_paths.REMOTE_UNIT], 'controller-input':[bcm_paths.STEAM_UNIT,bcm_paths.GAMEPAD_UNIT],
             'keyboard-shortcuts':[bcm_paths.KEYBOARD_UNIT]}
    changes = {}
    for feature,enabled in required['services'].items():
        statuses = [service_maintenance.unit_info(unit,bcm.HOME) for unit in units[feature]]
        if any(s['enablement']!=('enabled' if enabled else 'disabled') or
               s['active']!=('active' if enabled else 'inactive') for s in statuses) or (
               feature=='bcm-remote' and service_maintenance.remote_paused(bcm.HOME)==enabled):
            changes[feature] = enabled
    config = remote_streaming.settings() if required['streaming'] else {}
    result['activate'] = changes
    result['configureStreaming'] = required['streaming'] and (
        not (config.get('hostId') and config.get('appId')) or remote_streaming.bridge_pairing_status(config) is False)
    result['connections'] = list(required['connections']) if required['services'].get('bcm-remote') else []
    if 'https' in result['connections']:
        saved = remote_access.connection('https')
        host = required['hostname']
        if not saved or host and urlsplit(saved.get('endpoint','')).hostname!=host:
            result['connections'].remove('https')
            draft = remote_access.ROOT/'https-setup-draft.json'
            if not saved and host and required['provider'] and not draft.exists():
                try:
                    remote_access.write(draft,dict(hostname=host,provider=required['provider'],interface='',manageDns=False))
                except OSError:
                    result['warnings'].append('Could not save the HTTPS setup draft.')
            result['warnings'].append('Local HTTPS needs a matching certificate. Open Remote → Connections to finish setup.')
    return result


def export_backup(bcm):
    """Export all portable Manager settings without credentials or host secrets."""
    import automation, desktop_tools, manager_preferences, remote_streaming, remote_access, bcm_paths
    with bcm.controller_config_lock():
        streaming = remote_access.read(bcm_paths.streaming_dir(bcm.CONF)/'settings.json',{})
        grants = remote_access.read(bcm.CONF/'remote-integrations.json',{}).get('items',{})
        sections = {
            'appearance': manager_preferences.settings(bcm.CONF/'manager-ui.json'),
            'desktop': desktop_tools.settings(),
            'automations': automation.portable(),
            'inventory': {
                'controllerPreferences':_controller_inventory(bcm.HOME),
                **_installation(bcm),
                'streamingConfigured':bool(streaming.get('hostId') and streaming.get('appId')),
                'integrations':[{'name':r['name'],'platform':r['platform'],'actions':list(r['actions'])} for r in grants.values()],
                'notifications':[{k:d['push'][k] for k in ('categories','threshold')} for d in remote_access.devices().values() if d.get('push')]
            },
            **({'streaming':remote_streaming.stored_preferences(streaming)} if streaming.get('managed') else {}),
            'displays': copy.deepcopy(bcm.get_screens()['doc']),
            'controllers': {
                'bindings': {kind: copy.deepcopy(bcm.controller_bindings(kind))
                             for kind in bcm.CONTROLLER_KINDS},
                'preferredController': bcm.preferred_controller(),
                'sync': bool(bcm.controller_sync_preference()),
            },
            'keyboard': copy.deepcopy(bcm.get_hotkeys()),
            'aliases': copy.deepcopy(bcm.ALIASES.load_preferences()),
            'favorites': copy.deepcopy(bcm.action_favorites()),
            'customActions': copy.deepcopy(bcm.load_custom_actions()),
            'componentState': copy.deepcopy(component_state.read(bcm.HOME)),
        }
    return {
        'format': FORMAT,
        'schema': SCHEMA,
        'appVersion': bcm.APP_VERSION,
        'exportedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'sections': sections,
    }


def _validate_document(bcm, document):
    if not isinstance(document, dict):
        raise ValueError('Choose a valid Bazzite Companion backup JSON file.')
    if document.get('format') != FORMAT or type(document.get('schema')) is not int or document['schema'] != SCHEMA:
        raise ValueError('Unsupported backup format or schema version.')
    raw_sections = document.get('sections')
    if not isinstance(raw_sections, dict) or not raw_sections:
        raise ValueError('Backup file contains no configuration sections.')
    unknown = set(raw_sections) - SECTIONS
    if unknown:
        if unknown & FORBIDDEN_KEYS:
            raise ValueError('Backup file contains unsupported sensitive sections.')
        raise ValueError('Backup file contains unrecognized sections: ' + ', '.join(sorted(unknown)))

    warnings = []
    summary = {}
    validated = {}

    import automation, desktop_tools, manager_preferences, remote_streaming
    if 'appearance' in raw_sections:
        prefs = raw_sections['appearance']
        if not isinstance(prefs,dict) or prefs.get('theme') not in manager_preferences.THEMES or type(prefs.get('startMaximized'))!=bool:
            raise ValueError('Invalid Manager preferences.')
        validated['appearance'] = {k:prefs[k] for k in ('theme','startMaximized')}
    if 'desktop' in raw_sections:
        if not isinstance(raw_sections['desktop'],dict):
            raise ValueError('Invalid desktop preferences.')
        validated['desktop'] = desktop_tools.validate(raw_sections['desktop'])
    if 'automations' in raw_sections:
        validated['automations'] = automation.imported(raw_sections['automations'])
        summary['automations'] = len(validated['automations'])
        if summary['automations']:
            warnings.append('Restored automations are disabled. Review and save apps, then routines and triggers. Register shortcuts again.')
    if 'streaming' in raw_sections:
        prefs = raw_sections['streaming']
        if not isinstance(prefs,dict) or set(prefs)-set(remote_streaming.PREFERENCE_KEYS):
            raise ValueError('Invalid streaming preferences.')
        validated['streaming'] = remote_streaming.stored_preferences({'sunshine':prefs})
        validated['streaming']['adapter_name']='auto'
        warnings.append('Managed streaming uses automatic adapter selection after restore.')
    if 'inventory' in raw_sections:
        warnings.append('Controller hardware, push subscriptions and integration grants are reference information only. Sign in again if required.')
    for section in ('appearance','desktop','streaming'):
        if section in validated:
            summary[section] = len(validated[section])

    # 1. Display profiles
    if 'displays' in raw_sections:
        displays = raw_sections['displays']
        if not isinstance(displays, dict):
            raise ValueError('Invalid display profiles section.')
        validated['displays'] = bcm.SCREENS.validate(copy.deepcopy(displays))
        summary['displays'] = len(validated['displays'].get('profiles', {}))
    future_profiles = (validated['displays']['profiles'] if 'displays' in validated
                       else bcm.get_screens()['doc'].get('profiles', {}))

    # 2. Custom action metadata (never bundle or execute scripts from backups)
    skipped_custom = {}
    if 'customActions' in raw_sections:
        custom = raw_sections['customActions']
        if not isinstance(custom, dict) or not isinstance(custom.get('actions'), dict) or len(custom['actions']) > 64:
            raise ValueError('Invalid custom actions section.')
        kept = {}
        for action_id, entry in custom['actions'].items():
            if not isinstance(action_id, str) or not re.fullmatch(bcm.CUSTOM_ID_RE, action_id):
                raise ValueError('Invalid custom action ID in backup: ' + str(action_id))
            filename, args = bcm.custom_action_entry(entry)
            category = entry.get('category', 'custom') if isinstance(entry, dict) else 'custom'
            if category not in ('custom', 'audio', 'clipboard', 'displays', 'power', 'session', 'steam', 'system'):
                raise ValueError('Invalid custom action category in backup.')
            try:
                if filename=='bcm-automation.py':
                    row = validated.get('automations',{}).get(args[0]) if len(args)==2 else None
                    if not row or row['kind'] not in ('routine','launch') or not re.fullmatch('[a-f0-9]{64}',args[1]):
                        raise ValueError('Missing automation reference.')
                    path = bcm.CUSTOM_BIN/filename
                    if bcm.CUSTOM_BIN.is_symlink() or path.is_symlink() or path.exists() and (
                            not path.is_file() or path.stat().st_size!=len(automation.WRAPPER)
                            or path.read_bytes()!=automation.WRAPPER or not os.access(path,os.X_OK)):
                        raise ValueError('Conflicting local automation script.')
                    # The imported row gets a new revision and is disabled. Preserve
                    # the original wrapper arguments so saved action IDs survive restore.
                else:
                    bcm.valid_custom_script(filename)
            except ValueError:
                skipped_custom[action_id] = filename
                warnings.append(
                    f'Custom action "{action_id}" skipped because script "{filename}" is not installed in this PC’s actions folder.'
                )
                continue
            kept[action_id] = {'script': filename, 'args': args, 'category': category}
        validated['customActions'] = {'actions': kept}
        summary['customActions'] = len(kept)
    future_actions = (validated['customActions']['actions'] if 'customActions' in validated
                      else bcm.load_custom_actions().get('actions', {}))

    # 3. Action aliases (validated against future display profiles & custom actions)
    if 'aliases' in raw_sections:
        aliases = raw_sections['aliases']
        if (not isinstance(aliases, dict) or set(aliases) - {'version', 'overrides', 'extra'}
                or aliases.get('version') != 1
                or not isinstance(aliases.get('overrides'), dict)
                or not isinstance(aliases.get('extra'), dict)):
            raise ValueError('Invalid action aliases section.')
        if len(aliases['overrides']) > 256 or len(aliases['extra']) > 256:
            raise ValueError('Too many action aliases in backup.')
        for target, name in aliases['overrides'].items():
            if (not isinstance(target, str) or len(target) > 150
                    or not isinstance(name, str) or (name and not bcm.ALIASES.SAFE_ALIAS.fullmatch(name))):
                raise ValueError('Invalid alias override in backup.')
        for name, target in aliases['extra'].items():
            if (not isinstance(name, str) or not bcm.ALIASES.SAFE_ALIAS.fullmatch(name)
                    or not isinstance(target, str) or len(target) > 150):
                raise ValueError('Invalid extra alias in backup.')
        clean_aliases = {
            'version': 1,
            'overrides': copy.deepcopy(aliases['overrides']),
            'extra': copy.deepcopy(aliases['extra']),
        }
        bcm.ALIASES.validate_aliases(preferences=clean_aliases, profiles=future_profiles, actions=future_actions)
        validated['aliases'] = clean_aliases
        summary['aliases'] = len(clean_aliases['overrides']) + len(clean_aliases['extra'])
    future_aliases = validated['aliases'] if 'aliases' in validated else bcm.ALIASES.load_preferences()

    _, future_alias_map = bcm.ALIASES._registry(
        preferences=future_aliases, profiles=future_profiles, actions=future_actions,
    )
    future_eligible = {'target:' + target for target in future_alias_map.values()}
    future_targets = bcm.ALIASES.available_targets(future_profiles, future_actions)

    def _future_command(action):
        if isinstance(action, str) and action.startswith('target:'):
            target = action.removeprefix('target:')
            if target in future_targets or target.startswith('hdr:'):
                return [str(bcm.BIN / 'bcm-action'), '--target', target]
        return bcm.action_command(action)

    # 4. Controller mappings & preferences
    if 'controllers' in raw_sections:
        ctrl = raw_sections['controllers']
        if not isinstance(ctrl, dict):
            raise ValueError('Invalid controllers section.')
        bindings = ctrl.get('bindings')
        if not isinstance(bindings, dict) or set(bindings) != set(bcm.CONTROLLER_KINDS):
            raise ValueError('Controllers section must include Steam, DualSense, DualShock 4 and Xbox mappings.')
        preferred = ctrl.get('preferredController', bcm.preferred_controller())
        if preferred not in bcm.CONTROLLER_KINDS:
            raise ValueError('Invalid preferred controller in backup.')
        sync_pref = ctrl.get('sync', bcm.controller_sync_preference())
        if type(sync_pref) is not bool:
            raise ValueError('Invalid controller synchronization preference in backup.')

        identities = {}
        total_bindings = 0
        for kind, rows in bindings.items():
            if not isinstance(rows, list) or len(rows) > 80:
                raise ValueError(f'Invalid number of {kind} mappings in backup.')
            total_bindings += len(rows)
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError(f'Invalid {kind} mapping entry in backup.')
                action = row.get('action')
                if action not in future_eligible:
                    custom_id = action.removeprefix('target:custom:') if isinstance(action, str) else ''
                    if custom_id in skipped_custom:
                        raise ValueError(
                            f'Import custom script "{skipped_custom[custom_id]}" before restoring mappings that use "{custom_id}".'
                        )
                    raise ValueError(f'Controller mapping for {kind} references an unavailable or unaliased action: {action}')
                if not isinstance(row.get('name'), str) or len(row['name']) > 100:
                    raise ValueError('Invalid controller mapping name in backup.')
                if not isinstance(row.get('enabled', True), bool):
                    raise ValueError('Invalid controller mapping enabled state in backup.')
                uid = row.get('sync_id')
                if uid:
                    previous = identities.setdefault(uid, action)
                    if previous != action:
                        raise ValueError('Conflicting synchronized mapping identity across controller profiles.')
            path, fallback, _, reader = bcm.controller_path(kind)
            doc = json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
            for row in rows:
                action = row['action']
                if action not in doc['actions']:
                    command = _future_command(action)
                    if command is None:
                        raise ValueError('Unknown action in backup: ' + str(action))
                    doc['actions'][action] = command
            if kind == 'steam':
                doc['bindings'] = copy.deepcopy(rows)
            else:
                doc['profiles'][kind] = copy.deepcopy(rows)
            bcm.CONTROLLER.validate_basic(doc, kind)
            if reader.is_file():
                bcm.CONTROLLER.validate_with_reader(doc, kind, reader)
        validated['controllers'] = {
            'bindings': copy.deepcopy(bindings),
            'preferredController': preferred,
            'sync': sync_pref,
        }
        summary['controllers'] = total_bindings

    # 5. Keyboard shortcuts
    if 'keyboard' in raw_sections:
        hotkeys = raw_sections['keyboard']
        if not isinstance(hotkeys, dict):
            raise ValueError('Invalid keyboard shortcuts section.')
        bindings_list = hotkeys.get('bindings')
        if isinstance(bindings_list, list):
            for row in bindings_list:
                action = row.get('action') if isinstance(row, dict) else None
                custom_id = action.removeprefix('target:custom:') if isinstance(action, str) else ''
                if custom_id in skipped_custom:
                    raise ValueError(
                        f'Import custom script "{skipped_custom[custom_id]}" before restoring keyboard shortcuts that use "{custom_id}".'
                    )
                if isinstance(action, str) and action not in future_eligible:
                    raise ValueError(f'Keyboard shortcut references an unavailable or unaliased action: {action}')
        # Validate structure and key syntax without touching disk
        bcm.validate_hotkeys(
            copy.deepcopy(hotkeys),
            aliases=future_eligible,
            custom_actions=future_actions,
            screen_profiles=future_profiles,
        )
        validated['keyboard'] = copy.deepcopy(hotkeys)
        summary['keyboard'] = len(hotkeys.get('bindings', []))

    # 6. Action favorites
    if 'favorites' in raw_sections:
        favorites = raw_sections['favorites']
        if (not isinstance(favorites, dict) or len(favorites) > 256 or any(
                not isinstance(key, str) or not bcm.ACTIONS_FAVORITE_ID.fullmatch(key)
                or not isinstance(label, str) or len(label) > 64
                or any(ord(char) < 32 or ord(char) == 127 for char in label)
                for key, label in favorites.items())):
            raise ValueError('Invalid action favorites section in backup.')
        validated['favorites'] = copy.deepcopy(favorites)
        summary['favorites'] = len(favorites)

    # 7. Feature activation state
    if 'componentState' in raw_sections:
        state = raw_sections['componentState']
        disabled = state.get('disabled') if isinstance(state, dict) else None
        if not isinstance(disabled, list) or any(not isinstance(item, str) for item in disabled):
            raise ValueError('Invalid component state section in backup.')
        normalized = [component_id(item) for item in disabled]
        if any(item not in FEATURES for item in normalized):
            raise ValueError('Unknown feature in component state section.')
        validated['componentState'] = {'disabled': sorted(set(normalized))}
        summary['componentState'] = len(validated['componentState']['disabled'])

    # If aliases are restored without replacing controllers or keyboard, ensure
    # existing assigned mappings are not orphaned.
    if 'aliases' in validated:
        if 'controllers' not in validated:
            for kind in bcm.CONTROLLER_KINDS:
                for row in bcm.controller_bindings(kind):
                    if row.get('action') not in future_eligible:
                        raise ValueError('Backup aliases would orphan an existing controller mapping: ' + str(row.get('action')))
        if 'keyboard' not in validated:
            for row in bcm.get_hotkeys().get('bindings', []):
                if row.get('action') not in future_eligible:
                    raise ValueError('Backup aliases would orphan an existing keyboard shortcut: ' + str(row.get('action')))

    return {
        'validated': validated,
        'requirements': _requirements(raw_sections),
        'summary': summary,
        'warnings': warnings,
        'skippedCustomActions': skipped_custom,
        'appVersion': str(document.get('appVersion', ''))[:32],
        'exportedAt': str(document.get('exportedAt', ''))[:32],
    }


def preview_backup(bcm, document):
    """Validate a backup bundle and describe what restoring it would change."""
    with bcm.controller_config_lock():
        plan = _validate_document(bcm, document)
    return {
        'ok': True,
        'requirements': plan['requirements'],
        'appVersion': plan['appVersion'],
        'exportedAt': plan['exportedAt'],
        'sections': sorted(plan['validated'].keys()),
        'counts': plan['summary'],
        'warnings': plan['warnings'],
        'skippedCustomActions': plan['skippedCustomActions'],
    }


def _snapshot_files(paths):
    originals = {}
    for path in paths:
        if path in originals:
            continue
        if path.is_symlink():
            raise ValueError('Configuration file must not be a symlink: ' + str(path))
        originals[path] = path.read_bytes() if path.is_file() else None
    return originals


def _rollback_files(originals):
    for path, content in originals.items():
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            release_manager._atomic_bytes(path, content, 0o600)


def restore_backup(bcm, document, *, confirmed=False):
    """Transactionally restore validated configuration sections with rollback on error."""
    if confirmed is not True:
        raise ValueError('Confirm replacing the current configuration before restoring.')
    with bcm.controller_config_lock():
        plan = _validate_document(bcm, document)
        validated = plan['validated']
        import remote_access, bcm_paths, remote_streaming
        stream_path = bcm_paths.streaming_dir(bcm.CONF)/'settings.json'
        touched = [
            bcm.CONF/'manager-ui.json',bcm.CONF/'desktop-tools.json',bcm.CONF/'automations.json',
            *([stream_path] if 'streaming' in validated else []),
            bcm.CONF / 'displays.json',
            bcm.custom_actions_path(),
            bcm.ALIASES.PREFERENCES,
            bcm.CONF / 'hotkeys.json',
            bcm.CONF / 'action-favorites.json',
            bcm.CONF / 'remote-controller-preference.json',
            bcm.PREFERRED_CONTROLLER_FILE,
            component_state.state_path(bcm.HOME),
            *(bcm.controller_path(kind)[0] for kind in bcm.CONTROLLER_KINDS),
        ]
        import automation, desktop_tools
        wrapper = bcm.CUSTOM_BIN/'bcm-automation.py'
        create = any(entry['script']==wrapper.name for entry in validated.get('customActions',{}).get('actions',{}).values()) and not wrapper.exists()
        originals = _snapshot_files(touched)
        created = False
        try:
            if create:
                bcm.CUSTOM_BIN.mkdir(mode=0o700,parents=True,exist_ok=True)
                with os.fdopen(os.open(wrapper,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o700),'wb') as out:
                    created = True
                    out.write(automation.WRAPPER)
            for section,filename in (('appearance','manager-ui.json'),('desktop','desktop-tools.json'),('automations','automations.json')):
                if section in validated:
                    remote_access.write(bcm.CONF/filename,validated[section])
            if 'streaming' in validated:
                config = remote_access.read(stream_path,{})
                if config.get('managed'):
                    remote_streaming._store_preferences(config,validated['streaming'])
                    remote_access.write(stream_path,config)
                else:
                    plan['warnings'].append('Configure managed streaming before importing encoder settings.')
            if 'displays' in validated:
                bcm.save_screens(validated['displays'])
            if 'customActions' in validated:
                bcm.backup_atomic(bcm.custom_actions_path(), validated['customActions'])
            if 'aliases' in validated:
                bcm.backup_atomic(bcm.ALIASES.PREFERENCES, validated['aliases'])
            if any(key in validated for key in ('displays', 'customActions', 'aliases')):
                bcm.ALIASES.sync_aliases()
            if 'controllers' in validated:
                ctrl = validated['controllers']
                for kind in bcm.CONTROLLER_KINDS:
                    bcm.save_controller(kind, copy.deepcopy(ctrl['bindings'][kind]), sync=False, restart_reader=False)
                bcm.set_preferred_controller(ctrl['preferredController'])
                bcm.save_controller_sync_preference(ctrl['sync'])
                bcm.refresh_changed_controller_readers(bcm.CONTROLLER_KINDS)
            if 'keyboard' in validated:
                bcm.save_hotkeys(validated['keyboard'])
            if 'favorites' in validated:
                bcm.save_action_favorites(validated['favorites'])
            if 'componentState' in validated:
                desired_disabled = set(validated['componentState']['disabled'])
                for feature in sorted(FEATURES):
                    component_state.set_enabled(feature, feature not in desired_disabled, bcm.HOME)
            if 'desktop' in validated and release_manager.APP_FILE.is_file():
                desktop_tools.startup(validated['desktop']['autostart'],bcm.HOME)
        except Exception:
            if created:
                wrapper.unlink(missing_ok=True)
            _rollback_files(originals)
            try:
                bcm.ALIASES.sync_aliases()
            except (OSError, ValueError, RuntimeError):
                pass
            try:
                bcm.refresh_changed_controller_readers(bcm.CONTROLLER_KINDS, strict=False)
            except (OSError, ValueError, RuntimeError):
                pass
            raise
    return {
        'message': 'Configuration backup restored. No display layout or service credentials were changed.',
        'sections': sorted(validated.keys()),
        'counts': plan['summary'],
        'warnings': plan['warnings'],
    }
