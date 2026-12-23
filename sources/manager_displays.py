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
    if result['canSelect'] and not (core.BIN/'display-ssh').is_file():
        result.update(canSelect=False,message='Install Display Profiles in the Manager to switch outputs.')
    return result


@release_manager.installation_lock()
def select_display(device_id):
    import remote_streaming as capture
    import remote_layout
    display = core.BIN/'display-ssh'
    if not display.is_file():
        raise ValueError('Install Display Profiles in the Manager.')
    capture.require_capture_idle()
    if remote_layout.journal_path().exists():
        raise ValueError('Resolve display recovery before switching displays.')
    live = connected_displays()
    target = next((row for row in live['connected'] if row['id']==device_id and row.get('output')),None)
    if not live['canSelect'] or not target:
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
