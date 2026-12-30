import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import tempfile
import select
import sys

ROOT=Path(__file__).resolve().parents[1]
listener=runpy.run_path(str(ROOT/'sources/bcm-components/bcm-toolkit/listeners/keyboard_hotkeys.py'))


class HotkeyTiming(unittest.TestCase):
    def test_deadlines(self):
        defaults=listener['DEFAULT_BINDINGS']
        self.assertEqual(len(defaults),9)
        for row,delay,minimum in zip(defaults,[500,2000,2500,3500,4500,3900,4200,5500,7200],
                                     [100,1200,1600,2500,3000,2800,2800,3500,3500],strict=True):
            self.assertEqual(row['hold_ms'],delay)
            self.assertEqual(listener['minimum_hold_ms'](row['action']),minimum)
            keys=listener['Keys']()
            main=listener['LETTERS'][row['key']]
            for code in [29,56]+([42] if 'SHIFT' in row['modifiers'] else [])+[main]:
                keys.event(code,1,0,defaults)
            keys.event(main,2,100,defaults)
            self.assertFalse(keys.due(delay-1))
            self.assertEqual(keys.due(delay),row['action'])
            self.assertFalse(keys.due(delay*2))
            keys.event(main,0,delay*2,defaults)
            self.assertFalse(keys.due(delay*3))

    def test_cancel(self):
        for extra in (42,125,30):
            keys=listener['Keys']()
            for code,value in ((29,1),(56,1),(extra,1),(25,1),(extra,0)):
                keys.event(code,value,0,listener['DEFAULT_BINDINGS'])
            self.assertFalse(keys.due(10000))
        for code in (25,29,42):
            keys=listener['Keys']()
            for k in (29,56,25):
                keys.event(k,1,0,listener['DEFAULT_BINDINGS'])
            self.assertEqual(keys.deadline,3900)
            keys.event(code,int(code==42),100,listener['DEFAULT_BINDINGS'])
            self.assertFalse(keys.due(4000))

    def test_hold_policy_for_saved_and_custom_shortcuts(self):
        read=listener['read_hotkeys']
        previous=listener['DEFAULT_BINDINGS']
        for original in previous+[dict(previous[0],action='target:custom:user-demo')]:
            row=dict(original)
            row.pop('hold_ms')
            with patch.dict(read.__globals__,user_config=lambda *args:dict(bindings=[row])):
                expected=listener['default_hold_ms'](row['action'])
                self.assertEqual(read('root')[0]['hold_ms'],expected)
                minimum=listener['minimum_hold_ms'](row['action'])
                for ms in (minimum,15000):
                    row['hold_ms']=ms
                    self.assertEqual(read('root')[0]['hold_ms'],ms)
                for ms in (minimum-1,15001,True):
                    row['hold_ms']=ms
                    self.assertIs(read('root',previous),previous)

    def test_invalid_reload(self):
        read=listener['read_hotkeys']
        previous=listener['DEFAULT_BINDINGS']
        with patch.dict(read.__globals__,user_config=lambda *args:json.loads('{')):
            self.assertEqual(read('root'),[])
            self.assertIs(read('root',previous),previous)
        with patch.dict(read.__globals__,user_config=lambda *args:dict(bindings=[previous[0]]*2)):
            self.assertIs(read('root',previous),previous)

    def test_mixed_shortcut_rows(self):
        read = listener['read_hotkeys']
        valid = listener['DEFAULT_BINDINGS'][0]
        with patch.dict(read.__globals__,user_config=lambda *args:dict(bindings=[dict(valid,hold_ms=-1),valid])):
            self.assertEqual([row['action'] for row in read('root')],[valid['action']])
        folder = ROOT/'sources/bcm-components/bcm-controller-shortcuts/src'
        sys.path.insert(0,str(folder))
        self.addCleanup(sys.path.remove,str(folder))
        with tempfile.TemporaryDirectory() as work:
            for name,config in [('steam_hid.py','steam.json'),('bcm-controller-gamepads.py','generic.json')]:
                reader=runpy.run_path(str(folder/name))['load_config']
                original=json.loads((folder/config).read_text())
                rows=original['bindings'] if config=='steam.json' else original['profiles']['xbox']
                path=Path(work)/config
                path.write_text(json.dumps(original))
                expected=reader(path)
                rows[:0]=[None,dict(rows[0],hold_ms=-1)]
                path.write_text(json.dumps(original))
                self.assertEqual(reader(path),expected)
                path.write_text('{')
                with self.assertRaises(ValueError):
                    reader(path)

    def test_standalone_readers(self):
        for path, expected in runpy.run_path(str(ROOT/'tools/sync_hold_policy.py'))['generated']():
            self.assertEqual(path.read_text(),expected)

    def test_listener_poll_and_interruptions(self):
        monitor=listener['monitor']
        event=listener['EVENT']
        for interrupt in ('none','unplug','suspend','dropped','reload','release'):
            with self.subTest(interrupt=interrupt), tempfile.TemporaryDirectory() as home:
                poller=Mock()
                clock=[0.0]
                offset=[0.0]
                calls=[]
                actions=[]
                path=Path(home)/'.config/bazzite-companion-manager/hotkeys.json'
                path.parent.mkdir(parents=True)
                def poll(timeout):
                    calls.append(timeout)
                    if len(calls)==1:
                        return [(81,select.POLLIN)]
                    if len(calls)>3:
                        raise StopIteration
                    if len(calls)==2:
                        self.assertLessEqual(timeout,501)
                        clock[0]=0.499
                        if interrupt=='suspend':
                            offset[0]+=30
                        if interrupt=='unplug':
                            return [(81,select.POLLHUP)]
                        if interrupt in ('dropped','release'):
                            return [(81,select.POLLIN)]
                        if interrupt=='reload':
                            path.touch()
                    else:
                        clock[0]=0.5
                    return []
                poller.poll=poll
                press=b''.join(event.pack(0,0,1,code,1) for code in (29,56,30))
                raw=[press,event.pack(0,0,0,3,0) if interrupt=='dropped' else event.pack(0,0,1,30,0)]
                with patch.dict(monitor.__globals__,select=SimpleNamespace(**{**vars(select),'poll':lambda:poller}),
                    os=SimpleNamespace(O_RDONLY=0,O_NONBLOCK=1,O_CLOEXEC=2,open=lambda *a:81,
                                       read=lambda *a:raw.pop(0),close=lambda fd:None),
                    pwd=Mock(getpwnam=lambda name:SimpleNamespace(pw_dir=home)),
                    time=SimpleNamespace(monotonic=lambda:clock[0]),suspend_offset=lambda:offset[0],
                    get_keyboard_paths=lambda:{'fake'},read_hotkeys=lambda *args:listener['DEFAULT_BINDINGS'],
                    run_as_user=lambda action,name:actions.append(action)):
                    with self.assertRaises(StopIteration):
                        monitor('fixture')
                self.assertEqual(actions,['target:builtin:AudioCycle'] if interrupt=='none' else [])
