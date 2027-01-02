"""Shared component identifiers, script ownership and install dependencies."""
import os
from pathlib import Path

def component_id(key):
    # Older launchers also pass this identifier to the incoming installer.
    return 'remote-streaming' if key == 'remote-desktop' else key


COMPONENTS = (
    'ssh', 'clipboard', 'audio', 'displays', 'session', 'steam', 'power', 'system',
    'bcm-remote', 'remote-streaming', 'remote-input', 'keyboard', 'display-manager', 'decky',
)
CONTROLLER_RUNTIME = 'controller-runtime'
# Public install choices deliberately hide implementation modules. The installer
# still stages each module independently so ownership, repair and rollback stay
# precise.
SYSTEM_FEATURES = ('clipboard', 'audio', 'displays', 'session', 'steam', 'power', 'system', 'display-manager')
PACKAGE_REGISTRY = {
    'system-features': {
        'modules': SYSTEM_FEATURES, 'label': 'System Features', 'group': 'System Features',
        'description': 'Audio, Clipboard, displays, Steam, session and power controls are included automatically.',
    },
    'bcm-remote': {
        'modules': ('bcm-remote', 'remote-streaming', 'remote-input'),
        'label': 'Remote', 'group': 'Additional Interfaces',
        'description': 'Use Remote Streaming, Remote Input, Clipboard and File Transfer from another device.',
    },
    'decky': {
        'modules': ('decky',), 'label': 'Decky Plugin', 'group': 'Additional Interfaces',
        'description': 'Controller Mappings and Steam Integration in Desktop and Game Mode. Requires Decky Loader.',
    },
    'input-controller': {
        'modules': (CONTROLLER_RUNTIME,), 'label': 'Controller Input', 'group': 'Input Methods',
        'description': 'Use supported controllers to trigger configured Bazzite Companion actions.',
    },
    'input-keyboard': {
        'modules': ('keyboard',), 'label': 'Keyboard Shortcuts', 'group': 'Input Methods',
        'description': 'Run configured Bazzite Companion actions with keyboard shortcuts.',
    },
    'input-ssh': {
        'modules': ('ssh',), 'label': 'SSH Commands', 'group': 'Input Methods',
        'description': 'Run registered Bazzite Companion commands from an SSH client.',
    },
}
PACKAGE_CHOICES = {package: info['modules'] for package, info in PACKAGE_REGISTRY.items()}
# Installation requirements include shared implementation modules, while the
# package choice above remains the ownership boundary used by selective
# removal. A shared module is retained if another selected package still uses
# it (see REQUIRES and the uninstaller's dependency check).
FEATURES = {
    'bcm-remote': ('bcm-remote',), 'decky': ('decky',),
    'clipboard': ('clipboard',), 'system-audio': ('audio',), 'display-hdr': ('displays',),
    'system-power': ('power',), 'system-session': ('session',), 'system-controls': ('system',),
    'steam-controls': ('steam',), 'display-manager': ('display-manager',),
    'file-transfer': ('bcm-remote',), 'remote-clipboard': ('bcm-remote', 'clipboard'),
    'remote-input': ('bcm-remote', 'remote-input'), 'remote-streaming': ('bcm-remote', 'remote-streaming'),
    'controller-input': (CONTROLLER_RUNTIME,), 'keyboard-shortcuts': ('keyboard',), 'ssh-commands': ('ssh',),
}
FEATURE_FOR_COMPONENT = {
    'bcm-remote': 'bcm-remote', 'decky': 'decky', 'clipboard': 'clipboard', 'audio': 'system-audio',
    'displays': 'display-hdr', 'power': 'system-power', 'session': 'system-session',
    'system': 'system-controls', 'steam': 'steam-controls', 'display-manager': 'display-manager',
    'remote-input': 'remote-input', 'remote-streaming': 'remote-streaming', 'keyboard': 'keyboard-shortcuts',
    'ssh': 'ssh-commands', CONTROLLER_RUNTIME: 'controller-input',
}
MANAGER_MODULES = (
    'manager.py', 'manager_actions.py', 'manager_catalog.py', 'manager_components.py', 'manager_controllers.py',
    'manager_core.py', 'manager_diagnostics.py', 'manager_displays.py', 'manager_files.py', 'manager_http.py',
    'manager_install.py', 'manager_jobs.py', 'manager_keyboard.py', 'manager_profiles.py', 'manager_reference.py',
    'manager_remote.py', 'manager_routes.py', 'manager_state.py', 'manager_updates.py', 'manager_wake.py', 'manager_window.py',
    'config_transaction.py', 'streaming_provider.py', 'bcm_log.py', 'release_feed.py',
)
WAKE_MODULES = (
    'wake_monitor.py',
    'controller_audio.py',
    'controller_battery.py',
    'wake_sysfs_host.py',
    'wake_bt_scan_helper.py',
)
BACKEND_HELPERS = (
    'steam_bridge.py',
    'action_retry.py',
    'automation_config.py',
    'automation_execution.py',
    'automation_wake.py',
    'user_errors.py',
    'sudo_policy.py',
    *WAKE_MODULES,
    'pc_metrics.py',
    'host_inventory.py',
    'host_ledger.py',
    'streaming_signaling.py',
    'streaming_hardware.py',
    'display_plan.py',
    'remote_download.py',
    'remote_socket.py',
    'remote_mic.py',
)
SHARED_BACKEND = (
    *BACKEND_HELPERS,
    *MANAGER_MODULES,
    'kwin_virtual.py', 'automation.py', 'automation_state.py', 'pc_status.py', 'desktop_tools.py', 'manager_preferences.py', 'bcm_paths.py', 'components.py', 'component_state.py',
    'config_backup.py', 'display_discovery.py', 'release_manager.py', 'release.json', 'update_install.py',
    'install_selected.py', 'file_transfer.py', 'remote_access.py', 'remote_acme.py', 'remote_media.py', 'remote_push.py', 'remote_integrations.py', 'remote_sync.py',
    'remote_server.py', 'remote_input.py', 'remote_streaming.py', 'remote_layout.py', 'remote_tailscale.py',
    'remote_dns.py', 'service_maintenance.py', 'host_dependencies.py', 'button_glyphs.json',
    'wake_on_controller.py', 'controller_bt_audio.py', 'wake_on_lan.py',
)
SCRIPTS = {
    'clipboard': ('clipboard-ssh', 'clipboard_bridge.py', 'gamescope_keyboard.py'),
    'remote-input': ('remote-input',),
    'audio': ('audio-control',),
    'displays': ('display-profiles', 'display-ssh', 'display_profiles.py', 'display_audio.py'),
    'session': ('session-switch',),
    'steam': ('steam-ssh', 'steam-actions.py'),
    'power': ('power-ssh',),
    'system': ('system-control',),
    CONTROLLER_RUNTIME: ('controller-shortcuts-config', 'controller_configurator.py'),
}
REQUIRES = {
    # Remote Clipboard calls the existing Clipboard implementation. Reuse its
    # scripts and shared ydotool dependency rather than adding a second path.
    'bcm-remote': {'clipboard'},
    'decky': {CONTROLLER_RUNTIME},
    'remote-streaming': {'bcm-remote'},
    'remote-input': {'bcm-remote'},
    'display-manager': {'system'},
}


