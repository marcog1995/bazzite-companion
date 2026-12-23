"""Keyboard shortcut storage and validation."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import manager_actions
import manager_core as core
import manager_displays


def get_hotkeys():
    f=core.CONF/'hotkeys.json'
    obj=json.loads(f.read_text(encoding='utf8')) if f.is_file() else copy.deepcopy(core.HOTKEY_DEFAULT)
    # Normalize two-binding keyboard configuration objects if present.
    if isinstance(obj,dict) and 'bindings' not in obj:
        obj={'version':2,'bindings':[
            {'id':a,**obj[a], 'action':'target:builtin:AudioCycle' if a=='audio' else 'session-plasma','enabled':True}
            for a in ('audio','plasma')
        ]}
    if not isinstance(obj,dict) or not isinstance(obj.get('bindings'),list):
        raise ValueError('Invalid keyboard configuration')
    for binding in obj['bindings']:
        if not isinstance(binding,dict):
            raise ValueError('Invalid keyboard binding')
        if binding.get('action')=='audio-cycle':
            binding['action']='audio:cycle-output'
        binding['action']=manager_actions.normalize_alias_action(binding.get('action'))
        binding.setdefault('name',binding.get('id','Shortcut'))
    validate_hotkeys(obj)
    return obj


def validate_hotkeys(h, *, aliases=None, custom_actions=None, screen_profiles=None):
    if not isinstance(h,dict) or not isinstance(h.get('bindings'),list):
        raise ValueError('Invalid keyboard configuration')
    binds=h['bindings']
    if len(binds)>64:
        raise ValueError('Maximum 64 keyboard shortcuts')
    seen=set()
    allowed={'session-plasma','session-game','steam:refresh-ui','steam:restart-steam',
             'steam:restart-gamescope','steam:force-quit-game','steam:screen-lock'}
    allowed.update(core.OPTIONAL_ACTIONS)
    allowed.update(manager_actions.load_custom_actions()['actions'] if custom_actions is None else custom_actions)
    aliases=manager_actions.aliased_target_ids() if aliases is None else aliases
    if any(isinstance(b,dict) and str(b.get('action','')).startswith('screen:') for b in binds):
        profiles = manager_displays.get_screens()['doc']['profiles'] if screen_profiles is None else screen_profiles
        allowed.update('screen:'+p for p in profiles)
    for binding in binds:
        if not isinstance(binding,dict):
            raise ValueError('Invalid keyboard binding')
        if str(binding.get('action','')).startswith('target:'):
            core.ALIASES.target_descriptor(binding['action'][7:])
            if binding['action'] not in aliases:
                raise ValueError('This action has no alias. Assign an alias before using it as a keyboard shortcut.')
            allowed.add(binding['action'])
        label=binding.get('name',binding.get('id',''))
        if (not isinstance(label,str) or len(label)>70 or
                any(ord(c)<32 or ord(c)==127 for c in label)):
            raise ValueError('Invalid keyboard shortcut name')
        key=str(binding.get('key','')).upper()
        mods=binding.get('modifiers')
        if key not in core.CONFIG_KEYS or not isinstance(mods,list) or len(mods)<2 or len(mods)>3 or len(set(mods))!=len(mods) or set(mods)-core.CONFIG_MODS:
            raise ValueError('Select one letter or F1–F12 and at least two different modifiers')
        if binding.get('action') not in allowed:
            raise ValueError('Unsupported shortcut action')
        if not isinstance(binding.get('enabled',True),bool):
            raise ValueError('Invalid enabled flag')
        if not re.fullmatch(r'[a-z][a-z0-9-]{0,40}',str(binding.get('id',''))):
            raise ValueError('Invalid shortcut ID')
        combo=(key,frozenset(mods))
        if combo in seen:
            raise ValueError('Duplicate key combination')
        seen.add(combo)


@core.controller_config_lock()
def save_hotkeys(h):
    validate_hotkeys(h)
    aliases=manager_actions.aliased_target_ids()
    if any(b.get('action') not in aliases for b in h['bindings']):
        raise ValueError('Keyboard shortcuts require an action with an assigned alias')
    backup=core.backup_atomic(core.CONF/'hotkeys.json',h)
    ready=(Path('/usr/local/libexec/bazzite-companion-manager/keyboard_hotkeys.py').exists() and
           'CONFIGURABLE_HOTKEYS' in Path('/usr/local/libexec/bazzite-companion-manager/keyboard_hotkeys.py').read_text(errors='replace'))
    return {'message':('Shortcuts saved; the running listener reloads the configuration automatically.' if ready
                       else 'Shortcuts saved. Install or update the core Toolkit to activate them.'),
            'backup':backup,'listenerReady':ready,'conflicts':keyboard_conflicts(h)}


def keyboard_conflicts(h):
    f=core.HOME/'.config/kglobalshortcutsrc'
    if not f.is_file():
        return []
    raw=f.read_text(encoding='utf-8',errors='replace')
    result=[]
    for b in h['bindings']:
        if not b.get('enabled',True):
            continue
        mods='+'.join(x.title() for x in ('CTRL','ALT','SHIFT') if x in b['modifiers'])
        candidate=mods+'+'+b['key']
        for line in raw.splitlines():
            if candidate.casefold() in line.casefold() and not line.startswith('#'):
                result.append({'action':b['action'],'combination':candidate,'line':line[:170]})
                break
    return result
