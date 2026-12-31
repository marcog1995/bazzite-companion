"""Display detection, saved layout profiles and their audio output."""
from __future__ import annotations

from user_errors import UserError
import copy
import hashlib
import importlib.util
import json
import os
import re
import select
import shlex
import subprocess
import time
import uuid
from pathlib import Path

import bcm_paths
import config_transaction
import manager_core as core
import release_manager
import wake_on_controller as wake


def display_backend():
    module=Path(__file__).resolve().parent/'display_discovery.py'
    spec=importlib.util.spec_from_file_location('bazzite_display_discovery',str(module))
    discovery=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(discovery)
    return discovery


def detect_displays():
    return display_backend().discover()


def connected_displays(*, physical_only=False):
    discovery = display_backend()
    game = core.STEAM_ACTIONS.gamescope_active()
    physical = discovery.physical_displays(parse_edid=core.DISPLAY_AUDIO._parse_edid)
    if physical_only:
        return dict(connected=list(physical.values()),sessionMode='game' if game else 'desktop',
                    gameModeDisplay=bcm_paths.managed_game_output(core.HOME) or '',canSelect=True,
                    message='Sets the default connector for the next Game Mode session.')
    result = discovery.connected_displays(physical, {} if game else discovery.discover(), game=game)
    result['sessionMode'] = 'game' if game else 'desktop'
    result['gameModeDisplay'] = gamemode_display_state().get('selected', '')
    if game and result.get('connected'):
        result['canSelect'] = any(row.get('output') for row in result['connected'])
        if result['canSelect']:
            result['message'] = 'Game Mode is active. Selecting a display updates the default Game Mode output for the next session.'
    elif result['canSelect'] and not (core.BIN/'display-ssh').is_file():
        result.update(canSelect=False,message='Install Display Profiles in the Manager to switch outputs.')
    return result


@release_manager.installation_lock()
def select_display(device_id, *, desktop_only=False):
    import remote_streaming as capture
    import remote_layout
    live = connected_displays()
    target = next((row for row in live['connected'] if row['id']==device_id and row.get('output')),None)
    if not target:
        raise ValueError(live['message'] or 'This display is no longer available for selection.')
    if live.get('sessionMode') == 'game':
        if desktop_only:
            raise SelectionUnavailable('The desktop session is no longer active.')
        saved = save_gamemode_display(target['output'])
        updated = connected_displays()
        updated['message'] = (
            f"Saved {target['output']} as the default Game Mode display. "
            'gamescope-session-plus does not support live connector switching, so this takes effect on the next Game Mode start.'
        )
        updated['gameModeDisplay'] = saved.get('selected', target['output'])
        return updated
    display = core.BIN/'display-ssh'
    if not display.is_file():
        raise UserError('Install Display Profiles in the Manager.')
    capture.require_capture_idle()
    if remote_layout.journal_path().exists():
        raise UserError('Resolve display recovery before switching displays.')
    if not live['canSelect']:
        raise ValueError(live['message'] or 'This display is no longer available for selection.')
    if capture.session_kind()=='wayland':
        physical = {row['output'] for row in live['connected'] if row.get('output')}
        remote_layout.Layout(None,capture.session_kind).select_physical(target['output'],physical,capture.require_capture_idle)
        return connected_displays()
    def apply(args):
        capture.require_capture_idle()
        if remote_layout.journal_path().exists():
            raise UserError('Display recovery is pending.')
        result = core.script_check([str(display),*args], 8)
        if result['code']:
            raise UserError('KDE rejected the layout change.')
    return display_backend().select_display(device_id, connected_displays, apply)


def recover_legacy_display_modes(document, live_displays):
    """Replace non-portable numeric mode IDs with the attached monitor's
    currently active resolution/refresh. No display configuration is applied.
    Disconnected or ambiguous outputs are deliberately left untouched.
    """
    converted=copy.deepcopy(document)
    by_name={d['name']:d for d in live_displays
             if d.get('connected') and d.get('enabled')}
    changes=[]
    for profile_name,profile in converted.get('profiles',{}).items():
        for output_name,settings in profile.get('outputs',{}).items():
            raw=str(settings.get('mode',''))
            if not settings.get('enabled') or not re.fullmatch(r'\d+',raw):
                continue
            device=by_name.get(output_name)
            if not device:
                continue
            selected=device.get('currentMode','')
            if selected and any(m.get('value')==selected and m.get('current') for m in device.get('modes',[])):
                settings['mode']=selected
                changes.append(f'{profile_name}/{output_name}: {raw} -> {selected}')
    return converted,changes


