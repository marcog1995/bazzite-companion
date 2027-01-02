"""Aliases, SSH command catalog, favorites and running actions."""
from __future__ import annotations

from user_errors import UserError
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

import config_transaction
import manager_actions
import manager_components
import manager_controllers
import manager_core as core
import manager_displays
import manager_keyboard


def get_aliases(*, commands=False):
    result=core.ALIASES.alias_listing(outputs=manager_displays.installed_display_names())
    state=manager_components.installed_components()
    descriptors=core.ALIASES.available_targets() if commands else {}
    custom={f'custom:{name}' for name in manager_actions.available_custom_commands()}
    result['targets']=[t for t in result['targets']
                       if manager_actions.visible_target(t['target'],t.get('category'),state)
                       and (not t['target'].startswith('custom:') or t['target'] in custom)]
    kinds = {}
    names=manager_actions.custom_action_names(result,app_kinds=kinds)
    for target in result['targets']:
        if target['target'].startswith('custom:'):
            if target['target'][7:] in kinds:
                target['appKind']=kinds[target['target'][7:]]
            target['label']=names.get(target['target'][7:],'Custom action')
        target['defaultHoldMs']=core.CONTROLLER.default_hold_ms('target:'+target['target'])
        target['minHoldMs']=core.CONTROLLER.minimum_hold_ms('target:'+target['target'])
        target['defaultAlias']=core.ALIASES.default_alias(target['target'])
        if commands:
            descriptor=descriptors.get(target['target']) or core.ALIASES._hdr_target(target['target'])
            if descriptor:
                target['command']=ssh_target_command(descriptor)
    visible={t['target'] for t in result['targets']}
    result['aliases']=[a for a in result['aliases'] if a['target'] in visible]
    return result


def ssh_target_arguments(descriptor):
    kind, name, *args = descriptor
    prefix = '~/.local/share/bazzite-companion-manager/bin/'
    if kind == 'builtin':
        return [prefix+name, *args]
    if kind == 'custom':
        return [str(core.CUSTOM_BIN/name), *args]
    operation = {'profile':'apply', 'profile-preview':'preview', 'profile-show':'show', 'hdr':'hdr'}[kind]
    return [prefix+'display-profiles', operation, name, *args]


def ssh_target_command(descriptor):
    executable, *args = ssh_target_arguments(descriptor)
    # Keep tilde expansion for the managed bin prefix and quote every argument.
    prefix = '~/' + shlex.quote(executable[2:]) if executable.startswith('~/') else shlex.quote(executable)
    return ' '.join((prefix, *map(shlex.quote,args)))


@core.controller_config_lock()
def save_alias_settings(doc):
    if not isinstance(doc,dict) or set(doc)-{'version','overrides','extra'} or doc.get('version')!=1:
        raise UserError('Invalid alias configuration')
    if not isinstance(doc.get('overrides'),dict) or not isinstance(doc.get('extra'),dict):
        raise UserError('Invalid alias settings')
    if len(doc['overrides'])>256 or len(doc['extra'])>256:
        raise UserError('Too many aliases')
    # Changing an alias name is safe (bindings use stable IDs). Removing the last
    # alias from an assigned action is not: never leave active mappings orphaned.
    future={ 'target:'+t for t in core.ALIASES._registry(preferences=doc)[1].values() }
    current=manager_actions.aliased_target_ids()
    removed=current-future
    if removed:
        for which in ('steam','dualsense','dualshock4','xbox'):
            for binding in manager_controllers.controller_bindings(which):
                if binding.get('action') in removed:
                    raise ValueError('Cannot remove the last alias from an assigned controller action: '+binding['action'])
        for binding in manager_keyboard.get_hotkeys()['bindings']:
            if binding.get('action') in removed:
                raise ValueError('Cannot remove the last alias from an assigned keyboard action: '+binding['action'])
    # Full collision checking includes filesystem and system commands.
    core.ALIASES.validate_aliases(preferences=doc)
    manager_displays.check_profile_references(manager_displays.get_screens()['doc'],preferences=doc)
    with config_transaction.alias_changes():
        backup=core.backup_atomic(core.ALIASES.PREFERENCES,doc)
        result=core.ALIASES.sync_aliases()
        return {'message':result['message'],'backup':backup,**get_aliases()}


