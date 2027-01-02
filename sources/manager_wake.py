"""Wake on Controller, Wake on LAN and the Power Timer."""
from __future__ import annotations

from user_errors import UserError
import json
import os
import sys
import time
from pathlib import Path

import bcm_paths
import manager_components
import manager_core as core
import manager_displays
import manager_jobs
import release_manager
import wake_on_controller
import wake_on_lan


def lan_wake_change(profile, action):
    if not isinstance(profile, str) or not wake_on_lan.UUID.fullmatch(profile):
        raise UserError('Choose an active Ethernet profile.')
    if action not in ('enable', 'disable', 'restore', 'verify'):
        raise UserError('Choose a valid Wake-on-LAN operation.')
    adapter = next((row for row in wake_on_lan.inventory(core.HOME)['adapters'] if row['id'] == profile), None)
    if not adapter or not adapter.get('can'+action.title()):
        raise UserError('This Wake-on-LAN setting is unavailable. Refresh the Ethernet connections and try again.')
    result = manager_jobs.terminal_action([sys.executable, str(core.LAN_WAKE_HELPER), action, profile],
                             'Wake-on-LAN', track_completion=True)
    return {**result, 'message': 'Complete any authorization prompts in Konsole.'}


_remote_denied = set()


_serialized = core.serialized()


@_serialized
def remote_wake_inventory(*, rescan=False):
    inventory = wake_inventory(rescan=rescan)
    settings = wake_on_controller.wake_monitor_settings(core.HOME)
    records = wake_on_controller.usb_records(wake_on_controller.Host())
    for row in inventory['devices']:
        action = 'disable' if row.get('enabled') else 'enable'
        if rescan:
            _remote_denied.discard((row['id'], action))
        if row.get('canToggle') and ((row['id'], action) in _remote_denied or
                wake_on_controller.remote_requires_admin(row, action, settings, records)):
            row['managerOnly'] = True
    return inventory


def wake_inventory(*, rescan=False):
    inventory = wake_on_controller.inventory(wake_on_controller.Host(), core.HOME, rescan=rescan)
    rules = wake_on_controller.load_json(core.CONF/'automations.json',{})
    filters = [wake_on_controller.referenced_devices(rule) for rule in rules.values()]
    has_audio = any(field in step.get('params',{}) for rule in rules.values()
                    for step in rule.get('steps',[])+rule.get('elseSteps',[]) for field in ('input','output'))
    has_audio |= any(leaf.get('kind') in ('input','output') for rule in rules.values()
                     for clause in rule.get('conditions',{}).get('items',[]) for leaf in clause.get('items',[clause]))
    linked = manager_displays.audio_references() if has_audio and any(
        row.get('audioIdentity') for row in inventory['devices']) else {}
    for row in inventory['devices']:
        refs = wake_on_controller.device_references([row['id']])
        refs.update(linked.get(row.get('audioIdentity'),()))
        row['referenced'] = any(refs.intersection(keys) for keys in filters)
    inventory['sessionSwitch'] = {'canTest':wake_reader_available()}
    inventory['categories'] = list(wake_on_controller.DEVICE_CATEGORIES)
    inventory['deviceTypes'] = list(wake_on_controller.DEVICE_TYPE_OPTIONS)
    inventory['resumeWindow'] = wake_on_controller.RESUME_WINDOW
    return inventory


SLEEP_TIMER_DELAYS = range(1,1441)
SLEEP_TIMER_UNIT = release_manager.SLEEP_TIMER_UNIT
SLEEP_TIMER_WORKER = (
    'import subprocess, sys, time\n'
    'time.sleep(int(sys.argv[1]))\n'
    'subprocess.run(sys.argv[2:], check=False)\n'
)


def _sleep_timer_path():
    return core.CONF/'sleep-timer.json'


SLEEP_TIMER_ACTIONS = {'suspend':'PowerSuspend', 'shutdown':'PowerOff'}


def _power_timer_command(action='suspend'):
    kind = action if action in SLEEP_TIMER_ACTIONS else 'suspend'
    key = SLEEP_TIMER_ACTIONS[kind]
    entry = core.ALIASES.BUILTIN.get(key)
    if not entry or entry[0] != 'power-ssh':
        raise ValueError(f'The {kind} action is unavailable.')
    return kind, [str(core.BIN/entry[0]), *entry[1:]]


