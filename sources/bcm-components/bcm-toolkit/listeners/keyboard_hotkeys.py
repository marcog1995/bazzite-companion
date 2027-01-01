#!/usr/bin/env python3
"""Configurable keyboard shortcut listeners for Bazzite.

Reads only key events, never stores typed characters. Runs as a system
service for the desktop user, with the input group for keyboard access. Units
from before 1.5.0 start it as root, so that path stays until they are updated.
"""
import argparse
import json
import os
import pwd
import re
import select
import shutil
import stat
import struct
import subprocess
import time
from pathlib import Path

EV_KEY = 1
CONFIGURABLE_HOTKEYS = True
# Linux EV_KEY codes, independent of keyboard layout.
LETTERS = {'A':30,'B':48,'C':46,'D':32,'E':18,'F':33,'G':34,'H':35,'I':23,
           'J':36,'K':37,'L':38,'M':50,'N':49,'O':24,'P':25,'Q':16,'R':19,
           'S':31,'T':20,'U':22,'V':47,'W':17,'X':45,'Y':21,'Z':44}
LETTERS.update({f'F{i}':59+i-1 for i in range(1,11)})
LETTERS.update({'F11':87,'F12':88})
CTRL = {29, 97}
ALT = {56, 100}
SHIFT = {42, 54}
EVENT = struct.Struct('@llHHi')


def get_keyboard_paths():
    try:
        blocks = Path('/proc/bus/input/devices').read_text().split('\n\n')
    except OSError:
        return set()
    paths = set()
    for block in blocks:
        m = re.search(r'^H: Handlers=(.+)$', block, re.M)
        if m and re.search(r'\bkbd\b', m.group(1)):
            paths.update('/dev/input/' + x for x in re.findall(r'\bevent\d+\b', m.group(1)))
    return paths


OPTIONAL_ACTIONS = {"audio:"+x for x in ("volume-up","volume-down","volume-mute","microphone-cycle","microphone-mute","media-play-pause","media-next","media-previous","cycle-output")}
ACTION_NAMES = { "session-plasma", "session-game",
                "steam:refresh-ui", "steam:restart-steam",
                "steam:restart-gamescope", "steam:force-quit-game", "steam:screen-lock"}
# BEGIN hold policy
CRITICAL={
 'target:builtin:DisplayManagerRestart':6500, 'force-quit-game':1200, 'refresh-steam-ui':1600, 'restart-steam':2500,
 'restart-gamescope':3000, 'poweroff':3500, 'reboot':3500,
 'suspend':2800, 'desktop-mode':2800, 'session-plasma':2800, 'session-game':2800,
 'target:builtin:SteamQuitGame':1200, 'target:builtin:SteamRefresh':1600,
 'target:builtin:SteamRestart':2500, 'target:builtin:GamescopeRestart':3000,
 'target:builtin:PowerOff':3500, 'target:builtin:PowerReboot':3500,
 'target:builtin:PowerSuspend':2800, 'target:builtin:PlasmaDesktop':2800,
 'target:builtin:SteamGameMode':2800,
}
DEFAULT_HOLD = {
    'target:builtin:AudioCycle': 500,
    'target:builtin:SteamQuitGame': 2000,
    'target:builtin:SteamRefresh': 2500,
    'target:builtin:SteamRestart': 3500,
    'target:builtin:GamescopeRestart': 4500,
    'target:builtin:PlasmaDesktop': 3900,
    'target:builtin:PowerSuspend': 4200,
    'target:builtin:PowerReboot': 5500,
    'target:builtin:PowerOff': 7200,
}


def minimum_hold_ms(action):
    if action.startswith(('user-', 'screen:', 'target:profile:', 'target:hdr:')):
        return 1800
    return CRITICAL.get(action, 100)


def default_hold_ms(action):
    return DEFAULT_HOLD.get(action,max(1800,minimum_hold_ms(action)))
# END hold policy

