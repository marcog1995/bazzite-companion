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


GROUP_LABELS = {
    'core': 'Core host tools',
    'clipboard': 'Clipboard and input',
    'streaming': 'Remote Streaming',
    'remote': 'Remote, HTTPS and networking',
    'controllers': 'Controllers and Wake on Controller',
    'audio-display': 'Audio, displays and media',
    'system': 'System, power and session',
    'ssh': 'SSH',
}
GROUP_ORDER = tuple(GROUP_LABELS)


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
        import remote_streaming as streaming
    except (ImportError, OSError):
        return False, 'Remote Streaming support is unavailable.'
    try:
        provider, scope, units = streaming.provider()
    except ValueError as error:
        return False, str(error)
    except (OSError, subprocess.SubprocessError):
        provider, scope, units = None, '', []
    if provider == 'flatpak':
        scope_label = scope.lstrip('-') or 'flatpak'
        return True, f'Flatpak Sunshine detected ({scope_label}).'
    if provider == 'native':
        return True, 'Native or external Sunshine installation detected.'
    try:
        config = streaming.settings()
    except (OSError, ValueError):
        config = {}
    if (streaming.PORTABLE / 'usr/bin/sunshine').is_file():
        return True, 'Managed Sunshine AppImage is installed.'
    if streaming.NATIVE.is_file() and config.get('managed'):
        return True, 'Managed native Sunshine is available.'
    if config.get('kind') == 'flatpak':
        return True, 'Configured Flatpak Sunshine provider.'
    if sunshine_rpm():
        return False, 'No Sunshine installation detected. The verified RPM can be staged during installation.'
    return False, 'No Sunshine installation detected.'


def _probe_bridge():
    try:
        import remote_streaming as streaming
    except (ImportError, OSError):
        return False, 'Remote Streaming support is unavailable.'
    artifact = streaming.ARTIFACT
    if (artifact / 'web-server').is_file() and (artifact / 'static/stream.html').is_file():
        return True, 'Pinned Moonlight Web Stream bridge is installed.'
    return False, 'The bridge is downloaded during Remote Streaming installation.'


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
         required_by=('clipboard', 'remote-clipboard'), note='X11 clipboard fallback.'),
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
    _dep('lego', 'lego', package='lego', group='remote', optional_by=('bcm-remote',),
         note='Automatic Local HTTPS certificate setup and renewal.'),
    _dep('tailscale', 'tailscale', package='tailscale', group='remote', optional_by=('bcm-remote',),
         note='Optional Tailscale HTTPS listener.'),
    _dep('ethtool', 'ethtool', package='ethtool', group='remote', optional_by=('bcm-remote',),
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
    _dep('pactl', 'pactl', package='pulseaudio-utils', group='audio-display', modules=('audio',),
         required_by=('system-audio',), optional_by=('display-hdr', 'remote-streaming', 'controller-input'),
         note='Controls PipeWire/PulseAudio outputs, display audio and USB and Bluetooth controller audio output.'),
    _dep('parec', 'parec', package='pulseaudio-utils', group='audio-display',
         optional_by=('controller-input',),
         note='Captures the managed DualSense Bluetooth audio sink for headphone playback.'),
    _dep('libopus', 'libopus.so.0', kind='library', package='opus', group='audio-display',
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
    for _module in _spec['install_modules']:
        COMMANDS.setdefault(_module, {})[_spec['name']] = _spec['package']

STREAMING_REQUIRED_COMMANDS = tuple(
    spec['name'] for spec in DEPENDENCIES if 'streaming' in spec['checks'])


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


def evaluate_dependencies(installed=None, enabled=None, *, probes=None, cache=None):
    """Classify host dependencies for installed and enabled features.

    ``installed`` maps component/module identifiers to booleans or is an
    iterable of installed identifiers. ``enabled`` maps feature identifiers to
    booleans or to component-health mappings containing ``enabled`` and
    ``installed``. Only dependencies required by installed and enabled
    features can become missing requirements; disabled or absent features
    leave their dependencies optional or not needed.
    """
    installed_map = _normalize_installed(installed)
    enabled_map = enabled if isinstance(enabled, dict) else {}
    feature_cache = {}

    def active(feature):
        if feature not in feature_cache:
            feature_cache[feature] = _feature_active(feature, installed_map, enabled_map)
        return feature_cache[feature]

    entries = []
    for spec in DEPENDENCIES:
        required_active = spec['always_required'] or any(active(item) for item in spec['required_by'])
        optional_active = any(active(item) for item in spec['optional_by'])
        available, detail = _run_probe(spec, probes, cache)
        requirement = 'required' if required_active else 'optional'
        dependency_active = required_active or optional_active
        if available:
            status = 'installed'
        elif dependency_active:
            status = 'missing'
        else:
            status = 'not-needed'
        features = sorted(set(spec['required_by']) | set(spec['optional_by']))
        entries.append({
            'id': spec['id'],
            'name': spec['name'],
            'kind': spec['kind'],
            'package': spec['package'],
            'group': spec['group'],
            'groupLabel': GROUP_LABELS.get(spec['group'], spec['group']),
            'status': status,
            'requirement': requirement,
            'required': requirement == 'required',
            'active': dependency_active,
            'available': bool(available),
            'features': features,
            'components': _associated_components(spec, features),
            'note': spec['note'],
            'detail': detail,
        })
    return entries


def missing_by_feature(features, *, probes=None, cache=None):
    """Return unavailable required dependency names for each feature."""
    result = {str(feature): [] for feature in features}
    for spec in DEPENDENCIES:
        targets = [feature for feature in spec['required_by'] if feature in result]
        if not targets:
            continue
        available, _detail = _run_probe(spec, probes, cache)
        if not available:
            for feature in targets:
                result[feature].append(spec['name'])
    return {feature: sorted(set(names)) for feature, names in result.items()}


def dependency_report(installed=None, enabled=None, *, probes=None, cache=None):
    """Return the central dependency inventory and summary for UI surfaces."""
    entries = evaluate_dependencies(installed, enabled, probes=probes, cache=cache)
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
            'optional': [entry for entry in rows if entry['requirement'] == 'optional'],
        })
    missing_required = [entry for entry in entries
                        if entry['status'] == 'missing' and entry['requirement'] == 'required']
    summary = {
        'total': len(entries),
        'required': sum(entry['requirement'] == 'required' for entry in entries),
        'installedRequired': sum(entry['requirement'] == 'required' and entry['status'] == 'installed'
                                 for entry in entries),
        'missingRequired': len(missing_required),
        'optional': sum(entry['requirement'] == 'optional' for entry in entries),
        'optionalInstalled': sum(entry['requirement'] == 'optional' and entry['status'] == 'installed'
                                 for entry in entries),
        'optionalMissing': sum(entry['requirement'] == 'optional' and entry['status'] == 'missing'
                               for entry in entries),
        'notNeeded': sum(entry['status'] == 'not-needed' for entry in entries),
        'installed': sum(entry['status'] == 'installed' for entry in entries),
        'missing': sum(entry['status'] == 'missing' for entry in entries),
    }
    return {'entries': entries, 'groups': groups, 'summary': summary,
            'missingRequired': missing_required}


evaluate = evaluate_dependencies


def command_available(name):
    """Probe one command using the central registry's availability rules."""
    return _command_available(name)


def dependency_available(identifier, *, probes=None, cache=None):
    """Probe one registered dependency by identifier."""
    for spec in DEPENDENCIES:
        if spec['id'] == identifier:
            return _run_probe(spec, probes, cache)[0]
    raise KeyError(identifier)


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
