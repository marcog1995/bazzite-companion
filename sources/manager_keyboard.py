"""Keyboard shortcut storage and validation."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import manager_actions
import manager_controllers
import manager_core as core
import manager_displays


def get_hotkeys():
    f=core.CONF/'hotkeys.json'
    if f.is_symlink():
        raise ValueError('Unsafe keyboard configuration')
    if f.is_file():
        obj=json.loads(f.read_text(encoding='utf8'))
    else:
        manifest=core.CONF/'components.json'
        if manifest.is_file() and 'keyboard' in json.loads(manifest.read_text()).get('components',[]):
            return {'version':2,'bindings':[]}
        obj=copy.deepcopy(core.HOTKEY_DEFAULT)
    if not isinstance(obj,dict) or not isinstance(obj.get('bindings'),list):
        raise ValueError('Invalid keyboard configuration')
    for binding in obj['bindings']:
        if not isinstance(binding,dict):
            raise ValueError('Invalid keyboard binding')
        if binding.get('action')=='audio-cycle':
            binding['action']='audio:cycle-output'
        binding['action']=manager_actions.normalize_alias_action(binding.get('action'))
        binding.setdefault('name',binding.get('id','Shortcut'))
        binding['name']=manager_controllers.normalize_legacy_binding_name(binding.get('name'),binding['action'])
    # Keep orphaned rows visible for explicit repair. Writes remain strict.
    validate_hotkeys(obj,reading=True)
    return obj


def validate_hotkeys(h, *, reading=False, aliases=None, custom_actions=None, screen_profiles=None):
    if not isinstance(h,dict) or not isinstance(h.get('bindings'),list):
        raise ValueError('Invalid keyboard configuration')
    binds=h['bindings']
    if len(binds)>64:
        raise ValueError('Maximum 64 keyboard shortcuts')
    seen=set()
    identities=set()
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
            orphan=reading and re.fullmatch(r'target:profile(?:-show|-preview)?:[A-Za-z][A-Za-z0-9 _-]{0,40}',binding['action'])
            if not orphan:
                core.ALIASES.target_descriptor(binding['action'][7:],profiles=screen_profiles,actions=custom_actions)
            if not orphan and binding['action'] not in aliases:
                raise ValueError('This action has no alias. Assign an alias before using it as a keyboard shortcut.')
            allowed.add(binding['action'])
        label=binding.get('name',binding.get('id',''))
        if (not isinstance(label,str) or len(label)>70 or
                any(ord(c)<32 or ord(c)==127 for c in label)):
            raise ValueError('Keyboard shortcut name must be at most 70 printable characters.')
        key=str(binding.get('key','')).upper()
        mods=binding.get('modifiers')
        if key not in core.CONFIG_KEYS or not isinstance(mods,list) or len(mods)<2 or len(mods)>3 or len(set(mods))!=len(mods) or set(mods)-core.CONFIG_MODS:
            raise ValueError('Select one letter or F1–F12 and at least two different modifiers')
        if binding.get('action') not in allowed:
            raise ValueError('Unsupported shortcut action')
        if not isinstance(binding.get('enabled',True),bool):
            raise ValueError('Invalid enabled flag')
        if not isinstance(binding.get('id'),str) or not re.fullmatch(r'[a-z][a-z0-9-]{0,40}',binding['id']):
            raise ValueError('Invalid shortcut ID')
        if binding['id'] in identities:
            raise ValueError('Duplicate keyboard shortcut ID')
        identities.add(binding['id'])
        action=binding['action']
        minimum=core.CONTROLLER.minimum_hold_ms(action)
        hold=binding.setdefault('hold_ms',core.CONTROLLER.default_hold_ms(action))
        if type(hold) is not int or not minimum<=hold<=15000:
            raise ValueError(f'Hold Time for {label} must be {minimum}–15000 ms')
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
    active={}
    for line in f.read_text(encoding='utf-8',errors='replace').splitlines():
        if line.lstrip().startswith(('#',';','[')) or '=' not in line:
            continue
        value=line.split('=',1)[1].split(',',1)[0]
        for chord in value.replace('\\t','\t').split('\t'):
            parts=[token.strip().upper() for token in chord.split('+')]
            mods=frozenset('CTRL' if m=='CONTROL' else m for m in parts[:-1])
            active[(parts[-1],mods)]=line[:170]
    result=[]
    for b in h['bindings']:
        if not b.get('enabled',True):
            continue
        mods='+'.join(x.title() for x in ('CTRL','ALT','SHIFT') if x in b['modifiers'])
        candidate=mods+'+'+b['key']
        line=active.get((b['key'].upper(),frozenset(b['modifiers'])))
        if line:
            result.append({'action':b['action'],'combination':candidate,'line':line})
    return result
