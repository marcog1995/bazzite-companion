"""Protect the 1.5.0 decisions listed in AGENTS.md from an accidental return to the old layout."""
import json
import re
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT/'sources'
sys.path[:0] = [str(ROOT), str(SOURCES)]
import build_release
import manager_fixture
import release_manager
import remote_access


class ProjectRuleTests(unittest.TestCase):
    def test_collaboration_instructions_fit_and_resolve(self):
        instructions = ROOT / 'AGENTS.md'
        if not instructions.exists() and not (ROOT / '.agents').exists():
            return  # Stable omits collaboration materials.
        self.assertLess(instructions.stat().st_size, 24000)
        links = re.findall(r'\]\((\.agents/[^)#]+)', instructions.read_text(encoding='utf-8'))
        for name in ('devices', 'desktop', 'interfaces', 'installation', 'remote',
                     'streaming', 'parity', 'verification', 'rules/bcm-experimental'):
            self.assertIn(f'.agents/{name}.md', links)
        for link in links:
            self.assertTrue((ROOT / link).read_text(encoding='utf-8').strip(), link)

    def test_sudo_rules_require_exact_passwordless_command(self):
        import sudo_policy
        command = '/usr/bin/systemctl suspend'
        for who in ('root','ALL : ALL'):
            rule = f'    ({who}) NOPASSWD: /bin/true,\n        {command}, PASSWD: /bin/false'
            self.assertTrue(sudo_policy.allows(rule,command))
            self.assertFalse(sudo_policy.allows(rule,'/bin/false'))
            self.assertFalse(sudo_policy.allows(rule,command+' now'))
        for line in ('(ALL) ALL','(guest) NOPASSWD: ALL','(root) PASSWD: '+command):
            self.assertFalse(sudo_policy.allows('    '+line,command))

    def test_source_icon_cache_and_fresh_release_render(self):
        from remote import build
        from unittest.mock import patch
        png = b'\x89PNG\r\n\x1a\nIEND\xaeB`\x82'
        with tempfile.TemporaryDirectory() as work, patch.object(build.subprocess,'check_output',return_value=png) as render:
            with patch.object(build,'source_icon_cache',Path(work)):
                for _ in range(2):
                    self.assertEqual(build.icon(48),png)
                self.assertEqual(render.call_count,1)
                build.icon(32)
            build.icon(48)
            self.assertEqual(render.call_count,3)

    def test_manager_page_stays_split(self):
        self.assertFalse((SOURCES/'ui.html').exists(), 'Edit sources/ui/ instead. ui_build.py joins the files.')
        for path in (SOURCES/'ui').rglob('*'):
            if path.suffix in ('.js', '.css', '.html'):
                with self.subTest(path=path.name):
                    self.assertLess(len(path.read_text(encoding='utf-8').splitlines()), 700, 'Split this file.')

    def test_manager_backend_stays_split(self):
        self.assertLess(len((SOURCES/'manager.py').read_text(encoding='utf-8').splitlines()), 400,
                        'Add the function to the manager_* module that owns the feature.')

    def test_pairing_registry_and_unencrypted_confirmation(self):
        self.assertEqual(set(remote_access.SENSITIVE_SCOPES),
                         {'clipboard', 'custom', 'streaming', 'file-transfer', 'remote-input', 'remote-mic', 'steam-view','steam-downloads','steam-install','steam-uninstall'})
        script = (SOURCES/'ui/scripts/remote_devices.js').read_text(encoding='utf-8')
        page = (SOURCES/'ui/pages/remote.html').read_text()
        self.assertCountEqual(re.findall(r'data-scope="([a-z-]+)"',page), remote_access.PAIR_SCOPES)
        warnings = script.split('const UNENCRYPTED_CONFIRMATIONS={')[1].split('};')[0]
        self.assertCountEqual(re.findall(r"^ *'?([a-z-]+)'?:",warnings,re.M), set(remote_access.SENSITIVE_SCOPES)-{'remote-mic'})
        self.assertIn("'remote-mic':!pairOverHttp()",script)
        self.assertNotIn('checked',page.split('data-scope="remote-mic"')[1].split('>')[0])

    def test_keyboard_service_does_not_run_as_root(self):
        unit = (SOURCES/'bcm-components/bcm-toolkit/services/bcm-keyboard-hotkeys.service.in').read_text(encoding='utf-8')
        self.assertIn('User=@USERNAME@', unit)
        self.assertIn('SupplementaryGroups=input', unit)

    def test_default_shortcuts_parity_and_audio_cycle_hold(self):
        ctrl_dir = SOURCES/'bcm-components/bcm-controller-shortcuts/src'
        steam = json.loads((ctrl_dir/'steam.json').read_text(encoding='utf-8'))
        generic = json.loads((ctrl_dir/'generic.json').read_text(encoding='utf-8'))
        portable = json.loads((ROOT/'profiles/controller-defaults.json').read_text(encoding='utf-8'))

        for label, rows in (
            ('steam', steam['bindings']),
            *((kind, generic['profiles'][kind]) for kind in ('dualsense', 'dualshock4', 'xbox')),
            *((f'portable:{kind}', portable['data'][kind]) for kind in ('steam', 'dualsense', 'dualshock4', 'xbox')),
        ):
            audio = [row for row in rows if row.get('action') == 'target:builtin:AudioCycle']
            self.assertTrue(audio, label)
            for row in audio:
                self.assertEqual(row['hold_ms'], 500, label)

        config_hotkeys = json.loads((SOURCES/'bcm-components/bcm-toolkit/config/hotkeys.json').read_text(encoding='utf-8'))
        listener_defaults = runpy.run_path(str(SOURCES/'bcm-components/bcm-toolkit/listeners/keyboard_hotkeys.py'))['DEFAULT_BINDINGS']

        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            archive = build_release.build_pyz(build_release.current_version(), directory)
            payload = directory / 'payload'
            release_manager.extract_payload(archive, payload)
            manager = manager_fixture.load_manager(payload)
            core = manager.core
            self.assertEqual(config_hotkeys['bindings'], core.HOTKEY_DEFAULT['bindings'])
            self.assertEqual(listener_defaults, core.HOTKEY_DEFAULT['bindings'])

            expected_actions = {
                row['action'] for row in steam['bindings']
                if row['action'] not in ('target:builtin:ClipboardCopy', 'target:builtin:ClipboardPaste')
            }
            keyboard_actions = {row['action'] for row in config_hotkeys['bindings']}
            self.assertEqual(keyboard_actions, expected_actions)

            combos = [(row['key'], frozenset(row['modifiers'])) for row in config_hotkeys['bindings']]
            self.assertEqual(len(combos), len(set(combos)))

            aliases = {'target:builtin:' + name for name in core.ALIASES.DEFAULT_BUILTIN_ALIASES}
            manager.manager_keyboard.validate_hotkeys(config_hotkeys, aliases=aliases, custom_actions={}, screen_profiles={})


if __name__ == '__main__':
    unittest.main()
