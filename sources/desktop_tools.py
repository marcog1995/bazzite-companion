"""Desktop preferences and the embedded Manager's StatusNotifierItem."""
import html
import os
import subprocess
import threading
from pathlib import Path
import time

import bcm_paths
import remote_access as access
import release_manager

CATEGORIES = ('steam','battery','files','timer','warnings','pair','connect')
METRICS = ('cpu','gpu','memory','storage','uptime')
FILE = 'desktop-tools.json'
DEFAULT = dict(showStatus=True,showSteam=True,autostart=False,minimized=True,closeToTray=False,compactTray=True,notify=False,categories=list(CATEGORIES),metrics=list(METRICS))
WATCHER = 'org.kde.StatusNotifierWatcher'
MENU = [('Quick Panel','mini'),('Open Manager',''),('Dashboard','overview'),('Remote','remote-connections'),('Displays','screens'),
        ('Controllers','controller-devices'),('Actions','steam'),('Settings','manager-settings'),('Exit Manager','exit')]


def validate(data):
    result = {}
    for key,default in DEFAULT.items():
        value = data.get(key,default)
        if type(value) is not type(default) or isinstance(value,list) and (len(value)>len(default) or any(v not in default for v in value)):
            raise ValueError('Check desktop preferences.')
        result[key] = value
    return result


def settings():
    return validate(access.read(access.ROOT/FILE,{}))


def startup(enabled,home=None):
    path = (home or Path.home())/'.config/autostart'/release_manager.DESKTOP_FILE.name
    marker = 'X-Bazzite-Companion-Manager=true'
    if path.is_symlink() or path.exists() and marker not in path.read_text():
        raise ValueError('This login entry belongs to another application.')
    if enabled:
        if not release_manager.APP_FILE.is_file():
            raise ValueError('Install Manager before enabling login startup.')
        path.parent.mkdir(parents=True,exist_ok=True)
        content = ('[Desktop Entry]\nType=Application\nName=Bazzite Companion Manager\n'+marker+
                   '\nOnlyShowIn=KDE;\nExec=python3 "'+release_manager.desktop_executable()+'" --login\n')
        if path.is_file() and path.read_text()==content:
            return
        release_manager._atomic_bytes(path,content.encode())
    elif path.exists():
        path.unlink()
    else:
        return
    if home is None or home == Path.home():
        # The user manager can survive logout. Refresh KDE's generated
        # autostart unit before the next desktop session.
        try:
            subprocess.run(['systemctl','--user','daemon-reload'],check=False,timeout=5,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except (OSError,subprocess.SubprocessError):
            pass


def plasma_session():
    """Return the local KDE session identity, including its opening phase."""
    try:
        session = subprocess.check_output(['loginctl','show-user',str(os.getuid()),'-p','Display','--value'],
                                          text=True,timeout=3).strip()
        if not session:
            return None
        details = subprocess.check_output(['loginctl','show-session',session,'-p','Desktop','-p','Type',
                                           '-p','Remote','-p','State','-p','Active'],text=True,timeout=3)
    except (OSError,subprocess.SubprocessError):
        return None
    values = dict(line.split('=',1) for line in details.splitlines() if '=' in line)
    if (values.get('Desktop','').lower() in ('kde','plasma','plasmawayland') and
            values.get('Type') in ('wayland','x11') and values.get('Remote')=='no' and
            (values.get('State')=='opening' or values.get('Active')=='yes' and values.get('State')=='active')):
        return session
    return None


def manage(data):
    op = data.get('op')
    current = settings()
    if op=='save':
        updated = validate({**current,**data})
        if updated['autostart'] or updated['autostart']!=current['autostart']:
            startup(updated['autostart'])
        try:
            access.write(access.ROOT/FILE,updated)
        except Exception:
            if updated['autostart']!=current['autostart']:
                startup(current['autostart'])
            raise
        current = updated
    elif op=='test':
        if not notify('Test notification'):
            raise ValueError('Desktop notifications are unavailable in this session.')
    return current


PAGES = ('steam-library','overview','clipboard','controller-devices','remote-paired','remote-connections','manager-settings','steam')
_NOTIFY = 'org.freedesktop.Notifications'
_pending = {}
_lock = threading.Lock()
_context = None


def _open_page(page, token=''):
    if page not in PAGES:
        return
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION,None)
    app = bcm_paths.APP_ID
    path = '/'+app.replace('.','/')
    platform = {'activation-token':GLib.Variant('s',token)} if token else {}
    try:
        # Activate the existing GTK instance without starting another server.
        bus.call_sync(app,path,'org.gtk.Actions','Describe',GLib.Variant('(s)',('show-page',)),
                      None,Gio.DBusCallFlags.NO_AUTO_START,1500,None)
        bus.call_sync(app,path,'org.freedesktop.Application','ActivateAction',
                      GLib.Variant('(sava{sv})',('show-page',[GLib.Variant('s',page)],platform)),
                      None,Gio.DBusCallFlags.NO_AUTO_START,2500,None)
        return
    except GLib.Error:
        # No Manager or a previous version without the action.
        pass
    if release_manager.APP_FILE.is_file() and not release_manager.APP_FILE.is_symlink():
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_SILENCE|Gio.SubprocessFlags.STDERR_SILENCE)
        if token:
            launcher.setenv('XDG_ACTIVATION_TOKEN',token,True)
        launcher.spawnv(['/usr/bin/python3',str(release_manager.APP_FILE),'--page',page])


