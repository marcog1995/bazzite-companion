"""Offline tests for the maintainer-only pinned asset maintenance helper."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import build_release

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools' / 'check_pinned_assets.py'
SPEC = importlib.util.spec_from_file_location('check_pinned_assets', SCRIPT)
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


class FakeResponse:
    def __init__(self, body, headers=None):
        self.body = body
        self.headers = headers or {}
        self.offset = 0
        self.read_sizes = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        self.read_sizes.append(size)
        if size is None or size < 0:
            chunk = self.body[self.offset:]
            self.offset = len(self.body)
            return chunk
        chunk = self.body[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk


class FakeOpener:
    def __init__(self, handler):
        self.handler = handler
        self.requests = []
        self.responses = []

    def open(self, request, timeout=None):
        self.requests.append({
            'url':request.full_url,
            'method':request.get_method(),
            'headers':dict(request.header_items()),
            'timeout':timeout,
        })
        result = self.handler(request.full_url)
        response = result if isinstance(result, FakeResponse) else FakeResponse(result)
        self.responses.append(response)
        return response


def patched_opener(opener):
    return patch.object(tool, 'build_opener', return_value=opener)


class PinnedAssetToolTests(unittest.TestCase):
    def test_check_compares_pinned_and_latest_release_tags(self):
        pinned = tool.load_pinned()
        paths = (tool.HOST_DEPENDENCIES, tool.STREAMING_PROVIDER)
        before = {path:path.read_bytes() for path in paths}
        latest = {
            tool.SUNSHINE_REPO:'v' + pinned['sunshine_version'].removeprefix('v'),
            tool.BRIDGE_REPO:pinned['bridge_version'],
        }
        def matching(url):
            if url == f'{tool.API_BASE}/{tool.SUNSHINE_REPO}/releases/latest':
                return json.dumps({'tag_name':latest[tool.SUNSHINE_REPO]}).encode()
            if url == f'{tool.API_BASE}/{tool.BRIDGE_REPO}/releases/latest':
                return json.dumps({'tag_name':latest[tool.BRIDGE_REPO]}).encode()
            raise AssertionError(url)
        opener = FakeOpener(matching)
        with patched_opener(opener), contextlib.redirect_stdout(StringIO()) as output:
            code = tool.main(['--check'])
        self.assertEqual(code, 0)
        text = output.getvalue()
        self.assertIn(f"Sunshine: pinned {pinned['sunshine_version']}, latest {latest[tool.SUNSHINE_REPO]}", text)
        self.assertIn(f"Moonlight Web Stream: pinned {pinned['bridge_version']}, latest {latest[tool.BRIDGE_REPO]}", text)
        self.assertEqual(text.count('up to date'), 2)
        self.assertFalse(any(key.lower() == 'authorization' for request in opener.requests
                             for key in request['headers']))
        self.assertEqual({path:path.read_bytes() for path in paths}, before)

        latest = {
            tool.SUNSHINE_REPO:'v2099.101.1',
            tool.BRIDGE_REPO:'v9.9.9',
        }
        opener = FakeOpener(matching)
        with patched_opener(opener), contextlib.redirect_stdout(StringIO()) as output:
            code = tool.main([])
        self.assertEqual(code, 0)
        text = output.getvalue()
        self.assertIn('latest v2099.101.1', text)
        self.assertIn('latest v9.9.9', text)
        self.assertEqual(text.count('update available'), 2)
        self.assertEqual({path:path.read_bytes() for path in paths}, before)

    def test_digest_computation_and_apply_update_temporary_sources(self):
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            host = work / 'host_dependencies.py'
            stream = work / 'streaming_provider.py'
            shutil.copyfile(tool.HOST_DEPENDENCIES, host)
            shutil.copyfile(tool.STREAMING_PROVIDER, stream)
            original_host = host.read_text(encoding='utf-8')
            original_stream = stream.read_text(encoding='utf-8')
            pinned = tool.load_pinned(host, stream)
            rpm_arches = list(dict.fromkeys(arch for _fedora, arch in pinned['sunshine_rpms']))
            sunshine_arches = list(pinned['sunshine_assets'])
            bridge_arches = list(pinned['bridge_assets'])
            sunshine_version = '2099.101.1'
            bridge_version = 'v9.1.0'
            def body_for(url):
                return ((url + '\n').encode('utf-8') * 2500)
            def expected_digest(url):
                return hashlib.sha256(body_for(url)).hexdigest()
            def respond(url):
                prefix = tool.SUNSHINE_DOWNLOAD + '/v' + sunshine_version + '/'
                bridge_prefix = tool.BRIDGE_DOWNLOAD + '/' + bridge_version + '/'
                if url.startswith(prefix) or url.startswith(bridge_prefix):
                    return body_for(url)
                raise AssertionError(url)
            opener = FakeOpener(respond)
            with patched_opener(opener), contextlib.redirect_stdout(StringIO()) as output:
                code = tool.main(['--sunshine', sunshine_version, '--bridge', bridge_version,
                                  '--fedora', '43,44'], host_path=host, streaming_path=stream)
            self.assertEqual(code, 0)
            preview = output.getvalue()
            self.assertIn(f"SUNSHINE_VERSION = '{sunshine_version}'", preview)
            self.assertIn(f"BRIDGE_VERSION = '{bridge_version}'", preview)
            self.assertIn('SUNSHINE_RPMS = {', preview)
            self.assertIn('SUNSHINE_ASSETS = {', preview)
            self.assertIn('BRIDGE_ASSETS = {', preview)
            expected_rpms = {}
            for fedora in ('43', '44'):
                for arch in rpm_arches:
                    url = f'{tool.SUNSHINE_DOWNLOAD}/v{sunshine_version}/' \
                          f'Sunshine-{sunshine_version}-1.fc{fedora}.{arch}.rpm'
                    expected_rpms[(fedora, arch)] = expected_digest(url)
                    self.assertIn(expected_digest(url), preview)
            expected_sunshine = {}
            for arch in sunshine_arches:
                url = f'{tool.SUNSHINE_DOWNLOAD}/v{sunshine_version}/' \
                      f'Sunshine_{sunshine_version}_{arch}.AppImage'
                expected_sunshine[arch] = expected_digest(url)
                self.assertIn(expected_digest(url), preview)
            expected_bridge = {}
            for arch in bridge_arches:
                url = f'{tool.BRIDGE_DOWNLOAD}/{bridge_version}/' \
                      f'moonlight-web-{arch}-unknown-linux-gnu.tar.gz'
                expected_bridge[arch] = expected_digest(url)
                self.assertIn(expected_digest(url), preview)
            self.assertEqual(host.read_text(encoding='utf-8'), original_host)
            self.assertEqual(stream.read_text(encoding='utf-8'), original_stream)
            self.assertEqual(len(opener.requests), 8)
            self.assertTrue(all(request['timeout'] == tool.TIMEOUT for request in opener.requests))
            self.assertTrue(all(size == tool.CHUNK_SIZE
                                for response in opener.responses for size in response.read_sizes))
            self.assertTrue(any(len(response.read_sizes) > 1 for response in opener.responses))

            opener = FakeOpener(respond)
            with patched_opener(opener), contextlib.redirect_stdout(StringIO()) as output:
                code = tool.main(['--sunshine', sunshine_version, '--bridge', bridge_version,
                                  '--fedora', '43,44', '--apply'], host_path=host, streaming_path=stream)
            self.assertEqual(code, 0)
            self.assertIn('Applied verified pinned asset updates.', output.getvalue())
            updated = tool.load_pinned(host, stream)
            self.assertEqual(updated['sunshine_version'], sunshine_version)
            self.assertEqual(updated['sunshine_rpms'], expected_rpms)
            self.assertEqual(updated['sunshine_assets'], expected_sunshine)
            self.assertEqual(updated['bridge_version'], bridge_version)
            self.assertEqual(updated['bridge_assets'], expected_bridge)
            compile(host.read_text(encoding='utf-8'), str(host), 'exec')
            compile(stream.read_text(encoding='utf-8'), str(stream), 'exec')

    def test_invalid_tags_urls_redirects_and_size_limits_are_rejected(self):
        for good in ('2026.914.233613', 'v3.0.2', 'abc_DEF-1.2'):
            self.assertEqual(tool.validate_version_tag(good), good)
        for bad in ('', '../evil', 'tag with space', 'tag/path', 'line\nbreak', 'x' * 129):
            with self.assertRaises(ValueError):
                tool.validate_version_tag(bad)
        for good in ('https://github.com/SunshineStream/Sunshine/releases/download/v1/a',
                     'https://api.github.com/repos/SunshineStream/Sunshine/releases/latest',
                     'https://release-assets.githubusercontent.com/path',
                     'https://objects.githubusercontent.com/path'):
            self.assertEqual(tool.validate_url(good), good)
        for bad in ('http://github.com/path', 'https://evil.example/path',
                    'https://github.com.evil.example/path', 'https://user:pass@github.com/path',
                    'https://githubusercontent.com/path', 'https://evilgithubusercontent.com/path',
                    'ftp://api.github.com/path'):
            with self.assertRaises(ValueError):
                tool.validate_url(bad)
        request = tool.Request('https://github.com/release')
        with self.assertRaises(ValueError):
            tool.SafeRedirect().redirect_request(request, None, 302, 'Found', {},
                                                 'https://evil.example/payload')
        with patch.object(tool, 'build_opener', side_effect=AssertionError('network used')):
            with contextlib.redirect_stdout(StringIO()), contextlib.redirect_stderr(StringIO()):
                self.assertEqual(tool.main(['--sunshine', '../bad']), 2)
                self.assertEqual(tool.main(['--bridge', 'bad tag']), 2)
                self.assertEqual(tool.main(['--sunshine', '2026.1', '--fedora', 'bad']), 2)
        body = b'abc' * 100
        opener = FakeOpener(lambda _url: body)
        with patched_opener(opener):
            self.assertEqual(tool.download_sha256('https://github.com/asset'),
                             hashlib.sha256(body).hexdigest())
        self.assertEqual(opener.requests[-1]['timeout'], tool.TIMEOUT)
        opener = FakeOpener(lambda _url: b'x' * 2048)
        with patched_opener(opener):
            with self.assertRaisesRegex(ValueError, 'size limit'):
                tool.download_sha256('https://github.com/asset', max_bytes=1024, timeout=7)
        self.assertEqual(opener.requests[-1]['timeout'], 7)
        opener = FakeOpener(lambda _url: FakeResponse(b'tiny', {'Content-Length':'99999'}))
        with patched_opener(opener):
            with self.assertRaisesRegex(ValueError, 'size limit'):
                tool.download_sha256('https://github.com/asset', max_bytes=1024)

    def test_apply_fails_loudly_on_duplicate_assignments_without_partial_changes(self):
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            host = work / 'host_dependencies.py'
            stream = work / 'streaming_provider.py'
            shutil.copyfile(tool.HOST_DEPENDENCIES, host)
            shutil.copyfile(tool.STREAMING_PROVIDER, stream)
            tool.load_pinned(host, stream)
            host.write_text(host.read_text(encoding='utf-8') + "SUNSHINE_VERSION = 'duplicate'\n",
                            encoding='utf-8')
            before = (host.read_bytes(), stream.read_bytes())
            with self.assertRaisesRegex(ValueError, 'exactly one SUNSHINE_VERSION'):
                tool.prepare_text_updates(sunshine=(
                    '2099.101.1',
                    {('43', 'x86_64'):'a' * 64},
                    {'x86_64':'b' * 64},
                ), host_path=host, streaming_path=stream)
            updates = tool.prepare_text_updates(bridge=('v9.1.0', {'x86_64':'c' * 64}),
                                                host_path=host, streaming_path=stream)
            with patch.object(tool.os, 'replace', side_effect=OSError('fixture failure')):
                with self.assertRaises(OSError):
                    tool.apply_text_updates(updates)
            self.assertEqual((host.read_bytes(), stream.read_bytes()), before)

    def test_build_release_excludes_development_tools(self):
        self.assertTrue(SCRIPT.is_file())
        self.assertNotIn('tools/', (ROOT / 'canonical_pyz_paths.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            pyz = build_release.build_pyz(build_release.current_version(), work)
            archive = build_release.build_release_zip(
                build_release.current_version(), pyz, work, experimental=True)
            with ZipFile(pyz) as package:
                names = package.namelist()
                self.assertFalse(any(name.startswith('tools/') or 'check_pinned_assets' in name
                                     for name in names))
            with ZipFile(archive) as package:
                names = package.namelist()
                self.assertFalse(any(name.startswith('tools/') or 'check_pinned_assets' in name
                                     for name in names))


if __name__ == '__main__':
    unittest.main()
