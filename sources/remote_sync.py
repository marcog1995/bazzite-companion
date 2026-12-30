"""Revision-checked adapter for the Manager's canonical configuration files."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shlex
import secrets
import select
import socket
import struct
import threading
import time
from pathlib import Path

import manager_actions
import manager_catalog
import manager_components
import manager_controllers
import manager_core as core
import manager_displays
import manager_keyboard
import manager_reference
import wake_on_controller
import config_transaction
import bcm_paths
import remote_access as access

CONTROLLER_FIELDS = {'name', 'buttons', 'action', 'hold_ms', 'cooldown_ms', 'enabled', 'sync_id'}
KEYBOARD_FIELDS = {'hold_ms', 'id', 'name', 'key', 'modifiers', 'action', 'enabled'}
OUTPUT_FIELDS = {'enabled', 'primary', 'mode', 'scale', 'orientation', 'hdr', 'position', 'mirror', 'vrr'}
BACKUP = access.ROOT / 'remote-last-backup.json'


class ConfigurationChanges:
    """Notify connected phones when any interface writes a shared configuration file."""
    events = struct.Struct('iIII')

    def __init__(self, *, local=False):
        self.lock = threading.Condition()
        self.cursor = str(secrets.randbits(64))
        self.initial_cursor = int(self.cursor)
        self.hotplug_cursor = self.cursor
        self.closed = False
        self.local = local
        self.recent = {}
        # A device can keep two pages open. Its other requests fall back to polling.
        self.slots = threading.BoundedSemaphore(12)
        self.owners = {}
        self.owner_lock = threading.Lock()
        self.interests = {
            core.CONF: {'controller-steam-runtime.json','controllers','displays.json','hotkeys.json','preferences.json',
                      'custom-actions.json','automations.json','action-aliases.json','ssh-aliases.json','action-favorites.json',
                      'remote-controller-preference.json','components.json','version',
                      'wake-on-lan.json','wake-on-lan-observed.json','component-state.json',
                      'sleep-timer.json','file-transfer-changes.json','remote-stream-layout.json',access.DEVICES.name,
                      'wake-bluetooth.json','controller-wake-devices.json','wake-session-switch','wake-session-switch.json'},
            core.UNIVERSAL_CONF: {'steam.json','generic.json'},
            core.BIN.parent: {core.BIN.name,core.CUSTOM_BIN.name},
            core.BIN: None, core.CUSTOM_BIN: None,
        }
        self.wake_dir = wake_on_controller.wake_monitor_path(core.HOME).parent
        if self.wake_dir != core.CONF:
            self.interests.setdefault(self.wake_dir,set()).update({
                'wake-bluetooth.json','controller-wake-devices.json'})
        if not local:
            # logind replaces its session/user records when the active graphical
            # session changes. Gamescope and the input daemon can become ready
            # after that notification, so also observe their socket creation.
            self.session_runtime = bcm_paths.runtime_dir()
            self.interests[Path('/run/systemd/sessions')] = None
            self.interests[Path('/run/systemd/users')] = {str(os.getuid())}
            self.interests.setdefault(self.session_runtime,set())
            self.interests[Path('/run/ydotool')] = {'socket'}
            self.interests[Path('/run')] = {'ydotool'}
            self.interests[Path('/dev')] = {'uinput'}
        if local:
            self.interests[core.CONF].update({'file-transfer-progress.json','manager-ui.json',
                                            'remote-settings.json','remote-paused.json','wake-session-switch.json'})
            systemd = core.HOME/'.config/systemd/user'
            self.interests[systemd] = {'default.target.wants'}
            self.interests[systemd/'default.target.wants'] = None
        # Keep a watch above the settings root so first install and Complete
        # Cleanup can create a new directory without stranding the old watch.
        self.interests.setdefault(core.HOME,set()).update({'.bashrc', '.config'})
        self.interests.setdefault(core.CONF.parent,set()).add(core.CONF.name)
        config_home = Path(os.environ.get('XDG_CONFIG_HOME') or core.HOME/'.config')
        data_home = Path(os.environ.get('XDG_DATA_HOME') or core.HOME/'.local/share')
        self.interests.setdefault(config_home,set()).update({'kwinoutputconfig.json','kscreen'})
        self.interests[data_home/'kscreen'] = None
        libc = ctypes.CDLL(None, use_errno=True)
        self.fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), 'Cannot watch Manager configuration')
        self.add = libc.inotify_add_watch
        self.add.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        self.remove = libc.inotify_rm_watch
        self.drm_socket = None
        try:
            uevents = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM | socket.SOCK_CLOEXEC,
                                     getattr(socket, 'NETLINK_KOBJECT_UEVENT', 15))
        except OSError:
            pass
        else:
            try:
                uevents.bind((0, 1))
            except OSError:
                uevents.close()
            else:
                self.drm_socket = uevents
        self.watches = {}
        pipes = ()
        try:
            self.watch_directories()
            pipes = self.stop_read, self.stop_write = os.pipe()
            self.worker = threading.Thread(target=self.monitor, daemon=True)
            self.worker.start()
        except Exception:
            for fd in (self.fd, *pipes):
                os.close(fd)
            if self.drm_socket is not None:
                self.drm_socket.close()
            raise

    def watch_directories(self):
        current = {}
        for path, names in self.interests.items():
            # Close-write, move, create and delete, including atomic replacements.
            mask = 0x00000fc8
            if not self.local and path in (Path('/dev'),Path('/run/ydotool')):
                mask |= 0x4  # Also observe logind ACL and socket permission changes.
            wd = self.add(self.fd, os.fsencode(path), mask)
            if wd >= 0:
                current[wd] = path,names
        # A renamed directory keeps its kernel watch even after leaving the tree.
        for wd in self.watches.keys() - current.keys():
            self.remove(self.fd, wd)
        self.watches = current

    @staticmethod
    def drm_change(packet, sender):
        fields = packet.split(b'\0')
        return sender[0] == 0 and b'SUBSYSTEM=drm' in fields and (
            b'HOTPLUG=1' in fields or b'ACTION=add' in fields or b'ACTION=remove' in fields)

    @staticmethod
    def controller_change(packet, sender):
        return (wake_on_controller.controller_uevent(packet, sender) or
                wake_on_controller.controller_battery_uevent(packet, sender))

    def monitor(self):
        poll = select.poll()
        poll.register(self.fd, select.POLLIN)
        poll.register(self.stop_read, select.POLLIN)
        if self.drm_socket is not None:
            poll.register(self.drm_socket, select.POLLIN)
        while True:
            ready = dict(poll.poll())
            if self.stop_read in ready:
                return
            changed = hotplug = False
            affected = set()
            if self.drm_socket is not None and self.drm_socket.fileno() in ready:
                try:
                    packet, sender = self.drm_socket.recvfrom(16384)
                    changed = hotplug = self.drm_change(packet, sender)
                    if hotplug:
                        affected.add('hardware')
                    elif self.controller_change(packet,sender):
                        changed = True
                        affected.add('controller-hardware')
                    elif self.local and sender[0] == 0 and any(
                            subsystem in packet.split(b'\0') for subsystem in
                            (b'SUBSYSTEM=sound',b'SUBSYSTEM=bluetooth',b'SUBSYSTEM=net')):
                        changed = True
                        affected.add('hardware')
                except OSError:
                    changed = hotplug = True
                    affected.add('*')
            if self.fd in ready:
                data = os.read(self.fd, 65536)
                refresh = False
                pos = 0
                while pos < len(data):
                    wd, mask, _, size = self.events.unpack_from(data, pos)
                    pos += self.events.size
                    name = os.fsdecode(data[pos:pos+size].split(b'\0',1)[0])
                    pos += size
                    path,names = self.watches.get(wd,(None,None))
                    # IN_IGNORED follows automatic removal or our own rm_watch.
                    if mask & 0x8000:
                        if self.watches.pop(wd, None) is None:
                            continue
                        refresh = changed = True
                        affected.add('*')
                        continue
                    # Reconcile watches on overflow, self-delete/move or directory
                    # creation/move-in. Ordinary file writes need no new watches.
                    if mask & 0x4c00 or (mask & 0x40000000 and mask & 0x180):
                        refresh = True
                    session_socket = not self.local and path == self.session_runtime and re.fullmatch(r'gamescope-[0-9]+',name)
                    if mask & 0x4000 or names is None or name in names or session_socket:
                        changed = True
                        if mask & 0x4000 or path is None:
                            affected.add('*')
                        elif ((path == core.CONF.parent and name == core.CONF.name) or
                              (path == core.HOME and name == '.config')):
                            affected.add('*')
                        elif name == 'controller-steam-runtime.json':
                            affected.add('controller-hardware')
                        elif path in (core.CONF,core.UNIVERSAL_CONF):
                            affected.add(name if names and name in names else '*')
                        elif path == self.wake_dir:
                            affected.add('controller-hardware')
                        elif 'systemd' in path.parts:
                            affected.add('services')
                        elif path.name == 'kscreen' or name in ('kwinoutputconfig.json','kscreen'):
                            affected.add('hardware')
                        else:
                            affected.add('actions')
                if refresh:
                    self.watch_directories()
            if changed:
                with self.lock:
                    self.cursor = str(int(self.cursor) + 1)
                    if self.local:
                        self.recent.update(dict.fromkeys(affected,int(self.cursor)))
                    if hotplug:
                        self.hotplug_cursor = self.cursor
                    self.lock.notify_all()

    def reserve(self, owner):
        with self.owner_lock:
            if owner is not None and self.owners.get(owner, 0) >= 2 or not self.slots.acquire(blocking=False):
                return False
            if owner is not None:
                self.owners[owner] = self.owners.get(owner, 0) + 1
            return True

    def release(self, owner):
        with self.owner_lock:
            if owner is not None:
                self.owners[owner] -= 1
                if not self.owners[owner]:
                    del self.owners[owner]
        self.slots.release()

    def streaming_changed(self):
        with self.lock:
            self.cursor = str(int(self.cursor) + 1)
            self.lock.notify_all()

    def wait(self, cursor, media=None, revision=None, connection=None, *, owner=None):
        if not self.reserve(owner):
            return None
        try:
            # A browser can replace a pending watch when Dashboard visibility changes.
            poll = select.poll() if connection is not None else None
            if poll:
                poll.register(connection, select.POLLRDHUP)
            deadline = time.monotonic() + (25 if media else 55)
            with self.lock:
                while not self.closed and self.cursor == cursor and (not media or str(media.revision) == revision):
                    left = deadline - time.monotonic()
                    if left <= 0 or (poll and poll.poll(0)):
                        break
                    self.lock.wait(min(left, 3) if poll else left)
                return None if self.closed else self.cursor
        finally:
            self.release(owner)

    def local_changes(self, cursor):
        current = self.wait(cursor) if cursor else self.cursor
        if current is None:
            return None
        with self.lock:
            if not cursor or not self.initial_cursor <= int(cursor) <= int(self.cursor):
                keys = ['*']
            else:
                keys = sorted(key for key,revision in self.recent.items() if revision > int(cursor))
            return {'cursor':self.cursor, 'keys':keys}

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self.lock.notify_all()
        os.write(self.stop_write,b'x')
        self.worker.join()
        if self.drm_socket is not None:
            self.drm_socket.close()
        for fd in (self.fd, self.stop_read, self.stop_write):
            os.close(fd)


def only(fields, row):
    return {name: value for name, value in row.items() if name in fields}


def display_profiles(doc):
    return {name: only({'description', 'audio'}, profile) | {
        'outputs': {output: only(OUTPUT_FIELDS, options) for output, options in profile['outputs'].items()}
    } for name, profile in doc['profiles'].items()}


def keyboard_rows():
    bindings=manager_keyboard.get_hotkeys()['bindings']
    rows={row['id']: only(KEYBOARD_FIELDS,row) for row in bindings}
    if len(rows)!=len(bindings):
        raise ValueError('Duplicate keyboard identities')
    return rows


def model():
    screens = manager_displays.get_screens()['doc']
    return {
        'streamingProfiles':screens.get('streamingProfiles',{}),
        'controllers': {kind: {manager_controllers.remote_controller_id(kind, row): only(CONTROLLER_FIELDS, row)
                               for row in manager_controllers.controller_bindings(kind)} for kind in core.CONTROLLER_KINDS},
        'keyboard': keyboard_rows(),
        'displays': display_profiles(screens),
        'preferred': manager_controllers.preferred_controller(),
        'controllerSync': access.read(config_transaction.PREFERENCE, {}).get('sync', True),
        'favorites': manager_catalog.action_favorites(),
    }


def revision(document):
    raw = json.dumps(document, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def catalog_stamp():
    paths = (core.ALIASES.MANIFEST, core.ALIASES.PREFERENCES, manager_actions.custom_actions_path(),
             core.BIN, core.CUSTOM_BIN, core.HOME/'.bashrc', core.CONF/'components.json',
             core.CONF/'component-state.json',core.CONF/'automations.json',access.DEVICES)
    marks = []
    for path in paths:
        try:
            info = path.stat()
            marks.append((info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
        except FileNotFoundError:
            marks.append(None)
    return revision([core.APP_VERSION, marks, manager_displays.cached_cec_operations()])


def version_info(device):
    with core.controller_config_lock():
        return {'revision': revision(model()), 'catalogStamp': catalog_stamp(),
                'receipt': access.read(config_transaction.RECEIPTS, {}).get(device)}


def catalog(*, reviewed_cec=False):
    """Publish safe command references without copying fixed custom argv to a device."""
    aliases = manager_catalog.get_aliases()
    ssh = manager_catalog.ssh_command_catalog(aliases,reviewed_cec=reviewed_cec)['groups']
    menu = {entry['id']: entry for group in manager_catalog.actions_test_catalog(ssh)['groups'] for entry in group['entries']}
    alias_targets = {row['name']:row['target'] for row in aliases['aliases']}
    for group in ssh:
        for entry in group['entries']:
            descriptor = alias_targets.get(entry['name'],'') if group['id'] == 'aliases' else ''
            entry['custom'] = group['id'] == 'custom' or descriptor.startswith('custom:')
            if entry['component'] == 'clipboard':
                if descriptor:
                    _, _, *arguments = core.ALIASES.target_descriptor(descriptor)
                else:
                    _, *arguments = shlex.split(entry['command'])
                operation = arguments[0] if arguments else ''
                entry['clipboard'] = {'':'insert','--text':'insert','--read':'read','--copy':'copy-selection',
                                      '--paste':'paste-pc','--probe':'probe'}.get(operation)
            entry['runnable'] = (entry['id'] in menu and entry['component'] != 'clipboard' and
                                 (group['id']!='displays' or entry['name']!='Edit layouts on PC'))
            entry['confirm'] = 'EXECUTE' if (entry['risk'] or entry['custom'] or menu.get(entry['id'], {}).get('highRisk')) else ''
            if entry['custom'] and group['id'] == 'custom':
                entry['command'] = entry.get('shortCommand') or ''
    supported = manager_actions.supported_actions()
    return {'groups': ssh, 'aliases': aliases['aliases'], 'targets': aliases['targets'],
            'selectable': manager_actions.selectable_actions(), 'supported': supported,
            'defaultHoldMs': {action: core.CONTROLLER.default_hold_ms(action) for action in supported},
            'minHoldMs': {action: core.CONTROLLER.minimum_hold_ms(action) for action in supported}}


def snapshot(device=None, *, committing=False):
    with core.controller_config_lock():
        if not committing:
            config_transaction.recover()
        config = model()
        defaults = {}
        for kind in core.CONTROLLER_KINDS:
            doc = json.loads(core.controller_path(kind)[1].read_text())
            rows = doc['bindings'] if kind == 'steam' else doc['profiles'][kind]
            defaults[kind] = {manager_controllers.remote_controller_id(kind, row): only(CONTROLLER_FIELDS, row) for row in rows}
        return {'protocol': 1, 'manager': core.APP_VERSION, 'configuration': config,
                'revision': revision(config), 'catalogStamp': catalog_stamp(),
                'receipt': access.read(config_transaction.RECEIPTS, {}).get(device),
                'catalog': catalog(), 'defaults': defaults,
                'components':{**manager_components.installed_components(),'controllers':core.installed_universal()},
                'controllers': {kind: {'label': manager_controllers.CONTROLLER_LABELS[kind],
                                      'buttons': list(core.CONTROLLER.STEAM_BUTTONS if kind == 'steam' else core.CONTROLLER.GENERIC_BUTTONS)}
                                for kind in core.CONTROLLER_KINDS},
                'glyphs': manager_reference.controller_glyphs()}


def strict(obj, fields, limit=None):
    if (not isinstance(obj, dict) or set(obj) - fields or
            (limit is not None and len(obj) > limit)):
        raise ValueError('Invalid configuration fields')


def clean_controllers(doc, source):
    result = {}
    seen = {}
    if not isinstance(doc, dict) or set(doc) != set(core.CONTROLLER_KINDS):
        raise ValueError('Four controller profiles are required')
    for kind, entries in doc.items():
        if not isinstance(entries, dict) or len(entries) > 80:
            raise ValueError('Maximum 80 controller bindings per profile')
        result[kind] = []
        for key, row in entries.items():
            strict(row, CONTROLLER_FIELDS)
            manager_controllers.validate_name(row.get('name',''))
            if (not re.fullmatch(r'[0-9a-f]{32}', key) or not isinstance(row.get('buttons'), list) or
                    not all(isinstance(button, str) for button in row['buttons']) or
                    not isinstance(row.get('action'), str) or
                    not isinstance(row.get('enabled', True), bool)):
                raise ValueError('Invalid controller binding')
            uid = row.get('sync_id')
            if uid is not None and (not isinstance(uid, str) or not re.fullmatch(r'[0-9a-f]{32}', uid) or
                                    (kind != source and seen.setdefault(uid, row['action']) != row['action'])):
                raise ValueError('Conflicting synchronized mapping identity')
            result[kind].append({**row, 'remote_id': key})
    return result


class RevisionConflict(Exception):
    pass


def apply(request, device):
    with core.controller_config_lock():
        config_transaction.recover()
        strict(request, {'revision', 'configuration', 'syncSource', 'transaction'})
        before = model()
        transaction = request.get('transaction')
        if not isinstance(transaction, str) or not re.fullmatch(r'[0-9a-f]{32}', transaction):
            raise ValueError('A synchronization ID is required')
        receipts = access.read(config_transaction.RECEIPTS, {})
        if receipts.get(device) == transaction:
            return snapshot(device)
        if request.get('revision') != revision(before):
            raise RevisionConflict
        after = request.get('configuration')
        if not isinstance(after, dict) or set(after) - {'favorites','streamingProfiles'} != set(before) - {'favorites','streamingProfiles'}:
            raise ValueError('Incomplete configuration')
        # Older clients omit favorites when applying a configuration.
        after = {**after, 'favorites':after.get('favorites',before['favorites'])}
        after.setdefault('streamingProfiles',before.get('streamingProfiles',{}))
        core.SCREENS.validate_streaming(after['streamingProfiles'])
        source = request.get('syncSource')
        rows = clean_controllers(after['controllers'], source)
        if (after['preferred'] not in core.CONTROLLER_KINDS or type(after['controllerSync']) is not bool or
                not isinstance(after['keyboard'], dict) or len(after['keyboard']) > 64 or
                not isinstance(after['displays'], dict) or len(after['displays']) > 10):
            raise ValueError('Invalid configuration')
        for key, row in after['keyboard'].items():
            strict(row, KEYBOARD_FIELDS)
            if row.get('id') != key:
                raise ValueError('Invalid keyboard identity')
        for name, profile in after['displays'].items():
            strict(profile, {'description', 'outputs', 'audio'})
            if not isinstance(profile.get('description', ''), str) or len(profile.get('description', '')) > 300:
                raise ValueError('Invalid display description')
            if 'audio' in profile:
                core.DISPLAY_AUDIO.validate_audio_config(profile['audio'])
            outputs = profile.get('outputs')
            if not isinstance(outputs, dict) or len(outputs) > 32:
                raise ValueError('Invalid display outputs')
            for options in outputs.values():
                strict(options, OUTPUT_FIELDS)
        changed = [kind for kind in rows if before['controllers'][kind] != after['controllers'][kind]]
        if source is not None and (changed != [source] or not after['controllerSync']):
            raise ValueError('Choose a single changed controller for cross-controller synchronization')
        previous = config_transaction.copy_files()
        access.write(BACKUP, previous)
        access.write(config_transaction.JOURNAL, previous)
        config_transaction.sync_directories(config_transaction.JOURNAL.parent)
        try:
            if before['displays'] != after['displays'] or before.get('streamingProfiles',{})!=after['streamingProfiles']:
                baseline = manager_displays.get_screens()['doc']
                if (display_profiles(baseline)!=before['displays'] or
                        baseline.get('streamingProfiles',{})!=before.get('streamingProfiles',{})):
                    raise ValueError('Display profiles changed. Synchronize before saving.')
                profiles = baseline['profiles'] if before['displays']==after['displays'] else after['displays']
                manager_displays.save_screens({**baseline,'profiles':profiles,
                                               'streamingProfiles':after['streamingProfiles']},baseline,
                    mappings={**rows,'keyboard':after['keyboard'].values()})
            if source:
                manager_controllers.save_controller_synchronized(source, rows[source])
            else:
                for kind in changed:
                    manager_controllers.save_controller(kind, rows[kind], restart_reader=False)
            if before['keyboard'] != after['keyboard']:
                hotkeys = {'version': 2, 'bindings': list(after['keyboard'].values())}
                manager_keyboard.validate_hotkeys(hotkeys)
                old_combos = {(row['key'], frozenset(row['modifiers'])) for row in before['keyboard'].values()
                              if row.get('enabled', True)}
                edits = [row for row in hotkeys['bindings'] if (row['key'], frozenset(row['modifiers'])) not in old_combos]
                conflicts = manager_keyboard.keyboard_conflicts({'bindings': edits})
                if conflicts:
                    raise ValueError('KDE already uses ' + conflicts[0]['combination'])
                manager_keyboard.save_hotkeys(hotkeys)
            if before['displays'] != after['displays']:
                lost = {row['action'] for group in (*rows.values(), after['keyboard'].values())
                        for row in group if row['action'].startswith(('target:profile:','target:profile-preview:','target:profile-show:'))} - manager_actions.aliased_target_ids()
                if lost:
                    raise ValueError('Reassign mappings that use the removed display profiles')
            if before['preferred'] != after['preferred']:
                manager_controllers.set_preferred_controller(after['preferred'])
            if before['controllerSync'] != after['controllerSync']:
                access.write(config_transaction.PREFERENCE, {'sync': after['controllerSync']})
            if before['favorites'] != after['favorites']:
                manager_catalog.save_action_favorites(after['favorites'])
            if changed and not source:
                config_transaction.refresh_changed_controller_readers(changed)
            receipts = {key: value for key, value in receipts.items() if key in access.devices()}
            receipts[device] = transaction
            access.write(config_transaction.RECEIPTS, receipts)
            response=snapshot(device,committing=True)
            config_transaction.finish_transaction()
        except Exception:
            if config_transaction.JOURNAL.exists():
                config_transaction.recover()
            else:
                config_transaction.restore(previous)
            raise
        return response
