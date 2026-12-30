"""Validate release tags and promote only complete, verified GitHub release assets."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
GIT = ('git', '-C', str(ROOT), '-c', f'safe.directory={ROOT}')
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'sources'))

from build_release import release_metadata, verify_build
import release_manager as release


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def gh_api(endpoint, *, method='GET', payload=None, paginate=False):
    args = ['gh', 'api', '--method', method, endpoint]
    if paginate:
        args += ['--paginate', '--slurp']
    if payload is None:
        return json.loads(command(*args))
    process = subprocess.run([*args, '--input', '-'], input=json.dumps(payload),
                             capture_output=True, text=True, check=True)
    return json.loads(process.stdout)


def tagspec(tag):
    metadata = release_metadata()
    channel = release.release_channel(metadata)
    version = metadata['version']
    if tag != 'v' + version:
        raise ValueError(f'Tag must match the source manifest: v{version}.')
    changelog = (ROOT / 'changelog.md').read_text(encoding='utf-8')
    match = re.search(rf'^## {re.escape(version)}\n(.*?)(?=^## |\Z)', changelog, re.M | re.S)
    if not match or not match[1].strip():
        raise ValueError(f'Add a nonempty changelog section for {version}.')
    return version, channel, match[1].strip()


def check_commit(sha, repo):
    if repo != release.REPOSITORY or not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('Release automation requires the canonical repository and an exact commit.')
    if command(*GIT, 'rev-parse', 'HEAD') != sha:
        raise ValueError('The checked-out commit does not match the tag event.')


def check_tag(tag, sha, repo):
    check_commit(sha, repo)
    _, channel, _ = tagspec(tag)
    branch = release.RELEASE_BRANCHES[channel]
    url = release.REPOSITORY_URL + '.git'
    command(*GIT, 'fetch', '--no-tags', url, f'refs/heads/{branch}')
    if subprocess.run([*GIT, 'merge-base', '--is-ancestor', sha, 'FETCH_HEAD'], check=False).returncode:
        raise ValueError(f'The tagged commit must belong to {branch}.')
    if channel == 'stable' and command(*GIT, 'ls-tree', '--name-only', 'HEAD', '--',
                                      'AGENTS.md', 'PLAN.md', '.agents', 'archive'):
        raise ValueError('Remove Experimental collaboration files from the Stable release tree.')


def verify_remote_tag(tag, sha):
    ref = f'refs/tags/{tag}'
    rows = command(*GIT, 'ls-remote', release.REPOSITORY_URL + '.git', ref, ref + '^{}')
    refs = {name: commit for commit, name in (line.split() for line in rows.splitlines())}
    if refs.get(ref + '^{}', refs.get(ref)) != sha:
        raise ValueError('The GitHub tag no longer identifies the tested commit.')


def file_digest(path):
    with path.open('rb') as handle:
        return 'sha256:' + hashlib.file_digest(handle, 'sha256').hexdigest()


def missing_assets(row, expected):
    matched = set()
    for asset in row['assets']:
        name = asset['name']
        if (name in matched or name not in expected or
                (asset['state'], asset['size'], asset.get('digest')) != ('uploaded', *expected[name])):
            raise ValueError(f'Unexpected asset or digest in the existing release: {name}.')
        matched.add(name)
    return expected.keys() - matched


def publish(tag, sha, repo, folder):
    check_tag(tag, sha, repo)
    version, channel, notes = tagspec(tag)
    verify_remote_tag(tag, sha)
    pyz, archive = (folder / f'bazzite-companion-{version}.{ext}' for ext in ('pyz', 'zip'))
    if set(folder.iterdir()) != {pyz, archive}:
        raise ValueError('The verification job must provide exactly the PYZ and ZIP.')
    verify_build(pyz, archive, version)
    expected = {path.name: (path.stat().st_size, file_digest(path)) for path in (pyz, archive)}
    checksum = pyz.with_suffix('.sha256')
    checksum.write_text(''.join(f'{digest[7:]}  {name}\n' for name,(_,digest) in expected.items()), encoding='ascii')
    expected[checksum.name] = (checksum.stat().st_size, file_digest(checksum))
    endpoint = f'repos/{repo}/releases'
    releases = [row for page in gh_api(endpoint + '?per_page=100', paginate=True) for row in page]
    rows = [row for row in releases if row['tag_name'] == tag]
    if len(rows) > 1:
        raise ValueError('More than one release uses this tag.')
    prerelease = channel == 'experimental'
    marker = f'<!-- bazzite-companion-release:{sha} -->'
    if rows:
        row, = rows
    else:
        row = gh_api(endpoint, method='POST', payload={
            'tag_name': tag, 'target_commitish': sha, 'name': f'Bazzite Companion {version}',
            'body': notes + f'\n\nSource commit: `{sha}`\n\n{marker}\n',
            'draft': True, 'prerelease': prerelease, 'make_latest': 'false',
        })
    if row['prerelease'] is not prerelease or marker not in (row['body'] or ''):
        raise ValueError('The existing release has different channel or source metadata.')
    missing = missing_assets(row, expected)
    if not row['draft']:
        if missing:
            raise ValueError('The published release is incomplete. Publish a corrective version.')
        print(row['html_url'])
        return
    if missing:
        command('gh', 'release', 'upload', tag, '--repo', repo,
                *(str(folder / name) for name in sorted(missing)))
    address = f'{endpoint}/{row["id"]}'
    draft = gh_api(address)
    if (not draft['draft'] or draft['prerelease'] is not prerelease
            or marker not in (draft['body'] or '') or missing_assets(draft, expected)):
        raise ValueError('GitHub did not verify both release assets and their checksum.')
    verify_remote_tag(tag, sha)
    newer_stable = any(
        re.fullmatch('v' + release.RELEASE_VERSION, existing['tag_name'])
        and release.version_channel(existing['tag_name'][1:]) == 'stable'
        and release.version_order(existing['tag_name'][1:]) > release.version_order(version)
        for existing in releases if not existing['draft'] and not existing['prerelease']
    )
    published = gh_api(address, method='PATCH', payload={
        'draft': False, 'prerelease': prerelease,
        'make_latest': 'false' if prerelease or newer_stable else 'true',
    })
    if published['draft'] or published['prerelease'] is not prerelease or missing_assets(published, expected):
        raise ValueError('GitHub did not return the expected published release.')
    print(published['html_url'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('check', 'publish'))
    parser.add_argument('tag')
    parser.add_argument('sha')
    parser.add_argument('repository')
    parser.add_argument('--assets', type=Path)
    args = parser.parse_args()
    if args.operation == 'check':
        check_tag(args.tag, args.sha, args.repository)
    elif args.assets:
        publish(args.tag, args.sha, args.repository, args.assets)
    else:
        parser.error('Publication requires the verified assets directory.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
