"""One small private log for problems that the user interface cannot show.

Records name the component, the event, the error type and the source line.
Messages, paths, addresses and values are never written, because they can hold
personal data. Logging never raises and never blocks the caller for long.
"""
from __future__ import annotations

import errno
import fcntl
import os
import re
import threading
import time

import bcm_paths

NAME = 'companion.log'
MAX_BYTES = 256 * 1024
REPEAT_SECONDS = 300
_WORD = re.compile(r'[^a-z0-9_.-]+')
_recent = {}
_lock = threading.Lock()


def path(home=None):
    return bcm_paths.cache_dir(home) / NAME


def _origin(error):
    """Return the last project source line in the traceback, by file name only."""
    found = ''
    trace = error.__traceback__
    while trace is not None:
        name = os.path.basename(trace.tb_frame.f_code.co_filename)
        if name.endswith('.py'):
            found = f'{name}:{trace.tb_lineno}'
        trace = trace.tb_next
    return found


def describe(error):
    if error is None:
        return ''
    text = type(error).__name__
    if isinstance(error, OSError) and error.errno in errno.errorcode:
        text += '/' + errno.errorcode[error.errno]
    return text + (' at ' + _origin(error) if error.__traceback__ else '')


def record(component, event, error=None):
    """Write one line, at most once every five minutes for the same problem."""
    try:
        component, event = (_WORD.sub('-', str(value).lower())[:60] for value in (component, event))
        detail = describe(error)
        key = component, event, detail
        now = time.monotonic()
        with _lock:
            last, skipped = _recent.get(key, (None, 0))
            if last is not None and now - last < REPEAT_SECONDS:
                _recent[key] = last, skipped + 1
                return
            if len(_recent) > 200:
                _recent.clear()
            _recent[key] = now, 0
            line = f'{time.strftime("%Y-%m-%dT%H:%M:%S%z")} {component} {event}'
            line += (' ' + detail if detail else '') + (f' (+{skipped} repeats)' if skipped else '')
            _append((line + '\n').encode('ascii', 'replace'))
    except Exception:
        pass  # A failed log entry must never affect the feature being used.


def _append(data):
    target = path()
    if target.parent.is_symlink() or target.is_symlink():
        return
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(target, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, 'ab') as output:
        fcntl.flock(output, fcntl.LOCK_EX)
        if os.fstat(output.fileno()).st_size + len(data) > MAX_BYTES and target.stat().st_ino == os.fstat(output.fileno()).st_ino:
            os.replace(target, target.with_suffix('.log.1'))
            return _append(data)
        output.write(data)


def tail(limit=80, home=None):
    """Return recent records for the support bundle."""
    target = path(home)
    try:
        if target.is_symlink():
            return []
        return target.read_text(encoding='ascii', errors='replace').splitlines()[-limit:]
    except OSError:
        return []


def file_size(home=None):
    try:
        return path(home).stat().st_size
    except OSError:
        return 0
