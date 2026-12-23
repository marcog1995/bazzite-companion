"""Installation, selective removal, cleanup and reboot requests."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import manager_components
import manager_controllers
import manager_core as core
import manager_jobs
import release_manager
from components import (
    COMPONENTS,
    CONTROLLER_RUNTIME,
    PACKAGE_CHOICES,
    SYSTEM_FEATURES,
    installation_changes,
    repair_inventory,
)


def selected_installer(which):
    return {'core':core.BASE/'BCM-Toolkit/install.sh',
            'universal':core.BASE/'BCM-Controller-Shortcuts/install.sh'}[which]


def module_for_action(action):
    # Resolve installed module requirements through the shared action registry.
    if not isinstance(action,str):
        return None
    if action.startswith('target:'):
        desc=core.ALIASES.target_descriptor(action[7:])
        if desc[0]=='builtin':
            return core.ALIASES.MODULE.get(desc[1])
        if desc[0] in ('profile','profile-preview','profile-show','hdr'):
            return 'displays'
        return None  # Imported user scripts define their own external requirements.
    if action in core.OPTIONAL_ACTIONS:
        return 'audio'
    if action.startswith('screen:'):
        return 'displays'
    if action.startswith('steam:'):
        return 'steam'
    if action.startswith('session-') or action=='desktop-mode':
        return 'session'
    if action in ('copy','paste'):
        return 'clipboard'
    if action in ('poweroff','reboot','suspend'):
        return 'power'
    if action in ('force-quit-game','refresh-steam-ui','restart-steam','restart-gamescope'):
        return 'steam'
    return None


def installation_inventory():
    current = manager_components.installed_components()
    current[CONTROLLER_RUNTIME] = core.installed_universal()
    return repair_inventory(core.BIN, current) if core.installed_core() else current


def plan_install(components,choice):
    if choice not in ('none','universal'):
        raise ValueError('Invalid controller selection')
    if not isinstance(components,list) or not all(isinstance(x,str) for x in components):
        raise ValueError('Component selections must be a list')
    known=set(COMPONENTS)|set(PACKAGE_CHOICES)
    if len(components)!=len(set(components)) or not set(components)<=known:
        raise ValueError('Unknown or repeated component')
    selected=set()
    for component in components:
        selected.update(PACKAGE_CHOICES.get(component,(component,)))
    if choice!='none':
        selected.add(CONTROLLER_RUNTIME)
    current = installation_inventory()
    steps = installation_changes(selected, current, manager_components.component_health(current, cache={}))
    return steps, 'universal' if CONTROLLER_RUNTIME in steps else 'none'


def unchanged_install():
    return {'components': [], 'controller': 'none',
            'output': 'No installation or repair needed. Check Diagnostics for pending restarts or setup.',
            'message': 'No installation or repair needed.'}


def install_preview(components,choice):
    steps,controller=plan_install(components,choice)
    return preview_steps(steps, controller)


def preview_steps(steps, controller):
    if not steps:
        return unchanged_install()
    report=[]
    args=[sys.executable,str(core.CORE_INSTALLER),'--components',','.join(steps),'--resolved','--dry-run']
    out=core.script_check(args,22)
    if out['code']:
        raise ValueError('Installation preview failed: '+out['output'])
    core_output=out['output']
    report.append('=== SELECTED MODULES AND REQUIRED DEPENDENCIES ===\n'+core_output)
    if controller!='none':
        p=selected_installer(controller)
        test=core.script_check(['bash',str(p),'--dry-run'],18)
        if test['code']:
            raise ValueError('Controller package test failed: '+test['output'])
        report.append('=== '+controller.upper()+' CONTROLLER READER ===\n'+test['output'])
    if 'decky' in steps:
        test=core.script_check([sys.executable,str(core.DECKY_INSTALLER),'--dry-run'],18)
        if test['code']:
            raise ValueError('Decky plugin preflight failed: '+test['output'])
        report.append('=== DECKY PLUGIN ===\n'+test['output'])
    report.append('System Features are included. Unselected optional components and saved settings are kept.')
    packages=[]
    for line in core_output.splitlines():
        # The dry-run is already the authoritative dependency plan.
        if line.startswith(('Missing system packages:', 'System packages scheduled for removal and to be restored:')):
            packages.extend(name.strip() for name in line.split(':',1)[1].split(',') if name.strip()!='(none)')
    services=[]
    for key,label in (('bcm-remote','Remote backend'),('controller-runtime','Controller input'),
                      ('keyboard','Keyboard shortcuts'),('ssh','SSH commands'),
                      ('remote-streaming','Sunshine on demand'),('decky','Decky plugin integration')):
        if key in steps:
            services.append(label)
    return {'components':steps,'controller':controller,'dependencies':sorted(set(packages)),
            'services':services,'output':'\n\n'.join(report)}


def install_start(components,choice,confirm,preferred=None):
    if confirm is not True:
        raise ValueError('Confirm installation before continuing')
    steps,controller=plan_install(components,choice)
    if not steps:
        return unchanged_install()
    if preferred is not None and preferred not in core.CONTROLLER_KINDS:
        raise ValueError('Choose a supported preferred controller')
    # Preference is configured under Controller shortcuts, not Install.
    # Respect the saved value (Steam for a fresh installation) if the caller
    # does not supply one. This never modifies existing mapping assignments.
    if controller!='none' and preferred is None:
        preferred = manager_controllers.preferred_controller()
    runner=Path(__file__).with_name('install_selected.py')
    command=[sys.executable,str(runner),'--components',','.join(steps)]
    if preferred is not None and controller!='none':
        command.extend(['--preferred-controller',preferred])
    return manager_jobs.terminal_action(command,'Install selected Bazzite components',track_completion=True)


def install_all(confirmed=False):
    import decky_installer
    import remote_streaming
    current = installation_inventory()
    health = manager_components.component_health(current, cache={})
    changes = set(installation_changes(COMPONENTS, current, health))
    components=[]
    loader = decky_installer.installed_loader()
    for choice,modules in PACKAGE_CHOICES.items():
        if choice=='decky' and not loader:
            continue
        if changes.intersection(modules):
            components.append(choice)
    skipped = []
    if not loader and not current.get('decky'):
        skipped.append('Decky Plugin requires an existing Decky Loader installation.')
    if 'bcm-remote' in components:
        try:
            remote_streaming.preflight()
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            components.remove('bcm-remote')
            skipped.append('Remote could not be installed: '+str(error))
    controller = 'none'
    if not components:
        return {'components':[],'controller':controller,'output':'\n'.join([
            'All compatible components are installed.',*skipped])}
    if confirmed:
        return install_start(components,controller,True)
    plan = install_preview(components,controller)
    plan['output'] += '\n'+'\n'.join(skipped)
    return plan


def install_kde_launcher():
    source=os.environ.get('BCM_SOURCE_PYZ','')
    if not source or not Path(source).is_file():
        raise ValueError('Cannot locate the running application. Open the extracted Manager application in KDE and try again.')
    meta=release_manager.inspect_pyz(source)
    if meta['version']!=core.APP_VERSION:
        raise ValueError('The running package version does not match the Manager interface')
    with release_manager.installation_lock():
        current = installation_inventory()
        if not all(current.get(module) for module in SYSTEM_FEATURES):
            raise ValueError('Install required System Features before adding the KDE launcher.')
        return release_manager.install_launcher(source)


def restart_all_managed_services():
    """Visible, privileged maintenance for our own services only.

    It never restarts SSH, Steam, display-manager, or unrelated host units.
    """
    helper=core.SERVICE_MAINTENANCE
    if not helper.is_file():
        raise ValueError('Service maintenance helper missing')
    return manager_jobs.terminal_action([sys.executable,str(helper),'--restart-managed'],
                           'Restart Bazzite Companion services',track_completion=True)


def selective_remove_preview(components,choice):
    if choice not in ('none','universal'):
        raise ValueError('Invalid controller selection')
    if not isinstance(components,list) or not all(isinstance(item,str) for item in components):
        raise ValueError('Choose valid installed components to uninstall')
    known=set(COMPONENTS)|set(PACKAGE_CHOICES)
    if len(components)!=len(set(components)) or not set(components)<=known:
        raise ValueError('Invalid component selection')
    selected=set()
    current=manager_components.installed_components()
    for item in components:
        if item in PACKAGE_CHOICES:
            for module in PACKAGE_CHOICES[item]:
                if module == CONTROLLER_RUNTIME:
                    if core.installed_universal():
                        selected.add('controllers')
                elif current.get(module):
                    selected.add(module)
        elif item == CONTROLLER_RUNTIME:
            if core.installed_universal():
                selected.add('controllers')
        elif current.get(item):
            selected.add(item)
    if choice=='universal' and core.installed_universal():
        selected.add('controllers')
    if 'system-features' in components or selected.intersection(SYSTEM_FEATURES):
        raise ValueError('System Features are required. Disable individual features in Settings or uninstall the Manager.')
    ids=sorted(selected)
    if not ids:
        raise ValueError('Select at least one installed package')
    result=core.script_check([sys.executable,str(core.SELECTIVE_UNINSTALLER),'--preview',
                         '--components',','.join(ids)],20)
    if result['code']:
        raise ValueError(result['output'] or 'Removal preview failed')
    return {'output':result['output'], 'components':ids, 'selection':sorted(components), 'choice':choice}


def stage_cleanup_modules(directory):
    """Stage every sibling Manager module for cleanup helpers.

    Cleanup now runs from temporary directories under isolated Python (-I),
    where the script directory is not on sys.path. Copying the complete top-
    level module set keeps controller_bt_audio.py and every transitive import
    available from PYZ payloads, installed backends and temporary staging.
    """
    source = Path(__file__).parent
    names = sorted(path.name for path in source.glob('*.py')
                   if path.is_file() and not path.is_symlink())
    if 'controller_bt_audio.py' not in names:
        raise ValueError('Missing Bluetooth controller audio cleanup module.')
    for name in names:
        shutil.copy2(source/name,directory/name)
    for name in ('release.json', 'button_glyphs.json'):
        resource = source/name
        if resource.is_file() and not resource.is_symlink():
            shutil.copy2(resource,directory/name)


def selective_remove_start(components,choice,confirmed):
    if confirmed is not True:
        raise ValueError('Confirm selective removal before continuing')
    plan=selective_remove_preview(components,choice)
    tmp=Path(tempfile.mkdtemp(prefix='bcm-remove-selected-'))
    tmp.chmod(0o700)
    helper=tmp/'selective_uninstall.py'
    shutil.copy2(core.SELECTIVE_UNINSTALLER,helper)
    helper.chmod(0o700)
    launcher=tmp/'run-selected-remove.sh'
    stage_cleanup_modules(tmp)
    cleanup='rm -rf -- '+shlex.quote(str(tmp))
    command=shlex.join([sys.executable,str(helper),'--apply',
                         '--components',','.join(plan['components'])])
    launcher.write_text('#!/usr/bin/env bash\nset -euo pipefail\ntrap '+shlex.quote(cleanup)+' EXIT\n'+command+'\n',encoding='utf-8')
    launcher.chmod(0o700)
    return {**manager_jobs.terminal(launcher,'Uninstall selected Bazzite components',track_completion=True),
            'components':plan['components']}


def reset_preview(mode,remove_dependencies=False):
    if mode not in ('reset','uninstall','complete') or (remove_dependencies and mode!='complete'):
        raise ValueError('Choose a valid cleanup mode')
    helper=Path(__file__).parent/'reset_tool.py'
    result=core.script_check([sys.executable,str(helper),'--preview','--mode',mode,
                         *(['--remove-dependencies'] if remove_dependencies else [])],25)
    if result['code']:
        raise ValueError(result['output'] or 'Cleanup preview failed')
    return {'output':result['output'],'mode':mode}


def reset_start(mode,confirmed,remove_dependencies=False):
    if confirmed is not True or mode not in ('reset','uninstall','complete') or (remove_dependencies and mode!='complete'):
        raise ValueError('Explicit confirmation and valid cleanup mode required')
    # The helper is copied outside the installation directories: it must keep
    # running even when a complete uninstall deletes the permanent KDE app.
    helper=Path(__file__).parent/'reset_tool.py'
    tmp=Path(tempfile.mkdtemp(prefix='bcm-reset-'))
    tmp.chmod(0o700)
    script=tmp/'reset_tool.py'
    shutil.copy2(helper,script)
    script.chmod(0o700)
    launcher=tmp/'run-reset.sh'
    stage_cleanup_modules(tmp)
    cleanup='rm -rf -- '+shlex.quote(str(tmp))
    operation={'uninstall':'--uninstall','complete':'--complete-cleanup','reset':'--reset'}[mode]
    launcher.write_text('#!/usr/bin/env bash\nset -euo pipefail\n' +
                        'trap '+shlex.quote(cleanup)+' EXIT\n' +
                        shlex.join([sys.executable,str(script),operation,'--confirmed',
                                    *(['--remove-dependencies'] if remove_dependencies else [])])+'\n',encoding='utf8')
    launcher.chmod(0o700)
    return manager_jobs.terminal(launcher, {'uninstall':'Uninstall Manager','complete':'Complete Cleanup','reset':'Reset Components'}[mode],track_completion=True)


def reset_retry_start(confirmed):
    if confirmed is not True:
        raise ValueError('Confirm retrying the incomplete cleanup operation.')
    import reset_tool
    try:
        recovery = reset_tool.read_recovery(core.HOME)
    except (OSError, ValueError) as error:
        raise ValueError(str(error))
    if not recovery:
        raise ValueError('No incomplete cleanup operation is available to retry.')
    return reset_start(recovery['mode'], True, recovery['removeDependencies'])


def system_reboot(confirmed):
    """Restart the PC through the existing safe power action after confirmation."""
    if confirmed is not True:
        raise ValueError('Confirm restarting this PC before continuing.')
    power = core.BIN/'power-ssh'
    if power.is_file() and not power.is_symlink() and os.access(power, os.X_OK) and manager_components.component_enabled('power'):
        args = [str(power), 'reboot']
    else:
        args = [shutil.which('systemctl') or '/usr/bin/systemctl',
                '--no-ask-password', '--no-block', 'reboot']
    try:
        confined = re.search(r'^NoNewPrivs:\s*1\s*$',
                             Path('/proc/self/status').read_text(), re.M) is not None
    except OSError:
        confined = False
    if confined:
        outcome = core.script_check(args, 6)
        if outcome['code']:
            raise ValueError('Restart request failed ('+str(outcome['code'])+'): '
                             + outcome['output'][-1500:])
    else:
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    return {'message': 'Restart requested.', 'output': 'The system is restarting now.'}
