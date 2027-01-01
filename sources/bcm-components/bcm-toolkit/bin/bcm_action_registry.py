#!/usr/bin/env python3
"""Safe central action registry shared by SSH, controller and keyboard inputs.

One executable dispatcher; alias entries are symlinks, not duplicated scripts.
Names cannot shadow unrelated shell commands. No shell evaluation.
"""
from __future__ import annotations
import json
import os
import re
import shutil
import sys
from pathlib import Path

HOME = Path.home()
BIN = HOME/'.local/share/bazzite-companion-manager/bin'
CUSTOM_BIN = HOME/'.local/share/bazzite-companion-manager/actions'
CONF = HOME/'.config/bazzite-companion-manager'
DISPATCHER = BIN/'bcm-action'
MANIFEST = CONF/'ssh-aliases.json'
PREFERENCES = CONF/'action-aliases.json'
SAFE_PROFILE = re.compile(r'[A-Za-z](?:[A-Za-z0-9 _-]{0,39}[A-Za-z0-9_-])?\Z')
SAFE_CUSTOM = re.compile(r'user-[a-z][a-z0-9-]{1,40}\Z')
SAFE_FILE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}\Z')
SAFE_ALIAS = re.compile(r'[A-Za-z][A-Za-z0-9-]{0,70}\Z')
SAFE_OUTPUT = re.compile(r'[A-Za-z0-9_-]+\Z')

# All arguments are fixed literal argv entries. Additional actions are added
# here, not copied into the keyboard and controller drivers.
BUILTIN = {
    'CancelPowerTimer': ('power-ssh','cancel-timer'),
    'UnmuteMicrophone': ('audio-control','mic-unmute'),
    'MuteMicrophone': ('audio-control','mic-mute'),
    'UnmuteAudio': ('audio-control','audio-unmute'),
    'MuteAudio': ('audio-control','audio-mute'),
    'AudioCycle': ('audio-control','cycle-output'),
    'VolumeUp': ('audio-control','volume-up'),
    'VolumeDown': ('audio-control','volume-down'),
    'VolumeMute': ('audio-control','volume-mute'),
    'MicrophoneCycle': ('audio-control','microphone-cycle'),
    'MicrophoneMute': ('audio-control','microphone-mute'),
    'MediaPlayPause': ('audio-control','media-play-pause'),
    'MediaNext': ('audio-control','media-next'),
    'MediaPrevious': ('audio-control','media-previous'),
    'DisplayStatus': ('display-profiles','status'),
    'DisplayList': ('display-profiles','list'),
    'CecPowerOn': ('display-profiles','cec','power-on'),
    'CecStandby': ('display-profiles','cec','standby'),
    'CecActiveSource': ('display-profiles','cec','active-source'),
    'CecVolumeUp': ('display-profiles','cec','volume-up'),
    'CecVolumeDown': ('display-profiles','cec','volume-down'),
    'CecMute': ('display-profiles','cec','mute'),
    'AudioOutputs': ('display-profiles','audio-list'),
    'SteamRefresh': ('steam-ssh','refresh-ui'),
    'SteamQuitGame': ('steam-ssh','force-quit-game'),
    'SteamRestart': ('steam-ssh','restart-steam'),
    'GamescopeRestart': ('steam-ssh','restart-gamescope'),
    'SteamScreenLock': ('steam-ssh','screen-lock'),
    'DisplayManagerRestart': ('system-control','display-manager','restart'),
    'PowerOff': ('power-ssh','off'),
    'PowerReboot': ('power-ssh','reboot'),
    'PowerSuspend': ('power-ssh','suspend'),
    'PlasmaDesktop': ('session-switch','plasma'),
    'SteamGameMode': ('session-switch','game'),
    'SessionStatus': ('session-switch','status'),
    'ClipboardSend': ('clipboard-ssh',),
    'ClipboardCopy': ('clipboard-ssh','--copy'),
    'ClipboardPaste': ('clipboard-ssh','--paste'),
    'ClipboardProbe': ('clipboard-ssh','--probe'),
    'ClipboardRead': ('clipboard-ssh','--read'),
    'BluetoothOn': ('system-control','bluetooth','on'),
    'BluetoothOff': ('system-control','bluetooth','off'),
    'BluetoothToggle': ('system-control','bluetooth','toggle'),
    'BluetoothStatus': ('system-control','bluetooth','status'),
    'WifiOn': ('system-control','wifi','on'),
    'WifiOff': ('system-control','wifi','off'),
    'WifiToggle': ('system-control','wifi','toggle'),
    'WifiStatus': ('system-control','wifi','status'),
}
MODULE = {
    'audio-control':'audio', 'display-profiles':'displays', 'steam-ssh':'steam',
    'power-ssh':'power', 'session-switch':'session', 'clipboard-ssh':'clipboard',
    'system-control':'system',
}
DANGEROUS = {'PowerOff','PowerReboot','PowerSuspend','SteamRestart','GamescopeRestart','SteamQuitGame','DisplayManagerRestart'}
# Everyday audio, media, clipboard, power, session and Steam actions receive
# convenient aliases. Diagnostic, state/preview, per-output HDR, and risky
# display-manager reset actions are explicitly opt-in.
DEFAULT_BUILTIN_ALIASES = {
    'AudioCycle',
    'VolumeUp',
    'VolumeDown',
    'VolumeMute',
    'MicrophoneCycle',
    'MicrophoneMute',
    'MediaPlayPause',
    'MediaNext',
    'MediaPrevious',
    'ClipboardSend',
    'ClipboardRead',
    'ClipboardCopy',
    'ClipboardPaste',
    'PowerOff',
    'PowerReboot',
    'PowerSuspend',
    'PlasmaDesktop',
    'SteamGameMode',
    'SteamRefresh',
    'SteamQuitGame',
    'SteamRestart',
    'GamescopeRestart',
    'SteamScreenLock',
    'BluetoothOn','BluetoothOff','BluetoothToggle',
    'WifiOn','WifiOff','WifiToggle',
}


