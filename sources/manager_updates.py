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
from pathlib import Path

import manager_jobs
import release_manager
import update_install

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


def launch_manager_update(http, package, plan):
    if http.update_job_token:
        raise ValueError('A Manager update is already running')
    jobdir = Path(tempfile.mkdtemp(prefix='bcm-update-job-'))
    jobdir.chmod(0o700)
    try:
        staged = jobdir / ('release.pyz' if plan['kind'] == 'pyz' else 'release.zip')
        shutil.copyfile(package, staged)
        for script in ('update_install.py','release_manager.py','bcm_paths.py','components.py','install_selected.py','decky_installer.py'):
            shutil.copy2(Path(__file__).parent / script, jobdir / script)
        launcher = jobdir / 'run-update.sh'
        command = shlex.join([sys.executable,str(jobdir / 'update_install.py'),
                             '--apply',str(staged),'--mode',plan['scope']])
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


def start_self_update(http,confirmed):
    """One-click full update directly from the currently running Manager PYZ."""
    if confirmed is not True:
        raise ValueError('Confirm the Manager update')
    source=os.environ.get('BCM_SOURCE_PYZ','')
    if not source or not Path(source).is_file():
        raise ValueError('Cannot locate the running Manager package (.pyz). Use Choose Release ZIP / PYZ instead.')
    package=Path(source).resolve()
    plan=update_install.preview(package,'manager')
    with http.update_lock:
        return launch_manager_update(http, package, plan)


def start_release_update(http,token,confirmed):
    if confirmed is not True:
        raise ValueError('Confirm the release update')
    with http.update_lock:
        record=http.pending_update
        if not record or token!=record['token'] or time.monotonic()-record['created']>900:
            raise ValueError('The selected release has expired. Choose the package again.')
        package=Path(record['path'])
        # Verify the staged package immediately before use; do not use paths
        # received from the browser as executable commands.
        plan=update_install.preview(package,record['scope'])
        result=launch_manager_update(http,package,plan)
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
