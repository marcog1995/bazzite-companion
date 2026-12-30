"""Read-only rpm-ostree deployment inventory."""
from __future__ import annotations

import json
import subprocess

def _package_item_name(value):
    if not isinstance(value, str):
        return ''
    item = value.strip()
    if not item:
        return ''
    if ':' in item:
        prefix, rest = item.split(':', 1)
        if prefix.lower() in ('digest', 'sha256', 'sha512') or '/' in rest:
            item = rest
    item = item.rsplit('/', 1)[-1]
    if item.lower().endswith('.rpm'):
        item = item[:-4]
    return item


def _local_rpm_name(value):
    item = _package_item_name(value)
    if not item:
        return ''
    if '.' in item:
        stem, _arch = item.rsplit('.', 1)
        if '-' in stem:
            rest, _release = stem.rsplit('-', 1)
            if '-' in rest:
                name, _version = rest.rsplit('-', 1)
                if name:
                    return name
    return item


def _package_names(values):
    names = set()
    if isinstance(values, (list, tuple, set)):
        for value in values:
            if isinstance(value, str):
                name = _local_rpm_name(value)
                if name:
                    names.add(name)
    return names


def _replacement_data(values):
    removed, present = set(), set()
    if not isinstance(values, (list, tuple)):
        return {'removed': removed, 'present': present}
    for item in values:
        if isinstance(item, str):
            name = _local_rpm_name(item)
            if name:
                present.add(name)
            continue
        if not isinstance(item, dict):
            continue
        from_name = next((item[key] for key in ('from', 'replaced', 'original', 'base')
                          if isinstance(item.get(key), str)), '')
        to_name = next((item[key] for key in ('to', 'replacement', 'local', 'new')
                        if isinstance(item.get(key), str)), '')
        if from_name and to_name and _local_rpm_name(from_name) != _local_rpm_name(to_name):
            removed.add(_local_rpm_name(from_name))
            present.add(_local_rpm_name(to_name))
        elif from_name or to_name:
            name = _local_rpm_name(from_name or to_name)
            if name:
                present.add(name)
        else:
            for key in ('name', 'package'):
                if isinstance(item.get(key), str):
                    name = _local_rpm_name(item[key])
                    if name:
                        present.add(name)
    return {'removed': removed, 'present': present}


def _deployment_info(deployment):
    if not isinstance(deployment, dict):
        deployment = {}
    requested = _package_names(deployment.get('requested-packages', []))
    packages = _package_names(deployment.get('packages', []))
    local = {_local_rpm_name(value) for value in deployment.get('requested-local-packages', [])
             if isinstance(value, str)}
    local.discard('')
    replacements = _replacement_data(deployment.get('base-local-replacements', []))
    requested_replacements = _replacement_data(deployment.get('requested-base-local-replacements', []))
    replacements['removed'].update(requested_replacements['removed'])
    replacements['present'].update(requested_replacements['present'])
    removals = _package_names(deployment.get('requested-base-removals', []))
    removals.update(_package_names(deployment.get('base-removals', [])))
    return {
        'requested': requested,
        'packages': packages,
        'local': local,
        'layers': requested | packages | local,
        'repoLayers': requested | packages,
        'removals': removals,
        'replacements': replacements,
    }


def _empty_deployment_info():
    return {'requested': set(), 'packages': set(), 'local': set(), 'layers': set(),
            'repoLayers': set(), 'removals': set(),
            'replacements': {'removed': set(), 'present': set()}}


def rpm_ostree_state():
    """Return booted and next deployment package inventories from rpm-ostree status."""
    try:
        result = subprocess.run(['rpm-ostree', 'status', '--json'],
                                capture_output=True, check=True, timeout=5)
        data = json.loads(result.stdout)
        deployments = data.get('deployments') if isinstance(data, dict) else None
        if not isinstance(deployments, list) or not deployments:
            raise ValueError('No rpm-ostree deployments')
        booted = next((entry for entry in deployments
                       if isinstance(entry, dict) and entry.get('booted') is True), None)
        if booted is None:
            raise ValueError('No booted deployment')
        first = deployments[0] if isinstance(deployments[0], dict) else {}
        staged = first if first.get('booted') is not True else None
        next_deployment = staged if staged is not None else booted
        return {
            'available': True,
            'staged': staged is not None,
            'booted': _deployment_info(booted),
            'next': _deployment_info(next_deployment),
        }
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {'available': False, 'staged': False,
                'booted': _empty_deployment_info(), 'next': _empty_deployment_info()}


def _deployment_presence(package, snapshot, available):
    booted, following = snapshot['booted'], snapshot['next']
    booted_present = (package in booted['layers']
                      or package in booted['replacements']['present'])
    next_staged = (package in following['layers']
                   or package in following['replacements']['present'])
    next_removed = (package in following['removals']
                    or package in following['replacements']['removed'])
    if next_staged and not next_removed:
        if available:
            return 'installed'
        if not booted_present:
            return 'pending-install'
        return 'missing'
    removed_at_boot = package in booted['removals'] or package in booted['replacements']['removed']
    if removed_at_boot:
        return 'missing' if next_removed else 'pending-install'
    if next_removed or (booted_present and not next_staged):
        return 'pending-removal'
    return 'installed' if available else 'missing'


def pending_package_changes(snapshot, packages):
    """Return package changes between the booted and next deployments."""
    if not isinstance(snapshot, dict) or not snapshot.get('available'):
        return {'pendingInstall': [], 'pendingRemoval': []}
    booted, following = snapshot['booted'], snapshot['next']
    install = set(following['layers']) - set(booted['layers'])
    install |= (set(following['replacements']['present'])
                - set(booted['replacements']['present']) - set(booted['layers']))
    install |= ((set(booted['removals']) | set(booted['replacements']['removed']))
                - set(following['removals']) - set(following['replacements']['removed']))
    removal = (set(booted['layers']) - set(following['layers']))
    removal |= ((set(following['removals']) | set(following['replacements']['removed']))
                - set(booted['removals']) - set(booted['replacements']['removed']))
    install -= removal
    return {
        'pendingInstall': sorted(name for name in install if name in packages),
        'pendingRemoval': sorted(name for name in removal if name in packages),
    }


def requested_layers(packages, package):
    """Only explicit RPM requests in the next deployment can be unlayered."""
    try:
        result = subprocess.run(['rpm-ostree', 'status', '--json'], capture_output=True, check=True, timeout=5)
        deployments = json.loads(result.stdout)['deployments']
        default = deployments[0]
        booted = next(deployment for deployment in deployments if deployment.get('booted'))
        if default.get('booted') is False and default.get('osname') != booted.get('osname'):
            return None
        layers = _package_names(default.get('requested-packages', []))
        result = layers & (packages - {'Sunshine'})
        local = default.get('requested-local-packages', [])
        if package and isinstance(local, list):
            expected = package[0].removesuffix('.rpm')
            if any(isinstance(item, str) and _package_item_name(item) == expected for item in local):
                result.add('Sunshine')
        return result
    except (OSError, ValueError, TypeError, KeyError, IndexError, StopIteration, subprocess.SubprocessError):
        return None


def rpm_present(package):
    try:
        result = subprocess.run(['rpm', '-q', '--quiet', package], capture_output=True, timeout=4)
        return {0: True, 1: False}.get(result.returncode) if not result.stderr else None
    except (OSError, subprocess.SubprocessError):
        return None