def short_name(value):
    if not isinstance(value,str) or not SAFE_PROFILE.fullmatch(value):
        raise ValueError('Names must start with a letter and contain letters, digits, spaces, - or _')
    alias=''.join(part[:1].upper()+part[1:] for part in re.split('[-_ ]+',value) if part)
    if not SAFE_ALIAS.fullmatch(alias):
        raise ValueError('Cannot create a shell-safe action name')
    return alias


def _read_json(path, default):
    if path.is_symlink():
        raise ValueError('Configuration cannot be a symlink: '+str(path))
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def load_preferences():
    doc=_read_json(PREFERENCES,{'version':1,'overrides':{},'extra':{}})
    if not isinstance(doc,dict) or not isinstance(doc.get('overrides'),dict) or not isinstance(doc.get('extra'),dict):
        raise ValueError('Invalid action aliases configuration')
    if len(doc['overrides'])>256 or len(doc['extra'])>256:
        raise ValueError('Too many action aliases')
    for target,name in doc['overrides'].items():
        if not isinstance(target,str) or len(target)>150 or not isinstance(name,str) or (name and not SAFE_ALIAS.fullmatch(name)):
            raise ValueError('Invalid alias override')
    for name,target in doc['extra'].items():
        if not isinstance(name,str) or not SAFE_ALIAS.fullmatch(name) or not isinstance(target,str) or len(target)>150:
            raise ValueError('Invalid additional alias')
    # A single alias per target. Normalize stored additional names into the
    # primary name where appropriate; use 'extra' solely for HDR targets.
    seen_targets=set()
    for name,target in list(doc['extra'].items()):
        if target in seen_targets:
            doc['extra'].pop(name,None)
            continue
        seen_targets.add(target)
        if not target.startswith('hdr:'):
            if not doc['overrides'].get(target):
                doc['overrides'][target]=name
            doc['extra'].pop(name,None)
    return doc


def _profiles_actions(profiles=None,actions=None):
    if profiles is None:
        profiles=_read_json(CONF/'displays.json',{'profiles':{}})
    if isinstance(profiles,dict) and 'profiles' in profiles:
        profiles=profiles['profiles']
    if actions is None:
        actions=_read_json(CONF/'custom-actions.json',{'actions':{}})
    if isinstance(actions,dict) and 'actions' in actions:
        actions=actions['actions']
    if not isinstance(profiles,dict) or not isinstance(actions,dict):
        raise ValueError('Invalid display profiles or custom actions')
    return profiles,actions


