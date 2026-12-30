"""Paths and identities shared by the Bazzite Companion desktop and installed backend."""

import os
import re
from pathlib import Path

def game_output_path(home):
    return home/'.config/environment.d/90-bcm-gamemode-display.conf'


def managed_game_output(home):
    path=game_output_path(home)
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        return None
    try:
        match=re.fullmatch(rb'OUTPUT_CONNECTOR=([A-Za-z][A-Za-z0-9_-]{0,60})(?:,\*)?\n',path.read_bytes())
        return match[1].decode() if match else None
    except OSError:
        return None


SLUG = 'bazzite-companion-manager'
NAME = 'Bazzite Companion Manager'
APP_ID = 'io.github.marcog1995.BazziteCompanionManager'
APP_FILE_NAME = 'Bazzite-Companion-Manager.pyz'
DECKY_FOLDER = 'BazziteCompanionManager'
# Retain the installed folder and service IDs for in-place upgrades.
PROJECT_NAME = 'Bazzite Companion'
DECKY_NAMES = (PROJECT_NAME, NAME)
DECKY_PACKAGE = 'bazzite-companion-decky'

REMOTE_UNIT = 'bcm-remote.service'
REMOTE_STREAMING_UNIT = 'bcm-remote-streaming.service'
LEGACY_STREAM_UNIT = 'bcm-remote-desktop.service'


def streaming_dir(parent):
    # Existing Sunshine and bridge records contain absolute paths. Keep one
    # storage root per installation, including during old-launcher rollback.
    old = parent / 'remote-desktop'
    current = parent / 'remote-streaming'
    return old if not current.exists() and old.is_dir() and not old.is_symlink() else current


STEAM_UNIT = 'bcm-controller-steam.service'
GAMEPAD_UNIT = 'bcm-controller-gamepads.service'
KEYBOARD_UNIT = 'bcm-keyboard-hotkeys.service'
YDOTOOL_UNIT = 'bcm-ydotoold.service'
REMOTE_EXEC = f'ExecStart=/usr/bin/python3 "%h/.local/share/{SLUG}/backend/remote_server.py"'
_YDO_EXEC = 'ExecStart=/usr/bin/ydotoold --socket-path=/run/ydotool/socket --socket-perm=0660'
_KEYBOARD_EXEC = f'ExecStart=/usr/bin/python3 /usr/local/libexec/{SLUG}/keyboard_hotkeys.py '


def owns_unit(path):
    """Match both the service marker and its single managed launch command."""
    if path.is_symlink() or not path.is_file():
        return False
    try:
        lines = [line.strip() for line in path.read_text().splitlines()]
    except (OSError, UnicodeError):
        return False
    commands = [line for line in lines if line.partition('=')[0].strip() == 'ExecStart']
    if len(commands) != 1:
        return False
    command = commands[0]

    def marked(current, legacy):
        return any('Description='+name in lines for name in (current, legacy))

    if path.name == REMOTE_UNIT:
        return command == REMOTE_EXEC and marked('Bazzite Companion Remote', 'Bazzite Companion Manager - BCM Remote')
    if path.name == YDOTOOL_UNIT:
        return command == _YDO_EXEC and marked('Bazzite Companion input daemon',
                                             'BCM Toolkit ydotool daemon (only if no other daemon configured)')
    if path.name == KEYBOARD_UNIT:
        return (marked('Bazzite Companion keyboard shortcuts', 'BCM Toolkit keyboard shortcuts')
                and command.startswith(_KEYBOARD_EXEC)
                and bool(re.fullmatch(r'[A-Za-z_][\w.-]*',command[len(_KEYBOARD_EXEC):])))
    if path.name not in (GAMEPAD_UNIT, STEAM_UNIT):
        return False
    script, profile = (('bcm-controller-gamepads.py','generic') if path.name == GAMEPAD_UNIT
                       else ('steam_hid.py','steam'))
    expected = (f'ExecStart=/usr/bin/python3 %h/.local/share/{SLUG}/bin/{script} --run '
                f'--config %h/.config/{SLUG}/controllers/{profile}.json')
    return command == expected and marked('Bazzite Companion controller input - '+path.stem,
                                          'BCM Controller Shortcuts - '+path.stem)



def config_dir(home=None):
    return (home or Path.home()) / '.config' / SLUG


def data_dir(home=None):
    return (home or Path.home()) / '.local/share' / SLUG


def app_dir(home=None):
    return (home or Path.home()) / '.local/opt' / SLUG


def cache_dir(home=None):
    return (home or Path.home()) / '.cache' / SLUG


def runtime_dir():
    return Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')


def validate_username(username):
    if not isinstance(username,str) or not re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_-]{0,31}',username):
        raise ValueError('Invalid account name for sudoers')
    return username


def sudoers_path(username, feature):
    validate_username(username)
    if feature not in ('power','display-manager'):
        raise ValueError('Unknown sudoers feature')
    return Path('/etc/sudoers.d') / f'bcm-{feature}-{username}'


def sudoers_rule(username, feature):
    validate_username(username)
    commands = {
        'power': '/usr/bin/systemctl poweroff, /usr/bin/systemctl reboot, /usr/bin/systemctl suspend',
        'display-manager': '/usr/bin/systemctl restart display-manager.service',
    }
    return f'{username} ALL=(root) NOPASSWD: {commands[feature]}'
