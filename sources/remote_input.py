"""Validated input events and a bounded ydotool session for Remote Input."""
from __future__ import annotations

import fcntl
import struct
import time
import json
import os
from pathlib import Path
import secrets
import select
import shutil
import subprocess
import sys

SCOPE = 'remote-input'
SOCKET = Path('/run/ydotool/socket')
MAX_EVENT_BYTES = 2048
MAX_POINTER_DELTA = 180
MAX_SCROLL_DELTA = 5
IDLE_TIMEOUT = 45
PONG_TIMEOUT = 12
AUTHORIZATION_INTERVAL = 10.0

# Linux input key codes. uinput delivers physical key events and the active
# compositor applies the keyboard layout configured on the PC.
KEYS = {
    'ESC':1, '1':2, '2':3, '3':4, '4':5, '5':6, '6':7, '7':8, '8':9, '9':10, '0':11,
    'MINUS':12, 'EQUAL':13, 'BACKSPACE':14, 'TAB':15,
    'Q':16, 'W':17, 'E':18, 'R':19, 'T':20, 'Y':21, 'U':22, 'I':23, 'O':24, 'P':25,
    'LEFTBRACE':26, 'RIGHTBRACE':27, 'ENTER':28, 'LEFTCTRL':29,
    'A':30, 'S':31, 'D':32, 'F':33, 'G':34, 'H':35, 'J':36, 'K':37, 'L':38,
    'SEMICOLON':39, 'APOSTROPHE':40, 'GRAVE':41, 'LEFTSHIFT':42, 'BACKSLASH':43,
    'Z':44, 'X':45, 'C':46, 'V':47, 'B':48, 'N':49, 'M':50, 'COMMA':51, 'DOT':52,
    'SLASH':53, 'RIGHTSHIFT':54, 'KPASTERISK':55, 'LEFTALT':56, 'SPACE':57,
    'CAPSLOCK':58, **{f'F{i}':58+i for i in range(1,11)},
    'NUMLOCK':69, 'SCROLLLOCK':70,
    'KP7':71, 'KP8':72, 'KP9':73, 'KPMINUS':74, 'KP4':75, 'KP5':76, 'KP6':77,
    'KPPLUS':78, 'KP1':79, 'KP2':80, 'KP3':81, 'KP0':82, 'KPDOT':83,
    'F11':87, 'F12':88, 'KPSLASH':98, 'SYSRQ':99, 'RIGHTCTRL':97, 'KPENTER':96, 'RIGHTALT':100,
    'HOME':102, 'UP':103, 'PAGEUP':104, 'LEFT':105, 'RIGHT':106, 'END':107,
    'DOWN':108, 'PAGEDOWN':109, 'INSERT':110, 'DELETE':111, 'MUTE':113,
    'VOLUMEDOWN':114, 'VOLUMEUP':115, 'PAUSE':119, 'MENU':139,
    'NEXT':163, 'PLAYPAUSE':164, 'PREVIOUS':165, 'STOP':166,
    'LEFTMETA':125, 'RIGHTMETA':126,
}
BUTTONS = {'left':'0xC0', 'right':'0xC1', 'middle':'0xC2'}


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


# W3C standard button indices. Triggers and the D-pad are absolute axes.
PAD_KEYS = {0:304, 1:305, 2:307, 3:308, 4:310, 5:311, 8:314, 9:315, 10:317, 11:318, 16:316}
PAD_AXES = {0:(-32767,32767), 1:(-32767,32767), 3:(-32767,32767), 4:(-32767,32767),
            2:(0,255), 5:(0,255), 16:(-1,1), 17:(-1,1)}
PAD_MASK = sum(1 << index for index in (*PAD_KEYS,12,13,14,15))
PAD_IDLE = 2.0
UINPUT = Path('/dev/uinput')


def pad_available():
    return UINPUT.is_char_device() and os.access(UINPUT,os.W_OK)


def pad_values(event):
    mask = event.get('buttons')
    axes = event.get('axes')
    triggers = event.get('triggers')
    if (set(event) != {'type','buttons','axes','triggers'} or not _integer(mask,0,PAD_MASK)
            or mask & ~PAD_MASK or not isinstance(axes,list) or len(axes) != 4
            or not all(_integer(x,-32767,32767) for x in axes)
            or not isinstance(triggers,list) or len(triggers) != 2
            or not all(_integer(x,0,255) for x in triggers)):
        raise ValueError('Invalid controller state.')
    def pressed(index):
        return (mask >> index) & 1
    return (tuple(pressed(i) for i in PAD_KEYS) + tuple(axes) + tuple(triggers) +
            (pressed(15)-pressed(14), pressed(13)-pressed(12)))


