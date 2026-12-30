"""Diagnostics, sanitized support bundles and bug reports."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import webbrowser
from urllib.parse import urlencode

import bcm_paths
import host_dependencies
import manager_components
import remote_acme
import manager_core as core
import manager_keyboard
from release_manager import KEYBOARD_UNIT, KEYBOARD_UNITS


def diagnose():
    commands = [
        ('Desktop session', [str(core.BIN/'session-switch'),'status']) if (core.BIN/'session-switch').is_file() else ('Desktop session', ['bash','-c','echo Toolkit is not installed']),
        ('ydotool socket', ['bash','-c','test -S /run/ydotool/socket && echo SOCKET OK || echo SOCKET MISSING']),
    ]
    keyboard = [unit for unit in KEYBOARD_UNITS if core.status(unit) not in ('unknown','not-installed')]
    commands.append(('Keyboard shortcuts', ['systemctl','is-active',*(keyboard or [KEYBOARD_UNIT])]))
    if (core.BIN/'power-ssh').is_file():
        commands.append(('Power commands authorization',[str(core.BIN/'power-ssh'),'--check']))
    if (core.BIN/'controller-shortcuts-config').is_file():
        commands.append(('Controller configuration validation',[str(core.BIN/'controller-shortcuts-config'),'--check']))
    # Read-only host dependency scan; never layer packages from Diagnostics.
    try:
        installed=manager_components.installed_components()
        probe_cache={}
        feature_states=manager_components.component_health(installed,cache=probe_cache)
        report=host_dependencies.dependency_report(installed,feature_states,cache=probe_cache)
        checks=[]
        for entry in report['entries']:
            if entry['status'] == 'installed':
                state = 'INSTALLED'
            elif entry['status'] == 'optional-available':
                state = 'INSTALLED (OPTIONAL)'
            elif entry['status'] == 'pending-install':
                state = 'PENDING INSTALLATION — REBOOT REQUIRED'
            elif entry['status'] == 'pending-removal':
                state = 'PENDING REMOVAL — REBOOT REQUIRED'
            elif entry.get('state') == 'configuration-required':
                state = 'CONFIGURATION REQUIRED'
            elif entry.get('state') == 'failed':
                state = 'FAILED'
            elif entry.get('state') == 'disabled':
                state = 'DISABLED'
            elif entry['status'] == 'missing':
                label = 'MISSING OPTIONAL' if entry['requirement'] == 'optional' else 'MISSING'
                state = label + (f' ({entry["package"]})' if entry['package'] else '')
            else:
                state = 'NOT REQUIRED'
            capability = entry.get('capability')
            name = entry['name'] + (f' ({capability})' if capability else '')
            checks.append(f'{entry["requirement"]}: {name} -> {state}')
        if report['summary'].get('pendingInstall'):
            checks.append('PENDING INSTALLATION — REBOOT REQUIRED: some dependencies are staged for the next deployment.')
        if report['summary'].get('pendingRemoval'):
            checks.append('PENDING REMOVAL — REBOOT REQUIRED: some dependencies are scheduled for removal in the next deployment.')
        for group, services in core.visible_services().items():
            checks.extend(f'{group}: {row["unit"]} ({row["scope"]}) → {row["state"]}' for row in services)
        summary='\n'.join(checks) if checks else 'No host dependencies to check'
    except (OSError,ValueError,TypeError) as exc:
        summary=str(exc)
    text=['=== System dependencies ===\n'+summary+'\n']
    host_checks=[]
    check_specs={
        'Desktop session':('desktop-session','displays-session'),
        'ydotool socket':('ydotool-socket','controllers-input'),
        'Keyboard shortcuts':('keyboard-shortcuts-service','controllers-input'),
        'Power commands authorization':('power-authorization','dependencies'),
        'Controller configuration validation':('controller-configuration','controllers-input'),
    }
    for name,cmd in commands:
        result=core.script_check(cmd,12)
        text.append('=== '+name+' ===\n'+result['output']+'\n')
        spec=check_specs.get(name)
        if not spec:
            continue
        identifier,category=spec
        output=(result.get('output') or '').strip()
        code=result.get('code',1)
        detail=' '.join(line.strip() for line in output.splitlines() if line.strip())[:400] or 'No output.'
        if name=='ydotool socket':
            if 'SOCKET OK' in output:
                status_value,detail='passed','ydotool socket is available.'
            elif 'SOCKET MISSING' in output:
                status_value,detail='failed','ydotool socket is missing.'
            else:
                status_value='unavailable'
        elif name=='Desktop session':
            if 'Toolkit is not installed' in output:
                status_value,detail='unavailable','The desktop session helper is not installed.'
            else:
                status_value='passed' if code==0 else 'failed'
        elif name=='Keyboard shortcuts':
            lowered=output.lower()
            if code==0 or lowered.strip()=='active':
                status_value='passed'
            elif 'failed' in lowered:
                status_value='failed'
            else:
                status_value='unavailable'
        else:
            status_value='passed' if code==0 else 'failed'
        host_checks.append({'id':identifier,'category':category,'label':name,
                            'status':status_value,'detail':detail})
    if keyboard:
        try:
            if not (core.CONF/'hotkeys.json').is_file():
                raise ValueError
            manager_keyboard.get_hotkeys()
        except (OSError,ValueError,TypeError,KeyError):
            detail='Keyboard settings unavailable. The listener keeps its last valid shortcuts until restart. Review the file or restore defaults.'
            text.append(detail)
            host_checks.append(dict(id='keyboard-configuration',category='controllers-input',
                                    label='Keyboard settings',status='warning',detail=detail))
    return {'output':'\n'.join(text),'checks':host_checks}


_DNS_KEYS = '|'.join(re.escape(key) for _,key,_,_ in remote_acme.PROVIDERS.values())
_DIAGNOSTIC_REDACTIONS = (
    (re.compile(r'(?im)\b(?:authorization|cookie|set-cookie|proxy-authorization)\s*:\s*[^\r\n]+'), '[REDACTED]'),
    (re.compile(r'(?i)(https?://)[^/\s@]+@'), r'\1[REDACTED]@'),
    (re.compile(r'''(?i)\b[\w-]*(?:token|secret|password|credential|api[_-]?key|clipboard|typedText)["']?\s*[:=]\s*(?:"(?:\\.|[^"\\])*"|'[^']*'|\S+)'''), '[REDACTED]'),
    (re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----'), '[REDACTED PRIVATE KEY]'),
    (re.compile(r'(?i)\b(Bearer|Token)\s+[A-Za-z0-9._~+/=-]{8,}'), r'\1 [REDACTED]'),
    (re.compile(r'(?i)(bcm-auth\.)[0-9a-f]{32}\.[A-Za-z0-9_-]{16,}'), r'\1[REDACTED]'),
    (re.compile(r'(?i)(#pair=|\b(?:token|code|password|secret|api[_-]?key)\s*[=:]\s*)[^\s&"\']+'), r'\1[REDACTED]'),
    (re.compile(r'https://login\.tailscale\.com/\S+'), 'https://login.tailscale.com/[REDACTED]'),
    (re.compile(rf"""(?i)\b({_DNS_KEYS}|X-Bazzite-Token)["']?\s*[:=]\s*(?:"(?:\\.|[^"\\])*"|'[^']*'|\S+)"""),
     r'\1=[REDACTED]'),
)


