"""Discover and download packages published by the project's GitHub repository."""
from __future__ import annotations

import hashlib
from http.client import HTTPException
import json
import re
import threading
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import bcm_log
import bcm_paths
import release_manager as release

PAGE = release.REPOSITORY_URL + '/releases'
FEED = f'https://api.github.com/repos/{release.REPOSITORY}/releases'
INTERVAL = 24 * 3600
RETRY = 3600
PAGE_SIZE = 30
MAX_PAGES = 10
NOTES_LIMIT = 8000
DIGEST = re.compile(r'sha256:([a-f0-9]{64})')
DOWNLOAD_HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}

ORIGINS = {
    'published': 'Matches the package published on GitHub.',
    'different': 'This file differs from the one published on GitHub for this version. '
                 'Install it only if you built it yourself.',
    'unpublished': 'This version is not on the GitHub releases page. This is normal for a test build.',
    'unreachable': 'Not compared with GitHub because the releases page could not be reached.',
    'off': 'Not compared with GitHub because the version check is off in Settings.',
}


class _GitHubRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (target.scheme != 'https' or target.netloc not in self.hosts):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def cache_path(channel):
    return bcm_paths.cache_dir() / f'release-check-{channel}.json'


def published(rows):
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get('draft') is False]


def release_version(row):
    tag = row.get('tag_name')
    if not isinstance(tag, str) or not re.fullmatch('v' + release.RELEASE_VERSION, tag):
        return ''
    version = tag[1:]
    if row.get('prerelease') is (release.version_channel(version) == 'experimental'):
        return version
    return ''


def _assets(row):
    values = row.get('assets')
    return [asset for asset in values if isinstance(asset, dict)] if isinstance(values, list) else []


def _package(row, version):
    name = f'bazzite-companion-{version}.pyz'
    url = f'{PAGE}/download/v{version}/{name}'
    matches = [asset for asset in _assets(row) if asset.get('name') == name]
    if len(matches) != 1:
        return None
    asset, = matches
    digest = DIGEST.fullmatch(str(asset.get('digest', '')))
    size = asset.get('size')
    if (asset.get('state') != 'uploaded' or asset.get('browser_download_url') != url or not digest
            or type(size) is not int or not 1 <= size <= release.MAX_ARCHIVE_BYTES):
        return None
    return {'version': version, 'channel': release.version_channel(version), 'url': url,
            'name': name, 'sha256': digest[1], 'size': size, 'notes': str(row.get('body') or '')[:NOTES_LIMIT]}


def newest(rows, channel):
    candidates = []
    for row in published(rows):
        version = release_version(row)
        if version and release.version_channel(version) == channel:
            package = _package(row, version)
            if package:
                candidates.append(package)
    return max(candidates, key=lambda item: release.version_order(item['version']), default=None)


def fetch():
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'bazzite-companion'}
    opener = build_opener(_GitHubRedirect({'api.github.com'}))
    rows = []
    for page in range(1, MAX_PAGES + 1):
        request = Request(f'{FEED}?per_page={PAGE_SIZE}&page={page}', headers=headers)
        with opener.open(request, timeout=6) as response:
            data = response.read(2_000_001)
            more = 'rel="next"' in response.headers.get('Link', '')
        if len(data) > 2_000_000:
            raise ValueError('The release list is too large.')
        items = json.loads(data)
        if not isinstance(items, list):
            raise ValueError('GitHub returned an invalid release list.')
        rows.extend(items)
        if not more:
            break
    return rows


def download(package, path):
    """Stream an exact release asset into private staging before any installation."""
    request = Request(package['url'], headers={'User-Agent': 'bazzite-companion',
                                               'Accept-Encoding': 'identity'})
    received = 0
    digest = hashlib.sha256()
    deadline = time.monotonic() + 90
    with build_opener(_GitHubRedirect(DOWNLOAD_HOSTS)).open(request, timeout=10) as response:
        with path.open('xb') as output:
            path.chmod(0o600)
            while chunk := response.read1(128 * 1024):
                received += len(chunk)
                if received > package['size'] or time.monotonic() > deadline:
                    raise ValueError('The download exceeded the expected size or time limit.')
                output.write(chunk)
                digest.update(chunk)
    if received != package['size'] or digest.hexdigest() != package['sha256']:
        raise ValueError('The download is incomplete or fails GitHub’s SHA-256 verification. Check again and retry.')