@core.controller_config_lock()
def delete_custom_action(action):
    doc=manager_actions.load_custom_actions()
    if action not in doc['actions']:
        raise UserError('Unknown custom action')
    # Do not silently break existing bindings.
    for which in ('steam','dualsense','dualshock4','xbox'):
        if any(b['action'] in (action, 'target:custom:'+action) for b in manager_controllers.controller_bindings(which)):
            raise UserError('Remove this action from controller bindings before unregistering')
    if any(b['action'] in (action, 'target:custom:'+action) for b in manager_keyboard.get_hotkeys()['bindings']):
        raise UserError('Remove this action from keyboard bindings before unregistering')
    script,_=manager_actions.custom_action_entry(doc['actions'][action])
    # Only remove an executable once the last registered variant referencing
    # its filename is deleted. Never traverse or unlink arbitrary paths.
    del doc['actions'][action]
    in_use=any(manager_actions.custom_action_entry(value)[0]==script for value in doc['actions'].values())
    candidate=core.CUSTOM_BIN/script
    if not in_use and candidate.is_symlink():
        raise UserError('Managed action path is a symlink; remove it manually')
    if not in_use and candidate.exists():
        if not candidate.is_file() or candidate.resolve().parent!=core.CUSTOM_BIN.resolve():
            raise UserError('Script is outside the managed actions directory')
    core.ALIASES.validate_aliases(actions=doc)
    backup=core.backup_atomic(manager_actions.custom_actions_path(),doc)
    aliases=core.ALIASES.sync_aliases(actions=doc)
    removed=False
    if not in_use and candidate.is_file():
        try:
            candidate.unlink()
            removed=True
        except OSError as exc:
            # The registry is already saved; report the leftover file clearly.
            raise OSError('Action unregistered, but its script could not be deleted: '+str(exc)) from exc
    message=('Action unregistered and unused managed script removed. ' if removed else
             'Action unregistered; shared script retained. ' if in_use else
             'Action unregistered; script was already absent. ')
    return {'message':message+aliases['message'],
            'backup':backup,'actions':doc['actions'],'scriptDeleted':removed}


def restore_default_aliases(confirmed=False):
    """Restore registry defaults, with the same orphan-protection as alias editing."""
    if confirmed is not True:
        raise UserError('Confirm restoration of default action aliases')
    try:
        result=save_alias_settings({'version':1,'overrides':{},'extra':{}})
    except ValueError as exc:
        if 'Cannot remove the last alias' in str(exc):
            raise ValueError('An active shortcut uses a non-default alias. Reassign or restore that shortcut before restoring default aliases. '+str(exc)) from exc
        raise
    return {'message':'Default action aliases restored. Other settings are unchanged.',
            **{k:v for k,v in result.items() if k in ('aliases','targets','preferences')}}


catalog_action_id = core.catalog_action_id


def informational(component, args):
    operation = (component,Path(args[0]).name,tuple(args[1:]))
    return (operation in {('session','session-switch',('status',)),
                      ('session','session-switch',('--dry-run',)),
                      ('steam','steam-ssh',('restart-steam','--dry-run'))}
            or (operation[:2]==('displays','display-profiles') and
                (args[1:] in (['status'],['list'],['audio-list']) or
                 (len(args)==3 and args[1] in ('preview','show')))))


DISPLAY_NAME_OVERRIDES = {
    'Switch to KDE Plasma': 'Switch to Desktop Mode',
}

SESSION_SWITCHES = (
    ('Switch to KDE Plasma','~/.local/share/bazzite-companion-manager/bin/session-switch plasma','Go from Game Mode to Desktop Mode without restarting Display Manager.','session','', 'Ends the Game Mode session'),
    ('Switch to Game Mode','~/.local/share/bazzite-companion-manager/bin/session-switch game','Go from Desktop Mode to Game Mode without restarting Display Manager.','session','', 'Ends the desktop session'),
)