@core.controller_config_lock()
def get_screens():
    f=core.CONF/'displays.json'
    from_default=not f.exists()
    if from_default:
        f=core.TOOLKIT/'config/displays.json'
    data=json.loads(f.read_text(encoding='utf-8'))
    core.SCREENS.validate(data,allow_long_description=True)
    changes=[]
    if any(re.fullmatch(r'\d+',str(opt.get('mode','')))
           for profile in data.get('profiles',{}).values()
           for opt in profile.get('outputs',{}).values() if opt.get('enabled')):
        try:
            live=detect_displays().get('displays',[])
            candidate,changes=recover_legacy_display_modes(data,live)
            if changes:
                core.SCREENS.validate(candidate)
                if not from_default:
                    core.backup_atomic(f,candidate)
                    data=candidate
                else:
                    changes=[]  # Package defaults are read-only; do not claim a saved migration.
        except (OSError,RuntimeError,ValueError,KeyError):
            # Keep old values unchanged when discovery is unavailable. Never
            # guess a refresh rate or overwrite a disconnected monitor profile.
            changes=[]
    return {'doc':data,'installed':not from_default,'recoveredModes':changes}


def check_profile_references(data, *, mappings=None, automations=None, preferences=None):
    before=get_screens()['doc']['profiles']
    after=data['profiles']
    removed=set(before)-set(after)
    if not removed and preferences is None:
        return
    old=core.ALIASES._registry(profiles=before)[1]
    new=core.ALIASES._registry(profiles=after,preferences=preferences)[1]
    if mappings is None:
        mappings={}
        for kind in core.CONTROLLER_KINDS:
            path=core.controller_path(kind)[0]
            if path.exists():
                doc=json.loads(path.read_text())
                mappings[kind]=doc['bindings'] if kind=='steam' else doc['profiles'][kind]
        path=core.CONF/'hotkeys.json'
        if path.exists():
            mappings['keyboard']=json.loads(path.read_text())['bindings']
    for kind,rows in mappings.items():
        for row in rows:
            action=row.get('action','')
            match=re.fullmatch(r'(?:target:profile(?:-show|-preview)?|screen):(.+)',action)
            if match and (match[1] not in after or
                          action.startswith('target:') and action[7:] not in new.values()):
                raise ValueError(f'Reassign the {kind} shortcut for display profile {match[1]} first.')
    prefix='~/.local/share/bazzite-companion-manager/bin/'
    lost={core.catalog_action_id('aliases',alias,prefix+alias) for alias,target in old.items()
          if new.get(alias)!=target}
    for name in removed:
        for op in ('apply','preview','show'):
            lost.add(core.catalog_action_id('displays',op.title()+': '+name,
                     prefix+'display-profiles '+op+' '+shlex.quote(name)))
    if automations is None:
        path=core.CONF/'automations.json'
        automations=json.loads(path.read_text()) if path.exists() else {}
    for entry in automations.values():
        for clause in entry.get('conditions',{}).get('items',[]):
            if any(rule.get('kind')=='layout' and removed.intersection(rule['ids']) for rule in clause.get('items',[clause])):
                raise UserError('Reassign the display profile condition before removing its profile.')
        if any(step['id'] in lost for step in entry.get('steps',[])+entry.get('elseSteps',[])):
            raise UserError('Reassign the automation step before removing its display profile or alias.')


@core.controller_config_lock()
def save_screens(data, baseline=None, *, mappings=None, automations=None):
    if baseline is not None and baseline != get_screens()['doc']:
        raise UserError('The saved display profiles changed. Keep this editor open to review your edits before reloading.')
    if isinstance(data,dict) and 'streamingProfiles' not in data and baseline is None:
        previous=get_screens()['doc']
        if 'streamingProfiles' in previous:
            data={**data,'streamingProfiles':previous['streamingProfiles']}
    data=core.SCREENS.canonical_document(data)
    if baseline is not None and data.get('profiles')==baseline.get('profiles'):
        backup=core.backup_atomic(core.CONF/'displays.json',data)
        return {'message':'Display profiles saved.','backup':backup,'doc':data}
    core.ALIASES.validate_aliases(profiles=data)
    check_profile_references(data,mappings=mappings,automations=automations)
    with config_transaction.alias_changes(core.CONF/'displays.json'):
        backup=core.backup_atomic(core.CONF/'displays.json',data)
        aliases=core.ALIASES.sync_aliases(profiles=data)
    return {'message':'Screen profiles saved. No display settings were applied. '+aliases['message'],'backup':backup,'doc':data}


