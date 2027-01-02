"""Route tables for the local desktop API.

Each function receives the server and the parsed input, and returns the JSON
reply. Raise ValueError for a request the person can correct.
"""
from __future__ import annotations

import json
import re
import secrets
import sys
import time
import webbrowser
from pathlib import Path

import manager_core as core
import manager_actions
import manager_catalog
import manager_components
import manager_controllers
import manager_diagnostics
import manager_displays
import manager_files
import manager_install
import manager_jobs
import manager_keyboard
import manager_preferences
import manager_profiles
import manager_reference
import manager_remote
import manager_state
import manager_updates
import manager_wake
import release_manager
import remote_access
import remote_acme
import wake_on_lan
from components import has_scripts


class Unavailable(Exception):
    """The request is valid, but the service cannot answer it now."""


def start_registered(argv):
    import automation
    return automation.start_registered(argv)


def get_state(server, query):
    return manager_state.response_state()


def get_install_job(server, query):
    from urllib.parse import parse_qs
    token=parse_qs(query).get('token',[''])[0]
    return manager_jobs.component_job_status(token)


def get_update_log(server, query):
    return manager_updates.manager_update_status(server)


def get_file_transfer(server, query):
    return manager_files.file_transfer_state()


def get_manager_changes(server, query):
    from urllib.parse import parse_qs
    cursor = parse_qs(query,max_num_fields=1).get('since',[''])[0]
    if not re.fullmatch(r'[0-9]{0,24}',cursor):
        raise ValueError('Invalid Manager change cursor.')
    watcher = server.change_watcher()
    data = watcher.local_changes(cursor) if watcher else None
    if data is None:
        raise Unavailable('Change notifications are temporarily unavailable.')
    return data


def get_manager_guides(server, query):
    manual = Path(__file__).with_name('guides.json')
    if not manual.exists():
        import runpy
        root=manual.parent.parent
        docs=('readme.md',*(p.relative_to(root).as_posix() for p in sorted((root/'documentation').glob('*.md'))),'changelog.md')
        return runpy.run_path(str(root/'guide_build.py'))['build_guides'](root,docs,core.APP_VERSION)
    return json.loads(manual.read_text(encoding='utf-8'))


def get_manager_settings(server, query):
    return {**manager_preferences.settings(), 'systemTheme': manager_preferences.detect_system_color_scheme()}


def get_manager_quick_panel(server, query):
    return manager_preferences.quick_panel_layout()


def post_manager_quick_panel(server, data):
    return manager_preferences.save_quick_panel_layout(data if isinstance(data, dict) else {})


def get_manager_remote_setup(server, query):
    return manager_preferences.remote_setup()


def get_manager_devices(server, query):
    import remote_access
    return {'fileTransfer':manager_components.file_transfer_ready(),'devices':remote_access.public_devices()}


def get_lan_wake(server, query):
    return wake_on_lan.inventory(core.HOME)


def get_lan_remote(server, query):
    import remote_access
    import remote_streaming
    report = manager_remote.connection_statuses()
    data={**remote_access.public_settings(lan_ip=core._detect_lan_ip()),**report,
          'automaticSetup':{**remote_acme.status(),
              'draft':remote_acme.setup_draft()},'fileTransfer':manager_components.file_transfer_ready(),
          'streaming':remote_streaming.status(diagnostics=True)}
    if data['streaming']['installed']:
        data['streaming']['displays']=manager_displays.connected_displays().get('connected', [])
        audio=manager_displays.screen_audio_outputs()
        data['streaming']['audioAvailable']=audio['available']
        data['streaming']['audioOutputs']=len(audio['outputs'])
    return data


def get_lan_remote_status(server, query):
    data=manager_remote.connection_statuses()
    if query == 'streaming=1':
        import remote_access
        try:
            data['devices']=remote_access.public_devices()
            data['guidedSetup']=manager_preferences.remote_setup()
        except (OSError,ValueError,TypeError):
            # Keep listener and service diagnostics available when setup records cannot be read.
            pass
        import remote_streaming
        data['streamingServices']=remote_streaming.service_status()
        try:
            data['streaming']=remote_streaming.status()
        except (OSError,ValueError,TypeError) as exc:
            data['streaming']={'installed':False,'configured':False,'available':False,'error':str(exc)}
    return data


