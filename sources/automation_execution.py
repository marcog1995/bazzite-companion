"""Ordered execution, retry budgets and run outcomes."""
from user_errors import UserError
import fcntl
import os
from pathlib import Path
import subprocess
import threading
import time

import action_retry as retry
import automation_config as config
import automation_state as state
import bcm_log
import bcm_paths
import manager_catalog
import manager_core as core
import manager_displays
import manager_wake
import re
import html
import pc_status
import remote_access as access
import remote_layout
import remote_streaming
import wake_on_controller as wake
from automation_config import (
    CAPABILITIES,
    EVENTS,
    FILE,
    SELECTORS,
    SWITCHES,
    WAKE_TRIGGERS,
    WRAPPER,
    device_step,
    effects,
    execution_choices,
    record_run,
    reviewed_actions,
    selector_choice,
    signature,
    store,
    validate_sequence,
    verify,
)


def launch_app(target,*,sequence=False):
    # During capture these files hold rollback state for the live stream.
    if (remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists()):
        if not remote_streaming.active(remote_streaming.BRIDGE_UNIT):
            raise UserError('Streaming recovery pending.')
    if not (action_call(pc_status.launch,target) if sequence else pc_status.launch(target)):
        raise StepError('The desktop could not open this app.')


class StepError(ValueError):
    pass


class ConditionsNotMet(Exception):
    pass


class Skipped(Exception):
    pass


def needs_reconnect(row,snapshot):
    tree = row.get('conditions',{})
    pending = set()
    for leaf in state.leaves(tree):
        source = state.REFERENCES.get(leaf['kind'])
        if source not in ('devices','input','output'):
            continue
        positive = 'connected' if source=='devices' else source+('Available' if leaf['kind'].endswith('vailable') else '')
        probe = dict(leaf,kind=positive)
        try:
            present = snapshot.predicate(probe)
        except state.ERRORS:
            present = None
        if present is not True:
            pending.add(id(leaf))
    if not pending:
        return False

    # A missing device can still reconnect. A decisive sibling in an AND/OR
    # group can already establish the outcome without that evidence.
    class Settling:
        def predicate(self,item):
            return None if id(item) in pending else snapshot.predicate(item)
    return state.evaluate(tree,Settling(),strict=bool(row.get('elseSteps'))) is None


def check_state(row):
    tree = row.get('conditions',dict(match='all',items=[]))
    mode = row.get('modeFilter','any')
    snapshot = row.pop('_snapshot',None) or state.Snapshot()
    if row.get('_cycle') and row.get('_detection_failed'):
        snapshot.cache['devices'] = None
    if mode!='any' and row.get('event') not in WAKE_TRIGGERS:
        if snapshot.get('mode') is None:
            raise Skipped('Skipped — unavailable state')
        if snapshot.get('mode')!=mode:
            raise ConditionsNotMet('Skipped — conditions not met')
    if row.get('elseSteps'):
        # A failed probe must not select Else, even under short-circuit AND.
        if row.get('_detection_failed'):
            raise Skipped('Skipped — unavailable state')
        status = state.evaluate(tree,snapshot,strict=True,trace=row.get('_trace'))
    else:
        status = state.evaluate(tree,snapshot,trace=row.get('_trace'))
    if status is None:
        raise Skipped('Skipped — unavailable state')
    if not status and not row.get('elseSteps'):
        raise ConditionsNotMet('Skipped — conditions not met')
    return 'steps' if status else 'elseSteps'



def action_call(operation,*args,**kwargs):
    """Only execution failures are optional. Keep all authorization and sequencing checks outside."""
    try:
        return operation(*args,**kwargs)
    except PermissionError:
        raise
    except (manager_displays.SelectionUnavailable,manager_displays.AmbiguousSelection,StepError):
        raise
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
        if str(error)==remote_streaming.CAPTURE_BLOCKED:
            raise
        reason = str(error) if str(error) in (
            'Command failed or timed out.', 'Could not verify the selected audio route.',
            'The audio service kept a different default output.',
            'The audio service kept a different default microphone.',
            'This app requires an active desktop session.') else 'Action unavailable'
        raise StepError(reason) from error


def continued(row,step,error):
    if step.get('onFailure')!='continue':
        raise error
    row['_errors'] = True
    row['_trace'].append('Failed · '+str(error)+' · continued')
    bcm_log.record('automation','step-failed',error)


