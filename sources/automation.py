"""Public automation API, editor operations and live trigger monitor."""
from user_errors import UserError
import datetime as dt
import os
import re
import threading
import time
import uuid

import manager_catalog as manager_catalog
import remote_integrations as remote_integrations
import automation_config as config
import automation_state as state
import bcm_log
import bcm_paths
import manager_actions
import manager_components
import manager_core as core
import manager_displays
import manager_wake
import pc_status
import remote_access as access
import remote_layout
import remote_streaming
import wake_on_controller as wake
from automation_config import (
    retry as retry,
    CAPABILITIES as CAPABILITIES,
    DEVICE_EVENTS as DEVICE_EVENTS,
    DEVICE_TYPES as DEVICE_TYPES,
    EVENTS as EVENTS,
    FILE as FILE,
    HISTORY_LIMIT as HISTORY_LIMIT,
    KINDS as KINDS,
    SCOPES as SCOPES,
    SELECTED as SELECTED,
    SELECTORS as SELECTORS,
    SWITCHES as SWITCHES,
    WAKE_EXECUTION_DELAYS as WAKE_EXECUTION_DELAYS,
    WAKE_MODE_FILTERS as WAKE_MODE_FILTERS,
    WAKE_TRIGGERS as WAKE_TRIGGERS,
    WRAPPER as WRAPPER,
    all_steps as all_steps,
    authority as authority,
    branches as branches,
    catalog_version as catalog_version,
    check_filters as check_filters,
    check_visibility as check_visibility,
    checked as checked,
    choices as choices,
    condition as condition,
    device_step as device_step,
    edit_stamp as edit_stamp,
    effects as effects,
    event_targets as event_targets,
    execution_choices as execution_choices,
    imported as imported,
    next_time as next_time,
    normalized as normalized,
    portable as portable,
    profile_fields as profile_fields,
    public as public,
    record_run as record_run,
    register as register,
    registrations as registrations,
    remove as remove,
    reviewed_actions as reviewed_actions,
    save_policy as save_policy,
    schedule_fields as schedule_fields,
    selector_choice as selector_choice,
    selector_params as selector_params,
    signature as signature,
    store as store,
    validate_sequence as validate_sequence,
    verify as verify,
)
from automation_execution import (
    ConditionsNotMet as ConditionsNotMet,
    Skipped as Skipped,
    StepError as StepError,
    action_call as action_call,
    check_state as check_state,
    check_stop as check_stop,
    commit_session as commit_session,
    continued as continued,
    execute as execute,
    execute_registered as execute_registered,
    launch_app as launch_app,
    needs_reconnect as needs_reconnect,
    pause as pause,
    perform as perform,
    require_idle as require_idle,
    resume_pending as resume_pending,
    select_device as select_device,
    selector_attempt as selector_attempt,
    start_registered as start_registered,
    submit as submit,
    switch_session as switch_session,
)
from automation_wake import (
    WakeWindow as WakeWindow,
    compatible_switch as compatible_switch,
    dispatch_startup as dispatch_startup,
    dispatch_wake_cycle as dispatch_wake_cycle,
    evaluate_wake_trigger as evaluate_wake_trigger,
    has_enabled_wake_automations as has_enabled_wake_automations,
)


def action_view(action):
    view = {k:v for k,v in action.items() if k not in ('binding','alias')}
    if action.get('transition')=='desktop':
        view['name'] = 'Switch to Desktop Mode'
    writes,provides = effects(action)
    if writes:
        capability = CAPABILITIES.get(action.get('selector'))
        view.update(writes=sorted(writes),provides=sorted(provides),
                    needs=sorted(capability.needs) if capability else [])
    return view