# Validate candidates before replacing them. Colons also occur in timestamps.
_IPV4 = r'(?:\d{1,3}\.){3}\d{1,3}'
_ADDRESS = re.compile(
    r'(?i)(?<![0-9a-f])(?:'
    r'(?:[0-9a-f]{1,4}:|:(?=:))(?:[0-9a-f]{0,4}:){1,6}'
    rf'(?:{_IPV4}|[0-9a-f]{{0,4}})(?:%[\w.-]+)?|'
    r'(?:[0-9a-f]{2}[-_]){5}[0-9a-f]{2}|'
    r'(?:(?<=bcm_dualsense_bt_)|(?<=mac=))[0-9a-f]{12}|'
    rf'{_IPV4})(?![0-9a-f])')


def mask_addresses(text):
    aliases = {}
    def mask(match):
        raw = match.group()
        if re.fullmatch(r'(?i)(?:[a-f0-9]{2}[:_-]?){5}[a-f0-9]{2}',raw):
            key = re.sub('[:_-]','',raw.lower())
            kind = 'MAC'
        else:
            try:
                key = ipaddress.ip_address(raw.partition('%')[0])
            except ValueError:
                return raw
            if key.version==4 and re.search(r'(?i)(?:version[ =:]+|\bv|kernel )$',text[max(0,match.start()-16):match.start()]):
                return raw
            kind = 'IP'
        return aliases.setdefault(key,f'[{kind}-{len(aliases)+1}]')
    return _ADDRESS.sub(mask,text)