def get_lan_remote_setup(server, query):
    return manager_remote.remote_setup_status()


def get_profile_export(server, query):
    from urllib.parse import parse_qs
    kind=parse_qs(query).get('section',[''])[0]
    return manager_profiles.export_portable_profile(kind)


def get_backup_export(server, query):
    import config_backup
    return config_backup.export_backup()


def get_diagnostics_bundle(server, query):
    return manager_diagnostics.support_bundle()


def get_diagnostics_bug_report(server, query):
    return manager_diagnostics.bug_report_context()


def get_screens(server, query):
    return manager_displays.get_screens()


def get_screens_detect(server, query):
    return manager_displays.detect_displays()


def get_screens_audio(server, query):
    return manager_displays.screen_audio_outputs()


def get_screens_gamemode(server, query):
    return manager_displays.gamemode_display_state()


def post_screens_gamemode(server, data):
    return manager_displays.save_gamemode_display(data.get('output', '') if isinstance(data, dict) else '')


def get_screens_cec(server, query):
    return manager_displays.cec_state(force=query == 'rescan=1')


def post_screens_cec(server, data):
    if not isinstance(data, dict):
        return manager_displays.cec_command('')
    return manager_displays.cec_command(data.get('action', ''), data.get('setting'), data.get('value'))


def get_sleep_timer(server, query):
    return manager_wake.sleep_timer_status()


def get_controller_preference(server, query):
    return {'preferredController':manager_controllers.preferred_controller(),'controllerOrder':manager_controllers.controller_order()}


def get_controller_wake(server, query):
    return manager_wake.wake_inventory(rescan=query=='rescan=1')


def get_controllers(server, query):
    from urllib.parse import parse_qs
    which=parse_qs(query).get('which',['steam'])[0]
    return manager_controllers.get_controller(which)


def get_hotkeys(server, query):
    h=manager_keyboard.get_hotkeys()
    data={'hotkeys':h,'conflicts':manager_keyboard.keyboard_conflicts(h)}
    return data


def get_actions(server, query):
    return {**manager_actions.load_custom_actions(),'names':manager_actions.custom_action_names()}


def get_aliases(server, query):
    data=manager_catalog.get_aliases(commands=query == 'commands=1')
    if query == 'commands=1':
        data['commands']=manager_catalog.ssh_command_catalog(data)['groups']
    return data


def get_reference(server, query):
    return manager_reference.shortcut_reference()


def get_actions_test(server, query):
    return {**manager_catalog.actions_test_catalog(),'favorites':manager_catalog.action_favorites()}


def get_action_favorites(server, query):
    return {'favorites':manager_catalog.action_favorites()}


def post_file_transfer(server, data):
    return manager_files.manage_file_transfer(server,data)


def post_components_activation(server, data):
    if data.get('confirmed') is not True:
        raise ValueError('Confirm the component state change.')
    return manager_components.set_component_activation(data.get('feature'),data.get('enabled'))


def post_manager_settings(server, data):
    return manager_preferences.save(data)


def post_manager_remote_setup(server, data):
    return manager_preferences.save_remote_setup(data)


def post_pc_status(server, data):
    import pc_status
    if data.get('op') in ('steam','steamArt','steamCommand','downloads','launchSteam'):
        return pc_status.steam_view(data)
    if data.get('op'):
        raise ValueError('Unknown status request.')
    result = pc_status.sample(data.get('metrics') is True,data.get('game') is True,data.get('artKey'),include_apps=True)
    if data.get('game') is True or data.get('steam') is True:
        result['downloads'] = pc_status.steam_view({'op':'downloads'})
    return result


def post_device_selection(server, data):
    kind = data.get('selector')
    if kind not in ('audio','display'):
        raise ValueError('Unknown selector.')
    manager_components.require_component_enabled('audio' if kind=='audio' else 'displays')
    if kind=='display':
        kind='directDisplay'
    if 'params' in data:
        return manager_displays.apply_selection(kind, data['params'])
    return manager_displays.selection_inventory(kind)


