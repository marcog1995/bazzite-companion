"""Custom actions and the shared action target registry."""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import shlex

import manager_components
import manager_core as core
import manager_displays


CEC_TARGETS = {
    'builtin:' + name: argv[2] for name, argv in core.ALIASES.BUILTIN.items()
    if argv[:2] == ('display-profiles', 'cec')
}

def visible_target(target,category,states=None):
    states=states if states is not None else manager_components.installed_components()
    # These actions depend on their provider even when grouped under System.
    if target=='builtin:DisplayManagerRestart':
        return manager_components.component_enabled('display-manager',states)
    if target=='builtin:SteamScreenLock':
        return manager_components.component_enabled('steam',states)
    if target in CEC_TARGETS:
        if not manager_components.visible_category(category,states):
            return False
        try:
            state = manager_displays.cec_quick_state()
            return bool(state.get('actionsAvailable') and
                        CEC_TARGETS[target] in state.get('supportedOperations', ()))
        except (OSError,ValueError):
            return False
    return manager_components.visible_category(category,states)


def disabled_registrations():
    import remote_access
    rows = remote_access.read(core.CONF/'automations.json',{})
    disabled = set()
    for action,value in load_custom_actions()['actions'].items():
        name,args = custom_action_entry(value)
        if name=='bcm-automation.py' and len(args)==2 and not rows.get(args[0],{}).get('enabled'):
            disabled.add(action)
    return disabled


def selectable_actions():
    """Selectable aliases only. Do not delete dormant saved shortcuts."""
    available=manager_components.installed_components()
    catalog=core.ALIASES.alias_listing(outputs=manager_displays.installed_display_names() if available['displays'] else [])
    disabled = {'custom:'+key for key in disabled_registrations()}
    return sorted('target:'+t['target'] for t in catalog['targets'] if t['target'] not in disabled
                  if t.get('aliases') and visible_target(t['target'],t.get('category'),available))


def saved_app_kind(row):
    return row.get('appKind') or ('Game' if row.get('app','').startswith('steam-') else 'App')


def custom_action_names(aliases=None, *, app_kinds=None):
    """Display names are independent of stored action identities and arguments."""
    import remote_access
    aliases = aliases if aliases is not None else core.ALIASES.alias_listing()
    primary = {row['target']:row['name'] for row in aliases['aliases']}
    try:
        records = remote_access.read(core.CONF/'automations.json',{})
    except (OSError,ValueError):
        records = {}
    names = {}
    for action,entry in load_custom_actions()['actions'].items():
        filename,args = custom_action_entry(entry)
        row = records.get(args[0],{}) if filename=='bcm-automation.py' and len(args)==2 else {}
        if row.get('name') and row.get('kind') in ('launch','routine'):
            if app_kinds is not None and row['kind']=='launch':
                app_kinds[action] = saved_app_kind(row)
            names[action] = ('Apps: ' if row['kind']=='launch' else 'Routines: ')+row['name']
            continue
        fallback = row.get('name')
        if not fallback:
            label = action.removeprefix('user-')
            if label.startswith('bcm-'):
                label = re.sub(r'-[a-f0-9]{8}-[a-f0-9]{6}$','',label.removeprefix('bcm-'))
            fallback = label.replace('-',' ').title() or 'Custom action'
        names[action] = primary.get('custom:'+action) or fallback
    return names


def custom_actions_path():
    return core.CONF/'custom-actions.json'


CUSTOM_FILE_RE = r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,100}'
CUSTOM_ID_RE = r'user-[a-z][a-z0-9-]{1,40}'
CUSTOM_MAX_FILE_BYTES = 384 * 1024