def sleep_timer_status():
    with release_manager.timer_lock():
        return _timer_status()


def _sanitize_owner_field(value, limit):
    if not isinstance(value, str):
        return None
    cleaned = ' '.join(value.split())[:limit]
    return cleaned or None


def _timer_status():
    path = _sleep_timer_path()
    inactive = {'active':False, 'deadline':None, 'minutes':None}
    running = release_manager.timer_state(core.script_check)
    if running is None:
        return {**inactive,'unknown':True}
    if not running:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        return inactive
    missing = dict(active=True,unknown=True,deadline=None,minutes=None)
    if path.is_symlink() or not path.is_file():
        return missing
    deadline = minutes = None
    action = 'suspend'
    origin = 'manual'
    owner_id = None
    owner_label = None
    target = None
    active = False
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data,dict):
            deadline = data.get('deadline')
            target = data.get('monotonicDeadline')
            if isinstance(target,(float,int)) and isinstance(deadline,(int,float)):
                adjusted = time.time() + max(0,target-time.monotonic())
                if abs(adjusted-deadline) > 1:
                    deadline = adjusted
            minutes = data.get('minutes')
            if data.get('action') in SLEEP_TIMER_ACTIONS:
                action = data['action']
            if data.get('origin') in ('manual','automation'):
                origin = data['origin']
            if origin == 'automation':
                owner_id = _sanitize_owner_field(data.get('ownerId'), 128)
                owner_label = _sanitize_owner_field(data.get('ownerLabel'), 120)
            active = (isinstance(deadline,(int,float)) and not isinstance(deadline,bool)
                      and 0 < deadline < 10**12
                      and isinstance(minutes,int) and not isinstance(minutes,bool)
                      and minutes in SLEEP_TIMER_DELAYS)
    except (OSError, ValueError, TypeError):
        active = False
    if not active:
        return missing
    result = {'active':True, 'deadline':deadline, 'minutes':minutes, 'origin':origin}
    if isinstance(target,(int,float)):
        result['timerId'] = str(target)
    if action != 'suspend':
        result['action'] = action
    if origin == 'automation':
        if owner_id:
            result['ownerId'] = owner_id
        if owner_label:
            result['ownerLabel'] = owner_label
    return result


def start_sleep_timer(minutes, action='suspend', *, automatic=False, origin=None, owner_id=None, owner_label=None):
    with release_manager.installation_lock(), release_manager.timer_lock():
        return _start_timer(minutes,action,automatic=automatic,origin=origin,owner_id=owner_id,owner_label=owner_label)