def ssh_command_catalog(known=None, *, reviewed_cec=False):
    """Single-source SSH command inventory; refreshes saved display profiles and custom actions.

    Entries document a literal command to paste into an SSH client's script
    field. Never execute untrusted text supplied by the browser.
    """
    groups=[]
    state=manager_components.installed_components()
    def add(group, title, commands):
        commands=[entry for entry in commands if manager_components.visible_category(entry[3],state)]
        if not commands:
            return
        groups.append({'id':group, 'title':title, 'entries':[
            {'id':catalog_action_id(group,name,command), 'name':DISPLAY_NAME_OVERRIDES.get(name,name), 'command':command,
             'description':help_text, 'component':component,
             'input':input_type, 'risk':risk}
            for i,(name,command,help_text,component,input_type,risk) in enumerate(commands)]})
    def item(name,cmd,note,component,stdin='',risk=''):
        return (name,cmd,note,component,stdin,risk)
    add('audio','Audio actions',[
        item('Cycle audio output','~/.local/share/bazzite-companion-manager/bin/audio-control cycle-output','Select the next audio sink.','audio'),
        item('Volume +5%','~/.local/share/bazzite-companion-manager/bin/audio-control volume-up','Raise default output volume by 5%.','audio'),
        item('Volume -5%','~/.local/share/bazzite-companion-manager/bin/audio-control volume-down','Lower default output volume by 5%.','audio'),
        item('Mute Audio','~/.local/share/bazzite-companion-manager/bin/audio-control audio-mute','Mute Audio.','audio'),
        item('Unmute Audio','~/.local/share/bazzite-companion-manager/bin/audio-control audio-unmute','Unmute Audio.','audio'),
        item('Mute Microphone','~/.local/share/bazzite-companion-manager/bin/audio-control mic-mute','Mute Microphone.','audio'),
        item('Unmute Microphone','~/.local/share/bazzite-companion-manager/bin/audio-control mic-unmute','Unmute Microphone.','audio'),
        item('Mute/unmute speakers','~/.local/share/bazzite-companion-manager/bin/audio-control volume-mute','Toggle mute for the default output.','audio'),
        item('Cycle microphone','~/.local/share/bazzite-companion-manager/bin/audio-control microphone-cycle','Cycle only available microphone inputs; skip unplugged analog ports and verify the actual change.','audio'),
        item('Mute/unmute microphone','~/.local/share/bazzite-companion-manager/bin/audio-control microphone-mute','Toggle mute for the default microphone.','audio'),
        item('Play/pause media','~/.local/share/bazzite-companion-manager/bin/audio-control media-play-pause','Requires an MPRIS-compatible player and playerctl.','audio'),
        item('Next media track','~/.local/share/bazzite-companion-manager/bin/audio-control media-next','Requires an MPRIS-compatible player and playerctl.','audio'),
        item('Previous media track','~/.local/share/bazzite-companion-manager/bin/audio-control media-previous','Requires an MPRIS-compatible player and playerctl.','audio'),
    ])
    display=[
        item('Display status','~/.local/share/bazzite-companion-manager/bin/display-profiles status','Read the current KDE output status. Desktop Mode is required.','displays'),
        item('List saved layouts','~/.local/share/bazzite-companion-manager/bin/display-profiles list','Show all saved layout names.','displays'),
        item('Audio outputs','~/.local/share/bazzite-companion-manager/bin/display-profiles audio-list','List active and available PipeWire/PulseAudio outputs with matched displays.','displays'),
        item('Edit layouts on PC','~/.local/share/bazzite-companion-manager/bin/display-profiles configure','Interactive editor in the local terminal (or use display-profiles capture NAME over SSH to capture layout + audio automatically).','displays'),
    ]
    has_displays = manager_components.visible_category('displays',state)
    outputs = manager_displays.installed_display_names() if has_displays else []
    profiles = manager_displays.get_screens()['doc']['profiles'] if has_displays else {}
    for name,desc in sorted(profiles.items()):
        display.extend([
            item('Apply: '+name,'~/.local/share/bazzite-companion-manager/bin/display-profiles apply '+shlex.quote(name),'Activate saved display layout. '+str(desc.get('description','')).strip()+' Requires KDE Plasma and connected outputs.','displays','', 'Changes monitor configuration'),
            item('Preview: '+name,'~/.local/share/bazzite-companion-manager/bin/display-profiles preview '+shlex.quote(name),'Dry run: show the KScreen operation without changing outputs.','displays'),
            item('Show: '+name,'~/.local/share/bazzite-companion-manager/bin/display-profiles show '+shlex.quote(name),'Read this layout configuration.','displays'),
        ])
    for output in outputs:
        for operation in ('enable','disable'):
            display.append(item('HDR '+operation.title()+': '+output,
                '~/.local/share/bazzite-companion-manager/bin/display-profiles hdr '+output+' '+operation,
                'Set HDR on this detected display when supported by KDE.','displays','',
                'Changes HDR configuration'))
    try:
        cec = manager_displays.cec_quick_state() if has_displays else {}
    except (OSError, ValueError):
        cec = {}
    if cec.get('actionsAvailable') or reviewed_cec and has_displays:
        ops = set(cec.get('supportedOperations') or ())
        cec_items = [
            ('power-on', 'HDMI-CEC: Power On TV', 'Send HDMI-CEC Image View On to wake the connected TV.'),
            ('standby', 'HDMI-CEC: Standby TV', 'Send HDMI-CEC Standby to turn off the connected TV.'),
            ('active-source', 'HDMI-CEC: Select Input', 'Switch the TV to this PC HDMI input (Active Source).'),
            ('volume-up', 'HDMI-CEC: TV Volume Up', 'Send HDMI-CEC volume up to the TV/receiver.'),
            ('volume-down', 'HDMI-CEC: TV Volume Down', 'Send HDMI-CEC volume down to the TV/receiver.'),
            ('mute', 'HDMI-CEC: TV Mute', 'Toggle HDMI-CEC mute on the TV/receiver.'),
        ]
        for op_key, label, desc in cec_items:
            if reviewed_cec or op_key in ops:
                display.append(item(label,
                    '~/.local/share/bazzite-companion-manager/bin/display-profiles cec ' + op_key,
                    desc, 'displays'))
    add('displays','Display profiles and HDR',display)
    add('steam','Steam management',[
        item('Launch Steam','~/.local/share/bazzite-companion-manager/bin/steam-ssh launch','Start Steam in the current session.','steam'),
        *([item(verb+' All Steam Downloads','~/.local/share/bazzite-companion-manager/bin/steam-ssh '+verb.lower()+'All',
                verb+' the Steam download queue.','steam') for verb in ('Pause','Resume')] if state.get('decky') else []),
        item('Refresh Steam UI','~/.local/share/bazzite-companion-manager/bin/steam-ssh refresh-ui','Refresh the Steam interface.','steam'),
        item('Quit active game','~/.local/share/bazzite-companion-manager/bin/steam-ssh force-quit-game','Force termination may lose unsaved progress.','steam','', 'May lose unsaved game data'),
        item('Restart Steam','~/.local/share/bazzite-companion-manager/bin/steam-ssh restart-steam','Restart the Steam client.','steam','', 'May close running Steam games'),
        item('Restart Gamescope','~/.local/share/bazzite-companion-manager/bin/steam-ssh restart-gamescope','Restart the Gamescope session.','steam','', 'May terminate active session'),
        item('Dry-run Steam action','~/.local/share/bazzite-companion-manager/bin/steam-ssh restart-steam --dry-run','Example preview; replace restart-steam with a supported operation.','steam'),
    ])
    add('system','System actions',[
        item('Screen Lock','~/.local/share/bazzite-companion-manager/bin/steam-ssh screen-lock','Lock the KDE desktop session when supported. Game Mode may not show a lock screen.','steam'),
        item('Bluetooth on','~/.local/share/bazzite-companion-manager/bin/system-control bluetooth on','Enable Bluetooth.','system'),
        item('Bluetooth off','~/.local/share/bazzite-companion-manager/bin/system-control bluetooth off','Disable Bluetooth and disconnect Bluetooth devices.','system','', 'Disconnects Bluetooth devices'),
        item('Bluetooth toggle','~/.local/share/bazzite-companion-manager/bin/system-control bluetooth toggle','Toggle Bluetooth power.','system','', 'May disconnect Bluetooth devices'),
        item('Wi-Fi on','~/.local/share/bazzite-companion-manager/bin/system-control wifi on','Enable Wi-Fi networking.','system'),
        item('Wi-Fi off','~/.local/share/bazzite-companion-manager/bin/system-control wifi off','Disable Wi-Fi networking.','system','', 'Disconnects Wi-Fi connections'),
        item('Wi-Fi toggle','~/.local/share/bazzite-companion-manager/bin/system-control wifi toggle','Toggle Wi-Fi networking.','system','', 'May disconnect Wi-Fi connections'),
        item('Restart Display Manager','~/.local/share/bazzite-companion-manager/bin/system-control display-manager restart',
             'Optional advanced system recovery action. Requires administrator authorization.',
             'display-manager','', 'Immediately ends the graphical session'),
    ])
    add('power','Power management',[
        item('Cancel Power Timer','~/.local/share/bazzite-companion-manager/bin/power-ssh cancel-timer','Cancel Power Timer.','power'),
        item('Power off PC','~/.local/share/bazzite-companion-manager/bin/power-ssh off','Turn off the computer.','power','', 'Powers off immediately'),
        item('Reboot PC','~/.local/share/bazzite-companion-manager/bin/power-ssh reboot','Restart the computer.','power','', 'Reboots immediately'),
        item('Suspend PC','~/.local/share/bazzite-companion-manager/bin/power-ssh suspend','Suspend the computer.','power','', 'Suspends immediately'),
    ])
    add('sessions','Sessions',[
        item('Check session','~/.local/share/bazzite-companion-manager/bin/session-switch status','Report whether Plasma and/or Game Mode is active.','session'),
        *SESSION_SWITCHES,
        item('Session dry-run','~/.local/share/bazzite-companion-manager/bin/session-switch --dry-run','Explain supported transitions; no session change.','session'),
    ])
    add('clipboard','Clipboard / mobile text',[
        item('Send phone clipboard text','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh','iPhone/iPad: Run Script over SSH. Script: ClipboardSend. Input: Clipboard. Pass Input: stdin.','clipboard','iOS/iPadOS: clipboard text sent to SSH stdin (arguments also supported)'),
        item('Send Android clipboard (stdin)','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh','Android Termux: termux-clipboard-get | ssh USER@PC ~/.local/share/bazzite-companion-manager/bin/clipboard-ssh. SSH stdin contains the clipboard text.','clipboard','Android: pipe phone clipboard to SSH stdin'),
        item('Send phone text (--text)','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --text TEXT','Optional explicit text argument; TEXT is a placeholder. If using a shell, quote literal text safely. Never interpolate untrusted clipboard text into shell code.','clipboard','Text passed as the single --text argument'),
        item('Copy PC selection','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --copy','Send Ctrl+C to the focused PC application. This does NOT transfer the PC clipboard to the phone.','clipboard'),
        item('Paste PC clipboard','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --paste','Paste the PC clipboard into the focused field: direct typing in Game Mode, clipboard + keyboard in Plasma.','clipboard'),
        item('Read PC clipboard over SSH','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --read','Print current PC text clipboard to SSH stdout. Avoid reading sensitive clipboard contents in untrusted terminals.','clipboard'),
        item('Safe clipboard probe','~/.local/share/bazzite-companion-manager/bin/clipboard-ssh --probe','Check tools/session and whether clipboard text exists; does not print the text.','clipboard'),
    ])
    custom=[]
    for action,argv in sorted(manager_actions.available_custom_commands().items()):
        cmd=shlex.join(argv)
        custom.append(item(action,cmd,'Your registered executable and fixed arguments. Run only trusted scripts.','custom'))
    add('custom','Custom Actions',custom)
    if known is None:
        known=core.ALIASES.alias_listing(outputs=outputs)
    kinds = {}
    names=manager_actions.custom_action_names(known,app_kinds=kinds)
    for group in groups:
        if group['id']=='custom':
            for entry in group['entries']:
                action=entry['name']
                entry['customAction']=action
                entry['name']=names[action]
                if action in kinds:
                    entry['appKind']=kinds[action]
                entry['generated']=shlex.split(entry['command'])[0]==str(core.CUSTOM_BIN/'bcm-automation.py')
    by_target={t['target']:t for t in known['targets']}
    disabled = {'custom:'+key for key in manager_actions.disabled_registrations()}
    alias_commands=[]
    for entry in known['aliases']:
        alias=entry['name']
        target=entry['target']
        desc=by_target.get(target)
        if target in disabled or not manager_actions.visible_target(target,desc['category'] if desc else 'custom',state):
            continue
        alias_commands.append(item(alias,'~/.local/share/bazzite-companion-manager/bin/'+alias,
            names.get(target[7:], 'Custom action') if target.startswith('custom:') else (desc['label'] if desc else target),
            desc['category'] if desc else 'custom','',
            'May change system state' if desc and desc['risk'] else ''))
    add('aliases','Aliases & SSH',alias_commands)
    # Keep full commands and aliases in the same source for SSH and Run Actions.
    # Keep underlying commands available for local Run Actions, alongside
    # one-word SSH aliases where configured.
    descriptors=core.ALIASES.available_targets()
    by_command={}
    for entry in known['aliases']:
        target=entry['target']
        descriptor=descriptors.get(target) or core.ALIASES._hdr_target(target)
        if descriptor:
            by_command[shlex.join(ssh_target_arguments(descriptor))]=entry['name']
    aliases = {a["name"]: a["target"] for a in known["aliases"]}
    # Prefer exact argv matching over shell-string comparisons.
    for group in groups:
        for entry in group['entries']:
            words=shlex.split(entry['command'])
            descriptor = descriptors.get(aliases.get(entry['name'])) if group['id']=='aliases' else None
            argv = ssh_target_arguments(descriptor) if descriptor else words
            if len(argv)==2 and Path(argv[0]).name=='steam-ssh' and argv[1] in ('pauseAll','resumeAll'):
                entry['steamCommand'] = argv[1]
            if entry['component']=='power' and len(argv)==2 and Path(argv[0]).name=='power-ssh' and argv[1]=='cancel-timer':
                entry['cancelTimer'] = True
            entry['automatable'] = not informational(entry['component'],argv) and entry['component']!='clipboard'
            key=shlex.join(words)
            entry['shortCommand']=entry['name'] if group['id']=='aliases' else by_command.get(key,'')
            if group['id']=='custom':
                entry['shortCommand']=next((a['name'] for a in known['aliases'] if a['target']=='custom:'+entry['customAction']),'')
    # Phone clipboard has two entries with the same command; both may share
    # the single ClipboardSend alias and retain their input descriptions.
    return {'groups':groups,'generated':time.strftime('%Y-%m-%d %H:%M')}