DEFAULT_BINDINGS = [
    {'id': 'audio', 'name': 'Cycle audio output', 'key': 'A', 'modifiers': ['CTRL', 'ALT'], 'action': 'target:builtin:AudioCycle', 'enabled': True},
    {'id': 'steam-quit-game', 'name': 'Force-close game', 'key': 'Q', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'action': 'target:builtin:SteamQuitGame', 'enabled': True},
    {'id': 'steam-refresh', 'name': 'Recover Steam UI', 'key': 'U', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'action': 'target:builtin:SteamRefresh', 'enabled': True},
    {'id': 'steam-restart', 'name': 'Restart Steam', 'key': 'S', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'action': 'target:builtin:SteamRestart', 'enabled': True},
    {'id': 'gamescope-restart', 'name': 'Restart Gamescope', 'key': 'G', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'action': 'target:builtin:GamescopeRestart', 'enabled': True},
    {'id': 'plasma', 'name': 'Switch to Desktop Mode', 'key': 'P', 'modifiers': ['CTRL', 'ALT'], 'action': 'target:builtin:PlasmaDesktop', 'enabled': True},
    {'id': 'power-suspend', 'name': 'Suspend PC', 'key': 'Z', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'action': 'target:builtin:PowerSuspend', 'enabled': True},
    {'id': 'power-reboot', 'name': 'Reboot PC', 'key': 'R', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'action': 'target:builtin:PowerReboot', 'enabled': True},
    {'id': 'power-off', 'name': 'Shut down PC', 'key': 'O', 'modifiers': ['CTRL', 'ALT', 'SHIFT'], 'action': 'target:builtin:PowerOff', 'enabled': True},
]


for binding in DEFAULT_BINDINGS:
    binding['hold_ms'] = default_hold_ms(binding['action'])


# Validate arguments for imported custom actions.
def custom_registry_entry(value):
    if isinstance(value,str):
        name,args=value,[]
    elif isinstance(value,dict) and {'script','args'}<=set(value)<= {'script','args','category'}:
        name,args=value['script'],value['args']
    else:
        raise ValueError('Invalid custom action')
    if (not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,100}',name)
            or name.startswith('.')):
        raise ValueError('Unsafe custom filename')
    if (not isinstance(args,list) or len(args)>16 or any(
        not isinstance(arg,str) or not arg or len(arg.encode('utf-8'))>512 or
        any(ord(c)<32 or ord(c)==127 for c in arg) for arg in args) or
        sum(len(arg.encode('utf-8')) for arg in args)>2048):
        raise ValueError('Unsafe custom action arguments')
    return name,args

