"""Simulate controller wake configuration without using real devices or sudo."""

import json
import importlib.util
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sources'))
from build_release import build_pyz, current_version
import manager_fixture
import host_dependencies
import release_manager
import reset_tool
import selective_uninstall
import wake_on_controller as wake


def unavailable_deployment():
    empty = host_dependencies._empty_deployment_info()
    return {'available': False, 'staged': False, 'booted': empty, 'next': empty}


class FakeHost(wake.Host):
    def __init__(self, base):
        super().__init__(base/'sys', base/'rules', base/'system-state')
        self.rules.mkdir()
        self.objects = {}
        self.inputs = set()
        self.ports = {}
        self.writes = []
        self.reloads = 0
        self.deny_bluetooth = False
        self.deny_usb = False
        self.ignore_bluetooth = False
        self.put(self.sysfs/'power/state', 'freeze mem disk')
        self.put(self.sysfs/'power/mem_sleep', '[s2idle] deep')
        self.pci = self.sysfs/'devices/platform/pci0'
        self.put(self.pci/'power/wakeup', 'enabled')
        self.link(self.pci/'subsystem', self.sysfs/'bus/pci')

    @staticmethod
    def put(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value + '\n', encoding='utf-8')

    @staticmethod
    def link(link, path):
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(path)

    def dbus(self, operation, service, path, interface, *rest, elevated=False):
        assert service == wake.BLUEZ
        if operation == 'call':
            assert rest == ('GetManagedObjects',)
            sigs = {bool: 'b', str: 's', int: 'u', list: 'as'}
            data = {obj: {name: {key: {'type': sigs[type(value)], 'data': value}
                                 for key, value in values.items()}
                          for name, values in interfaces.items()}
                    for obj, interfaces in self.objects.items()}
            return json.dumps({'type': 'a{oa{sa{sv}}}', 'data': [data]})
        assert interface == wake.DEVICE and rest[0] == 'WakeAllowed'
        props = self.objects[path][interface]
        if operation == 'get-property':
            return json.dumps({'type': 'b', 'data': props['WakeAllowed']})
        assert rest[1] == 'b'
        if self.deny_bluetooth and not elevated:
            raise wake.PermissionNeeded('Access denied')
        value = rest[2] == 'true'
        self.writes.append((path, value))
        if not self.ignore_bluetooth:
            props['WakeAllowed'] = value
        return ''

    def gamepad_inputs(self):
        return self.inputs

    def usb_identity(self, path, *, property_name=None):
        return self.ports.get(path)

    def reload_rules(self):
        self.reloads += 1

    def set_usb(self, path, identity, value):
        if self.deny_usb:
            raise PermissionError('sysfs write denied')
        super().set_usb(path, identity, value)
        self.writes.append((path, value))

    def usb(self, port, *, value='disabled', name='Example USB device', hub=None,
            vendor='1234', product='5678', serial=''):
        path = (hub or self.pci/'usb1')/f'1-{port}'
        self.put(path/'uevent', 'DEVTYPE=usb_device')
        self.put(path/'idVendor', vendor)
        self.put(path/'idProduct', product)
        self.put(path/'product', name)
        if serial:
            self.put(path/'serial', serial)
        if value is not None:
            self.put(path/'power/wakeup', value)
        self.ports[path] = ('ID_PATH', f'pci-test-usb-0:{port}', vendor, product, serial)
        self.link(self.sysfs/'bus/usb/devices'/path.name, path)
        return path

    def input(self, usb, number, name, bus='0003', uniq=''):
        path = usb/'input'/f'input{number}'
        self.put(path/'name', name)
        self.put(path/'id/bustype', bus)
        self.put(path/'uniq', uniq)
        self.inputs.add(path)
        return path

    def adapter(self, index, transport, *, powered=True):
        name = f'hci{index}'
        path = f'/org/bluez/{name}'
        self.objects[path] = {wake.ADAPTER: {'Address': f'02:00:00:00:00:{index:02X}', 'Powered': powered}}
        self.link(self.sysfs/'class/bluetooth'/name/'device', transport)
        return path

    def bluetooth(self, adapter, number, *, appearance=0x03C4, allowed=False, connected=False, paired=True):
        address = f'02:00:00:00:01:{number:02X}'
        path = adapter + '/dev_' + address.replace(':', '_')
        props = {'Adapter': adapter, 'Appearance': appearance, 'Alias': f'Bluetooth device {number}',
                 'Address': address, 'Connected': connected, 'Paired': paired}
        if allowed is not None:
            props['WakeAllowed'] = allowed
        self.objects[path] = {wake.DEVICE: props}
        return path


class WakeTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.base/'home'
        self.host = FakeHost(self.base)
        self.uid = os.getuid()
        self.enterContext(patch.dict(wake.OBSERVED, clear=True))
        self.enterContext(patch.object(wake, 'native_dependencies', return_value={
            'systemd': True, 'D-Bus': True, 'udev': True, 'BlueZ': True, 'bluetoothctl': True, 'sysfs': True,
        }))
        self.enterContext(patch.object(host_dependencies, 'deployment_snapshot',
                                       return_value=unavailable_deployment()))

    def rows(self):
        return wake.inventory(self.host, self.home, uid=self.uid)['devices']

    def adapter_rows(self):
        return wake.inventory(self.host, self.home, uid=self.uid)['adapters']

    def row(self, connection):
        return next(device for device in self.rows() if device['connection'] == connection)

    def bt_pair(self, **kwargs):
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        path = self.host.bluetooth(adapter, 1, **kwargs)
        return path, self.row('Bluetooth')['id']

    def usb_pad(self, **kwargs):
        path = self.host.usb(3, **kwargs)
        self.host.input(path, 3, 'USB gamepad')
        return path, self.row('USB')['id']

    def test_generic_and_unclassified_devices_are_disabled_in_controller_wake(self):
        unknown, key = self.bt_pair(appearance=0, allowed=True)
        adapter = self.host.objects[unknown][wake.DEVICE]['Adapter']
        keyboard = self.host.bluetooth(adapter, 2, appearance=0x03C1, allowed=True)
        rows = {row['classification']: row for row in self.rows()}
        for device_class in (wake.GENERIC, wake.UNCLASSIFIED):
            row = rows[device_class]
            self.assertEqual(row['state'], 'Disabled')
            self.assertFalse(row['enabled'])
            self.assertFalse(row['gameModeEnabled'])
            self.assertFalse(row['canToggle'])
        self.assertTrue(self.host.bluez_value(unknown))
        self.assertTrue(self.host.bluez_value(keyboard))
        with wake.edit_wake_monitor(self.home) as state:
            state['classifications'] = {key: {'classification': wake.CONTROLLER}}
        row = next(row for row in self.rows() if row['id'] == key)
        self.assertEqual(row['state'], 'Enabled')
        self.assertTrue(row['gameModeEnabled'])
        self.assertTrue(row['canToggle'])

    def test_classifying_a_device_as_controller_does_not_enable_wake(self):
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        path = self.host.bluetooth(adapter, 1, appearance=0, allowed=False)
        row = self.row('Bluetooth')
        self.assertEqual(row['classification'], wake.UNCLASSIFIED)
        self.assertFalse(row['enabled'])
        self.assertFalse(self.host.bluez_value(path))
        with wake.edit_wake_monitor(self.home) as state:
            state['classifications'] = {row['id']: {'classification': wake.CONTROLLER}}
        row = self.row('Bluetooth')
        self.assertEqual(row['classification'], wake.CONTROLLER)
        self.assertTrue(row['manualClassification'])
        self.assertFalse(row['enabled'])
        self.assertEqual(row['state'], 'Disabled')
        self.assertIsNone(row['wakeDesired'])
        self.assertFalse(self.host.bluez_value(path))
        self.assertFalse(wake.switch_on_wake_path(self.home).exists())

    def test_manual_usb_receiver_classification_gates_the_device_counter(self):
        receiver = self.host.usb(4,value='enabled',name='Wireless adapter')
        self.host.put(receiver/'bDeviceClass','00')
        self.host.put(receiver/'1-4:1.0/bInterfaceClass','ff')
        row = self.row('USB')
        self.assertEqual(row['classification'],wake.UNCLASSIFIED)
        self.assertFalse(wake.eligible_usb_wake(self.host,self.host.inputs))
        settings = {'classifications':{row['id']:{
            'classification':wake.CONTROLLER,'device':{
                'name':row['name'],'connection':row['connection'],'usbModel':row['usbModel']}}}}
        self.assertIn(receiver,wake.eligible_usb_wake(self.host,self.host.inputs,settings))
        self.host.put(receiver/'1-4:1.1/bInterfaceSubClass','01')
        self.host.put(receiver/'1-4:1.1/bInterfaceProtocol','01')
        self.assertFalse(wake.eligible_usb_wake(self.host,self.host.inputs,settings))
        settings['classifications'][row['id']]['classification'] = wake.GENERIC
        self.host.input(receiver,8,'Joysticks')
        self.assertFalse(wake.eligible_usb_wake(self.host,self.host.inputs,settings))

    def test_meaningful_input_ignores_keyboard_mouse_releases_and_axis_noise(self):
        data = b''.join(wake.INPUT_EVENT.pack(10,0,*event) for event in (
            (1,30,1),(1,0x110,1),(1,0x130,0),(3,0,3200)))
        self.assertFalse(wake.meaningful_input(data,9,12))
        press = wake.INPUT_EVENT.pack(10,0,1,0x130,1)
        self.assertTrue(wake.meaningful_input(press,9,12))
        self.assertFalse(wake.meaningful_input(press,11,12))

    def test_controller_wake_switch_requires_a_dedicated_device_irq(self):
        first, _ = self.usb_pad(value='enabled')
        self.assertEqual(wake.controller_wake_irq(self.host), {})
        self.host.put(first/'irq', '7')
        self.assertEqual(wake.controller_wake_irq(self.host), {'7':first})
        second = self.host.usb(4, value='enabled')
        self.host.input(second, 4, 'Second USB gamepad')
        self.host.put(second/'irq', '7')
        self.assertEqual(wake.controller_wake_irq(self.host), {})

    def test_controller_wake_uses_usb_counters_and_rejects_other_sources(self):
        pad, _ = self.usb_pad(value='enabled')
        other = self.host.usb(4,value='enabled')
        self.host.put(self.host.pci/'irq','38')
        self.host.put(pad/'power/wakeup_count','13')
        self.host.put(other/'power/wakeup_count','2')
        before = wake.usb_wake_evidence(self.host)
        self.host.put(pad/'power/wakeup_count','14')
        after = wake.usb_wake_evidence(self.host)
        self.assertTrue(wake.identified_usb_wake(before,after,'38'))
        self.assertFalse(wake.identified_usb_wake(before,after,'40'))
        self.host.put(other/'power/wakeup_count','3')
        self.assertFalse(wake.identified_usb_wake(before,wake.usb_wake_evidence(self.host),'38'))

    def test_bluetooth_resume_rejects_normal_connections_and_ambiguous_events(self):
        from struct import pack
        for kind in (0,1,2):
            packet = pack('<HHH',0x2e,0,8)+bytes.fromhex('02060504030201')+bytes([kind])
            self.assertEqual(wake.management_event(packet),('resume',0,'01:02:03:04:05:06'))
            self.assertEqual(wake.bluetooth_sleep_detail(packet),'hci0 remote wake reported')
        self.assertEqual(wake.bluetooth_sleep_detail(pack('<HHHB',0x2d,2,1,2)),'hci2 configured for wake')
        self.assertEqual(wake.bluetooth_sleep_detail(pack('<HHH',0x2e,0,8)+bytes(8)),'hci0 no Bluetooth wake reported')
        self.assertIsNone(wake.bluetooth_sleep_detail(pack('<HHHB',0x2e,1,8,2)))
        data = bytes.fromhex('0206050403020101')
        self.assertEqual(wake.management_event(pack('<HHH',0x2e,0,len(data))+data),
                         ('resume',0,'01:02:03:04:05:06'))
        self.assertIsNone(wake.management_event(pack('<HHH',0xb,0,len(data))+data))
        unknown = bytes(8)
        self.assertIsNone(wake.management_event(pack('<HHH',0x2e,0,len(unknown))+unknown))
        peer = '01:02:03:04:05:06'
        events = [('suspend',0,None),('resume',0,peer)]
        self.assertTrue(wake.identified_bluetooth_wake({(0,peer):{'38'}},events,None))
        self.assertFalse(wake.identified_bluetooth_wake({(0,peer):{'38'}},events,'3'))
        self.assertFalse(wake.identified_bluetooth_wake({(0,peer):{'38'}},events[1:],None))

    def test_le_wake_policy_survives_disabled_root_hub_without_claiming_wake(self):
        from struct import pack
        from unittest.mock import Mock

        transport = self.host.usb(4, value='enabled')
        root = transport.parent
        self.host.put(root/'bDeviceClass', '09')
        self.host.put(root/'power/wakeup', 'disabled')
        adapter = self.host.adapter(3, transport)
        pad = self.host.bluetooth(adapter, 1, allowed=True)
        props = self.host.objects[pad][wake.DEVICE]
        props.update(AddressType='public', UUIDs=['00001812-0000-1000-8000-00805f9b34fb'])
        peer = (3, props['Address'].lower())
        for sleep in ('s2idle [deep]', '[s2idle] deep'):
            self.host.put(self.host.sysfs/'power/mem_sleep', sleep)
            for connected in (False, True):
                with self.subTest(sleep=sleep, connected=connected):
                    props['Connected'] = connected
                    peers = wake.bluetooth_wake_peers(self.host, self.host.objects, set())
                    self.assertIn(peer, peers)
                    row = self.row('Bluetooth')
                    self.assertEqual(row['state'], 'Enabled')
                    self.assertTrue(row['canTest'])
                    self.assertFalse(row['wakeVerified'])
                    self.assertIn('HID over LE', row['diagnostic'])

        # A configured adapter may resume without identifying the wake peer.
        sock = Mock()
        sock.recv.side_effect = [pack('<HHHB', 0x2d, 3, 1, 2),
                                 pack('<HHH', 0x2e, 3, 8) + bytes(8), BlockingIOError()]
        details = set()
        events = wake.management_events(sock, details)
        self.assertEqual(details, {'hci3 configured for wake', 'hci3 no Bluetooth wake reported'})
        self.assertFalse(wake.identified_bluetooth_wake(peers, events, None))
        self.assertEqual(self.host.writes, [])
        self.assertEqual(wake.read_text(root/'power/wakeup'), 'disabled')

    def test_classifies_only_the_current_confirmed_controller_wake(self):
        pad, _ = self.usb_pad(value='enabled')
        keyboard = self.host.usb(4,value='enabled')
        self.host.put(self.host.pci/'irq','38')
        self.host.put(self.host.sysfs/'kernel/irq/38/actions','xhci_hcd')
        self.host.put(pad/'power/wakeup_count','13')
        self.host.put(keyboard/'power/wakeup_count','4')
        previous = wake.usb_wake_evidence(self.host)
        self.host.put(keyboard/'power/wakeup_count','5')
        self.assertIsNone(wake.wake_source(self.host,'38',{},previous,{},[]))
        self.host.put(keyboard/'power/wakeup_count','4')
        self.host.put(pad/'power/wakeup_count','14')
        self.assertIn('USB controller', wake.wake_source(self.host,'38',{},previous,{},[])[0])
        self.assertIsNone(wake.wake_source(self.host,None,{},previous,{},[]))
        peer = '01:02:03:04:05:06'
        events = [('suspend',0,None),('resume',0,peer)]
        self.assertIsNone(wake.wake_source(self.host,'38',{},previous,{},events))
        self.assertIn('Bluetooth gamepad', wake.wake_source(self.host,None,{},previous,{(0,peer):{'38'}},events)[0])
        self.assertFalse(wake.identified_bluetooth_wake({(0,peer):{'38'}},list(reversed(events)),None))

    def test_patch_uses_usb_device_counters_and_tolerates_unrelated_resume_topology(self):
        controller, _ = self.usb_pad(value='enabled')
        mouse = self.host.usb(4,value='enabled')
        hub = self.host.usb(6,value='enabled')
        self.host.put(hub/'bDeviceClass','09')
        root = self.host.sysfs/'class/wakeup'
        for i,path in enumerate((controller,mouse,hub,self.host.pci)):
            entry = root/f'wakeup{i}'
            self.host.link(entry/'device',path)
            self.host.put(entry/'event_count','4')
        initial = wake.wake_event_counters(self.host)
        self.assertEqual(set(initial),{controller,mouse})
        self.host.put(root/'wakeup0/event_count','5')
        self.host.put(root/'wakeup2/event_count','5')
        self.host.put(root/'wakeup3/event_count','5')
        self.assertEqual(wake.event_wake_device(initial,wake.wake_event_counters(self.host)),controller)
        self.host.put(root/'wakeup1/event_count','5')
        self.assertIsNone(wake.event_wake_device(initial,wake.wake_event_counters(self.host)))
        self.host.put(root/'wakeup1/event_count','0')
        self.assertIsNone(wake.event_wake_device(initial,wake.wake_event_counters(self.host)))
        (root/'wakeup1/device').unlink()
        added = self.host.usb(5,value='enabled')
        self.host.link(root/'wakeup4/device',added)
        self.host.put(root/'wakeup4/event_count','0')
        self.assertEqual(wake.event_wake_device(initial,wake.wake_event_counters(self.host)),controller)
        self.host.put(root/'wakeup4/event_count','1')
        self.assertIsNone(wake.event_wake_device(initial,wake.wake_event_counters(self.host)))

    def test_bluetooth_fallback_checks_disconnected_peers_after_resume(self):
        adapter = self.host.usb(2,value='enabled')
        pad = (adapter,False,True,True)
        unidentified = (adapter,False,True,False)
        disabled = (adapter,False,False,True)
        self.assertEqual(wake.bluetooth_wake_candidates({'pad':pad},adapter),{'pad'})
        self.assertEqual(wake.bluetooth_wake_candidates({'pad':pad,'unknown':unidentified,'disabled':disabled},adapter),
                         {'pad','unknown'})
        self.assertEqual(wake.bluetooth_wake_candidates({'pad':pad,'mouse':(adapter,True,True,False)},adapter),set())
        self.assertEqual(wake.bluetooth_wake_candidates({'pad':(adapter,True,True,True)},adapter),set())
        self.assertEqual(wake.bluetooth_wake_candidates({'pad':pad,'other pad':(adapter,True,True,True)},adapter),{'pad'})

    def test_monitor_requests_switch_once_only_after_verified_resume(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        wake.switch_on_wake_path(self.home).parent.mkdir(parents=True)
        wake.switch_on_wake_path(self.home).touch()
        pad, _ = self.usb_pad(value='enabled')
        events = self.host.sysfs/'class/wakeup/wakeup0'
        self.host.link(events/'device',pad)
        self.host.put(events/'event_count','13')
        bus = Mock()
        bus.call_with_unix_fd_list_sync.side_effect = OSError('fixture')
        callbacks = []
        bus.signal_subscribe.side_effect = lambda *args: callbacks.append(args[-1])
        def dispatch(sleeping):
            callbacks[0](None,None,None,None,None,SimpleNamespace(unpack=lambda: (sleeping,)))
        def loop():
            dispatch(False)  # Ordinary startup
            dispatch(True)
            dispatch(False)  # No kernel evidence
            dispatch(True)
            self.host.put(events/'event_count','14')
            dispatch(False)
            dispatch(False)  # Duplicate delivery
        fake_gi = SimpleNamespace(
            Gio=SimpleNamespace(bus_get_sync=lambda *_: bus, BusType=SimpleNamespace(SYSTEM=1),
                                DBusSignalFlags=SimpleNamespace(NONE=0), DBusCallFlags=SimpleNamespace(NONE=0)),
            GLib=SimpleNamespace(MainLoop=lambda: SimpleNamespace(run=loop), Variant=lambda *_: None,
                                 VariantType=SimpleNamespace(new=lambda *_:None),Error=RuntimeError,
                                 timeout_add=lambda *_:1,source_remove=lambda *_:None,
                                 SOURCE_REMOVE=False,SOURCE_CONTINUE=True))
        with patch.dict(sys.modules,{'gi.repository':fake_gi}), patch.object(wake,'Host',return_value=self.host), \
             patch('socket.socket',side_effect=OSError('fixture')), \
             patch.object(wake.time,'clock_gettime',side_effect=[0,5,5,10]), \
             patch.object(wake.time,'monotonic',return_value=0), \
             patch.object(wake,'active_desktop_session',return_value=('5',True)), \
             patch.object(wake.shutil,'which',return_value='/usr/bin/steamosctl'), \
             patch.object(wake,'command',return_value='') as execute:
            wake.run_wake_switch(self.home, Mock())
        execute.assert_called_once_with(str(self.home/'.local/share/bazzite-companion-manager/bin/session-switch'),
                                        'wake-game')
        self.assertIn('unique device wake event counter',wake.switch_diagnostic(self.home).read_text())
        self.assertIn('Plasma after resume: locked',wake.switch_diagnostic(self.home).read_text())
        self.assertIn('accepted the session switch request',wake.switch_diagnostic(self.home).read_text())
        self.assertGreaterEqual(bus.call_with_unix_fd_list_sync.call_count,1)

    def test_adapter_wake_waits_for_physical_input_and_switches_with_competing_peers(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        wake.switch_on_wake_path(self.home).parent.mkdir(parents=True)
        wake.switch_on_wake_path(self.home).touch()
        adapter_device = self.host.usb(2,value='enabled')
        adapter = self.host.adapter(0,adapter_device)
        pad = self.host.bluetooth(adapter,1,allowed=True,appearance=0)
        mouse = self.host.bluetooth(adapter,2,allowed=True,appearance=0x03C2)
        evidence = self.host.sysfs/'class/wakeup/wakeup0'
        self.host.link(evidence/'device',adapter_device)
        self.host.put(evidence/'event_count','4')
        self.host.put(self.host.pci/'irq','38')
        self.host.put(self.host.sysfs/'power/pm_wakeup_irq','38')
        self.host.put(self.host.sysfs/'kernel/irq/38/actions','xhci_hcd')
        callbacks = {}
        sources = {}
        bus = Mock()
        bus.call_with_unix_fd_list_sync.side_effect = OSError('fixture')
        bus.signal_subscribe.side_effect = lambda *args: callbacks.update({args[2]:args[-1]})
        def emit(event, path, *values):
            callbacks[event](None,None,path,None,None,SimpleNamespace(unpack=lambda: values))
        def loop():
            emit('PrepareForSleep','/',True)
            self.host.put(evidence/'event_count','5')
            emit('PrepareForSleep','/',False)
            self.assertEqual(list(sources),[250])
            execute.assert_not_called()
            with patch.object(self.host,'bluez',side_effect=OSError('BlueZ resuming')):
                self.assertTrue(sources[250]())
            self.host.objects[pad][wake.DEVICE]['Connected'] = True
            self.assertTrue(sources[250]())
            execute.assert_not_called()
            address = self.host.objects[pad][wake.DEVICE]['Address']
            original = self.host.input(adapter_device,1,'DualSense Wireless Controller',bus='0005',uniq=address)
            (original/'event19').mkdir()
            self.assertFalse(sources.pop(250)())
            self.assertIn('adapter wake event counter',wake.switch_diagnostic(self.home).read_text())
            self.host.objects[pad][wake.DEVICE]['Connected'] = False
            self.host.inputs.remove(original)
            emit('PrepareForSleep','/',True)
            self.host.put(evidence/'event_count','6')
            emit('PrepareForSleep','/',False)
            self.assertEqual(list(sources),[250])
            self.host.objects[mouse][wake.DEVICE]['Connected'] = True
            self.host.objects[pad][wake.DEVICE]['Connected'] = True
            self.host.inputs.add(original)
            self.assertFalse(sources.pop(250)())
            self.assertIn('reconnected via Bluetooth',wake.switch_diagnostic(self.home).read_text())
            self.host.objects[pad][wake.DEVICE]['Connected'] = False
            self.host.objects[mouse][wake.DEVICE]['Connected'] = False
            emit('PrepareForSleep','/',True)
            self.host.put(evidence/'event_count','7')
            self.host.put(self.host.sysfs/'power/pm_wakeup_irq','9')
            emit('PrepareForSleep','/',False)
            self.assertEqual(list(sources),[250])
            emit('PrepareForSleep','/',False)
            self.assertEqual(execute.call_count,2)
        def schedule(key, callback):
            sources[key] = callback
            return key
        fake_gi = SimpleNamespace(
            Gio=SimpleNamespace(bus_get_sync=lambda *_:bus, BusType=SimpleNamespace(SYSTEM=1),
                                DBusSignalFlags=SimpleNamespace(NONE=0), DBusCallFlags=SimpleNamespace(NONE=0)),
            GLib=SimpleNamespace(MainLoop=lambda:SimpleNamespace(run=loop), Variant=lambda *_:None,
                                 VariantType=SimpleNamespace(new=lambda *_:None),Error=RuntimeError,
                                 timeout_add=lambda ms,cb,*args:schedule(ms,lambda:cb(*args)),
                                 source_remove=sources.pop, SOURCE_REMOVE=False,SOURCE_CONTINUE=True))
        with patch.dict(sys.modules,{'gi.repository':fake_gi}), patch.object(wake,'Host',return_value=self.host), \
             patch('socket.socket',side_effect=OSError('fixture')), \
             patch.object(wake.time,'clock_gettime',side_effect=[0,5,5,10,10,15]), \
             patch.object(wake.time,'monotonic',return_value=0), \
             patch.object(wake,'active_desktop_session',return_value=('5',False)), \
             patch.object(wake,'command',return_value='') as execute:
            wake.run_wake_switch(self.home, Mock())
        self.assertEqual([call.args[-1] for call in execute.call_args_list],['wake-game','wake-game'])

    def test_unified_resume_inference_uses_paired_connections_and_activity_inside_the_window(self):
        from threading import Event
        from types import SimpleNamespace
        from unittest.mock import Mock

        wake.switch_on_wake_path(self.home).parent.mkdir(parents=True)
        marker = wake.switch_on_wake_path(self.home)
        adapter_usb = self.host.usb(4,value='enabled')
        adapter = self.host.adapter(0,adapter_usb)
        pad = self.host.bluetooth(adapter,1,allowed=True)
        props = self.host.objects[pad][wake.DEVICE]
        mouse = self.host.bluetooth(adapter,2,allowed=True,appearance=0x03C2)
        key = wake.bluetooth_device_key(self.host.objects,adapter,props['Address'])
        other_usb = self.host.usb(5,value='enabled')
        counter = self.host.sysfs/'class/wakeup/wakeup0'
        other_counter = self.host.sysfs/'class/wakeup/wakeup1'
        self.host.link(counter/'device',adapter_usb)
        self.host.link(other_counter/'device',other_usb)
        power_button = self.host.sysfs/'devices/platform/PNP0C0C:00'
        power_button.mkdir(parents=True)
        power_counter = self.host.sysfs/'class/wakeup/wakeup2'
        self.host.link(power_counter/'device',power_button)
        self.host.put(power_counter/'name','PNP0C0C:00')
        other = 'usb-'+'2'*32
        frames, live = {}, {}
        os_open, os_read, os_close = wake.os.open, wake.os.read, wake.os.close
        node = Path('/dev/input/event23')
        alternate = Path('/dev/input/event24')
        bus = Mock()
        descriptors = []
        def inhibit(*args):
            fd = os.open(os.devnull,os.O_RDONLY)
            descriptors.append(fd)
            return SimpleNamespace(unpack=lambda:(0,)), SimpleNamespace(get=lambda index:fd)
        bus.call_with_unix_fd_list_sync.side_effect = inhibit
        callbacks, timers = {}, {}
        clock = [0]
        slept = [0]
        bus.signal_subscribe.side_effect = lambda *args: callbacks.update(sleep=args[-1])

        def emit(suspending):
            callbacks['sleep'](None,None,None,None,None,SimpleNamespace(unpack=lambda:(suspending,)))

        def schedule(_interval, callback, *args):
            timer = max(timers,default=0)+1
            timers[timer] = lambda: callback(*args)
            return timer

        def tick():
            for timer, callback in list(timers.items()):
                if not callback():
                    timers.pop(timer,None)

        def activity(timestamp):
            return wake.INPUT_EVENT.pack(timestamp,0,1,0x130,1)

        def fake_open(path,*_args):
            if path not in frames:
                raise FileNotFoundError(path)
            return 23 if path == node else 24

        def fake_read(fd,_size):
            return frames[node if fd == 23 else alternate].pop(0) if frames[node if fd == 23 else alternate] else b''

        collecting = False
        completed = Event()
        cycles = []

        def dispatch(ids, **options):
            cycles.append((ids,options))

        def schedule_idle(callback):
            idle.append(callback)
            completed.set()

        idle = []
        mode = 'desktop'

        def loop():
            nonlocal mode, collecting
            self.assertTrue(bus.call_with_unix_fd_list_sync.called)
            marker.touch()
            for index, scenario in enumerate(('early','late input','competing inputs','disabled Game Mode',
                    'disabled wake','new peer','same evdev number','unchanged input','competing Bluetooth mouse',
                    'unrelated USB','unrelated IRQ','unrelated IRQ with button activity','no suspend',
                    'late reconnect','two reconnects','excluded first','ACPI power button counter','disabled direct USB wake',
                    'staggered controllers','game on','unknown','automation only','game off','ordinary wake','cancelled wake')):
                with self.subTest(scenario=scenario):
                    collecting = scenario in ('staggered controllers','automation only','game on','game off','unknown','ordinary wake','cancelled wake')
                    mode = 'game' if scenario.startswith('game ') else None if scenario=='unknown' else 'desktop'
                    completed.clear()
                    cycles.clear()
                    if scenario == 'automation only':
                        wake.switch_on_wake_path(self.home).unlink()
                    timers.clear()
                    frames.clear()
                    live.clear()
                    self.host.inputs.clear()
                    props['Connected'] = scenario in ('same evdev number','unchanged input')
                    props['WakeAllowed'] = scenario != 'disabled wake'
                    self.host.objects[mouse][wake.DEVICE]['Connected'] = False
                    execute.reset_mock()
                    clock[0] = 100*index + 10
                    if scenario == 'disabled direct USB wake':
                        self.host.input(other_usb,3,'USB gamepad')
                        usb_key = wake.device_key('usb',*self.host.ports[other_usb])
                    with wake.edit_wake_monitor(self.home) as state:
                        state.clear()
                        if scenario == 'excluded first':
                            state['test'] = {'id':key,'status':'pending'}
                            state['excluded'] = [other]
                        if scenario == 'disabled Game Mode':
                            state['excluded'] = [key]
                        if scenario == 'disabled direct USB wake':
                            state['excluded'] = [usb_key]
                    self.host.put(self.host.sysfs/'power/pm_wakeup_irq',
                                  '11' if scenario.startswith('unrelated IRQ') else '0')
                    self.host.put(counter/'event_count','4')
                    self.host.put(other_counter/'event_count','4')
                    self.host.put(power_counter/'event_count','4')
                    if props['Connected']:
                        original = self.host.input(adapter_usb,1,'Bluetooth gamepad','0005',props['Address'])
                        live[node] = wake.ResumeInput(key,'Controller','Bluetooth',original,True,peer=pad)
                    os.fstat(descriptors[-1])
                    emit(True)
                    with self.assertRaises(OSError):
                        os.fstat(descriptors[-1])
                    original_mode, mode = mode, 'game' if mode=='desktop' else 'desktop'
                    if scenario not in ('no suspend','cancelled wake'):
                        slept[0] += 10
                    if scenario in ('unrelated USB','disabled direct USB wake'):
                        self.host.put(other_counter/'event_count','5')
                    if scenario == 'ACPI power button counter':
                        self.host.put(power_counter/'event_count','5')
                    emit(False)
                    clock[0] += 7 if scenario.startswith('late') else 2
                    if scenario in ('early','late input','competing inputs','unrelated IRQ with button activity'):
                        live[node] = wake.ResumeInput(key,'Controller','Bluetooth',node,False,peer=pad)
                        frames[node] = [activity(clock[0])]
                    elif scenario not in ('unchanged input','ordinary wake'):
                        props['Connected'] = True
                        if scenario == 'same evdev number':
                            self.host.inputs.remove(original)
                        physical = self.host.input(adapter_usb,2,'Bluetooth gamepad','0005',props['Address'])
                        live[node] = wake.ResumeInput(key,'Controller','Bluetooth',physical,props['WakeAllowed'],peer=pad)
                        frames[node] = []
                    if scenario == 'competing Bluetooth mouse':
                        self.host.objects[mouse][wake.DEVICE]['Connected'] = True
                    if scenario == 'excluded first':
                        live.update({alternate:wake.ResumeInput(other,'Receiver','USB',alternate,True)})
                        live[node] = live.pop(node)
                    if scenario in ('competing inputs','two reconnects'):
                        live[alternate] = wake.ResumeInput(other,'Receiver','USB',alternate,scenario == 'two reconnects')
                        frames[alternate] = [activity(clock[0])]
                    with patch.object(wake.os,'open',side_effect=lambda path,*a: fake_open(path,*a) if path in frames else os_open(path,*a)), \
                         patch.object(wake.os,'read',side_effect=lambda fd,count: fake_read(fd,count) if fd in (23,24) else os_read(fd,count)), \
                         patch.object(wake.os,'close',side_effect=lambda fd: None if fd in (23,24) else os_close(fd)):
                        tick()
                        if collecting:
                            execute.assert_not_called()
                            self.assertFalse(completed.is_set())
                            clock[0] += 2
                            if scenario != 'ordinary wake':
                                live[alternate] = wake.ResumeInput(other,'Second pad','USB',alternate,True)
                            frames[alternate] = []
                            tick()
                            self.assertFalse(completed.is_set())
                            execute.assert_not_called()
                        clock[0] += 5
                        tick()
                        if collecting:
                            if scenario == 'cancelled wake':
                                self.assertFalse(completed.wait(.05))
                                execute.assert_not_called()
                                continue
                            self.assertTrue(completed.wait(2))
                            self.assertEqual(cycles[0][1]['pre_mode'],original_mode)
                            execute.assert_not_called()
                            while idle:
                                idle.pop(0)()
                            self.assertEqual(len(cycles),1)
                            self.assertEqual(cycles[0][0],set() if scenario=='ordinary wake' else {key,other})
                            self.assertFalse(cycles[0][1]['detection_failed'])
                    state = wake.wake_monitor_settings(self.home)
                    if scenario in ('staggered controllers','early','new peer','same evdev number','competing Bluetooth mouse','unrelated USB',
                                    'unrelated IRQ','two reconnects','excluded first','ACPI power button counter','disabled direct USB wake'):
                        switches = [call.args for call in execute.call_args_list if call.args[-1] == 'wake-game']
                        self.assertEqual(switches,[
                            (str(self.home/'.local/share/bazzite-companion-manager/bin/session-switch'),'wake-game')])
                        self.assertEqual(state['reconnections'][key]['gameMode'],'requested')
                        if scenario == 'excluded first':
                            self.assertEqual(state['test']['status'],'inferred')
                            self.assertNotIn(key,state.get('observations',{}))
                    else:
                        execute.assert_not_called()
                        self.assertNotEqual(state.get('reconnections',{}).get(key,{}).get('gameMode'),'requested')

        fake_gi = SimpleNamespace(
            Gio=SimpleNamespace(bus_get_sync=lambda *_:bus,BusType=SimpleNamespace(SYSTEM=1),
                                DBusSignalFlags=SimpleNamespace(NONE=0),DBusCallFlags=SimpleNamespace(NONE=0)),
            GLib=SimpleNamespace(idle_add=schedule_idle,MainLoop=lambda:SimpleNamespace(run=loop),Variant=lambda *_:None,
                                 VariantType=SimpleNamespace(new=lambda *_:None),Error=RuntimeError,
                                 timeout_add=schedule,source_remove=lambda timer:timers.pop(timer,None),
                                 SOURCE_REMOVE=False,SOURCE_CONTINUE=True))
        with patch.dict(sys.modules,{'gi.repository':fake_gi}), patch.object(wake,'Host',return_value=self.host), \
             patch.object(self.host,'resume_devices',side_effect=lambda *_:dict(live)), \
             patch.object(wake.time,'time',side_effect=lambda:clock[0]), \
             patch('socket.socket',side_effect=OSError('fixture')), \
             patch.object(wake.time,'clock_gettime',side_effect=lambda _:clock[0]+slept[0]), \
             patch.object(wake.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(wake,'suspend_mode',side_effect=lambda _:mode), \
             patch.object(wake,'active_desktop_session',return_value=('5',True)), \
             patch.object(wake.shutil,'which',return_value='/usr/bin/steamosctl'), \
             patch.object(wake,'command',return_value='') as execute:
            wake.run_wake_switch(self.home,Mock(),wake_automation_check=lambda:collecting,on_resume_cycle=dispatch)

    def test_steam_game_mode_requires_a_connected_gamescope_display(self):
        import socket

        proc = self.base/'proc'
        steam = proc/'123'
        steam.mkdir(parents=True)
        (steam/'cmdline').write_bytes(b'steam\0-gamepadui\0')
        (steam/'environ').write_bytes(b'GAMESCOPE_WAYLAND_DISPLAY=gamescope-0\0')
        with patch.object(wake,'command',return_value='123\n'), \
                patch.dict(os.environ,{'XDG_RUNTIME_DIR':str(self.base)}):
            self.assertFalse(wake.steam_game_mode_ready(proc))
            with socket.socket(socket.AF_UNIX) as compositor:
                compositor.bind(str(self.base/'gamescope-0'))
                self.assertTrue(wake.steam_game_mode_ready(proc))
                (steam/'cmdline').write_bytes(b'steam\0')
                self.assertFalse(wake.steam_game_mode_ready(proc))

    def test_wireless_receiver_reenumeration_is_recorded_separately_from_wake(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        marker = wake.switch_on_wake_path(self.home)
        marker.parent.mkdir(parents=True)
        marker.touch()
        hub = self.host.usb(2,value='enabled')
        self.host.put(hub/'bDeviceClass','09')
        receiver = self.host.usb('2.3',hub=hub,value=None)
        self.host.put(receiver/'idVendor','3537')
        self.host.put(receiver/'idProduct','2106')
        self.host.ports[receiver] = ('ID_PATH','pci-test-usb-0:2.3','3537','1040','')
        evidence = self.host.sysfs/'class/wakeup/wakeup0'
        self.host.link(evidence/'device',hub)
        self.host.put(evidence/'event_count','4')
        key = wake.device_key('usb',*self.host.ports[receiver])
        with wake.edit_wake_monitor(self.home) as state:
            state['test'] = {'id':key,'status':'pending'}
        callbacks, timers = [], {}
        clock = [0]
        slept = [0]
        bus = Mock()
        bus.call_with_unix_fd_list_sync.side_effect = OSError('fixture')
        bus.signal_subscribe.side_effect = lambda *args: callbacks.append(args[-1])

        def dispatch(sleeping):
            if not sleeping:
                slept[0] += 5
            callbacks[0](None,None,None,None,None,SimpleNamespace(unpack=lambda:(sleeping,)))

        def schedule(ms, callback, *args):
            timers[ms] = lambda: callback(*args)
            return ms

        def finish_waiting():
            self.assertTrue(timers[250]())
            clock[0] += wake.RESUME_WINDOW
            self.assertFalse(timers.pop(250)())

        def loop():
            dispatch(True)
            self.host.put(evidence/'event_count','5')
            dispatch(False)
            self.assertTrue(timers[250]())
            execute.assert_not_called()
            self.host.put(receiver/'idProduct','1040')
            # The USB identity arrives before udev has initialized the gamepad.
            self.assertTrue(timers[250]())
            control = self.host.input(receiver,1,'Wireless controller')
            self.assertFalse(timers.pop(250)())
            self.assertFalse(timers.pop(500)())
            row = self.row('USB')
            self.assertEqual(row['state'],'Via USB hub')
            self.assertTrue(row['canToggle'])
            self.assertFalse(row['wakeVerified'])
            self.assertTrue(row['canTest'])
            self.assertEqual(row['testStatus'],'inferred')
            self.assertEqual(row['lastReconnection']['gameMode'],'confirmed')

            self.host.inputs.remove(control)
            self.host.put(receiver/'idProduct','2106')
            self.host.put(evidence/'event_count','5')
            wake.set_game_mode_permission(self.home,key,row['usbReceiver'],False)
            previous_calls = len(execute.call_args_list)
            dispatch(True)
            self.host.put(evidence/'event_count','6')
            dispatch(False)
            self.host.put(receiver/'idProduct','1040')
            control = self.host.input(receiver,1,'Wireless controller')
            finish_waiting()
            selected = self.row('USB')
            self.assertEqual(selected['state'],'Via USB hub')
            self.assertFalse(selected['gameModeEnabled'])
            self.assertEqual(selected['lastReconnection']['gameMode'],'disabled')
            self.assertTrue(selected['hubWake']['enabled'])
            self.assertEqual(wake.read_text(hub/'power/wakeup'),'enabled')
            self.assertNotIn('wake-game',[call.args[-1] for call in execute.call_args_list[previous_calls:]])
            wake.set_game_mode_permission(self.home,key,row['usbReceiver'],True)

            self.host.inputs.remove(control)
            self.host.put(receiver/'idProduct','2106')
            with wake.edit_wake_monitor(self.home) as state:
                state['excluded'] = [key]
            dispatch(True)
            self.host.put(evidence/'event_count','7')
            dispatch(False)
            self.host.put(receiver/'idProduct','1040')
            self.host.inputs.add(control)
            finish_waiting()
            self.assertEqual(self.row('USB')['lastReconnection']['gameMode'],'disabled')
            self.assertFalse(timers)

            # The next attempt enters the session launcher, but its recovery
            # path switches back to Plasma before Gamescope starts Steam.
            wake.set_game_mode_permission(self.home,key,row['usbReceiver'],True)
            self.host.inputs.remove(control)
            self.host.put(receiver/'idProduct','2106')
            dispatch(True)
            self.host.put(evidence/'event_count','8')
            dispatch(False)
            self.host.put(receiver/'idProduct','1040')
            self.host.inputs.add(control)
            self.assertFalse(timers.pop(250)())
            self.assertTrue(timers[500]())
            self.assertEqual(self.row('USB')['lastReconnection']['gameMode'],'requested')
            self.assertFalse(timers.pop(500)())
            self.assertEqual(self.row('USB')['lastReconnection']['gameMode'],'returned')

            row = self.row('USB')
            self.assertTrue(row['gameModeEnabled'])
            wake.change_controller_hub_wake(self.home,row,'disable')
            self.host.inputs.remove(control)
            self.host.put(receiver/'idProduct','2106')
            dispatch(True)
            self.host.put(evidence/'event_count','9')
            dispatch(False)
            self.host.put(receiver/'idProduct','1040')
            self.host.inputs.add(control)
            finish_waiting()
            row = self.row('USB')
            self.assertEqual(row['lastReconnection']['gameMode'],'wake-disabled')
            self.assertEqual(row['state'],'Disabled for this controller')
            self.assertFalse(row['enabled'])
            self.assertFalse(row['canTest'])
            self.assertTrue(row['gameModeEnabled'])
            self.assertTrue(row['hubWake']['enabled'])
            self.assertFalse(timers)

            wake.change_controller_hub_wake(self.home,row,'enable')
            self.host.inputs.remove(control)
            self.host.put(receiver/'idProduct','2106')
            dispatch(True)
            dispatch(False)
            self.host.put(receiver/'idProduct','1040')
            self.host.inputs.add(control)
            (control/'event25').mkdir()
            self.assertFalse(timers.pop(250)())
            self.assertEqual(self.row('USB')['lastReconnection']['gameMode'],'requested')

        fake_gi = SimpleNamespace(
            Gio=SimpleNamespace(bus_get_sync=lambda *_:bus, BusType=SimpleNamespace(SYSTEM=1),
                                DBusSignalFlags=SimpleNamespace(NONE=0), DBusCallFlags=SimpleNamespace(NONE=0)),
            GLib=SimpleNamespace(MainLoop=lambda:SimpleNamespace(run=loop),Variant=lambda *_:None,
                                 VariantType=SimpleNamespace(new=lambda *_:None),Error=RuntimeError,
                                 timeout_add=schedule,source_remove=timers.pop,SOURCE_REMOVE=False,SOURCE_CONTINUE=True))
        with patch.dict(sys.modules,{'gi.repository':fake_gi}), patch.object(wake,'Host',return_value=self.host), \
             patch('socket.socket',side_effect=OSError('fixture')), \
             patch.object(wake.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(wake.time,'clock_gettime',side_effect=lambda _:clock[0]+slept[0]), \
             patch.object(wake,'active_desktop_session',return_value=('5',False)), \
             patch.object(wake,'steam_game_mode_ready',side_effect=[True,False]), \
             patch.object(wake,'command',side_effect=['','Plasma: 0 | Game Mode: 1',
                                                     '','Plasma: 0 | Game Mode: 1',
                                                     'Plasma: 1 | Game Mode: 0','']) as execute:
            wake.run_wake_switch(self.home,Mock())
        self.assertEqual([call.args[-1] for call in execute.call_args_list],
                         ['wake-game','status','wake-game','status','status','wake-game'])

    def test_shared_hub_wake_requires_a_verified_physical_port(self):
        hub = self.host.usb(2,name='Front-panel hub')
        self.host.put(hub/'bDeviceClass','09')
        receiver = self.host.usb('2.3',hub=hub,value=None)
        self.host.input(receiver,1,'Xbox-compatible controller')
        row = self.row('USB')
        hub_wake = row['hubWake']
        self.assertEqual((hub_wake['name'],hub_wake['location']),('Front-panel hub','1-2'))
        self.assertTrue(hub_wake['shared'])
        self.assertFalse(self.adapter_rows())
        with self.assertRaisesRegex(ValueError,'Confirm'):
            wake.change_controller_hub_wake(self.home,row,'enable')
        wake.change_usb(self.host,self.uid,hub_wake['id'],'enable',controller=row['id'],confirmed=True)
        self.assertEqual(wake.read_text(hub/'power/wakeup'),'enabled')
        self.assertEqual(self.row('USB')['state'],'Via USB hub')
        with self.assertRaisesRegex(ValueError,'shared'):
            wake.change_usb(self.host,self.uid,hub_wake['id'],'disable',controller=row['id'])
        snapshot = wake.usb_hub_ports(self.host,(hub,))
        self.assertIsNone(wake.reconnected_usb_gamepad(self.host,hub,snapshot))
        self.host.put(receiver/'idProduct','5679')
        extra = self.host.usb('2.4',hub=hub)
        self.assertIsNone(wake.reconnected_usb_gamepad(self.host,hub,snapshot))
        (self.host.sysfs/'bus/usb/devices'/extra.name).unlink()
        self.host.put(receiver/'idVendor','4444')
        self.assertIsNone(wake.reconnected_usb_gamepad(self.host,hub,snapshot))
        wake.change_usb(self.host,self.uid,hub_wake['id'],'restore')
        self.assertEqual(wake.read_text(hub/'power/wakeup'),'disabled')

    def test_usb_identity_follows_a_receiver_between_hub_and_direct_ports(self):
        hub = self.host.usb(2,value='enabled')
        self.host.put(hub/'bDeviceClass','09')

        def attach(port,parent=None):
            device = self.host.usb(port,hub=parent,value=None,name='Wireless controller receiver')
            self.host.put(device/'serial','PadEF0571')
            return device,self.host.input(device,1,'Wireless gamepad')

        first, control = attach('2.3',hub)
        row = self.row(wake.RECEIVER)
        key = row['id']
        with wake.edit_wake_monitor(self.home) as state:
            state['aliases'] = {key:'Preferred receiver'}
            state['classifications'] = {key:{'classification':wake.CONTROLLER,'device':{
                'name':row['originalName'],'connection':row['connection'],'usbModel':row['usbModel']}}}
            state['wakeDesired'] = {key:True}
        self.host.inputs.remove(control)
        (self.host.sysfs/'bus/usb/devices'/first.name).unlink()
        self.assertEqual(self.row(wake.RECEIVER)['state'],'Disconnected')
        direct, control = attach(4)
        root = direct.parent
        self.host.put(root/'bDeviceClass','09')
        self.host.put(root/'idVendor','1d6b')
        self.host.put(root/'idProduct','0002')
        self.host.put(root/'power/wakeup','enabled')
        self.host.ports[root] = ('ID_PATH','pci-test-usb-0','1d6b','0002','')
        link = self.host.sysfs/'bus/usb/devices'/root.name
        self.host.link(link,root)
        rows = self.rows()
        self.assertEqual([item['id'] for item in rows],[key])
        self.assertEqual(rows[0]['name'],'Preferred receiver')
        self.assertEqual(rows[0]['state'],'Via USB root hub')
        self.assertTrue(rows[0]['manualClassification'])
        self.assertTrue(rows[0]['wakeDesired'])
        self.assertEqual(rows[0]['hubWake']['hardwareId'],wake.device_key('usb',*self.host.ports[direct]))
        self.host.inputs.remove(control)
        (self.host.sysfs/'bus/usb/devices'/direct.name).unlink()
        second, _ = attach('2.4',hub)
        self.assertEqual(self.row(wake.RECEIVER)['id'],key)
        self.assertEqual(self.row(wake.RECEIVER)['hubWake']['hardwareId'],wake.device_key('usb',*self.host.ports[second]))

    def test_identical_serialless_receivers_are_kept_separate(self):
        def attach(port):
            device = self.host.usb(port,value=None,name='Fixture wireless receiver')
            self.host.put(device/'manufacturer','Fixture Devices')
            self.host.put(device/'bcdDevice','0101')
            return device,self.host.input(device,port,'Wireless controller')

        first, pad = attach(3)
        first_id = self.row(wake.RECEIVER)['id']
        with wake.edit_wake_monitor(self.home) as state:
            state['aliases'] = {first_id:'Saved receiver'}
        self.host.inputs.remove(pad)
        (self.host.sysfs/'bus/usb/devices'/first.name).unlink()
        attach(4)
        moved = self.row(wake.RECEIVER)
        self.assertEqual(moved['id'],first_id)
        self.assertEqual(moved['name'],'Saved receiver')
        attach(5)
        rows = [item for item in self.rows() if item['present']]
        self.assertEqual(len({item['id'] for item in rows}),2)
        self.assertTrue(all('share these identifiers' in item['diagnostic'] for item in rows))
        self.assertNotIn('Saved receiver',[item['name'] for item in rows])

    def test_retry_remove_and_reenumerate_unverified_usb_controller(self):
        path, key = self.usb_pad(value=None)
        with self.assertRaisesRegex(ValueError,'desired wake setting is saved'):
            wake.change_device(self.home,key,'retry',host=self.host)
        self.assertTrue(self.row('USB')['wakeDesired'])
        self.assertEqual(self.row('USB')['state'],'Unsupported')
        wake.change_device(self.home,key,'remove',confirmed=True,host=self.host)
        self.assertFalse(self.rows())
        self.host.put(path/'devnum','12')
        self.assertIsNone(self.row('USB')['wakeDesired'])
        wake.change_device(self.home,key,'remove',confirmed=True,host=self.host)
        self.assertTrue(wake.inventory(self.host,self.home,rescan=True)['devices'])

    def test_usb_hid_wake_control_and_authorized_reapply(self):
        device, key = self.usb_pad(value=None)
        interface = device/(device.name+':1.0')
        hid = interface/'0003:1234:5678.0001'
        self.host.put(hid/'power/wakeup','disabled')
        self.assertEqual(self.row('USB')['state'],'Disabled')
        wake.change_device(self.home,key,'retry',host=self.host,
                           apply_usb=lambda hardware,action:wake.change_usb(self.host,self.uid,hardware,action))
        self.assertEqual(wake.read_text(hid/'power/wakeup'),'enabled')
        self.assertFalse(list(self.host.rules.iterdir()))
        self.host.put(hid/'power/wakeup','disabled')
        from unittest.mock import Mock
        apply = Mock(side_effect=lambda hardware:bool(wake.change_usb(self.host,self.uid,hardware,'enable')))
        attempted = set()
        wake.reconcile_usb_wake(self.host,self.home,Mock(),attempted,apply_usb=apply)
        wake.reconcile_usb_wake(self.host,self.home,Mock(),attempted,apply_usb=apply)
        apply.assert_called_once_with(key)
        wake.change_usb(self.host,self.uid,key,'restore')
        self.assertEqual(wake.read_text(hid/'power/wakeup'),'disabled')

    def test_shared_pci_wake_reference_is_kept_until_both_devices_release_it(self):
        self.host.pci = self.host.sysfs/'devices/0000:01:00.0'
        self.host.link(self.host.pci/'subsystem',self.host.sysfs/'bus/pci')
        self.host.link(self.host.sysfs/'bus/pci/devices/0000:01:00.0',self.host.pci)
        for field,value in {'class':'0x0c0330','vendor':'0x1234','device':'0x5678',
                            'subsystem_vendor':'0x1234','subsystem_device':'0x5678'}.items():
            self.host.put(self.host.pci/field,value)
        power = self.host.pci/'power/wakeup'
        self.host.put(power,'disabled')
        first = self.host.usb(4)
        second = self.host.usb(5)
        self.host.input(first,1,'First USB pad')
        self.host.input(second,2,'Second USB pad')
        keys = [wake.device_key('usb',*self.host.ports[item]) for item in (first,second)]
        with self.assertRaisesRegex(ValueError,'upstream'):
            wake.change_usb(self.host,self.uid,keys[0],'enable')
        wake.change_usb(self.host,self.uid,keys[0],'enable',confirmed=True)
        wake.change_usb(self.host,self.uid,keys[1],'enable')
        wake.change_usb(self.host,self.uid,keys[0],'restore')
        self.assertEqual(wake.read_text(power),'enabled')
        wake.change_usb(self.host,self.uid,keys[1],'restore')
        self.assertEqual(wake.read_text(power),'disabled')

    def test_physical_usb_reconnection_qualifies_without_hardware_wake(self):
        path, key = self.usb_pad(value=None)
        control = next(iter(self.host.inputs))
        (control/'event7').mkdir()
        self.assertEqual(self.row('USB')['state'],'Unsupported')
        found = self.host.resume_devices({},{}).get(Path('/dev/input/event7'))
        self.assertTrue(found.wake_allowed)
        self.assertEqual(found.key,key)
        with wake.edit_wake_monitor(self.home) as state:
            state['wakeDesired'] = {key:False}
        self.assertFalse(wake.allows_controller_wake(wake.wake_monitor_settings(self.home),key,found.receiver))
        settings = {'classifications':{key:{'classification':wake.GENERIC}}}
        self.assertFalse(self.host.resume_devices({},settings))

    def test_portable_rule_removal_restores_wake_after_a_port_change(self):
        source, _ = self.usb_pad()
        self.host.put(source/'serial','Portable5846')
        self.host.ports[source] = (*self.host.ports[source][:4],'Portable5846')
        hardware = wake.device_key('usb',*self.host.ports[source])
        key = self.row('USB')['id']
        wake.change_usb(self.host,self.uid,hardware,'enable')
        rule = next(self.host.rules.iterdir()).read_text()
        self.assertIn('ATTR{serial}=="Portable5846"',rule)
        self.assertNotIn('ID_PATH',rule)
        self.host.inputs.clear()
        (self.host.sysfs/'bus/usb/devices'/source.name).unlink()
        moved = self.host.usb(4,value='enabled')
        self.host.put(moved/'serial','Portable5846')
        self.host.ports[moved] = (*self.host.ports[moved][:4],'Portable5846')
        self.host.input(moved,8,'USB gamepad')
        self.assertEqual(self.row('USB')['id'],key)
        wake.change_device(self.home,key,'remove',host=self.host,confirmed=True,
                           apply_usb=lambda hardware,action:wake.change_usb(self.host,self.uid,hardware,action))
        self.assertEqual(wake.read_text(moved/'power/wakeup'),'disabled')
        self.assertFalse(list(self.host.rules.iterdir()))

    def test_hub_receiver_keeps_one_configurable_row_in_standby(self):
        hub = self.host.usb(2,value='enabled')
        self.host.put(hub/'bDeviceClass','09')
        receiver = self.host.usb('2.3',hub=hub,value=None)
        self.host.put(receiver/'bDeviceClass','00')
        control = self.host.input(receiver,1,'Wireless controller')
        row = self.row('USB')
        wake.change_controller_hub_wake(self.home,row,'disable')
        wake.set_game_mode_permission(self.home,row['id'],row['usbReceiver'],False,hub_receiver=row)
        self.host.inputs.remove(control)
        prop, port, vendor, _, serial = self.host.ports[receiver]
        standby = (prop,port,vendor,'4321',serial)
        self.host.ports[receiver] = standby
        self.host.put(receiver/'idProduct','4321')
        with patch.dict(wake.OBSERVED,clear=True):
            rows = self.rows()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['id'],row['id'])
        self.assertEqual(rows[0]['name'],'Wireless controller')
        self.assertFalse(rows[0]['enabled'])
        self.assertFalse(rows[0]['gameModeEnabled'])
        self.assertEqual(rows[0]['hubWake']['hardwareId'],wake.device_key('usb',*standby))
        wake.change_controller_hub_wake(self.home,rows[0],'enable')
        self.assertTrue(self.row('USB')['enabled'])
        self.assertFalse(self.row('USB')['gameModeEnabled'])
        self.assertEqual(wake.read_text(hub/'power/wakeup'),'enabled')

    def test_dedicated_hub_switch_controls_the_single_receiver_and_restores_hardware(self):
        hub = self.host.usb(2,value='enabled')
        self.host.put(hub/'bDeviceClass','09')
        self.host.put(hub/'maxchild','1')
        receiver = self.host.usb('2.1',hub=hub,value=None)
        self.host.input(receiver,1,'Wireless controller')
        row = self.row('USB')
        self.assertFalse(row['hubWake']['shared'])
        self.assertFalse(self.adapter_rows())

        def privileged(argv):
            index = argv.index('--usb')
            hub_id, action = argv[index+1:index+3]
            receiver_id = argv[argv.index('--controller')+1]
            wake.change_usb(self.host,self.uid,hub_id,action,controller=receiver_id)
            return subprocess.CompletedProcess(argv,0)

        with patch.object(wake.subprocess,'run',side_effect=privileged) as runner:
            with self.assertRaises(wake.PermissionNeeded):
                wake.change_controller_hub_wake(self.home,row,'disable')
            runner.assert_not_called()
            wake.change_controller_hub_wake(self.home,row,'disable',interactive=True)
        self.assertEqual(wake.read_text(hub/'power/wakeup'),'disabled')
        row = self.row('USB')
        self.assertTrue(row['gameModeEnabled'])
        self.assertFalse(row['enabled'])
        self.assertTrue(row['canRestore'])
        self.assertFalse(wake.receiver_wake_enabled(wake.wake_monitor_settings(self.home),row['usbReceiver']))
        with patch.object(wake.subprocess,'run',side_effect=privileged):
            wake.change_controller_hub_wake(self.home,row,'restore',interactive=True)
        self.assertEqual(wake.read_text(hub/'power/wakeup'),'enabled')
        self.assertTrue(self.row('USB')['enabled'])

    def test_kernel_without_a_recorded_wake_irq_is_an_unknown_source(self):
        import errno
        with patch.object(Path,'read_text',side_effect=OSError(errno.ENODATA,'No data available')):
            self.assertIsNone(wake.read_text(self.host.sysfs/'power/pm_wakeup_irq'))

    def test_suspend_mode_requires_unambiguous_desktop(self):
        for name, mode in [('KDE','desktop'),('gamescope','game'),('steam','game'),('',None),('other',None)]:
            with patch.object(wake,'command',return_value=name):
                self.assertEqual(wake.suspend_mode('5'),mode)
        with patch.object(wake,'command',side_effect=ValueError):
            self.assertIsNone(wake.suspend_mode('5'))

    def test_restart_steam_rechecks_original_unit(self):
        from unittest.mock import Mock
        spec = importlib.util.spec_from_file_location('steam_actions',Path(__file__).resolve().parents[1]/
            'sources/bcm-components/bcm-toolkit/bin/steam-actions.py')
        action = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(action)
        unit = 'gamescope-session-plus@steam.service'
        with patch.object(action,'gamescope_services',return_value=[unit]), patch.object(action,'cmd',side_effect=str), \
                patch.object(action.time,'sleep'), patch.object(action,'call',side_effect=[
                    Mock(stdout=b'abc'),None,Mock(stdout=b'def')]) as call:
            action.restart_steam()
            self.assertEqual(call.call_count,3)
        for after, expected in [([], 'start'),([unit],'restart'),(['other.service'],None),([unit,'other.service'],None)]:
            with patch.object(action,'gamescope_services',side_effect=[[unit],after]), \
                    patch.object(action,'cmd',side_effect=str), patch.object(action.time,'sleep'), \
                    patch.object(action,'call',return_value=Mock(stdout=b'abc\n')) as call:
                if expected:
                    action.restart_steam()
                else:
                    with self.assertRaises(RuntimeError):
                        action.restart_steam()
                commands = [c.args[0] for c in call.call_args_list if 'show' not in c.args[0]]
                self.assertEqual(commands,[['steam','-shutdown']]+([['systemctl','--user',expected,unit]] if expected else []))

    def test_locked_session_is_identified_without_requesting_unlock(self):
        with patch.object(wake,'command', side_effect=[
            'Plasma: 1 | Game Mode: 0','5','Active=yes\nRemote=no\nType=wayland\nLockedHint=yes'
        ]) as run:
            self.assertEqual(wake.active_desktop_session(Path('/fixture/session-switch')),('5',True))
        self.assertEqual(run.call_args.args[0],'loginctl')

    def scan_fixture(self, *, enabled=False, window=18):
        # A simulated BlueZ management socket, local unit directory and sudo boundary.
        transport = self.host.usb(1,value='enabled' if enabled else 'disabled')
        adapter = self.host.adapter(3,transport)
        for number,code in enumerate(('1812','1124'),1):
            pad = self.host.bluetooth(adapter,number)
            self.host.objects[pad][wake.DEVICE]['UUIDs'] = ['0000'+code+'-0000-1000-8000-00805F9B34FB']
        self.scan_writes = []
        self.ticks = 2048
        self.window = window
        self.address = self.host.objects[adapter][wake.ADAPTER]['Address']
        units = self.base/'units'
        units.mkdir()
        self.enterContext(patch.object(wake,'SCAN_DIR',units))

        def management(*args):
            if args == ('/usr/bin/systemctl','daemon-reload'):
                return ''
            self.assertEqual(args[:2],('/usr/bin/btmgmt','-i'))
            if args[3] == 'info':
                return f'  addr {self.address} version 11\n current settings: powered le bondable'
            if args[3] == 'read-sysconfig':
                return ''.join(f'Type: 0x{k:04x}\tLength: 02\tValue: {v.to_bytes(2,"little").hex()}\n'
                               for k,v in ((15,self.ticks),(16,self.window)))
            self.assertEqual(args[3:5],('set-sysconfig','-v'))
            self.assertTrue(args[5].startswith('000f:2:'))
            self.scan_writes.append((args[2],args[5]))
            self.ticks = int.from_bytes(bytes.fromhex(args[5][7:]),'little')
            return ''

        def privileged(args,**kwargs):
            self.assertEqual(args[:2],['/usr/bin/sudo','--'])
            self.assertEqual(args[-3],'--radio')
            wake.change_radio(self.host,self.uid,*args[-2:])
            return subprocess.CompletedProcess(args,0)

        self.enterContext(patch.object(wake,'command',side_effect=management))
        self.enterContext(patch.object(wake.subprocess,'run',side_effect=privileged))
        self.enterContext(patch.object(self.host,'scan_available',True))
        return transport, [r['id'] for r in self.rows()]

    def configure_pad(self,key,action):
        return wake.change_device(self.home,key,action,host=self.host,interactive=True)

    def test_first_adapter_enable_isolates_dormant_controller_grants(self):
        _, (first, second) = self.scan_fixture()
        for obj in self.host.objects.values():
            if wake.DEVICE in obj:
                obj[wake.DEVICE]['WakeAllowed'] = True
        mouse = self.host.bluetooth('/org/bluez/hci3',9,allowed=True,appearance=0x03C2)
        def states():
            return {r['id']:r['enabled'] for r in self.rows() if r['id'] in (first,second)}
        self.configure_pad(first,'enable')
        self.assertEqual(states(),{first:True,second:False})
        self.assertTrue(self.host.objects[mouse][wake.DEVICE]['WakeAllowed'])
        self.assertTrue(wake.bt_records(self.home)[second]['original'])
        self.configure_pad(second,'enable')
        self.assertEqual(states(),{first:True,second:True})
        self.configure_pad(first,'disable')
        self.assertEqual(states(),{first:False,second:True})

    def test_one_setup_for_existing_permissions_never_changes_pairing_policy(self):
        transport,keys = self.scan_fixture(enabled=True)
        for obj in self.host.objects.values():
            if wake.DEVICE in obj:
                obj[wake.DEVICE]['WakeAllowed'] = True
        self.host.bluetooth('/org/bluez/hci3',9,allowed=True,appearance=0x03C2)
        other = self.host.adapter(7,self.host.usb(4,value='enabled'))
        self.host.bluetooth(other,3,allowed=True)
        adapter = self.adapter_rows()[0]
        self.assertCountEqual(adapter['setupControllers'],keys)
        wake.change_radio(self.host,self.uid,adapter['id'],'setup',authorized=keys)
        self.assertFalse(self.host.writes)
        self.assertNotIn('setupControllers',self.adapter_rows()[0])
        self.assertEqual(self.ticks,256)
        self.configure_pad(keys[0],'restore')
        self.assertEqual(self.ticks,256)
        self.configure_pad(keys[1],'restore')
        self.assertEqual(self.ticks,2048)
        self.assertFalse(self.host.writes)

    def test_unsupported_scan_write_preserves_ordinary_wake(self):
        transport,(key,_) = self.scan_fixture()
        with patch.object(wake,'set_scan',side_effect=ValueError('Rejected')):
            self.configure_pad(key,'enable')
        self.assertTrue(self.row('Bluetooth')['enabled'])
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'enabled')
        self.assertNotIn('interval',self.adapter_rows()[0])
        self.assertFalse((wake.SCAN_DIR/wake.SCAN_UNIT).exists())
        self.configure_pad(key,'disable')
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'disabled')

    def test_controller_switch_shares_adapter_scan_and_restores_last(self):
        transport,(le,classic) = self.scan_fixture()
        self.assertTrue(all(r['canToggle'] and not r['enabled'] for r in self.rows()))
        self.configure_pad(classic,'enable')
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'enabled')
        self.assertEqual(self.scan_writes,[('3','000f:2:0001')])
        self.assertTrue((wake.SCAN_DIR/'sleep.target.wants'/wake.SCAN_UNIT).is_file())
        adapter = self.adapter_rows()[0]
        self.assertEqual(adapter['interval'],160)
        self.assertFalse(adapter['canRestore'])
        self.configure_pad(le,'enable')
        self.configure_pad(le,'retry')
        self.assertEqual(len(self.scan_writes),1)
        self.assertTrue(all(r['enabled'] and r['canRestore'] for r in self.rows()))
        self.configure_pad(classic,'disable')
        self.assertEqual(self.ticks,256)
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'enabled')
        self.configure_pad(le,'restore')
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'disabled')
        self.assertFalse(wake.cleanup_pending(self.host,self.home,self.uid))
        self.assertEqual(self.scan_writes[-1],('3','000f:2:0008'))
        self.assertFalse((wake.SCAN_DIR/wake.SCAN_UNIT).exists())
        self.assertFalse(list(self.host.usb_state.iterdir()))

    def test_scan_hook_stages_controller_audio_helper_for_isolated_python(self):
        transport,(key,_) = self.scan_fixture()
        self.configure_pad(key,'enable')
        script = self.host.usb_state/'wake-scan.py'
        helper = self.host.usb_state/'controller_bt_audio.py'
        self.assertTrue(script.is_file())
        self.assertTrue(helper.is_file())
        self.assertEqual(helper.read_bytes(), (wake.Path(wake.controller_bt_audio.__file__)).read_bytes())
        process = subprocess.Popen(
            [sys.executable,'-I','-B',str(script),'--help'],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out, err = process.communicate(timeout=10)
        self.assertEqual(process.returncode,0,err)
        self.assertIn('usage:',out.lower())
        self.assertNotIn('ModuleNotFoundError',err)
        self.configure_pad(key,'restore')
        self.assertFalse(script.exists() or helper.exists())

    def test_privileged_helper_runs_from_isolated_temporary_staging(self):
        with tempfile.TemporaryDirectory() as work:
            staged = Path(work)
            (staged/'wake_on_controller.py').write_bytes(
                (Path(wake.__file__)).read_bytes())
            (staged/'controller_bt_audio.py').write_bytes(
                (Path(wake.controller_bt_audio.__file__)).read_bytes())
            process = subprocess.run(
                [sys.executable,'-I','-B',str(staged/'wake_on_controller.py'),'--help'],
                capture_output=True,text=True,timeout=10,cwd=work)
            self.assertEqual(process.returncode,0,process.stderr)
            self.assertNotIn('ModuleNotFoundError',process.stderr)

    def test_scan_edit_reboot_reset_and_cleanup_keep_external_adapter(self):
        transport,(key,other) = self.scan_fixture(enabled=True)
        self.configure_pad(key,'enable')
        adapter = self.adapter_rows()[0]['id']
        wake.change_radio(self.host,self.uid,adapter,'240')
        self.assertEqual(self.ticks,384)
        self.configure_pad(other,'enable')
        self.assertEqual(self.adapter_rows()[0]['interval'],240)
        self.ticks = 2048
        wake.prepare_sleep(self.host)
        self.assertEqual(self.ticks,384)
        wake.prepare_sleep(self.host)
        self.assertEqual(len(self.scan_writes),3)
        wake.change_radio(self.host,self.uid,adapter,'default')
        self.assertEqual(self.ticks,256)
        self.ticks = 320
        wake.prepare_sleep(self.host)
        wake.cleanup(self.home,host=self.host)
        self.assertEqual(self.ticks,320)
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'enabled')
        self.assertFalse(wake.cleanup_pending(self.host,self.home,self.uid))

    def test_scan_rejects_bad_interval_wrong_adapter_and_unowned_unit(self):
        transport,(key,_) = self.scan_fixture()
        for value in (True,0,'160',1.25,163,10245):
            with self.assertRaises(ValueError):
                wake.scan_ticks(value)
        unit = wake.SCAN_DIR/wake.SCAN_UNIT
        unit.write_text('other owner')
        with self.assertRaisesRegex(ValueError,'outside Bazzite Companion'):
            self.configure_pad(key,'enable')
        self.assertEqual(unit.read_text(),'other owner')
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'disabled')
        self.assertEqual(self.ticks,2048)
        unit.unlink()
        self.configure_pad(key,'enable')
        with self.assertRaisesRegex(ValueError,'at least'):
            wake.change_radio(self.host,self.uid,self.adapter_rows()[0]['id'],'10')
        self.ticks = 2048
        self.address = '02:00:00:00:FF:EE'
        wake.prepare_sleep(self.host)
        self.assertEqual(self.ticks,2048)

    def test_bluez_denial_rolls_back_automatic_adapter_and_scan(self):
        transport,(key,_) = self.scan_fixture()
        self.host.ignore_bluetooth = True
        with self.assertRaisesRegex(ValueError,'did not apply'):
            self.configure_pad(key,'enable')
        self.assertFalse(wake.cleanup_pending(self.host,self.home,self.uid))
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'disabled')
        self.assertEqual(self.ticks,2048)

    def test_no_le_scan_keeps_basic_adapter_wake(self):
        transport,(key,_) = self.scan_fixture()
        self.host.scan_available = False
        self.configure_pad(key,'enable')
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'enabled')
        self.assertNotIn('interval',self.adapter_rows()[0])
        self.assertFalse(self.scan_writes)
        self.assertFalse((wake.SCAN_DIR/wake.SCAN_UNIT).exists())
        self.configure_pad(key,'disable')
        self.assertEqual(wake.read_text(transport/'power/wakeup'),'disabled')

    def test_bluetooth_hid_services_describe_policy_without_claiming_wake(self):
        adapter = self.host.adapter(0,self.host.usb(1,value='enabled'))
        for number,code in enumerate(('1812','1124'),1):
            pad = self.host.bluetooth(adapter,number,allowed=True,appearance=0x03c4 if number==1 else 0)
            props = self.host.objects[pad][wake.DEVICE]
            props['UUIDs'] = ['0000'+code+'-0000-1000-8000-00805F9B34FB']
            if number == 2:
                props['Class'] = 0x0508
        devices = self.rows()
        self.assertEqual(len(devices),2)
        for label in ('HID over LE','Classic HID'):
            row, = [item for item in devices if label in item['diagnostic']]
            self.assertEqual(row['classification'],wake.CONTROLLER)
            self.assertEqual(row['state'],'Enabled')
            self.assertFalse(row['connected'])
            self.assertIn('Physical wake depends',row['diagnostic'])
        # A keyboard or mouse can also advertise HID over GATT.
        props['Appearance'] = 0x03c2
        props.pop('Class')
        self.assertEqual(wake.bluetooth_class(props,set()),wake.GENERIC)

    def test_bluez_detects_powered_off_pads_separately_by_adapter(self):
        p1 = self.host.usb(1, value='enabled')
        p2 = self.host.usb(2, value='enabled')
        a1 = self.host.adapter(0, p1)
        a2 = self.host.adapter(1, p2)
        self.host.bluetooth(a1, 1)
        classic = self.host.bluetooth(a2, 1, appearance=0, allowed=True)
        self.host.objects[classic][wake.DEVICE]['Class'] = 0x0508
        self.host.bluetooth(a2, 2, appearance=0x03C1)
        self.assertEqual(sum(row['classification'] == wake.GENERIC for row in self.rows()),1)
        devices = [row for row in self.rows() if row['classification'] == wake.CONTROLLER]
        self.assertEqual(len(devices), 2)
        self.assertEqual({d['state'] for d in devices}, {'Enabled', 'Disabled'})
        self.assertEqual(len({d['id'] for d in devices}), 2)
        self.assertTrue(all(d['canToggle'] and not d['connected'] for d in devices))

    def test_connected_bluetooth_uses_kernel_identity_and_requires_pairing(self):
        transport = self.host.usb(1, value='enabled')
        adapter = self.host.adapter(0, transport)
        path = self.host.bluetooth(adapter, 1, appearance=0, connected=True, paired=False)
        addr = self.host.objects[path][wake.DEVICE]['Address']
        self.host.input(transport, 3, 'Gamepad', bus='0005', uniq=addr)
        row = self.row('Bluetooth')
        self.assertTrue(row['connected'])
        self.assertFalse(row['canToggle'])
        self.assertEqual(row['state'], 'Requires Configuration')
        self.assertEqual(len(self.rows()), 1)

    def test_bluetooth_native_change_verifies_and_restores_original(self):
        path, key = self.bt_pair()
        wake.change_bluetooth(self.host, self.home, key, 'enable')
        self.assertTrue(self.host.bluez_value(path))
        self.assertTrue(self.row('Bluetooth')['canRestore'])
        self.assertEqual(self.row('Bluetooth')['state'], 'Enabled')
        self.assertFalse(self.row('Bluetooth')['wakeVerified'])
        wake.change_bluetooth(self.host, self.home, key, 'enable')
        self.assertEqual(self.host.writes, [(path, True)])
        wake.change_bluetooth(self.host, self.home, key, 'disable')
        self.assertFalse(self.host.bluez_value(path))
        self.assertFalse(wake.state_file(self.home).exists())

    def test_bluetooth_denied_write_leaves_no_preference_then_admin_retry(self):
        path, key = self.bt_pair()
        self.host.deny_bluetooth = True
        with self.assertRaises(wake.PermissionNeeded):
            wake.change_bluetooth(self.host, self.home, key, 'enable')
        self.assertFalse(wake.bt_records(self.home))
        wake.change_bluetooth(self.host, self.home, key, 'enable', elevated=True)
        self.assertTrue(wake.bt_records(self.home)[key]['desired'])
        self.assertTrue(self.host.bluez_value(path))

    def test_bluetooth_readback_mismatch_is_an_error(self):
        _, key = self.bt_pair()
        self.host.ignore_bluetooth = True
        with self.assertRaisesRegex(ValueError, 'did not apply'):
            wake.change_bluetooth(self.host, self.home, key, 'enable')
        self.assertFalse(wake.bt_records(self.home))

    def test_bluetooth_wake_allowed_does_not_override_adapter_capability(self):
        transport = self.host.usb(1, value='disabled')
        adapter = self.host.adapter(0, transport)
        self.host.bluetooth(adapter, 1, allowed=True)
        row = self.row('Bluetooth')
        self.assertEqual(row['state'], 'Requires Configuration')
        with self.assertRaisesRegex(ValueError, 'shared'):
            wake.change_bluetooth(self.host, self.home, row['id'], 'enable')
        self.assertEqual(self.host.writes, [])
        (transport/'power/wakeup').unlink()
        self.assertEqual(self.row('Bluetooth')['state'], 'Unsupported')

    def test_bluetooth_without_property_is_unsupported_with_known_wake_path(self):
        _, key = self.bt_pair(allowed=None)
        row = self.row('Bluetooth')
        self.assertFalse(row['canToggle'])
        self.assertEqual(row['state'], 'Unsupported')
        with self.assertRaisesRegex(ValueError, 'WakeAllowed'):
            wake.change_bluetooth(self.host, self.home, key, 'enable')

    def test_adapter_wake_is_persistent_and_only_changes_the_selected_adapter(self):
        first = self.host.usb(1)
        other = self.host.usb(2)
        adapter = self.host.adapter(0, first)
        self.host.adapter(1, other)
        pad = self.host.bluetooth(adapter, 1)
        already_allowed = self.host.bluetooth(adapter, 2, appearance=0x03C2, allowed=True)
        key = self.adapter_rows()[0]['id']
        self.assertTrue(self.adapter_rows()[0]['canEnable'])
        self.assertEqual(self.row('Bluetooth')['state'], 'Requires Configuration')
        wake.change_usb(self.host, self.uid, key, 'enable')
        wake.change_usb(self.host, self.uid, key, 'enable')
        self.assertEqual(self.host.writes, [(first, True)])
        self.assertEqual(wake.read_text(other/'power/wakeup'), 'disabled')
        self.assertEqual(wake.read_text(self.host.pci/'power/wakeup'), 'enabled')
        self.assertFalse(self.host.bluez_value(pad))
        self.assertTrue(self.host.bluez_value(already_allowed))
        self.assertTrue(self.row('Bluetooth')['canToggle'])
        rule, = self.host.rules.glob('*.rules')
        self.assertIn('ENV{ID_PATH}=="pci-test-usb-0:1"', rule.read_text())
        self.assertTrue(self.adapter_rows()[0]['canRestore'])
        wake.change_usb(self.host, self.uid, key, 'restore')
        self.assertEqual(wake.read_text(first/'power/wakeup'), 'disabled')
        self.assertFalse(rule.exists())

    def test_adapter_wake_rejects_a_shared_hub_or_blocked_pci_path(self):
        transport = self.host.usb(1)
        self.host.adapter(0, transport)
        self.host.put(self.host.pci/'power/wakeup', 'disabled')
        row, = self.adapter_rows()
        self.assertEqual(row['state'], 'Requires Configuration')
        self.assertFalse(row['canEnable'])
        with self.assertRaisesRegex(ValueError, 'upstream PCI'):
            wake.change_usb(self.host, self.uid, row['id'], 'enable')
        self.host.put(transport/'bDeviceClass', '09')
        hub = next(row for row in self.adapter_rows() if row['present'])
        self.assertEqual(hub['state'], 'Unsupported')
        self.assertFalse(hub['canEnable'])
        self.assertEqual(self.host.writes, [])

    def test_unplugged_adapter_cleanup_removes_the_managed_rule(self):
        transport = self.host.usb(1)
        adapter = self.host.adapter(0, transport)
        row, = self.adapter_rows()
        key = row['id']
        wake.change_usb(self.host, self.uid, key, 'enable')
        del self.host.objects[adapter]
        (self.host.sysfs/'bus/usb/devices'/transport.name).unlink()
        row, = self.adapter_rows()
        self.assertEqual(row['state'], 'Disconnected')
        self.assertTrue(row['canRestore'])

        def sudo(argv, check):
            self.assertTrue(check)
            self.assertEqual(argv[-3:], ['--usb', key, 'restore'])
            wake.change_usb(self.host, self.uid, key, 'restore')

        with patch.object(wake.subprocess, 'run', side_effect=sudo) as runner:
            wake.cleanup(self.home, host=self.host)
            runner.assert_called_once()
        self.assertFalse(wake.cleanup_pending(self.host, self.home, self.uid))
        self.assertEqual(list(self.host.rules.iterdir()), [])

    def test_usb_shared_receiver_is_one_wake_target(self):
        receiver = self.host.usb(3, name='Shared receiver')
        self.host.input(receiver, 1, 'Pad one')
        self.host.input(receiver, 2, 'Pad two')
        self.host.input(self.host.sysfs/'devices/virtual', 3, 'Virtual pad')
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['connection'], 'Wireless receiver')
        self.assertCountEqual(rows[0]['names'], ['Pad one', 'Pad two'])
        self.assertTrue(rows[0]['canToggle'])

    def test_usb_native_receiver_driver_is_visible_with_no_connected_pad(self):
        receiver = self.host.usb(3, name='Shared receiver')
        interface = receiver/'1-3:1.0'
        self.host.put(interface/'bInterfaceProtocol', '81')
        self.host.link(interface/'driver', self.host.sysfs/'bus/usb/drivers/xpad')
        self.host.link(self.host.sysfs/'bus/usb/devices'/interface.name, interface)
        self.assertEqual(self.row('Wireless receiver')['name'], 'Shared receiver')

    def test_usb_persistence_and_duplicate_prevention(self):
        path, key = self.usb_pad()
        for _ in range(2):
            wake.change_usb(self.host, self.uid, key, 'enable')
        rules = list(self.host.rules.iterdir())
        self.assertEqual(len(rules), 1)
        self.assertEqual(self.host.reloads, 1)
        self.assertEqual(self.host.writes, [(path, True)])
        text = rules[0].read_text()
        self.assertIn('ENV{ID_PATH}=="pci-test-usb-0:3"', text)
        self.assertIn('ATTR{idVendor}=="1234", ATTR{idProduct}=="5678"', text)
        self.assertIn('TEST!="serial"', text)
        self.assertNotIn('RUN', text)
        self.host.put(path/'power/wakeup', 'disabled')
        self.assertEqual(self.row('USB')['state'], 'Requires Configuration')
        wake.change_usb(self.host, self.uid, key, 'enable')
        self.assertEqual(self.host.reloads, 1)
        wake.change_usb(self.host, self.uid, key, 'disable')
        self.assertEqual(list(self.host.rules.iterdir()), [])
        self.assertFalse(self.host.usb_state.exists())
        self.assertEqual(wake.read_text(path/'power/wakeup'), 'disabled')

    def test_usb_disable_and_restore_original_enabled_policy(self):
        path, key = self.usb_pad(value='enabled')
        wake.change_usb(self.host, self.uid, key, 'disable')
        self.assertEqual(list(self.host.rules.iterdir()), [])
        self.assertEqual(wake.read_text(path/'power/wakeup'), 'disabled')
        wake.change_usb(self.host, self.uid, key, 'restore')
        self.assertEqual(wake.read_text(path/'power/wakeup'), 'enabled')
        self.assertFalse(self.host.usb_state.exists())

    def test_usb_rejects_non_owner_and_preserves_modified_rule(self):
        _, key = self.usb_pad()
        rule = self.host.rules/(wake.RULE_PREFIX + key + '.rules')
        rule.write_text('# administrator policy\n')
        with self.assertRaisesRegex(ValueError, 'outside the Manager'):
            wake.change_usb(self.host, self.uid, key, 'enable')
        self.assertEqual(rule.read_text(), '# administrator policy\n')
        rule.unlink()
        wake.change_usb(self.host, self.uid, key, 'enable')
        with self.assertRaisesRegex(ValueError, 'another desktop account'):
            wake.change_usb(self.host, self.uid + 1, key, 'restore')
        rule.write_text('# altered policy\n')
        with self.assertRaisesRegex(ValueError, 'outside the Manager'):
            wake.change_usb(self.host, self.uid, key, 'restore')
        self.assertEqual(rule.read_text(), '# altered policy\n')

    def test_usb_permission_failure_rolls_back_state_and_rule(self):
        _, key = self.usb_pad()
        self.host.deny_usb = True
        with self.assertRaises(PermissionError):
            wake.change_usb(self.host, self.uid, key, 'enable')
        self.assertFalse(self.host.usb_state.exists())
        self.assertEqual(list(self.host.rules.iterdir()), [])

    def test_usb_unsupported_and_missing_stay_distinct(self):
        path, _ = self.usb_pad(value=None)
        self.assertEqual(self.row('USB')['state'], 'Unsupported')
        self.host.inputs.clear()
        (self.host.sysfs/'bus/usb/devices'/path.name).unlink()
        self.assertEqual(self.row('USB')['state'], 'Disconnected')
        self.assertFalse(self.row('USB')['canToggle'])

    def test_unplugged_usb_rule_and_bluetooth_preference_are_cleaned_up(self):
        bt, bt_key = self.bt_pair()
        usb, usb_key = self.usb_pad()
        wake.change_bluetooth(self.host, self.home, bt_key, 'enable')
        wake.change_usb(self.host, self.uid, usb_key, 'enable')
        self.host.inputs.clear()
        (self.host.sysfs/'bus/usb/devices'/usb.name).unlink()
        self.assertTrue(self.row('USB')['canRestore'])

        def sudo(argv, check):
            self.assertTrue(check)
            self.assertEqual(argv[-3:], ['--usb', usb_key, 'restore'])
            wake.change_usb(self.host, self.uid, usb_key, 'restore')

        with patch.object(wake.subprocess, 'run', side_effect=sudo) as runner:
            wake.cleanup(self.home, host=self.host)
            wake.cleanup(self.home, host=self.host)
            runner.assert_called_once()
        self.assertFalse(self.host.bluez_value(bt))
        self.assertFalse(wake.cleanup_pending(self.host, self.home, self.uid))
        self.assertEqual(list(self.host.rules.iterdir()), [])

    def test_unavailable_bluetooth_adapter_keeps_restore_record(self):
        path, key = self.bt_pair()
        wake.change_bluetooth(self.host, self.home, key, 'enable')
        objects = self.host.objects
        self.host.objects = {}
        self.assertEqual(self.row('Bluetooth')['state'], 'Disconnected')
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            wake.cleanup(self.home, host=self.host)
        self.host.objects = objects
        self.assertTrue(self.host.bluez_value(path))
        wake.cleanup(self.home, host=self.host)
        self.assertFalse(self.host.bluez_value(path))

    def test_forgetting_a_bluetooth_pair_discards_saved_state(self):
        path, key = self.bt_pair()
        wake.change_bluetooth(self.host, self.home, key, 'enable')
        del self.host.objects[path]
        wake.cleanup(self.home, host=self.host)
        self.assertFalse(wake.state_file(self.home).exists())

    def test_no_suspend_state_blocks_enable_without_invoking_sleep(self):
        _, key = self.usb_pad()
        self.host.put(self.host.sysfs/'power/state', 'disk')
        self.assertEqual(self.row('USB')['state'], 'Unsupported')
        self.assertFalse(self.row('USB')['canToggle'])
        with self.assertRaisesRegex(ValueError, 'suspend support'):
            wake.change_usb(self.host, self.uid, key, 'enable')

    def test_missing_native_prerequisite_does_not_install_system_components(self):
        with patch.object(wake, 'native_dependencies', return_value={
            'BlueZ': False, 'systemd': True, 'D-Bus': False, 'sysfs': True,
        }), patch.object(wake.subprocess, 'run') as command:
            self.assertEqual(wake.missing_packages(), [])
            command.assert_not_called()

    def test_only_confirmed_missing_bluez_is_offered_with_a_physical_adapter(self):
        packages = {'BlueZ': False, 'systemd': True, 'D-Bus': True, 'sysfs': True}
        missing = subprocess.CompletedProcess(['rpm'], 1, b'', b'')
        with patch.object(wake, 'native_dependencies', return_value=packages), \
                patch.object(wake.shutil, 'which', return_value='/usr/bin/rpm'), \
                patch.object(wake.subprocess, 'run', return_value=missing) as query:
            self.assertEqual(wake.missing_packages(sysfs=self.host.sysfs), [])
            query.assert_not_called()
            self.host.adapter(0, self.host.usb(1, value='enabled'))
            self.assertEqual(wake.missing_packages(sysfs=self.host.sysfs), ['bluez'])
            self.assertEqual(wake.missing_packages(bluez_available=True, sysfs=self.host.sysfs), [])
            query.assert_called_once()

    def test_permission_error_from_busctl_is_recognized(self):
        denial = subprocess.CompletedProcess(['busctl'], 1, '', 'Call failed: Access denied')
        with patch.object(wake.subprocess, 'run', return_value=denial):
            with self.assertRaises(wake.PermissionNeeded):
                wake.command('/usr/bin/busctl')

    def test_desktop_switch_routes_only_current_targets(self):
        archive = build_pyz(current_version(), self.base)
        payload = self.base/'payload'
        release_manager.extract_payload(archive, payload)
        manager = manager_fixture.load_manager(payload)
        path, key = self.bt_pair()
        with patch.object(manager.core, 'HOME', self.home), patch.object(wake, 'Host', return_value=self.host), \
                patch.object(release_manager, 'installation_lock', side_effect=nullcontext):
            with self.assertRaisesRegex(ValueError, 'valid wake operation'):
                manager.manager_wake.wake_change(key, 'suspend')
            with self.assertRaisesRegex(ValueError, 'unavailable'):
                manager.manager_wake.wake_change('bt-' + '0'*32, 'enable')
            manager.manager_wake.wake_change(key, 'enable')
            self.assertTrue(self.host.bluez_value(path))
            with patch.object(manager.manager_wake,'wake_reader_available',return_value=True), \
                    patch.object(manager.manager_wake,'wake_switch_available',return_value=True), \
                    patch.object(manager.core,'installed_backend_at_least',return_value=True), \
                    patch.object(manager.core,'_fresh_status',return_value='active'), \
                    patch.object(manager.core,'script_check',return_value={'code':0}) as service:
                original = self.row('Bluetooth')['name']
                manager.manager_wake.wake_device_action(key,'rename',name='  Living Room DS4  ')
                self.assertEqual(self.row('Bluetooth')['name'],'Living Room DS4')
                self.assertEqual(self.row('Bluetooth')['originalName'],original)
                self.assertEqual(self.host.objects[path][wake.DEVICE]['Alias'],original)
                with self.assertRaisesRegex(ValueError,'printable'):
                    manager.manager_wake.wake_device_action(key,'rename',name='unsafe\nname')
                manager.manager_wake.wake_device_action(key,'rename',name='')
                self.assertEqual(self.row('Bluetooth')['name'],original)
                manager.manager_wake.wake_device_action(key,'classify',name=wake.GENERIC)
                self.assertEqual(self.row('Bluetooth')['classification'],wake.GENERIC)
                self.assertFalse(wake.bluetooth_wake_peers(
                    self.host,self.host.objects,self.host.inputs,wake.wake_monitor_settings(self.home)))
                self.host.objects[path][wake.DEVICE]['Connected'] = False
                self.assertTrue(self.row('Bluetooth')['manualClassification'])
                manager.manager_wake.wake_device_action(key,'classify',name='Automatic')
                self.assertEqual(self.row('Bluetooth')['classification'],wake.CONTROLLER)
                manager.manager_wake.wake_device_action(key,'session',False)
                self.assertFalse(self.row('Bluetooth')['gameModeEnabled'])
                manager.manager_wake.wake_device_action(key,'test')
                self.assertEqual(self.row('Bluetooth')['testStatus'],'pending')
                self.assertFalse(wake.switch_on_wake_path(self.home).is_file())
                service.assert_called_once_with(
                    ['systemctl','--user','restart','bcm-controller-gamepads.service'],8)
            self.host.deny_bluetooth = True
            with patch.object(manager.manager_wake, 'wake_terminal', return_value={'jobToken': 'stub'}) as launch:
                self.assertEqual(manager.manager_wake.wake_change(key, 'disable'), {'jobToken': 'stub'})
            self.assertEqual(launch.call_args.args[0][-3:], ['--desktop-device', key, 'disable'])
            second = self.host.usb(2)
            self.host.adapter(1, second)
            adapter = next(row for row in self.adapter_rows() if row['canEnable'])
            with patch.object(manager.manager_wake, 'wake_terminal', return_value={'jobToken': 'stub'}) as launch:
                with self.assertRaisesRegex(ValueError, 'Confirm'):
                    manager.manager_wake.wake_change(adapter['id'], 'enable')
                launch.assert_not_called()
                self.assertEqual(manager.manager_wake.wake_change(adapter['id'], 'enable', True), {'jobToken': 'stub'})
                self.assertEqual(launch.call_args.args[0][-3:], ['--desktop-usb', adapter['id'], 'enable'])
            hub = self.host.usb(4,value='enabled')
            self.host.put(hub/'bDeviceClass','09')
            receiver = self.host.usb('4.3',hub=hub,value=None)
            self.host.input(receiver,1,'Wireless controller')
            row = self.row('USB')
            with patch.object(manager.manager_wake,'wake_terminal') as launch:
                result = manager.manager_wake.wake_change(row['id'],'disable')
                self.assertIn('Hardware wake remains enabled',result['message'])
                launch.assert_not_called()
            self.assertFalse(self.row('USB')['enabled'])
            self.assertEqual(wake.read_text(hub/'power/wakeup'),'enabled')

    def test_full_uninstall_keeps_only_pending_wake_record_when_restore_fails(self):
        self.enterContext(patch.object(reset_tool.release_manager,'timer_state',return_value=False))
        state = wake.state_file(self.home)
        state.parent.mkdir(parents=True,exist_ok=True)
        state.write_text('{}')
        settings = state.with_name('settings.json')
        settings.touch()
        with (patch.object(reset_tool,'admin_removals',return_value=[]),
              patch.object(reset_tool,'execute',return_value=True),
              patch.object(reset_tool.decky_installer,'plugin_removals',return_value=[]),
              patch.object(reset_tool,'remaining_managed_units',return_value=[]),
              patch.object(reset_tool.controller_bt_audio,'cleanup'),
              patch.object(wake,'cleanup',side_effect=ValueError('Reconnect Bluetooth adapter'))):
            self.assertEqual(reset_tool.apply('complete', self.home, 'example'), 1)
        self.assertTrue(state.exists())
        self.assertFalse(settings.exists())

    def test_selective_uninstall_stops_before_removal_if_wake_restore_fails(self):
        plan = dict(selected=['controllers'], admin_paths=[], system_services=[])
        with patch.object(selective_uninstall, 'removal_plan', return_value=plan),                 patch.object(selective_uninstall, 'remove_owned') as remove_file,                 patch.object(selective_uninstall.os, 'geteuid', return_value=1000),                 patch.object(wake, 'cleanup', side_effect=ValueError('Reconnect Bluetooth adapter')):
            with self.assertRaisesRegex(ValueError, 'cleanup failed'):
                selective_uninstall.remove(plan)
            remove_file.assert_not_called()

    def test_removing_remote_keeps_controller_audio(self):
        plan = dict(selected=['bcm-remote'], remaining=['controllers'], admin_paths=[], system_services=[],
                    user_services=[], user_paths=[], files=[], decky=False)
        self.assertNotIn('Stop Bluetooth controller audio', selective_uninstall.preview(plan))
        with (patch.object(selective_uninstall, 'removal_plan', return_value=plan),
              patch.multiple(selective_uninstall, HOME=self.home, CONF=self.home/'conf'),
              patch.object(selective_uninstall.os, 'geteuid', return_value=1000),
              patch.object(selective_uninstall.controller_bt_audio, 'cleanup') as audio_cleanup,
              patch('remote_streaming.stop_and_restore') as stop_stream,
              patch('wake_on_lan.cleanup'), patch('remote_tailscale.remove'), patch('remote_access.connection')):
            selective_uninstall.remove_locked(plan)
            stop_stream.assert_called_once()
            audio_cleanup.assert_not_called()

    def test_selective_uninstall_stops_bluetooth_audio_for_controllers(self):
        plan = dict(selected=['controllers'], admin_paths=[], system_services=[],
                    user_services=[], user_paths=[], files=[], decky=False)
        conf = self.home / '.config' / 'bazzite-companion-manager'
        conf.mkdir(parents=True, exist_ok=True)
        manifest = conf / 'components.json'
        manifest.write_text(json.dumps({'components': ['ssh', 'controller-runtime'], 'files': {}}))
        with patch.object(selective_uninstall, 'removal_plan', return_value=plan), \
                patch.object(selective_uninstall, 'CONF', conf), \
                patch.object(selective_uninstall, 'HOME', self.home), \
                patch.object(selective_uninstall, 'remove_owned') as remove_file, \
                patch.object(selective_uninstall.os, 'geteuid', return_value=1000), \
                patch.object(selective_uninstall, 'execute', return_value=True), \
                patch.object(selective_uninstall.controller_bt_audio, 'cleanup') as audio_cleanup, \
                patch.object(wake, 'cleanup'):
            selective_uninstall.remove_locked(plan)
            self.assertEqual(json.loads(manifest.read_text())['components'], ['ssh'])
            audio_cleanup.assert_called_once_with(self.home)
            remove_file.assert_not_called()


class ControllerBatteryTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.base/'home'
        self.host = FakeHost(self.base)
        self.sysfs = self.host.sysfs
        self.power = self.sysfs/'class'/'power_supply'
        self.power.mkdir(parents=True)
        self.enterContext(patch.dict(wake.OBSERVED, clear=True))
        self.enterContext(patch.object(wake, 'native_dependencies', return_value={
            'systemd': True, 'D-Bus': True, 'udev': True, 'BlueZ': True, 'bluetoothctl': True, 'sysfs': True,
        }))
        self.enterContext(patch.object(host_dependencies, 'deployment_snapshot',
                                       return_value=unavailable_deployment()))

    @staticmethod
    def write(path, values):
        path.mkdir(parents=True, exist_ok=True)
        for key, value in values.items():
            (path/key).write_text(str(value) + '\n', encoding='utf-8')
        return path

    def supply(self, entry, **values):
        return self.write(self.power/entry, values)

    def usb_controller(self, port, name, *, value='enabled'):
        path = self.host.usb(port, value=value, name=name)
        self.host.input(path, port, name)
        return path

    def usb_battery(self, usb_path, entry, **values):
        folder = self.write(usb_path/'power_supply'/entry, values)
        (self.power/entry).symlink_to(folder)
        return folder

    def bt_battery(self, entry, address, **values):
        hid = self.sysfs/'devices'/'virtual'/'misc'/'uhid'/f'0005:054C:0CE6.{len(list(self.power.iterdir()))+1:04d}'
        folder = self.write(hid/'power_supply'/entry, values)
        self.host.put(hid/'uevent', f'HID_UNIQ={address}')
        (self.power/entry).symlink_to(folder)
        return folder

    def rows(self):
        return wake.inventory(self.host, self.home)['devices']

    def row_named(self, name):
        return next(row for row in self.rows() if row['name'] == name)

    def classify(self, row, name):
        with wake.edit_wake_monitor(self.home) as state:
            saved = state.setdefault('classifications', {})
            if name == 'Automatic':
                saved.pop(row['id'], None)
            else:
                saved[row['id']] = {'classification': name, 'device': {
                    'name': row['originalName'], 'connection': row['connection'], 'names': row['names'],
                    'automatic': row['automaticClassification'], 'usbModel': row['usbModel'],
                    'usbReceiver': row.get('usbReceiver')}}

    def records(self):
        return wake.controller_batteries(host=self.host, home=self.home)

    def test_reports_only_classified_controllers_without_main_power(self):
        sony_usb = self.usb_controller(3, 'DualSense Wireless Controller')
        self.usb_battery(sony_usb, 'sony_controller_battery_0', scope='Device', type='Battery',
                         name='DualSense Wireless Controller', model_name='Sony DualSense',
                         capacity=73, status='Charging')
        generic_usb = self.usb_controller(5, 'Generic Gamepad')
        self.usb_battery(generic_usb, 'generic_pad', scope='Device', type='Battery',
                         name='Generic Gamepad', model_name='Generic Pad', capacity=100, status='Full')
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        pad = self.host.bluetooth(adapter, 1, appearance=0x03C4, allowed=True, connected=True)
        props = self.host.objects[pad][wake.DEVICE]
        props['Name'] = 'Xbox Wireless Controller'
        self.bt_battery('xbox_battery', props['Address'], scope='Device', type='Battery',
                        name='Xbox Wireless Controller', capacity=55, status='Discharging')
        keyboard = self.host.usb(4, value='enabled', name='Fixture keyboard')
        self.host.put(keyboard/'bDeviceClass','00')
        for field, value in (('bInterfaceClass', '03'), ('bInterfaceSubClass', '01'), ('bInterfaceProtocol', '01')):
            self.host.put(keyboard/'1-4:1.0'/field, value)
        self.usb_battery(keyboard, 'keyboard_battery', scope='Device', type='Battery',
                         name='Fixture keyboard', capacity=80, status='Discharging')
        headphone = self.host.bluetooth(adapter, 2, appearance=0, allowed=False, connected=True)
        self.bt_battery('headphone_battery', self.host.objects[headphone][wake.DEVICE]['Address'],
                        scope='Device', type='Battery', name='Wireless Headphones', capacity=64,
                        status='Discharging')
        driver = self.sysfs/'bus'/'hid'/'drivers'/'hidpp'
        driver.mkdir(parents=True)
        self.supply('hidpp_battery_0', scope='System', type='Battery', name='Wireless Peripheral',
                    capacity=40, status='Discharging')
        (self.power/'hidpp_battery_0'/'driver').symlink_to(driver)
        self.supply('BAT0', scope='System', type='Battery', name='BAT0', capacity=91, status='Discharging')
        self.supply('AC', scope='System', type='Mains', name='AC Adapter', online=1)
        rows = self.records()
        self.assertEqual([{key: row[key] for key in ('name','capacity','status','model')} for row in rows], [
            {'name':'DualSense Wireless Controller', 'capacity':73, 'status':'Charging', 'model':'Sony DualSense'},
            {'name':'Generic Gamepad', 'capacity':100, 'status':'Full', 'model':'Generic Pad'},
            {'name':'Xbox Wireless Controller', 'capacity':55, 'status':'Discharging', 'model':''},
        ])
        known = {row['id']: row for row in self.rows()}
        for row in rows:
            device = known[row['deviceId']]
            self.assertEqual(row['deviceName'], device['name'])
            self.assertEqual(row['originalName'], device['originalName'])
        self.assertNotIn('02:00:00:00:01:01', repr(rows))
        self.assertNotIn(str(self.sysfs), repr(rows))

    def test_classification_overrides_govern_battery_inclusion_and_do_not_enable_wake(self):
        keyboard = self.host.usb(4, value='disabled', name='Fixture keyboard')
        self.host.put(keyboard/'bDeviceClass','00')
        for field, value in (('bInterfaceClass', '03'), ('bInterfaceSubClass', '01'), ('bInterfaceProtocol', '01')):
            self.host.put(keyboard/'1-4:1.0'/field, value)
        self.usb_battery(keyboard, 'keyboard_battery', scope='Device', type='Battery',
                         name='Fixture keyboard', capacity=80, status='Discharging')
        mouse = self.host.usb(5, value='disabled', name='Fixture mouse')
        self.host.put(mouse/'bDeviceClass','00')
        for field, value in (('bInterfaceClass', '03'), ('bInterfaceSubClass', '01'), ('bInterfaceProtocol', '02')):
            self.host.put(mouse/'1-5:1.0'/field, value)
        self.usb_battery(mouse, 'mouse_battery', scope='Device', type='Battery',
                         name='Fixture mouse', capacity=60, status='Discharging')
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        headphone = self.host.bluetooth(adapter, 2, appearance=0, allowed=False, connected=True)
        address = self.host.objects[headphone][wake.DEVICE]['Address']
        self.bt_battery('headphone_battery', address, scope='Device', type='Battery',
                        name='Wireless Headphones', capacity=64, status='Discharging')
        self.assertEqual({row['name']: row['classification'] for row in self.rows()}, {
            'Fixture keyboard':'Generic Device', 'Fixture mouse':'Generic Device', 'Bluetooth device 2':'Unclassified'})
        self.assertEqual(self.records(), [])
        keyboard_row = self.row_named('Fixture keyboard')
        self.classify(keyboard_row, wake.CONTROLLER)
        self.assertEqual([row['name'] for row in self.records()], ['Fixture keyboard'])
        row = self.row_named('Fixture keyboard')
        self.assertEqual(row['classification'], wake.CONTROLLER)
        self.assertTrue(row['manualClassification'])
        self.assertFalse(row['enabled'])
        self.assertEqual(row['state'], 'Disabled')
        self.assertIsNone(row['wakeDesired'])
        self.assertEqual(wake.read_text(keyboard/'power/wakeup'), 'disabled')
        self.assertFalse(wake.switch_on_wake_path(self.home).exists())
        for name in (wake.GENERIC, wake.UNCLASSIFIED, 'Automatic'):
            self.classify(keyboard_row, name)
            self.assertEqual(self.records(), [])
        headphone_row = next(row for row in self.rows() if row['id'].startswith('bt-') and
                             row['name'] == 'Bluetooth device 2')
        self.classify(headphone_row, wake.CONTROLLER)
        self.assertEqual([row['name'] for row in self.records()], ['Wireless Headphones'])
        self.classify(headphone_row, wake.GENERIC)
        self.assertEqual(self.records(), [])
        # An automatically recognized controller marked Not a Controller disappears
        # from both wake and controller batteries until restored.
        pad = self.usb_controller(6, 'USB Pad', value='disabled')
        self.usb_battery(pad, 'pad_battery', scope='Device', type='Battery',
                         name='USB Pad', capacity=44, status='Discharging')
        self.assertEqual([row['name'] for row in self.records()], ['USB Pad'])
        pad_row = self.row_named('USB Pad')
        self.classify(pad_row, wake.GENERIC)
        self.assertEqual(self.records(), [])
        row = self.row_named('USB Pad')
        self.assertEqual(row['classification'], wake.GENERIC)
        self.assertFalse(row['enabled'])
        self.assertFalse(row['canToggle'])
        self.assertNotIn('USB Pad', [item['name'] for item in self.rows()
                                     if item['classification'] == wake.CONTROLLER])
        self.assertEqual(wake.read_text(pad/'power/wakeup'), 'disabled')
        self.classify(pad_row, wake.CONTROLLER)
        row = self.row_named('USB Pad')
        self.assertEqual(row['classification'], wake.CONTROLLER)
        self.assertFalse(row['enabled'])
        self.assertEqual([row['name'] for row in self.records()], ['USB Pad'])
        self.assertEqual(wake.read_text(pad/'power/wakeup'), 'disabled')

    def test_previously_saved_classifications_load_without_migration_loss(self):
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        pad = self.host.bluetooth(adapter, 1, appearance=0x03C4, allowed=False)
        keyboard = self.host.bluetooth(adapter, 2, appearance=0x03C1, allowed=False, connected=True)
        self.host.bluetooth(adapter, 3, appearance=0, allowed=False)
        pad_address = self.host.objects[pad][wake.DEVICE]['Address']
        keyboard_address = self.host.objects[keyboard][wake.DEVICE]['Address']
        self.bt_battery('pad_battery', pad_address, scope='Device', type='Battery',
                        name='Saved Pad', capacity=70, status='Charging')
        self.bt_battery('keyboard_battery', keyboard_address, scope='Device', type='Battery',
                        name='Saved Keyboard', capacity=50, status='Discharging')
        rows = {row['name']: row for row in self.rows()}
        pad_key = rows['Bluetooth device 1']['id']
        keyboard_key = rows['Bluetooth device 2']['id']
        headphone_key = rows['Bluetooth device 3']['id']
        saved = {
            'classifications': {
                pad_key: {'classification': wake.GENERIC, 'device': {
                    'name':'Bluetooth device 1', 'connection':'Bluetooth', 'names':[],
                    'automatic':wake.CONTROLLER, 'usbModel':None, 'usbReceiver':None}},
                keyboard_key: {'classification': wake.CONTROLLER, 'device': {
                    'name':'Bluetooth device 2', 'connection':'Bluetooth', 'names':[],
                    'automatic':wake.GENERIC, 'usbModel':None, 'usbReceiver':None}},
                headphone_key: {'classification': wake.UNCLASSIFIED},
            },
            'aliases': {pad_key: 'Saved Pad'},
            'wakeDesired': {pad_key: False},
        }
        path = wake.wake_monitor_path(self.home)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(saved, indent=2), encoding='utf-8')
        loaded = self.rows()
        self.assertEqual({row['id']: row['classification'] for row in loaded}, {
            pad_key: wake.GENERIC,
            keyboard_key: wake.CONTROLLER,
            headphone_key: wake.UNCLASSIFIED,
        })
        pad_row = next(row for row in loaded if row['id'] == pad_key)
        self.assertTrue(pad_row['manualClassification'])
        self.assertEqual(pad_row['name'], 'Saved Pad')
        self.assertFalse(pad_row['wakeDesired'])
        self.assertFalse(pad_row['enabled'])
        self.assertEqual([row['name'] for row in self.records()], ['Saved Keyboard'])
        after = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(after['classifications'], saved['classifications'])
        self.assertEqual(after['aliases'], saved['aliases'])
        self.assertEqual(after['wakeDesired'], saved['wakeDesired'])

    def test_missing_malformed_unsafe_entries_are_ignored_or_defaulted(self):
        controller = self.usb_controller(3, 'Controller Target')
        for entry, values in (
            ('broken', {'scope':'Device', 'type':'Battery', 'name':'Controller 1',
                        'capacity':'not-a-number', 'status':'Unexpected'}),
            ('missing', {'scope':'Device', 'type':'Battery'}),
            ('out_of_range', {'scope':'Device', 'type':'Battery', 'name':'Controller 2',
                              'capacity':150, 'status':'Full'}),
            ('linked', {'scope':'Device', 'type':'Battery', 'name':'Controller 3', 'status':'Charging'}),
            ('private_name', {'scope':'Device', 'type':'Battery',
                              'name':'DualSense 02:1A:7D:DA:71:13', 'capacity':42, 'status':'Charging'}),
        ):
            self.usb_battery(controller, entry, **values)
        outside = self.write(self.base/'outside', {
            'scope':'Device', 'type':'Battery', 'name':'Escape Controller', 'capacity':88, 'status':'Charging',
        })
        (self.power/'escape').symlink_to(outside)
        secret = self.base/'secret'
        secret.write_text('77\n', encoding='utf-8')
        (controller/'power_supply'/'linked'/'capacity').symlink_to(secret)
        rows = {row['name']: row for row in self.records()}
        self.assertEqual(set(rows), {'Controller 2', 'Controller 3', 'DualSense'})
        controller_id = self.row_named('Controller Target')['id']
        self.assertEqual({key: rows['Controller 2'][key] for key in ('name','capacity','status','model')},
                         {'name':'Controller 2', 'capacity':None, 'status':'Full', 'model':''})
        self.assertEqual(rows['Controller 3']['capacity'], None)
        self.assertEqual(rows['Controller 3']['status'], 'Charging')
        self.assertEqual({key: rows['DualSense'][key] for key in ('name','capacity','status','model')},
                         {'name':'DualSense', 'capacity':42, 'status':'Charging', 'model':''})
        for row in rows.values():
            self.assertEqual(row['deviceId'], controller_id)
            self.assertEqual(row['deviceName'], 'Controller Target')
            self.assertEqual(row['originalName'], 'Controller Target')
        self.assertNotIn('02:1A', repr(self.records()))
        self.assertNotIn(str(self.sysfs), repr(self.records()))
        self.assertEqual([row['name'] for row in self.records()], sorted(rows, key=str.casefold))

    def test_custom_name_is_shared_without_changing_hardware_identity(self):
        controller = self.usb_controller(3, 'DualSense Wireless Controller')
        self.usb_battery(controller, 'sony_controller_battery_0', scope='Device', type='Battery',
                         name='DualSense Wireless Controller', model_name='Sony DualSense',
                         capacity=42, status='Discharging')
        row = self.row_named('DualSense Wireless Controller')
        with wake.edit_wake_monitor(self.home) as state:
            state.setdefault('aliases', {})[row['id']] = 'Bedroom Controller'
        records = self.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['deviceId'], row['id'])
        self.assertEqual(records[0]['deviceName'], 'Bedroom Controller')
        self.assertEqual(records[0]['originalName'], 'DualSense Wireless Controller')
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(status['devices'], [{
            'id': row['id'], 'name': 'Bedroom Controller',
            'originalName': 'DualSense Wireless Controller', 'connection': 'USB',
            'present': True, 'classification': wake.CONTROLLER,
        }])
        self.assertEqual(status['batteries'], records)

    def test_ambiguous_identical_controller_names_keep_an_unassociated_fallback(self):
        self.usb_controller(3, 'Twin Controller')
        self.usb_controller(4, 'Twin Controller')
        self.supply('twin_battery', scope='Device', type='Battery', name='Twin Controller',
                    capacity=37, status='Discharging')
        records = self.records()
        self.assertEqual(len(records), 1)
        self.assertIsNone(records[0]['deviceId'])
        self.assertEqual(records[0]['deviceName'], '')
        self.assertEqual(records[0]['originalName'], '')
        self.assertEqual(self.rows()[0]['name'], 'Twin Controller')
        self.assertEqual(len([row for row in self.rows() if row['present']]), 2)

    def test_disconnected_controller_drops_stale_battery_reading(self):
        controller = self.usb_controller(3, 'DualSense Wireless Controller')
        self.usb_battery(controller, 'sony_controller_battery_0', scope='Device', type='Battery',
                         name='DualSense Wireless Controller', capacity=81, status='Charging')
        self.assertEqual(len(self.records()), 1)
        self.host.inputs.clear()
        (self.host.sysfs/'bus/usb/devices'/controller.name).unlink()
        self.assertEqual(self.records(), [])
        self.assertEqual(wake.controller_status(host=self.host, home=self.home)['batteries'], [])

    def test_steam_controller_wired_reports_verified_battery_and_shared_name(self):
        path = self.usb_controller(3, 'Steam Controller', value='enabled')
        self.host.put(path/'idVendor', '28de')
        self.host.put(path/'idProduct', '1102')
        self.host.put(path/'product', 'Steam Controller')
        self.host.ports[path] = ('ID_PATH', 'pci-test-usb-0:3', '28de', '1102', '')
        control = self.host.input(path, 3, 'Valve Software Steam Controller')
        self.assertEqual(wake.read_text(control/'name'), 'Valve Software Steam Controller')
        self.usb_battery(path, 'steam-controller', scope='Device', type='Battery',
                         name='Steam Controller', model_name='Valve Steam Controller',
                         capacity=78, status='Charging')
        row = self.row_named('Valve Software Steam Controller')
        self.assertEqual(row['connection'], 'USB')
        self.assertEqual(row['classification'], wake.CONTROLLER)
        self.assertTrue(row['present'])
        self.assertIn('canToggle', row)
        with wake.edit_wake_monitor(self.home) as state:
            state.setdefault('aliases', {})[row['id']] = 'Living Room Steam'
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(status['devices'], [{
            'id': row['id'], 'name': 'Living Room Steam',
            'originalName': 'Valve Software Steam Controller', 'connection': 'USB',
            'present': True, 'classification': wake.CONTROLLER,
        }])
        self.assertEqual(len(status['batteries']), 1)
        battery = status['batteries'][0]
        self.assertEqual((battery['deviceId'], battery['deviceName'], battery['originalName']),
                         (row['id'], 'Living Room Steam', 'Valve Software Steam Controller'))
        self.assertEqual((battery['capacity'], battery['status']), (78, 'Charging'))
        self.classify(row, wake.GENERIC)
        self.assertEqual(wake.controller_status(host=self.host, home=self.home)['devices'], [])
        self.assertEqual(self.records(), [])

    def test_steam_receiver_alone_is_not_a_connected_controller_and_keeps_independent_wake(self):
        receiver = self.host.usb(3, value='enabled', name='Steam Controller Wireless Receiver',
                                 vendor='28de', product='1142')
        interface = receiver/'1-3:1.0'
        self.host.put(interface/'bInterfaceClass', '03')
        self.host.link(interface/'driver', self.host.sysfs/'bus/usb/drivers/hid-steam')
        self.host.link(self.host.sysfs/'bus/usb/devices'/interface.name, interface)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['connection'], wake.RECEIVER)
        self.assertEqual(rows[0]['name'], 'Steam Controller Wireless Receiver')
        self.assertTrue(rows[0]['canToggle'])
        self.assertFalse(any(row['connection'] == 'Wireless' for row in rows))
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(status, {'devices': [], 'batteries': []})
        self.assertEqual(self.records(), [])
        receiver_key = rows[0]['id']
        wake.change_usb(self.host, os.getuid(), receiver_key, 'disable')
        self.assertEqual(wake.read_text(receiver/'power/wakeup'), 'disabled')
        wake.change_usb(self.host, os.getuid(), receiver_key, 'enable')
        self.assertEqual(wake.read_text(receiver/'power/wakeup'), 'enabled')

    def test_steam_wireless_controller_connects_through_puck_with_battery_and_disconnect_drops_it(self):
        receiver = self.host.usb(3, value='enabled', name='Steam Controller Wireless Receiver',
                                 vendor='28de', product='1142')
        self.host.put(receiver/'1-3:1.0/bInterfaceClass', '03')
        control = self.host.input(receiver, 1, 'Wireless Steam Controller')
        self.usb_battery(receiver, 'steam-controller-1', scope='Device', type='Battery',
                         name='Steam Controller', model_name='Valve Steam Controller',
                         capacity=63, status='Discharging')
        rows = self.rows()
        receiver_row = next(row for row in rows if row['connection'] == wake.RECEIVER)
        controller_row = next(row for row in rows if row['connection'] == 'Wireless')
        self.assertNotEqual(receiver_row['id'], controller_row['id'])
        self.assertEqual(controller_row['name'], 'Wireless Steam Controller')
        self.assertTrue(controller_row['present'])
        self.assertFalse(controller_row['canToggle'])
        self.assertEqual(controller_row['classification'], wake.CONTROLLER)
        with wake.edit_wake_monitor(self.home) as state:
            state.setdefault('aliases', {})[controller_row['id']] = 'Couch Steam'
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(status['devices'], [{
            'id': controller_row['id'], 'name': 'Couch Steam',
            'originalName': 'Wireless Steam Controller', 'connection': 'Wireless',
            'present': True, 'classification': wake.CONTROLLER,
        }])
        self.assertEqual(len(status['batteries']), 1)
        battery = status['batteries'][0]
        self.assertEqual((battery['deviceId'], battery['deviceName'], battery['originalName']),
                         (controller_row['id'], 'Couch Steam', 'Wireless Steam Controller'))
        self.assertEqual((battery['capacity'], battery['status']), (63, 'Discharging'))
        self.assertEqual(battery['name'], 'Steam Controller')
        # The receiver remains independently configurable while the controller is connected.
        wake.change_usb(self.host, os.getuid(), receiver_row['id'], 'disable')
        self.assertEqual(wake.read_text(receiver/'power/wakeup'), 'disabled')
        wake.change_usb(self.host, os.getuid(), receiver_row['id'], 'enable')
        # Turn the controller off: hid-steam removes its input and battery.
        self.host.inputs.remove(control)
        battery_folder = receiver/'power_supply'/'steam-controller-1'
        for child in battery_folder.glob('*'):
            child.unlink()
        battery_folder.rmdir()
        (self.power/'steam-controller-1').unlink()
        rows = self.rows()
        self.assertEqual([row['connection'] for row in rows if row['present']], [wake.RECEIVER])
        disconnected = next(row for row in rows if row['connection'] == 'Wireless')
        self.assertFalse(disconnected['present'])
        self.assertEqual(wake.controller_status(host=self.host, home=self.home),
                         {'devices': [], 'batteries': []})
        self.assertEqual(self.records(), [])

    def test_steam_wireless_controller_without_battery_is_honestly_unavailable(self):
        receiver = self.host.usb(3, value='enabled', name='Steam Controller Wireless Receiver',
                                 vendor='28de', product='1142')
        self.host.input(receiver, 1, 'Wireless Steam Controller')
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(len(status['devices']), 1)
        self.assertEqual(status['devices'][0]['name'], 'Wireless Steam Controller')
        self.assertEqual(status['devices'][0]['connection'], 'Wireless')
        self.assertEqual(status['batteries'], [])
        self.usb_battery(receiver, 'steam-controller-1', scope='Device', type='Battery',
                         name='Steam Controller', status='Charging')
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(len(status['batteries']), 1)
        self.assertIsNone(status['batteries'][0]['capacity'])
        self.assertEqual(status['batteries'][0]['status'], 'Charging')

    def test_disconnected_bluetooth_controller_is_excluded_from_remote_status_and_batteries(self):
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        pad = self.host.bluetooth(adapter, 1, appearance=0x03C4, allowed=True, connected=True)
        props = self.host.objects[pad][wake.DEVICE]
        props['Name'] = 'Xbox Wireless Controller'
        self.bt_battery('xbox_battery', props['Address'], scope='Device', type='Battery',
                        name='Xbox Wireless Controller', capacity=55, status='Discharging')
        self.assertEqual(len(wake.controller_status(host=self.host, home=self.home)['devices']), 1)
        props['Connected'] = False
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(status, {'devices': [], 'batteries': []})
        self.assertEqual(self.records(), [])

    def test_controller_uevent_classifies_hardware_and_battery_changes(self):
        self.assertTrue(wake.controller_uevent(b'ACTION=add\0SUBSYSTEM=input\0', (0, 1)))
        self.assertTrue(wake.controller_uevent(b'ACTION=remove\0SUBSYSTEM=usb\0', (0, 1)))
        self.assertFalse(wake.controller_uevent(b'ACTION=add\0SUBSYSTEM=input\0', (10, 1)))
        self.assertTrue(wake.controller_battery_uevent(
            b'ACTION=change\0SUBSYSTEM=power_supply\0POWER_SUPPLY_NAME=steam-controller-1\0', (0, 1)))
        self.assertTrue(wake.controller_battery_uevent(
            b'ACTION=add\0SUBSYSTEM=power_supply\0', (0, 1)))
        self.assertFalse(wake.controller_battery_uevent(b'ACTION=bind\0SUBSYSTEM=power_supply\0', (0, 1)))
        self.assertFalse(wake.controller_battery_uevent(b'ACTION=change\0SUBSYSTEM=power_supply\0', (10, 1)))

    def test_triton_puck_needs_live_reports_and_never_supplies_a_controller_name(self):
        reader_path = Path(wake.__file__).parent/'bcm-components/bcm-controller-shortcuts/src/steam_hid.py'
        spec = importlib.util.spec_from_file_location('steam_hid', reader_path)
        reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)
        self.assertIsNone(reader.decode_battery(bytes([0x43, 1, 91])))
        self.assertIsNone(reader.decode_battery(bytes([0x43, 1, 255]) + bytes(12)))
        self.assertTrue(reader.decode_wireless_event(bytes([0x46, 2])))
        receiver = self.host.usb(3, name='Steam Controller Puck', vendor='28de', product='1304')
        self.host.input(receiver, 1, 'Steam Controller Puck')
        self.host.link(self.sysfs/'class/hidraw/hidraw9/device', receiver)
        path = wake.steam_runtime_path(self.home)
        path.parent.mkdir(parents=True, exist_ok=True)

        def observed(info, version=2):
            path.write_text(json.dumps({'version': version, 'pid': os.getpid(),
                                        'readers': {'/dev/hidraw9': info}}))
            return wake.controller_status(host=self.host, home=self.home)

        self.assertFalse(observed({'connected': True}, 1)['devices'])
        battery = reader.decode_battery(bytes([0x43, 1, 91]) + bytes(12))
        result = observed(battery)
        self.assertEqual([row['name'] for row in result['devices']], ['Steam Controller'])
        self.assertEqual(result['batteries'][0]['capacity'], 91)
        self.assertEqual(result['batteries'][0]['status'], 'Discharging')
        other = self.host.usb(4, name='Steam Controller Puck', vendor='28de', product='1304')
        self.host.input(other, 2, 'Steam Controller Puck')
        data, context = wake._detect(self.host, self.home, audio=False)
        paired = [row for row in data['devices'] if row.get('receiverId')]
        self.assertEqual(len(paired), 1)
        self.assertEqual(context['devices'][paired[0]['receiverId']].path, receiver)
        self.assertEqual(sum(bool(row.get('steamReceiver')) for row in data['devices']), 2)
        parent = next(r for r in data['devices'] if r['id']==paired[0]['receiverId'])
        wake.set_game_mode_permission(self.home,parent['id'],parent['usbReceiver'],False)
        self.assertFalse(next(r for r in self.rows() if r['id']==paired[0]['id'])['gameModeEnabled'])
        wake.set_game_mode_permission(self.home,paired[0]['id'],parent['usbReceiver'],True)
        self.assertTrue(next(r for r in self.rows() if r['id']==paired[0]['id'])['gameModeEnabled'])
        battery['connected'] = reader.decode_wireless_event(bytes([0x79, 1]))
        self.assertEqual(observed(battery), {'devices': [], 'batteries': []})
        data, _ = wake._detect(self.host, self.home, audio=False)
        offline = [row for row in data['devices'] if row.get('receiverId')]
        self.assertEqual(len(offline), 1)
        self.assertFalse(offline[0]['present'])
        self.assertEqual(offline[0]['receiverId'], paired[0]['receiverId'])
        self.host.put(receiver/'devnum', '76')
        data, _ = wake._detect(self.host, self.home, audio=False)
        self.assertFalse(any(row.get('receiverId') for row in data['devices']))

    def test_identical_pucks_use_the_live_parent_for_each_slot(self):
        readers = {}
        for port in (3, 4):
            receiver = self.host.usb(port, name='Steam Controller Puck', vendor='28de', product='1304')
            self.host.input(receiver, port, 'Steam Controller Puck')
            self.host.link(self.sysfs/f'class/hidraw/hidraw{port}/device', receiver)
            readers[f'/dev/hidraw{port}'] = {'connected': True, 'capacity': 20 * port}
        path = wake.steam_runtime_path(self.home)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'version': 2, 'pid': os.getpid(), 'readers': readers}))
        data, context = wake._detect(self.host, self.home, audio=False)
        paired = [row for row in data['devices'] if row.get('receiverId')]
        self.assertEqual(len(paired), 2)
        self.assertEqual(len({row['receiverId'] for row in paired}), 2)
        for row in paired:
            self.assertEqual(context['devices'][row['receiverId']].path, context['devices'][row['id']].path)

    def test_steam_controller_reads_fresh_private_runtime_battery_fallback(self):
        receiver = self.host.usb(3, value='enabled', name='Steam Controller Wireless Receiver',
                                 vendor='28de', product='1142')
        self.host.input(receiver, 1, 'Wireless Steam Controller')
        hidraw = self.host.sysfs/'class'/'hidraw'/'hidraw0'/'device'
        self.host.link(hidraw, receiver)
        path = wake.steam_runtime_path(self.home)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'version': 1, 'readers': {
            '/dev/hidraw0': {'connected': True, 'capacity': 88, 'status': 'Charging', 'name': 'Steam Controller'},
        }}), encoding='utf-8')
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(len(status['devices']), 1)
        self.assertEqual(len(status['batteries']), 1)
        battery = status['batteries'][0]
        self.assertEqual((battery['capacity'], battery['status'], battery['deviceId']),
                         (88, 'Charging', status['devices'][0]['id']))
        path.write_text(json.dumps({'version': 1, 'readers': {
            '/dev/hidraw0': {'connected': False, 'capacity': 88, 'status': 'Charging'},
        }}), encoding='utf-8')
        status = wake.controller_status(host=self.host, home=self.home)
        self.assertEqual(status['batteries'], [])

    def test_missing_root_returns_empty_list(self):
        self.assertEqual(wake.controller_batteries(self.base/'missing'), [])

