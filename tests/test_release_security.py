"""Reproducible packages, GitHub release checks and the private log."""
import hashlib
import io
from types import SimpleNamespace
import threading
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from build_release import SRC_DIR, build_pyz, current_version

sys.path.insert(0, str(SRC_DIR))
import bcm_log
import release_feed
import release_manager
from tests import manager_fixture


class ReproducibleBuildTests(unittest.TestCase):
    def test_equal_sources_build_equal_packages(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            package = build_pyz(current_version(), Path(first))
            with patch('time.localtime', return_value=(2031, 2, 3, 4, 5, 6, 0, 34, 0)):
                again = build_pyz(current_version(), Path(second))
            self.assertEqual(again.read_bytes(), package.read_bytes())


def github_release(version, payload=b'verified bytes', **fields):
    name = f'bazzite-companion-{version}.pyz'
    asset = {'name': name, 'digest': 'sha256:' + hashlib.sha256(payload).hexdigest(),
             'size': len(payload), 'state': 'uploaded',
             'browser_download_url': f'{release_feed.PAGE}/download/v{version}/{name}'}
    return {'tag_name': f'v{version}', 'draft': False, 'body': 'Changes for this release',
            'prerelease': release_manager.version_channel(version) == 'experimental',
            'assets': [asset], **fields}


class ReleaseFeedTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.multiple(release_manager, VERSION='1.5.0', CHANNEL='stable'))

    def test_only_published_versions_with_verified_assets_count(self):
        rows = [github_release('1.6.0', draft=True), github_release('9.0.0', prerelease=True),
                github_release('1.5.1', assets=[]), github_release('1.5.10'), github_release('1.5.9'),
                github_release('1.5.10-experimental.2'), github_release('1.5.10-experimental.10'),
                github_release('1.5.11-experimental.1', prerelease=False), {'tag_name': 'nightly'}, 'broken']
        self.assertEqual(release_feed.newest(rows, 'stable')['version'], '1.5.10')
        self.assertEqual(release_feed.newest(rows, 'experimental')['version'], '1.5.10-experimental.10')
        versions = ['1.6.4-experimental.4','1.6.5-experimental','1.6.5-experimental.1','1.6.5']
        self.assertEqual(sorted(reversed(versions),key=release_manager.version_order),versions)
        self.assertEqual(release_feed.newest([github_release(versions[1])],'experimental')['version'],versions[1])
        self.assertIsNone(release_feed.newest({'message': 'rate limited'}, 'experimental'))
        asset = rows[3]['assets'][0]
        asset['browser_download_url'] = 'https://other.example/manager.pyz'
        self.assertEqual(release_feed.newest(rows, 'stable')['version'], '1.5.9')

    def test_daily_cache_opt_out_and_failures(self):
        with patch.object(release_feed, 'fetch', return_value=[github_release('1.5.1')]) as fetch:
            self.assertFalse(release_feed.status(False, now=10_000_000)['available'])
            fetch.assert_not_called()
            self.assertTrue(release_feed.status(True, now=10_000_000)['available'])
            self.assertTrue(release_feed.status(True, now=10_000_000 + 3600)['available'])
            fetch.assert_called_once()
            release_feed.status(True, now=10_000_000 + 25*3600)
            self.assertEqual(fetch.call_count, 2)
        with patch.object(release_feed, 'fetch', side_effect=OSError(101, 'private.example.test')):
            result = release_feed.status(True, now=10_000_000 + 60*3600)
        self.assertTrue(result['failed'] and result['available'])
        self.assertNotIn('private.example.test', '\n'.join(bcm_log.tail()))

    def test_new_startups_ignore_daily_cache_and_keep_last_success(self):
        with patch.object(release_feed, 'fetch', return_value=[github_release('1.5.1')]) as fetch:
            release_feed.status(True, now=100)
            for now in (101, 102):
                self.assertEqual(release_feed.status(True, force=True, now=now)['checked'], now)
                self.assertEqual(release_feed.status(False, now=now)['checked'], now)
            self.assertEqual(fetch.call_count, 3)
            fetch.side_effect = TimeoutError()
            failure = release_feed.status(True, force=True, now=103)
            self.assertTrue(failure['failed'])
            self.assertEqual(failure['checked'], 102)
            self.assertEqual(release_feed.status(True, now=104)['latest'], '1.5.1')
            self.assertEqual(fetch.call_count, 4)

    def test_tray_reopen_and_running_version_floor(self):
        with (patch.object(release_manager,'installed_version',return_value='1.4.0'),
              patch.object(release_feed,'fetch',return_value=[github_release('1.4.9')]) as fetch):
            self.assertFalse(release_feed.status(True,force=True,now=100)['available'])
            self.assertEqual(release_feed.status(True,reopen=True,now=159)['checked'],100)
            self.assertEqual(release_feed.status(True,reopen=True,now=160)['checked'],160)
            self.assertEqual(fetch.call_count,2)
            fetch.side_effect=TimeoutError()
            self.assertTrue(release_feed.status(True,reopen=True,now=220)['failed'])
            self.assertEqual(release_feed.status(True,reopen=True,now=400)['checked'],160)
            self.assertEqual(fetch.call_count,3)

    def test_cache_isolation_and_no_downgrade(self):
        rows = [github_release('1.5.3'), github_release('1.5.1-experimental.1')]
        with patch.object(release_feed, 'fetch', return_value=rows) as fetch:
            self.assertTrue(release_feed.status(True, now=10_000_000)['available'])
            with patch.multiple(release_manager, VERSION='1.5.1-experimental.2', CHANNEL='experimental'):
                status = release_feed.status(True, now=10_000_001)
                self.assertEqual(status['latest'], '1.5.1-experimental.1')
                self.assertFalse(status['available'])
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(release_feed.status(True, now=10_000_002)['latest'], '1.5.3')

    def test_package_is_compared_with_the_published_hashes(self):
        package = self.home/'package.zip'
        package.write_bytes(b'package')
        outer, inner = hashlib.sha256(b'package').hexdigest(), 'a'*64
        plan = {'version': '1.5.0', 'channel': 'stable', 'sha256': inner}

        def state(*assets, **fields):
            row = github_release('1.5.0', **fields)
            row['assets'] = [{'name': name, 'digest': digest} for name, digest in assets]
            with patch.object(release_feed, 'fetch', return_value=[row]):
                return release_feed.origin(package, plan)['state']

        self.assertEqual(state(('manager.zip', 'sha256:'+outer)), 'published')
        self.assertEqual(state(('manager.pyz', 'sha256:'+inner)), 'published')
        self.assertEqual(state(('manager.zip', 'sha256:'+outer), prerelease=True), 'published')
        self.assertEqual(state(('manager.pyz', 'sha256:'+'b'*64)), 'different')
        self.assertEqual(state(('SHA256SUMS', 'sha256:'+'b'*64)), 'unpublished')
        self.assertEqual(state(('manager.pyz', None)), 'unpublished')
        self.assertEqual(state(('manager.pyz', 'sha256:'+inner), tag_name='v1.4.9'), 'unpublished')
        self.assertEqual(state(('manager.pyz', 'sha256:'+inner), draft=True), 'unpublished')
        with patch.object(release_feed, 'fetch', side_effect=OSError(101, 'offline')) as fetch:
            self.assertEqual(release_feed.origin(package, plan)['state'], 'unreachable')
            fetch.reset_mock()
            self.assertEqual(release_feed.origin(package, plan, enabled=False)['state'], 'off')
            fetch.assert_not_called()

    def update_module(self, package):
        payload = self.home / 'payload'
        release_manager.extract_payload(package, payload)
        return manager_fixture.load_manager(payload).manager_updates

    def test_online_update_requires_consent_and_revalidates_staging(self):
        version = '1.5.1'
        pyz = build_pyz(version, self.home)
        data = pyz.read_bytes()
        manager_updates = self.update_module(pyz)
        http = SimpleNamespace(update_lock=threading.Lock(), update_dir=self.home,
                               pending_update=None, update_job_token=None)
        with (patch.object(release_manager, 'installed_versions', return_value=['1.5.0']),
              patch.object(release_feed, 'fetch', return_value=[github_release(version, data)]),
              patch.object(release_feed, 'build_opener') as opener,
              patch.object(manager_updates, 'launch_manager_update', return_value={'jobToken': 'started'}) as launch):
            opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(data)
            plan = manager_updates.download_release(http, version)
            self.assertEqual(plan['version'], version)
            self.assertEqual(plan['origin']['state'], 'published')
            launch.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'Confirm'):
                manager_updates.start_release_update(http, plan['token'], False)
            self.assertEqual(manager_updates.start_release_update(http, plan['token'], True)['jobToken'], 'started')
            self.assertIsNone(http.pending_update)
            launch.assert_called_once()
            for payload in (data[:-1], data[:-1] + bytes([data[-1] ^ 1]), data + b'extra'):
                opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(payload)
                with self.assertRaises(ValueError):
                    manager_updates.download_release(http, version)
                self.assertEqual(list(self.home.glob('release-*.pyz')), [])

    def test_switch_uses_verified_offer_and_requires_distinct_confirmation(self):
        version = '1.4.0-experimental.2'
        pyz = build_pyz(version, self.home)
        data = pyz.read_bytes()
        updates = self.update_module(pyz)
        http = SimpleNamespace(update_lock=threading.Lock(), update_dir=self.home,
                               pending_update=None, update_job_token=None)
        with (patch.object(release_manager, 'installed_versions', return_value=['1.5.0']),
              patch.object(release_manager, 'installed_version', return_value='1.5.0'),
              patch.object(release_feed, 'fetch', return_value=[github_release(version, data)]),
              patch.object(release_feed, 'build_opener') as opener,
              patch.object(updates.manager_preferences, 'settings', return_value={'updateCheck':True}),
              patch.object(updates, 'launch_manager_update', return_value={'jobToken':'ok'}) as launch):
            opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(data)
            with self.assertRaises(ValueError):
                updates.download_release(http, version)
            plan = updates.download_release(http, version, switch_to='experimental')
            self.assertEqual(plan['switchFrom'], '1.5.0')
            for confirmed, target in [(False, 'experimental'), (True, None), (True, 'stable')]:
                with self.assertRaises(ValueError):
                    updates.start_release_update(http, plan['token'], confirmed, switch_to=target)
            launch.assert_not_called()
            updates.start_release_update(http, plan['token'], True, switch_to='experimental')
            launch.assert_called_once()

    def test_verified_download_still_requires_matching_embedded_channel(self):
        pyz = build_pyz('1.5.1-experimental.1', self.home)
        wrong = pyz.read_bytes()
        manager_updates = self.update_module(pyz)
        http = SimpleNamespace(update_lock=threading.Lock(), update_dir=self.home,
                               pending_update=None, update_job_token=None)
        with (patch.object(release_manager, 'installed_versions', return_value=['1.5.0']),
              patch.object(release_feed, 'fetch', return_value=[github_release('1.5.1', wrong)]),
              patch.object(release_feed, 'build_opener') as opener):
            opener.return_value.open.return_value = io.BytesIO(wrong)
            with self.assertRaisesRegex(ValueError, 'Stable'):
                manager_updates.download_release(http, '1.5.1')
            self.assertIsNone(http.pending_update)
            self.assertEqual(list(self.home.glob('release-*.pyz')), [])


class PrivateLogTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.dict(bcm_log._recent, clear=True))

    def fail(self, message='secret /home/person/file 192.168.1.20'):
        try:
            raise FileNotFoundError(2, message)
        except OSError as error:
            return error

    def test_records_type_and_line_without_messages(self):
        bcm_log.record('Remote', 'reconcile failed /home/person', self.fail())
        line, = bcm_log.tail()
        self.assertRegex(line, r'^\S+ remote reconcile-failed-home-person FileNotFoundError/ENOENT at test_release_security\.py:\d+$')
        self.assertEqual(bcm_log.path().stat().st_mode & 0o777, 0o600)

    def test_repeats_are_counted_and_size_is_bounded(self):
        error = self.fail()
        for _ in range(50):
            bcm_log.record('remote', 'repeat', error)
        self.assertEqual(len(bcm_log.tail()), 1)
        with patch.object(bcm_log, 'MAX_BYTES', 400):
            for index in range(60):
                bcm_log.record('remote', f'event-{index}')
        self.assertLessEqual(bcm_log.file_size(), 400)
        self.assertTrue(bcm_log.path().with_suffix('.log.1').is_file())

    def test_unusable_location_never_raises(self):
        bcm_log.path().parent.mkdir(parents=True)
        bcm_log.path().symlink_to(self.home/'elsewhere')
        bcm_log.record('remote', 'event')
        self.assertFalse((self.home/'elsewhere').exists())
        with patch.object(bcm_log.os, 'open', side_effect=PermissionError):
            bcm_log.record('remote', 'other')


if __name__ == '__main__':
    unittest.main()
