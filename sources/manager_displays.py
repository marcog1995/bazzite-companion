"""Display detection, saved layout profiles and their audio output."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import shlex
from pathlib import Path

import manager_core as core
import release_manager


def display_backend():
    module=Path(__file__).resolve().parent/'display_discovery.py'
    spec=importlib.util.spec_from_file_location('bazzite_display_discovery',str(module))
    discovery=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(discovery)
    return discovery


def detect_displays():
    return display_backend().discover()


def connected_displays():
    discovery = display_backend()
    game = core.STEAM_ACTIONS.gamescope_active()
    physical = discovery.physical_displays(parse_edid=core.DISPLAY_AUDIO._parse_edid)
    result = discovery.connected_displays(physical, {} if game else discovery.discover(), game=game)
    result['sessionMode'] = 'game' if game else 'desktop'
    result['gameModeDisplay'] = gamemode_display_state().get('output', '')
    if game and result.get('connected'):
        result['canSelect'] = any(row.get('output') for row in result['connected'])
        if result['canSelect'] and not result.get('message'):
            result['message'] = 'Game Mode is active. Selecting a display updates the default Game Mode output for the next session.'
    elif result['canSelect'] and not (core.BIN/'display-ssh').is_file():
        result.update(canSelect=False,message='Install Display Profiles in the Manager to switch outputs.')
    return result


@release_manager.installation_lock()
def select_display(device_id):
    import remote_streaming as capture
    import remote_layout
    live = connected_displays()
    target = next((row for row in live['connected'] if row['id']==device_id and row.get('output')),None)
    if not target:
        raise ValueError(live['message'] or 'This display is no longer available for selection.')
    if live.get('sessionMode') == 'game':
        saved = save_gamemode_display(target['output'])
        updated = connected_displays()
        updated['message'] = (
            f"Saved {target['output']} as the default Game Mode display. "
            'gamescope-session-plus does not support live connector switching, so this takes effect on the next Game Mode start.'
        )
        updated['gameModeDisplay'] = saved.get('output', target['output'])
        return updated
    display = core.BIN/'display-ssh'
    if not display.is_file():
        raise ValueError('Install Display Profiles in the Manager.')
    capture.require_capture_idle()
    if remote_layout.journal_path().exists():
        raise ValueError('Resolve display recovery before switching displays.')
    if not live['canSelect']:
        raise ValueError(live['message'] or 'This display is no longer available for selection.')
    if capture.session_kind()=='wayland':
        physical = {row['output'] for row in live['connected'] if row.get('output')}
        remote_layout.Layout(None,capture.session_kind).select_physical(target['output'],physical,capture.require_capture_idle)
        return connected_displays()
    def apply(args):
        capture.require_capture_idle()
        if remote_layout.journal_path().exists():
            raise ValueError('Display recovery is pending.')
        result = core.script_check([str(display),*args], 8)
        if result['code']:
            raise ValueError('KDE rejected the layout change.')
    return display_backend().select_display(device_id, connected_displays, apply)


def recover_legacy_display_modes(document, live_displays):
    """Replace non-portable numeric mode IDs with the attached monitor's
    currently active resolution/refresh. No display configuration is applied.
    Disconnected or ambiguous outputs are deliberately left untouched.
    """
    converted=copy.deepcopy(document)
    by_name={d['name']:d for d in live_displays
             if d.get('connected') and d.get('enabled')}
    changes=[]
    for profile_name,profile in converted.get('profiles',{}).items():
        for output_name,settings in profile.get('outputs',{}).items():
            raw=str(settings.get('mode',''))
            if not settings.get('enabled') or not re.fullmatch(r'\d+',raw):
                continue
            device=by_name.get(output_name)
            if not device:
                continue
            selected=device.get('currentMode','')
            if selected and any(m.get('value')==selected and m.get('current') for m in device.get('modes',[])):
                settings['mode']=selected
                changes.append(f'{profile_name}/{output_name}: {raw} -> {selected}')
    return converted,changes


@core.controller_config_lock()
def get_screens():
    f=core.CONF/'displays.json'
    from_default=not f.exists()
    if from_default:
        f=core.BASE/'BCM-Toolkit/config/displays.json'
    data=json.loads(f.read_text(encoding='utf-8'))
    core.SCREENS.validate(data)
    changes=[]
    if any(re.fullmatch(r'\d+',str(opt.get('mode','')))
           for profile in data.get('profiles',{}).values()
           for opt in profile.get('outputs',{}).values() if opt.get('enabled')):
        try:
            live=detect_displays().get('displays',[])
            candidate,changes=recover_legacy_display_modes(data,live)
            if changes:
                core.SCREENS.validate(candidate)
                if not from_default:
                    core.backup_atomic(f,candidate)
                    data=candidate
                else:
                    changes=[]  # Package defaults are read-only; do not claim a saved migration.
        except (OSError,RuntimeError,ValueError,KeyError):
            # Keep old values unchanged when discovery is unavailable. Never
            # guess a refresh rate or overwrite a disconnected monitor profile.
            changes=[]
    return {'doc':data,'installed':not from_default,'recoveredModes':changes}


@core.controller_config_lock()
def save_screens(data, baseline=None):
    if baseline is not None and baseline != get_screens()['doc']:
        raise ValueError('The saved display profiles changed. Keep this editor open to review your edits before reloading.')
    data=core.SCREENS.canonical_document(data)
    core.ALIASES.validate_aliases(profiles=data)
    backup=core.backup_atomic(core.CONF/'displays.json',data)
    aliases=core.ALIASES.sync_aliases(profiles=data)
    return {'message':'Screen profiles saved. No display settings were applied. '+aliases['message'],'backup':backup,'doc':data}


def installed_display_names():
    """Get connected KDE output names at runtime; never use stored machine IDs."""
    try:
        discovered=detect_displays()
        return [d['name'] for d in discovered.get('displays',[]) if d.get('connected',True)]
    except (OSError,ValueError,RuntimeError):
        return []


def screen_preview(name, doc=None):
    obj=(core.SCREENS.validate(doc) if doc is not None else get_screens()['doc'])['profiles'].get(name)
    if not obj:
        raise ValueError('Screen profile not found')
    cmd=shlex.join(core.SCREENS.command(obj))
    audio_note=core.DISPLAY_AUDIO.preview_profile_audio(obj)
    return {'command':cmd+'\n'+audio_note,'audioPreview':audio_note,'profile':obj}


def screen_audio_outputs():
    return core.DISPLAY_AUDIO.inventory()


def screen_test_audio(name, doc=None):
    obj=(core.SCREENS.validate(doc) if doc is not None else get_screens()['doc'])['profiles'].get(name)
    if not obj:
        raise ValueError('Screen profile not found')
    return core.DISPLAY_AUDIO.apply_profile_audio(obj, wait_seconds=1.5, settle_seconds=0.0)


def apply_screen(name, confirmed):
    if not confirmed:
        raise ValueError('Confirmation required to apply display settings')
    if not (core.BIN/'display-profiles').is_file():
        raise ValueError('Toolkit not installed: install the core component first')
    if not isinstance(name,str) or not core.SCREENS.PROFILE.fullmatch(name):
        raise ValueError('Invalid profile name')
    if name not in get_screens()['doc']['profiles']:
        raise ValueError('Screen profile does not exist')
    out=core.script_check([str(core.BIN/'display-profiles'),'apply',name],20)
    return {'message':out['output'], 'exit':out['code']}


GAMEMODE_ENV_FILE = core.HOME / '.config/environment.d/90-bcm-gamemode-display.conf'


def gamemode_display_state():
    """Read the default Game Mode display preference and live Gamescope support."""
    import shutil
    env_file = core.HOME / '.config/environment.d/90-bcm-gamemode-display.conf'
    selected = ''
    if env_file.is_file():
        for line in env_file.read_text(encoding='utf-8', errors='replace').splitlines():
            if line.startswith('OUTPUT_CONNECTOR='):
                value = line.partition('=')[2].strip()
                if value and value != '*,eDP-1':
                    selected = value
    supported = bool(shutil.which('gamescope-session-plus'))
    return {
        'supported': supported,
        'selected': selected,
        'liveSwitchSupported': False,
        'liveSwitchNote': 'gamescope-session-plus applies OUTPUT_CONNECTOR when starting Game Mode. Live switching without restarting Game Mode is not exposed because no reversible native API is guaranteed.',
        'outputs': installed_display_names(),
    }


def save_gamemode_display(output_name):
    """Persist or clear the default Game Mode display via environment.d."""
    import re
    env_file = core.HOME / '.config/environment.d/90-bcm-gamemode-display.conf'
    value = str(output_name or '').strip()
    if value and not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,60}', value):
        raise ValueError('Invalid display connector name.')
    if not value:
        env_file.unlink(missing_ok=True)
        return {**gamemode_display_state(), 'message': 'Game Mode display reset to Automatic (Bazzite default).'}
    env_file.parent.mkdir(parents=True, exist_ok=True)
    env_file.write_text(f'OUTPUT_CONNECTOR={value}\n', encoding='utf-8')
    env_file.chmod(0o600)
    return {**gamemode_display_state(), 'message': f'Default Game Mode display set to {value}. Takes effect on the next Game Mode start.'}


def cec_state():
    """Inspect native Bazzite HDMI-CEC tools, service state, and /dev/cec* hardware."""
    import shutil
    import subprocess
    cec_ctl = shutil.which('cec-ctl')
    cec_client = shutil.which('cec-client')
    devices = sorted(str(p) for p in Path('/dev').glob('cec*'))
    service_enabled = 'unknown'
    service_active = 'unknown'
    try:
        en = subprocess.run(['systemctl', '--user', 'is-enabled', 'cecd.service'],
                            capture_output=True, text=True, timeout=5)
        service_enabled = (en.stdout or en.stderr).strip() or 'unknown'
        ac = subprocess.run(['systemctl', '--user', 'is-active', 'cecd.service'],
                            capture_output=True, text=True, timeout=5)
        service_active = (ac.stdout or ac.stderr).strip() or 'unknown'
    except (OSError, subprocess.SubprocessError):
        pass
    if not devices:
        status = 'hardware_unavailable'
        message = 'No HDMI-CEC adapter (/dev/cec*) is attached to this PC.'
    elif service_enabled == 'masked':
        status = 'disabled'
        message = 'cecd.service is masked. Unmask it explicitly to use native Bazzite HDMI-CEC.'
    elif service_active == 'active':
        status = 'enabled'
        message = 'Native Bazzite HDMI-CEC service is active.'
    else:
        status = 'disabled'
        message = 'HDMI-CEC hardware detected, service is currently inactive.'
    return {
        'status': status,
        'message': message,
        'toolsAvailable': bool(cec_ctl or cec_client),
        'cecCtl': bool(cec_ctl),
        'cecClient': bool(cec_client),
        'devices': devices,
        'service': 'cecd.service',
        'serviceEnabled': service_enabled,
        'serviceActive': service_active,
        'actionsAvailable': status == 'enabled' and bool(devices),
    }


def cec_command(action):
    """Run a bounded native HDMI-CEC action only when enabled with hardware present."""
    import subprocess
    state = cec_state()
    if state['status'] == 'hardware_unavailable':
        raise ValueError('No HDMI-CEC adapter (/dev/cec*) is available on this PC.')
    if state['serviceEnabled'] == 'masked':
        raise ValueError('cecd.service is masked on this system. Unmask it first using Bazzite tools.')
    if action == 'enable':
        subprocess.run(['systemctl', '--user', 'enable', '--now', 'cecd.service'], check=True, timeout=10)
        return cec_state()
    if action == 'disable':
        subprocess.run(['systemctl', '--user', 'disable', '--now', 'cecd.service'], check=True, timeout=10)
        return cec_state()
    if action not in ('power-on', 'standby', 'active-source'):
        raise ValueError('Unsupported HDMI-CEC operation.')
    if not state['cecCtl']:
        raise ValueError('cec-ctl is not installed on this system.')
    device = state['devices'][0]
    flags = {
        'power-on': ['--to', '0', '--image-view-on'],
        'standby': ['--to', '0', '--standby'],
        'active-source': ['--to', '0', '--active-source', 'phys-addr=1.0.0.0'],
    }[action]
    res = subprocess.run(['cec-ctl', '-d', device, *flags], capture_output=True, text=True, timeout=10)
    if res.returncode != 0:
        raise ValueError((res.stderr or res.stdout or 'HDMI-CEC communication failed.').strip()[:240])
    return {'ok': True, 'action': action, 'state': cec_state()}