def available_targets(profiles=None, actions=None):
    profiles,actions=_profiles_actions(profiles,actions)
    targets={ 'builtin:'+alias:('builtin',*argv) for alias,argv in BUILTIN.items() }
    if (HOME/'homebrew/plugins/BazziteCompanionManager/plugin.json').is_file():
        for verb in ('Pause','Resume'):
            targets['builtin:'+verb+'AllSteamDownloads']=('builtin','steam-ssh',verb.lower()+'All')
    for name in profiles:
        if not SAFE_PROFILE.fullmatch(name):
            raise ValueError('Invalid display profile name: '+str(name))
        targets['profile:'+name]=('profile',name)
        targets['profile-preview:'+name]=('profile-preview',name)
        targets['profile-show:'+name]=('profile-show',name)
    for action,entry in actions.items():
        if not SAFE_CUSTOM.fullmatch(action):
            raise ValueError('Invalid custom action: '+str(action))
        if isinstance(entry,str):
            filename,argv=entry,[]
        elif isinstance(entry,dict) and {'script','args'}<=set(entry)<= {'script','args','category'}:
            filename,argv=entry['script'],entry['args']
            if entry.get('category','custom') not in ('custom','audio','clipboard','displays','power','session','steam','system'):
                raise ValueError('Invalid custom action category')
        else:
            raise ValueError('Invalid custom action definition: '+action)
        if not isinstance(filename,str) or not SAFE_FILE.fullmatch(filename) or filename.startswith('.'):
            raise ValueError('Unsafe custom script filename')
        if not isinstance(argv,list) or len(argv)>16 or any(not isinstance(a,str) or not a or len(a.encode('utf-8'))>512 or any(ord(c)<32 or ord(c)==127 for c in a) for a in argv):
            raise ValueError('Unsafe custom action arguments')
        targets['custom:'+action]=('custom',filename,*argv)
    return targets


def _hdr_target(target):
    match=re.fullmatch(r'hdr:(enable|disable):([A-Za-z0-9_-]+)',target)
    return ('hdr',match.group(2),match.group(1)) if match else None


def target_descriptor(target, profiles=None, actions=None):
    if not isinstance(target,str):
        raise ValueError('Invalid target')
    known=available_targets(profiles,actions)
    if target in known:
        return known[target]
    hdr=_hdr_target(target)
    if hdr:
        return hdr
    raise ValueError('Unknown action target: '+target)


BUILTIN_LABELS = {
    'DisplayManagerRestart': 'Restart Display Manager',
    'PlasmaDesktop': 'Switch to Desktop Mode',
    'SteamGameMode': 'Switch to Game Mode',
    'SessionStatus': 'Check session',
    'SteamScreenLock': 'Screen Lock',
    'SteamRefresh': 'Refresh Steam UI',
    'SteamQuitGame': 'Quit active game',
    'SteamRestart': 'Restart Steam',
    'GamescopeRestart': 'Restart Gamescope',
    'PowerOff': 'Power off PC',
    'PowerReboot': 'Reboot PC',
    'PowerSuspend': 'Suspend PC',
    'CancelPowerTimer': 'Cancel Power Timer',
    'AudioCycle': 'Cycle audio output',
    'VolumeUp': 'Volume +5%',
    'VolumeDown': 'Volume -5%',
    'VolumeMute': 'Mute/unmute speakers',
    'MicrophoneCycle': 'Cycle microphone',
    'MicrophoneMute': 'Mute/unmute microphone',
    'MediaPlayPause': 'Play/pause media',
    'MediaNext': 'Next media track',
    'MediaPrevious': 'Previous media track',
    'DisplayStatus': 'Display status',
    'DisplayList': 'List saved layouts',
    'AudioOutputs': 'Audio outputs',
    'BluetoothOn': 'Bluetooth on',
    'BluetoothOff': 'Bluetooth off',
    'BluetoothToggle': 'Bluetooth toggle',
    'BluetoothStatus': 'Bluetooth status',
    'WifiOn': 'Wi-Fi on',
    'WifiOff': 'Wi-Fi off',
    'WifiToggle': 'Wi-Fi toggle',
    'WifiStatus': 'Wi-Fi status',
    'ClipboardSend': 'Send clipboard text',
    'ClipboardCopy': 'Copy PC selection',
    'ClipboardPaste': 'Paste PC clipboard',
    'ClipboardProbe': 'Clipboard probe',
    'ClipboardRead': 'Read PC clipboard',
}