def require_idle():
    remote_streaming.require_capture_idle()
    if remote_layout.journal_path().exists() or remote_streaming.audio_recovery_path().exists():
        raise UserError('Streaming recovery pending.')


def check_stop(root,cancel):
    if root.get('_resume_cancel') is not None and root['_resume_cancel'].is_set():
        raise UserError('Resume cycle ended.')
    if (time.monotonic()>root['_deadline'] or not cancel.is_file()
            or cancel.stat().st_mtime>=root['_start']):
        raise UserError('Stopped.')


def pause(root,cancel,seconds):
    while seconds>0:
        check_stop(root,cancel)
        part = min(.5,seconds)
        time.sleep(part)
        seconds -= part


def selector_attempt(root,row,index,step,item,cancel,plan,ticket,defer):
    trace = root['_trace']
    selector = item['selector']
    def guard():
        check_stop(root,cancel)
        if plan.count:
            verify(root)
            if row is not root:
                verify(row)
            current = selector_choice(step['id'])
            if not current or current['binding']!=step['binding'] or current['selector']!=selector:
                raise UserError('Missing or changed action. Review the sequence.')
            require_idle()

    def operation():
        try:
            with core.controller_config_lock():
                check_stop(root,cancel)
                result = manager_displays.apply_selection(selector,step['params'],ticket)
            applied = isinstance(result,dict) and result.get('alreadyApplied')
            return retry.Result(retry.Status.APPLIED if applied else retry.Status.SUCCESS)
        except PermissionError:
            raise
        except manager_displays.Superseded:
            return retry.Result(retry.Status.PERMANENT,'Superseded by a newer selection')
        except manager_displays.AmbiguousSelection:
            return retry.Result(retry.Status.INVALID,'Ambiguous device')
        except manager_displays.InactiveRoute:
            return retry.Result(retry.Status.NOT_READY,'Currently unavailable · audio port or profile unavailable')
        except manager_displays.SelectionUnavailable as error:
            detail = 'Currently unavailable'
            if selector=='audio' and isinstance(error,manager_displays.AudioPending):
                detail += ' · '+str(error)
            return retry.Result(retry.Status.UNAVAILABLE,detail)
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
            if str(error)==remote_streaming.CAPTURE_BLOCKED:
                raise
            bcm_log.record('automation','selection-failed',error)
            return retry.Result(retry.Status.PERMANENT,'Selection could not be verified')

    def report(count,result,elapsed):
        detail = ' · '+result.detail if selector=='audio' and result.status in retry.TRANSIENT else ''
        start = plan.last-elapsed
        gap = f' · interval {(start-plan.previous_start)*1000:.0f} ms' if count>1 else ''
        plan.previous_start = start
        trace.append(f'{index} · attempt {count} · {result.status}{detail} · duration {elapsed*1000:.0f} ms{gap}')

    def wait(seconds,automatic):
        if automatic and manager_displays.wait_for_change(selector,seconds):
            return
        while seconds>0 and manager_displays.selection_current(ticket):
            part = min(.5,seconds)
            pause(root,cancel,part)
            seconds -= part

    result = plan.run(operation,guard=guard,wait=wait,report=report,defer=defer)
    if plan.deferred:
        trace.append(device_step(index,step)+' · '+result.detail+' · deferred')
        return
    if result.status not in retry.DONE:
        raise StepError(device_step(index,step)+' — '+result.detail)
    if plan.count>1:
        root['_retried'] = True
    trace.append('saved for Game Mode' if selector=='gameDisplay' else 'ok')


def resume_pending(root,cancel,provider,ready=True):
    pending = root.get('_deferred',{})
    for child,index,step,item,plan,ticket in pending.pop(provider,[]):
        trace = root['_trace']
        trace.append('Deferred · '+device_step(index,step))
        try:
            if not ready:
                raise StepError('Dependency did not complete')
            selector_attempt(root,child or root,index,step,item,cancel,plan,ticket,False)
        except StepError as error:
            continued(root,step,error)


def select_device(root,row,i,steps,item,actions,cancel):
    step = steps[i]
    capability = CAPABILITIES[item['selector']]
    timeout = 6 if root.get('_cycle') else 3
    if root.get('event')=='desktop' and item['selector']=='audio':
        timeout = 10
    plan = retry.Attempts(step.get('retry',{'mode':'automatic'}),timeout=timeout)
    provider = None
    if step.get('onFailure')=='continue' and plan.mode!='off':
        following = ((j,effects(actions.get(steps[j]['id'],{}))) for j in range(i+1,len(steps)))
        provider = retry.dependency(capability,following)
    with core.controller_config_lock():
        ticket = manager_displays.claim_selection(capability.resource)
    selector_attempt(root,row,i+1,step,item,cancel,plan,ticket,provider is not None)
    if plan.deferred:
        key = (row['id'],provider)
        root.setdefault('_deferred',{}).setdefault(key,[]).append(
            (None if row is root else row,i+1,step,item,plan,ticket))


