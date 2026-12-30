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
import wake_on_controller
from components import FEATURES, PACKAGE_CHOICES, CONTROLLER_RUNTIME, component_id
from config_transaction import owned_links, refresh_changed_controller_readers, restore_links, rollback_files, snapshot_files
import manager_actions
import manager_catalog
import manager_components
import manager_controllers
import manager_core as core
import manager_displays
import manager_keyboard
import manager_state
import release_manager

FORMAT = 'bazzite-companion-backup'
SCHEMA = 1
MAX_BACKUP_BYTES = 1_048_576
SECTIONS = frozenset({
    'knownControllers','devicePreferences','quickPanel','gameModeDisplay','displays', 'controllers', 'keyboard', 'aliases',
    'favorites', 'customActions', 'componentState','appearance','desktop','automations','streaming','inventory',
})
FORBIDDEN_KEYS = frozenset({
    'connections', 'devices', 'invite', 'token', 'tokens',
    'certificate', 'key', 'privateKey', 'dnsToken', 'transfers',
})


def _controller_inventory(home):
    """Provide a review list without exporting hardware addresses or wake ownership."""
    state = wake_on_controller.wake_monitor_settings(home)
    mappings = {name:state.get(name,{}) for name in ('aliases','wakeDesired','audioOutput','classifications')}
    keys = sorted(set().union(*mappings.values()))
    return [dict(name=mappings['aliases'].get(key) or mappings['classifications'].get(key,{}).get('name','Controller'),
                 classification=mappings['classifications'].get(key,{}).get('classification'),
                 wake=mappings['wakeDesired'].get(key),audio=mappings['audioOutput'].get(key)) for key in keys]


def _device_preferences(home):
    state = wake_on_controller.wake_monitor_settings(home)
    known = {**wake_on_controller.registered_usb_inventory(state),**state.get('pairedDevices',{}),
             **wake_on_controller.classification_inventory(state),**state.get('rememberedDevices',{})}
    devices = {}
    for key in set().union(*(state.get(field,{}) for field in ('aliases','classifications','hidden','rememberedDevices'))):
        info = known.get(key,{})
        override = state.get('classifications',{}).get(key,{})
        devices[key] = dict(name=info.get('name') or state.get('knownControllers',{}).get(key,'Device'),
            connection=info.get('connection','Bluetooth' if key.startswith('bt-') else 'USB'),
            automatic=info.get('automatic',wake_on_controller.UNCLASSIFIED),
            alias=state.get('aliases',{}).get(key,''),hidden=key in state.get('hidden',{}),
            audioLinks=state.get('audioLinks',{}).get(key,[]),audioReferences=state.get('audioReferences',{}).get(key,[]),
            deviceType=override.get('deviceType') or override.get('classification','Automatic'))
    return dict(devices=devices,selections=state.get('knownSelections',{}))


def _validate_devices(data):
    def text(value,limit):
        return isinstance(value,str) and 0<len(value)<=limit and value.isprintable()
    wake = wake_on_controller
    if not isinstance(data,dict) or set(data)!={'devices','selections'} or not all(isinstance(v,dict) for v in data.values()):
        raise ValueError('Invalid device preferences.')
    for key,row in data['devices'].items():
        if (not re.fullmatch(r'(usb|bt)-[0-9a-f]{32}',key) or not isinstance(row,dict)
                or set(row)!={'name','connection','automatic','alias','hidden','deviceType','audioLinks','audioReferences'}
                or not isinstance(row['audioReferences'],list) or len(row['audioReferences'])>128
                or not isinstance(row['audioLinks'],list) or len(row['audioLinks'])>2
                or any(not isinstance(token,str) or not re.fullmatch('[a-f0-9]{64}',token) for token in row['audioLinks']+row['audioReferences'])
                or not text(row['name'],256) or row['alias']!='' and not text(row['alias'],64)
                or row['connection'] not in ('Bluetooth','USB','Wireless',wake.RECEIVER)
                or row['automatic'] not in wake.DEVICE_CLASSES or type(row['hidden']) is not bool
                or row['deviceType'] not in (*wake.DEVICE_TYPE_OPTIONS,*wake.DEVICE_CLASSES)):
            raise ValueError('Invalid device preference.')
    for field,items in data['selections'].items():
        if (field not in ('input','output','display') or not isinstance(items,dict) or len(items)>128
                or any(not re.fullmatch('[a-f0-9]{64}',k) or not text(v,256) for k,v in items.items())):
            raise ValueError('Invalid saved selector.')
    return data