def _start_timer(minutes,action,*,automatic=False,origin=None,owner_id=None,owner_label=None):
    if isinstance(minutes,bool) or not isinstance(minutes,int) or minutes not in SLEEP_TIMER_DELAYS:
        raise UserError('Choose 1 to 1440 whole minutes.')
    if action is None:
        action = 'suspend'
    if not isinstance(action,str) or action not in SLEEP_TIMER_ACTIONS:
        raise UserError('Choose suspend or shutdown for the Power Timer.')
    if origin is None:
        effective_origin = 'automation' if automatic else 'manual'
    elif origin in ('manual','automation'):
        effective_origin = origin
    else:
        raise UserError('Invalid Power Timer origin.')
    is_automated = automatic or effective_origin == 'automation'
    if is_automated:
        effective_origin = 'automation'
    manager_components.require_component_enabled('power')
    kind, command = _power_timer_command(action)
    if not Path(command[0]).is_file() or not os.access(command[0], os.X_OK):
        raise UserError('Install the power module first.')
    path = _sleep_timer_path()
    running = release_manager.timer_state(core.script_check)
    if running is None:
        raise UserError('Cannot confirm Power Timer status. Retry cancellation before starting a timer.')
    if running and is_automated:
        raise UserError("Power Timer already active.")
    if running:
        release_manager.stop_timer(path,core.script_check)
    delay = minutes * 60
    # A timeout or name collision cannot prove which process owns the unit.
    record = dict(deadline=time.time()+delay, monotonicDeadline=time.monotonic()+delay,
                  minutes=minutes, origin=effective_origin)
    if kind != 'suspend':
        record['action'] = kind
    if effective_origin == 'automation':
        clean_owner_id = _sanitize_owner_field(owner_id, 128)
        clean_owner_label = _sanitize_owner_field(owner_label, 120)
        if clean_owner_id:
            record['ownerId'] = clean_owner_id
        if clean_owner_label:
            record['ownerLabel'] = clean_owner_label
    core.backup_atomic(path, {'pending':True})
    result = core.script_check([
        'systemd-run','--user','--unit=bcm-sleep-timer','--collect',
        '-p',f'RuntimeMaxSec={delay + 120}s','--',
        sys.executable,'-c',SLEEP_TIMER_WORKER,str(delay),*command,
    ],8)
    if result['code']:
        if release_manager.timer_state(core.script_check) is False:
            path.unlink(missing_ok=True)
        raise ValueError('The Power Timer could not start. '+result['output'][-500:])
    try:
        core.backup_atomic(path, record)
    except (OSError,ValueError):
        release_manager.stop_timer(path,core.script_check)
        raise
    status = _timer_status()
    if not status['active'] or status.get('unknown'):
        raise UserError('Cannot confirm the Power Timer started. Check its status.')
    return status


def download_timer_owner():
    # Cheap prefilter for the automation monitor. Cancellation checks the live
    # unit and its current owner again under timer_lock.
    path = _sleep_timer_path()
    if not path.is_file() or path.is_symlink():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        owner = data.get('ownerId') if isinstance(data,dict) else None
        if data.get('origin')=='automation' and isinstance(owner,str) and owner.startswith('steam-downloads:'):
            return owner, data['monotonicDeadline']-60*data['minutes']
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return None
    return None


def cancel_sleep_timer(*, automatic=False, owner_id=None):
    with release_manager.timer_lock():
        if automatic:
            clean_owner_id = _sanitize_owner_field(owner_id, 128)
            if not clean_owner_id:
                raise UserError('Automation owner ID is required to cancel an automated Power Timer.')
            status = _timer_status()
            if not status.get('active') and not status.get('unknown'):
                return {'active':False, 'deadline':None, 'minutes':None, 'cancelled':False}
            if (status.get('unknown')
                    or status.get('origin') != 'automation'
                    or status.get('ownerId') != clean_owner_id):
                return {**status, 'cancelled':False, 'protected':True}
            release_manager.stop_timer(_sleep_timer_path(),core.script_check)
            return {'active':False, 'deadline':None, 'minutes':None, 'cancelled':True}
        release_manager.stop_timer(_sleep_timer_path(),core.script_check)
    return {'active':False, 'deadline':None, 'minutes':None}


def wake_reader_available():
    from importlib.util import find_spec
    return core.installed_universal() and find_spec('gi') is not None


