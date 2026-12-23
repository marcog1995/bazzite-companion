"""MPRIS fixtures on a private session bus. No desktop player receives test commands."""
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'sources'))
import remote_media as media


class MediaTests(unittest.TestCase):
    def test_volume_units_depend_on_player_contract(self):
        for reading in (0, 1, 42, 100):
            self.assertEqual(media.application_volume(reading,'org.kde.haruna'),reading/100)
        self.assertEqual(media.application_volume(1.42,'other'),1.42)
        self.assertEqual(media.application_volume(.42,''),.42)

    def test_shared_output_without_players(self):
        from unittest.mock import Mock
        audio = Mock(return_value={'volume':.36, 'muted':False})
        monitor = media.Media(None, audio)
        monitor.bus = object()
        monitor.watch_output = Mock()
        monitor.scan = Mock(side_effect=AssertionError('Unexpected player scan'))
        def read():
            state = monitor.snapshot(players=False, volume=True)
            self.assertEqual(state['players'], [])
            return state['systemVolume']
        self.assertEqual(read(), read())
        audio.assert_called_once_with()
        monitor.command({'action':'SystemVolume', 'value':.48})
        audio.assert_called_with('SystemVolume', .48)
        audio.return_value = {'volume':.48, 'muted':False}
        self.assertEqual(read()['volume'], .48)
        monitor.command({'action':'SystemMute'})
        audio.assert_called_with('SystemMute', None)
        audio.return_value = {'volume':.48, 'muted':True}
        self.assertTrue(read()['muted'])
        with self.assertRaises(ValueError):
            monitor.command({'action':'SystemMute', 'id':'stale'})

    def test_metadata_and_controls(self):
        props = dict(PlaybackStatus='Playing', CanControl=True, CanPause=False, CanGoNext=True,
                     CanSeek=False, Volume=0.8, Position=1000000,
                     Metadata={'mpris:length':3000000,'xesam:title':'file:///home/user/private',
                               'mpris:artUrl':'file:///etc/passwd','xesam:artist':['A','B']})
        row = media.describe(':1.1','Test',props,False)
        self.assertEqual(row['actions'],['Next'])
        self.assertEqual((row['position'],row['duration'],row['artist']),(1,3,'A, B'))
        self.assertFalse(row['title'] or row['art'])
        self.assertNotIn('volume',row)
        for url in ('http://localhost/a','https://i.scdn.co@localhost/image/abc',
                    'data:image/svg+xml;base64,YQ==','data:image/png;base64,QQ=='):
            self.assertIsNone(media.artwork(url))
        self.assertTrue(media.artwork('data:image/png;base64,iVBORw0KGgo='))
        for status in ('Paused','Stopped'):
            props['PlaybackStatus']=status
            self.assertIsNone(media.describe(':1.1','Test',props,True))

    @unittest.skipUnless(shutil.which('dbus-run-session'), 'Private D-Bus unavailable')
    def test_private_session(self):
        try:
            from gi.repository import Gio  # noqa: F401
        except ImportError:
            self.skipTest('Gio unavailable')
        subprocess.run(['dbus-run-session','--',sys.executable,'-B',__file__],timeout=18,check=True)