def post_automation(server, data):
    import automation
    if data.get('op')=='pickPath':
        if not server.transfer_picker.acquire(blocking=False):
            raise ValueError('Finish choosing files in the open dialog first.')
        try:
            paths = server.choose_transfer_files(data.get('folder') is True)
        finally:
            server.transfer_picker.release()
        return {'path':paths[0] if paths else ''}
    return automation.manage(data)


def post_desktop(server, data):
    import desktop_tools
    return desktop_tools.manage(data)


def post_window_expand(server, data):
    import desktop_tools
    allowed = (
        *desktop_tools.PAGES, 'screens', 'screens-profiles', 'screens-gamemode', 'screens-cec',
        'controller-wake', 'controller-mappings', 'keyboard', 'reference',
        'automation', 'custom', 'aliases', 'remote-wake', 'remote-integrations', 'remote-streaming',
        'install', 'diagnostics', 'guides',
    )
    page = data.get('page','') if isinstance(data,dict) else ''
    if page and (not isinstance(page,str) or page not in allowed):
        raise ValueError('Unknown Manager page.')
    commands = getattr(server,'window_commands',None)
    if commands is not None:
        commands.put(('expand',page))
    return {'ok':True,'page':page}


def post_window_compact(server, data):
    commands = getattr(server,'window_commands',None)
    if commands is not None:
        commands.put(('compact',''))
    return {'ok':True}


def remote_manage_integrations(server, data, operation):
    import remote_integrations
    return remote_integrations.manage(data)


def remote_path_permission(server,data,operation):
    import automation_config
    key = data.get('id')
    with core.controller_config_lock():
        if data.get('enabled') is True:
            if data.get('confirmed') is not True:
                raise PermissionError
            # Regranting access cannot silently restart a saved path opener.
            records = automation_config.store()
            changed = False
            for row in records.values():
                if row.get('owner')==key and row.get('enabled') and any(
                        s['id'] in automation_config.LOCAL_PATHS for s in automation_config.all_steps(row)):
                    row['enabled'] = False
                    changed = True
            if changed:
                remote_access.write(remote_access.ROOT/automation_config.FILE,records)
        remote_access.set_device_permission(key,data.get('enabled'),'open-path')
    return {}


def remote_base_permission(server, data, operation):
    remote_access.set_device_permission(data.get('id'),data.get('enabled'),operation.removesuffix('-permission'),
                                        unencrypted_confirmed=data.get('unencryptedConfirmed') is True)
    return {}


def remote_automation_permission(server, data, operation):
    key = data.get('id')
    with core.controller_config_lock():
        # Regranting a scope must never resume the old unattended jobs.
        device = remote_access.devices().get(key) if isinstance(key,str) else None
        if data.get('enabled') is True and device and 'automation' not in device['scopes']:
            remote_access.validate_scopes([*device['scopes'],'automation'],device.get('realm','https'))
            path = remote_access.ROOT/'automations.json'
            records = remote_access.read(path,{})
            paused = [r for r in records.values() if r.get('owner')==key and r.get('enabled')]
            for entry in paused:
                entry['enabled'] = False
            if paused:
                remote_access.write(path,records)
        remote_access.set_device_permission(key,data.get('enabled'),'automation',
                                            unencrypted_confirmed=data.get('unencryptedConfirmed') is True)
    return {}


def remote_integrations_permission(server, data, operation):
    remote_access.set_device_permission(data.get('id'),data.get('enabled'),'integrations')
    return {}


def remote_enable(server, data, operation):
    with release_manager.installation_lock():
        manager_remote.change_remote_https(data, enabled=True)
    return remote_access.public_settings()


def remote_disable_connection(server, data, operation):
    interface = data.get('interface','')
    if not isinstance(interface,str) or len(interface)>64:
        raise ValueError('Choose a valid local network interface.')
    if operation == 'disable-tailscale':
        out=manager_jobs.terminal_action([sys.executable,str(core.MANAGER),
                             '--remote-connection',operation,'--network-interface',interface],
                            'Change Remote connection',track_completion=True)
    else:
        manager_remote.select_remote_connection(operation,interface)
        out=remote_access.public_settings()
    return out


def remote_connection_setup(server, data, operation):
    if operation == 'reconfigure-tailscale' and data.get('confirmed') is not True:
        raise ValueError('Confirm signing this PC out of its current Tailscale account.')
    core.require_connections_backend()
    return manager_jobs.terminal_action([sys.executable,str(core.MANAGER),'--setup-tailscale',*(['--reconfigure-tailscale'] if operation=='reconfigure-tailscale' else [])],
                        'Set up Remote on Tailscale',track_completion=True)


