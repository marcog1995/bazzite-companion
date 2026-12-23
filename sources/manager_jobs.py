"""Visible terminal jobs and their completion state."""
from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import manager_core as core
import release_manager

_COMPONENT_JOBS = {}
_COMPONENT_JOB_LOCK = threading.Lock()


def _prune_component_jobs(now):
    for token, job in list(_COMPONENT_JOBS.items()):
        if 'result' in job:
            if now-job['finished']>120:
                del _COMPONENT_JOBS[token]
            continue
        if (now-job['created']>3600 and job['process'].poll() is not None
                and (job['path'].exists() or not _terminal_child_alive(job['path']))):
            del _COMPONENT_JOBS[token]
            shutil.rmtree(job['path'].parent,ignore_errors=True)


def _terminal_child_alive(path):
    try:
        pid,start = path.with_name('started').read_text(encoding='ascii').split()
        if not pid.isdecimal() or not start.isdecimal():
            return False
        fields=(Path('/proc')/pid/'stat').read_text().rsplit(')',1)[1].split()
        return fields[0]!='Z' and fields[19]==start
    except (OSError,ValueError,IndexError):
        return False


def _maintenance_still_running():
    # A cancelled terminal must not interrupt another already running package
    # transaction or allow a retry to race the installation lock.
    try:
        with release_manager.installation_lock():
            pass
    except ValueError:
        return True
    if not shutil.which('rpm-ostree'):
        return False
    try:
        result=subprocess.run(['rpm-ostree','status','--json'],capture_output=True,timeout=3,check=True)
        return bool(json.loads(result.stdout).get('transaction'))
    except (OSError,ValueError,subprocess.SubprocessError):
        return False


def safe_operation_output(output):
    output = re.sub(r'-----BEGIN [^-]+-----.*?(?:-----END [^-]+-----|$)','[private data removed]',output,flags=re.S)
    output = re.sub(r'https://login\.tailscale\.com/[^\s]+','[Tailscale authorization link]',output)
    return re.sub(r'(?i)((?:token|password|secret|api[_-]?key|#pair)[=:]\s*)[^\s&]+',r'\1[redacted]',output)


def _job_output(path):
    try:
        with path.with_name('output').open('rb') as log:
            log.seek(max(0, os.fstat(log.fileno()).st_size - 24000))
            return safe_operation_output(log.read().decode('utf-8',errors='replace'))
    except OSError:
        return ''


def component_job_status(token, *, peek=False, process_exit=None):
    if not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{32}',token):
        raise ValueError('Invalid installation job token')
    with _COMPONENT_JOB_LOCK:
        _prune_component_jobs(time.monotonic())
        job=_COMPONENT_JOBS.get(token)
        if job is None:
            raise ValueError('Installation job not found or expired')
        if 'result' in job:
            return dict(job['result'])
        path=job['path']
        output=_job_output(path)
        if peek:
            return {'finished':False,'output':output}
        if path.exists():
            try:
                code=int(path.read_text(encoding='ascii').strip())
            except (OSError,ValueError):
                raise ValueError('Invalid job completion status')
        else:
            exit_code=job['process'].poll() if process_exit is None else process_exit
            if _terminal_child_alive(path) or (exit_code is None and not path.with_name('started').exists()):
                return {'finished':False,'output':output}
            if not path.with_name('started').exists():
                # Allow a detached Konsole to start the actual child. This is
                # only a launch handshake, never an authentication timeout.
                closed=job.setdefault('launcherExited',time.monotonic())
                if time.monotonic()-closed<2:
                    return {'finished':False,'output':output}
            code=exit_code if exit_code not in (None,0) else 129
        abandoned=not path.exists()
        cancelled=code in (129,130,143,-1,-2,-15) or bool(code and re.search(
            r'(?im)^(?:sudo: (?:a password is required|no password was provided|authentication failure)|.*authentication (?:was )?cancell?ed)',output))
        if (cancelled or abandoned) and _maintenance_still_running():
            return {'finished':False,'cancelling':True,'output':output+'\nWaiting for the running package operation to finish safely.'}
        result={'finished':True,'success':code==0,'cancelled':cancelled,'exitCode':code,'output':output}
        job.update(result=result,finished=time.monotonic())
        shutil.rmtree(path.parent,ignore_errors=True)
    with core._SERVICE_CACHE_LOCK:
        core._SERVICE_CACHE.clear()
    return result


