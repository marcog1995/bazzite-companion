"""Load the packaged Manager modules in a test process."""
import importlib
from pathlib import Path
import sys


def isolated(name):
    return name in ('manager', 'config_transaction', 'config_backup') or (
        name.startswith('manager_') and name != 'manager_preferences')


def load_manager(payload):
    """Import a fresh Manager from an extracted package.

    Shared modules that the test already imported stay in place, so patches on
    them reach the Manager. Only the manager_* modules come from the package.
    """
    previous = {name:sys.modules.pop(name) for name in tuple(sys.modules) if isolated(name)}
    sys.path.insert(0, str(Path(payload)))
    try:
        return importlib.import_module('manager')
    finally:
        sys.path.remove(str(Path(payload)))
        for name in tuple(sys.modules):
            if isolated(name):
                del sys.modules[name]
        sys.modules.update(previous)