# These flags are UI hints ONLY. They never gate SSH commands or the
# authenticated Run Actions API. The allowlist, authentication and argument
# validation remain independent security checks. Only the browser displays a
# simple prompt for operations that can abruptly terminate the PC session.
HIGH_RISK_TESTS = {
    ('system','Restart Display Manager'),
    ('power','Power off PC'), ('power','Reboot PC'), ('power','Suspend PC'),
    ('steam','Restart Steam'), ('steam','Restart Gamescope'), ('steam','Quit active game'),
    ('sessions','Switch to KDE Plasma'), ('sessions','Switch to Desktop Mode'), ('sessions','Switch to Game Mode'),
}
HIGH_RISK_ALIAS_TARGETS = {
    'builtin:DisplayManagerRestart',
    'builtin:PowerOff', 'builtin:PowerReboot', 'builtin:PowerSuspend',
    'builtin:SteamRestart', 'builtin:GamescopeRestart', 'builtin:SteamQuitGame',
    'builtin:PlasmaDesktop', 'builtin:SteamGameMode',
}


def test_action_requires_confirmation(group,item):
    if (group['id'],item['name']) in HIGH_RISK_TESTS:
        return True
    if group['id']=='aliases':
        return any(a['name']==item['name'] and a['target'] in HIGH_RISK_ALIAS_TARGETS
                   for a in core.ALIASES.alias_listing()['aliases'])
    return False


