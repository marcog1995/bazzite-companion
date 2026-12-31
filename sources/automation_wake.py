"""Startup and resume evidence, preparation and session coordination."""
from pathlib import Path
import threading
import time

import automation_state as state
import manager_core as core
import remote_access as access
import remote_streaming
import wake_on_controller as wake
from automation_config import (
    FILE,
    WAKE_TRIGGERS,
    all_steps,
    record_run,
    store,
    validate_sequence,
)
from automation_execution import (
    needs_reconnect,
    submit,
)


def evaluate_wake_trigger(trigger, reconnected_ids, selected_ids=(), *, detection_failed=False):
    """Evaluate a Wake from Sleep trigger deterministically for one resume cycle.

    Positive triggers use OR semantics across selected devices. Negative
    triggers require valid detection evidence and never fire on probe failure.
    """
    if trigger == 'wake':
        return True
    reconnected = set(reconnected_ids or ())
    selected = set(selected_ids or ())
    if trigger == 'wake-any':
        return bool(reconnected)
    if trigger == 'wake-selected':
        return bool(selected and (reconnected & selected))
    if detection_failed:
        return False
    if trigger == 'wake-none':
        return not reconnected
    if trigger == 'wake-none-selected':
        return bool(selected and not (reconnected & selected))
    return False


def has_enabled_wake_automations():
    """Return True when at least one enabled Wake from Sleep automation exists."""
    return any(
        row.get('enabled') and row.get('kind') == 'profile' and row.get('event') in WAKE_TRIGGERS and row.get('cycle')!='startup'
        for row in store().values()
    )


class WakeWindow:
    """One serialized consumer for cumulative, verified reconnect evidence."""
    def __init__(self):
        self.lock = threading.Lock()
        self.completed = set()
        self.observed = set()
        self.closed = False
        self.revisions = None
        self.started = time.monotonic()
        self.requests = []
        self.batch = {}

    def observe(self, ids, *, final=False, **options):
        with self.lock:
            if self.closed:
                return
            self.closed = final
            self.observed.update(ids)
            if self.revisions is None:
                self.revisions = {r['id']:r['revision'] for r in store().values() if r.get('enabled')}
            return dispatch_wake_cycle(self.observed,revisions=self.revisions,completed=self.completed,final=final,window=self,**options)


def dispatch_startup():
    # The physical controller service owns the first user session of each boot.
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    marker = access.ROOT/'startup.json'
    with core.controller_config_lock():
        if access.read(marker,{}).get('boot')==boot:
            return
        access.write(marker,{'boot':boot})
        rules = [r for r in store().values() if r.get('enabled') and r.get('cycle') in ('startup','both')]
        if not rules:
            return
    deadline = time.monotonic()+90
    while time.monotonic()<deadline:
        mode = remote_streaming.session_kind(require_plasma=True)
        if mode in ('wayland','x11') or mode=='game' and wake.steam_game_mode_ready():
            break
        time.sleep(1)
    else:
        return
    window = WakeWindow()
    window.revisions = {r['id']:r['revision'] for r in rules}
    observed = {}
    failed = False
    end = window.started+wake.RESUME_WINDOW
    while True:
        rows, errors = wake.device_sources(core.HOME)
        failed |= bool(errors)
        observed.update({k:v['deviceType'] for k,v in rows.items() if v['connected']})
        final = time.monotonic()>=end
        if not window.observe(set(observed),cycle='startup',device_types=observed,final=final,
                              pre_mode='game' if mode=='game' else 'desktop',detection_failed=failed):
            break
        time.sleep(min(.5,max(0,end-time.monotonic())))


def compatible_switch(rule,records,destinations):
    """Only commute a pending device filter with an identical, preparation-free switch."""
    if any(c['kind'] not in ('connected','absent') for c in state.leaves(rule.get('conditions',{}))):
        return False
    if any(step['id'] in records for step in all_steps(rule)):
        return False
    try:
        actions = validate_sequence(rule,records)
    except (ValueError,PermissionError,OSError):
        return False
    return bool(actions) and all(item.get('transition') in destinations for item in actions)


