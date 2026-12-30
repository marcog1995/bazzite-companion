"""Bounded automation predicates and demand-driven, per-observation state."""
import datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

import manager_components
import manager_core as core
import manager_displays as displays
import pc_status
import remote_access as access
import remote_layout
import remote_streaming as streaming
import wake_on_controller as wake


POWER = Path('/sys/class/power_supply')
CONDITIONS = {
    'desktop':'Desktop Mode is active', 'game':'Game Mode is active',
    'running':'Steam game is running', 'stopped':'Steam game is not running',
    'connected':'Device is connected', 'absent':'Device is not connected',
    'stream':'Remote Streaming is active', 'offline':'Remote Streaming is inactive',
    'display':'Display is connected', 'missing':'Display is not connected',
    'layout':'Display Profile is active', 'output':'Audio Output is active', 'input':'Audio Input is active',
    'time':'Time is within range', 'idle':'System is idle', 'locked':'Screen is locked',
    'unlocked':'Screen is unlocked', 'ac':'AC power is connected',
    'battery':'System battery is below threshold', 'controller':'Controller battery is below threshold',
    'network':'Network is connected',
}
EVENTS = {
    'display+':'Display connected', 'display-':'Display disconnected',
    'layout+':'Display Profile changed', 'app+':'Application started', 'app-':'Application closed',
    'idle+':'System idle', 'idle-':'System active', 'locked+':'Screen locked', 'locked-':'Screen unlocked',
    'network+':'Network connected', 'network-':'Network disconnected', 'ac+':'Power source changed',
    'battery+':'System battery low', 'controllerBattery+':'Controller battery low',
    'remote+':'Remote device connected', 'remote-':'Remote device disconnected',
}
REFERENCES = {'running':'games','stopped':'games','connected':'devices','absent':'devices',
                'display':'display','missing':'display','layout':'layout','input':'input','output':'output'}
OPPOSITES = {'desktop':'game','running':'stopped','connected':'absent','stream':'offline',
             'display':'missing','locked':'unlocked'}
ERRORS = (OSError,ValueError,RuntimeError,subprocess.SubprocessError,KeyError,IndexError)


def supplies():
    return {p:(p/'type').read_text().strip() for p in POWER.iterdir()
            if not (p/'scope').exists() or (p/'scope').read_text().strip()!='Device'}


def catalog():
    disabled = set()
    try:
        kinds = supplies().values()
    except OSError:
        kinds = ()
    if 'Battery' not in kinds:
        disabled.add('battery')
    if not set(kinds).intersection(('Mains','USB','USB_C','USB_PD')):
        disabled.add('ac')
    if not shutil.which('nmcli'):
        disabled.add('network')
    if not shutil.which('loginctl'):
        disabled.update(('idle','locked','unlocked'))
    installed = manager_components.installed_components()
    if not manager_components.component_enabled('displays',installed):
        disabled.update(('display','missing','layout'))
    if not manager_components.component_enabled('audio',installed) or not shutil.which('pactl'):
        disabled.update(('output','input'))
    if not streaming.streaming_enabled() or not manager_components.component_enabled('remote-streaming',installed):
        disabled.update(('stream','offline'))
    if not POWER.is_dir():
        disabled.add('controller')
    if not Path('/sys/class/drm').is_dir():
        disabled.update(('display','missing','layout'))
    if not shutil.which('kscreen-doctor'):
        disabled.add('layout')
    if not manager_components.component_enabled('bcm-remote',installed):
        disabled.add('remote')
    return ({k:v for k,v in CONDITIONS.items() if k not in disabled},
            {k:v for k,v in EVENTS.items() if group(k) not in disabled})


def group(event):
    return 'controller' if event=='controllerBattery+' else event[:-1]


def parameters(kind, data):
    if kind in ('controller','battery','idle'):
        field,limit = ('minutes',1440) if kind=='idle' else ('threshold',100)
        value = data.get(field)
        if type(value) is not int or not 1<=value<=limit:
            raise ValueError(f'Choose {field} from 1 to {limit}.')
        return {field:value}
    if kind=='time':
        values = {key:data.get(key) for key in ('start','end')}
        if values['start']==values['end'] or any(not isinstance(v,str) or not re.fullmatch(
                r'(?:[01]\d|2[0-3]):[0-5]\d',v) for v in values.values()):
            raise ValueError('Enter two different PC times.')
        return values
    return {}


