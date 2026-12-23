"""Read the public GitHub releases: newer versions and the published file hashes.

Nothing is downloaded or installed. GitHub computes the SHA-256 of every release
file, so maintainers have no key or checksum file to manage.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import bcm_log
import bcm_paths
import release_manager
import remote_access

FEED = 'https://api.github.com/repos/marcog1995/bazzite-companion/releases?per_page=20'
PAGE = 'https://github.com/marcog1995/bazzite-companion/releases'
INTERVAL = 24 * 3600
RETRY = 3600
TAG = re.compile(r'v?((?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))')


ORIGINS = {
    'published': 'Matches the file published on GitHub.',
    'different': 'This file differs from the one published on GitHub for this version. '
                 'Install it only if you built it yourself.',
    'unpublished': 'This version is not on the GitHub releases page. This is normal for a test build.',
    'unreachable': 'Not compared with GitHub because the releases page could not be reached.',
    'off': 'Not compared with GitHub because the version check is off in Settings.',
}


class _SameHost(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != 'https' or target.hostname != 'api.github.com':
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def cache_path():
    return bcm_paths.cache_dir() / 'release-check.json'


def published(rows):
    """Return the release rows that people can download."""
    return [row for row in rows if isinstance(row, dict) and not row.get('draft')] if isinstance(rows, list) else []


def newest(rows):
    """Return the highest published stable version, ignoring drafts and unknown tags."""
    found = []
    for row in published(rows):
        if row.get('prerelease'):
            continue
        match = TAG.fullmatch(str(row.get('tag_name', '')))
        if match:
            found.append(match[1])
    return max(found, key=release_manager.version_tuple, default='')


def fetch():
    request = Request(FEED, headers={'Accept':'application/vnd.github+json', 'User-Agent':'bazzite-companion'})
    with build_opener(_SameHost).open(request, timeout=6) as response:
        data = response.read(1_000_001)
    if len(data) > 1_000_000:
        raise ValueError('The release list is too large.')
    return json.loads(data)


def compare(rows, version, hashes):
    """Compare a package with the files of its release. Experimental releases count too."""
    known = False
    for row in published(rows):
        match = TAG.fullmatch(str(row.get('tag_name', '')))
        if not match or match[1] != version:
            continue
        for asset in row.get('assets') or []:
            digest = asset.get('digest') if isinstance(asset, dict) else None
            if not isinstance(digest, str) or not str(asset.get('name', '')).lower().endswith(('.pyz', '.zip')):
                continue
            if digest.lower() in {'sha256:' + value for value in hashes}:
                return 'published'
            known = True
    return 'different' if known else 'unpublished'


def origin(package, plan, enabled=True):
    """Tell where a selected package comes from. This informs the person and never blocks a test build."""
    if not enabled:
        state = 'off'
    else:
        with open(package, 'rb') as stream:
            # For a ZIP the plan holds the hash of the Manager inside it.
            hashes = {plan['sha256'], hashlib.file_digest(stream, 'sha256').hexdigest()}
        try:
            state = compare(fetch(), plan['version'], hashes)
        except (OSError, ValueError) as error:
            bcm_log.record('updates', 'origin-check-failed', error)
            state = 'unreachable'
    return {'state':state, 'message':ORIGINS[state]}


def status(enabled, *, force=False, now=None):
    """Return the cached answer and refresh it once a day while checks are enabled."""
    now = time.time() if now is None else now
    try:
        saved = remote_access.read(cache_path(), {})
    except (OSError, ValueError):
        saved = {}
    checked, latest = saved.get('checked', 0), saved.get('latest', '')
    if type(checked) not in (int, float) or not 0 <= checked <= now or not TAG.fullmatch(str(latest) or '0.0.0'):
        checked, latest = 0, ''
    due = now - checked >= (RETRY if saved.get('failed') else INTERVAL)
    failed = bool(saved.get('failed'))
    if force or (enabled and due):
        try:
            latest, failed = newest(fetch()), False
        except (OSError, ValueError) as error:
            failed = True
            bcm_log.record('updates', 'release-check-failed', error)
        checked = now
        try:
            path = cache_path()
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            release_manager._atomic_bytes(path, json.dumps(
                {'checked':checked, 'latest':latest, 'failed':failed}).encode(), 0o600)
        except OSError as error:
            bcm_log.record('updates', 'release-cache-failed', error)
    available = bool(latest) and release_manager.version_tuple(latest) > release_manager.version_tuple(release_manager.VERSION)
    return {'enabled':enabled, 'latest':latest, 'available':available, 'checked':int(checked),
            'failed':failed, 'page':PAGE}