def custom_action_entry(value):
    """Support filename-based and argument-based custom actions.

    Arguments are an argv array, never a string evaluated by a shell.
    """
    if isinstance(value, str):
        name, argv = value, []
    elif isinstance(value, dict) and {'script','args'} <= set(value) <= {'script','args','category'}:
        name, argv = value['script'], value['args']
    else:
        raise ValueError('Invalid custom action: expected a script filename and arguments')
    if not isinstance(name,str) or not re.fullmatch(CUSTOM_FILE_RE,name) or name.startswith('.'):
        raise ValueError('Invalid custom action script filename')
    if (not isinstance(argv,list) or len(argv)>16 or
            any(not isinstance(arg,str) or not arg or len(arg.encode('utf-8'))>512 or
                any(ord(c)<32 or ord(c)==127 for c in arg) for arg in argv) or
            sum(len(arg.encode('utf-8')) for arg in argv)>2048):
        raise ValueError('Invalid custom action arguments (maximum 16 plain-text arguments)')
    category=value.get('category','custom') if isinstance(value,dict) else 'custom'
    if category not in ('custom','audio','clipboard','displays','power','session','steam','system'):
        raise ValueError('Invalid custom action category')
    return name,list(argv)


def parse_custom_args(args):
    if isinstance(args,str):
        try:
            args=shlex.split(args,posix=True)
        except ValueError as e:
            raise ValueError('Invalid quoted arguments: '+str(e)) from e
    # A missing arguments list uses an empty argument vector.
    return custom_action_entry({'script':'placeholder.sh','args':args if args is not None else []})[1]


def load_custom_actions():
    f=custom_actions_path()
    if f.is_symlink():
        raise ValueError('Custom actions registry must not be a symlink')
    doc=json.loads(f.read_text(encoding='utf-8')) if f.exists() else {'actions':{}}
    if not isinstance(doc,dict) or not isinstance(doc.get('actions'),dict) or len(doc['actions'])>64:
        raise ValueError('Invalid custom actions registry')
    for action,value in doc['actions'].items():
        if not isinstance(action,str) or not re.fullmatch(CUSTOM_ID_RE,action):
            raise ValueError('Invalid custom action ID')
        custom_action_entry(value)
    return doc


def valid_custom_script(filename):
    if not isinstance(filename,str) or not re.fullmatch(CUSTOM_FILE_RE,filename) or filename.startswith('.'):
        raise ValueError('Specify only an imported script filename')
    if core.CUSTOM_BIN.is_symlink() or not core.CUSTOM_BIN.is_dir():
        raise ValueError('Custom actions directory is not installed')
    path=core.CUSTOM_BIN/filename
    if path.is_symlink() or not path.is_file() or not os.access(path,os.X_OK) or path.resolve().parent!=core.CUSTOM_BIN.resolve():
        raise ValueError('Custom action script must be an executable regular file in the actions directory')
    return path


def custom_script_command(action):
    value=load_custom_actions()['actions'].get(action)
    if value is None:
        return None
    name,args=custom_action_entry(value)
    return [str(valid_custom_script(name)),*args]


def available_custom_commands():
    commands = {}
    disabled = disabled_registrations()
    for action,value in load_custom_actions()['actions'].items():
        if action in disabled:
            continue
        name, args = custom_action_entry(value)
        try:
            path = valid_custom_script(name)
        except ValueError:
            continue
        commands[action] = [str(path), *args]
    return commands


@core.controller_config_lock()
def register_custom_action(slug,filename,args=None,category='custom'):
    if not isinstance(slug,str) or not re.fullmatch(r'[a-z][a-z0-9-]{1,40}',slug):
        raise ValueError('Action name must use 2–41 lowercase letters, numbers or hyphens')
    args=parse_custom_args(args)
    if category not in ('custom','audio','clipboard','displays','power','session','steam','system'):
        raise ValueError('Invalid action category')
    valid_custom_script(filename)
    action='user-'+slug
    data=load_custom_actions()
    if action in data['actions']:
        raise ValueError('Action ID already registered; choose another name')
    if len(data['actions'])>=64:
        raise ValueError('Maximum 64 custom actions')
    data['actions'][action]={'script':filename,'args':args,'category':category}
    # Reject collisions with display profiles, built-in actions and PATH commands
    # BEFORE writing registry or creating any SSH alias links.
    core.ALIASES.validate_aliases(actions=data)
    backup=core.backup_atomic(custom_actions_path(),data)
    result=core.ALIASES.sync_aliases(actions=data)
    return {'message':'Custom action registered with an automatically assigned alias. '+result['message'],
            'backup':backup,'actions':data['actions']}


