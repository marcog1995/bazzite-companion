"""Bounded retries for verified operations. Callers own authorization and I/O."""
from user_errors import UserError
from dataclasses import dataclass
from enum import StrEnum
import math
import time


class Status(StrEnum):
    SUCCESS = 'success'
    APPLIED = 'already applied'
    UNAVAILABLE = 'temporarily unavailable'
    NOT_READY = 'resource not ready'
    PERMANENT = 'permanent error'
    INVALID = 'invalid configuration'


TRANSIENT = {Status.UNAVAILABLE, Status.NOT_READY}
DONE = {Status.SUCCESS, Status.APPLIED}


@dataclass(frozen=True)
class Result:
    status: Status
    detail: str = ''


def policy(value):
    if not isinstance(value,dict):
        raise UserError('Invalid Auto Retry settings.')
    mode = value.get('mode')
    if mode in ('off','automatic') and set(value)=={'mode'}:
        return dict(mode=mode)
    if mode=='custom' and set(value)=={'mode','count','interval'}:
        count,interval = value['count'],value['interval']
        if (type(count) is int and 1<=count<=10 and type(interval) in (float,int)
                and .1<=interval<=10 and math.isfinite(interval) and count*interval<=60):
            return dict(mode=mode,count=count,interval=interval)
    raise UserError('Choose 1–10 retries, 0.1–10 seconds apart, within 60 seconds.')


@dataclass(frozen=True)
class Capability:
    resource: str
    needs: frozenset = frozenset()


def dependency(capability, following):
    """Only commute over explicitly independent operations to a readiness event."""
    if not capability.needs:
        return None
    for index,(writes,provides) in following:
        if not writes or capability.resource in writes:
            break
        if capability.needs.intersection(provides):
            return index
    return None


class Attempts:
    """One budget across immediate and deferred execution. No detached timers."""
    def __init__(self, settings, *, timeout=3):
        spec = policy(settings)
        self.mode = spec['mode']
        self.limit = 1 if self.mode=='off' else 1+spec.get('count',max(12,2*timeout))
        self.interval = spec.get('interval')
        self.remaining = 65 if self.mode=='custom' else timeout
        self.count = 0
        self.deferred = False
        self.last = None

    def run(self, operation, *, guard, wait, report, defer=False):
        start = time.monotonic()
        deadline = start+self.remaining
        self.deferred = False
        while self.count<self.limit:
            if self.count:
                pause = min(.8,.125*2**min(3,self.count-1))
                if self.interval is not None:
                    pause = max(0,self.interval-(time.monotonic()-self.last))
                elif self.last is None:
                    pause = 0  # A dependency just signalled readiness.
                pause = min(pause,deadline-time.monotonic())
                if pause>0:
                    wait(pause,self.mode=='automatic')
                if time.monotonic()>=deadline:
                    break
            guard()
            if self.count and time.monotonic()>=deadline:
                break
            self.count += 1
            before = time.monotonic()
            self.result = operation()
            self.last = time.monotonic()
            report(self.count,self.result,self.last-before)
            if self.result.status not in TRANSIENT or self.count>=self.limit:
                break
            if defer and self.last<deadline:
                self.deferred = True
                self.remaining = deadline-self.last
                if self.mode=='automatic':
                    self.last = None
                break
        return self.result
