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

import bcm_log
import bcm_paths
from config_transaction import refresh_changed_controller_readers, rollback_files, snapshot_files
import manager_actions
import manager_catalog
import manager_components
import manager_controllers
import manager_core as core
import manager_keyboard
import pc_status
import remote_access as access
import remote_integrations
import remote_layout
import remote_streaming

FILE = remote_integrations.AUTOMATIONS
SCOPES = {'control','custom','configuration','automation'}
EVENTS = {'desktop':'Desktop Mode entered','game':'Game Mode entered',
          'audio+':'Audio device connected','audio-':'Audio device disconnected',
          'controller+':'Controller connected','controller-':'Controller disconnected',
          'stream+':'Remote Streaming started','stream-':'Remote Streaming ended',
          'game+':'Steam game started','game-':'Steam game closed',
          'wake':'Every wake',
          'wake-any':'Any controller reconnects',
          'wake-selected':'Selected controller reconnects',
          'wake-none':'No controller reconnects',
          'wake-none-selected':'No selected controller reconnects'}
WAKE_TRIGGERS = ('wake', 'wake-any', 'wake-selected', 'wake-none', 'wake-none-selected')
WAKE_EXECUTION_DELAYS = (0, 2, 5, 10, 30)
WAKE_MODE_FILTERS = ('any', 'desktop', 'game')


