"""Protect the 1.5.0 decisions listed in AGENTS.md from an accidental return to the old layout."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT/'sources'
sys.path[:0] = [str(ROOT), str(SOURCES)]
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

    def test_manager_page_stays_split(self):
        self.assertFalse((SOURCES/'ui.html').exists(), 'Edit sources/ui/ instead. ui_build.py joins the files.')
        for path in (SOURCES/'ui').rglob('*'):
            if path.suffix in ('.js', '.css', '.html'):
                with self.subTest(path=path.name):
                    self.assertLess(len(path.read_text(encoding='utf-8').splitlines()), 700, 'Split this file.')

    def test_manager_backend_stays_split(self):
        self.assertLess(len((SOURCES/'manager.py').read_text(encoding='utf-8').splitlines()), 400,
                        'Add the function to the manager_* module that owns the feature.')

    def test_unencrypted_pairing_keeps_sensitive_permissions_off(self):
        self.assertEqual(set(remote_access.SENSITIVE_SCOPES),
                         {'clipboard', 'custom', 'streaming', 'file-transfer', 'remote-input'})
        script = (SOURCES/'ui/scripts/remote_devices.js').read_text(encoding='utf-8')
        names = re.search(r'SENSITIVE_PAIR_SCOPES=\[(.*?)\]', script).group(1)
        self.assertEqual(names.count("'")//2, len(remote_access.SENSITIVE_SCOPES))

    def test_keyboard_service_does_not_run_as_root(self):
        unit = (SOURCES/'bcm-components/bcm-toolkit/services/bcm-keyboard-hotkeys.service.in').read_text(encoding='utf-8')
        self.assertIn('User=@USERNAME@', unit)
        self.assertIn('SupplementaryGroups=input', unit)


if __name__ == '__main__':
    unittest.main()
