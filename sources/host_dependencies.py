"""Ownership of optional RPM layers and SSH changes made by the Manager."""
from __future__ import annotations
import host_inventory
from host_inventory import (
    _empty_deployment_info as _empty_deployment_info,
    _deployment_info as _deployment_info,
    _local_rpm_name as _local_rpm_name,
    _deployment_presence,
    rpm_present,
    rpm_ostree_state as rpm_ostree_state,
)
from host_ledger import (
    EXTERNAL_SERVICES,
    SHARED_LEGACY_SERVICES as SHARED_LEGACY_SERVICES,
    ledger_path as ledger_path,
    read as read,
    write as write,
)

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

import streaming_provider
from streaming_provider import PORTABLE, SUNSHINE_VERSION, sunshine_rpm

STATE_LABELS = {
    'installed': 'Installed',
    'pending-install': 'Pending installation — reboot required',
    'pending-removal': 'Pending removal — reboot required',
    'configuration-required': 'Configuration required',
    'disabled': 'Disabled',
    'missing': 'Missing',
    'failed': 'Failed',
    'not-required': 'Not required',
}

@contextmanager
def verified_sunshine():
    package = sunshine_rpm()
    if not package:
        raise ValueError('No matching Sunshine package for this Bazzite deployment.')
    name,digest = package
    with tempfile.TemporaryDirectory(prefix='bcm-sunshine-') as work:
        rpm = Path(work)/(name+'.rpm')
        url = f'https://github.com/SunshineStream/Sunshine/releases/download/v{SUNSHINE_VERSION}/{rpm.name}'
        streaming_provider.download_verified(url,rpm,digest,90_000_000)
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


GROUP_LABELS = {
    'core': 'Core host tools',
    'clipboard': 'Clipboard and input',
    'streaming': 'Remote Streaming',
    'remote': 'Remote, HTTPS and networking',
    'controllers': 'Devices & Wake',
    'audio-display': 'Audio, displays and media',
    'system': 'System, power and session',
    'ssh': 'SSH',
}
GROUP_ORDER = tuple(GROUP_LABELS)


PACKAGE_CAPABILITIES = {
    'xclip': 'Game Mode and X11 clipboard reading',
    'wl-clipboard': 'Wayland clipboard access',
    'lego': 'Automatic Local HTTPS certificates',
    'playerctl': 'Media playback controls',
    'Sunshine': 'Native Sunshine capture',
    'qrencode-libs': 'Pairing QR codes',
    'tailscale': 'Tailscale connections',
}


def _dep(identifier, name, *, kind='command', package='', group='core',
         required_by=(), optional_by=(), modules=(), note='', probe=None,
         always_required=False, checks=()):
    return {
        'id': identifier,
        'name': name,
        'kind': kind,
        'package': package,
        'group': group,
        'required_by': tuple(required_by),
        'optional_by': tuple(optional_by),
        'install_modules': tuple(modules),
        'note': note,
        'probe': probe,
        'always_required': always_required,
        'checks': tuple(checks),
    }


def _command_available(name):
    if name == 'sshd':
        return bool(shutil.which('sshd') or Path('/usr/sbin/sshd').is_file())
    if name == 'ethtool':
        return shutil.which('ethtool', path='/usr/sbin:/usr/bin') is not None
    if name == 'btmgmt':
        return bool(shutil.which('btmgmt') or Path('/usr/bin/btmgmt').is_file())
    return shutil.which(name) is not None


def _path_probe(path, message, *, directory=False):
    def probe():
        target = Path(path)
        available = target.is_dir() if directory else target.exists()
        return available, '' if available else message
    return probe


def _probe_sunshine():
    try:
        provider, scope, _units = streaming_provider.provider()
    except ValueError as error:
        return False, str(error)
    except (OSError, subprocess.SubprocessError):
        provider, scope = None, ''
    if provider == 'flatpak':
        scope_label = scope.lstrip('-') or 'flatpak'
        return True, f'Flatpak Sunshine detected ({scope_label}).'
    if provider == 'native':
        return True, 'Native or external Sunshine installation detected.'
    try:
        config = streaming_provider.settings()
    except (OSError, ValueError):
        config = {}
    if (PORTABLE / 'usr/bin/sunshine').is_file():
        return True, 'Managed Sunshine AppImage is installed.'
    if streaming_provider.NATIVE.is_file() and config.get('managed'):
        return True, 'Managed native Sunshine is available.'
    if config.get('kind') == 'flatpak':
        return True, 'Configured Flatpak Sunshine provider.'
    if sunshine_rpm():
        return False, 'No Sunshine installation detected. The verified RPM can be staged during installation.'
    return False, 'No Sunshine installation detected.'


def _probe_bridge():
    artifact = streaming_provider.ARTIFACT
    if (artifact / 'web-server').is_file() and (artifact / 'static/stream.html').is_file():
        return True, 'Pinned Moonlight Web Stream bridge is installed.'
    return False, 'The bridge is downloaded during Remote Streaming installation.'


def _probe_push():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        from cryptography.hazmat.primitives.asymmetric import ec  # noqa: F401
        return True, 'Web Push encryption is available.'
    except (ImportError,OSError):
        return False, 'Repair Remote to prepare requested notification support.'


def _probe_bluez():
    paths = (
        Path('/usr/lib/systemd/system/bluetooth.service'),
        Path('/usr/libexec/bluetooth/bluetoothd'),
        Path('/usr/lib/bluetooth/bluetoothd'),
        Path('/usr/sbin/bluetoothd'),
    )
    available = any(path.is_file() for path in paths)
    return available, '' if available else 'BlueZ service files were not found.'


def _probe_qrencode():
    try:
        import ctypes
        ctypes.CDLL('libqrencode.so.4')
    except OSError:
        return False, 'libqrencode.so.4 was not found.'
    return True, ''


def _probe_steamos():
    available = bool(shutil.which('steamosctl') or shutil.which('steamos-session-select'))
    return available, '' if available else 'Neither steamosctl nor steamos-session-select was found.'


def _probe_opus():
    try:
        import ctypes
        ctypes.CDLL('libopus.so.0')
    except (OSError, AttributeError):
        return False, 'libopus.so.0 was not found.'
    return True, ''


