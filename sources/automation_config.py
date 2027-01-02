"""PC-owned records, catalog, bindings, persistence and sequence validation."""
from user_errors import UserError
import base64
import datetime as dt
import json
import os
import re
import time
import uuid
from urllib.parse import urlsplit

import action_retry as retry
import automation_state as state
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
import steam_bridge
import remote_access as access
import remote_integrations
import wake_on_controller as wake

FILE = remote_integrations.AUTOMATIONS
HISTORY_LIMIT = 5
SCOPES = {'control','custom','configuration','automation'}
EVENTS = {**steam_bridge.EVENTS,**state.EVENTS,'desktop':'Desktop Mode entered','game':'Game Mode entered',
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
    steps = data.get('steps')
    if (event in WAKE_TRIGGERS and data.get('modeFilter')=='desktop' and not data.get('elseSteps')
            and isinstance(steps,list) and len(steps)==1 and isinstance(steps[0],dict)
            and steps[0].get('transition')=='game' and isinstance(steps[0].get('id'),str)
            and SWITCHES.get(steps[0]['id'],('',''))[1].endswith(' game')
            and isinstance(data.get('conditions',{}),dict) and not data.get('conditions',{}).get('items')):
        data = dict(data,modeFilter='any',conditions=dict(match='all',items=[dict(kind='desktop')]))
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
        raise UserError('Select a valid device type.')
    fields = dict(deviceType=kind)
    if data.get('legacyAudio') is True and kind == 'Audio Device' and data['event'] not in WAKE_TRIGGERS:
        fields['legacyAudio'] = True
    return fields


def record_run(row, entry):
    row['history'] = [entry, *row.get('history',[])[:HISTORY_LIMIT-1]]


def store():
    path = access.ROOT/FILE
    records = access.read(path,{})
    # Re-read under the writer lock so migration cannot overwrite a concurrent run.
    if any(len(row.get('history',[]))>HISTORY_LIMIT for row in records.values()):
        with core.controller_config_lock():
            records = access.read(path,{})
            changed = False
            for row in records.values():
                if len(row.get('history',[]))>HISTORY_LIMIT:
                    del row['history'][HISTORY_LIMIT:]
                    changed = True
            if changed:
                access.write(path,records)
    return {key: normalized(row) for key, row in records.items()}


def authority(owner):
    if owner:
        scopes = access.devices().get(owner,{}).get('scopes',[])
        if not SCOPES.issubset(scopes) or not manager_components.component_enabled('bcm-remote',{'bcm-remote':access.addon_installed()}):
            raise PermissionError
        return scopes
    return ['control','custom','steam-view','steam-downloads','steam-install']


def signature(row):
    return access.digest(json.dumps([row['id'],row['revision']]))


SELECTORS = {
    manager_catalog.catalog_action_id(component, name, kind): (kind, name, component)
    for kind,name,component in (('audio','Select Audio Output','audio'),
                                ('microphone','Select Microphone','audio'),
                                ('display','Select Desktop Display','displays'),
                                ('gameDisplay','Select Game Mode Display','displays'))
}


# Only reviewed, idempotent writes with a live postcondition are eligible.
CAPABILITIES = {
    'audio': retry.Capability('output',frozenset({'playback'})),
    'microphone': retry.Capability('input',frozenset({'capture'})),
    'display': retry.Capability('display'),
    'gameDisplay': retry.Capability('gameDisplay'),
}


def effects(item):
    if item.get('transition'):
        return {'session'}, {'playback','capture'}
    capability = CAPABILITIES.get(item.get('selector'))
    if capability:
        return {capability.resource}, {'playback'} if capability.resource=='display' else set()
    return set(),set()


def all_steps(row):
    return row.get('steps',[])+row.get('elseSteps',[])


def branches(data,row):
    yield 'steps',data.get('steps')
    if 'elseSteps' in data:
        if row['kind']!='profile' or not row.get('conditions',{}).get('items') or not data['elseSteps']:
            raise UserError('Else requires an automation with conditions and at least one action.')
        yield 'elseSteps',data['elseSteps']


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
    # A saved CEC command or legacy alias ID remains bound to its canonical ID and command.
    # Only the live catalog can authorize actual execution.
    missing = {s['id'] for s in steps if s['id'] not in actions and (s['id'].startswith('displays-') or s['id'].startswith('aliases-'))}
    if missing:
        full = remote_integrations.registry(authority(owner),automation=True,reviewed_cec=True,include_aliases=True)
        for key in missing:
            item = full.get(key)
            if item and not item.get('wrapper') and (item['name'].startswith('HDMI-CEC:') or item.get('alias')):
                if item.get('alias'):
                    canonical = next((cand for cand in actions.values() if item['name'] in cand.get('aliases',())), None)
                    if canonical:
                        item = {**item, 'name': canonical['name'], 'group': canonical['group'], 'canonicalId': canonical['id']}
                actions[key] = item
                if warnings is not None and item['name'].startswith('HDMI-CEC:'):
                    warnings.append(item['name']+' — Currently unavailable')
    return actions


SWITCHES = {manager_catalog.catalog_action_id('sessions',name,command):(name,command)
            for name,command,*_ in manager_catalog.SESSION_SWITCHES}


def execution_choices(row,records,steps,warnings=None):
    """Fixed identifiers do not need app, alias, display or CEC discovery."""
    keys = {step['id'] for step in steps}
    if keys-SELECTORS.keys()-SWITCHES.keys():
        return reviewed_actions(records,row['owner'],row['kind'],steps,warnings)
    authority(row['owner'])
    result = {}
    for key in keys:
        if key in SELECTORS:
            if item:=selector_choice(key):
                result[key] = item
        else:
            installed = {'session':manager_components.has_scripts(core.BIN,'session')}
            if (manager_components.visible_category('session',installed)
                    and manager_components.component_enabled('session',installed)):
                name,command = SWITCHES[key]
                result[key] = dict(id=key,name=name,risk=True,
                                   binding=remote_integrations.action_binding(None,'session',command,'EXECUTE'),
                                   transition='game' if command.endswith(' game') else 'desktop')
    return result


def selector_choice(key,installed=None):
    if key not in SELECTORS:
        return None
    selector,name,component = SELECTORS[key]
    if installed is None:
        installed = {component:manager_components.has_scripts(core.BIN,component)}
    if manager_components.component_enabled(component,installed):
        return dict(id=key,group='Audio' if component=='audio' else 'Display',name=name,selector=selector,
                    retryable=selector in CAPABILITIES,risk=component=='displays',binding=access.digest(key))
    return None


STEAM_PARAMS = {'steamInstall':'install','steamPause':'pause','steamResume':'resume',
                'steamQueue':'queue','steamPrioritize':'move','steamMove':'move'}


def steam_labels(inventory,params):
    result = {}
    for field,items,key in (('id','items','id'),('folder','folders','index')):
        if field in params:
            title = next((r['name'] for r in inventory.get(items,[]) if r[key]==params[field]),None)
            if isinstance(title,str) and title.strip() and title.isprintable():
                result[field] = title[:64]
    return result


def steam_command(operation,values):
    if not isinstance(values,dict) or 'action' in values or operation=='steamPrioritize' and 'index' in values:
        raise UserError('Select a Steam game.')
    cmd = dict(values,action=STEAM_PARAMS[operation])
    if operation=='steamPrioritize':
        cmd['index'] = 0
    return steam_bridge.validate(cmd)


PARAMETERS = {
    core.catalog_action_id('special',name,key):(key,name,component)
    for key,name,component in (
        ('steamInstall','Install Steam Game','steam'),('steamPause','Pause Steam Download','steam'),
        ('steamResume','Resume Steam Download','steam'),('steamQueue','Queue Steam Download','steam'),
        ('steamPrioritize','Prioritize Steam Download','steam'),('steamMove','Move Steam Download','steam'),
        ('volume','Set Audio Volume','audio'),('micVolume','Set Microphone Volume','audio'),
        ('timer','Start Power Timer','power'),('notify','Show Notification',None),
        ('url','Open URL',None),('file','Open File',None),('folder','Open Folder',None))
}
LOCAL_PATHS = {key for key,(operation,_,_) in PARAMETERS.items() if operation in ('file','folder')}


def parameters(operation,values):
    if not isinstance(values,dict):
        raise UserError('Set the action parameters.')
    if operation in STEAM_PARAMS:
        steam_command(operation,values)
    elif operation in ('volume','micVolume'):
        if set(values)!={'percent'} or type(values['percent']) is not int or not 0<=values['percent']<=100:
            raise UserError('Choose a volume from 0 to 100.')
    elif operation=='timer':
        if (set(values)!={'minutes','action'} or values['action'] not in ('suspend','shutdown')
                or type(values['minutes']) is not int or not 1<=values['minutes']<=1440):
            raise UserError('Choose a power action and 1 to 1440 whole minutes.')
    else:
        fields = {'notify':{'title':100,'message':512},'url':{'url':2048}}.get(operation,{'path':2048})
        if set(values)!=set(fields) or any(not isinstance(v,str) or not v.strip() or
                not v.isprintable() or len(v)>fields[k] for k,v in values.items()):
            raise UserError('Check the action text and length.')
        if operation=='url':
            address = values['url']
            try:
                url = urlsplit(address)
                if (url.scheme not in ('https','http') or not url.hostname or url.username is not None
                        or url.port==0 or chr(92) in address or any(c.isspace() for c in address)):
                    raise ValueError
            except ValueError:
                raise UserError('Enter an HTTP or HTTPS URL without credentials.') from None
        elif 'path' in values and not os.path.isabs(values['path']):
            raise UserError('Choose an absolute PC path.')
    return values


def choices(records,owner,kind):
    scopes = authority(owner)
    options = remote_integrations.registry(scopes,automation=True,include_aliases=False)
    installed = manager_components.installed_components()
    for key,(operation,name,component) in PARAMETERS.items():
        if operation in STEAM_PARAMS and (not installed.get('decky') or not
                {'steam-view','steam-install' if operation=='steamInstall' else 'steam-downloads'}.issubset(scopes)):
            continue
        if owner and key in LOCAL_PATHS and 'open-path' not in scopes:
            continue
        if not component or manager_components.component_enabled(component,installed):
            options[key] = dict(id=key,name=name,parameter=operation,group={'steam':'Steam','power':'Power','audio':'Audio'}.get(component,'Desktop'),
                                binding=access.digest(key),risk=operation in ('timer','url','file','folder'),browse=not owner and key in LOCAL_PATHS)
    for key in SELECTORS:
        if item:=selector_choice(key,installed):
            options[key] = item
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
        raise UserError('Choose a valid time.')
    days = data.get('days',[])
    if not isinstance(days,list) or len(days)>7 or any(type(d) is not int or not 0<=d<=6 for d in days) or repeat=='weekly' and not days:
        raise UserError('Select weekdays.')
    try:
        date = dt.date.fromisoformat(data.get('date','')).isoformat() if repeat=='once' else ''
    except (ValueError,TypeError):
        raise UserError('Choose a valid date for a one-time action.') from None
    return dict(repeat=repeat,date=date,days=days,time=clock)


def profile_fields(data, previous=None, *, restoring=False):
    data = normalized(data)
    event = data.get('event')
    if not isinstance(event,str) or event not in EVENTS:
        raise UserError('Select an event.')
    fields = condition(data)
    expected = state.parameters(state.group(event),data) if event in state.EVENTS else {}
    if {'threshold','minutes'}.intersection(data)-expected.keys():
        raise UserError('Unexpected event parameter.')
    if event in state.EVENTS:
        if not restoring and event!=(previous or {}).get('event') and event not in state.catalog()[1]:
            raise UserError('Event unavailable on this PC.')
        fields.update(expected)
    if event in WAKE_TRIGGERS:
        cycle = data.get('cycle','wake')
        if cycle not in ('startup','wake','both'):
            raise UserError('Choose Startup, Wake or both.')
        fields['cycle'] = cycle
    mode, delay = data.get('modeFilter','any'),data.get('executionDelay',0)
    if mode not in WAKE_MODE_FILTERS or type(delay) is not int or delay not in WAKE_EXECUTION_DELAYS:
        raise UserError('Choose a valid session mode and execution delay.')
    raw = data.get('targets',[])
    if not isinstance(raw,list) or len(raw)>32 or any(
            not isinstance(t,str) or not 1<=len(t)<=128 or not t.isprintable() for t in raw):
        raise UserError('Choose valid devices.')
    targets = list(dict.fromkeys(raw))
    source = data.get('target','')
    if not isinstance(source,str) or len(source)>128 or source and not source.isprintable():
        raise UserError('Select a valid event source.')
    if event in SELECTED and not targets:
        raise UserError('Select at least one device.')
    if event in ('device+','device-') and source and not targets:
        targets = [source]
    if targets and event not in (*SELECTED,'device+','device-'):
        raise UserError('Unexpected device filter.')
    if not targets and source:
        if event not in ('input+','output+','app+','app-','layout+','display+','display-') and (
                event not in ('game+','game-') or not re.fullmatch('[0-9]{1,10}',source)):
            raise UserError('Select an available event source.')
    selected = targets or ([source] if source else [])
    names = {}
    if selected:
        previous = data if restoring else previous or {}
        saved = previous.get('targetNames',{}) if previous.get('event')==event and condition(previous)==condition(data) else {}
        if not isinstance(saved,dict):
            raise UserError('Invalid source names.')
        try:
            known = {} if restoring else event_targets(event, **condition(data))
        except state.ERRORS:
            known = {}
        for key in selected:
            label = known.get(key) or saved.get(key)
            if not label and key==previous.get('target') and previous.get('event')==event:
                label = previous.get('targetName')
            if not isinstance(label,str) or not 1<=len(label)<=256 or not label.isprintable():
                raise UserError('Select an available device or game.')
            names[key] = label
    return dict(fields,event=event,modeFilter=mode,executionDelay=delay,targets=targets,
                target=selected[0] if len(selected)==1 else '',targetNames=names,targetName=', '.join(names.values()))


def steam_permissions(row, records, scopes, seen=None):
    # The caller and the saved principal must each hold their own grants.
    seen = set() if seen is None else seen
    if row['id'] in seen:
        return
    seen.add(row['id'])
    if row.get('event') in steam_bridge.EVENTS or any(
            c['kind'] in ('downloadsActive','downloadsInactive') for c in state.leaves(row.get('conditions',{}))):
        if 'steam-view' not in scopes:
            raise PermissionError
    for step in all_steps(row):
        key = step['id']
        if key in records:
            steam_permissions(records[key],records,scopes,seen)
        elif key in PARAMETERS and PARAMETERS[key][0] in STEAM_PARAMS:
            steam_bridge.validate(steam_command(PARAMETERS[key][0],step.get('params')),scopes)
        elif key.startswith(('steam-','aliases-')) and not {'steam-view','steam-downloads'}.issubset(scopes):
            if any(item.get('steamCommand') and item['id']==key
                   for group in manager_catalog.ssh_command_catalog()['groups'] for item in group['entries']):
                raise PermissionError


def check_filters(row):
    tree = row.get('conditions',{})
    if tree.get('match')=='all':
        kinds = {v.get('kind') for v in tree['items']}
        if (row.get('modeFilter')=='game' and 'desktop' in kinds or
                row.get('modeFilter')=='desktop' and 'game' in kinds):
            raise UserError('Incompatible session conditions.')


def checked(data,records,owner,key):
    steam_inventory = None
    kind,name = data.get('kind'),data.get('name')
    if kind not in KINDS or not isinstance(name,str) or not name.strip() or len(name)>64 or not name.isprintable():
        raise UserError('Enter a name of up to 64 characters.')
    if 'enabled' in data:
        enabled = data.get('enabled')
        if type(enabled) is not bool:
            raise UserError('Choose an activation state.')
    elif key in records:
        enabled = records[key]['enabled']
    else:
        enabled = True
    # Keep execution authority independent of the last editor.
    row = dict(id=key,owner=owner,kind=kind,name=name.strip(),revision=uuid.uuid4().hex,
               enabled=enabled,risk=False,steps=[])
    if kind=='launch':
        if 'elseSteps' in data:
            raise UserError('Apps cannot contain branches.')
        match = next((a for a,_ in pc_status.applications() if data.get('app')==a['id'] or data.get('app') in a.get('legacyIds',[])),None)
        if not match:
            raise UserError('Select an installed app.')
        row.update(app=match['id'],appKind=match.get('kind') or manager_actions.saved_app_kind({'app':match['id']}),name=match['name'][:64])
        legacy = set(match.get('legacyIds',[])) | {match['id']}
        duplicate = next((r for r in records.values()
                          if r.get('app') in legacy and r['id']!=key),None)
        if duplicate:
            if key in records or duplicate['owner']!=owner or data.get('register') is not True:
                raise UserError('This app is already saved.')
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
            raise UserError('Choose a future time on the PC.')
    if 'conditions' in data:
        row['conditions'] = state.checked(data['conditions'],DEVICE_TYPES,supported=state.catalog()[0],
                                          previous=records.get(key,{}).get('conditions'))
        check_filters(row)
    available = reviewed_actions(records,owner,kind,all_steps(records.get(key,{})))
    for field,steps in branches(data,row):
        row[field] = []
        if not isinstance(steps,list) or not 1<=len(steps)<=16:
            raise UserError('Select an action. A sequence supports up to 16 steps.')
        for i,step in enumerate(steps):
            if not isinstance(step,dict) or set(step)-{'id','delay','params','onFailure','retry'}:
                raise UserError('Invalid step.')
            delay = step.get('delay',0)
            if type(delay) is not int or not 0<=delay<=60:
                raise UserError('Delay must be 0–60 seconds.')
            item = available.get(step.get('id'))
            if not item or item['id']==key or item.get('wrapper') or not item.get('automatable',True):
                raise UserError('Choose an available action.')
            if row.get('event')=='stream+' and not item.get('safeAudio'):
                raise UserError('Stream start only supports built-in audio actions.')
            if item['risk'] and item['id'] not in records and not (item.get('selector') or item.get('parameter') or item.get('transition') or item.get('profileApply')) and i<len(steps)-1:
                raise UserError('Place a disruptive or custom action last.')
            row['risk'] |= item['risk']
            saved = dict(id=item['id'],binding=item['binding'],delay=delay,name=item['name'])
            save_policy(step,saved)
            if item.get('transition'):
                saved['transition'] = item['transition']
            if item.get('selector'):
                params = step.get('params')
                selector_params(item['selector'],params)
                previous = next((s for entry in records.values() for s in all_steps(entry)
                                 if s['id']==item['id'] and s.get('params')==params),None)
                try:
                    selected = manager_displays.resolve_selection(item['selector'],params,require_available=False)
                except manager_displays.AmbiguousSelection:
                    raise
                except state.ERRORS:
                    if not previous:
                        raise UserError('Choose a known device. The selection is unavailable.') from None
                    saved.update(params=params,labels=previous.get('labels',{}))
                else:
                    saved['labels'] = {field:r['label'][:256] for field,r in selected.items()}
                    saved['params'] = {field:r['id'] for field,r in selected.items()} or params
            elif item.get('parameter'):
                saved['params'] = parameters(item['parameter'],step.get('params'))
                if item['parameter'] in STEAM_PARAMS:
                    if steam_inventory is None:
                        try:
                            steam_inventory = steam_bridge.request(full=True)
                        except UserError:
                            steam_inventory = {}
                    saved['labels'] = steam_labels(steam_inventory,saved['params'])
            elif 'params' in step:
                raise UserError('This action takes no device selection.')
            row[field].append(saved)
        if sum(s['delay'] for s in row[field])>120:
            raise UserError('Total delay cannot exceed two minutes.')
    if row['risk'] and data.get('confirm') is not True:
        raise UserError('Confirm the disruptive action.')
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
    result = {k:v for k,v in row.items() if k not in ('owner','steps','elseSteps','revision','lastTrigger','registration')}
    for field in ('steps','elseSteps'):
        if field in row:
            result[field] = [{k:v for k,v in step.items() if k not in ('binding','transition')} for step in row[field]]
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


def selector_params(kind,params):
    if kind=='audio' and (not isinstance(params,dict) or set(params)!={'output'}):
        raise UserError('Choose an audio output.')
    return manager_displays.selection_params(kind,params)


def save_policy(step, saved):
    if 'retry' in step:
        if SELECTORS.get(saved['id'],(None,))[0] not in CAPABILITIES:
            raise UserError('Auto Retry is unavailable for this action.')
        settings = retry.policy(step['retry'])
        if settings['mode']!='automatic':
            saved['retry'] = settings
    policy = step.get('onFailure','required')
    if policy not in ('required','continue'):
        raise UserError('Invalid action failure policy.')
    if policy=='continue':
        saved['onFailure'] = policy


def imported(entries):
    if not isinstance(entries,list) or len(entries)>80:
        raise UserError('Invalid automation list.')
    result = {}
    def label(value):
        if not isinstance(value,str) or not value.strip() or len(value)>256 or not value.isprintable():
            raise UserError('Invalid automation label.')
        return value
    def reference(value,pattern):
        if not isinstance(value,str) or not re.fullmatch(pattern,value):
            raise UserError('Invalid automation reference.')
        return value
    for data in entries:
        if not isinstance(data,dict) or data.get('kind') not in KINDS:
            raise UserError('Invalid automation type.')
        key = reference(data.get('id'),'[a-f0-9]{32}')
        if key in result:
            raise UserError('Duplicate automation.')
        data = normalized(data)
        kind = data['kind']
        row = dict(id=key,kind=kind,name=label(data.get('name'))[:64],owner=None,
                   revision=uuid.uuid4().hex,enabled=data.get('enabled',False),steps=[],risk=data.get('risk',True))
        if type(row['enabled']) is not bool or type(row['risk']) is not bool:
            raise UserError('Invalid activation state.')
        if 'delegation' in data:
            digest = reference(data['delegation'],'[a-f0-9]{64}')
            row['owner'] = next((key for key in access.devices() if access.digest(key)==digest), 'missing-'+digest)
        tokens = data.get('registration',[])
        if not isinstance(tokens,list) or len(tokens)>80:
            raise UserError('Invalid registration.')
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
        for field,steps in branches(data,row):
            row[field] = []
            if not isinstance(steps,list) or len(steps)>16 or (kind=='launch')!= (len(steps)==0):
                raise UserError('Invalid automation steps.')
            for step in steps:
                if not isinstance(step,dict) or type(step.get('delay')) is not int or not 0<=step['delay']<=60:
                    raise UserError('Invalid automation delay.')
                action = reference(step.get('id'),'[a-f0-9]{32}|[a-z]+-[a-f0-9]{12}')
                saved = dict(id=action,name=label(step.get('name')),delay=step['delay'],binding=reference(step.get('binding',''),r'[a-zA-Z0-9_-]{0,128}'))
                save_policy(step,saved)
                if step.get('transition') in ('desktop','game'):
                    saved['transition'] = step['transition']
                if action in PARAMETERS:
                    saved['params'] = parameters(PARAMETERS[action][0],step.get('params'))
                    if PARAMETERS[action][0] in STEAM_PARAMS and isinstance(step.get('labels'),dict):
                        saved['labels'] = {field:label(step['labels'][field]) for field in ('id','folder')
                                           if field in saved['params'] and field in step['labels']}
                if action in SELECTORS:
                    saved['params'] = selector_params(SELECTORS[action][0], step.get('params'))
                    if 'labels' in step:
                        saved['labels'] = {key:label(step['labels'][key]) for key in saved['params'] if key in step['labels']}
                row[field].append(saved)
            if sum(s['delay'] for s in row[field])>120:
                raise UserError('Total delay cannot exceed two minutes.')
        result[key] = row
    revisions = {d['id']:d.get('revision') for d in entries}
    for row in result.values():
        for step in all_steps(row):
            nested = result.get(step['id'])
            if nested and step['binding']==signature(dict(nested,revision=revisions[nested['id']])):
                step['binding'] = signature(nested)
            if nested and not (nested['kind']=='launch' or nested['kind']=='routine' and row['kind'] in ('profile','schedule')):
                raise UserError('Invalid nested automation.')
    return result


def registrations(key,actions=None):
    actions = manager_actions.load_custom_actions() if actions is None else actions
    return {name:args[1] for name,entry in actions['actions'].items()
            for filename,args in [manager_actions.custom_action_entry(entry)]
            if filename=='bcm-automation.py' and len(args)==2 and args[0]==key and re.fullmatch('[a-f0-9]{64}',args[1])}


def register(row,records):
    """Reuse the original executable references and authorize this reviewed revision."""
    if not (bcm_paths.data_dir()/'backend/automation.py').is_file():
        raise UserError('Update the installed backend first.')
    originals = snapshot_files([manager_actions.custom_actions_path(),access.ROOT/FILE])
    wrapper = core.CUSTOM_BIN/'bcm-automation.py'
    existed = wrapper.exists()
    tokens = registrations(row['id'])
    try:
        if tokens:
            if not existed:
                if core.CUSTOM_BIN.is_symlink() or wrapper.is_symlink():
                    raise UserError('Unsafe automation script path.')
                core.CUSTOM_BIN.mkdir(mode=0o700,parents=True,exist_ok=True)
                with os.fdopen(os.open(wrapper,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o700),'wb') as out:
                    out.write(WRAPPER)
            path = manager_actions.valid_custom_script(wrapper.name)
            if path.stat().st_size!=len(WRAPPER) or path.read_bytes()!=WRAPPER:
                raise UserError('The installed automation script has changed.')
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
                             and any(step['id'] in dependent for step in all_steps(entry))}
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


