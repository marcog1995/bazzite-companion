"""Translate literal text against the keymap published by the Game Mode seat."""
from array import array
from contextlib import ExitStack, contextmanager
import ctypes as c
import os
from pathlib import Path
import re
import socket
import subprocess
import struct
import time

MAX_KEYMAP = 1024 * 1024
IME_CHUNK = 40


class TextUnavailable(RuntimeError):
    """The full text cannot be translated safely on the active seat."""


def message(object_id, opcode, payload):
    """Encode a core Wayland request in native byte order."""
    return struct.pack('=II',object_id,((8+len(payload))<<16)|opcode) + payload


def read_keymap(connection):
    # The only objects bound here are the registry, one seat and its keyboard.
    # Release all received descriptors even for a rejected or truncated reply.
    fds = []
    data = bytearray()
    until = time.monotonic()+1
    connection.sendall(message(1,1,struct.pack('=I',2)))  # get_registry
    seat = None
    try:
        for _ in range(512):
            if len(data) < 8 or len(data) < struct.unpack_from('=II',data)[1] >> 16:
                remaining = until-time.monotonic()
                if remaining <= 0:
                    break
                connection.settimeout(remaining)
                part,ancillary,flags,_ = connection.recvmsg(65536,socket.CMSG_SPACE(16),socket.MSG_CMSG_CLOEXEC)
                for level,kind,value in ancillary:
                    if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                        received = array('i')
                        received.frombytes(value[:len(value)//received.itemsize*received.itemsize])
                        fds.extend(received)
                if not part or flags & socket.MSG_CTRUNC:
                    break
                data.extend(part)
                continue
            obj,header = struct.unpack_from('=II',data)
            size,opcode = header >> 16,header & 0xffff
            if size < 8 or size % 4:
                break
            payload = bytes(data[8:size])
            del data[:size]
            if obj == 1 and opcode == 0:
                break
            if obj == 2 and opcode == 0 and not seat and len(payload) >= 20:
                name,length = struct.unpack_from('=II',payload)
                if payload[8:8+length] != b'wl_seat\0':
                    continue
                seat = 3
                bind = struct.pack('=II',name,8) + b'wl_seat\0' + struct.pack('=II',1,seat)
                connection.sendall(message(2,0,bind))
            elif obj == seat and opcode == 0 and len(payload) == 4:
                (capabilities,) = struct.unpack('=I',payload)
                if capabilities & 2:
                    connection.sendall(message(seat,1,struct.pack('=I',4)))
            elif obj == 4 and opcode == 0 and len(payload) == 8 and fds:
                fmt,length = struct.unpack('=II',payload)
                if fmt != 1 or not 1 <= length <= MAX_KEYMAP:
                    break
                keymap = os.pread(fds[0],length,0)
                if len(keymap) == length and keymap.endswith(b'\0'):
                    return keymap
                break
    finally:
        for fd in fds:
            os.close(fd)
    raise TextUnavailable('The Gamescope keyboard layout is unavailable.')


@contextmanager
def compositor(display='', runtime=None):
    runtime = runtime or Path(f'/run/user/{os.getuid()}')
    # Standard Gamescope socket names are allocated from the free slots.
    # An ambiguous seat is safer to reject than to read a nested game's map.
    candidates = [path for path in runtime.glob('gamescope-*')
                  if path.name.removeprefix('gamescope-').isdecimal() and path.is_socket()]
    if display and (runtime/display) in candidates:
        candidates = [runtime/display]
    with ExitStack() as stack:
        peers = []
        for path in candidates:
            connection = stack.enter_context(socket.socket(socket.AF_UNIX,socket.SOCK_STREAM))
            connection.settimeout(.25)
            try:
                connection.connect(str(path))
                pid,uid,_ = struct.unpack('=3i',connection.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if uid == os.getuid() and Path(f'/proc/{pid}/comm').read_text().strip() in ('gamescope','gamescope-wl'):
                    peers.append(connection)
            except OSError:
                continue  # Ignore stale sockets after a session transition.
        if len(peers) != 1:
            raise TextUnavailable('The active Gamescope keyboard socket could not be identified.')
        try:
            yield peers[0]
        except OSError as error:
            raise TextUnavailable('The Gamescope keyboard layout is unavailable.') from error


def seat_keymap(display=''):
    with compositor(display) as connection:
        return read_keymap(connection)


def wire_string(value):
    data = value.encode('utf-8') + b'\0'
    return struct.pack('=I',len(data)) + data + bytes(-len(data) % 4)


def roundtrip(connection, callback):
    """Wait for all preceding requests, including input method creation."""
    connection.sendall(message(1,0,struct.pack('=I',callback)))
    until = time.monotonic()+1

    def read(length):
        data = bytearray()
        while len(data) < length:
            remaining = until-time.monotonic()
            if remaining <= 0:
                raise TextUnavailable('Gamescope did not respond.')
            connection.settimeout(remaining)
            part = connection.recv(length-len(data))
            if not part:
                raise TextUnavailable('The Gamescope session ended.')
            data.extend(part)
        return bytes(data)

    for _ in range(512):
        obj,header = struct.unpack('=II',read(8))
        size,opcode = header >> 16,header & 0xffff
        if size < 8 or size % 4 or (obj == 1 and opcode == 0):
            break
        data = read(size-8)
        if obj == callback and opcode == 0:
            return
        yield obj,opcode,data
    raise TextUnavailable('Invalid Gamescope input response.')


def commit_text(connection,edits):
    """Use Gamescope's UTF-8 input method. Never replay a partially sent edit."""
    globals_by_name = {}
    connection.sendall(message(1,1,struct.pack('=I',2)))
    for obj,opcode,data in roundtrip(connection,3):
        if obj == 2 and opcode == 0 and len(data) >= 12:
            name,length = struct.unpack_from('=II',data)
            globals_by_name[data[8:8+length-1]] = name
    interfaces = (b'wl_seat',b'gamescope_input_method_manager')
    if not all(name in globals_by_name for name in interfaces):
        return False
    for target,interface in enumerate(interfaces,4):
        bind = struct.pack('=I',globals_by_name[interface]) + wire_string(interface.decode()) + struct.pack('=II',1,target)
        connection.sendall(message(2,0,bind))

    # Each input method uses a finite ring of printable keycodes. Start a
    # fresh context before it wraps, and wait for each batch before release.
    operations = []
    for erase,data,key in edits:
        operations.extend([(3,struct.pack('=I',2))]*erase)
        text = data.decode('utf-8')
        for index,line in enumerate(text.split('\n')):
            if index:
                operations.append((3,struct.pack('=I',1)))
            for offset in range(0,len(line),IME_CHUNK):
                operations.append((2,wire_string(line[offset:offset+IME_CHUNK])))
        if key:
            operations.append((3,struct.pack('=I',1 if key == 'Enter' else 3)))
    for index,(opcode,payload) in enumerate(operations):
        method = 6+index*3
        connection.sendall(message(5,1,struct.pack('=II',4,method)))
        serial = None
        for obj,event,data in roundtrip(connection,method+1):
            if obj == method and event == 1 and len(data) == 4:
                serial = data
        if serial is None:
            raise TextUnavailable('The Gamescope input method is busy.')
        connection.sendall(message(method,opcode,payload)+message(method,1,serial))
        for obj,event,_ in roundtrip(connection,method+2):
            if obj == method and event == 0:
                raise TextUnavailable('The Gamescope input method closed.')
        # Gamescope releases the final key after 30 ms. Keep its temporary
        # map alive through release so Xwayland consumes the matching events.
        if opcode == 2:
            time.sleep(.04)
        connection.sendall(message(method,0,b''))
    return True


def focused_group(display):
    # Gamescope publishes the focused Xwayland display as a packed CARDINAL.
    # Ask that server for its effective group instead of using a locale.
    if not re.fullmatch(r':[0-9]+(?:[.]0)?',display):
        return None
    try:
        prop = subprocess.run(['xprop','-display',display,'-root','GAMESCOPE_KEYBOARD_FOCUS_DISPLAY'],
                              capture_output=True,timeout=1,check=True)
        words = prop.stdout.split(b'=',1)[1].split(b',')
        name = b''.join(struct.pack('=I',int(word)) for word in words[:4]).split(b'\0',1)[0]
        if not re.fullmatch(rb':[0-9]+',name):
            return None
        lib = c.CDLL('libX11.so.6')
        lib.XOpenDisplay.argtypes = [c.c_char_p]
        lib.XOpenDisplay.restype = c.c_void_p
        lib.XkbGetState.argtypes = [c.c_void_p,c.c_uint,c.c_void_p]
        lib.XCloseDisplay.argtypes = [c.c_void_p]
        handle = lib.XOpenDisplay(name)
        if handle:
            try:
                # The first member of XkbStateRec is the effective group.
                state = (c.c_ubyte*32)()
                if lib.XkbGetState(handle,0x100,state) == 0:
                    return state[0]
            finally:
                lib.XCloseDisplay(handle)
    except (OSError,ValueError,IndexError,struct.error,subprocess.SubprocessError):
        pass
    return None


def insert_edits(edits,display='',*,max_commits=64):
    # Tab is a physical key. Gamescope's input method has no Tab action.
    text = ''.join(data.decode('utf-8') for _,data,_ in edits)
    if any(ord(char) < 32 and char not in '\n\t' or 127 <= ord(char) < 160 for char in text):
        raise TextUnavailable('Unsupported control character.')
    if not text or '\t' in text:
        return False
    # Allow for the release interval within the calling worker's deadline.
    # Plan a long paste on the key path before sending any part of the edit.
    lines = [line for _,data,_ in edits for line in data.decode().split('\n')]
    if sum((len(line)+IME_CHUNK-1)//IME_CHUNK for line in lines) > max_commits:
        return False
    # Gamescope's single-ASCII shortcut searches all groups but sends the
    # matching key on the default group. Resolve those keys on the focused
    # group instead. Full UTF-8 commits use Gamescope's generated keymap.
    if any(len(part) % IME_CHUNK == 1 and part[-1].isascii() for part in lines):
        mapping = seat_keymap(display)
        if re.search(rb'\b(?:name|symbols)\s*\[\s*(?:Group)?2\s*\]\s*=',mapping):
            return False
    with compositor(display) as connection:
        return commit_text(connection,edits)


def layout_chords(keymap,active_group=None):
    """Resolve actual Shift and level-three keys without changing seat state."""
    library = c.CDLL('libxkbcommon.so.0')
    pointer,u32 = c.c_void_p,c.c_uint32

    def function(name,result,*args):
        method = getattr(library,'xkb_'+name)
        method.argtypes = args
        method.restype = result
        return method

    context_new = function('context_new',pointer,u32)
    context_unref = function('context_unref',None,pointer)
    keymap_new = function('keymap_new_from_string',pointer,pointer,c.c_char_p,u32,u32)
    keymap_unref = function('keymap_unref',None,pointer)
    layout_count = function('keymap_num_layouts',u32,pointer)
    state_new = function('state_new',pointer,pointer)
    state_unref = function('state_unref',None,pointer)
    update_mask = function('state_update_mask',u32,pointer,u32,u32,u32,u32,u32,u32)
    update_key = function('state_update_key',u32,pointer,u32,u32)
    symbol = function('state_key_get_utf32',u32,pointer,u32)

    context = context_new(0)
    if not context:
        raise TextUnavailable('The Gamescope keyboard layout could not be opened.')
    try:
        mapping = keymap_new(context,keymap,1,0)
        if not mapping:
            raise TextUnavailable('The Gamescope keyboard layout could not be read.')
        try:
            # Standard alphanumeric and ISO keys only. Evaluate the same chord
            # in every layout group. The seat does not advertise an unfocused
            # client's current group, so ambiguous chords are omitted.
            candidates = {}
            groups = range(layout_count(mapping))
            if active_group is not None:
                if active_group not in groups:
                    raise TextUnavailable('The active keyboard group changed.')
                groups = [active_group]
            for group in groups:
                group_chords = {}
                for modifiers in ((),(42,),(100,),(42,100)):
                    state = state_new(mapping)
                    if not state:
                        raise TextUnavailable('The Gamescope keyboard state could not be read.')
                    try:
                        update_mask(state,0,0,0,0,0,group)
                        for modifier in modifiers:
                            update_key(state,modifier+8,1)
                        for code in (*range(2,14),*range(16,28),*range(30,42),*range(43,54),57,86):
                            value = symbol(state,code+8)
                            if value >= 32 and value != 127:
                                group_chords[(*modifiers,code)] = chr(value)
                    finally:
                        state_unref(state)
                candidates = group_chords if group == groups[0] else {
                    chord:char for chord,char in candidates.items() if group_chords.get(chord) == char}
            chars = {}
            for chord,char in candidates.items():
                chars.setdefault(char,chord)
            return {**chars,'\t':(15,),'\n':(28,)}
        finally:
            keymap_unref(mapping)
    finally:
        context_unref(context)


def text_events(text,chords):
    try:
        planned = [chords[char] for char in text]
    except KeyError:
        raise TextUnavailable('Some characters are unavailable on the active Gamescope keyboard layout.') from None
    return [event for chord in planned for event in (
        *(f'{key}:1' for key in chord),*(f'{key}:0' for key in reversed(chord)))]