DEPENDENCIES = (
    # Core host prerequisites used by the Manager and installed helpers.
    _dep('python3', 'python3', package='python3',
         note='Runs the Manager, configuration backup and installed helper scripts.', always_required=True),
    _dep('bash', 'bash', package='bash', note='Runs installed action and setup scripts.',
         always_required=True),
    _dep('systemctl', 'systemctl', package='systemd', note='Controls system and user services.',
         always_required=True, checks=('streaming',)),
    _dep('systemd-run', 'systemd-run', package='systemd',
         note='Runs temporary user services for actions, sleep timer, controller audio and streaming.',
         always_required=True, checks=('streaming',)),
    _dep('loginctl', 'loginctl', package='systemd', note='Detects the active desktop or Game Mode session.',
         always_required=True, checks=('streaming',)),
    _dep('sudo', 'sudo', package='sudo', note='Runs approved privileged setup and host actions.',
         always_required=True),
    _dep('visudo', 'visudo', package='sudo', note='Validates installed sudo rules.', always_required=True),
    _dep('konsole', 'konsole', package='konsole', note='Shows installer and setup prompts.',
         always_required=True),
    _dep('rpm-ostree', 'rpm-ostree', package='rpm-ostree',
         note='Stages missing host packages and verifies Manager updates.', always_required=True),
    _dep('xdg-open', 'xdg-open', package='xdg-utils', optional_by=('bcm-remote', 'file-transfer'),
         note='Opens folders and browser consent pages.'),
    _dep('kdialog', 'kdialog', package='kdialog', optional_by=('file-transfer',),
         note='Native file and folder picker in the desktop Manager.'),
    _dep('pkexec', 'pkexec', package='polkit', optional_by=('bcm-remote', 'system-controls'),
         note='Polkit authorization prompts for desktop system tools.'),

    # Clipboard and virtual input tools.
    _dep('ydotool', 'ydotool', package='ydotool', group='clipboard', modules=('clipboard', 'remote-input'),
         required_by=('clipboard', 'remote-clipboard', 'remote-input'),
         note='Virtual keyboard and pointer input for Clipboard and Remote Input.'),
    _dep('ydotoold', 'ydotoold', package='ydotool', group='clipboard', modules=('clipboard', 'remote-input'),
         required_by=('clipboard', 'remote-clipboard', 'remote-input'),
         note='Shared ydotool daemon for Clipboard and Remote Input.'),
    _dep('wl-copy', 'wl-copy', package='wl-clipboard', group='clipboard', modules=('clipboard',),
         required_by=('clipboard', 'remote-clipboard'), note='Copies text to the Wayland clipboard.'),
    _dep('wl-paste', 'wl-paste', package='wl-clipboard', group='clipboard', modules=('clipboard',),
         required_by=('clipboard', 'remote-clipboard'), note='Reads text from the Wayland clipboard.'),
    _dep('xclip', 'xclip', package='xclip', group='clipboard', modules=('clipboard',),
         required_by=('clipboard', 'remote-clipboard'),
         note='Required to read the clipboard in Game Mode and X11. KDE Wayland uses wl-paste.'),
    _dep('xprop', 'xprop', package='xprop', group='clipboard', modules=('clipboard', 'remote-streaming', 'steam'),
         required_by=('clipboard', 'remote-clipboard', 'remote-streaming', 'steam-controls'),
         note='Reads active windows and sets Gamescope composition for streaming.'),
    _dep('sg', 'sg', package='shadow-utils', group='clipboard', optional_by=('clipboard', 'remote-clipboard'),
         note='Runs clipboard tools with the ydotool group when needed.'),
    _dep('uinput', '/dev/uinput', kind='device', group='clipboard', required_by=('remote-input',),
         optional_by=('remote-streaming',),
         note='Virtual input device for Remote Input and streaming input.',
         probe=_path_probe('/dev/uinput', 'The kernel uinput device is unavailable.')),
    _dep('input-devices', '/dev/input', kind='directory', group='controllers',
         required_by=('controller-input', 'keyboard-shortcuts'),
         note='Linux input device access for controller and keyboard readers.',
         probe=_path_probe('/dev/input', 'Linux input devices are unavailable.', directory=True)),

    # Remote Streaming providers, bridge and runtime tools.
    _dep('sunshine', 'Sunshine', kind='asset', package='Sunshine', group='streaming',
         required_by=('remote-streaming',),
         note='Managed, native, Flatpak or external Sunshine provider for Remote Streaming.',
         probe=_probe_sunshine),
    _dep('streaming-bridge', 'Moonlight Web Stream bridge', kind='asset', group='streaming',
         required_by=('remote-streaming',),
         note='Pinned viewer bridge downloaded by Remote Streaming.', probe=_probe_bridge),
    _dep('flatpak', 'flatpak', package='flatpak', group='streaming', optional_by=('remote-streaming',),
         note='Detects and runs an existing Flatpak Sunshine provider.'),

    # Remote access, HTTPS, DNS and networking.
    _dep('ip', 'ip', package='iproute', group='remote',
         required_by=('bcm-remote', 'remote-streaming'), checks=('streaming',),
         note='Reads local network addresses, routes and tailnet peer checks.'),
    _dep('openssl', 'openssl', package='openssl', group='remote', required_by=('bcm-remote',),
         note='Verifies HTTPS and ACME certificates.'),
    _dep('qrencode', 'libqrencode', kind='library', package='qrencode-libs', group='remote',
         required_by=('bcm-remote',), note='Generates pairing QR codes.', probe=_probe_qrencode),
    _dep('python3-cryptography', 'python3-cryptography', kind='package', package='python3-cryptography',
         group='remote', optional_by=('bcm-remote',), probe=_probe_push, note='Encrypts Web Push notifications and signs delivery requests.'),
    _dep('lego', 'lego', package='lego', group='remote', optional_by=('bcm-remote',),
         note='Automatic Local HTTPS certificate setup and renewal.'),
    _dep('tailscale', 'tailscale', package='tailscale', group='remote', optional_by=('bcm-remote',),
         note='Optional Tailscale HTTPS listener.'),
    _dep('ethtool', 'ethtool', package='ethtool', group='remote', modules=('bcm-remote',), optional_by=('bcm-remote',),
         note='Checks and applies Ethernet Wake-on-LAN without sending Magic Packets from Remote.'),

    # Controllers, Wake on Controller and recent controller capabilities.
    _dep('bluez', 'BlueZ', kind='package', package='bluez', group='controllers',
         required_by=('controller-input',),
         note='BlueZ service and Bluetooth Management support for Wake on Controller.',
         probe=_probe_bluez),
    _dep('bluetoothctl', 'bluetoothctl', package='bluez', group='controllers', modules=('system',),
         required_by=('system-controls',), optional_by=('controller-input',),
         note='Controls Bluetooth radio and inspects adapters; optional for wake.'),
    _dep('busctl', 'busctl', package='systemd', group='controllers',
         required_by=('controller-input', 'system-power'),
         note='Reads BlueZ properties and logind through the system D-Bus.'),
    _dep('udevadm', 'udevadm', package='systemd-udev', group='controllers',
         required_by=('controller-input',),
         note='Correlates controllers with physical USB devices and hubs.'),
    _dep('btmgmt', 'btmgmt', package='bluez', group='controllers', optional_by=('controller-input',),
         note='Optional Bluetooth adapter scan interval control for Wake on Controller.'),
    _dep('sysfs-devices', '/sys/devices', kind='directory', group='controllers',
         required_by=('controller-input',),
         note='Reads wake, USB and controller information from Linux sysfs.',
         probe=_path_probe('/sys/devices', 'Linux sysfs device information is unavailable.', directory=True)),
    _dep('power-supply-sysfs', '/sys/class/power_supply', kind='directory', group='controllers',
         optional_by=('controller-input',),
         note='Read-only controller battery reporting when supported by the kernel.',
         probe=_path_probe('/sys/class/power_supply', 'No kernel power supply entries are available.',
                           directory=True)),

    # Audio, display and media tools.
    _dep('pactl', 'pactl', package='pulseaudio-utils', group='audio-display', modules=('audio', 'controller-runtime'),
         required_by=('system-audio',), optional_by=('display-hdr', 'remote-streaming', 'controller-input'),
         note='Controls PipeWire/PulseAudio outputs, display audio and USB and Bluetooth controller audio output.'),
    _dep('parec', 'parec', package='pulseaudio-utils', group='audio-display',
         optional_by=('controller-input',),
         note='Captures the managed DualSense Bluetooth audio sink for headphone playback.'),
    _dep('libopus', 'libopus.so.0', kind='library', package='opus', group='audio-display', modules=('controller-runtime',),
         optional_by=('controller-input',),
         note='Encodes stereo Opus audio for DualSense and DualSense Edge Bluetooth headphone output.',
         probe=_probe_opus),
    _dep('playerctl', 'playerctl', package='playerctl', group='audio-display', modules=('audio',),
         required_by=('system-audio',), note='Media playback actions.'),
    _dep('wpctl', 'wpctl', package='wireplumber', group='audio-display',
         optional_by=('system-audio', 'display-hdr', 'controller-input'),
         note='Optional PipeWire helper for audio and USB/Bluetooth controller output switching.'),
    _dep('kscreen-doctor', 'kscreen-doctor', package='libkscreen', group='audio-display', modules=('displays',),
         required_by=('display-hdr',), optional_by=('remote-streaming',),
         note='Reads and applies KDE display profiles and HDR settings.'),
    _dep('flock', 'flock', package='util-linux', group='audio-display', required_by=('display-hdr',),
         note='Serializes display profile changes.'),

    # System, power, session and Steam actions.
    _dep('steamos-session', 'steamosctl or steamos-session-select', kind='alternative', group='system',
         required_by=('system-session',), optional_by=('controller-input',),
         note='Switches between Desktop Mode and Game Mode.',
         probe=_probe_steamos),
    _dep('steam', 'steam', package='steam', group='system', required_by=('steam-controls',),
         note='Required for Steam actions and Game Mode checks.'),
    _dep('nmcli', 'nmcli', package='NetworkManager', group='system', modules=('system',),
         required_by=('system-controls',), optional_by=('bcm-remote',),
         note='Controls Wi-Fi and configures Ethernet Wake-on-LAN.'),
    _dep('pgrep', 'pgrep', package='procps-ng', group='system',
         required_by=('display-hdr', 'remote-streaming', 'controller-input'),
         checks=('streaming',), note='Detects active Plasma, Gamescope and Steam processes.'),
    _dep('timeout', 'timeout', package='coreutils', group='system', required_by=('system-controls',),
         note='Bounds Bluetooth control commands.'),
    _dep('runuser', 'runuser', package='util-linux', group='system', required_by=('keyboard-shortcuts',),
         note='Runs keyboard shortcut actions as the desktop user.'),

    # SSH and firewall support.
    _dep('sshd', 'sshd', package='openssh-server', group='ssh', modules=('ssh',),
         required_by=('ssh-commands',), note='OpenSSH server for SSH command access.'),
    _dep('firewall-cmd', 'firewall-cmd', package='firewalld', group='ssh',
         optional_by=('ssh-commands',),
         note='Adds and restores the managed SSH firewall allowance when firewalld is active.'),
)


