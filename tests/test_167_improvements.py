"""Targeted regression tests for 1.6.7-experimental parallel improvements (Points 02–05)."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / 'sources'
sys.path[:0] = [str(ROOT), str(SOURCES)]

import build_release
import manager_fixture
import release_manager


class Parallel167Tests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        archive = build_release.build_pyz(build_release.current_version(), self.dir)
        payload = self.dir / 'payload'
        release_manager.extract_payload(archive, payload)
        self.manager = manager_fixture.load_manager(payload)

    def tearDown(self):
        self._tmp.cleanup()

    def test_power_timer_automation_ownership_and_protection(self):
        manager = self.manager
        power = manager.core.BIN / 'power-ssh'
        power.parent.mkdir(parents=True, exist_ok=True)
        power.write_text('#!/bin/sh\n', encoding='utf-8')
        power.chmod(0o755)
        path = manager.core.CONF / 'sleep-timer.json'
        clock = [1_700_000_000.0]
        active = [False]
        calls = []

        def fake_run(args, **kwargs):
            args = list(args)
            calls.append(args)
            if args[:4] == ['systemctl', '--user', 'is-active', manager.manager_wake.SLEEP_TIMER_UNIT]:
                return subprocess.CompletedProcess(args, 0 if active[0] else 3,
                                                   stdout='active\n' if active[0] else 'inactive\n')
            if args[0] == 'systemd-run':
                active[0] = True
            elif args[:4] == ['systemctl', '--user', 'stop', manager.manager_wake.SLEEP_TIMER_UNIT]:
                active[0] = False
            return subprocess.CompletedProcess(args, 0, stdout='')

        with patch.object(manager.core.subprocess, 'run', side_effect=fake_run), \
             patch.object(manager.core.time, 'time', side_effect=lambda: clock[0]):
            # Automation A starts timer.
            started = manager.manager_wake.start_sleep_timer(
                20, 'shutdown', automatic=True, origin='automation',
                owner_id='auto-a', owner_label='Steam queue finished')
            self.assertEqual(started['origin'], 'automation')
            self.assertEqual(started['ownerId'], 'auto-a')
            self.assertEqual(started['ownerLabel'], 'Steam queue finished')
            self.assertEqual(started['action'], 'shutdown')

            self.assertIsNone(manager.manager_wake.download_timer_owner())
            # Automation B cannot overwrite Automation A's timer.
            with self.assertRaisesRegex(manager.manager_wake.UserError, 'already active'):
                manager.manager_wake.start_sleep_timer(
                    10, 'suspend', origin='automation', owner_id='auto-b', owner_label='Other')

            # Automation B cannot cancel Automation A's timer.
            denied = manager.manager_wake.cancel_sleep_timer(automatic=True, owner_id='auto-b')
            self.assertIs(denied.get('protected'), True)
            self.assertIs(denied.get('cancelled'), False)
            self.assertTrue(active[0])

            # Missing owner_id on automated cancel raises UserError.
            with self.assertRaises(manager.manager_wake.UserError):
                manager.manager_wake.cancel_sleep_timer(automatic=True, owner_id='')

            # Automation A CAN cancel its own timer.
            cancelled = manager.manager_wake.cancel_sleep_timer(automatic=True, owner_id='auto-a')
            self.assertIs(cancelled.get('cancelled'), True)
            self.assertFalse(active[0])
            self.assertFalse(path.exists())

            # Manual timer replaces cleanly and cannot be cancelled by any automation.
            manual = manager.manager_wake.start_sleep_timer(15, 'suspend')
            self.assertEqual(manual['origin'], 'manual')
            protected = manager.manager_wake.cancel_sleep_timer(automatic=True, owner_id='auto-a')
            self.assertIs(protected.get('protected'), True)
            self.assertTrue(active[0])

            # Manual cancel always works.
            manager.manager_wake.cancel_sleep_timer()
            self.assertFalse(active[0])

            # Legacy record without origin defaults to manual and is protected.
            active[0] = True
            path.write_text(json.dumps({
                'deadline': clock[0] + 600,
                'minutes': 10,
            }), encoding='utf-8')
            legacy = manager.manager_wake.sleep_timer_status()
            self.assertEqual(legacy['origin'], 'manual')
            protected_legacy = manager.manager_wake.cancel_sleep_timer(automatic=True, owner_id='auto-a')
            self.assertIs(protected_legacy.get('protected'), True)
            self.assertTrue(active[0])

    def test_switch_to_desktop_mode_preserves_canonical_id(self):
        manager = self.manager
        legacy_cmd = '~/.local/share/bazzite-companion-manager/bin/session-switch plasma'
        expected_id = 'sessions-' + hashlib.sha256(
            ('Switch to KDE Plasma\0' + legacy_cmd).encode('utf-8')
        ).hexdigest()[:12]
        with patch.object(manager.manager_components, 'installed_components',
                          return_value={'session': True, 'displays': False, 'audio': False,
                                        'steam': False, 'power': False, 'system': False, 'clipboard': False}):
            cat = manager.manager_catalog.ssh_command_catalog()
        sessions = next((g for g in cat['groups'] if g['id'] == 'sessions'), None)
        self.assertIsNotNone(sessions)
        desktop = next((e for e in sessions['entries'] if e['command'] == legacy_cmd), None)
        self.assertIsNotNone(desktop)
        self.assertEqual(desktop['id'], expected_id)
        self.assertEqual(desktop['name'], 'Switch to Desktop Mode')

    def test_automatic_timer_cancellation_recognizes_the_ssh_alias(self):
        manager = self.manager
        known = dict(targets=manager.core.ALIASES.target_catalog(),
                     aliases=[dict(name='MyTimer',target='builtin:CancelPowerTimer')])
        with patch.object(manager.manager_components,'installed_components',return_value={'power':True}):
            catalog = manager.manager_catalog.ssh_command_catalog(known)
        marked = {entry['name'] for group in catalog['groups'] for entry in group['entries']
                  if entry.get('cancelTimer')}
        self.assertEqual(marked,{'Cancel Power Timer','MyTimer'})

    def test_action_registry_readable_labels_and_alias_deduplication(self):
        manager = self.manager
        targets = manager.core.ALIASES.target_catalog()
        by_target = {t['target']: t for t in targets}
        self.assertEqual(by_target['builtin:PlasmaDesktop']['label'], 'Switch to Desktop Mode')
        self.assertEqual(by_target['builtin:SteamGameMode']['label'], 'Switch to Game Mode')
        self.assertEqual(by_target['builtin:PowerSuspend']['label'], 'Suspend PC')
        self.assertEqual(by_target['builtin:PowerOff']['label'], 'Power off PC')
        self.assertEqual(by_target['builtin:VolumeUp']['label'], 'Volume +5%')

        # Verify choices() excludes duplicate alias entries while keeping aliases searchable.
        import automation_config
        import remote_integrations
        choices = automation_config.choices({}, None, 'profile')
        self.assertFalse(any(item.get('alias') for item in choices.values()))
        # Legacy alias ID still resolves via reviewed_actions() to canonical readable name.
        full = remote_integrations.registry(['control', 'custom'], automation=True, include_aliases=True)
        alias_item = next((item for item in full.values() if item.get('alias')), None)
        if alias_item:
            resolved = automation_config.reviewed_actions({}, None, 'profile', [{'id': alias_item['id']}])
            self.assertIn(alias_item['id'], resolved)
            canonical = next((c for c in choices.values() if alias_item['name'] in c.get('aliases', ())), None)
            if canonical:
                self.assertEqual(resolved[alias_item['id']]['name'], canonical['name'])

    def test_legacy_switch_to_plasma_binding_name_normalization(self):
        mc = self.manager.manager_controllers
        self.assertEqual(
            mc.normalize_legacy_binding_name('Switch to Plasma', 'target:builtin:PlasmaDesktop'),
            'Switch to Desktop Mode',
        )
        self.assertEqual(
            mc.normalize_legacy_binding_name('Switch to KDE Plasma', 'session-plasma'),
            'Switch to Desktop Mode',
        )
        self.assertEqual(
            mc.normalize_legacy_binding_name('switch to plasma', 'desktop-mode'),
            'Switch to Desktop Mode',
        )
        # Preserve genuinely custom user names even for Desktop Mode action.
        self.assertEqual(
            mc.normalize_legacy_binding_name('My Desktop Shortcut', 'target:builtin:PlasmaDesktop'),
            'My Desktop Shortcut',
        )
        # Preserve legacy name if action is unrelated.
        self.assertEqual(
            mc.normalize_legacy_binding_name('Switch to Plasma', 'target:builtin:SteamGameMode'),
            'Switch to Plasma',
        )
        # Verify keyboard shortcut loader applies the same idempotent migration.
        import json as _json
        import manager_core as _core
        conf = _core.CONF
        conf.mkdir(parents=True, exist_ok=True)
        (conf / 'hotkeys.json').write_text(_json.dumps({
            'version': 2,
            'bindings': [
                {'id': 'desk', 'name': 'Switch to Plasma', 'action': 'session-plasma',
                 'key': 'P', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'hold_ms': 3000, 'enabled': True},
                {'id': 'custom', 'name': 'My KDE Jump', 'action': 'session-plasma',
                 'key': 'D', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'hold_ms': 3000, 'enabled': False},
            ],
        }), encoding='utf-8')
        loaded = self.manager.manager_keyboard.get_hotkeys()['bindings']
        self.assertEqual(loaded[0]['name'], 'Switch to Desktop Mode')
        self.assertEqual(loaded[1]['name'], 'My KDE Jump')
        self.assertEqual(loaded[1]['enabled'], False)

    def test_ui_refinements_contracts(self):
        companion = (ROOT / 'remote' / 'public' / 'companion.js').read_text(encoding='utf-8')
        styles = (ROOT / 'remote' / 'public' / 'styles.css').read_text(encoding='utf-8')
        self.assertIn('function enhanceSelects(', companion)
        self.assertIn('enhanceSelects,', companion)
        self.assertIn('function confirmDelete(', companion)
        self.assertIn('confirmDelete,', companion)
        self.assertIn('searchable:opts.searchable!==false', companion)
        self.assertIn("dialog.style.setProperty('--preview-vh',vh+'px')", companion)
        self.assertIn('body.scrollTop=0;', companion)
        self.assertIn('dialog.sequence-preview[open]{display:flex;flex-direction:column}', styles)
        self.assertIn('.bcm-combo-panel.no-search', styles)
        self.assertIn('.bcm-question .btn.danger', styles)
        remote_app = (ROOT / 'remote' / 'public' / 'app.js').read_text(encoding='utf-8')
        remote_dash = (ROOT / 'remote' / 'src' / 'ui' / 'dashboard.js').read_text(encoding='utf-8')
        self.assertIn('bcmCompanion.enhanceSelects?.(view);', remote_app)
        self.assertIn("'data-native-select':'1'", remote_dash)
        self.assertIn('if(isRemote)menu.inert=true;', companion)
        self.assertIn('wrap.append(trigger,menu);', companion)
        self.assertIn('bcm-combo-backdrop', companion)
        self.assertIn('bcm-combo-backdrop', styles)
        self.assertIn('bcmCompanion.enhanceSelects?.(content);', remote_dash)
        self.assertIn('new MutationObserver(mutations =>', remote_app)
        self.assertIn('function canonicalSnapshot(', companion)
        self.assertIn('function syncDirtyFlag(', companion)
        kb_js = (ROOT / 'sources' / 'ui' / 'scripts' / 'keyboard.js').read_text(encoding='utf-8')
        ctrl_js = (ROOT / 'sources' / 'ui' / 'scripts' / 'controllers.js').read_text(encoding='utf-8')
        alias_js = (ROOT / 'sources' / 'ui' / 'scripts' / 'aliases.js').read_text(encoding='utf-8')
        nav_js = (ROOT / 'sources' / 'ui' / 'scripts' / 'navigation.js').read_text(encoding='utf-8')
        map_js = (ROOT / 'remote' / 'src' / 'ui' / 'mappings.js').read_text(encoding='utf-8')
        disp_js = (ROOT / 'remote' / 'src' / 'ui' / 'displays.js').read_text(encoding='utf-8')
        self.assertIn('function syncKeyboardDraftState(', kb_js)
        self.assertIn('function syncControllerDraftState(', ctrl_js)
        self.assertIn('function syncAliasesDraftState(', alias_js)
        self.assertIn('syncKeyboardDraftState()', nav_js)
        self.assertIn('syncControllerDraftState()', nav_js)
        self.assertIn('details._syncDirty =', map_js)
        self.assertIn('editor._syncDirty=changed;', disp_js)

    def test_remote_navigation_order_and_separators(self):
        model = (ROOT / 'remote' / 'public' / 'model.js').read_text(encoding='utf-8')
        ui = (ROOT / 'remote' / 'public' / 'ui.js').read_text(encoding='utf-8')
        layout = (ROOT / 'remote' / 'src' / 'styles' / 'layout.css').read_text(encoding='utf-8')
        expected = [
            "'dashboard'", "'remote-input'", "'streaming'", "'clipboard'",
            "'file-transfer'", "'steam-library'", "'displays'", "'devices-wake'",
            "'actions'", "'launcher'", "'shortcuts'", "'settings'",
        ]
        self.assertIn("['remote-input','streaming','clipboard','file-transfer','steam-library']", ui)
        self.assertIn("['displays','devices-wake','actions','launcher','shortcuts']", ui)
        self.assertIn('nav-separator', ui)
        self.assertIn('#navigation .nav-separator', layout)
        # Verify destinations order matches expected sequence (ignoring quotes around simple keys).
        start = model.index('export const destinations = {')
        block = model[start:model.index('};', start)]
        positions = []
        for raw in expected:
            key = raw.strip("'")
            token = f"'{key}':" if '-' in key else f'{key}:'
            idx = block.find(token)
            self.assertNotEqual(idx, -1, f'Missing destination key {key}')
            positions.append(idx)
        self.assertEqual(positions, sorted(positions))


if __name__ == '__main__':
    unittest.main()