def apps():
    # One desktop entry per executable. Shared runtimes cannot identify an app.
    result = {}
    for row,item in pc_status.applications(desktop_only=True):
        binary = shutil.which(item.get_executable() or '')
        if not binary:
            continue
        path = Path(binary).resolve()
        if re.fullmatch(r'(?:env|flatpak|b?ash|dash|sh|python[.0-9]*|java|electron.*|gio|xdg-open|wine.*|steam|snap|perl|ruby|node)',path.name):
            continue
        result[path] = None if path in result else row
    return {p:r for p,r in result.items() if r and p.is_file()}


def targets(kind, device_type='any'):
    if kind=='app':
        return {r['id']:r['name'] for r in apps().values()}
    if kind=='games':
        return {key:name for key,name,_ in pc_status.games()}
    if kind=='devices':
        rows,_ = wake.device_sources(core.HOME)
        return {access.digest(ascii(k)):v['name'] for k,v in rows.items() if device_type in ('any',v['deviceType'])}
    if kind=='layout':
        return {name:name for name in displays.get_screens()['doc']['profiles']}
    if kind in ('input','output','display'):
        rows = displays.selection_inventory('gameDisplay' if kind=='display' else 'audio')[kind]
        return {v['id']:v['label'] for v in rows if v['available']}
    raise ValueError('Invalid source.')


def checked(tree, types, *, restoring=False, nested=False, supported=None):
    if not isinstance(tree,dict) or set(tree)!={'match','items'} or tree['match'] not in ('all','any'):
        raise ValueError('Choose Match All or Match Any.')
    items = tree['items']
    if not isinstance(items,list) or not int(nested)<=len(items)<=(2 if nested else 12):
        raise ValueError('Use up to twelve conditions and one or two per subgroup.')
    result = []
    grouped = False
    for item in items:
        if not isinstance(item,dict):
            raise ValueError('Invalid condition.')
        if 'items' in item:
            if grouped or nested:
                raise ValueError('Only one subgroup is supported.')
            grouped = True
            result.append(checked(item,types,restoring=restoring,nested=True,supported=supported))
            continue
        kind = item.get('kind')
        if not isinstance(kind,str) or kind not in CONDITIONS or supported is not None and kind not in supported:
            raise ValueError('Unavailable condition.')
        row = dict(kind=kind,**parameters(kind,item))
        if source:=REFERENCES.get(kind):
            ids = item.get('ids',[])
            if source=='devices':
                row['deviceType'] = item.get('deviceType','any')
                if not isinstance(row['deviceType'],str) or row['deviceType'] not in types:
                    raise ValueError('Invalid device type.')
            if (not isinstance(ids,list) or len(ids)>(32 if source=='devices' else 1)
                    or not ids and source in ('input','output','layout')
                    or any(not isinstance(k,str) or not k.isprintable() or not 1<=len(k)<=128 for k in ids)):
                raise ValueError('Choose a valid source.')
            labels = item.get('labels',{}) if restoring else targets(source,row.get('deviceType','any')) if ids else {}
            if not isinstance(labels,dict) or any(not isinstance(labels.get(k),str) or
                    not 1<=len(labels[k])<=256 or not labels[k].isprintable() for k in ids):
                raise ValueError('Condition source unavailable. Review the selection.')
            row.update(ids=ids,labels={k:labels[k] for k in ids})
        if set(item)-row.keys():
            raise ValueError('Unexpected condition parameters.')
        result.append(row)
    if tree['match']=='all':
        required = [leaf for item in result for leaf in
                    (item['items'] if item.get('match')=='all' else [item]) if 'kind' in leaf]
        for a in required:
            for b in required:
                if OPPOSITES.get(a['kind'])==b['kind'] and (
                        a.get('deviceType')==b.get('deviceType') and (not b.get('ids') or a.get('ids')==b.get('ids'))):
                    raise ValueError('Incompatible conditions.')
                if a.get('kind') in ('input','output') and a['kind']==b.get('kind') and a['ids']!=b['ids']:
                    raise ValueError('Incompatible audio selections.')
    return dict(match=tree['match'],items=result)