def _restore_devices(state,data):
    for field,items in data['selections'].items():
        memory = state.setdefault('knownSelections',{}).setdefault(field,{})
        memory.update(items)
        while len(memory)>128:
            del memory[next(iter(memory))]
    for key,row in data['devices'].items():
        info = {name:row[name] for name in ('name','connection','automatic')}
        state.setdefault('rememberedDevices',{})[key] = info
        for field,value in [('aliases',row['alias']),('hidden',row['hidden'])]:
            state.setdefault(field,{}).pop(key,None)
            if value:
                state[field][key] = value
        for field in ('audioLinks','audioReferences'):
            if row[field]:
                state.setdefault(field,{})[key] = row[field]
        if row['hidden']:
            state.setdefault('wakeDesired',{})[key] = False
        kind = row['deviceType']
        classes = state.setdefault('classifications',{})
        classes.pop(key,None)
        if kind!='Automatic':
            classes[key] = dict(device=info,classification=wake_on_controller.DEVICE_TYPE_TO_CLASS.get(kind,kind))
            if kind in wake_on_controller.DEVICE_TYPE_OPTIONS:
                classes[key]['deviceType'] = kind


def _installation():
    import remote_access
    import service_maintenance
    installed = [k for k,v in manager_components.installed_components().items() if v]
    if core.installed_universal():
        installed.append(CONTROLLER_RUNTIME)
    connections = remote_access.connections()
    https = connections.get('https',{})
    return dict(installed=installed,remotePaused=service_maintenance.remote_paused(core.HOME),
                connections=[k for k,v in connections.items() if v.get('enabled')],
                httpInterface=connections.get('http',{}).get('interface',''),
                httpsHost=urlsplit(https.get('endpoint','')).hostname or '',
                provider=https.get('acmeProvider',''))


def _requirements(sections):
    import remote_acme
    import remote_access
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


def restore_prepared(document,confirmed):
    """Manager entry point. Recheck installed resources after the interactive installer."""
    import remote_streaming
    if not confirmed:
        raise ValueError('Confirm the restore first.')
    preview = preview_backup(document)
    required = preview['requirements']
    with release_manager.installation_lock():
        state = manager_state.response_state()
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
            backend = core.BIN.parent/'backend/automation.py'
            if not backend.is_file() or backend.is_symlink():
                raise ValueError('Repair System Features to install the automation backend before restoring.')
        result = restore_backup(document,confirmed=True)
    import remote_access
    import service_maintenance
    import bcm_paths
    units = {'bcm-remote':[bcm_paths.REMOTE_UNIT], 'controller-input':[bcm_paths.STEAM_UNIT,bcm_paths.GAMEPAD_UNIT],
             'keyboard-shortcuts':[bcm_paths.KEYBOARD_UNIT]}
    changes = {}
    for feature,enabled in required['services'].items():
        statuses = [service_maintenance.unit_info(unit,core.HOME) for unit in units[feature]]
        if any(s['enablement']!=('enabled' if enabled else 'disabled') or
               s['active']!=('active' if enabled else 'inactive') for s in statuses) or (
               feature=='bcm-remote' and service_maintenance.remote_paused(core.HOME)==enabled):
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