COMMANDS = {}
for _spec in DEPENDENCIES:
    if _spec['kind'] != 'command':
        continue
    for _module in _spec['install_modules']:
        COMMANDS.setdefault(_module, {})[_spec['name']] = _spec['package']

STREAMING_REQUIRED_COMMANDS = tuple(
    spec['name'] for spec in DEPENDENCIES if 'streaming' in spec['checks'])


PACKAGES = frozenset({'Sunshine'} |
                     {spec['package'] for spec in DEPENDENCIES if spec['package']})
SHARED_HOST_PACKAGES = frozenset({'bluez','NetworkManager','ydotool'})
ZONE = re.compile(r'[A-Za-z0-9_-]{1,63}')


def packages_for_dependency_ids(identifiers):
    """Return packages owned by the named central dependencies."""
    wanted = set(identifiers)
    return sorted({spec['package'] for spec in DEPENDENCIES
                   if spec['id'] in wanted and spec['package']})


def _package_consumers(modules):
    """Use the same direct provider edges for planning and ownership reports."""
    from components import FEATURE_FOR_COMPONENT, required_modules

    selected = required_modules(modules)
    consumers = {}
    for spec in DEPENDENCIES:
        package = spec['package']
        if not package or spec['always_required'] or spec['kind'] in ('device', 'directory', 'alternative'):
            continue
        owners = set(spec['install_modules'])
        owners.update(module for module in selected
                      if FEATURE_FOR_COMPONENT.get(module) in spec['required_by'])
        if 'bcm-remote' in selected and remote_requires(spec['id']):
            owners.add('bcm-remote')
        if owners & selected:
            consumers.setdefault(package, set()).update(owners & selected)
    return consumers