def user_config(path, uid, limit):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC), 'rb') as config:
        info = os.fstat(config.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_size > limit:
            raise ValueError('Invalid configuration file')
        data = config.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Invalid configuration file')
    return json.loads(data.decode('utf-8'))


def read_hotkeys(username, previous=None):
    """Read user-owned shortcuts; only allow fixed actions / validated screen profiles.

    This listener sees every key press, so the config must NEVER be
    interpreted as a command, executable path, or shell string.
    """
    user = pwd.getpwnam(username)
    path = Path(user.pw_dir) / '.config/bazzite-companion-manager/hotkeys.json'
    try:
        doc = user_config(path, user.pw_uid, 65536)
        items = doc['bindings']
        if not isinstance(items, list) or len(items) > 64:
            raise ValueError('Invalid list of keyboard shortcuts')
        result = []
        seen = set()
        identities = set()
        duplicates = set()
        for index,item in enumerate(items,1):
            try:
                if not isinstance(item, dict):
                    raise ValueError('Invalid binding')
                key = str(item['key']).upper()
                mod_list = item['modifiers']
                if not isinstance(mod_list,list):
                    raise ValueError('Invalid modifiers')
                mods = {str(m).upper() for m in mod_list}
                if key not in LETTERS or len(mods) < 2 or len(mods) > 3 or not mods <= {'CTRL','ALT','SHIFT'}:
                    raise ValueError('Key or modifiers not allowed')
                action = str(item['action'])
                if action not in ACTION_NAMES and action not in OPTIONAL_ACTIONS and not re.fullmatch(r'target:(?:builtin:[A-Za-z][A-Za-z0-9]{0,70}|custom:user-[a-z][a-z0-9-]{1,40}|profile(?:-(?:preview|show))?:[A-Za-z](?:[A-Za-z0-9 _-]{0,39}[A-Za-z0-9_-])?|hdr:(?:enable|disable|toggle|status):[A-Za-z0-9_-]+)', action):
                    if not re.fullmatch(r'screen:[A-Za-z](?:[A-Za-z0-9 _-]{0,39}[A-Za-z0-9_-])?', action):
                        # Validate against the same registry used by the GUI, never
                        # treat an action string as an executable command.
                        if not re.fullmatch(r'user-[a-z][a-z0-9-]{1,40}',action):
                            raise ValueError('Unknown action: ' + action)
                        registry = path.with_name('custom-actions.json')
                        script_name = user_config(registry, user.pw_uid, 512_000).get('actions',{}).get(action)
                        custom_registry_entry(script_name)
                combo = (key, frozenset(mods))
                if combo in seen:
                    duplicates.add(combo)
                    raise ValueError('Duplicate shortcut')
                name=item.get('name','')
                if not isinstance(name,str) or len(name)>70 or any(ord(c)<32 or ord(c)==127 for c in name):
                    raise ValueError('Invalid keyboard name')
                identity = item['id']
                if not re.fullmatch('[a-z][a-z0-9-]{0,40}',identity) or identity in identities:
                    raise ValueError('Invalid shortcut identity')
                hold = item.get('hold_ms',default_hold_ms(action))
                if (type(hold) is not int or not minimum_hold_ms(action) <= hold <= 15000
                        or type(item.get('enabled',True)) is not bool or len(mod_list)!=len(mods)):
                    raise ValueError('Invalid keyboard settings')
                identities.add(identity)
                seen.add(combo)
                result.append(dict(key=key,modifiers=mods,action=action,enabled=item.get('enabled',True),hold_ms=hold))
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                print(f'WARNING: Ignoring invalid keyboard shortcut row {index}.',flush=True)
        result = [row for row in result if (row['key'],frozenset(row['modifiers'])) not in duplicates]
        if items and not result:
            raise ValueError('No valid keyboard rows')
        return result
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print('WARNING: Keyboard settings unavailable. Keeping last valid shortcuts.'
              if previous else 'WARNING: Keyboard settings unavailable. No active shortcuts.',flush=True)
        return previous if previous is not None else []


class Keys:
    def __init__(self):
        self.down = set()
        self.deadline = None
        self.action = None

    def event(self,code,value,now,bindings):
        if value == 2 or (value == 1) == (code in self.down):
            return
        self.deadline = None
        if not value:
            self.down.discard(code)
            return
        self.down.add(code)
        mods = {name for name,keys in (('CTRL',CTRL),('ALT',ALT),('SHIFT',SHIFT)) if keys & self.down}
        if self.down - CTRL - ALT - SHIFT != {code}:
            return
        for binding in bindings:
            if (binding['enabled'] and LETTERS[binding['key']] == code
                    and set(binding['modifiers']) == mods):
                self.action = binding['action']
                self.deadline = now + binding['hold_ms']
                break

    def due(self,now):
        if self.deadline is not None and now >= self.deadline:
            self.deadline = None
            return self.action


def suspend_offset():
    return time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic()


def run_as_user(action, username):
    user = pwd.getpwnam(username)
    home = Path(user.pw_dir)
    bin_dir = home / '.local/share/bazzite-companion-manager/bin'
    try:
        state = user_config(home/'.config/bazzite-companion-manager/component-state.json',user.pw_uid,4096)
        if 'keyboard-shortcuts' in state.get('disabled',[]):
            return
    except FileNotFoundError:
        pass
    except (OSError,ValueError,TypeError):
        return
    if action.startswith('target:'):
        argv=[str(bin_dir/'bcm-action'),'--target',action[7:]]
    elif action in ('session-plasma','session-game'):
        argv = [str(bin_dir/'session-switch'), 'plasma' if action.endswith('plasma') else 'game']
    elif action in OPTIONAL_ACTIONS:
        argv=[str(bin_dir/'audio-control'),action.split(':',1)[1]]
    elif action.startswith('user-'):
        try:
            registry=home/'.config/bazzite-companion-manager/custom-actions.json'
            entry = user_config(registry, user.pw_uid, 512_000).get('actions',{}).get(action)
            f,params=custom_registry_entry(entry)
            target=home/'.local/share/bazzite-companion-manager/actions'/f
            if target.is_symlink() or not target.is_file() or not os.access(target,os.X_OK) or target.resolve().parent!=(home/'.local/share/bazzite-companion-manager/actions').resolve():
                return
            argv=[str(target),*params]
        except (ValueError,OSError,TypeError,AttributeError):
            return
    elif action.startswith('steam:') and action in ACTION_NAMES:
        argv = [str(bin_dir/'steam-ssh'), action.split(':',1)[1]]
    elif action.startswith('screen:') and re.fullmatch(r'screen:[A-Za-z](?:[A-Za-z0-9 _-]{0,39}[A-Za-z0-9_-])?',action):
        profile = action.split(':', 1)[1]
        # Screen profile names may be chosen, but are never executable paths.
        argv = [str(bin_dir/'display-profiles'), 'apply', profile]
    else:
        return
    if not Path(argv[0]).is_file():
        print('Shortcut executable not installed: ' + argv[0], flush=True)
        return
    runtime = '/run/user/' + str(user.pw_uid)
    prefix = []
    if os.geteuid() == 0:
        prefix = [shutil.which('runuser') or '/usr/sbin/runuser','-u',username,'--']
    elif os.geteuid() != user.pw_uid:
        return
    cmd = [*prefix,'/usr/bin/env',
           'HOME='+str(home), 'XDG_RUNTIME_DIR='+runtime,
           'DBUS_SESSION_BUS_ADDRESS=unix:path='+runtime+'/bus',*argv]
    print('Shortcut activated: '+action, flush=True)
    return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, start_new_session=True)


