"""Ownership of optional RPM layers and SSH changes made by the Manager."""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile

from release_manager import _atomic_bytes

COMMANDS = {
    'ssh': {'sshd':'openssh-server'},
    'clipboard': {'ydotool':'ydotool','ydotoold':'ydotool','wl-copy':'wl-clipboard',
                  'wl-paste':'wl-clipboard','xclip':'xclip','xprop':'xprop'},
    'remote-streaming': {'xprop':'xprop'},
    'remote-input': {'ydotool':'ydotool','ydotoold':'ydotool'},
    'audio': {'pactl':'pulseaudio-utils','playerctl':'playerctl'},
    'displays': {'kscreen-doctor':'libkscreen'},
    'steam': {'xprop':'xprop'},
    'system': {'bluetoothctl':'bluez','nmcli':'NetworkManager'},
}
# Official Sunshine Fedora RPMs ship the KMS worker and its file capabilities.
# Keep the release aligned with the managed desktop runtime.
SUNSHINE_VERSION = '2026.914.233613'
SUNSHINE_RPMS = {
    ('43','x86_64'): 'e44612e6e85458a183dc47a535c93c367ecf7f260b05daeac54bf0f4f5637080',
    ('43','aarch64'): 'c57db800dc688b52fa2237ca1ceee55b76f5caa057c27d44b6888d3cfd783889',
    ('44','x86_64'): '2abb16033ecde677f5c45322b39b6d6ae4cf297ac3e36707aa90bd3911d0e00f',
    ('44','aarch64'): '1b2782828cc998c160eb5545082783e278df2f94d72b603a92143ffc7295f50c',
    ('45','x86_64'): 'a46b83e8c8e6c8fc2e0601464b43e9c3fd2f67907a23b537ea64ff58ba4fadf3',
    ('45','aarch64'): 'b46d98b0f675833814e61372c26faf35f128e137a4f4763d1b083dfbca87a7e2',
    ('46','x86_64'): '451c6c1ccee6edaa8734f12cd3fb9b0ffe2ce3d21cfe2681c9e9fd8c17c859c1',
    ('46','aarch64'): '92e1b0cadfb2055fe5c8a52e3b9082147d20d951f21aac7efa50e89a9873b4ac',
}


def sunshine_rpm():
    if not Path('/run/ostree-booted').exists() or not shutil.which('gamescope'):
        return None
    if not any(Path('/usr/share/wayland-sessions').glob('gamescope*.desktop')):
        return None
    try:
        host = platform.freedesktop_os_release()
    except OSError:
        return None
    version = host.get('VERSION_ID','').split('.')[0]
    arch = platform.machine()
    digest = SUNSHINE_RPMS.get((version,arch))
    if host.get('ID') == 'bazzite' and digest:
        return f'Sunshine-{SUNSHINE_VERSION}-1.fc{version}.{arch}',digest
    return None


@contextmanager
def verified_sunshine():
    from remote_streaming import download_verified

    package = sunshine_rpm()
    if not package:
        raise ValueError('No matching Sunshine package for this Bazzite deployment.')
    name,digest = package
    with tempfile.TemporaryDirectory(prefix='bcm-sunshine-') as work:
        rpm = Path(work)/(name+'.rpm')
        url = f'https://github.com/SunshineStream/Sunshine/releases/download/v{SUNSHINE_VERSION}/{rpm.name}'
        download_verified(url,rpm,digest,90_000_000)
        # Recheck the root-owned copy immediately before the deployment.
        staging = Path(subprocess.check_output(['sudo','mktemp','-d','/var/tmp/bcm-rpm.XXXXXXXXXX'],text=True).strip())
        target = staging/rpm.name
        try:
            subprocess.run(['sudo','install','-m','0600','--',str(rpm),str(target)],check=True)
            actual = subprocess.check_output(['sudo','sha256sum','--',str(target)],text=True).split()[0]
            if actual != digest:
                raise ValueError('Sunshine package verification failed.')
            yield str(target)
        finally:
            subprocess.run(['sudo','rm','-f','--',str(target)],check=True)
            subprocess.run(['sudo','rmdir','--',str(staging)],check=True)


PACKAGES = frozenset({'Sunshine','bluez','qrencode-libs','lego','tailscale'} |
                     {package for group in COMMANDS.values() for package in group.values()})
EXTERNAL_SERVICES = {'tailscaled.service':'tailscale'}
SHARED_HOST_PACKAGES = frozenset({'bluez','NetworkManager','ydotool'})
SHARED_LEGACY_SERVICES = {'plugin_loader.service','ydotool.service'}
ZONE = re.compile(r'[A-Za-z0-9_-]{1,63}')


def references(modules):
    """Derive consumers from installed modules, independently of RPM ownership."""
    from components import required_modules

    consumers = {}
    for module in sorted(required_modules(modules)):
        packages = set(COMMANDS.get(module,{}).values())
        if module == 'remote-streaming' and sunshine_rpm():
            packages.add('Sunshine')
        if module == 'bcm-remote':
            packages.add('qrencode-libs')
        for package in sorted(packages):
            consumers.setdefault(package,[]).append(module)
    return consumers


