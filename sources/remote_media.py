"""On-demand MPRIS sessions shared by the authenticated Remote listeners."""
from user_errors import UserError
import base64
import hashlib
import logging
import os
import re
import secrets
import subprocess
import threading
import time

PREFIX = 'org.mpris.MediaPlayer2.'
PATH = '/org/mpris/MediaPlayer2'
PLAYER = PREFIX + 'Player'
DBUS = 'org.freedesktop.DBus'
PROPS = DBUS + '.Properties'


def label(value):
    if not isinstance(value, str) or re.match(r'^(?:/|[a-z]+://)', value.strip(), re.I):
        return ''
    return ' '.join(re.sub(r'[\x00-\x1f\u202a-\u202e\u2066-\u2069]', ' ', value[:240]).split())


def artwork(value):
    """Only inline images and public, identifier-only CDN paths. Never open a file or URL."""
    if not isinstance(value, str) or len(value) > 96000:
        return None
    if re.fullmatch(r'https://(?:i\.scdn\.co/image/[a-fA-F0-9]{40}|i\.ytimg\.com/vi/[\w-]{11}/(?:default|mqdefault|hqdefault)\.jpg)', value):
        return value
    head, _, encoded = value.partition(',')
    magic = {'data:image/png;base64': b'\x89PNG\r\n\x1a\n', 'data:image/jpeg;base64': b'\xff\xd8\xff'}
    if head in magic:
        try:
            if base64.b64decode(encoded, validate=True).startswith(magic[head]):
                return value
        except ValueError:
            pass
    return None


def number(value):
    return type(value) in (float, int) and 0 <= value <= 2**53-1


def describe(owner, app, props, writable):
    status = props.get('PlaybackStatus')
    if props.get('CanControl') is not True or status not in ('Playing', 'Paused'):
        return None
    actions = [key for key, flag in [('Play' if status == 'Paused' else 'Pause',
                                      'CanPlay' if status == 'Paused' else 'CanPause'),
                                     ('Previous','CanGoPrevious'), ('Next','CanGoNext')]
               if props.get(flag) is True]
    if status == 'Paused' and 'Play' not in actions:
        return None
    meta = props.get('Metadata')
    meta = meta if isinstance(meta, dict) else {}
    artist = meta.get('xesam:artist', [])
    artist = ', '.join(filter(None, map(label, artist[:5]))) if isinstance(artist, list) else label(artist)
    track = meta.get('mpris:trackid')
    duration, position = meta.get('mpris:length'), props.get('Position')
    volume = props.get('Volume')
    title = label(meta.get('xesam:title'))
    token = hashlib.sha256(str((owner, track, title, artist, duration)).encode()).hexdigest()[:32]
    row = dict(id=owner, token=token, app=label(app) or 'Media player', title=title,
               artist=artist[:240], status=status, actions=actions, art=artwork(meta.get('mpris:artUrl')))
    if number(duration) and duration and number(position):
        row.update(duration=duration/1e6, position=min(position,duration)/1e6,
                   rate=props.get('Rate') if number(props.get('Rate')) else 1)
        if (props.get('CanSeek') is True and isinstance(track, str)
                and re.fullmatch(r'(?:/[a-zA-Z0-9_]+)+', track) and not track.endswith('/NoTrack')):
            actions.append('Seek')
    if writable and number(volume):
        row['volume'] = volume
        actions.append('Volume')
    return row if actions else None


def application_volume(raw, desktop):
    # Haruna 1.9.1 reads in percent but accepts MPRIS fractions on write.
    return raw / 100 if desktop == 'org.kde.haruna' and number(raw) else raw


