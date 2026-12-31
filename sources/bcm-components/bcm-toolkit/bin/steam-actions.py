#!/usr/bin/env python3
"""Shared Steam Controller actions. No shell evaluation or unrestricted sudo.
Session changes use transient user services to survive HID listener exit.
"""
from __future__ import annotations
import argparse
import json
import select
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time

APP = "bazzite-companion-manager"
HIGH_RISK = {
    "force-quit-game", "refresh-steam-ui", "restart-steam", "restart-gamescope",
    "poweroff", "reboot", "suspend", "desktop-mode"
}
ALL = HIGH_RISK | {"copy", "paste", "screen-lock"}
PROTECTED = {"steam", "steamwebhelper", "gamescope", "gamescope-sess", "systemd",
             "python3", "python", "bash", "sh", "ydotool", "kwin_wayland"}


def call(args, *, check=True, timeout=15, env=None, input=None):
    return subprocess.run(args, check=check, timeout=timeout, env=env, input=input,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def cmd(name):
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"Command not available: {name}")
    return path


def gamescope_services(*, strict=False):
    """List active Gamescope user units without assuming an instance name."""
    try:
        result=call([cmd('systemctl'),'--user','list-units','--type=service',
                     '--state=active,activating,reloading' if strict else '--state=active','--no-legend','--plain'],check=False,timeout=4)
        if result.returncode:
            raise RuntimeError("Cannot list Gamescope services")
        matches=[]
        for line in result.stdout.decode(errors='replace').splitlines():
            unit=line.split()[0] if line.split() else ''
            if re.fullmatch(r'gamescope-session(?:-plus)?@[A-Za-z0-9_.-]+\.service',unit):
                matches.append(unit)
        return matches
    except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError,RuntimeError):
        if strict:
            raise
        return []


def gamescope_service():
    matches = gamescope_services()
    return matches[0] if len(matches) == 1 else None


def gamescope_active():
    if gamescope_service():
        return True
    for pid in Path('/proc').iterdir():
        if not pid.name.isdecimal():
            continue
        try:
            if (pid/'status').read_text().split('Uid:',1)[1].split()[0]!=str(os.getuid()):
                continue
            b=(pid/'cmdline').read_bytes()[:1024].replace(b'\0',b' ')
            if b'gamescope-session-plus' in b or b'gamescope-session@' in b:
                return True
        except (OSError,IndexError):
            continue
    return False


def shared_script(name, *args, timeout=18):
    script = Path.home() / '.local/share/bazzite-companion-manager/bin' / name
    if not script.is_file():
        raise RuntimeError('Missing shared script: ' + str(script))
    r = call([str(script), *args], check=False, timeout=timeout)
    if r.returncode:
        raise RuntimeError(name + ': ' + r.stderr.decode(errors='replace')[-400:])
    return r


def copy():
    shared_script('clipboard-ssh', '--copy')


def paste():
    shared_script('clipboard-ssh', '--paste')


def owned_processes():
    uid = os.getuid()
    for p in Path("/proc").iterdir():
        if not p.name.isdecimal():
            continue
        pid = int(p.name)
        if pid == os.getpid() or pid == os.getppid():
            continue
        try:
            stats = (p / "status").read_text()
            match = re.search(r"^Uid:\s+(\d+)", stats, re.M)
            if not match or int(match.group(1)) != uid:
                continue
            comm = (p / "comm").read_text().strip().lower()
            stat = (p / "stat").read_text()
            # The kernel start time distinguishes a reused PID.
            tail = stat[stat.rfind(")")+2:].split()
            starttime = tail[19]
            yield (pid, comm, starttime, p)
        except (OSError, ValueError, IndexError):
            continue


def safe_signal(targets, sig):
    for pid, comm, started in targets:
        p = Path(f"/proc/{pid}")
        try:
            stat = (p / "stat").read_text()
            now_started = stat[stat.rfind(")")+2:].split()[19]
            if now_started != started:
                continue
            if (p / "comm").read_text().strip().lower() != comm:
                continue
            if pid in (os.getpid(), os.getppid()):
                continue
            os.kill(pid, sig)
        except (OSError, ValueError, IndexError):
            pass


def game_app_id(proc):
    pid, comm, started, p = proc
    if comm in PROTECTED or comm.startswith("steamwebhelper"):
        return None
    try:
        data = (p / "environ").read_bytes()[:262144]
    except OSError:
        return None
    d = {}
    for v in data.split(b"\0"):
        if b"=" in v:
            k, val = v.split(b"=", 1)
            if k in (b"SteamAppId", b"SteamGameId", b"STEAM_COMPAT_APP_ID"):
                d[k] = val
    for name in (b"SteamAppId", b"STEAM_COMPAT_APP_ID", b"SteamGameId"):
        value = d.get(name, b"")
        if value.isdigit() and int(value) > 0:
            return value.decode()
    return None


