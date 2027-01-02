"""Bounded automation predicates and demand-driven, per-observation state."""
from user_errors import UserError
import datetime
import json
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import time

import bcm_paths
import display_discovery
import kwin_virtual as wayland
import manager_components
import manager_core as core
import manager_displays as displays
import manager_wake
import pc_status
import release_manager
import remote_access as access
import remote_layout
import remote_streaming as streaming
import wake_on_controller as wake


POWER = Path('/sys/class/power_supply')
CONDITIONS = {
    'downloadsActive':'Steam Downloads active', 'downloadsInactive':'Steam Downloads inactive',
    'desktop':'Desktop Mode is active', 'game':'Game Mode is active',
    'running':'Steam game is running', 'stopped':'Steam game is not running',
    'connected':'Device is connected', 'absent':'Device is not connected',
    'stream':'Remote Streaming is active', 'offline':'Remote Streaming is inactive',
    'display':'Display is connected', 'missing':'Display is not connected',
    'layout':'Display Profile is active', 'output':'Audio Output is selected', 'input':'Audio Input is selected',
    'notOutput':'Audio Output is not selected', 'notInput':'Audio Input is not selected',
    'outputAvailable':'Audio Output is available', 'inputAvailable':'Audio Input is available',
    'outputUnavailable':'Audio Output is unavailable', 'inputUnavailable':'Audio Input is unavailable',
    'timer':'Power Timer is active', 'noTimer':'Power Timer is inactive',
    'time':'Time is within range', 'idle':'System is idle', 'locked':'Screen is locked',
    'unlocked':'Screen is unlocked', 'ac':'AC power is connected',
    'battery':'System battery is below threshold', 'controller':'Controller battery is below threshold',
    'network':'Network is connected',
}
EVENTS = {
    'output+':'Audio Output changed', 'input+':'Audio Input changed',
    'display+':'Display connected', 'display-':'Display disconnected',
    'layout+':'Display Profile changed', 'app+':'Application started', 'app-':'Application closed',
    'idle+':'System idle', 'idle-':'System active', 'locked+':'Screen locked', 'locked-':'Screen unlocked',
    'network+':'Network connected', 'network-':'Network disconnected', 'ac+':'Power source changed',
    'battery+':'System battery low', 'controllerBattery+':'Controller battery low',
    'remote+':'Remote device connected', 'remote-':'Remote device disconnected',
}
REFERENCES = {'notInput':'input','notOutput':'output','inputAvailable':'input','outputAvailable':'output',
                'inputUnavailable':'input','outputUnavailable':'output','running':'games','stopped':'games','connected':'devices','absent':'devices',
                'display':'display','missing':'display','layout':'layout','input':'input','output':'output'}
OPPOSITES = {'desktop':'game','running':'stopped','connected':'absent','stream':'offline',
             'display':'missing','locked':'unlocked','timer':'noTimer',
             'output':'notOutput','input':'notInput','outputAvailable':'outputUnavailable','inputAvailable':'inputUnavailable'}
ERRORS = (OSError,ValueError,RuntimeError,subprocess.SubprocessError,KeyError,IndexError)


def supplies():
    return {p:(p/'type').read_text().strip() for p in POWER.iterdir()
            if not (p/'scope').exists() or (p/'scope').read_text().strip()!='Device'}


def idle_socket():
    if streaming.session_kind(require_plasma=True)!='wayland':
        raise UserError('Idle detection requires Plasma Wayland.')
    env = next((e for e in display_discovery.discovery_environments()
                if e.get('QT_QPA_PLATFORM')=='wayland'),None)
    if not env:
        raise UserError('No local Wayland seat.')
    return wayland.bind_globals(env,[(b'ext_idle_notifier_v1',1),(b'wl_seat',1)])


def idle_path():
    return bcm_paths.runtime_dir()/'bcm-idle.json'


