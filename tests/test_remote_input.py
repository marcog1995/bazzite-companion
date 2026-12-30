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
from unittest.mock import Mock, patch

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
        import bcm_paths
        import remote_streaming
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

    def test_virtual_pad_descriptor_sets_zero_fuzz_and_flat_on_analog_axes(self):
        raw = remote_input.VirtualPad.descriptor()
        self.assertEqual(len(raw), struct.calcsize('80sHHHHI256i'))
        fields = struct.unpack('80sHHHHI256i', raw)
        limits = fields[6:]
        for code in (0, 1, 3, 4):  # ABS_X, ABS_Y, ABS_RX, ABS_RY
            with self.subTest(axis=code):
                self.assertEqual(limits[code], 32767)       # absmax
                self.assertEqual(limits[64 + code], -32767) # absmin
                self.assertEqual(limits[128 + code], 0)     # absfuzz
                self.assertEqual(limits[192 + code], 0)     # absflat

    def test_gamescope_overlay_routes_navigation_and_releases_transitions(self):
        pad = Mock(fd=5,neutral=remote_input.VirtualPad.neutral)
        keys = Mock(neutral=frozenset())
        router = remote_input.GamepadRouting(pad,keys)
        router.next_probe = float('inf')
        router.report(dict(remote_input.NEUTRAL_REPORT,buttons=1,axes=[22000,0,0,0]))
        gameplay = pad.apply.call_args.args[0]
        self.assertNotEqual(gameplay,pad.neutral)
        router.set_menu(True)
        pad.apply.assert_called_with(pad.neutral)
        pad.apply.reset_mock()
        # A and the stick carried from the game must be released first.
        router.report(dict(remote_input.NEUTRAL_REPORT,buttons=1,axes=[22000,0,0,0]))
        keys.apply.assert_called_with(set())
        router.report(remote_input.NEUTRAL_REPORT)
        router.report(dict(remote_input.NEUTRAL_REPORT,buttons=(1<<12)|1,axes=[0,0,22000,0]))
        keys.apply.assert_called_with({remote_input.KEYS[k] for k in ('UP','ENTER','RIGHT')})
        router.report(dict(remote_input.NEUTRAL_REPORT,buttons=1<<16))
        keys.chord.assert_called_with(remote_input.KEYS['LEFTCTRL'],remote_input.KEYS['1'])
        pad.apply.assert_not_called()
        router.set_menu(False)
        keys.apply.assert_called_with(keys.neutral)
        router.report(dict(remote_input.NEUTRAL_REPORT,buttons=(1<<16)|2))
        pad.apply.assert_called_with(remote_input.pad_values(dict(remote_input.NEUTRAL_REPORT,buttons=2)))
        router.report(remote_input.NEUTRAL_REPORT)
        router.report(dict(remote_input.NEUTRAL_REPORT,buttons=1<<16))
        pad.apply.assert_called_with(remote_input.pad_values(dict(remote_input.NEUTRAL_REPORT,buttons=1<<16)))

    def test_focus_property_events_distinguish_steam_overlay_and_game(self):
        pad = Mock(fd=5,neutral=remote_input.VirtualPad.neutral)
        keys = Mock(neutral=frozenset())
        router = remote_input.GamepadRouting(pad,keys)
        router.focus_stream = Mock()
        with patch.object(remote_input.os,'read',side_effect=[
                b'GAMESCOPE_FOCUSED_APP(CARDINAL) = 42\nGAMESCOPE_FOCUSED_APP_GFX(CARDINAL) = 42\n',
                b'GAMESCOPE_FOCUSED_APP(CARDINAL) = 769\n',
                b'GAMESCOPE_FOCUSED_APP(CARDINAL) = 42\n',
                b'GAMESCOPE_FOCUSED_APP(CARDINAL) = 769\nGAMESCOPE_FOCUSED_APP_GFX(CARDINAL) = 769\n',
                b'GAMESCOPE_FOCUSABLE_APPS(CARDINAL) = 769, 42\n']):
            for expected in (False,True,False,False,True):
                router.read_focus()
                self.assertEqual(router.menu,expected)

    def test_menu_keys_release_held_navigation(self):
        keys=remote_input.MenuKeys('ydotool',{})
        with patch.object(keys,'send') as send:
            keys.apply({103,28})
            send.assert_called_with(['28:1','103:1'])
            self.assertIsNotNone(keys.deadline)
            keys.apply(keys.neutral)
            send.assert_called_with(['28:0','103:0'])
            self.assertIsNone(keys.deadline)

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

    def test_active_mouse_replaced_before_eof(self):
        pad = remote_input.VirtualPad()
        mouse = remote_input.VirtualPointer()
        with patch.object(remote_input.subprocess,'run') as invoke:
            reader = pad.messages(BytesIO(b'move\n'),lambda:mouse)
            next(reader)
            mouse = remote_input.MouseButtons('ydotool',{})
            mouse.apply(['left'])
            reader.close()
            self.assertFalse(mouse.held)
            self.assertEqual(invoke.call_args.args[0][-1],'0x80')

    def test_mouse_expiration_does_not_cancel_a_live_pad(self):
        mouse = remote_input.MouseButtons('ydotool',{})
        pad = remote_input.VirtualPad()
        with patch.object(remote_input.subprocess,'run') as invoke:
            mouse.apply(['middle'])
            mouse.deadline = remote_input.time.monotonic()-1
            pad.deadline = remote_input.time.monotonic()+1
            source=BytesIO(b'move\n')
            with patch.object(remote_input.select,'select',return_value=([source],[],[])):
                reader = pad.messages(source,mouse)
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

    def test_kde_cursor_visibility_wayland_ownership_and_gamescope(self):
        calls = []
        def runner(argv, **_kwargs):
            method = argv[6]
            calls.append((method, *argv[7:]))
            if method == 'GetNameOwner':
                return SimpleNamespace(returncode=0,stdout='s ":1.19"',stderr='')
            if method == 'isEffectSupported':
                return SimpleNamespace(returncode=0, stdout='b true\n', stderr='')
            if method == 'isEffectLoaded':
                return SimpleNamespace(returncode=0, stdout='b false\n', stderr='')
            if method == 'loadEffect':
                return SimpleNamespace(returncode=0, stdout='b true\n', stderr='')
            return SimpleNamespace(returncode=0, stdout='', stderr='')

        with patch.object(remote_input.shutil, 'which', return_value='/usr/bin/busctl'):
            vis = remote_input.KdeCursorVisibility(session_kind=lambda: 'wayland', runner=runner)
            self.assertTrue(vis.hide())
            self.assertTrue(vis.status()['owned'])
            self.assertTrue(vis.restore())
            self.assertFalse(vis.status()['owned'])
            self.assertEqual(
                calls,
                [
                    ('isEffectSupported', 's', 'hidecursor'),
                    ('GetNameOwner','s','org.kde.KWin'),
                    ('isEffectLoaded', 's', 'hidecursor'),
                    ('loadEffect', 's', 'hidecursor'),
                    ('unloadEffect', 's', 'hidecursor'),
                ],
            )
            game_vis = remote_input.KdeCursorVisibility(session_kind=lambda: 'game', runner=runner)
            self.assertFalse(game_vis.hide())
            self.assertFalse(game_vis.status()['supported'])
            self.assertIn('Gamescope', game_vis.status()['reason'])

    def test_cursor_handoff_on_pointer_session_change_pad_close_and_eof(self):
        pad = dict(type='gamepad',buttons=1,axes=[0]*4,triggers=[0,0])
        events = [pad,dict(type='move',dx=1,dy=2),pad,dict(type='gamepad-session'),
                  pad,dict(type='gamepad-close'),pad]
        source = b''.join((json.dumps(event)+'\n').encode() for event in events)
        with (patch.object(remote_input,'socket_available',return_value=True),
              patch.object(remote_input,'pad_available',return_value=False),
              patch.object(remote_input.shutil,'which',return_value='/usr/bin/ydotool'),
              patch.object(remote_input.VirtualPad,'messages',return_value=source.splitlines(True)),
              patch.object(remote_input,'GamepadRouting',return_value=Mock(menu=False)),
              patch.object(remote_input,'KdeCursorVisibility') as cursor,
              patch.object(remote_input.subprocess,'run',return_value=SimpleNamespace(returncode=0)),
              redirect_stdout(StringIO())):
            self.assertEqual(remote_input._run_session(),0)
        self.assertEqual([c[0] for c in cursor.return_value.method_calls],['hide','restore']*3+['hide','close'])

    def test_cursor_restore_retains_ownership_and_bounds_retries(self):
        for failures in (1,10):
            with self.subTest(failures=failures), patch.object(remote_input.shutil,'which',return_value='busctl'):
                attempts = []
                def runner(argv, **kwargs):
                    method = argv[6]
                    if method == 'unloadEffect':
                        attempts.append(argv[3])
                        if len(attempts)<=failures:
                            raise OSError
                    reply = {'GetNameOwner':'s ":1.19"','isEffectLoaded':'b false','unloadEffect':''}
                    return SimpleNamespace(returncode=0,stdout=reply.get(method,'b true'))
                kind = 'wayland'
                vis = remote_input.KdeCursorVisibility(session_kind=lambda:kind,runner=runner)
                self.assertTrue(vis.hide())
                self.assertFalse(vis.restore())
                kind = 'game'
                self.assertFalse(vis.hide())
                self.assertTrue(vis.status()['owned'])
                for _ in range(50):
                    vis.restore()
                vis.close()
                self.assertEqual(attempts,[':1.19'] * (2 if failures==1 else 3))
                self.assertEqual(vis.status()['owned'],failures>1)

    def test_cursor_explicit_recovery_after_exhaustion(self):
        for recovery in ('restore','close'):
            with self.subTest(recovery=recovery), patch.object(remote_input.shutil,'which',return_value='busctl'):
                attempts = []
                def runner(argv, **kwargs):
                    method = argv[6]
                    if method == 'unloadEffect':
                        attempts.append(argv[3])
                        if len(attempts) <= 3:
                            raise OSError
                    replies = {'GetNameOwner':'s ":1.19"','isEffectLoaded':'b false','unloadEffect':''}
                    return SimpleNamespace(returncode=0,stdout=replies.get(method,'b true'))
                vis = remote_input.KdeCursorVisibility(session_kind=lambda:'wayland',runner=runner)
                self.assertTrue(vis.hide())
                self.assertFalse(vis.restore())
                vis._retry.join()
                self.assertTrue(vis.status()['owned'])
                for _ in range(50):
                    vis.restore(explicit=False)
                self.assertEqual(len(attempts),3)
                getattr(vis,recovery)()
                self.assertFalse(vis.status()['owned'])
                self.assertEqual(attempts,[':1.19']*4)

    def test_kde_cursor_visibility_leaves_user_loaded_effect(self):
        calls = []
        def runner(argv, **_kwargs):
            method = argv[6]
            calls.append(method)
            if method == 'GetNameOwner':
                return SimpleNamespace(returncode=0,stdout='s ":1.19"',stderr='')
            if method == 'isEffectSupported':
                return SimpleNamespace(returncode=0, stdout='b true\n', stderr='')
            if method == 'isEffectLoaded':
                return SimpleNamespace(returncode=0, stdout='b true\n', stderr='')
            return SimpleNamespace(returncode=0, stdout='', stderr='')

        with patch.object(remote_input.shutil, 'which', return_value='/usr/bin/busctl'):
            vis = remote_input.KdeCursorVisibility(session_kind=lambda: 'wayland', runner=runner)
            self.assertTrue(vis.hide())
            self.assertFalse(vis.restore())
            self.assertNotIn('loadEffect', calls)
            self.assertNotIn('unloadEffect', calls)

    def test_virtual_pointer_emits_low_latency_uinput_move_scroll_and_buttons(self):
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        pointer = remote_input.VirtualPointer()
        pointer.fd = writer
        pointer.move(-12, 24)
        move_events = [ev[2:] for ev in struct.iter_unpack('llHHi', os.read(reader, 4096))]
        self.assertEqual(move_events, [(2, 0, -12), (2, 1, 24), (0, 0, 0)])
        pointer.scroll(2, -1)
        scroll_events = [ev[2:] for ev in struct.iter_unpack('llHHi', os.read(reader, 4096))]
        self.assertEqual(scroll_events, [(2, 8, 2), (2, 6, -1), (0, 0, 0)])
        pointer.apply(['left'])
        down_events = [ev[2:] for ev in struct.iter_unpack('llHHi', os.read(reader, 4096))]
        self.assertEqual(down_events, [(1, 0x110, 1), (0, 0, 0)])
        self.assertEqual(pointer.held, {'left'})
        pointer.close()
        self.assertEqual(pointer.held, set())
        self.assertIsNone(pointer.fd)


if __name__=='__main__':
    unittest.main()