def start_download_timer(row, values):
    # Recheck the exact completion after any worker or editor-configured delay.
    with core.controller_config_lock():
        verify(row)
        config.steam_permissions(row,store(),config.authority(row['owner']))
        report = config.steam_bridge.request()
        if (not row.get('_completion') or report.get('completion')!=row['_completion']
                or report.get('activity')!='inactive'):
            raise StepError('Steam queue changed or completion could not be verified.')
        return parameter_action('timer',values,'steam-downloads:'+row['id'],row['name'])


def parameter_action(operation,values,owner_id=None,owner_label=None):
    config.parameters(operation,values)
    if operation in config.STEAM_PARAMS:
        config.steam_bridge.request(config.steam_command(operation,values))
        return False
    if operation=='timer':
        try:
            manager_wake.start_sleep_timer(
                values['minutes'],values['action'],
                automatic=True,origin='automation',
                owner_id=owner_id,owner_label=owner_label or 'Automation',
            )
        except UserError as error:
            raise StepError(str(error)) from error
        return False
    if operation in ('volume','micVolume'):
        kind = 'sink' if operation=='volume' else 'source'
        def pulse(*args):
            result = core.script_check(['pactl',*args],4)
            if result['code'] or 'output' not in result:
                raise StepError('Audio service unavailable.')
            return result['output'].strip()
        target = pulse('get-default-'+kind)
        if not target or target.startswith('-'):
            raise StepError('Default audio device unavailable.')
        wanted = str(values['percent'])
        def matches():
            return set(re.findall(r'([0-9]+)%',pulse('get-'+kind+'-volume',target)))=={wanted}
        if not matches():
            pulse('set-'+kind+'-volume',target,wanted+'%')
        if not matches() or pulse('get-default-'+kind)!=target:
            raise StepError('Volume unconfirmed.')
        return False
    if operation=='notify':
        args = ['notify-send','--',values['title'],html.escape(values['message'])]
    else:
        if state.Snapshot().get('mode')!='desktop':
            raise StepError('Desktop Mode required.')
        if operation in ('file','folder'):
            path = Path(values['path'])
            if operation=='file' and not path.is_file():
                raise StepError('File not found')
            if operation=='folder' and not path.is_dir():
                raise StepError('Folder not found')
            if operation=='file' and (os.access(path,os.X_OK) or path.suffix.lower()=='.desktop'):
                raise StepError('Use App Launcher for executables.')
            target = str(path)
        else:
            target = values['url']
        args = ['xdg-open',target]
    result = core.script_check(['systemd-run','--user','--collect','--wait','--quiet','--',*args],12)
    if result['code']:
        raise StepError('Desktop request unconfirmed.')
    return True