class IdleMonitor:
    """One compositor timer per distinct threshold, shared across enabled rules."""
    def __init__(self):
        self.socket = None
        self.timers = {}
        self.idle = set()

    def reset(self):
        if self.socket:
            self.socket.close()
        self.socket = None
        self.timers.clear()
        self.idle.clear()

    def observe(self,thresholds,app):
        if not thresholds:
            self.reset()
            return None
        try:
            if streaming.session_kind(require_plasma=True)!='wayland' or app.streaming.current:
                raise ValueError
            # A pad may drive a game without generating Wayland seat activity.
            if pc_status.sample(False,True,include_apps=True)['game'] or app.input_active:
                raise ValueError
            if set(self.timers.values())!=thresholds:
                self.reset()
                self.socket = idle_socket()
                for obj,minutes in enumerate(sorted(thresholds),6):
                    self.timers[obj] = minutes
                    # get_idle_notification respects compositor idle inhibitors.
                    wayland.send(self.socket,4,1,wayland.words(obj,minutes*60000,5))
            deadline = time.monotonic()+1
            while select.select([self.socket],[],[],0)[0]:
                obj,op,_ = wayland.receive(self.socket,deadline)
                if obj in self.timers:
                    if op==0:
                        self.idle.add(self.timers[obj])
                    elif op==1:
                        self.idle.discard(self.timers[obj])
            value = max(self.idle,default=0)
        except ERRORS:
            self.reset()
            value = None
        # The local Manager and registered commands run in separate processes.
        boot = time.clock_gettime(time.CLOCK_BOOTTIME)
        sample = dict(minutes=value,at=boot,offset=boot-time.monotonic(),thresholds=sorted(thresholds))
        path = idle_path()
        info = path.parent.stat()
        if info.st_uid==os.getuid() and not info.st_mode & 0o077 and not path.parent.is_symlink():
            release_manager._replace_bytes(path,json.dumps(sample).encode(),0o600)
        return value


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
        disabled.update(('locked','unlocked'))
    try:
        idle_socket().close()
    except ERRORS:
        disabled.add('idle')
    installed = manager_components.installed_components()
    if not installed.get('decky'):
        disabled.update(('downloadsActive','downloadsInactive'))
    if not manager_components.component_enabled('displays',installed):
        disabled.update(('display','missing','layout'))
    if not manager_components.component_enabled('audio',installed) or not shutil.which('pactl'):
        disabled.update(k for k,v in REFERENCES.items() if v in ('input','output'))
    if not manager_components.component_enabled('power',installed):
        disabled.update(('timer','noTimer'))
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
            raise UserError('Enter two different PC times.')
        return values
    return {}


def apps():
    # One desktop entry per executable. Shared runtimes cannot identify an app.
    result = {}
    for row,item in pc_status.applications(desktop_only=True):
        flatpak = item.get_string('X-Flatpak') if hasattr(item,'get_string') else None
        if isinstance(flatpak,str) and flatpak:
            if (flatpak!='com.valvesoftware.Steam' and shutil.which('flatpak')
                    and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]*(?:[.][A-Za-z0-9_-]+){2,}',flatpak)):
                result.setdefault(flatpak,dict(row,id='flatpak:'+flatpak))
            continue
        binary = shutil.which(item.get_executable() or '')
        if not binary:
            continue
        path = Path(binary).resolve()
        if re.fullmatch(r'(?:env|flatpak|b?ash|dash|sh|python[.0-9]*|java|electron.*|gio|xdg-open|wine.*|steam|snap|perl|ruby|node)',path.name):
            continue
        result[path] = None if path in result else row
    return {p:r for p,r in result.items() if r and (isinstance(p,str) or p.is_file())}