class Media:
    def __init__(self, changes, audio=None):
        self.audio = audio
        self.listener = None
        self.output = None
        self.output_checked = 0
        self.volume_until = self.players_until = 0
        self.desktop = {}
        self.peaks = {}
        self.condition = changes.lock if changes else threading.Condition()
        self.lock = threading.Lock()
        self.revision = secrets.randbits(64)
        self.thread = None
        self.closed = False
        self.rows = []
        self.updated = 0
        self.scanned = None
        self.writable = {}
        self.identities = {}
        self.rejected = {}
        self.activity = {}
        self.bus = None

    def notify(self):
        with self.condition:
            self.revision += 1
            self.condition.notify_all()

    def start(self, *, volume=False, players=True):
        with self.condition:
            if self.closed:
                return
            self.until = time.monotonic() + 35
            if volume:
                self.volume_until = self.until
            if players:
                self.players_until = self.until
            if not self.thread:
                self.thread = threading.Thread(target=self.monitor, daemon=True, name='Remote MPRIS')
                self.thread.start()

    def close(self):
        with self.condition:
            self.closed = True
            if self.thread and hasattr(self, 'context'):
                self.context.wakeup()
            self.notify()

    def monitor(self):
        subscriptions = []
        try:
            import gi
            from gi.repository import Gio, GLib
            try:
                gi.require_version('Playerctl', '2.0')
                from gi.repository import Playerctl
            except (ImportError, ValueError):
                Playerctl = None
            self.lib, self.gio, self.glib = Playerctl, Gio, GLib
            context = self.context = GLib.MainContext.new()
            context.push_thread_default()
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

            def event(conn, sender, path, interface, member, params, *args):
                if time.monotonic() >= self.players_until:
                    return
                if member == 'NameOwnerChanged':
                    if not params.get_child_value(0).get_string().startswith(PREFIX):
                        return
                elif member == 'PropertiesChanged':
                    if params.get_child_value(0).get_string() != PLAYER:
                        return
                    changed = params.get_child_value(1)
                    if (changed.n_children() == 1 and changed.lookup_value('Position', None) is not None
                            and not params.get_child_value(2).n_children()):
                        return
                self.notify()

            for sender, interface, member, path in (
                    (DBUS, DBUS, 'NameOwnerChanged', '/org/freedesktop/DBus'),
                    (None, PROPS, 'PropertiesChanged', PATH), (None, PLAYER, 'Seeked', PATH)):
                subscriptions.append(bus.signal_subscribe(sender, interface, member, path, None,
                                                          Gio.DBusSignalFlags.NONE, event))
            with self.lock:
                self.bus = bus
            self.notify()
            timer = GLib.timeout_source_new_seconds(5)
            timer.set_callback(lambda *_: True)
            timer.attach(context)
            while not self.closed and time.monotonic() < self.until:
                context.iteration(True)
            timer.destroy()
        except Exception as exc:
            # Do not log player names, titles or bus addresses.
            logging.debug('MPRIS monitor unavailable (%s)', type(exc).__name__)
        finally:
            for subscription in subscriptions:
                bus.signal_unsubscribe(subscription)
            if 'context' in locals():
                context.pop_thread_default()
            with self.lock:
                self.watch_output(False)
                self.output = None
                self.output_checked = 0
                self.desktop.clear()
                self.peaks.clear()
                self.bus = None
                self.rows = []
                self.scanned = None
                self.identities.clear()
                self.rejected.clear()
                self.writable.clear()
                self.activity.clear()
            with self.condition:
                self.thread = None

    def call(self, owner, interface, method, args=None, path=PATH):
        return self.bus.call_sync(owner, path, interface, method, args, None,
                                  self.gio.DBusCallFlags.NO_AUTO_START, 600, None).unpack()

    def daemon(self, method, args=None):
        return self.call(DBUS, DBUS, method, args, '/org/freedesktop/DBus')[0]

    def watch_output(self, needed):
        """One Pulse subscription for all browsers needing system volume."""
        if self.listener and (not needed or self.listener.poll() is not None):
            self.source.destroy()
            self.listener.terminate()
            try:
                self.listener.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.listener.kill()
                self.listener.wait()
            self.listener.stdout.close()
            self.listener = None
        if not needed or self.listener:
            return

        def changed(*args):
            try:
                chunk = os.read(process.stdout.fileno(), 8192)
            except (OSError, ValueError):
                return False
            if b' on sink ' in chunk or b' on server ' in chunk:
                self.output_checked = 0
                self.notify()
            return bool(chunk)

        try:
            process = subprocess.Popen(['pactl','subscribe'], stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, env={**os.environ,'LC_ALL':'C'})
        except OSError:
            return
        self.listener = process
        self.source = self.glib.unix_fd_source_new(process.stdout.fileno(), self.glib.IOCondition.IN)
        self.source.set_callback(changed)
        self.source.attach(self.context)

    def read(self, owner):
        variant = self.glib.Variant
        props = self.call(owner, PROPS, 'GetAll', variant('(s)', (PLAYER,)))[0]
        if owner not in self.writable:
            writable = False
            try:
                xml = self.call(owner, DBUS+'.Introspectable', 'Introspect')[0]
                interface = self.gio.DBusNodeInfo.new_for_xml(xml).lookup_interface(PLAYER)
                prop = interface and interface.lookup_property('Volume')
                writable = bool(prop and prop.flags & self.gio.DBusPropertyInfoFlags.WRITABLE)
            except self.glib.Error:
                pass
            self.writable[owner] = writable
        if owner not in self.identities:
            try:
                identity = self.call(owner, PROPS, 'Get', variant('(ss)', (PREFIX[:-1], 'Identity')))[0]
                self.identities[owner] = label(identity)
            except self.glib.Error:
                self.identities[owner] = ''
        if self.writable[owner] and owner not in self.desktop:
            try:
                self.desktop[owner] = self.call(owner, PROPS, 'Get', variant('(ss)', (PREFIX[:-1], 'DesktopEntry')))[0]
            except self.glib.Error:
                self.desktop[owner] = ''
        props['Volume'] = application_volume(props.get('Volume'), self.desktop.get(owner))
        app = self.identities[owner]
        meta = props.get('Metadata')
        row = describe(owner, app, props, self.writable[owner])
        if row:
            rejected = self.rejected.get(row['token'], set())
            row['actions'] = [key for key in row['actions'] if key not in rejected]
            if not row['actions'] or (row['status'] == 'Paused' and 'Play' not in row['actions']):
                row = None
        return row, meta.get('mpris:trackid') if isinstance(meta,dict) else None

    def system_output(self, required):
        if not self.audio:
            return None
        needed = required or time.monotonic() < self.volume_until or (
            time.monotonic() < self.players_until and any('Volume' not in row['actions'] for row in self.rows))
        self.watch_output(needed)
        if not needed:
            self.output = None
            self.output_checked = 0
        elif not self.output_checked or time.monotonic() - self.output_checked >= 20:
            self.output_checked = time.monotonic()
            self.output = self.audio()
        return self.output if required else None

    def snapshot(self, *, volume=False, players=True):
        with self.lock:
            revision = self.revision
            if not self.bus:
                return {'players': [], 'revision': str(revision)}
            if players:
                revision = self.scan()
            rows = self.rows if players else []
            required = volume or any('Volume' not in row['actions'] for row in rows)
            return {'players': rows, 'revision': str(revision), 'systemVolume': self.system_output(required)}

    def scan(self):
        # Collapse bursts of metadata and capability signals into a single D-Bus read.
        delay = self.updated + .15 - time.monotonic()
        if delay > 0 and self.scanned != self.revision:
            time.sleep(delay)
        revision = self.revision
        if self.scanned == revision and time.monotonic()-self.updated < 15:
            return revision
        rows, seen = [], set()
        old = {r['id']:r for r in self.rows}
        begin = time.monotonic()
        try:
            names = ([PREFIX + item.instance for item in self.lib.list_players()] if self.lib else
                     [name for name in self.daemon('ListNames') if name.startswith(PREFIX)])
            for name in names[:16]:
                if time.monotonic()-begin > 3:
                    break
                try:
                    owner = self.daemon('GetNameOwner', self.glib.Variant('(s)', (name,)))
                    if owner in seen:
                        continue
                    seen.add(owner)
                    row, _ = self.read(owner)
                except (self.glib.Error, TypeError, ValueError, IndexError):
                    continue
                if row:
                    if 'Volume' in row['actions']:
                        self.peaks[owner] = max(self.peaks.get(owner, 1), row['volume'])
                        row['volumeMax'] = self.peaks[owner]
                    prev = old.get(owner, {})
                    if prev.get('token') != row['token'] or prev.get('status') != row['status']:
                        self.activity[owner] = begin
                    rows.append(row)
        except self.glib.Error:
            pass
        self.activity = {r['id']:self.activity[r['id']] for r in rows}
        for cache in (self.identities, self.writable, self.desktop, self.peaks):
            for key in cache.keys() - seen:
                del cache[key]
        self.rows = sorted(rows, key=lambda r:(r['status']=='Playing', self.activity[r['id']]), reverse=True)
        self.updated, self.scanned = time.monotonic(), revision
        return revision

    def refused(self, error):
        return any(error.matches(self.gio.dbus_error_quark(), code) for code in (
            self.gio.DBusError.NOT_SUPPORTED, self.gio.DBusError.PROPERTY_READ_ONLY,
            self.gio.DBusError.UNKNOWN_PROPERTY, self.gio.DBusError.UNKNOWN_METHOD,
            self.gio.DBusError.FAILED))

    def set_output(self, action, value):
        if not self.audio:
            raise UserError('System audio unavailable')
        self.audio(action, value)
        self.output_checked = 0

    def command(self, data):
        with self.lock:
            owner, action = data.get('id'), data.get('action')
            if action in ('SystemVolume', 'SystemMute') and 'id' not in data and 'token' not in data:
                self.set_output(action, data.get('value'))
                self.notify()
                return {'ok': True, 'revision': str(self.revision)}
            if not self.bus or not any(r['id'] == owner for r in self.rows):
                raise UserError('Player unavailable')
            row = None
            try:
                row, track = self.read(owner)
                if not row or data.get('token') != row['token']:
                    raise UserError('Media changed')
                value = data.get('value')
                variant = self.glib.Variant
                if action in ('SystemVolume', 'SystemMute'):
                    if 'Volume' in row['actions'] or not self.output:
                        raise UserError('System audio unavailable')
                    self.set_output(action, value)
                elif action not in row['actions']:
                    raise UserError('Media changed')
                elif action == 'Volume':
                    if not number(value) or value > max(1, row['volume'], self.peaks.get(owner, 0)):
                        raise UserError('Invalid volume')
                    self.call(owner, PROPS, 'Set', variant('(ssv)', (PLAYER, 'Volume', variant('d', float(value)))))
                elif action == 'Seek':
                    if not number(value) or value > row['duration']:
                        raise UserError('Invalid position')
                    try:
                        self.call(owner, PLAYER, 'SetPosition', variant('(ox)', (track, round(value*1e6))))
                    except self.glib.Error as error:
                        # Some players implement only relative Seek. Never replay a timeout.
                        if not self.refused(error):
                            raise
                        current, _ = self.read(owner)
                        if not current or row['token'] != current['token'] or 'Seek' not in current['actions']:
                            raise UserError('Media changed') from error
                        offset = round((value-current['position'])*1e6)
                        self.call(owner, PLAYER, 'Seek', variant('(x)', (offset,)))
                else:
                    self.call(owner, PLAYER, action)
            except self.glib.Error as error:
                if row and self.refused(error):
                    if len(self.rejected) >= 32:
                        self.rejected.pop(next(iter(self.rejected)))
                    self.rejected.setdefault(row['token'], set()).add(action)
                raise UserError('Player rejected control') from error
            finally:
                self.notify()
            return {'ok': True, 'revision':str(self.revision)}
