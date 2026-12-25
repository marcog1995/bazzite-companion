"""Private desktop preferences shared by the native window and its UI."""
import configparser
import re
import shutil
import subprocess
from pathlib import Path

import bcm_paths
import remote_access as access

# The sidebar and two standard editor fields fit at this logical width.
# The height leaves room for a page heading, controls and a working area.
MIN_WIDTH, MIN_HEIGHT = 860, 600
THEMES = ('system', 'light', 'dark')
QUICK_PANEL_PANELS = ('status', 'quick', 'favorites', 'displays', 'controllers', 'remote')


def _parse_rgb_luminance(value):
    match = re.fullmatch(r'\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*', str(value or ''))
    if not match:
        return None
    r, g, b = (min(255, int(part)) for part in match.groups())
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def detect_system_color_scheme(home=None):
    """Detect effective desktop color scheme ('dark' or 'light') using standard KDE/XDG signals."""
    base = Path(home) if home is not None else Path.home()
    gdbus = shutil.which('gdbus')
    if gdbus:
        for dest, obj_path, iface in (
            ('org.freedesktop.portal.Desktop', '/org/freedesktop/portal/desktop', 'org.freedesktop.portal.Settings.Read'),
            ('org.freedesktop.impl.portal.desktop.kde', '/org/freedesktop/portal/desktop', 'org.freedesktop.impl.portal.Settings.Read'),
        ):
            try:
                res = subprocess.run(
                    [gdbus, 'call', '--session', '--dest', dest, '--object-path', obj_path,
                     '--method', iface, 'org.freedesktop.appearance', 'color-scheme'],
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=2, check=False)
                if res.returncode == 0 and res.stdout:
                    # XDG spec: 0 = no preference, 1 = prefer dark, 2 = prefer light.
                    match = re.search(r'uint32\s+(\d+)', res.stdout)
                    if match:
                        val = int(match.group(1))
                        if val == 1:
                            return 'dark'
                        if val == 2:
                            return 'light'
            except (OSError, subprocess.SubprocessError):
                pass
    gsettings = shutil.which('gsettings')
    if gsettings:
        try:
            res = subprocess.run(
                [gsettings, 'get', 'org.gnome.desktop.interface', 'color-scheme'],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=2, check=False)
            if res.returncode == 0:
                out = res.stdout.strip().strip("'\"").lower()
                if out == 'prefer-dark':
                    return 'dark'
                if out == 'prefer-light':
                    return 'light'
        except (OSError, subprocess.SubprocessError):
            pass
    # KDE Plasma writes effective window background RGB into ~/.config/kdeglobals regardless of theme name.
    kdeglobals = base / '.config/kdeglobals'
    if kdeglobals.is_file():
        parser = configparser.RawConfigParser(strict=False)
        try:
            parser.read(kdeglobals, encoding='utf-8')
            if parser.has_option('Colors:Window', 'BackgroundNormal'):
                lum = _parse_rgb_luminance(parser.get('Colors:Window', 'BackgroundNormal'))
                if lum is not None:
                    return 'dark' if lum < 128 else 'light'
        except (OSError, configparser.Error):
            pass
    for ini_rel in ('.config/gtk-4.0/settings.ini', '.config/gtk-3.0/settings.ini'):
        ini = base / ini_rel
        if ini.is_file():
            parser = configparser.RawConfigParser(strict=False)
            try:
                parser.read(ini, encoding='utf-8')
                if parser.has_option('Settings', 'gtk-application-prefer-dark-theme'):
                    val = parser.get('Settings', 'gtk-application-prefer-dark-theme').strip().lower()
                    if val in ('1', 'true', 'yes'):
                        return 'dark'
                    if val in ('0', 'false', 'no'):
                        return 'light'
            except (OSError, configparser.Error):
                pass
    return 'light'


QUICK_PANEL_QUICK_ACCESS = (
    'app-launcher', 'sleep-timer', 'qr-pairing', 'file-transfer', 'settings', 'automation', 'shortcuts',
)
DEFAULT_QUICK_ACCESS = ('app-launcher', 'sleep-timer', 'qr-pairing', 'file-transfer', 'settings')


