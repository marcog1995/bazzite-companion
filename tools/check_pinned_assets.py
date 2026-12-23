#!/usr/bin/env python3
"""Check and refresh pinned Sunshine and Moonlight Web Stream asset digests."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
HOST_DEPENDENCIES = ROOT / 'sources' / 'host_dependencies.py'
STREAMING_PROVIDER = ROOT / 'sources' / 'streaming_provider.py'
API_BASE = 'https://api.github.com/repos'
SUNSHINE_REPO = 'SunshineStream/Sunshine'
BRIDGE_REPO = 'MrCreativ3001/moonlight-web-stream'
SUNSHINE_DOWNLOAD = 'https://github.com/SunshineStream/Sunshine/releases/download'
BRIDGE_DOWNLOAD = 'https://github.com/MrCreativ3001/moonlight-web-stream/releases/download'
VERSION_TAG = re.compile(r'^[0-9A-Za-z._-]+$')
FEDORA_VERSION = re.compile(r'^[0-9]{1,3}$')
DIGEST = re.compile(r'^[0-9a-f]{64}$')
TIMEOUT = 30
CHUNK_SIZE = 65_536
MAX_ASSET_BYTES = 120 * 1024 * 1024
MAX_JSON_BYTES = 1_048_576
USER_AGENT = 'bazzite-companion-asset-check'


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        validate_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


def validate_version_tag(tag):
    if not isinstance(tag, str) or not tag or len(tag) > 128 or not VERSION_TAG.fullmatch(tag):
        raise ValueError('Invalid version tag. Use only letters, digits, dots, underscores and hyphens.')
    return tag


def validate_url(url):
    if not isinstance(url, str) or not url or len(url) > 2048:
        raise ValueError('Invalid URL.')
    parsed = urlsplit(url)
    try:
        port = parsed.port
    except ValueError:
        raise ValueError('Invalid URL port.') from None
    if parsed.scheme != 'https' or parsed.username or parsed.password or port not in (None, 443):
        raise ValueError('Only HTTPS GitHub URLs without credentials are allowed.')
    host = (parsed.hostname or '').lower()
    if host in ('github.com', 'api.github.com') and parsed.path.startswith('/'):
        return url
    if (host.endswith('.githubusercontent.com') and host != '.githubusercontent.com'
            and parsed.path.startswith('/')):
        return url
    raise ValueError(f'Disallowed URL host: {host or "missing"}.')


def normalize_sunshine_version(version):
    validate_version_tag(version)
    value = version[1:] if version.startswith('v') else version
    validate_version_tag(value)
    if not value:
        raise ValueError('Invalid version tag.')
    return value


def normalize_bridge_version(version):
    validate_version_tag(version)
    value = version[1:] if version.startswith('v') else version
    validate_version_tag(value)
    if not value:
        raise ValueError('Invalid version tag.')
    return 'v' + value


def _http_error(error, label):
    code = getattr(error, 'code', '?')
    if hasattr(error, 'close'):
        error.close()
    return ValueError(f'{label} failed (HTTP {code}).')


def fetch_json(url, *, max_bytes=MAX_JSON_BYTES, timeout=TIMEOUT):
    validate_url(url)
    request = Request(url, headers={'Accept':'application/vnd.github+json', 'User-Agent':USER_AGENT})
    try:
        with build_opener(SafeRedirect()).open(request, timeout=timeout) as response:
            payload = response.read(max_bytes + 1)
    except HTTPError as error:
        raise _http_error(error, 'GitHub API request') from None
    except (URLError, OSError):
        raise ValueError('GitHub API request could not be completed.') from None
    if len(payload) > max_bytes:
        raise ValueError('GitHub API response exceeded the size limit.')
    try:
        return json.loads(payload.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError('GitHub API returned invalid JSON.') from None


def download_sha256(url, *, max_bytes=MAX_ASSET_BYTES, timeout=TIMEOUT):
    validate_url(url)
    request = Request(url, headers={'User-Agent':USER_AGENT})
    digest = hashlib.sha256()
    total = 0
    try:
        with build_opener(SafeRedirect()).open(request, timeout=timeout) as response:
            headers = getattr(response, 'headers', None)
            if headers is not None and hasattr(headers, 'get'):
                try:
                    length = int(headers.get('Content-Length') or headers.get('content-length'))
                except (TypeError, ValueError):
                    length = None
                if length is not None and length > max_bytes:
                    raise ValueError('Asset exceeded the download size limit.')
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError('Asset exceeded the download size limit.')
                digest.update(chunk)
    except HTTPError as error:
        raise _http_error(error, 'Asset download') from None
    except (URLError, OSError):
        raise ValueError('Asset download could not be completed.') from None
    return digest.hexdigest()


def fetch_latest_tag(repo):
    payload = fetch_json(f'{API_BASE}/{repo}/releases/latest')
    if not isinstance(payload, dict) or not isinstance(payload.get('tag_name'), str):
        raise ValueError(f'GitHub release response for {repo} is missing tag_name.')
    return validate_version_tag(payload['tag_name'])


def _version_pattern(name):
    return re.compile(rf"^{re.escape(name)}\s*=\s*(['\"])(?P<value>[^'\"]+)\1\s*$", re.M)


def _dict_pattern(name):
    return re.compile(rf"^{re.escape(name)}\s*=\s*\{{(?P<body>.*?)^\}}", re.M | re.S)


def _only_match(pattern, text, name, path):
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise ValueError(f'Expected exactly one {name} assignment in {path}, found {len(matches)}.')
    return matches[0]


def _read_version(name, text, path):
    value = _only_match(_version_pattern(name), text, name, path).group('value')
    return validate_version_tag(value)


def _read_dict(name, text, path):
    body = _only_match(_dict_pattern(name), text, name, path).group('body')
    try:
        value = ast.literal_eval('{' + body + '}')
    except (SyntaxError, ValueError):
        raise ValueError(f'Invalid {name} dictionary in {path}.') from None
    if not isinstance(value, dict):
        raise ValueError(f'Invalid {name} dictionary in {path}.')
    for key, digest in value.items():
        if name == 'SUNSHINE_RPMS':
            valid_key = (isinstance(key, tuple) and len(key) == 2
                         and all(isinstance(part, str) and part for part in key))
        else:
            valid_key = isinstance(key, str) and bool(key)
        if not valid_key or not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise ValueError(f'Invalid {name} entry in {path}.')
    return value


def load_pinned(host_path=HOST_DEPENDENCIES, streaming_path=STREAMING_PROVIDER):
    host_path, streaming_path = Path(host_path), Path(streaming_path)
    host_text = host_path.read_text(encoding='utf-8')
    stream_text = streaming_path.read_text(encoding='utf-8')
    return {
        'sunshine_version': _read_version('SUNSHINE_VERSION', host_text, host_path),
        'sunshine_rpms': _read_dict('SUNSHINE_RPMS', host_text, host_path),
        'bridge_version': _read_version('BRIDGE_VERSION', stream_text, streaming_path),
        'bridge_assets': _read_dict('BRIDGE_ASSETS', stream_text, streaming_path),
        'sunshine_assets': _read_dict('SUNSHINE_ASSETS', stream_text, streaming_path),
    }


def _strip_v(tag):
    return tag[1:] if tag.startswith('v') else tag


def check_pinned(host_path=HOST_DEPENDENCIES, streaming_path=STREAMING_PROVIDER, *, out=print):
    pinned = load_pinned(host_path, streaming_path)
    latest_sunshine = fetch_latest_tag(SUNSHINE_REPO)
    latest_bridge = fetch_latest_tag(BRIDGE_REPO)
    result = {}
    for key, label, current, latest in (
        ('sunshine', 'Sunshine', pinned['sunshine_version'], latest_sunshine),
        ('bridge', 'Moonlight Web Stream', pinned['bridge_version'], latest_bridge),
    ):
        current_state = _strip_v(current) == _strip_v(latest)
        state = 'up to date' if current_state else 'update available'
        out(f'{label}: pinned {current}, latest {latest} — {state}')
        result[key] = {'pinned':current, 'latest':latest, 'updateAvailable':not current_state}
    return result


def format_version(name, value):
    return f'{name} = {value!r}'


def format_rpms(mapping):
    lines = ['SUNSHINE_RPMS = {']
    for (fedora, arch), digest in mapping.items():
        lines.append(f'    ({fedora!r},{arch!r}): {digest!r},')
    lines.append('}')
    return '\n'.join(lines)


def format_assets(name, mapping):
    lines = [f'{name} = {{']
    for arch, digest in mapping.items():
        lines.append(f'    {arch!r}: {digest!r},')
    lines.append('}')
    return '\n'.join(lines)


def _replace_assignment(name, kind, replacement, text, path):
    pattern = _version_pattern(name) if kind == 'version' else _dict_pattern(name)
    match = _only_match(pattern, text, name, path)
    return text[:match.start()] + replacement + text[match.end():]


def prepare_text_updates(*, sunshine=None, bridge=None,
                         host_path=HOST_DEPENDENCIES, streaming_path=STREAMING_PROVIDER):
    host_path, streaming_path = Path(host_path), Path(streaming_path)
    host_text = host_path.read_text(encoding='utf-8')
    stream_text = streaming_path.read_text(encoding='utf-8')
    updates = {}
    if sunshine is not None:
        version, rpms, assets = sunshine
        new_host = _replace_assignment('SUNSHINE_VERSION', 'version',
            format_version('SUNSHINE_VERSION', version), host_text, host_path)
        new_host = _replace_assignment('SUNSHINE_RPMS', 'dict',
            format_rpms(rpms), new_host, host_path)
        new_stream = _replace_assignment('SUNSHINE_ASSETS', 'dict',
            format_assets('SUNSHINE_ASSETS', assets), stream_text, streaming_path)
        updates[host_path] = new_host
        updates[streaming_path] = new_stream
    if bridge is not None:
        version, assets = bridge
        base = updates.get(streaming_path, stream_text)
        new_stream = _replace_assignment('BRIDGE_VERSION', 'version',
            format_version('BRIDGE_VERSION', version), base, streaming_path)
        new_stream = _replace_assignment('BRIDGE_ASSETS', 'dict',
            format_assets('BRIDGE_ASSETS', assets), new_stream, streaming_path)
        updates[streaming_path] = new_stream
    for path, text in updates.items():
        compile(text, str(path), 'exec')
    return updates


def apply_text_updates(updates):
    staged = []
    originals = {}
    try:
        for path, text in updates.items():
            path = Path(path)
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'Refusing to update an unsafe source path: {path}')
            compile(text, str(path), 'exec')
            mode = path.stat().st_mode & 0o777
            originals[path] = (path.read_bytes(), mode)
            fd, tmp_name = tempfile.mkstemp(prefix='.check-pinned-', dir=path.parent)
            tmp = Path(tmp_name)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8', newline='') as handle:
                    handle.write(text)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(tmp, mode)
            except Exception:
                tmp.unlink(missing_ok=True)
                raise
            staged.append((path, tmp))
        replaced = []
        try:
            for path, tmp in staged:
                os.replace(tmp, path)
                replaced.append(path)
        except Exception:
            for path in replaced:
                data, mode = originals[path]
                try:
                    fd, restore_name = tempfile.mkstemp(prefix='.check-pinned-restore-', dir=path.parent)
                    restore = Path(restore_name)
                    with os.fdopen(fd, 'wb') as handle:
                        handle.write(data)
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.chmod(restore, mode)
                    os.replace(restore, path)
                except OSError:
                    pass
            raise
    finally:
        for _path, tmp in staged:
            tmp.unlink(missing_ok=True)


def _arches(mapping, tuple_keys=False):
    values = [key[1] for key in mapping] if tuple_keys else list(mapping)
    arches = list(dict.fromkeys(values)) or ['x86_64', 'aarch64']
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+', arch) for arch in arches):
        raise ValueError('Invalid architecture name in pinned asset tables.')
    return arches


def parse_fedoras(value, fallback):
    if value is None:
        fedoras = sorted({fedora for fedora, _arch in fallback}, key=lambda item: (int(item), item))
    else:
        parts = [part.strip() for part in value.split(',')]
        if not parts or any(not FEDORA_VERSION.fullmatch(part) for part in parts):
            raise ValueError('Use comma-separated Fedora release numbers such as 43,44.')
        fedoras = sorted(set(parts), key=lambda item: (int(item), item))
    if not fedoras:
        raise ValueError('Choose at least one Fedora release.')
    return fedoras


def _sunshine_update(version, fedoras, pinned):
    value = normalize_sunshine_version(version)
    tag = 'v' + value
    rpms = {}
    for fedora in fedoras:
        for arch in _arches(pinned['sunshine_rpms'], tuple_keys=True):
            asset = f'Sunshine-{value}-1.fc{fedora}.{arch}.rpm'
            rpms[(fedora, arch)] = download_sha256(f'{SUNSHINE_DOWNLOAD}/{tag}/{asset}')
    assets = {}
    for arch in _arches(pinned['sunshine_assets']):
        asset = f'Sunshine_{value}_{arch}.AppImage'
        assets[arch] = download_sha256(f'{SUNSHINE_DOWNLOAD}/{tag}/{asset}')
    return value, rpms, assets


def _bridge_update(version, pinned):
    value = normalize_bridge_version(version)
    assets = {}
    for arch in _arches(pinned['bridge_assets']):
        asset = f'moonlight-web-{arch}-unknown-linux-gnu.tar.gz'
        assets[arch] = download_sha256(f'{BRIDGE_DOWNLOAD}/{value}/{asset}')
    return value, assets


def _print_preview(sunshine=None, bridge=None):
    if sunshine is not None:
        version, rpms, assets = sunshine
        print('# sources/host_dependencies.py')
        print(format_version('SUNSHINE_VERSION', version))
        print(format_rpms(rpms))
        print('# sources/streaming_provider.py')
        print(format_assets('SUNSHINE_ASSETS', assets))
    if bridge is not None:
        if sunshine is None:
            print('# sources/streaming_provider.py')
        version, assets = bridge
        print(format_version('BRIDGE_VERSION', version))
        print(format_assets('BRIDGE_ASSETS', assets))


def build_parser():
    parser = argparse.ArgumentParser(
        description='Check upstream Sunshine and Moonlight Web Stream releases and refresh pinned SHA-256 tables.')
    parser.add_argument('--check', action='store_true',
                        help='Compare pinned versions with the latest GitHub release tags (default).')
    parser.add_argument('--sunshine', metavar='VERSION',
                        help='Sunshine release version to checksum, for example 2026.914.233613.')
    parser.add_argument('--bridge', metavar='VERSION',
                        help='Moonlight Web Stream release version to checksum, for example v3.0.2.')
    parser.add_argument('--fedora', metavar='LIST',
                        help='Comma-separated Fedora releases for Sunshine RPMs, for example 43,44,45,46,47.')
    parser.add_argument('--apply', action='store_true',
                        help='Atomically update the verified constants in sources/.')
    return parser


def main(argv=None, *, host_path=HOST_DEPENDENCIES, streaming_path=STREAMING_PROVIDER):
    args = build_parser().parse_args(argv)
    try:
        if args.fedora is not None and not args.sunshine:
            raise ValueError('--fedora requires --sunshine.')
        if args.apply and not (args.sunshine or args.bridge):
            raise ValueError('--apply requires --sunshine and/or --bridge.')
        if args.check and (args.sunshine or args.bridge or args.apply):
            raise ValueError('--check cannot be combined with update options.')
        if not args.check and not (args.sunshine or args.bridge):
            args.check = True
        if args.check:
            check_pinned(host_path, streaming_path)
            return 0
        pinned = load_pinned(host_path, streaming_path)
        sunshine = None
        bridge = None
        if args.sunshine:
            fedoras = parse_fedoras(args.fedora, pinned['sunshine_rpms'])
            sunshine = _sunshine_update(args.sunshine, fedoras, pinned)
        if args.bridge:
            bridge = _bridge_update(args.bridge, pinned)
        updates = prepare_text_updates(sunshine=sunshine, bridge=bridge,
                                       host_path=host_path, streaming_path=streaming_path)
        _print_preview(sunshine, bridge)
        if args.apply:
            apply_text_updates(updates)
            print('Applied verified pinned asset updates.')
        return 0
    except (ValueError, OSError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
