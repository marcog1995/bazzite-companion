"""Regression checks for the transition to the official version series."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sources'))
import release_manager as release


class ReleaseChannelTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = self.home / 'manager.pyz'
        self.config = self.home / '.config/bazzite-companion-manager'
        self.config.mkdir(parents=True)
        self.backend = self.home / '.local/share/bazzite-companion-manager/backend/release.json'
        self.backend.parent.mkdir(parents=True)
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.object(release, 'APP_FILE', self.app))
        self.enterContext(patch.object(release, 'VERSION', '1.0.0'))
        self.enterContext(patch.object(release, 'CHANNEL', 'stable'))

    def candidate(self, version='1.0.0', channel='stable'):
        return dict(app_id=release.APP_ID, version=version, channel=channel)

    def test_partial_installation_blocks_downgrade(self):
        (self.config / 'version').write_text('4.0.8')
        with self.assertRaises(ValueError):
            release.check_update_version(self.candidate())

    def test_stable_backend_blocks_downgrade_without_launcher(self):
        self.backend.write_text(json.dumps(dict(format=2,
                                                **self.candidate('1.10.0'))))
        with self.assertRaises(ValueError):
            release.check_update_version(self.candidate('1.9.0'))
        release.check_update_version(self.candidate('1.10.0'))
        release.check_update_version(self.candidate('2.0.0'))

    def test_component_manifest_protects_version_if_backend_missing(self):
        (self.config / 'components.json').write_text('{"channel":"stable","components":[]}')
        (self.config / 'version').write_text('4.0.8')
        with self.assertRaises(ValueError):
            release.check_update_version(self.candidate())

    def test_newer_stable_launcher_protects_mixed_installation(self):
        (self.config / 'version').write_text('4.0.8')
        self.app.touch()
        with patch.object(release, 'inspect_pyz', return_value=self.candidate('1.0.1')):
            with self.assertRaises(ValueError):
                release.check_update_version(self.candidate())

    def test_reject_other_channels_and_older_running_version(self):
        for candidate in (self.candidate('99.0.0', 'experimental'),
                          self.candidate('1.1.0', 'preview'), self.candidate('0.9.0')):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                release.check_update_version(candidate)

    def test_version_revisions_sort_numerically_and_are_channel_specific(self):
        versions = ['1.5.1', '1.5.1-experimental.10', '1.5.0', '1.5.1-experimental.2']
        self.assertEqual(sorted(versions, key=release.version_order),
                         ['1.5.0', '1.5.1-experimental.2', '1.5.1-experimental.10', '1.5.1'])
        for version in ('1.5.1-experimental.0', '01.5.1', '1.5.1-beta.1'):
            with self.assertRaises(ValueError):
                release.version_channel(version)
        with self.assertRaises(ValueError):
            release.release_channel(dict(format=2, **self.candidate('1.5.1-experimental.1')))

    def test_legacy_migration_requires_consent_and_cannot_switch_new_stable(self):
        candidate = self.candidate('1.5.1-experimental.1', 'experimental')
        with patch.multiple(release, CHANNEL='experimental', VERSION=candidate['version']):
            for version in ('1.4.9', '1.5.0', '1.5.1'):
                self.backend.write_text(json.dumps(dict(format=2, **self.candidate(version))))
                with self.assertRaisesRegex(ValueError, 'Stable'):
                    release.check_update_version(candidate)
                if version == '1.5.1':
                    with self.assertRaisesRegex(ValueError, 'Stable'):
                        release.check_update_version(candidate, allow_legacy=True)
                else:
                    self.assertEqual(release.check_update_version(candidate, allow_legacy=True), version)

    def test_online_install_requires_a_newer_release_after_a_concurrent_update(self):
        self.backend.write_text(json.dumps(dict(format=2, **self.candidate('1.5.2'))))
        for version in ('1.5.1', '1.5.2'):
            with self.assertRaises(ValueError):
                release.check_update_version(self.candidate(version), newer_only=True)
        self.assertEqual(release.check_update_version(self.candidate('1.5.3'), newer_only=True), '1.5.2')

    def test_explicit_stable_format_required(self):
        base = dict(app_id=release.APP_ID, version='1.0.0')
        with self.assertRaises(ValueError):
            release.release_channel(dict(base, format=1))
        with self.assertRaises(ValueError):
            release.release_channel(dict(base, format=1, channel='stable'))
        with self.assertRaises(ValueError):
            release.release_channel(dict(base, format=2))
