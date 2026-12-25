"""Desktop settings, service pause and packaged manual regressions."""
from contextlib import nullcontext
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile
import json
import sys
import tempfile

import build_release
import ui_build
from guide_build import render

sys.path.insert(0,str(build_release.SRC_DIR))
import bcm_paths
import manager_preferences as preferences
import service_maintenance as services


class ManagerSettingsTests(TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path,'home',return_value=self.home))

    def test_theme_and_window_preferences_are_independent_and_persistent(self):
        self.assertEqual(preferences.settings(),{'theme':'system','startMaximized':True,
                                                  'updateCheck':True})
        # Pages from earlier releases send only the first two fields.
        preferences.save({'theme':'dark','startMaximized':False})
        selected = {'theme':'dark','startMaximized':False,'updateCheck':True}
        self.assertEqual(preferences.settings(),selected)
        self.assertFalse((bcm_paths.config_dir()/'remote-settings.json').exists())
        with self.assertRaises(ValueError):
            preferences.save({'theme':'other','startMaximized':False})
        for invalid in ({'updateCheck':1},{'updateCheck':'yes'}):
            with self.assertRaises(ValueError):
                preferences.save({**selected,**invalid})
        self.assertEqual(preferences.settings(),selected)
        self.assertEqual(preferences.window_size(400,300),((400,300),(400,300)))
        self.assertEqual(preferences.window_size(1920,1080),((860,600),(1320,860)))

    def test_remote_guided_setup_persists_only_valid_choices(self):
        defaults = preferences.remote_setup()
        selected = {**defaults, 'connection':'https', 'streaming':'requested',
                    'pairingSkipped':True, 'remindAfter':1700000000}
        preferences.save_remote_setup(selected)
        path = bcm_paths.config_dir()/'remote-guided-setup.json'
        self.assertEqual(preferences.remote_setup(), selected)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        for invalid in ({**selected, 'token':'secret'}, {**selected, 'connection':'public'},
                        {**selected, 'pairingSkipped':1}, {**selected, 'remindAfter':-1}):
            with self.assertRaises(ValueError):
                preferences.save_remote_setup(invalid)
        self.assertEqual(preferences.remote_setup(), selected)
        self.assertFalse((bcm_paths.config_dir()/'remote-settings.json').exists())

    def test_kde_startup_registration_and_session_gate(self):
        import desktop_tools
        import release_manager
        app=self.home/'Manager.pyz'
        app.touch()
        with patch.object(release_manager,'APP_FILE',app), patch.object(desktop_tools.subprocess,'run') as command:
            desktop_tools.startup(True,self.home)
            entry=self.home/'.config/autostart'/release_manager.DESKTOP_FILE.name
            self.assertIn('OnlyShowIn=KDE;',entry.read_text())
            self.assertIn('--login',entry.read_text())
            desktop_tools.startup(True,self.home)
            command.assert_called_once()
            desktop_tools.startup(False,self.home)
            self.assertFalse(entry.exists())
        self.assertTrue(desktop_tools.validate({})['minimized'])
        self.assertFalse(desktop_tools.validate({'minimized':False})['minimized'])
        self.assertTrue(desktop_tools.validate({})['compactTray'])
        self.assertFalse(desktop_tools.validate({'compactTray':False})['compactTray'])
        for desktop,phase,expected in [('KDE','opening','7'),('KDE','active','7'),
                                       ('gamescope','active',None),('KDE','closing',None)]:
            with patch.object(desktop_tools.subprocess,'check_output',side_effect=[
                    '7\n',f'Desktop={desktop}\nType=wayland\nRemote=no\nState={phase}\nActive=yes\n']):
                self.assertEqual(desktop_tools.plasma_session(),expected)

    def test_service_pause_preserves_config_and_reactivation_requires_owned_unit(self):
        unit = bcm_paths.REMOTE_UNIT
        after = {'canToggle':True,'active':'inactive','enablement':'disabled'}
        live = {'canToggle':True,'active':'active','enablement':'enabled'}
        import remote_streaming
        import file_transfer
        import release_manager
        with (patch.object(services,'unit_info',side_effect=[live,after,after,live]),
              patch.object(services,'call') as command,
              patch.object(release_manager,'installation_lock',side_effect=nullcontext),
              patch.object(file_transfer,'maintenance_gate',return_value=nullcontext()),
              patch.object(remote_streaming,'stop_and_restore') as recover):
            command.return_value.returncode=0
            services.set_enabled(unit,False,self.home)
            recover.assert_called_once_with()
            self.assertTrue(services.remote_paused(self.home))
            services.set_enabled(unit,True,self.home)
            self.assertFalse(services.remote_paused(self.home))
        with self.assertRaises(ValueError):
            services.set_enabled('NetworkManager.service',False,self.home)

    def test_managed_unit_templates_require_the_expected_executable(self):
        templates = Path(__file__).resolve().parents[1]/'sources/bcm-components'
        seen=set()
        for source in templates.glob('*/services/*service*'):
            target=self.home/source.name.removesuffix('.in')
            data=source.read_text().replace('@USERNAME@','fixture_user')
            target.write_text(data)
            self.assertTrue(bcm_paths.owns_unit(target),target.name)
            target.write_text(data+'\nExecStart=/usr/bin/true\n')
            self.assertFalse(bcm_paths.owns_unit(target))
            seen.add(target.name)
        self.assertEqual(seen,{bcm_paths.KEYBOARD_UNIT,bcm_paths.YDOTOOL_UNIT,
                               bcm_paths.STEAM_UNIT,bcm_paths.GAMEPAD_UNIT})

    def test_manual_renders_safe_html_and_points_to_internal_topics(self):
        source = """# Test manual

## Save files

[Remote guide](remote.md#privacy)
[Unsafe](javascript:alert)
<script>raw</script>

| Feature | Use |
| --- | --- |
| Transfer | Send files safely |

```bash
printf '<input>'
```
"""
        result = render(source,'documentation/desktop.md',
                        {'documentation/desktop.md':'desktop','documentation/remote.md':'remote'})
        self.assertIn('data-guide="remote" data-anchor="privacy"',result['html'])
        self.assertIn('<thead>',result['html'])
        self.assertIn('&lt;input&gt;',result['html'])
        self.assertNotIn('href="javascript:',result['html'])
        self.assertNotIn('<script>',result['html'])

    def test_run_actions_rename_preserves_navigation_routes_and_docs(self):
        root = Path(__file__).resolve().parents[1]
        legacy_plural = 'Actions' + ' Test'
        legacy_singular = 'Action' + ' Test'
        html = ui_build.assemble()
        self.assertIn("{id:'steam',title:'Run Actions'", html)
        self.assertIn('<div class="tab-panel" id="steam"', html)
        self.assertIn('<h2>Actions</h2>', html)
        self.assertNotIn('<h2>Run Actions</h2>', html)
        self.assertIn('id="sleepTimerPanel"', html)
        self.assertIn('id="actionTestCategory"', html)
        self.assertIn('id="actionTestCommand"', html)
        self.assertNotIn(legacy_plural, html)
        self.assertNotIn(legacy_singular, html)
        manager = '\n'.join(path.read_text(encoding='utf-8') for path in sorted((root/'sources').glob('manager*.py')))
        self.assertIn("'/api/actions-test': ", manager)
        self.assertNotIn(legacy_plural, manager)
        self.assertNotIn(legacy_singular, manager)
        for path in (root/'documentation').glob('*.md'):
            text = path.read_text(encoding='utf-8')
            self.assertNotIn(legacy_plural, text, path.name)
            self.assertNotIn(legacy_singular, text, path.name)
        self.assertIn('Run Actions', (root/'documentation/desktop.md').read_text(encoding='utf-8'))
        self.assertIn('Run Actions', (root/'documentation/custom_actions.md').read_text(encoding='utf-8'))

    def test_phase_three_manager_panels_use_compact_workflows(self):
        html = ui_build.assemble()
        for marker in (
            "{id:'controller-devices',title:'Devices'",
            "{id:'controller-wake',title:'Wake on Controller'",
            "{id:'controller-mappings',title:'Controller Mappings'",
            'id="wakeAdvanced"',
            'id="controllerMappings"',
            'class="controller-mapping-tools"',
            'Controller (used for editing mappings)',
            'Preferred Controller (default in Decky and quick selection)',
            'id="actionRunPanel"',
            '<h3>Run an Action</h3>',
            'id="actionCommandDetails"',
            'Run Registered Command',
            'id="customRegisteredPanel"',
            'id="customMethodSelector"',
            'data-custom-method="import"',
            'data-custom-method="variant"',
            'data-custom-method="register"',
            'id="customActionName"',
            'id="aliasSearch"',
            'id="referencePreviewSelector"',
            'data-krecord',
            'Record Shortcut',
        ):
            self.assertIn(marker, html)
        for obsolete in ('Test an operation', 'Test a complete command',
                         'Import a script from your computer', 'Add an action variant',
                         'Register an imported executable', 'Run a custom action remotely'):
            self.assertNotIn(obsolete, html)
        self.assertEqual(html.count('class="mini-note classification-note"'), 1)
        self.assertEqual(html.count('id="customActionName"'), 1)
        self.assertIn('<button class="btn primary" id="actionTestExecute"', html)
        self.assertIn('<details class="details-card" id="actionCommandDetails">', html)
        self.assertNotIn('id="importCustom"', html)
        self.assertNotIn('id="registerCustom"', html)
        self.assertNotIn('id="registerVariant"', html)

    def test_pyz_contains_versioned_manual_without_collaboration_docs(self):
        archive = build_release.build_pyz(build_release.current_version(),self.home)
        with ZipFile(archive) as release:
            manual = json.loads(release.read('guides.json'))
        self.assertEqual(manual['version'],build_release.current_version())
        self.assertEqual(len(manual['guides']),len(build_release.RELEASE_DOCS)+2)
        self.assertNotIn('PLAN',manual['guides'])
        self.assertIn('docs-remote',manual['guides'])
