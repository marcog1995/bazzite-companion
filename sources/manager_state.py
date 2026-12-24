"""Dashboard state, reboot reconciliation and the restart notice."""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import bcm_paths
import host_dependencies
import manager_actions
import manager_components
import manager_controllers
import manager_core as core
import manager_remote
import release_manager
import remote_acme
import wake_on_controller
from components import (
    CONTROLLER_RUNTIME,
    FEATURE_FOR_COMPONENT,
    PACKAGE_CHOICES,
    PACKAGE_REGISTRY,
    PACKAGE_REQUIREMENTS,
)
from release_manager import KEYBOARD_UNITS

_REBOOT_RECONCILE_LOCK = threading.RLock()
_LAST_RECONCILIATION = {}


def _boot_marker_path():
    return core.HOME/'.local/state/bazzite-companion-manager/last-boot-id'


def _read_boot_marker():
    path = _boot_marker_path()
    try:
        if path.is_symlink() or not path.is_file():
            return ''
        return path.read_text(encoding='ascii').strip()[:64]
    except OSError:
        return ''


def _write_boot_marker(boot_id):
    if not boot_id:
        return
    path = _boot_marker_path()
    try:
        if path.parent.is_symlink() or path.is_symlink():
            return
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix='.last-boot-', dir=path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='ascii') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(boot_id+'\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            Path(temp).unlink(missing_ok=True)
    except OSError:
        return


def _start_owned_service(unit, *, user):
    prefix = ['systemctl','--user'] if user else ['systemctl']
    current = core.script_check([*prefix,'is-active','--quiet',unit], 4)
    if current['code'] == 0:
        return {'unit':unit,'user':user,'result':'already-running','success':True}
    result = core.script_check([*prefix,'start',unit], 8)
    if result['code'] and not user:
        result = core.script_check(['sudo','-n',*prefix,'start',unit], 8)
    return {'unit':unit,'user':user,
            'result':'started' if result['code'] == 0 else 'failed',
            'success':result['code'] == 0}


def activate_owned_services_after_reboot():
    """Verify and start enabled owned services without overriding pauses."""
    import component_state
    from service_maintenance import remote_paused
    outcomes = []

    def start(unit, *, user, feature=None, condition=None, label=''):
        path = (core.HOME/'.config/systemd/user'/unit if user
                else core.SYSTEM_UNIT_DIR/unit)
        if not path.is_file() or not bcm_paths.owns_unit(path):
            return
        if feature is not None and not component_state.enabled(feature, core.HOME):
            outcomes.append({'unit':unit,'user':user,'result':'disabled','success':False,
                             'label':label})
            return
        if condition is not None and not condition():
            outcomes.append({'unit':unit,'user':user,'result':'unavailable','success':False,
                             'label':label})
            return
        if feature == 'bcm-remote' and remote_paused(core.HOME):
            outcomes.append({'unit':unit,'user':user,'result':'paused','success':False,
                             'label':label})
            return
        outcome = _start_owned_service(unit, user=user)
        outcome['label'] = label
        outcomes.append(outcome)

    def ydotool_ready():
        return bool(host_dependencies.command_available('ydotoold')
                    or Path('/usr/bin/ydotoold').is_file())

    def ydotool_enabled():
        return (component_state.enabled('clipboard', core.HOME)
                or component_state.enabled('remote-input', core.HOME))

    start(bcm_paths.REMOTE_UNIT, user=True, feature='bcm-remote', label='Remote')
    start(bcm_paths.STEAM_UNIT, user=True, feature='controller-input',
          label='Steam Controller shortcuts')
    start(bcm_paths.GAMEPAD_UNIT, user=True, feature='controller-input',
          label='Gamepad shortcuts')
    start(bcm_paths.YDOTOOL_UNIT, user=False, condition=lambda: ydotool_ready() and ydotool_enabled(),
          label='ydotool input daemon')
    for unit in KEYBOARD_UNITS:
        start(unit, user=False, feature='keyboard-shortcuts', label='Keyboard shortcuts')
    return outcomes


def _reconcile_after_reboot_snapshot(snapshot):
    global _LAST_RECONCILIATION
    with _REBOOT_RECONCILE_LOCK:
        if not isinstance(snapshot, dict) or not snapshot.get('available'):
            return {}
        changes = host_dependencies.pending_package_changes(snapshot)
        pending = bool(changes['pendingInstall'] or changes['pendingRemoval'])
        boot_id = host_dependencies.current_boot_id()
        previous_boot_id = _read_boot_marker()
        try:
            saved = host_dependencies.read_reboot_state(core.HOME)
        except (OSError, ValueError):
            saved = {}
        config_present = bcm_paths.config_dir(core.HOME).is_dir()
        if pending:
            if config_present and previous_boot_id != boot_id:
                _write_boot_marker(boot_id)
            _LAST_RECONCILIATION = {}
            return {'performed':False,'pending':True,'services':[]}
        should_reconcile = bool(saved) or bool(
            previous_boot_id and boot_id and previous_boot_id != boot_id)
        if config_present and previous_boot_id != boot_id:
            _write_boot_marker(boot_id)
        if not should_reconcile:
            return {'performed':False,'pending':False,'services':[]}
        services = activate_owned_services_after_reboot()
        try:
            host_dependencies.clear_reboot_state(core.HOME)
        except OSError:
            pass
        with core._SERVICE_CACHE_LOCK:
            core._SERVICE_CACHE.clear()
        verification_cache = {'__rpm_ostree_state__': snapshot}
        components = manager_components.installed_components()
        feature_states = manager_components.component_health(components, cache=verification_cache)
        verification = host_dependencies.dependency_report(
            components, feature_states, cache=verification_cache)
        outcome = {
            'performed': True,
            'pending': False,
            'reason': 'saved-reboot-state-resolved' if saved else 'boot-id-changed',
            'bootId': boot_id,
            'services': services,
            'verified': True,
            'dependenciesVerified': True,
            'missingDependencies': [entry['name'] for entry in verification['missingRequired']],
            'pendingDependencies': [entry['name']
                                    for entry in verification['pendingInstallRequired']],
            'componentStates': {key: info['stateLabel']
                                for key, info in feature_states.items()
                                if info.get('installed')},
            'completedAt': int(time.time()),
        }
        _LAST_RECONCILIATION = outcome
        return outcome


def reconcile_after_reboot(snapshot=None):
    """Run post-reboot verification and owned-service activation."""
    snapshot = snapshot if snapshot is not None else host_dependencies.rpm_ostree_state()
    return _reconcile_after_reboot_snapshot(snapshot)


def _reboot_notice(report, snapshot, feature_states):
    runtime = host_dependencies.live_reboot_status(core.HOME, snapshot=snapshot, report=report)
    packages = set(runtime.get('packages', []))
    affected_ids = set()
    capabilities = {host_dependencies.PACKAGE_CAPABILITIES[package] for package in packages
                    if package in host_dependencies.PACKAGE_CAPABILITIES}
    for entry in report.get('entries', []):
        if entry.get('package') not in packages or entry.get('package') in host_dependencies.PACKAGE_CAPABILITIES:
            continue
        if entry.get('status') not in ('pending-install', 'pending-removal'):
            continue
        for item in entry.get('features', entry.get('components', [])):
            key = FEATURE_FOR_COMPONENT.get(item, item)
            info = feature_states.get(key, {})
            if not (info.get('installed') and info.get('enabled', True) and info.get('desired', True)):
                continue
            if entry.get('requirement') == 'optional':
                capabilities.add(entry['name'] + ' support')
            elif entry['name'] in info.get('pending', []) or entry['name'] in info.get('pendingRemoval', []):
                affected_ids.add(key)
    affected = sorted(capabilities | {core._component_label(item) for item in affected_ids})
    available = []
    if packages and runtime.get('snapshotAvailable'):
        # Advertise only capabilities with a positive live check.
        for key, units in (('controller-input', (bcm_paths.STEAM_UNIT, bcm_paths.GAMEPAD_UNIT)),
                           ('keyboard-shortcuts', KEYBOARD_UNITS)):
            info = feature_states.get(key, {})
            if (info.get('health') == 'healthy' and info.get('enabled') and info.get('desired')
                    and key not in affected_ids and units and all(core.status(unit) == 'active' for unit in units)):
                available.append(core._component_label(key))
        remote = feature_states.get('bcm-remote', {})
        if remote.get('health') == 'healthy' and remote.get('enabled') and remote.get('desired'):
            try:
                for kind, route in manager_remote.connection_statuses()['status'].items():
                    if route['state'] == 'Active':
                        available.append({'http':'Local HTTP', 'https':'Local HTTPS',
                                          'tailscale':'Tailscale'}[kind] + ' connection')
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                pass
    pending_install = list(runtime.get('pendingInstall', []))
    pending_removal = list(runtime.get('pendingRemoval', []))
    if pending_install and pending_removal:
        summary = 'Restart Bazzite to activate staged packages and complete scheduled package removals.'
    elif pending_install:
        summary = 'Restart Bazzite to activate staged packages.'
    elif pending_removal:
        summary = 'Restart Bazzite to complete scheduled package removals.'
    else:
        summary = ''
    return {
        'required': bool(runtime.get('required')),
        'pendingInstall': pending_install,
        'pendingRemoval': pending_removal,
        'packages': sorted(packages),
        'affectedPackages': sorted(packages),
        'affectedComponents': affected,
        'components': affected,
        'affectedComponentIds': sorted(affected_ids),
        'availableNow': sorted(available),
        'summary': summary,
        'live': bool(runtime.get('snapshotAvailable')),
        'savedState': bool(runtime.get('saved')),
    }


def cleanup_recovery():
    import reset_tool
    try:
        return reset_tool.read_recovery(core.HOME)
    except (OSError, ValueError):
        return None


def response_state():
    path=Path('/usr/local/libexec/bazzite-companion-manager/keyboard_hotkeys.py')
    hotkey_ready = path.exists() and 'CONFIGURABLE_HOTKEYS' in path.read_text(errors='replace')
    app_state=release_manager.launcher_state()
    core_ver=core.installed_core_version()
    source_pyz=os.environ.get('BCM_SOURCE_PYZ','')
    can_self_update=bool(source_pyz and Path(source_pyz).is_file())
    has_install=bool(core.installed_core() or app_state.get('installed'))
    needs_self_update=bool(can_self_update and has_install and (
        app_state.get('version')!=core.APP_VERSION or (core.installed_core() and core_ver!=core.APP_VERSION)))
    legacy_update = (release_manager.CHANNEL == 'experimental' and
                     (app_state.get('version') or core_ver) in release_manager.LEGACY_EXPERIMENTAL)
    components = manager_components.installed_components()
    probe_cache = {}
    snapshot = host_dependencies.rpm_ostree_state()
    probe_cache['__rpm_ostree_state__'] = snapshot
    try:
        reconciliation = _reconcile_after_reboot_snapshot(snapshot)
    except (OSError, ValueError, subprocess.SubprocessError):
        reconciliation = {}
    feature_states = manager_components.component_health(components, cache=probe_cache)
    report = host_dependencies.dependency_report(components, feature_states, cache=probe_cache)
    for entry in report['entries']:
        entry['featureLabels'] = sorted({core._component_label(key) for key in entry['features']})
    reboot = _reboot_notice(report, snapshot, feature_states)
    available = {entry['name']: bool(entry['available']) for entry in report['entries']
                 if entry['kind'] in ('command', 'alternative')}
    dependency_references = host_dependencies.references(
        [key for key, present in components.items() if present])
    missing_dependencies = {}
    pending_dependencies = {}
    for entry in report['entries']:
        if entry['requirement'] != 'required':
            continue
        if entry['status'] in ('missing', 'pending-removal'):
            for component in entry['components']:
                missing_dependencies.setdefault(component, []).append(entry['name'])
        elif entry['status'] == 'pending-install':
            for component in entry['components']:
                pending_dependencies.setdefault(component, []).append(entry['name'])
    missing_dependencies = {component: sorted(set(names))
                            for component, names in missing_dependencies.items()}
    pending_dependencies = {component: sorted(set(names))
                            for component, names in pending_dependencies.items()}
    try:
        custom = bool(manager_actions.available_custom_commands())
    except (OSError,ValueError):
        custom = False
    package_states = {}
    controller_installed = core.installed_universal()
    for package, requirements in PACKAGE_REQUIREMENTS.items():
        detected = [module for module in requirements
                    if (controller_installed if module == CONTROLLER_RUNTIME else components.get(module,False))]
        present = len(detected) == len(requirements)
        module_states = [feature_states.get(FEATURE_FOR_COMPONENT.get(module, ''), {})
                         for module in requirements]
        missing = sorted({name for info in module_states for name in info.get('missing', [])})
        pending_install = sorted({name for info in module_states for name in info.get('pending', [])})
        pending_removal = sorted({name for info in module_states
                                  for name in info.get('pendingRemoval', [])})
        failed_runtime = any(info.get('state') == 'failed' for info in module_states)
        configuration = any(info.get('state') == 'configuration-required'
                            for info in module_states)
        disabled_features = any(info.get('installed') and info.get('enabled') is False
                                for info in module_states)
        if not present:
            state = 'missing'
        elif pending_install:
            state = 'pending-install'
        elif pending_removal:
            state = 'pending-removal'
        elif missing:
            state = 'missing'
        elif failed_runtime:
            state = 'failed'
        elif configuration:
            state = 'configuration-required'
        elif disabled_features:
            state = 'disabled'
        else:
            state = 'installed'
        package_info = PACKAGE_REGISTRY[package]
        package_states[package] = {
            **{key: package_info[key] for key in ('label', 'group', 'description')},
            'required': package == 'system-features',
            'installed': present,
            'partial': bool(set(detected).intersection(PACKAGE_CHOICES[package])) and not present,
            'enabled': present and all(feature_states.get(FEATURE_FOR_COMPONENT.get(module, ''), {}).get('enabled')
                                       for module in PACKAGE_CHOICES[package]),
            'health': ('not-installed' if not present else
                       'pending-reboot' if pending_install else
                       'pending-removal' if pending_removal else
                       'missing-dependencies' if missing else
                       'failed' if failed_runtime else
                       'configuration-required' if configuration else
                       'disabled' if disabled_features else 'healthy'),
            'state': state,
            'stateLabel': host_dependencies.STATE_LABELS.get(state, state),
            'missing': missing,
            'pendingInstall': pending_install,
            'pendingRemoval': pending_removal,
        }
    try:
        setup_pending = bool(components.get('bcm-remote') and remote_acme.setup_draft().get('requested'))
    except (OSError,ValueError):
        setup_pending = False
    import decky_installer
    return {'version':core.APP_VERSION,'versionLabel':core.APP_VERSION_LABEL,'application':app_state,
            'deckyLoader':bool(decky_installer.installed_loader()),
            'installedCoreVersion':core_ver,
            'httpsSetupPending':setup_pending,
            'canSelfUpdate':can_self_update,
            'needsSelfUpdate':needs_self_update,
            'legacyExperimentalUpdate':legacy_update,
            'installed':{'core':core.installed_core(), 'controllers':controller_installed},
            'components':components,
            'componentState':feature_states,
            'packages':package_states,
            'fileTransfer':manager_components.file_transfer_ready() and manager_components.component_enabled('file-transfer',components),
            'customActions':custom,
            'preferredController':manager_controllers.preferred_controller(),
            'controllerOrder':manager_controllers.controller_order(),
            'controllerBatteries':wake_on_controller.controller_batteries(home=core.HOME),
            'services':core.visible_services(),
            'interfaces':manager_remote.interface_states(),
            'dependencies':available,
            'dependencyReferences':dependency_references,
            'missingDependencies':missing_dependencies,
            'pendingDependencies':pending_dependencies,
            'systemDependencies':report,
            'reboot': reboot,
            'rebootRequired': reboot['required'],
            'reconciliation': reconciliation or _LAST_RECONCILIATION,
            'cleanupRecovery': cleanup_recovery(),
            'hotkeysReady':hotkey_ready,
            'session': core.script_check([str(core.BIN/'session-switch'),'status'],4)['output'].strip()
            if (core.BIN/'session-switch').is_file() else 'Not installed'}