def packages_for_modules(modules, *, provider=None):
    """Plan required commands and explicitly bundled capabilities only."""
    packages = set(_package_consumers(modules))
    if 'Sunshine' in packages:
        if provider is None:
            try:
                provider = streaming_provider.provider()[0]
            except (ImportError, OSError, ValueError, subprocess.SubprocessError):
                provider = None
        if provider is not None:
            packages.discard('Sunshine')
    return frozenset(packages)


def references(modules):
    """Package consumers are independent of RPM ownership."""
    return {package: sorted(owners) for package, owners in _package_consumers(modules).items()}


_MISSING = object()


def _normalize_installed(installed):
    if installed is None:
        return {}
    if isinstance(installed, dict):
        return {str(key): bool(value) for key, value in installed.items()}
    return {str(item): True for item in installed}


def _feature_active(feature, installed, enabled):
    from components import FEATURES

    raw = enabled.get(feature)
    if raw is None:
        for provider in FEATURES.get(feature, ()):
            if provider != feature and provider not in FEATURES and provider in enabled:
                raw = enabled[provider]
                break
    if isinstance(raw, dict):
        if raw.get('enabled') is False or raw.get('installed') is False:
            return False
        if 'enabled' in raw:
            if not raw.get('enabled'):
                return False
        elif not (raw.get('installed', True) and raw.get('desired', True)):
            return False
    elif raw is None or not raw:
        return False
    for provider in FEATURES.get(feature, ()):
        if provider in installed and not installed[provider]:
            return False
    return True


def deployment_snapshot(*, cache=None):
    if isinstance(cache, dict) and '__rpm_ostree_state__' in cache:
        return cache['__rpm_ostree_state__']
    state = rpm_ostree_state()
    if isinstance(cache, dict):
        cache['__rpm_ostree_state__'] = state
    return state


def package_deployment_origin(package, *, available=False, snapshot=None):
    """Return where a package is available: base, layered, pending or missing."""
    snapshot = snapshot if snapshot is not None else deployment_snapshot()
    if not snapshot.get('available'):
        return 'layered' if available else 'missing'
    booted, following = snapshot['booted'], snapshot['next']
    if package in booted['removals'] or package in booted['replacements']['removed']:
        return _deployment_presence(package, snapshot, available)
    if package in following['removals'] or package in following['replacements']['removed']:
        return 'pending-removal'
    if (package in following['layers'] or package in following['replacements']['present']):
        if (available or package in booted['layers']
                or package in booted['replacements']['present']):
            return 'layered'
        return 'pending-install'
    if (package in booted['layers'] or package in booted['replacements']['present']):
        return 'pending-removal'
    return 'base' if available else 'missing'


def package_deployment_state(package, *, available=None, snapshot=None):
    """Classify one package against the booted and next deployments."""
    if not package:
        return None
    snapshot = snapshot if snapshot is not None else deployment_snapshot()
    if not snapshot.get('available'):
        return None
    if available is None:
        try:
            installed_now = rpm_present(package)
        except (OSError, ValueError):
            installed_now = None
        if installed_now is None:
            booted = snapshot['booted']
            available = (package in booted['layers'] or package in booted['replacements']['present']
                         or (package not in booted['removals']
                             and package not in booted['replacements']['removed']))
        else:
            available = bool(installed_now)
    return _deployment_presence(package, snapshot, bool(available))


def package_repair_action(package, snapshot=None):
    """Choose a safe rpm-ostree action for a missing or pending-removal package."""
    snapshot = snapshot if snapshot is not None else deployment_snapshot()
    if not snapshot.get('available'):
        return None
    booted, following = snapshot['booted'], snapshot['next']
    if package in booted['local'] or package in following['local']:
        return 'local'
    if (package in following['removals']
            or package in following['replacements']['removed']):
        return 'override-reset'
    return 'install'


def package_states(packages, *, available=None, snapshot=None):
    """Return package deployment states for a collection of package names."""
    snapshot = snapshot if snapshot is not None else deployment_snapshot()
    available = available or {}
    return {package: package_deployment_state(
        package, available=available.get(package) if isinstance(available, dict) else None,
        snapshot=snapshot) for package in packages}


def reboot_state_path(home):
    return home/'.local/state/bazzite-companion-manager/reboot-state.json'


def current_boot_id():
    try:
        value = Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
        return value[:64]
    except OSError:
        return ''