def perform(row,started,cancel,parent=None):
    verify(row)
    if row['kind']=='launch':
        launch_app(row['app'],sequence=True)
        return True
    root = parent or row
    root.setdefault('_deadline',started+180)
    root.setdefault('_times',[])
    trace = root.setdefault('_trace',[])
    pending = False
    resume_cancel = root.get('_resume_cancel')
    # Preserve the first-step precondition delay of existing one-branch rules.
    initial = 0 if row.get('event') in WAKE_TRIGGERS else row.get('executionDelay',0)
    first = 0 if row.get('elseSteps') else row['steps'][0]['delay']
    if initial:
        root['_times'].append(f'Execution delay · {initial}s')
    pause(root,cancel,initial+first)
    verify(row)
    before = time.monotonic()
    if not row.get('_cycle') and any(c['kind'] in ('connected','absent','output','input','notOutput','notInput','outputAvailable','inputAvailable','outputUnavailable','inputUnavailable') for c in state.leaves(row.get('conditions',{}))):
        # Check for a reconnect before treating missing hardware as a stable absence.
        settling = (.2,.4,.8)
        if row.get('event') in ('desktop','game'):
            settling += (.8,.8,.8,.8,.8,.6)
        for delay in (*settling,0):
            snapshot = state.Snapshot()
            row['_snapshot'] = snapshot
            if not delay:
                break
            if not needs_reconnect(row,snapshot):
                break
            pause(root,cancel,delay)
    branch = check_state(row)
    steps = row[branch]
    if row.get('kind')=='profile':
        trace.append(('ELSE' if branch=='elseSteps' else 'THEN')+f' · conditions {(time.monotonic()-before)*1000:.0f} ms')
    for i,step in enumerate(steps):
        pause(root,cancel,step['delay'] if i else step['delay']-first)
        check_stop(root,cancel)
        if parent:
            verify(parent)
        verify(row)
        records = store()
        stamp = time.monotonic()
        if step['id'] in SELECTORS or step['id'] in SWITCHES:
            actions = execution_choices(row,records,[s for s in steps[i:] if s['id'] in SELECTORS or s['id'] in SWITCHES])
            if any(s['id'] not in actions for s in steps[i+1:]):
                actions = config.choices(records,row['owner'],row['kind'])
        elif step['id'].startswith('aliases-'):
            actions = reviewed_actions(records,row['owner'],row['kind'],[step])
        else:
            actions = config.choices(records,row['owner'],row['kind'])
        item = actions.get(step['id'])
        if not item and step.get('name','').startswith('HDMI-CEC:'):
            reviewed = reviewed_actions(records,row['owner'],row['kind'],[step]).get(step['id'])
            if not reviewed or reviewed['binding']!=step['binding'] or row.get('event')=='stream+':
                raise UserError('Missing or changed action. Review the sequence.')
            continued(row,step,StepError(device_step(i+1,step)+' — Currently unavailable'))
            continue
        if item and item['risk'] and not row['risk']:
            raise UserError('Review the action confirmation.')
        if row.get('event')=='stream+' and not (item and item.get('safeAudio')):
            raise UserError('Stream start only supports built-in audio actions.')
        if not item or item.get('wrapper') or not item.get('automatable',True) or item['binding']!=step['binding']:
            raise UserError('Action changed. Review the steps.')
        trace.append(f"{i+1} {item.get('name') or step.get('name') or 'Action'}")
        if item.get('risk') and item['id'] not in records and not (item.get('selector') or item.get('parameter') or item.get('transition') or item.get('profileApply')) and i<len(steps)-1:
            raise UserError('Place a disruptive or custom action last.')
        provider = (row['id'],i)
        try:
            if item['id'] in records:
                child = records[item['id']]
                child.update(_start=row['_start'],_deadline=root['_deadline'],_trace=trace,_batch=row.setdefault('_batch',{}),
                             _resume_cancel=resume_cancel)
                try:
                    pending |= perform(child,started,cancel,row)
                except ConditionsNotMet as error:
                    trace.append(child['name']+' · '+str(error))
                else:
                    if child.get('_errors'):
                        row['_errors'] = True
                    trace.append(child['name']+' · '+('requested' if child['kind']=='launch' else 'finished'))
                continue
            if not item.get('safeAudio'):
                require_idle()
            if item.get('transition'):
                row['_stop_path'] = cancel
                if root.get('_cycle'):
                    root['_request'] = (item['transition'],dict(row))
                    root['_switch_step'] = step
                    root['_provider'] = provider
                else:
                    switch_session(item['transition'],row,trace)
                    resume_pending(root,cancel,provider)
                continue
            if item.get('selector'):
                select_device(root,row,i,steps,item,actions,cancel)
                resume_pending(root,cancel,provider)
                continue
            if item.get('cancelTimer'):
                status = action_call(manager_wake.cancel_sleep_timer,automatic=True,owner_id=root['id'])
                if status.get('protected'):
                    raise StepError('Power Timer protected. No change made.')
                trace.append('cancelled' if status['cancelled'] else 'already inactive')
                continue
            if item.get('parameter'):
                if config.download_timer(root):
                    requested = action_call(start_download_timer,root,step['params'])
                else:
                    requested = action_call(parameter_action,item['parameter'],step['params'],root['id'],root['name'])
                trace.append('requested' if requested else 'ok')
                pending |= requested
                continue
            outcome = action_call(manager_catalog.run_test_action,item['id'],'',True,
                                  'EXECUTE' if item['risk'] else '',registered=start_registered,
                                  wait_for_command=True)
            asynchronous = isinstance(outcome,dict) and outcome.get('pending') is True
            trace.append('requested' if asynchronous else 'ok')
            pending |= asynchronous
        except StepError as error:
            continued(row,step,error)
            resume_pending(root,cancel,provider,False)
        finally:
            root['_times'].append(f'{i+1} {step["name"]} · delay {step["delay"]}s · {(time.monotonic()-stamp)*1000:.0f} ms')
    return pending