def remote_certificate_support(server, data, operation):
    core.require_connections_backend()
    with manager_remote._REMOTE_SETUP_LOCK:
        if manager_remote._REMOTE_SETUP.get('running'):
            raise ValueError('HTTPS setup is already running.')
        if operation=='certificate-draft':
            if data.get('requested') is False or remote_acme.setup_draft().get('requested'):
                out={'draft':remote_acme.save_setup_draft(data)}
            else:
                out={'draft':remote_acme.setup_draft()}
        else:
            draft=remote_acme.save_setup_draft({**data,'requested':True})
            support=remote_acme.status()
            if support['state']=='missing':
                out=manager_jobs.terminal_action([sys.executable,str(core.CORE_INSTALLER),'--certificate-support'],
                                    'Install Remote certificate support',track_completion=True)
            else:
                out={'support':support,'draft':draft}
    return out


def remote_provision(server, data, operation):
    return manager_remote.start_remote_setup(data)


def remote_invite(server, data, operation):
    core.require_connections_backend()
    with server.invite_lock:
        if server.closing:
            raise ValueError('The Manager is closing.')
        kind = data.get('connection')
        config = remote_access.connection(kind)
        if manager_remote.connection_statuses({kind:config})['status'].get(kind,{}).get('state') != 'Active':
            raise ValueError('Choose an active connection for pairing.')
        if not manager_components.file_transfer_ready():
            data.pop('file-transfer',None)
        if not has_scripts(core.BIN,'clipboard'):
            data['clipboard']=False
        if not has_scripts(core.BIN,'remote-input'):
            data['remote-input']=False
        out=remote_access.invite(data,owner=server.secret,config=config)
        server.created_invite=True
    return out


def remote_cancel_invite(server, data, operation):
    remote_access.cancel_invite(data.get('code'))
    return {}


def remote_revoke(server, data, operation):
    remote_access.revoke(data.get('id'))
    import file_transfer
    file_transfer.Transfers().cleanup()
    return remote_access.public_settings()


def remote_file_transfer_permission(server, data, operation):
    if data.get('enabled') is True and not manager_components.file_transfer_ready():
        raise ValueError('Install or update Remote to use File Transfer.')
    remote_access.set_device_permission(data.get('id'),data.get('enabled'),'file-transfer',
        unencrypted_confirmed=data.get('unencryptedConfirmed'))
    import file_transfer
    file_transfer.Transfers().cleanup()
    return {}


def remote_input_permission(server, data, operation):
    if data.get('enabled') is True and not has_scripts(core.BIN,'remote-input'):
        raise ValueError('Install the Remote Input component to enable this permission.')
    remote_access.set_device_permission(data.get('id'),data.get('enabled'),'remote-input',
        unencrypted_confirmed=data.get('unencryptedConfirmed'))
    return {}


def remote_mic_permission(server, data, operation):
    remote_access.set_device_permission(data.get('id'),data.get('enabled'),'remote-mic',
        unencrypted_confirmed=data.get('unencryptedConfirmed'))
    return {}


def remote_streaming_permission(server, data, operation):
    remote_access.streaming_permission(data.get('id'),data.get('enabled'),
        unencrypted_confirmed=data.get('unencryptedConfirmed'))
    return {}


def remote_streaming_control(server, data, operation):
    import remote_streaming
    with release_manager.installation_lock():
        if operation=='streaming-stop':
            remote_streaming.stop_and_restore()
            out=remote_streaming.service_status()
        elif operation=='streaming-encoder':
            out=remote_streaming.set_encoder(data.get('encoder'))
        elif operation=='streaming-settings':
            out=remote_streaming.set_preferences(data.get('settings'))
        elif operation=='streaming-defaults':
            out=remote_streaming.restore_defaults()
        else:
            if operation=='streaming-configure':
                remote_streaming.require_capture_idle()
            if operation=='streaming-restart':
                remote_streaming.stop()
            out=remote_streaming.configure(data.get('username',''),data.get('password',''),
                                         data.get('port',remote_streaming.SUNSHINE_PORT))
    return out