@core.controller_config_lock()
def import_custom_action(slug,filename,content_b64,args=None,category='custom'):
    """Import via the desktop browser file picker; no user-provided paths are followed."""
    if not isinstance(filename,str) or not re.fullmatch(CUSTOM_FILE_RE,filename) or filename.startswith('.'):
        raise ValueError('Unsupported filename; rename the script to use letters, numbers, dots, _ or -')
    if not isinstance(content_b64,str) or len(content_b64)>((CUSTOM_MAX_FILE_BYTES+2)//3)*4+16:
        raise ValueError('Script exceeds the 384 KiB import limit')
    try:
        content=base64.b64decode(content_b64,validate=True)
    except (binascii.Error,ValueError) as e:
        raise ValueError('Invalid uploaded file') from e
    if not content or len(content)>CUSTOM_MAX_FILE_BYTES or b'\x00' in content:
        raise ValueError('Choose a nonempty text script (maximum 384 KiB)')
    if not content.startswith(b'#!') or b'\n' not in content[:256]:
        raise ValueError('The file must be a script with a shebang (e.g. #!/usr/bin/env bash)')
    # Check action registry requirements before writing managed executables.
    if not isinstance(slug,str) or not re.fullmatch(r'[a-z][a-z0-9-]{1,40}',slug):
        raise ValueError('Custom action name must use lowercase letters, digits and hyphens')
    args=parse_custom_args(args)
    if category not in ('custom','audio','clipboard','displays','power','session','steam','system'):
        raise ValueError('Invalid action category')
    data=load_custom_actions()
    if 'user-'+slug in data['actions']:
        raise ValueError('Action already exists; create a variant instead')
    if len(data['actions'])>=64:
        raise ValueError('Maximum 64 custom actions')
    actions = {**data['actions'],'user-'+slug:{'script':filename,'args':args,'category':category}}
    aliases = core.ALIASES.validate_aliases(actions={'actions':actions})
    if filename in aliases or filename in ('bcm-action','bcm_action_registry.py'):
        raise ValueError('Script filename conflicts with an internal SSH command; choose a different filename')
    if core.CUSTOM_BIN.is_symlink():
        raise ValueError('Custom actions directory must not be a symlink')
    core.CUSTOM_BIN.mkdir(mode=0o700,parents=True,exist_ok=True)
    destination=core.CUSTOM_BIN/filename
    if destination.is_symlink():
        raise ValueError('A symlink with this filename already exists; refusing to replace it')
    if destination.exists():
        if not destination.is_file() or destination.read_bytes()!=content:
            raise ValueError('A different script with this name is already imported. No file was overwritten.')
        # Reuse byte-for-byte identical scripts, preserving one executable for variants.
        if not os.access(destination,os.X_OK):
            raise ValueError('An identical imported script but is not executable; enable its executable permission')
        created=False
    else:
        # Atomic create without following symlinks or overwriting other files.
        fd=None
        try:
            flags=os.O_CREAT|os.O_EXCL|os.O_WRONLY
            if hasattr(os,'O_NOFOLLOW'):
                flags|=os.O_NOFOLLOW
            fd=os.open(destination,flags,0o700)
            with os.fdopen(fd,'wb') as out:
                fd=None
                out.write(content)
                out.flush()
                os.fsync(out.fileno())
        finally:
            if fd is not None:
                os.close(fd)
        created=True
    try:
        result=register_custom_action(slug,filename,args,category)
    except Exception:
        if created and destination.is_file() and not destination.is_symlink() and destination.read_bytes()==content:
            destination.unlink()
        raise
    result['message']=('Script imported into the dedicated actions directory and action registered.' if created
                       else 'Matching imported script reused and action registered.')
    result['script']=filename
    return result


# Old saved IDs are transparently mapped to stable registry targets. Aliases are
# the eligibility gate for new choices across both shortcut editors.
LEGACY_TARGETS = {
    'copy':'builtin:ClipboardCopy','paste':'builtin:ClipboardPaste',
    'force-quit-game':'builtin:SteamQuitGame','refresh-steam-ui':'builtin:SteamRefresh',
    'restart-steam':'builtin:SteamRestart','restart-gamescope':'builtin:GamescopeRestart',
    'poweroff':'builtin:PowerOff','reboot':'builtin:PowerReboot',
    'suspend':'builtin:PowerSuspend','desktop-mode':'builtin:PlasmaDesktop',
    'session-plasma':'builtin:PlasmaDesktop','session-game':'builtin:SteamGameMode',
    'steam:screen-lock':'builtin:SteamScreenLock',
    'steam:refresh-ui':'builtin:SteamRefresh','steam:force-quit-game':'builtin:SteamQuitGame',
    'steam:restart-steam':'builtin:SteamRestart',
    'steam:restart-gamescope':'builtin:GamescopeRestart',
}
LEGACY_TARGETS.update({'audio:'+x:'builtin:'+{
    'cycle-output':'AudioCycle','volume-up':'VolumeUp','volume-down':'VolumeDown',
    'volume-mute':'VolumeMute','microphone-cycle':'MicrophoneCycle',
    'microphone-mute':'MicrophoneMute','media-play-pause':'MediaPlayPause',
    'media-next':'MediaNext','media-previous':'MediaPrevious'}[x] for x in core.AUDIO_ACTIONS})


def aliased_target_ids():
    return {'target:'+a['target'] for a in core.ALIASES.alias_listing()['aliases']}


def normalize_alias_action(action):
    if not isinstance(action,str):
        return action
    if action=='target:builtin:'+'Clipboard'+'Receive':
        return 'target:builtin:ClipboardSend'
    if action.startswith('target:'):
        return action
    if action.startswith('screen:'):
        target='profile:'+action.split(':',1)[1]
    elif action.startswith('user-'):
        target='custom:'+action
    else:
        target=LEGACY_TARGETS.get(action)
    result='target:'+target if target else action
    return result if result in aliased_target_ids() else action


def supported_actions():
    # Only show actions with explicitly assigned aliases.
    return sorted(aliased_target_ids())


def action_command(name):
    if name.startswith('target:'):
        if name not in aliased_target_ids():
            raise ValueError('Action has no assigned alias')
        core.ALIASES.target_descriptor(name[7:])
        return [str(core.BIN/'bcm-action'),'--target',name[7:]]
    if name.startswith('user-'):
        return custom_script_command(name)
    if name in core.OPTIONAL_ACTIONS:
        return [str(core.BIN/'audio-control'), name.split(':',1)[1]]
    if name in ('session-plasma','session-game'):
        return [str(core.BIN/'session-switch'), 'plasma' if name=='session-plasma' else 'game']
    if name.startswith('steam:') and name[6:] in ('refresh-ui','restart-steam','restart-gamescope','force-quit-game','screen-lock'):
        return [str(core.BIN/'steam-ssh'),name[6:]]
    if name.startswith('screen:') and core.SCREENS.PROFILE.fullmatch(name[7:]):
        profile=name.split(':',1)[1]
        if profile not in manager_displays.get_screens()['doc']['profiles']:
            raise ValueError('Screen profile not found')
        return [str(core.BIN/'display-profiles'),'apply',profile]
    return None