def focused_pid():
    xprop = shutil.which("xprop")
    if not xprop:
        return None
    displays = []
    if os.environ.get('DISPLAY'):
        displays.append(os.environ['DISPLAY'])
    try:
        e = call([cmd('systemctl'),'--user','show-environment'], timeout=3)
        for ln in e.stdout.decode(errors='replace').splitlines():
            if ln.startswith('DISPLAY='):
                displays.append(ln.split('=',1)[1])
    except (RuntimeError,OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError):
        pass
    # Xwayland instances differ across hosts and sessions; scan current sockets.
    displays.extend(':'+p.name[1:] for p in sorted(Path('/tmp/.X11-unix').glob('X*')) if p.name[1:].isdigit())
    for display in list(dict.fromkeys(displays))[:12]:
        env = os.environ.copy()
        env["DISPLAY"] = display
        try:
            r = call([xprop, "-root", "_NET_ACTIVE_WINDOW"], check=False, env=env, timeout=2)
            m = re.search(rb"0x[0-9a-fA-F]+", r.stdout)
            if not m or m.group() == b"0x0":
                continue
            r = call([xprop, "-id", m.group().decode(), "_NET_WM_PID"],
                     check=False, env=env, timeout=2)
            m = re.search(rb"=\s*(\d+)", r.stdout)
            if m:
                return int(m.group(1))
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def close_selected(expected, proofs):
    """Pin each reviewed process before sending any signals, including escalation."""
    if not expected or not expected.isdecimal() or not proofs:
        raise RuntimeError("Missing selected game")
    poll = select.poll()
    handles = {}
    try:
        for app, pid, ticks, label in proofs:
            if app != expected or not pid.isdecimal() or int(pid) in (os.getpid(),os.getppid()):
                raise RuntimeError("Invalid game identity")
            fd = os.pidfd_open(int(pid))
            handles[fd] = (pid,ticks,label)
            poll.register(fd,select.POLLIN)
        for sig, timeout in ((signal.SIGTERM,1800),(signal.SIGKILL,1500)):
            live = []
            exited = dict(poll.poll(0))
            for fd,(pid,ticks,label) in handles.items():
                if fd in exited:
                    continue
                path = Path('/proc')/pid
                name, fields = (path/'stat').read_text().rsplit(')',1)
                proc = (int(pid),(path/'comm').read_text().strip().lower(),ticks,path)
                if (path.stat().st_uid!=os.getuid() or name!=label or int(fields.split()[19])!=ticks
                        or game_app_id(proc)!=expected):
                    raise RuntimeError("Game identity changed")
                live.append(fd)
            for fd in live:
                try:
                    signal.pidfd_send_signal(fd,sig)
                except ProcessLookupError:
                    pass
            deadline = time.monotonic()+timeout/1000
            while time.monotonic()<deadline:
                if len(poll.poll(0))==len(handles):
                    return
                time.sleep(.05)
        raise RuntimeError("Game did not exit")
    finally:
        for fd in handles:
            os.close(fd)


def force_quit_game():
    procs = list(owned_processes())
    tagged = {}
    for proc in procs:
        app = game_app_id(proc)
        if app:
            tagged.setdefault(app, []).append(proc)
    if not tagged:
        raise RuntimeError("No recognized Steam/Proton game process; no action taken")
    target = None
    focus = focused_pid()
    if focus is not None:
        for app, ps in tagged.items():
            if any(p[0] == focus for p in ps):
                target = app
                break
    if target is None and len(tagged) == 1:
        target = next(iter(tagged))
    if target is None:
        raise RuntimeError("Multiple games recognized and focused window unclear; no process terminated")
    victims = [(pid, comm, start) for pid, comm, start, _ in tagged[target]]
    print(f"Force-closing Steam game appid={target}; recognized processes: {len(victims)}")
    safe_signal(victims, signal.SIGTERM)
    time.sleep(1.8)
    safe_signal(victims, signal.SIGKILL)


def refresh_ui():
    if not gamescope_active():
        raise RuntimeError("Steam UI recovery requires Game Mode")
    targets = [(pid, comm, start) for pid, comm, start, _ in owned_processes()
               if comm == "steamwebhelper"]
    if not targets:
        raise RuntimeError("No steamwebhelper found; no action taken")
    print(f"Stopping {len(targets)} steamwebhelper processes; Steam may rebuild its interface")
    safe_signal(targets, signal.SIGTERM)