def wake_device_action(key, action, enabled=None, name=None, confirmed=False):
    devices = wake_inventory()['devices']
    row = next((row for row in devices if row['id'] == key), None)
    if row is None:
        raise UserError('Choose a detected controller or receiver.')
    if action in ('hide','show'):
        if action=='hide' and confirmed is not True:
            raise UserError('Confirm hiding this device.')
        if action=='hide' and row.get('audio',{}).get('enabled') and row['audio'].get('available'):
            raise UserError('Disable the managed audio output before hiding this device.')
        if action=='hide' and (row.get('usesAdapter') or row.get('enabled') and row.get('canToggle')):
            raise UserError('Disable wake for this device before hiding it. Shared hardware may still wake the PC.')
        audio_refs = []
        if action=='hide' and row.get('audioIdentity'):
            audio_refs = manager_displays.audio_references().get(row['audioIdentity'],[])[:128]
        with wake_on_controller.edit_wake_monitor(core.HOME) as state:
            hidden = state.setdefault('hidden',{})
            if action=='hide':
                hidden[key] = True
                if row.get('audioIdentity'):
                    state.setdefault('audioLinks',{})[key] = [row['audioIdentity']]
                if audio_refs:
                    state.setdefault('audioReferences',{})[key] = audio_refs
                state.setdefault('wakeDesired',{})[key] = False
                state.setdefault('rememberedDevices',{})[key] = {
                    'name':row['originalName'],'connection':row['connection'],
                    'automatic':row['automaticClassification'],'names':[]}
                if state.get('test',{}).get('id')==key:
                    state.pop('test')
            else:
                hidden.pop(key,None)
        return {'message':'Device hidden. Shared hardware may still wake the PC.' if action=='hide' else 'Device shown. Wake was not enabled.'}
    if row.get('hidden'):
        raise UserError('Show this device first.')
    if action in ('retry','remove'):
        return wake_device_setup(key,action,confirmed)
    if action == 'rename':
        if not isinstance(name,str):
            raise UserError('Enter a controller name.')
        name = name.strip()
        if len(name) > 64 or (name and not name.isprintable()):
            raise UserError('Use up to 64 printable characters for the controller name.')
        with wake_on_controller.edit_wake_monitor(core.HOME) as state:
            state.setdefault('rememberedDevices',{})[key] = {
                'name':row['originalName'],'connection':row['connection'],
                'automatic':row['automaticClassification'],'names':[]}
            aliases = state.setdefault('aliases',{})
            if name:
                aliases[key] = name
            else:
                aliases.pop(key,None)
        return {'message':'Controller name saved.' if name else 'Original controller name restored.'}
    if action == 'classify':
        allowed_names = (*wake_on_controller.DEVICE_TYPE_OPTIONS, *wake_on_controller.DEVICE_CLASSES)
        if not row['canClassify'] or name not in allowed_names:
            raise UserError('Choose a device type for this device.')
        with wake_on_controller.edit_wake_monitor(core.HOME) as state:
            saved = state.setdefault('classifications', {})
            if name == 'Automatic':
                saved.pop(key,None)
            else:
                legacy_cls = wake_on_controller.DEVICE_TYPE_TO_CLASS.get(name, name)
                device_type = name if name in wake_on_controller.DEVICE_TYPE_TO_CLASS else (
                    'Controller' if name == wake_on_controller.CONTROLLER else 'Other Device')
                saved[key] = {'classification':legacy_cls, 'deviceType':device_type, 'device':{
                    'name':row['originalName'],'connection':row['connection'],'names':row['names'],
                    'automatic':row['automaticClassification'],'usbModel':row['usbModel'],
                    'usbReceiver':row.get('usbReceiver')}}
        return {'message':'Device type saved.'}
    if action != 'test' or not row['canTest'] or not wake_reader_available():
        raise UserError('Enable a supported wake path and install controller support to test this device.')
    unit = bcm_paths.GAMEPAD_UNIT
    if core._fresh_status(unit,user=True) != 'active':
        raise UserError('Start the controller reader before verifying wake.')
    test = {'id':key, 'status':'pending', 'started':time.time_ns(),
            'device':{'name':row.get('originalName',row['name']), 'connection':row['connection'],
                      'names':row['names']}}
    with release_manager.installation_lock():
        with wake_on_controller.edit_wake_monitor(core.HOME) as settings:
            previous = settings.get('test')
            settings['test'] = test
        if core.script_check(['systemctl','--user','restart',unit],8)['code']:
            with wake_on_controller.edit_wake_monitor(core.HOME) as settings:
                if settings.get('test') == test:
                    settings['test'] = previous
            raise UserError('Could not reload the controller reader for the wake test.')
    return {'message':'Wake test ready. Save your work, suspend the PC, and turn on this controller. Refresh Devices after resuming.'}


def controller_audio_action(key, enabled, output_target=None):
    if not isinstance(key, str) or not wake_on_controller.KEY.fullmatch(key) or not key.startswith(('bt-', 'usb-')):
        raise UserError('Choose a detected controller.')
    if key in wake_on_controller.wake_monitor_settings(core.HOME).get('hidden',{}):
        raise UserError('Show this device first.')
    if type(enabled) is not bool:
        raise UserError('Choose whether to enable controller audio output.')
    return wake_on_controller.set_controller_audio(
        core.HOME, key, enabled, output_target=output_target)


