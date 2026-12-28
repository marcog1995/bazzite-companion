"""Temporary KScreen layouts for a single Remote streaming lease."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time
import uuid

import display_discovery as discovery
import kwin_virtual
import remote_access as access

ROTATION = {1:'none',2:'left',4:'inverted',8:'right',16:'flipped',32:'flipped90',64:'flipped180',128:'flipped270'}
FIELDS = ('enabled','mode','modeId','position','scale','rotation','priority','mirror','hdr','wcg','vrr',
          'overscan','rgb','sdr','maxBpc','iccHash')
OPTIONAL_FIELDS = {'hdr','wcg','vrr','overscan','rgb','sdr'}
NAME = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,60}')
LIFECYCLE_ERRORS = (OSError,ValueError,RuntimeError,subprocess.SubprocessError)


class RecoveryBudgetExhausted(ValueError):
    """This topology has already received its bounded corrections."""


def journal_path():
    return access.ROOT/'remote-stream-layout.json'

def sync_journal_directory(path):
    fd = os.open(path.parent,os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def write_journal(path, record):
    access.write(path,record)
    sync_journal_directory(path)


def order_outputs(states, current=None):
    current = current or states
    active = sorted((name for name,row in states.items() if row['enabled']),
                    key=lambda name:(states[name]['priority'] or 999,not current[name]['enabled'],name))
    for priority,name in enumerate(active,1):
        states[name]['priority'] = priority
    for row in states.values():
        if not row['enabled']:
            row['priority'] = 0


def screen_state(document):
    rows = [row for row in document['outputs'] if row.get('connected')]
    names = {row['id']:row['name'] for row in rows}
    if (len(names) != len(rows) or len(set(names.values())) != len(rows)
            or any(not NAME.fullmatch(name) for name in names.values())):
        raise ValueError('KDE reported an ambiguous display layout.')
    states, modes = {}, {}
    for row in rows:
        mode = []
        for entry in row['modes']:
            pixels = entry['size']
            mode.append((str(entry['id']), [pixels['width'],pixels['height'],entry['refreshRate']]))
        name = row['name']
        modes[name] = dict(mode)
        states[name] = {
            # KScreen omits enabled on non-disableable KWin virtual outputs.
            'enabled':bool(row.get('enabled',name.startswith('Virtual-') and row.get('priority',0)>0 and row.get('currentModeId'))),
            'mode':modes[name].get(str(row['currentModeId'])),
            'modeId':str(row['currentModeId']) if str(row['currentModeId']) in modes[name] else None,
            'position':[row['pos']['x'],row['pos']['y']],
            'scale':row['scale'],
            'rotation':ROTATION[row['rotation']],
            'priority':row['priority'],
            'mirror':names.get(row.get('replicationSource'),''),
            'hdr':row.get('hdr'),
            'wcg':row.get('wcg'),
            'vrr':row.get('vrrPolicy'),
            'overscan':row.get('overscan'),
            'rgb':row.get('rgbRange'),
            'sdr':row.get('sdr-brightness'),
            # Observe configured colour policy without requesting a bit depth or disclosing paths.
            'maxBpc':row.get('maxBpc'),
            'iccHash':signature(row['iccProfilePath']) if 'iccProfilePath' in row else None,
            'identity':[row.get(key) for key in ('vendor','model','sizeMM')],
            'edid':row.get('edidHash') or row.get('serialNumber'),
        }
        geometry = row.get('geometry')
        if (isinstance(geometry,dict) and states[name]['mode'] and
                all(type(geometry.get(k)) is int and geometry[k]>0 for k in ('width','height'))):
            states[name]['logicalSize'] = [geometry['width'],geometry['height']]
            states[name]['logicalFor'] = [states[name]['mode'][:2],row['scale'],states[name]['rotation']]
    for row in states.values():
        if row['mirror'] not in states:
            row['mirror'] = ''
    return states,modes


def mode_id(modes, target, *, preferred=None, tolerance=.00005):
    if target is None:
        return None
    if preferred in modes and modes[preferred] == target:
        return preferred
    alternatives = [(key,mode) for key,mode in modes.items()
                    if mode[:2] == target[:2] and abs(mode[2]-target[2]) <= tolerance]
    if alternatives:
        return min(alternatives,key=lambda item:abs(item[1][2]-target[2]))[0]
    return None


def client_view(data):
    if not isinstance(data,dict):
        raise ValueError('The browser did not provide its viewport information.')
    def number(key, low, high):
        value = data.get(key)
        if type(value) not in (int,float) or not low <= value <= high:
            raise ValueError('The browser returned invalid display dimensions.')
        return value
    return (min(number('width',100,8192),number('screenWidth',100,8192)),
            min(number('height',100,8192),number('screenHeight',100,8192)),
            number('dpr',.5,8), data.get('coarse') is True, data.get('touch') is True)


def adaptive_plan(before, modes, viewport):
    width,height,dpr,coarse,touch = viewport
    name = min((name for name in before if before[name]['enabled']),
               key=lambda name:(before[name]['priority'] != 1,before[name]['priority'] or 999,name))
    row = before[name]
    if row['mode'] is None:
        raise ValueError('KDE did not report the primary display mode.')
    # Use the client orientation for scoring but keep the local monitor's
    # orientation. Rotating the client later only resizes the viewer.
    dpr = min(dpr,2)
    if coarse or (touch and min(width,height) < 720):
        logical = max(740,min(1550,max(width,height)*1.20))
        preferred_w = min(1920,max(900,max(width,height)*dpr))
        preferred_h = min(1080,max(640,min(width,height)*dpr))
    else:
        logical = max(900,min(2200,max(width,height)))
        preferred_w = min(2560,max(1050,max(width,height)*dpr))
        preferred_h = min(1440,max(690,min(width,height)*dpr))
    ratio = width/height
    rotated = row['rotation'] in ('left','right','flipped90','flipped270')
    available = [mode for mode in modes[name].values() if min(mode[:2]) >= 480 and max(mode[:2]) <= 3840]
    if not available:
        available = [row['mode']]
    def score(mode):
        long,short = sorted(mode[:2],reverse=True)
        aspect = mode[1]/mode[0] if rotated else mode[0]/mode[1]
        return (abs(math.log(long/preferred_w)) + abs(math.log(short/preferred_h)) +
                .58*abs(math.log(aspect/ratio)) + .07*min(1,abs(mode[2] - row['mode'][2])/60))
    selected = min(available,key=score)
    long,short = sorted(selected[:2],reverse=True)
    scale = max(1,min(3,round(4*min(long/logical,short/480))/4))
    landscape = (selected[1] > selected[0]) if rotated else (selected[0] > selected[1])
    if (width > height) != landscape and coarse:
        scale = max(1,min(scale,round(4*short/520)/4))
    plan = deepcopy(before)
    for output,settings in plan.items():
        settings.update(enabled=output==name,priority=1 if output==name else 0,mirror='')
    plan[name].update(mode=selected,position=[0,0],scale=scale)
    if 'modeId' in row:
        plan[name]['modeId'] = mode_id(modes[name], selected, preferred=row['modeId'])
    return plan


def profile_plan(before, modes, profile, positions, *, legacy_ids=False):
    plan = deepcopy(before)
    for name,settings in profile['outputs'].items():
        if name not in plan:
            raise ValueError('A display in the saved profile is disconnected.')
        row = plan[name]
        row['enabled'] = settings['enabled']
        if not row['enabled']:
            row.update(priority=0,mirror='')
            continue
        if selected := settings.get('mode'):
            match = re.fullmatch(r'(\d{3,5})x(\d{3,5})@(\d+(?:\.\d+)?)',selected)
            if not match and not (legacy_ids and selected.isdecimal() and selected in modes[name]):
                raise ValueError('Re-select the saved display mode in the Manager.')
            if match:
                width,height,hz = map(float,match.groups())
                key = mode_id(modes[name],[int(width),int(height),hz],tolerance=.05)
            else:
                key = selected
            if key is None:
                raise ValueError('A saved resolution or refresh rate is no longer available.')
            row['mode'] = modes[name][key]
            if 'modeId' in row:
                row['modeId'] = key
        for field in ('scale','hdr'):
            if field in settings:
                row[field] = settings[field]
        if 'orientation' in settings:
            row['rotation'] = 'none' if settings['orientation'] == 'normal' else settings['orientation']
        if 'mirror' in settings:
            target_mirror = settings['mirror'] or ''
            row['mirror'] = target_mirror if target_mirror and target_mirror != name and target_mirror in plan else ''
        if settings.get('vrr') in ('never', 'always', 'automatic'):
            row['vrr'] = ('never', 'always', 'automatic').index(settings['vrr'])
    active = [name for name in plan if plan[name]['enabled']]
    if not active:
        raise ValueError('The display profile must keep at least one display active.')
    primary = next((name for name in active if profile['outputs'].get(name,{}).get('primary')),None)
    order = sorted(active,key=lambda name:(name != primary, before[name]['priority'] or 999,name))
    for priority,name in enumerate(order,1):
        plan[name]['priority'] = priority
    for name,location in positions(profile,{name:tuple(row['position']) for name,row in before.items() if row['enabled']}).items():
        plan[name]['position'] = list(location)
    for name,row in plan.items():
        src = row['mirror']
        if src and (src == name or src not in plan or not plan[src]['enabled'] or plan[src]['mirror']):
            row['mirror'] = ''
    return plan


def logical_size(row):
    if not row.get('mode'):
        raise ValueError('Choose a supported resolution for every enabled display.')
    reported = row.get('logicalSize')
    if reported and row.get('logicalFor') == [row['mode'][:2],row['scale'],row['rotation']]:
        return reported
    pixels = row['mode'][:2]
    if row['rotation'] in ('left','right'):
        pixels = pixels[::-1]
    return [math.floor(side/row['scale']+.5) for side in pixels]


def extension_position(state):
    active = [row for row in state.values() if row['enabled'] and not row['mirror']]
    right = max(row['position'][0]+logical_size(row)[0] for row in active)
    top = min(row['position'][1] for row in active if row['position'][0]+logical_size(row)[0]==right)
    return [right,top]


def streaming_plan(before, modes, profile, positions, name, virtual, *, observed=None):
    """Resolve the same anchor against estimated or compositor-confirmed geometry."""
    for key,identity in profile['identities'].items():
        row = before.get(key)
        if not row or identity != discovery.monitor_key(key,row.get('edid'),row.get('identity')):
            raise ValueError('A saved monitor is missing or has changed. Review the streaming profile.')
    plan = profile_plan({**before,name:virtual},modes,profile,positions)
    # A physical mode requested by the profile may have its own compositor rounding.
    for key,actual in (observed or {}).items():
        if key in plan and actual.get('logicalSize'):
            plan[key].update(logicalSize=actual['logicalSize'],logicalFor=actual.get('logicalFor'))
    for key,opt in profile['outputs'].items():
        if opt.get('mirror') and not plan[key].get('mirror'):
            raise ValueError('The selected mirror source is unavailable.')
    active = {k:r for k,r in plan.items() if r['enabled'] and not r['mirror']}
    anchor = profile['anchor']
    ref = anchor['reference']
    point = [0,0]
    if ref:
        if ref not in active:
            raise ValueError('The anchor is not an independent display.')
        base = active[ref]
        side = anchor['side']
        axis = int(side in ('top','bottom'))
        cross = 1-axis
        dims,size = logical_size(base),logical_size(virtual)
        point = list(base['position'])
        point[axis] += dims[axis] if side in ('right','bottom') else -size[axis]
        free = dims[cross]-size[cross]
        shift = {'start':0,'center':free//2,'end':free}[anchor['align']]+anchor['offset']
        point[cross] += max(1-size[cross],min(dims[cross]-1,shift))
    elif len(active)>1:
        raise ValueError('Include an active reference display or explicitly disable all physical displays.')
    plan[name]['position'] = point
    if profile['virtualPrimary']:
        plan[name]['priority'] = -1
    order_outputs(plan)
    origin = [min(r['position'][axis] for r in active.values()) for axis in (0,1)]
    for row in plan.values():
        if row['enabled']:
            row['position'] = [v-origin[i] for i,v in enumerate(row['position'])]
    links = {k:set() for k in active}
    for key,row in active.items():
        for other,peer in active.items():
            if key>=other:
                continue
            overlap = [min(x+w,y+h)-max(x,y) for x,w,y,h in zip(
                row['position'],logical_size(row),peer['position'],logical_size(peer))]
            if min(overlap)>0:
                raise ValueError('Displays overlap. Choose another anchor or use mirroring.')
            if min(overlap)==0 and max(overlap)>0:
                links[key].add(other)
                links[other].add(key)
    reached = {name}
    for _ in active:
        reached.update(set().union(*(links[k] for k in reached)))
    if reached!=active.keys():
        raise ValueError('Arrange active displays so their edges touch.')
    return plan


def changes(before, target, modes):
    if not any(row['enabled'] for row in target.values()):
        raise ValueError('KDE must keep an active display.')
    argv = []
    priorities = any(target[name]['enabled'] != before[name]['enabled'] or
                     target[name]['priority'] != before[name]['priority'] for name in target)
    order = sorted(target,key=lambda name:(not target[name]['enabled'],target[name]['priority'],name))
    for name in order:
        row,old = target[name],before[name]
        prefix = f'output.{name}.'
        if row['enabled'] and not old['enabled']:
            argv.append(prefix+'enable')
        if old['mirror'] and not row['mirror']:
            argv.append(prefix+'mirror.none')
        activating = row['enabled'] and not old['enabled']
        if not matches('mode',row['mode'],old['mode']) or row.get('modeId') != old.get('modeId') or activating:
            if key := mode_id(modes[name],row['mode'],preferred=row.get('modeId')):
                argv.append(prefix+'mode.'+key)
            elif row['mode'] is not None:
                raise ValueError('The requested display mode is no longer available.')
        for field,value in (('position',','.join(map(str,row['position']))),('scale',row['scale']),('rotation',row['rotation'])):
            if not matches(field,row[field],old[field]):
                argv.append(prefix+field+'.'+str(value))
        for field in ('hdr','wcg'):
            if row[field] is not None and row[field] != old[field]:
                argv.append(prefix+field+'.'+('enable' if row[field] else 'disable'))
        if row['vrr'] in (0,1,2) and row['vrr'] != old['vrr']:
            argv.append(prefix+'vrrpolicy.'+('never','always','automatic')[row['vrr']])
        if row.get('rgb') in (0,1,2) and row['rgb'] != old.get('rgb'):
            argv.append(prefix+'rgbrange.'+('automatic','full','limited')[row['rgb']])
        for field,setting in (('overscan','overscan'),('sdr','sdr-brightness')):
            if row.get(field) is not None and row[field] != old.get(field):
                argv.append(prefix+setting+'.'+str(row[field]))
        if old['enabled'] and not row['enabled']:
            argv.append(prefix+'disable')
    # A single KScreen invocation configures source and follower timings before linking them.
    argv.extend(f"output.{name}.mirror.{target[name]['mirror']}" for name in order
                if target[name]['mirror'] and target[name]['mirror'] != before[name]['mirror'])
    if priorities:
        argv.extend(f"output.{name}.priority.{target[name]['priority']}" for name in order if target[name]['enabled'])
    return argv


def output_matches(left, right):
    if left.get('edid') and right.get('edid'):
        return left['edid'] == right['edid']
    return not left.get('identity') or not right.get('identity') or left['identity'] == right['identity']


def missing_active_outputs(current, original):
    return {name for name,old in original.items() if old['enabled'] and
            (name not in current or not output_matches(old,current[name]))}


def known_fields(row):
    return {field:row.get(field) for field in FIELDS if row.get(field) is not None}


def matches(field, actual, expected):
    if field == 'scale' and isinstance(actual,(int,float)) and isinstance(expected,(int,float)):
        return math.isclose(actual,expected,rel_tol=0,abs_tol=.00055)
    if field == 'mode' and actual and expected:
        return actual[:2] == expected[:2] and abs(actual[2]-expected[2]) <= .00055
    return actual == expected


def restore_fields(current, original, applied, *, verified=True, owned_only=False):
    """Keep edits made during streaming, and retain obligations for missing displays."""
    fields = {}
    visible = any(row['enabled'] for row in current.values())
    for name,old in original.items():
        present = current.get(name)
        temporary = applied.get(name,{})
        if not present or not output_matches(old,present):
            if old['enabled']:
                fields[name] = known_fields(old)
            continue
        reactivate = (old['enabled'] and not present['enabled'] and
                      (not visible or not temporary.get('enabled',False)))
        selected = {}
        for field in FIELDS:
            value = old.get(field)
            if value is None:
                continue
            if owned_only:
                # Isolation owns its observed delta. Keep settings changed
                # independently while outputs were disabled.
                reenable = reactivate and (field=='enabled' or
                                           field in ('mode','modeId') and present.get('mode') is None)
                if reenable or (field in temporary and not matches(field,value,temporary[field])
                                and matches(field,present.get(field),temporary[field])):
                    selected[field] = value
                continue
            if reactivate or (not matches(field,present.get(field),value) and
                              (not verified or matches(field,present.get(field),temporary.get(field)))):
                selected[field] = value
        if selected:
            fields[name] = selected
    return fields


def recovery_target(current, modes, original, fields):
    target = deepcopy(current)
    pending = missing_active_outputs(current,original)
    for name,settings in fields.items():
        row = target.get(name)
        if row is None or not output_matches(original[name],row):
            pending.add(name)
            continue
        row.update({field:value for field,value in settings.items()
                    if field not in OPTIONAL_FIELDS or current[name].get(field) is not None})
        if row['enabled'] and mode_id(modes[name],row['mode'],preferred=row.get('modeId')) is None:
            pending.add(name)
            row['mode'] = current[name]['mode']
            if mode_id(modes[name],row['mode']) is None:
                row['mode'] = next(iter(modes[name].values()),None)
            if row['mode'] is None:
                row['enabled'] = current[name]['enabled']
        if 'modeId' in row:
            row['modeId'] = mode_id(modes[name],row['mode'],preferred=current[name].get('modeId'))
    if not any(row['enabled'] for row in target.values()):
        raise ValueError('KDE cannot restore the layout with an active output yet.')
    for name,row in target.items():
        if row['mirror'] and (row['mirror'] not in target or not target[row['mirror']]['enabled']):
            if 'mirror' in fields.get(name,{}):
                pending.add(name)
            row['mirror'] = ''
    if pending or current.keys() != original.keys() or any(
            not output_matches(original[name], row) for name, row in current.items() if name in original):
        order_outputs(target,current)
    return target,pending


def verified_layout(observed, target, *, restoring=False, equivalent_modes=False):
    if observed.keys() != target.keys():
        return False
    observed_priority, target_priority = deepcopy(observed), deepcopy(target)
    order_outputs(observed_priority)
    order_outputs(target_priority)
    return all(
        output_matches(expected,observed[name]) and all(
            (observed_priority[name]['priority'] == target_priority[name]['priority'] if field == 'priority'
             else matches(field,observed[name].get(field),expected.get(field)))
            for field in (FIELDS if expected['enabled'] or restoring else ('enabled','mirror'))
            if not (field == 'modeId' and equivalent_modes) and expected.get(field) is not None)
        for name,expected in target.items())


def same_outputs(before, after):
    return before.keys() == after.keys() and all(output_matches(row,after[name]) for name,row in before.items())


def saved_kwin_setups(env):
    """Read KWin's topology history before an output is added or removed.

    EDID-less virtual outputs can reuse an older saved entry despite a fresh
    connector name. Only retain the topology fields that KWin may replay.
    """
    path = Path(env.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'kwinoutputconfig.json'
    try:
        with path.open('rb') as stream:
            data = stream.read(4*1024*1024+1)
        if len(data)>4*1024*1024:
            return []
        sections = {section['name']:section['data'] for section in json.loads(data)}
        outputs = sections['outputs']
        names = {row['uuid']:row['connectorName'] for row in outputs
                 if isinstance(row,dict) and isinstance(row.get('uuid'),str) and isinstance(row.get('connectorName'),str)}
        result = []
        for setup in sections['setups']:
            try:
                rows = {}
                for entry in setup['outputs']:
                    index = entry['outputIndex']
                    if type(index) is not int or not 0<=index<len(outputs):
                        raise ValueError
                    name = outputs[index]['connectorName']
                    position = entry['position']
                    source = entry.get('replicationSource','')
                    if (name in rows or not NAME.fullmatch(name) or source and source not in names
                            or type(entry['enabled']) is not bool or type(entry['priority']) is not int
                            or any(type(position[axis]) is not int for axis in ('x','y'))):
                        raise ValueError
                    rows[name] = dict(enabled=entry['enabled'],position=[position['x'],position['y']],
                                      priority=entry['priority'],mirror=names.get(source,''))
                result.append(rows)
            except (ValueError,TypeError,KeyError,AttributeError):
                continue
        return result
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return []


def saved_setup_matches(setups, observed, *, added=None, previous=None):
    """Recognize a known topology replay, without accepting unrelated edits."""
    if not isinstance(setups,list):
        return False
    for setup in setups:
        if not isinstance(setup,dict):
            continue
        extra = setup.keys()-observed.keys()
        if added:
            if len(extra)!=1 or not next(iter(extra)).startswith('Virtual-'):
                continue
        elif extra:
            continue
        if not observed.keys()<=setup.keys():
            continue
        target = {name:{**setup[name],'mirror':added if setup[name]['mirror'] in extra else setup[name]['mirror']}
                  for name in observed}
        if verified_layout(observed,target) and (previous is None or not verified_layout(previous,target)):
            return True
    return False


def original_is_active(current, original):
    """Compare live output identities and properties, allowing absent inactive outputs."""
    expected = {name:{**original.get(name,row),**{
        field:None for field in OPTIONAL_FIELDS if row.get(field) is None
    }} for name,row in current.items()}
    return (not missing_active_outputs(current,original)
            and all(name in original or not row['enabled'] for name,row in current.items())
            and verified_layout(current,expected,restoring=True,equivalent_modes=True))


def boot_identity():
    try:
        return Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
    except OSError:
        return ''



def compositor_identity(env):
    name = env.get('WAYLAND_DISPLAY')
    runtime = env.get('XDG_RUNTIME_DIR')
    if not name or not runtime:
        return ''
    try:
        info = (Path(runtime)/name).stat()
        return f'{info.st_dev}:{info.st_ino}'
    except OSError:
        return ''

def normalize_legacy(record, current, modes):
    """Match the precision of journals written before exact mode IDs."""
    for section in ('original','planned','applied','restore'):
        for name,row in record.get(section,{}).items():
            live = current.get(name)
            if live is None or not output_matches(record['original'].get(name,{}),live):
                continue
            key = mode_id(modes[name],row.get('mode'),preferred=live.get('modeId'),tolerance=.00055)
            if key is not None:
                row['mode'] = modes[name][key]
            if 'scale' in row and abs(row['scale']-live['scale']) <= .00051:
                row['scale'] = live['scale']


def signature(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()


def valid_snapshot(snapshot):
    if not isinstance(snapshot,dict) or not snapshot:
        return False
    if not all(isinstance(row,dict) and NAME.fullmatch(name) and type(row.get('enabled')) is bool
               and isinstance(row.get('priority'),int) and row.get('rotation') in ROTATION.values()
               and isinstance(row.get('position'),list) and len(row['position']) == 2
               and all(type(value) is int for value in row['position'])
               and type(row.get('scale')) in (int,float) and math.isfinite(row['scale']) and row['scale'] > 0
               and (not row['enabled'] or (isinstance(row.get('mode'),list) and len(row['mode']) == 3
                    and all(type(value) in (int,float) and math.isfinite(value) and value > 0 for value in row['mode'])))
               for name,row in snapshot.items()):
        return False
    return any(row['enabled'] for row in snapshot.values())


def display_log(session, message, data):
    if isinstance(data,dict):
        data = {name:{field:row[field] for field in FIELDS if field in row} for name,row in data.items()}
    print(f'Bazzite Companion streaming display {session} {message} {json.dumps(data,sort_keys=True)}',flush=True)


def _desktop_bounds(state, logical=False):
    active = [row for row in state.values() if row.get('enabled') and not row.get('mirror')]
    if not active:
        return None
    min_x = min_y = float('inf')
    max_x = max_y = float('-inf')
    for row in active:
        x, y = row['position']
        if logical:
            w, h = logical_size(row)
        else:
            mode = row.get('mode')
            if not mode:
                return None
            w, h = mode[:2]
            if row.get('rotation') in ('left', 'right'):
                w, h = h, w
        min_x = min(min_x, x)
        min_y = min(min_y, y)
        max_x = max(max_x, x + w)
        max_y = max(max_y, y + h)
    return (min_x, min_y, max_x, max_y)


def _needs_stream_realign(before, after, virtual_name):
    old_v = before.get(virtual_name)
    new_v = after.get(virtual_name)
    if not old_v or not new_v or not old_v.get('enabled') or not new_v.get('enabled'):
        return True
    if (old_v.get('position') != new_v.get('position')
            or old_v.get('rotation') != new_v.get('rotation')
            or not old_v.get('mode') or not new_v.get('mode')
            or old_v['mode'][:2] != new_v['mode'][:2]
            or not matches('scale', old_v.get('scale'), new_v.get('scale'))):
        return True
    try:
        if _desktop_bounds(before, logical=True) != _desktop_bounds(after, logical=True):
            return True
    except ValueError:
        return True
    return _desktop_bounds(before, logical=False) != _desktop_bounds(after, logical=False)


class Layout:
    """Apply and verify one change, with a durable compare-and-restore journal."""

    def __init__(self, profiles, session):
        self.profiles = profiles
        self.session = session
        self.virtual_socket = None

    def snapshot(self, selected=None, *, inventory=None):
        for env in (selected,) if selected is not None else discovery.discovery_environments():
            if env.get('QT_QPA_PLATFORM') != 'wayland':
                continue
            try:
                result = subprocess.run(['kscreen-doctor','-j'],env=env,capture_output=True,text=True,timeout=4)
                if result.returncode == 0:
                    document = json.loads(result.stdout[result.stdout.index('{'):])
                    state,modes = screen_state(document)
                    if valid_snapshot(state):
                        if inventory is not None:
                            for device in discovery.parse_kscreen_json(result.stdout):
                                key = device['name']
                                if key in state and not key.startswith('Virtual-'):
                                    device['logicalSize'] = state[key].get('logicalSize')
                                    inventory.append(device)
                        return env,state,modes
            except (*LIFECYCLE_ERRORS,KeyError,TypeError,AttributeError):
                continue
        raise ValueError('KDE Wayland display settings are unavailable.')

    def settled(self, env, target=None, *, restoring=False):
        previous = None
        stable = 0
        required = 4 if restoring else 2
        for delay in (0,.12,.24,.42,.65,.65,.65):
            if delay:
                time.sleep(delay)
            try:
                snapshot = self.snapshot(env)
            except ValueError:
                previous,stable = None,0
                continue
            observed = snapshot[1]
            if target is not None and not verified_layout(observed,target,restoring=restoring,equivalent_modes=True):
                previous,stable = None,0
                continue
            stable = stable + 1 if previous is not None and verified_layout(
                observed,previous,restoring=True,equivalent_modes=True) else 1
            if stable >= required:
                return snapshot
            previous = observed
        raise ValueError('KDE did not confirm a stable display layout.')

    def invoke(self, env, argv, lock_fd=None):
        if not argv:
            return
        if self.session() != 'wayland':
            raise ValueError('The KDE Wayland desktop changed during streaming.')
        # An orphaned KScreen request must finish before another process restores.
        inherited = () if lock_fd is None else (lock_fd,)
        result = subprocess.run(['kscreen-doctor',*argv],env=env,capture_output=True,text=True,
                                timeout=8,pass_fds=inherited)
        if result.returncode:
            raise ValueError('KDE rejected the temporary display layout.')

    def saved(self):
        try:
            return self.profiles.load()['profiles']
        except (OSError,ValueError,RuntimeError):
            return {}

    def options(self, *, probe_virtual=False):
        result = {'adaptive':False,'profiles':[]}
        if self.session() != 'wayland':
            return result
        try:
            inventory = []
            env,state,modes = self.snapshot(inventory=inventory) if probe_virtual else self.snapshot()
        except LIFECYCLE_ERRORS:
            return result
        if not any(row['enabled'] for row in state.values()):
            return result
        result['adaptive'] = True
        if probe_virtual:
            result['virtual'] = kwin_virtual.supported(env)
            if result['virtual']:
                result['physical'] = inventory
                try:
                    result['streamingProfiles'] = self.profiles.load().get('streamingProfiles',{})
                except (OSError,ValueError,RuntimeError):
                    result['streamingProfiles'] = {}
        for name,profile in self.saved().items():
            try:
                profile_plan(state,modes,profile,self.profiles.output_positions)
            except ValueError:
                continue
            result['profiles'].append(name)
        return result

    def open_virtual(self, session, dimensions, refresh=60, scale=1, *, custom=None, extend=False):
        with discovery.display_operation_lock() as lock_fd:
            if not journal_path().exists() and self.virtual_socket is not None and not kwin_virtual.alive(self.virtual_socket):
                self.virtual_socket.close()
                self.virtual_socket = None
            if self.session()!='wayland' or journal_path().exists() or self.virtual_socket is not None:
                raise ValueError('Virtual Display requires an idle Plasma Wayland desktop.')
            env,_,_ = self.snapshot()
            _,before,modes = self.settled(env,restoring=True)
            if any(re.fullmatch(r'Virtual-BCM[0-9a-f]{12}',name) for name in before):
                raise ValueError('Waiting for KDE to remove the previous temporary display.')
            if not any(row['enabled'] and not name.startswith('Virtual-') for name,row in before.items()):
                raise ValueError('Keep a physical display active for recovery.')
            label = 'BCM'+uuid.uuid4().hex[:12]
            if custom:
                simulated = dict(enabled=True,priority=len(before)+1,position=[0,0],mode=[*dimensions,refresh],
                                 rotation='none',mirror='',scale=scale)
                streaming_plan(before,modes,custom,self.profiles.output_positions,'Virtual-'+label,simulated)
            setups = saved_kwin_setups(env)
            record = dict(version=4,session=session,boot=boot_identity(),compositor=compositor_identity(env),
                          original=before,planned=before,virtual=label,virtualPhase='creating')
            if custom:
                record['streamingProfile'] = custom
            write_journal(journal_path(),record)
            if access.read(journal_path(),{})!=record:
                raise ValueError('Could not verify the saved streaming display snapshot.')
            self.virtual_socket = kwin_virtual.connect(env)
            _,latest,_ = self.snapshot(env)
            if not verified_layout(latest,before,restoring=True,equivalent_modes=True):
                raise ValueError('The desktop layout changed while preparing Virtual Display. Try again.')
            kwin_virtual.create(self.virtual_socket,label,*dimensions)
            _,after,modes = self.settled(env,restoring=True)
            added = after.keys()-before.keys()
            physical = {k:v for k,v in after.items() if k in before}
            if len(added)!=1 or not same_outputs(before,physical):
                raise ValueError('KDE changed the physical layout. Virtual Display was cancelled.')
            name, = added
            if not name.endswith(label) or not kwin_virtual.alive(self.virtual_socket):
                raise ValueError('KDE did not provide the requested virtual display.')
            if not verified_layout(physical,before,restoring=True,equivalent_modes=True):
                replayed = saved_setup_matches(setups,physical,added=name,previous=before)
                display_log(session,'physical layout before virtual output creation',before)
                display_log(session,'KWin replayed a saved virtual setup' if replayed else 'unexpected physical layout after virtual output creation',physical)
                if not replayed:
                    raise ValueError('KDE changed the physical layout. Virtual Display was cancelled.')
                # The output appeared with the former saved topology. Restore the
                # current physical-only layout while the new output exists.
                record['applied'] = physical
                record['setupAttempted'] = True
                write_journal(journal_path(),record)
                after,modes = self._reconcile_virtual_physical(env,name,after,modes,before,lock_fd)
            row = after[name]
            # KWin can remember the previous virtual mode across different names.
            if name.endswith(label) and row['enabled'] and (tuple(row['mode'][:2])!=dimensions
                    or abs(row['mode'][2]-refresh)>1 or not matches('scale',row['scale'],scale)):
                after = self._virtual_mode(env,name,dimensions,refresh,after,modes,lock_fd,scale)
                row = after[name]
                if not verified_layout({k:v for k,v in after.items() if k!=name},before,
                                       restoring=True,equivalent_modes=True):
                    raise ValueError('KDE changed the physical layout.')
            if (not name.endswith(label) or not row['enabled'] or row['mirror'] or row['hdr'] or row['wcg']
                    or not matches('scale',row['scale'],scale) or row['rotation']!='none' or tuple(row['mode'][:2])!=dimensions
                    or abs(row['mode'][2]-refresh)>1 or not kwin_virtual.alive(self.virtual_socket)):
                raise ValueError('KDE did not provide the requested virtual display.')
            # Use a predictable extension without rewriting the physical layout.
            if extend and row['position']!=extension_position(before):
                target = deepcopy(after)
                target[name]['position'] = extension_position(before)
                _,latest,modes = self.snapshot(env)
                if not verified_layout(latest,after,restoring=True,equivalent_modes=True):
                    raise ValueError('The desktop changed while placing the virtual display.')
                self.invoke(env,changes(latest,target,modes),lock_fd)
                _,after,_ = self.settled(env,target)
                row = after[name]
            record.pop('applied',None)
            record.pop('setupAttempted',None)
            record['virtualPhase'] = 'extended'
            write_journal(journal_path(),record)
            return dict(id=name,label='Virtual Display',mode='%dx%d@%g'%tuple(row['mode']),
                        virtual=True,refresh=row['mode'][2],scale=row['scale'])

    def _reconcile_virtual_physical(self, env, name, state, modes, desired, lock_fd):
        # Re-read immediately before writing. A different topology or another
        # change since KWin's replay belongs to a different display operation.
        _,live,modes = self.snapshot(env)
        if not verified_layout(live,state,restoring=True,equivalent_modes=True):
            raise ValueError('The desktop layout changed during Virtual Display setup. Try again.')
        if not same_outputs(desired,{key:row for key,row in live.items() if key!=name}):
            raise ValueError('The physical display connections changed during Virtual Display setup.')
        target = self._physical_target(live,modes,desired)
        if name is not None:
            # Place our output outside the restored desktop. The stored
            # virtual-inclusive setup may have placed it beside an old layout.
            target[name].update(position=extension_position(desired),priority=999)
            order_outputs(target,live)
        self.invoke(env,changes(live,target,modes),lock_fd)
        _,after,modes = self.settled(env,restoring=True)
        physical = {key:row for key,row in after.items() if key!=name}
        if not verified_layout(physical,desired,restoring=True,equivalent_modes=True):
            raise ValueError('KDE did not restore the current physical layout.')
        return after,modes

    def _physical_target(self, live, modes, desired):
        target = deepcopy(live)
        for name,row in desired.items():
            entry = deepcopy(row)
            if entry['mode'] is not None:
                key = mode_id(modes[name],entry['mode'],preferred=live[name].get('modeId'))
                if key is None:
                    raise ValueError('A physical display mode is no longer available.')
                entry['modeId'] = key
            target[name] = entry
        return target

    def _finish_virtual(self, record, env, current, modes, lock_fd, *, desired=None, reset_attempts=False,
                        reconcile_only=False):
        """Release our output and retain a verified physical-only layout."""
        label = record['virtual']
        generation = [boot_identity(),compositor_identity(env)]
        released_here = self.virtual_socket is not None
        if self.virtual_socket is not None:
            if not self.working_physical(current):
                raise ValueError('Reconnect or enable a physical display before removing the virtual display.')
            if desired is None and record.get('releaseTarget') is not None:
                desired = {name:row for name,row in current.items() if not name.endswith(label)}
            if desired is not None:
                desired = deepcopy(desired)
                for row in desired.values():
                    if row['mirror'] not in desired:
                        row['mirror'] = ''
                # Save the usable layout before removing the output. KWin can
                # replay its older physical-only setup on removal as well.
                record.update(releaseTarget=desired,releaseGeneration=generation,
                              releaseSetups=[setup for setup in saved_kwin_setups(env) if setup.keys()==desired.keys()])
                write_journal(journal_path(),record)
            _,latest,_ = self.snapshot(env)
            if not verified_layout(latest,current,restoring=True,equivalent_modes=True):
                raise ValueError('The desktop layout changed while releasing Virtual Display. Try again.')
            self.release_virtual(env)
            _,current,modes = self.settled(env,restoring=True)
        if any(name.endswith(label) for name in current):
            raise ValueError('Waiting for KDE to remove the virtual display.')
        if not any(row['enabled'] and row.get('mode') and not name.startswith('Virtual-') for name,row in current.items()):
            raise ValueError('Waiting for a working physical display.')
        desired = record.get('releaseTarget') if record.get('releaseGeneration')==generation else None
        if desired and not valid_snapshot(desired):
            raise ValueError('The saved physical display layout is invalid.')
        if desired and not verified_layout(current,desired,restoring=True,equivalent_modes=True):
            if record.get('exclusive') and missing_active_outputs(current,desired):
                raise ValueError('A physical display is unavailable. The saved layout is retained.')
            if same_outputs(desired,current) and (
                    verified_layout(current,record['original'],restoring=True,equivalent_modes=True)
                    or saved_setup_matches(record.get('releaseSetups',[]),current,previous=desired)
                    or record.get('releaseAttempted')):
                if not released_here and not record.get('releaseAttempted') and not reset_attempts:
                    return self._retire('the physical desktop was already active after virtual display removal')
                if reconcile_only:
                    return False
                if record.get('releaseAttempted') and not reset_attempts:
                    # Preserve a later, independently changed physical layout.
                    replay = record['releaseAttempted']
                    unchanged = same_outputs(replay,current) and all(any(matches(field,row.get(field),candidate[name].get(field))
                                        for candidate in (replay,desired))
                                    for name,row in current.items() for field in FIELDS if field!='modeId')
                    if unchanged:
                        raise RecoveryBudgetExhausted('Display recovery stopped after an unverified correction.')
                    return self._retire('the physical layout changed after virtual display removal')
                record['releaseAttempted'] = current
                write_journal(journal_path(),record)
                self._reconcile_virtual_physical(env,None,current,modes,desired,lock_fd)
        return self._retire('the physical layout was verified after virtual display removal')

    def _restore_extended_virtual(self, record, env, lock_fd, *, reset_attempts=False,reconcile_only=False):
        _,current,modes = self.settled(env,restoring=True)
        name = next((name for name in current if name.endswith(record['virtual'])),None)
        physical = {key:row for key,row in current.items() if key!=name}
        desired = None
        if self.virtual_socket is not None:
            if record.get('virtualPhase')=='extended' or 'virtualPhase' not in record:
                desired = physical
            elif record.get('applied') is not None and same_outputs(record['original'],physical):
                # Only the observed KWin replay was ours to undo during setup.
                if verified_layout(physical,record['applied'],restoring=True,equivalent_modes=True):
                    desired = record['original']
            if not self.working_physical(current) and name and (
                    reset_attempts or desired is record['original']) and same_outputs(record['original'],physical):
                if reconcile_only:
                    return False
                if record.get('setupAttempted') and not reset_attempts:
                    raise RecoveryBudgetExhausted('Display recovery stopped after an unverified setup correction.')
                record['setupAttempted'] = True
                write_journal(journal_path(),record)
                current,modes = self._reconcile_virtual_physical(env,name,current,modes,record['original'],lock_fd)
                desired = record['original']
        return self._finish_virtual(record,env,current,modes,lock_fd,desired=desired,reset_attempts=reset_attempts,
                                    reconcile_only=reconcile_only)

    def change_virtual(self, session, display, dimensions=None, refresh=60, scale=1):
        """Resize only our screen, or isolate it after the viewer confirms video."""
        with discovery.display_operation_lock() as lock_fd:
            record = access.read(journal_path(),{})
            name = display['id']
            if (self.session()!='wayland' or record.get('session')!=session or
                    not record.get('virtual') or not name.endswith(record['virtual']) or
                    not kwin_virtual.alive(self.virtual_socket)):
                raise ValueError('The virtual display is no longer available.')
            env,state,modes = self.snapshot()
            if name not in state or not state[name]['enabled']:
                raise ValueError('KDE lost the virtual display.')
            row = state[name]
            physical = {k:v for k,v in state.items() if k!=name}
            if dimensions is None:
                if record.get('exclusive'):
                    return False
                if not original_is_active(physical,record['original']):
                    raise ValueError('The monitor layout changed before capture.')
                custom = record.get('streamingProfile')
                if custom:
                    target = streaming_plan(physical,modes,custom,self.profiles.output_positions,name,row)
                else:
                    target = deepcopy(state)
                    target[name].update(priority=1,position=[0,0])
                    for key in physical:
                        target[key].update(enabled=False,priority=0,mirror='')
                if custom:
                    _,latest,_ = self.snapshot(env)
                    if not verified_layout(latest,state,restoring=True,equivalent_modes=True):
                        raise ValueError('The display layout changed before the profile could be applied.')
                record.update(exclusive=name,planned=target,extended=row,virtualPhase='isolating')
                record.pop('applied',None)
                write_journal(journal_path(),record)
                if access.read(journal_path(),{})!=record:
                    raise ValueError('Could not save monitor recovery data.')
                self.invoke(env,changes(state,target,modes),lock_fd)
                _,after,modes = self.settled(env,target)
                if custom:
                    after = self._align_custom(record,env,name,after,modes,lock_fd)
                record.update(applied=after,virtualPhase='custom' if custom else 'isolated')
                write_journal(journal_path(),record)
                # Sunshine's KWin/PipeWire backend snapshots the output
                # origin and full physical/logical desktop bounds. Reuse its
                # input geometry only if neither can have changed.
                if custom:
                    return not verified_layout(after,state,restoring=True,equivalent_modes=True)
                width,height = after[name]['mode'][:2]
                contained = row['scale']==1 and all(not entry['enabled'] or (entry['mode'] and
                    entry['scale'] == 1 and entry['rotation'] == 'none' and
                    0 <= entry['position'][0] <= width-entry['mode'][0] and
                    0 <= entry['position'][1] <= height-entry['mode'][1])
                    for entry in physical.values())
                return row['position'] != after[name]['position'] or not contained
            custom = record.get('streamingProfile') if record.get('exclusive') else None
            if custom:
                expected = {k:v for k,v in record['applied'].items() if k!=name}
                if not verified_layout(physical,expected,equivalent_modes=True):
                    raise ValueError('The physical layout changed. Reconnect to use the new layout.')
            after = self._virtual_mode(env,name,dimensions,refresh,state,modes,lock_fd,scale)
            if not verified_layout({k:v for k,v in after.items() if k!=name},physical,
                                   restoring=True,equivalent_modes=True):
                raise ValueError('KDE changed the physical layout.')
            if custom:
                _,latest,modes = self.snapshot(env)
                if not verified_layout(latest,after,equivalent_modes=True):
                    raise ValueError('The layout changed during the virtual resize.')
                after = self._align_custom(record,env,name,latest,modes,lock_fd)
                record.update(applied=after)
                write_journal(journal_path(),record)
            row=after[name]
            return dict(display,mode='%dx%d@%g'%tuple(row['mode']),refresh=row['mode'][2],scale=row['scale'])

    def update_virtual_layout(self, session, display, physical_mode, custom=None):
        """Switch physical display layout during an active virtual stream.

        Preserves record['original'] untouched so stream teardown always restores
        the pre-stream physical desktop.
        """
        if physical_mode not in ('keep', 'off', 'custom'):
            raise ValueError('Choose Keep Current Layout, Turn Off or Custom Layout.')
        if physical_mode == 'custom':
            if not isinstance(custom, dict):
                raise ValueError('Choose a valid streaming profile or layout.')
            self.profiles.validate_streaming({'0' * 32: custom})
        with discovery.display_operation_lock() as lock_fd:
            record = access.read(journal_path(), {})
            name = display['id']
            if (self.session() != 'wayland' or record.get('session') != session
                    or not record.get('virtual') or not name.endswith(record['virtual'])
                    or not kwin_virtual.alive(self.virtual_socket)):
                raise ValueError('The virtual display is no longer available.')
            env, state, modes = self.snapshot()
            if name not in state or not state[name]['enabled']:
                raise ValueError('KDE lost the virtual display.')
            original = record.get('original')
            if not isinstance(original, dict) or not original:
                raise ValueError('Original physical layout recovery data is missing.')
            physical = {k: v for k, v in state.items() if k != name}
            if physical_mode == 'off':
                target = deepcopy(state)
                target[name].update(priority=1, position=[0, 0])
                for key in physical:
                    target[key].update(enabled=False, priority=0, mirror='')
            elif physical_mode == 'keep':
                if any(key not in state for key in original):
                    raise ValueError('An original physical monitor is no longer connected.')
                target = deepcopy(state)
                for key, orig in original.items():
                    target[key] = deepcopy(orig)
                phys_priorities = [r['priority'] for r in original.values()
                                   if r.get('enabled') and not r.get('mirror') and r.get('priority')]
                ext_pos = extension_position(original)
                target[name].update(
                    enabled=True,
                    position=ext_pos,
                    priority=(max(phys_priorities) + 1) if phys_priorities else 2,
                    mirror='',
                )
                order_outputs(target)
            else:
                target = streaming_plan(original, modes, custom, self.profiles.output_positions,
                                        name, state[name])
            prev_record = deepcopy(record)
            record['planned'] = target
            record['virtualPhase'] = 'isolating'
            record.pop('applied', None)
            if physical_mode == 'custom':
                record['streamingProfile'] = deepcopy(custom)
                record['exclusive'] = name
            elif physical_mode == 'off':
                record.pop('streamingProfile', None)
                record['exclusive'] = name
            else:
                record.pop('streamingProfile', None)
                record.pop('exclusive', None)
            write_journal(journal_path(), record)
            if access.read(journal_path(), {}) != record:
                raise ValueError('Could not save monitor recovery data.')
            delta = changes(state, target, modes)
            after = state
            if delta:
                try:
                    self.invoke(env, delta, lock_fd)
                    _, after, modes = self.settled(env, target)
                    if physical_mode == 'custom':
                        after = self._align_custom(record, env, name, after, modes, lock_fd)
                except LIFECYCLE_ERRORS:
                    # Best-effort rollback to previous state while preserving original journal.
                    try:
                        _, latest, latest_modes = self.snapshot(env)
                        rollback = changes(latest, state, latest_modes)
                        if rollback:
                            self.invoke(env, rollback, lock_fd)
                            self.settled(env, state)
                    except LIFECYCLE_ERRORS:
                        pass
                    try:
                        write_journal(journal_path(), prev_record)
                    except OSError:
                        pass
                    raise
            if physical_mode in ('off', 'custom'):
                record['applied'] = after
                record['virtualPhase'] = 'custom' if physical_mode == 'custom' else 'isolated'
            else:
                record.pop('applied', None)
                record['virtualPhase'] = 'extended'
            write_journal(journal_path(), record)
            realign = _needs_stream_realign(state, after, name)
            return {
                'realign': realign,
                'physicalMode': physical_mode,
                'virtualPhase': record['virtualPhase'],
            }

    def _align_custom(self, record, env, name, state, modes, lock_fd):
        # Resolve against the immutable reference layout. Only positions may change here.
        plan = streaming_plan(record['original'],modes,record['streamingProfile'],self.profiles.output_positions,
                              name,state[name],observed=state)
        target = {k:dict(row,position=plan[k]['position']) if row['enabled'] else row for k,row in state.items()}
        delta = changes(state,target,modes)
        if not delta:
            return state
        _,latest,_ = self.snapshot(env)
        if not verified_layout(latest,state,restoring=True,equivalent_modes=True):
            raise ValueError('The desktop changed while aligning the virtual display.')
        record.update(applied=state,planned=target,aligning=True)
        write_journal(journal_path(),record)
        if access.read(journal_path(),{})!=record:
            raise ValueError('Could not save monitor recovery data.')
        self.invoke(env,delta,lock_fd)
        _,after,_ = self.settled(env,target)
        record.pop('aligning',None)
        return after

    def _virtual_mode(self, env, name, dimensions, refresh, state, modes, lock_fd, scale=1):
        width,height = dimensions
        prefix = 'output.'+name+'.'
        key = mode_id(modes[name],[width,height,refresh],tolerance=1)
        if not key:
            if len(modes[name])>=32:
                raise ValueError('KDE has reached the temporary resolution limit.')
            self.invoke(env,[prefix+f'addCustomMode.{width}.{height}.{refresh*1000}.reduced'],lock_fd)
            _,state,modes = self.settled(env)
            key = mode_id(modes.get(name,{}),[width,height,refresh],tolerance=1)
        if not key:
            raise ValueError('KDE could not provide this virtual display mode.')
        commands = []
        if state[name]['modeId']!=key:
            commands.append(prefix+'mode.'+key)
        if not matches('scale',state[name]['scale'],scale):
            commands.append(prefix+f'scale.{scale:g}')
        if commands:
            self.invoke(env,commands,lock_fd)
        _,after,_ = self.settled(env)
        row = after.get(name)
        if (not row or not row['enabled'] or tuple(row['mode'][:2])!=dimensions
                or abs(row['mode'][2]-refresh)>1 or not matches('scale',row['scale'],scale)):
            raise ValueError('KDE did not confirm the requested virtual display mode and scale.')
        return after

    def working_physical(self, current):
        original = access.read(journal_path(),{}).get('original',{})
        return any(row['enabled'] and row.get('mode') and not name.startswith('Virtual-') and
                   ((name in original and output_matches(original[name],row)) or row.get('edid'))
                   for name,row in current.items())

    def release_virtual(self, env):
        if self.virtual_socket is None:
            return
        _,current,_ = self.snapshot(env)
        if not self.working_physical(current):
            raise ValueError('Reconnect or enable a physical display before removing the virtual display.')
        self.virtual_socket.close()
        self.virtual_socket = None

    def apply(self, selection, data):
        with discovery.display_operation_lock() as lock_fd:
            return self._apply(selection,data,lock_fd)

    def _apply(self, selection, data, lock_fd):
        if selection == 'current':
            return ''
        if self.session() != 'wayland':
            if selection == 'profile':
                raise ValueError('Saved display profiles require a supported KDE Wayland desktop.')
            return 'Adaptive display changes are unavailable in this session. Using the current configuration.'
        path = journal_path()
        if path.exists():
            if selection == 'adaptive':
                return 'Display recovery is pending. Adaptive Streaming is using the current layout.'
            raise ValueError('Resolve the saved display recovery before streaming with a temporary profile.')
        try:
            env,_,_ = self.snapshot()
            _,before,modes = self.settled(env)
            if not any(row['enabled'] for row in before.values()):
                raise ValueError('KDE did not report an active display.')
        except ValueError:
            if selection == 'profile':
                raise
            return 'KDE display settings are unavailable. Using the current configuration.'
        if selection == 'adaptive':
            target = adaptive_plan(before,modes,client_view(data.get('viewport')))
        else:
            name = data.get('profile')
            profile = self.saved().get(name) if isinstance(name,str) else None
            if profile is None:
                raise ValueError('Select a display profile saved in the Manager.')
            target = profile_plan(before,modes,profile,self.profiles.output_positions)
        argv = changes(before,target,modes)
        if not argv:
            return ''
        session = data.get('_layoutSession') or uuid.uuid4().hex
        record = {'version':4,'session':session,'boot':boot_identity(),'compositor':compositor_identity(env),
                  'original':before,'planned':target}
        write_journal(path,record)
        if access.read(path,{}) != record:
            raise ValueError('Could not verify the saved streaming display snapshot.')
        display_log(session,'original layout saved',before)
        display_log(session,'applying temporary display changes',argv)
        self.invoke(env,argv,lock_fd)
        _,observed,_ = self.settled(env,target)
        record['applied'] = observed
        write_journal(path,record)
        return ''

    def restore(self, release_capture=lambda: None, *, reconcile_only=False):
        with discovery.display_operation_lock() as lock_fd:
            return self._restore(release_capture,lock_fd,reconcile_only=reconcile_only)

    def retry_restore(self, release_capture=lambda: None):
        with discovery.display_operation_lock() as lock_fd:
            return self._restore(release_capture,lock_fd,reset_attempts=True)

    def _retire(self, message):
        path = journal_path()
        if not path.exists():
            return False
        path.unlink()
        sync_journal_directory(path)
        print('Bazzite Companion display recovery: '+message,flush=True)
        return True

    def keep_current(self, capture_idle):
        with discovery.display_operation_lock():
            capture_idle()
            if self.session() != 'wayland':
                raise ValueError('Open a KDE Wayland desktop to verify the current layout.')
            env,_,_ = self.snapshot()
            self.release_virtual(env)
            _,current,_ = self.settled(env,restoring=True)
            if any(re.fullmatch(r'Virtual-BCM[0-9a-f]{12}',name) for name in current):
                raise ValueError('Waiting for KDE to remove the virtual display.')
            return self._retire('current layout accepted')

    def select_physical(self, name, physical_names, capture_idle):
        """Switch a physical output while preserving a recoverable original layout."""
        with discovery.display_operation_lock() as lock_fd:
            capture_idle()
            path = journal_path()
            if path.exists() or self.session() != 'wayland':
                raise ValueError('Resolve display recovery and open KDE Wayland before switching displays.')
            env,_,_ = self.snapshot()
            _,before,modes = self.settled(env)
            if name not in before or name not in physical_names or any(
                    row['enabled'] and output not in physical_names for output,row in before.items()):
                raise ValueError('The selected physical layout cannot be addressed safely.')
            if not any(row['enabled'] for row in before.values()):
                raise ValueError('KDE did not report an active display.')
            staged = deepcopy(before)
            selected = staged[name]
            if not selected['enabled']:
                edges=[]
                for row in before.values():
                    if row['enabled'] and row['mode']:
                        width=row['mode'][1 if row['rotation'] in ('left','right') else 0]
                        edges.append(row['position'][0]+math.ceil(width/row['scale']))
                selected.update(enabled=True,mirror='',position=[max(edges,default=0),0])
            if not selected['mode']:
                if not modes[name]:
                    raise ValueError('The selected display has no usable mode.')
                selected['modeId'],selected['mode'] = next(iter(modes[name].items()))
            order_outputs(staged,before)
            target = deepcopy(staged)
            target[name].update(priority=1,position=[0,0],mirror='')
            for other in physical_names-{name}:
                if other in target:
                    target[other].update(enabled=False,priority=0,mirror='')
            argv = changes(before,staged,modes)
            if not argv and verified_layout(before,target,equivalent_modes=True):
                return
            record = {'version':4,'session':uuid.uuid4().hex,'boot':boot_identity(),
                      'compositor':compositor_identity(env),'original':before,'planned':staged}
            write_journal(path,record)
            if access.read(path,{})!=record:
                raise ValueError('Could not verify the saved display snapshot.')
            try:
                self.invoke(env,argv,lock_fd)
                _,current,modes = self.settled(env,staged)
                if not current[name]['enabled'] or not current[name]['mode']:
                    raise ValueError('KDE did not activate the selected display.')
                record['planned']=target
                write_journal(path,record)
                self.invoke(env,changes(current,target,modes),lock_fd)
                self.settled(env,target)
                self._retire('user-selected physical display verified')
            except LIFECYCLE_ERRORS as error:
                if not self._restore(capture_idle,lock_fd,reset_attempts=True):
                    raise ValueError('Display selection failed. The original layout is saved for recovery.') from error
                raise ValueError('Display selection failed. The previous working layout was restored.') from error

    def apply_profile(self, profile, positions, capture_idle):
        with discovery.display_operation_lock() as lock_fd:
            capture_idle()
            if self.session() != 'wayland':
                raise ValueError('Open a KDE Wayland desktop to apply this profile.')
            env,_,_ = self.snapshot()
            self.release_virtual(env)
            _,before,modes = self.settled(env)
            target = profile_plan(before,modes,profile,positions,legacy_ids=True)
            legacy_ids = any(str(settings.get('mode','')).isdecimal() for settings in profile['outputs'].values())
            changed = not verified_layout(before,target,equivalent_modes=not legacy_ids)
            observed = before
            if changed:
                self.invoke(env,changes(before,target,modes),lock_fd)
                _,observed,_ = self.settled(env,target)
            record = access.read(journal_path(),{}) if any(
                re.fullmatch(r'Virtual-BCM[0-9a-f]{12}',name) for name in observed) else {}
            label = record.get('virtual')
            if label and any(name.endswith(label) for name in observed):
                physical = {name:row for name,row in observed.items() if not name.endswith(label)}
                if not self.working_physical(physical):
                    raise ValueError('Keep a physical display active for recovery.')
                record.update(virtualPhase='extended',releaseTarget=physical,
                              releaseGeneration=[boot_identity(),compositor_identity(env)])
                record.pop('releaseAttempted',None)
                write_journal(journal_path(),record)
                return changed
            self._retire('user-selected display profile verified')
            return changed

    def _restore(self, release_capture, lock_fd, *, reset_attempts=False, reconcile_only=False):
        path = journal_path()
        if not path.exists():
            return True
        release_capture()
        if self.session() != 'wayland':
            return False
        record = access.read(path,{})
        if record.get('version') not in (1,2,3,4) or not valid_snapshot(record.get('original')):
            raise ValueError('The saved display recovery data is invalid.')
        session = record.get('session','previous-version')
        env,_,_ = self.snapshot()
        if record.get('virtual'):
            if not isinstance(record['virtual'],str) or not re.fullmatch(r'BCM[0-9a-f]{12}',record['virtual']):
                raise ValueError('Invalid virtual display recovery record.')
            if not record.get('exclusive'):
                return self._restore_extended_virtual(record,env,lock_fd,reset_attempts=reset_attempts,reconcile_only=reconcile_only)
            _,current,modes = self.settled(env,restoring=True)
        else:
            _,current,modes = self.settled(env)
        exclusive = record.get('exclusive')
        if exclusive and (not isinstance(exclusive,str) or not record.get('virtual') or
                          not exclusive.endswith(record['virtual']) or not valid_snapshot(record.get('planned'))):
            raise ValueError('Invalid exclusive display recovery record.')
        if (record.get('virtual') and not (exclusive in current and self.virtual_socket is not None)
                and any(name.endswith(record['virtual']) for name in current)):
            raise ValueError('Waiting for KDE to remove the virtual display.')
        if record['version'] < 3:
            normalize_legacy(record,current,modes)
        original = record['original']
        generation = [boot_identity(),compositor_identity(env)]
        if exclusive and record.get('releaseTarget') and record.get('releaseGeneration')==generation:
            return self._finish_virtual(record,env,current,modes,lock_fd,reset_attempts=reset_attempts,
                                        reconcile_only=reconcile_only)
        if (exclusive and record.get('virtualPhase')=='isolated' and self.virtual_socket is not None
                and exclusive in current and record.get('applied') and 'restore' not in record):
            physical = {name:row for name,row in current.items() if name!=exclusive}
            if same_outputs(original,physical) and self.working_physical(physical):
                # All physical outputs were verified disabled at isolation.
                # A subsequent enabled physical layout belongs to KDE/user.
                return self._finish_virtual(record,env,current,modes,lock_fd,desired=physical,
                                            reset_attempts=reset_attempts,reconcile_only=reconcile_only)
        if original_is_active(current,original):
            if self.virtual_socket is not None:
                self.release_virtual(env)
                _,current,_ = self.settled(env,restoring=True)
                if not original_is_active(current,original):
                    raise ValueError('Waiting for KDE to verify the layout after virtual display removal.')
            return self._retire('the original layout was already active')
        boot = boot_identity()
        compositor = compositor_identity(env)
        restarted = bool((boot and record.get('boot') != boot) or
                         (compositor and record.get('compositor') and record['compositor'] != compositor))
        if (exclusive and not record.get('streamingProfile') and restarted and exclusive not in current and self.working_physical(current)
                and not missing_active_outputs(current,original)
                and all(current[name]['enabled'] for name,row in original.items() if row['enabled'])):
            # KWin restored visible physical outputs on the new login. Keep
            # the user/compositor's current modes and layout.
            return self._retire('the physical desktop was already restored on the new login')
        if reconcile_only:
            return False
        if reset_attempts:
            record['attempts'] = {}
            write_journal(path,record)
        if restarted and not reset_attempts:
            missing = missing_active_outputs(current,original)
            unexpected = {name for name,row in current.items() if row['enabled'] and
                          (name not in original or not output_matches(original[name],row))}
            if missing or unexpected:
                raise ValueError('The original display topology is unavailable. The saved layout is retained.')
        fields = record.get('restore')
        generation = [boot,compositor]
        new_recovery_session = restarted and record.get('recoveryGeneration') != generation
        if new_recovery_session:
            # KWin may load a different geometry on a new boot. The durable
            # original is the user's intent until an explicit, verified profile
            # change supersedes it. Start one bounded budget per boot.
            record.update(recoveryGeneration=generation,attempts={})
        if fields is None or new_recovery_session or reset_attempts or exclusive:
            if exclusive:
                applied = record.get('applied') or record.get('planned',{})
                if record.get('aligning'):
                    # The last position delta may have reached KWin before a crash.
                    applied = deepcopy(applied)
                    for key,row in applied.items():
                        point = record['planned'][key]['position']
                        if current.get(key,{}).get('position')==point:
                            row['position'] = point
                fields = restore_fields(current,original,applied,verified=True,owned_only=True)
            elif restarted or reset_attempts:
                fields = {name:known_fields(row) for name,row in original.items()
                          if row['enabled'] or (name in current and output_matches(row,current[name]))}
            else:
                fields = restore_fields(current,original,record.get('applied') or record.get('planned',{}),
                                        verified='applied' in record)
            record['restore'] = fields
            write_journal(path,record)
            display_log(session,'restoring display properties after capture shutdown',fields)
        missing = missing_active_outputs(current,original) - fields.keys()
        if missing:
            fields.update({name:known_fields(original[name]) for name in missing})
            write_journal(path,record)
        target,pending = recovery_target(current,modes,original,fields)
        if exclusive in current and self.virtual_socket is not None:
            index = 1
            for key in sorted(original,key=lambda k:original[k]['priority']):
                if key in target and target[key]['enabled']:
                    target[key]['priority'] = index
                    index += 1
            target[exclusive].update(priority=index,position=record['extended']['position'])
        argv = changes(current,target,modes)
        if argv:
            # Kernel hotplug events can be consequences of our own modeset.
            # Persist the budget before invoking KDE and never replay an
            # identical correction against the same physical topology.
            topology = signature({name:[
                row.get('edid'),row.get('identity'),sorted({tuple(mode) for mode in modes[name].values()})
            ] for name,row in current.items()})
            attempted = record.setdefault('attempts',{})
            actions = attempted.setdefault(topology,[])
            # A new enumeration must not reset the correction budget for the same timings.
            correction = signature([arg if '.mode.' not in arg else
                                    [arg.split('.')[1], target[arg.split('.')[1]]['mode']] for arg in argv])
            if correction in actions or signature(argv) in actions or len(actions) >= 2 or len(attempted) > 4:
                raise RecoveryBudgetExhausted('Display recovery stopped after repeated or unstable changes. The original layout is saved.')
            actions.append(correction)
            write_journal(path,record)
            display_log(session,'applying display recovery delta',argv)
            self.invoke(env,argv,lock_fd)
        _,observed,_ = self.settled(env,target,restoring=True)
        if not verified_layout(observed,target,restoring=True,equivalent_modes=True):
            raise ValueError('KDE did not confirm the requested display properties.')
        if pending:
            remaining = {}
            for name, restore in fields.items():
                actual = observed.get(name)
                if name in pending or not actual:
                    remaining[name] = restore
                    continue
                unmet = {field:value for field,value in restore.items() if not matches(field,actual.get(field),value)}
                if unmet:
                    remaining[name] = unmet
            if remaining != fields:
                record['restore'] = remaining
                write_journal(path,record)
                display_log(session,'verified the available displays and kept pending properties',remaining)
            if self.virtual_socket is not None and self.working_physical(observed):
                self.release_virtual(env)
                self.settled(env,restoring=True)
            raise ValueError('A saved display or mode is unavailable. Available physical displays were recovered; the snapshot is retained.')
        # Enabling an output may make its HDR/VRR controls visible again.
        # Keep the transaction until those newly readable properties agree.
        if any(field in OPTIONAL_FIELDS and name in observed and observed[name].get(field) is not None
               and not matches(field,observed[name][field],value)
               for name,restore in fields.items() for field,value in restore.items()):
            raise ValueError('Newly available display settings need another verification pass.')
        if exclusive:
            desired = {name:row for name,row in observed.items() if name!=exclusive}
            return self._finish_virtual(record,env,observed,modes,lock_fd,desired=desired,reset_attempts=reset_attempts)
        self._retire('saved display properties verified')
        display_log(session,'KDE configuration verified (physical signal not tested)',observed)
        return True