def installed_display_names():
    """Get connected KDE output names at runtime; never use stored machine IDs."""
    try:
        discovered=detect_displays()
        return [d['name'] for d in discovered.get('displays',[]) if d.get('connected',True)]
    except (OSError,ValueError,RuntimeError):
        return []


def screen_preview(name, doc=None):
    obj=(core.SCREENS.validate(doc) if doc is not None else get_screens()['doc'])['profiles'].get(name)
    if not obj:
        raise UserError('Screen profile not found')
    cmd=shlex.join(core.SCREENS.command(obj))
    audio_note=core.DISPLAY_AUDIO.preview_profile_audio(obj)
    return {'command':cmd+'\n'+audio_note,'audioPreview':audio_note,'profile':obj}


def screen_audio_outputs():
    return core.DISPLAY_AUDIO.inventory()


def _selection_key(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def output_key(row):
    return core.DISPLAY_AUDIO.output_key(row)


def audio_references():
    refs = {}
    for row in core.DISPLAY_AUDIO.microphone_inventory():
        if row.get('audioIdentity'):
            refs.setdefault(row['audioIdentity'],[]).append(_selection_key('source',row['id']))
    for row in core.DISPLAY_AUDIO.selector_outputs(screen_audio_outputs()):
        target = row.get('target',{})
        for name in (target.get('card_name'),target.get('sink_name')):
            if name:
                refs.setdefault(hashlib.sha256(name.encode()).hexdigest(),[]).append(output_key(row))
    return refs


def audio_choices(inventory, microphones, microphone):
    """A card port keeps its identity when its profile becomes active."""
    outputs = []
    # Combine the system description and physical endpoint when the active
    # port is usable. A sink-only selection must never stand in for a saved port.
    routed = {r['target']['sink_name'] for r in inventory['outputs']
              if r.get('selected_port') and r['available']}
    usable = {r['target'].get('sink_name') for r in inventory['outputs']
              if r.get('sink_exists') and r['available']}
    for row in core.DISPLAY_AUDIO.selector_outputs(inventory):
        target = row.get('target',{})
        name = target.get('sink_name')
        label = row['label']
        system = row.get('system_only',False)
        description = target.get('description')
        if system:
            label = label+' · Default device only'
        elif name and description and (row.get('selected_port') or not target.get('port_name')):
            if description.casefold() not in label.casefold():
                label = label+' · '+description
        choice = dict(id=output_key(row),live=row['id'],label=label[:256],available=row['available'],
                      current=row.get('active',False) and row['available'])
        if system and name in usable and (name in routed or not row.get('active')):
            choice['systemAlias'] = True
        if row.get('empty_port'):
            choice['emptyPort'] = True
        outputs.append(choice)
    inputs = [dict(id=_selection_key('source', row['id']), live=row['id'], label=row['label'],
                   available=True, current=row['id']==microphone) for row in microphones]
    return dict(output=outputs, input=inputs)


def panel_id(row):
    if row.get('panelHash'):
        return _selection_key('panel',row['name'],row['panelHash'])
    return _selection_key('display',row['name'],row.get('edidHash'))


def connected_panel_ids():
    panels = display_backend().physical_displays(parse_edid=core.DISPLAY_AUDIO._parse_edid,strict=True)
    return {panel_id(row) for row in panels.values()}


def selection_inventory(kind):
    if kind in ('audio','microphone'):
        status, source, _ = core.DISPLAY_AUDIO._run_pactl(['get-default-source'])
        outputs = screen_audio_outputs()
        choices = audio_choices(outputs, core.DISPLAY_AUDIO.microphone_inventory(), source.strip())
        if status:
            choices['inputServiceUnavailable'] = True
        if outputs.get('available') is False:
            choices['outputServiceUnavailable'] = True
        return {'input':choices['input']} if kind=='microphone' else choices
    if kind not in ('display','directDisplay','gameDisplay'):
        raise UserError('Unknown selector.')
    data = connected_displays(physical_only=True) if kind=='gameDisplay' else connected_displays()
    game = data['sessionMode']=='game'
    rows = []
    for row in data['connected']:
        connector = row['name']
        unique = sum(other['name']==connector for other in data['connected'])==1
        previous = _selection_key('display', connector, row.get('edidHash'))
        key = panel_id(row)
        label = (row.get('label') or '').strip()
        if label.isdecimal():
            label = ''
        rows.append(dict(id=key, aliases=[previous] if previous!=key else [],
                         live=row['id'], connector=connector if kind=='gameDisplay' else row.get('output'),
                         label=' · '.join(filter(None,(label,connector))),
                         ambiguous=not unique, available=bool(unique and (kind=='gameDisplay' or data['canSelect'] and (not game or kind=='directDisplay') and row.get('output'))),
                         current=connector==data['gameModeDisplay'] if kind=='gameDisplay' or game else row['enabled']))
    return dict(display=rows, sessionMode=data['sessionMode'], message=data['message'])


def configuration_inventory(kind):
    # Remember only opaque selector IDs and labels. Execution always probes again.
    inventory = selection_inventory(kind)
    hidden = wake.hidden_references(core.HOME)
    # Backups made before selector history already carry reviewed step labels.
    saved = wake.load_json(core.CONF/'automations.json',{})
    referenced = {key for entry in saved.values() for key in wake.referenced_devices(entry)}
    with wake.edit_wake_monitor(core.HOME) as settings:
        known = settings.setdefault('knownSelections',{})
        for field in ('display','output','input'):
            if field not in inventory:
                continue
            rows = list(inventory[field])
            memory = known.setdefault(field,{})
            for entry in saved.values():
                for step in entry.get('steps',[])+entry.get('elseSteps',[]):
                    key = step.get('params',{}).get(field)
                    label = step.get('labels',{}).get(field)
                    if key and label:
                        memory.setdefault(key,label[:256])
            live = set()
            visible = []
            for row in rows:
                live.update([row['id'],*row.get('aliases',[])])
                key = row['id']
                if key not in referenced:
                    if row.get('systemAlias'):
                        continue
                    # .1 remembered generic labels for never-connected ports.
                    # Suppress those placeholders without deleting saved identities.
                    if row.get('emptyPort') and memory.get(key,row['label'])==row['label']:
                        continue
                visible.append(row)
                if not row['available'] and key in memory:
                    row['label'] = memory[key]
                if not row.get('ambiguous') and row.get('label'):
                    memory[row['id']] = row['label'][:256]
                for alias in row.get('aliases',[]):
                    memory.pop(alias,None)
            while len(memory)>128:
                del memory[next(iter(memory))]
            inventory[field] = [dict(r,known=not r.get('ambiguous')) for r in visible if r['id'] not in hidden] + [
                dict(id=k,label=v,available=False,known=True,current=False) for k,v in memory.items() if k not in live and k not in hidden]
    return inventory


def selection_params(kind, params):
    fields = {'output','input'} if kind=='audio' else {'input'} if kind=='microphone' else {'display'}
    if (not isinstance(params,dict) or not params or set(params)-fields
            or any(not isinstance(value,str) or not re.fullmatch('[a-f0-9]{64}',value)
                   for value in params.values())):
        raise UserError('Choose an available device.')
    return params


class SelectionUnavailable(UserError):
    """The reviewed device may still be connecting."""


class AudioPending(SelectionUnavailable):
    """Only fixed, non-identifying audio diagnostics may be passed here."""


class InactiveRoute(SelectionUnavailable):
    pass


class AmbiguousSelection(UserError):
    pass


def resolve_selection(kind, params, *, require_available=True):
    selection_params(kind, params)
    inventory = selection_inventory(kind) if require_available else configuration_inventory(kind)
    result = {}
    for field,key in params.items():
        matches = [row for row in inventory[field] if (row['id']==key or key in row.get('aliases',()))]
        if len(matches)>1 or matches and matches[0].get('ambiguous'):
            raise AmbiguousSelection(f'The selected {field} is ambiguous. Review the selection.')
        if require_available and field=='output' and matches and not matches[0]['available']:
            raise InactiveRoute('The audio port or profile is currently unavailable.')
        if require_available and field=='output' and not matches:
            if inventory.get('outputServiceUnavailable'):
                raise AudioPending('Audio service unavailable')
            raise AudioPending('Selected route absent from the audio inventory')
        if not matches or require_available and not matches[0]['available']:
            raise SelectionUnavailable(f'The selected {field} is currently unavailable.')
        result[field] = matches[0]
    return result


def wait_for_change(kind,seconds):
    """Wake a bounded wait on a route event. Always re-probe before applying."""
    if kind not in ('audio','microphone') or not (bcm_paths.runtime_dir()/'pulse/native').is_socket():
        return False
    deadline = time.monotonic()+seconds
    try:
        with subprocess.Popen(['pactl','subscribe'],env=core.DISPLAY_AUDIO.audio_env(),
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0) as listener:
            try:
                while (remaining:=deadline-time.monotonic())>0:
                    if not select.select([listener.stdout],[],[],remaining)[0]:
                        return True
                    events = listener.stdout.read(4096)
                    if not events:
                        return False
                    if any(key in events for key in (b'on sink #',b'on source #',b'on card #')):
                        return True
                return True
            finally:
                listener.kill()
    except OSError:
        return False


def claim_selection(resource):
    # The controller lock serializes generations across Manager and services.
    directory = bcm_paths.runtime_dir()
    info = directory.stat()
    if directory.is_symlink() or info.st_uid!=os.getuid() or info.st_mode & 0o022:
        raise PermissionError('Invalid runtime directory.')
    path = directory/('bcm-selection-'+resource)
    ticket = uuid.uuid4().hex.encode()
    release_manager._replace_bytes(path,ticket,0o600)
    return path,ticket


def selection_current(ticket):
    path,token = ticket
    return path.is_file() and not path.is_symlink() and path.read_bytes()==token


class Superseded(UserError):
    pass


def apply_selection(kind, params, ticket=None):
    with core.controller_config_lock():
        selection_params(kind,params)
        if ticket:
            if not selection_current(ticket):
                raise Superseded('Superseded by a newer selection.')
        else:
            for field in params:
                claim_selection('gameDisplay' if kind=='gameDisplay' else field)
        selected = resolve_selection(kind, params)
        if ticket and kind!='display' and all(r.get('current') for r in selected.values()):
            return {'alreadyApplied':True,'message':'Selection already applied.'}
        if kind=='gameDisplay':
            connector = selected['display']['connector']
            result = save_gamemode_display(connector)
            if result.get('selected') != connector:
                raise UserError('Game Mode output could not be verified.')
            return result
        if kind in ('display','directDisplay'):
            result = select_display(selected['display']['live'],desktop_only=kind=='display')
            return {'message':result.get('message') or 'Display selection verified.'}
        try:
            if 'output' in selected:
                core.DISPLAY_AUDIO.select_output(selected['output']['live'],expected_key=params['output'])
            if 'input' in selected:
                core.DISPLAY_AUDIO.select_microphone(selected['input']['live'])
        except core.DISPLAY_AUDIO.RouteUnavailable as error:
            if 'output' in selected:
                raise AudioPending(str(error)) from error
            raise SelectionUnavailable(str(error)) from error
        return {'message':'Audio selection applied.'}


def screen_test_audio(name, doc=None):
    obj=(core.SCREENS.validate(doc) if doc is not None else get_screens()['doc'])['profiles'].get(name)
    if not obj:
        raise UserError('Screen profile not found')
    return core.DISPLAY_AUDIO.apply_profile_audio(obj, wait_seconds=1.5, settle_seconds=0.0)


def apply_screen(name, confirmed, *, profile=None):
    if not confirmed:
        raise UserError('Confirmation required to apply display settings')
    if not (core.BIN/'display-profiles').is_file():
        raise UserError('Toolkit not installed: install the core component first')
    if not isinstance(name,str) or not core.SCREENS.PROFILE.fullmatch(name):
        raise UserError('Invalid profile name')
    command=[str(core.BIN/'display-profiles'),'apply',name]
    if profile is not None:
        core.SCREENS.validate({'profiles':{name:profile}})
        out=core.script_check([*command,'--stdin'],20,input_text=json.dumps(profile))
    else:
        if name not in get_screens()['doc']['profiles']:
            raise UserError('Screen profile does not exist')
        out=core.script_check(command,20)
    return {'message':out['output'], 'exit':out['code']}


GAMEMODE_ENV_FILE = bcm_paths.game_output_path(core.HOME)


def gamemode_display_state():
    """Read the default Game Mode display preference and live Gamescope support."""
    import shutil
    selected = bcm_paths.managed_game_output(core.HOME) or ''
    supported = bool(shutil.which('gamescope-session-plus'))
    outputs = []
    for name in installed_display_names():
        if name not in outputs:
            outputs.append(name)
    try:
        for row in display_backend().physical_displays(parse_edid=core.DISPLAY_AUDIO._parse_edid).values():
            name = row.get('name', '')
            if name and name not in outputs:
                outputs.append(name)
    except (OSError, ValueError, RuntimeError):
        pass
    session_mode = 'game' if core.STEAM_ACTIONS.gamescope_active() else 'desktop'
    return {
        'supported': supported,
        'selected': selected,
        'sessionMode': session_mode,
        'liveSwitchSupported': False,
        'liveSwitchNote': 'gamescope-session-plus applies OUTPUT_CONNECTOR when starting Game Mode (with automatic fallback if unplugged). Live switching without restarting Game Mode is not exposed because gamescope has no reversible native connector-swap API.',
        'outputs': outputs,
    }


@core.controller_config_lock()
def save_gamemode_display(output_name):
    """Persist or clear the default Game Mode display via environment.d."""
    import re
    claim_selection('gameDisplay')
    env_file = bcm_paths.game_output_path(core.HOME)
    if (env_file.parent.is_symlink() or env_file.is_symlink() or
            env_file.exists() and bcm_paths.managed_game_output(core.HOME) is None):
        raise UserError('Game Mode display settings contain unmanaged data.')
    value = str(output_name or '').strip()
    if value and not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,60}', value):
        raise UserError('Invalid display connector name.')
    if not value:
        env_file.unlink(missing_ok=True)
        return {**gamemode_display_state(), 'message': 'Game Mode display reset to Automatic (Bazzite default).'}
    env_file.parent.mkdir(parents=True, exist_ok=True)
    release_manager._atomic_bytes(env_file,f'OUTPUT_CONNECTOR={value},*\n'.encode(),0o600)
    return {**gamemode_display_state(), 'message': f'Default Game Mode display set to {value}. Takes effect on the next Game Mode start.'}


