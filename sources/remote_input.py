"""Validated input events and a bounded ydotool session for Remote Input."""
from __future__ import annotations

import fcntl
import struct
import time
import threading
import json
import os
from pathlib import Path
import re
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

    @staticmethod
    def descriptor():
        # uinput_user_dev, BUS_VIRTUAL, explicit zero fuzz/flat on all axes.
        limits = [0]*256
        for code,(low,high) in PAD_AXES.items():
            limits[code] = high          # absmax
            limits[64+code] = low        # absmin
            limits[128+code] = 0         # absfuzz
            limits[192+code] = 0         # absflat
        return struct.pack('80sHHHHI256i',b'BC',6,0,0,1,0,*limits)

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
            description = self.descriptor()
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

    def messages(self, stream, mouse=None, routing=None):
        # The worker acknowledges one request at a time. Neither input source
        # can extend the other's hold while the socket waits for a heartbeat.
        devices = [self]
        if mouse:
            devices.append(mouse() if callable(mouse) else mouse)
        if routing:
            devices.append(routing.keys)
        try:
            while True:
                if callable(mouse):
                    devices[1] = mouse()
                deadlines = [device.deadline for device in devices if device.deadline]
                focus = routing.focus_stream if routing else None
                if deadlines or focus:
                    remaining = max(0,min(deadlines)-time.monotonic()) if deadlines else None
                    ready = select.select([stream,focus] if focus else [stream],[],[],remaining)[0]
                    if focus in ready:
                        routing.read_focus()
                    now = min(deadlines) if not ready and deadlines else time.monotonic()
                    for device in devices:
                        if device.deadline and device.deadline <= now:
                            device.deadline = None
                            device.apply(device.neutral)
                    if stream not in ready:
                        continue
                raw = stream.readline(MAX_EVENT_BYTES+1)
                if not raw:
                    return
                yield raw
        finally:
            try:
                try:
                    if routing:
                        routing.close()
                finally:
                    if mouse:
                        target = mouse() if callable(mouse) else mouse
                        target.apply(target.neutral)
            finally:
                self.close()


