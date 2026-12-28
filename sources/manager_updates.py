"""Manager updates and the restart that follows them."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from http.client import HTTPException
from pathlib import Path
import secrets

import bcm_log
import config_backup
import manager_preferences
import manager_core as core
import manager_jobs
import release_feed
import release_manager
import update_install
from components import SYSTEM_FEATURES

UPDATE_LOG_LIFETIME = 300


def manager_update_status(http):
    with http.update_lock:
        if http.update_job_token:
            try:
                progress = manager_jobs.component_job_status(http.update_job_token, peek=True)
            except ValueError:
                progress = {}
            return {'running': True, 'operation': http.update_job_token, 'output': progress.get('output', '')}
        report = http.update_report
        if report and report['expires'] > time.time():
            return {**report, 'restarting':http.restart_after_shutdown}
        http.update_report = None
        return {}


def finish_manager_update(http, status):
    with http.update_lock:
        operation = http.update_job_token
        http.update_job_token = None
        http.update_report = {**status, 'operation':operation, 'expires': time.time() + UPDATE_LOG_LIFETIME}
        restart = status['success'] and release_manager.APP_FILE.is_file() and not http.stop_requested
        if restart:
            http.restart_after_shutdown = True
            http.stop_requested = True
    if restart:
        http.shutdown()


def launch_manager_update(http, package, plan, *, allow_legacy=False, newer_only=False):
    if http.update_job_token:
        raise ValueError('A Manager update is already running')
    jobdir = Path(tempfile.mkdtemp(prefix='bcm-update-job-'))
    jobdir.chmod(0o700)
    try:
        staged = jobdir / ('release.pyz' if plan['kind'] == 'pyz' else 'release.zip')
        shutil.copyfile(package, staged)
        if update_install.inspect_package(staged)['sha256'] != plan['sha256']:
            raise ValueError('The selected release changed after verification. Select it again.')
        for script in ('update_install.py','release_manager.py','bcm_paths.py','components.py','install_selected.py','decky_installer.py'):
            shutil.copy2(Path(__file__).parent / script, jobdir / script)
        launcher = jobdir / 'run-update.sh'
        args = [sys.executable, str(jobdir / 'update_install.py'), '--apply', str(staged),
                '--mode', plan['scope'], '--expected-sha256', plan['sha256']]
        if plan.get('switchFrom'):
            for script in ('release_feed.py', 'bcm_log.py'):
                shutil.copy2(Path(__file__).parent / script, jobdir / script)
            document = config_backup.export_backup()
            config_backup.preview_backup(document)
            payload = json.dumps(document, ensure_ascii=False).encode()
            if len(payload) > config_backup.MAX_BACKUP_BYTES:
                raise ValueError('The settings exceed the configuration restore limit.')
            folder = core.CONF / 'channel-backups'
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            backup = folder / (plan['switchFrom'] + '-' + time.strftime('%Y%m%d-%H%M%S') +
                               '-' + secrets.token_hex(4) + '.json')
            release_manager._atomic_bytes(backup, payload, 0o600)
            args.extend(['--switch-from', plan['switchFrom'], '--backup', str(backup)])
        if allow_legacy:
            args.append('--migrate-legacy-experimental')
        if newer_only:
            args.append('--newer-only')
        command = shlex.join(args)
        launcher.write_text('#!/usr/bin/env bash\nset -euo pipefail\n'
            + 'trap ' + shlex.quote('rm -rf -- ' + shlex.quote(str(jobdir))) + ' EXIT\n'
            + command + '\n', encoding='utf-8')
        launcher.chmod(0o700)
        result = manager_jobs.terminal(launcher, 'Manager — update',
                          on_completion=lambda status: finish_manager_update(http,status))
    except Exception:
        shutil.rmtree(jobdir,ignore_errors=True)
        raise
    http.update_report = None
    http.update_job_token = result['jobToken']
    return {**result, 'plan': plan}


def start_self_update(http, confirmed, migrate_legacy=False):
    """One-click full update directly from the currently running Manager PYZ."""
    if confirmed is not True:
        raise ValueError('Confirm the Manager update')
    source=os.environ.get('BCM_SOURCE_PYZ','')
    if not source or not Path(source).is_file():
        raise ValueError('Cannot locate the running Manager package (.pyz). Use Choose Release ZIP / PYZ instead.')
    package=Path(source).resolve()
    with http.update_lock:
        allow_legacy = migrate_legacy is True
        plan = update_install.preview(package, 'manager', allow_legacy=allow_legacy)
        return launch_manager_update(http, package, plan, allow_legacy=allow_legacy)


def prepare_release(http, path, plan, origin, *, online=False):
    """Keep only one verified release pending confirmation per Manager."""
    old = http.pending_update
    if old:
        Path(old['path']).unlink(missing_ok=True)
    token = secrets.token_urlsafe(24)
    http.pending_update = {'path': str(path), 'scope': plan['scope'], 'token': token,
                           'created': time.monotonic(), 'sha256': plan['sha256'], 'online': online,
                           'switchFrom': plan.get('switchFrom'),
                           'switchTo': plan['channel'] if plan.get('switchFrom') else None}
    labels = dict.fromkeys(core._component_label('system-features' if part in SYSTEM_FEATURES else part)
                           for part in plan['components'])
    return {**plan, 'componentLabels': list(labels), 'token': token, 'origin': origin}


def download_release(http, version, *, switch_to=None):
    channel = release_manager.CHANNEL if switch_to is None else switch_to
    source = release_manager.VERSION if switch_to is not None else None
    if not isinstance(version, str) or release_manager.version_channel(version) != channel:
        raise ValueError('Check for a newer release on this Manager’s channel.')
    if not http.update_lock.acquire(blocking=False):
        raise ValueError('Another update is being prepared.')
    try:
        if http.update_job_token:
            raise ValueError('A Manager update is already running.')
        release_manager.check_update_version({'app_id': release_manager.APP_ID, 'version': version,
                                              'channel': channel}, newer_only=True, switch_from=source)
        try:
            offer = release_feed.newest(release_feed.fetch(), channel)
        except (OSError, ValueError, HTTPException) as error:
            bcm_log.record('updates', 'download-release-check-failed', error)
            raise ValueError('Could not check the release on GitHub. Try again when online.') from error
        if not offer or offer['version'] != version:
            raise ValueError('The available release has changed. Check for updates again.')
        path = http.update_dir / ('release-' + secrets.token_hex(12) + '.pyz')
        try:
            try:
                release_feed.download(offer, path)
            except (OSError, HTTPException) as error:
                bcm_log.record('updates', 'release-download-failed', error)
                raise ValueError('The download failed. Check your connection and try again.') from error
            plan = update_install.preview(path, 'manager', newer_only=True, switch_from=source)
            if any(plan[key] != offer[key] for key in ('version', 'channel', 'sha256')):
                raise ValueError('The downloaded package does not match the GitHub release.')
            origin = {'state': 'published', 'message': release_feed.ORIGINS['published']}
            return {**prepare_release(http, path, plan, origin, online=True),
                    'name': offer['name'], 'notes': offer['notes']}
        except Exception:
            path.unlink(missing_ok=True)
            raise
    finally:
        http.update_lock.release()


def start_release_update(http,token,confirmed, *, switch_to=None):
    if confirmed is not True:
        raise ValueError('Confirm the release update')
    with http.update_lock:
        record=http.pending_update
        if not record or token!=record['token'] or time.monotonic()-record['created']>900:
            raise ValueError('The selected release has expired. Choose the package again.')
        package=Path(record['path'])
        # Verify the staged package immediately before use; do not use paths
        # received from the browser as executable commands.
        online = record['online']
        if record.get('switchTo') != switch_to:
            raise ValueError('Confirm the selected channel change explicitly.')
        if switch_to and (not online or not manager_preferences.settings()['updateCheck']):
            raise ValueError('Switching channels requires GitHub verification.')
        plan=update_install.preview(package, record['scope'], newer_only=online, switch_from=record.get('switchFrom'))
        if plan['sha256'] != record['sha256']:
            raise ValueError('The staged package changed. Prepare the update again.')
        result=launch_manager_update(http, package, plan, newer_only=online)
        http.pending_update=None
        package.unlink(missing_ok=True)
        return result


def inherit_update_report():
    descriptor = os.environ.pop('BCM_UPDATE_REPORT_FD', '')
    if not descriptor.isdecimal():
        return None
    try:
        with os.fdopen(int(descriptor), 'rb') as report:
            result = json.loads(report.read(200_000))
        if isinstance(result,dict) and result.get('expires',0) > time.time():
            return result
    except (OSError,ValueError,TypeError):
        pass
    return None


def restart_installed_manager(http,dedicated_window):
    command=[sys.executable,str(release_manager.APP_FILE)]
    environment=os.environ.copy()
    descriptors=[]
    with ExitStack() as stack:
        if http.update_report:
            report=stack.enter_context(tempfile.TemporaryFile())
            report.write(json.dumps(http.update_report,ensure_ascii=False).encode())
            report.seek(0)
            environment['BCM_UPDATE_REPORT_FD']=str(report.fileno())
            descriptors.append(report.fileno())
        if not dedicated_window:
            # Keep the existing browser tab connected to the same loopback origin.
            read_fd,write_fd=os.pipe()
            stack.callback(os.close,read_fd)
            with os.fdopen(write_fd,'wb') as stream:
                stream.write(http.secret.encode('ascii'))
            descriptors.append(read_fd)
            command.extend(['--no-browser','--port',str(http.server_port),'--restart-fd',str(read_fd)])
        subprocess.Popen(command,pass_fds=descriptors,env=environment,
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         start_new_session=True)
