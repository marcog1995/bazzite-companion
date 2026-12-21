"""Remote Input event schema and fixed ydotool invocation tests."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from types import SimpleNamespace
import json
import os
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'sources'))
import remote_input


class RemoteInputTests(unittest.TestCase):
    def test_virtual_pad_schema_position_and_independent_axes(self):
        event = dict(type='gamepad',buttons=(1<<15)|(1<<12)|3,
                     axes=[-32767,32767,20,-42],triggers=[140,255])
        self.assertIsNone(remote_input.event_arguments(event))
        sample = dict(zip(remote_input.VirtualPad.codes,remote_input.pad_values(event)))
        self.assertEqual({k:v for k,v in sample.items() if v},
                         {(1,304):1,(1,305):1,(3,0):-32767,(3,1):32767,(3,3):20,
                          (3,4):-42,(3,2):140,(3,5):255,(3,16):1,(3,17):-1})
        for invalid in [dict(buttons=True),dict(buttons=64),dict(buttons=1<<17),
                        dict(axes=[0,0,0,32768]),dict(axes=[1,2]),dict(triggers=[0,False]),
                        dict(triggers=[0,256]),dict(device='path')]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                remote_input.event_arguments({**event,**invalid})

    def test_intentional_physical_guide_a_chord_preserves_edges(self):
        reader, writer = os.pipe()
        self.addCleanup(os.close,reader)
        pad = remote_input.VirtualPad()
        pad.fd = writer
        self.addCleanup(pad.close)
        pad.apply(remote_input.pad_values(dict(type='gamepad',buttons=(1<<16)|1,
                                               axes=[0]*4,triggers=[0,0])))
        report = list(struct.iter_unpack('llHHi',os.read(reader,4096)))
        self.assertEqual([event[2:] for event in report],[(1,316,1),(0,0,0),(1,304,1),(0,0,0)])
        pad.apply(pad.neutral)
        released = list(struct.iter_unpack('llHHi',os.read(reader,4096)))
        self.assertEqual([event[2:] for event in released],[(1,304,0),(0,0,0),(1,316,0),(0,0,0)])


    def test_qam_uses_only_the_steam_keyboard_command(self):
        import bcm_paths,remote_streaming
        with tempfile.TemporaryDirectory() as work, \
                patch.object(bcm_paths,'runtime_dir',return_value=Path(work)), \
                patch.object(remote_streaming,'session_kind',return_value='game'), \
                patch.object(remote_streaming,'focused_game_app',side_effect=[769,42]), \
                patch.object(remote_input,'socket_available',return_value=True), \
                patch.object(remote_input.shutil,'which',return_value='/fixture/ydotool'), \
                patch.object(remote_input.subprocess,'run') as command:
            self.assertIsNone(remote_input.event_arguments({'type':'qam'}))
            with self.assertRaises(ValueError):
                remote_input.event_arguments({'type':'qam','keys':['A']})
            self.assertEqual(remote_input.send_qam(),{'ok':True})
            self.assertEqual(remote_input.send_qam(),{'ok':True})
            self.assertEqual([call.args[0][4:] for call in command.call_args_list],
                             [['29:1','3:1','3:0','29:0'],
                              ['29:1','42:1','15:1','15:0','42:0','29:0']])
        with patch.object(remote_streaming,'session_kind',return_value='wayland'):
            with self.assertRaises(ValueError):
                remote_input.send_qam()

    def test_virtual_pad_preserves_small_and_full_axis_reports(self):
        # Exercise the actual Linux event serializer without injecting into a live session.
        reader, writer = os.pipe()
        self.addCleanup(os.close,reader)
        pad = remote_input.VirtualPad()
        pad.fd = writer
        self.addCleanup(pad.close)
        for sample in (1, 16, 512, 32767, -32767, 0):
            pad.apply(remote_input.pad_values(dict(type='gamepad',buttons=0,axes=[0,0,sample,0],triggers=[0,0])))
            report = list(struct.iter_unpack('llHHi',os.read(reader,4096)))
            self.assertEqual(report,[(0,0,3,3,sample),(0,0,0,0,0)])

    def test_virtual_pad_neutralizes_stale_input_and_closes(self):
        pad = remote_input.VirtualPad()
        pad.deadline = remote_input.time.monotonic()+2
        with patch.object(remote_input.select,'select',return_value=([],[],[])), \
                patch.object(pad,'apply') as apply,patch.object(pad,'close') as close:
            messages = pad.messages(BytesIO(b'request\n'))
            self.assertEqual(next(messages),b'request\n')
            apply.assert_called_once_with(pad.neutral)
            messages.close()
            close.assert_called_once()

    def test_mouse_reports_require_unique_named_buttons(self):
        for held in (['left'],['right','middle'],[]):
            self.assertIsNone(remote_input.event_arguments(dict(type='buttons',held=held)))
        for held in (['left','left'],['extra'],[0],['0x40'],'left',[{}],None):
            with self.assertRaises(ValueError):
                remote_input.event_arguments(dict(type='buttons',held=held))

    def test_held_buttons_are_independent_and_release_on_eof(self):
        mouse = remote_input.MouseButtons('ydotool',{})
        pad = remote_input.VirtualPad()
        with patch.object(remote_input.subprocess,'run') as invoke:
            mouse.apply(['left'])
            mouse.apply(['left'])
            mouse.apply(['left','right'])
            mouse.apply(['right'])
            with tempfile.TemporaryFile() as eof:
                self.assertEqual(list(pad.messages(eof,mouse)),[])
            self.assertEqual([call.args[0][-1] for call in invoke.call_args_list],
                             ['0x40','0x41','0x80','0x81'])
            self.assertFalse(mouse.held)

    def test_mouse_expiration_does_not_cancel_a_live_pad(self):
        mouse = remote_input.MouseButtons('ydotool',{})
        pad = remote_input.VirtualPad()
        with patch.object(remote_input.subprocess,'run') as invoke:
            mouse.apply(['middle'])
            mouse.deadline = remote_input.time.monotonic()-1
            pad.deadline = remote_input.time.monotonic()+1
            with patch.object(remote_input.select,'select',return_value=([1],[],[])):
                reader = pad.messages(BytesIO(b'move\n'),mouse)
                self.assertEqual(next(reader),b'move\n')
                self.assertTrue(pad.deadline)
                self.assertEqual(invoke.call_args.args[0][-1],'0x82')
                reader.close()

    def test_event_schema_maps_only_bounded_pointer_scroll_mouse_and_keys(self):
        self.assertEqual(remote_input.event_arguments({'type':'move','dx':-12,'dy':24}),
                         ['mousemove','-x','-12','-y','24'])
        self.assertEqual(remote_input.event_arguments({'type':'scroll','delta':2}),
                         ['mousemove','--wheel','-x','0','-y','2'])
        self.assertEqual(remote_input.event_arguments({'type':'click','button':'right'}),
                         ['click','0xC1'])
        self.assertEqual(remote_input.event_arguments({'type':'key','keys':['LEFTCTRL','C']}),
                         ['key','29:1','46:1','46:0','29:0'])
        self.assertEqual(remote_input.event_arguments(
            {'type':'key','keys':['LEFTCTRL','LEFTALT','LEFTSHIFT','LEFTMETA','F12']}),
            ['key','29:1','56:1','42:1','125:1','88:1','88:0','125:0','42:0','56:0','29:0'])
        self.assertIsNone(remote_input.event_arguments({'type':'keepalive'}))

    def test_invalid_or_unbounded_events_are_rejected(self):
        for event in (
            {'type':'move','dx':181,'dy':0},
            {'type':'move','dx':True,'dy':0},
            {'type':'move','dx':0,'dy':0},
            {'type':'scroll','delta':6},
            {'type':'click','button':'forward'},
            {'type':'click','button':['left']},
            {'type':'key','keys':['LEFTCTRL','NOT_A_KEY']},
            {'type':'key','keys':['C','C']},
            {'type':'key','keys':['C'],'command':'id'},
            ['move',1,2],
        ):
            with self.subTest(event=event),self.assertRaises(ValueError):
                remote_input.event_arguments(event)

    def test_session_never_interprets_client_data_as_a_command(self):
        source=(json.dumps({'type':'key','keys':['LEFTCTRL','C']})+'\n'+
                json.dumps({'type':'move','dx':999999,'dy':0})+'\n').encode()
        output=StringIO()
        result=SimpleNamespace(returncode=0)
        with (patch.object(remote_input,'socket_available',return_value=True),
              patch.object(remote_input.shutil,'which',return_value='/usr/bin/ydotool'),
              patch.object(remote_input.sys,'stdin',SimpleNamespace(buffer=BytesIO(source))),
              patch.object(remote_input.subprocess,'run',return_value=result) as invoke,
              redirect_stdout(output)):
            self.assertEqual(remote_input._run_session(),0)
        self.assertEqual(output.getvalue().splitlines(),['{"ready":true}','{"ok":true}','{"ok":false}'])
        invoke.assert_called_once()
        args=invoke.call_args.args[0]
        self.assertEqual(args,['/usr/bin/ydotool','key','29:1','46:1','46:0','29:0'])
        self.assertNotIn('shell',invoke.call_args.kwargs)

    def test_install_status_requires_regular_owned_helper_and_live_socket(self):
        directory=Path(tempfile.mkdtemp())
        self.addCleanup(__import__('shutil').rmtree,directory)
        self.assertFalse(remote_input.available(directory))
        helper=directory/'remote-input'
        helper.write_text('helper',encoding='utf-8')
        with patch.object(remote_input,'socket_available',return_value=True):
            self.assertTrue(remote_input.available(directory))
            link=directory/'linked'
            link.symlink_to(helper)
            helper.unlink()
            link.rename(helper)
            self.assertFalse(remote_input.available(directory))

    def test_device_keyboard_sends_committed_utf8_through_stdin(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        helper = home/'.local/share/bazzite-companion-manager/bin/clipboard-ssh'
        helper.parent.mkdir(parents=True)
        helper.touch()
        event = {'type':'text','erase':2,'text':'Caffè 🍵'}
        source = (json.dumps(event,ensure_ascii=False)+'\n').encode()
        with (patch.object(Path,'home',return_value=home),
              patch.object(remote_input,'socket_available',return_value=True),
              patch.object(remote_input.shutil,'which',return_value='/usr/bin/ydotool'),
              patch.object(remote_input.sys,'stdin',SimpleNamespace(buffer=BytesIO(source))),
              patch.object(remote_input.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as invoke,
              redirect_stdout(StringIO())):
            self.assertEqual(remote_input._run_session(),0)
        self.assertEqual(invoke.call_args.args[0],[str(helper),'--live-edits'])
        self.assertEqual(json.loads(invoke.call_args.kwargs['input']),[{'erase':2,'text':'Caffè 🍵'}])


if __name__=='__main__':
    unittest.main()
