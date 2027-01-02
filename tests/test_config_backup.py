"""Full configuration backup/restore and sanitized support bundle regressions."""
from contextlib import ExitStack
from copy import deepcopy
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from build_release import SRC_DIR, build_pyz, current_version

sys.path.insert(0, str(SRC_DIR))
import release_manager


class ConfigBackupAndDiagnosticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        before = set(sys.modules)
        directory = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        archive = build_pyz(current_version(), directory)
        payload = directory / 'payload'
        release_manager.extract_payload(archive, payload)
        cls.payload = payload
        sys.path.insert(0, str(payload))
        def _cleanup_modules():
            if str(payload) in sys.path:
                sys.path.remove(str(payload))
            for name in set(sys.modules) - before:
                mod = sys.modules.get(name)
                mod_file = getattr(mod, '__file__', None) or ''
                if str(payload) in mod_file:
                    sys.modules.pop(name, None)
        cls.addClassCleanup(_cleanup_modules)
        cls.manager = importlib.import_module('manager')
        cls.backup = importlib.import_module('config_backup')
        cls.component_state = importlib.import_module('component_state')
        cls.access = importlib.import_module('remote_access')

    def test_manager_prunes_only_inactive_private_uploads(self):
        import file_transfer
        manager_files = self.manager.manager_files
        root = manager_files.transfer_upload_storage(file_transfer.Transfers(self.home/"transfer"))
        outside = self.home/'original'
        outside.write_text('keep')
        active, stale, other = 'a'*32, 'b'*32, 'unrelated'
        for key in (active, stale, other):
            folder = root/key
            folder.mkdir(mode=0o700)
            (folder/'drop').symlink_to(outside)
            os.utime(folder,(0,0))
        (root/('c'*32)).symlink_to(self.home)
        manager_files.prune_transfer_uploads(root,{active})
        self.assertEqual({path.name for path in root.iterdir()}, {active,other,'c'*32})
        self.assertEqual(outside.read_text(),'keep')

    def test_reference_selection_preserves_order_and_rejects_stale_sections(self):
        manager_reference = self.manager.manager_reference
        doc = {'sections':[{'id':key} for key in ('steam','generic','keyboard')]}
        selected = manager_reference.select_reference_sections(doc,['keyboard','steam'])
        self.assertEqual([row['id'] for row in selected['sections']],['steam','keyboard'])
        for keys in (['steam','steam'],['keyboard','missing'],[],[{}]):
            with self.assertRaises(ValueError):
                manager_reference.select_reference_sections(doc,keys)
        self.assertEqual(len(doc['sections']),3)

    def test_keyboard_pause_rolls_back_if_terminal_cannot_open(self):
        components = self.manager.manager_components
        feature = 'keyboard-shortcuts'
        with (patch.object(components,'component_health',return_value={feature:{'installed':True}}),
              patch.object(components.manager_jobs,'terminal_action',side_effect=ValueError('No terminal'))):
            for prior in (True,False):
                self.component_state.set_enabled(feature,prior,self.home)
                with self.assertRaisesRegex(ValueError,'No terminal'):
                    components.set_component_activation(feature,False)
                self.assertEqual(self.component_state.enabled(feature,self.home),prior)

    def test_cec_catalog_matches_available_command_paths(self):
        import remote_sync
        displays = self.manager.manager_displays
        actions = self.manager.manager_actions
        self.addCleanup(displays.invalidate_cec_cache)
        with (patch.object(Path,'glob',return_value=[Path('/dev/cec0')]),
              patch.object(displays.core.SCREENS,'read_bazzite_cec_mode',return_value='native'),
              patch('shutil.which',side_effect=lambda name: name if name=='steamosctl' else None) as which,
              patch('subprocess.run') as run,
              patch.object(actions.manager_components,'visible_category',return_value=True)):
            run.return_value.stdout = 'active'
            run.return_value.returncode = 0
            state = displays.cec_state(force=True)
            self.assertEqual(state['supportedOperations'],['active-source'])
            with patch('subprocess.run',side_effect=AssertionError('Status must not launch CEC probes')):
                stamp = remote_sync.catalog_stamp()
                self.assertEqual(remote_sync.catalog_stamp(),stamp)
            self.assertTrue(actions.visible_target('builtin:CecActiveSource','displays',{}))
            self.assertFalse(actions.visible_target('builtin:CecPowerOn','displays',{}))
            self.assertFalse(actions.visible_target('builtin:CecMute','displays',{}))
            which.side_effect = lambda name: name if name=='cec-ctl' else None
            with patch.object(displays.core.SCREENS,'cec_phys_addr',return_value='') as address:
                state = displays.cec_state(force=True)
                self.assertEqual(state['probeStatus'],'empty')
                self.assertNotIn('active-source',state['supportedOperations'])
                self.assertNotEqual(remote_sync.catalog_stamp(),stamp)
                self.assertTrue(actions.visible_target('builtin:CecPowerOn','displays',{}))
                address.return_value = '1.0.0.0'
                with patch.object(displays,'_cec_probe_devices',return_value=None):
                    state = displays.cec_state(force=True)
                    self.assertEqual(state['probeStatus'],'failed')
                    self.assertEqual(len(state['supportedOperations']),6)

    def test_cec_quick_usb_detection_cache_and_removal(self):
        displays = self.manager.manager_displays
        screens = displays.core.SCREENS
        displays.invalidate_cec_cache()
        self.addCleanup(displays.invalidate_cec_cache)
        with (patch.object(Path,'glob',return_value=[]),
              patch.object(Path,'exists',return_value=True) as attached,
              patch.object(screens,'read_bazzite_cec_mode',return_value='dgpu'),
              patch.object(screens,'cec_service_state',return_value=('masked','inactive')),
              patch.object(screens,'cec_usb_adapters',side_effect=[['/dev/ttyACM0'],[]]) as scan,
              patch('shutil.which',side_effect=lambda name:name if name=='cec-client' else None)):
            for _ in range(3):
                state=displays.cec_quick_state()
                self.assertEqual(state['usbAdapters'],['/dev/ttyACM0'])
                self.assertFalse(state['actionsAvailable'])
            scan.assert_called_once()
            attached.return_value=False
            self.assertEqual(displays.cec_quick_state()['status'],'hardware_unavailable')
            self.assertEqual(scan.call_count,2)

    def test_cec_refresh_and_toolkit_follow_service_and_adapter_changes(self):
        from subprocess import CompletedProcess
        displays = self.manager.manager_displays
        screens = displays.core.SCREENS
        self.addCleanup(displays.invalidate_cec_cache)
        devices = [Path('/dev/cec0')]
        service = {'is-active':'inactive', 'is-enabled':'masked'}
        commands = []

        def execute(argv, **kwargs):
            if argv[0] == 'systemctl':
                return CompletedProcess(argv, 0, service[argv[2]], '')
            if argv[0] == 'cec-client':
                return CompletedProcess(argv, 1, '', '')
            if len(argv) > 4:
                commands.append(argv)
            return CompletedProcess(argv, 0, 'Physical Address : 2.0.0.0', '')

        with (patch.object(Path, 'glob', side_effect=lambda pattern: list(devices)),
              patch.object(Path, 'is_file', return_value=True),
              patch.object(Path, 'read_text', return_value='# CEC_MODE=dgpu') as config,
              patch('shutil.which', side_effect=lambda name: name if name.startswith('cec-') else None),
              patch('subprocess.run', side_effect=execute), patch('builtins.print'),
              patch.object(screens, 'load', side_effect=AssertionError('CEC requires no profile'))):
            self.assertEqual(displays.cec_state(force=True)['status'], 'disabled')
            with self.assertRaises(RuntimeError):
                screens.main(['cec','power-on'])
            with self.assertRaises(ValueError):
                displays.cec_command('power-on')
            self.assertFalse(commands)
            config.return_value = 'CEC_MODE="dgpu" # external'
            self.assertEqual(screens.main(['cec','active-source']), 0)
            self.assertEqual(commands[-1][-1], 'phys-addr=2.0.0.0')
            self.assertTrue(displays.cec_command('active-source')['ok'])
            self.assertEqual(commands[0], commands[1])
            devices[:] = [Path('/dev/cec2')]
            service.update({'is-active':'active','is-enabled':'enabled'})
            config.return_value = 'CEC_MODE=native'
            state = self.manager.manager_routes.get_screens_cec(None, 'rescan=1')
            self.assertEqual(state['devices'], ['/dev/cec2'])
            for operation in state['supportedOperations']:
                with self.subTest(operation=operation):
                    self.assertEqual(screens.main(['cec',operation]), 0)
                    self.assertTrue(displays.cec_command(operation)['ok'])
                    self.assertEqual(commands[-1], commands[-2])
                    self.assertEqual(commands[-1][2], '/dev/cec2')
            devices.clear()
            state = displays.cec_state(force=True)
            self.assertEqual((state['status'],state['usbProbeStatus']), ('error','failed'))
            self.assertFalse(displays.cec_quick_state()['actionsAvailable'])
            with self.assertRaises(RuntimeError):
                screens.main(['cec','mute'])
            with patch('shutil.which', return_value=None):
                self.assertEqual(displays.cec_state(force=True)['status'], 'hardware_unavailable')

    def setUp(self):
        stack = self.enterContext(ExitStack())
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(Path, 'home', return_value=self.home))
        stack.enter_context(patch.dict('os.environ', {'PATH': '/usr/bin:/bin'}))
        self.cfg = self.home / '.config/bazzite-companion-manager'
        self.cfg.mkdir(parents=True)
        self.bin_dir = self.home / '.local/share/bazzite-companion-manager/bin'
        self.bin_dir.mkdir(parents=True)
        self.custom_bin = self.home / '.local/share/bazzite-companion-manager/actions'
        self.custom_bin.mkdir(parents=True)
        (self.bin_dir / 'bcm-action').write_text('#!/usr/bin/env python3\n', encoding='utf-8')
        (self.bin_dir / 'bcm-action').chmod(0o755)
        bcm = self.manager
        for obj, values in (
            (bcm.core, {'HOME': self.home, 'CONF': self.cfg, 'UNIVERSAL_CONF': self.cfg / 'controllers',
                   'BIN': self.bin_dir, 'CUSTOM_BIN': self.custom_bin,
                   'PREFERRED_CONTROLLER_FILE': self.cfg / 'preferences.json'}),
            (bcm.core.ALIASES, {'HOME': self.home, 'CONF': self.cfg, 'BIN': self.bin_dir,
                           'CUSTOM_BIN': self.custom_bin,
                           'MANIFEST': self.cfg / 'ssh-aliases.json',
                           'PREFERENCES': self.cfg / 'action-aliases.json',
                           'DISPATCHER': self.bin_dir / 'bcm-action'}),
            (self.access, {'ROOT': self.cfg, 'SETTINGS': self.cfg / 'remote-settings.json',
                           'DEVICES': self.cfg / 'remote-devices.json',
                           'INVITE': self.cfg / 'remote-invite.json'}),
        ):
            for key, value in values.items():
                stack.enter_context(patch.object(obj, key, value))
        stack.enter_context(patch.object(bcm.core.release_manager, 'runtime_dir', return_value=self.home))
        stack.enter_context(patch.object(bcm.core, '_fresh_status', return_value='inactive'))
        stack.enter_context(patch.object(bcm.core, 'status', return_value='inactive'))
        stack.enter_context(patch.object(bcm.manager_displays, 'detect_displays', return_value={'displays': []}))

    def test_export_excludes_credentials_and_roundtrips_full_configuration(self):
        bcm = self.manager
        # Seed sensitive files that must NEVER appear in a configuration backup.
        self.access.save_connections({'https': {'enabled': True, 'endpoint': 'https://pc.example.test:8766',
                                                'app': 'https://pc.example.test:8766/', 'origin': 'https://pc.example.test:8766',
                                                'bind': '192.168.1.50', 'acmeProvider': 'duckdns'}})
        self.access.write(self.access.DEVICES, {'dev1': {'name': 'Phone', 'digest': 'secret-hash', 'scopes': ['control']}})
        self.access.write(self.access.INVITE, {'digest': 'invite-hash', 'expires': 9999999999})
        secret_token = 'super-secret-dns-token-999999'
        (self.cfg / 'dns-token').write_text(secret_token, encoding='utf-8')

        # Seed portable user configuration across every section.
        script = self.custom_bin / 'demo.sh'
        script.write_text('#!/bin/sh\necho ok\n', encoding='utf-8')
        script.chmod(0o755)
        bcm.manager_actions.register_custom_action('demo', 'demo.sh', ['--flag'], 'custom')
        bcm.manager_controllers.set_preferred_controller('dualsense')
        bcm.manager_catalog.save_action_favorites({'audio-0123456789ab': ''})
        self.component_state.set_enabled('remote-input', False, self.home)
        screens = bcm.manager_displays.get_screens()['doc']
        screens['profiles']['Couch'] = {
            'description': 'Living room',
            'outputs': {'DP-1': {'enabled': True, 'mode': '1920x1080@60', 'position': '0,0', 'scale': 1}},
        }
        bcm.manager_displays.save_screens(screens)

        wake = self.backup.wake_on_controller
        key = 'usb-'+'a'*32
        with wake.edit_wake_monitor(self.home) as state:
            state.update(aliases={key:'Living room'},hidden={key:True},classifications={key:dict(
                classification=wake.UNCLASSIFIED,deviceType='Other Device',device=dict(
                name='Receiver',connection='USB',automatic=wake.CONTROLLER))})
        exported = self.backup.export_backup()
        wake.wake_monitor_path(self.home).unlink()
        serialized = json.dumps(exported)
        self.assertEqual(exported['format'], self.backup.FORMAT)
        self.assertEqual(exported['schema'], self.backup.SCHEMA)
        for sensitive in ('secret-hash', 'invite-hash', secret_token, 'remote-settings', 'remote-devices'):
            self.assertNotIn(sensitive, serialized)
        self.assertEqual(exported['sections']['controllers']['preferredController'], 'dualsense')
        self.assertIn('Couch', exported['sections']['displays']['profiles'])
        self.assertIn('user-demo', exported['sections']['customActions']['actions'])
        self.assertEqual(exported['sections']['componentState']['disabled'], ['remote-input'])

        # Mutate local state, then preview and restore the exported backup.
        bcm.manager_controllers.set_preferred_controller('xbox')
        bcm.manager_catalog.save_action_favorites({})
        self.component_state.set_enabled('remote-input', True, self.home)
        screens['profiles'].pop('Couch')
        bcm.manager_displays.save_screens(screens)

        preview = self.backup.preview_backup(exported)
        self.assertTrue(preview['ok'])
        self.assertTrue(any('reference information' in w for w in preview['warnings']))
        self.assertEqual(preview['counts']['customActions'], 1)

        with self.assertRaisesRegex(ValueError, 'Confirm'):
            self.backup.restore_backup(exported, confirmed=False)

        restored = self.backup.restore_backup(exported, confirmed=True)
        prefs = wake.wake_monitor_settings(self.home)
        self.assertEqual(prefs['aliases'][key],'Living room')
        self.assertEqual(prefs['classifications'][key]['deviceType'],'Other Device')
        self.assertTrue(prefs['hidden'][key])
        self.assertFalse(prefs['wakeDesired'][key])
        self.assertIn('displays', restored['sections'])
        self.assertIn('Couch', bcm.manager_displays.get_screens()['doc']['profiles'])
        self.assertEqual(bcm.manager_controllers.preferred_controller(), 'dualsense')
        self.assertEqual(bcm.manager_catalog.action_favorites(), {'audio-0123456789ab': ''})
        self.assertEqual(self.component_state.read(self.home)['disabled'], ['remote-input'])

    def test_preview_warns_on_missing_custom_script_and_rejects_sensitive_sections(self):
        bcm = self.manager
        script = self.custom_bin / 'missing-later.sh'
        script.write_text('#!/bin/sh\necho ok\n', encoding='utf-8')
        script.chmod(0o755)
        bcm.manager_actions.register_custom_action('later', 'missing-later.sh', [], 'custom')
        exported = self.backup.export_backup()
        script.unlink()

        preview = self.backup.preview_backup(exported)
        self.assertEqual(preview['counts']['customActions'], 0)
        self.assertEqual(preview['skippedCustomActions'], {'user-later': 'missing-later.sh'})
        self.assertTrue(any('missing-later.sh' in warning for warning in preview['warnings']))

        bad = deepcopy(exported)
        bad['sections']['devices'] = {}
        with self.assertRaisesRegex(ValueError, 'sensitive'):
            self.backup.preview_backup(bad)

    def test_legacy_game_output_and_automatic_restore(self):
        manager = self.manager
        display = manager.manager_displays
        env = self.home/'.config/environment.d/90-bcm-gamemode-display.conf'
        env.parent.mkdir(exist_ok=True)
        favorites = {'audio-abcdef012345':'Second', 'audio-0123456789ab':'First'}
        manager.manager_catalog.save_action_favorites(favorites)
        automatic = json.loads(json.dumps(self.backup.export_backup()))
        self.assertEqual(automatic['sections']['gameModeDisplay'], '')
        env.write_text('OUTPUT_CONNECTOR=DP-1\n')
        with patch.object(display, 'installed_display_names', return_value=[]):
            self.assertEqual(self.backup.export_backup()['sections']['gameModeDisplay'], 'DP-1')
            live = dict(sessionMode='game', connected=[dict(id='external',output='HDMI-A-1')])
            with patch.object(display,'connected_displays',return_value=live):
                self.assertEqual(display.select_display('external')['gameModeDisplay'],'HDMI-A-1')
            self.assertEqual(display.gamemode_display_state()['selected'],'HDMI-A-1')
            self.assertEqual(env.read_text(), 'OUTPUT_CONNECTOR=HDMI-A-1,*\n')
            env.write_text('OUTPUT_CONNECTOR=DP-1\n')
            manager.manager_catalog.save_action_favorites({})
            self.backup.restore_backup(automatic, confirmed=True)
            self.assertFalse(env.exists())
            self.assertEqual(list(manager.manager_catalog.action_favorites().items()), list(favorites.items()))
            env.write_text('OUTPUT_CONNECTOR=DP-1\nOTHER=1\n')
            with self.assertRaisesRegex(ValueError, 'unmanaged'):
                display.save_gamemode_display('')
            self.assertIn('OTHER=1', env.read_text())

    def test_panel_and_game_output(self):
        bcm=self.manager
        path=self.cfg/'quick-panel.json'
        path.write_text(json.dumps({'quickAccess':['select-display']}))
        path.chmod(0o600)
        env=self.home/'.config/environment.d/90-bcm-gamemode-display.conf'
        env.parent.mkdir(exist_ok=True)
        env.write_text('OUTPUT_CONNECTOR=DP-17,*\n')
        bcm.manager_controllers.save_controller_sync_preference(False)
        shortcuts=bcm.manager_keyboard.get_hotkeys()
        shortcuts['bindings'][0]['hold_ms']=714
        bcm.manager_keyboard.save_hotkeys(shortcuts)
        backup=self.backup.export_backup()
        bcm.manager_controllers.save_controller_sync_preference(True)
        bcm.manager_profiles.restore_default_keyboard(True)
        self.assertEqual(backup['sections']['gameModeDisplay'],'DP-17')
        path.unlink()
        env.unlink()
        with patch.object(bcm.manager_displays,'installed_display_names',return_value=[]):
            preview=self.backup.preview_backup(backup)
            self.assertTrue(any('DP-17' in w for w in preview['warnings']))
            with patch.object(bcm.manager_keyboard,'save_hotkeys',side_effect=OSError):
                with self.assertRaises(OSError):
                    self.backup.restore_backup(backup,confirmed=True)
            self.assertFalse(env.exists())
            self.assertFalse(path.exists())
            self.backup.restore_backup(backup,confirmed=True)
        self.assertFalse(bcm.manager_controllers.controller_sync_preference())
        self.assertEqual(bcm.manager_keyboard.get_hotkeys()['bindings'][0]['hold_ms'],714)
        self.assertEqual(json.loads(path.read_text())['quickAccess'],['select-display'])
        self.assertEqual(env.read_text(),'OUTPUT_CONNECTOR=DP-17,*\n')
        backup['sections']['quickPanel']['hidden']=['invalid']
        with self.assertRaises(ValueError):
            self.backup.preview_backup(backup)

    def test_display_roundtrip_in_both_archives(self):
        manager = self.manager
        screens = manager.manager_displays.get_screens()['doc']
        screens['profiles']['Desk'] = dict(description='Captured layout',outputs={
            'DP-1':dict(enabled=True,mode='1920x1080@60',primary=True),'DP-2':dict(enabled=False)})
        screens['streamingProfiles'] = {'d'*32:dict(name='Tablet',outputs={'DP-1':{'enabled':True}},
            identities={'DP-1':'a'*64},virtualPrimary=True,
            anchor=dict(reference='DP-1',side='right',align='center',offset=7))}
        manager.manager_displays.save_screens(screens)
        expected = manager.manager_displays.get_screens()['doc']
        full = self.backup.export_backup()
        profiles = manager.manager_profiles
        section = profiles.export_portable_profile('displays')
        self.assertEqual(full['sections']['displays'],expected)
        self.assertEqual(section['data'],expected)
        for restore in (lambda:self.backup.restore_backup(full,confirmed=True),
                        lambda:profiles.import_portable_profile('displays',section)):
            manager.manager_displays.save_screens(dict(profiles={},streamingProfiles={}))
            restore()
            self.assertEqual(manager.manager_displays.get_screens()['doc'],expected)

    def test_shared_activation_sequence_restore_and_expiration(self):
        a,item = self.automation_fixture()
        step = dict(id=item['id'])
        pad = 'usb-'+'a'*32
        with a.wake.edit_wake_monitor(self.home) as state:
            state['knownControllers'] = {pad:'Steam Controller'}
        a.manage(dict(op='save',kind='routine',name='Quiet',steps=[step]))
        key, = a.store()
        with patch('automation_config.authority',return_value=['control','custom']):
            self.assertEqual(a.manage({},'phone')['items'][0]['id'],key)
            a.manage(dict(op='save',kind='profile',event='wake',name='Wake',steps=[step,dict(id=key)]),'phone')
            a.manage(dict(op='disable',id=key),'phone')
            self.assertNotIn(key,a.choices(a.store(),None,'profile'))
            self.assertFalse(a.manage({})['items'][0]['enabled'])
            a.manage(dict(op='enable',id=key))
            self.assertIn(key,a.choices(a.store(),'phone','profile'))
        for clock in ('12:30','11:30','11:00','11:22'):
            a.manage(dict(op='save',kind='schedule',name=clock,time=clock,repeat='daily',
                          enabled=clock!='11:22',steps=[dict(id=key),step]))
        backup = self.backup.export_backup()
        entries = backup['sections']['automations']
        entries[-2].update(repeat='once',date='2000-01-01')
        with patch.object(a,'submit') as submit:
            self.backup.restore_backup(backup,confirmed=True)
            submit.assert_not_called()
        records = a.store()
        self.assertEqual([r['enabled'] for r in records.values()],[True,True,True,True,False,False])
        self.assertEqual(list(records.values())[2]['steps'][0]['binding'],a.signature(records[key]))
        self.assertTrue(records[list(records)[1]]['owner'])
        self.assertIn(pad,a.wake.wake_monitor_settings(self.home)['knownControllers'])

    def test_restore_keyboard_against_new_display_catalog(self):
        manager=self.manager
        profile={'description':'Test','outputs':{'DP-1':{'enabled':True,'mode':'1920x1080@60'}}}
        row=dict(manager.core.HOTKEY_DEFAULT['bindings'][0],action='target:profile:Desk',hold_ms=2200)
        candidate=self.backup.export_backup()
        candidate['sections']['displays']={'profiles':{'Desk':profile}}
        candidate['sections']['keyboard']={'version':2,'bindings':[row]}
        self.backup.restore_backup(candidate,confirmed=True)
        self.assertEqual(manager.manager_keyboard.get_hotkeys()['bindings'],[row])
        candidate['sections']['displays']['profiles'].clear()
        with self.assertRaisesRegex(ValueError,'Keyboard shortcut'):
            self.backup.preview_backup(candidate)
        candidate['sections']['keyboard']['bindings']=[]
        self.backup.restore_backup(candidate,confirmed=True)
        self.assertFalse(manager.manager_displays.get_screens()['doc']['profiles'])

    def test_alias_rollback_and_profile_dependencies(self):
        bcm=self.manager
        displays=bcm.manager_displays
        aliases=bcm.core.ALIASES
        doc={'profiles':{'Test':{'outputs':{'DP-1':{'enabled':True,'mode':'1920x1080@60'}}}}}
        displays.save_screens(doc)
        def state():
            return ({p.name:p.read_bytes() for p in self.cfg.glob('*.json')},
                    {p.name:p.readlink() for p in self.bin_dir.iterdir() if p.is_symlink()})
        before=state()
        real=aliases.sync_aliases
        def fail(**kw):
            real(**kw)
            raise OSError('fixture')
        with patch.object(aliases,'sync_aliases',side_effect=fail):
            with self.assertRaises(OSError):
                displays.save_screens({'profiles':{}})
            self.assertEqual(state(),before)
            prefs=aliases.load_preferences()
            prefs['overrides']['profile:Test']='test-alias'
            with self.assertRaises(OSError):
                bcm.manager_catalog.save_alias_settings(prefs)
            self.assertEqual(state(),before)
        for prefix in ('profile','profile-preview','profile-show'):
            row=dict(bcm.core.HOTKEY_DEFAULT['bindings'][0],action='target:'+prefix+':Test',hold_ms=2000)
            (self.cfg/'hotkeys.json').write_text(json.dumps(dict(bindings=[row])))
            with self.assertRaisesRegex(ValueError,'keyboard'):
                displays.save_screens({'profiles':{}})
        (self.cfg/'hotkeys.json').unlink()
        for kind in bcm.core.CONTROLLER_KINDS:
            path=bcm.core.controller_path(kind)[0]
            path.parent.mkdir(parents=True,exist_ok=True)
            rows=[dict(action='target:profile-preview:Test')]
            path.write_text(json.dumps({'bindings':rows} if kind=='steam' else {
                'profiles':{key:rows if key==kind else [] for key in bcm.core.CONTROLLER_KINDS}}))
            with self.assertRaisesRegex(ValueError,kind):
                displays.save_screens({'profiles':{}})
            path.unlink()
        identity=bcm.manager_catalog.catalog_action_id('displays','Apply: Test','~/.local/share/bazzite-companion-manager/bin/display-profiles apply Test')
        (self.cfg/'automations.json').write_text(json.dumps({'routine':{'steps':[{'id':identity}]}}))
        bcm.manager_catalog.save_action_favorites({identity:'Desk'})
        baseline=displays.get_screens()['doc']
        before=state()
        doc['profiles']['Test']['outputs']={'HDMI-A-1':dict(enabled=True,mode='1920x1080@60')}
        displays.save_screens(doc,baseline=baseline)
        self.assertEqual(displays.get_screens()['doc']['profiles']['Test']['outputs'],doc['profiles']['Test']['outputs'])
        self.assertEqual(bcm.manager_catalog.action_favorites(),{identity:'Desk'})
        self.assertEqual((self.cfg/'automations.json').read_bytes(),before[0]['automations.json'])
        self.assertEqual(state()[1],before[1])
        with self.assertRaisesRegex(ValueError,'automation'):
            displays.save_screens({'profiles':{}})

    def test_restore_rolls_back_all_files_on_mid_transaction_error(self):
        bcm = self.manager
        bcm.manager_controllers.set_preferred_controller('steam')
        bcm.manager_catalog.save_action_favorites({'audio-abcdef012345': ''})
        original_screens = bcm.manager_displays.get_screens()['doc']
        original_favorites = bcm.manager_catalog.action_favorites()

        candidate = self.backup.export_backup()
        candidate['sections']['displays']['profiles']['RollbackTest'] = {
            'description': 'Should be rolled back',
            'outputs': {'DP-1': {'enabled': True, 'mode': '1920x1080@60', 'position': '0,0', 'scale': 1}},
        }
        candidate['sections']['controllers']['preferredController'] = 'xbox'
        candidate['sections']['favorites'] = {'audio-0123456789ab': ''}

        with patch.object(bcm.manager_keyboard, 'save_hotkeys', side_effect=OSError('Simulated disk failure')):
            with self.assertRaises(OSError):
                self.backup.restore_backup(candidate, confirmed=True)

        self.assertEqual(bcm.manager_displays.get_screens()['doc'], original_screens)
        self.assertEqual(bcm.manager_controllers.preferred_controller(), 'steam')
        self.assertEqual(bcm.manager_catalog.action_favorites(), original_favorites)

    def test_support_bundle_redacts_secrets_and_private_paths(self):
        bcm = self.manager
        raw = (
            f'User path {self.home}/secret.txt\n'
            'Authorization: Bearer 0123456789abcdef0123456789abcdef.SecretTokenValue123456789\n'
            'Sec-WebSocket-Protocol: bcm-auth.0123456789abcdef0123456789abcdef.SecretWsTokenValue123456\n'
            'Invite https://pc.example.test/#pair=eyJjb2RlIjoic2VjcmV0In0\n'
            'Consent https://login.tailscale.com/a/0123456789abcdef\n'
            'DUCKDNS_TOKEN=abcd1234efgh5678\n'
            '-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSj\n-----END PRIVATE KEY-----\n'
        )
        raw += ('peer 192.0.2.9:456 192.0.2.9 addr:fe80::a bcm_dualsense_bt_aabbccddeeff [2001:db8::ab]:443 fe80::1%wlan0 ::ffff:192.0.2.8 '
                'AA:BB:CC:DD:EE:FF aa-bb-cc-dd-ee-ff 2026-12-30T12:23:34+01:00 version 1.2.3.4 1.6.4-experimental.2\n')
        import remote_acme
        secrets={name:'private-fixture-'+str(i) for i,(_,name,_,_) in enumerate(remote_acme.PROVIDERS.values())}
        raw+='\n'+'\n'.join(f'{name}={value}\n"{name}": "{value}"' for name,value in secrets.items())
        sanitized = bcm.manager_diagnostics.sanitize_diagnostic_text(raw, home=self.home)
        for leak in ('SecretTokenValue', 'SecretWsTokenValue', 'eyJjb2Rl', '0123456789abcdef',
                     'abcd1234efgh5678', 'MIIEvQIBADAN', str(self.home)):
            self.assertNotIn(leak, sanitized)
        self.assertIn('$HOME/secret.txt', sanitized)
        self.assertIn('[REDACTED PRIVATE KEY]', sanitized)

        with patch.object(bcm.manager_diagnostics, 'diagnose', return_value={'output': '=== System ===\n' + raw}), \
             patch.object(bcm.core, 'script_check', return_value={'code': 0, 'output': 'token=my-secret-value-999'}):
            bundle = bcm.manager_diagnostics.support_bundle()
        self.assertTrue(bundle['filename'].startswith('bazzite-companion-diagnostics-'))
        for secret in secrets.values():
            self.assertNotIn(secret,bundle['content'])
        for sensitive in ('192.0.2.', '2001:db8', 'fe80:', '::ffff:', 'AA:BB:', 'aa-bb-', 'aabbccddeeff', 'my-secret-value-999'):
            self.assertNotIn(sensitive,bundle['content'])
        for value in ('2026-12-30T12:23:34+01:00','version 1.2.3.4','1.6.4-experimental.2','[IP-1]:456 [IP-1]'):
            self.assertIn(value,bundle['content'])
        self.assertNotIn('SecretTokenValue', bundle['content'])
        self.assertNotIn(str(self.home), bundle['content'])


    def automation_fixture(self):
        import automation as a
        key = 'audio-0123456789ab'
        entry = dict(id=key,group='Audio',name='Mute',binding='fixed',risk=False,safeAudio=True)
        self.enterContext(patch.object(a.remote_integrations,'registry',side_effect=lambda scopes,**kwargs:{key:entry}))
        self.enterContext(patch.object(a.bcm_paths,'runtime_dir',return_value=self.home))
        return a,entry

    def test_game_session_busy_transition_and_ready(self):
        import automation_execution as exe
        clock = [0.]
        def advance(seconds):
            clock[0] += seconds
        def mode(**kwargs):
            return 'wayland' if clock[0]<4 else 'transition' if clock[0]<14 else 'game'
        row,trace = {},[]
        with (patch.object(exe,'verify'),patch.object(exe,'require_idle'),
              patch.object(exe.time,'monotonic',side_effect=lambda:clock[0]),
              patch.object(exe.time,'sleep',side_effect=advance),
              patch.object(exe.remote_streaming,'session_kind',side_effect=mode),
              patch.object(exe.wake,'steam_game_mode_ready',side_effect=lambda:clock[0]>=16),
              patch.object(exe.core,'script_check',side_effect=[
                  dict(code=1,output='org.freedesktop.systemd1.TransactionIsDestructive'),dict(code=0)]) as send):
            exe.switch_session('game',row,trace)
            self.assertEqual(send.call_count,2)
            self.assertTrue(row['_retried'])
            self.assertTrue(any('interval 3.0s' in line for line in trace))
            self.assertEqual(trace[-1],'ready game')
            exe.switch_session('game',{},[])
            self.assertEqual(send.call_count,2)

    def test_session_permanent_failure_and_timeout(self):
        import automation_execution as exe
        clock = [0.]
        with (patch.object(exe,'verify'),patch.object(exe,'require_idle'),
              patch.object(exe.time,'monotonic',side_effect=lambda:clock[0]),
              patch.object(exe.time,'sleep',side_effect=lambda s:clock.__setitem__(0,clock[0]+s)),
              patch.object(exe.remote_streaming,'session_kind',return_value='wayland'),
              patch.object(exe.core,'script_check',return_value=dict(code=1,output='missing binary')) as send):
            with self.assertRaisesRegex(exe.StepError,'rejected'):
                exe.switch_session('game',{},[])
            self.assertEqual(send.call_count,1)
            send.return_value = dict(code=1,output='timed out')
            with self.assertRaisesRegex(exe.StepError,'unconfirmed'):
                exe.switch_session('game',{},[])
            self.assertEqual(send.call_count,2)
            self.assertEqual(clock[0],60)

    def test_screen_lock_observes_logind_without_repeating(self):
        catalog = self.manager.manager_catalog
        script = self.bin_dir/'steam-ssh'
        script.touch(mode=0o755)
        argv = [str(script),'screen-lock']
        replies = iter(['no','no','yes'])
        def check(args,timeout):
            if args==argv:
                return dict(code=0)
            if args[1]=='show-user':
                return dict(code=0,output='c1')
            return dict(code=0,output='Remote=no\nActive=yes\nLockedHint='+next(replies))
        with (patch.object(catalog,'resolve_test_action',return_value=(dict(name='Screen Lock',component='steam'),argv,False,False)),
              patch.object(catalog.manager_components,'require_component_enabled'),
              patch.object(catalog.core,'script_check',side_effect=check) as issued,
              patch.object(catalog.time,'sleep')):
            self.assertFalse(catalog.run_test_action('lock',None,wait_for_command=True).get('pending'))
            self.assertEqual(sum(call.args[0]==argv for call in issued.call_args_list),1)

    def test_generated_mode_migration_preserves_custom_rules(self):
        import automation_config as config
        key = next(k for k,(_,command) in config.SWITCHES.items() if command.endswith(' game'))
        old = dict(event='wake-selected',cycle='both',targets=['controller'],executionDelay=5,
                   modeFilter='desktop',steps=[dict(id=key,transition='game',delay=3)],deviceType='Controller')
        live = config.normalized(old)
        self.assertEqual(live['conditions']['items'],[{'kind':'desktop'}])
        self.assertEqual(live['modeFilter'],'any')
        self.assertEqual(config.normalized(live),live)
        for field in ('targets','cycle','executionDelay','steps'):
            self.assertEqual(live[field],old[field])
        for extra in [dict(steps=old['steps']*2),dict(conditions=dict(items=[{'kind':'locked'}]))]:
            self.assertEqual(config.normalized(old|extra)['modeFilter'],'desktop')

    def test_audio_default_availability_and_unknown(self):
        import automation_state as state
        snap = state.Snapshot()
        target = dict(id='tv',available=True,current=False)
        snap.cache['audio'] = dict(output=[dict(id='speakers',available=True,current=True),target])
        def check(kind):
            return snap.predicate(dict(kind=kind,ids=['tv']))
        self.assertTrue(check('outputAvailable'))
        self.assertTrue(check('notOutput'))
        target.update(available=False)
        self.assertTrue(check('outputUnavailable'))
        snap.cache['audio']['outputServiceUnavailable'] = True
        for kind in ['output','notOutput','outputAvailable','outputUnavailable']:
            self.assertIsNone(check(kind))

    def test_sequence_parameters_and_timer_backup(self):
        a,item = self.automation_fixture()
        import automation_config as config
        key = next(k for k,v in config.PARAMETERS.items() if v[0]=='timer')
        valid = dict(minutes=1440,action='shutdown')
        with patch.object(a.manager_components,'component_enabled',return_value=True):
            a.manage(dict(op='save',kind='profile',event='desktop',name='Timer',confirm=True,
                          conditions=dict(match='all',items=[dict(kind='noTimer')]),
                          steps=[dict(id=item['id'])],elseSteps=[dict(id=key,params=valid)]))
            restored = next(iter(a.imported(a.portable()).values()))
            self.assertEqual(restored['elseSteps'][0]['params'],valid)
        for minutes in (-1,0,1441,True,1.5,'1'):
            with self.assertRaises(ValueError):
                config.parameters('timer',dict(valid,minutes=minutes))
        for url in ('file:///etc/hosts','javascript:alert(1)','https://user:pass@example.com','http://[','http://'):
            with self.assertRaises(ValueError):
                config.parameters('url',dict(url=url))
        for value in (0,100):
            self.assertEqual(config.parameters('volume',dict(percent=value))['percent'],value)

    def test_nested_timer_uses_calling_rule_and_protects_manual_timer(self):
        import automation_execution as exe
        root = dict(id='rule-a',name='Rule A')
        step = dict(id='aliases-cancel',binding='reviewed',delay=0,name='Cancel Power Timer')
        child = dict(id='routine',name='Shared',owner=None,kind='routine',steps=[step])
        cancel = dict(step,alias=True,cancelTimer=True,risk=False)
        with (patch.object(exe,'verify'),patch.object(exe,'check_stop'),patch.object(exe,'require_idle'),
              patch.object(exe,'store',return_value={}),patch.object(exe,'check_state',return_value='steps'),
              patch.object(exe,'reviewed_actions',return_value={step['id']:cancel}),
              patch.object(exe.manager_catalog,'run_test_action') as manual,
              patch.object(exe.manager_wake,'cancel_sleep_timer',return_value={'protected':True}) as stop,
              patch.object(exe.manager_wake,'start_sleep_timer') as start):
            with self.assertRaisesRegex(exe.StepError,'protected'):
                exe.perform(child,0,None,root)
            stop.assert_called_once_with(automatic=True,owner_id='rule-a')
            manual.assert_not_called()
            stop.return_value = {'cancelled':True}
            exe.perform(child,0,None,root)
            stop.assert_called_with(automatic=True,owner_id='rule-a')
            step.update(id='timer',params=dict(minutes=5,action='suspend'))
            with patch.object(exe.config,'choices',return_value={'timer':dict(step,parameter='timer',risk=False)}):
                exe.perform(child,0,None,root)
            start.assert_called_once_with(5,'suspend',automatic=True,origin='automation',
                                          owner_id='rule-a',owner_label='Rule A')

    def test_steam_manifest_is_not_completion_evidence(self):
        import pc_status as pc
        import manager_components
        with patch.object(manager_components,'decky_plugin_installed',return_value=False):
            self.assertNotIn('downloads',pc.steam_view(dict(op='downloads')))

    def test_steam_steps_restore_and_energy_guard(self):
        a,item = self.automation_fixture()
        cfg = a.config
        ids = {v[0]:k for k,v in cfg.PARAMETERS.items()}
        with (patch.object(a.manager_components,'installed_components',return_value={'steam':True,'decky':True}),
              patch.object(a.manager_components,'component_enabled',return_value=True)):
            data = dict(op='save',kind='profile',event='download+',name='Manage downloads',
                        conditions=dict(match='all',items=[dict(kind='downloadsActive')]),
                        steps=[dict(id=ids['steamPause'],params=dict(id=42))],
                        elseSteps=[dict(id=ids['steamInstall'],params=dict(id=51,folder=0))])
            a.manage(data)
            row = next(iter(a.imported(a.portable()).values()))
            self.assertEqual(row['steps'][0]['params'],{'id':42})
            self.assertEqual(row['elseSteps'][0]['params'],{'id':51,'folder':0})
            with self.assertRaises(PermissionError):
                cfg.steam_permissions(row,{},['steam-view','steam-downloads'])
            for event in cfg.steam_bridge.EVENTS:
                with self.assertRaisesRegex(ValueError,'Power and disruptive'):
                    a.manage(dict(data,event=event,confirm=True,elseSteps=[
                        dict(id=ids['timer'],params=dict(minutes=2,action='suspend'))]))
            for value,expected in [(None,None),('pending',None),('inactive',True),('active',False)]:
                snap=a.state.Snapshot()
                snap.cache['steamDownloads']=value
                self.assertIs(snap.predicate(dict(kind='downloadsInactive')),expected)
            with patch.object(cfg.steam_bridge,'request') as send:
                import automation_execution as execute
                execute.parameter_action('steamPrioritize',{'id':42})
                send.assert_called_once_with(dict(action='move',id=42,index=0))

    def test_download_power_timer_end_to_end(self):
        import automation_execution as exe
        a,_ = self.automation_fixture()
        bridge = a.config.steam_bridge
        timer = next(k for k,v in a.config.PARAMETERS.items() if v[0]=='timer')
        data = dict(op='save',kind='profile',event='allFinished+',name='After downloads',confirm=True,
                    steps=[dict(id=timer,params=dict(minutes=7,action='shutdown'))])
        monitor,worker = a.Triggers(),bridge.Worker()
        now = 100
        def step(*phases,context='same',paused=False,license=False):
            nonlocal now
            now += 3
            rows = [dict(id=i,working=p=='work',error=p=='error',complete=p=='done')
                    for i,p in enumerate(phases,1)]
            state = dict(downloads=rows,paused=paused,idle='work' not in phases,
                         awaiting={'id':1} if license else None)
            games = [dict(id=r['id'],installed=True,ready=r['complete']) for r in rows]
            worker.update(dict(context=context,state=state,items=games))
            monitor.check(None,list(a.store().values()),now)
        with (patch.object(a.manager_components,'component_enabled',return_value=True),
              patch.object(a.manager_components,'installed_components',return_value={'steam':True,'decky':True,'power':True}),
              patch.object(bridge,'request',side_effect=lambda:worker.handle({})) as request,
              patch.object(exe,"require_idle"),
              patch.object(a.manager_wake,'start_sleep_timer') as start,
              patch.object(a.manager_wake,'download_timer_owner',return_value=None) as owner,
              patch.object(a.manager_wake,'cancel_sleep_timer',return_value={'cancelled':True}) as cancel,
              patch.object(a,'submit',side_effect=lambda row:exe.submit(row,wait=True)) as submit):
            a.manage(data)
            key = next(iter(a.store()))
            identity = 'steam-downloads:'+key
            step()
            step('work','queued')
            step('done','queued')
            step('done','queued',paused=True)
            step('done','work')
            start.assert_not_called()
            step('done','done')
            step('done','done')
            start.assert_called_once_with(7,'shutdown',automatic=True,origin='automation',
                                          owner_id=identity,owner_label='After downloads')
            claimed = submit.call_args.args[0]
            owner.return_value = (identity,worker.queue.last_download+0.000001)
            request.side_effect = ValueError('Disconnected')
            monitor.check(None,list(a.store().values()),now+1)
            request.side_effect = lambda:worker.handle({})
            step(context='restart')
            cancel.assert_not_called()
            # A brief addition can come and go between monitor samples.
            worker.update(dict(context='restart',state=dict(downloads=[dict(id=3,working=False,error=False,
                               complete=False)],idle=True,paused=False)))
            step(context='restart')
            cancel.assert_called_once_with(automatic=True,owner_id=identity)
            with self.assertRaises((ValueError,exe.StepError)):
                exe.start_download_timer(claimed,data['steps'][0]['params'])
            owner.return_value = None
            step()
            for phase in ('error','cancel','restart','license'):
                step('work')
                if phase=='error':
                    step('error')
                elif phase=='cancel':
                    step()
                elif phase=='restart':
                    step('done',context='new')
                else:
                    step('done',license=True)
                step('done')
                step()
            start.assert_called_once()
            a.manage(dict(op='disable',id=key))
            self.assertEqual(cancel.call_count,2)
            a.manage(dict(op='remove',id=key))
            self.assertEqual(cancel.call_count,3)
            cancel.assert_called_with(automatic=True,owner_id=identity)

    def test_steam_queue_to_automation_monitor(self):
        a,item = self.automation_fixture()
        for event in ('download+','allFinished+'):
            a.manage(dict(op='save',kind='profile',event=event,name=event,steps=[dict(id=item['id'])]))
        bridge = a.config.steam_bridge
        monitor,worker = a.Triggers(),bridge.Worker()
        def step(now,*phases,context='same',paused=False,license=False):
            rows = [dict(id=i,working=p=='work',error=p=='error',complete=p=='done')
                    for i,p in enumerate(phases,1)]
            state = dict(downloads=rows,paused=paused,idle=not any(r['working'] for r in rows),
                         awaiting={'id':1} if license else None)
            games = [dict(id=r['id'],installed=True,ready=r['complete']) for r in rows]
            worker.update(dict(context=context,state=state,items=games))
            monitor.check(None,list(a.store().values()),100+now)
        with patch.object(bridge,'request',side_effect=lambda:worker.handle({})),patch.object(a,'submit') as submit:
            step(0)
            step(1,license=True)
            step(2,'work','waiting')
            step(3,'waiting','waiting',paused=True)
            step(4,'work','waiting')
            step(5,'done','work')
            step(6,'done','done')
            step(7,'done','done')
            self.assertEqual([c.args[0]['event'] for c in submit.call_args_list],
                             ['download+','download+','allFinished+'])
            step(8,'work')
            step(9,'error')
            step(10)
            step(11,'work')
            step(12)
            step(13,'work')
            step(14,'done',context='restarted')
            self.assertEqual([c.args[0]['event'] for c in submit.call_args_list].count('allFinished+'),1)

    def test_steam_event_epoch_and_duplicate_delivery(self):
        a,item = self.automation_fixture()
        a.manage(dict(op='save',kind='profile',event='allFinished+',name='Done',steps=[dict(id=item['id'])]))
        trigger = a.Triggers()
        samples = [('a',[]),('a',['one']),('a',['one']),('b',['two']),('b',['two','three'])]
        with patch.object(a.config.steam_bridge,'request') as read,patch.object(a,'submit') as submit:
            for index,(epoch,events) in enumerate(samples):
                read.return_value = dict(epoch=epoch,events={'allFinished+':events})
                trigger.check(None,list(a.store().values()),100+index)
            self.assertEqual(submit.call_count,2)

    def test_static_execution_matches_reviewed_catalog(self):
        import automation as a
        from components import SCRIPTS
        for component in ('audio','session','displays'):
            for name in SCRIPTS[component]:
                (self.bin_dir/name).touch(mode=0o755)
        full = a.choices({},None,'profile')
        keys = set(a.SELECTORS)|set(a.SWITCHES)
        fast = a.execution_choices(dict(owner=None,kind='profile'),{},[dict(id=k) for k in keys])
        for key in keys:
            for field in ('binding','risk','transition','selector'):
                self.assertEqual(full[key].get(field),fast[key].get(field),(key,field))

    def test_else_requires_known_false_and_roundtrips(self):
        a,item = self.automation_fixture()
        other = dict(item,id='audio-111111111111',name='Other')
        condition = dict(match='all',items=[dict(kind='desktop')])
        data = dict(op='save',kind='profile',name='Branch',event='desktop',conditions=condition,
                    steps=[dict(id=item['id'])],elseSteps=[dict(id=other['id'],onFailure='continue')])
        with patch.object(a.remote_integrations,'registry',return_value={i['id']:i for i in [item,other]}):
            for bad in [dict(data,conditions={}),dict(data,elseSteps=[dict(id=other['id'],retry=dict(mode='automatic'))])]:
                with self.assertRaises(ValueError):
                    a.manage(bad)
            a.manage(data)
            key, = a.store()
            self.backup.restore_backup(self.backup.export_backup(),confirmed=True)
            self.assertEqual(a.public(a.store()[key])['elseSteps'][0]['onFailure'],'continue')
            for mode,expected in [('game',other),('desktop',item),(None,None)]:
                with (patch.object(a.state.Snapshot,'read',return_value=mode),
                      patch.object(a.manager_catalog,'run_test_action',side_effect=ValueError()) as run):
                    a.submit(a.store()[key],True)
                    saved = a.store()[key]
                    if not expected:
                        run.assert_not_called()
                        self.assertIn('unavailable',saved['result'])
                    else:
                        run.assert_called_once()
                        self.assertIn(expected['id'],str(run.call_args))
                        self.assertEqual(saved['result'].split(' · ')[0],'Action failed' if mode=='desktop' else 'Completed with errors')
                        self.assertIn('THEN' if mode=='desktop' else 'ELSE',' '.join(saved['trace']))

    def test_history_migrates_once_and_keeps_five_complete_runs_per_entry(self):
        a,_ = self.automation_fixture()
        path = a.access.ROOT/a.FILE
        results = ['Completed','Skipped','Failed','Completed after retry','Completed with errors']
        rows = {key:dict(id=key,history=[dict(at=str(i),result=results[i%5],trace=[key],
                                             timings=['step'],durationMs=i) for i in range(count)])
                for key,count in [('first',20),('second',7),('third',2)]}
        a.access.write(path,rows)
        with patch.object(a.access,'write',wraps=a.access.write) as write:
            saved = a.store()
            self.assertEqual(a.store(),saved)
            write.assert_called_once()
        self.assertEqual(a.access.read(path,{}),saved)
        for key,row in saved.items():
            self.assertEqual(a.public(row)['history'],rows[key]['history'][:5])
        entry = dict(at='now',result='Skipped · busy or unavailable')
        a.record_run(saved['first'],entry)
        self.assertEqual(saved['first']['history'],[entry,*rows['first']['history'][:4]])

    def test_bluez_port_recovers_after_profile_and_sink_reappear(self):
        a,_ = self.automation_fixture()
        audio = a.core.DISPLAY_AUDIO
        name = 'bluez_card.00_11_22_33_44_55'
        port = 'headphone-output'
        route = dict(availability='available',profiles=['a2dp-sink-sbc','a2dp-sink'])
        card = dict(name=name,ports={port:route},profiles={},active_profile='headset-head-unit')
        sinks = [dict(name='handsfree',properties={'device.name':name},
                      ports=[dict(name='headphone-hf-output')],active_port='headphone-hf-output')]
        key = a.manager_displays._selection_key('port',name,port)
        def command(args,**kwargs):
            if args[0]=='set-card-profile':
                card['active_profile'] = args[-1]
            return 0,sinks[-1]['name'],''
        with (patch.object(audio,'_pactl_available',return_value=True),
              patch.object(audio,'_pactl_json',side_effect=lambda args:[card] if args[-1]=='cards' else sinks),
              patch.object(audio,'_run_pactl',side_effect=command) as pactl,
              patch.object(audio.time,'sleep'),
              patch.object(audio,'drm_display_edids',return_value={}),
              patch.object(audio,'alsa_eld_entries',return_value=[]),
              patch.object(audio,'_move_playback_streams',return_value=(0,0)) as move):
            target = next(r for r in audio.inventory()['outputs'] if audio.output_key(r)==key)
            self.assertFalse(target['available'])
            for priority,profile in enumerate(route['profiles']):
                card['profiles'][profile] = dict(sinks=1,available=True,priority=priority)
            with self.assertRaisesRegex(audio.RouteUnavailable,'sink'):
                audio.select_output(target['id'],expected_key=key)
            self.assertEqual(card['active_profile'],'a2dp-sink')
            card['active_profile'] = 'a2dp-sink-sbc'
            with self.assertRaisesRegex(audio.RouteUnavailable,'sink'):
                audio.select_output(target['id'],expected_key=key)
            move.assert_not_called()
            node = 'bluez_output.00_11_22_33_44_55.9'
            sinks.append(dict(name=node,ports=[dict(name=port)],active_port=port))
            with patch.object(audio,'_hidden_audio',return_value={a.access.digest(name)}):
                self.assertEqual(audio.inventory()['outputs'],[])
            with patch.object(audio,'_set_default_sink',return_value='handsfree'):
                with self.assertRaisesRegex(audio.RouteUnavailable,'default'):
                    audio.select_output(target['id'],expected_key=key)
            move.assert_not_called()
            self.assertEqual(audio.select_output(target['id'],expected_key=key)['sink'],node)
            move.assert_called_once_with(node,'')
            self.assertEqual([c.args[0] for c in pactl.call_args_list if c.args[0][0].startswith('set-')],
                             [['set-card-profile',name,'a2dp-sink'],['set-default-sink',node]])

    def test_desktop_output_appears_after_three_seconds(self):
        a,_ = self.automation_fixture()
        selector = next(k for k,v in a.SELECTORS.items() if v[0]=='audio')
        target = 'f'*64
        live = [dict(id=target,live='sink',label='Test',available=True)]
        step = dict(id=selector,params=dict(output=target))
        clock = [0]
        def wait(kind,seconds):
            clock[0] += seconds
            if clock[0]>4:
                live.append(dict(id=target,live='replacement',label='Test',available=True))
            return True
        with (patch.object(a.manager_components,'component_enabled',return_value=True),
              patch.object(a.manager_displays,'selection_inventory',side_effect=lambda kind:dict(output=live)),
              patch.object(a.remote_streaming,'require_capture_idle'),
              patch.object(a.manager_displays,'wait_for_change',side_effect=wait),
              patch.object(a.time,'monotonic',side_effect=lambda:clock[0]),
              patch.object(a.core.DISPLAY_AUDIO,'select_output') as select):
            a.manage(dict(op='save',kind='profile',event='desktop',name='Test',steps=[step],confirm=True))
            row, = a.store().values()
            live.clear()
            self.assertTrue(a.submit(row,True))
            select.assert_called_once_with('replacement',expected_key=target)
            self.assertEqual(a.store()[row['id']]['result'],'Completed after retry')

    def test_retry_custom_off_supersession_and_backup(self):
        a,_ = self.automation_fixture()
        selector = next(k for k,v in a.SELECTORS.items() if v[0]=='audio')
        target = 'f'*64
        settings = dict(mode='custom',count=2,interval=.1)
        step = dict(id=selector,params=dict(output=target),retry=settings)
        data = dict(op='save',kind='routine',name='Test',steps=[step])
        live = dict(id=target,live='sink',label='Test',available=True)
        with (patch.object(a.manager_components,'component_enabled',return_value=True),
              patch.object(a.manager_displays,'selection_inventory',side_effect=lambda kind:dict(output=[live])),
              patch.object(a.remote_streaming,'require_capture_idle'),
              patch.object(a.core.DISPLAY_AUDIO,'select_output') as select):
            a.manage(data)
            key, = a.store()
            self.backup.restore_backup(self.backup.export_backup(),confirmed=True)
            self.assertEqual(a.public(a.store()[key])['steps'][0]['retry'],settings)
            for bad in [dict(settings,count=True),dict(settings,interval=0),dict(settings,interval=9,count=10)]:
                with self.assertRaises(ValueError):
                    a.retry.policy(bad)
            for mode,count in [('off',1),('custom',3),('superseded',2)]:
                row = a.store()[key]
                if mode=='off':
                    row['steps'][0]['retry'] = dict(mode='off')
                live['available'] = False
                def newer(seconds):
                    if mode=='superseded':
                        a.manager_displays.claim_selection('output')
                        live['available'] = True
                with patch.object(a.time,'sleep',side_effect=newer):
                    a.submit(row,True)
                saved = a.store()[key]
                self.assertEqual(' '.join(saved['trace']).count('attempt '),count,saved)
                self.assertIn('Action failed',saved['result'])
                select.assert_not_called()

    def test_retry_barriers_and_failed_device_probe(self):
        a,_ = self.automation_fixture()
        capability = a.CAPABILITIES['audio']
        provider = ({'session'},{'playback'})
        for barrier in [({'output'},set()),(set(),set())]:
            self.assertIsNone(a.retry.dependency(capability,[(1,barrier),(2,provider)]))
        tree = dict(match='all',items=[dict(kind='desktop'),dict(kind='absent',deviceType='any')])
        snap = a.state.Snapshot()
        snap.cache.update(mode='game',devices=({},True))
        with self.assertRaises(a.Skipped):
            a.check_state(dict(conditions=tree,elseSteps=[{}],_snapshot=snap))

    def test_session_reconnect_before_else_and_early_wake_conditions(self):
        a,item = self.automation_fixture()
        tree = dict(match='all',items=[dict(kind='absent',deviceType='Controller')])
        step = dict(id=item['id'])
        rule = dict(op='save',kind='profile',name='Reconnect',event='desktop',
                    conditions=tree,steps=[dict(step,delay=5)],elseSteps=[step])
        a.manage(rule)
        saved, = a.store().values()
        def devices(connected):
            return {'id':dict(deviceType='Controller',connected=connected)},set()
        with (patch.object(a.state.Snapshot,'read',side_effect=[devices(False),devices(False),devices(True)]),
              patch.object(a.manager_catalog,'run_test_action',return_value={}) as run,
              patch.object(a.time,'sleep') as sleep):
            a.submit(saved,True)
            run.assert_called_once()
            self.assertEqual([x.args[0] for x in sleep.call_args_list],[.2,.4])
            self.assertIn('ELSE',' '.join(a.store()[saved['id']]['trace']))
        a.manage(dict(rule,name='Early',event='wake-any'))
        with (patch.object(a.state.Snapshot,'read',return_value=devices(True)),
              patch('automation_wake.submit') as submit):
            window = a.WakeWindow()
            window.observe(set())
            submit.assert_not_called()
            window.observe({'pad'})
            submit.assert_called_once()
            window.observe({'pad','receiver'})
            window.observe({'pad','receiver'},final=True)
            submit.assert_called_once()

    def test_retry_budget_and_decisive_condition(self):
        a,_ = self.automation_fixture()
        snap = a.state.Snapshot()
        snap.cache.update(mode='desktop',devices=({},set()))
        tree = dict(match='any',items=[dict(kind='desktop'),dict(kind='connected',deviceType='any')])
        self.assertFalse(a.needs_reconnect(dict(conditions=tree),snap))
        tree['match'] = 'all'
        self.assertTrue(a.needs_reconnect(dict(conditions=tree),snap))
        clock = [0.]
        events = []
        def wait(seconds,automatic):
            self.assertTrue(automatic)
            clock[0] += seconds
        retry = a.retry
        with patch.object(a.time,'monotonic',side_effect=lambda:clock[0]):
            for status,expected in [(retry.Status.NOT_READY,3),(retry.Status.INVALID,1),
                                    (retry.Status.PERMANENT,1),(retry.Status.APPLIED,1)]:
                plan = retry.Attempts(dict(mode='automatic'),timeout=.5)
                plan.run(lambda:retry.Result(status),guard=lambda:None,wait=wait,
                         report=lambda *args:events.append(args))
                self.assertEqual(plan.count,expected)
        self.assertEqual(clock[0],.5)

    def test_action_policy_order_backup_and_authorization(self):
        a,item = self.automation_fixture()
        step = dict(id=item['id'])
        optional = dict(step,onFailure='continue')
        data = dict(op='save',kind='routine',name='Ordered',steps=[step,optional,step])
        a.manage(data)
        key, = a.store()
        backup = self.backup.export_backup()
        self.backup.restore_backup(backup,confirmed=True)
        self.assertEqual(a.public(a.store()[key])['steps'][1]['onFailure'],'continue')
        with self.assertRaises(ValueError):
            a.manage(dict(data,steps=[dict(step,onFailure=True)]))
        broken = a.portable()
        broken[0]['steps'][0]['onFailure'] = 'ignore'
        with self.assertRaises(ValueError):
            a.imported(broken)
        for outcomes,count,status in [
                ([{},ValueError('private output'),{}],3,'Completed with errors'),
                ([ValueError()],1,'Action failed'),
                ([{},PermissionError()],2,'Action failed · Permission revoked'),
                ([{},{},{}],3,'Completed')]:
            with patch.object(a.manager_catalog,'run_test_action',side_effect=outcomes) as run:
                if status=='Completed with errors':
                    a.execute_registered([key,a.signature(a.store()[key])])
                else:
                    a.submit(a.store()[key],True)
                self.assertEqual(run.call_count,count)
                saved = a.store()[key]
                self.assertTrue(saved['result'].startswith(status),saved['result'])
                self.assertNotIn('private output',str(saved['history']))
                if status=='Completed with errors':
                    self.assertIn('continued',saved['trace'][4])
                    self.assertEqual(saved['trace'][-1],'ok')

    def test_optional_wake_audio_rechecks_exact_target_after_switch(self):
        a,_ = self.automation_fixture()
        game = 'sessions-'+'1'*12
        selector = next(k for k,v in a.SELECTORS.items() if v[0]=='audio')
        target = 'f'*64
        audio = dict(id=selector,params=dict(output=target),onFailure='continue')
        switch = dict(id=game,transition='game',name='Game',binding='fixed',risk=True)
        live = [dict(id=target,live='sink',label='TV',available=True)]
        order = []
        def change(*args):
            order.append('switch')
            live[0]['available'] = True
        with (patch.object(a.remote_integrations,'registry',return_value={game:switch}),
              patch.object(a.manager_components,'component_enabled',return_value=True),
              patch.object(a.manager_displays,'selection_inventory',side_effect=lambda kind:dict(output=live)),
              patch.object(a.remote_streaming,'require_capture_idle'),
              patch.object(a.time,'sleep') as sleep,
              patch('automation_execution.switch_session',side_effect=change),
              patch.object(a.core.DISPLAY_AUDIO,'select_output',side_effect=lambda *args,**kw:order.append(kw['expected_key']))):
            a.manage(dict(op='save',kind='profile',event='wake',name='TV',confirm=True,steps=[audio,dict(id=game)]))
            live[0]['available'] = False
            a.dispatch_wake_cycle(set())
            saved, = a.store().values()
            self.assertEqual(order,['switch',target])
            sleep.assert_not_called()
            self.assertEqual(saved['result'],'Completed after retry')
            self.assertEqual(saved['trace'][-1],'ok')
            self.assertIn('Currently unavailable',' '.join(saved['trace']))

    def test_system_sink_and_physical_port_have_separate_verified_identities(self):
        a,_ = self.automation_fixture()
        audio = a.core.DISPLAY_AUDIO
        displays = a.manager_displays
        port = dict(name='hdmi-output-0',description='HDMI',availability='not available')
        sink = dict(name='gpu.hdmi',description='GPU Digital Stereo',active_port=port['name'],
                    properties={'device.name':'card'},ports=[port])
        card = dict(name='card',ports={port['name']:dict(properties={'device.product.name':'Monitor'})})
        def query(args):
            return {'sinks':[sink],'cards':[card],'sources':[]}[args[-1]]
        with (patch.object(audio,'_pactl_available',return_value=True),
              patch.object(audio,'_pactl_json',side_effect=query),
              patch.object(audio,'_run_pactl',return_value=(0,sink['name'],'')) as command,
              patch.object(audio,'drm_display_edids',return_value={}),
              patch.object(audio,'alsa_eld_entries',return_value=[]),
              patch.object(audio,'_move_playback_streams',return_value=(0,0))):
            route,system = displays.selection_inventory('audio')['output']
            self.assertFalse(route['available'])
            self.assertTrue(system['available'] and system['current'])
            self.assertNotEqual(route['id'],system['id'])
            with self.assertRaises(displays.SelectionUnavailable):
                displays.apply_selection('audio',dict(output=route['id']))
            displays.apply_selection('audio',dict(output=system['id']))
            changes = [c.args[0] for c in command.call_args_list if c.args[0][0].startswith('set-')]
            self.assertEqual(changes,[['set-default-sink',sink['name']]])
            port['availability'] = 'available'
            snap = a.state.Snapshot()
            snap.cache['audio'] = displays.selection_inventory('audio')
            live,alias = snap.cache['audio']['output']
            self.assertTrue(alias['systemAlias'])
            self.assertIn('Monitor',live['label'])
            self.assertIn('GPU Digital Stereo',live['label'])
            for row in (route,system):
                self.assertTrue(snap.predicate(dict(kind='output',ids=[row['id']])))
            self.assertEqual(len(displays.configuration_inventory('audio')['output']),1)
            sink['properties']['node.hidden'] = True
            self.assertEqual(displays.selection_inventory('audio')['output'],[])

    def test_unused_port_from_previous_release_is_not_a_remembered_tv(self):
        a,_ = self.automation_fixture()
        tv,empty = 'a'*64,'b'*64
        rows = [dict(id=key,label='GPU HDMI '+str(i),available=False,emptyPort=True)
                for i,key in enumerate((tv,empty),3)]
        with a.wake.edit_wake_monitor(self.home) as state:
            state['knownSelections'] = dict(output={tv:'TV HDMI 3',empty:'GPU HDMI 4'})
        with patch.object(a.manager_displays,'selection_inventory',side_effect=lambda kind:dict(output=[dict(r) for r in rows])):
            visible, = a.manager_displays.configuration_inventory('audio')['output']
            self.assertEqual((visible['id'],visible['label']),(tv,'TV HDMI 3'))
            rows[1].update(available=True,emptyPort=False,label='Projector HDMI 4')
            self.assertEqual(len(a.manager_displays.configuration_inventory('audio')['output']),2)
            rows[1].update(available=False,emptyPort=True,label='GPU HDMI 4')
            self.assertEqual(a.manager_displays.configuration_inventory('audio')['output'][1]['label'],'Projector HDMI 4')

    def test_dormant_port_identity_and_verified_selection(self):
        a,_ = self.automation_fixture()
        audio = a.core.DISPLAY_AUDIO
        port = dict(description='HDMI 3',availability='not available',profiles=['output:hdmi-stereo'])
        profile = dict(sinks=1,available=False)
        card = dict(name='gpu',active_profile='off',ports={'hdmi-output-2':port},
                    profiles={'output:hdmi-stereo':profile})
        sinks = []
        sink = dict(name='live',properties={'device.name':'gpu'},active_port='hdmi-output-2',
                    ports=[dict(name='hdmi-output-2',availability='available')])
        def query(args):
            return [card] if args[-1]=='cards' else sinks
        def command(args,**kwargs):
            if args[0]=='set-card-profile':
                sinks.append(sink)
                card['active_profile'] = args[-1]
            return 0,'live',''
        with (patch.object(audio,'_pactl_available',return_value=True),
              patch.object(audio,'_pactl_json',side_effect=query),
              patch.object(audio,'_run_pactl',side_effect=command),
              patch.object(audio,'drm_display_edids',return_value={}),
              patch.object(audio,'alsa_eld_entries',return_value=[]),
              patch.object(audio.time,'sleep'),
              patch.object(audio,'_move_playback_streams',return_value=(0,0)) as move):
            route, = audio.inventory()['outputs']
            key = audio.output_key(route)
            self.assertFalse(route['available'])
            port['availability'] = 'available'
            self.assertFalse(audio.inventory()['outputs'][0]['available'])
            profile['available'] = True
            self.assertTrue(audio.inventory()['outputs'][0]['available'])
            result = audio.select_output(route['id'],expected_key=key)
            self.assertEqual(result['sink'],'live')
            self.assertEqual(audio.output_key(audio.inventory()['outputs'][0]),key)
            sink['active_port'] = 'another'
            with self.assertRaisesRegex(ValueError,'verify'):
                audio.select_output(route['id'],expected_key=key)
            move.assert_called_once()

    def test_device_steps_wait_only_for_the_reviewed_target(self):
        a,action = self.automation_fixture()
        action.update(name='Bluetooth On',safeAudio=False)
        displays = a.manager_displays
        key = 'f'*64
        live = []
        with (patch.object(a.manager_components,'component_enabled',return_value=True),
              patch.object(a.remote_streaming,'require_capture_idle'),
              patch.object(displays,'selection_inventory',side_effect=lambda kind:{'output':live,'display':live}),
              patch.object(a.core.DISPLAY_AUDIO,'select_output') as sink,
              patch.object(displays,'save_gamemode_display',return_value={'selected':'HDMI-A-1'}) as tv,
              patch.object(a.manager_catalog,'run_test_action') as run,
              patch.object(a.time,'sleep') as sleep):
            ids = {v[0]:k for k,v in a.SELECTORS.items()}
            for selector,field,label in [('audio','output','Headphones'),('gameDisplay','display','Living room TV')]:
                device = dict(id=key,label=label,live='sink',connector='HDMI-A-1',available=True)
                live[:] = [device]
                steps = [dict(id=action['id']),dict(id=ids[selector],params={field:key})]
                data = dict(kind='routine',name=label,steps=steps,confirm=True)
                a.manage(dict(data,op='save'))
                record = next(r for r in a.store().values() if r['name']==label)
                data['id'] = record['id']
                live.clear()
                warning = a.manage(dict(data,op='validate'))['message']
                self.assertIn(label+' — Currently unavailable',warning)
                a.manage(dict(data,op='save',name=label+' offline'))
                a.manage(dict(op='disable',id=data['id']))
                a.manage(dict(op='enable',id=data['id'],confirm=True))
                with self.assertRaises(ValueError):
                    a.manage(dict(data,op='save',steps=[dict(id=ids[selector],params={field:'d'*64})]))
                run.side_effect = lambda *args,**kwargs: live.append(device)
                sleep.reset_mock()
                self.assertTrue(a.submit(a.store()[data['id']],True))
                sleep.assert_not_called()
                live.append(device)
                with self.assertRaisesRegex(ValueError,'ambiguous'):
                    a.manage(dict(data,op='validate'))
                live.clear()
                run.side_effect = None
                sleep.side_effect = lambda _:live.append(device)
                self.assertTrue(a.submit(a.store()[data['id']],True))
                sleep.assert_called_once_with(.125)
                sleep.side_effect = None
            self.assertEqual((sink.call_count,tv.call_count),(2,2))

    def test_condition_identity_offline_reconnect_and_unknown_provider(self):
        a,action = self.automation_fixture()
        st = a.state
        key = 'b'*64
        tree = dict(match='all',items=[dict(kind='missing',ids=[key]),dict(kind='output',ids=[key])])
        data = dict(op='save',name='TV',kind='routine',steps=[dict(id=action['id'])],conditions=tree)
        rows = [dict(id=key,label='Living Room TV',available=True)]
        with (patch.object(st,'catalog',return_value=(st.CONDITIONS,st.EVENTS)),
              patch.object(st.displays,'selection_inventory',side_effect=lambda k:dict(display=rows,output=rows))):
            a.manage(data)
            data['id'], = a.store()
            rows.clear()
            a.manage(dict(data,name='Offline'))
            for op in ('disable','enable'):
                a.manage(dict(op=op,id=data['id']))
            record, = a.imported(a.portable()).values()
            for item in record['conditions']['items']:
                self.assertEqual(item['labels'],{key:'Living Room TV'})
            snap = st.Snapshot()
            for value,expected in [(set(),True),(None,None),({key},False)]:
                snap.cache['display'] = value
                self.assertIs(snap.predicate(tree['items'][0]),expected)
            snap.cache['audio'] = dict(output=[])
            self.assertIsNone(snap.predicate(tree['items'][1]))
            snap.cache['devices'] = ({key:dict(connected=False,deviceType='Controller')},set())
            missing = dict(kind='absent',deviceType='Controller',ids=[key])
            self.assertTrue(snap.predicate(missing))
            snap.cache['devices'][1].add('usb-')
            self.assertIsNone(snap.predicate(missing))
            with self.assertRaises(ValueError):
                a.manage(dict(data,conditions=dict(match='all',items=[dict(kind='missing',ids=['123'],labels={'123':'Fake'})])))

    def test_nested_false_continues_unknown_and_failure_stop(self):
        a,action = self.automation_fixture()
        step = dict(id=action['id'])
        a.manage(dict(op='save',kind='routine',name='Optional',steps=[step],
                      conditions=dict(match='all',items=[dict(kind='desktop')])))
        child, = a.store()
        a.manage(dict(op='save',kind='profile',event='wake',name='Parent',steps=[dict(id=child),step]))
        parent, = a.store().keys()-{child}
        for mode,expected,count in [('game','Completed',1),(None,'unavailable state',0),('desktop','failed',1)]:
            with (patch.object(a.state.Snapshot,'read',return_value=mode),
                  patch.object(a.manager_catalog,'run_test_action',side_effect=ValueError if mode=='desktop' else None) as run):
                a.dispatch_wake_cycle(set())
                row = a.store()[parent]
                self.assertIn(expected,row['result'])
                self.assertEqual(run.call_count,count)
                if mode=='game':
                    self.assertIn('Optional · Skipped — conditions not met',row['history'][0]['trace'])
                    self.assertEqual(row['trace'][-1],'ok')

    def test_independent_wake_switches_prepare_once_and_conflict(self):
        a,action = self.automation_fixture()
        game,desktop = 'sessions-'+'1'*12,'sessions-'+'2'*12
        options = {action['id']:action}
        for key,destination in ((game,'game'),(desktop,'desktop')):
            options[key] = dict(id=key,transition=destination,name=destination,binding=destination,risk=True)
        def save(name,*actions):
            a.manage(dict(op='save',kind='profile',name=name,event='wake',confirm=True,steps=[dict(id=k) for k in actions]))
        order = []
        with (patch('automation_config.choices',return_value=options),
              patch.object(a.remote_streaming,'require_capture_idle'),
              patch('automation_execution.switch_session',side_effect=lambda *args:order.append('switch')),
              patch.object(a.manager_catalog,'run_test_action',side_effect=[ValueError(),{},{}])):
            save('A',action['id'])
            save('B',action['id'],game)
            save('C',action['id'],game)
            a.dispatch_wake_cycle(set())
            self.assertEqual(order,['switch'])
            rows = {r['name']:r for r in a.store().values()}
            self.assertIn('failed',rows['A']['result'])
            for name in ('B','C'):
                self.assertEqual(rows[name]['result'],'Completed')
                self.assertEqual(len(rows[name]['history']),1)
            save('D',desktop)
            with patch.object(a.manager_catalog,'run_test_action'):
                a.dispatch_wake_cycle(set())
            self.assertEqual(order,['switch'])
            for r in a.store().values():
                if r['name']!='A':
                    self.assertIn('Session conflict',r['result'])

    def test_early_positive_once_and_full_negative_window(self):
        a,item = self.automation_fixture()
        for event,device in [('wake-any','Controller'),('wake-none','Mouse')]:
            a.manage(dict(op='save',kind='profile',name=device,event=event,deviceType=device,steps=[dict(id=item['id'])]))
        window = a.WakeWindow()
        with patch('automation_wake.submit') as submit:
            window.observe({'pad'})
            window.observe({'pad','second'})
            submit.assert_called_once()
            self.assertEqual(submit.call_args.args[0]['name'],'Controller')
            window.observe({'pad','second'},final=True)
            self.assertEqual([x.args[0]['name'] for x in submit.call_args_list],['Controller','Mouse'])

    def test_idle_timers_rearm_and_reset_when_game_or_input_active(self):
        from unittest.mock import Mock
        a,_ = self.automation_fixture()
        st = a.state
        monitor = st.IdleMonitor()
        app = Mock(input_active=False)
        app.streaming.current = None
        with (patch.object(st.streaming,'session_kind',return_value='wayland'),
              patch.object(st,'idle_socket') as connect,patch.object(st.wayland,'send') as send,
              patch.object(st.pc_status,'sample',return_value={'game':None}) as status,
              patch.object(st.select,'select',return_value=([],[],[])) as poll,
              patch.object(st.wayland,'receive') as receive):
            def observe():
                return monitor.observe({1,5},app)
            self.assertEqual(observe(),0)
            self.assertEqual(send.call_count,2)
            for obj,op,value in [(6,0,1),(7,0,5),(7,1,1),(6,1,0),(6,0,1)]:
                poll.side_effect = [([1],[],[]),([],[],[])]
                receive.return_value = (obj,op,b'')
                self.assertEqual(observe(),value)
                self.assertEqual(st.Snapshot().predicate(dict(kind='idle',minutes=5)),value>=5)
            connect.assert_called_once()
            for field in ('input_active','streaming'):
                if field=='input_active':
                    app.input_active = True
                else:
                    app.input_active = False
                    app.streaming.current = {'active':True}
                self.assertIsNone(observe())
            app.streaming.current = None
            status.return_value = {'game':{'id':'42'}}
            self.assertIsNone(observe())
            self.assertIsNone(st.Snapshot().predicate(dict(kind='idle',minutes=1)))

    def test_flatpak_first_and_last_instance_and_provider_failure(self):
        from unittest.mock import Mock
        a,_ = self.automation_fixture()
        st = a.state
        app = 'org.example.Music'
        entries = []
        for key in (app,app,'com.valvesoftware.Steam'):
            item = Mock()
            item.get_string.return_value = key
            entries.append((dict(name='Music',id='old'),item))
        with (patch.object(st.pc_status,'applications',return_value=entries),
              patch.object(st.shutil,'which',return_value='/usr/bin/flatpak'),
              patch.object(st.streaming,'successful') as ps):
            target = 'flatpak:'+app
            self.assertEqual(st.targets('app'),{target:'Music'})
            for event in ('app+','app-'):
                row = dict(revision='1',event=event,target=target)
                edges = st.Edges()
                edges.begin([row],'desktop',0)
                changes = []
                for i,n in enumerate([1,2,1,0,0,2,2,1,1]):
                    ps.return_value = '\n'.join([app]*n+['org.example.Helper'])
                    if edges.observe(row,st.Snapshot(),i*10):
                        changes.append(i)
                self.assertEqual(changes,[6] if event=='app+' else [4])
            ps.side_effect = ValueError
            self.assertIsNone(st.Snapshot().get('app'))

    def test_bounded_conditions_and_unknown_negatives(self):
        a,_ = self.automation_fixture()
        st = a.state
        sample = st.Snapshot()
        sample.cache.update(mode='desktop',games=None,stream=False,devices=({}, {'usb-'}))
        def group(match,*items):
            return dict(match=match,items=list(items))
        def test(tree):
            return st.evaluate(st.checked(tree,a.DEVICE_TYPES),sample)
        desktop,game,offline,stopped,absent = [dict(kind=k) for k in ('desktop','game','offline','stopped','absent')]
        self.assertTrue(test(group('all')))
        self.assertTrue(test(group('any')))
        self.assertTrue(test(group('all',desktop,group('any',stopped,offline))))
        self.assertFalse(test(group('all',game,stopped)))
        self.assertIsNone(test(group('any',game,stopped,absent)))
        sample.cache.update(games=set(),devices=({},set()))
        self.assertTrue(test(group('all',stopped,absent)))
        for invalid in [group('all',desktop,game),group('any',group('any',group('all',game))),
                        group('all',group('any',desktop,game,offline)),group('any',group('all',game),group('any',desktop)),
                        group('all',dict(kind='battery',threshold=0)),group('unknown'),group('any',dict(kind='fake'))]:
            with self.assertRaises(ValueError):
                test(invalid)
        with patch.object(st.datetime,'datetime') as clock:
            clock.now.return_value.strftime.return_value='00:15'
            self.assertTrue(test(group('all',dict(kind='time',start='23:00',end='06:00'))))

    def test_condition_delay_validation_history_sync_and_restore(self):
        a,action = self.automation_fixture()
        tree = dict(match='all',items=[dict(kind='desktop')])
        rule = dict(kind='profile',event='game+',name='Play',steps=[dict(id=action['id']),dict(id=action['id'])],
                    executionDelay=2,conditions=tree)
        order = []
        with (patch.object(a.manager_catalog,'run_test_action',side_effect=lambda *args,**kwargs:order.append('action')),
              patch.object(a.state.Snapshot,'read',side_effect=lambda k:order.append('check') or 'desktop'),
              patch.object(a.time,'monotonic',side_effect=lambda:len(order)*.5),
              patch.object(a.time,'sleep',side_effect=lambda _:order.append('delay'))):
            a.manage(dict(rule,op='validate'))
            self.assertEqual(order,[])
            a.manage(dict(rule,op='save'))
            saved, = a.store().values()
            restored, = a.imported(json.loads(json.dumps(a.portable()))).values()
            self.assertEqual(restored['conditions'],tree)
            with patch('automation_config.authority',return_value=['control','custom']):
                self.assertEqual(a.manage({},'phone')['items'][0]['conditions'],tree)
            self.assertTrue(a.submit(saved,True))
            self.assertEqual(order,['delay']*4+['check','action','action'])
        for mode,reason in [('game','conditions not met'),(None,'unavailable state')]:
            with (patch.object(a.state.Snapshot,'read',return_value=mode),
                  patch.object(a.manager_catalog,'run_test_action') as run):
                row, = a.store().values()
                row['executionDelay']=0
                a.submit(row,True)
                run.assert_not_called()
                self.assertEqual(a.store()[row['id']]['history'][0]['result'],'Skipped — '+reason)

    def test_system_event_edges(self):
        a,_ = self.automation_fixture()
        st = a.state
        snapshot = st.Snapshot()
        for event in st.EVENTS:
            edges = st.Edges()
            kind = st.group(event)
            rule = dict(event=event,revision='r',minutes=5,threshold=20)
            edges.begin([rule],'desktop',0)
            def observe(value,now):
                snapshot.cache[kind]=value
                return edges.observe(rule,snapshot,now)
            if kind in ('controller','battery'):
                self.assertFalse(observe({'pad':(45,'Discharging')},40))
                self.assertFalse(observe({'pad':(12,'Charging')},50))
                self.assertTrue(observe({'pad':(12,'Discharging')},60))
                self.assertFalse(observe({},70))
                self.assertFalse(observe({'pad':(10,'Discharging')},80))
                self.assertFalse(observe({'pad':(20,'Charging')},90))
                self.assertTrue(observe({'pad':(19,'Discharging')},100))
                continue
            before,after = (0,5) if kind=='idle' else (False,True) if kind in ('locked','ac','network') else (set(),{'x'})
            if event.endswith('-'):
                before,after = after,before
            self.assertFalse(observe(before,40))
            self.assertFalse(observe(None,42))
            if kind in ('idle','app','input','output'):
                self.assertFalse(observe(after,43))  # A recovery sample is a baseline.
                edges.begin([],None,43)
                edges.begin([rule],'desktop',44)
                self.assertFalse(observe(before,44))
            if kind in ('app','remote','network','layout','display','ac'):
                self.assertFalse(observe(after,45))
                self.assertFalse(observe(before,46))
                self.assertFalse(observe(after,48))
            self.assertTrue(observe(after,80),event)
            self.assertFalse(observe(after,120))
            edges.begin([rule],'game',121)
            self.assertFalse(observe(before,122))

    def test_quit_active_game_catalog_executes_worker(self):
        import remote_server
        import manager_routes
        import shutil
        import subprocess
        catalog = self.manager.manager_catalog
        for name in ('steam-ssh','steam-actions.py'):
            shutil.copyfile(SRC_DIR/'bcm-components/bcm-toolkit/bin'/name,self.bin_dir/name)
            (self.bin_dir/name).chmod(0o700)
        # Substitute the user unit and restrict process discovery to the disposable child.
        runner = self.bin_dir/'systemd-run'
        runner.write_text("""#!/bin/bash
set -eu
[[ "$4" == --unit=scs-force-quit-game-* && "$7" == force-quit-game && "$8" == --worker ]]
exec "$5" -c '
import os,runpy,sys
sys.argv=sys.argv[1:]
worker=runpy.run_path(sys.argv[0])
owned=worker["owned_processes"]
worker["main"].__globals__["owned_processes"]=lambda:(p for p in owned() if p[0]==int(os.environ["ONLY_PID"]))
worker["main"]()
' "$6" "$7" "$8"
""")
        runner.chmod(0o700)
        data = dict(action='steam-798ca80fb189',confirmation='EXECUTE',confirmed=True)
        with (patch.dict(os.environ,HOME=str(self.home),PATH=str(self.bin_dir)+':/usr/bin:/bin'),
              patch.object(catalog.manager_components,'installed_components',return_value={'steam':True,'displays':False}),
              patch.object(catalog.manager_components,'component_enabled',return_value=True),
              patch.object(catalog.manager_components,'require_component_enabled')):
            with self.assertRaises(PermissionError):
                remote_server.run_action(data,{'steam-view'})
            with self.assertRaisesRegex(ValueError,'confirmation'):
                remote_server.run_action(dict(data,confirmation=''),{'control'})
            for mode in ('wayland','game'):
                for remote in (True,False):
                    with subprocess.Popen(['/usr/bin/sleep','20'],env={'SteamAppId':'42'}) as game:
                        try:
                            os.environ.update(ONLY_PID=str(game.pid),XDG_CURRENT_DESKTOP=mode)
                            result = (remote_server.run_action(data,{'control'}) if remote else
                                      manager_routes.post_actions_test_run(None,data))
                            self.assertTrue(result['pending'])
                            self.assertEqual(game.wait(timeout=5),-15)
                        finally:
                            game.kill()

    def test_stream_guard_is_fatal_and_preserves_reason(self):
        a,item = self.automation_fixture()
        item['safeAudio'] = False
        a.manage(dict(op='save',kind='routine',name='Blocked',steps=[dict(id=item['id'],onFailure='continue')]))
        row, = a.store().values()
        with (patch.object(a.remote_streaming,'unit_state',return_value='active'),
              patch.object(a.manager_catalog,'run_test_action') as run):
            self.assertFalse(a.submit(row,True))
            run.assert_not_called()
            saved = a.store()[row['id']]['history'][0]
            self.assertIn('Stop Remote Streaming',saved['result'])
            self.assertIn(a.remote_streaming.CAPTURE_BLOCKED,saved['trace'])

    def test_audio_predicates_wait_for_default_and_reconnect(self):
        a,_ = self.automation_fixture()
        for kind in ('output','input'):
            leaf = dict(kind=kind,ids=['a'])
            row = dict(conditions=dict(match='all',items=[leaf]),elseSteps=[{}])
            active = dict(id='b',current=True,available=True)
            for targets,result in [([],None),([active],False),([active,dict(id='a',available=False,current=False)],False),
                                   ([active,dict(active,id='a')],None),([dict(active,id='a')],True)]:
                snap = a.state.Snapshot()
                snap.cache['audio'] = {kind:targets}
                self.assertIs(snap.predicate(leaf),result)
                self.assertEqual(a.needs_reconnect(row,snap),result is not True)
                if result is None:
                    with self.assertRaises(a.Skipped):
                        a.check_state(dict(row,_snapshot=snap))
                else:
                    self.assertEqual(a.check_state(dict(row,_snapshot=snap)),'steps' if result else 'elseSteps')

    def test_idle_rules_remain_editable_without_provider(self):
        a,item = self.automation_fixture()
        rule = dict(op='save',kind='profile',name='Idle',event='idle+',minutes=3,
                    conditions=dict(match='all',items=[dict(kind='idle',minutes=2)]),steps=[dict(id=item['id'])])
        with patch.object(a.state,'catalog',return_value=(a.state.CONDITIONS,a.state.EVENTS)):
            a.manage(rule)
        key, = a.store()
        with patch.object(a.state,'catalog',return_value=({},{})):
            a.manage(dict(rule,id=key,enabled=False,name='Renamed',minutes=5))
            a.manage(dict(op='enable',id=key))
            self.assertTrue(a.store()[key]['enabled'])
            self.assertEqual(a.store()[key]['name'],'Renamed')

    def test_compatible_pending_wake_switch_does_not_delay_or_repeat(self):
        a,_ = self.automation_fixture()
        action = dict(id='sessions-'+'3'*12,name='Game',transition='game',binding='fixed',risk=True)
        with (patch.object(a.remote_integrations,'registry',return_value={action['id']:action}),
              patch.object(a.remote_streaming,'require_capture_idle'),
              patch('automation_execution.switch_session') as switch):
            for event in ('wake','wake-any'):
                a.manage(dict(op='save',kind='profile',name=event,event=event,confirm=True,steps=[dict(id=action['id'])]))
            window = a.WakeWindow()
            window.observe(set())
            switch.assert_called_once()
            window.observe({'pad'},final=True)
            switch.assert_called_once()
            self.assertTrue(all(r['result']=='Completed' for r in a.store().values()))
            switch.reset_mock()
            opposite = dict(action,id='sessions-'+'4'*12,transition='desktop',binding='other')
            with patch.object(a.remote_integrations,'registry',return_value={x['id']:x for x in (action,opposite)}):
                a.manage(dict(op='save',kind='profile',name='Other',event='wake-none',confirm=True,steps=[dict(id=opposite['id'])]))
                window = a.WakeWindow()
                window.observe(set())
                switch.assert_not_called()
                window.observe(set(),final=True)
                switch.assert_not_called()
                self.assertIn('Session conflict',next(r['result'] for r in a.store().values() if r['event']=='wake-none'))

    def test_persistent_display_identity_and_labels(self):
        a,_ = self.automation_fixture()
        displays = a.manager_displays
        screen = dict(name='HDMI-A-1',output='HDMI-1',label='TV',id='card0-HDMI-A-1',
                      enabled=True,panelHash='panel',edidHash='old')
        live = dict(connected=[screen],sessionMode='desktop',message='',gameModeDisplay='',canSelect=True)
        with (patch.object(displays,'connected_displays',return_value=live),
              patch.object(a.manager_components,'component_enabled',return_value=True)):
            key=next(k for k,v in a.SELECTORS.items() if v[0]=='gameDisplay')
            params=dict(display=displays.selection_inventory('gameDisplay')['display'][0]['id'])
            a.manage(dict(op='save',kind='profile',event='wake',name='TV',confirm=True,steps=[dict(id=key,params=params)]))
            screen.update(enabled=False,output=None)
            live['canSelect']=False
            self.assertEqual(displays.resolve_selection('gameDisplay',params)['display']['connector'],'HDMI-A-1')
            live['connected']=[]
            offline = a.manage(dict(op='devices',action=key))['display']
            self.assertEqual(offline[0]['id'],params['display'])
            self.assertFalse(offline[0]['available'])
            restored, = a.imported(a.portable()).values()
            self.assertIn('TV',restored['steps'][0]['labels']['display'])
            with self.assertRaises(ValueError):
                displays.resolve_selection('gameDisplay',params)
            screen.update(edidHash='new',id='card3-HDMI-A-1',output=None)
            live.update(connected=[screen],sessionMode='game')
            self.assertEqual(displays.resolve_selection('gameDisplay',params)['display']['connector'],'HDMI-A-1')
            screen.update(panelHash='other')
            with self.assertRaises(ValueError):
                displays.resolve_selection('gameDisplay',params)

    def test_quit_observation_deduplicates_concurrent_game_edges(self):
        a,item = self.automation_fixture()
        with patch('automation_config.event_targets',return_value={'42':'Game'}):
            a.manage(dict(op='save',kind='profile',event='game-',target='42',name='End',steps=[dict(id=item['id'])]))
        trigger = a.Triggers()
        both = dict(id='42',runningIds=['42','84'])
        samples = [both,dict(ambiguous=True,runningIds=['42','84']),dict(id='84'),dict(id='84'),None]
        with patch.object(a.pc_status,'sample',side_effect=[dict(game=g) for g in samples]),patch.object(a,'submit') as submit:
            for i in range(len(samples)):
                trigger.check(None,list(a.store().values()),100+i*70)
            submit.assert_called_once()

    def test_manual_catalog_and_automatic_sequences(self):
        import automation as a
        catalog = a.manager_catalog
        for operation in ('preview','show','list','audio-list','status'):
            args = ['display-profiles',operation]+(['TV'] if operation in ('preview','show') else [])
            self.assertTrue(catalog.informational('displays',args))
        self.assertFalse(catalog.informational('displays',['display-profiles','apply','TV']))
        self.assertFalse(catalog.informational('custom',['show-notification']))
        item = dict(id='displays-0123456789ab',group='Display',name='Preview',binding='fixed',risk=False,automatable=False)
        with patch.object(a.remote_integrations,'registry',return_value={item['id']:item}):
            for kind in ('routine','schedule','profile'):
                self.assertNotIn(item['id'],a.choices({},None,kind))
                for op in ('validate','save'):
                    with self.assertRaisesRegex(ValueError,'available action'):
                        a.manage(dict(op=op,kind=kind,name='Preview',event='wake',repeat='daily',time='12:30',
                                      steps=[dict(id=item['id'])]))
            with self.assertRaisesRegex(ValueError,'Missing or changed'):
                a.validate_sequence(dict(kind='routine',id='old',owner=None,steps=[item]),{})

    def test_device_steps_resolve_live_targets_and_preserve_unselected_audio(self):
        a,_ = self.automation_fixture()
        displays = a.manager_displays
        audio = a.core.DISPLAY_AUDIO
        port = dict(card_name='card',port_name='headphones')
        output = dict(id='card:card::headphones',label='Headphones',available=True,target=port)
        inputs = [dict(id='source',label='Microphone')]
        monitor = dict(id='card0-DP-1',name='DP-1',edidHash='monitor',enabled=True,output='DP-1')
        live = dict(sessionMode='desktop',connected=[monitor],canSelect=True,gameModeDisplay='',message='')
        with (patch.object(a.manager_components,'component_enabled',return_value=True),
              patch.object(a.remote_streaming,'require_capture_idle'),
              patch.object(displays,'connected_displays',return_value=live),
              patch.object(displays,'select_display',return_value={}) as screen,
              patch.object(audio,'inventory',return_value=dict(outputs=[output])),
              patch.object(audio,'_run_pactl',return_value=(0,'source','')),
              patch.object(audio,'microphone_inventory',return_value=inputs),
              patch.object(audio,'select_output') as sink,
              patch.object(audio,'select_microphone') as mic):
            ids = {item['selector']:key for key,item in a.choices({},None,'routine').items() if 'selector' in item}
            data = a.manage(dict(op='devices',action=ids['audio']))
            self.assertEqual(list(data),['output'])
            data.update(a.manage(dict(op='devices',action=ids['microphone'])))
            params = {key:rows[0]['id'] for key,rows in data.items()}
            self.assertTrue(data['input'][0]['current'])
            displays.apply_selection('audio',dict(input=params['input']))
            sink.assert_not_called()
            mic.assert_called_once_with('source')
            mic.reset_mock()
            displays.apply_selection('audio',dict(output=params['output']))
            mic.assert_not_called()
            sink.reset_mock()
            display = displays.selection_inventory('display')['display'][0]['id']
            steps = [dict(id=ids['audio'],params=dict(output=params['output'])),
                     dict(id=ids['microphone'],params=dict(input=params['input'])),
                     dict(id=ids['display'],params=dict(display=display))]
            a.manage(dict(op='save',kind='routine',name='Devices',steps=steps,confirm=True))
            saved, = a.store().values()
            restored, = a.imported(a.portable()).values()
            self.assertTrue(restored['enabled'])
            self.assertEqual(restored['steps'][0]['params']|restored['steps'][1]['params'],params)
            monitor['id']='card2-DP-1'
            output['id']='active-sink::headphones'
            self.assertTrue(a.submit(saved,True))
            sink.assert_called_once_with(output['id'],expected_key=params['output'])
            mic.assert_not_called()  # The verified current source needs no write.
            screen.assert_called_once_with(monitor['id'],desktop_only=True)
            monitor['edidHash']='replacement'
            with self.assertRaisesRegex(ValueError,'unavailable'):
                displays.apply_selection('display',dict(display=display))
            inputs.clear()
            self.assertFalse(a.submit(saved,True))
            self.assertEqual(sink.call_count,2)  # The first step precedes the missing microphone.
            self.assertIn('Step 2 · Microphone',a.store()[saved['id']]['result'])
            screen.assert_called_once()
            for invalid in ({},{'output':'42'},{'input':params['input']},{'display':display}):
                with self.assertRaises(ValueError):
                    displays.apply_selection('audio',invalid)

    def test_cec_routine_survives_disable_and_reenable(self):
        import automation
        from components import SCRIPTS
        for name in SCRIPTS['displays']:
            (self.bin_dir/name).touch(mode=0o755)
        state = {'actionsAvailable':True,'supportedOperations':['mute']}
        with (patch.object(self.manager.manager_displays,'cec_quick_state',return_value=state),
              patch.object(automation.bcm_paths,'runtime_dir',return_value=self.home),
              patch.object(automation.remote_streaming,'require_capture_idle') as idle,
              patch.object(automation.manager_catalog,'run_test_action') as run):
            catalog = automation.choices({},None,'routine')
            item, = [entry for entry in catalog.values() if entry['name'].startswith('HDMI-CEC:')]
            self.assertEqual(item['name'],'HDMI-CEC: TV Mute')
            automation.manage(dict(op='save',kind='routine',name='Quiet',steps=[dict(id=item['id'])],confirm=True))
            row, = automation.store().values()
            state['actionsAvailable'] = False
            self.assertNotIn(item['id'],automation.choices(automation.store(),None,'routine'))
            self.assertFalse(automation.submit(row,True))
            run.assert_not_called()
            state['actionsAvailable'] = True
            restored, = automation.store().values()
            self.assertEqual(restored['steps'],row['steps'])
            self.assertTrue(automation.submit(restored,True))
            idle.assert_called_once_with()
            self.assertEqual(run.call_args.args[0],item['id'])

    def test_nested_switch_runs_after_other_wake_rules(self):
        a,item = self.automation_fixture()
        key = 'sessions-123456789abc'
        switch = dict(id=key,name='Switch to Game Mode',transition='game',risk=True,binding='session')
        with patch.object(a.remote_integrations,'registry',side_effect=lambda *args,**kwargs:{key:switch,item['id']:item}):
            a.manage(dict(op='save',kind='routine',name='Switch',steps=[dict(id=key)],confirm=True))
            routine, = a.store()
            for name,action in [('A',routine),('Z',item['id'])]:
                a.manage(dict(op='save',kind='profile',event='wake',name=name,steps=[dict(id=action)],confirm=True))
            with patch('automation_wake.submit') as submit:
                a.dispatch_wake_cycle(set())
                self.assertEqual([call.args[0]['name'] for call in submit.call_args_list],['Z','A'])

    def test_pc_rule_keeps_authority_and_pending_steps_continue(self):
        a,item = self.automation_fixture()
        data = dict(op='save',kind='profile',event='wake',name='PC',
                    steps=[dict(id=item['id']),dict(id=item['id'])])
        a.manage(data)
        key, = a.store()
        with (patch.object(a.access,'devices',return_value={'phone':{'scopes':list(a.SCOPES)}}),
              patch.object(a.access,'addon_installed',return_value=True),
              patch.object(a.manager_components,'component_enabled',return_value=True)):
            a.manage(dict(data,id=key,name='Edited'),owner='phone')
        self.assertIsNone(a.store()[key]['owner'])
        with patch.object(a.manager_catalog,'run_test_action',side_effect=[{'pending':True},{}]) as run:
            a.dispatch_wake_cycle(set())
        self.assertEqual(run.call_count,2)
        row = a.store()[key]
        self.assertIn('unconfirmed',row['result'])
        self.assertIn('1 Mute',row['trace'])
        self.assertEqual(len(row['history']),1)

    def test_late_startup_controller_dispatches_immediately_once(self):
        a,item = self.automation_fixture()
        a.manage(dict(op='save',kind='profile',event='wake-any',cycle='startup',name='Late',
                      steps=[dict(id=item['id'])]))
        clock = [0]
        def scan(*args):
            return {'pad':dict(deviceType='Controller',connected=clock[0]>=9)},set()
        def advance(seconds):
            clock[0] += seconds
        with (patch.object(a.remote_streaming,'session_kind',return_value='wayland'),
              patch.object(a.wake,'device_sources',side_effect=scan),
              patch.object(a.time,'monotonic',side_effect=lambda:clock[0]),
              patch.object(a.time,'sleep',side_effect=advance),
              patch('automation_wake.submit') as submit):
            a.dispatch_startup()
            a.dispatch_startup()
            submit.assert_called_once()
            self.assertEqual(clock[0],9)

    def test_startup_once_per_boot_and_connected_at_login(self):
        a,item = self.automation_fixture()
        a.manage(dict(op='save',kind='profile',event='wake-any',cycle='startup',name='Boot',
                      steps=[dict(id=item['id'])]))
        with (patch.object(a.remote_streaming,'session_kind',return_value='wayland'),
              patch.object(a.wake,'device_sources',return_value=({'pad':dict(deviceType='Controller',connected=True)},set())),
              patch.object(a.time,'monotonic',side_effect=range(0,200,7)),
              patch('automation_wake.submit') as submit):
            a.dispatch_startup()
            a.dispatch_startup()
            a.dispatch_wake_cycle({'pad'})
            submit.assert_called_once()

    def test_schedule_clock_normalization(self):
        a,_ = self.automation_fixture()
        for value in ('930','9:30','09:30'):
            self.assertEqual(a.schedule_fields(dict(time=value,repeat='daily'))['time'],'09:30')

    def test_ordered_wake_preparation_and_session_barrier(self):
        a,item = self.automation_fixture()
        order = []
        output = dict(id='devices-'+'1'*12,name='Game output',selector='gameDisplay',risk=True,binding='output')
        switch = dict(id='sessions-'+'2'*12,name='Switch',transition='game',risk=True,binding='session')
        choices = {v['id']:v for v in (item,output,switch)}
        steps = [dict(id=item['id']),dict(id=output['id'],params={'display':'a'*64}),
                 dict(id=switch['id']),dict(id=item['id'])]
        with (patch('automation_config.choices',return_value=choices),
              patch.object(a.manager_displays,'resolve_selection'),
              patch.object(a.remote_streaming,'require_capture_idle'),
              patch.object(a.manager_catalog,'run_test_action',side_effect=lambda *args,**kwargs:order.append('audio')),
              patch.object(a.manager_displays,'apply_selection',side_effect=lambda *args:order.append('output')) as apply,
              patch.object(a.remote_streaming,'session_kind',side_effect=['wayland','game']),
              patch.object(a.wake,'steam_game_mode_ready',side_effect=lambda:order.append('ready') or True),
              patch.object(a.core,'script_check',side_effect=lambda *args:order.append('switch') or {'code':0})):
            data = dict(op='save',kind='profile',event='wake',name='Resume',steps=steps)
            with self.assertRaisesRegex(ValueError,'Confirm'):
                a.manage(data)
            with self.assertRaisesRegex(ValueError,'switch last'):
                a.manage(dict(data,confirm=True))
            a.manage(dict(data,steps=steps[:-1],confirm=True))
            a.dispatch_wake_cycle(set())
            self.assertEqual(order,['audio','output','switch','ready'])
            order.clear()
            apply.side_effect = ValueError('Unavailable')
            a.dispatch_wake_cycle(set())
            self.assertEqual(order,['audio'])
            self.assertIn('failed',next(iter(a.store().values()))['result'])

    def test_recover_delegated_routine_and_schedule_from_backup(self):
        a,item = self.automation_fixture()
        grants = {'phone':{'scopes':list(a.SCOPES)}}
        with (patch.object(a.access,'devices',return_value=grants),
              patch.object(a.access,'addon_installed',return_value=True),
              patch.object(a.manager_components,'component_enabled',return_value=True)):
            for kind in ('routine','schedule'):
                a.manage(dict(op='save',kind=kind,name=kind,repeat='daily',time='12:30',
                              steps=[dict(id=item['id'])]),'phone')
            backup = a.portable()
            grants.clear()
            a.access.write(a.access.ROOT/a.FILE,a.imported(backup))
            grants['tablet']={'scopes':list(a.SCOPES)}
            for entry in a.manage(dict(op='list'),'tablet')['items']:
                request=dict(op='recover',id=entry['id'],stamp=entry['stamp'],confirm=True)
                with self.assertRaises(PermissionError):
                    a.manage(request,'phone')
                a.manage(request,'tablet')
                self.assertFalse(a.store()[entry['id']]['enabled'])
                a.manage(dict(op='enable',id=entry['id'],confirm=True),'tablet')
                self.assertTrue(a.store()[entry['id']]['enabled'])

    def test_wake_rule_retains_delegation_and_cancels_pending_steps(self):
        from threading import Event
        a, item = self.automation_fixture()
        device = 'phone'
        grant = {device:{'scopes':list(a.SCOPES)}}
        with (patch.object(a.access,'devices',return_value=grant),
              patch.object(a.access,'addon_installed',return_value=True),
              patch.object(a.manager_components,'component_enabled',return_value=True),
              patch.object(a.manager_catalog,'run_test_action') as run):
            a.manage(dict(op='save',kind='profile',event='wake',name='Resume',
                          steps=[dict(id=item['id'],delay=1)]),device)
            row, = a.store().values()
            self.assertEqual(row['owner'],device)
            self.assertEqual(a.manage({'op':'list'})['items'][0]['id'],row['id'])
            cancel = Event()
            with patch.object(a.time,'sleep',side_effect=lambda _:cancel.set()):
                a.dispatch_wake_cycle(set(),cancel_event=cancel)
            self.assertTrue(cancel.is_set())
            run.assert_not_called()
            grant.clear()
            blocked = a.manage({'op':'list'})['items'][0]
            self.assertTrue(blocked['recoverable'])
            a.dispatch_wake_cycle(set())
            run.assert_not_called()
            self.assertIn('Skipped',a.store()[row['id']]['result'])
            recovery = dict(op='recover',id=row['id'],stamp=blocked['stamp'],confirm=True)
            a.manage(recovery)
            recovered = a.store()[row['id']]
            self.assertIsNone(recovered['owner'])
            self.assertFalse(recovered['enabled'])
            a.manage(dict(op='enable',id=row['id'],confirm=True))
            self.assertTrue(a.store()[row['id']]['enabled'])

    def test_wake_launch_does_not_claim_completion(self):
        a, item = self.automation_fixture()
        a.manage(dict(op='save',kind='profile',event='wake',name='Resume',steps=[dict(id=item['id'])]))
        with patch.object(a.manager_catalog,'run_test_action',return_value={'pending':True}):
            a.dispatch_wake_cycle(set())
        row, = a.store().values()
        self.assertIn('requested',row['result'])

    def test_wake_filters_use_only_the_saved_mode(self):
        a, item = self.automation_fixture()
        for mode in ('any','desktop','game'):
            a.manage(dict(op='save',kind='profile',event='wake',name=mode,
                          modeFilter=mode,steps=[dict(id=item['id'])]))
        for mode in ('desktop','game',None):
            with patch('automation_wake.submit') as submit:
                a.dispatch_wake_cycle(set(),**({'pre_mode':mode} if mode else {}))
                self.assertCountEqual([c.args[0]['name'] for c in submit.call_args_list],
                                      ['any',mode] if mode else ['any'])

    def test_wake_dispatch_uses_one_delay_origin(self):
        from unittest.mock import Mock
        a, item = self.automation_fixture()
        for delay in (0,5):
            a.manage(dict(op='save',kind='profile',event='wake-any',name=str(delay),
                          executionDelay=delay,steps=[dict(id=item['id'])]))
        cancel = Mock()
        cancel.is_set.return_value = cancel.wait.return_value = False
        clock = [10]
        def run(row,wait):
            clock[0] += 3
        with (patch.object(a.time,'monotonic',side_effect=lambda:clock[0]),
              patch('automation_wake.submit',side_effect=run) as submit):
            a.dispatch_wake_cycle({'pad'},cancel_event=cancel)
        self.assertEqual(submit.call_count,2)
        cancel.wait.assert_called_once_with(2)

    def test_routine_permissions_references_and_backup(self):
        a,item = self.automation_fixture()
        step = dict(id=item['id'])
        data = dict(op='save',kind='routine',name='Evening',steps=[step,step])
        a.manage(data)
        row, = a.store().values()
        with patch.object(a.manager_catalog,'run_test_action') as run:
            self.assertTrue(a.submit(row,True))
            self.assertEqual(run.call_count,2)
            item['binding'] = 'changed'
            self.assertFalse(a.submit(row,True))
            self.assertEqual(run.call_count,2)
        with self.assertRaises(ValueError):
            a.manage(dict(data,steps=[dict(id=row['id'])]))
        item['risk'] = True
        with self.assertRaises(ValueError):
            a.manage(dict(data,confirm=True))
        with self.assertRaises(PermissionError):
            a.manage(data,'removed-device')
        self.access.write(self.cfg/'desktop-tools.json',{'metrics':['memory'],'notify':True})
        backup = self.backup.export_backup()
        a.manage(dict(op='remove',id=row['id']))
        (self.cfg/'desktop-tools.json').unlink()
        self.backup.restore_backup(backup,confirmed=True)
        restored = a.store()[row['id']]
        self.assertTrue(restored['enabled'])
        self.assertEqual(restored['steps'][0]['id'],item['id'])
        self.assertEqual(self.access.read(self.cfg/'desktop-tools.json',{})['metrics'],['memory'])
        self.assertFalse(a.submit(restored,True))
        entries = backup['sections']['automations']
        entries[0]['steps'][0]['id']='../../sh'
        with self.assertRaises(ValueError):
            a.imported(entries)

    def test_disabled_app_stays_disabled_on_edit_and_import(self):
        import automation as a
        target = dict(id='app-'+'c'*24,name='App',kind='App')
        data = dict(op='save',kind='launch',app=target['id'],name='App')
        with patch.object(a.pc_status,'applications',return_value=[(target,None)]):
            a.manage({**data,'enabled':False})
            key, = a.store()
            a.manage({**data,'id':key})
            self.assertFalse(a.store()[key]['enabled'])
            self.assertFalse(a.imported(a.portable())[key]['enabled'])
            with self.assertRaises(ValueError):
                a.manage(dict(op='launch',app=target['id']))
            a.manage(dict(op='enable',id=key))
            self.assertTrue(a.store()[key]['enabled'])

    def test_registered_app_uses_reviewed_revision_and_real_catalog(self):
        import automation as a
        target = dict(id='app-'+'b'*24,name='App',kind='App')
        data = self.custom_bin.parent
        (data/'backend').mkdir()
        (data/'backend/automation.py').touch()
        with patch.object(a.bcm_paths,'data_dir',return_value=data),patch.object(a.pc_status,'applications',return_value=[(target,None)]):
            a.manage(dict(op='save',kind='launch',app=target['id'],name='App'))
            key, = a.store()
            a.manage(dict(op='register',id=key))
            name, = self.manager.manager_actions.load_custom_actions()['actions']
            argv = self.manager.manager_actions.custom_script_command(name)
            with patch.object(a.pc_status,'launch',return_value=True) as launch:
                a.execute_registered(argv[1:])
                launch.assert_called_once_with(target['id'])
                a.manage(dict(op='save',kind='launch',app=target['id'],name='App',id=key))
                with self.assertRaises(ValueError):
                    a.execute_registered(argv[1:])
            choices = a.remote_integrations.registry(['control','custom'],automation=True)
            registered = next(r for r in choices.values() if r['name']=='launch-app' and r['wrapper'])
            self.assertTrue(registered['wrapper'])
            self.assertNotIn(registered['id'],a.choices(a.store(),None,'routine'))
            backup = self.backup.export_backup()
            wrapper = self.custom_bin/'bcm-automation.py'
            wrapper.unlink()
            self.manager.manager_actions.custom_actions_path().unlink()
            self.assertFalse(self.backup.preview_backup(backup)['skippedCustomActions'])
            self.backup.restore_backup(backup,confirmed=True)
            self.assertEqual(wrapper.read_bytes(),a.WRAPPER)
            self.assertIn(name,self.manager.manager_actions.load_custom_actions()['actions'])
            self.assertTrue(a.store()[key]['enabled'])
            self.assertIn(argv[-1],a.store()[key]['registration'])
            a.manage(dict(op='save',kind='launch',app=target['id'],name='App',id=key))
            with self.assertRaises(ValueError):
                a.execute_registered(self.manager.manager_actions.custom_script_command(name)[1:])
            a.manage(dict(op='register',id=key))
            self.assertEqual(list(self.manager.manager_actions.load_custom_actions()['actions']),[name])
            self.assertEqual(self.manager.manager_actions.custom_script_command(name),argv)
            self.assertIn(argv[-1],a.store()[key]['registration'])

    def test_save_register_edit_and_delete_preserve_action_identity(self):
        import automation as a
        target = dict(id='steam-220',name='Half-Life 2',kind='Game',legacyIds=['app-'+'b'*24])
        (self.custom_bin.parent/'backend').mkdir()
        (self.custom_bin.parent/'backend/automation.py').touch()
        bcm = self.manager
        app = dict(op='save',kind='launch',app=target['legacyIds'][0],name=target['name'],register=True)
        with patch.object(a.pc_status,'applications',return_value=[(target,'220')]):
            a.manage(app)
            key, = a.store()
            name, = bcm.manager_actions.load_custom_actions()['actions']
            self.assertEqual(a.store()[key]['app'],target['id'])
            a.manage(dict(app,app=target['id']))
            self.assertEqual(list(a.store()),[key])
            self.assertEqual(list(bcm.manager_actions.load_custom_actions()['actions']),[name])
            def catalog():
                return next(e for g in bcm.manager_catalog.ssh_command_catalog()['groups'] if g['id']=='custom' for e in g['entries'] if e['customAction']==name)
            original = catalog()
            self.assertEqual(original['name'],'Apps: Half-Life 2')
            prefs = bcm.core.ALIASES.load_preferences()
            prefs['overrides']['custom:'+name]='PlayHalfLife'
            bcm.manager_catalog.save_alias_settings(prefs)
            named = catalog()
            self.assertEqual(named['name'],'Apps: Half-Life 2')
            self.assertEqual(named['id'],original['id'])
            self.assertEqual(bcm.manager_catalog.resolve_test_action(named['id'])[1],bcm.manager_actions.custom_script_command(name))
            bcm.manager_catalog.save_action_favorites({named['id']:''})
            hotkeys = bcm.manager_keyboard.get_hotkeys()
            hotkeys['bindings'] = [dict(id='app',name='Play',key='A',modifiers=['CTRL','ALT'],
                                       action='target:custom:'+name,enabled=True)]
            bcm.manager_keyboard.save_hotkeys(hotkeys)
            bindings = bcm.manager_controllers.controller_bindings('steam')
            if bindings:
                bindings[0]['action']='target:custom:'+name
                bcm.manager_controllers.save_controller('steam',bindings,restart_reader=False)
            routine = dict(op='save',kind='routine',name='Launch game',steps=[dict(id=key)],register=True,confirm=True)
            a.manage(routine)
            routine_id = next(k for k in a.store() if k!=key)
            a.manage(dict(app,id=key,app=target['id']))
            self.assertEqual(catalog()['id'],named['id'])
            self.assertEqual(a.store()[routine_id]['steps'][0]['binding'],a.signature(a.store()[key]))
            self.assertEqual(len(bcm.manager_actions.load_custom_actions()['actions']),2)
            a.manage(dict(op='remove',id=key))
            self.assertNotIn(name,bcm.manager_actions.load_custom_actions()['actions'])
            self.assertFalse(bcm.manager_keyboard.get_hotkeys()['bindings'])
            self.assertNotIn('target:custom:'+name,[b['action'] for b in bcm.manager_controllers.controller_bindings('steam')])
            self.assertFalse(bcm.manager_catalog.action_favorites())
            self.assertFalse(a.store()[routine_id]['enabled'])
            self.assertNotIn('custom:'+name,bcm.core.ALIASES.load_preferences()['overrides'])
            a.manage(dict(op='remove',id=routine_id))
            self.assertFalse(bcm.manager_actions.load_custom_actions()['actions'])
            self.assertFalse((self.custom_bin/'bcm-automation.py').exists())

    def test_device_condition_migration_and_wake_matching(self):
        a,item = self.automation_fixture()
        pointer, radio = 'usb-'+'a'*32, 'usb-'+'b'*32
        rows = {pointer:dict(name='Same',deviceType='Mouse'),radio:dict(name='Same',deviceType='Wireless Receiver')}
        base = dict(op='save',kind='profile',name='Pointer',steps=[dict(id=item['id'])])
        with patch.object(a.wake,'device_sources',return_value=(rows,set())):
            self.assertEqual(a.manage(dict(op='targets',event='wake-selected',deviceType='Mouse'))['targets'],{pointer:'Same'})
            self.assertEqual(len(a.manage(dict(op='targets',event='device+',deviceType='any'))['targets']),2)
            for targets in ([],[radio]):
                with self.assertRaises(ValueError):
                    a.manage(dict(base,event='wake-selected',deviceType='Mouse',targets=targets))
            a.manage(dict(base,event='wake-selected',deviceType='Mouse',targets=[pointer]))
            rule, = a.store().values()
            a.manage(dict(base,id=rule['id'],event='wake-none-selected',deviceType='Mouse',targets=[pointer]))
            a.manage(dict(base,name='Radio',event='wake-any',deviceType='Wireless Receiver'))
            a.manage(dict(base,name='Legacy negative',event='wake-none'))
        with patch('automation_wake.submit') as submit:
            a.dispatch_wake_cycle({radio},device_types={radio:'Wireless Receiver'})
            self.assertEqual({call.args[0]['name'] for call in submit.call_args_list},{'Pointer','Radio','Legacy negative'})
            submit.reset_mock()
            with a.wake.edit_wake_monitor(self.home) as state:
                state['hidden']={pointer:True}
            a.dispatch_wake_cycle({'pad'})
            submit.assert_not_called()
            self.assertTrue(a.store()[rule['id']]['enabled'])
            with a.wake.edit_wake_monitor(self.home) as state:
                state.pop('hidden')
            a.dispatch_wake_cycle({pointer,'pad'},device_types={pointer:'Mouse','pad':'Controller'})
            a.dispatch_wake_cycle(set(),detection_failed=True)
            submit.assert_not_called()
        restored=a.imported(a.portable())
        self.assertEqual(restored[rule['id']]['deviceType'],'Mouse')
        self.assertEqual(restored[rule['id']]['targets'],[pointer])
        for old,kind in [('controller+','Controller'),('audio-','Audio Device'),('wake-none-selected','Controller')]:
            saved=dict(rule,event=old,target='a'*64,enabled=False)
            saved.pop('deviceType')
            a.access.write(a.access.ROOT/a.FILE,{rule['id']:saved})
            migrated,=a.store().values()
            self.assertEqual(migrated['deviceType'],kind)
            self.assertEqual(migrated['event'],old if old.startswith('wake') else 'device'+old[-1])
            for key in ('enabled','targets','steps','owner','target'):
                self.assertEqual(migrated[key],saved[key])

    def test_device_baseline_reclassification_disconnect_and_reconnect(self):
        a,item=self.automation_fixture()
        key='usb-'+'a'*32
        def snapshot(connected=True,kind='Mouse',instance='one'):
            return {key:dict(name='Peripheral',deviceType=kind,connected=connected,instance=instance)},set()
        for event in ('device+','device-'):
            a.manage(dict(op='save',name=event,kind='profile',event=event,deviceType='Keyboard',steps=[dict(id=item['id'])]))
        trigger=a.Triggers()
        keyboard=snapshot(kind='Keyboard')
        samples=[({}, {'usb-'}),snapshot(),keyboard,keyboard,({}, {'usb-'}),snapshot(False),keyboard,keyboard]
        with patch.object(a.wake,'device_sources',side_effect=samples),patch.object(a,'submit') as submit:
            for i in range(len(samples)):
                trigger.check(None,list(a.store().values()),100+i)
            self.assertEqual([call.args[0]['event'] for call in submit.call_args_list],['device-','device+'])
        resume=a.wake.ResumeDevices()
        with patch.object(a.wake,'device_sources',side_effect=[snapshot(),keyboard,snapshot(instance='two'),snapshot(False),snapshot()]):
            for i in range(5):
                resume.sample(None,None)
                self.assertEqual(resume.reconnected,set() if i<2 else {key})

    def test_controller_profiles_offer_disconnected_sources_and_trigger_on_edges(self):
        import wake_on_controller as wake
        a,item = self.automation_fixture()
        known = {'first':'Controller One','second':'Controller Two'}
        second = a.access.digest(ascii('second'))
        def snapshot(connected):
            return {k:dict(name=v,deviceType='Controller',connected=k in connected) for k,v in known.items()}, set()
        with patch.object(wake,'device_sources',return_value=snapshot({})):
            self.assertEqual(a.event_targets('controller+')[second],'Controller Two')
            a.manage(dict(op='save',kind='profile',event='controller+',target=second,name='Second controller',
                          steps=[dict(id=item['id'])]))
            a.manage(dict(op='save',kind='profile',event='controller+',target='',name='Any controller',
                          steps=[dict(id=item['id'])]))
        trigger = a.Triggers()
        samples = [(known,{}),(known,{'first':'Controller One'}),(known,known),(known,known)]
        with patch.object(wake,'device_sources',side_effect=[snapshot(c) for _,c in samples]),patch.object(a,'submit') as submit:
            for i in range(len(samples)):
                trigger.check(None,list(a.store().values()),100+i)
            self.assertEqual([call.args[0]['name'] for call in submit.call_args_list],
                             ['Any controller','Second controller'])

    def test_remote_app_registration_checks_revoked_owner(self):
        import automation as a
        target = dict(id='app-'+'c'*24,name='KDE App',kind='App')
        (self.custom_bin.parent/'backend').mkdir()
        (self.custom_bin.parent/'backend/automation.py').touch()
        owner = 'phone'
        self.access.write(self.access.DEVICES,{owner:{'scopes':list(a.SCOPES)}})
        with patch.object(a.manager_components,'component_enabled',return_value=True), \
                patch.object(a.pc_status,'applications',return_value=[(target,None)]):
            a.manage(dict(op='save',kind='launch',app=target['id'],name=target['name'],register=True),owner)
            key, = a.store()
            action, = self.manager.manager_actions.load_custom_actions()['actions']
            args = self.manager.manager_actions.custom_script_command(action)[1:]
            self.assertEqual(a.store()[key]['owner'],owner)
            self.access.write(self.access.DEVICES,{})
            with self.assertRaises(PermissionError):
                a.execute_registered(args)
            restored = a.imported(a.portable())
            self.access.write(self.access.ROOT/a.FILE,restored)
            self.access.write(self.access.DEVICES,{'new':{'scopes':list(a.SCOPES)}})
            item = a.manage(dict(op='list'),'new')['items'][0]
            recover = dict(op='recover',id=key,confirm=True,stamp=item['stamp'])
            with self.assertRaises(PermissionError):
                a.manage(recover,owner)
            a.manage(recover,'new')
            self.assertEqual(a.store()[key]['owner'],'new')
            self.assertFalse(a.store()[key]['enabled'])
            a.manage(dict(op='enable',id=key),'new')
            self.assertTrue(a.store()[key]['enabled'])

    def test_steam_shortcuts_deduplicate_and_kde_launch_uses_user_manager(self):
        import pc_status as pc
        from gi.repository import Gio
        from unittest.mock import Mock
        def desktop(identifier,name,command):
            app = Mock()
            app.get_id.return_value=identifier
            app.get_display_name.return_value=name
            app.get_commandline.return_value=command
            app.get_executable.return_value=command.split()[0]
            app.should_show.return_value=True
            return app
        steam = desktop('Half-Life 2.desktop','Half-Life 2','steam steam://rungameid/220')
        kde = desktop('org.kde.test.desktop','Test','/usr/bin/test')
        path = self.home/'test.desktop'
        path.touch()
        kde.get_filename.return_value=str(path)
        with patch.object(Gio.AppInfo,'get_all',return_value=[steam,kde]),patch.object(pc.shutil,'which',return_value='/usr/bin/steam'), \
                patch.object(pc,'games',return_value=[('220','Half-Life 2',self.home)]):
            entries = list(pc.applications())
            self.assertEqual(len(entries),2)
            game = next(row for row,_ in entries if row['kind']=='Game')
            app = next(row for row,_ in entries if row['kind']=='App')
            self.assertEqual(game['id'],'steam-220')
            self.assertEqual(len(game['legacyIds']),1)
            import remote_streaming
            with patch.object(remote_streaming,'session_kind',return_value='wayland'), \
                    patch.object(pc.subprocess,'run',return_value=Mock(returncode=0)) as run:
                self.assertTrue(pc.launch(app['id']))
                self.assertEqual(run.call_args.args[0][-2:],['launch',str(path)])
                self.assertIn('--user',run.call_args.args[0])
                kde.launch.assert_not_called()

            with patch.object(remote_streaming,'session_kind',return_value='game'), \
                    patch.object(pc.subprocess,'run',return_value=Mock(returncode=0)) as launch:
                self.assertTrue(pc.launch(game['legacyIds'][0]))
                command = launch.call_args.args[0]
                self.assertEqual(command[:2],['systemd-run','--user'])
                self.assertEqual(command[-2:],['open','steam://rungameid/220'])
                with self.assertRaisesRegex(ValueError,'desktop session'):
                    pc.launch(app['id'])

    def test_shared_apps_both_directions(self):
        import automation as a
        target = dict(id='steam-620',name='Portal 2',kind='Game',legacyIds=['legacy'])
        (self.custom_bin.parent/'backend').mkdir()
        (self.custom_bin.parent/'backend/automation.py').touch()
        save = dict(op='save',kind='launch',app='legacy',name='Portal 2',register=True)
        with patch.object(a.pc_status,'applications',return_value=[(target,'620')]), \
                patch('automation_config.authority',return_value=['control','custom']):
            for writer,reader in [(None,'phone'),('phone',None)]:
                a.manage(save,writer)
                catalog = a.manage({},reader)
                item, = catalog['items']
                key = item['id']
                binding = a.signature(a.store()[key])
                self.assertEqual(a.manage({'op':'version'},writer)['catalogVersion'],catalog['catalogVersion'])
                self.assertIn(key,{c['id'] for c in catalog['actions']})
                self.assertIn(key,a.choices(a.store(),reader,'routine'))
                self.assertIn(key,a.choices(a.store(),reader,'profile'))
                with self.assertRaises(ValueError):
                    a.manage(dict(save,app=target['id']),reader)
                rename = dict(op='rename',id=key,stamp=item['stamp'],name='Portal Two')
                a.manage(rename,reader)
                with self.assertRaises(ValueError):
                    a.manage(rename,writer)
                self.assertEqual(a.manage({},writer)['items'][0]['name'],'Portal Two')
                self.assertEqual(a.signature(a.store()[key]),binding)
                self.assertNotEqual(a.manage({'op':'version'},writer)['catalogVersion'],catalog['catalogVersion'])
                generated, = a.registrations(key)
                choice = next(t for t in a.manager_catalog.get_aliases()['targets'] if t['target']=='custom:'+generated)
                self.assertEqual((choice['label'],choice['appKind']),('Apps: Portal Two','Game'))
                a.manage(dict(op='remove',id=key),reader)
                self.assertFalse(a.manage({},writer)['items'])
                with self.assertRaises(PermissionError):
                    a.manage(rename,writer)
                self.assertFalse(a.store())
                with self.assertRaisesRegex(ValueError,'Refresh'):
                    a.manage(dict(save,catalogVersion=catalog['catalogVersion']),writer)
            a.manage(save)
            records=a.store()
            original, = records.values()
            records['second']=dict(original,id='second',owner='phone')
            a.access.write(a.access.ROOT/a.FILE,records)
            item, = a.manage({},'phone')['items']
            self.assertEqual(item['copies'],2)
            with self.assertRaises(ValueError):
                a.manage(dict(op='remove',id=item['id']))
            a.manage(dict(op='remove',id=item['id'],copies=2))
            self.assertFalse(a.store())

    def test_startup_check_requires_github_and_preserves_manual_checks(self):
        import manager_routes
        import manager_preferences as preferences
        import release_feed
        prefs = preferences.settings()
        with patch.object(release_feed, 'status') as status:
            for github in (False, True):
                for startup in (False, True):
                    preferences.save({**prefs, 'updateCheck':github, 'startupCheck':startup})
                    manager_routes.get_update_check(None,'')
                    status.assert_called_with(False)
                    manager_routes.get_update_check(None,'periodic=1')
                    status.assert_called_with(github)
                    manager_routes.post_update_check(None,{})
                    status.assert_called_with(github,force=True)

    def test_minimized_startup_notification(self):
        import desktop_tools
        import manager_preferences
        import manager_window
        import release_feed
        prefs = manager_preferences.settings()
        with (patch.object(manager_preferences,'settings',return_value=prefs),
              patch.object(release_feed,'status',return_value={'available':True,'latest':'2.0.0','failed':False}) as status,
              patch.object(desktop_tools,'settings',return_value={'notify':True}),
              patch.object(desktop_tools,'notify') as notify):
            prefs.update(updateCheck=True,startupCheck=False)
            manager_window._tray_update_check()
            status.assert_not_called()
            prefs['startupCheck']=True
            manager_window._tray_update_check()
            status.assert_called_once_with(True, force=True)
            notify.assert_called_once_with('Update available · 2.0.0','overview')
            status.return_value['failed']=True
            manager_window._tray_update_check()
            self.assertEqual(notify.call_count,1)

    def test_launcher_icons_use_local_rasters_only(self):
        import pc_status as pc
        from unittest.mock import Mock
        try:
            import gi
            gi.require_version('GdkPixbuf','2.0')
        except (ImportError, ValueError):
            self.skipTest('No GdkPixbuf')
        app=Mock()
        folder=self.home/'.local/share/icons/hicolor/32x32/apps'
        folder.mkdir(parents=True)
        import base64
        png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
        (folder/'demo.png').write_bytes(png)
        app.get_icon.return_value.get_names.return_value=['demo']
        self.assertTrue(pc._launcher_icon(app,False).startswith('data:image/png;base64,'))
        app.get_icon.return_value.get_names.return_value=['../demo']
        self.assertEqual(pc._launcher_icon(app,False),'')
        (folder/'steam_icon_220.png').write_bytes(png)
        self.assertTrue(pc._launcher_icon('220',True).startswith('data:image/png;base64,'))

    def test_launcher_inventory_separates_detection_and_session(self):
        import pc_status as pc
        import remote_streaming
        from unittest.mock import Mock
        process=self.home/'123'
        process.mkdir()
        (process/'exe').symlink_to('/usr/bin/test')
        app=Mock()
        app.get_executable.return_value='/usr/bin/test'
        entries=[(dict(id='app',kind='App'),app),(dict(id='steam-220',kind='Game'),'220')]
        with patch.object(pc,'PROC',self.home),patch.object(pc,'applications',return_value=entries), \
                patch.object(pc,'sample',return_value={'game':{'id':'220'}}), \
                patch.object(remote_streaming,'session_kind',return_value='game'):
            desktop,game=pc.launcher_inventory()
            self.assertTrue(desktop['desktopOnly'] and desktop['running'] and game['running'])
            (process/'exe').unlink()
            self.assertFalse(next(pc.launcher_inventory())['running'])

    def test_streaming_launch_journal_and_recovery(self):
        import automation
        with patch('automation_config.authority'), patch('automation_execution.verify'), \
                patch.object(automation.remote_layout,'journal_path',return_value=self.home), \
                patch.object(automation.remote_streaming,'active',return_value=True) as active, \
                patch.object(automation.pc_status,'launch',return_value=True) as launch:
            automation.manage({'op':'launch','app':'steam-220'})
            automation.perform({'kind':'launch','app':'saved'},0,None)
            self.assertEqual([x.args[0] for x in launch.call_args_list],['steam-220','saved'])
            active.return_value=False
            with self.assertRaisesRegex(ValueError,'recovery pending'):
                automation.launch_app('blocked')
            self.assertEqual(launch.call_count,2)

    def test_steam_unresolved_names_fallback_and_filter(self):
        import pc_status as pc
        from gi.repository import Gio
        from unittest.mock import Mock
        root = self.home/'steam_root'
        steamapps = root/'steamapps'
        steamapps.mkdir(parents=True)
        (steamapps/'common/Hollow Knight').mkdir(parents=True)
        (steamapps/'common/appid_999999').mkdir(parents=True)
        (steamapps/'common/Proton - Experimental').mkdir(parents=True)
        (steamapps/'appmanifest_123456.acf').write_text(
            '"appid" "123456"\n"name" "appid_123456"\n"installdir" "Hollow Knight"\n"StateFlags" "4"\n')
        (steamapps/'appmanifest_999999.acf').write_text(
            '"appid" "999999"\n"name" "appid_999999"\n"installdir" "appid_999999"\n"StateFlags" "4"\n')
        (steamapps/'appmanifest_1493710.acf').write_text(
            '"appid" "1493710"\n"name" "Proton Experimental"\n"installdir" "Proton - Experimental"\n"StateFlags" "4"\n')
        with patch.object(pc,'steam_roots',return_value=[root]):
            found = {app:name for app,name,_ in pc.games()}
        self.assertEqual(found,{'123456':'Hollow Knight'})
        def desktop(identifier,name,command):
            app = Mock()
            app.get_id.return_value=identifier
            app.get_display_name.return_value=name
            app.get_commandline.return_value=command
            app.get_executable.return_value=command.split()[0]
            app.should_show.return_value=True
            return app
        tf2 = desktop('tf2.desktop','appid_440','steam steam://rungameid/440')
        unknown = desktop('unknown.desktop','appid_777777','steam steam://rungameid/777777')
        with patch.object(pc,'steam_roots',return_value=[root]), \
                patch.object(pc,'shortcuts',return_value={'440':('Team Fortress 2','/usr/bin/tf2')}), \
                patch.object(Gio.AppInfo,'get_all',return_value=[tf2,unknown]), \
                patch.object(pc.shutil,'which',return_value='/usr/bin/steam'):
            apps = {row['id']:row['name'] for row,_ in pc.applications()}
        self.assertEqual(apps,{'steam-123456':'Hollow Knight','steam-440':'Team Fortress 2'})

    def test_restore_installs_only_saved_packages_and_waits_for_reboot(self):
        doc = self.backup.export_backup()
        doc['sections']['inventory'] = dict(installed=['controller-runtime','ssh'],connections=['tailscale'])
        preview = self.backup.preview_backup(doc)
        self.assertEqual(preview['requirements']['components'],['bcm-remote','input-controller','input-ssh'])
        state = {'packages':{'system-features':dict(pendingInstall=['xclip'])}}
        with patch.object(self.manager.manager_state,'response_state',return_value=state),patch.object(self.backup,'restore_backup') as restore:
            with self.assertRaisesRegex(ValueError,'Restart Bazzite'):
                self.backup.restore_prepared(doc,True)
            restore.assert_not_called()

    def test_reinstall_restores_services_and_keeps_https_private(self):
        import remote_streaming
        import service_maintenance
        backup = self.backup.export_backup()
        backup['sections']['inventory'] = dict(installed=['bcm-remote','keyboard'],connections=['https','tailscale'],
                                              provider='duckdns',httpsHost='pc.example.test')
        backup['sections']['componentState'] = {'disabled':['keyboard-shortcuts']}
        backup['sections']['streaming'] = remote_streaming.default_preferences()
        ready = dict(installed=True,pendingInstall=[],pendingRemoval=[],missing=[])
        packages = dict.fromkeys(('system-features','bcm-remote','input-keyboard'),ready)
        with patch.object(self.manager.manager_state,'response_state',return_value=dict(packages=packages)), \
                patch.object(remote_streaming,'require_capture_idle') as idle, \
                patch.object(remote_streaming,'settings',return_value={'managed':True}), \
                patch.object(service_maintenance,'unit_info',return_value=dict(active='failed',enablement='disabled')):
            result = self.backup.restore_prepared(backup,True)
            idle.assert_called_once()
            self.assertTrue(result['configureStreaming'])
            self.assertEqual(result['activate'],{'bcm-remote':True,'keyboard-shortcuts':False})
            self.assertEqual(result['connections'],['tailscale'])
            self.assertIn('Local HTTPS',' '.join(result['warnings']))
            draft = self.access.read(self.cfg/'https-setup-draft.json',{})
            self.assertEqual(set(draft),{'hostname','provider','interface','manageDns'})
            self.assertFalse(draft['manageDns'])

    def test_schedule_dst_and_missed_one_time(self):
        import time
        a,item = self.automation_fixture()
        try:
            with patch.dict('os.environ',{'TZ':'Europe/Rome'}):
                time.tzset()
                start = a.dt.datetime(2026,3,29).timestamp()
                row = dict(time='02:30',repeat='daily')
                self.assertEqual(a.dt.datetime.fromtimestamp(a.next_time(row,start)),a.dt.datetime(2026,3,30,2,30))
                start = a.dt.datetime(2026,10,25).timestamp()
                self.assertEqual(a.dt.datetime.fromtimestamp(a.next_time(row,a.next_time(row,start))).day,26)
        finally:
            time.tzset()
        future = a.dt.datetime.now()+a.dt.timedelta(days=1)
        a.manage(dict(op='save',kind='schedule',name='Test',repeat='once',time='12:00',
                      date=future.date().isoformat(),steps=[dict(id=item['id'])]))
        row, = a.store().values()
        trigger = a.Triggers()
        trigger.started = row['next']+1
        with patch.object(a,'submit') as submit:
            trigger.check(None,[row],row['next']+2)
            submit.assert_not_called()
        self.assertFalse(a.store()[row['id']]['enabled'])

    def test_one_time_trigger_claims_once_and_runs_without_gui(self):
        a,item = self.automation_fixture()
        future = a.dt.datetime.now()+a.dt.timedelta(days=1)
        a.manage(dict(op='save',kind='schedule',name='Test',repeat='once',time='12:00',
                      date=future.date().isoformat(),steps=[dict(id=item['id'])]))
        row, = a.store().values()
        trigger = a.Triggers()
        execute = a.submit
        with patch.object(a,'submit',side_effect=lambda row:execute(row,True)),patch.object(a.manager_catalog,'run_test_action') as run:
            trigger.check(None,[deepcopy(row)],row['next'])
            trigger.check(None,[deepcopy(row)],row['next'])
            run.assert_called_once()
        saved = a.store()[row['id']]
        self.assertFalse(saved['enabled'])
        self.assertEqual(saved['result'],'Completed')

    def test_profile_suppresses_duplicate_transitions(self):
        a,item = self.automation_fixture()
        a.manage(dict(op='save',kind='profile',event='audio+',name='Headset',steps=[dict(id=item['id'])]))
        trigger = a.Triggers()
        with patch.object(a,'event_targets',side_effect=[{}, {'headset':'USB'}, {'headset':'USB'}, {}, {'headset':'USB'}]),patch.object(a,'submit') as submit:
            for i in range(5):
                trigger.check(None,list(a.store().values()),100+i)
            submit.assert_called_once()

    def test_desktop_notices_without_push(self):
        import remote_push
        import desktop_tools
        worker = remote_push.Notifications()
        enabled = {'pair','files'}
        facts = dict(boot='boot',files=[])
        with patch.object(desktop_tools,'notify') as notify:
            worker.deliver_desktop(enabled,facts,10)
            self.access.write(self.access.DEVICES,{'new':{'name':'Phone'}})
            facts['files'].append(dict(id='x',state='completed',direction='received',device='new',updated=11,name='book.pdf'))
            for t in (11,12):
                worker.deliver_desktop(enabled,facts,t)
            self.assertEqual(notify.call_count,2)
            self.assertIn('Phone',notify.call_args.args[0])
            self.assertIn('book.pdf',notify.call_args.args[0])
            self.assertEqual(notify.call_args.args[1],'clipboard')

    def test_missing_action_aliases_are_assigned_once_and_collisions_are_safe(self):
        registry=self.manager.core.ALIASES
        actions={'user-volume-up':'fixture.sh','user-other':'fixture.sh',
                 'user-bcm-browser-abcd1234-abcdef':{'script':'bcm-automation.py','args':['abcd1234','a'*64]}}
        (self.cfg/'automations.json').write_text(json.dumps({'abcd1234':{'name':'Web Browser','kind':'launch'}}))
        prefs={'version':1,'overrides':{'builtin:VolumeUp':'MyVolume',
                 'builtin:BluetoothStatus':'','custom:user-other':'volume-up'},'extra':{}}
        registry.PREFERENCES.write_text(json.dumps(prefs))
        registry.sync_aliases(profiles={},actions=actions)
        saved=registry.load_preferences()
        self.assertEqual(saved['overrides']['builtin:VolumeUp'],'MyVolume')
        self.assertEqual(saved['overrides']['builtin:BluetoothStatus'],'')
        self.assertEqual(saved['overrides']['custom:user-volume-up'],'volume-up-2')
        self.assertEqual(saved['overrides']['builtin:DisplayStatus'],'display-status')
        self.assertEqual(saved['overrides']['custom:user-bcm-browser-abcd1234-abcdef'],'launch-web-browser')
        self.assertTrue((registry.BIN/'volume-up-2').is_symlink())
        before=registry.PREFERENCES.read_bytes()
        registry.sync_aliases(profiles={},actions=actions)
        self.assertEqual(registry.PREFERENCES.read_bytes(),before)
        self.assertEqual(registry._registry({},actions)[1]['volume-up-2'],'custom:user-volume-up')

    def test_non_steam_shortcut_and_custom_artwork(self):
        import base64
        import struct
        import zlib
        import pc_status as pc
        root=self.home/'steam'
        cfg=root/'userdata/12/config'
        grid=cfg/'grid'
        grid.mkdir(parents=True)
        app='3140848474'
        def field(key,value):
            return b'\x01'+key.encode()+b'\0'+value.encode()+b'\0'
        raw=(b'\0shortcuts\0\x000\0\x02appid\0'+int(app).to_bytes(4,'little')+
             field('AppName','Fixture emulator')+field('Exe','/usr/bin/emulator')+b'\x08\x08\x08')
        (cfg/'shortcuts.vdf').write_bytes(raw)
        def chunk(name,data):
            return struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data))
        png=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',200,100,8,2,0,0,0))+
             chunk(b'IDAT',zlib.compress((b'\0'+bytes(600))*100))+chunk(b'IEND',b''))
        (grid/(app+'.png')).write_bytes(png)
        with patch.object(pc,'steam_roots',return_value=[root]):
            self.assertEqual(pc.shortcuts()[app],('Fixture emulator','/usr/bin/emulator'))
            self.assertEqual(pc.artwork(app),'data:image/png;base64,'+base64.b64encode(png).decode())
            (grid/(app+'.png')).unlink()
            (grid/(app+'.png')).symlink_to(self.home/'unrelated.png')
            (self.home/'unrelated.png').write_bytes(png)
            self.assertEqual(pc.artwork(app),'')
            folder=root/'appcache/librarycache'/app/('a'*40)
            folder.mkdir(parents=True)
            (folder/'library_capsule.JPEG').write_bytes(png)
            self.assertEqual(pc.artwork(app),'data:image/png;base64,'+base64.b64encode(png).decode())
            self.assertEqual(pc.artwork('314084847'),'')
            (folder/'library_capsule.JPEG').unlink()
            (grid/(str((int(app)<<32)|0x02000000)+'p.png')).write_bytes(png)
            self.assertTrue(pc.artwork(app).startswith('data:image/png'))

    def test_game_mode_window_evidence_with_runtime_container(self):
        import pc_status as pc
        import remote_streaming as capture
        folder=self.home/'game'
        folder.mkdir()
        proc=self.home/'42'
        proc.mkdir()
        exe=self.home/'runtime'/'different-binary'
        exe.parent.mkdir()
        exe.touch()
        (proc/'exe').symlink_to(exe)
        (proc/'stat').write_text('42 (game) S '+'0 '*20)
        props='GAMESCOPE_FOCUSABLE_APPS(CARDINAL) = 769, 42\nGAMESCOPE_FOCUSED_APP_GFX(CARDINAL) = 769'
        with patch.object(pc,'PROC',self.home),patch.object(pc,'games',return_value=[('42','Game',folder)]), \
             patch.object(pc,'tracked',return_value={'42':{'42'}}),patch.object(pc,'steam_roots',return_value=[]), \
             patch.object(capture,'game_display',return_value=self.home/'gamescope-0'), \
             patch.object(capture,'session_kind',return_value='game'), \
             patch.object(capture,'composition_target',return_value=({'display':':9'},'0')), \
             patch.object(capture,'successful',return_value=props) as query:
            self.assertEqual(pc.playing(False)['id'],'42')
            (proc/'exe').unlink()
            (proc/'comm').write_text('CrashRacing.exe')
            self.assertEqual(pc.playing(False)['id'],'42')
            (proc/'exe').symlink_to(exe)
            query.return_value='GAMESCOPE_FOCUSABLE_APPS(CARDINAL) = 769'
            self.assertIsNone(pc.playing(False))
            query.return_value=props
            with patch.object(pc,'tracked',return_value={}):
                self.assertIsNone(pc.playing(False))
            for name in ('runtime-launcher','firefox','vlc','steamwebhelper'):
                (proc/'exe').unlink()
                (folder/name).touch()
                (proc/'exe').symlink_to(folder/name)
                self.assertIsNone(pc.playing(False))

    def test_launcher_service_requires_live_process_and_catalog(self):
        import pc_status as pc
        key='app-'+'a'*24
        unit=self.home/'fs/cgroup/user.slice'/f'user-{os.getuid()}.slice/user@{os.getuid()}.service/app.slice'/f'bcm-launch-{key}-1234567890abcdef.service'
        unit.mkdir(parents=True)
        (unit/'cgroup.procs').write_text('123')
        pid=self.home/'123'
        pid.mkdir()
        target=self.home/'puzzle'
        target.touch(mode=0o755)
        (pid/'exe').symlink_to(target)
        from unittest.mock import Mock
        item=Mock()
        item.get_categories.return_value='AudioVideo;'
        item.get_executable.return_value=str(target)
        item.get_display_name.return_value='Puzzle'
        (pid/'stat').write_text('123 (App) S '+'0 '*20)
        with patch('remote_streaming.session_kind',return_value='wayland'), \
                patch.object(pc,'SYS',self.home),patch.object(pc,'PROC',self.home), \
                patch.object(pc,'applications',return_value=[({'kind':'App','id':key,'name':'Puzzle'},item)]), \
                patch.object(pc,'_launcher_icon',return_value='icon'):
            self.assertIsNone(pc.launched_app())
            item.get_categories.return_value='Game;LogicGame;'
            game = pc.launched_app()
            self.assertEqual(game['name'],'Puzzle')
            with patch.object(pc,'games',return_value=[]),patch.object(pc,'tracked',return_value={'42':{'123'}}), \
                    patch.object(pc,'shortcuts',return_value={'42':('Puzzle',str(target))}), \
                    patch.object(pc,'steam_roots',return_value=[]),patch.object(pc,'game_mode_apps',return_value=({'42'},'42')):
                self.assertEqual(pc.playing(False)['name'],'Puzzle')
                with patch.object(pc,'shortcuts',return_value={'3140848474':('Puzzle',str(target))}), \
                        patch.object(pc,'_launcher_icon',return_value='art') as icon:
                    self.assertEqual(pc.artwork('3140848474'),'art')
                    icon.assert_called_once_with(item,False)
                with patch.object(pc,'applications',return_value=[]):
                    self.assertEqual(pc.playing(False)['name'],'Puzzle')
                with patch.object(pc,'game_mode_apps',return_value=(set(),None)), \
                        patch.object(pc,'applications',return_value=[]):
                    self.assertIsNone(pc.playing(False))
                item.get_categories.return_value='WebBrowser;'
                self.assertIsNone(pc.playing(False))
                item.get_categories.return_value='Game;'
            with patch.object(pc.bcm_paths,'runtime_dir',return_value=self.home),patch.object(pc,'playing',return_value=None):
                self.assertEqual(pc.sample(False,True,include_apps=True)['game']['id'],key)
                self.assertIsNone(pc.sample(False,True)['game'])
            (pid/'stat').unlink()
            self.assertIsNone(pc.launched_app())

    def test_native_steam_remapped_image_requires_matching_inode_and_app_id(self):
        import pc_status as pc
        game = self.home/'library'
        game.mkdir()
        (game/'puzzle').touch()
        mounted = self.home/'puzzle'
        mounted.hardlink_to(game/'puzzle')
        proc = self.home/'51'
        proc.mkdir()
        (proc/'exe').symlink_to(mounted)
        (proc/'stat').write_text('51 (puzzle) S '+'0 '*20)
        (proc/'environ').write_bytes(b'SteamAppId=42\0')
        with (patch.object(pc,'PROC',self.home),patch.object(pc,'tracked',return_value={}),
              patch.object(pc,'games',side_effect=lambda ids:[('42','Puzzle',game)] if '42' in ids else []),
              patch.object(pc,'steam_roots',return_value=[self.home]),
              patch.object(pc,'game_mode_apps',return_value=(set(),None))):
            self.assertEqual(pc.playing(False)['id'],'42')
            (proc/'environ').write_bytes(b'')
            self.assertIsNone(pc.playing(False))
            (proc/'environ').write_bytes(b'SteamAppId=42\0')
            mounted.unlink()
            mounted.touch()
            self.assertIsNone(pc.playing(False))

    def test_isolated_steam_process_verification(self):
        import pc_status as pc
        import remote_streaming as capture
        folder = self.home/'library'
        folder.mkdir()
        tracked = {'1055540': {'11', '12'}, '1237970': {'13'}}
        for pid, binary in [('11', 'Native.x86_64'), ('12', 'Launcher.exe'), ('13', 'Game.exe')]:
            proc = self.home/pid
            proc.mkdir()
            image = folder/binary if pid == '11' else self.home/'wine64-preloader'
            image.touch()
            (proc/'exe').symlink_to(image)
            (proc/'stat').write_text(f'{pid} ({binary}) S '+'0 '*18+'100')
            (proc/'cmdline').write_bytes(binary.encode()+b'\0')
            (proc/'maps').write_text(f'123-234 r-xp 0 00:00 0 {folder}/{binary}\n')
        catalog = [('1055540', 'Native Game', folder), ('1237970', 'Windows Game', folder)]
        with patch.object(pc, 'PROC', self.home), patch.object(pc, 'tracked', return_value=tracked), \
                patch.object(pc, 'games', return_value=catalog), patch.object(pc, 'steam_roots', return_value=[]), \
                patch.object(pc, '_probe_cache', None), patch.object(capture, 'game_display', return_value=None), \
                patch.object(pc.bcm_paths, 'runtime_dir', return_value=self.home), \
                patch.object(pc, 'artwork', return_value='data:image/jpeg;base64,QQ=='):
            proofs = []
            pc.playing(False, _proofs=proofs)
            self.assertEqual({row[1] for row in proofs}, {'11', '13'})
            resolve = Path.resolve
            def isolated(path, *args, **kwargs):
                if path.name == 'exe':
                    raise PermissionError
                return resolve(path, *args, **kwargs)
            with patch.object(Path, 'resolve', isolated), patch.object(Path, 'readlink', side_effect=PermissionError), \
                    patch.object(pc.subprocess, 'run') as run:
                run.return_value.stdout = json.dumps(proofs)
                self.assertEqual(pc.playing(False), {'ambiguous': True})
                tracked.pop('1237970')
                game = pc.sample(False, True)['game']
                self.assertEqual(game['name'], 'Native Game')
                self.assertTrue(game['artKey'])
                self.assertEqual(pc.playing(False)['id'], '1055540')
                self.assertEqual(run.call_count, 2)
                self.assertEqual(run.call_args.args[0][-1], '--verify-games')
                (self.home/'11/stat').write_text('11 (Native.x86_64) S '+'0 '*18+'200')
                self.assertIsNone(pc.playing(False))
                tracked['1055540'].remove('11')
                self.assertIsNone(pc.playing(False))
                tracked['1237970'] = {'13'}
                run.side_effect = PermissionError
                self.assertIsNone(pc.playing(False))
                run.side_effect = None
                self.assertEqual(pc.playing(False)['id'], '1237970')
                tracked.clear()
                run.reset_mock()
                self.assertIsNone(pc.playing(False))
                run.assert_not_called()

    def test_game_identity_and_sample_reuse(self):
        import pc_status as pc
        game = self.home/'library'
        game.mkdir()
        (game/'app').touch()
        pid = self.home/'5'
        pid.mkdir()
        (pid/'exe').symlink_to(game/'app')
        (pid/'stat').write_text('5 (game) S '+'0 '*20)
        (pid/'environ').write_bytes(b'SteamAppId=42\0')
        with patch.object(pc,'PROC',self.home),patch.object(pc,'games',return_value=[('42','Game',game)]), \
                patch.object(pc,'tracked',return_value={'42':{'5'}}),patch.object(pc,'artwork',return_value=None):
            self.assertEqual(pc.playing()['name'],'Game')
            (pid/'environ').write_bytes(b'')
            self.assertEqual(pc.playing(False)['id'],'42')
            (pid/'environ').write_bytes(b'SteamAppId=42\0')
            with patch.object(pc,'tracked',return_value={}),patch.object(pc,'steam_roots',return_value=[self.home]):
                self.assertEqual(pc.playing()['id'],'42')
            self.assertEqual(pc.steam_id(str((3140848474<<32)|0x02000000)),'3140848474')
            self.assertEqual(pc.steam_id('-1154118822'),'3140848474')

            wine = self.home/'wine64-preloader'
            wine.touch()
            (pid/'exe').unlink()
            (pid/'exe').symlink_to(wine)
            (pid/'cmdline').write_bytes(b'wine64\0Z:\\Games\\Game.exe\0')
            (pid/'maps').write_text(f'123-234 r-xp 0 00:00 0 {game}/Game.exe\n')
            self.assertEqual(pc.playing()['id'],'42')
            (pid/'maps').unlink()
            with patch.object(pc,'game_mode_apps',return_value=({'42'},'42')):
                self.assertEqual(pc.playing(False)['id'],'42')
            with patch.object(pc,'games',return_value=[('42','Crash Racing',game)]):
                for binary in ('CrashRacing.exe','CrashReportClient.exe','crashpad_handler.exe'):
                    (pid/'cmdline').write_bytes(binary.encode()+b'\0')
                    (pid/'maps').write_text(f'123-234 r-xp 0 00:00 0 {game}/{binary}\n')
                    self.assertEqual(bool(pc.playing(False)),binary=='CrashRacing.exe')
            (pid/'cmdline').write_bytes(b'helper.exe\0')
            self.assertIsNone(pc.playing())
            (pid/'environ').unlink()
            self.assertIsNone(pc.playing())
        with patch.object(pc.bcm_paths,'runtime_dir',return_value=self.home),patch.object(pc,'hardware',return_value=([],[])) as read:
            pc.sample(False)
            read.assert_not_called()
            pc.sample()
            pc.sample()
            read.assert_called_once()
        with patch.object(pc,'applications',return_value=[]):
            with self.assertRaises(ValueError):
                pc.launch('/bin/false')


if __name__ == '__main__':
    unittest.main()
