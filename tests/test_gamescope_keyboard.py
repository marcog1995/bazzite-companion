"""Game Mode literal text translation using real XKB layouts and a Wayland fixture."""
from array import array
import ctypes as c
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

TOOLKIT = Path(__file__).resolve().parents[1]/'sources/bcm-components/bcm-toolkit/bin'
sys.path.insert(0,str(TOOLKIT))
try:
    import clipboard_bridge as bridge
    import gamescope_keyboard as keyboard
finally:
    sys.path.remove(str(TOOLKIT))


class Rules(c.Structure):
    _fields_ = [(name,c.c_char_p) for name in ('rules','model','layout','variant','options')]


def keymap(layout,variant=''):
    xkb = c.CDLL('libxkbcommon.so.0')
    libc = c.CDLL(None)
    xkb.xkb_context_new.argtypes = [c.c_uint]
    xkb.xkb_context_new.restype = c.c_void_p
    xkb.xkb_keymap_new_from_names.argtypes = [c.c_void_p,c.POINTER(Rules),c.c_uint]
    xkb.xkb_keymap_new_from_names.restype = c.c_void_p
    xkb.xkb_keymap_get_as_string.argtypes = [c.c_void_p,c.c_uint]
    xkb.xkb_keymap_get_as_string.restype = c.c_void_p
    xkb.xkb_keymap_unref.argtypes = [c.c_void_p]
    xkb.xkb_context_unref.argtypes = [c.c_void_p]
    libc.free.argtypes = [c.c_void_p]
    context = xkb.xkb_context_new(0)
    rules = Rules(layout=layout.encode(),variant=variant.encode())
    mapping = xkb.xkb_keymap_new_from_names(context,c.byref(rules),0)
    assert mapping, layout
    data = xkb.xkb_keymap_get_as_string(mapping,1)
    try:
        return c.string_at(data)+b'\0'
    finally:
        libc.free(data)
        xkb.xkb_keymap_unref(mapping)
        xkb.xkb_context_unref(context)