def session_flags():
    uid = str(os.getuid())
    session = streaming.successful('loginctl','show-user',uid,'-p','Display','--value',timeout=3)
    if not re.fullmatch('[a-zA-Z0-9]+',session):
        raise ValueError
    lines = streaming.successful('loginctl','show-session',session,'-p','IdleHint','-p','IdleSinceHintMonotonic',
                                 '-p','LockedHint','-p','Active','-p','Remote',timeout=3)
    flags = dict(s.split('=',1) for s in lines.splitlines() if '=' in s)
    if flags.get('Active')!='yes' or flags.get('Remote')!='no':
        raise ValueError
    return flags


def battery_levels(kind):
    if kind=='controller':
        rows = wake.controller_batteries(home=core.HOME)
    else:
        rows = [dict(deviceId=p.name,capacity=int((p/'capacity').read_text()),status=(p/'status').read_text().strip())
                for p,t in supplies().items() if t=='Battery']
    return {r['deviceId']:(r['capacity'],r['status']) for r in rows if r.get('deviceId')
            and type(r.get('capacity')) is int and 0<=r['capacity']<=100 and r.get('status') in ('Discharging','Charging','Full')}


def layouts():
    if streaming.session_kind()!='wayland' or remote_layout.journal_path().exists():
        raise ValueError
    _,state,modes = remote_layout.Layout(None,streaming.session_kind).snapshot()
    active = set()
    for name,profile in displays.get_screens()['doc']['profiles'].items():
        try:
            target = remote_layout.profile_plan(state,modes,profile,core.SCREENS.output_positions,legacy_ids=True)
            if remote_layout.verified_layout(state,target,equivalent_modes=True):
                active.add(name)
        except ValueError:
            continue
    return active


class Snapshot:
    def __init__(self):
        self.cache = {}

    def get(self, kind):
        if kind not in self.cache:
            try:
                self.cache[kind] = self.read(kind)
            except ERRORS:
                self.cache[kind] = None
        return self.cache[kind]

    def read(self,kind):
        if kind in ('gamesCatalog','layoutCatalog'):
            return targets(kind.removesuffix('Catalog'))
        if kind=='mode':
            mode = streaming.session_kind()
            return 'desktop' if mode in ('wayland','x11') else 'game' if mode=='game' else None
        if kind=='games':
            game = pc_status.sample(False,True)['game']
            if game:
                return set(game['runningIds']) if game.get('runningIds') else {game['id']} if 'id' in game else None
            return set() if pc_status.steam_roots() else None
        if kind=='devices':
            rows,failed = wake.device_sources(core.HOME)
            return {access.digest(ascii(k)):v for k,v in rows.items()},failed
        if kind=='display':
            return displays.connected_panel_ids()
        if kind=='audio':
            return displays.selection_inventory('audio')
        if kind=='stream':
            if not streaming.streaming_enabled():
                return None
            states = [streaming.unit_state(u) for u in (streaming.BRIDGE_UNIT,streaming.HOST_UNIT)]
            if all(s=='active' for s in states):
                return True
            if all(s in ('inactive','failed') for s in states) and not remote_layout.journal_path().exists() and not streaming.audio_recovery_path().exists():
                return False
        if kind=='layout':
            return layouts()
        if kind=='network':
            value = streaming.successful('env','LC_ALL=C','nmcli','-t','-f','STATE','general',timeout=3)
            return True if value.startswith('connected') else False if value=='disconnected' else None
        if kind=='ac':
            values = [(p/'online').read_text().strip() for p,t in supplies().items() if t in ('Mains','USB','USB_C','USB_PD')]
            if values and set(values)<={'0','1'}:
                return '1' in values
        if kind in ('controller','battery'):
            return battery_levels(kind)
        if kind=='flags':
            return session_flags()
        if kind=='locked':
            return {'yes':True,'no':False}.get((self.get('flags') or {}).get('LockedHint'))
        if kind=='idle':
            flags = self.get('flags') or {}
            if flags.get('IdleHint')=='no':
                return 0
            since = int(flags.get('IdleSinceHintMonotonic','0'))
            if flags.get('IdleHint')=='yes' and since>0:
                return (time.monotonic()-since/1e6)/60
        if kind=='app':
            known = apps()
            if not known:
                return None
            executables,unknown = pc_status.live_executables()
            # A matching short name can suppress an uncertain close, never prove a launch.
            if '' in unknown or any(path.name[:15] in unknown for path in known):
                return None
            return {known[path]['id'] for path in executables.intersection(known)}
        return None

    def predicate(self,item):
        kind = item['kind']
        ids = set(item.get('ids',[]))
        if kind=='time':
            now = datetime.datetime.now().strftime('%H:%M')
            start,end = item['start'],item['end']
            return start<=now<end if start<end else now>=start or now<end
        if kind in ('desktop','game'):
            return evaluate_mode(kind,self.get('mode'))
        source = REFERENCES.get(kind,{'offline':'stream','unlocked':'locked'}.get(kind,kind))
        value = self.get('audio' if source in ('output','input') else source)
        if value is None:
            return None
        if source=='devices':
            rows,failed = value
            keys = {k for k,v in rows.items() if item['deviceType'] in ('any',v['deviceType'])}
            if ids-keys:
                return None
            value = any(rows[k]['connected'] for k in (ids or keys))
            if not value and failed:
                return None
        elif source in ('input','output'):
            active = [r['id'] for r in value[source] if r['current']]
            if len(active)!=1 or not ids.issubset({r['id'] for r in value[source] if r['available']}):
                return None
            return active[0] in ids
        elif source in ('games','display','layout'):
            if source in ('games','layout') and ids and not ids.issubset(self.get(source+'Catalog') or {}):
                return None
            value = bool(ids & value if ids else value)
        elif kind=='idle':
            return value>=item['minutes']
        elif kind in ('battery','controller'):
            return any(v<item['threshold'] and s=='Discharging' for v,s in value.values()) if value else None
        return not value if kind in OPPOSITES.values() else value