def ledger_path(home):
    return home/'.local/state/bazzite-companion-manager/host-dependencies.json'


def read(home):
    path = ledger_path(home)
    if path.is_symlink() or path.parent.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('Unsafe Manager dependency ledger.')
    if not path.exists():
        return {}
    if path.stat().st_mode & 0o077:
        raise ValueError('The Manager dependency ledger must be private.')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Invalid Manager dependency ledger.')
    for key in ('packages','preexisting'):
        values = data.get(key,[])
        if not isinstance(values,list) or any(not isinstance(package,str) for package in values):
            raise ValueError('Invalid Manager dependency ledger.')
    if not isinstance(data.get('ssh',{}),dict) or not isinstance(data.get('firewall',[]),list):
        raise ValueError('Invalid Manager dependency ledger.')
    services = data.get('services',{})
    if not isinstance(services,dict) or any(
            unit not in (EXTERNAL_SERVICES.keys() | SHARED_LEGACY_SERVICES) or not isinstance(state,dict)
            for unit,state in services.items()):
        raise ValueError('Invalid Manager service ownership record.')
    # Legacy records of starting a shared service cannot make it BCM-owned.
    for unit in SHARED_LEGACY_SERVICES:
        services.pop(unit,None)
    return data


def write(home, data):
    _atomic_bytes(ledger_path(home),json.dumps(data,sort_keys=True).encode()+b'\n',0o600)


def requested_layers():
    """Only explicit RPM requests in the next deployment can be unlayered."""
    try:
        result = subprocess.run(['rpm-ostree','status','--json'],capture_output=True,check=True,timeout=5)
        deployments = json.loads(result.stdout)['deployments']
        default = deployments[0]
        booted = next(deployment for deployment in deployments if deployment.get('booted'))
        layers = default['requested-packages']
        if default.get('osname') != booted.get('osname') or not isinstance(layers,list):
            return None
        result = {package for package in layers if isinstance(package,str)} & (PACKAGES-{'Sunshine'})
        local = default.get('requested-local-packages',[])
        package = sunshine_rpm()
        if package and any(isinstance(item,str) and item.split(':')[-1] == package[0] for item in local):
            result.add('Sunshine')
        return result
    except (OSError,ValueError,TypeError,KeyError,IndexError,StopIteration,subprocess.SubprocessError):
        return None


def rpm_present(package):
    try:
        result = subprocess.run(['rpm','-q','--quiet',package],capture_output=True,timeout=4)
        return {0:True,1:False}.get(result.returncode) if not result.stderr else None
    except (OSError,subprocess.SubprocessError):
        return None


def stage(home, packages, runner, *, idempotent=False):
    selected = set(packages)
    if not selected or not selected <= PACKAGES:
        raise ValueError('Unknown Manager package selection.')
    data = read(home)
    before = requested_layers()
    installed = {package:rpm_present(package) for package in selected}
    preexisting = {package for package,present in installed.items() if present is True}
    new = {package for package,present in installed.items() if present is False}
    pending = selected - (before or set()) - preexisting
    args = ['sudo','rpm-ostree','install']
    if pending:
        if idempotent:
            args.append('--idempotent')
        if 'Sunshine' in pending:
            if before is None or installed['Sunshine'] is not False:
                raise ValueError('Cannot verify the current Sunshine deployment.')
            with verified_sunshine() as rpm:
                runner([*args,*sorted(pending-{'Sunshine'}),rpm])
        else:
            runner([*args,*sorted(pending)])
    after = requested_layers() if pending else before
    if before is not None and after is not None:
        owned = set(data.get('packages',[])) & PACKAGES
        data['packages'] = sorted((owned & after) | (pending & new & (after-before)))
    data['preexisting'] = sorted(((set(data.get('preexisting',[])) | preexisting) &
                                  PACKAGES) - set(data.get('packages',[])))
    write(home,data)


def remember_ssh(home, *, enabled=False, started=False, zone=None, permanent=False):
    data = read(home)
    if enabled or started:
        previous = data.get('ssh',{})
        data['ssh'] = {'enabled':enabled or previous.get('enabled') is True,
                       'started':started or previous.get('started') is True}
    if zone is not None:
        if not ZONE.fullmatch(zone):
            raise ValueError('Invalid firewall zone.')
        entries = data.get('firewall',[])
        entry = {'zone':zone,'permanent':permanent}
        if entry not in entries:
            data['firewall'] = [*entries,entry]
    write(home,data)


def remember_service(home, unit, *, enabled=False, started=False):
    if unit not in EXTERNAL_SERVICES:
        raise ValueError('Unknown external service.')
    if enabled or started:
        data = read(home)
        previous = data.setdefault('services',{}).get(unit,{})
        data['services'][unit] = {'enabled':enabled or previous.get('enabled') is True,
                                  'started':started or previous.get('started') is True}
        write(home,data)