def dispatch_wake_cycle(reconnected_ids, *, cycle='wake',revisions=None,device_types=None, pre_mode=None, detection_failed=False, cancel_event=None, completed=None, final=True, window=None):
    """Deterministically evaluate and execute matching Wake from Sleep automations once per resume."""
    observed_at = time.monotonic()
    eligible = []
    waiting = []
    records = store()
    hidden = wake.hidden_references(core.HOME)
    reconnected_ids = set(reconnected_ids)-hidden
    if completed is None:
        completed = set()
    for row in sorted(records.values(), key=lambda r: (r.get('executionDelay', 0), r.get('name', '').casefold(), r.get('id', ''))):
        if not row.get('enabled') or row.get('kind') != 'profile' or row.get('event') not in WAKE_TRIGGERS:
            continue
        if wake.referenced_devices(row) & hidden:
            continue
        if row['id'] in completed or revisions is not None and revisions.get(row['id'])!=row['revision']:
            continue
        if row.get('cycle','wake') not in (cycle,'both'):
            continue
        mode_filter = row.get('modeFilter', 'any')
        if mode_filter != 'any' and not state.evaluate_mode(mode_filter,pre_mode):
            continue
        kind = row.get('deviceType', 'Controller')
        matching = {k for k in reconnected_ids if kind in ('any', (device_types or {}).get(k, 'Controller'))}
        matches = evaluate_wake_trigger(row['event'],matching,row.get('targets',()),detection_failed=detection_failed)
        negative = row['event'] in ('wake-none','wake-none-selected')
        if not matches or (negative and not final):
            # Cumulative positive evidence already rules out a negative match.
            if not negative or matches:
                waiting.append(row)
            continue
        if not final:
            snapshot = state.Snapshot()
            related = [row]+[records[step['id']] for step in all_steps(row) if step['id'] in records]
            if any(needs_reconnect(entry,snapshot) for entry in related):
                waiting.append(row)
                continue
        row['_cycle'] = cycle
        row['_detection_failed'] = detection_failed
        eligible.append(row)
    # Finish preparation rules before any matching session transition.
    batch = window.batch if window else {}
    requests = window.requests if window else []
    for row in eligible:
        row['_switch'] = False
        try:
            expanded = validate_sequence(row,records)
        except (ValueError,PermissionError,OSError):
            # Each executor records its own failure.
            continue
        if any(item.get('transition') for item in expanded):
            row['_switch'] = True
            row['_prepare'] = len(expanded)>1
    eligible.sort(key=lambda r:(r['_switch'],not r.get('_prepare',False)))
    started = time.monotonic()
    for row in eligible:
        if not window and not final and waiting and row['_switch']:
            continue
        completed.add(row['id'])
        delay = int(row.get('executionDelay', 0) or 0)
        wait_for = max(0, started + delay - time.monotonic())
        if wait_for > 0:
            if cancel_event is not None:
                if cancel_event.wait(wait_for):
                    break
            else:
                time.sleep(wait_for)
        if cancel_event is not None and cancel_event.is_set():
            break
        now = time.time()
        with core.controller_config_lock():
            records_now = store()
            current = records_now.get(row['id'])
            if not current or not current.get('enabled') or current.get('revision') != row.get('revision'):
                continue
            current.update(lastTrigger=now, last=time.strftime('%Y-%m-%d %H:%M %Z'), result='Starting')
            access.write(access.ROOT/FILE, records_now)
        try:
            elapsed = observed_at-(window.started if window else observed_at)
            row['_wake_times'] = [f'{cycle} evidence · {elapsed*1000:.0f} ms',
                                  f'Dispatch · {(started-observed_at)*1000:.0f} ms · execution delay {delay}s']
            row['_claim'] = now
            row['_resume_cancel'] = cancel_event
            row['_batch'] = batch
            if submit(row, wait=True) and '_commit' in row:
                requests.append(row)
        except (PermissionError, ValueError, OSError):
            with core.controller_config_lock():
                saved = store()
                cur = saved.get(row['id'])
                if cur and cur.get('lastTrigger') == now:
                    cur['result'] = 'Skipped · busy or unavailable'
                    record_run(cur,dict(at=cur['last'],result=cur['result']))
                    access.write(access.ROOT/FILE, saved)

    if window and not final and waiting:
        destinations = {row['_request'][0] for row in requests}
        if (cycle!='wake' or len(destinations)!=1
                or not all(compatible_switch(rule,records,destinations) for rule in waiting)):
            return True
    # Only a successfully reached switch participates in conflict resolution.
    batch['conflict'] = len({row['_request'][0] for row in requests})>1
    for row in requests:
        submit(row,wait=True)
    requests.clear()
