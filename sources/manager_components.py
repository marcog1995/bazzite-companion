"""Installed components, feature activation and health."""
from __future__ import annotations

import json
import subprocess
import sys
import threading

import bcm_paths
import host_dependencies
import manager_core as core
import manager_jobs
import release_manager
from components import CONTROLLER_RUNTIME, FEATURES, FEATURE_FOR_COMPONENT, SCRIPTS, has_scripts
from release_manager import KEYBOARD_UNITS


def file_transfer_ready():
    import remote_access
    backend = bcm_paths.data_dir(core.HOME)/'backend'
    return (remote_access.addon_installed() and (remote_access.app_directory()/'file-transfer.js').is_file()
            and (backend/'file_transfer.py').is_file()
            and core.installed_backend_at_least((1, 0, 4))
            and (core.installed_backend_at_least((1, 0, 6)) or has_scripts(core.BIN,'clipboard')))


def decky_plugin_installed():
    """Only treat this application's plugin directory as an installed plugin."""
    path=core.DECKY_PATH/'plugin.json'
    if (core.DECKY_PATH.is_symlink() or path.is_symlink() or not path.is_file() or
        any(not (core.DECKY_PATH/name).is_file() or (core.DECKY_PATH/name).is_symlink()
            for name in ('main.py','bridge.py','dist/index.js'))):
        return False
    try:
        info=json.loads(path.read_text(encoding='utf-8'))
        return isinstance(info,dict) and info.get('name') in bcm_paths.DECKY_NAMES
    except (ValueError, OSError):
        return False


def installed_components():
    import remote_access
    import remote_streaming
    return {
      **{component:has_scripts(core.BIN,component) for component in SCRIPTS if component != CONTROLLER_RUNTIME},
      # Legacy installations without a component list can use the owned shell block.
      'ssh': release_manager.managed_ssh_installed(),
      'keyboard': any(core.status(unit) not in ('unknown','not-installed') for unit in KEYBOARD_UNITS),
      'display-manager': core.display_manager_installed(),
      'decky': decky_plugin_installed(),
      'bcm-remote': remote_access.addon_installed(),
      'remote-streaming': remote_access.addon_installed() and remote_streaming.installed(),
    }


def component_enabled(component, states=None, disabled=None):
    """Effective activation state, distinct from whether module files exist."""
    import component_state
    states = states if states is not None else installed_components()
    key = component if component in FEATURES else FEATURE_FOR_COMPONENT.get(component)
    if component in FEATURES:
        present = all((core.installed_universal() if provider == CONTROLLER_RUNTIME else states.get(provider, False))
                      for provider in FEATURES[component])
        if component == 'file-transfer':
            present = present and file_transfer_ready()
    elif component == CONTROLLER_RUNTIME:
        present = core.installed_universal()
    else:
        present = bool(states.get(component, False))
    if key is None:
        return component in (None, 'other', 'custom') or present
    if not present:
        return present
    if disabled is None:
        disabled = set(component_state.read(core.HOME)['disabled'])
    if key == 'bcm-remote':
        from service_maintenance import remote_paused
        return key not in disabled and not remote_paused(core.HOME)
    if key in disabled:
        return False
    for provider in FEATURES.get(key,()):
        provider_key=FEATURE_FOR_COMPONENT.get(provider)
        if provider == 'bcm-remote':
            from service_maintenance import remote_paused
            if remote_paused(core.HOME) or provider_key in disabled:
                return False
        elif provider_key and provider_key != key and provider_key in disabled:
            return False
    return True


def require_component_enabled(component):
    """Reject an operation at its execution boundary if its feature is paused."""
    if not component_enabled(component):
        raise ValueError('This feature is disabled in System Management → Settings.')


def _component_runtime_failed(key):
    units = []
    if key == 'bcm-remote':
        units = [bcm_paths.REMOTE_UNIT]
    elif key == 'controller-input':
        units = [bcm_paths.STEAM_UNIT, bcm_paths.GAMEPAD_UNIT]
    elif key == 'keyboard-shortcuts':
        units = list(KEYBOARD_UNITS)
    for unit in units:
        try:
            if core.status(unit) == 'failed':
                return True
        except (OSError, ValueError):
            continue
    return False


def _component_configuration_required(key):
    if key == 'remote-streaming':
        try:
            import remote_streaming
            return not bool(remote_streaming.settings().get('appId'))
        except (OSError, ValueError, ImportError):
            return False
    if key == 'bcm-remote':
        try:
            import remote_access
            return not any(bool(config.get('enabled'))
                           for config in remote_access.connections().values()
                           if isinstance(config, dict))
        except (OSError, ValueError, TypeError, ImportError):
            return False
    return False


