"""One connection-scoped KDE virtual output, without a remote desktop listener.

Uses the v2 subset of KDE's zkde_screencast_unstable_v1. Only registry,
sync and virtual-output messages are exchanged on this private Wayland socket.
"""
import os
import select
import socket
import sys
import struct
import time

PROTOCOL = b'zkde_screencast_unstable_v1'


def words(*values):
    return struct.pack('='+'I'*len(values),*values)


def string(value):
    return words(len(value)+1)+value.ljust((len(value)+4)//4*4,b'\0')


def send(sock,object_id,opcode,args):
    sock.sendall(words(object_id,((len(args)+8)<<16)|opcode)+args)


def receive(sock,deadline):
    def read(size):
        data = bytearray()
        while len(data)<size:
            left = deadline-time.monotonic()
            if left<=0:
                raise TimeoutError
            sock.settimeout(left)
            chunk = sock.recv(size-len(data))
            if not chunk:
                raise ConnectionError
            data.extend(chunk)
        return bytes(data)
    obj,header = struct.unpack('=II',read(8))
    size = header>>16
    if (obj==1 and (header & 65535)==0) or size<8 or size%4:
        raise ValueError('KWin rejected virtual capture.')
    return obj,header&65535,read(size-8)


def bind_globals(env, protocols):
    name = env.get('WAYLAND_DISPLAY','')
    if not name or '/' in name or not env.get('XDG_RUNTIME_DIR'):
        raise ValueError('No local Wayland display.')
    sock = socket.socket(socket.AF_UNIX)
    try:
        sock.settimeout(2)
        sock.connect(os.path.join(env['XDG_RUNTIME_DIR'],name))
        send(sock,1,1,words(2))  # get_registry
        send(sock,1,0,words(3))  # sync
        bindings = {}
        deadline = time.monotonic()+2
        while True:
            obj,op,body = receive(sock,deadline)
            if obj==3:
                break
            if obj==2 and op==0:
                for interface,version in protocols:
                    if body[4:-4]==string(interface) and int.from_bytes(body[-4:],sys.byteorder)>=version:
                        bindings.setdefault(interface,int.from_bytes(body[:4],sys.byteorder))
        for index,(interface,version) in enumerate(protocols,4):
            if interface not in bindings:
                raise ValueError('Required Wayland protocol unavailable.')
            send(sock,2,0,words(bindings[interface])+string(interface)+words(version,index))
        return sock
    except BaseException:
        sock.close()
        raise


def connect(env):
    return bind_globals(env,[(PROTOCOL,2)])


def create(sock,name,width,height):
    # stream_virtual_output, scale 1.0 in wl_fixed, hidden cursor.
    send(sock,4,3,words(5)+string(name.encode('ascii'))+words(width,height,256,1))
    deadline = time.monotonic()+5
    while True:
        obj,op,body = receive(sock,deadline)
        if obj==5:
            if op!=1 or len(body)!=4:
                raise ValueError('KWin could not create the virtual display.')
            return


def supported(env):
    try:
        with connect(env):
            return True
    except (OSError,ValueError):
        return False


def alive(sock):
    # The existing lease watcher drains registry traffic and stream closure events.
    if sock is None or sock.fileno()<0:
        return False
    try:
        deadline = time.monotonic()+1
        while select.select([sock],[],[],0)[0]:
            obj,op,_ = receive(sock,deadline)
            if obj==5 and op in (0,2):
                return False
        return True
    except (ValueError,OSError):
        return False