def sanitize_diagnostic_text(text, *, home=None):
    """Strip credentials, tokens, keys, pairing links and home paths from diagnostic text."""
    cleaned = str(text or '')
    for pattern, replacement in _DIAGNOSTIC_REDACTIONS:
        cleaned = pattern.sub(replacement, cleaned)
    user_home = str(core.HOME if home is None else home)
    if user_home and user_home != '/':
        cleaned = cleaned.replace(user_home, '$HOME')
    return mask_addresses(cleaned)


def _bug_report_system_info():
    import platform
    try:
        os_info = platform.freedesktop_os_release()
        host = f"{os_info.get('PRETTY_NAME', os_info.get('ID', 'Linux'))} ({platform.machine()}, kernel {platform.release()})"
    except OSError:
        host = f"Linux ({platform.machine()}, kernel {platform.release()})"
    session = f"{os.environ.get('XDG_SESSION_TYPE', 'unknown')} / {os.environ.get('XDG_CURRENT_DESKTOP', 'unknown')}"
    return sanitize_diagnostic_text(host), sanitize_diagnostic_text(session)


def bug_report_context():
    """Return compact, sanitized, read-only context for the local bug report form."""
    import component_state

    host, session = _bug_report_system_info()
    installed = sorted(key for key, value in manager_components.installed_components().items() if value)
    disabled = component_state.read(core.HOME)['disabled']
    installed_text = ', '.join(installed) if installed else 'None detected'
    disabled_text = ', '.join(disabled) if disabled else 'None'
    summary = '\n'.join([
        '### System summary',
        f'- Bazzite Companion: {core.APP_VERSION_LABEL}',
        f'- Host: {host}',
        f'- Session: {session}',
        f'- Installed modules: {installed_text}',
        f'- Disabled features: {disabled_text}',
    ])
    return {
        'version': core.APP_VERSION_LABEL,
        'host': host,
        'session': session,
        'installed': installed,
        'disabled': list(disabled),
        'issueUrl': core.GITHUB_ISSUES_NEW_URL,
        'summaryMarkdown': sanitize_diagnostic_text(summary),
    }


BUG_REPORT_URL_LIMIT = 6500
BUG_REPORT_TRUNCATION_NOTE = ('\n\n_Report truncated to fit the GitHub URL. '
                              'Paste the copied report or attach the exported Support Bundle for full diagnostics._')


def _build_bug_report_url(title, body, labels=('bug',)):
    cleaned_title = ' '.join(sanitize_diagnostic_text(title).split())[:140].strip() or 'Bug report'
    cleaned_body = sanitize_diagnostic_text(body).strip()
    safe_labels = ','.join(label for label in labels if re.fullmatch(r'[a-z0-9-]{1,40}', str(label)))
    def encode(text):
        params = {'title': cleaned_title, 'body': text}
        if safe_labels:
            params['labels'] = safe_labels
        return core.GITHUB_ISSUES_NEW_URL + '?' + urlencode(params)
    url = encode(cleaned_body)
    if len(url) <= BUG_REPORT_URL_LIMIT:
        return url, False
    note = BUG_REPORT_TRUNCATION_NOTE
    low, high = 0, len(cleaned_body)
    best = encode(note)
    while low <= high:
        mid = (low + high) // 2
        candidate = encode(cleaned_body[:mid].rstrip() + note)
        if len(candidate) <= BUG_REPORT_URL_LIMIT:
            best = candidate
            low = mid + 1
        else:
            high = mid - 1
    return best, True


def build_bug_report_url(title, body, labels=('bug',)):
    """Build an allowlisted GitHub new-issue URL with sanitized, length-bounded fields."""
    return _build_bug_report_url(title, body, labels)[0]


def open_bug_report(data):
    """Open the GitHub issue form for sanitized local bug report fields."""
    if not isinstance(data, dict):
        raise ValueError('Bug report data must be an object.')
    title = data.get('title')
    body = data.get('body')
    if not isinstance(title, str) or not isinstance(body, str):
        raise ValueError('Enter a short summary and describe the problem.')
    url, truncated = _build_bug_report_url(title, body)
    opened = bool(webbrowser.open(url, new=2))
    if opened:
        message = 'Opened the GitHub issue form in your browser.'
        if truncated:
            message += ' The report was shortened for the URL; paste the copied report or attach the Support Bundle for full details.'
    else:
        message = 'Could not open your browser. Copy the report and open a GitHub issue manually.'
    return {'opened': opened, 'url': url, 'truncated': truncated, 'message': message}