def test_action_confirmation_phrase(item):
    return 'RESTART DISPLAY MANAGER' if is_display_manager_action(item) else 'EXECUTE'


TEXT_TEST_ENTRIES = {
    ('clipboard','Send phone clipboard text'),
    ('clipboard','Send Android clipboard (stdin)'),
    ('clipboard','Send phone text (--text)'),
}


def is_display_manager_action(item):
    if not item.get('customAction') and item['name']=='Restart Display Manager':
        return True
    return not item.get('customAction') and any(a['name']==item['name'] and a['target']=='builtin:DisplayManagerRestart'
               for a in core.ALIASES.alias_listing()['aliases'])


ACTIONS_FAVORITE_ID = re.compile(r'[a-z]+-[a-f0-9]{12}')


def action_favorites():
    import remote_access
    return remote_access.read(core.CONF/'action-favorites.json', {})


def save_action_favorites(favorites):
    import remote_access
    if (not isinstance(favorites, dict) or len(favorites) > 256 or any(
            not isinstance(key, str) or not ACTIONS_FAVORITE_ID.fullmatch(key) or not isinstance(label, str) or
            len(label) > 64 or any(ord(char) < 32 or ord(char) == 127 for char in label)
            for key, label in favorites.items())):
        raise UserError('Invalid action favorites.')
    remote_access.write(core.CONF/'action-favorites.json', favorites)