def component_health(states=None, *, cache=None):
    import component_state
    from service_maintenance import remote_paused
    states = states if states is not None else installed_components()
    entries = {}
    disabled = set(component_state.read(core.HOME)['disabled'])
    missing_map = host_dependencies.missing_by_feature(FEATURES.keys(), cache=cache)
    pending_map = host_dependencies.pending_by_feature(FEATURES.keys(), cache=cache)
    pending_removal_map = host_dependencies.pending_removal_by_feature(
        FEATURES.keys(), cache=cache)
    for key, providers in FEATURES.items():
        installed = all((core.installed_universal() if provider == CONTROLLER_RUNTIME else states.get(provider, False))
                        for provider in providers)
        if key == 'file-transfer':
            installed = installed and file_transfer_ready()
        enabled = installed and component_enabled(key,states,disabled)
        desired = key not in disabled and (key != 'bcm-remote' or not remote_paused(core.HOME))
        pending_removal = pending_removal_map.get(key, [])
        missing = [name for name in missing_map.get(key, [])
                   if name not in set(pending_removal)]
        pending = pending_map.get(key, [])
        if not installed:
            state = 'missing'
            health = 'not-installed'
        elif not enabled or not desired:
            state = 'disabled'
            health = 'disabled'
        elif pending:
            state = 'pending-install'
            health = 'pending-reboot'
        elif pending_removal:
            state = 'pending-removal'
            health = 'pending-removal'
        elif missing:
            state = 'missing'
            health = 'missing-dependencies'
        elif _component_runtime_failed(key):
            state = 'failed'
            health = 'failed'
        elif _component_configuration_required(key):
            state = 'configuration-required'
            health = 'configuration-required'
        else:
            state = 'installed'
            health = 'healthy'
        entries[key] = {'installed': installed, 'enabled': enabled, 'desired': desired,
                        'health': health,
                        'state': state,
                        'stateLabel': host_dependencies.STATE_LABELS.get(state, state),
                        'missing': missing, 'pending': pending,
                        'pendingRemoval': pending_removal}
    return entries


def visible_category(category, states=None):
    """Central module visibility shared by desktop, LAN and Decky APIs."""
    states=states if states is not None else installed_components()
    category={'sessions':'session','display':'displays','screen':'displays','controllers':CONTROLLER_RUNTIME}.get(category,category)
    if category in ('custom','other',None):
        return True
    present = core.installed_universal() if category == CONTROLLER_RUNTIME else bool(states.get(category,False))
    if not present:
        return False
    key = FEATURE_FOR_COMPONENT.get(category)
    if key is None:
        return True
    import component_state
    return component_state.enabled(key, core.HOME)


_COMPONENT_ACTIVATION_LOCK = threading.RLock()


def set_component_activation(feature, enabled):
    """Change a feature's desired state after verifying its installed owner."""
    with _COMPONENT_ACTIVATION_LOCK:
        return _set_component_activation(feature,enabled)


def _set_component_activation(feature, enabled):
    import component_state
    import service_maintenance
    if type(enabled) is not bool:
        raise ValueError('Choose an enabled or disabled state.')
    current = component_health().get(feature)
    if current is None or not current['installed']:
        raise ValueError('This feature is not installed or its dependencies are unavailable.')
    if enabled and current['health'] == 'missing-dependencies':
        raise ValueError('Install or restore the missing dependencies before enabling this feature.')
    if feature in ('decky', 'bcm-remote'):
        if feature == 'decky':
            raise ValueError('Decky Loader is shared with other plugins and cannot be paused by Bazzite Companion.')
        return service_maintenance.set_enabled(bcm_paths.REMOTE_UNIT, enabled, core.HOME)
    if feature == 'keyboard-shortcuts':
        prior = component_state.enabled(feature, core.HOME)
        if not enabled:
            component_state.set_enabled(feature, False, core.HOME)
        def finish(result):
            try:
                component_state.set_enabled(feature, enabled if result.get('success') else prior, core.HOME)
            except (OSError,ValueError):
                pass
        try:
            return manager_jobs.terminal_action(
                [sys.executable, str(core.SERVICE_MAINTENANCE),
                 '--enable' if enabled else '--disable', KEYBOARD_UNITS[0]],
                'Change keyboard shortcut service', track_completion=True, on_completion=finish)
        except Exception:
            # No completion callback runs if Konsole cannot start the job.
            if not enabled:
                component_state.set_enabled(feature, prior, core.HOME)
            raise
    if feature == 'controller-input':
        units=(bcm_paths.STEAM_UNIT,bcm_paths.GAMEPAD_UNIT)
        before={unit:service_maintenance.unit_info(unit,core.HOME) for unit in units}
        before={unit:info for unit,info in before.items() if info['installed']}
        if not before:
            raise ValueError('Controller input services are not installed.')
        desired_before={unit:info['enablement']=='enabled' for unit,info in before.items()}
        prior = component_state.enabled(feature,core.HOME)
        if not enabled:
            component_state.set_enabled(feature,False,core.HOME)
        changed=[]
        try:
            for unit in before:
                service_maintenance.set_enabled(unit,enabled,core.HOME)
                changed.append(unit)
        except (OSError,ValueError,RuntimeError):
            for unit in reversed(changed):
                try:
                    service_maintenance.set_enabled(unit,desired_before[unit],core.HOME)
                except (OSError,ValueError,RuntimeError):
                    pass
            if not enabled:
                component_state.set_enabled(feature,prior,core.HOME)
            raise
        component_state.set_enabled(feature,enabled,core.HOME)
        return {'feature':feature,'enabled':enabled,'services':list(before)}
    previous = component_state.enabled(feature, core.HOME)
    if feature == 'remote-streaming' and not enabled:
        import remote_streaming
        with release_manager.installation_lock():
            component_state.set_enabled(feature,False,core.HOME)
            try:
                remote_streaming.stop_and_restore()
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                component_state.set_enabled(feature,previous,core.HOME)
                raise
    elif feature == 'system-power' and not enabled:
        with release_manager.installation_lock():
            release_manager.retire_timer(core.CONF)
            component_state.set_enabled(feature,False,core.HOME)
    elif feature == 'file-transfer':
        import file_transfer
        with file_transfer.maintenance_gate(exclusive=True):
            component_state.set_enabled(feature,enabled,core.HOME)
    else:
        component_state.set_enabled(feature,enabled,core.HOME)
    return {'feature':feature,'enabled':enabled}