def target_catalog(profiles=None, actions=None, outputs=()):
    targets=available_targets(profiles,actions)
    for name in outputs:
        if isinstance(name,str) and SAFE_OUTPUT.fullmatch(name):
            for operation in ('enable','disable'):
                targets['hdr:'+operation+':'+name]=('hdr',name,operation)
    result=[]
    for target,cmd in targets.items():
        kind=cmd[0]
        if kind=='builtin':
            alias=target.split(':',1)[1]
            group=MODULE.get(cmd[1],'other')
            label=BUILTIN_LABELS.get(alias) or re.sub(r'(?<!^)(?=[A-Z])',' ',alias)
            if alias=='SteamScreenLock':
                group='system'
            risk=alias in DANGEROUS
        elif kind=='profile':
            group,label,risk='displays','Apply profile: '+cmd[1],True
        elif kind=='profile-preview':
            group,label,risk='displays','Preview profile: '+cmd[1],False
        elif kind=='profile-show':
            group,label,risk='displays','Show profile: '+cmd[1],False
        elif kind=='custom':
            entry=actions.get(target.split(':',1)[1]) if isinstance(actions,dict) else None
            if entry is None:
                _,act=_profiles_actions(profiles,actions)
                entry=act.get(target.split(':',1)[1])
            group=(entry.get('category','custom') if isinstance(entry,dict) else 'custom')
            label,risk='Custom: '+target.split(':',1)[1][5:],False
        else:
            group,label,risk='displays','HDR '+cmd[2]+' on '+cmd[1],cmd[2]!='status'
        result.append({'target':target,'category':group,'label':label,'risk':risk})
    return result


def _registry(profiles=None, actions=None, preferences=None):
    targets=available_targets(profiles,actions)
    settings=load_preferences() if preferences is None else preferences
    if not isinstance(settings,dict) or not isinstance(settings.get('overrides'),dict) or not isinstance(settings.get('extra'),dict):
        raise ValueError('Invalid alias settings')
    entries={}
    origin={}
    seen={}
    def insert(alias,target):
        if not isinstance(alias,str) or not SAFE_ALIAS.fullmatch(alias):
            raise ValueError('Alias must start with a letter and contain only letters, digits or hyphens')
        key=alias.casefold()
        if key in seen:
            raise ValueError('Alias collision: '+alias+' and '+seen[key]+' refer to different entries')
        desc=targets.get(target) or _hdr_target(target)
        if not desc:
            raise ValueError('Unknown action target: '+target)
        seen[key]=alias
        entries[alias]=desc
        origin[alias]=target
    overrides=settings['overrides']
    for target,alias in overrides.items():
        if target in targets and alias:
            insert(alias,target)
    for alias,target in settings['extra'].items():
        if target not in targets and not _hdr_target(target):
            continue
        if target in origin.values():
            raise ValueError('Only one alias can be assigned to each action: '+target)
        insert(alias,target)
    reserved={name.casefold() for target,name in overrides.items() if target not in targets and name}
    reserved.update(name.casefold() for name,target in settings['extra'].items() if target not in targets and not _hdr_target(target))
    local_names={path.name.casefold() for path in BIN.iterdir() if not _owned_link(path.name)} if BIN.is_dir() else set()
    # Existing implicit aliases remain stable. New ones are generated in a
    # deterministic order after explicitly assigned names have been reserved.
    pending=sorted((target for target in targets if target not in overrides and target not in origin.values()),
                   key=lambda target:(not bool(legacy_default_alias(target)),target.casefold()))
    automation_targets={target:targets[target][2] for target in pending
                        if len(targets[target])==4 and targets[target][:2]==('custom','bcm-automation.py')}
    records={}
    if automation_targets:
        try:
            records=_read_json(CONF/'automations.json',{})
        except (OSError,ValueError):
            pass
        if not isinstance(records,dict):
            records={}
    for target in pending:
        label=None
        row=records.get(automation_targets.get(target))
        if isinstance(row,dict) and isinstance(row.get('name'),str):
            label=row['name']
            if row.get('kind')=='launch' and not label.lower().startswith('launch '):
                label='Launch '+label
        base=default_alias(target,label)
        alias=base
        index=1
        while (alias.casefold() in seen or alias.casefold() in reserved or alias.casefold() in local_names
               or ((external:=shutil.which(alias)) and Path(external).resolve()!=DISPATCHER.resolve())):
            index+=1
            suffix='-'+str(index)
            alias=base[:71-len(suffix)].rstrip('-')+suffix
        insert(alias,target)
    return entries,origin