def targets(kind, device_type='any', *, selected=(),offline=None):
    if kind=='app':
        return {r['id']:r['name'] for r in apps().values()}
    if kind=='games':
        return {key:name for key,name,_ in pc_status.games()}
    if kind=='devices':
        rows,_ = wake.device_sources(core.HOME)
        if offline is not None:
            offline.update(access.digest(ascii(k)) for k,v in rows.items() if v.get('connected') is False)
        return {access.digest(ascii(k)):v['name'] for k,v in rows.items() if device_type in ('any',v['deviceType'])}
    if kind=='layout':
        return {name:name for name in displays.get_screens()['doc']['profiles']}
    if kind in ('input','output','display'):
        rows = displays.configuration_inventory('gameDisplay' if kind=='display' else 'audio')[kind]
        if offline is not None:
            offline.update(r['id'] for r in rows if not r['available'])
        if any(r['id'] in selected and (r.get('ambiguous') or sum(other['id']==r['id'] for other in rows)>1) for r in rows):
            raise displays.AmbiguousSelection('Ambiguous condition device. Review the selection.')
        return {v['id']:v['label'] for v in rows if (v['available'] or v.get('known')) and not v.get('ambiguous')
                and sum(other['id']==v['id'] for other in rows)==1}
    raise UserError('Invalid source.')


def leaves(tree):
    for item in tree.get('items',[]):
        yield from item['items'] if 'items' in item else [item]


def checked(tree, types, *, restoring=False, nested=False, supported=None, previous=None, warnings=None):
    if not isinstance(tree,dict) or set(tree)!={'match','items'} or tree['match'] not in ('all','any'):
        raise UserError('Choose Match All or Match Any.')
    items = tree['items']
    if not isinstance(items,list) or not int(nested)<=len(items)<=(2 if nested else 12):
        raise UserError('Use up to twelve conditions and one or two per subgroup.')
    result = []
    grouped = False
    for item in items:
        if not isinstance(item,dict):
            raise UserError('Invalid condition.')
        if 'items' in item:
            if grouped or nested:
                raise UserError('Only one subgroup is supported.')
            grouped = True
            result.append(checked(item,types,restoring=restoring,nested=True,supported=supported,previous=previous,warnings=warnings))
            continue
        kind = item.get('kind')
        if not isinstance(kind,str) or kind not in CONDITIONS or (
                supported is not None and kind not in supported
                and not any(old['kind']==kind for old in leaves(previous or {}))):
            raise UserError('Unavailable condition.')
        row = dict(kind=kind,**parameters(kind,item))
        if source:=REFERENCES.get(kind):
            ids = item.get('ids',[])
            if source=='devices':
                row['deviceType'] = item.get('deviceType','any')
                if not isinstance(row['deviceType'],str) or row['deviceType'] not in types:
                    raise UserError('Invalid device type.')
            if (not isinstance(ids,list) or len(ids)>(32 if source=='devices' else 1)
                    or not ids and source in ('input','output','layout')
                    or any(not isinstance(k,str) or not k.isprintable() or not 1<=len(k)<=128 for k in ids)):
                raise UserError('Choose a valid source.')
            if source in ('display','input','output','devices') and any(not re.fullmatch('[a-f0-9]{64}',k) for k in ids):
                raise UserError('Invalid device reference.')
            labels = item.get('labels',{}) if restoring else {}
            if ids and not restoring:
                # Trust only the PC's previous binding, never a submitted label.
                saved = {k:v for old in leaves(previous or {})
                         if REFERENCES.get(old['kind'])==source and old.get('deviceType')==row.get('deviceType')
                         for k,v in old.get('labels',{}).items()}
                try:
                    offline = set()
                    live = targets(source,row.get('deviceType','any'),selected=ids,offline=offline)
                except displays.AmbiguousSelection:
                    raise
                except ERRORS:
                    live = {}
                labels = saved | live if source!='layout' else live
                if warnings is not None:
                    warnings.extend(labels[k]+' — Currently unavailable' for k in ids if k in labels and (k not in live or k in offline))
            if not isinstance(labels,dict) or any(not isinstance(labels.get(k),str) or
                    not 1<=len(labels[k])<=256 or not labels[k].isprintable() for k in ids):
                raise UserError('Condition source unavailable. Review the selection.')
            row.update(ids=ids,labels={k:labels[k] for k in ids})
        if set(item)-row.keys():
            raise UserError('Unexpected condition parameters.')
        result.append(row)
    if tree['match']=='all':
        required = [leaf for item in result for leaf in
                    (item['items'] if item.get('match')=='all' else [item]) if 'kind' in leaf]
        for a in required:
            for b in required:
                if OPPOSITES.get(a['kind'])==b['kind'] and (
                        a.get('deviceType')==b.get('deviceType') and (not b.get('ids') or a.get('ids')==b.get('ids'))):
                    raise UserError('Incompatible conditions.')
                if a.get('kind') in ('input','output') and a['kind']==b.get('kind') and a['ids']!=b['ids']:
                    raise UserError('Incompatible audio selections.')
    return dict(match=tree['match'],items=result)