class VirtualPad:
    """One lazy Linux gamepad owned by the authenticated input worker."""
    codes = tuple((1,code) for code in PAD_KEYS.values()) + tuple((3,code) for code in PAD_AXES)
    neutral = (0,)*len(codes)

    def __init__(self):
        self.fd = None
        self.last = self.neutral
        self.deadline = None

    def open(self):
        # Linux uinput ABI. Only fixed gamepad controls are exposed.
        fd = os.open(UINPUT,os.O_WRONLY|os.O_NONBLOCK|os.O_CLOEXEC)
        try:
            for kind in (1,3):
                fcntl.ioctl(fd,0x40045564,kind)  # UI_SET_EVBIT
            for code in PAD_KEYS.values():
                fcntl.ioctl(fd,0x40045565,code)  # UI_SET_KEYBIT
            for code in PAD_AXES:
                fcntl.ioctl(fd,0x40045567,code)  # UI_SET_ABSBIT
            # uinput_user_dev, BUS_VIRTUAL, no impersonation of physical hardware.
            limits = [0]*256
            for code,(low,high) in PAD_AXES.items():
                limits[code],limits[64+code] = high,low
            description = struct.pack('80sHHHHI256i',b'BC',6,0,0,1,0,*limits)
            if os.write(fd,description) != len(description):
                raise OSError('Incomplete controller descriptor.')
            fcntl.ioctl(fd,0x5501)  # UI_DEV_CREATE
            self.fd = fd
        except OSError:
            os.close(fd)
            raise

    def apply(self, values):
        if self.fd is None:
            self.open()
        if values != self.last:
            events = [(kind,code,new) for (kind,code),old,new in zip(self.codes,self.last,values)
                      if old != new]
            # Older clients can send Guide+A in a single state. Give Steam
            # separate Linux reports in chord order, including on release.
            sync = (0,0,0)
            if (1,316,1) in events:
                events.remove((1,316,1))
                events.insert(0,(1,316,1))
                if (1,304,1) in events:
                    events.insert(1,sync)
            elif (1,316,0) in events and (1,304,0) in events:
                events.remove((1,316,0))
                events.extend((sync,(1,316,0)))
            packet = b''.join(struct.pack('llHHi',0,0,*event) for event in [*events,sync])
            if os.write(self.fd,packet) != len(packet):
                raise OSError('Incomplete controller event.')
            self.last = values
        self.deadline = time.monotonic()+PAD_IDLE if values != self.neutral else None

    def close(self):
        if self.fd is not None:
            try:
                self.apply(self.neutral)
            finally:
                os.close(self.fd)  # Last close destroys the uinput device.
                self.fd = self.deadline = None
                self.last = self.neutral

    def messages(self, stream, mouse=None):
        # The worker acknowledges one request at a time. Neither input source
        # can extend the other's hold while the socket waits for a heartbeat.
        devices = (self,mouse) if mouse else (self,)
        try:
            while True:
                deadlines = [device.deadline for device in devices if device.deadline]
                if deadlines:
                    remaining = min(deadlines)-time.monotonic()
                    if remaining <= 0 or not select.select([stream],[],[],remaining)[0]:
                        for device in devices:
                            if device.deadline and device.deadline <= min(deadlines):
                                device.deadline = None
                                device.apply(device.neutral)
                        continue
                raw = stream.readline(MAX_EVENT_BYTES+1)
                if not raw:
                    return
                yield raw
        finally:
            try:
                if mouse:
                    mouse.apply(mouse.neutral)
            finally:
                self.close()


class MouseButtons:
    """Hold only buttons pressed by this input worker on the shared daemon."""
    neutral = frozenset()

    def __init__(self, executable, env):
        self.executable, self.env = executable, env
        self.held = set()
        self.deadline = None

    def apply(self, buttons):
        target = set(buttons)
        changes = [name for name in BUTTONS if (name in target) != (name in self.held)]
        if changes:
            codes = [hex(int(BUTTONS[name],16) & (0x4f if name in target else 0x8f)) for name in changes]
            # A failed command may still have sent a partial sequence.
            self.held.update(target)
            self.deadline = time.monotonic()+PAD_IDLE
            subprocess.run([self.executable,'click','-D','0',*codes],input=b'',
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           env=self.env,timeout=1,check=True)
            self.held = target
        self.deadline = time.monotonic()+PAD_IDLE if target else None