CEC_STEAMOS_SETTINGS = {
    'control': ('get-hdmi-cec-control', 'set-hdmi-cec-control', 'Remote control pass-through'),
    'wake_tv': ('get-hdmi-cec-wake-tv', 'set-hdmi-cec-wake-tv', 'Wake TV when PC wakes'),
    'suspend_tv': ('get-hdmi-cec-suspend-tv', 'set-hdmi-cec-suspend-tv', 'Put TV in standby when PC sleeps'),
    'wake_device': ('get-hdmi-cec-wake-device', 'set-hdmi-cec-wake-device', 'Wake PC from TV'),
    'suspend_device': ('get-hdmi-cec-suspend-device', 'set-hdmi-cec-suspend-device', 'Sleep PC when TV enters standby'),
}


def _cec_probe_devices(cec_ctl, device):
    import subprocess
    found = []
    try:
        res = subprocess.run([cec_ctl, '-d', device, '-S'], capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            cur = None
            for line in res.stdout.splitlines():
                m = re.search(r'Logical Address\s+(\d+)\s+\(([^)]+)\)', line)
                if m:
                    cur = {'logicalAddress': int(m.group(1)), 'type': m.group(2).strip(), 'name': m.group(2).strip()}
                    found.append(cur)
                    continue
                if cur is not None:
                    nm = re.search(r'OSD Name\s*:\s*(.+)', line)
                    if nm and nm.group(1).strip():
                        cur['name'] = nm.group(1).strip()
                    pm = re.search(r'Power Status\s*:\s*(.+)', line)
                    if pm and pm.group(1).strip():
                        cur['powerStatus'] = pm.group(1).strip()
            return found
    except (OSError, subprocess.SubprocessError):
        pass
    return None


_CEC_CACHE_TTL = 30.0
_cec_cache = {'at': 0.0, 'value': None}


_serialized = core.serialized()


@_serialized
def invalidate_cec_cache():
    """Clear the cached HDMI-CEC state after mutations or explicit refresh."""
    _cec_cache['at'] = 0.0
    _cec_cache['value'] = None


@_serialized
def cached_cec_operations():
    """Publish the last observed capabilities without probing hardware on every status request."""
    state = _cec_cache['value']
    return tuple(state['supportedOperations']) if state and state['actionsAvailable'] else ()


@_serialized
def cec_quick_state():
    """Share discovery of kernel and USB adapters with the display settings."""
    return cec_state()


@_serialized
def cec_state(force=False):
    """Inspect native Bazzite HDMI-CEC tools, mode, service, settings and hardware."""
    import shutil
    import subprocess
    import time
    now = time.monotonic()
    cached = _cec_cache['value']
    devices = sorted(str(p) for p in Path('/dev').glob('cec*'))
    if (not force and cached is not None and 'toolsAvailable' in cached
            and cached.get('devices') == devices and now - _cec_cache['at'] < _CEC_CACHE_TTL
            and all(Path(port).exists() for port in cached.get('usbAdapters',[]) if port.startswith('/dev/'))):
        return cached
    cec_ctl = shutil.which('cec-ctl')
    cec_client = shutil.which('cec-client')
    steamosctl = shutil.which('steamosctl')
    cec_mode = core.SCREENS.read_bazzite_cec_mode()
    usb_adapters = core.SCREENS.cec_usb_adapters(cec_client) if not devices and cec_client else []
    usb_failed = usb_adapters is None
    usb_adapters = usb_adapters or []
    service_enabled, service_active = core.SCREENS.cec_service_state()
    has_hardware = bool(devices or usb_adapters)
    settings = {}
    steamos_state = ''
    if steamosctl and service_active == 'active':
        try:
            st = subprocess.run([steamosctl, 'get-hdmi-cec-state'], capture_output=True, text=True, timeout=3)
            if st.returncode == 0:
                steamos_state = st.stdout.strip().lower()
        except (OSError, subprocess.SubprocessError):
            pass
        for key, (getter, _setter, label) in CEC_STEAMOS_SETTINGS.items():
            try:
                res = subprocess.run([steamosctl, getter], capture_output=True, text=True, timeout=3)
                if res.returncode == 0:
                    val = res.stdout.strip().lower()
                    if val in ('enabled', 'disabled', 'true', 'false'):
                        settings[key] = {'label': label, 'enabled': val in ('enabled', 'true')}
            except (OSError, subprocess.SubprocessError):
                pass
    detected_devices = []
    probe_status = 'not_checked'
    phys_addr = ''
    if devices and cec_ctl and (service_active == 'active' or cec_mode == 'dgpu'):
        phys_addr = core.SCREENS.cec_phys_addr(cec_ctl, devices[0])
        detected_devices = _cec_probe_devices(cec_ctl, devices[0])
        probe_status = 'failed' if detected_devices is None else 'detected' if detected_devices else 'empty'
        if probe_status == 'failed':
            detected_devices = []
    if usb_failed:
        status = 'error'
        message = 'Could not check USB HDMI-CEC adapters. Check adapter access and retry.'
    elif not has_hardware:
        status = 'hardware_unavailable'
        message = 'No HDMI-CEC adapter (/dev/cec* or Pulse-Eight USB CEC) is attached to this PC.'
    elif cec_mode == 'dgpu' and service_enabled == 'masked':
        status = 'enabled'
        message = 'Bazzite external-adapter HDMI-CEC mode (dgpu) is configured with attached hardware.'
    elif service_enabled == 'masked':
        status = 'disabled'
        message = 'cecd.service is masked. Switch Bazzite CEC mode (ujust cec-mode native) or unmask cecd.service to enable native HDMI-CEC.'
    elif service_active == 'failed':
        status = 'error'
        message = 'cecd.service failed. Check the user service and retry.'
    elif service_active not in ('active', 'inactive', 'activating', 'deactivating', 'reloading'):
        status = 'error'
        message = 'Could not determine whether cecd.service is running.'
    elif service_active == 'active':
        status = 'enabled'
        message = 'Native Bazzite HDMI-CEC service is active.'
    else:
        status = 'disabled'
        message = 'HDMI-CEC hardware detected, service is currently inactive.'
    if probe_status == 'failed':
        message += ' Could not read the CEC bus. Check adapter access and retry.'
    supported_ops = []
    if status == 'enabled':
        direct = bool(devices and cec_ctl)
        if direct:
            supported_ops.extend(['power-on', 'standby'])
        if (steamosctl and service_active == 'active') or (direct and phys_addr):
            supported_ops.append('active-source')
        if direct:
            supported_ops.extend(['volume-up', 'volume-down', 'mute'])
        if not supported_ops:
            message += ' No commands are available. Check cec-ctl and the kernel adapter or the native steamosctl service.'
    result = {
        'status': status,
        'message': message,
        'cecMode': cec_mode,
        'toolsAvailable': bool(cec_ctl or cec_client or steamosctl),
        'cecCtl': bool(cec_ctl),
        'cecClient': bool(cec_client),
        'steamosctl': bool(steamosctl),
        'steamosState': steamos_state,
        'devices': devices,
        'usbAdapters': usb_adapters,
        'detectedDevices': detected_devices,
        'probeStatus': probe_status,
        'usbProbeStatus': ('failed' if usb_failed else 'detected' if usb_adapters else
                           'empty' if not devices and cec_client else 'not_checked'),
        'physicalAddress': phys_addr,
        'settings': settings if status == 'enabled' else {},
        'service': 'cecd.service',
        'serviceEnabled': service_enabled,
        'serviceActive': service_active,
        'supportedOperations': supported_ops,
        'actionsAvailable': status == 'enabled' and bool(supported_ops),
    }
    _cec_cache['at'] = time.monotonic()
    _cec_cache['value'] = result
    return result


def cec_command(action, setting=None, value=None):
    """Run a bounded native HDMI-CEC action or toggle a supported Bazzite CEC setting."""
    import shutil
    import subprocess
    state = cec_state()
    if state['status'] == 'disabled' and action not in ('enable','disable'):
        state = cec_state(force=True)
    if state['status'] == 'hardware_unavailable':
        raise UserError('No HDMI-CEC adapter is available on this PC.')
    if state['status'] == 'error':
        raise ValueError(state['message'])
    if action == 'enable':
        if state['serviceEnabled'] == 'masked':
            raise UserError('cecd.service is masked on this system. Use Bazzite ujust cec-mode native to enable native CEC.')
        subprocess.run(['systemctl', '--user', 'enable', '--now', 'cecd.service'], check=True, timeout=10)
        return cec_state(force=True)
    if action == 'disable':
        if state['serviceEnabled'] == 'masked':
            raise UserError('cecd.service is managed by Bazzite dgpu mode (masked).')
        subprocess.run(['systemctl', '--user', 'disable', '--now', 'cecd.service'], check=True, timeout=10)
        return cec_state(force=True)
    if action == 'setting':
        if setting not in CEC_STEAMOS_SETTINGS or not isinstance(value, bool):
            raise UserError('Choose a supported HDMI-CEC setting and boolean state.')
        steamosctl = shutil.which('steamosctl')
        if not steamosctl or state['serviceActive'] != 'active':
            raise UserError('Native SteamOS/Bazzite CEC settings require steamosctl with cecd.service active.')
        setter = CEC_STEAMOS_SETTINGS[setting][1]
        res = subprocess.run([steamosctl, setter, 'enable' if value else 'disable'],
                             capture_output=True, text=True, timeout=8)
        if res.returncode != 0:
            raise ValueError((res.stderr or res.stdout or 'Could not update HDMI-CEC setting.').strip()[:240])
        return {'ok': True, 'action': 'setting', 'setting': setting, 'value': value, 'state': cec_state(force=True)}
    if state['status'] != 'enabled':
        raise UserError('Enable HDMI-CEC before sending CEC commands.')
    if action not in state['supportedOperations']:
        raise UserError('This HDMI-CEC operation is unavailable with the current adapter and tools.')
    try:
        core.SCREENS.send_cec(action, state['devices'], state['serviceActive'] == 'active',
                              state['physicalAddress'])
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        invalidate_cec_cache()
        raise
    return {'ok': True, 'action': action, 'state': state}