class VirtualPointer:
    """Low-latency Linux uinput relative pointer owned by the input worker."""
    neutral = frozenset()
    BTN_CODES = {'left': 0x110, 'right': 0x111, 'middle': 0x112}

    def __init__(self):
        self.fd = None
        self.held = set()
        self.deadline = None

    def open(self):
        fd = os.open(UINPUT, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            for kind in (1, 2):  # EV_KEY, EV_REL
                fcntl.ioctl(fd, 0x40045564, kind)  # UI_SET_EVBIT
            for code in self.BTN_CODES.values():
                fcntl.ioctl(fd, 0x40045565, code)  # UI_SET_KEYBIT
            for rel in (0, 1, 6, 8):  # REL_X, REL_Y, REL_HWHEEL, REL_WHEEL
                fcntl.ioctl(fd, 0x40045566, rel)  # UI_SET_RELBIT
            description = struct.pack('80sHHHHI256i', b'BC Pointer', 6, 0, 0, 1, 0, *([0] * 256))
            if os.write(fd, description) != len(description):
                raise OSError('Incomplete pointer descriptor.')
            fcntl.ioctl(fd, 0x5501)  # UI_DEV_CREATE
            self.fd = fd
        except OSError:
            os.close(fd)
            raise

    def _emit(self, events):
        if self.fd is None:
            self.open()
        packet = b''.join(struct.pack('llHHi', 0, 0, *ev) for ev in [*events, (0, 0, 0)])
        if os.write(self.fd, packet) != len(packet):
            raise OSError('Incomplete pointer event.')

    def move(self, dx, dy):
        events = []
        if dx:
            events.append((2, 0, dx))
        if dy:
            events.append((2, 1, dy))
        if events:
            self._emit(events)

    def scroll(self, delta, horizontal=0):
        events = []
        if delta:
            events.append((2, 8, delta))
        if horizontal:
            events.append((2, 6, horizontal))
        if events:
            self._emit(events)

    def click(self, button):
        code = self.BTN_CODES[button]
        self._emit([(1, code, 1)])
        self._emit([(1, code, 0)])

    def apply(self, buttons):
        target = set(buttons)
        changes = [(self.BTN_CODES[name], 1 if name in target else 0)
                   for name in BUTTONS if (name in target) != (name in self.held)]
        if changes:
            self.held = target
            self.deadline = time.monotonic() + PAD_IDLE if self.held else None
            self._emit([(1, code, val) for code, val in changes])
        elif self.held:
            self.deadline = time.monotonic() + PAD_IDLE
        else:
            self.deadline = None

    def close(self):
        if self.fd is not None:
            try:
                if self.held:
                    self.apply(self.neutral)
            finally:
                os.close(self.fd)
                self.fd = self.deadline = None
                self.held.clear()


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


class MenuKeys:
    """Keyboard navigation owned by the standalone pad while Steam has focus."""
    neutral = frozenset()

    def __init__(self, executable, env):
        self.executable, self.env = executable, env
        self.held = set()
        self.deadline = None

    def send(self, events):
        if events:
            subprocess.run([self.executable,'key','--key-delay','0',*events],input=b'',
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           env=self.env,timeout=1,check=True)

    def apply(self, target):
        target = set(target)
        events = [f'{code}:0' for code in sorted(self.held-target)]
        events += [f'{code}:1' for code in sorted(target-self.held)]
        self.held.update(target)
        self.deadline = time.monotonic()+PAD_IDLE if self.held else None
        self.send(events)
        self.held = target
        self.deadline = time.monotonic()+PAD_IDLE if target else None

    def chord(self, *codes):
        releases = [f'{code}:0' for code in reversed(codes)]
        try:
            self.send([*(f'{code}:1' for code in codes),*releases])
        except (OSError,subprocess.SubprocessError):
            self.send(releases)
            raise


NEUTRAL_REPORT = {'type':'gamepad','buttons':0,'axes':[0]*4,'triggers':[0]*2}


class GamepadRouting:
    """Use Gamescope's reported input focus to keep raw gameplay reports neutral.

    Steam Input can remap the uinput device, but games can also open it
    directly. Gamescope publishes the input-focused and underlying app IDs.
    Listen for those changes instead of guessing menu state from Guide presses.
    """
    def __init__(self, pad, keys):
        self.pad, self.keys = pad, keys
        self.process = None
        self.focus_stream = None
        self.buffer = b''
        self.focused = self.base = None
        self.focusable = set()
        self.menu = False
        self.raw = NEUTRAL_REPORT
        self.blocked_buttons = 0
        self.blocked_sticks = set()
        self.blocked_triggers = set()
        self.last_buttons = 0
        self.next_probe = 0

    def neutralize(self):
        self.blocked_buttons = self.raw['buttons']
        self.blocked_sticks = {i for i in (0,2) if any(abs(x)>4096 for x in self.raw['axes'][i:i+2])}
        self.blocked_triggers = {i for i,x in enumerate(self.raw['triggers']) if x>16}
        self.last_buttons = 0
        if self.pad.fd is not None:
            self.pad.apply(self.pad.neutral)
        self.keys.apply(self.keys.neutral)

    def set_menu(self, menu):
        if menu != self.menu:
            self.neutralize()
            self.menu = menu

    def stop_focus(self):
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=1)
            self.process.stdout.close()
        self.process = self.focus_stream = None
        self.buffer = b''
        self.focused = self.base = None
        self.focusable.clear()
        self.set_menu(False)

    def refresh(self, *, session_changed=False):
        if self.focus_stream:
            # The Xwayland connection is tied to Gamescope's lifetime.
            if not session_changed and self.process.poll() is None:
                return
            self.stop_focus()
        self.next_probe = time.monotonic()+18
        try:
            runtime_dir = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
            if not session_changed and not any(runtime_dir.glob('gamescope-*')):
                return
            import remote_streaming
            if remote_streaming.session_kind() != 'game':
                return
            wayland = remote_streaming.game_display()
            target = remote_streaming.composition_target(wayland) if wayland else None
            if not target:
                return
            self.process = subprocess.Popen(
                ['stdbuf','-oL','xprop','-display',target[0]['display'],'-root','-spy',
                 'GAMESCOPE_FOCUSED_APP','GAMESCOPE_FOCUSED_APP_GFX','GAMESCOPE_FOCUSABLE_APPS'],
                env=dict(os.environ,LC_ALL='C'),stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
            self.focus_stream = self.process.stdout
            # Read the initial snapshot before accepting the first pad report.
            deadline = time.monotonic()+1
            while self.focus_stream and (self.focused is None or self.base is None):
                remaining = deadline-time.monotonic()
                if remaining<=0 or not select.select([self.focus_stream],[],[],remaining)[0]:
                    break
                self.read_focus()
        except (OSError,ValueError,ImportError,subprocess.SubprocessError):
            self.stop_focus()

    def read_focus(self):
        data = os.read(self.focus_stream.fileno(),4096)
        if not data:
            self.stop_focus()
            return
        self.buffer += data
        while b'\n' in self.buffer:
            line,self.buffer = self.buffer.split(b'\n',1)
            match = re.fullmatch(rb'GAMESCOPE_FOCUSED_APP(_GFX)?\(CARDINAL\) = (\d+)',line)
            if match:
                if match[1]:
                    self.base = int(match[2])
                else:
                    self.focused = int(match[2])
            elif line.startswith(b'GAMESCOPE_FOCUSABLE_APPS'):
                self.focusable = {int(value) for value in re.findall(rb'\d+',line.partition(b'=')[2])}
            elif line.startswith(b'GAMESCOPE_FOCUSED_APP_GFX'):
                self.base = None
            elif line.startswith(b'GAMESCOPE_FOCUSED_APP'):
                self.focused = None
        # 769 is the Steam UI assigned by Gamescope. When it owns input
        # above a running game's window, navigate via Steam's keyboard path.
        game_beneath = self.base not in (None,0,769) or bool(self.focusable-{0,769})
        self.set_menu(self.focused==769 and game_beneath)

    def report(self, event):
        if not self.focus_stream and time.monotonic()>=self.next_probe:
            self.refresh()
        self.raw = event
        buttons = event['buttons']
        self.blocked_buttons &= buttons
        buttons &= ~self.blocked_buttons
        axes = list(event['axes'])
        triggers = list(event['triggers'])
        for i in tuple(self.blocked_sticks):
            if all(abs(x)<=4096 for x in axes[i:i+2]):
                self.blocked_sticks.remove(i)
            axes[i:i+2] = [0,0]
        for i in tuple(self.blocked_triggers):
            if triggers[i]<=16:
                self.blocked_triggers.remove(i)
            triggers[i] = 0
        if not self.menu:
            self.pad.apply(pad_values({**event,'buttons':buttons,'axes':axes,'triggers':triggers}))
            return
        # No controller reports are emitted on this route. D-pad and sticks
        # share the same directional keys and the compositor owns key repeat.
        held = {KEYS[key] for index,key in ((0,'ENTER'),(1,'ESC'),(12,'UP'),(13,'DOWN'),(14,'LEFT'),(15,'RIGHT'))
                if buttons & (1<<index)}
        for axis in (0,2):
            if axes[axis] < -16384:
                held.add(KEYS['LEFT'])
            if axes[axis] > 16384:
                held.add(KEYS['RIGHT'])
            if axes[axis+1] < -16384:
                held.add(KEYS['UP'])
            if axes[axis+1] > 16384:
                held.add(KEYS['DOWN'])
        self.keys.apply(held)
        pressed = buttons & ~self.last_buttons
        self.last_buttons = buttons
        for index,key in ((3,'8'),(4,'4'),(5,'5'),(8,'9'),(9,'0'),(16,'1')):
            if pressed & (1<<index):
                self.keys.chord(KEYS['LEFTCTRL'],KEYS[key])
        if pressed & (1<<2):
            self.keys.chord(158)  # KEY_BACK, Steam's X shortcut.

    def close(self):
        self.stop_focus()
        self.keys.apply(self.keys.neutral)
        self.raw = NEUTRAL_REPORT
        self.blocked_buttons = 0
        self.blocked_sticks.clear()
        self.blocked_triggers.clear()
        self.last_buttons = 0
        self.next_probe = 0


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
    if kind in ('gamepad-session','gamepad-neutral') and set(event) == {'type'}:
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
            response = json.loads(self._readline(5 if event['type'] in ('text','gamepad','gamepad-session') else 2))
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


class KdeCursorVisibility:
    """Scoped runtime cursor hiding via KWin's hidecursor effect on KDE Wayland.

    Never writes global KWin configuration, never activates inside Gamescope,
    and only unloads the effect if this session loaded it.
    """
    BUS = 'org.kde.KWin'
    PATH = '/Effects'
    IFACE = 'org.kde.kwin.Effects'
    EFFECT = 'hidecursor'

    def __init__(self, *, session_kind=None, runner=None):
        self._session_kind = session_kind
        self._runner = runner or subprocess.run
        self._owned = False
        self._external = False
        self._failed = False
        self._supported = None
        self._last_error = ''
        self._owner = None
        self._retry = None
        self._lock = threading.Lock()

    def _kind(self):
        if callable(self._session_kind):
            return self._session_kind()
        try:
            import remote_streaming
            return remote_streaming.session_kind()
        except (ImportError, OSError, ValueError):
            return 'unknown'

    def _call(self, method, *args):
        busctl = shutil.which('busctl')
        if not busctl:
            return None
        try:
            destination = (self._owner or self.BUS, self.PATH, self.IFACE)
            if method == 'GetNameOwner':
                destination = ('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus')
            result = self._runner(
                [busctl, '--user', 'call', *destination, method, *args],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=.4 if method=='unloadEffect' else 2, check=False)
            if result.returncode != 0:
                self._last_error = (result.stderr or result.stdout or '').strip()[:120]
                return None
            return result.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            self._last_error = 'busctl-failed'
            return None

    def available(self):
        if self._kind() != 'wayland':
            return False
        if self._supported is None:
            reply = self._call('isEffectSupported', 's', self.EFFECT)
            self._supported = reply == 'b true'
        return self._supported

    def hide(self):
        with self._lock:
            if self._retry is not None and self._owned and self._kind() != 'wayland':
                return False
            self._retry = None
            return self._hide()

    def _hide(self):
        if self._owned or self._external:
            return True
        if self._failed or not self.available():
            return False
        # Pin every ownership check and retry to the same compositor instance.
        reply = self._call('GetNameOwner','s',self.BUS)
        owner = re.fullmatch(r's "(:[0-9]+[.][0-9]+)"',reply or '')
        if not owner:
            self._failed = True
            return False
        self._owner = owner[1]
        loaded = self._call('isEffectLoaded', 's', self.EFFECT)
        if loaded == 'b true':
            # Already enabled by the user; leave ownership untouched and avoid per-frame busctl stalls.
            self._external = True
            self._owner = None
            return True
        if loaded != 'b false':
            self._owner = None
            self._failed = True
            return False
        reply = self._call('loadEffect', 's', self.EFFECT)
        if reply == 'b true':
            self._owned = True
            return True
        self._owner = None
        self._failed = True
        return False

    def _unload(self):
        if self._call('unloadEffect', 's', self.EFFECT) not in ('', 'b true'):
            return False
        self._owned = False
        self._owner = None
        return True

    def _retry_restore(self):
        for delay in (.1,.3):
            time.sleep(delay)
            with self._lock:
                if self._retry is not threading.current_thread() or self._unload():
                    return

    def restore(self, *, explicit=True):
        # Pointer frames must neither wait on a retry nor renew its budget.
        if not self._lock.acquire(blocking=explicit):
            return False
        try:
            self._external = False
            self._failed = False
            if not self._owned:
                return False
            if self._retry is not None:
                if not explicit or self._retry.is_alive():
                    return False
                self._retry = None
            if self._unload():
                return True
            self._retry = threading.Thread(target=self._retry_restore, name='bcm-cursor-restore', daemon=True)
            self._retry.start()
            return False
        finally:
            self._lock.release()

    def close(self):
        self.restore()
        retry = self._retry
        if retry is not None:
            retry.join()

    def status(self):
        kind = self._kind()
        supported = self.available() if kind == 'wayland' else False
        reason = ''
        if kind == 'game':
            reason = 'Managed by Gamescope; system cursor hiding is disabled.'
        elif kind != 'wayland':
            reason = 'Automatic cursor hiding requires a KDE Wayland desktop session.'
        elif not supported:
            reason = 'KWin hidecursor effect is not supported on this backend.'
        return {
            'supported': supported,
            'active': self._owned,
            'owned': self._owned,
            'session': kind,
            'reason': reason,
        }


def _run_session():
    """Serve one bounded JSON-lines session on stdin/stdout; never accept a command line."""
    if not socket_available():
        return 2
    executable = shutil.which('ydotool')
    env = dict(os.environ)
    env['YDOTOOL_SOCKET'] = str(SOCKET)
    print(json.dumps({'ready':True},separators=(',',':')),flush=True)
    pad = VirtualPad()
    uinput_pointer = VirtualPointer() if pad_available() else None
    mouse = uinput_pointer or MouseButtons(executable,env)
    routing = GamepadRouting(pad,MenuKeys(executable,env))
    cursor = KdeCursorVisibility()
    try:
        for raw in pad.messages(sys.stdin.buffer,lambda: mouse,routing):
            try:
                if not raw.endswith(b'\n') or len(raw) > MAX_EVENT_BYTES:
                    raise ValueError
                event = json.loads(raw.decode('utf-8'),parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
                argv = event_arguments(event)
                if event['type'] == 'buttons':
                    cursor.restore(explicit=False)
                    mouse.apply(event['held'])
                elif event['type'] == 'click' and event['button'] in mouse.held:
                    raise ValueError('Mouse button already held.')
                elif uinput_pointer is not None and event['type'] in ('move', 'scroll', 'click'):
                    cursor.restore(explicit=False)
                    try:
                        if event['type'] == 'move':
                            uinput_pointer.move(event['dx'], event['dy'])
                        elif event['type'] == 'scroll':
                            uinput_pointer.scroll(event['delta'])
                        else:
                            uinput_pointer.click(event['button'])
                    except OSError:
                        try:
                            uinput_pointer.close()
                        except OSError:
                            pass
                        uinput_pointer = None
                        mouse = MouseButtons(executable, env)
                        result = subprocess.run([executable, *argv], input=b'', stdout=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL, env=env, timeout=4, check=False)
                        if result.returncode:
                            raise OSError
                elif event['type'] == 'gamepad':
                    if not routing.menu and (event['buttons'] or any(abs(v) > 8192 for v in event['axes']) or any(event['triggers'])):
                        cursor.hide()
                    routing.report(event)
                elif event['type'] == 'gamepad-session':
                    cursor.restore()
                    routing.neutralize()
                    routing.refresh(session_changed=True)
                elif event['type'] == 'gamepad-neutral':
                    cursor.restore()
                    routing.neutralize()
                elif event['type'] == 'qam':
                    raise ValueError('Quick Access Menu requires the authorized Remote handler.')
                elif event['type'] in ('gamepad-close','release'):
                    cursor.restore()
                    routing.close()
                    pad.close()
                    if event['type'] == 'release':
                        mouse.apply(mouse.neutral)
                elif argv is not None:
                    if event['type'] in ('move','scroll','click','key','text'):
                        cursor.restore(explicit=False)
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
    finally:
        if uinput_pointer is not None:
            uinput_pointer.close()
        cursor.close()
    return 0


if __name__ == '__main__':
    if sys.argv[1:] != ['--session']:
        raise SystemExit(2)
    raise SystemExit(_run_session())
