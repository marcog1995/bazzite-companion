"""Isolated launcher, plugin ownership and cleanup regression checks."""

import json
import os
from pathlib import Path
import tempfile
import sys
import subprocess
import unittest
from unittest.mock import patch

from build_release import SRC_DIR, build_pyz, current_version
import manager_fixture

sys.path.insert(0,str(SRC_DIR))

import decky_installer
import release_manager as release
import reset_tool
import selective_uninstall


class CleanupTests(unittest.TestCase):
    manager = None

    def test_partial_remote_removes_only_verified_service(self):
        import remote_access
        module = selective_uninstall
        self.put(module.bcm_paths.REMOTE_UNIT)
        with (patch.object(module,'USER_UNITS',self.home),
              patch.object(module,'unit_identity',return_value=True),
              patch.object(module,'installed',return_value={'bcm-remote'}),
              patch.object(module,'manifest',return_value={}),
              patch.object(remote_access,'addon_installed',return_value=False)):
            plan = module.removal_plan({'bcm-remote'})
            self.assertEqual(plan['user_paths'],[self.home/module.bcm_paths.REMOTE_UNIT])
            self.assertTrue(plan['user_paths'][0].exists())

    def test_shell_removal_preserves_edited_stanza(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            path = home / '.bashrc'
            edited = ('# >>> BCM SSH COMMANDS >>>\n'
                      'echo bazzite-companion-manager/bin\n'
                      '# <<< BCM SSH COMMANDS <<<\n')
            path.write_text(edited)
            with patch.object(selective_uninstall, 'HOME', home), self.assertRaises(ValueError):
                selective_uninstall.remove_shell_integration()
            self.assertEqual(path.read_text(), edited)
            path.write_bytes(b'echo hello\r\n')
            path.chmod(0o640)
            release.shell_path(home,install=True)
            self.assertTrue(path.read_bytes().startswith(release.SHELL_BLOCK.encode()))
            with patch.object(selective_uninstall, 'HOME', home):
                selective_uninstall.remove_shell_integration()
            self.assertEqual(path.read_bytes(),b'echo hello\r\n')
            self.assertEqual(path.stat().st_mode & 0o777,0o640)

    @classmethod
    def setUpClass(cls):
        temp = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.payload = build_pyz(current_version(), temp)
        cls.payload_dir = temp/'payload'
        release.extract_payload(cls.payload, cls.payload_dir)

    def manager_module(self):
        if self.manager is None:
            type(self).manager = manager_fixture.load_manager(self.payload_dir)
        return self.manager

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.dict(os.environ, {'DBUS_SESSION_BUS_ADDRESS':'', 'XDG_DATA_HOME':'', 'XDG_CONFIG_HOME':''}))
        self.enterContext(patch.object(reset_tool, 'admin_removals', return_value=[]))
        self.enterContext(patch.object(reset_tool, 'system_launchers', return_value=[]))
        self.enterContext(patch.object(reset_tool, 'remaining_managed_units', return_value=[]))
        self.enterContext(patch.object(reset_tool, 'execute', return_value=True))
        self.enterContext(patch.object(reset_tool.wake_on_controller, 'cleanup'))
        self.enterContext(patch.object(reset_tool.controller_bt_audio, 'cleanup'))
        self.enterContext(patch.object(reset_tool.wake_on_lan, 'cleanup'))
        self.cache = self.enterContext(patch.object(
            release, 'refresh_kde_menu', return_value={'refreshed':True, 'message':'Fixture index refreshed.'}))
        self.apps = self.home/'.local/share/applications'
        self.desktop = self.apps/'bazzite-companion-manager.desktop'
        self.permanent = self.home/'.local/opt/bazzite-companion-manager'
        self.executable = self.permanent/'Bazzite-Companion-Manager.pyz'
        icons = self.home/'.local/share/icons/hicolor/256x256/apps'
        for name,value in {'APP_DIR':self.permanent,'APP_FILE':self.executable,'DESKTOP_FILE':self.desktop,
                           'ICON_DIR':icons,'LEGACY_ICON_FILE':icons/'bazzite-companion-manager.png'}.items():
            self.enterContext(patch.object(release,name,value))

    def put(self, path, value='fixture'):
        file = self.home/path
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_text(value)
        return file

    def test_reinstall_reuses_launcher_id_after_each_full_removal_mode(self):
        self.enterContext(patch.object(reset_tool.release_manager,'timer_state',return_value=False))
        for mode in ('uninstall','complete'):
            with self.subTest(mode=mode):
                release.install_launcher(self.payload)
                bodies = self.desktop.read_text()
                legacy = self.put('.local/share/applications/submenu/legacy.desktop',bodies)
                other = self.put('.local/share/applications/other.desktop','[Desktop Entry]\nExec=other\n')
                autostart = self.put('.config/autostart/old-launcher.desktop',bodies)
                menu = self.put('.config/menus/applications-kmenuedit.menu',
                                '<Menu><Filename>bazzite-companion-manager.desktop</Filename><Filename>other.desktop</Filename></Menu>')
                link = self.desktop.with_name('bcm-link.desktop')
                link.symlink_to(self.desktop)
                config = self.put('.config/bazzite-companion-manager/preferences.json')
                unrelated = self.put('.local/opt/bazzite-companion-manager/user-note')
                self.cache.reset_mock()
                self.assertEqual(reset_tool.apply(mode,self.home,'fixture'),0)
                self.cache.assert_called_once_with()
                for path in (self.desktop,legacy,autostart,link,self.executable):
                    self.assertFalse(path.exists() or path.is_symlink(),path)
                self.assertEqual(config.exists(),mode=='uninstall')
                self.assertEqual(menu.read_text(),'<Menu><Filename>other.desktop</Filename></Menu>')
                self.assertTrue(other.is_file())
                self.assertTrue(unrelated.is_file())
                self.assertEqual(list(release.launcher_icons(self.home)),[])
                release.install_launcher(self.payload)
                release.install_launcher(self.payload)
                self.assertEqual(release.launcher_artifacts(self.home),[self.desktop])
                self.assertEqual(len(list(release.launcher_icons(self.home))),1)

    def test_system_and_autostart_scan_only_matches_the_owned_executable(self):
        directory = self.home/'system-apps'
        owner = self.put(directory/'manager.desktop',f'[Desktop Entry]\nExec=python3 "{self.executable}"\n')
        other = self.put(directory/'other.desktop','[Desktop Entry]\nExec=unrelated\n')
        with patch.object(release,'launcher_roots',return_value=(directory,)):
            self.assertEqual(release.launcher_artifacts(self.home,system=True),[owner])
        self.assertTrue(other.is_file())

    def test_cleanup_probes_timer_even_without_record(self):
        config = self.home/'.config/bazzite-companion-manager'
        with patch.object(release.subprocess,'run') as run:
            active = subprocess.CompletedProcess([],0,stdout='active')
            failed = subprocess.CompletedProcess([],1,stdout='')
            run.side_effect = [active,failed,active]
            with self.assertRaises(ValueError):
                release.retire_timer(config)
            self.assertEqual([c.args[0][2] for c in run.call_args_list],['is-active','stop','is-active'])
            run.side_effect = [active,subprocess.CompletedProcess([],0,stdout='')]
            release.retire_timer(config)
            self.assertEqual(run.call_args.args[0],['systemctl','--user','stop',release.SLEEP_TIMER_UNIT])

    def test_complete_cleanup_preserves_uncertain_timer(self):
        path=self.put('.config/bazzite-companion-manager/sleep-timer.json','{}')
        with patch.object(release,'subprocess',wraps=subprocess) as service:
            run=service.run
            run.return_value=subprocess.CompletedProcess([],1,stdout='')
            self.assertNotEqual(reset_tool.apply('complete',self.home,'fixture'),0)
            self.assertTrue(path.exists())
            self.assertEqual(run.call_args.args[0],['systemctl','--user','is-active','bcm-sleep-timer.service'])
            run.return_value=subprocess.CompletedProcess([],0,stdout='')
            self.assertEqual(reset_tool.apply('complete',self.home,'fixture'),0)
            self.assertFalse(path.exists())

    def test_capture_launcher_has_one_removal_owner(self):
        self.enterContext(patch.object(reset_tool.release_manager,'timer_state',return_value=False))
        import remote_streaming
        path = self.put('.local/share/applications/'+remote_streaming.APP_ID+'.kwin42.desktop',
                        'Exec='+str(release.bcm_paths.streaming_dir(release.bcm_paths.data_dir(self.home))/'sunshine')+
                        '\nNoDisplay=true\nX-KDE-Wayland-Interfaces=zkde_screencast_unstable_v1\n')
        with patch.dict(os.environ, {'XDG_DATA_HOME':str(self.home/'.local/share')}):
            self.assertIn(path,release.launcher_artifacts(self.home))
            self.assertIn(path,list(remote_streaming.capture_permission_files(self.home)))
            report=reset_tool.preview('complete',self.home,'fixture')
            self.assertEqual(report.count(str(path)),1)
            self.assertNotIn('REMOVED:',report)
            self.assertIn('Will be restored',report)
            self.assertTrue(path.exists())
            with patch.object(reset_tool,'remove_except',wraps=reset_tool.remove_except) as remove:
                self.assertEqual(reset_tool.apply('complete',self.home,'fixture'),0)
                self.assertNotIn(path,[call.args[0] for call in remove.call_args_list])
            self.assertFalse(path.exists())

    def test_game_output_cleanup(self):
        self.enterContext(patch.object(reset_tool.release_manager,'timer_state',return_value=False))
        name='.config/environment.d/90-bcm-gamemode-display.conf'
        path=self.put(name,'OUTPUT_CONNECTOR=DP-2,*\n')
        self.assertIn(str(path),reset_tool.preview('complete',self.home,'fixture'))
        self.assertNotIn(str(path),reset_tool.preview('uninstall',self.home,'fixture'))
        self.assertEqual(reset_tool.apply('uninstall',self.home,'fixture'),0)
        self.assertTrue(path.exists())
        self.assertEqual(reset_tool.apply('complete',self.home,'fixture'),0)
        self.assertFalse(path.exists())
        target=self.put('other','OUTPUT_CONNECTOR=DP-1,*\n')
        path.symlink_to(target)
        self.assertEqual(reset_tool.apply('complete',self.home,'fixture'),0)
        self.assertTrue(path.is_symlink() and target.exists())
        path.unlink()
        path.write_text('OUTPUT_CONNECTOR=DP-1,*\nOTHER=1\n')
        self.assertEqual(reset_tool.apply('complete',self.home,'fixture'),0)
        self.assertTrue(path.exists())

    def test_cleanup_keeps_decky_and_shared_runtime_for_both_loader_origins(self):
        self.enterContext(patch.object(reset_tool.release_manager,'timer_state',return_value=False))
        for mode,origin in (('uninstall','preinstalled'),('complete','preinstalled'),
                            ('complete','legacy-manager-record')):
            with self.subTest(mode=mode,origin=origin):
                keep = {self.put(path):'fixture' for path in (
                    'homebrew/services/PluginLoader','homebrew/settings/pluginOrder.json',
                    'homebrew/plugins/other-plugin/main.py','homebrew/settings/other-plugin/settings.json',
                    'homebrew/data/other-plugin/cache','homebrew/logs/other-plugin/run.log',
                    '.local/share/Steam/.cef-enable-remote-debugging')}
                plugin = self.put('homebrew/plugins/BazziteCompanionManager/plugin.json',
                                  json.dumps({'name':'Bazzite Companion Manager'})).parent
                owned_log = self.put('homebrew/logs/BazziteCompanionManager/run.log')
                legacy = origin=='legacy-manager-record'
                data = {'packages':['decky-loader','bluez'], 'services':
                        {'plugin_loader.service':{'enabled':True,'started':True}}} if legacy else {}
                reset_tool.host_dependencies.write(self.home,data)
                with patch.object(reset_tool.host_dependencies,'requested_layers',return_value={'bluez'}), \
                     patch.object(reset_tool.host_dependencies,'rpm_present',return_value=False), \
                     patch.object(reset_tool.host_dependencies,'remove',wraps=reset_tool.host_dependencies.remove) as remove:
                    options = reset_tool.host_dependencies.plan(self.home) if mode=='complete' else None
                    if options:
                        self.assertEqual(options['services'],{})
                        self.assertEqual(options['known'],[])
                    reset_tool.execute.reset_mock()
                    self.assertEqual(reset_tool.apply(mode,self.home,'fixture',dependencies=options),0)
                    self.assertEqual(remove.called,mode=='complete')
                self.assertFalse(plugin.exists() or owned_log.exists())
                self.assertEqual({path:path.read_text() for path in keep},keep)
                service_changes = [cmd.args for cmd in reset_tool.execute.call_args_list]
                self.assertEqual(service_changes,[('systemctl','--user','daemon-reload')])

    def test_sudoers_resources_require_exact_contents_and_are_optional(self):
        path = Path('/etc/sudoers.d/bcm-power-fixture')
        allowed = release.bcm_paths.sudoers_rule('fixture','power')
        for probe, contents, expected in (([0], '', False), ([1,1], '', None),
                                          ([1,0,0],allowed,True), ([1,0,0],allowed+' # edited',False)):
            with self.subTest(probe=probe,expected=expected), patch.object(
                    release.subprocess,'run',side_effect=[
                        subprocess.CompletedProcess([],code,stdout=contents) for code in probe]) as run:
                self.assertIs(release.owned_sudoers_rule(path,'fixture'),expected)
                self.assertEqual(len(run.call_args_list),len(probe))

    def test_cleanup_is_repeatable_and_keeps_unrelated_installation_state(self):
        self.enterContext(patch.object(reset_tool.release_manager,'timer_state',return_value=False))
        config = self.put('.config/bazzite-companion-manager/settings.json','{}')
        copied = self.put('.local/share/bazzite-companion-manager/actions/copy.sh')
        source = self.put('documents/original-action.sh')
        other = self.put('.config/other-manager/settings.json')
        release.install_launcher(self.payload)
        self.assertEqual(reset_tool.apply('uninstall',self.home,'fixture'),0)
        self.assertTrue(config.exists() and copied.exists())
        release.install_launcher(self.payload)
        for _ in range(2):
            self.assertEqual(reset_tool.apply('complete',self.home,'fixture'),0)
            self.assertFalse(config.exists() or copied.exists() or self.desktop.exists())
            self.assertTrue(source.exists() and other.exists())
        release.install_launcher(self.payload)
        self.assertTrue(release.launcher_state()['installed'])

    def test_decky_removal_rejects_an_unrelated_plugin_at_the_same_path(self):
        path = self.put('homebrew/plugins/BazziteCompanionManager/plugin.json','{"name":"Another plugin"}')
        with self.assertRaisesRegex(ValueError,'belongs to another plugin'):
            decky_installer.remove_plugin(self.home)
        self.assertEqual(path.read_text(),'{"name":"Another plugin"}')

    def test_cleanup_keeps_remote_state_and_dependencies_when_stop_fails(self):
        self.enterContext(patch.object(reset_tool.release_manager,'timer_state',return_value=False))
        unit = reset_tool.bcm_paths.REMOTE_UNIT
        self.put('.config/systemd/user/'+unit,
                 '[Unit]\nDescription=Bazzite Companion Manager - BCM Remote\n[Service]\nExecStart=/usr/bin/python3 "%h/.local/share/bazzite-companion-manager/backend/remote_server.py"\n')
        settings = self.put('.config/bazzite-companion-manager/remote-settings.json','{}')
        transfers = self.put('.config/bazzite-companion-manager/file-transfers/fixture')
        backend = self.put('.local/share/bazzite-companion-manager/backend/remote_server.py')
        ledger = reset_tool.host_dependencies.ledger_path(self.home)
        reset_tool.host_dependencies.write(self.home,{'packages':['lego']})
        with (patch.object(reset_tool,'execute',side_effect=lambda *args: args[-2:] != ('--now',unit)),
              patch.object(reset_tool.host_dependencies,'remove') as remove):
            self.assertEqual(reset_tool.apply('complete',self.home,'fixture',dependencies={}),1)
        self.assertTrue(all(path.is_file() for path in (settings,transfers,backend,ledger)))
        remove.assert_not_called()

    def _stage_payload(self, payload, staged):
        with patch.object(Path, 'home', return_value=staged.parent/'home'):
            packaged_manager = manager_fixture.load_manager(payload)
            staged.mkdir()
            packaged_manager.manager_install.stage_cleanup_modules(staged)

    def test_packaged_cleanup_modules_import_and_run_from_isolated_temporary_staging(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            payload = root/'payload'
            release.extract_payload(self.payload, payload)
            staged = root/'staged'
            self._stage_payload(payload, staged)
            self.assertEqual((staged/'controller_bt_audio.py').read_bytes(),
                             (payload/'controller_bt_audio.py').read_bytes())
            home = root/'home'
            (home/'run').mkdir(parents=True)
            env = {**os.environ, 'HOME':str(home),
                   'XDG_DATA_HOME':str(home/'.local/share'),
                   'XDG_CONFIG_HOME':str(home/'.config'),
                   'XDG_CACHE_HOME':str(home/'.cache'),
                   'XDG_RUNTIME_DIR':str(home/'run'),
                   'DBUS_SESSION_BUS_ADDRESS':''}
            preview = subprocess.run(
                [sys.executable,'-I','-B',str(staged/'reset_tool.py'),
                 '--preview','--mode','complete'],
                cwd=staged, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(preview.returncode,0,preview.stderr)
            self.assertIn('Complete Cleanup',preview.stdout)
            for script in ('wake_on_controller.py','selective_uninstall.py',
                           'update_install.py','decky_installer.py'):
                with self.subTest(script=script):
                    result = subprocess.run(
                        [sys.executable,'-I','-B',str(staged/script),'--help'],
                        cwd=staged, env=env, capture_output=True, text=True, timeout=30)
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertNotIn('ModuleNotFoundError',result.stderr)
            imported = subprocess.run(
                [sys.executable,'-I','-B','-c',
                 'import sys; sys.path.insert(0, sys.argv[1]); import install_selected',
                 str(staged)],
                cwd=staged, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(imported.returncode,0,imported.stderr)
            self.assertNotIn('ModuleNotFoundError',imported.stderr)

    def test_packaged_pyz_complete_cleanup_recovers_from_bluetooth_audio_failure(self):
        script = r'''
import json
import sys
from pathlib import Path
from unittest.mock import patch

staged, home = map(Path, sys.argv[1:3])
sys.path.insert(0, str(staged))
import controller_bt_audio
import release_manager
import remote_streaming
import reset_tool
assert Path(reset_tool.controller_bt_audio.__file__).resolve().parent == staged.resolve()
home.mkdir(parents=True, exist_ok=True)
conf = home/'.config/bazzite-companion-manager'
conf.mkdir(parents=True, exist_ok=True)
(conf/'settings.json').write_text('{}')
state = controller_bt_audio.state_file(home)
state.write_text(json.dumps({'devices': []}))
monitor = conf/'controller-wake-devices.json'
monitor.write_text('{}')

def run_cleanup(audio_failure):
    with patch.object(release_manager,'timer_state',return_value=False), \
         patch.object(reset_tool,'admin_removals',return_value=[]), \
         patch.object(reset_tool,'system_launchers',return_value=[]), \
         patch.object(reset_tool,'remaining_managed_units',return_value=[]), \
         patch.object(reset_tool,'remaining_remote_listeners',return_value=[]), \
         patch.object(reset_tool,'execute',return_value=True), \
         patch.object(reset_tool.wake_on_controller,'cleanup'), \
         patch.object(reset_tool.wake_on_lan,'cleanup'), \
         patch.object(reset_tool.decky_installer,'plugin_removals',return_value=[]), \
         patch.object(reset_tool.decky_installer,'remove_plugin'), \
         patch.object(release_manager,'refresh_kde_menu',
                      return_value={'message':'ok','refreshed':True}), \
         patch.object(remote_streaming,'service_status',return_value={'canStop':False}), \
         patch.object(remote_streaming,'remove_capture_permissions'), \
         patch.object(reset_tool.controller_bt_audio,'cleanup',
                      side_effect=(ValueError('Could not stop Bluetooth audio') if audio_failure else None)):
        return reset_tool.apply('complete', home, 'fixture')

code = run_cleanup(True)
assert code == 1, code
assert state.is_file() and monitor.is_file()
recovery = reset_tool.read_recovery(home)
assert recovery and recovery['mode'] == 'complete'
assert any('Bluetooth controller audio' in item for item in recovery['failed']), recovery
assert str(state) in recovery['retained'], recovery
code = run_cleanup(False)
assert code == 0, code
assert reset_tool.read_recovery(home) is None
assert not state.exists()
'''
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            payload = root/'payload'
            release.extract_payload(self.payload, payload)
            staged = root/'staged'
            self._stage_payload(payload, staged)
            home = root/'home'
            home.mkdir()
            (home/'run').mkdir(mode=0o700)
            env = {**os.environ, 'HOME':str(home),'DBUS_SESSION_BUS_ADDRESS':'',
                   'XDG_CONFIG_HOME':str(home/'.config'),
                   'XDG_DATA_HOME':str(home/'.local/share'),
                   'XDG_CACHE_HOME':str(home/'.cache'),
                   'XDG_RUNTIME_DIR':str(home/'run')}
            result = subprocess.run(
                [sys.executable,'-I','-B','-c',script,str(staged),str(home)],
                cwd=staged, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode,0,result.stderr+result.stdout)

    def test_reset_retry_restarts_saved_cleanup_from_manager(self):
        manager = self.manager_module()
        reset_tool.write_recovery(self.home, mode='complete', failed=['Stop Bluetooth controller audio output'],
                                  retained=set(), remove_dependencies=True)
        with patch.object(manager.core,'HOME',self.home), \
             patch.object(manager.manager_install,'reset_start',return_value={'message':'Retry started.'}) as start:
            self.assertEqual(manager.manager_install.reset_retry_start(True), {'message':'Retry started.'})
            start.assert_called_once_with('complete', True, True)
            with self.assertRaisesRegex(ValueError,'Confirm'):
                manager.manager_install.reset_retry_start(False)
            reset_tool.clear_recovery(self.home)
            with self.assertRaisesRegex(ValueError,'No incomplete cleanup'):
                manager.manager_install.reset_retry_start(True)

    def test_reboot_notice_uses_live_deployment_and_reports_affected_and_available(self):
        manager = self.manager_module()
        import host_dependencies
        def deployment(layers, local=()):
            return host_dependencies._deployment_info({
                'requested-packages':list(layers),
                'packages':list(layers),
                'requested-local-packages':list(local),
            })
        snapshot = {'available':True,'staged':True,
                    'booted':deployment(['xclip']),
                    'next':deployment(['xclip','lego'],['Sunshine-2026.914.233613-1.fc45.x86_64'])}
        report = {'entries':[
            {'id':'lego','name':'lego','package':'lego','status':'pending-install',
             'components':['bcm-remote'],'requirement':'required'},
            {'id':'sunshine','name':'Sunshine','package':'Sunshine','status':'pending-install',
             'components':['bcm-remote','remote-streaming'],'requirement':'required'}]}
        features = {
            'clipboard':{'installed':True,'state':'installed'},
            'system-audio':{'installed':True,'state':'installed'},
            'bcm-remote':{'installed':True,'state':'pending-install'},
            'remote-streaming':{'installed':True,'state':'pending-install'},
        }
        with patch.object(Path,'home',return_value=self.home):
            notice = manager.manager_state._reboot_notice(report, snapshot, features)
        self.assertTrue(notice['required'])
        self.assertEqual(notice['pendingInstall'],['Sunshine','lego'])
        self.assertEqual(notice['affectedComponents'], ['Automatic Local HTTPS certificates', 'Native Sunshine capture'])
        self.assertNotIn('Clipboard',notice['availableNow'])
        self.assertNotIn('Remote',notice['availableNow'])
        self.assertIn('Restart Bazzite',notice['summary'])
        with patch.object(host_dependencies, 'live_reboot_status', return_value={
                'required':True, 'packages':['xclip'], 'pendingInstall':['xclip'],
                'snapshotAvailable':True, 'components':['audio','displays','power']}):
            features['keyboard-shortcuts'] = {'installed':True, 'enabled':True, 'desired':True,
                                              'state':'configuration-required','health':'configuration-required'}
            notice = manager.manager_state._reboot_notice({'entries':[{
                'id':'xclip', 'package':'xclip', 'status':'pending-install'}]}, snapshot, features)
            self.assertEqual(notice['affectedComponents'], ['Game Mode and X11 clipboard reading'])
            self.assertFalse(notice['availableNow'])

    def test_post_reboot_reconciliation_activates_enabled_owned_services_only(self):
        manager = self.manager_module()
        import host_dependencies
        import component_state
        home = self.home
        user_units = home/'.config/systemd/user'
        user_units.mkdir(parents=True)
        for unit in (manager.core.bcm_paths.REMOTE_UNIT, manager.core.bcm_paths.STEAM_UNIT,
                     manager.core.bcm_paths.GAMEPAD_UNIT):
            (user_units/unit).write_text('[Unit]\n')
        system_units = home/'etc-systemd'
        system_units.mkdir()
        for unit in (manager.core.bcm_paths.YDOTOOL_UNIT, release.KEYBOARD_UNITS[0]):
            (system_units/unit).write_text('[Unit]\n')
        component_state.set_enabled('controller-input', False, home)
        host_dependencies.write_reboot_state(home, {
            'bootId':'old','pendingInstall':['lego'],'pendingRemoval':[],
            'components':['bcm-remote']})
        calls = []

        def fake_check(args, timeout=12):
            calls.append(list(args))
            if 'is-active' in args:
                return {'code':3,'output':''}
            if args and args[0] == 'sudo':
                return {'code':0,'output':''}
            if args[:2] == ['systemctl','start']:
                return {'code':1,'output':'polkit denied'}
            return {'code':0,'output':''}

        clean = {'available':True,'staged':False,
                 'booted':host_dependencies._empty_deployment_info(),
                 'next':host_dependencies._empty_deployment_info()}
        with patch.object(manager.core,'HOME',home), \
             patch.object(Path,'home',return_value=home), \
             patch.object(manager.core,'SYSTEM_UNIT_DIR',system_units), \
             patch.object(manager.core.bcm_paths,'owns_unit',side_effect=lambda path: path.is_file()), \
             patch.object(manager.core,'script_check',side_effect=fake_check), \
             patch.object(manager.manager_components,'installed_components',return_value={}), \
             patch.object(host_dependencies,'command_available',side_effect=lambda name: name=='ydotoold'):
            outcome = manager.manager_state.reconcile_after_reboot(snapshot=clean)
        self.assertTrue(outcome['performed'])
        self.assertTrue(outcome['dependenciesVerified'])
        self.assertIn(['systemctl','--user','start','bcm-remote.service'],calls)
        self.assertIn(['sudo','-n','systemctl','start','bcm-ydotoold.service'],calls)
        self.assertFalse(any('bcm-controller-steam.service' in call for call in calls
                             if 'start' in call))
        self.assertFalse(any('bcm-controller-gamepads.service' in call for call in calls
                             if 'start' in call))
        self.assertEqual(host_dependencies.read_reboot_state(home),{})

    def test_post_reboot_reconciliation_defers_while_packages_remain_pending(self):
        manager = self.manager_module()
        import host_dependencies
        host_dependencies.write_reboot_state(self.home, {
            'bootId':'old','pendingInstall':['lego'],'pendingRemoval':[],
            'components':['bcm-remote']})
        pending = {'available':True,'staged':True,
                   'booted':host_dependencies._empty_deployment_info(),
                   'next':host_dependencies._deployment_info({
                       'requested-packages':['lego'],'packages':['lego']})}
        with patch.object(manager.core,'HOME',self.home), \
             patch.object(manager.core,'script_check') as check, \
             patch.object(manager.manager_components,'installed_components',return_value={}):
            outcome = manager.manager_state.reconcile_after_reboot(snapshot=pending)
        self.assertFalse(outcome['performed'])
        self.assertTrue(outcome['pending'])
        check.assert_not_called()
        self.assertTrue(host_dependencies.read_reboot_state(self.home))

    def test_terminal_rechecks_the_plan_under_the_installation_lock(self):
        from contextlib import nullcontext
        import install_selected
        manager = self.manager_module()
        with (patch.dict(sys.modules, {'manager_install':manager.manager_install,'manager_core':manager.core}),
              patch.object(sys, 'argv', ['install_selected.py','--components','audio,steam']),
              patch.object(install_selected,'installation_lock',return_value=nullcontext()),
              patch.object(install_selected.os,'geteuid',return_value=1000),
              patch.object(install_selected,'install') as apply,
              patch.object(manager.manager_install,'plan_install',return_value=(['audio'],'none')) as plan):
            install_selected.main()
            apply.assert_called_once_with(['audio'],None)
            plan.return_value = (['audio','power'],'none')
            with self.assertRaisesRegex(ValueError,'requirements changed'):
                install_selected.main()
            self.assertEqual(apply.call_count,1)

    def test_required_core_and_all_optional_combinations(self):
        from components import (PACKAGE_CHOICES, SYSTEM_FEATURES, CONTROLLER_RUNTIME,
                                installation_changes)
        import selective_uninstall
        manager = self.manager_module()
        choices = [key for key in PACKAGE_CHOICES if key != 'system-features']
        self.assertEqual(len(choices), 5)
        for mask in range(32):
            requested = [key for index,key in enumerate(choices) if mask & (1 << index)]
            expected = set(SYSTEM_FEATURES)
            for key in requested:
                expected.update(PACKAGE_CHOICES[key])
            if 'decky' in requested:
                expected.add(CONTROLLER_RUNTIME)
            with (self.subTest(choices=requested),
                  patch.object(manager.manager_components, 'installed_components', return_value={}),
                  patch.object(manager.core, 'installed_universal', return_value=False),
                  patch.object(manager.manager_components, 'component_health', return_value={})):
                steps, reader = manager.manager_install.plan_install(requested, 'none')
                self.assertEqual(set(steps), expected)
                self.assertEqual(reader == 'universal', CONTROLLER_RUNTIME in expected)
                healthy = dict.fromkeys(expected, True)
                self.assertEqual(installation_changes(expected, healthy, {}), [])
                self.assertEqual(installation_changes(expected, healthy,
                    {'system-audio': {'pendingRemoval': ['playerctl']}}), ['audio'])
                del healthy['power']
                self.assertEqual(installation_changes(expected, healthy, {}), ['power'])
        for module in SYSTEM_FEATURES:
            with self.assertRaisesRegex(ValueError, 'required'):
                selective_uninstall.removal_plan({module})

    def test_selective_optional_removal_keeps_shared_and_unselected_resources(self):
        import selective_uninstall as removal
        config = self.home/'config'
        share = self.home/'share'
        binary = share/'bin'
        config.mkdir()
        binary.mkdir(parents=True)
        controller = binary/'controller-shortcuts-config'
        controller.write_text('owned controller script')
        clipboard = binary/'clipboard-ssh'
        clipboard.write_text('owned clipboard script')
        saved = config/'controller-mappings.json'
        saved.write_text('saved mappings')
        current = {'controllers', 'decky', 'clipboard', 'audio', 'bcm-remote', 'remote-input', 'ssh'}
        manifest = config/'components.json'
        manifest.write_text(json.dumps({'components': sorted(current), 'files': {
            str(controller): removal.digest(controller), str(clipboard): removal.digest(clipboard)}}))
        with (patch.multiple(removal, HOME=self.home, CONF=config, SHARE=share, BIN=binary,
                             USER_UNITS=self.home/'user-units', SYS_UNITS=self.home/'system-units'),
              patch.object(removal, 'installed', return_value=current),
              patch.object(removal.os, 'geteuid', return_value=1000),
              patch.object(removal, 'execute', return_value=True) as execute,
              patch.object(removal.wake_on_controller, 'cleanup'),
              patch.object(removal.controller_bt_audio, 'cleanup'),
              patch.object(removal.decky_installer, 'remove_plugin') as remove_plugin):
            with self.assertRaisesRegex(ValueError, 'required by decky'):
                removal.removal_plan({'controllers'})
            plan = removal.removal_plan({'decky', 'controllers'})
            self.assertEqual(set(plan['remaining']), current-{'decky', 'controllers'})
            self.assertEqual(removal.remove_locked(plan), 0)
            remove_plugin.assert_called_once_with(self.home)
            self.assertFalse(any('plugin_loader.service' in call.args for call in execute.call_args_list))
        self.assertFalse(controller.exists())
        self.assertEqual(clipboard.read_text(), 'owned clipboard script')
        self.assertEqual(saved.read_text(), 'saved mappings')
        result = json.loads(manifest.read_text())
        self.assertEqual(set(result['components']), current-{'decky', 'controllers'})
        self.assertEqual(set(result['files']), {str(clipboard)})

    def test_install_all_includes_missing_and_repairable_components(self):
        manager = self.manager_module()
        import decky_installer
        import remote_streaming
        with patch.object(manager.core,'HOME',self.home), \
             patch.object(manager.manager_components,'installed_components',return_value={}), \
             patch.object(manager.core,'installed_universal',return_value=False), \
             patch.object(manager.manager_components,'component_health',return_value={
                 'clipboard':{'state':'missing'}}), \
             patch.object(decky_installer,'installed_loader',return_value=False), \
             patch.object(remote_streaming,'preflight',return_value=(None,'',[])), \
             patch.object(manager.manager_install,'install_preview',side_effect=lambda components,controller: {
                 'components':components,'controller':controller,'output':'preview'}) as preview:
            plan = manager.manager_install.install_all(False)
        self.assertTrue({'system-features','bcm-remote','input-controller',
                         'input-keyboard','input-ssh'}.issubset(plan['components']))
        self.assertNotIn('decky',plan['components'])
        preview.assert_called_once()
        with patch.object(manager.core,'HOME',self.home), \
             patch.object(manager.manager_components,'installed_components',return_value={
                 'bcm-remote':True,'clipboard':True,'audio':True,'displays':True,
                 'session':True,'steam':True,'power':True,'system':True,
                 'display-manager':True,'remote-streaming':True,'remote-input':True,
                 'keyboard':True,'ssh':True}), \
             patch.object(manager.core,'installed_universal',return_value=False), \
             patch.object(manager.manager_components,'component_health',return_value={
                 'bcm-remote':{'state':'missing'},'clipboard':{'state':'installed'},
                 'system-audio':{'state':'installed'},'display-hdr':{'state':'installed'},
                 'system-session':{'state':'installed'},'steam-controls':{'state':'installed'},
                 'system-power':{'state':'installed'},'system-controls':{'state':'installed'},
                 'display-manager':{'state':'installed'},'remote-streaming':{'state':'installed'},
                 'remote-input':{'state':'installed'},'keyboard-shortcuts':{'state':'installed'},
                 'ssh-commands':{'state':'installed'}}), \
             patch.object(decky_installer,'installed_loader',return_value=False), \
             patch.object(remote_streaming,'preflight',return_value=(None,'',[])), \
             patch.object(manager.manager_install,'install_preview',side_effect=lambda components,controller: {
                 'components':components,'controller':controller,'output':'preview'}):
            repair = manager.manager_install.install_all(False)
        self.assertIn('bcm-remote',repair['components'])

    def test_system_reboot_requires_confirmation_and_uses_safe_power_action(self):
        manager = self.manager_module()
        bin_dir = self.home/'bin'
        bin_dir.mkdir()
        power = bin_dir/'power-ssh'
        power.write_text('#!/bin/sh\nexit 0\n')
        power.chmod(0o700)
        with patch.object(manager.core,'HOME',self.home), \
             patch.object(manager.core,'BIN',bin_dir), \
             patch.object(manager.manager_components,'component_enabled',return_value=True), \
             patch.object(manager.core.subprocess,'Popen') as popen, \
             patch.object(manager.core,'script_check') as check:
            with self.assertRaisesRegex(ValueError,'Confirm'):
                manager.manager_install.system_reboot(False)
            popen.assert_not_called()
            check.assert_not_called()
            for confined in (0,1):
                with patch.object(Path,'read_text',return_value=f'NoNewPrivs: {confined}'):
                    check.return_value={'code':0}
                    result=manager.manager_install.system_reboot(True)
                    self.assertEqual(result['message'],'Restart requested.')
                    runner,other=(check,popen) if confined else (popen,check)
                    runner.assert_called_once()
                    other.assert_not_called()
                    self.assertEqual(runner.call_args.args[0],[str(power),'reboot'])
                    check.return_value={'code':1,'output':'failed'}
                    popen.side_effect=OSError()
                    with self.assertRaises(ValueError if confined else OSError):
                        manager.manager_install.system_reboot(True)
                    popen.reset_mock(side_effect=True)
                    check.reset_mock()