def export_backup():
    """Export all portable Manager settings without credentials or host secrets."""
    import automation
    import desktop_tools
    import manager_preferences
    import remote_streaming
    import remote_access
    import bcm_paths
    with core.controller_config_lock():
        streaming = remote_access.read(bcm_paths.streaming_dir(core.CONF)/'settings.json',{})
        grants = remote_access.read(core.CONF/'remote-integrations.json',{}).get('items',{})
        sections = {
            'quickPanel': manager_preferences.quick_panel_layout(core.CONF/'quick-panel.json'),
            'gameModeDisplay': bcm_paths.managed_game_output(core.HOME) or '',
            'appearance': manager_preferences.settings(core.CONF/'manager-ui.json'),
            'desktop': desktop_tools.settings(),
            'automations': automation.portable(),
            'devicePreferences': _device_preferences(core.HOME),
            'knownControllers': wake_on_controller.wake_monitor_settings(core.HOME).get('knownControllers',{}),
            'inventory': {
                'controllerPreferences':_controller_inventory(core.HOME),
                **_installation(),
                'streamingConfigured':bool(streaming.get('hostId') and streaming.get('appId')),
                'integrations':[{'name':r['name'],'platform':r['platform'],'actions':list(r['actions'])} for r in grants.values()],
                'notifications':[{k:d['push'][k] for k in ('categories','threshold')} for d in remote_access.devices().values() if d.get('push')]
            },
            **({'streaming':remote_streaming.stored_preferences(streaming)} if streaming.get('managed') else {}),
            'displays': copy.deepcopy(manager_displays.get_screens()['doc']),
            'controllers': {
                'bindings': {kind: copy.deepcopy(manager_controllers.controller_bindings(kind))
                             for kind in core.CONTROLLER_KINDS},
                'preferredController': manager_controllers.preferred_controller(),
                'sync': bool(manager_controllers.controller_sync_preference()),
            },
            'keyboard': copy.deepcopy(manager_keyboard.get_hotkeys()),
            'aliases': copy.deepcopy(core.ALIASES.load_preferences()),
            'favorites': copy.deepcopy(manager_catalog.action_favorites()),
            'customActions': copy.deepcopy(manager_actions.load_custom_actions()),
            'componentState': copy.deepcopy(component_state.read(core.HOME)),
        }
    return {
        'format': FORMAT,
        'schema': SCHEMA,
        'appVersion': core.APP_VERSION,
        'exportedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'sections': sections,
    }