def wake_change(key, action, confirmed=False, interval=None):
    if not isinstance(key, str) or not wake_on_controller.KEY.fullmatch(key):
        raise UserError('Choose a detected controller or receiver.')
    if key.startswith('adapter-') and action in ('interval','default','setup'):
        if action == 'interval':
            wake_on_controller.scan_ticks(interval)
        field = 'setupControllers' if action == 'setup' else 'interval'
        if not any(row['id'] == key and row.get(field) for row in wake_inventory()['adapters']):
            raise UserError('Enable wake for a Bluetooth controller first.')
        return wake_terminal([sys.executable,str(core.WAKE_HELPER),'--desktop-scan',key,
                              str(interval) if action == 'interval' else action])
    if action not in ('enable', 'disable', 'restore', 'verify'):
        raise UserError('Choose a valid wake operation.')
    adapter = key.startswith('adapter-')
    if not adapter:
        return wake_device_setup(key,action,confirmed)
    if adapter and (action == 'disable' or (action == 'enable' and confirmed is not True)):
        raise UserError('Confirm enabling wake on the selected shared device, or restore its previous setting.')
    row = next((device for device in wake_inventory()['adapters'] if device['id'] == key),None)
    if not row or not row['canRestore' if action == 'restore' else 'canEnable']:
        raise UserError('This Bluetooth adapter wake setting is unavailable.')
    return wake_terminal([sys.executable,str(core.WAKE_HELPER),'--desktop-usb',key,action])


@_serialized
def wake_device_setup(key, action, confirmed, *, desktop=True):
    if not desktop and (not isinstance(key, str) or not wake_on_controller.KEY.fullmatch(key)
                        or not key.startswith(('bt-', 'usb-'))):
        raise UserError('Choose a detected device and refresh its wake settings.')
    try:
        with release_manager.installation_lock():
            message = wake_on_controller.change_device(core.HOME,key,action,confirmed=confirmed is True,remote=not desktop)
            if action in ('enable', 'disable'):
                actual = next((d for d in wake_inventory()['devices'] if d['id'] == key), None)
                desired = action == 'enable'
                if (not actual or actual.get('enabled') is not desired or
                        (not actual.get('hubWake') and actual.get('hardwareEnabled') is not desired)):
                    raise UserError('The device did not confirm the requested wake permission. Refresh Devices & Wake.')
                if not desktop:
                    return {'message':message, 'enabled':actual['enabled']}
            return {'message':message}
    except wake_on_controller.PermissionNeeded as exc:
        if not desktop:
            _remote_denied.add((key, action))
            raise UserError('Authorize this hardware change in Manager → Devices & Wake.') from exc
        return wake_terminal([sys.executable,str(core.WAKE_HELPER),'--desktop-device',key,action,
                              *(['--confirm-shared'] if confirmed is True else [])])


def wake_terminal(argv):
    result = manager_jobs.terminal_action(argv, 'Wake-on-Controller', track_completion=True)
    return {**result, 'message': 'Complete any authorization prompts in Konsole.'}


def wake_install_dependencies():
    if not wake_inventory()['packages']:
        return {'message': 'No additional Wake-on-Controller packages are needed.'}
    return wake_terminal([sys.executable, str(core.CORE_INSTALLER), '--wake-dependencies'])


def test_controller(which,sec):
    if which not in ('steam','universal'):
        raise UserError('Unknown controller test')
    sec=int(sec)
    if not 10<=sec<=120:
        raise UserError('Test duration must be 10–120 seconds')
    path=bcm_paths.data_dir(core.HOME)/'controllers/controller-dry-run.sh'
    if not path.is_file():
        raise UserError('Controller reader not installed yet')
    return manager_jobs.terminal_action(['bash',str(path),str(sec)],'Controller dry-run test')


def update_sleep_timer(data):
    if data.get('cancel') is True:
        return cancel_sleep_timer()
    if 'action' in data:
        return start_sleep_timer(data.get('minutes'), data.get('action'))
    return start_sleep_timer(data.get('minutes'))
