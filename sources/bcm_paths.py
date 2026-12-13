"""Paths and identities shared by the BCM desktop and installed backend."""

import os
from pathlib import Path

SLUG = 'bazzite-companion-manager'
NAME = 'Bazzite Companion Manager'
APP_ID = 'io.github.marcog1995.BazziteCompanionManager'
APP_FILE_NAME = 'Bazzite-Companion-Manager.pyz'
DECKY_FOLDER = 'BazziteCompanionManager'
DECKY_PACKAGE = SLUG + '-decky'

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


def sudoers_rule(username, feature):
    commands = {
        'power': '/usr/bin/systemctl poweroff, /usr/bin/systemctl reboot, /usr/bin/systemctl suspend',
        'display-manager': '/usr/bin/systemctl restart display-manager.service',
    }
    return f'{username} ALL=(root) NOPASSWD: {commands[feature]}'