def restart_steam():
    units = gamescope_services(strict=True)
    if len(units) != 1:
        raise RuntimeError("Restarting Steam requires one Game Mode session")
    unit, = units

    def invocation():
        return call([cmd("systemctl"), "--user", "show", unit, "-p", "InvocationID",
                     "--value"], timeout=4).stdout.strip()

    original = invocation()
    if not original:
        raise RuntimeError("Cannot identify the Game Mode session")
    call([cmd("steam"), "-shutdown"], timeout=15)
    time.sleep(3)
    current = gamescope_services(strict=True)
    if current and current != [unit]:
        raise RuntimeError("Game Mode session changed. Restart cancelled")
    if current and invocation() != original:
        print("Game Mode session already replaced")
        return
    # start is idempotent if systemd has already begun recovering the stopped unit.
    call([cmd("systemctl"), "--user", "restart" if current else "start", unit], timeout=20)
    print("Steam restart requested through the Game Mode session service")


def restart_gamescope():
    if not gamescope_active():
        raise RuntimeError("No active Game Mode session found")
    unit=gamescope_service()
    if not unit:
        raise RuntimeError('No unambiguous active Gamescope user service found; restart cancelled')
    call([cmd("systemctl"), "--user", "restart",unit], timeout=20)
    print("Gamescope user service restart requested (Display Manager not restarted)")


def desktop_mode():
    if not gamescope_active():
        raise RuntimeError('Switching to Desktop Mode requires Game Mode')
    shared_script('session-switch', timeout=55)


def power(action):
    mapping = {'poweroff':'off', 'reboot':'reboot', 'suspend':'suspend'}
    shared_script('power-ssh', mapping[action], timeout=20)


def lock_screen():
    """Lock the active local graphical user session, not the caller's SSH session."""
    result=call([cmd('loginctl'),'list-sessions','--no-legend','--no-pager'],timeout=6)
    candidates=[]
    for line in result.stdout.decode(errors='replace').splitlines():
        words=line.split()
        if not words:
            continue
        session=words[0]
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',session):
            continue
        data=call([cmd('loginctl'),'show-session',session,
                   '-p','User','-p','Type','-p','Remote','-p','Active','-p','Class'],
                  timeout=4,check=False)
        if data.returncode:
            continue
        props=dict(ln.split('=',1) for ln in data.stdout.decode(errors='replace').splitlines() if '=' in ln)
        if (props.get('User')==str(os.getuid()) and props.get('Remote')=='no'
                and props.get('Active')=='yes' and props.get('Type') in ('wayland','x11')
                and props.get('Class') in ('user','user-light')):
            candidates.append(session)
    if not candidates:
        raise RuntimeError('No active local graphical session found to lock (SSH session is not a screen)')
    if len(candidates)>1:
        raise RuntimeError('Multiple active graphical sessions found; refusing to choose one arbitrarily')
    call([cmd('loginctl'),'lock-session',candidates[0]],timeout=6)
    print('Screen lock requested for local graphical session '+candidates[0])


def execute(action):
    if action == "copy":
        copy()
    elif action == "paste":
        paste()
    elif action == "screen-lock":
        lock_screen()
    elif action == "force-quit-game":
        force_quit_game()
    elif action == "refresh-steam-ui":
        refresh_ui()
    elif action == "restart-steam":
        restart_steam()
    elif action == "restart-gamescope":
        restart_gamescope()
    elif action == "desktop-mode":
        desktop_mode()
    elif action in ("poweroff", "reboot", "suspend"):
        power(action)
    else:
        raise RuntimeError("Unknown action")


def main():
    ap = argparse.ArgumentParser(description="Steam controller actions")
    ap.add_argument("action", choices=sorted(ALL))
    ap.add_argument("--dry-run", action="store_true", help="check without running the action")
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--selected", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.dry_run:
        print(f"ACTION TEST: {args.action} -> SIMULATED; no action was executed")
        return
    if os.geteuid() == 0:
        ap.error("Do not run as root")
    if args.action=="force-quit-game" and (args.selected or "BCM_EXPECTED_GAME" in os.environ):
        close_selected(os.environ.get("BCM_EXPECTED_GAME"),json.loads(os.environ.get("BCM_GAME_PROOFS","[]")))
        return
    if args.action in HIGH_RISK and not args.worker:
        # Run high-risk actions in a dedicated user unit that survives session changes.
        unit = f"scs-{args.action}-{os.getpid()}-{int(time.monotonic()*1000) % 1000000}"
        call([cmd("systemd-run"), "--user", "--collect", "--no-block",
              "--unit="+unit, cmd("python3"), str(Path(__file__).resolve()),
              args.action, "--worker"], timeout=6)
        print(f"Action started in independent user unit: {unit}")
        return
    execute(args.action)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
