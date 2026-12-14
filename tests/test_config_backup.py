"""Full configuration backup/restore and sanitized support bundle regressions."""
from contextlib import ExitStack
from copy import deepcopy
import importlib
import json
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
            (bcm, {'HOME': self.home, 'CONF': self.cfg, 'UNIVERSAL_CONF': self.cfg / 'controllers',
                   'BIN': self.bin_dir, 'CUSTOM_BIN': self.custom_bin,
                   'PREFERRED_CONTROLLER_FILE': self.cfg / 'preferences.json'}),
            (bcm.ALIASES, {'HOME': self.home, 'CONF': self.cfg, 'BIN': self.bin_dir,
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
        stack.enter_context(patch.object(bcm.release_manager, 'runtime_dir', return_value=self.home))
        stack.enter_context(patch.object(bcm, '_fresh_status', return_value='inactive'))
        stack.enter_context(patch.object(bcm, 'status', return_value='inactive'))
        stack.enter_context(patch.object(bcm, 'detect_displays', return_value={'displays': []}))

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
        bcm.register_custom_action('demo', 'demo.sh', ['--flag'], 'custom')
        bcm.set_preferred_controller('dualsense')
        bcm.save_action_favorites({'audio-0123456789ab': ''})
        self.component_state.set_enabled('remote-input', False, self.home)
        screens = bcm.get_screens()['doc']
        screens['profiles']['Couch'] = {
            'description': 'Living room',
            'outputs': {'DP-1': {'enabled': True, 'mode': '1920x1080@60', 'position': '0,0', 'scale': 1}},
        }
        bcm.save_screens(screens)

        exported = self.backup.export_backup(bcm)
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
        bcm.set_preferred_controller('xbox')
        bcm.save_action_favorites({})
        self.component_state.set_enabled('remote-input', True, self.home)
        screens['profiles'].pop('Couch')
        bcm.save_screens(screens)

        preview = self.backup.preview_backup(bcm, exported)
        self.assertTrue(preview['ok'])
        self.assertEqual(preview['warnings'], [])
        self.assertEqual(preview['counts']['customActions'], 1)

        with self.assertRaisesRegex(ValueError, 'Confirm'):
            self.backup.restore_backup(bcm, exported, confirmed=False)

        restored = self.backup.restore_backup(bcm, exported, confirmed=True)
        self.assertIn('displays', restored['sections'])
        self.assertIn('Couch', bcm.get_screens()['doc']['profiles'])
        self.assertEqual(bcm.preferred_controller(), 'dualsense')
        self.assertEqual(bcm.action_favorites(), {'audio-0123456789ab': ''})
        self.assertEqual(self.component_state.read(self.home)['disabled'], ['remote-input'])

    def test_preview_warns_on_missing_custom_script_and_rejects_sensitive_sections(self):
        bcm = self.manager
        script = self.custom_bin / 'missing-later.sh'
        script.write_text('#!/bin/sh\necho ok\n', encoding='utf-8')
        script.chmod(0o755)
        bcm.register_custom_action('later', 'missing-later.sh', [], 'custom')
        exported = self.backup.export_backup(bcm)
        script.unlink()

        preview = self.backup.preview_backup(bcm, exported)
        self.assertEqual(preview['counts']['customActions'], 0)
        self.assertEqual(preview['skippedCustomActions'], {'user-later': 'missing-later.sh'})
        self.assertTrue(any('missing-later.sh' in warning for warning in preview['warnings']))

        bad = deepcopy(exported)
        bad['sections']['devices'] = {}
        with self.assertRaisesRegex(ValueError, 'sensitive'):
            self.backup.preview_backup(bcm, bad)

    def test_restore_rolls_back_all_files_on_mid_transaction_error(self):
        bcm = self.manager
        bcm.set_preferred_controller('steam')
        bcm.save_action_favorites({'audio-abcdef012345': ''})
        original_screens = bcm.get_screens()['doc']
        original_favorites = bcm.action_favorites()

        candidate = self.backup.export_backup(bcm)
        candidate['sections']['displays']['profiles']['RollbackTest'] = {
            'description': 'Should be rolled back',
            'outputs': {'DP-1': {'enabled': True, 'mode': '1920x1080@60', 'position': '0,0', 'scale': 1}},
        }
        candidate['sections']['controllers']['preferredController'] = 'xbox'
        candidate['sections']['favorites'] = {'audio-0123456789ab': ''}

        with patch.object(bcm, 'save_hotkeys', side_effect=OSError('Simulated disk failure')):
            with self.assertRaises(OSError):
                self.backup.restore_backup(bcm, candidate, confirmed=True)

        self.assertEqual(bcm.get_screens()['doc'], original_screens)
        self.assertEqual(bcm.preferred_controller(), 'steam')
        self.assertEqual(bcm.action_favorites(), original_favorites)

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
        sanitized = bcm.sanitize_diagnostic_text(raw, home=self.home)
        for leak in ('SecretTokenValue', 'SecretWsTokenValue', 'eyJjb2Rl', '0123456789abcdef',
                     'abcd1234efgh5678', 'MIIEvQIBADAN', str(self.home)):
            self.assertNotIn(leak, sanitized)
        self.assertIn('$HOME/secret.txt', sanitized)
        self.assertIn('[REDACTED PRIVATE KEY]', sanitized)

        with patch.object(bcm, 'diagnose', return_value={'output': '=== System ===\n' + raw}), \
             patch.object(bcm, 'script_check', return_value={'code': 0, 'output': 'token=my-secret-value-999'}):
            bundle = bcm.support_bundle()
        self.assertTrue(bundle['filename'].startswith('bazzite-companion-diagnostics-'))
        self.assertNotIn('my-secret-value-999', bundle['content'])
        self.assertNotIn('SecretTokenValue', bundle['content'])
        self.assertNotIn(str(self.home), bundle['content'])


if __name__ == '__main__':
    unittest.main()
