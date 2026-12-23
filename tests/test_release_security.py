"""Reproducible packages, GitHub release checks and the private log."""
import hashlib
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


class ReproducibleBuildTests(unittest.TestCase):
    def test_equal_sources_build_equal_packages(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            package = build_pyz(current_version(), Path(first))
            with patch('time.localtime', return_value=(2031, 2, 3, 4, 5, 6, 0, 34, 0)):
                again = build_pyz(current_version(), Path(second))
            self.assertEqual(again.read_bytes(), package.read_bytes())


class ReleaseFeedTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.object(release_manager, 'VERSION', '1.5.0'))

    def test_only_published_versions_count(self):
        rows = [{'tag_name':'v1.6.0', 'draft':True}, {'tag_name':'v9.0.0', 'prerelease':True}, {'tag_name':'nightly'},
                {'tag_name':'v1.5.10'}, {'tag_name':'1.5.9'}, 'broken']
        self.assertEqual(release_feed.newest(rows), '1.5.10')
        self.assertEqual(release_feed.newest({'message':'rate limited'}), '')

    def test_daily_cache_opt_out_and_failures(self):
        with patch.object(release_feed, 'fetch', return_value=[{'tag_name':'v1.5.1'}]) as fetch:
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


    def test_package_is_compared_with_the_published_hashes(self):
        package = self.home/'package.zip'
        package.write_bytes(b'package')
        outer, inner = hashlib.sha256(b'package').hexdigest(), 'a'*64
        plan = {'version':'1.5.0', 'sha256':inner}

        def state(*assets, tag='v1.5.0', **row):
            rows = [{'tag_name':tag, 'assets':[{'name':name, 'digest':digest} for name,digest in assets], **row}]
            with patch.object(release_feed, 'fetch', return_value=rows):
                return release_feed.origin(package, plan)['state']

        self.assertEqual(state(('manager.zip', 'sha256:'+outer)), 'published')
        self.assertEqual(state(('manager.pyz', 'sha256:'+inner)), 'published')
        self.assertEqual(state(('manager.zip', 'sha256:'+outer), prerelease=True), 'published')
        self.assertEqual(state(('manager.pyz', 'sha256:'+'b'*64)), 'different')
        self.assertEqual(state(('SHA256SUMS', 'sha256:'+'b'*64)), 'unpublished')
        self.assertEqual(state(('manager.pyz', None)), 'unpublished')
        self.assertEqual(state(('manager.pyz', 'sha256:'+inner), tag='v1.4.9'), 'unpublished')
        self.assertEqual(state(('manager.pyz', 'sha256:'+inner), draft=True), 'unpublished')
        with patch.object(release_feed, 'fetch', side_effect=OSError(101, 'offline')) as fetch:
            self.assertEqual(release_feed.origin(package, plan)['state'], 'unreachable')
            fetch.reset_mock()
            self.assertEqual(release_feed.origin(package, plan, enabled=False)['state'], 'off')
            fetch.assert_not_called()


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
