"""Ordered, permission-bound actions. The existing Remote service drives enabled triggers."""
import base64
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import threading
import time
import uuid

import automation_state as state
import bcm_log
import bcm_paths
from config_transaction import refresh_changed_controller_readers, rollback_files, snapshot_files
import manager_actions
import manager_catalog
import manager_components
import manager_controllers
import manager_core as core
import manager_displays
import manager_keyboard
import pc_status
import remote_access as access
import remote_integrations
import remote_layout
import remote_streaming
import wake_on_controller as wake

FILE = remote_integrations.AUTOMATIONS
SCOPES = {'control','custom','configuration','automation'}
EVENTS = {**state.EVENTS,'desktop':'Desktop Mode entered','game':'Game Mode entered',
          'device+':'Device connected','device-':'Device disconnected',
          'stream+':'Remote Streaming started','stream-':'Remote Streaming ended',
          'game+':'Steam game started','game-':'Steam game closed',
          'wake':'Always',
          'wake-any':'Device Present',
          'wake-selected':'Selected Devices Present',
          'wake-none':'Device Not Present',
          'wake-none-selected':'Selected Devices Not Present'}
WAKE_TRIGGERS = ('wake', 'wake-any', 'wake-selected', 'wake-none', 'wake-none-selected')
WAKE_EXECUTION_DELAYS = (0, 2, 5, 10, 30)
WAKE_MODE_FILTERS = ('any', 'desktop', 'game')


def evaluate_wake_trigger(trigger, reconnected_ids, selected_ids=(), *, detection_failed=False):
    """Evaluate a Wake from Sleep trigger deterministically for one resume cycle.

    Positive triggers use OR semantics across selected devices. Negative
    triggers require valid detection evidence and never fire on probe failure.
    """
    if trigger == 'wake':
        return True
    reconnected = set(reconnected_ids or ())
    selected = set(selected_ids or ())
    if trigger == 'wake-any':
        return bool(reconnected)
    if trigger == 'wake-selected':
        return bool(selected and (reconnected & selected))
    if detection_failed:
        return False
    if trigger == 'wake-none':
        return not reconnected
    if trigger == 'wake-none-selected':
        return bool(selected and not (reconnected & selected))
    return False
KINDS = ('routine','launch','schedule','profile')
WRAPPER = b'''#!/usr/bin/python3 -I
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'backend'))
import automation
automation.execute_registered(sys.argv[1:])
'''


DEVICE_TYPES = {'any': 'Any device type', **{v:v for v in wake.CATEGORY_TO_DEVICE_TYPE.values()}}
DEVICE_EVENTS = ('device+', 'device-', *WAKE_TRIGGERS[1:])
SELECTED = ('wake-selected', 'wake-none-selected')


def normalized(data):
    event = data.get('event')
    if event in ('controller+', 'controller-', 'audio+', 'audio-'):
        audio = event.startswith('audio')
        # Existing sound-card profiles use Pulse card IDs, independent of USB device IDs.
        return dict(data, event='device'+event[-1], deviceType='Audio Device' if audio else 'Controller',
                    legacyAudio=audio)
    if event in DEVICE_EVENTS and 'deviceType' not in data:
        return dict(data, deviceType='Controller' if event in WAKE_TRIGGERS else 'any')
    return data


def condition(data):
    data = normalized(data)
    if data.get('event') not in DEVICE_EVENTS:
        return {}
    kind = data['deviceType']
    if not isinstance(kind, str) or kind not in DEVICE_TYPES:
        raise ValueError('Select a valid device type.')
    fields = dict(deviceType=kind)
    if data.get('legacyAudio') is True and kind == 'Audio Device' and data['event'] not in WAKE_TRIGGERS:
        fields['legacyAudio'] = True
    return fields


def store():
    return {key: normalized(row) for key, row in access.read(access.ROOT/FILE,{}).items()}


def authority(owner):
    if owner:
        scopes = access.devices().get(owner,{}).get('scopes',[])
        if not SCOPES.issubset(scopes) or not manager_components.component_enabled('bcm-remote',{'bcm-remote':access.addon_installed()}):
            raise PermissionError
        return scopes
    return ['control','custom']


def signature(row):
    return access.digest(json.dumps([row['id'],row['revision']]))


SELECTORS = {
    manager_catalog.catalog_action_id(component, name, kind): (kind, name, component)
    for kind,name,component in (('audio','Select Audio Output','audio'),
                                ('microphone','Select Microphone','audio'),
                                ('display','Select Desktop Display','displays'),
                                ('gameDisplay','Select Game Mode Display','displays'))
}


def catalog_version():
    # Atomic replacement also detects add/remove cycles with identical contents.
    try:
        info = (access.ROOT/FILE).stat()
    except FileNotFoundError:
        return 'empty'
    return access.digest(str((info.st_ino,info.st_mtime_ns,info.st_ctime_ns)))


def edit_stamp(row):
    return access.digest(json.dumps([signature(row),row['name'],row['enabled'],row.get('owner')]))


def reviewed_actions(records,owner,kind,steps,warnings=None):
    actions = choices(records,owner,kind)
    # A saved CEC command remains bound to its canonical ID and command.
    # Only the live catalog can authorize actual execution.
    missing = {s['id'] for s in steps if s['id'] not in actions and s['id'].startswith('displays-')}
    if missing:
        full = remote_integrations.registry(authority(owner),automation=True,reviewed_cec=True)
        for key in missing:
            item = full.get(key)
            if item and item['name'].startswith('HDMI-CEC:'):
                actions[key] = item
                if warnings is not None:
                    warnings.append(item['name']+' — Currently unavailable')
    return actions


def choices(records,owner,kind):
    options = remote_integrations.registry(authority(owner),automation=True)
    installed = manager_components.installed_components()
    for key,(selector,name,component) in SELECTORS.items():
        if manager_components.component_enabled(component, installed):
            options[key] = dict(id=key,group='Audio' if component=='audio' else 'Display',name=name,selector=selector,
                                risk=component=='displays',binding=access.digest(key))
    for key,row in records.items():
        if ((row['kind']=='routine' and kind in ('schedule','profile') or row['kind']=='launch')
                and row['enabled']):
            options[key] = dict(id=key,group='Routines' if row['kind']=='routine' else 'Apps',
                                name=row['name'],risk=row['risk'],binding=signature(row),
                                appKind=manager_actions.saved_app_kind(row) if row['kind']=='launch' else None)
    return {key:item for key,item in options.items() if not item.get('wrapper') and item.get('automatable',True)}


def next_time(row,now):
    """Use local civil time. Skip missing spring minutes and the second autumn occurrence."""
    date = dt.date.fromtimestamp(now)
    hour,minute = map(int,row['time'].split(':'))
    for i in range(15):
        day = dt.date.fromisoformat(row['date']) if row['repeat']=='once' else date+dt.timedelta(days=i)
        if row['repeat']=='weekly' and day.weekday() not in row['days']:
            continue
        local = dt.datetime.combine(day,dt.time(hour,minute))
        timestamp = int(local.timestamp())
        if timestamp>now and dt.datetime.fromtimestamp(timestamp)==local:
            return timestamp
        if row['repeat']=='once':
            break
    return None