def evaluate_mode(mode,observed):
    return mode==observed if observed in ('desktop','game') else None


def evaluate(tree, snapshot):
    values = []
    every = tree['match']=='all'
    for item in tree['items']:
        try:
            value = evaluate(item,snapshot) if 'items' in item else snapshot.predicate(item)
        except ERRORS:
            value = None
        if value is not None and value!=every:
            return value
        values.append(value)
    return None if None in values else every or not values


class Edges:
    """Keep baselines per reviewed revision. Never infer an edge from a failed read."""
    def __init__(self):
        self.previous = {}
        self.pending = {}
        self.session = None
        self.started = None

    def begin(self,records,session,now):
        if self.session!=session or session not in ('game','desktop'):
            self.previous.clear()
            self.pending.clear()
            self.session = session
            self.started = now
        keys = {r['revision'] for r in records}
        for cache in (self.previous,self.pending):
            for key in cache.keys()-keys:
                del cache[key]

    def observe(self,row,snapshot,now):
        event,key = row['event'],row['revision']
        kind = group(event)
        value = snapshot.get(kind)
        old = self.previous.get(key)
        if value is None or self.session is None:
            self.pending.pop(key,None)
            return False
        if kind in ('controller','battery'):
            low = set(old or ())
            for identifier,(level,status) in value.items():
                if level>=row['threshold']:
                    low.discard(identifier)
                elif status=='Discharging':
                    low.add(identifier)
            value = low
        elif kind=='idle':
            value = {'idle'} if value>=row['minutes'] else set()
        elif kind=='ac':
            value = {value}
        elif isinstance(value,bool):
            value = {kind} if value else set()
        if old is None or value==old or kind=='remote' and now-self.started<30:
            self.previous[key] = value
            self.pending.pop(key,None)
            return False
        if kind in ('remote','display','network','layout','app','ac'):
            candidate,since = self.pending.setdefault(key,(value,now))
            if candidate!=value:
                self.pending[key] = value,now
                return False
            if now-since<(30 if kind=='remote' and old-value else 3):
                return False
        self.pending.pop(key,None)
        self.previous[key] = value
        diff = old-value if event.endswith('-') else value-old
        return bool(diff) and (not row.get('target') or row['target'] in diff)