def legacy_default_alias(target):
    if target.startswith('builtin:'):
        name=target.split(':',1)[1]
        return name if name in DEFAULT_BUILTIN_ALIASES else ''
    if target.startswith('profile:'):
        return short_name(target[8:])
    return ''


def default_alias(target,label=None):
    if legacy:=legacy_default_alias(target):
        return legacy
    kind,name=target.split(':',1)
    if kind=='builtin':
        name=re.sub(r'(?<=[a-z0-9])(?=[A-Z])','-',name)
    elif kind=='custom':
        if label:
            name=label
        else:
            name=name.removeprefix('user-')
            if name.startswith('bcm-'):
                name=re.sub(r'-[a-f0-9]{8}-[a-f0-9]{6}$','',name.removeprefix('bcm-'))
    elif kind=='profile-preview':
        name='preview-'+name
    elif kind=='profile-show':
        name='show-'+name
    else:
        return ''
    alias=re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')[:60].rstrip('-')
    return alias if alias and alias[0].isalpha() else 'action-'+(alias or 'command')


def _owned_link(alias):
    path=BIN/alias
    return path.is_symlink() and os.readlink(path)=='bcm-action'


def _previous_aliases():
    data=_read_json(MANIFEST,{'aliases':[]})
    names=data.get('aliases',[])
    if not isinstance(names,list) or any(not isinstance(n,str) or not SAFE_ALIAS.fullmatch(n) for n in names):
        raise ValueError('Invalid alias manifest')
    return set(names)


def validate_aliases(profiles=None,actions=None, *, check_files=True, preferences=None):
    entries,_=_registry(profiles,actions,preferences)
    if not check_files:
        return entries
    if BIN.is_symlink() or (BIN.exists() and not BIN.is_dir()):
        raise ValueError('~/.local/share/bazzite-companion-manager/bin must be a directory, not a symbolic link')
    local_names={p.name.casefold():p.name for p in BIN.iterdir()} if BIN.is_dir() else {}
    for alias in entries:
        path=BIN/alias
        sibling=local_names.get(alias.casefold())
        if sibling and sibling!=alias and not _owned_link(sibling):
            raise ValueError('Alias '+alias+' has a case-insensitive conflict with existing ~/.local/share/bazzite-companion-manager/bin/'+sibling)
        if (path.exists() or path.is_symlink()) and not _owned_link(alias):
            raise ValueError('Alias '+alias+' conflicts with an existing file in the dedicated commands directory')
        external=shutil.which(alias)
        if external and Path(external).resolve()!=DISPATCHER.resolve() and Path(external).absolute()!=path.absolute():
            raise ValueError('Alias '+alias+' conflicts with installed command '+external)
    return entries


def sync_aliases(profiles=None,actions=None,preferences=None):
    settings=load_preferences() if preferences is None else json.loads(json.dumps(preferences))
    entries=validate_aliases(profiles,actions,preferences=settings)
    _,origin=_registry(profiles,actions,settings)
    for alias,target in origin.items():
        if not target.startswith('hdr:') and target not in settings['overrides'] and target not in settings['extra'].values():
            settings['overrides'][target]=alias
    if not DISPATCHER.is_file() or not os.access(DISPATCHER,os.X_OK):
        return {'installed':False,'message':'Install Toolkit commands to enable SSH aliases.','count':len(entries)}
    BIN.mkdir(parents=True,exist_ok=True)
    CONF.mkdir(parents=True,exist_ok=True)
    # Store only once, preserving explicitly disabled aliases and user edits.
    if settings!=load_preferences():
        temp=PREFERENCES.with_name('.action-aliases-'+str(os.getpid())+'.tmp')
        try:
            temp.write_text(json.dumps(settings,indent=2)+'\n',encoding='utf-8')
            temp.chmod(0o600)
            os.replace(temp,PREFERENCES)
        finally:
            temp.unlink(missing_ok=True)
    existing=_previous_aliases()
    created=[]
    try:
        for alias in entries:
            if not _owned_link(alias):
                (BIN/alias).symlink_to('bcm-action')
                created.append(alias)
        target=MANIFEST.with_name('.ssh-aliases-'+str(os.getpid())+'.tmp')
        try:
            target.write_text(json.dumps({'version':1,'aliases':sorted(entries)},indent=2)+'\n',encoding='utf-8')
            target.chmod(0o600)
            os.replace(target,MANIFEST)
        finally:
            target.unlink(missing_ok=True)
        for old in existing-set(entries):
            if _owned_link(old):
                (BIN/old).unlink()
    except Exception:
        for alias in created:
            if _owned_link(alias):
                (BIN/alias).unlink()
        raise
    return {'installed':True,'message':str(len(entries))+' command aliases synchronized.','count':len(entries)}


