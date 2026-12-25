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
    result['gameModeDisplay'] = gamemode_display_state().get('selected', '')
    if game and result.get('connected'):
        result['canSelect'] = any(row.get('output') for row in result['connected'])
        if result['canSelect']:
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
        updated['gameModeDisplay'] = saved.get('selected', target['output'])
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
                raw = line.partition('=')[2].strip()
                parts = [p.strip() for p in raw.split(',') if p.strip() and p.strip() != '*']
                if parts and raw != '*,eDP-1':
                    selected = parts[0]
    supported = bool(shutil.which('gamescope-session-plus'))
    outputs = []
    for name in installed_display_names():
        if name not in outputs:
            outputs.append(name)
    try:
        for row in display_backend().physical_displays(parse_edid=core.DISPLAY_AUDIO._parse_edid).values():
            name = row.get('name', '')
            if name and name not in outputs:
                outputs.append(name)
    except (OSError, ValueError, RuntimeError):
        pass
    session_mode = 'game' if core.STEAM_ACTIONS.gamescope_active() else 'desktop'
    return {
        'supported': supported,
        'selected': selected,
        'sessionMode': session_mode,
        'liveSwitchSupported': False,
        'liveSwitchNote': 'gamescope-session-plus applies OUTPUT_CONNECTOR when starting Game Mode (with automatic fallback if unplugged). Live switching without restarting Game Mode is not exposed because gamescope has no reversible native connector-swap API.',
        'outputs': outputs,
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
    env_file.write_text(f'OUTPUT_CONNECTOR={value},*\n', encoding='utf-8')
    env_file.chmod(0o600)
    return {**gamemode_display_state(), 'message': f'Default Game Mode display set to {value}. Takes effect on the next Game Mode start.'}


CEC_STEAMOS_SETTINGS = {
    'control': ('get-hdmi-cec-control', 'set-hdmi-cec-control', 'Remote control pass-through'),
    'wake_tv': ('get-hdmi-cec-wake-tv', 'set-hdmi-cec-wake-tv', 'Wake TV when PC wakes'),
    'suspend_tv': ('get-hdmi-cec-suspend-tv', 'set-hdmi-cec-suspend-tv', 'Put TV in standby when PC sleeps'),
    'wake_device': ('get-hdmi-cec-wake-device', 'set-hdmi-cec-wake-device', 'Wake PC from TV'),
    'suspend_device': ('get-hdmi-cec-suspend-device', 'set-hdmi-cec-suspend-device', 'Sleep PC when TV enters standby'),
}


def _read_bazzite_cec_mode():
    cfg = Path('/etc/default/cec-control')
    if not cfg.is_file():
        return 'native'
    try:
        for line in cfg.read_text(encoding='utf-8', errors='replace').splitlines():
            line = line.strip()
            if line.startswith('CEC_MODE='):
                val = line.partition('=')[2].strip().strip('"\'').lower()
                if val in ('native', 'dgpu'):
                    return val
    except OSError:
        pass
    return 'native'


def _cec_phys_addr(cec_ctl, device):
    import subprocess
    try:
        res = subprocess.run([cec_ctl, '-d', device], capture_output=True, text=True, timeout=4)
        if res.returncode == 0:
            match = re.search(r'Physical Address\s*:\s*([0-9a-fA-F]\.[0-9a-fA-F]\.[0-9a-fA-F]\.[0-9a-fA-F])', res.stdout)
            if match and match.group(1).lower() != 'f.f.f.f':
                return match.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    return ''


def _cec_probe_devices(cec_ctl, device):
    import subprocess
    found = []
    try:
        res = subprocess.run([cec_ctl, '-d', device, '-S'], capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            cur = None
            for line in res.stdout.splitlines():
                m = re.search(r'Logical Address\s+(\d+)\s+\(([^)]+)\)', line)
                if m:
                    cur = {'logicalAddress': int(m.group(1)), 'type': m.group(2).strip(), 'name': m.group(2).strip()}
                    found.append(cur)
                    continue
                if cur is not None:
                    nm = re.search(r'OSD Name\s*:\s*(.+)', line)
                    if nm and nm.group(1).strip():
                        cur['name'] = nm.group(1).strip()
                    pm = re.search(r'Power Status\s*:\s*(.+)', line)
                    if pm and pm.group(1).strip():
                        cur['powerStatus'] = pm.group(1).strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return found


_CEC_CACHE_TTL = 30.0
_cec_cache = {'at': 0.0, 'value': None}


def invalidate_cec_cache():
    """Clear the cached HDMI-CEC state after mutations or explicit refresh."""
    _cec_cache['at'] = 0.0
    _cec_cache['value'] = None


def cec_quick_state():
    """Fast cached HDMI-CEC capability check for hot catalog/shortcut paths."""
    import time
    now = time.monotonic()
    cached = _cec_cache['value']
    if cached is not None and (now - _cec_cache['at']) < _CEC_CACHE_TTL:
        return cached
    devices = sorted(str(p) for p in Path('/dev').glob('cec*'))
    if not devices:
        # Avoid blocking hot paths (Shortcuts, Automations, Quick Panel) with
        # slow cec-client serial probing when no /dev/cec* kernel device exists.
        fast = {
            'status': 'hardware_unavailable',
            'supportedOperations': [],
            'actionsAvailable': False,
        }
        _cec_cache['at'] = now
        _cec_cache['value'] = fast
        return fast
    return cec_state(force=True)


def cec_state(force=False):
    """Inspect native Bazzite HDMI-CEC tools, mode, service, settings and hardware."""
    import shutil
    import subprocess
    import time
    now = time.monotonic()
    cached = _cec_cache['value']
    if not force and cached is not None and 'toolsAvailable' in cached and (now - _cec_cache['at']) < _CEC_CACHE_TTL:
        return cached
    cec_ctl = shutil.which('cec-ctl')
    cec_client = shutil.which('cec-client')
    steamosctl = shutil.which('steamosctl')
    cec_mode = _read_bazzite_cec_mode()
    devices = sorted(str(p) for p in Path('/dev').glob('cec*'))
    usb_adapters = []
    if not devices and cec_client:
        try:
            probe = subprocess.run([cec_client, '-l'], capture_output=True, text=True, timeout=3)
            if probe.returncode == 0:
                for line in probe.stdout.splitlines():
                    if 'com port:' in line.lower():
                        port = line.split(':', 1)[1].strip()
                        if port:
                            usb_adapters.append(port)
        except (OSError, subprocess.SubprocessError):
            pass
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
    has_hardware = bool(devices or usb_adapters)
    settings = {}
    steamos_state = ''
    if steamosctl and service_active == 'active':
        try:
            st = subprocess.run([steamosctl, 'get-hdmi-cec-state'], capture_output=True, text=True, timeout=3)
            if st.returncode == 0:
                steamos_state = st.stdout.strip().lower()
        except (OSError, subprocess.SubprocessError):
            pass
        for key, (getter, _setter, label) in CEC_STEAMOS_SETTINGS.items():
            try:
                res = subprocess.run([steamosctl, getter], capture_output=True, text=True, timeout=3)
                if res.returncode == 0:
                    val = res.stdout.strip().lower()
                    if val in ('enabled', 'disabled', 'true', 'false'):
                        settings[key] = {'label': label, 'enabled': val in ('enabled', 'true')}
            except (OSError, subprocess.SubprocessError):
                pass
    detected_devices = []
    phys_addr = ''
    if devices and cec_ctl and (service_active == 'active' or cec_mode == 'dgpu'):
        phys_addr = _cec_phys_addr(cec_ctl, devices[0])
        detected_devices = _cec_probe_devices(cec_ctl, devices[0])
    if not has_hardware:
        status = 'hardware_unavailable'
        message = 'No HDMI-CEC adapter (/dev/cec* or Pulse-Eight USB CEC) is attached to this PC.'
    elif cec_mode == 'dgpu' and service_enabled == 'masked':
        status = 'enabled'
        message = 'Bazzite external-adapter HDMI-CEC mode (dgpu) is configured with attached hardware.'
    elif service_enabled == 'masked':
        status = 'disabled'
        message = 'cecd.service is masked. Switch Bazzite CEC mode (ujust cec-mode native) or unmask cecd.service to enable native HDMI-CEC.'
    elif service_active == 'active':
        status = 'enabled'
        message = 'Native Bazzite HDMI-CEC service is active.'
    else:
        status = 'disabled'
        message = 'HDMI-CEC hardware detected, service is currently inactive.'
    supported_ops = []
    if status == 'enabled' and has_hardware and (cec_ctl or steamosctl):
        supported_ops = ['power-on', 'standby', 'active-source']
        if devices and cec_ctl:
            supported_ops.extend(['volume-up', 'volume-down', 'mute'])
    result = {
        'status': status,
        'message': message,
        'cecMode': cec_mode,
        'toolsAvailable': bool(cec_ctl or cec_client or steamosctl),
        'cecCtl': bool(cec_ctl),
        'cecClient': bool(cec_client),
        'steamosctl': bool(steamosctl),
        'steamosState': steamos_state,
        'devices': devices,
        'usbAdapters': usb_adapters,
        'detectedDevices': detected_devices,
        'physicalAddress': phys_addr,
        'settings': settings,
        'service': 'cecd.service',
        'serviceEnabled': service_enabled,
        'serviceActive': service_active,
        'supportedOperations': supported_ops,
        'actionsAvailable': status == 'enabled' and bool(supported_ops),
    }
    _cec_cache['at'] = time.monotonic()
    _cec_cache['value'] = result
    return result


def cec_command(action, setting=None, value=None):
    """Run a bounded native HDMI-CEC action or toggle a supported Bazzite CEC setting."""
    import shutil
    import subprocess
    state = cec_state(force=True)
    if state['status'] == 'hardware_unavailable':
        raise ValueError('No HDMI-CEC adapter is available on this PC.')
    if action == 'enable':
        if state['serviceEnabled'] == 'masked':
            raise ValueError('cecd.service is masked on this system. Use Bazzite ujust cec-mode native to enable native CEC.')
        subprocess.run(['systemctl', '--user', 'enable', '--now', 'cecd.service'], check=True, timeout=10)
        return cec_state(force=True)
    if action == 'disable':
        if state['serviceEnabled'] == 'masked':
            raise ValueError('cecd.service is managed by Bazzite dgpu mode (masked).')
        subprocess.run(['systemctl', '--user', 'disable', '--now', 'cecd.service'], check=True, timeout=10)
        return cec_state(force=True)
    if action == 'setting':
        if setting not in CEC_STEAMOS_SETTINGS or not isinstance(value, bool):
            raise ValueError('Choose a supported HDMI-CEC setting and boolean state.')
        steamosctl = shutil.which('steamosctl')
        if not steamosctl or state['serviceActive'] != 'active':
            raise ValueError('Native SteamOS/Bazzite CEC settings require steamosctl with cecd.service active.')
        setter = CEC_STEAMOS_SETTINGS[setting][1]
        res = subprocess.run([steamosctl, setter, 'enable' if value else 'disable'],
                             capture_output=True, text=True, timeout=8)
        if res.returncode != 0:
            raise ValueError((res.stderr or res.stdout or 'Could not update HDMI-CEC setting.').strip()[:240])
        return {'ok': True, 'action': 'setting', 'setting': setting, 'value': value, 'state': cec_state(force=True)}
    if action not in ('power-on', 'standby', 'active-source', 'volume-up', 'volume-down', 'mute'):
        raise ValueError('Unsupported HDMI-CEC operation.')
    if state['status'] != 'enabled':
        raise ValueError('Enable HDMI-CEC before sending CEC commands.')
    steamosctl = shutil.which('steamosctl')
    if action == 'active-source' and steamosctl and state['serviceActive'] == 'active':
        res = subprocess.run([steamosctl, 'hdmi-cec-make-active'], capture_output=True, text=True, timeout=8)
        if res.returncode == 0:
            return {'ok': True, 'action': action, 'state': cec_state(force=True)}
    if not state['cecCtl'] or not state['devices']:
        raise ValueError('Direct CEC control requires cec-ctl and a /dev/cec* adapter.')
    device = state['devices'][0]
    if action == 'active-source':
        phys = state['physicalAddress'] or _cec_phys_addr('cec-ctl', device)
        if not phys:
            raise ValueError('Could not read the HDMI physical address for this CEC adapter.')
        flags = ['--to', '0', '--active-source', f'phys-addr={phys}']
    else:
        flags = {
            'power-on': ['--to', '0', '--image-view-on'],
            'standby': ['--to', '0', '--standby'],
            'volume-up': ['--to', '0', '--user-control-pressed', 'ui-cmd=volume-up'],
            'volume-down': ['--to', '0', '--user-control-pressed', 'ui-cmd=volume-down'],
            'mute': ['--to', '0', '--user-control-pressed', 'ui-cmd=mute'],
        }[action]
    res = subprocess.run(['cec-ctl', '-d', device, *flags], capture_output=True, text=True, timeout=10)
    if res.returncode != 0:
        raise ValueError((res.stderr or res.stdout or 'HDMI-CEC communication failed.').strip()[:240])
    return {'ok': True, 'action': action, 'state': cec_state(force=True)}