def post_lan_remote(server, data):
    operation = data.get('operation')
    handler = REMOTE_OPERATIONS.get(operation) if isinstance(operation,str) else None
    if handler is None:
        raise ValueError('Unknown Remote operation')
    return handler(server,data,operation)


def post_lan_wake(server, data):
    return manager_wake.lan_wake_change(data.get('id'),data.get('action'))


def post_profile_import(server, data):
    return manager_profiles.import_portable_profile(data.get('section'),data.get('document'))


def post_screens_save(server, data):
    return manager_displays.save_screens(data['doc'], data.get('baseline'))


def post_screens_preview(server, data):
    manager_components.require_component_enabled('display-hdr')
    return manager_displays.screen_preview(data['name'],data.get('doc'))


def post_screens_audio_test(server, data):
    manager_components.require_component_enabled('system-audio')
    return manager_displays.screen_test_audio(data['name'],data.get('doc'))


def post_screens_apply(server, data):
    manager_components.require_component_enabled('display-hdr')
    return manager_displays.apply_screen(data['name'],data.get('confirmed') is True,profile=data.get('profile'))


def post_controller_save(server, data):
    return manager_controllers.save_mapping(data)


def post_sleep_timer(server, data):
    return manager_wake.update_sleep_timer(data)


def post_controller_preference(server, data):
    return manager_controllers.set_preferred_controller(data.get('which'))


def post_controller_wake(server, data):
    return manager_wake.wake_change(data.get('id'),data.get('action'),data.get('confirmed'),data.get('interval'))


def post_controller_wake_dependencies(server, data):
    return manager_wake.wake_install_dependencies()


def post_controller_wake_device(server, data):
    return manager_wake.wake_device_action(data.get('id'),data.get('action'),data.get('enabled'),data.get('name'),data.get('confirmed'))


def post_controller_audio(server, data):
    return manager_wake.controller_audio_action(
        data.get('id'), data.get('enabled'), output_target=data.get('outputTarget'))


def post_controller_defaults(server, data):
    return manager_profiles.restore_default_controllers(data.get('confirmed'))


def post_controller_test(server, data):
    return manager_wake.test_controller(data['which'],data.get('seconds',30))


def post_hotkeys_save(server, data):
    return manager_keyboard.save_hotkeys(data['hotkeys'])


def post_hotkeys_defaults(server, data):
    return manager_profiles.restore_default_keyboard(data.get('confirmed'))


def post_actions_register(server, data):
    return manager_actions.register_custom_action(data.get('slug',''),data.get('script',''),data.get('args',[]),data.get('category','custom'))


def post_actions_import(server, data):
    return manager_actions.import_custom_action(data.get('slug',''),data.get('filename',''),data.get('content_b64',''),data.get('args',[]),data.get('category','custom'))


def post_actions_delete(server, data):
    return manager_catalog.delete_custom_action(str(data.get('action','')))


def post_aliases_save(server, data):
    return manager_catalog.save_alias_settings(data.get('doc'))


def post_aliases_defaults(server, data):
    return manager_catalog.restore_default_aliases(data.get('confirmed'))


def post_reference_pdf(server, data):
    import base64
    selected=manager_reference.select_reference_sections(manager_reference.shortcut_reference(),data.get('sections'))
    slug='-'.join(s['id'] for s in selected['sections'])
    return {'base64':base64.b64encode(manager_reference.reference_pdf(selected)).decode('ascii'),
         'filename':'bcm-'+slug+'.pdf'}


def post_services_restart(server, data):
    return manager_install.restart_all_managed_services()


_serialized = core.serialized()


@_serialized
def post_install_uninstall_preview(server, data):
    out=manager_install.selective_remove_preview(data.get('components'),data.get('choice'))
    server.selected_removal_token=secrets.token_urlsafe(24)
    server.selected_removal_components=out['selection']
    server.selected_removal_choice=out['choice']
    server.selected_removal_created=time.monotonic()
    out['removalToken']=server.selected_removal_token
    return out