@core.controller_config_lock()
def toggle_action_favorite(action, enabled):
    if not isinstance(action, str) or not ACTIONS_FAVORITE_ID.fullmatch(action) or type(enabled) is not bool:
        raise UserError('Choose an action and a favorite setting.')
    favorites = action_favorites()
    if enabled and action not in favorites:
        if not any(item['id'] == action for group in actions_test_catalog()['groups'] for item in group['entries']):
            raise UserError('Choose an action from the menu.')
        favorites[action] = ''
        save_action_favorites(favorites)
    elif not enabled and action in favorites:
        del favorites[action]
        save_action_favorites(favorites)
    return {'favorites':favorites}


def actions_test_catalog(source=None):
    groups=[]
    for group in ssh_command_catalog()['groups'] if source is None else source:
        entries=[]
        for item in group['entries']:
            if ((item['component']=='clipboard' and item['name']=='Read PC clipboard over SSH') or
                (group['id']=='aliases' and any(a['name']==item['name'] and a['target']=='builtin:ClipboardRead'
                       for a in core.ALIASES.alias_listing()['aliases']))):
                continue  # Read sensitive clipboard contents only via an SSH terminal.
            high_risk=test_action_requires_confirmation(group,item)
            entries.append({k:item[k] for k in ('id','name','command','description','component','input','risk')}
                           |({'appKind':item['appKind']} if 'appKind' in item else {})
                           |{'requiresText':((group['id'],item['name']) in TEXT_TEST_ENTRIES or
                                             (group['id']=='aliases' and core.ALIASES.accepts_clipboard_arguments(item['name']))),
                             'highRisk':high_risk,
                             'confirmPhrase':test_action_confirmation_phrase(item) if high_risk else ''})
        groups.append({'id':group['id'],'title':group['title'],'entries':entries})
    return {'groups':groups}


def resolve_test_action(action_id, text_value=''):
    if not isinstance(action_id,str) or not re.fullmatch(r'[a-z]+-[a-f0-9]{12}',action_id):
        raise UserError('Choose an action from the menu')
    # Authorize by the Run Actions allowlist, not the broader SSH catalog.
    # This also prevents a caller guessing the ID of a clipboard-read command.
    catalog=ssh_command_catalog()['groups']
    allowed={e['id'] for g in actions_test_catalog(catalog)['groups'] for e in g['entries']}
    if action_id not in allowed:
        raise UserError('This action cannot be run from the Run Actions page.')
    matches=[(g,e) for g in catalog for e in g['entries'] if e['id']==action_id]
    if len(matches)!=1:
        raise UserError('Action no longer exists. Refresh the menu.')
    group,item=matches[0]
    action_name=item['name']
    is_text=(group['id'],action_name) in TEXT_TEST_ENTRIES or (
        group['id']=='aliases' and core.ALIASES.accepts_clipboard_arguments(action_name))
    if not isinstance(text_value,str) or len(text_value.encode('utf-8'))>32768:
        raise UserError('Text must be at most 32 KiB')
    if is_text and not text_value:
        raise UserError('Enter test text for this clipboard action')
    if not is_text and text_value:
        raise UserError('This action does not accept text input')
    if group['id']=='custom':
        # A registry entry must still exist, be executable and not be a symlink.
        args=manager_actions.custom_script_command(item['customAction'])
        if not args:
            raise UserError('Custom action no longer exists')
    else:
        raw=shlex.split(item['command'])
        prefix='~/.local/share/bazzite-companion-manager/bin/'
        if (not raw or not raw[0].startswith(prefix) or
                not re.fullmatch(r'[A-Za-z][A-Za-z0-9._-]{0,100}',raw[0][len(prefix):])):
            raise UserError('Unsafe action catalog command')
        args=[str(core.BIN/raw[0][len(prefix):]),*raw[1:]]
        if 'TEXT' in args:
            args=[t for t in args if t!='TEXT']
        if is_text:
            # Clipboard transfer with text as literal argv, not through a shell
            # with text as a fixed argv value (not through shell quoting).
            if group['id']=='aliases':
                args=[str(core.BIN/'clipboard-ssh')]
            args+=['--text',text_value]
    # Never evaluate a shell command received from the browser.
    safe_names={'bcm-action','audio-control','clipboard-ssh','display-profiles','steam-ssh',
                'power-ssh','session-switch','system-control'}
    if group['id']=='aliases':
        if action_name not in core.ALIASES.validate_aliases(check_files=False) or (str(core.BIN/action_name)!=args[0] and not is_text):
            raise UserError('Unknown action alias')
    elif group['id']!='custom' and Path(args[0]).name not in safe_names:
        raise UserError('Unrecognized executable')
    high=test_action_requires_confirmation(group,item)
    return item,args,high,is_text