def session_flags():
    uid = str(os.getuid())
    session = streaming.successful('loginctl','show-user',uid,'-p','Display','--value',timeout=3)
    if not re.fullmatch('[a-zA-Z0-9]+',session):
        raise ValueError
    lines = streaming.successful('loginctl','show-session',session,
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
            return set() if pc_status.steam_running() and pc_status.steam_roots() else None
        if kind=='devices':
            rows,failed = wake.device_sources(core.HOME)
            return {access.digest(ascii(k)):v for k,v in rows.items()},failed
        if kind=='display':
            return displays.connected_panel_ids()
        if kind=='timer':
            status = manager_wake.sleep_timer_status()
            return None if status.get('unknown') else status['active']
        if kind in ('output','input'):
            audio = self.get('audio')
            if not audio or audio.get(kind+'ServiceUnavailable'):
                return None
            active = [r for r in audio[kind] if r['current'] and not r.get('systemAlias')]
            if len(active)==1 and active[0]['available'] and not active[0].get('ambiguous'):
                return {active[0]['id'],*active[0].get('aliases',())}
            return None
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
            data = access.read(idle_path(),{})
            boot = time.clock_gettime(time.CLOCK_BOOTTIME)
            if (0<=boot-data.get('at',-20)<=15 and abs(boot-time.monotonic()-data['offset'])<.5
                    and streaming.session_kind(require_plasma=True)=='wayland'):
                self.cache['timers'] = data['thresholds']
                return data['minutes']
        if kind in ('app','nativeApps','flatpakApps'):
            if 'appCatalog' not in self.cache:
                self.cache['appCatalog'] = apps()
            known = self.cache['appCatalog']
            if not known:
                return None
            self.cache['installedApps'] = {row['id'] for row in known.values()}
            native = {p for p in known if isinstance(p,Path)}
            running = set()
            if native and kind!='flatpakApps':
                executables,unknown = pc_status.live_executables()
                if '' in unknown or any(path.name[:15] in unknown for path in native):
                    return None
                running.update(known[path]['id'] for path in executables.intersection(native))
            if len(native)!=len(known) and kind!='nativeApps':
                instances = streaming.successful('flatpak','ps','--columns=application',timeout=3)
                running.update(known[key]['id'] for key in set(instances.splitlines()) if key in known)
            return running
        return None

    def predicate(self,item):
        kind = item['kind']
        ids = set(item.get('ids',[]))
        if kind in ('downloadsActive','downloadsInactive'):
            import steam_bridge
            if 'steamDownloads' not in self.cache:
                try:
                    self.cache['steamDownloads'] = steam_bridge.request().get('activity')
                except (OSError,ValueError):
                    self.cache['steamDownloads'] = None
            value = self.cache['steamDownloads']
            if value not in ('active','inactive'):
                return None
            return value==('active' if kind=='downloadsActive' else 'inactive')
        if kind=='time':
            now = datetime.datetime.now().strftime('%H:%M')
            start,end = item['start'],item['end']
            return start<=now<end if start<end else now>=start or now<end
        if kind in ('desktop','game'):
            return evaluate_mode(kind,self.get('mode'))
        source = REFERENCES.get(kind,{'offline':'stream','unlocked':'locked','noTimer':'timer'}.get(kind,kind))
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
            if value.get(source+'ServiceUnavailable') or not value.get(source):
                return None
            active = [r for r in value[source] if r['current'] and not r.get('systemAlias')]
            selected = [r for r in value[source] if r['id'] in ids or ids.intersection(r.get('aliases',()))]
            if len(selected)>1 or len(ids)!=1 or any(r.get('ambiguous') for r in selected):
                return None
            if kind.endswith(('Available','Unavailable')):
                if not selected:
                    memory = wake.wake_monitor_settings(core.HOME).get('knownSelections',{}).get(source,{})
                    if not ids.issubset(memory):
                        return None
                    return kind.endswith('Unavailable')
                return bool(selected[0]['available'])==kind.endswith('Available')
            if len(active)!=1 or not active[0]['available'] or active[0].get('ambiguous'):
                return None
            if selected and selected[0]['current'] and not selected[0]['available']:
                return None
            return bool(selected and selected[0]['current'])!=kind.startswith('not')
        elif source in ('games','display','layout'):
            if source in ('games','layout') and ids and not ids.issubset(self.get(source+'Catalog') or {}):
                return None
            value = bool(ids & value if ids else value)
        elif kind=='idle':
            if 'timers' in self.cache and item['minutes'] not in self.cache['timers']:
                return None
            return value>=item['minutes']
        elif kind in ('battery','controller'):
            return any(v<item['threshold'] and s=='Discharging' for v,s in value.values()) if value else None
        return not value if kind in OPPOSITES.values() else value


def evaluate_mode(mode,observed):
    return mode==observed if observed in ('desktop','game') else None


def evaluate(tree, snapshot, *, strict=False, trace=None):
    values = []
    every = tree['match']=='all'
    for item in tree['items']:
        try:
            value = evaluate(item,snapshot,strict=strict,trace=trace) if 'items' in item else snapshot.predicate(item)
        except ERRORS:
            value = None
        if trace is not None and 'items' not in item:
            trace.append(CONDITIONS[item['kind']]+' · '+{True:'yes',False:'no',None:'unavailable'}[value])
        if not strict and value is not None and value!=every:
            return value
        values.append(value)
    if None in values:
        return None
    return all(values) if every else not values or any(values)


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
        provider = kind
        if kind=='app' and row.get('target'):
            provider = 'flatpakApps' if row['target'].startswith('flatpak:') else 'nativeApps'
        value = snapshot.get(provider)
        old = self.previous.get(key)
        if value is None or self.session not in ('desktop','game'):
            if kind in ('idle','app','input','output'):
                self.previous.pop(key,None)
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
        if kind=='app' and old is not None and 'installedApps' in snapshot.cache:
            old = old & snapshot.cache['installedApps']
        if old is None or value==old or kind=='remote' and now-self.started<30:
            self.previous[key] = value
            self.pending.pop(key,None)
            return False
        if kind in ('input','output') and old.intersection(value):
            self.previous[key] = value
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


class AudioWatch:
    """Wake the existing trigger sampler on Pulse default changes."""
    process = None
    def enable(self,needed):
        if self.process and (not needed or self.process.poll() is not None):
            self.process.terminate()
            self.process.stdout.close()
            try:
                self.process.wait(timeout=.2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None
        if needed and not self.process:
            try:
                self.process = subprocess.Popen(['pactl','subscribe'],stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,env={**core.DISPLAY_AUDIO.audio_env(),'LC_ALL':'C'})
                os.set_blocking(self.process.stdout.fileno(),False)
            except OSError:
                return

    def changed(self):
        if not self.process:
            return False
        try:
            return b' on server ' in os.read(self.process.stdout.fileno(),65536)
        except OSError:
            return False
