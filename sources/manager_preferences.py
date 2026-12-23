"""Private desktop preferences shared by the native window and its UI."""
from pathlib import Path

import bcm_paths
import remote_access as access

# The sidebar and two standard editor fields fit at this logical width.
# The height leaves room for a page heading, controls and a working area.
MIN_WIDTH, MIN_HEIGHT = 860, 600
THEMES = ('system', 'light', 'dark')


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