def monitor(username):
    poll=select.poll()
    devs={}
    by_fd={}
    last_trigger={}
    children = set()
    offset=suspend_offset()
    next_scan=0.0
    config_path=Path(pwd.getpwnam(username).pw_dir)/'.config/bazzite-companion-manager/hotkeys.json'
    def config_stamp():
        try:
            st=config_path.stat()
            return (st.st_ino,st.st_ctime_ns,st.st_mtime_ns,st.st_size)
        except OSError:
            return None
    stamp=config_stamp()
    bindings=read_hotkeys(username)
    print('Keyboard shortcuts listener started',flush=True)
    while True:
        now=time.monotonic()
        if now>=next_scan:
            children = {child for child in children if child.poll() is None}
            current=config_stamp()
            if current!=stamp:
                bindings=read_hotkeys(username,bindings)
                for entry in devs.values():
                    entry[1]=Keys()
                stamp=current
            next_scan=now+2.0
            available=get_keyboard_paths()
            for p in list(devs):
                if p not in available:
                    fd,_=devs.pop(p)
                    by_fd.pop(fd,None)
                    try:
                        poll.unregister(fd)
                    except (KeyError,OSError):
                        pass
                    try:
                        os.close(fd)
                    except OSError:
                        pass
            for p in sorted(available):
                if p in devs:
                    continue
                try:
                    fd=os.open(p,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC)
                    try:
                        poll.register(fd,select.POLLIN|select.POLLERR|select.POLLHUP)
                    except OSError:
                        os.close(fd)
                        raise
                    devs[p]=[fd,Keys()]
                    by_fd[fd]=p
                    print('Monitoring keyboard: '+p,flush=True)
                except OSError:
                    continue
        wake=min([next_scan]+[k.deadline/1000 for _,k in devs.values() if k.deadline is not None])
        events=poll.poll(max(0,int((wake-time.monotonic())*1000)+1))
        new_offset=suspend_offset()
        if abs(new_offset-offset)>0.01:
            for entry in devs.values():
                entry[1]=Keys()
            offset=new_offset
        backlog=False
        for fd,flags in events:
            p=by_fd.get(fd)
            if not p:
                continue
            if flags & (select.POLLERR|select.POLLHUP|select.POLLNVAL):
                devs.pop(p,None)
                by_fd.pop(fd,None)
                try:
                    poll.unregister(fd)
                except (KeyError,OSError):
                    pass
                try:
                    os.close(fd)
                except OSError:
                    pass
                continue
            try:
                raw=os.read(fd,EVENT.size*48)
            except BlockingIOError:
                continue
            except OSError:
                raw=b''
            if not raw:
                devs[p][1]=Keys()
                continue
            backlog |= len(raw)==EVENT.size*48
            for _,_,typ,code,value in EVENT.iter_unpack(raw):
                if typ==0 and code==3:  # SYN_DROPPED
                    devs[p][1]=Keys()
                    break
                if typ==EV_KEY and value in (0,1):
                    devs[p][1].event(code,value,time.monotonic()*1000,bindings)
        # Drain queued releases before firing. Check for replacement even
        # during holds shorter than the ordinary device discovery interval.
        if backlog:
            continue
        now=time.monotonic()
        if not any(k.deadline is not None and now*1000>=k.deadline for _,k in devs.values()):
            continue
        if config_stamp()!=stamp:
            next_scan=0
            continue
        for _,keys in devs.values():
            action=keys.due(now*1000)
            if action and now-last_trigger.get(action,-2)>=1.2:
                last_trigger[action]=now
                try:
                    child=run_as_user(action,username)
                except OSError:
                    print('Could not launch the keyboard shortcut.',flush=True)
                else:
                    if child is not None:
                        children.add(child)


def check_config(username):
    entries=read_hotkeys(username)
    print('Valid keyboard shortcuts: '+str(len(entries)))
    for e in entries:
        print(('ENABLED ' if e['enabled'] else 'DISABLED')+' '.join(sorted(e['modifiers']))+'+'+e['key']+' => '+e['action'])
    return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    ap.add_argument('username')
    args = ap.parse_args()
    if args.check:
        raise SystemExit(check_config(args.username))
    monitor(args.username)
