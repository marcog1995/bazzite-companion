"""Release publication gates and safe retries."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import release_workflow as workflow


class ReleaseWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.version = workflow.release_metadata()['version']
        self.tag = 'v' + self.version
        self.sha = 'b' * 40
        self.prerelease = workflow.release.version_channel(self.version) == 'experimental'
        self.assets = []
        for extension in ('pyz', 'zip'):
            path = self.folder / f'bazzite-companion-{self.version}.{extension}'
            path.write_bytes(extension.encode())
            self.assets.append({'name': path.name, 'state': 'uploaded',
                                'size': path.stat().st_size, 'digest': workflow.file_digest(path)})
        self.checksum = ''.join(f"{a['digest'].split(':')[1]}  {a['name']}\n" for a in self.assets).encode()
        self.assets.append({'name':f'bazzite-companion-{self.version}.sha256','state':'uploaded',
                            'size':len(self.checksum),'digest':'sha256:'+hashlib.sha256(self.checksum).hexdigest()})
        self.draft = {'id': 42, 'tag_name': self.tag, 'draft': True, 'prerelease': self.prerelease,
                      'body': f'<!-- bazzite-companion-release:{self.sha} -->', 'assets': self.assets,
                      'html_url': 'https://example.test/release'}
        self.enterContext(patch.object(workflow, 'check_tag'))
        self.enterContext(patch.object(workflow, 'verify_remote_tag'))
        self.enterContext(patch.object(workflow, 'verify_build'))

    def publish(self):
        workflow.publish(self.tag, self.sha, workflow.release.REPOSITORY, self.folder)

    def test_promotes_only_after_both_verified_assets_and_uses_channel_flags(self):
        published = dict(self.draft, draft=False)
        with patch.object(workflow, 'gh_api', side_effect=[[[]], dict(self.draft, assets=[]),
                                                           self.draft, published]) as api, \
             patch.object(workflow, 'command') as gh:
            self.publish()
        gh.assert_called_once()
        self.assertIn('upload', gh.call_args.args)
        checksum = self.folder/self.assets[-1]['name']
        self.assertIn(str(checksum),gh.call_args.args)
        self.assertEqual(checksum.read_bytes(),self.checksum)
        self.assertNotIn('--clobber', gh.call_args.args)
        self.assertTrue(api.call_args_list[1].kwargs['payload']['draft'])
        self.assertEqual(api.call_args.kwargs['payload'], {
            'draft': False, 'prerelease': self.prerelease,
            'make_latest': 'false' if self.prerelease else 'true',
        })

    def test_refuses_to_promote_an_incomplete_upload(self):
        partial = dict(self.draft, assets=self.assets[:1])
        with patch.object(workflow, 'gh_api', side_effect=[[[partial]], partial]) as api, \
             patch.object(workflow, 'command'):
            with self.assertRaisesRegex(ValueError, 'both release assets'):
                self.publish()
        self.assertEqual(api.call_count, 2)

    def test_missing_checksum_blocks_publication(self):
        partial = dict(self.draft,assets=self.assets[:2])
        with patch.object(workflow,'gh_api',side_effect=[[[partial]],partial]),patch.object(workflow,'command'):
            with self.assertRaisesRegex(ValueError,'checksum'):
                self.publish()

    def test_published_release_is_read_only_on_a_retry(self):
        published = dict(self.draft, draft=False)
        with patch.object(workflow, 'gh_api', return_value=[[published]]) as api, \
             patch.object(workflow, 'command') as gh:
            self.publish()
        api.assert_called_once()
        gh.assert_not_called()

    def test_publish_job_depends_on_same_run_verification(self):
        contents = (workflow.ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        self.assertIn('uses: ./.github/workflows/ci.yml', contents)
        self.assertIn('needs: verify', contents)
        self.assertNotIn('always()', contents)
        self.assertNotIn('continue-on-error', contents)

    def test_branch_and_tag_validation_use_the_manifest(self):
        version, channel, notes = workflow.tagspec(self.tag)
        self.assertEqual(version, self.version)
        self.assertIn(channel, workflow.release.RELEASE_BRANCHES)
        self.assertTrue(notes.strip())
        with self.assertRaisesRegex(ValueError, 'Tag must match'):
            workflow.tagspec('v99.0.0')