@_serialized
def post_install_uninstall_start(server, data):
    # A preview is optional. Never trust an earlier preview: the
    # actual operation independently rebuilds the removal plan.
    # A supplied preview token must still match the same selection.
    token=data.get('removalToken')
    if token is not None and (not getattr(server,'selected_removal_token',None) or
        token!=server.selected_removal_token or
        sorted(data.get('components') or [])!=server.selected_removal_components or
        data.get('choice')!=server.selected_removal_choice or
        time.monotonic()-server.selected_removal_created>600):
        raise ValueError('Selection changed since the removal preview. Preview again or remove without a preview.')
    server.selected_removal_token=None
    return manager_install.selective_remove_start(data.get('components'),data.get('choice'),data.get('confirmed'))


def post_install_preview(server, data):
    return manager_install.install_preview(data['components'],data['choice'])


def post_install_start(server, data):
    return manager_install.install_start(data['components'],data['choice'],data.get('confirmed'),data.get('preferredController'))


def post_launcher_install(server, data):
    return manager_install.install_kde_launcher()


def post_launcher_refresh(server, data):
    return release_manager.refresh_kde_menu()


def post_update_self(server, data):
    return manager_updates.start_self_update(server, data.get('confirmed'))


def post_update_start(server, data):
    return manager_updates.start_release_update(server,data.get('token'),data.get('confirmed'),
                                                switch_to=data.get('switchTo'))


def post_update_download(server, data):
    target = data.get('switchTo')
    if target is not None and not manager_preferences.settings()['updateCheck']:
        raise ValueError('Enable GitHub checks before switching channels.')
    return manager_updates.download_release(server, data.get('version'), switch_to=target)


def post_diagnose(server, data):
    return manager_diagnostics.diagnose()


def post_diagnostics_bug_report_open(server, data):
    return manager_diagnostics.open_bug_report(data)


def post_backup_preview(server, data):
    import config_backup
    return config_backup.preview_backup(data.get('document'))


def post_backup_restore(server, data):
    import config_backup
    return config_backup.restore_prepared(data.get('document'),confirmed=data.get('confirmed') is True)


def post_action_favorites(server, data):
    return manager_catalog.toggle_action_favorite(data['action'],data['enabled'])


def post_actions_test_preview(server, data):
    return manager_catalog.preview_test_action(data['action'],data.get('text',''))


def post_actions_test_run(server, data):
    return manager_catalog.run_test_action(data['action'],data.get('text',''),data.get('confirmed'),data.get('confirmation'),registered=start_registered)


def post_actions_test_command_preview(server, data):
    return manager_catalog.preview_typed_action(data.get('command',''))


def post_actions_test_command_run(server, data):
    return manager_catalog.run_typed_action(data.get('command',''),data.get('confirmed'),data.get('confirmation'),registered=start_registered)


@_serialized
def post_reset_preview(server, data):
    mode=data.get('mode','reset')
    remove_dependencies=data.get('removeDependencies') is True
    out=manager_install.reset_preview(mode,remove_dependencies)
    server.reset_token=secrets.token_urlsafe(24)
    server.reset_mode=mode
    server.reset_dependencies=remove_dependencies
    server.reset_created=time.monotonic()
    out['resetToken']=server.reset_token
    return out


@_serialized
def post_reset_start(server, data):
    mode=data.get('mode')
    remove_dependencies=data.get('removeDependencies') is True
    if (data.get('resetToken') != getattr(server,'reset_token',None) or
        not getattr(server,'reset_token',None) or
        mode!=getattr(server,'reset_mode',None) or
        remove_dependencies!=getattr(server,'reset_dependencies',False) or
        time.monotonic()-getattr(server,'reset_created',0)>600):
        raise ValueError('Start with a fresh preview for the selected cleanup mode')
    required={'uninstall':'UNINSTALL','complete':'CLEANUP','reset':'RESET'}[mode]
    if data.get('confirmation')!=required or data.get('confirmed') is not True:
        raise ValueError('Type '+required+' and confirm irreversible cleanup')
    server.reset_token=None
    return manager_install.reset_start(mode,True,remove_dependencies)


def post_reset_retry(server, data):
    return manager_install.reset_retry_start(data.get('confirmed'))


def post_system_reboot(server, data):
    return manager_install.system_reboot(data.get('confirmed'))


def post_lan_remote_hostname(server, data):
    return remote_acme.preview(data)


