"""Wake on Controller, Wake on LAN and the sleep timer."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

import bcm_paths
import manager_components
import manager_core as core
import manager_jobs
import release_manager
import wake_on_controller
import wake_on_lan


def lan_wake_change(profile, action):
    if not isinstance(profile, str) or not wake_on_lan.UUID.fullmatch(profile):
        raise ValueError('Choose an active Ethernet profile.')
    if action not in ('enable', 'restore'):
        raise ValueError('Choose a valid Wake-on-LAN operation.')
    adapter = next((row for row in wake_on_lan.inventory(core.HOME)['adapters'] if row['id'] == profile), None)
    if not adapter or not adapter['canEnable' if action == 'enable' else 'canRestore']:
        raise ValueError('This Wake-on-LAN setting is unavailable. Refresh the Ethernet connections and try again.')
    result = manager_jobs.terminal_action([sys.executable, str(core.LAN_WAKE_HELPER), action, profile],
                             'Wake-on-LAN', track_completion=True)
    return {**result, 'message': 'Complete any authorization prompts in Konsole.'}


_remote_denied = set()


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
    path = wake_on_controller.switch_on_wake_path(core.HOME)
    status_path = wake_on_controller.switch_diagnostic(core.HOME)
    last = ''
    if status_path.is_file() and not status_path.is_symlink():
        try:
            with status_path.open(encoding='utf-8',errors='replace') as status_file:
                last = status_file.read(450).strip()
        except OSError:
            pass
    inventory['sessionSwitch'] = {'enabled':path.is_file(), 'available':wake_switch_available(),
                                  'canTest':wake_reader_available(),
                                  'last':last}
    inventory['categories'] = list(wake_on_controller.DEVICE_CATEGORIES)
    inventory['deviceTypes'] = list(wake_on_controller.DEVICE_TYPE_OPTIONS)
    inventory['resumeWindow'] = wake_on_controller.RESUME_WINDOW
    return inventory


SLEEP_TIMER_DELAYS = (15, 30, 60, 90, 120)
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
    active = False
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data,dict):
            deadline = data.get('deadline')
            target = data.get('monotonicDeadline')
            if isinstance(target,(float,int)):
                adjusted = time.time() + max(0,target-time.monotonic())
                if abs(adjusted-deadline) > 1:
                    deadline = adjusted
            minutes = data.get('minutes')
            if data.get('action') in SLEEP_TIMER_ACTIONS:
                action = data['action']
            active = (isinstance(deadline,(int,float)) and not isinstance(deadline,bool)
                      and 0 < deadline < 10**12
                      and isinstance(minutes,int) and not isinstance(minutes,bool)
                      and minutes in SLEEP_TIMER_DELAYS)
    except (OSError, ValueError, TypeError):
        active = False
    if not active:
        return missing
    result = {'active':True, 'deadline':deadline, 'minutes':minutes}
    if action != 'suspend':
        result['action'] = action
    return result


def start_sleep_timer(minutes, action='suspend'):
    with release_manager.installation_lock(), release_manager.timer_lock():
        return _start_timer(minutes,action)


def _start_timer(minutes,action):
    if isinstance(minutes,bool) or not isinstance(minutes,int) or minutes not in SLEEP_TIMER_DELAYS:
        raise ValueError('Choose 15, 30, 60, 90 or 120 minutes.')
    if action is None:
        action = 'suspend'
    if action not in SLEEP_TIMER_ACTIONS:
        raise ValueError('Choose suspend or shutdown for the sleep timer.')
    manager_components.require_component_enabled('power')
    kind, command = _power_timer_command(action)
    if not Path(command[0]).is_file() or not os.access(command[0], os.X_OK):
        raise ValueError('Install the power module first.')
    path = _sleep_timer_path()
    running = release_manager.timer_state(core.script_check)
    if running is None:
        raise ValueError('Cannot confirm sleep timer status. Retry cancellation before starting a timer.')
    if running:
        release_manager.stop_timer(path,core.script_check)
    delay = minutes * 60
    # A timeout or name collision cannot prove which process owns the unit.
    record = dict(deadline=time.time()+delay, monotonicDeadline=time.monotonic()+delay, minutes=minutes)
    if kind != 'suspend':
        record['action'] = kind
    core.backup_atomic(path, {'pending':True})
    result = core.script_check([
        'systemd-run','--user','--unit=bcm-sleep-timer','--collect',
        '-p',f'RuntimeMaxSec={delay + 120}s','--',
        sys.executable,'-c',SLEEP_TIMER_WORKER,str(delay),*command,
    ],8)
    if result['code']:
        if release_manager.timer_state(core.script_check) is False:
            path.unlink(missing_ok=True)
        raise ValueError('The sleep timer could not start. '+result['output'][-500:])
    try:
        core.backup_atomic(path, record)
    except (OSError,ValueError):
        release_manager.stop_timer(path,core.script_check)
        raise
    status = _timer_status()
    if not status['active'] or status.get('unknown'):
        raise ValueError('Cannot confirm the sleep timer started. Check its status.')
    return status


def cancel_sleep_timer():
    with release_manager.timer_lock():
        release_manager.stop_timer(_sleep_timer_path(),core.script_check)
    return {'active':False, 'deadline':None, 'minutes':None}


def wake_reader_available():
    from importlib.util import find_spec
    return core.installed_universal() and find_spec('gi') is not None


def wake_switch_available():
    return ((core.BIN/'session-switch').is_file() and wake_reader_available()
            and (Path('/sys/power/pm_wakeup_irq').is_file() or Path('/sys/class/wakeup').is_dir())
            and (shutil.which('steamosctl') or shutil.which('steamos-session-select')) is not None)


def set_wake_switch(enabled, confirmed):
    if type(enabled) is not bool or (enabled and confirmed is not True):
        raise ValueError('Confirm switching to Game Mode after a controller wake.')
    if enabled and not wake_switch_available():
        raise ValueError('Install Controller support and Desktop / Game Mode Switch and check kernel support.')
    unit = bcm_paths.GAMEPAD_UNIT
    path = wake_on_controller.switch_on_wake_path(core.HOME)
    with release_manager.installation_lock():
        before = path.is_file()
        if enabled:
            release_manager._atomic_bytes(path,b'enabled\n',0o600)
        else:
            path.unlink(missing_ok=True)
        if core._fresh_status(unit,user=True)=='active':
            result = core.script_check(['systemctl','--user','restart',unit],8)
            if result['code']:
                if before:
                    release_manager._atomic_bytes(path,b'enabled\n',0o600)
                else:
                    path.unlink(missing_ok=True)
                raise ValueError('Could not reload the controller reader.')
    return {'enabled':enabled}


def wake_device_action(key, action, enabled=None, name=None, confirmed=False):
    devices = wake_inventory()['devices']
    row = next((row for row in devices if row['id'] == key), None)
    if row is None:
        raise ValueError('Choose a detected controller or receiver.')
    if action in ('retry','remove'):
        return wake_device_setup(key,action,confirmed)
    if action == 'rename':
        if not isinstance(name,str):
            raise ValueError('Enter a controller name.')
        name = name.strip()
        if len(name) > 64 or (name and not name.isprintable()):
            raise ValueError('Use up to 64 printable characters for the controller name.')
        with wake_on_controller.edit_wake_monitor(core.HOME) as state:
            aliases = state.setdefault('aliases',{})
            if name:
                aliases[key] = name
            else:
                aliases.pop(key,None)
        return {'message':'Controller name saved.' if name else 'Original controller name restored.'}
    if action == 'classify':
        allowed_names = (*wake_on_controller.DEVICE_TYPE_OPTIONS, *wake_on_controller.DEVICE_CLASSES)
        if not row['canClassify'] or name not in allowed_names:
            raise ValueError('Choose a device type for this device.')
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
    if action == 'session':
        if row['classification'] != wake_on_controller.CONTROLLER or type(enabled) is not bool or not wake_switch_available():
            raise ValueError('Game Mode switching is unavailable for this controller.')
        parent = next((device for device in devices if device['id'] == row.get('receiverId')
                       and device.get('steamReceiver')),None)
        receiver = (parent.get('usbReceiver') if parent else
                    row.get('usbReceiver') if row.get('hardwareId') in (None,key) else None)
        wake_on_controller.set_game_mode_permission(core.HOME,key,receiver,enabled,
                                                     hub_receiver=row if row.get('hubWake') else None)
        return {'message':'Game Mode preference saved for this controller.'}
    if action != 'test' or not row['canTest'] or not wake_reader_available():
        raise ValueError('Enable a supported wake path and install controller support to test this device.')
    unit = bcm_paths.GAMEPAD_UNIT
    if core._fresh_status(unit,user=True) != 'active':
        raise ValueError('Start the controller reader before verifying wake.')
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
            raise ValueError('Could not reload the controller reader for the wake test.')
    return {'message':'Wake test ready. Save your work, suspend the PC, and turn on this controller. Refresh Devices after resuming.'}


def controller_audio_action(key, enabled, output_target=None):
    if not isinstance(key, str) or not wake_on_controller.KEY.fullmatch(key) or not key.startswith(('bt-', 'usb-')):
        raise ValueError('Choose a detected controller.')
    if type(enabled) is not bool:
        raise ValueError('Choose whether to enable controller audio output.')
    return wake_on_controller.set_controller_audio(
        core.HOME, key, enabled, output_target=output_target)


def wake_change(key, action, confirmed=False, interval=None):
    if not isinstance(key, str) or not wake_on_controller.KEY.fullmatch(key):
        raise ValueError('Choose a detected controller or receiver.')
    if key.startswith('adapter-') and action in ('interval','default','setup'):
        if action == 'interval':
            wake_on_controller.scan_ticks(interval)
        field = 'setupControllers' if action == 'setup' else 'interval'
        if not any(row['id'] == key and row.get(field) for row in wake_inventory()['adapters']):
            raise ValueError('Enable wake for a Bluetooth controller first.')
        return wake_terminal([sys.executable,str(core.WAKE_HELPER),'--desktop-scan',key,
                              str(interval) if action == 'interval' else action])
    if action not in ('enable', 'disable', 'restore'):
        raise ValueError('Choose a valid wake operation.')
    adapter = key.startswith('adapter-')
    if not adapter:
        return wake_device_setup(key,action,confirmed)
    if adapter and (action == 'disable' or (action == 'enable' and confirmed is not True)):
        raise ValueError('Confirm enabling wake on the selected shared device, or restore its previous setting.')
    row = next((device for device in wake_inventory()['adapters'] if device['id'] == key),None)
    if not row or not row['canRestore' if action == 'restore' else 'canEnable']:
        raise ValueError('This Bluetooth adapter wake setting is unavailable.')
    return wake_terminal([sys.executable,str(core.WAKE_HELPER),'--desktop-usb',key,action])


def wake_device_setup(key, action, confirmed, *, desktop=True):
    if not desktop and (not isinstance(key, str) or not wake_on_controller.KEY.fullmatch(key)
                        or not key.startswith(('bt-', 'usb-'))):
        raise ValueError('Choose a detected device and refresh its wake settings.')
    try:
        with release_manager.installation_lock():
            message = wake_on_controller.change_device(core.HOME,key,action,confirmed=confirmed is True,remote=not desktop)
            if action in ('enable', 'disable'):
                actual = next((d for d in wake_inventory()['devices'] if d['id'] == key), None)
                desired = action == 'enable'
                if (not actual or actual.get('enabled') is not desired or
                        (not actual.get('hubWake') and actual.get('hardwareEnabled') is not desired)):
                    raise ValueError('The device did not confirm the requested wake permission. Refresh Devices & Wake.')
                if not desktop:
                    return {'message':message, 'enabled':actual['enabled']}
            return {'message':message}
    except wake_on_controller.PermissionNeeded as exc:
        if not desktop:
            _remote_denied.add((key, action))
            raise ValueError('Authorize this hardware change in Manager → Devices & Wake.') from exc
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
        raise ValueError('Unknown controller test')
    sec=int(sec)
    if not 10<=sec<=120:
        raise ValueError('Test duration must be 10–120 seconds')
    path=bcm_paths.data_dir(core.HOME)/'controllers/controller-dry-run.sh'
    if not path.is_file():
        raise ValueError('Controller reader not installed yet')
    return manager_jobs.terminal_action(['bash',str(path),str(sec)],'Controller dry-run test')