def schedule_fields(data):
    repeat = data.get('repeat')
    clock = data.get('time')
    if isinstance(clock,str) and (match:=re.fullmatch(r'([0-9]{1,2}):?([0-9]{2})',clock.strip())):
        clock = match[1].zfill(2)+':'+match[2]
    if repeat not in ('daily','weekly','once') or not isinstance(clock,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',clock):
        raise ValueError('Choose a valid time.')
    days = data.get('days',[])
    if not isinstance(days,list) or len(days)>7 or any(type(d) is not int or not 0<=d<=6 for d in days) or repeat=='weekly' and not days:
        raise ValueError('Select weekdays.')
    try:
        date = dt.date.fromisoformat(data.get('date','')).isoformat() if repeat=='once' else ''
    except (ValueError,TypeError):
        raise ValueError('Choose a valid date for a one-time action.') from None
    return dict(repeat=repeat,date=date,days=days,time=clock)


def profile_fields(data, previous=None, *, restoring=False):
    data = normalized(data)
    event = data.get('event')
    if not isinstance(event,str) or event not in EVENTS:
        raise ValueError('Select an event.')
    fields = condition(data)
    expected = state.parameters(state.group(event),data) if event in state.EVENTS else {}
    if {'threshold','minutes'}.intersection(data)-expected.keys():
        raise ValueError('Unexpected event parameter.')
    if event in state.EVENTS:
        if not restoring and event not in state.catalog()[1]:
            raise ValueError('Event unavailable on this PC.')
        fields.update(expected)
    if event in WAKE_TRIGGERS:
        cycle = data.get('cycle','wake')
        if cycle not in ('startup','wake','both'):
            raise ValueError('Choose Startup, Wake or both.')
        fields['cycle'] = cycle
    mode, delay = data.get('modeFilter','any'),data.get('executionDelay',0)
    if mode not in WAKE_MODE_FILTERS or type(delay) is not int or delay not in WAKE_EXECUTION_DELAYS:
        raise ValueError('Choose a valid session mode and execution delay.')
    raw = data.get('targets',[])
    if not isinstance(raw,list) or len(raw)>32 or any(
            not isinstance(t,str) or not 1<=len(t)<=128 or not t.isprintable() for t in raw):
        raise ValueError('Choose valid devices.')
    targets = list(dict.fromkeys(raw))
    source = data.get('target','')
    if not isinstance(source,str) or len(source)>128 or source and not source.isprintable():
        raise ValueError('Select a valid event source.')
    if event in SELECTED and not targets:
        raise ValueError('Select at least one device.')
    if event in ('device+','device-') and source and not targets:
        targets = [source]
    if targets and event not in (*SELECTED,'device+','device-'):
        raise ValueError('Unexpected device filter.')
    if not targets and source:
        if event not in ('app+','app-','layout+','display+','display-') and (
                event not in ('game+','game-') or not re.fullmatch('[0-9]{1,10}',source)):
            raise ValueError('Select an available event source.')
    selected = targets or ([source] if source else [])
    names = {}
    if selected:
        previous = data if restoring else previous or {}
        saved = previous.get('targetNames',{}) if previous.get('event')==event and condition(previous)==condition(data) else {}
        if not isinstance(saved,dict):
            raise ValueError('Invalid source names.')
        try:
            known = {} if restoring else event_targets(event, **condition(data))
        except state.ERRORS:
            known = {}
        for key in selected:
            label = known.get(key) or saved.get(key)
            if not label and key==previous.get('target') and previous.get('event')==event:
                label = previous.get('targetName')
            if not isinstance(label,str) or not 1<=len(label)<=256 or not label.isprintable():
                raise ValueError('Select an available device or game.')
            names[key] = label
    return dict(fields,event=event,modeFilter=mode,executionDelay=delay,targets=targets,
                target=selected[0] if len(selected)==1 else '',targetNames=names,targetName=', '.join(names.values()))


def check_filters(row):
    tree = row.get('conditions',{})
    if tree.get('match')=='all':
        kinds = {v.get('kind') for v in tree['items']}
        if (row.get('modeFilter')=='game' and 'desktop' in kinds or
                row.get('modeFilter')=='desktop' and 'game' in kinds):
            raise ValueError('Incompatible session conditions.')


def checked(data,records,owner,key):
    kind,name = data.get('kind'),data.get('name')
    if kind not in KINDS or not isinstance(name,str) or not name.strip() or len(name)>64 or not name.isprintable():
        raise ValueError('Enter a name of up to 64 characters.')
    enabled = data.get('enabled',True)
    if type(enabled) is not bool:
        raise ValueError('Choose an activation state.')
    # Keep execution authority independent of the last editor.
    row = dict(id=key,owner=owner,kind=kind,name=name.strip(),revision=uuid.uuid4().hex,
               enabled=enabled,risk=False,steps=[])
    if kind=='launch':
        match = next((a for a,_ in pc_status.applications() if data.get('app')==a['id'] or data.get('app') in a.get('legacyIds',[])),None)
        if not match:
            raise ValueError('Select an installed app.')
        row.update(app=match['id'],appKind=match.get('kind') or manager_actions.saved_app_kind({'app':match['id']}),name=match['name'][:64])
        legacy = set(match.get('legacyIds',[])) | {match['id']}
        duplicate = next((r for r in records.values()
                          if r.get('app') in legacy and r['id']!=key),None)
        if duplicate:
            if key in records or duplicate['owner']!=owner or data.get('register') is not True:
                raise ValueError('This app is already saved.')
            if duplicate['enabled']:
                return duplicate
            row['id'] = duplicate['id']
        return row
    if kind=='profile':
        row.update(profile_fields(data,records.get(key)))
    if kind=='schedule':
        row.update(schedule_fields(data))
        row['next'] = next_time(row,time.time())
        if enabled and not row['next']:
            raise ValueError('Choose a future time on the PC.')
    if 'conditions' in data:
        row['conditions'] = state.checked(data['conditions'],DEVICE_TYPES,supported=state.catalog()[0],
                                          previous=records.get(key,{}).get('conditions'))
        check_filters(row)
    available = reviewed_actions(records,owner,kind,records.get(key,{}).get('steps',[]))
    steps = data.get('steps')
    if not isinstance(steps,list) or not 1<=len(steps)<=16:
        raise ValueError('Select an action. A sequence supports up to 16 steps.')
    for i,step in enumerate(steps):
        if not isinstance(step,dict) or set(step)-{'id','delay','params'}:
            raise ValueError('Invalid step.')
        delay = step.get('delay',0)
        if type(delay) is not int or not 0<=delay<=60:
            raise ValueError('Delay must be 0–60 seconds.')
        item = available.get(step.get('id'))
        if not item or item['id']==key or item.get('wrapper') or not item.get('automatable',True):
            raise ValueError('Choose an available action.')
        if row.get('event')=='stream+' and not item.get('safeAudio'):
            raise ValueError('Stream start only supports built-in audio actions.')
        if item['risk'] and item['id'] not in records and not (item.get('selector') or item.get('transition') or item.get('profileApply')) and i<len(steps)-1:
            raise ValueError('Place a disruptive or custom action last.')
        row['risk'] |= item['risk']
        saved = dict(id=item['id'],binding=item['binding'],delay=delay,name=item['name'])
        if item.get('transition'):
            saved['transition'] = item['transition']
        if item.get('selector'):
            params = step.get('params')
            if item['selector']=='audio' and (not isinstance(params,dict) or set(params)!={'output'}):
                raise ValueError('Choose an audio output.')
            manager_displays.selection_params(item['selector'],params)
            previous = next((s for entry in records.values() for s in entry['steps']
                             if s['id']==item['id'] and s.get('params')==params),None)
            try:
                selected = manager_displays.resolve_selection(item['selector'],params,require_available=False)
            except manager_displays.AmbiguousSelection:
                raise
            except state.ERRORS:
                if not previous:
                    raise ValueError('Choose a known device. The selection is unavailable.') from None
                saved.update(params=params,labels=previous.get('labels',{}))
            else:
                saved['labels'] = {field:r['label'][:256] for field,r in selected.items()}
                saved['params'] = {field:r['id'] for field,r in selected.items()} or params
        elif 'params' in step:
            raise ValueError('This action takes no device selection.')
        row['steps'].append(saved)
    if sum(s['delay'] for s in row['steps'])>120:
        raise ValueError('Total delay cannot exceed two minutes.')
    if row['risk'] and data.get('confirm') is not True:
        raise ValueError('Confirm the disruptive action.')
    return row


def event_targets(event, deviceType='any', legacyAudio=False, *, offline=None):
    if legacyAudio or event.startswith('audio'):
        # Card presence is independent of the selected output and volume.
        cards = core.DISPLAY_AUDIO._pactl_json(['list','cards'])
        result = {}
        for card in cards:
            name = card.get('name','')
            props = card.get('properties') or {}
            if name.startswith(('bluez_card.','alsa_card.usb-')):
                result[access.digest(ascii(name))] = str(props.get('device.description') or 'Audio device')[:100]
        return result
    if event in SELECTED or event in ('device+', 'device-', 'controller+', 'controller-'):
        if event.startswith('controller'):
            deviceType = 'Controller'
        rows, _ = wake.device_sources(core.HOME)
        if offline is not None:
            offline.update(k if event in SELECTED else access.digest(ascii(k)) for k,v in rows.items()
                           if v.get('connected') is False and deviceType in ('any',v['deviceType']))
        names = [r['name'] for r in rows.values() if deviceType in ('any', r['deviceType'])]
        return {(key if event in SELECTED else access.digest(ascii(key))):
                row['name']+(' · '+access.digest(ascii(key))[:6] if names.count(row['name'])>1 else '')
                for key, row in rows.items() if deviceType in ('any', row['deviceType'])}
    if event in state.EVENTS:
        return state.targets(state.group(event))
    if event in ('game+','game-'):
        return {key:name for key,name,_ in pc_status.games()}
    return {}


def public(row):
    result = {k:v for k,v in row.items() if k not in ('owner','steps','revision','lastTrigger','registration')}
    result['steps'] = [{k:v for k,v in step.items() if k not in ('binding','transition')} for step in row['steps']]
    if row.get('next'):
        result['nextText'] = time.strftime('%a %d %b %Y · %H:%M %Z',time.localtime(row['next']))
    return result


def portable():
    rows = []
    for row in store().values():
        saved = {k:v for k,v in row.items() if k not in ('owner','last','lastTrigger','result','next','trace','history')}
        if row.get('owner'):
            owner = row['owner']
            saved['delegation'] = owner[8:] if owner.startswith('missing-') else access.digest(owner)
        rows.append(saved)
    return rows


def imported(entries):
    if not isinstance(entries,list) or len(entries)>80:
        raise ValueError('Invalid automation list.')
    result = {}
    def label(value):
        if not isinstance(value,str) or not value.strip() or len(value)>256 or not value.isprintable():
            raise ValueError('Invalid automation label.')
        return value
    def reference(value,pattern):
        if not isinstance(value,str) or not re.fullmatch(pattern,value):
            raise ValueError('Invalid automation reference.')
        return value
    for data in entries:
        if not isinstance(data,dict) or data.get('kind') not in KINDS:
            raise ValueError('Invalid automation type.')
        key = reference(data.get('id'),'[a-f0-9]{32}')
        if key in result:
            raise ValueError('Duplicate automation.')
        kind = data['kind']
        row = dict(id=key,kind=kind,name=label(data.get('name'))[:64],owner=None,
                   revision=uuid.uuid4().hex,enabled=data.get('enabled',False),steps=[],risk=data.get('risk',True))
        if type(row['enabled']) is not bool or type(row['risk']) is not bool:
            raise ValueError('Invalid activation state.')
        if 'delegation' in data:
            digest = reference(data['delegation'],'[a-f0-9]{64}')
            row['owner'] = next((key for key in access.devices() if access.digest(key)==digest), 'missing-'+digest)
        tokens = data.get('registration',[])
        if not isinstance(tokens,list) or len(tokens)>80:
            raise ValueError('Invalid registration.')
        if tokens:
            row['registration'] = [reference(token,'[a-f0-9]{64}') for token in tokens]
        if kind=='schedule':
            row.update(schedule_fields(data))
            row['next'] = next_time(row,time.time())
            if not row['next']:
                row['enabled'] = False
        elif kind=='profile':
            row.update(profile_fields(data,restoring=True))
        elif kind=='launch':
            row.update(app=reference(data.get('app'),'app-[a-f0-9]{24}|steam-[0-9]{1,20}'))
        if 'conditions' in data and kind!='launch':
            row['conditions'] = state.checked(data['conditions'],DEVICE_TYPES,restoring=True)
            check_filters(row)
        steps = data.get('steps')
        if not isinstance(steps,list) or len(steps)>16 or (kind=='launch')!= (len(steps)==0):
            raise ValueError('Invalid automation steps.')
        for step in steps:
            if not isinstance(step,dict) or type(step.get('delay')) is not int or not 0<=step['delay']<=60:
                raise ValueError('Invalid automation delay.')
            action = reference(step.get('id'),'[a-f0-9]{32}|[a-z]+-[a-f0-9]{12}')
            saved = dict(id=action,name=label(step.get('name')),delay=step['delay'],binding=reference(step.get('binding',''),r'[a-zA-Z0-9_-]{0,128}'))
            if step.get('transition') in ('desktop','game'):
                saved['transition'] = step['transition']
            if action in SELECTORS:
                saved['params'] = manager_displays.selection_params(SELECTORS[action][0], step.get('params'))
                if 'labels' in step:
                    saved['labels'] = {key:label(step['labels'][key]) for key in saved['params'] if key in step['labels']}
            row['steps'].append(saved)
        if sum(s['delay'] for s in row['steps'])>120:
            raise ValueError('Total delay cannot exceed two minutes.')
        result[key] = row
    revisions = {d['id']:d.get('revision') for d in entries}
    for row in result.values():
        for step in row['steps']:
            nested = result.get(step['id'])
            if nested and step['binding']==signature(dict(nested,revision=revisions[nested['id']])):
                step['binding'] = signature(nested)
            if nested and not (nested['kind']=='launch' or nested['kind']=='routine' and row['kind'] in ('profile','schedule')):
                raise ValueError('Invalid nested automation.')
    return result


def registrations(key,actions=None):
    actions = manager_actions.load_custom_actions() if actions is None else actions
    return {name:args[1] for name,entry in actions['actions'].items()
            for filename,args in [manager_actions.custom_action_entry(entry)]
            if filename=='bcm-automation.py' and len(args)==2 and args[0]==key and re.fullmatch('[a-f0-9]{64}',args[1])}


def register(row,records):
    """Reuse the original executable references and authorize this reviewed revision."""
    if not (bcm_paths.data_dir()/'backend/automation.py').is_file():
        raise ValueError('Update the installed backend first.')
    originals = snapshot_files([manager_actions.custom_actions_path(),access.ROOT/FILE])
    wrapper = core.CUSTOM_BIN/'bcm-automation.py'
    existed = wrapper.exists()
    tokens = registrations(row['id'])
    try:
        if tokens:
            if not existed:
                if core.CUSTOM_BIN.is_symlink() or wrapper.is_symlink():
                    raise ValueError('Unsafe automation script path.')
                core.CUSTOM_BIN.mkdir(mode=0o700,parents=True,exist_ok=True)
                with os.fdopen(os.open(wrapper,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o700),'wb') as out:
                    out.write(WRAPPER)
            path = manager_actions.valid_custom_script(wrapper.name)
            if path.stat().st_size!=len(WRAPPER) or path.read_bytes()!=WRAPPER:
                raise ValueError('The installed automation script has changed.')
        else:
            token = signature(row)
            label = row['name']
            if row.get('kind')=='launch' and not label.lower().startswith('launch '):
                label = 'Launch '+label
            slug = re.sub('[^a-z0-9]+','-',label.lower()).strip('-')[:20]
            slug = 'bcm-'+(slug or 'action')+'-'+row['id'][:8]+'-'+token[:6]
            manager_actions.import_custom_action(slug,wrapper.name,base64.b64encode(WRAPPER).decode(),[row['id'],token])
            tokens = {'user-'+slug:token}
        row['registration'] = sorted(set(tokens.values()))
        records[row['id']] = row
        access.write(access.ROOT/FILE,records)
    except Exception:
        rollback_files(originals)
        if not existed and wrapper.is_file() and not wrapper.is_symlink() and wrapper.read_bytes()==WRAPPER:
            wrapper.unlink()
        core.ALIASES.sync_aliases()
        raise
    return {'message':row['name']+' saved as an action.'}


def remove(row,records,keys=None):
    """Remove generated actions and direct assignments, pausing dependent sequences."""
    import shlex
    actions = manager_actions.load_custom_actions()
    keys = keys or {row['id']}
    generated = {name:token for key in keys for name,token in registrations(key,actions).items()}
    targets = {'custom:'+name for name in generated}
    references = set(generated) | {'target:'+target for target in targets}
    preferences = core.ALIASES.load_preferences()
    _,aliases = core.ALIASES._registry(preferences=preferences)
    action_ids = set()
    for name in generated:
        filename,args = manager_actions.custom_action_entry(actions['actions'][name])
        command = shlex.join([str(core.CUSTOM_BIN/filename),*args])
        action_ids.add(manager_catalog.catalog_action_id('custom',name,command))
    for alias,target in aliases.items():
        if target in targets:
            command = '~/.local/share/bazzite-companion-manager/bin/'+alias
            action_ids.add(manager_catalog.catalog_action_id('aliases',alias,command))
    dependent = keys | action_ids
    changed = []
    paths = [access.ROOT/FILE,manager_actions.custom_actions_path(),core.ALIASES.PREFERENCES,
             core.CONF/'hotkeys.json',core.CONF/'action-favorites.json',access.ROOT/remote_integrations.FILE,
             *(core.controller_path(kind)[0] for kind in core.CONTROLLER_KINDS)]
    with access.pairing_lock():
        originals = snapshot_files(paths)
        try:
            if generated:
                for kind in core.CONTROLLER_KINDS:
                    bindings = manager_controllers.controller_bindings(kind)
                    remaining = [b for b in bindings if b['action'] not in references]
                    if remaining!=bindings:
                        manager_controllers.save_controller(kind,remaining,restart_reader=False)
                        changed.append(kind)
                hotkeys = manager_keyboard.get_hotkeys()
                remaining = [b for b in hotkeys['bindings'] if b['action'] not in references]
                if remaining!=hotkeys['bindings']:
                    manager_keyboard.save_hotkeys({**hotkeys,'bindings':remaining})
                for name in generated:
                    del actions['actions'][name]
                preferences['overrides'] = {k:v for k,v in preferences['overrides'].items() if k not in targets}
                preferences['extra'] = {k:v for k,v in preferences['extra'].items() if v not in targets}
                core.ALIASES.validate_aliases(actions=actions,preferences=preferences)
                core.backup_atomic(manager_actions.custom_actions_path(),actions)
                core.backup_atomic(core.ALIASES.PREFERENCES,preferences)
                core.ALIASES.sync_aliases()
                favorites = manager_catalog.action_favorites()
                if action_ids.intersection(favorites):
                    manager_catalog.save_action_favorites({k:v for k,v in favorites.items() if k not in action_ids})
                path = access.ROOT/remote_integrations.FILE
                if path.is_file():
                    grants = access.read(path,{})
                    for grant in grants.get('items',{}).values():
                        if action_ids.intersection(grant['actions']):
                            grant['actions'] = {k:v for k,v in grant['actions'].items() if k not in action_ids}
                            if not grant['actions']:
                                grant['enabled'] = False
                    access.write(path,grants)
            for key in keys:
                del records[key]
            # Pause transitive dependents. Keep steps so the user can repair them.
            visited = set()
            while dependent:
                visited.update(dependent)
                dependent = {key for key,entry in records.items() if key not in visited
                             and any(step['id'] in dependent for step in entry['steps'])}
                for key in dependent:
                    records[key].update(enabled=False,result='Referenced action removed')
            access.write(access.ROOT/FILE,records)
            if changed:
                refresh_changed_controller_readers(changed)
        except Exception:
            rollback_files(originals)
            core.ALIASES.sync_aliases()
            if changed:
                refresh_changed_controller_readers(changed,strict=False)
            raise
    message = row['name']+' deleted. Generated actions and assignments removed. Dependent automation paused.'
    wrapper = core.CUSTOM_BIN/'bcm-automation.py'
    if generated and not any(manager_actions.custom_action_entry(entry)[0]==wrapper.name for entry in actions['actions'].values()):
        try:
            if (not core.CUSTOM_BIN.is_symlink() and not wrapper.is_symlink() and wrapper.is_file()
                    and wrapper.stat().st_size==len(WRAPPER) and wrapper.read_bytes()==WRAPPER):
                wrapper.unlink()
        except OSError:
            message += ' The unused automation script could not be removed.'
    return {'message':message}


def launch_app(target):
    # During capture these files hold rollback state for the live stream.
    if (remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists()):
        if not remote_streaming.active(remote_streaming.BRIDGE_UNIT):
            raise ValueError('Streaming recovery pending.')
    if not pc_status.launch(target):
        raise ValueError('The desktop could not open this app.')


def manage(data,owner=None):
    authority(owner)
    op = data.get('op','list')
    if op=='devices':
        selected = SELECTORS.get(data.get('action'))
        if not selected:
            raise ValueError('Unknown selector.')
        manager_components.require_component_enabled(selected[2])
        inventory = manager_displays.configuration_inventory(selected[0])
        if selected[0]=='audio':
            return {'output':inventory['output']}
        return inventory
    if op=='version':
        return {'catalogVersion':catalog_version()}
    if op=='apps':
        def title(app):
            return [int(part) if part.isdecimal() else part for part in re.split(r'(\d+)',app['name'].casefold())]
        return {'apps':sorted(pc_status.launcher_inventory(),key=title)}
    if op=='sources' and data.get('source') in state.REFERENCES.values():
        return {'targets':state.targets(data['source'],data.get('deviceType','any'))}
    if op=='targets' and data.get('event') in EVENTS:
        offline = set()
        targets = event_targets(data['event'],offline=offline,**condition(data))
        return {'targets':targets,'offline':sorted(offline)}
    if op=='launch':
        for entry in store().values():
            if entry.get('app') and entry['app']==data.get('app'):
                authority(entry['owner'])
                if not entry['enabled']:
                    raise ValueError('Enable this saved app first.')
        launch_app(data.get('app'))
        return {'message':'Launch requested.'}
    with core.controller_config_lock():
        records = store()
        key = data.get('id')
        current = records.get(key)
        shared_app = current and current['kind']=='launch'
        if op in ('save','rename','remove','register') and (shared_app or data.get('kind')=='launch'):
            if 'catalogVersion' in data and data['catalogVersion']!=catalog_version():
                raise ValueError('Saved apps changed. Refresh and retry.')
        if current and 'stamp' in data and data['stamp']!=edit_stamp(current):
            raise ValueError('Saved app changed. Refresh and retry.' if shared_app else 'Entry changed. Refresh and retry.')
        if key is not None and not current:
            raise PermissionError
        if op=='rename' and shared_app:
            name = data.get('name')
            if not isinstance(name,str) or not 1<=len(name.strip())<=64 or not name.isprintable():
                raise ValueError('Enter a name of up to 64 characters.')
            # A display label never changes the reviewed executable or invalidates bindings.
            for entry in records.values():
                if entry.get('app')==current['app']:
                    entry['name'] = name.strip()
        elif op in ('save','validate'):
            if current and current['kind']!=data['kind']:
                raise PermissionError
            key = key or uuid.uuid4().hex
            principal = current['owner'] if current else owner
            authority(principal)
            row = checked(data,records,principal,key)
            warnings = [] if op=='validate' else None
            validate_sequence(row,records,warnings=warnings)
            if op=='validate':
                return {'message':' '.join(['Sequence checked. No actions ran.',*dict.fromkeys(warnings)]).strip()}
            if current and current.get('history'):
                row['history'] = current['history']
            key = row['id']
            current = records.get(key)
            if not current and len(records)>=80:
                raise ValueError('Remove an unused entry first.')
            if current and row['kind']=='routine' and current['owner']==principal and current['steps']==row['steps'] and current.get('conditions')==row.get('conditions'):
                row['revision'] = current['revision']
                if current.get('registration'):
                    row['registration'] = current['registration']
            if row['enabled'] and row['kind'] in ('launch','routine') and data.get('register') is True:
                if current and all(current.get(field)==value for field,value in row.items() if field!='revision'):
                    row = current
                return register(row,records)
            wake.remember_references(core.HOME,row)
            records[key] = row
        elif op=='list':
            options = reviewed_actions(records,owner,'schedule',[s for r in records.values() for s in r['steps']])
            actions = manager_actions.load_custom_actions()
            items = []
            revoked = set()
            for entry in records.values():
                try:
                    authority(entry['owner'])
                except PermissionError:
                    revoked.add(entry['id'])
            blocked = set(revoked)
            for _ in range(2):  # A rule may contain a routine which launches a saved app.
                blocked.update(key for key,r in records.items() if any(s['id'] in blocked for s in r['steps']))
            for key in blocked:
                options.pop(key,None)
            hidden = wake.hidden_references(core.HOME)
            for entry in records.values():
                tokens = registrations(entry['id'],actions).values()
                reviewed = set(entry.get('registration',[])) | {signature(entry)}
                item = public(entry)
                if entry['id'] in revoked:
                    item['recoverable'] = True
                    item['blocked'] = 'Previous Remote authorization unavailable. Review and recover this entry before enabling it.'
                elif wake.referenced_devices(entry) & hidden:
                    item['blocked'] = 'A referenced device is hidden. Show it or edit this entry.'
                elif entry['id'] in blocked:
                    item['blocked'] = 'Remote action unavailable. Edit the sequence to replace it.'
                item['stamp'] = edit_stamp(entry)
                if entry['kind']=='launch':
                    item.update(stamp=edit_stamp(entry),appKind=manager_actions.saved_app_kind(entry))
                for step in item['steps']:
                    choice = options.get(step['id'])
                    if choice:
                        step['name'] = choice['name']
                    else:
                        item['unavailable'] = True
                    if not choice and step['name'].startswith('user-bcm-'):
                        step['name'] = 'Unavailable automation'
                items.append(item | {'local':entry['id'] not in revoked,
                                     'registered':bool(reviewed.intersection(tokens))})
            # Old versions allowed separate copies per owner. Keep execution IDs
            # for reviewed bindings, but show one saved entry per app.
            primary = {}
            for entry in items:
                if entry['kind']=='launch':
                    old = primary.get(entry['app'])
                    if not old or (entry['enabled'],entry['registered'])>(old['enabled'],old['registered']):
                        primary[entry['app']] = entry
            items = [entry for entry in items if entry['kind']!='launch' or primary[entry['app']] is entry]
            for entry in primary.values():
                entry['copies'] = sum(r.get('app')==entry['app'] for r in records.values())
            predicates,extra = state.catalog()
            return dict(items=items,catalogVersion=catalog_version(),
                        actions=[{k:v for k,v in a.items() if k not in ('binding','alias')} for a in options.values() if not a.get('alias')],
                        conditions=predicates,events={k:v for k,v in EVENTS.items() if k not in state.EVENTS or k in extra},deviceTypes=DEVICE_TYPES,wakeTriggers=list(WAKE_TRIGGERS),
                        wakeDelays=list(WAKE_EXECUTION_DELAYS),
                        today=dt.date.today().isoformat(),zone=time.strftime('%Z · UTC%z'))
        elif not current:
            raise ValueError('Select an existing entry.')
        elif op=='remove':
            if shared_app:
                copies = {k for k,r in records.items() if r.get('app')==current['app']}
                if len(copies)>1 and data.get('copies')!=len(copies):
                    raise ValueError('Review all saved copies before deleting.')
                return remove(current,records,copies)
            return remove(current,records)
        elif op=='recover':
            if data.get('confirm') is not True or data.get('stamp')!=edit_stamp(current):
                raise ValueError('Review the current entry before recovery.')
            try:
                authority(current['owner'])
            except PermissionError:
                current.update(owner=owner,enabled=False)
                current.pop('lastTrigger',None)
            else:
                raise ValueError('This entry already has a valid authorization.')
        elif op in ('enable','disable'):
            if op=='enable':
                authority(current['owner'])
                if current.get('conditions'):
                    state.checked(current['conditions'],DEVICE_TYPES,supported=state.catalog()[0],previous=current['conditions'])
                if current.get('event') in state.EVENTS:
                    profile_fields(current,current)
                validate_sequence(current,records)
                if current['risk'] and data.get('confirm') is not True:
                    raise ValueError('Confirm the disruptive action.')
                if current['kind']=='schedule':
                    current['next'] = next_time(current,time.time())
                    if not current['next']:
                        raise ValueError('Edit this schedule and choose a future time.')
            current['enabled'] = op=='enable'
        elif op=='cancel':
            marker = bcm_paths.runtime_dir()/('bcm-stop-'+key)
            try:
                os.utime(marker,ns=(time.time_ns(),time.time_ns()),follow_symlinks=False)
            except FileNotFoundError:
                return {'message':'No running sequence.'}
            return {'message':'Stop requested before the next step.'}
        elif op=='run' and current['kind'] in ('routine','launch'):
            if not current['enabled']:
                raise ValueError('Enable this entry first.')
            if current['risk'] and data.get('confirm') is not True:
                raise ValueError('Confirm the disruptive action.')
            validate_sequence(current,records)
            submit(current)
            return {'message':'Started. Refresh to see the result.'}
        elif op=='register' and current['enabled'] and current['kind'] in ('routine','launch'):
            authority(current['owner'])
            return register(current,records)
        else:
            raise ValueError('Unknown automation request.')
        access.write(access.ROOT/FILE,records)
    return {'message':'Saved.'}


def check_visibility(row):
    if wake.referenced_devices(row) & wake.hidden_references(core.HOME):
        raise ValueError('A referenced device is hidden. Show it or edit this entry.')


def verify(row):
    check_visibility(row)
    if row.get('_resume_cancel') is not None and row['_resume_cancel'].is_set():
        raise ValueError('Resume cycle ended.')
    authority(row['owner'])
    latest = store().get(row['id'])
    claimed = latest and row.get('_claim') and latest.get('lastTrigger')==row['_claim'] and row.get('repeat')=='once'
    if not latest or latest.get('owner')!=row.get('owner') or not (latest['enabled'] or claimed) or latest['revision']!=row['revision']:
        raise ValueError('Entry changed or disabled.')


def validate_sequence(row, records, ancestors=(), *, warnings=None):
    check_visibility(row)
    if row['id'] in ancestors:
        raise ValueError('Circular automation dependency.')
    actions = reviewed_actions(records,row['owner'],row['kind'],row['steps'],warnings) if row['steps'] else {}
    if warnings is not None:
        if row.get('targetNames'):
            try:
                offline = set()
                available = event_targets(row['event'],offline=offline,**condition(row))
            except state.ERRORS:
                available = {}
            warnings.extend(v+' — Currently unavailable' for k,v in row['targetNames'].items() if k not in available or k in offline)
        if row.get('conditions'):
            state.checked(row['conditions'],DEVICE_TYPES,previous=row['conditions'],warnings=warnings)
    expanded = []
    for index,step in enumerate(row['steps'],1):
        item = actions.get(step['id'])
        if not item or not item.get('automatable',True) or item['binding']!=step['binding'] or (item['risk'] and not row['risk']):
            raise ValueError('Missing or changed action. Review the sequence.')
        if item.get('selector'):
            manager_displays.selection_params(item['selector'],step.get('params'))
            if warnings is not None:
                try:
                    manager_displays.resolve_selection(item['selector'],step['params'])
                except manager_displays.AmbiguousSelection:
                    raise
                except state.ERRORS:
                    warnings.append(device_step(index,step)+' — Currently unavailable')
        child = records.get(step['id'])
        if child:
            authority(child['owner'])
        if child and child['kind']=='routine':
            expanded.extend(validate_sequence(child,records,(*ancestors,row['id']),warnings=warnings))
        else:
            expanded.append(item)
    for item in expanded[:-1]:
        if item.get('transition'):
            raise ValueError('Place the session switch last.')
        if item['risk'] and not (item.get('selector') or item.get('profileApply')):
            raise ValueError('Place a disruptive or custom action last.')
    return expanded


def device_step(index,step):
    label = next(iter(step.get('labels',{}).values()),'')
    return f"Step {index} · {label if label and not label.isdecimal() else step['name']}"


class StepError(ValueError):
    pass


class ConditionsNotMet(Exception):
    pass


class Skipped(Exception):
    pass


def check_state(row):
    tree = row.get('conditions',dict(match='all',items=[]))
    mode = row.get('modeFilter','any')
    if mode!='any' and row.get('event') not in WAKE_TRIGGERS:
        tree = dict(match='all',items=[dict(kind=mode),tree])
    snapshot = state.Snapshot()
    if row.get('_cycle') and row.get('_detection_failed'):
        snapshot.cache['devices'] = None
    status = state.evaluate(tree,snapshot)
    if status is None:
        raise Skipped('Skipped — unavailable state')
    if not status:
        raise ConditionsNotMet('Skipped — conditions not met')


def perform(row,started,cancel,parent=None):
    verify(row)
    if row['kind']=='launch':
        launch_app(row['app'])
        return True
    pending = False
    for i,step in enumerate(row['steps']):
        deadline = time.monotonic()+step['delay']
        if i==0 and row.get('event') not in WAKE_TRIGGERS:
            deadline += row.get('executionDelay',0)
        resume_cancel = (parent or row).get('_resume_cancel')
        while True:
            if resume_cancel is not None and resume_cancel.is_set():
                raise ValueError('Resume cycle ended.')
            if time.monotonic()-started>180 or (cancel.is_file() and cancel.stat().st_mtime>=row['_start']):
                raise ValueError('Stopped.')
            if time.monotonic()>=deadline:
                break
            time.sleep(max(0,min(.5,deadline-time.monotonic())))
        if parent:
            verify(parent)
        verify(row)
        if i==0:
            check_state(row)
        records = store()
        item = choices(records,row['owner'],row['kind']).get(step['id'])
        if not item and step.get('name','').startswith('HDMI-CEC:'):
            raise StepError(device_step(i+1,step)+' — Currently unavailable')
        if item and item['risk'] and not row['risk']:
            raise ValueError('Review the action confirmation.')
        if row.get('event')=='stream+' and not (item and item.get('safeAudio')):
            raise ValueError('Stream start only supports built-in audio actions.')
        if not item or not item.get('automatable',True) or item['binding']!=step['binding']:
            raise ValueError('Action changed. Review the steps.')
        trace = row.setdefault('_trace',[])
        trace.append(f"{i+1} {item.get('name') or step.get('name') or 'Action'}")
        if item.get('risk') and item['id'] not in records and not (item.get('selector') or item.get('transition') or item.get('profileApply')) and i<len(row['steps'])-1:
            raise ValueError('Place a disruptive or custom action last.')
        if item['id'] in records:
            child = records[item['id']]
            child['_start'] = row['_start']
            child['_trace'] = trace
            child['_batch'] = row.setdefault('_batch',{})
            child['_resume_cancel'] = resume_cancel
            try:
                pending |= perform(child,started,cancel,row)
            except ConditionsNotMet as error:
                trace.append(child['name']+' · '+str(error))
        else:
            if item.get('safeAudio'):
                outcome = manager_catalog.run_test_action(item['id'],'',True,'',registered=start_registered)
                requested = isinstance(outcome,dict) and outcome.get('pending') is True
                pending |= requested
                trace.append('requested' if requested else 'ok')
                continue
            if remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists():
                raise ValueError('Streaming recovery pending.')
            remote_streaming.require_capture_idle()
            if item.get('transition'):
                root = parent or row
                if root.get('_cycle'):
                    root['_request'] = (item['transition'],dict(row))
                else:
                    switch_session(item['transition'],row,trace)
                continue
            if item.get('selector'):
                retries = 2*wake.RESUME_WINDOW if (parent or row).get('_cycle') else 4
                for attempt in range(retries+1):
                    try:
                        manager_displays.apply_selection(item['selector'],step['params'])
                        break
                    except manager_displays.AmbiguousSelection:
                        raise StepError(device_step(i+1,step)+' — Ambiguous device') from None
                    except manager_displays.SelectionUnavailable:
                        if attempt==retries:
                            raise StepError(device_step(i+1,step)+' — Currently unavailable') from None
                        time.sleep(.5)
                        if parent:
                            verify(parent)
                        verify(row)
                        if cancel.stat().st_mtime>=row['_start']:
                            raise ValueError('Stopped.')
                        current = choices(store(),row['owner'],row['kind']).get(step['id'])
                        if not current or current['binding']!=step['binding']:
                            raise ValueError('Missing or changed action. Review the sequence.')
                        if remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists():
                            raise ValueError('Streaming recovery pending.')
                        remote_streaming.require_capture_idle()
                trace.append('saved for Game Mode' if item['selector']=='gameDisplay' else 'ok')
                continue
            outcome = manager_catalog.run_test_action(item['id'],'',True,'EXECUTE' if item['risk'] else '',registered=start_registered,wait_for_command=True)
            asynchronous = isinstance(outcome,dict) and outcome.get('pending') is True
            trace.append('requested' if asynchronous else 'ok')
            pending |= asynchronous
    return pending


def switch_session(destination,row,trace):
    def mode():
        current = remote_streaming.session_kind(require_plasma=True)
        return 'desktop' if current in ('wayland','x11') else current

    batch = row.setdefault('_batch',{})
    if batch.get('destination',destination)!=destination:
        trace.append('conflicting session requests')
        raise ValueError('Session conflict.')
    batch['destination'] = destination
    current = mode()
    if current==destination:
        trace.append('already in '+destination)
        return
    if current not in ('desktop','game'):
        raise ValueError('Session unavailable.')
    action = 'plasma' if destination=='desktop' else 'game'
    if action=='game' and row.get('_resume_cancel') is not None:
        action = 'wake-game'
    trace.append('request '+destination)
    outcome = core.script_check([str(core.BIN/'session-switch'),action],20)
    if outcome['code']:
        raise ValueError('Session switch failed.')
    deadline = time.monotonic()+60
    while time.monotonic()<deadline:
        verify(row)
        if mode()==destination and (destination!='game' or wake.steam_game_mode_ready()):
            trace.append('ready '+destination)
            return
        time.sleep(1)
    raise ValueError('Session did not become ready.')


def commit_session(row):
    """Recheck the reviewed chain after every participating rule has prepared."""
    destination,requester = row['_request']
    verify(row)
    verify(requester)
    validate_sequence(row,store())
    batch = row['_batch']
    if batch.get('conflict'):
        raise ValueError('Session conflict.')
    if 'error' in batch:
        raise batch['error']
    if 'done' in batch:
        row['_trace'].append('shared switch to '+destination)
    else:
        remote_streaming.require_capture_idle()
        if remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists():
            raise ValueError('Streaming recovery pending.')
        try:
            switch_session(destination,requester,row['_trace'])
        except Exception as error:
            batch['error'] = error
            raise
        batch['done'] = True


def execute(row,lock):
    result = 'Completed'
    cancel = bcm_paths.runtime_dir()/('bcm-stop-'+row['id'])
    try:
        if row.pop('_waiting',False):
            deadline = time.monotonic()+90
            while True:
                try:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic()>=deadline:
                        raise TimeoutError('Automation busy.')
                    time.sleep(.25)
        with core.controller_config_lock():
            if '_commit' in row:
                if not cancel.is_file() or cancel.stat().st_mtime>=row['_start']:
                    raise ValueError('Stopped.')
            else:
                cancel.unlink(missing_ok=True)
                cancel.touch(mode=0o600,exist_ok=False)
                os.utime(cancel,(0,0))
                row['_start'] = time.time()
        if '_commit' in row:
            commit_session(row)
            result = row['_commit']
        else:
            row['_trace'] = [EVENTS.get(row.get('event'),row['kind'])]
            if row.get('_cycle'):
                row['_trace'].insert(0,'Startup' if row['_cycle']=='startup' else 'Wake')
            validate_sequence(row,store())
            if perform(row,time.monotonic(),cancel):
                result = 'Action requested. Completion unconfirmed.'
            if '_request' in row:
                row['_commit'] = result
                result = 'Waiting for session switch'
    except (Skipped,ConditionsNotMet) as error:
        result = str(error)
    except Exception as error:
        reason = 'Permission revoked' if isinstance(error,PermissionError) else 'Action unavailable'
        if isinstance(error,StepError) or isinstance(error,ValueError) and str(error) in (
                'Place the session switch last.', 'Session conflict.', 'Session switch failed.',
                'Session unavailable.', 'Command failed or timed out.', 'Session did not become ready.', 'Stopped.',
                'Streaming recovery pending.', 'Entry changed or disabled.', 'Resume cycle ended.',
                'Missing or changed action. Review the sequence.', 'Circular automation dependency.'):
            reason = str(error)
        row.setdefault('_trace',[]).append(reason)
        bcm_log.record('automation','run-failed',error)
        result = 'Action failed · '+reason
    finally:
        if '_start' in row and result!='Waiting for session switch':
            try:
                cancel.unlink(missing_ok=True)
            except OSError:
                pass
        lock.close()
        with core.controller_config_lock():
            records = store()
            saved = records.get(row['id'])
            if saved and saved['revision']==row['revision']:
                if result!='Waiting for session switch':
                    history = dict(at=time.strftime('%Y-%m-%d %H:%M %Z'),result=result,trace=row.get('_trace',[]))
                    saved['history'] = ([history]+saved.get('history',[]))[:20]
                saved.update(last=time.strftime('%Y-%m-%d %H:%M %Z'),result=result,trace=row.get('_trace',[]))
                access.write(access.ROOT/FILE,records)
    return result in ('Completed','Action requested. Completion unconfirmed.','Waiting for session switch')


def submit(row,wait=False):
    if '_commit' not in row:
        verify(row)
    lock = (bcm_paths.runtime_dir()/'bcm-automation.lock').open('a')
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        if not row.get('_claim'):
            lock.close()
            raise ValueError('Another automation is running.') from None
        row['_waiting'] = True
    if wait:
        return execute(row,lock)
    threading.Thread(target=execute,args=(row,lock),daemon=True,name='Action sequence').start()


def start_registered(argv):
    """Start a saved automation from its wrapper command without a second process."""
    if Path(argv[0]).read_bytes()!=WRAPPER:
        return False
    execute_registered(argv[1:],wait=False)
    return True


def execute_registered(args,wait=True):
    row = store().get(args[0]) if len(args)==2 else None
    if not row or (signature(row)!=args[1] and args[1] not in row.get('registration',[])) or row['kind'] not in ('routine','launch'):
        raise ValueError('Review and register the updated action in Manager.')
    if submit(row,wait) is False:
        raise ValueError('Automation failed.')


class Triggers:
    """One bounded worker on the listener loop, with no thread when triggers are absent."""
    def __init__(self):
        self.stamp = self.worker = self.cursor = None
        self.due = float('inf')
        self.previous = {}
        self.unseen = {}
        self.edges = state.Edges()
        self.device_mode = None
        self.idle = state.IdleMonitor()
        self.last = 0
        self.started = time.time()
        self.suspended = time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic()

    def tick(self,app):
        if self.worker and self.worker.is_alive():
            return
        try:
            stamp = (access.ROOT/FILE).stat().st_mtime_ns
        except FileNotFoundError:
            self.edges = state.Edges()
            self.idle.reset()
            self.previous.clear()
            return
        now = time.time()
        suspended = time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic()
        if suspended-self.suspended>0.5:
            # Drop deadlines crossed in suspend, even during the dispatch grace period.
            self.started = now
            self.edges = state.Edges()
            self.idle.reset()
            self.previous.clear()
            self.due = now
        self.suspended = suspended
        cursor = app.changes.cursor if app.changes else None
        if stamp==self.stamp and now<self.due and (not self.previous or cursor==self.cursor or now-self.last<4):
            return
        self.stamp,self.cursor,self.last = stamp,cursor,now
        records = [r for r in store().values() if r['enabled'] and (
            r['kind'] in ('profile','schedule') or any(c['kind']=='idle' for c in state.leaves(r.get('conditions',{}))))]
        if not records:
            self.edges = state.Edges()
            self.idle.reset()
            self.previous.clear()
            self.due = float('inf')
            return
        self.due = now+(3 if any(r.get('event','').startswith('device') for r in records)
                        else 10 if any(r['kind']=='profile' or r.get('conditions') for r in records) else 60)
        self.worker = threading.Thread(target=self.process,args=(app,records,now),daemon=True,name='Automation triggers')
        self.worker.start()

    def process(self,app,records,now):
        try:
            self.check(app,records,now)
        except Exception as error:
            bcm_log.record('automation','trigger-check-failed',error)
            self.due = time.time()+10

    def check(self,app,records,now):
        active = []
        hidden = wake.hidden_references(core.HOME)
        if hidden != getattr(self,'hidden',set()):
            self.previous.clear()
            self.hidden = hidden
        for record in records:
            if wake.referenced_devices(record) & hidden:
                continue
            try:
                authority(record['owner'])
            except PermissionError:
                continue
            active.append(record)
        thresholds = {c['minutes'] for r in active for c in state.leaves(r.get('conditions',{})) if c['kind']=='idle'}
        thresholds.update(r['minutes'] for r in active if r.get('event') in ('idle+','idle-'))
        records = [r for r in active if r['kind'] in ('profile','schedule')]
        events = {r['event'] for r in records if r['kind']=='profile'}
        samples = {}
        snapshot = state.Snapshot()
        if set(self.idle.timers.values())!=thresholds:
            for r in records:
                if r.get('event') in ('idle+','idle-'):
                    self.edges.previous.pop(r['revision'],None)
        snapshot.cache['idle'] = self.idle.observe(thresholds,app)
        if events.intersection(state.EVENTS):
            self.edges.begin(records,snapshot.get('mode'),now)
            if events.intersection(('remote+','remote-')) and getattr(app,'changes',None):
                with app.changes.owner_lock:
                    snapshot.cache['remote'] = set(app.changes.owners)
        if events.intersection(('desktop','game')):
            if mode:=snapshot.get('mode'):
                samples['mode'] = {mode}
        if any(row.get('legacyAudio') for row in records):
            try:
                samples['audio'] = set(event_targets('audio+'))
            except (OSError,ValueError,RuntimeError):
                pass
        if any(row.get('event') in ('device+', 'device-') and not row.get('legacyAudio') for row in records):
            try:
                mode = snapshot.get('mode')
                if mode!=self.device_mode:
                    for rule in records:
                        if rule.get('event') in ('device+','device-'):
                            self.previous.pop(rule['revision'],None)
                    self.device_mode = mode
                inventory, failed = wake.device_sources(core.HOME)
                samples['device'] = {access.digest(ascii(key)): (row['deviceType'], key.partition('-')[0]+'-')
                                     for key, row in inventory.items() if row['connected']}
            except (OSError,ValueError,RuntimeError):
                pass
        if events.intersection(('game+','game-')):
            game = pc_status.sample(False,True)['game']
            if not game or 'id' in game or game.get('runningIds'):
                samples['game'] = set(game.get('runningIds') or [game['id']]) if game else set()
        if events.intersection(('stream+','stream-')):
            with app.streaming.lock:
                lease = app.streaming.current
                if lease and lease.get('resource'):
                    samples['stream'] = {'active'}
                elif not lease and not remote_layout.journal_path().exists() and not remote_streaming.audio_recovery_path().exists():
                    samples['stream'] = set()
        live = set()
        batch = {}
        for row in records:
            due = False
            if row['kind']=='profile':
                key = row['revision']
                event = row['event']
                if event in WAKE_TRIGGERS:
                    continue
                if event in state.EVENTS:
                    due = self.edges.observe(row,snapshot,now)
                    if state.group(event) in ('layout','network','locked','display') and now-row.get('lastTrigger',0)<60:
                        due = False
                else:
                    live.add(key)
                    group = 'mode' if event in ('desktop','game') else event[:-1]
                    if row.get('legacyAudio'):
                        group = 'audio'
                    if group not in samples:
                        continue
                    new = samples[group]
                    old = self.previous.get(key,new)
                    if group == 'device':
                        unseen = self.unseen.get(key,set()) if key in self.previous else failed
                        self.unseen[key] = unseen & failed
                        new = {**new, **{k:v for k,v in old.items() if v[1] in failed}}
                        before, after = (new, old) if event.endswith('-') else (old, new)
                        diff = {k for k in after.keys()-before.keys() if after[k][1] not in unseen
                                and row['deviceType'] in ('any', after[k][0])}
                    else:
                        diff = old-new if event.endswith('-') else new-old
                    self.previous[key] = new
                    target = event if group=='mode' else row['target']
                    selected = row.get('targets') or ([target] if target else [])
                    due = bool(diff) and (not selected or bool(diff.intersection(selected))) and now-row.get('lastTrigger',0)>=60
                if not due:
                    continue
            elif row.get('next',0)>now:
                self.due = min(self.due,row['next'])
                continue
            with core.controller_config_lock():
                records_now = store()
                current = records_now.get(row['id'])
                if current!=row:
                    continue
                if row['kind']=='schedule':
                    due = self.started<=row['next'] and 0<=now-row['next']<(10 if row['risk'] else 60) and time.strftime('%H:%M',time.localtime(row['next']))==row['time']
                    current['next'] = next_time(row,now)
                    if not current['next']:
                        current['enabled'] = False
                current.update(lastTrigger=now,last=time.strftime('%Y-%m-%d %H:%M %Z'),result='Starting' if due else 'Missed')
                access.write(access.ROOT/FILE,records_now)
            if due:
                try:
                    row['_claim'] = now
                    row['_batch'] = batch
                    if row.get('event') in ('device+','device-'):
                        row['_matched'] = sorted(k[:8] for k in diff if not selected or k in selected)[:32]
                    submit(row)
                except (PermissionError,ValueError,OSError):
                    with core.controller_config_lock():
                        saved = store()
                        if saved.get(row['id'])==current:
                            current['result']='Skipped · busy or unavailable'
                            saved[row['id']]=current
                            access.write(access.ROOT/FILE,saved)
        self.previous = {k:v for k,v in self.previous.items() if k in live}
        self.unseen = {k:v for k,v in self.unseen.items() if k in live}


def has_enabled_wake_automations():
    """Return True when at least one enabled Wake from Sleep automation exists."""
    return any(
        row.get('enabled') and row.get('kind') == 'profile' and row.get('event') in WAKE_TRIGGERS and row.get('cycle')!='startup'
        for row in store().values()
    )


class WakeWindow:
    """One serialized consumer for cumulative, verified reconnect evidence."""
    def __init__(self):
        self.lock = threading.Lock()
        self.completed = set()
        self.closed = False
        self.revisions = None

    def observe(self, ids, *, final=False, **options):
        with self.lock:
            if self.closed:
                return
            self.closed = final
            if self.revisions is None:
                self.revisions = {r['id']:r['revision'] for r in store().values() if r.get('enabled')}
            dispatch_wake_cycle(ids,revisions=self.revisions,completed=self.completed,final=final,**options)


def dispatch_startup():
    # The physical controller service owns the first user session of each boot.
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    marker = access.ROOT/'startup.json'
    with core.controller_config_lock():
        if access.read(marker,{}).get('boot')==boot:
            return
        access.write(marker,{'boot':boot})
        rules = [r for r in store().values() if r.get('enabled') and r.get('cycle') in ('startup','both')]
        if not rules:
            return
    deadline = time.monotonic()+90
    while time.monotonic()<deadline:
        mode = remote_streaming.session_kind(require_plasma=True)
        if mode in ('wayland','x11') or mode=='game' and wake.steam_game_mode_ready():
            break
        time.sleep(1)
    else:
        return
    # A single positive rule cannot preempt another preparation or absence check.
    only = rules[0] if len(rules)==1 else None
    observed = {}
    failed = False
    end = time.monotonic()+6
    while True:
        rows, errors = wake.device_sources(core.HOME)
        failed |= bool(errors)
        observed.update({k:v['deviceType'] for k,v in rows.items() if v['connected']})
        if only and not only.get('conditions',{}).get('items') and only.get('event') in ('wake','wake-any','wake-selected'):
            matching = {k for k,v in observed.items() if only.get('deviceType','Controller') in ('any',v)}
            if evaluate_wake_trigger(only['event'],matching,only.get('targets',())):
                break
        if time.monotonic()>=end:
            break
        time.sleep(.5)
    dispatch_wake_cycle(set(observed),cycle='startup',device_types=observed,
                        revisions={r['id']:r['revision'] for r in rules},
                        pre_mode='game' if mode=='game' else 'desktop',detection_failed=failed)


def dispatch_wake_cycle(reconnected_ids, *, cycle='wake',revisions=None,device_types=None, pre_mode=None, detection_failed=False, cancel_event=None, completed=None, final=True):
    """Deterministically evaluate and execute matching Wake from Sleep automations once per resume."""
    eligible = []
    waiting = False
    records = store()
    hidden = wake.hidden_references(core.HOME)
    reconnected_ids = set(reconnected_ids)-hidden
    if completed is None:
        completed = set()
    for row in sorted(records.values(), key=lambda r: (r.get('executionDelay', 0), r.get('name', '').casefold(), r.get('id', ''))):
        if not row.get('enabled') or row.get('kind') != 'profile' or row.get('event') not in WAKE_TRIGGERS:
            continue
        if wake.referenced_devices(row) & hidden:
            continue
        if row['id'] in completed or revisions is not None and revisions.get(row['id'])!=row['revision']:
            continue
        if row.get('cycle','wake') not in (cycle,'both'):
            continue
        mode_filter = row.get('modeFilter', 'any')
        if mode_filter != 'any' and not state.evaluate_mode(mode_filter,pre_mode):
            continue
        if not final and (row['event'] not in ('wake','wake-any','wake-selected') or row.get('conditions',{}).get('items')
                          or any(records.get(step['id'],{}).get('conditions',{}).get('items') for step in row['steps'])):
            waiting = True
            continue
        kind = row.get('deviceType', 'Controller')
        matching = {k for k in reconnected_ids if kind in ('any', (device_types or {}).get(k, 'Controller'))}
        if not evaluate_wake_trigger(row['event'], matching, row.get('targets', ()),
                                     detection_failed=detection_failed):
            waiting = True
            continue
        if row.get('targets'):
            matching.intersection_update(row['targets'])
        row['_cycle'] = cycle
        row['_detection_failed'] = detection_failed
        eligible.append(row)
    # Finish preparation rules before any matching session transition.
    batch = {}
    requests = []
    for row in eligible:
        row['_switch'] = False
        try:
            expanded = validate_sequence(row,records)
        except (ValueError,PermissionError,OSError):
            # Each executor records its own failure.
            continue
        if expanded and expanded[-1].get('transition'):
            row['_switch'] = True
            row['_prepare'] = len(expanded)>1
    eligible.sort(key=lambda r:(r['_switch'],not r.get('_prepare',False)))
    started = time.monotonic()
    for row in eligible:
        if not final and waiting and row['_switch']:
            continue
        completed.add(row['id'])
        delay = int(row.get('executionDelay', 0) or 0)
        wait_for = max(0, started + delay - time.monotonic())
        if wait_for > 0:
            if cancel_event is not None:
                if cancel_event.wait(wait_for):
                    break
            else:
                time.sleep(wait_for)
        if cancel_event is not None and cancel_event.is_set():
            break
        now = time.time()
        with core.controller_config_lock():
            records_now = store()
            current = records_now.get(row['id'])
            if not current or not current.get('enabled') or current.get('revision') != row.get('revision'):
                continue
            current.update(lastTrigger=now, last=time.strftime('%Y-%m-%d %H:%M %Z'), result='Starting')
            access.write(access.ROOT/FILE, records_now)
        try:
            row['_claim'] = now
            row['_resume_cancel'] = cancel_event
            row['_batch'] = batch
            if submit(row, wait=True) and '_commit' in row:
                requests.append(row)
        except (PermissionError, ValueError, OSError):
            with core.controller_config_lock():
                saved = store()
                cur = saved.get(row['id'])
                if cur and cur.get('lastTrigger') == now:
                    cur['result'] = 'Skipped · busy or unavailable'
                    cur['history'] = ([dict(at=cur['last'],result=cur['result'])]+cur.get('history',[]))[:20]
                    access.write(access.ROOT/FILE, saved)

    # Only a successfully reached switch participates in conflict resolution.
    batch['conflict'] = len({row['_request'][0] for row in requests})>1
    for row in requests:
        submit(row,wait=True)
