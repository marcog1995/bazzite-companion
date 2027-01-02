"""KScreen layout calculations, differences and recovery plans."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import re
import display_discovery as discovery

ROTATION = {1:'none',2:'left',4:'inverted',8:'right',16:'flipped',32:'flipped90',64:'flipped180',128:'flipped270'}
FIELDS = ('enabled','mode','modeId','position','scale','rotation','priority','mirror','hdr','wcg','vrr',
          'overscan','rgb','sdr','maxBpc','iccHash')
OPTIONAL_FIELDS = {'hdr','wcg','vrr','overscan','rgb','sdr'}
NAME = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,60}')
def signature(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()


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
            if settings['enabled'] is False:
                continue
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
        # Older profiles captured automatic VRR even for mirror followers
        # where KScreen no longer advertises a policy. Preserve the saved value.
        vrr = settings.get('vrr')
        legacy_mirror = settings.get('mirror') and vrr == 'automatic' and row.get('vrr') is None
        if not legacy_mirror and vrr in ('never', 'always', 'automatic'):
            row['vrr'] = ('never', 'always', 'automatic').index(vrr)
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
            raise ValueError(f'Saved monitor {key} is missing or has changed. Edit the streaming profile.')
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