def event_arguments(event):
    """Return fixed ydotool arguments for a strictly validated event."""
    if not isinstance(event, dict) or not isinstance(event.get('type'), str):
        raise ValueError('Invalid input event.')
    kind = event['type']
    if kind == 'gamepad':
        pad_values(event)
        return None
    if kind == 'qam' and set(event) == {'type'}:
        return None
    if kind == 'gamepad-close' and set(event) == {'type'}:
        return None
    if kind == 'move' and set(event) == {'type','dx','dy'}:
        if not _integer(event['dx'],-MAX_POINTER_DELTA,MAX_POINTER_DELTA) or not _integer(
                event['dy'],-MAX_POINTER_DELTA,MAX_POINTER_DELTA) or (event['dx'] == event['dy'] == 0):
            raise ValueError('Invalid pointer movement.')
        return ['mousemove','-x',str(event['dx']),'-y',str(event['dy'])]
    if kind == 'scroll' and set(event) == {'type','delta'}:
        if not _integer(event['delta'],-MAX_SCROLL_DELTA,MAX_SCROLL_DELTA) or event['delta'] == 0:
            raise ValueError('Invalid scroll movement.')
        return ['mousemove','--wheel','-x','0','-y',str(event['delta'])]
    if kind == 'buttons' and set(event) == {'type','held'}:
        held = event['held']
        if (not isinstance(held,list) or len(held) > len(BUTTONS) or
                any(not isinstance(name,str) or name not in BUTTONS for name in held)
                or len(set(held)) != len(held)):
            raise ValueError('Invalid mouse button state.')
        return None
    if kind == 'click' and set(event) == {'type','button'} and isinstance(event['button'],str) and event['button'] in BUTTONS:
        return ['click',BUTTONS[event['button']]]
    if kind == 'key' and set(event) == {'type','keys'}:
        keys = event['keys']
        if (not isinstance(keys,list) or not 1 <= len(keys) <= 5 or
                any(not isinstance(key,str) or key not in KEYS for key in keys) or
                len(keys) != len(set(keys))):
            raise ValueError('Invalid key combination.')
        codes = [KEYS[key] for key in keys]
        return ['key',*(f'{code}:1' for code in codes),*(f'{code}:0' for code in reversed(codes))]
    if kind == 'text' and set(event) == {'type','erase','text'}:
        text, erase = event['text'], event['erase']
        if (not isinstance(text,str) or len(text.encode('utf-8')) > 1800 or
                not _integer(erase,0,40) or any(ord(char) < 32 and char not in '\t\n' for char in text) or
                '\x7f' in text):
            raise ValueError('Invalid text input.')
        return ['__text__',str(erase),text]
    if kind == 'keepalive' and set(event) == {'type'}:
        return None
    if kind == 'release' and set(event) == {'type'}:
        return None
    raise ValueError('Unsupported input event.')


def qam_keys(focused_app=None):
    """Steam's own menu shortcuts: a single keyboard chord, no controller buttons."""
    keys = ('LEFTCTRL','2') if focused_app == 769 else ('LEFTCTRL','LEFTSHIFT','TAB')
    codes = [KEYS[key] for key in keys]
    return [*(f'{code}:1' for code in codes),*(f'{code}:0' for code in reversed(codes))]