def compare(rows, version, channel, hashes):
    known = False
    for row in published(rows):
        matches = release_version(row) == version and release.version_channel(version) == channel
        legacy = (version == '1.5.0' and channel == 'stable' and row.get('tag_name') == 'v1.5.0'
                  and row.get('prerelease') is True)
        if not (matches or legacy):
            continue
        for asset in _assets(row):
            digest = DIGEST.fullmatch(str(asset.get('digest', '')))
            if not digest or not str(asset.get('name', '')).lower().endswith(('.pyz', '.zip')):
                continue
            if digest[1] in hashes:
                return 'published'
            known = True
    return 'different' if known else 'unpublished'


def origin(package, plan, enabled=True):
    """Report GitHub provenance for a manual file, including local test builds."""
    state = 'off'
    if enabled:
        with open(package, 'rb') as stream:
            hashes = {plan['sha256'], hashlib.file_digest(stream, 'sha256').hexdigest()}
        try:
            state = compare(fetch(), plan['version'], plan['channel'], hashes)
        except (OSError, ValueError, HTTPException) as error:
            bcm_log.record('updates', 'origin-check-failed', error)
            state = 'unreachable'
    return {'state': state, 'message': ORIGINS[state]}


def _cached_release(channel, now):
    try:
        saved = json.loads(cache_path(channel).read_text(encoding='utf-8'))
        checked, latest = saved['checked'], saved['latest']
        if (saved['channel'] == channel and type(checked) in (int, float) and 0 <= checked <= now
                and (latest == '' or release.version_channel(latest) == channel)):
            failed = bool(saved.get('failed'))
            attempt = saved.get('attempt', checked)
            if type(attempt) in (int, float) and checked <= attempt <= now:
                # Earlier failed entries timestamped the attempt as a successful check.
                success = 0 if failed and 'attempt' not in saved else checked
                return success, latest, str(saved.get('notes', ''))[:NOTES_LIMIT], failed, attempt
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return 0, '', '', False, 0


_check_lock = threading.Lock()


def status(enabled, *, force=False, now=None, channel=None, reopen=False):
    # The login tray and the first WebView can start at the same time.
    requested = time.time() if now is None else now
    with _check_lock:
        return _status(enabled, force=force, now=now, channel=channel, reopen=reopen, requested=requested)


def _status(enabled, *, force=False, now=None, channel=None, reopen=False, requested=None):
    """Refresh release metadata daily on the running Manager's channel."""
    live_clock = now is None
    now = time.time() if live_clock else now
    installed = release.installed_version() or release.VERSION
    current = release.version_channel(installed)
    if channel is None:
        channel = current
    if channel not in ('stable', 'experimental'):
        raise ValueError('Choose Stable or Experimental.')
    switching = channel != current
    checked, latest, notes, failed, attempt = _cached_release(channel, now)
    interval = (300 if failed else 60) if reopen else (RETRY if failed else INTERVAL)
    # A request queued behind another real check can consume its result.
    refreshed = bool(attempt and live_clock and requested and attempt >= requested)
    if (force and not refreshed) or (enabled and (not attempt or now - attempt >= interval)):
        try:
            package = newest(fetch(), channel)
            latest, notes = (package['version'], package['notes']) if package else ('', '')
            failed = False
            now = time.time() if live_clock else now
            checked = now
        except (OSError, ValueError, HTTPException) as error:
            now = time.time() if live_clock else now
            failed = True
            bcm_log.record('updates', 'release-check-failed', error)
        try:
            path = cache_path(channel)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            data = {'channel': channel, 'checked': checked, 'attempt': now, 'latest': latest, 'notes': notes, 'failed': failed}
            release._atomic_bytes(path, json.dumps(data).encode(), 0o600)
        except OSError as error:
            bcm_log.record('updates', 'release-cache-failed', error)
    baseline = release.version_order(installed)
    if channel == release.CHANNEL:
        baseline = max(baseline, release.version_order(release.VERSION))
    available = bool(latest) and (switching or release.version_order(latest) > baseline)
    can_download = False
    if available:
        try:
            release.check_update_version({'app_id': release.APP_ID, 'version': latest, 'channel': channel},
                                         newer_only=True, switch_from=installed if switching else None)
            can_download = True
        except (OSError, ValueError):
            pass
    return {'enabled': enabled, 'channel': channel, 'latest': latest, 'notes': notes,
            'available': available, 'canDownload': can_download and not failed and (enabled or not switching),
            'switching': switching, 'installedChannel': current,
            'checked': int(checked), 'failed': failed, 'page': PAGE}