def switch_session(destination,row,trace):
    def mode():
        current = remote_streaming.session_kind(require_plasma=True)
        if current=='transition' and destination=='game' and wake.steam_game_mode_ready():
            # A second live Gamescope socket can make the streaming selector
            # ambiguous. Verify the local session and Steam's own socket.
            try:
                local = wake.active_desktop_session()
                if local and wake.suspend_mode(local[0])=='game':
                    return 'game'
            except state.ERRORS:
                pass
        return 'desktop' if current in ('wayland','x11') else current

    batch = row.setdefault('_batch',{})
    if batch.get('destination',destination)!=destination:
        trace.append('conflicting session requests')
        raise UserError('Session conflict.')
    batch['destination'] = destination
    # logind can be active while systemd is still starting the graphical
    # session. A rejected stop transaction is safe to retry. Once logind
    # leaves the source, never interfere with a transition or OS recovery.
    started = time.monotonic()
    deadline = started+60
    next_request = started
    attempts = 0
    source = 'desktop' if destination=='game' else 'game'
    action = 'wake-game' if destination=='game' else 'plasma'
    observed = None
    moving = False
    last_request = None
    accepted = False
    while time.monotonic()<deadline:
        verify(row)
        if '_stop_path' in row:
            check_stop(row,row['_stop_path'])
        current = mode()
        now = time.monotonic()
        if current!=observed:
            trace.append(f'{current} · {now-started:.1f}s')
            observed = current
        if current==destination:
            moving = True
            if destination!='game' or wake.steam_game_mode_ready():
                trace.append('ready '+destination)
                if attempts>1:
                    row['_retried'] = True
                return
        elif current=='transition' or current!=source and attempts:
            moving = True
        elif current==source and not moving and now>=next_request and attempts<5 and deadline-now>=20:
            if accepted:
                jobs = core.script_check(['systemctl','--user','list-jobs','--no-legend','--no-pager'],2)
                if jobs['code'] or any(' stop ' in line or 'graphical-session.target' in line
                                       for line in jobs['output'].splitlines()):
                    moving = True
                    trace.append('session shutdown pending or unknown')
                    continue
            require_idle()
            attempts += 1
            gap = '' if last_request is None else f' · interval {now-last_request:.1f}s'
            last_request = now
            outcome = action_call(core.script_check,[str(core.BIN/'session-switch'),action],20)
            finished = time.monotonic()
            trace.append(f'request {destination} {attempts}{gap} · duration {(finished-now)*1000:.0f} ms')
            if outcome['code']:
                error = outcome.get('output','')
                if 'timed out' in error or 'NoReply' in error:
                    moving = True
                    trace.append('request outcome unknown')
                elif any(reason in error for reason in ('TransactionIsDestructive','No active local session',
                         'lock state is unavailable','Plasma is not active','ServiceUnknown')):
                    trace.append('session busy')
                    if attempts==5:
                        raise StepError('Session remained busy.')
                    next_request = finished+3
                else:
                    raise StepError('Session switch rejected.')
            else:
                trace.append('request accepted')
                # A Desktop relay includes Steam shutdown. Do not repeat it.
                accepted = True
                moving = destination=='desktop'
                next_request = finished+6
            continue
        time.sleep(.75)
    if observed==destination:
        raise StepError('Game Mode active. Steam readiness unconfirmed.')
    raise StepError('Session transition unconfirmed.' if moving else 'Session did not start switching.')


def commit_session(row):
    """Recheck the reviewed chain after every participating rule has prepared."""
    destination,requester = row['_request']
    verify(row)
    verify(requester)
    validate_sequence(row,store())
    batch = row['_batch']
    if batch.get('conflict'):
        raise UserError('Session conflict.')
    if 'error' in batch:
        raise batch['error']
    if 'done' in batch:
        row['_trace'].append('shared switch to '+destination)
    else:
        require_idle()
        try:
            switch_session(destination,requester,row['_trace'])
        except Exception as error:
            batch['error'] = error
            raise
        batch['done'] = True
        if requester.get('_retried'):
            row['_retried'] = True