def terminal(script, title, *, track_completion=False, on_completion=None):
    konsole=shutil.which('konsole')
    if not konsole:
        raise ValueError('Konsole is required to display authentication prompts. Open KDE Plasma.')
    tracked=track_completion or on_completion is not None
    token=None
    jobdir=None
    options=['--hold']
    command=['bash',str(script)]
    if tracked:
        with _COMPONENT_JOB_LOCK:
            _prune_component_jobs(time.monotonic())
            if sum('result' not in job for job in _COMPONENT_JOBS.values())>=48:
                raise ValueError('Too many active terminal operations. Finish an operation before retrying.')
        token=secrets.token_hex(16)
        jobdir=Path(tempfile.mkdtemp(prefix='bcm-component-job-'))
        jobdir.chmod(0o700)
        status_path=jobdir/'exit-status'
        options=['--separate']
        # The real shell publishes its process identity independently of
        # Konsole's launcher, then its exit status after the output drains.
        body = r"""
trap 'code=$?; printf "%s\n" "$code" > "$2/.exit-status" && mv -- "$2/.exit-status" "$2/exit-status"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
owner=$BASHPID
printf "%s %s\n" "$owner" "$(awk '{print $22}' "/proc/$owner/stat")" > "$2/.started"
mv -- "$2/.started" "$2/started"
PYTHONUNBUFFERED=1 bash "$1" 2>&1 | tee >(sed -u -E 's#https://login\.tailscale\.com/[^[:space:]]+#[Tailscale authorization link]#g' > "$2/output")
code=${PIPESTATUS[0]}
wait
exit "$code"
"""
        command=['bash','-c',body,'bash',str(script),str(jobdir)]
    try:
        process=subprocess.Popen([konsole,*options,'-p','tabtitle='+title,'-e',*command],
                                 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                 start_new_session=True)
    except Exception:
        if jobdir:
            shutil.rmtree(jobdir,ignore_errors=True)
        raise
    if token:
        with _COMPONENT_JOB_LOCK:
            _COMPONENT_JOBS[token]={'path':status_path,'created':time.monotonic(),'process':process}
    if on_completion is not None:
        def finish():
            while True:
                try:
                    result=component_job_status(token)
                except ValueError as exc:
                    result={'finished':True,'success':False,'exitCode':1,'output':str(exc)}
                if result['finished']:
                    on_completion(result)
                    return
                time.sleep(.25)
        threading.Thread(target=finish,daemon=True).start()
    message = ('Konsole opened for any prompts. The result will appear in Install & Updates.'
               if token else 'Konsole opened. Follow the prompts and review the result there.')
    return {'message':message,**({'jobToken':token} if token else {})}


def terminal_action(args, title, track_completion=False, on_completion=None):
    """Run verified argv in Konsole; optionally observe its exit status."""
    if track_completion or on_completion is not None:
        # No shell interpolation of user-provided arguments.
        tmp=Path(tempfile.mkdtemp(prefix='bcm-action-launch-'))
        tmp.chmod(0o700)
        runner=tmp/'run.sh'
        runner.write_text('#!/usr/bin/env bash\nset -euo pipefail\n'
                          + 'trap '+shlex.quote('rm -f -- '+shlex.quote(str(runner))+'; rmdir -- '+shlex.quote(str(tmp))+' 2>/dev/null || true')+' EXIT\n'
                          +shlex.join(args)+'\n',encoding='utf-8')
        runner.chmod(0o700)
        # Cleanup the short-lived script after Konsole has finished.
        # Keep it separate from the completion marker used by the UI.
        try:
            return terminal(runner,title,track_completion=True,on_completion=on_completion)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True)
            raise
    konsole=shutil.which('konsole')
    if not konsole:
        raise ValueError('Konsole is required to run actions in a visible terminal.')
    subprocess.Popen([konsole,'--hold','-p','tabtitle='+title,'-e',*args],
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return {'message':'Action opened in Konsole. Review the result in that window.'}