def read_reboot_state(home):
    path = reboot_state_path(home)
    if path.is_symlink() or path.parent.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('Unsafe reboot state record.')
    if not path.exists():
        return {}
    if path.stat().st_mode & 0o077:
        raise ValueError('Reboot state record must be private.')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def write_reboot_state(home, data):
    path = reboot_state_path(home)
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError('Unsafe reboot state record.')
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.reboot-state-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(json.dumps(data, indent=2, sort_keys=True) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def clear_reboot_state(home):
    path = reboot_state_path(home)
    if path.exists() or path.is_symlink():
        path.unlink()
    parent = path.parent
    try:
        if parent.is_dir() and not parent.is_symlink() and not any(parent.iterdir()):
            parent.rmdir()
    except OSError:
        pass


def pending_package_changes(snapshot):
    return host_inventory.pending_package_changes(snapshot, PACKAGES)


def record_reboot_state(home, *, pending_install=(), pending_removal=(), components=(),
                        reason='', snapshot=None):
    install, removal = set(pending_install), set(pending_removal)
    if isinstance(snapshot, dict) and snapshot.get('available'):
        changes = pending_package_changes(snapshot)
        install |= set(changes['pendingInstall'])
        removal |= set(changes['pendingRemoval'])
    install &= set(PACKAGES)
    removal &= set(PACKAGES) - install
    if not install and not removal:
        return {}
    data = {
        'bootId': current_boot_id(),
        'pendingInstall': sorted(install),
        'pendingRemoval': sorted(removal),
        'components': sorted(component for component in set(components)
                             if isinstance(component, str)),
        'reason': str(reason or ''),
        'updatedAt': int(time.time()),
    }
    previous = {}
    try:
        previous = read_reboot_state(home)
    except (OSError, ValueError):
        previous = {}
    if isinstance(previous, dict):
        # Keep components recorded by earlier transactions in this boot while
        # still deriving the authoritative package lists from live state.
        data['components'] = sorted(set(data['components'])
                                    | {item for item in previous.get('components', [])
                                       if isinstance(item, str)})
    write_reboot_state(home, data)
    return data


def live_reboot_status(home, *, snapshot=None, report=None):
    """Combine live deployment state, dependency report and saved reboot data."""
    snapshot = snapshot if snapshot is not None else rpm_ostree_state()
    changes = pending_package_changes(snapshot)
    install = set(changes['pendingInstall'])
    removal = set(changes['pendingRemoval'])
    components = set()
    if isinstance(report, dict):
        for entry in report.get('entries', []):
            package = entry.get('package')
            status = entry.get('status')
            if not package or package not in PACKAGES:
                continue
            if status == 'pending-install':
                install.add(package)
            elif status == 'pending-removal':
                removal.add(package)
            if status in ('pending-install', 'pending-removal'):
                components.update(entry.get('components', ()))
    try:
        saved = read_reboot_state(home)
    except (OSError, ValueError):
        saved = {}
    if not snapshot.get('available') and saved and saved.get('bootId') == current_boot_id():
        for key, target in (('pendingInstall', install), ('pendingRemoval', removal)):
            values = saved.get(key)
            if isinstance(values, list):
                target.update(item for item in values if isinstance(item, str) and item in PACKAGES)
    removal -= install
    required = bool(install or removal)
    obsolete = bool(saved) and not required
    return {
        'required': required,
        'pendingInstall': sorted(install),
        'pendingRemoval': sorted(removal),
        'packages': sorted(install | removal),
        'components': sorted(components),
        'saved': bool(saved),
        'obsoleteState': obsolete,
        'snapshotAvailable': bool(snapshot.get('available')),
        'snapshot': snapshot,
    }


def tailscale_configured():
    try:
        import remote_access
        return bool(remote_access.connection('tailscale').get('enabled'))
    except (ImportError, OSError, ValueError, TypeError, AttributeError):
        return False


def automatic_https_configured():
    """True when a saved Local HTTPS connection relies on automatic ACME renewal."""
    try:
        import remote_access
        config = remote_access.connection('https')
    except (ImportError, OSError, ValueError, TypeError):
        return False
    return bool(isinstance(config, dict) and config.get('acmeProvider'))


def lego_required():
    return automatic_https_configured()


def remote_requires(identifier, cache=None):
    if identifier not in ('lego', 'tailscale', 'python3-cryptography'):
        return False
    key = ('remote_requires', identifier)
    if cache is not None and key in cache:
        return cache[key]
    if identifier=='python3-cryptography':
        try:
            import remote_access
            required = any(d.get('push') or d.get('pushRequested') for d in remote_access.devices().values())
        except (ImportError,OSError,ValueError):
            required = False
    else:
        required = lego_required() if identifier == 'lego' else tailscale_configured()
    if cache is not None:
        cache[key] = required
    return required


def _run_probe(spec, probes, cache):
    key = spec['id']
    if cache is not None and key in cache:
        return cache[key]
    result = _MISSING
    if isinstance(probes, dict):
        override = probes.get(key, probes.get(spec['name'], _MISSING))
        if override is not _MISSING:
            if callable(override):
                override = override()
            if isinstance(override, dict):
                result = (bool(override.get('available')), str(override.get('detail') or override.get('note') or ''))
            elif isinstance(override, tuple) and len(override) == 2:
                result = (bool(override[0]), str(override[1] or ''))
            else:
                result = (bool(override), '')
    if result is _MISSING:
        probe = spec.get('probe')
        try:
            if probe is not None:
                result = probe()
            else:
                result = (_command_available(spec['name']), '')
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            result = (False, str(error))
        if isinstance(result, dict):
            result = (bool(result.get('available')), str(result.get('detail') or result.get('note') or ''))
        elif not (isinstance(result, tuple) and len(result) == 2):
            result = (bool(result), '')
        else:
            result = (bool(result[0]), str(result[1] or ''))
    if cache is not None:
        cache[key] = result
    return result


def _associated_components(spec, features):
    from components import FEATURES

    components = set(spec['install_modules'])
    for feature in features:
        for provider in FEATURES.get(feature, ()):
            components.add(provider)
    if spec['always_required']:
        components.add('manager')
    return sorted(components)


def evaluate_dependencies(installed=None, enabled=None, *, probes=None, cache=None,
                          deployment=None):
    """Classify host dependencies for installed and enabled features.

    ``installed`` maps component/module identifiers to booleans or is an
    iterable of installed identifiers. ``enabled`` maps feature identifiers to
    booleans or to component-health mappings containing ``enabled`` and
    ``installed``. Only dependencies required by installed and enabled
    features can become missing requirements; disabled or absent features
    leave their dependencies optional or not required. Package-backed
    dependencies are also compared across the booted and next rpm-ostree
    deployments so pending installations and pending removals are distinct.
    """
    installed_map = _normalize_installed(installed)
    enabled_map = enabled if isinstance(enabled, dict) else {}
    feature_cache = {}
    snapshot = (deployment if deployment is not None
                else deployment_snapshot(cache=cache))

    def active(feature):
        if feature not in feature_cache:
            feature_cache[feature] = _feature_active(feature, installed_map, enabled_map)
        return feature_cache[feature]

    entries = []
    for spec in DEPENDENCIES:
        required_active = spec['always_required'] or any(active(item) for item in spec['required_by'])
        optional_active = any(active(item) for item in spec['optional_by'])
        available, detail = _run_probe(spec, probes, cache)
        if active('bcm-remote') and remote_requires(spec['id'], cache):
            required_active = True
        if spec['id'] in ('lego','python3-cryptography'):
            optional_active = False
        requirement = 'required' if required_active else 'optional'
        dependency_active = required_active or optional_active
        deployment_status = None
        package = spec['package']
        alternative_available = (
            spec['id'] == 'sunshine' and isinstance(detail, str)
            and (detail.startswith('Managed Sunshine AppImage') or detail.startswith('Flatpak Sunshine')))
        if (package and spec['kind'] not in ('device', 'directory', 'alternative')
                and snapshot.get('available') and not alternative_available):
            deployment_status = package_deployment_state(
                package, available=available, snapshot=snapshot)
        if spec['id'] == 'lego' and deployment_status == 'pending-install':
            optional_active = active('bcm-remote')
        if required_active:
            if deployment_status == 'pending-install' and not available:
                status = 'pending-install'
            elif deployment_status == 'pending-removal' and available:
                status = 'pending-removal'
            elif available:
                status = 'installed'
            else:
                status = 'missing'
        elif optional_active:
            if deployment_status == 'pending-install' and not available:
                status = 'pending-install'
            elif deployment_status == 'pending-removal' and available:
                status = 'pending-removal'
            elif available:
                status = 'optional-available'
            else:
                status = 'missing'
        else:
            status = 'not-required'
        features = sorted(set(spec['required_by']) | set(spec['optional_by']))
        forced_state = None
        if isinstance(probes, dict):
            override = probes.get(spec['id'], probes.get(spec['name']))
            if isinstance(override, dict):
                candidate = override.get('state') or override.get('status')
                if candidate in STATE_LABELS:
                    forced_state = candidate
        failure_detail = isinstance(detail, str) and (
            detail.startswith('Multiple Sunshine') or 'failed' in detail.lower())
        if forced_state:
            state = forced_state
        elif failure_detail and not available:
            state = 'failed'
        elif status in ('installed', 'optional-available'):
            state = 'installed'
        elif status in ('pending-install', 'pending-removal'):
            state = status
        elif status == 'missing':
            state = 'missing'
        else:
            disabled_association = any(
                isinstance(enabled_map.get(feature), dict)
                and enabled_map[feature].get('installed') is True
                and (enabled_map[feature].get('enabled') is False
                     or enabled_map[feature].get('desired') is False)
                or enabled_map.get(feature) is False
                for feature in features)
            state = 'disabled' if disabled_association else 'not-required'
        entries.append({
            'id': spec['id'],
            'name': spec['name'],
            'kind': spec['kind'],
            'package': package,
            'group': spec['group'],
            'groupLabel': GROUP_LABELS.get(spec['group'], spec['group']),
            'status': status,
            'state': state,
            'stateLabel': STATE_LABELS.get(state, state),
            'requirement': requirement,
            'required': requirement == 'required',
            'active': dependency_active,
            'available': bool(available),
            'deployment': deployment_status or ('installed' if available else 'missing'),
            'origin': (package_deployment_origin(package, available=available, snapshot=snapshot)
                       if package and spec['kind'] not in ('device', 'directory', 'alternative')
                       else ('available' if available else 'missing')),
            'pending': status in ('pending-install', 'pending-removal'),
            'rebootRequired': status in ('pending-install', 'pending-removal'),
            'configurationRequired': state == 'configuration-required',
            'failed': state == 'failed',
            'disabled': state == 'disabled',
            'features': features,
            'capability': PACKAGE_CAPABILITIES.get(package, ''),
            'components': _associated_components(spec, features),
            'note': spec['note'],
            'detail': detail,
        })
    return entries


def _spec_deployment_state(spec, available, probes, cache, snapshot):
    if (spec['package'] and spec['kind'] not in ('device', 'directory', 'alternative')
            and snapshot.get('available')):
        return package_deployment_state(spec['package'], available=available, snapshot=snapshot)
    return None


def missing_by_feature(features, *, probes=None, cache=None, deployment=None):
    """Return unavailable required dependency names for each feature."""
    result = {str(feature): [] for feature in features}
    snapshot = deployment if deployment is not None else deployment_snapshot(cache=cache)
    for spec in DEPENDENCIES:
        targets = [feature for feature in spec['required_by'] if feature in result]
        if 'bcm-remote' in result and remote_requires(spec['id'], cache):
            targets.append('bcm-remote')
        if not targets:
            continue
        available, detail = _run_probe(spec, probes, cache)
        alternative = (spec['id'] == 'sunshine' and isinstance(detail, str)
                       and (detail.startswith('Managed Sunshine AppImage')
                            or detail.startswith('Flatpak Sunshine')))
        state = None if alternative else _spec_deployment_state(spec, available, probes, cache, snapshot)
        unavailable = (state == 'pending-removal' if available
                       else state != 'pending-install')
        if unavailable:
            for feature in targets:
                result[feature].append(spec['name'])
    return {feature: sorted(set(names)) for feature, names in result.items()}


def pending_by_feature(features, *, probes=None, cache=None, deployment=None):
    """Return required dependencies staged for a reboot, grouped by feature."""
    result = {str(feature): [] for feature in features}
    snapshot = deployment if deployment is not None else deployment_snapshot(cache=cache)
    for spec in DEPENDENCIES:
        targets = [feature for feature in spec['required_by'] if feature in result]
        if 'bcm-remote' in result and remote_requires(spec['id'], cache):
            targets.append('bcm-remote')
        if not targets:
            continue
        available, _detail = _run_probe(spec, probes, cache)
        if available:
            continue
        state = _spec_deployment_state(spec, available, probes, cache, snapshot)
        if state != 'pending-install':
            continue
        for feature in targets:
            result[feature].append(spec['name'])
    return {feature: sorted(set(names)) for feature, names in result.items()}


def pending_removal_by_feature(features, *, probes=None, cache=None, deployment=None):
    """Return dependencies available now but scheduled for removal next boot."""
    result = {str(feature): [] for feature in features}
    snapshot = deployment if deployment is not None else deployment_snapshot(cache=cache)
    for spec in DEPENDENCIES:
        targets = [feature for feature in spec['required_by'] if feature in result]
        if 'bcm-remote' in result and remote_requires(spec['id'], cache):
            targets.append('bcm-remote')
        if not targets:
            continue
        available, detail = _run_probe(spec, probes, cache)
        alternative = (spec['id'] == 'sunshine' and isinstance(detail, str)
                       and (detail.startswith('Managed Sunshine AppImage')
                            or detail.startswith('Flatpak Sunshine')))
        state = None if alternative else _spec_deployment_state(spec, available, probes, cache, snapshot)
        if state != 'pending-removal':
            continue
        for feature in targets:
            result[feature].append(spec['name'])
    return {feature: sorted(set(names)) for feature, names in result.items()}


def dependency_report(installed=None, enabled=None, *, probes=None, cache=None, deployment=None):
    """Return the central dependency inventory and summary for UI surfaces."""
    entries = evaluate_dependencies(installed, enabled, probes=probes, cache=cache,
                                    deployment=deployment)
    groups = []
    for group_key in GROUP_ORDER:
        rows = [entry for entry in entries if entry['group'] == group_key]
        if not rows:
            continue
        groups.append({
            'id': group_key,
            'label': GROUP_LABELS[group_key],
            'entries': rows,
            'installed': [entry for entry in rows
                          if entry['status'] == 'installed' and entry['requirement'] == 'required'],
            'missing': [entry for entry in rows
                        if entry['status'] == 'missing' and entry['requirement'] == 'required'],
            'pendingInstall': [entry for entry in rows if entry['status'] == 'pending-install'],
            'pendingRemoval': [entry for entry in rows if entry['status'] == 'pending-removal'],
            'optional': [entry for entry in rows if entry['requirement'] == 'optional'],
        })
    missing_required = [entry for entry in entries
                        if entry['status'] == 'missing' and entry['requirement'] == 'required']
    pending_install_required = [entry for entry in entries
                                if entry['status'] == 'pending-install' and entry['requirement'] == 'required']
    pending_removal_required = [entry for entry in entries
                                if entry['status'] == 'pending-removal' and entry['requirement'] == 'required']
    blocking_required = [entry for entry in entries
                         if entry['requirement'] == 'required'
                         and entry['status'] in ('missing', 'pending-removal')]
    summary = {
        'total': len(entries),
        'required': sum(entry['requirement'] == 'required' for entry in entries),
        'installedRequired': sum(entry['requirement'] == 'required' and entry['status'] == 'installed'
                                 for entry in entries),
        'missingRequired': len(missing_required),
        'pendingInstallRequired': len(pending_install_required),
        'pendingRemovalRequired': len(pending_removal_required),
        'pendingInstall': sum(entry['status'] == 'pending-install' for entry in entries),
        'pendingRemoval': sum(entry['status'] == 'pending-removal' for entry in entries),
        'configurationRequired': sum(entry['state'] == 'configuration-required' for entry in entries),
        'failed': sum(entry['state'] == 'failed' for entry in entries),
        'disabled': sum(entry['state'] == 'disabled' for entry in entries),
        'missing': sum(entry['status'] == 'missing' for entry in entries),
        'blockingRequired': len(blocking_required),
        'rebootRequired': any(entry['status'] in ('pending-install', 'pending-removal')
                              for entry in entries),
        'repairRequired': bool(blocking_required),
        'optional': sum(entry['requirement'] == 'optional' for entry in entries),
        'optionalInstalled': sum(entry['requirement'] == 'optional'
                                 and entry['status'] == 'optional-available' for entry in entries),
        'optionalAvailable': sum(entry['status'] == 'optional-available' for entry in entries),
        'optionalMissing': sum(entry['status'] == 'missing' and entry['requirement'] == 'optional'
                               for entry in entries),
        'notNeeded': sum(entry['status'] == 'not-required' for entry in entries),
        'notRequired': sum(entry['status'] == 'not-required' for entry in entries),
        'installed': sum(entry['status'] == 'installed' for entry in entries),
    }
    return {'entries': entries, 'groups': groups, 'summary': summary,
            'missingRequired': missing_required,
            'pendingInstallRequired': pending_install_required,
            'pendingRemovalRequired': pending_removal_required,
            'blockingRequired': blocking_required}


evaluate = evaluate_dependencies


def command_available(name):
    """Probe one command using the central registry's availability rules."""
    return _command_available(name)


def package_available(package, *, command_check=None, probes=None, cache=None):
    """Probe whether any registered capability for a package is available."""
    check = command_check or _command_available
    specs = [spec for spec in DEPENDENCIES if spec['package'] == package]
    if not specs:
        return False
    for spec in specs:
        if spec['kind'] in ('command', 'alternative'):
            available = bool(check(spec['name']))
        else:
            available = bool(_run_probe(spec, probes, cache)[0])
        if available:
            return True
    return False


def dependency_available(identifier, *, probes=None, cache=None):
    """Probe one registered dependency by identifier."""
    for spec in DEPENDENCIES:
        if spec['id'] == identifier:
            return _run_probe(spec, probes, cache)[0]
    raise KeyError(identifier)


def requested_layers():
    return host_inventory.requested_layers(PACKAGES, sunshine_rpm())


def _layers_from_deployment(info):
    layers = set(info.get('layers', ())) & PACKAGES
    layers.discard('Sunshine')
    if 'Sunshine' in info.get('local', ()):
        layers.add('Sunshine')
    return layers


def stage(home, packages, runner, *, idempotent=False, components=()):
    selected = set(packages)
    if not selected or not selected <= PACKAGES:
        raise ValueError('Unknown Manager package selection.')
    data = read(home)
    snapshot = deployment_snapshot()
    snapshot_available = bool(snapshot.get('available'))
    before = (_layers_from_deployment(snapshot['next']) if snapshot_available
              else requested_layers())
    installed = {}
    states = {}
    for package in selected:
        if snapshot_available:
            booted = snapshot['booted']
            present = (package in booted['layers']
                       or package in booted['replacements']['present'])
            if not present:
                queried = rpm_present(package)
                if queried is True:
                    present = True
                elif queried is False:
                    present = False
                else:
                    present = package in booted['layers']
            installed[package] = present
            state = package_deployment_state(package, available=present, snapshot=snapshot)
            if state == 'installed' and not present:
                state = None
            states[package] = state
        else:
            installed[package] = rpm_present(package)
            states[package] = None

    fresh_missing = {package for package in selected
                     if states.get(package) == 'missing'
                     or (states.get(package) is None and installed.get(package) is False)}
    if not snapshot_available:
        for package in selected:
            if installed.get(package) is None and package not in (before or set()):
                fresh_missing.add(package)
    pending_install = {package for package in selected if states.get(package) == 'pending-install'}
    repairs = [(package, package_repair_action(package, snapshot))
               for package in sorted(selected) if states.get(package) == 'pending-removal']
    preexisting = {package for package in selected
                   if installed.get(package) is True and states.get(package) != 'pending-removal'
                   and package not in (before or set())}

    # A reset of a base-package override restores the image package without
    # adding a layer. Reversing someone else's removal never transfers ownership.
    base_restores = {name for name in fresh_missing
                     if package_repair_action(name, snapshot) == 'override-reset'}
    repair_names = {name for name, _ in repairs}
    known_owned = set(data.get('packages', []))
    if repair_names:
        try:
            previous = read_reboot_state(home)
        except (OSError, ValueError):
            previous = {}
        if (previous.get('reason') == 'Dependency removal' and previous.get('bootId')
                and previous['bootId'] == current_boot_id() and isinstance(previous.get('pendingRemoval'), list)):
            known_owned.update(name for name in previous['pendingRemoval'] if isinstance(name, str))
        preexisting.update(repair_names - known_owned)
    install_repo = fresh_missing - base_restores
    install_sunshine_fresh = 'Sunshine' in install_repo
    install_repo.discard('Sunshine')
    repair_repo, repair_override, repair_local = set(), list(base_restores), False
    for package, action in repairs:
        if action == 'override-reset':
            repair_override.append(package)
        elif action == 'local':
            if package != 'Sunshine' or before is None:
                raise ValueError('Cannot verify the current local package deployment.')
            repair_local = True
        else:
            repair_repo.add(package)
    install_repo.update(repair_repo)
    need_local = install_sunshine_fresh or repair_local
    runtime_only = set()
    new_owned = set()
    if install_repo or need_local:
        if need_local and before is None:
            raise ValueError('Cannot verify the current Sunshine deployment.')
        if install_sunshine_fresh and installed.get('Sunshine') is not False:
            raise ValueError('Cannot verify the current Sunshine deployment.')
        sunshine_context = None
        sunshine_rpm_path = None
        if need_local:
            sunshine_context = verified_sunshine()
            try:
                sunshine_rpm_path = sunshine_context.__enter__()
            except ValueError as error:
                if (install_sunshine_fresh and not repair_local
                        and 'No matching Sunshine package' in str(error)):
                    sunshine_context = None
                    runtime_only.add('Sunshine')
                else:
                    raise
        try:
            args = ['sudo', 'rpm-ostree', 'install', '--idempotent']
            args.extend(sorted(install_repo))
            if sunshine_rpm_path:
                args.append(sunshine_rpm_path)
            if len(args) > 4:
                runner(args)
                new_owned.update(install_repo - preexisting)
                if sunshine_rpm_path and 'Sunshine' not in preexisting:
                    new_owned.add('Sunshine')
        finally:
            if sunshine_context is not None:
                sunshine_context.__exit__(None, None, None)
    if new_owned and repair_override:
        data['packages'] = sorted(set(data.get('packages', [])) | new_owned)
        data['preexisting'] = sorted((set(data.get('preexisting', [])) | preexisting) - set(data['packages']))
        write(home, data)
    if repair_override:
        runner(['sudo', 'rpm-ostree', 'override', 'reset', *sorted(repair_override)])

    effective_fresh = fresh_missing - runtime_only
    processed = bool(effective_fresh or repairs)
    if snapshot_available:
        after_state = rpm_ostree_state() if processed else snapshot
        after = (_layers_from_deployment(after_state['next'])
                 if after_state.get('available') else None)
    else:
        after_state = snapshot
        after = requested_layers() if processed else before
    if before is not None and after is not None:
        # Keep explicit Manager requests that remain in the next deployment,
        # and record packages this transaction staged or restored.
        owned = ((set(data.get('packages', [])) & PACKAGES) & after) | new_owned
        data['packages'] = sorted(owned)
    elif new_owned:
        owned = set(data.get('packages', [])) & PACKAGES
        data['packages'] = sorted(owned | new_owned)
    data['preexisting'] = sorted(((set(data.get('preexisting', [])) | preexisting) &
                                  PACKAGES) - set(data.get('packages', [])))
    write(home, data)
    pending_repairs = repair_names
    if after_state.get('available'):
        changes = pending_package_changes(after_state)
        pending_repairs = repair_names.intersection(changes['pendingInstall'] + changes['pendingRemoval'])
    reboot_required = bool(effective_fresh or pending_repairs or pending_install)
    if reboot_required:
        try:
            record_reboot_state(home,
                                pending_install=pending_install | effective_fresh,
                                pending_removal=set(),
                                components=components,
                                reason='Installation or repair',
                                snapshot=after_state if snapshot_available else None)
        except (OSError, ValueError):
            pass
    return {
        'requested': sorted(selected),
        'staged': sorted(new_owned),
        'repaired': sorted(package for package, _action in repairs),
        'pendingInstall': sorted(pending_install),
        'runtime': sorted(runtime_only),
        'preexisting': sorted(preexisting),
        'rebootRequired': reboot_required,
    }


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
    if layers is None:
        snapshot = deployment_snapshot()
        if snapshot.get('available'):
            layers = _layers_from_deployment(snapshot['next'])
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
    lines = ['Complete Cleanup only. Review shared use before removing Manager-installed layers.']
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
    if plan['known']:
        lines.append('Removing Manager-installed RPM layers requires restarting Bazzite (reboot required).')
    return '\n'.join(lines)


def remove(home, shown, *, keep_packages=(), runner=subprocess.run, tailscale_in_use):
    """Remove recorded layers and services. Callers pass remote_tailscale.other_uses."""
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
        try:
            if 'tailscale' not in data.get('packages',[]) or tailscale_in_use():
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
            try:
                record_reboot_state(home, pending_removal=selected,
                                    reason='Dependency removal')
            except (OSError, ValueError):
                pass
            print('Dependency removal staged. Restart Bazzite to complete it.')
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            errors.append(f'RPM layers: {error}')
    if errors:
        raise ValueError('\n'.join(errors))