class GamescopeKeyboardTests(unittest.TestCase):
    def test_literal_symbols_follow_italian_and_us_layouts(self):
        us = keyboard.layout_chords(keymap('us'))
        italian = keyboard.layout_chords(keymap('it'))
        self.assertEqual(us['?'],(42,53))
        self.assertEqual(italian['?'],(42,12))
        self.assertEqual(us['-'],(12,))
        self.assertEqual(italian['-'],(53,))
        self.assertIn(100,italian['€'])
        common = 'abcdefghijklmnopqrstuvwxyz ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789 ?!.,:;-_+=*/ @#%&()[]{}<> "\'\\'
        for text,chords in [(common,us),(common+' € àèéìòù',italian)]:
            pressed = []
            for event in keyboard.text_events(text,chords):
                key,direction = map(int,event.split(':'))
                if direction:
                    self.assertNotIn(key,pressed)
                    pressed.append(key)
                else:
                    self.assertEqual(pressed.pop(),key)
            self.assertFalse(pressed)
        self.assertEqual(keyboard.text_events('??',italian),['42:1','12:1','12:0','42:0']*2)

    def test_ambiguous_group_and_unsupported_unicode_are_rejected(self):
        with self.assertRaises(keyboard.TextUnavailable):
            keyboard.text_events('?',keyboard.layout_chords(keymap('us,it')))
        with self.assertRaises(keyboard.TextUnavailable):
            keyboard.text_events('😀',keyboard.layout_chords(keymap('it')))

    def test_game_text_and_edit_keys_use_the_layout_while_kde_keeps_utf8(self):
        text = '?!Ààèéìòù €'.encode()
        # The portable launcher loads toolkit scripts from their shared bin directory.
        with patch.dict(sys.modules,{'gamescope_keyboard':keyboard}), \
                patch.object(keyboard,'insert_edits',return_value=False), \
                patch.object(bridge,'mode',return_value='game'), \
                patch.object(keyboard,'seat_keymap',return_value=keymap('it')), \
                patch.object(bridge,'ydo') as keys:
            bridge.insert_live_edits([(2,b'??\t','Enter'),(0,b'','Delete')])
            self.assertEqual(keys.call_args.args,
                ('key','--key-delay','0','14:1','14:0','14:1','14:0',
                 '42:1','12:1','12:0','42:0','42:1','12:1','12:0','42:0',
                 '15:1','15:0','28:1','28:0','111:1','111:0'))
            keys.reset_mock()
            with self.assertRaises(keyboard.TextUnavailable):
                bridge.insert_live_edits([(2,'😀'.encode(),None)])
            keys.assert_not_called()
        with patch.object(bridge,'mode',return_value='plasma'), \
                patch.object(bridge,'plasma_typing_environment',return_value=None), \
                patch.object(bridge,'write_plasma_clipboard') as copy, \
                patch.object(bridge,'ydo') as keys:
            bridge.insert_live_edits([(0,text,None)])
            copy.assert_called_once_with(text)
            keys.assert_called_once_with('key','29:1','47:1','47:0','29:0')

    def test_plasma_sensitive_clipboard_blocks_replacement_before_deletion(self):
        with patch.object(bridge,'mode',return_value='plasma'), \
                patch.object(bridge,'plasma_typing_environment',return_value={'WAYLAND_DISPLAY':'fixture'}), \
                patch.object(bridge,'sensitive_selection',return_value=True), \
                patch.object(bridge,'paste_live_text') as paste, patch.object(bridge,'ydo') as keys:
            with self.assertRaises(RuntimeError):
                bridge.insert_live_edits([(1,b'a',None)])
            paste.assert_not_called()
            keys.assert_not_called()
            bridge.insert_live_edits([(0,b'','Enter')])
            keys.assert_called_once_with('key','28:1','28:0')

    def test_plasma_live_paste_timeout_releases_owner_without_replay(self):
        with patch.object(bridge.subprocess,'Popen') as launch, \
                patch.object(bridge,'sensitive_selection',return_value=True), \
                patch.object(bridge,'ydo') as keys:
            owner=launch.return_value.__enter__.return_value
            owner.poll.return_value=None
            owner.stderr = iter([b'zwlr_data_control_source_v1#7.send("x-kde-passwordManagerHint", fd 5)'])
            with self.assertRaisesRegex(RuntimeError,'not observed'):
                bridge.paste_live_text(b'a',{})
            owner.kill.assert_called_once()
            keys.assert_called_once_with('key','29:1','47:1','47:0','29:0')
            launch.assert_called_once()

    def test_plasma_live_paste_tracks_only_last_text_read(self):
        requests = []
        trace = [b'zwlr_data_control_source_v1#7.send("text/plain", fd 5)',
                 b'zwlr_data_control_source_v1#7.send("UTF8_STRING", fd 6)',
                 b'zwlr_data_control_source_v1#7.send("x-kde-passwordManagerHint", fd 7)']
        with patch.object(bridge.time,'monotonic',side_effect=[.020,.054]):
            bridge.watch_text_requests(trace,requests)
        self.assertEqual(requests,[.054])
        owner = Mock()
        owner.poll.return_value = None
        with patch.object(bridge.time,'monotonic',side_effect=[.056,.056,.060]), \
                patch.object(bridge.time,'sleep') as sleep:
            bridge.wait_for_text_reads(owner,requests)
            sleep.assert_called_once_with(.001)
        with patch.object(bridge.time,'monotonic',return_value=.070), \
                patch.object(bridge.time,'sleep') as sleep:
            bridge.wait_for_text_reads(owner,requests)
            sleep.assert_not_called()
            owner.poll.return_value=0
            with self.assertRaisesRegex(RuntimeError,'expired'):
                bridge.wait_for_text_reads(owner,requests)

    def test_clipboard_text_and_live_text_use_the_same_game_layout(self):
        phrase = '?!-_ @#€ àèéìòù'.encode()
        with patch.dict(sys.modules,{'gamescope_keyboard':keyboard}), \
                patch.object(keyboard,'insert_edits',return_value=False), \
                patch.object(bridge,'mode',return_value='game'), \
                patch.object(bridge,'game_chords',return_value=keyboard.layout_chords(keymap('it'))), \
                patch.object(bridge,'ydo') as keys:
            bridge.insert_text(phrase)
            clipboard_call = keys.call_args
            keys.reset_mock()
            bridge.insert_live_edits([(0,phrase,None)])
            self.assertEqual(keys.call_args,clipboard_call)
            keys.reset_mock()
            with self.assertRaises(keyboard.TextUnavailable):
                bridge.insert_text(b'?'*640+'😀'.encode())
            keys.assert_not_called()

    def test_multiple_groups_and_variants(self):
        combined = keymap('us,it')
        for index,layout in enumerate(('us','it')):
            active = keyboard.layout_chords(combined,index)
            expected = keyboard.layout_chords(keymap(layout))
            for char in '?-!':
                self.assertEqual(active[char],expected[char])
        for layout in ['us','gb','de','fr','it','es','ru','gr']:
            with self.subTest(layout=layout):
                chords = keyboard.layout_chords(keymap(layout))
                self.assertIn(' ',chords)
                self.assertIn('1',chords)
                self.assertIn('?',chords)
        self.assertNotEqual(keyboard.layout_chords(keymap('us','dvorak'))['q'],
                            keyboard.layout_chords(keymap('us'))['q'])

    def test_game_text_uses_compositor_and_never_replays_a_failed_commit(self):
        edits = [(1,'àé€ 日本語'.encode(),'Delete')]
        with patch.dict(sys.modules,{'gamescope_keyboard':keyboard}), \
                patch.object(bridge,'mode',return_value='game'), \
                patch.object(bridge,'session_environment',return_value={}), \
                patch.object(keyboard,'compositor') as connection, \
                patch.object(keyboard,'commit_text',return_value=True) as commit, \
                patch.object(bridge,'ydo') as keys:
            bridge.insert_live_edits(edits)
            commit.assert_called_once_with(connection.return_value.__enter__.return_value,edits)
            commit.side_effect = keyboard.TextUnavailable('closed')
            with self.assertRaises(keyboard.TextUnavailable):
                bridge.insert_live_edits(edits)
            keys.assert_not_called()

    def test_single_ascii_on_multiple_groups_requires_focused_mapping(self):
        with patch.object(keyboard,'seat_keymap',return_value=keymap('us,it')), \
                patch.object(keyboard,'compositor') as connect:
            self.assertFalse(keyboard.insert_edits([(0,b'?',None)]))
            connect.assert_not_called()

    def test_long_paste_is_planned_before_the_first_edit(self):
        with patch.object(keyboard,'compositor') as connect:
            self.assertFalse(keyboard.insert_edits([(1,b'word\n'*80,None)]))
            self.assertFalse(keyboard.insert_edits([(0,b'x'*32768,None)],max_commits=400))
            connect.assert_not_called()

    def test_wayland_keymap_is_read_from_the_seat_descriptor(self):
        data = keymap('it')
        server,client = socket.socketpair()
        with server,client,tempfile.TemporaryFile() as mapfile:
            mapfile.write(data)
            mapfile.flush()

            def peer():
                server.recv(64)
                server.sendall(keyboard.message(2,0,struct.pack('=II',10,8)+b'wl_seat\0'+struct.pack('=I',1)))
                server.recv(64)
                server.sendall(keyboard.message(3,0,struct.pack('=I',2)))
                server.recv(64)
                server.sendmsg([keyboard.message(4,0,struct.pack('=II',1,len(data)))],
                               [(socket.SOL_SOCKET,socket.SCM_RIGHTS,array('i',[mapfile.fileno()]))])

            worker = threading.Thread(target=peer,daemon=True)
            worker.start()
            self.assertEqual(keyboard.read_keymap(client),data)
            worker.join(timeout=1)
            self.assertFalse(worker.is_alive())