def execute(row,lock):
    result = 'Completed'
    cancel = bcm_paths.runtime_dir()/('bcm-stop-'+row['id'])
    try:
        if row.pop('_waiting',False):
            deadline = time.monotonic()+90
            while True:
                try:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic()>=deadline:
                        raise TimeoutError('Automation busy.')
                    time.sleep(.25)
        with core.controller_config_lock():
            if '_commit' in row:
                if not cancel.is_file() or cancel.stat().st_mtime>=row['_start']:
                    raise UserError('Stopped.')
            else:
                cancel.unlink(missing_ok=True)
                cancel.touch(mode=0o600,exist_ok=False)
                os.utime(cancel,(0,0))
                row['_start'] = time.time()
        if '_commit' in row:
            stamp = time.monotonic()
            try:
                commit_session(row)
            except StepError as error:
                continued(row,row['_switch_step'],error)
                resume_pending(row,cancel,row['_provider'],False)
            else:
                row['_times'].append(f'Session ready · {(time.monotonic()-stamp)*1000:.0f} ms')
                resume_pending(row,cancel,row['_provider'])
            result = row['_commit']
        else:
            for field in ('_retried','_errors','_deferred','_deadline'):
                row.pop(field,None)
            row['_began'] = time.monotonic()
            row['_times'] = list(row.get('_wake_times',[]))
            row['_trace'] = [EVENTS.get(row.get('event'),row['kind'])]
            if row.get('_cycle'):
                row['_trace'].insert(0,'Startup' if row['_cycle']=='startup' else 'Wake')
            validate_sequence(row,store())
            row['_times'].append(f'Validation · {(time.monotonic()-row["_began"])*1000:.0f} ms')
            if perform(row,row['_began'],cancel):
                result = 'Action requested. Completion unconfirmed.'
            if '_request' in row:
                row['_commit'] = result
                result = 'Waiting for session switch'
        if row.get('_errors') and result!='Waiting for session switch':
            result = 'Completed with errors' + (' · '+result if result.startswith('Action requested') else '')
        elif row.get('_retried') and result=='Completed':
            result = 'Completed after retry'
    except (Skipped,ConditionsNotMet) as error:
        result = str(error)
    except Exception as error:
        reason = 'Permission revoked' if isinstance(error,PermissionError) else 'Action unavailable'
        if isinstance(error,(StepError,UserError)) or str(error)==remote_streaming.CAPTURE_BLOCKED:
            reason = str(error)
        row.setdefault('_trace',[]).append(reason)
        bcm_log.record('automation','run-failed',error)
        result = 'Action failed · '+reason
    finally:
        if '_start' in row and result!='Waiting for session switch':
            try:
                cancel.unlink(missing_ok=True)
            except OSError:
                pass
        lock.close()
        with core.controller_config_lock():
            records = store()
            saved = records.get(row['id'])
            if saved and saved['revision']==row['revision']:
                if result!='Waiting for session switch':
                    history = dict(at=time.strftime('%Y-%m-%d %H:%M %Z'),result=result,trace=row.get('_trace',[]))
                    if '_began' in row:
                        history.update(timings=row['_times'],durationMs=round((time.monotonic()-row['_began'])*1000))
                    record_run(saved,history)
                saved.update(last=time.strftime('%Y-%m-%d %H:%M %Z'),result=result,trace=row.get('_trace',[]))
                access.write(access.ROOT/FILE,records)
    return result.split(' · ',1)[0] in (
        'Completed','Completed after retry','Completed with errors',
        'Action requested. Completion unconfirmed.','Waiting for session switch')


def submit(row,wait=False):
    if '_commit' not in row:
        verify(row)
    lock = (bcm_paths.runtime_dir()/'bcm-automation.lock').open('a')
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        if not row.get('_claim'):
            lock.close()
            raise UserError('Another automation is running.') from None
        row['_waiting'] = True
    if wait:
        return execute(row,lock)
    threading.Thread(target=execute,args=(row,lock),daemon=True,name='Action sequence').start()


def start_registered(argv):
    """Start a saved automation from its wrapper command without a second process."""
    if Path(argv[0]).read_bytes()!=WRAPPER:
        return False
    execute_registered(argv[1:],wait=False)
    return True


def execute_registered(args,wait=True):
    row = store().get(args[0]) if len(args)==2 else None
    if not row or (signature(row)!=args[1] and args[1] not in row.get('registration',[])) or row['kind'] not in ('routine','launch'):
        raise UserError('Review and register the updated action in Manager.')
    if submit(row,wait) is False:
        raise UserError('Automation failed.')
