"""Sanitized Manager bug report context, allowlisted GitHub URLs and issue templates."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from build_release import SRC_DIR, build_pyz, current_version

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
import release_manager


def load_manager(cls):
    directory = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
    archive = build_pyz(current_version(), directory)
    payload = directory / 'payload'
    release_manager.extract_payload(archive, payload)
    spec = importlib.util.spec_from_file_location(
        'bcm_bug_report_manager_test', payload / 'manager.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    cls.addClassCleanup(sys.modules.pop, spec.name, None)
    sys.path.append(str(payload))
    try:
        spec.loader.exec_module(module)
    finally:
        if str(payload) in sys.path:
            sys.path.remove(str(payload))
    return module


class BugReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bcm = load_manager(cls)

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(self.bcm, 'HOME', self.home))

    def test_context_is_sanitized_and_has_expected_fields(self):
        os_info = {
            'PRETTY_NAME': f'Bazzite {self.home} Bearer 0123456789abcdef0123456789abcdef.SecretToken',
            'ID': 'bazzite',
        }
        env = {
            'XDG_SESSION_TYPE': f'wayland token=secret-session-value',
            'XDG_CURRENT_DESKTOP': f'KDE {self.home}',
        }
        with patch.object(self.bcm, 'installed_components', return_value={'audio': True, 'displays': False}), \
             patch('component_state.read', return_value={'disabled': ['remote-input']}), \
             patch('platform.freedesktop_os_release', return_value=os_info), \
             patch.dict('os.environ', env, clear=True), \
             patch('platform.machine', return_value='x86_64'), patch('platform.release', return_value='6.12.0'):
            context = self.bcm.bug_report_context()
        self.assertEqual(set(context), {'version', 'host', 'session', 'installed', 'disabled', 'issueUrl', 'summaryMarkdown'})
        self.assertEqual(context['version'], self.bcm.APP_VERSION_LABEL)
        self.assertEqual(context['issueUrl'], self.bcm.GITHUB_ISSUES_NEW_URL)
        self.assertEqual(context['installed'], ['audio'])
        self.assertEqual(context['disabled'], ['remote-input'])
        self.assertIn('### System summary', context['summaryMarkdown'])
        self.assertIn('audio', context['summaryMarkdown'])
        for text in (context['host'], context['session'], context['summaryMarkdown']):
            self.assertNotIn(str(self.home), text)
            self.assertNotIn('SecretToken', text)
            self.assertNotIn('secret-session-value', text)

    def test_build_url_allowlist_sanitizes_and_encodes(self):
        title = 'Crash ' + 'x' * 200 + ' token=super-secret-title'
        body = f'Path {self.home}/file\nBearer 0123456789abcdef0123456789abcdef.SecretBody\n#pair=private-invite'
        url = self.bcm.build_bug_report_url(title, body)
        self.assertTrue(url.startswith(self.bcm.GITHUB_ISSUES_NEW_URL + '?'))
        parsed = urlsplit(url)
        self.assertEqual(parsed.scheme, 'https')
        self.assertEqual(parsed.netloc, 'github.com')
        query = parse_qs(parsed.query)
        self.assertEqual(query['labels'], ['bug'])
        self.assertLessEqual(len(query['title'][0]), 140)
        self.assertNotIn('super-secret-title', query['title'][0])
        self.assertNotIn('SecretBody', query['body'][0])
        self.assertNotIn('private-invite', query['body'][0])
        self.assertNotIn(str(self.home), query['body'][0])

    def test_build_url_caps_length_and_adds_note(self):
        url = self.bcm.build_bug_report_url('Very long report', 'line of detail\n' * 2000)
        self.assertTrue(url.startswith(self.bcm.GITHUB_ISSUES_NEW_URL + '?'))
        self.assertLessEqual(len(url), self.bcm.BUG_REPORT_URL_LIMIT)
        body = parse_qs(urlsplit(url).query)['body'][0]
        self.assertIn('Report truncated to fit the GitHub URL', body)
        self.assertIn('Support Bundle', body)

    def test_open_bug_report_opens_only_allowlisted_url_and_ignores_override(self):
        with patch.object(self.bcm.webbrowser, 'open', return_value=True) as opener:
            result = self.bcm.open_bug_report({
                'title': 'Streaming stops',
                'body': 'Steps to reproduce:\nOpen streaming',
                'url': 'https://evil.example/steal',
                'issueUrl': 'https://evil.example/steal',
            })
        opener.assert_called_once()
        args, kwargs = opener.call_args
        self.assertTrue(args[0].startswith(self.bcm.GITHUB_ISSUES_NEW_URL + '?'))
        self.assertNotIn('evil.example', args[0])
        self.assertEqual(kwargs, {'new': 2})
        self.assertTrue(result['opened'])
        self.assertFalse(result['truncated'])
        self.assertEqual(result['url'], args[0])
        self.assertIn('GitHub', result['message'])

        with patch.object(self.bcm.webbrowser, 'open', return_value=False):
            failed = self.bcm.open_bug_report({'title': 'No browser', 'body': 'Details'})
        self.assertFalse(failed['opened'])
        self.assertIn('manually', failed['message'])
        with self.assertRaises(ValueError):
            self.bcm.open_bug_report(['not', 'a', 'dict'])
        with self.assertRaises(ValueError):
            self.bcm.open_bug_report({'title': 3, 'body': []})

    def test_issue_templates_exist_with_expected_structure(self):
        directory = ROOT / '.github/ISSUE_TEMPLATE'
        bug = (directory / 'bug_report.yml').read_text(encoding='utf-8')
        config = (directory / 'config.yml').read_text(encoding='utf-8')
        for marker in ('name: Bug report', 'labels: ["bug"]', 'type: dropdown', 'id: area',
                       'type: input', 'id: version', 'id: session', 'id: happened',
                       'id: steps', 'id: expected', 'tokens', 'pairing links',
                       'Controllers & Wake', 'Bluetooth Controller Audio', 'Remote & Pairing',
                       'Remote Streaming', 'Displays & Audio', 'File Transfer',
                       'Actions & Shortcuts', 'Install & Updates', 'Guides & UI', 'Other'):
            self.assertIn(marker, bug)
        self.assertIn('blank_issues_enabled: true', config)


if __name__ == '__main__':
    unittest.main()
