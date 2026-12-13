"""Opt-in Linux check for the packaged Remote Input worker on an isolated test PC.

Run with the path to the candidate Manager PYZ. Requires user systemd, the
shared input socket, uinput and read access to the resulting event node.
"""
from pathlib import Path
import argparse
import fcntl
import os
import select
import stat
import struct
import sys
import tempfile
import time
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'sources'))
import release_manager


def pad_devices():
    return {p.parent for p in Path('/sys/devices/virtual/input').glob('input*/name')
            if p.read_text().strip() == 'BCM Virtual Pad'}


def grab_new_pad():
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        devices = pad_devices()
        if len(devices) == 1:
            device, = devices
            entries = list(device.glob('event*'))
            if len(entries) == 1:
                entry, = entries
                node = Path('/dev/input')/entry.name
                if os.access(node,os.R_OK):
                    fd = os.open(node,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
                    try:
                        info = os.fstat(fd)
                        dev = f'{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}'
                        if (not stat.S_ISCHR(info.st_mode) or dev != (entry/'dev').read_text().strip()
                                or (Path('/sys/class/input')/entry.name).resolve() != entry
                                or pad_devices() != devices):
                            raise RuntimeError('Could not verify the new controller.')
                        fcntl.ioctl(fd,0x40044590,1)  # EVIOCGRAB only on this new virtual pad
                        return fd
                    except BaseException:
                        os.close(fd)
                        raise
        time.sleep(.05)
    raise RuntimeError('No unique, readable Virtual Pad event node.')


def events(fd, timeout=.5):
    result = {}
    deadline = time.monotonic()+timeout
    while select.select([fd],[],[],max(0,deadline-time.monotonic()))[0]:
        for _,_,kind,code,value in struct.iter_unpack('llHHi',os.read(fd,4096)):
            if (kind,code) == (0,0):
                return result
            if kind in (1,3):
                result[kind,code] = value
    raise AssertionError('No complete input report.')


def exercise(root, explicit_close):
    import remote_input

    if pad_devices():
        raise RuntimeError('Close other Virtual Pad sessions before this check.')
    worker = remote_input.InputWorker(root/'bin')
    fd = None
    try:
        neutral = dict(type='gamepad',buttons=0,axes=[0]*4,triggers=[0,0])
        worker.send(neutral)
        fd = grab_new_pad()
        for index,code in [(0,304),(1,305),(2,307),(3,308),(4,310),(5,311),
                           (8,314),(9,315),(10,317),(11,318),(16,316)]:
            worker.send(dict(neutral,buttons=1<<index))
            assert events(fd) == {(1,code):1}
            worker.send(neutral)
            assert events(fd) == {(1,code):0}
        worker.send(dict(neutral,buttons=3 | (1<<12) | (1<<15),
                         axes=[-32000,32000,17890,-15000],triggers=[127,255]))
        held = events(fd)
        assert held == {(1,304):1,(1,305):1,(3,0):-32000,(3,1):32000,(3,3):17890,
                        (3,4):-15000,(3,2):127,(3,5):255,(3,16):1,(3,17):-1}
        assert events(fd,3) == dict.fromkeys(held,0)
        if explicit_close:
            worker.send({'type':'gamepad-close'})
    finally:
        worker.close()
        if fd is not None:
            os.close(fd)
    deadline = time.monotonic()+2
    while pad_devices() and time.monotonic() < deadline:
        time.sleep(.05)
    assert not pad_devices()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package',type=Path)
    args = parser.parse_args()
    release_manager.inspect_pyz(args.package)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        (root/'backend').mkdir()
        (root/'bin').mkdir()
        helper = root/'bin/remote-input'
        with ZipFile(args.package) as package:
            (root/'backend/remote_input.py').write_bytes(package.read('remote_input.py'))
            helper.write_bytes(package.read('BCM-Components/BCM-Toolkit/bin/remote-input'))
        helper.chmod(0o700)
        sys.path.insert(0,str(root/'backend'))
        for explicit in (True,False):
            exercise(root,explicit)
        print('Packaged Virtual Pad passed evdev input, stale state and both teardown checks.')


if __name__ == '__main__':
    main()