def resolve_target(target):
    desc=target_descriptor(target)
    _require_target_enabled(target,desc)
    if desc[0]=='builtin':
        return [str(BIN/desc[1]),*desc[2:]]
    if desc[0]=='profile':
        return [str(BIN/'display-profiles'),'apply',desc[1]]
    if desc[0]=='profile-preview':
        return [str(BIN/'display-profiles'),'preview',desc[1]]
    if desc[0]=='profile-show':
        return [str(BIN/'display-profiles'),'show',desc[1]]
    if desc[0]=='hdr':
        return [str(BIN/'display-profiles'),'hdr',desc[1],desc[2]]
    if desc[0]=='custom':
        path=CUSTOM_BIN/desc[1]
        if CUSTOM_BIN.is_symlink() or path.is_symlink() or not path.is_file() or not os.access(path,os.X_OK) or path.resolve().parent!=CUSTOM_BIN.resolve():
            raise ValueError('Custom action target unavailable: '+desc[1])
        return [str(path),*desc[2:]]
    raise ValueError('Unknown action target')


def _require_target_enabled(target,desc):
    """Apply the saved feature gate to every dispatcher-based input method."""
    backend = BIN.parent/'backend'
    if backend.is_dir() and str(backend) not in sys.path:
        sys.path.insert(0,str(backend))
    from components import FEATURE_FOR_COMPONENT
    import component_state
    module = None
    if desc[0] == 'builtin':
        name = target.split(':',1)[1] if target.startswith('builtin:') else ''
        if name == 'DisplayManagerRestart':
            module = 'display-manager'
        elif name == 'SteamScreenLock':
            module = 'steam'
        else:
            module = MODULE.get(Path(desc[1]).name)
    elif desc[0] in ('profile','profile-preview','profile-show','hdr'):
        module = 'displays'
    elif desc[0] == 'custom' and target.startswith('custom:'):
        _,actions = _profiles_actions()
        entry = actions.get(target.split(':',1)[1])
        category = entry.get('category','custom') if isinstance(entry,dict) else 'custom'
        module = {'audio':'audio','clipboard':'clipboard','displays':'displays',
                  'power':'power','session':'session','steam':'steam','system':'system'}.get(category)
    feature = FEATURE_FOR_COMPONENT.get(module)
    if os.environ.get('SSH_CONNECTION') and not component_state.enabled('ssh-commands',HOME):
        raise ValueError('Bazzite Companion SSH commands are disabled in Manager Settings.')
    if feature and not component_state.enabled(feature,HOME):
        raise ValueError('This Bazzite Companion feature is disabled in Manager Settings.')


def canonical_alias(name):
    # Resolve typed names case-insensitively through the central dispatcher.
    # Direct shell execution remains case-sensitive on Linux.
    if not isinstance(name,str):
        raise ValueError('Invalid command alias')
    _, origin=_registry()
    return next((key for key in origin if key.casefold()==name.casefold()), None)


def resolve_command(name):
    _,origin=_registry()
    actual=canonical_alias(name)
    if actual is None:
        raise ValueError('Unknown command alias: '+name)
    return resolve_target(origin[actual])


def accepts_clipboard_arguments(name):
    # The only alias allowed to receive arbitrary text arguments is the
    # clipboard receive action. Never pass runtime arguments to other targets.
    _, origin = _registry()
    actual=canonical_alias(name)
    return origin.get(actual) == 'builtin:ClipboardSend'


def alias_listing(profiles=None,actions=None,outputs=()):
    _,origin=_registry(profiles,actions)
    catalog=target_catalog(profiles,actions,outputs)
    for target in origin.values():
        if target.startswith('hdr:') and not any(t['target']==target for t in catalog):
            desc=_hdr_target(target)
            catalog.append({'target':target,'category':'displays',
                            'label':'HDR '+desc[2]+' on '+desc[1],
                            'risk':desc[2]!='status'})
    names={}
    for alias,target in origin.items():
        names.setdefault(target,[]).append(alias)
    for item in catalog:
        item['aliases']=names.get(item['target'],[])
    return {'targets':catalog,'aliases':[{'name':alias,'target':target} for alias,target in origin.items()], 'preferences':load_preferences()}