def support_bundle():
    """Build a read-only, sanitized diagnostic report safe to share in issue reports."""
    import bcm_log
    import component_state
    import platform
    import remote_access as access
    import remote_layout
    import remote_streaming

    try:
        os_info = platform.freedesktop_os_release()
        os_summary = f"{os_info.get('PRETTY_NAME', os_info.get('ID', 'Linux'))} ({platform.machine()}, kernel {platform.release()})"
    except OSError:
        os_summary = f"Linux ({platform.machine()}, kernel {platform.release()})"

    installed = manager_components.installed_components()
    disabled = component_state.read(core.HOME)['disabled']
    connections_summary = {}
    for kind, cfg in access.connections().items():
        if not isinstance(cfg, dict):
            continue
        row = {
            'enabled': bool(cfg.get('enabled')),
            'configured': bool(cfg.get('endpoint')),
            'manageDns': bool(cfg.get('manageDns')) if kind == 'https' else None,
            'acmeProvider': cfg.get('acmeProvider') if kind == 'https' else None,
        }
        if kind == 'https' and cfg.get('endpoint'):
            row['certificate'] = remote_acme.renewal_status(cfg)
        connections_summary[kind] = {k: v for k, v in row.items() if v is not None}

    saved_layout = remote_layout.Layout(core.SCREENS, remote_streaming.session_kind).saved()
    layout_pending = (
        {'pending': True, 'version': saved_layout.get('version'),
         'outputs': sorted((saved_layout.get('original') or {}).keys())}
        if isinstance(saved_layout, dict) else {'pending': False}
    )
    journal_cmd = ['journalctl', '--user', '-n', '80', '--no-pager', '-o', 'short-iso',
                   '-u', bcm_paths.REMOTE_UNIT, '-u', 'bcm-controller-steam.service',
                   '-u', 'bcm-controller-gamepads.service', '-u', 'bcm-controller-bt-audio.service',
                   '-u', bcm_paths.REMOTE_STREAMING_UNIT]
    journal = core.script_check(journal_cmd, 5)
    # Existing journals can contain arbitrary output from user scripts.
    journal_text = 'User service logs unavailable.'
    if journal['code']==0:
        lines = journal['output'].splitlines()
        failures = sum(bool(re.search(r'(?i)\b(failed|error|timeout|exception)\b',line)) for line in lines)
        journal_text = f'{len(lines)} entries, {failures} possible errors. Review details locally.'

    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    sections = [
        f'Bazzite Companion Support Bundle ({core.APP_VERSION_LABEL})',
        f'Generated: {stamp}',
        f'Host: {os_summary}',
        f'Desktop session: {os.environ.get("XDG_SESSION_TYPE", "unknown")} / {os.environ.get("XDG_CURRENT_DESKTOP", "unknown")}',
        '',
        '=== Installed components ===',
        json.dumps({'installed': installed, 'disabled': disabled}, indent=2, sort_keys=True),
        '',
        '=== Remote connections (sanitized) ===',
        json.dumps(connections_summary, indent=2, sort_keys=True),
        '',
        '=== Display recovery state ===',
        json.dumps(layout_pending, indent=2, sort_keys=True),
        '',
        diagnose()['output'].strip(),
        '',
        '=== Private application log (error types and code lines only, max 80 lines) ===',
        '\n'.join(bcm_log.tail()) or 'No recorded problems.',
        '',
        '=== Recent user service logs (sanitized, max 80 lines) ===',
        journal_text.strip(),
        '',
    ]
    body = sanitize_diagnostic_text('\n'.join(sections))
    filename = 'bazzite-companion-diagnostics-' + datetime.now(timezone.utc).strftime('%Y%m%d') + '.txt'
    return {'filename': filename, 'content': body}


def open_document(key):
    input_docs=core.BASE/'BCM-Controller-Shortcuts/docs'
    allowed={'iphone':core.BASE/'BCM-Toolkit/docs/IOS_SSH_GUIDE.txt',
             'android':core.BASE/'BCM-Toolkit/docs/ANDROID_SSH_GUIDE.txt',
             'controllers':input_docs/'DEVICES_GUIDE.txt',
             'devices':input_docs/'DEVICES_GUIDE.txt',
             'shortcuts':input_docs/'SHORTCUTS_GUIDE.txt',
             'remote':core.BASE/'BCM-Toolkit/docs/REMOTE_GUIDE.txt',
             'start':core.BASE/'QUICK_START.txt'}
    if key not in allowed:
        raise ValueError('Unknown guide')
    return {'text':allowed[key].read_text(encoding='utf-8')}