def manage(data,owner=None):
    scopes = config.authority(owner)
    op = data.get('op','list')
    if op=='steamOptions':
        return pc_status.steam_view({'op':'steam'},scopes)
    if op=='devices':
        selected = SELECTORS.get(data.get('action'))
        if not selected:
            raise UserError('Unknown selector.')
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
                config.authority(entry['owner'])
                if not entry['enabled']:
                    raise UserError('Enable this saved app first.')
        launch_app(data.get('app'))
        return {'message':'Launch requested.'}
    with core.controller_config_lock():
        records = store()
        key = data.get('id')
        current = records.get(key)
        was_download_timer = current and config.download_timer(current)
        if owner and current and op in ('enable','register','run','recover'):
            config.steam_permissions(current,records,scopes)
        shared_app = current and current['kind']=='launch'
        if op in ('save','rename','remove','register') and (shared_app or data.get('kind')=='launch'):
            if 'catalogVersion' in data and data['catalogVersion']!=catalog_version():
                raise UserError('Saved apps changed. Refresh and retry.')
        if current and 'stamp' in data and data['stamp']!=edit_stamp(current):
            raise UserError('Saved app changed. Refresh and retry.' if shared_app else 'Entry changed. Refresh and retry.')
        if key is not None and not current:
            raise PermissionError
        if op=='rename' and shared_app:
            name = data.get('name')
            if not isinstance(name,str) or not 1<=len(name.strip())<=64 or not name.isprintable():
                raise UserError('Enter a name of up to 64 characters.')
            # A display label never changes the reviewed executable or invalidates bindings.
            for entry in records.values():
                if entry.get('app')==current['app']:
                    entry['name'] = name.strip()
        elif op in ('save','validate'):
            if current and current['kind']!=data['kind']:
                raise PermissionError
            if 'createKey' in data:
                token = data['createKey']
                if (not owner or key is not None or not isinstance(token,str) or not re.fullmatch('[a-f0-9]{32}',token)
                        or data['kind'] not in ('profile','routine','schedule')):
                    raise PermissionError
                key = uuid.uuid5(uuid.NAMESPACE_URL,owner+'/'+token).hex
                if key in records:
                    raise UserError('This offline entry already exists. Review it on the PC.')
            key = key or uuid.uuid4().hex
            principal = current['owner'] if current else owner
            config.authority(principal)
            row = checked(data,records,principal,key)
            if owner:
                config.steam_permissions(row,records,scopes)
            if owner and any(s['id'] in config.LOCAL_PATHS for s in all_steps(row)):
                if 'open-path' not in scopes or principal!=owner:
                    raise PermissionError
            warnings = [] if op=='validate' else None
            validate_sequence(row,records,warnings=warnings)
            if op=='validate':
                return {'message':' '.join(['Sequence checked. No actions ran.',*dict.fromkeys(warnings)]).strip()}
            if current and current.get('history'):
                row['history'] = current['history']
            key = row['id']
            current = records.get(key)
            if not current and len(records)>=80:
                raise UserError('Remove an unused entry first.')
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
            options = reviewed_actions(records,owner,'schedule',[s for r in records.values() for s in all_steps(r)])
            actions = manager_actions.load_custom_actions()
            items = []
            revoked = set()
            for entry in records.values():
                try:
                    grants = config.authority(entry['owner'])
                    if entry.get('owner'):
                        config.steam_permissions(entry,records,grants)
                except PermissionError:
                    revoked.add(entry['id'])
            blocked = set(revoked)
            for _ in range(2):  # A rule may contain a routine which launches a saved app.
                blocked.update(key for key,r in records.items() if any(s['id'] in blocked for s in all_steps(r)))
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
                for step in all_steps(item):
                    if owner and step['id'] in config.LOCAL_PATHS and (entry['owner']!=owner or 'open-path' not in scopes):
                        item['local'] = False
                        step.pop('params',None)
                    choice = options.get(step['id'])
                    if choice:
                        if choice.get('alias'):
                            step['savedAlias'] = action_view(choice)
                        step['name'] = 'Switch to Desktop Mode' if choice.get('transition')=='desktop' else choice['name']
                    else:
                        item['unavailable'] = True
                    if not choice and step['name'].startswith('user-bcm-'):
                        step['name'] = 'Unavailable automation'
                items.append(item | {'local':entry['id'] not in revoked and item.get('local',True),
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
            can_steam = 'steam-view' in scopes and manager_components.decky_plugin_installed()
            if not can_steam:
                predicates = {k:v for k,v in predicates.items() if not k.startswith('downloads')}
            return dict(items=items,catalogVersion=catalog_version(),
                        actions=[action_view(a) for a in options.values() if not a.get('alias')],
                        conditions=predicates,events={k:v for k,v in EVENTS.items() if (k not in state.EVENTS or k in extra) and (can_steam or k not in config.steam_bridge.EVENTS)},deviceTypes=DEVICE_TYPES,wakeTriggers=list(WAKE_TRIGGERS),
                        wakeDelays=list(WAKE_EXECUTION_DELAYS),
                        today=dt.date.today().isoformat(),zone=time.strftime('%Z · UTC%z'))
        elif not current:
            raise UserError('Select an existing entry.')
        elif op=='remove':
            if shared_app:
                copies = {k for k,r in records.items() if r.get('app')==current['app']}
                if len(copies)>1 and data.get('copies')!=len(copies):
                    raise UserError('Review all saved copies before deleting.')
                return remove(current,records,copies)
            if was_download_timer:
                cancel_download_timer(key)
            return remove(current,records)
        elif op=='recover':
            if data.get('confirm') is not True or data.get('stamp')!=edit_stamp(current):
                raise UserError('Review the current entry before recovery.')
            try:
                config.authority(current['owner'])
            except PermissionError:
                current.update(owner=owner,enabled=False)
                current.pop('lastTrigger',None)
            else:
                raise UserError('This entry already has a valid authorization.')
        elif op in ('enable','disable'):
            if op=='enable':
                config.authority(current['owner'])
                if current.get('conditions'):
                    state.checked(current['conditions'],DEVICE_TYPES,supported=state.catalog()[0],previous=current['conditions'])
                if current.get('event') in state.EVENTS:
                    profile_fields(current,current)
                validate_sequence(current,records)
                if current['risk'] and data.get('confirm') is not True:
                    raise UserError('Confirm the disruptive action.')
                if current['kind']=='schedule':
                    current['next'] = next_time(current,time.time())
                    if not current['next']:
                        raise UserError('Edit this schedule and choose a future time.')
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
                raise UserError('Enable this entry first.')
            if current['risk'] and data.get('confirm') is not True:
                raise UserError('Confirm the disruptive action.')
            validate_sequence(current,records)
            submit(current)
            return {'message':'Started. Refresh to see the result.'}
        elif op=='register' and current['enabled'] and current['kind'] in ('routine','launch'):
            config.authority(current['owner'])
            return register(current,records)
        else:
            raise UserError('Unknown automation request.')
        if was_download_timer and (not records[key]['enabled'] or not config.download_timer(records[key])):
            cancel_download_timer(key)
        access.write(access.ROOT/FILE,records)
    return {'message':'Saved.'}


def cancel_download_timer(key):
    status = manager_wake.cancel_sleep_timer(automatic=True,owner_id='steam-downloads:'+key)
    if status.get('unknown'):
        raise UserError('Cannot verify Power Timer. Check it before retrying.')


class Triggers:
    """One bounded worker on the listener loop, with no thread when triggers are absent."""
    def __init__(self):
        self.stamp = self.worker = self.cursor = None
        self.due = float('inf')
        self.previous = {}
        self.unseen = {}
        self.edges = state.Edges()
        self.audio_watch = state.AudioWatch()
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
            self.audio_watch.enable(False)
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
        if self.audio_watch.changed():
            self.due = now
        if stamp==self.stamp and now<self.due and (not self.previous or cursor==self.cursor or now-self.last<4):
            return
        self.stamp,self.cursor,self.last = stamp,cursor,now
        records = [r for r in store().values() if r['enabled'] and (
            r['kind'] in ('profile','schedule') or any(c['kind']=='idle' for c in state.leaves(r.get('conditions',{}))))]
        self.audio_watch.enable(any(r.get('event') in ('input+','output+') for r in records))
        if not records:
            self.edges = state.Edges()
            self.idle.reset()
            self.previous.clear()
            self.due = float('inf')
            return
        self.due = now+(2 if any(r.get('event') in config.steam_bridge.EVENTS for r in records)
                        else 3 if any(r.get('event','').startswith('device') for r in records)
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
                grants = config.authority(record['owner'])
                if record.get('event') in config.steam_bridge.EVENTS and 'steam-view' not in grants:
                    self.previous.pop(record['revision'],None)
                    continue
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
        if events.intersection(config.steam_bridge.EVENTS):
            try:
                report = config.steam_bridge.request()
                native = report.get('events',{})
                if report.get('lastDownload') and any(config.download_timer(r) for r in records):
                    with core.controller_config_lock():
                        timer = manager_wake.download_timer_owner()
                        if timer and report['lastDownload']>=timer[1]:
                            for rule in records:
                                if config.download_timer(rule) and timer[0]=='steam-downloads:'+rule['id']:
                                    cancel_download_timer(rule['id'])
                                    break
            except (OSError,ValueError):
                native = {}
            for rule in records:
                event = rule.get('event')
                if event in config.steam_bridge.EVENTS:
                    if event in native:
                        samples[event[:-1]] = set(native[event])
                        if getattr(self,'steam_epoch',None)!=report.get('epoch'):
                            self.previous.pop(rule['revision'],None)
                    else:
                        self.previous.pop(rule['revision'],None)
            self.steam_epoch = report.get('epoch') if native else None
        if events.intersection(('game+','game-')):
            game = pc_status.sample(False,True)['game']
            if not game and not pc_status.steam_running():
                for rule in records:
                    if rule.get('event') in ('game+','game-'):
                        self.previous.pop(rule['revision'],None)
            elif not game or 'id' in game or game.get('runningIds'):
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
                    if state.group(event) in ('layout','network','locked','display','input','output') and now-row.get('lastTrigger',0)<60:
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
                    due = bool(diff) and (not selected or bool(diff.intersection(selected))) and (event in config.steam_bridge.EVENTS or now-row.get('lastTrigger',0)>=60)
                if not due:
                    continue
                if config.download_timer(row):
                    if report.get('completion') not in diff or report.get('activity')!='inactive':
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
                    if config.download_timer(row):
                        row['_completion'] = report['completion']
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
                            record_run(current,dict(at=current['last'],result=current['result']))
                            saved[row['id']]=current
                            access.write(access.ROOT/FILE,saved)
        self.previous = {k:v for k,v in self.previous.items() if k in live}
        self.unseen = {k:v for k,v in self.unseen.items() if k in live}