def required_modules(modules):
    """Resolve the installed resources needed by the selected modules."""
    result = set(modules)
    remaining = list(result)
    while remaining:
        dependencies = REQUIRES.get(remaining.pop(), set()) - result
        result.update(dependencies)
        remaining.extend(dependencies)
    return result


PACKAGE_REQUIREMENTS = {package: tuple(sorted(required_modules(modules)))
                        for package, modules in PACKAGE_CHOICES.items()}


def installation_changes(requested, installed, health):
    """Select only missing resources or broken providers in the requested graph."""
    needed = required_modules(set(SYSTEM_FEATURES).union(requested))
    changes = []
    for module in sorted(needed):
        info = health.get(FEATURE_FOR_COMPONENT[module], {})
        if (not installed.get(module) or info.get('missing') or info.get('pendingRemoval')
                or info.get('state') in ('failed', 'missing', 'pending-removal')):
            changes.append(module)
    return changes


def has_scripts(directory: Path, component: str) -> bool:
    return all((directory / name).is_file() and not (directory / name).is_symlink()
               for name in SCRIPTS[component])


def repair_inventory(directory, installed):
    """Check executable permissions and shared resources once per installation plan."""
    current = dict(installed)
    for module, scripts in SCRIPTS.items():
        if current.get(module) and any(not os.access(directory / name, os.X_OK)
                                       for name in scripts if not name.endswith('.py')):
            current[module] = False
    if current.get('system'):
        backend = directory.parent / 'backend'
        shared = [backend / name for name in SHARED_BACKEND]
        shared.extend([directory / 'bcm-action', directory / 'bcm_action_registry.py'])
        if (not os.access(directory / 'bcm-action', os.X_OK)
                or any(not item.is_file() or item.is_symlink() for item in shared)):
            # One core module refreshes the common dispatcher and backend.
            current['system'] = False
    return current