def check_visibility(row):
    if wake.referenced_devices(row) & wake.hidden_references(core.HOME):
        raise UserError('A referenced device is hidden. Show it or edit this entry.')


def verify(row):
    check_visibility(row)
    if row.get('_resume_cancel') is not None and row['_resume_cancel'].is_set():
        raise UserError('Resume cycle ended.')
    authority(row['owner'])
    latest = store().get(row['id'])
    claimed = latest and row.get('_claim') and latest.get('lastTrigger')==row['_claim'] and row.get('repeat')=='once'
    if not latest or latest.get('owner')!=row.get('owner') or not (latest['enabled'] or claimed) or latest['revision']!=row['revision']:
        raise UserError('Entry changed or disabled.')


def download_timer(row):
    steps = row.get('steps',[])
    return (row.get('event')=='allFinished+' and len(steps)==1 and not row.get('elseSteps')
            and PARAMETERS.get(steps[0]['id'],(None,))[0]=='timer')


def validate_sequence(row, records, ancestors=(), *, warnings=None):
    check_visibility(row)
    if row.get('owner'):
        steam_permissions(row,records,authority(row['owner']))
    if row['id'] in ancestors:
        raise UserError('Circular automation dependency.')
    actions = execution_choices(row,records,all_steps(row),warnings) if row['steps'] else {}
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
    combined = []
    for field,steps in branches(row,row):
        expanded = []
        for index,step in enumerate(steps,1):
            item = actions.get(step['id'])
            if not item or not item.get('automatable',True) or item['binding']!=step['binding'] or (item['risk'] and not row['risk']):
                raise UserError('Missing or changed action. Review the sequence.')
            if item.get('parameter'):
                parameters(item['parameter'],step.get('params'))
            if 'retry' in step:
                if item.get('selector') not in CAPABILITIES:
                    raise UserError('Auto Retry is unavailable for this action.')
                retry.policy(step['retry'])
            if item.get('selector'):
                selector_params(item['selector'],step.get('params'))
                if warnings is not None:
                    try:
                        manager_displays.resolve_selection(item['selector'],step['params'])
                    except manager_displays.AmbiguousSelection:
                        raise
                    except state.ERRORS:
                        warnings.append(('Else · ' if field=='elseSteps' else '')+device_step(index,step)+' — Currently unavailable')
            child = records.get(step['id'])
            if child:
                authority(child['owner'])
            if child and child['kind']=='routine':
                expanded.extend(validate_sequence(child,records,(*ancestors,row['id']),warnings=warnings))
            else:
                expanded.append(item)
        steam_rule = row.get('event') in steam_bridge.EVENTS or any(
            c['kind'] in ('downloadsActive','downloadsInactive') for c in state.leaves(row.get('conditions',{})))
        if steam_rule and not download_timer(row) and any(
                item.get('parameter')=='timer' or item.get('power') or item.get('risk') or item.get('group') in ('Power','Power actions')
                or item.get('id','').startswith('power-') for item in expanded):
            raise UserError('Power and disruptive actions are unavailable for Steam download events.')
        for item in expanded[:-1]:
            if item.get('transition'):
                raise UserError('Place the session switch last.')
            if item['risk'] and not (item.get('selector') or item.get('parameter') or item.get('profileApply')):
                raise UserError('Place a disruptive or custom action last.')
        combined.extend(expanded)
    return combined


def device_step(index,step):
    label = next(iter(step.get('labels',{}).values()),'')
    return f"Step {index} · {label if label and not label.isdecimal() else step['name']}"