def _validate_document(document):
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

    import automation
    import desktop_tools
    import manager_preferences
    import remote_streaming
    if 'devicePreferences' in raw_sections:
        validated['devicePreferences'] = _validate_devices(raw_sections['devicePreferences'])
        summary['devicePreferences'] = len(validated['devicePreferences']['devices'])
    if 'knownControllers' in raw_sections:
        pads = raw_sections['knownControllers']
        if not isinstance(pads,dict) or any(
                not re.fullmatch(r'(?:usb|bt)-[0-9a-f]{32}',key) or
                not isinstance(name,str) or not 1<=len(name)<=256 or not name.isprintable()
                for key,name in pads.items()):
            raise ValueError('Invalid controller inventory.')
        validated['knownControllers'] = pads
        summary['knownControllers'] = len(pads)
    if 'quickPanel' in raw_sections:
        panel=raw_sections['quickPanel']
        if not isinstance(panel,dict) or manager_preferences._panel_layout(panel)!=panel:
            raise ValueError('Invalid Quick Panel layout.')
        validated['quickPanel']=panel
        summary['quickPanel']=len(panel['quickAccess'])
    if 'gameModeDisplay' in raw_sections:
        output=raw_sections['gameModeDisplay']
        if not isinstance(output,str) or output and not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,60}',output):
            raise ValueError('Invalid Game Mode display connector.')
        if output and output not in manager_displays.installed_display_names():
            warnings.append(f'{output} is disconnected. Only the Game Mode preference will be saved.')
        validated['gameModeDisplay']=output
        summary['gameModeDisplay']=output or 'Automatic'
    if 'appearance' in raw_sections:
        prefs = raw_sections['appearance']
        if (not isinstance(prefs,dict) or prefs.get('theme') not in manager_preferences.THEMES
                or type(prefs.get('startMaximized')) is not bool
                or any(type(prefs.get(key,True)) is not bool for key in ('updateCheck','startupCheck'))):
            raise ValueError('Invalid Manager preferences.')
        validated['appearance'] = {k:prefs[k] for k in ('theme','startMaximized','updateCheck','startupCheck') if k in prefs}
    if 'desktop' in raw_sections:
        if not isinstance(raw_sections['desktop'],dict):
            raise ValueError('Invalid desktop preferences.')
        validated['desktop'] = desktop_tools.validate(raw_sections['desktop'])
    if 'automations' in raw_sections:
        validated['automations'] = automation.imported(raw_sections['automations'])
        summary['automations'] = len(validated['automations'])
        if summary['automations']:
            warnings.append('Enabled automations will run on future events. Restore only a trusted backup. Remote permissions are checked on this PC.')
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
        validated['displays'] = core.SCREENS.validate(copy.deepcopy(displays))
        summary['displays'] = sum(len(validated['displays'].get(k,{})) for k in ('profiles','streamingProfiles'))
    future_profiles = (validated['displays']['profiles'] if 'displays' in validated
                       else manager_displays.get_screens()['doc'].get('profiles', {}))

    # 2. Custom action metadata (never bundle or execute scripts from backups)
    skipped_custom = {}
    if 'customActions' in raw_sections:
        custom = raw_sections['customActions']
        if not isinstance(custom, dict) or not isinstance(custom.get('actions'), dict) or len(custom['actions']) > 64:
            raise ValueError('Invalid custom actions section.')
        kept = {}
        for action_id, entry in custom['actions'].items():
            if not isinstance(action_id, str) or not re.fullmatch(manager_actions.CUSTOM_ID_RE, action_id):
                raise ValueError('Invalid custom action ID in backup: ' + str(action_id))
            filename, args = manager_actions.custom_action_entry(entry)
            category = entry.get('category', 'custom') if isinstance(entry, dict) else 'custom'
            if category not in ('custom', 'audio', 'clipboard', 'displays', 'power', 'session', 'steam', 'system'):
                raise ValueError('Invalid custom action category in backup.')
            try:
                if filename=='bcm-automation.py':
                    row = validated.get('automations',{}).get(args[0]) if len(args)==2 else None
                    if not row or row['kind'] not in ('routine','launch') or not re.fullmatch('[a-f0-9]{64}',args[1]):
                        raise ValueError('Missing automation reference.')
                    path = core.CUSTOM_BIN/filename
                    if core.CUSTOM_BIN.is_symlink() or path.is_symlink() or path.exists() and (
                            not path.is_file() or path.stat().st_size!=len(automation.WRAPPER)
                            or path.read_bytes()!=automation.WRAPPER or not os.access(path,os.X_OK)):
                        raise ValueError('Conflicting local automation script.')
                    row['registration'] = sorted(set(row.get('registration',[])) | {args[1]})
                else:
                    manager_actions.valid_custom_script(filename)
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
                      else manager_actions.load_custom_actions().get('actions', {}))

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
                    or not isinstance(name, str) or (name and not core.ALIASES.SAFE_ALIAS.fullmatch(name))):
                raise ValueError('Invalid alias override in backup.')
        for name, target in aliases['extra'].items():
            if (not isinstance(name, str) or not core.ALIASES.SAFE_ALIAS.fullmatch(name)
                    or not isinstance(target, str) or len(target) > 150):
                raise ValueError('Invalid extra alias in backup.')
        clean_aliases = {
            'version': 1,
            'overrides': copy.deepcopy(aliases['overrides']),
            'extra': copy.deepcopy(aliases['extra']),
        }
        core.ALIASES.validate_aliases(preferences=clean_aliases, profiles=future_profiles, actions=future_actions)
        validated['aliases'] = clean_aliases
        summary['aliases'] = len(clean_aliases['overrides']) + len(clean_aliases['extra'])
    future_aliases = validated['aliases'] if 'aliases' in validated else core.ALIASES.load_preferences()

    _, future_alias_map = core.ALIASES._registry(
        preferences=future_aliases, profiles=future_profiles, actions=future_actions,
    )
    future_eligible = {'target:' + target for target in future_alias_map.values()}
    future_targets = core.ALIASES.available_targets(future_profiles, future_actions)

    def _future_command(action):
        if isinstance(action, str) and action.startswith('target:'):
            target = action.removeprefix('target:')
            if target in future_targets or target.startswith('hdr:'):
                return [str(core.BIN / 'bcm-action'), '--target', target]
        return manager_actions.action_command(action)

    # 4. Controller mappings & preferences
    if 'controllers' in raw_sections:
        ctrl = raw_sections['controllers']
        if not isinstance(ctrl, dict):
            raise ValueError('Invalid controllers section.')
        bindings = ctrl.get('bindings')
        if not isinstance(bindings, dict) or set(bindings) != set(core.CONTROLLER_KINDS):
            raise ValueError('Controllers section must include Steam, DualSense, DualShock 4 and Xbox mappings.')
        preferred = ctrl.get('preferredController', manager_controllers.preferred_controller())
        if preferred not in core.CONTROLLER_KINDS:
            raise ValueError('Invalid preferred controller in backup.')
        sync_pref = ctrl.get('sync', manager_controllers.controller_sync_preference())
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
            path, fallback, _, reader = core.controller_path(kind)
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
            core.CONTROLLER.validate_basic(doc, kind)
            if reader.is_file():
                core.CONTROLLER.validate_with_reader(doc, kind, reader)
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
        manager_keyboard.validate_hotkeys(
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
                not isinstance(key, str) or not manager_catalog.ACTIONS_FAVORITE_ID.fullmatch(key)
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
    if 'aliases' in validated or 'displays' in validated:
        if 'controllers' not in validated:
            for kind in core.CONTROLLER_KINDS:
                for row in manager_controllers.controller_bindings(kind):
                    if row.get('action') not in future_eligible:
                        raise ValueError('Backup aliases would orphan an existing controller mapping: ' + str(row.get('action')))
        if 'keyboard' not in validated:
            for row in manager_keyboard.get_hotkeys().get('bindings', []):
                if row.get('action') not in future_eligible:
                    raise ValueError('Backup aliases would orphan an existing keyboard shortcut: ' + str(row.get('action')))

    if 'displays' in validated or 'aliases' in validated:
        mappings=dict(validated['controllers']['bindings']) if 'controllers' in validated else {
            kind:manager_controllers.controller_bindings(kind) for kind in core.CONTROLLER_KINDS}
        mappings['keyboard']=(validated['keyboard'] if 'keyboard' in validated else manager_keyboard.get_hotkeys())['bindings']
        manager_displays.check_profile_references({'profiles':future_profiles},mappings=mappings,
            preferences=future_aliases,automations=validated.get('automations'))
    return {
        'validated': validated,
        'requirements': _requirements(raw_sections),
        'summary': summary,
        'warnings': warnings,
        'skippedCustomActions': skipped_custom,
        'appVersion': str(document.get('appVersion', ''))[:32],
        'exportedAt': str(document.get('exportedAt', ''))[:32],
    }


def preview_backup(document):
    """Validate a backup bundle and describe what restoring it would change."""
    with core.controller_config_lock():
        plan = _validate_document(document)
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


def restore_backup(document, *, confirmed=False):
    """Transactionally restore validated configuration sections with rollback on error."""
    if confirmed is not True:
        raise ValueError('Confirm replacing the current configuration before restoring.')
    with core.controller_config_lock():
        plan = _validate_document(document)
        validated = plan['validated']
        import remote_access
        import bcm_paths
        import remote_streaming
        stream_path = bcm_paths.streaming_dir(core.CONF)/'settings.json'
        touched = [
            *([bcm_paths.game_output_path(core.HOME)] if 'gameModeDisplay' in validated else []),
            core.CONF/'quick-panel.json',
            *([wake_on_controller.wake_monitor_path(core.HOME)] if {'knownControllers','devicePreferences'} & validated.keys() else []),
            core.CONF/'manager-ui.json',core.CONF/'desktop-tools.json',core.CONF/'automations.json',
            *([stream_path] if 'streaming' in validated else []),
            core.CONF / 'displays.json',
            manager_actions.custom_actions_path(),
            core.ALIASES.PREFERENCES, core.ALIASES.MANIFEST,
            core.CONF / 'hotkeys.json',
            core.CONF / 'action-favorites.json',
            core.CONF / 'remote-controller-preference.json',
            core.PREFERRED_CONTROLLER_FILE,
            component_state.state_path(core.HOME),
            *(core.controller_path(kind)[0] for kind in core.CONTROLLER_KINDS),
        ]
        import automation
        import desktop_tools
        wrapper = core.CUSTOM_BIN/'bcm-automation.py'
        create = any(entry['script']==wrapper.name for entry in validated.get('customActions',{}).get('actions',{}).values()) and not wrapper.exists()
        links=owned_links()
        originals = snapshot_files(touched)
        created = False
        try:
            if 'quickPanel' in validated:
                remote_access.write(core.CONF/'quick-panel.json',validated['quickPanel'])
            if 'gameModeDisplay' in validated:
                manager_displays.save_gamemode_display(validated['gameModeDisplay'])
            if create:
                core.CUSTOM_BIN.mkdir(mode=0o700,parents=True,exist_ok=True)
                with os.fdopen(os.open(wrapper,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o700),'wb') as out:
                    created = True
                    out.write(automation.WRAPPER)
            for section,filename in (('appearance','manager-ui.json'),('desktop','desktop-tools.json')):
                if section in validated:
                    remote_access.write(core.CONF/filename,validated[section])
            if 'streaming' in validated:
                config = remote_access.read(stream_path,{})
                if config.get('managed'):
                    remote_streaming._store_preferences(config,validated['streaming'])
                    remote_access.write(stream_path,config)
                else:
                    plan['warnings'].append('Configure managed streaming before importing encoder settings.')
            if 'displays' in validated:
                core.backup_atomic(core.CONF/'displays.json',core.SCREENS.canonical_document(validated['displays']))
            if 'customActions' in validated:
                core.backup_atomic(manager_actions.custom_actions_path(), validated['customActions'])
            if 'aliases' in validated:
                core.backup_atomic(core.ALIASES.PREFERENCES, validated['aliases'])
            if any(key in validated for key in ('displays', 'customActions', 'aliases')):
                core.ALIASES.sync_aliases()
            if 'controllers' in validated:
                ctrl = validated['controllers']
                for kind in core.CONTROLLER_KINDS:
                    manager_controllers.save_controller(kind, copy.deepcopy(ctrl['bindings'][kind]), sync=False, restart_reader=False)
                manager_controllers.set_preferred_controller(ctrl['preferredController'])
                manager_controllers.save_controller_sync_preference(ctrl['sync'])
                refresh_changed_controller_readers(core.CONTROLLER_KINDS)
            if 'keyboard' in validated:
                manager_keyboard.save_hotkeys(validated['keyboard'])
            if 'favorites' in validated:
                manager_catalog.save_action_favorites(validated['favorites'])
            if 'componentState' in validated:
                desired_disabled = set(validated['componentState']['disabled'])
                for feature in sorted(FEATURES):
                    if feature=='system-power' and feature in desired_disabled:
                        with release_manager.installation_lock():
                            release_manager.retire_timer(core.CONF)
                            component_state.set_enabled(feature,False,core.HOME)
                    else:
                        component_state.set_enabled(feature, feature not in desired_disabled, core.HOME)
            if 'desktop' in validated and release_manager.APP_FILE.is_file():
                desktop_tools.startup(validated['desktop']['autostart'],core.HOME)
            if 'devicePreferences' in validated:
                with wake_on_controller.edit_wake_monitor(core.HOME) as monitor:
                    _restore_devices(monitor,validated['devicePreferences'])
            if 'knownControllers' in validated:
                with wake_on_controller.edit_wake_monitor(core.HOME) as monitor:
                    monitor.setdefault('knownControllers',{}).update(validated['knownControllers'])
            # Publish fresh trigger generations only after all dependencies are in place.
            if 'automations' in validated:
                remote_access.write(core.CONF/'automations.json',validated['automations'])
        except Exception:
            if created:
                wrapper.unlink(missing_ok=True)
            rollback_files(originals)
            restore_links(links)
            try:
                refresh_changed_controller_readers(core.CONTROLLER_KINDS, strict=False)
            except (OSError, ValueError, RuntimeError):
                pass
            raise
    return {
        'message': 'Configuration backup restored. No display layout or service credentials were changed.',
        'sections': sorted(validated.keys()),
        'counts': plan['summary'],
        'warnings': plan['warnings'],
    }