def post_lan_remote_agreement(server, data):
    if not webbrowser.open(remote_acme.AGREEMENT_URL,new=2):
        raise ValueError('Could not open your browser. Copy the agreement link and open it there.')
    return {}


def post_lan_remote_tailnet_dns(server, data):
    import remote_tailscale
    if not webbrowser.open(remote_tailscale.CONSOLE,new=2):
        raise ValueError('Could not open your browser. Copy the Tailnet DNS settings link and open it there.')
    return {}


def post_stop(server, data):
    return {'message':'Manager shutting down.'}


def get_update_check(server, query):
    import release_feed
    prefs = manager_preferences.settings()
    if query == 'periodic=1':
        return release_feed.status(prefs['updateCheck'])
    # A recreated window reads the result of this process's single startup job.
    if worker := getattr(server, 'startup_check', None):
        worker.join()
    automatic = bool(worker and prefs['startupCheck'] and prefs['updateCheck'])
    # First presentation can be hours after minimized login. Reuse a fresh attempt.
    result = release_feed.status(True, reopen=True) if automatic else release_feed.status(False)
    return {**result, 'enabled': prefs['updateCheck'], 'startupChecked': automatic}


def post_update_check(server, data):
    import release_feed
    enabled = manager_preferences.settings()['updateCheck']
    if 'channel' in data:
        if not enabled:
            raise ValueError('Enable GitHub checks before selecting another channel.')
        return release_feed.status(True, force=True, channel=data['channel'])
    return release_feed.status(enabled, force=True)


def post_update_page(server, data):
    import release_feed
    if not webbrowser.open(release_feed.PAGE,new=2):
        raise ValueError('Could not open your browser. Visit '+release_feed.PAGE)
    return {}

GET_ROUTES = {
    '/api/update/check': get_update_check,
    '/api/state': get_state,
    '/api/install/job': get_install_job,
    '/api/update/log': get_update_log,
    '/api/file-transfer': get_file_transfer,
    '/api/manager/changes': get_manager_changes,
    '/api/manager/guides': get_manager_guides,
    '/api/manager/settings': get_manager_settings,
    '/api/manager/quick-panel': get_manager_quick_panel,
    '/api/manager/remote-setup': get_manager_remote_setup,
    '/api/manager/devices': get_manager_devices,
    '/api/lan/wake': get_lan_wake,
    '/api/lan/remote': get_lan_remote,
    '/api/lan/remote/status': get_lan_remote_status,
    '/api/lan/remote/setup': get_lan_remote_setup,
    '/api/profile/export': get_profile_export,
    '/api/backup/export': get_backup_export,
    '/api/diagnostics/bundle': get_diagnostics_bundle,
    '/api/diagnostics/bug-report': get_diagnostics_bug_report,
    '/api/screens': get_screens,
    '/api/screens/detect': get_screens_detect,
    '/api/screens/audio': get_screens_audio,
    '/api/screens/gamemode': get_screens_gamemode,
    '/api/screens/cec': get_screens_cec,
    '/api/sleep-timer': get_sleep_timer,
    '/api/controller/preference': get_controller_preference,
    '/api/controller/wake': get_controller_wake,
    '/api/controllers': get_controllers,
    '/api/hotkeys': get_hotkeys,
    '/api/actions': get_actions,
    '/api/aliases': get_aliases,
    '/api/reference': get_reference,
    '/api/actions-test': get_actions_test,
    '/api/action-favorites': get_action_favorites,
}