def quick_panel_layout(path=None):
    path = path or bcm_paths.config_dir()/'quick-panel.json'
    values = access.read(Path(path), {})
    raw_order = values.get('order') if isinstance(values, dict) else None
    order = [p for p in (raw_order if isinstance(raw_order, list) else []) if p in QUICK_PANEL_PANELS]
    for p in QUICK_PANEL_PANELS:
        if p not in order:
            order.append(p)
    raw_hidden = values.get('hidden') if isinstance(values, dict) else None
    hidden = [p for p in (raw_hidden if isinstance(raw_hidden, list) else []) if p in QUICK_PANEL_PANELS]
    raw_qa = values.get('quickAccess') if isinstance(values, dict) else None
    if isinstance(raw_qa, list):
        qa = [q for q in dict.fromkeys(raw_qa) if q in QUICK_PANEL_QUICK_ACCESS]
    else:
        qa = list(DEFAULT_QUICK_ACCESS)
    return {'order': order, 'hidden': list(dict.fromkeys(hidden)), 'quickAccess': qa}


def save_quick_panel_layout(values, path=None):
    if not isinstance(values, dict):
        raise ValueError('Invalid Quick Panel layout.')
    if values.get('reset') is True:
        document = {'order': list(QUICK_PANEL_PANELS), 'hidden': [], 'quickAccess': list(DEFAULT_QUICK_ACCESS)}
    else:
        existing = quick_panel_layout(path)
        raw_order = values.get('order', existing['order'])
        raw_hidden = values.get('hidden', existing['hidden'])
        raw_qa = values.get('quickAccess', existing['quickAccess'])
        if not isinstance(raw_order, list) or not isinstance(raw_hidden, list) or not isinstance(raw_qa, list):
            raise ValueError('Invalid Quick Panel layout lists.')
        order = [p for p in dict.fromkeys(raw_order) if p in QUICK_PANEL_PANELS]
        for p in QUICK_PANEL_PANELS:
            if p not in order:
                order.append(p)
        hidden = [p for p in dict.fromkeys(raw_hidden) if p in QUICK_PANEL_PANELS]
        qa = [q for q in dict.fromkeys(raw_qa) if q in QUICK_PANEL_QUICK_ACCESS]
        document = {'order': order, 'hidden': hidden, 'quickAccess': qa}
    path = path or bcm_paths.config_dir()/'quick-panel.json'
    access.write(Path(path), document)
    return document


def settings(path=None):
    path = path or bcm_paths.config_dir()/'manager-ui.json'
    values = access.read(Path(path), {})
    return {'theme':values.get('theme') if values.get('theme') in THEMES else 'system',
            'startMaximized':values.get('startMaximized') is not False,
            'updateCheck':values.get('updateCheck') is not False}


def save(values, path=None):
    # Backups and pages from earlier releases do not send the newer field.
    values = {'updateCheck':True, **values}
    if values.get('theme') not in THEMES or type(values.get('startMaximized')) is not bool:
        raise ValueError('Choose a supported theme and window preference.')
    if type(values['updateCheck']) is not bool:
        raise ValueError('Choose whether to check for new versions.')
    path = path or bcm_paths.config_dir()/'manager-ui.json'
    document = {key:values[key] for key in ('theme','startMaximized','updateCheck')}
    access.write(Path(path),document)
    return document


# The guided setup record contains choices only. Live readiness comes from Remote.
REMOTE_SETUP_DEFAULTS = {'connection':'', 'streaming':'ask', 'pairingSkipped':False,
                         'dismissed':False, 'remindAfter':0}


def remote_setup(path=None):
    path = path or bcm_paths.config_dir()/'remote-guided-setup.json'
    values = access.read(Path(path), {})
    return {key:values.get(key, default) for key,default in REMOTE_SETUP_DEFAULTS.items()}


def save_remote_setup(values, path=None):
    if (not isinstance(values,dict) or set(values) != set(REMOTE_SETUP_DEFAULTS) or
            values['connection'] not in ('', *access.CONNECTIONS) or
            values['streaming'] not in ('ask','requested','skipped') or
            any(type(values[key]) is not bool for key in ('pairingSkipped','dismissed')) or
            type(values['remindAfter']) is not int or not 0 <= values['remindAfter'] <= 2**53-1):
        raise ValueError('Invalid Remote guided setup preferences.')
    path = path or bcm_paths.config_dir()/'remote-guided-setup.json'
    access.write(Path(path), values)
    return values


def window_size(width, height):
    minimum = min(MIN_WIDTH,width), min(MIN_HEIGHT,height)
    initial = max(minimum[0], min(1320,width - 80)), max(minimum[1], min(860,height - 80))
    return minimum, initial