def evaluate_wake_trigger(trigger, reconnected_ids, selected_ids=(), *, detection_failed=False):
    """Evaluate a Wake from Sleep trigger deterministically for one resume cycle.

    Positive triggers use OR semantics across selected controllers. Negative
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


def store():
    return access.read(access.ROOT/FILE,{})


def authority(owner):
    if owner:
        scopes = access.devices().get(owner,{}).get('scopes',[])
        if not SCOPES.issubset(scopes) or not manager_components.component_enabled('bcm-remote',{'bcm-remote':access.addon_installed()}):
            raise PermissionError
        return scopes
    return ['control','custom']


def signature(row):
    return access.digest(json.dumps([row['id'],row['revision']]))


def choices(records,owner,kind):
    options = remote_integrations.registry(authority(owner),automation=True)
    for key,row in records.items():
        if ((row['kind']=='routine' and kind in ('schedule','profile') or row['kind']=='launch')
                and row.get('owner')==owner and row['enabled']):
            options[key] = dict(id=key,group='Routines' if row['kind']=='routine' else 'Apps',
                                name=row['name'],risk=row['risk'],binding=signature(row))
    return {key:item for key,item in options.items() if not item.get('wrapper')}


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
    if repeat not in ('daily','weekly','once') or not isinstance(clock,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',clock):
        raise ValueError('Choose a valid time.')
    days = data.get('days',[])
    if not isinstance(days,list) or len(days)>7 or any(type(d) is not int or not 0<=d<=6 for d in days) or repeat=='weekly' and not days:
        raise ValueError('Select weekdays.')
    date = dt.date.fromisoformat(data['date']).isoformat() if repeat=='once' else ''
    return dict(repeat=repeat,date=date,days=days,time=clock)


def checked(data,records,owner,key):
    kind,name = data.get('kind'),data.get('name')
    if kind not in KINDS or not isinstance(name,str) or not name.strip() or len(name)>64 or not name.isprintable():
        raise ValueError('Enter a name of up to 64 characters.')
    enabled = data.get('enabled',True)
    if type(enabled) is not bool:
        raise ValueError('Choose an activation state.')
    # Shared wake profiles retain the saving device's delegation.
    row = dict(id=key,owner=owner,kind=kind,name=name.strip(),revision=uuid.uuid4().hex,
               enabled=enabled,risk=False,steps=[])
    if kind=='launch':
        match = next((a for a,_ in pc_status.applications() if data.get('app')==a['id'] or data.get('app') in a.get('legacyIds',[])),None)
        if not match:
            raise ValueError('Select an installed app.')
        row.update(app=match['id'],name=match['name'][:64])
        legacy = set(match.get('legacyIds',[])) | {match['id']}
        duplicate = next((r for r in records.values()
                          if r.get('app') in legacy and r['owner']==owner and r['id']!=key),None)
        if duplicate:
            if key in records or data.get('register') is not True:
                raise ValueError('This app is already saved.')
            row['id'] = duplicate['id']
        return row
    if kind=='profile':
        event = data.get('event')
        if event not in EVENTS:
            raise ValueError('Select an event.')
        previous = records.get(key,{})
        if event in WAKE_TRIGGERS:
            mode_filter = data.get('modeFilter', 'any')
            if mode_filter not in WAKE_MODE_FILTERS:
                raise ValueError('Choose a valid session mode filter.')
            exec_delay = data.get('executionDelay', 0)
            if type(exec_delay) is not int or exec_delay not in WAKE_EXECUTION_DELAYS:
                raise ValueError('Choose a valid execution delay (0, 2, 5, 10, or 30 seconds).')
            raw_targets = data.get('targets', [])
            if not isinstance(raw_targets, list) or len(raw_targets) > 32 or any(not isinstance(t, str) or not t for t in raw_targets):
                raise ValueError('Choose valid controllers for this wake automation.')
            selected_targets = list(dict.fromkeys(raw_targets))
            known_targets = event_targets(event) if event in ('wake-selected', 'wake-none-selected') else {}
            prev_names = previous.get('targetNames') if isinstance(previous.get('targetNames'), dict) else {}
            if event in ('wake-selected', 'wake-none-selected'):
                if not selected_targets:
                    raise ValueError('Select at least one controller for this trigger.')
                for tid in selected_targets:
                    if tid not in known_targets and tid not in prev_names:
                        raise ValueError('Select an available controller.')
                target_names = {tid: known_targets.get(tid) or prev_names.get(tid, tid) for tid in selected_targets}
            else:
                selected_targets = []
                target_names = {}
            summary_label = ', '.join(target_names.values())
            row.update(event=event, target=selected_targets[0] if len(selected_targets)==1 else '',
                       targetName=summary_label, targets=selected_targets, targetNames=target_names,
                       modeFilter=mode_filter, executionDelay=exec_delay)
        else:
            target = data.get('target','')
            targets = event_targets(event) if target else {}
            if target and previous.get('event')==event and previous.get('target')==target:
                targets.setdefault(target,previous['targetName'])
            if target and target not in targets:
                raise ValueError('Select an available event source.')
            row.update(event=event,target=target,targetName=targets.get(target,''))
    if kind=='schedule':
        row.update(schedule_fields(data))
        row['next'] = next_time(row,time.time())
        if enabled and not row['next']:
            raise ValueError('Choose a future time on the PC.')
    available = choices(records,owner,kind)
    steps = data.get('steps')
    if not isinstance(steps,list) or not 1<=len(steps)<=(16 if kind=='routine' else 1):
        raise ValueError('Select an action. A routine supports up to 16 steps.')
    for i,step in enumerate(steps):
        if not isinstance(step,dict) or set(step)-{'id','delay'}:
            raise ValueError('Invalid step.')
        delay = step.get('delay',0)
        if type(delay) is not int or not 0<=delay<=60:
            raise ValueError('Delay must be 0–60 seconds.')
        item = available.get(step.get('id'))
        if not item or item['id']==key or item.get('wrapper'):
            raise ValueError('Choose an available action.')
        if row.get('event')=='stream+' and not item.get('safeAudio'):
            raise ValueError('Stream start only supports built-in audio actions.')
        if item['risk'] and i<len(steps)-1:
            raise ValueError('Place a disruptive or custom action last.')
        row['risk'] |= item['risk']
        row['steps'].append(dict(id=item['id'],binding=item['binding'],delay=delay,name=item['name']))
    if sum(s['delay'] for s in row['steps'])>120:
        raise ValueError('Total delay cannot exceed two minutes.')
    if row['risk'] and data.get('confirm') is not True:
        raise ValueError('Confirm the disruptive action.')
    return row


def event_targets(event):
    if event.startswith('audio'):
        # Card presence is independent of the selected output and volume.
        cards = core.DISPLAY_AUDIO._pactl_json(['list','cards'])
        result = {}
        for card in cards:
            name = card.get('name','')
            props = card.get('properties') or {}
            if name.startswith(('bluez_card.','alsa_card.usb-')):
                result[access.digest(ascii(name))] = str(props.get('device.description') or 'Audio device')[:100]
        return result
    if event.startswith('controller'):
        import wake_on_controller
        known,_ = wake_on_controller.controller_sources(core.HOME)
        return {access.digest(ascii(key)):name for key,name in known.items()}
    if event in ('wake-selected', 'wake-none-selected'):
        import wake_on_controller
        known, _ = wake_on_controller.controller_sources(core.HOME)
        return dict(known)
    if event in ('game+','game-'):
        return {key:name for key,name,_ in pc_status.games()}
    return {}


def public(row):
    result = {k:v for k,v in row.items() if k not in ('owner','steps','revision','lastTrigger','registration')}
    result['steps'] = [{k:v for k,v in step.items() if k!='binding'} for step in row['steps']]
    if row.get('next'):
        result['nextText'] = time.strftime('%a %d %b %Y · %H:%M %Z',time.localtime(row['next']))
    return result


def portable():
    # Keep logical references. Never migrate the authorizing device or execution state.
    return [{k:v for k,v in public(row).items() if k in
             ('id','name','kind','steps','repeat','date','days','time','event','target','targetName',
              'targets','targetNames','modeFilter','executionDelay','app')}
            for row in store().values()]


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
                   revision=uuid.uuid4().hex,enabled=False,steps=[],risk=True)
        if kind=='schedule':
            row.update(schedule_fields(data))
        elif kind=='profile':
            if data.get('event') not in EVENTS:
                raise ValueError('Invalid automation event.')
            if data['event'] in WAKE_TRIGGERS:
                mode_filter = data.get('modeFilter', 'any')
                if mode_filter not in WAKE_MODE_FILTERS:
                    raise ValueError('Invalid wake mode filter.')
                exec_delay = data.get('executionDelay', 0)
                if type(exec_delay) is not int or exec_delay not in WAKE_EXECUTION_DELAYS:
                    raise ValueError('Invalid wake execution delay.')
                raw_targets = data.get('targets', [])
                if not isinstance(raw_targets, list) or len(raw_targets) > 32 or any(not isinstance(t, str) or len(t) > 128 for t in raw_targets):
                    raise ValueError('Invalid wake targets.')
                raw_names = data.get('targetNames', {})
                if not isinstance(raw_names, dict):
                    raw_names = {}
                target_names = {t: label(raw_names.get(t, t)) for t in raw_targets}
                row.update(event=data['event'], target=raw_targets[0] if len(raw_targets)==1 else '',
                           targetName=', '.join(target_names.values()), targets=list(raw_targets),
                           targetNames=target_names, modeFilter=mode_filter, executionDelay=exec_delay)
            else:
                target = reference(data.get('target',''),r'(?:[0-9a-f]{64}|[0-9]{1,10})?')
                row.update(event=data['event'],target=target,targetName=label(data.get('targetName')) if target else '')
        elif kind=='launch':
            row.update(app=reference(data.get('app'),'app-[a-f0-9]{24}|steam-[0-9]{1,20}'))
        steps = data.get('steps')
        if not isinstance(steps,list) or len(steps)>16 or (kind=='launch')!= (len(steps)==0):
            raise ValueError('Invalid automation steps.')
        for step in steps:
            if not isinstance(step,dict) or type(step.get('delay')) is not int or not 0<=step['delay']<=60:
                raise ValueError('Invalid automation delay.')
            action = reference(step.get('id'),'[a-f0-9]{32}|[a-z]+-[a-f0-9]{12}')
            row['steps'].append(dict(id=action,name=label(step.get('name')),delay=step['delay'],binding=''))
        result[key] = row
    for row in result.values():
        for step in row['steps']:
            nested = result.get(step['id'])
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


def remove(row,records):
    """Remove generated actions and direct assignments, pausing dependent sequences."""
    import shlex
    actions = manager_actions.load_custom_actions()
    generated = registrations(row['id'],actions)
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
    dependent = {row['id'],*action_ids}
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
            del records[row['id']]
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


def manage(data,owner=None):
    authority(owner)
    op = data.get('op','list')
    if op=='apps':
        return {'apps':sorted((a for a,_ in pc_status.applications()),key=lambda a:a['name'].casefold())[:1200]}
    if op=='targets' and data.get('event') in EVENTS:
        return {'targets':event_targets(data['event'])}
    if op=='launch':
        if remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists():
            raise ValueError('Streaming recovery pending.')
        if not pc_status.launch(data.get('app')):
            raise ValueError('The desktop could not open this app.')
        return {'message':'Launch requested.'}
    with core.controller_config_lock():
        records = store()
        key = data.get('id')
        current = records.get(key)
        is_shared_wake = bool(current and current.get('kind') == 'profile' and current.get('event') in WAKE_TRIGGERS)
        if key is not None and (not current or (owner and current['owner'] != owner and not is_shared_wake)):
            raise PermissionError
        if op=='save':
            if current and (current['kind']!=data['kind'] or (current['owner']!=owner and not is_shared_wake)):
                raise PermissionError
            key = key or uuid.uuid4().hex
            row = checked(data,records,owner,key)
            key = row['id']
            current = records.get(key)
            if not current and len(records)>=80:
                raise ValueError('Remove an unused entry first.')
            if row['enabled'] and row['kind'] in ('launch','routine') and data.get('register') is True:
                if current and all(current.get(field)==value for field,value in row.items() if field!='revision'):
                    row = current
                return register(row,records)
            records[key] = row
        elif op=='list':
            options = choices(records,owner,'schedule')
            actions = manager_actions.load_custom_actions()
            items = []
            for entry in records.values():
                entry_shared_wake = entry.get('kind') == 'profile' and entry.get('event') in WAKE_TRIGGERS
                if owner and entry['owner'] != owner and not entry_shared_wake:
                    continue
                tokens = registrations(entry['id'],actions).values()
                reviewed = set(entry.get('registration',[])) | {signature(entry)}
                item = public(entry)
                for step in item['steps']:
                    choice = options.get(step['id'])
                    if choice:
                        step['name'] = choice['name']
                    elif step['name'].startswith('user-bcm-'):
                        step['name'] = 'Unavailable automation'
                items.append(item | {'local':entry['owner']==owner or entry_shared_wake,
                                     'registered':bool(reviewed.intersection(tokens))})
            return dict(items=items,
                        actions=[{k:v for k,v in a.items() if k not in ('binding','alias')} for a in options.values() if not a.get('alias')],
                        events=EVENTS,wakeTriggers=list(WAKE_TRIGGERS),
                        wakeDelays=list(WAKE_EXECUTION_DELAYS),
                        zone=time.strftime('%Z · UTC%z'))
        elif not current:
            raise ValueError('Select an existing entry.')
        elif op=='remove':
            return remove(current,records)
        elif op=='disable':
            current['enabled'] = False
        elif op=='cancel':
            (bcm_paths.runtime_dir()/('bcm-stop-'+key)).touch(mode=0o600)
            return {'message':'Stop requested before the next step.'}
        elif op=='run' and current['kind'] in ('routine','launch'):
            if current['risk'] and data.get('confirm') is not True:
                raise ValueError('Confirm the disruptive action.')
            submit(current)
            return {'message':'Started. Refresh to see the result.'}
        elif op=='register' and (not owner or current['owner']==owner) and current['enabled'] and current['kind'] in ('routine','launch'):
            authority(current['owner'])
            return register(current,records)
        else:
            raise ValueError('Unknown automation request.')
        access.write(access.ROOT/FILE,records)
    return {'message':'Saved.'}


def verify(row):
    if row.get('_resume_cancel') is not None and row['_resume_cancel'].is_set():
        raise ValueError('Resume cycle ended.')
    authority(row['owner'])
    latest = store().get(row['id'])
    claimed = latest and row.get('_claim') and latest.get('lastTrigger')==row['_claim'] and row.get('repeat')=='once'
    if not latest or not (latest['enabled'] or claimed) or latest['revision']!=row['revision']:
        raise ValueError('Entry changed or disabled.')


def perform(row,started,cancel,parent=None):
    verify(row)
    if row['kind']=='launch':
        if remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists():
            raise ValueError('Streaming recovery pending.')
        if not pc_status.launch(row['app']):
            raise ValueError('Launch failed.')
        return
    for i,step in enumerate(row['steps']):
        deadline = time.monotonic()+step['delay']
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
        records = store()
        item = choices(records,row['owner'],row['kind']).get(step['id'])
        if not item or item['binding']!=step['binding']:
            raise ValueError('Action changed. Review the steps.')
        if item['id'] in records:
            child = records[item['id']]
            child['_start'] = row['_start']
            perform(child,started,cancel,row)
        else:
            if item.get('safeAudio'):
                manager_catalog.run_test_action(item['id'],'',True,'',registered=start_registered)
                continue
            if remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists():
                raise ValueError('Streaming recovery pending.')
            remote_streaming.require_capture_idle()
            manager_catalog.run_test_action(item['id'],'',True,'EXECUTE' if item['risk'] else '',registered=start_registered)


def execute(row,lock):
    result = 'Completed'
    try:
        row['_start'] = time.time()
        perform(row,time.monotonic(),bcm_paths.runtime_dir()/('bcm-stop-'+row['id']))
    except Exception as error:
        bcm_log.record('automation','run-failed',error)
        result = 'Stopped or failed. Check permissions, actions and streaming.'
    finally:
        lock.close()
        with core.controller_config_lock():
            records = store()
            saved = records.get(row['id'])
            if saved and saved['revision']==row['revision']:
                saved.update(last=time.strftime('%Y-%m-%d %H:%M %Z'),result=result)
                access.write(access.ROOT/FILE,records)
    return result=='Completed'


def submit(row,wait=False):
    verify(row)
    lock = (bcm_paths.runtime_dir()/'bcm-automation.lock').open('a')
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise ValueError('Another automation is running.') from None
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
        self.last = 0
        self.started = time.time()
        self.suspended = time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic()

    def tick(self,app):
        if self.worker and self.worker.is_alive():
            return
        try:
            stamp = (access.ROOT/FILE).stat().st_mtime_ns
        except FileNotFoundError:
            self.previous.clear()
            return
        now = time.time()
        suspended = time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic()
        if suspended-self.suspended>0.5:
            # Drop deadlines crossed in suspend, even during the dispatch grace period.
            self.started = now
            self.due = now
        self.suspended = suspended
        cursor = app.changes.cursor if app.changes else None
        if stamp==self.stamp and now<self.due and (not self.previous or cursor==self.cursor or now-self.last<4):
            return
        self.stamp,self.cursor,self.last = stamp,cursor,now
        records = [r for r in store().values() if r['enabled'] and r['kind'] in ('profile','schedule')]
        if not records:
            self.previous.clear()
            self.due = float('inf')
            return
        self.due = now+(3 if any(r.get('event','').startswith('controller') for r in records)
                        else 10 if any(r['kind']=='profile' for r in records) else 60)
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
        for record in records:
            try:
                authority(record['owner'])
            except PermissionError:
                continue
            active.append(record)
        records = active
        events = {r['event'] for r in records if r['kind']=='profile'}
        samples = {}
        if events.intersection(('desktop','game')):
            mode = remote_streaming.session_kind()
            if mode in ('game','wayland','x11'):
                samples['mode'] = {'game' if mode=='game' else 'desktop'}
        if events.intersection(('audio+','audio-')):
            try:
                samples['audio'] = set(event_targets('audio+'))
            except (OSError,ValueError,RuntimeError):
                pass
        if events.intersection(('controller+','controller-')):
            import wake_on_controller
            try:
                _,connected = wake_on_controller.controller_sources(core.HOME)
                samples['controller'] = {access.digest(ascii(key)) for key in connected}
            except (OSError,ValueError,RuntimeError):
                pass
        if events.intersection(('game+','game-')):
            game = pc_status.sample(False,True)['game']
            if not game or 'id' in game:
                samples['game'] = {game['id']} if game else set()
        if events.intersection(('stream+','stream-')):
            with app.streaming.lock:
                lease = app.streaming.current
                if lease and lease.get('resource'):
                    samples['stream'] = {'active'}
                elif not lease and not remote_layout.journal_path().exists() and not remote_streaming.audio_recovery_path().exists():
                    samples['stream'] = set()
        live = set()
        for row in records:
            due = False
            if row['kind']=='profile':
                key = row['revision']
                event = row['event']
                if event in WAKE_TRIGGERS:
                    continue
                live.add(key)
                group = 'mode' if event in ('desktop','game') else event[:-1]
                if group not in samples:
                    continue
                new = samples[group]
                old = self.previous.get(key,new)
                self.previous[key] = new
                diff = old-new if event.endswith('-') else new-old
                target = event if group=='mode' else row['target']
                due = bool(diff) and (not target or target in diff) and now-row.get('lastTrigger',0)>=60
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
                    due = self.started<=row['next'] and 0<=now-row['next']<10 and time.strftime('%H:%M',time.localtime(row['next']))==row['time']
                    current['next'] = next_time(row,now)
                    if not current['next']:
                        current['enabled'] = False
                current.update(lastTrigger=now,last=time.strftime('%Y-%m-%d %H:%M %Z'),result='Starting' if due else 'Missed')
                access.write(access.ROOT/FILE,records_now)
            if due:
                try:
                    row['_claim'] = now
                    submit(row)
                except (PermissionError,ValueError,OSError):
                    with core.controller_config_lock():
                        saved = store()
                        if saved.get(row['id'])==current:
                            current['result']='Skipped · busy or unavailable'
                            saved[row['id']]=current
                            access.write(access.ROOT/FILE,saved)
        self.previous = {k:v for k,v in self.previous.items() if k in live}


def has_enabled_wake_automations():
    """Return True when at least one enabled Wake from Sleep automation exists."""
    return any(
        row.get('enabled') and row.get('kind') == 'profile' and row.get('event') in WAKE_TRIGGERS
        for row in store().values()
    )


def dispatch_wake_cycle(reconnected_ids, *, pre_mode='desktop', detection_failed=False, cancel_event=None):
    """Deterministically evaluate and execute matching Wake from Sleep automations once per resume."""
    eligible = []
    for row in sorted(store().values(), key=lambda r: (r.get('executionDelay', 0), r.get('name', '').casefold(), r.get('id', ''))):
        if not row.get('enabled') or row.get('kind') != 'profile' or row.get('event') not in WAKE_TRIGGERS:
            continue
        mode_filter = row.get('modeFilter', 'any')
        if mode_filter != 'any' and mode_filter != pre_mode:
            continue
        if not evaluate_wake_trigger(row['event'], reconnected_ids, row.get('targets', ()),
                                     detection_failed=detection_failed):
            continue
        eligible.append(row)
    started = time.monotonic()
    for row in eligible:
        delay = int(row.get('executionDelay', 0) or 0)
        wait_for = max(0, started + delay - time.monotonic())
        if wait_for > 0:
            if cancel_event is not None:
                if cancel_event.wait(wait_for):
                    return
            else:
                time.sleep(wait_for)
        if cancel_event is not None and cancel_event.is_set():
            return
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
            submit(row, wait=True)
        except (PermissionError, ValueError, OSError):
            with core.controller_config_lock():
                saved = store()
                cur = saved.get(row['id'])
                if cur and cur.get('lastTrigger') == now:
                    cur['result'] = 'Skipped · busy or unavailable'
                    access.write(access.ROOT/FILE, saved)