def send_qam():
    import remote_streaming
    if remote_streaming.session_kind() != 'game' or not socket_available():
        raise ValueError('Quick Access Menu requires Steam Game Mode and the host input service.')
    import bcm_paths
    with (bcm_paths.runtime_dir()/'bcm-qam.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('Quick Access Menu input is already being sent.') from exc
        focused = remote_streaming.focused_game_app()
        env = dict(os.environ,YDOTOOL_SOCKET=str(SOCKET))
        executable=shutil.which('ydotool')
        keys=qam_keys(focused)
        try:
            subprocess.run([executable,'key','--key-delay','0',*keys],
                           env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           check=True,timeout=2)
        except (OSError,subprocess.SubprocessError) as error:
            # Release only the keys this fixed command may have injected.
            try:
                subprocess.run([executable,'key','--key-delay','0',*(key for key in keys if key.endswith(':0'))],
                               env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                               check=False,timeout=1)
            except (OSError,subprocess.SubprocessError):
                pass
            raise ValueError('Steam Quick Access Menu input could not be sent.') from error
    return {'ok':True}


def socket_available():
    return bool(shutil.which('ydotool') and SOCKET.is_socket() and os.access(SOCKET,os.W_OK))


def available(bin_directory):
    helper = Path(bin_directory)/'remote-input'
    return helper.is_file() and not helper.is_symlink() and socket_available()


class TextUnavailable(RuntimeError):
    """The current keyboard layout cannot type the requested text."""


class InputWorker:
    """One transient user service per connected remote input client."""
    def __init__(self, bin_directory):
        helper = Path(bin_directory)/'remote-input'
        if not available(bin_directory):
            raise RuntimeError('Remote Input needs its installed helper, ydotool and the active input socket.')
        self.unit = 'bcm-remote-input-' + secrets.token_hex(8)
        self.process = subprocess.Popen(
            ['systemd-run','--user','--pipe','--wait','--collect','--quiet',
             '--unit='+self.unit,'--property=RuntimeMaxSec=24h','--property=KillMode=control-group',
             '--',str(helper),'--session'], stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,bufsize=0)
        try:
            ready = self._readline(5)
            if json.loads(ready) != {'ready':True}:
                raise RuntimeError('The Remote Input worker could not start.')
        except (OSError,ValueError,TypeError,RuntimeError,subprocess.SubprocessError):
            self.close()
            raise RuntimeError('The Remote Input worker could not start.') from None

    def _readline(self, timeout):
        if not self.process.stdout or not select.select([self.process.stdout],[],[],timeout)[0]:
            raise RuntimeError('The Remote Input worker stopped responding.')
        line = self.process.stdout.readline(MAX_EVENT_BYTES+1)
        if not line.endswith(b'\n') or len(line) > MAX_EVENT_BYTES:
            raise RuntimeError('The Remote Input worker returned an invalid response.')
        return line

    def send(self, event):
        event_arguments(event)
        payload = json.dumps(event,separators=(',',':'),allow_nan=False,ensure_ascii=False).encode('utf-8')+b'\n'
        if len(payload) > MAX_EVENT_BYTES or not self.process.stdin:
            raise RuntimeError('Remote Input event is too large.')
        try:
            self.process.stdin.write(payload)
            self.process.stdin.flush()
            response = json.loads(self._readline(5 if event['type'] == 'text' else 2))
        except (OSError,ValueError,TypeError,RuntimeError,subprocess.SubprocessError):
            raise RuntimeError('The PC could not apply the input event.') from None
        if response == {'textUnavailable':True}:
            raise TextUnavailable
        if response != {'ok':True}:
            raise RuntimeError('The PC could not apply the input event.')

    def close(self):
        process = getattr(self,'process',None)
        if process is None:
            return
        try:
            if process.stdin and not process.stdin.closed:
                process.stdin.close()
            process.wait(timeout=2)
        except (OSError,subprocess.SubprocessError):
            try:
                subprocess.run(['systemctl','--user','stop',self.unit],stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=4,check=False)
            except (OSError,subprocess.SubprocessError):
                pass
            try:
                process.terminate()
                process.wait(timeout=1)
            except (OSError,subprocess.SubprocessError):
                try:
                    process.kill()
                    process.wait(timeout=1)
                except (OSError,subprocess.SubprocessError):
                    pass
        for stream in (process.stdin,process.stdout):
            try:
                if stream:
                    stream.close()
            except OSError:
                pass


def _run_session():
    """Serve one bounded JSON-lines session on stdin/stdout; never accept a command line."""
    if not socket_available():
        return 2
    executable = shutil.which('ydotool')
    env = dict(os.environ)
    env['YDOTOOL_SOCKET'] = str(SOCKET)
    print(json.dumps({'ready':True},separators=(',',':')),flush=True)
    pad = VirtualPad()
    mouse = MouseButtons(executable,env)
    for raw in pad.messages(sys.stdin.buffer,mouse):
        try:
            if not raw.endswith(b'\n') or len(raw) > MAX_EVENT_BYTES:
                raise ValueError
            event = json.loads(raw.decode('utf-8'),parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
            argv = event_arguments(event)
            if event['type'] == 'buttons':
                mouse.apply(event['held'])
            elif event['type'] == 'click' and event['button'] in mouse.held:
                raise ValueError('Mouse button already held.')
            elif event['type'] == 'gamepad':
                pad.apply(pad_values(event))
            elif event['type'] == 'qam':
                raise ValueError('Quick Access Menu requires the authorized Remote handler.')
            elif event['type'] in ('gamepad-close','release'):
                pad.close()
                if event['type'] == 'release':
                    mouse.apply(mouse.neutral)
            elif argv is not None:
                if argv[0] == '__text__':
                    # Reuse the desktop keyboard's committed UTF-8 input path.
                    # Text travels over stdin, never in the process arguments.
                    helper = Path.home()/'.local/share/bazzite-companion-manager/bin/clipboard-ssh'
                    if helper.is_symlink() or not helper.is_file():
                        raise ValueError('Native text input is not installed.')
                    command = [str(helper),'--live-edits']
                    data = json.dumps([{'erase':int(argv[1]),'text':argv[2]}],
                                      ensure_ascii=False).encode('utf-8')
                else:
                    command = [executable,*argv]
                    data = b''
                result = subprocess.run(command,input=data,stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL,env=env,timeout=4,check=False)
                if argv[0] == '__text__' and result.returncode == 3:
                    print('{"textUnavailable":true}',flush=True)
                    continue
                if result.returncode:
                    raise OSError
            print('{"ok":true}',flush=True)
        except (ValueError,TypeError,UnicodeDecodeError,OSError,subprocess.SubprocessError,RecursionError):
            print('{"ok":false}',flush=True)
    return 0


if __name__ == '__main__':
    if sys.argv[1:] != ['--session']:
        raise SystemExit(2)
    raise SystemExit(_run_session())
