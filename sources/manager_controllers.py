"""Controller mappings and synchronization between controller types."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
import uuid
from collections import Counter
from itertools import combinations

import config_transaction
import manager_actions
import manager_core as core
import release_manager

CONTROLLER_LABELS = {'steam':'Steam Controller','dualsense':'DualSense',
                     'dualshock4':'DualShock 4','xbox':'Xbox'}


def preferred_controller():
    try:
        if core.PREFERRED_CONTROLLER_FILE.is_symlink():
            return 'steam'
        doc=json.loads(core.PREFERRED_CONTROLLER_FILE.read_text(encoding='utf-8'))
        kind=doc.get('preferred_controller') if isinstance(doc,dict) else None
        return kind if kind in core.CONTROLLER_KINDS else 'steam'
    except (OSError,ValueError,TypeError):
        return 'steam'


def controller_order():
    selected=preferred_controller()
    return [selected,*[kind for kind in core.CONTROLLER_KINDS if kind!=selected]]


@core.controller_config_lock()
def set_preferred_controller(kind):
    if kind not in core.CONTROLLER_KINDS or not isinstance(kind,str):
        raise ValueError('Choose a supported preferred controller')
    core.CONF.mkdir(mode=0o700,parents=True,exist_ok=True)
    if core.PREFERRED_CONTROLLER_FILE.is_symlink():
        raise ValueError('Preferences path must not be a symbolic link')
    # Preserve any future non-controller settings in the same file.
    try:
        current=json.loads(core.PREFERRED_CONTROLLER_FILE.read_text(encoding='utf-8'))
        if not isinstance(current,dict):
            current={}
    except (OSError,ValueError,TypeError):
        current={}
    current['preferred_controller']=kind
    fd,temporary=tempfile.mkstemp(prefix='.preferences-',dir=core.CONF)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            json.dump(current,stream,indent=2,ensure_ascii=False)
            stream.write('\n')
        os.chmod(temporary,0o600)
        os.replace(temporary,core.PREFERRED_CONTROLLER_FILE)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {'preferredController':kind,'controllerOrder':controller_order(),
            'message':'Preferred controller updated.'}


def validate_name(value):
    if not isinstance(value,str) or len(value)>100 or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError('Controller name must be at most 100 printable characters.')


def validate_timing(binding):
    for field, low, high in (('hold_ms',100,15000),('cooldown_ms',0,60000)):
        if field in binding and (type(binding[field]) is not int or not low <= binding[field] <= high):
            raise ValueError('Invalid controller timing')


LEGACY_DESKTOP_MODE_NAMES = frozenset({'switch to plasma', 'switch to kde plasma'})
LEGACY_DESKTOP_MODE_ACTIONS = frozenset({'target:builtin:PlasmaDesktop', 'session-plasma', 'desktop-mode'})


def normalize_legacy_binding_name(name, action):
    """Normalize obsolete default shortcut names while preserving custom user labels."""
    if isinstance(name, str) and name.strip().lower() in LEGACY_DESKTOP_MODE_NAMES:
        canonical = manager_actions.normalize_alias_action(action)
        if action in LEGACY_DESKTOP_MODE_ACTIONS or canonical in LEGACY_DESKTOP_MODE_ACTIONS:
            return 'Switch to Desktop Mode'
    return name


def controller_bindings(which):
    path,fallback,_,_=core.controller_path(which)
    doc=json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
    bindings=doc['bindings'] if which=='steam' else doc['profiles'][which]
    for binding in bindings:
        validate_timing(binding)
        binding['action']=manager_actions.normalize_alias_action(binding.get('action'))
        if 'name' in binding:
            binding['name']=normalize_legacy_binding_name(binding.get('name'),binding['action'])
    return bindings


def controller_sync_preference():
    import remote_access
    try:
        return remote_access.read(core.CONF/'remote-controller-preference.json',{}).get('sync') is not False
    except (ValueError,OSError):
        return True


def save_controller_sync_preference(enabled):
    import remote_access
    path = core.CONF/'remote-controller-preference.json'
    remote_access.write(path,{'sync':enabled})


def get_controller(which):
    path,_,service,reader=core.controller_path(which)
    return {'which':which,'bindings':controller_bindings(which),'buttons':(list(core.CONTROLLER.STEAM_BUTTONS) if which=='steam' else list(core.CONTROLLER.GENERIC_BUTTONS)),
            'actions':manager_actions.selectable_actions(),'syncControllers':controller_sync_preference(),
            'installed':path.exists(),'reader':reader.is_file(),'service':service}


@core.controller_config_lock()
def save_controller(which,bindings,new_action=None,sync=False,restart_reader=True):
    path,fallback,service,reader=core.controller_path(which)
    doc=json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
    if not isinstance(bindings,list) or len(bindings)>80:
        raise ValueError('Invalid number of bindings (maximum 80)')
    eligible=manager_actions.aliased_target_ids()
    for b in bindings:
        if isinstance(b,dict):
            validate_name(b.get('name',''))
            validate_timing(b)
        if not isinstance(b,dict) or b.get('action') not in eligible:
            raise ValueError('Assign an action with an alias in Aliases & SSH before saving controller mappings')
    if new_action:
        slug=str(new_action.get('slug','')).strip()
        filename=str(new_action.get('script','')).strip()
        if not re.fullmatch(r'[a-z][a-z0-9-]{1,40}',slug):
            raise ValueError('Invalid action name')
        key='user-'+slug
        if key in doc['actions']:
            raise ValueError('Action already exists')
        if not filename or '/' in filename or filename.startswith('.'):
            raise ValueError('Select an imported executable filename')
        target=core.CUSTOM_BIN/filename
        if target.is_symlink() or not target.is_file() or not os.access(target,os.X_OK):
            raise ValueError('Script must exist and be executable in the actions directory')
        if target.resolve().parent != core.CUSTOM_BIN.resolve():
            raise ValueError('Script is outside the actions directory')
        manager_actions.register_custom_action(slug,filename)
        doc['actions'][key]=[str(target)]
    for b in bindings:
        act=str(b.get('action','')) if isinstance(b,dict) else ''
        if act in doc['actions']:
            continue
        cmd=manager_actions.action_command(act)
        if cmd is None:
            raise ValueError('Action not available: '+act)
        # Only exact whitelisted scripts, never a shell command from input.
        doc['actions'][act]=cmd
    bindings=retain_remote_controller_ids(which, bindings)
    if which=='steam':
        doc['bindings']=bindings
    else:
        doc['profiles'][which]=bindings
    core.CONTROLLER.validate_basic(doc,which)
    if reader.is_file():
        core.CONTROLLER.validate_with_reader(doc,which,reader)
    original=path.read_bytes() if path.is_file() else None
    backup=core.backup_atomic(path,doc)
    if not restart_reader:
        return {'message':'Controller bindings saved; reader refresh pending.','backup':backup}
    if reader.is_file() and core.status(service)=='active':
        out=core.script_check(['systemctl','--user','restart',service],12)
        if out['code']:
            # Restore the exact prior configuration if restarting the reader fails.
            if original is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(original)
                path.chmod(0o600)
            core.script_check(['systemctl','--user','restart',service],10)
            raise ValueError('Reader restart failed; previous configuration restored. '+out['output'])
        return {'message':'Controller bindings saved and reader restarted.','backup':backup}
    return {'message':'Controller bindings saved; they will take effect on reader start or installation.','backup':backup}


# Shared logical actions, device-specific physical buttons. No device IDs are
# persisted. Synchronization is opt-in per save and is validated before writes.
SYNC_BUTTON_CANDIDATES = {
    'steam': [
        ('VIEW','A'), ('VIEW','B'), ('VIEW','X'), ('VIEW','Y'),
        ('L4','A'), ('R4','A'), ('L5','B'), ('R5','B'),
        ('VIEW','LB'), ('VIEW','RB'), ('MENU','LB'), ('MENU','RB'),
        ('VIEW','LT'), ('VIEW','RT'), ('VIEW','L3'), ('VIEW','R3'),
        ('VIEW','DPAD_UP'), ('VIEW','DPAD_DOWN'),
        ('L4','L5','VIEW'), ('R4','R5','VIEW'),
    ],
    'dualsense': [
        ('MOD','L1'), ('MOD','R1'), ('MOD','L2'), ('MOD','R2'),
        ('MOD','A'), ('MOD','B'), ('MOD','X'), ('MOD','Y'),
        ('MOD','DPAD_UP'), ('MOD','DPAD_DOWN'),
        ('MOD','DPAD_LEFT'), ('MOD','DPAD_RIGHT'),
        ('MOD','L1','L2'), ('MOD','R1','R2'),
        ('MOD','L1','R1'), ('MOD','L2','R2'),
    ],
        'dualshock4': [
        ('MOD','L1'), ('MOD','R1'), ('MOD','L2'), ('MOD','R2'),
        ('MOD','A'), ('MOD','B'), ('MOD','X'), ('MOD','Y'),
        ('MOD','DPAD_UP'), ('MOD','DPAD_DOWN'),
        ('MOD','DPAD_LEFT'), ('MOD','DPAD_RIGHT'),
        ('MOD','L1','R1'), ('MOD','L2','R2'),
    ],
    'xbox': [
        ('MOD','L1'), ('MOD','R1'), ('MOD','L2'), ('MOD','R2'),
        ('MOD','A'), ('MOD','B'), ('MOD','X'), ('MOD','Y'),
        ('MOD','DPAD_UP'), ('MOD','DPAD_DOWN'),
        ('MOD','DPAD_LEFT'), ('MOD','DPAD_RIGHT'),
        ('MOD','L1','L2'), ('MOD','R1','R2'),
        ('MOD','L1','R1'), ('MOD','L2','R2'),
    ],
}


def _chord(binding):
    return frozenset(binding['buttons'])


def _translate_chord(buttons, source, target):
    """Preserve real button equivalents; never invent a rear-button equivalent."""
    if source == 'steam' and target != 'steam':
        mapping = {'VIEW':'MOD', 'MENU':'MENU', 'LB':'L1', 'RB':'R1', 'LT':'L2', 'RT':'R2'}
        if any(k in {'L4','L5','R4','R5','QAM'} for k in buttons):
            return None
    elif source != 'steam' and target == 'steam':
        mapping = {'MOD':'VIEW', 'MENU':'MENU', 'L1':'LB', 'R1':'RB', 'L2':'LT', 'R2':'RT'}
    else:
        mapping = {}
    result = [mapping.get(k,k) for k in buttons]
    allowed = set(core.CONTROLLER.STEAM_BUTTONS if target == 'steam' else core.CONTROLLER.GENERIC_BUTTONS)
    if len(result) not in (2,3) or len(set(result)) != len(result) or not set(result) <= allowed:
        return None
    return result


def _match_source_rows(before, after, kind):
    """Associate edited bindings before comparing actions or button counts.

    Stable sync_id is preferred. Fresh configurations also work using
    action+chord, action occurrence, chord and finally unchanged row order.
    """
    assigned = {}
    old_free = set(range(len(before)))
    for heuristic, matches in enumerate((
        lambda new,old: new.get('remote_id') and new['remote_id'] == remote_controller_id(kind,old),
        lambda new,old: new.get('sync_id') and new.get('sync_id') == old.get('sync_id'),
        lambda new,old: new['action'] == old['action'] and _chord(new)==_chord(old),
        lambda new,old: new['action'] == old['action'],
        lambda new,old: _chord(new)==_chord(old),
    )):
        for index,row in enumerate(after):
            if index in assigned or (heuristic >= 2 and row.get('remote_id')):
                continue
            selected = next((j for j in sorted(old_free) if matches(row,before[j])),None)
            if selected is not None:
                assigned[index]=selected
                old_free.remove(selected)
    # A renamed action with edited buttons still corresponds to the same
    # existing row if its position has not been repurposed.
    if len(after)==len(before):
        for index in range(len(after)):
            if index not in assigned and index in old_free and not after[index].get('remote_id'):
                assigned[index]=index
                old_free.remove(index)
    return assigned, old_free


def remote_controller_id(kind, row):
    identity = row.get('remote_id') or row.get('sync_id')
    if isinstance(identity, str) and re.fullmatch(r'[0-9a-f]{32}', identity):
        return identity
    return hashlib.sha256((kind + ':' + '+'.join(sorted(row['buttons']))).encode()).hexdigest()[:32]


def retain_remote_controller_ids(kind, rows):
    """Preserve Remote identities when older editors submit mapping fields only."""
    import remote_access
    try:
        remote_enabled = any(config.get('enabled') for config in remote_access.connections().values())
    except (OSError,ValueError):
        remote_enabled = False
    if not remote_enabled and not any('remote_id' in row for row in rows):
        return rows
    previous = controller_bindings(kind)
    matches, _ = _match_source_rows(previous, rows, kind)
    retained = []
    ids = [row['remote_id'] for row in rows if 'remote_id' in row]
    if any(not isinstance(key,str) or not re.fullmatch(r'[0-9a-f]{32}',key) for key in ids) or len(set(ids))!=len(ids):
        raise ValueError('Invalid or duplicate Remote controller identity')
    used = set(ids)
    for index, row in enumerate(rows):
        if 'remote_id' not in row:
            key = remote_controller_id(kind, previous[matches[index]]) if index in matches else uuid.uuid4().hex
            if key in used:
                key = uuid.uuid4().hex
            used.add(key)
            row = {**row, 'remote_id': key}
        retained.append(row)
    return retained


def _controller_doc_with_bindings(kind, rows):
    path,fallback,_,reader=core.controller_path(kind)
    doc=json.loads((path if path.exists() else fallback).read_text(encoding='utf-8'))
    for row in rows:
        action=row['action']
        if action not in doc['actions']:
            command=manager_actions.action_command(action)
            if command is None:
                raise ValueError('Unknown action: '+action)
            doc['actions'][action]=command
    if kind=='steam':
        doc['bindings']=rows
    else:
        doc['profiles'][kind]=rows
    core.CONTROLLER.validate_basic(doc,kind)
    if reader.is_file():
        core.CONTROLLER.validate_with_reader(doc,kind,reader)
    return doc


def _choose_synced_buttons(kind, rows, candidate, intended=None, existing=None):
    """Use identical physical buttons if available, otherwise a safe free chord.

    Existing assigned buttons are preferred to a random fallback whenever an
    edit cannot be translated exactly (for example Steam rear paddles).
    """
    occupied={_chord(b) for b in rows}
    available=set(core.CONTROLLER.STEAM_BUTTONS if kind=='steam' else core.CONTROLLER.GENERIC_BUTTONS)
    options=[]
    for proposal in (intended,existing):
        if proposal and len(proposal) in (2,3) and len(proposal)==len(set(proposal)) and set(proposal)<=available:
            if _chord({'buttons':proposal}) not in occupied:
                options.append(list(proposal))
    # Favor useful, comfortable chords before exhaustive fallback choices.
    options.extend([list(c) for c in SYNC_BUTTON_CANDIDATES[kind]])
    remaining=[list(c) for size in (2,3) for c in combinations(sorted(available),size)]
    remaining.sort(key=lambda c:(int(kind=='steam' and 'QAM' in c),
                                 -len(set(c)&set(intended or ())),
                                 abs(len(c)-len(intended or c)),c))
    options.extend(remaining)
    tried=set()
    for option in options:
        key=frozenset(option)
        if key in tried or key in occupied:
            continue
        tried.add(key)
        proposed=rows+[dict(candidate,buttons=option)]
        try:
            _controller_doc_with_bindings(kind,proposed)
        except (ValueError,TypeError):
            continue
        return option
    raise ValueError('No safe, conflict-free button combination available on '+kind+
                     ' for '+str(candidate['action']))


def sync_controller_plan(which, bindings):
    """Synchronize every mapping edit, not only additions and removals.

    Action, name, hold time, cooldown and enabled state are logical properties.
    Physical buttons are translated only when possible and never collide.
    A sync_id tracks mapping identity even if action and chord both change.
    """
    if which not in SYNC_BUTTON_CANDIDATES or not isinstance(bindings,list):
        raise ValueError('Unknown controller or invalid bindings')
    previous=controller_bindings(which)
    # Validate BEFORE planning or touching installed JSON files.
    _controller_doc_with_bindings(which,bindings)
    match,deleted=_match_source_rows(previous,bindings,which)
    new_source=copy.deepcopy(bindings)
    used_ids=set()
    for new_index,row in enumerate(new_source):
        old_index=match.get(new_index)
        if old_index is not None and previous[old_index].get('sync_id'):
            row['sync_id']=previous[old_index]['sync_id']
        else:
            row['sync_id']=row.get('sync_id') or uuid.uuid4().hex
        if row['sync_id'] in used_ids:
            raise ValueError('Duplicate synchronized mapping identity')
        used_ids.add(row['sync_id'])
    # Identify existing target bindings BEFORE modifying any actions.
    changes={}
    added=Counter(new_source[i]['action'] for i in range(len(new_source)) if i not in match)
    removed=Counter(previous[i]['action'] for i in deleted)
    for target in SYNC_BUTTON_CANDIDATES:
        if target==which:
            continue
        old_target=controller_bindings(target)
        target_rows=copy.deepcopy(old_target)
        paired={}
        consumed=set()
        for old_index,old_binding in enumerate(previous):
            uid=old_binding.get('sync_id')
            target_index=next((j for j,item in enumerate(old_target)
                               if j not in consumed and uid and item.get('sync_id')==uid),None)
            if target_index is None:
                # Work with profiles created before stable IDs: pair by the
                # occurrence of the SAME old action, never by current chord.
                peers=[j for j,b in enumerate(old_target) if b['action']==old_binding['action']
                       and j not in consumed]
                target_index=peers[0] if peers else None
            if target_index is not None:
                consumed.add(target_index)
                paired[old_index]=target_index
        # Rebuild in place so an edited mapping retains its relative order.
        remove_target={paired[i] for i in deleted if i in paired}
        target_rows=[b for i,b in enumerate(target_rows) if i not in remove_target]
        for new_index,source in enumerate(new_source):
            old_index=match.get(new_index)
            prior=previous[old_index] if old_index is not None else None
            old_target_index=paired.get(old_index)
            # target_rows can shift after deletions: locate the exact original
            # item by identity of its original list position.
            prior_dest=old_target[old_target_index] if old_target_index is not None else None
            current_idx=next((i for i,row in enumerate(target_rows)
                              if row is not None and prior_dest is not None and
                              row == prior_dest),None)
            if current_idx is None and prior_dest is not None:
                # A previously edited entry may differ by value. The unique
                # stable identity is the strongest fallback.
                current_idx=next((i for i,row in enumerate(target_rows)
                                  if row.get('sync_id') and row.get('sync_id')==prior_dest.get('sync_id')),None)
            new_dest=copy.deepcopy(prior_dest) if current_idx is not None else {}
            new_dest.update({k:copy.deepcopy(source[k]) for k in
                             ('sync_id','name','action','hold_ms','cooldown_ms','enabled') if k in source})
            if current_idx is not None:
                target_rows.pop(current_idx)
            edited_buttons = prior is None or _chord(prior) != _chord(source)
            intended=_translate_chord(source['buttons'],which,target) if edited_buttons else None
            existing=prior_dest['buttons'] if prior_dest is not None else None
            if current_idx is not None and not edited_buttons:
                # Keep device-specific input if buttons have not changed.
                new_dest['buttons']=list(existing)
                _controller_doc_with_bindings(target,target_rows+[new_dest])
            else:
                new_dest['buttons']=_choose_synced_buttons(target,target_rows,new_dest,intended,existing)
            if current_idx is None:
                target_rows.append(new_dest)
            else:
                target_rows.insert(min(current_idx,len(target_rows)),new_dest)
        _controller_doc_with_bindings(target,target_rows)
        if target_rows!=old_target:
            changes[target]=target_rows
    return {'changes':changes,'source':new_source,'added':dict(added),'removed':dict(removed)}


def save_controller_synchronized(which,bindings):
    """Apply synchronized changes with rollback of installed configuration.

    Writes to both generic controller profiles share one JSON file. All
    changed files are snapshotted before any write and restored on failure.
    """
    with core.controller_config_lock():
        plan=sync_controller_plan(which,bindings)
        edits=[(which,plan['source']),*plan['changes'].items()]
        snapshots={}
        for kind,_ in edits:
            path=core.controller_path(kind)[0]
            if path not in snapshots:
                snapshots[path]=path.read_bytes() if path.exists() else None
        try:
            for kind,rows in edits:
                save_controller(kind,rows,sync=False,restart_reader=False)
            config_transaction.refresh_changed_controller_readers([kind for kind,_ in edits])
        except Exception:
            for path,old in snapshots.items():
                if old is None:
                    path.unlink(missing_ok=True)
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    release_manager._atomic_bytes(path,old,0o600)
            config_transaction.refresh_changed_controller_readers([kind for kind,_ in edits],strict=False)
            raise
        count=len(plan['changes'])
        return {'message':f'Bindings saved; synchronized {count} other controller profiles.',
                'added':plan['added'],'removed':plan['removed'],
                'updated':list(plan['changes'])}


def save_mapping(data):
    sync = data.get('sync',controller_sync_preference()) is True
    with core.controller_config_lock():
        out=(save_controller_synchronized(data['which'],data['bindings'])
             if sync and not data.get('newAction')
             else save_controller(data['which'],data['bindings'],data.get('newAction')))
        save_controller_sync_preference(sync)
    return out