class ControllerAudioTests(unittest.TestCase):
    DEFAULT_SINK = 'alsa_output.pci-0000_28_00.3.analog-stereo'

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.base/'home'
        self.host = FakeHost(self.base)
        self.enterContext(patch.dict(wake.OBSERVED, clear=True))
        self.enterContext(patch.object(wake, 'native_dependencies', return_value={
            'systemd': True, 'D-Bus': True, 'udev': True, 'BlueZ': True, 'bluetoothctl': True, 'sysfs': True,
        }))
        self.enterContext(patch.object(host_dependencies, 'deployment_snapshot',
                                       return_value=unavailable_deployment()))
        self.cards = []
        self.default_sink = self.DEFAULT_SINK
        self.sink_names = [self.DEFAULT_SINK]
        self.pactl_calls = []
        self.dev_root = self.base / 'dev'
        self.dev_root.mkdir()
        self.enterContext(patch.object(wake.controller_bt_audio, 'DEV_ROOT', self.dev_root))
        self.enterContext(patch.object(wake.controller_bt_audio, 'check_prerequisites',
                                       return_value=(True, '')))
        self.bt_active = []
        self.bt_service_calls = []

        def fake_bt_service(home, active, **kwargs):
            current = [(item['mac'], item['product']) for item in active]
            previous = [(item['mac'], item['product']) for item in self.bt_active]
            changed = current != previous
            self.bt_active = list(active)
            self.bt_service_calls.append(list(active))
            return {'active': bool(current), 'started': bool(current) and changed,
                    'stopped': not current and changed, 'changed': changed}

        self.enterContext(patch.object(wake.controller_bt_audio, 'reconcile_service',
                                       side_effect=fake_bt_service))

    def add_bt_audio(self, path, product='0ce6', name='DualSense Wireless Controller',
                     hid_name='Sony DualSense Wireless Controller'):
        props = self.host.objects[path][wake.DEVICE]
        props['Name'] = name
        props['Alias'] = name
        mac = props['Address'].lower()
        hid_number = sum(1 for _ in (self.host.sysfs / 'class' / 'hidraw').glob('hidraw*')) \
            if (self.host.sysfs / 'class' / 'hidraw').is_dir() else 0
        hidraw = f'hidraw{hid_number}'
        entry = self.host.sysfs / 'class' / 'hidraw' / hidraw / 'device'
        entry.mkdir(parents=True, exist_ok=True)
        (entry / 'uevent').write_text(
            f'HID_ID=0005:0000054C:{int(product, 16):08X}\n'
            f'HID_UNIQ={mac}\nHID_NAME={hid_name}\n', encoding='utf-8')
        node = self.dev_root / hidraw
        node.write_text('', encoding='utf-8')
        return node, mac.replace(':', '')

    def pactl(self, args, timeout=4):
        self.pactl_calls.append(list(args))
        if args == ['--format=json', 'list', 'cards']:
            return 0, json.dumps(self.cards), ''
        if args == ['get-default-sink']:
            return 0, self.default_sink + '\n', ''
        if args[:1] == ['set-card-profile']:
            card = next((item for item in self.cards if item['name'] == args[1]), None)
            if card is None:
                return 1, '', 'Unknown card'
            card['active_profile'] = args[2]
            if args[2] == 'off':
                self.sink_names = [name for name in self.sink_names
                                   if not name.startswith('alsa_output.usb-')]
                if self.default_sink not in self.sink_names:
                    self.default_sink = self.sink_names[0] if self.sink_names else ''
            else:
                sink = 'alsa_output.usb-Sony_DualSense-00.analog-stereo'
                if sink not in self.sink_names:
                    self.sink_names.append(sink)
                self.default_sink = sink
            return 0, '', ''
        if args == ['list', 'short', 'sinks']:
            lines = [f'{index}\t{name}\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED'
                     for index, name in enumerate(self.sink_names)]
            return 0, '\n'.join(lines) + '\n', ''
        if args[:1] == ['set-default-sink']:
            if args[1] in self.sink_names:
                self.default_sink = args[1]
                return 0, '', ''
            return 1, '', 'No such sink'
        return 1, '', 'Unexpected pactl arguments'

    def card_for(self, path, *, vendor='0x054c', product='0x0ce6', active='off', serial='',
                 profile_available=True, extra_profiles=None):
        rel = '/' + str(path.relative_to(self.host.sysfs)).strip('/')
        profiles = {
            'off': {'sinks': 0, 'sources': 0, 'available': True},
            'output:analog-stereo': {'sinks': 1, 'sources': 0, 'available': profile_available},
            'output:analog-stereo+input:mono-fallback': {
                'sinks': 1, 'sources': 1, 'available': profile_available},
            'pro-audio': {'sinks': 1, 'sources': 1, 'available': True},
        }
        if extra_profiles:
            profiles.update(extra_profiles)
        return {
            'name': f'alsa_card.usb-Controller-{path.name}',
            'properties': {
                'sysfs.path': rel + '/sound/card1',
                'device.bus': 'usb',
                'device.vendor.id': vendor,
                'device.product.id': product,
                'device.serial': serial,
                'device.description': 'DualSense Wireless Controller',
            },
            'profiles': profiles,
            'active_profile': active,
        }

    def add_controller(self, port, *, vendor='054c', product='0ce6', name='DualSense Wireless Controller',
                       serial='', with_card=True, connected=True, **card_kwargs):
        path = self.host.usb(port, vendor=vendor, product=product, name=name, serial=serial)
        self.host.put(path/'bDeviceClass', '00')
        self.host.input(path, port, name)
        card = None
        if with_card:
            card_vendor = '0x' + vendor
            card_product = '0x' + product
            card = self.card_for(path, vendor=card_vendor, product=card_product, serial=serial, **card_kwargs)
            self.cards.append(card)
        return path, card

    def rows(self):
        return wake.inventory(self.host, self.home)['devices']

    def row_for(self, key):
        return next(row for row in self.rows() if row['id'] == key)

    def test_usb_dualsense_and_dualshock4_expose_verified_card_audio(self):
        for port, product, name in (
                (3, '0ce6', 'DualSense Wireless Controller'),
                (4, '05c4', 'DualShock 4 Wireless Controller'),
                (5, '0ba0', 'Wireless Controller')):
            with self.subTest(product=product):
                path, card = self.add_controller(port, product=product, name=name)
                with patch.object(wake, '_run_pactl', side_effect=self.pactl):
                    key = next(row['id'] for row in self.rows() if row['name'] == name)
                    row = self.row_for(key)
                self.assertEqual(row['classification'], wake.CONTROLLER)
                self.assertEqual(row['audio'], {
                    'supported': True, 'available': True, 'enabled': False,
                    'transport': 'usb', 'note': '',
                })
                self.assertTrue(card['name'])
                self.assertTrue(path.is_dir())

    def test_bluetooth_dualsense_reports_missing_hidraw_and_dualshock4_stays_usb_only(self):
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        blue = self.host.bluetooth(adapter, 1, appearance=0x03C4, connected=True, allowed=False)
        props = self.host.objects[blue][wake.DEVICE]
        props['Name'] = 'DualSense Wireless Controller'
        props['Alias'] = 'DualSense Wireless Controller'
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['name'] == 'DualSense Wireless Controller')
            self.assertEqual(row['classification'], wake.CONTROLLER)
            self.assertEqual(row['audio'], {
                'supported': True, 'available': False, 'enabled': False,
                'transport': 'bluetooth', 'mode': 'bluetooth_hid',
                'sink_name': 'bcm_dualsense_bt_020000000101',
                'outputTarget': 'auto',
                'outputTargets': ['auto', 'jack', 'speaker'],
                'note': wake.AUDIO_BLUETOOTH_UNAVAILABLE_NOTE,
            })
            with self.assertRaisesRegex(ValueError, 'not detected'):
                wake.set_controller_audio(self.home, row['id'], True, host=self.host)
        self.assertNotIn('audioOutput', wake.wake_monitor_settings(self.home))
        adapter2 = self.host.adapter(2, self.host.usb(2, value='enabled'))
        ds4 = self.host.bluetooth(adapter2, 2, appearance=0x03C4, connected=True, allowed=False)
        ds4_props = self.host.objects[ds4][wake.DEVICE]
        ds4_props['Name'] = 'DualShock 4 Wireless Controller'
        ds4_props['Alias'] = 'DualShock 4 Wireless Controller'
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['name'] == 'DualShock 4 Wireless Controller')
        self.assertEqual(row['audio'], {
            'supported': True, 'available': False, 'enabled': False,
            'transport': 'bluetooth', 'note': wake.AUDIO_DS4_BLUETOOTH_NOTE,
        })
        with self.assertRaisesRegex(ValueError, 'USB only'):
            wake.set_controller_audio(self.home, row['id'], True, host=self.host)
        # A saved Bluetooth controller that is offline uses transport-specific wording.
        offline = wake.device_key('usb', 'offline-dualsense')
        with wake.edit_wake_monitor(self.home) as state:
            state['classifications'] = {offline: {
                'classification': wake.CONTROLLER,
                'device': {'name': 'DualShock 4 Wireless Controller', 'connection': 'Bluetooth',
                           'names': [], 'automatic': wake.CONTROLLER,
                           'usbModel': ['054c', '09cc'], 'usbReceiver': None}}}
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = self.row_for(offline)
        self.assertEqual(row['audio'], {
            'supported': True, 'available': False, 'enabled': False,
            'transport': 'offline', 'note': 'Connect over USB to use controller audio output.',
        })
        with patch.object(wake, '_run_pactl', side_effect=self.pactl), \
                self.assertRaisesRegex(ValueError, 'Connect over USB'):
            wake.set_controller_audio(self.home, offline, True, host=self.host)

    def test_bluetooth_dualsense_and_edge_expose_available_audio_and_reconcile_service(self):
        for number, product, name, description in (
                (1, '0ce6', 'DualSense Wireless Controller',
                 'DualSense Wireless Controller (Bluetooth Headphones)'),
                (2, '0df2', 'DualSense Edge Wireless Controller',
                 'DualSense Edge Wireless Controller (Bluetooth Headphones)')):
            with self.subTest(product=product):
                adapter = self.host.adapter(number, self.host.usb(number, value='enabled'))
                blue = self.host.bluetooth(adapter, number, appearance=0x03C4,
                                           connected=True, allowed=False)
                _node, mac_hex = self.add_bt_audio(blue, product=product, name=name)
                with patch.object(wake, '_run_pactl', side_effect=self.pactl):
                    row = next(item for item in self.rows() if item['id'].startswith('bt-')
                               and item['originalName'] == name)
                    self.assertEqual(row['classification'], wake.CONTROLLER)
                    self.assertEqual(row['audio'], {
                        'supported': True, 'available': True, 'enabled': False,
                        'transport': 'bluetooth', 'mode': 'bluetooth_hid',
                        'sink_name': 'bcm_dualsense_bt_' + mac_hex,
                        'outputTarget': 'auto',
                        'outputTargets': ['auto', 'jack', 'speaker'],
                        'note': wake.AUDIO_BLUETOOTH_AVAILABLE_NOTE,
                    })
                    result = wake.set_controller_audio(
                        self.home, row['id'], True, output_target='speaker', host=self.host)
                    self.assertTrue(result['enabled'])
                    self.assertEqual(result['transport'], 'bluetooth')
                    self.assertEqual(result['outputTarget'], 'speaker')
                    saved = wake.wake_monitor_settings(self.home)
                    self.assertTrue(saved['audioOutput'][row['id']])
                    self.assertEqual(saved['audioOutputTarget'][row['id']], 'speaker')
                    self.assertEqual(wake.wake_monitor_path(self.home).stat().st_mode & 0o777, 0o600)
                    self.assertEqual(
                        [(item['mac'], item['product'], item['output_target'])
                         for item in self.bt_active],
                        [(self.host.objects[blue][wake.DEVICE]['Address'].lower(), product, 'speaker')])
                    self.assertEqual(self.bt_active[0]['description'], description)
                    refreshed = next(item for item in self.rows() if item['id'] == row['id'])
                    self.assertEqual(refreshed['audio']['outputTarget'], 'speaker')
                    self.bt_active = []
                    self.bt_service_calls.clear()
                    result = wake.set_controller_audio(self.home, row['id'], False, host=self.host)
                    self.assertFalse(result['enabled'])
                    self.assertFalse(wake.wake_monitor_settings(self.home)['audioOutput'][row['id']])
                    self.assertEqual(self.bt_active, [])
                # remove the Bluetooth device between sub-tests
                self.host.objects.pop(blue, None)

    def test_bluetooth_prerequisite_reason_is_reported(self):
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        blue = self.host.bluetooth(adapter, 1, appearance=0x03C4, connected=True, allowed=False)
        self.add_bt_audio(blue, product='0ce6')
        reason = 'The Opus audio library (libopus.so.0) is not installed.'
        with patch.object(wake, '_run_pactl', side_effect=self.pactl), \
                patch.object(wake.controller_bt_audio, 'check_prerequisites',
                             return_value=(False, reason)):
            row = next(item for item in self.rows() if item['id'].startswith('bt-'))
        self.assertEqual(row['audio']['available'], False)
        self.assertEqual(row['audio']['note'], reason)
        self.assertEqual(row['audio']['mode'], 'bluetooth_hid')
        with patch.object(wake, '_run_pactl', side_effect=self.pactl), \
                patch.object(wake.controller_bt_audio, 'check_prerequisites',
                             return_value=(False, reason)), \
                self.assertRaisesRegex(ValueError, 'libopus.so.0'):
            wake.set_controller_audio(self.home, row['id'], True, host=self.host)

    def test_bluetooth_output_target_validation_and_rollback(self):
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        blue = self.host.bluetooth(adapter, 1, appearance=0x03C4, connected=True, allowed=False)
        self.add_bt_audio(blue, product='0ce6')
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['id'].startswith('bt-'))
            with self.assertRaises(ValueError):
                wake.set_controller_audio(
                    self.home, row['id'], True, output_target='invalid', host=self.host)
            with self.assertRaises(ValueError):
                wake.set_controller_audio(
                    self.home, row['id'], True, output_target='off', host=self.host)
            with patch.object(wake.controller_bt_audio, 'reconcile_service',
                              side_effect=RuntimeError('boom')):
                with self.assertRaisesRegex(ValueError, 'boom'):
                    wake.set_controller_audio(
                        self.home, row['id'], True, output_target='speaker', host=self.host)
            saved = wake.wake_monitor_settings(self.home)
            self.assertNotIn(row['id'], saved.get('audioOutput', {}))
            self.assertNotIn(row['id'], saved.get('audioOutputTarget', {}))

    def test_reconcile_starts_and_stops_bluetooth_service_and_switches_to_usb_card(self):
        adapter = self.host.adapter(0, self.host.usb(1, value='enabled'))
        blue = self.host.bluetooth(adapter, 1, appearance=0x03C4, connected=True, allowed=False)
        self.add_bt_audio(blue, product='0ce6')
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['id'].startswith('bt-'))
            key = row['id']
            with wake.edit_wake_monitor(self.home) as state:
                state['audioOutput'] = {key: True}
            result = wake.reconcile_controller_audio(self.home, host=self.host)
            self.assertTrue(result['changed'])
            self.assertEqual(result['keys'], [key])
            self.assertEqual(len(self.bt_active), 1)
            self.assertEqual(self.bt_active[0]['model'], 'DualSense')
            # Switching the controller to USB stops the Bluetooth bridge and uses the native card.
            self.host.objects[blue][wake.DEVICE]['Connected'] = False
            usb_path, card = self.add_controller(4, serial='SERIAL1234')
            with patch.object(wake, '_run_pactl', side_effect=self.pactl):
                usb_row = next(item for item in self.rows()
                               if item['name'] == 'DualSense Wireless Controller'
                               and item['connection'] == 'USB')
                with wake.edit_wake_monitor(self.home) as state:
                    state['audioOutput'][usb_row['id']] = True
                self.pactl_calls.clear()
                result = wake.reconcile_controller_audio(self.home, host=self.host)
            self.assertEqual(self.bt_active, [])
            self.assertIn(['set-card-profile', card['name'],
                           'output:analog-stereo+input:mono-fallback'], self.pactl_calls)
            self.assertTrue(result['changed'])
            self.assertIn(usb_row['id'], result['keys'])

    def test_other_controllers_require_a_correlated_playback_card(self):
        self.add_controller(3, vendor='045e', product='0b13', name='Xbox Wireless Controller',
                            with_card=False)
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['name'] == 'Xbox Wireless Controller')
        self.assertEqual(row['audio'], {'supported': False, 'available': False,
                                        'enabled': False, 'note': ''})
        # A different USB controller with a real correlated playback card is supported.
        self.add_controller(4, vendor='045e', product='0b20', name='Xbox USB Audio Controller')
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['name'] == 'Xbox USB Audio Controller')
        self.assertEqual(row['audio']['supported'], True)
        self.assertEqual(row['audio']['available'], True)
        self.assertEqual(row['audio']['transport'], 'usb')

    def test_non_controllers_never_offer_audio(self):
        path, _card = self.add_controller(3)
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['name'] == 'DualSense Wireless Controller')
            key = row['id']
            self.assertTrue(row['audio']['available'])
            with wake.edit_wake_monitor(self.home) as state:
                state['classifications'] = {key: {
                    'classification': wake.GENERIC,
                    'device': {'name': row['originalName'], 'connection': row['connection'],
                               'names': row['names'], 'automatic': row['automaticClassification'],
                               'usbModel': row['usbModel'], 'usbReceiver': row.get('usbReceiver')}}}
            row = self.row_for(key)
            self.assertEqual(row['classification'], wake.GENERIC)
            self.assertEqual(row['audio'], {'supported': False, 'available': False,
                                            'enabled': False, 'note': ''})
            with self.assertRaisesRegex(ValueError, 'Classify this device as a controller'):
                wake.set_controller_audio(self.home, key, True, host=self.host)

    def test_enable_and_disable_restores_default_sink_and_persists_private_preference(self):
        path, card = self.add_controller(3, serial='SERIAL1234')
        with wake.edit_wake_monitor(self.home) as state:
            state['aliases'] = {'usb-salient': 'Saved Controller'}
            state['customKey'] = 'preserved'
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['name'] == 'DualSense Wireless Controller')
            key = row['id']
            result = wake.set_controller_audio(self.home, key, True, host=self.host)
            self.assertTrue(result['enabled'])
            self.assertTrue(result['restoredDefault'])
            self.assertEqual(self.default_sink, self.DEFAULT_SINK)
            self.assertIn(['set-card-profile', card['name'],
                           'output:analog-stereo+input:mono-fallback'], self.pactl_calls)
            self.assertIn(['set-default-sink', self.DEFAULT_SINK], self.pactl_calls)
            saved = wake.wake_monitor_settings(self.home)
            self.assertTrue(saved['audioOutput'][key])
            self.assertEqual(saved['aliases'], {'usb-salient': 'Saved Controller'})
            self.assertEqual(saved['customKey'], 'preserved')
            self.assertEqual(wake.wake_monitor_path(self.home).stat().st_mode & 0o777, 0o600)
            row = self.row_for(key)
            self.assertTrue(row['audio']['enabled'])
            self.pactl_calls.clear()
            wake.set_controller_audio(self.home, key, False, host=self.host)
            self.assertEqual(self.default_sink, self.DEFAULT_SINK)
            self.assertIn(['set-card-profile', card['name'], 'off'], self.pactl_calls)
            saved = wake.wake_monitor_settings(self.home)
            self.assertFalse(saved['audioOutput'][key])
            self.assertEqual(saved['aliases'], {'usb-salient': 'Saved Controller'})
            self.assertEqual(saved['customKey'], 'preserved')
            for bad_key, bad_value in ((key, 'yes'), ('not-a-key', True), ('adapter-' + '0' * 32, True)):
                with self.assertRaises(ValueError):
                    wake.set_controller_audio(self.home, bad_key, bad_value, host=self.host)

    def test_manager_audio_action_routes_through_wake_module_with_validation(self):
        archive = build_pyz(current_version(), self.base)
        payload = self.base/'payload'
        release_manager.extract_payload(archive, payload)
        manager = manager_fixture.load_manager(payload)
        self.add_controller(3, serial='SERIAL1234')
        with patch.object(manager.core, 'HOME', self.home), \
                patch.object(wake, 'Host', return_value=self.host), \
                patch.object(wake, '_run_pactl', side_effect=self.pactl):
            key = next(row['id'] for row in manager.manager_wake.wake_inventory()['devices']
                       if row['name'] == 'DualSense Wireless Controller')
            self.assertTrue(manager.manager_wake.wake_inventory()['devices'][0]['audio']['available'])
            result = manager.manager_wake.controller_audio_action(key, True)
            self.assertTrue(result['enabled'])
            self.assertEqual(self.default_sink, self.DEFAULT_SINK)
            self.assertTrue(manager.manager_wake.wake_inventory()['devices'][0]['audio']['enabled'])
            with self.assertRaisesRegex(ValueError, 'whether to enable'):
                manager.manager_wake.controller_audio_action(key, 'yes')
            with self.assertRaisesRegex(ValueError, 'detected controller'):
                manager.manager_wake.controller_audio_action('bad-key', True)

    def test_reconcile_on_hotplug_applies_saved_preference_without_hijacking_default(self):
        path, card = self.add_controller(3, serial='SERIAL1234')
        self.host.usb(5, value='enabled')
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            row = next(item for item in self.rows() if item['name'] == 'DualSense Wireless Controller')
            key = row['id']
        # No saved preference: no audio commands are issued.
        self.pactl_calls.clear()
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            result = wake.reconcile_controller_audio(self.home, host=self.host)
        self.assertFalse(result['changed'])
        self.assertEqual(self.pactl_calls, [])
        # Save the preference and leave the card off to represent a reconnect.
        with wake.edit_wake_monitor(self.home) as state:
            state['audioOutput'] = {key: True}
            state['wakeDesired'] = {key: False}
        battery = path/'power_supply'/'controller_battery'
        battery.mkdir(parents=True)
        for field, value in (
                ('scope', 'Device'), ('type', 'Battery'),
                ('name', 'DualSense Wireless Controller'),
                ('capacity', '80'), ('status', 'Discharging')):
            (battery/field).write_text(value + '\n', encoding='utf-8')
        self.host.link(self.host.sysfs/'class'/'power_supply'/'controller_battery', battery)
        with patch.object(wake, '_run_pactl', side_effect=self.pactl):
            result = wake.reconcile_controller_audio(self.home, host=self.host)
            self.assertTrue(result['changed'])
            self.assertEqual(result['keys'], [key])
            self.assertEqual(self.default_sink, self.DEFAULT_SINK)
            self.assertIn(['set-card-profile', card['name'],
                           'output:analog-stereo+input:mono-fallback'], self.pactl_calls)
            self.assertIn(['set-default-sink', self.DEFAULT_SINK], self.pactl_calls)
            saved = wake.wake_monitor_settings(self.home)
            self.assertTrue(saved['audioOutput'][key])
            self.assertFalse(saved['wakeDesired'][key])
            row = self.row_for(key)
            self.assertEqual(row['classification'], wake.CONTROLLER)
            self.assertFalse(row['enabled'])
            self.assertTrue(row['audio']['enabled'])
            self.assertEqual([item['name'] for item in wake.controller_batteries(
                host=self.host, home=self.home)], ['DualSense Wireless Controller'])
            self.pactl_calls.clear()
            result = wake.reconcile_controller_audio(self.home, host=self.host)
            self.assertFalse(result['changed'])
            self.assertFalse(any(call[:2] == ['set-card-profile'] for call in self.pactl_calls))
        # Explicit helper invocation stays idempotent and also preserves the default sink.
        self.assertEqual(self.default_sink, self.DEFAULT_SINK)


if __name__ == '__main__':
    unittest.main()