def exercise():
    from gi.repository import Gio, GLib
    variant=GLib.Variant
    interface=Gio.DBusNodeInfo.new_for_xml('''<node>
      <interface name="org.mpris.MediaPlayer2"><property name="Identity" type="s" access="read"/></interface>
      <interface name="org.mpris.MediaPlayer2.Player">
      <method name="Play"/><method name="Pause"/><method name="Next"/>
      <method name="Seek"><arg type="x"/></method>
      <method name="SetPosition"><arg type="o"/><arg type="x"/></method>
      <property name="Metadata" type="a{sv}" access="read"/>
      <property name="PlaybackStatus" type="s" access="read"/>
      <property name="CanControl" type="b" access="read"/>
      <property name="CanPause" type="b" access="read"/>
      <property name="CanPlay" type="b" access="read"/>
      <property name="CanGoNext" type="b" access="read"/>
      <property name="CanSeek" type="b" access="read"/>
      <property name="Position" type="x" access="read"/>
      <property name="Volume" type="d" access="readwrite"/>
      </interface></node>''')
    loop=GLib.MainLoop()
    thread=threading.Thread(target=loop.run,daemon=True)
    thread.start()
    monitor=media.Media(None)
    monitor.start()

    def player(name):
        connection=Gio.DBusConnection.new_for_address_sync(
            Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION,None),
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
            None,None)
        values={'Identity':variant('s',name),'Volume':variant('d',.7),
                'Position':variant('x',1000000),'PlaybackStatus':variant('s','Playing'),
                'Metadata':variant('a{sv}',{'mpris:trackid':variant('o','/track'),
                    'xesam:title':variant('s','One'),'mpris:length':variant('x',60000000)})}

        def change(key,value):
            values[key]=value
            connection.emit_signal(None,media.PATH,media.PROPS,'PropertiesChanged',
                                   variant('(sa{sv}as)',(media.PLAYER,{key:value},[])))
            return True

        def method(bus,sender,path,iface,action,args,invocation):
            if action=='Next':
                change('Metadata',variant('a{sv}',{'xesam:title':variant('s','Two')}))
            elif action=='SetPosition' and name=='Second':
                invocation.return_dbus_error(media.DBUS+'.Error.NotSupported','Relative seek only')
                return
            elif action=='Seek':
                change('Position',variant('x',values['Position'].unpack()+args.unpack()[0]))
            elif action=='SetPosition':
                change('Position',variant('x',args.unpack()[1]))
            else:
                change('PlaybackStatus',variant('s','Paused' if action=='Pause' else 'Playing'))
            invocation.return_value(None)

        for info in interface.interfaces:
            connection.register_object(media.PATH,info,method,
                lambda *args:values.get(args[-1],variant('b',True)),lambda *args:change(*args[-2:]))
        connection.call_sync(media.DBUS,'/org/freedesktop/DBus',media.DBUS,'RequestName',
            variant('(su)',(media.PREFIX+name,0)),None,Gio.DBusCallFlags.NONE,1000,None)
        return connection

    def wait(count, predicate=lambda rows: True):
        for _ in range(100):
            rows=monitor.snapshot()['players']
            if len(rows)==count and predicate(rows):
                return rows
            time.sleep(.025)
        raise AssertionError(rows)

    first=player('First')
    row,=wait(1)
    second=player('Second')
    wait(2)
    def send(action,value=None):
        monitor.command(dict(id=row['id'],token=row['token'],action=action,value=value))
    send('Pause')
    rows=wait(2,lambda rows:rows[1]['status']=='Paused')
    assert rows[0]['app']=='Second'
    send('Play')
    wait(2,lambda rows:rows[0]['app']=='First')
    send('Seek',15)
    with unittest.TestCase().assertRaises(ValueError):
        send('SystemVolume',.4)
    send('Volume',0)
    rows=wait(2,lambda rows:rows[0]['volume']==0 and rows[0]['position']==15)
    assert rows[1]['volume']==.7
    other = rows[1]
    monitor.command(dict(id=other['id'],token=other['token'],action='Seek',value=12))
    wait(2,lambda rows:rows[1]['position']==12 and rows[0]['position']==15)
    for invalid in (-1, 2, 10**400, True, float('nan'), '0.5'):
        with unittest.TestCase().assertRaises(ValueError):
            send('Volume', invalid)
    send('Volume',.3)
    send('Next')
    wait(2,lambda rows:rows[0]['title']=='Two')
    with unittest.TestCase().assertRaises(ValueError):
        send('Pause')
    first.close_sync()
    wait(1)
    second.close_sync()
    wait(0)
    worker=monitor.thread
    monitor.close()
    worker.join(2)
    assert not worker.is_alive()
    loop.quit()


if __name__=='__main__':
    exercise()