def preview_test_action(action_id, text_value=''):
    item,args,high,is_text=resolve_test_action(action_id,text_value)
    # In previews, never print or store test clipboard contents.
    preview=[*args]
    if is_text:
        preview=preview[:-2]+['--text','[text from input field]']
    return {'name':item['name'], 'command':shlex.join(preview).replace(str(core.HOME), '~'),
            'description':item['description'], 'component':item['component'],
            'installed':Path(args[0]).is_file() and os.access(args[0],os.X_OK),
            'risk':item['risk'], 'highRisk':high,'requiresText':is_text,
            'confirmPhrase':test_action_confirmation_phrase(item) if high else '',
            'output':'PREVIEW ONLY — no command executed.\nCommand: '+shlex.join(preview).replace(str(core.HOME),'~')+
              '\nModule: '+item['component']+'\n'+item['description']+
              ('\nWARNING: '+item['risk'] if item['risk'] else '')+
              ('\nExecutable is not installed. Open Install to add its module.' if not Path(args[0]).is_file() else '')}


def run_test_action(action_id,text_value,confirmed=None,confirmation=None,*,registered=None,wait_for_command=False):
    # registered starts a reviewed automation in this process. Callers above this
    # layer pass automation.start_registered so the catalog never imports it.
    # Browser confirmation is a UI-only courtesy. Never require it here:
    # SSH and other registered action paths must not depend on an interactive
    # browser prompt. Enforce the authenticated allowlist and safe argv below.
    item,args,high,is_text=resolve_test_action(action_id,text_value)
    if item['component']=='steam' and args[1:]==['launch'] and Path(args[0]).name=='steam-ssh':
        import pc_status
        return pc_status.launch_steam()
    if item.get('steamCommand'):
        import steam_bridge
        manager_components.require_component_enabled('steam')
        return steam_bridge.request({'action':item['steamCommand']})
    is_dm_restart=is_display_manager_action(item)
    manager_components.require_component_enabled(item['component'])
    if is_dm_restart:
        manager_components.require_component_enabled('display-manager')
    if not Path(args[0]).is_file() or not os.access(args[0],os.X_OK):
        raise ValueError('Install the '+item['component']+' module first')
    if is_text:
        # Never write clipboard text into temporary scripts or the application log.
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,start_new_session=True)
        return {'pending':True,'message':'Clipboard test action started; check the focused field on your PC.'}
    if is_dm_restart:
        # The action itself checks the separate narrow sudo permission.
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,start_new_session=True)
        return {'pending':True,'message':'Display Manager restart explicitly requested.'}
    if item['component']=='power' and args[-1]!='cancel-timer':
        # Sandboxed LAN clients (NoNewPrivileges=1) use a transient systemd
        # user unit via power-ssh. Check relay-start errors immediately; do not
        # block waiting for suspension or shutdown to complete. For desktop
        # callers preserve the existing fire-and-forget behavior.
        try:
            confined = re.search(r'^NoNewPrivs:\s*1\s*$',
                                 Path('/proc/self/status').read_text(), re.M) is not None
        except OSError:
            confined = False
        if confined:
            outcome=core.script_check(args,6)
            if outcome['code']:
                raise ValueError('Power request failed ('+str(outcome['code'])+'): '+outcome['output'][-1500:])
            return {'pending':True,'message':'Power request submitted.',
                    'output':'The system is processing the requested power action.'}
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,start_new_session=True)
        return {'pending':True,'message':'Power request started.',
                'output':'The system is processing the requested power action.'}
    automation_args = args
    if Path(args[0]).parent==core.BIN and item['component']=='custom':
        target = next((a['target'] for a in core.ALIASES.alias_listing()['aliases']
                       if a['name']==item['name'] and a['target'].startswith('custom:')),None)
        if target:
            automation_args = manager_actions.custom_script_command(target[7:]) or args
    if Path(automation_args[0])==core.CUSTOM_BIN/'bcm-automation.py':
        if registered is not None and registered(automation_args):
            return {'pending':True,'message':'Started. See Apps & Automation for the result.'}
    # Only reviewed read-only commands return a user-facing report.
    if informational(item['component'],args):
        result=core.script_check(args,18)
        if result['code']:
            raise UserError('The information request timed out.' if 'timed out' in result['output']
                             else 'The PC could not read this information.')
        output=result['output'][-10000:].strip().replace(str(core.HOME),'~')
        return {'message':'Action completed.', 'informational':True,'output':output or 'No information returned.'}
    if wait_for_command and args[-1]=='screen-lock' and item['component']=='steam':
        def locked():
            session = core.script_check(['loginctl','show-user',str(os.getuid()),'-p','Display','--value'],2)
            key = session['output'].strip()
            if session['code'] or not re.fullmatch('[a-zA-Z0-9]+',key):
                return False
            status = core.script_check(['loginctl','show-session',key,'-p','Active','-p','Remote','-p','LockedHint'],2)
            return not status['code'] and {'Active=yes','Remote=no','LockedHint=yes'}<=set(status['output'].splitlines())
        if locked():
            return {'message':'Already locked.'}
        outcome = core.script_check(args,18)
        deadline = time.monotonic()+6
        for _ in range(12):
            if locked():
                return {'message':'Screen locked.'}
            if time.monotonic()>=deadline:
                break
            time.sleep(.5)
        if outcome['code']:
            raise UserError('Screen lock failed.')
        return {'pending':True,'message':'Screen lock requested.'}
    if wait_for_command and not high and item['component'] in ('steam','system','session'):
        outcome = core.script_check(args,18)
        if outcome['code']:
            raise UserError('Command failed or timed out.')
        return {'pending':True,'message':'Command accepted. Result unconfirmed.'}
    if high or item['component'] in ('session','steam','system'):
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,start_new_session=True)
        return {'pending':True,'message':'Action started.','output':'Command launched without opening a terminal.'}
    result=core.script_check(args,18)
    if result['code']:
        raise ValueError('Action failed ('+str(result['code'])+'): '+result['output'][-3000:])
    return {'message':'Action completed.', 'output':result['output'][-10000:] or 'Completed successfully (no text output).'}