def _listen(bus,context,subscription):
    global _context
    try:
        while True:
            context.iteration(True)
            with _lock:
                if not _pending:
                    _context = None
                    break
    finally:
        bus.signal_unsubscribe(subscription)


def notify(message,page='manager-settings'):
    global _context
    try:
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION,None)
        icon = release_manager.installed_icon_identity()
        image = icon[1] if icon else Path(__file__).parent/'assets/bcm-icon.png'
        image = str(image) if image.is_file() else bcm_paths.SLUG
        def event(conn,sender,path,iface,signal,args,*_):
            if signal not in ('ActionInvoked','NotificationClosed','ActivationToken'):
                return
            number,value = args.unpack()
            with _lock:
                if signal=='ActivationToken':
                    if number in _pending and isinstance(value,str) and len(value)<=4096:
                        _pending[number]=(*_pending[number][:2],value)
                    return
                target = _pending.pop(number,None)
            if target and signal=='ActionInvoked' and value=='default':
                _open_page(target[0],target[2])
        with _lock:
            number, = bus.call_sync(_NOTIFY,'/org/freedesktop/Notifications',_NOTIFY,'Notify',
                GLib.Variant('(susssasa{sv}i)',('Bazzite Companion',0,image,'Bazzite Companion',
                             html.escape(message[:240]),['default','Open Manager'],
                             {'desktop-entry':GLib.Variant('s',release_manager.WINDOW_CLASS)},-1)),
                None,Gio.DBusCallFlags.NO_AUTO_START,1500,None).unpack()
            if _context is None:
                context = GLib.MainContext.new()
                context.push_thread_default()
                try:
                    sub = bus.signal_subscribe(_NOTIFY,_NOTIFY,None,'/org/freedesktop/Notifications',
                        None,Gio.DBusSignalFlags.NONE,event)
                finally:
                    context.pop_thread_default()
                def expire(*_):
                    with _lock:
                        now = time.monotonic()
                        for key,(_,start,_) in list(_pending.items()):
                            if now-start>=600:
                                _pending.pop(key)
                    return True
                timeout = GLib.timeout_source_new_seconds(60)
                timeout.set_callback(expire)
                timeout.attach(context)
                _context = context
                threading.Thread(target=_listen,args=(bus,context,sub),daemon=True).start()
            _pending[number] = (page,time.monotonic(),'')
            if len(_pending)>64:
                _pending.pop(next(iter(_pending)))
        return True
    except Exception:
        return False


ITEM_XML = """<node><interface name="org.kde.StatusNotifierItem">
 <property name="Category" type="s" access="read"/><property name="Id" type="s" access="read"/>
 <property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/>
 <property name="IconName" type="s" access="read"/><property name="Menu" type="o" access="read"/>
 <property name="ItemIsMenu" type="b" access="read"/>
 <method name="Activate"><arg type="i"/><arg type="i"/></method>
 <method name="SecondaryActivate"><arg type="i"/><arg type="i"/></method>
 <method name="ContextMenu"><arg type="i"/><arg type="i"/></method>
</interface></node>"""
MENU_XML = """<node><interface name="com.canonical.dbusmenu">
 <property name="Version" type="u" access="read"/><property name="Status" type="s" access="read"/>
 <property name="TextDirection" type="s" access="read"/>
 <method name="GetLayout"><arg type="i"/><arg type="i"/><arg type="as"/>
 <arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
 <method name="GetGroupProperties"><arg type="ai"/><arg type="as"/><arg type="a(ia{sv})" direction="out"/></method>
 <method name="AboutToShow"><arg type="i"/><arg type="b" direction="out"/></method>
 <method name="Event"><arg type="i"/><arg type="s"/><arg type="v"/><arg type="u"/></method>
 <method name="EventGroup"><arg type="a(isvu)"/><arg type="ai" direction="out"/></method>
</interface></node>"""