def plan(home):
    data = read(home)
    layers = requested_layers()
    owned = set(data.get('packages',[])) & PACKAGES
    preexisting = set(data.get('preexisting',[])) & PACKAGES
    firewall = [entry for entry in data.get('firewall',[]) if isinstance(entry,dict)
                and isinstance(entry.get('zone'),str) and ZONE.fullmatch(entry['zone'])
                and type(entry.get('permanent')) is bool]
    ssh = data.get('ssh',{})
    shared = SHARED_HOST_PACKAGES & (layers or set())
    return {'known':sorted((layers or set()) & owned - shared),
            'unknown':sorted((layers or set()) - owned - preexisting - shared),
            'preserved':sorted(shared | {package for package in PACKAGES
                               if package in preexisting or (layers is not None and package not in layers
                                                              and rpm_present(package) is True)}),
            'firewall':firewall,'ssh':ssh,'services':data.get('services',{}),'layersAvailable':layers is not None}


def description(plan):
    lines = ['Dependency removal preview (applies only to a full uninstall).']
    if plan.get('error'):
        return lines[0]+' External cleanup is unavailable: '+plan['error']
    if not plan['layersAvailable']:
        lines.append('RPM deployment information unavailable. Installed packages will be preserved.')
    lines.append('Manager-installed RPM layers: '+(', '.join(plan['known']) or 'none'))
    lines.append('Layered packages with unknown origin: '+(', '.join(plan['unknown']) or 'none'))
    if plan['unknown']:
        lines.append('Layers with unknown ownership are preserved.')
    lines.append('System or pre-existing packages kept: '+(', '.join(plan['preserved']) or 'none detected'))
    if plan['ssh'].get('enabled') is True:
        lines.append('Restore the prior disabled state of sshd.service.')
    if plan['ssh'].get('started') is True:
        lines.append('Stop sshd.service (started by the Manager).')
    for unit,state in plan['services'].items():
        if state.get('enabled') is True:
            lines.append('Restore the prior disabled state of '+unit+'.')
        if state.get('started') is True:
            lines.append('Stop '+unit+' (started by the Manager).')
    for entry in plan['firewall']:
        lines.append('Remove the Manager SSH firewall allowance for zone '+entry['zone']+
                     (' (permanent).' if entry['permanent'] else ' (runtime).'))
    lines.append('The shared Manager service owns certificate renewal and stops with the uninstall.')
    return '\n'.join(lines)


def remove(home, shown, *, keep_packages=(), runner=subprocess.run):
    if shown.get('error'):
        raise ValueError(shown['error'])
    current = plan(home)
    if shown != current:
        raise ValueError('Dependency or service state changed. Review a new uninstall preview.')
    selected = set(current['known'])
    data = read(home)
    errors = []
    selected.difference_update(keep_packages)
    if not current['layersAvailable'] and data.get('packages'):
        errors.append('RPM deployment information is unavailable. The package record was kept.')
    if 'tailscale' not in keep_packages and (
            'tailscale' in selected or 'tailscaled.service' in current['services']):
        import remote_tailscale
        try:
            if 'tailscale' not in data.get('packages',[]) or remote_tailscale.other_uses():
                print('Tailscale was kept because it is pre-existing or has other network settings or routes.')
                keep_packages = {*keep_packages,'tailscale'}
        except ValueError as error:
            errors.append(str(error))
            keep_packages = {*keep_packages,'tailscale'}
    selected.difference_update(keep_packages)
    for entry in current['firewall']:
        cmd = ['sudo','firewall-cmd', '--zone='+entry['zone']]
        if entry['permanent']:
            cmd.append('--permanent')
        try:
            result = runner([*cmd,'--query-service=ssh'],capture_output=True)
            if result.returncode == 0:
                runner([*cmd,'--remove-service=ssh'],check=True)
            elif result.returncode != 1 or result.stdout.strip() != b'no':
                raise ValueError('Could not verify the Manager SSH firewall rule. Start firewalld and retry.')
            data['firewall'].remove(entry)
            write(home,data)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            errors.append(f'SSH firewall rule for {entry["zone"]}: {error}')
    services = {'sshd.service':data.setdefault('ssh',{}),**data.get('services',{})}
    for unit,state in services.items():
        package = EXTERNAL_SERVICES.get(unit,'openssh-server')
        if package in keep_packages:
            continue
        for action,key in (('disable','enabled'),('stop','started')):
            if state.get(key) is not True:
                continue
            try:
                result = runner(['systemctl','show','--property=LoadState','--value',unit],
                                capture_output=True,check=True)
                if result.stdout.strip() != b'not-found':
                    runner(['sudo','systemctl',action,unit],check=True)
                state.pop(key,None)
                write(home,data)
            except (OSError,ValueError,subprocess.SubprocessError) as error:
                errors.append(f'{action} {unit}: {error}')
                selected.discard(package)
    if selected:
        try:
            runner(['sudo','rpm-ostree','uninstall',*sorted(selected)],check=True)
            data['packages'] = sorted(set(data.get('packages',[]))-selected)
            write(home,data)
            print('Dependency removal staged. Restart Bazzite to complete it.')
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            errors.append(f'RPM layers: {error}')
    if errors:
        raise ValueError('\n'.join(errors))