def _catalog_command_tokens(command):
    """Parse a local command as argv; never delegate text to a shell.

    Exact matching against commands issued by our own catalog means neither
    arbitrary executables nor arbitrary arguments are accepted here.
    """
    if not isinstance(command,str) or len(command)>1024 or not command.strip():
        raise UserError('Enter a complete registered command or alias')
    if any(ord(c)<32 or ord(c)==127 for c in command):
        raise UserError('Commands must be a single line')
    try:
        parts=shlex.split(command, posix=True)
    except ValueError as exc:
        raise ValueError('Invalid command quoting: '+str(exc)) from exc
    if not parts or len(parts)>20:
        raise UserError('Invalid command')
    first=parts[0]
    if first.startswith('~/.local/share/bazzite-companion-manager/bin/'):
        parts[0]=str(core.BIN/first[len('~/.local/share/bazzite-companion-manager/bin/'):])
    elif first.startswith(str(core.BIN)+'/'):
        pass
    elif first.startswith('/') and len(parts)>0 and Path(first).resolve().parent==core.BIN.resolve():
        parts[0]=str(core.BIN/Path(first).name)
    elif re.fullmatch(r'[A-Za-z][A-Za-z0-9-]{0,70}',first) and len(parts)==1:
        if first not in core.ALIASES.validate_aliases(check_files=False):
            raise UserError('Unknown alias. Choose an available action alias.')
        parts[0]=str(core.BIN/first)
    else:
        raise UserError('Use ~/.local/share/bazzite-companion-manager/bin/<registered-command> or a valid action alias')
    # Redirections and pipelines cannot match any registered command. Explicitly
    # reject them for clearer feedback (including cases embedded in an argument).
    if any(x in ('|','||','&&',';','>','>>','<','2>','&') for x in parts):
        raise UserError('Shell operators are not allowed')
    return parts


def resolve_typed_action(command):
    candidate=_catalog_command_tokens(command)
    matches=[]
    for group in ssh_command_catalog()['groups']:
        for entry in group['entries']:
            if entry['input'] and entry['command'].endswith(' --text TEXT'):
                continue  # No pasted private text in logs or process list.
            tokens=shlex.split(entry['command'])
            if tokens and tokens[0].startswith('~/.local/share/bazzite-companion-manager/bin/'):
                tokens[0]=str(core.BIN/tokens[0][len('~/.local/share/bazzite-companion-manager/bin/'):])
            if tokens==candidate:
                matches.append(entry)
    if not matches:
        raise UserError('Command is not registered. Use the catalog or create a Custom Action variant.')
    if any(item['name']=='Read PC clipboard over SSH' or
           (item['name'] in core.ALIASES.validate_aliases(check_files=False) and
            any(a['name']==item['name'] and a['target']=='builtin:ClipboardRead'
                for a in core.ALIASES.alias_listing()['aliases'])) for item in matches):
        raise UserError('Read the PC clipboard in an SSH terminal, not the Run Actions page.')
    # Two phone input formats use the same clipboard transfer command.
    # Preview uses the first deterministic matching action.
    action=matches[0]
    if (action['component']=='clipboard' and
        (action['name'].startswith('Send ') or action['name']=='Send phone clipboard text'
         or (action['name'] in core.ALIASES.validate_aliases(check_files=False)
             and core.ALIASES.accepts_clipboard_arguments(action['name'])))):
        raise UserError('Clipboard receive requires input. Use the action menu with test text or a phone SSH client.')
    return action['id']


def preview_typed_action(command):
    return preview_test_action(resolve_typed_action(command))


def run_typed_action(command,confirmed,confirmation,*,registered=None):
    return run_test_action(resolve_typed_action(command),'',confirmed,confirmation,registered=registered)