POST_ROUTES = {
    '/api/update/check': post_update_check,
    '/api/update/download': post_update_download,
    '/api/update/page': post_update_page,
    '/api/file-transfer': post_file_transfer,
    '/api/components/activation': post_components_activation,
    '/api/manager/settings': post_manager_settings,
    '/api/manager/quick-panel': post_manager_quick_panel,
    '/api/manager/remote-setup': post_manager_remote_setup,
    '/api/pc-status': post_pc_status,
    '/api/device-selection': post_device_selection,
    '/api/automation': post_automation,
    '/api/desktop': post_desktop,
    '/api/window/expand': post_window_expand,
    '/api/window/compact': post_window_compact,
    '/api/lan/remote': post_lan_remote,
    '/api/lan/wake': post_lan_wake,
    '/api/profile/import': post_profile_import,
    '/api/screens/save': post_screens_save,
    '/api/screens/preview': post_screens_preview,
    '/api/screens/audio/test': post_screens_audio_test,
    '/api/screens/apply': post_screens_apply,
    '/api/screens/gamemode': post_screens_gamemode,
    '/api/screens/cec': post_screens_cec,
    '/api/controller/save': post_controller_save,
    '/api/sleep-timer': post_sleep_timer,
    '/api/controller/preference': post_controller_preference,
    '/api/controller/wake': post_controller_wake,
    '/api/controller/wake/dependencies': post_controller_wake_dependencies,
    '/api/controller/wake/device': post_controller_wake_device,
    '/api/controller/audio': post_controller_audio,
    '/api/controller/defaults': post_controller_defaults,
    '/api/controller/test': post_controller_test,
    '/api/hotkeys/save': post_hotkeys_save,
    '/api/hotkeys/defaults': post_hotkeys_defaults,
    '/api/actions/register': post_actions_register,
    '/api/actions/import': post_actions_import,
    '/api/actions/delete': post_actions_delete,
    '/api/aliases/save': post_aliases_save,
    '/api/aliases/defaults': post_aliases_defaults,
    '/api/reference/pdf': post_reference_pdf,
    '/api/services/restart': post_services_restart,
    '/api/install/uninstall/preview': post_install_uninstall_preview,
    '/api/install/uninstall/start': post_install_uninstall_start,
    '/api/install/preview': post_install_preview,
    '/api/install/start': post_install_start,
    '/api/launcher/install': post_launcher_install,
    '/api/launcher/refresh': post_launcher_refresh,
    '/api/update/self': post_update_self,
    '/api/update/start': post_update_start,
    '/api/diagnose': post_diagnose,
    '/api/diagnostics/bug-report/open': post_diagnostics_bug_report_open,
    '/api/backup/preview': post_backup_preview,
    '/api/backup/restore': post_backup_restore,
    '/api/action-favorites': post_action_favorites,
    '/api/actions-test/preview': post_actions_test_preview,
    '/api/actions-test/run': post_actions_test_run,
    '/api/actions-test/command/preview': post_actions_test_command_preview,
    '/api/actions-test/command/run': post_actions_test_command_run,
    '/api/reset/preview': post_reset_preview,
    '/api/reset/start': post_reset_start,
    '/api/reset/retry': post_reset_retry,
    '/api/system/reboot': post_system_reboot,
    '/api/lan/remote/hostname': post_lan_remote_hostname,
    '/api/lan/remote/agreement': post_lan_remote_agreement,
    '/api/lan/remote/tailnet-dns': post_lan_remote_tailnet_dns,
    '/api/stop': post_stop,
}


REMOTE_OPERATIONS = {
    'open-path-permission': remote_path_permission,
    'integrations': remote_manage_integrations,
    **{scope+'-permission':remote_base_permission for scope in ('steam-view','steam-downloads','steam-install','steam-uninstall','configuration','control','clipboard','custom')},
    'automation-permission': remote_automation_permission,
    'integrations-permission': remote_integrations_permission,
    'enable': remote_enable,
    'disable-http': remote_disable_connection,
    'disable-https': remote_disable_connection,
    'disable-tailscale': remote_disable_connection,
    'connection-http': remote_disable_connection,
    'connection-https': remote_disable_connection,
    'connection-tailscale': remote_connection_setup,
    'reconfigure-tailscale': remote_connection_setup,
    'certificate-support': remote_certificate_support,
    'certificate-draft': remote_certificate_support,
    'provision': remote_provision,
    'invite': remote_invite,
    'cancel-invite': remote_cancel_invite,
    'revoke': remote_revoke,
    'file-transfer-permission': remote_file_transfer_permission,
    'remote-input-permission': remote_input_permission,
    'remote-mic-permission': remote_mic_permission,
    'streaming-permission': remote_streaming_permission,
    'streaming-configure': remote_streaming_control,
    'streaming-restart': remote_streaming_control,
    'streaming-stop': remote_streaming_control,
    'streaming-encoder': remote_streaming_control,
    'streaming-settings': remote_streaming_control,
    'streaming-defaults': remote_streaming_control,
}