class Tray:
    def __init__(self,bus,show,quit_app,icon):
        from gi.repository import Gio, GLib
        self.ready = False
        variant = GLib.Variant
        def select(index):
            if 1<=index<=len(MENU):
                page = MENU[index-1][1]
                if page=='exit':
                    quit_app()
                else:
                    show(page)
            return False

        def method(conn,sender,path,iface,op,args,invocation):
            values = args.unpack()
            result = None
            if path=='/StatusNotifierItem':
                GLib.idle_add(show,'mini' if settings()['compactTray'] else '')
            elif op=='GetLayout':
                items = [variant('(ia{sv}av)',(i,props,[])) for i,props in entries.items()]
                result = variant('(u(ia{sv}av))',(1,(0,{'children-display':variant('s','submenu')},items)))
            elif op=='GetGroupProperties':
                result = variant('(a(ia{sv}))',([(i,p) for i,p in entries.items() if not values[0] or i in values[0]],))
            elif op=='AboutToShow':
                result = variant('(b)',(False,))
            elif op in ('Event','EventGroup'):
                for index,event,*_ in ([values] if op=='Event' else values[0]):
                    if event=='clicked':
                        GLib.idle_add(select,index)
                if op=='EventGroup':
                    result = variant('(ai)',([],))
            invocation.return_value(result)
        entries = {i:{'label':variant('s',label),'enabled':variant('b',True),'visible':variant('b',True)}
                   for i,(label,_) in enumerate(MENU,1)}
        def register(path,xml,properties):
            interface = Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]
            bus.register_object(path,interface,method,lambda *a: properties.get(a[-1]),None)
        register('/Menu',MENU_XML,dict(Version=variant('u',4),Status=variant('s','normal'),TextDirection=variant('s','ltr')))
        register('/StatusNotifierItem',ITEM_XML,dict(Category=variant('s','ApplicationStatus'),
            Id=variant('s',bcm_paths.APP_ID),Title=variant('s','Bazzite Companion'),Status=variant('s','Active'),
            IconName=variant('s',str(icon)),Menu=variant('o','/Menu'),ItemIsMenu=variant('b',False)))

        def refresh(*args):
            self.ready = False
            try:
                def call(interface,fn,data):
                    return bus.call_sync(WATCHER,'/StatusNotifierWatcher',interface,fn,data,None,
                                         Gio.DBusCallFlags.NO_AUTO_START,1500,None)
                if call('org.freedesktop.DBus.Properties','Get',variant('(ss)',(WATCHER,'IsStatusNotifierHostRegistered'))).unpack()[0]:
                    call(WATCHER,'RegisterStatusNotifierItem',variant('(s)',('/StatusNotifierItem',)))
                    self.ready = True
            except GLib.Error:
                pass
        Gio.bus_watch_name_on_connection(bus,WATCHER,Gio.BusNameWatcherFlags.NONE,
                                         lambda *a: None if self.ready else refresh(),refresh)
        bus.signal_subscribe(None,WATCHER,None,'/StatusNotifierWatcher',None,Gio.DBusSignalFlags.NONE,
                             lambda *a: refresh() if a[4].startswith('StatusNotifierHost') else None)
        refresh()


class Connections:
    """Coalesce authorized foreground visits and short reconnects."""
    def __init__(self):
        import threading
        self.lock = threading.Lock()
        self.seen = {}

    def visit(self,key):
        import threading
        now = time.monotonic()
        with self.lock:
            previous = self.seen.get(key)
            self.seen[key] = now
            if previous is not None and now-previous<300:
                return
            self.seen = {k:v for k,v in self.seen.items() if now-v<300}
        prefs = settings()
        if prefs['notify'] and 'connect' in prefs['categories']:
            device = access.devices().get(key)
            if device:
                threading.Thread(target=notify,args=('Remote connected · '+device['name'],'remote-paired'),daemon=True).start()
