"""Desktop window: GTK WebKit, Qt WebEngine or a browser in app mode."""
from __future__ import annotations

import json
import os
import queue
import select
import shutil
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import bcm_log
import bcm_paths
import manager_core as core
import manager_preferences
import release_manager
import release_feed


@contextmanager
def _serve_desktop_window(http):
    server_thread = threading.Thread(target=http.serve_forever, kwargs={'poll_interval': 0.2}, daemon=True)
    server_thread.start()
    try:
        yield
    finally:
        http.shutdown()
        server_thread.join()


MINI_WIDTH, MINI_HEIGHT = 380, 540


def _load_mode(state, url, mode, page, load, execute):
    """Use one initial URL or switch the running page without reloading it."""
    if not state['loaded']:
        target = url.partition('#')[0]+'#'+page if page else url
        load(_mini_url(url) if mode=='mini' else target)
        state['loaded'] = True
        return
    args = json.dumps(mode)+','+json.dumps(page)
    execute('(()=>{const apply=()=>setManagerMode('+args+');'
            'if(typeof setManagerMode==="function")apply();'
            'else window.addEventListener("load",apply,{once:true});})();')


def _mini_url(url):
    base, sep, fragment = url.partition('#')
    joiner = '&' if '?' in base else '?'
    return f'{base}{joiner}mode=mini{sep}{fragment}'


def _tray_panel_edge():
    """Detect whether KDE Plasma's system tray sits on a top or bottom panel."""
    config = core.HOME / '.config/plasma-org.kde.plasma.desktop-appletsrc'
    if not config.is_file():
        return 'bottom'
    try:
        lines = config.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return 'bottom'
    section = ''
    locations = {}
    tray_containment = None
    for raw in lines:
        line = raw.strip()
        if line.startswith('[') and line.endswith(']'):
            section = line
            continue
        if section.startswith('[Containments][') and section.endswith(']') and '][Applets][' not in section:
            cid = section.removeprefix('[Containments][').removesuffix(']')
            if cid.isdigit() and line.startswith('location='):
                locations[cid] = line.partition('=')[2].strip()
        elif '][Applets][' in section and line == 'plugin=org.kde.plasma.systemtray':
            cid = section.removeprefix('[Containments][').partition(']')[0]
            if cid.isdigit():
                tray_containment = cid
    if tray_containment and locations.get(tray_containment) == '3':
        return 'top'
    return 'bottom'


class _AnchoredPopup:
    """Manage the on-demand Wayland layer-shell Quick Panel subprocess."""

    def __init__(self):
        self._proc = None

    def is_open(self):
        return self._proc is not None and self._proc.poll() is None

    def close(self):
        proc = self._proc
        self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1)
            except (OSError, subprocess.SubprocessError):
                try:
                    proc.kill()
                    proc.wait()
                except OSError:
                    pass

    def open(self, url):
        if not os.environ.get('WAYLAND_DISPLAY'):
            return False
        script = Path(__file__).resolve()
        if not script.is_file():
            return False
        self.close()
        try:
            proc = subprocess.Popen(
                [sys.executable, str(script), '--popup'],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            self._proc = proc
            payload = json.dumps({
                'url': _mini_url(url),
                'edge': _tray_panel_edge(),
                'width': MINI_WIDTH,
                'height': MINI_HEIGHT,
            }) + '\n'
            assert proc.stdin is not None
            with proc.stdout as ready:
                with proc.stdin as request:
                    request.write(payload.encode('utf-8'))
                if select.select([ready], [], [], 2)[0] and ready.read(1) == b'1' and self.is_open():
                    return True
        except OSError:
            pass
        self.close()
        return False


def _run_qt_dedicated_window(http, url):
    """Open Bazzite Companion in a native Qt6 (PySide6 / PyQt6) desktop window."""
    try:
        from PySide6.QtCore import QTimer, QUrl
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMenu, QSystemTrayIcon
        from PySide6.QtWebEngineCore import QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView
    except ImportError:
        from PyQt6.QtCore import QTimer, QUrl  # type: ignore
        from PyQt6.QtGui import QIcon  # type: ignore
        from PyQt6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMenu, QSystemTrayIcon  # type: ignore
        from PyQt6.QtWebEngineCore import QWebEngineSettings  # type: ignore
        from PyQt6.QtWebEngineWidgets import QWebEngineView  # type: ignore

    import desktop_tools

    qt_argv = [sys.argv[0]]
    app = QApplication.instance() or QApplication(qt_argv)
    app.setApplicationName('Bazzite Companion Manager')
    app.setApplicationDisplayName('Manager')
    if hasattr(app, 'setDesktopFileName'):
        app.setDesktopFileName(release_manager.WINDOW_CLASS)
    icon_file = Path(__file__).resolve().parent / 'assets/bcm-icon.png'
    app_icon = QIcon(str(icon_file)) if icon_file.is_file() else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    login_start = getattr(http, 'login', False)
    tray_available = QSystemTrayIcon.isSystemTrayAvailable()
    quitting = {'value': False}
    state = {'mode': 'full', 'loaded': False}

    def configure_view(view):
        view.page().setBackgroundColor(app.palette().window().color())
        settings = view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)

        def on_download(download):
            suggested = download.downloadFileName() or 'bcm'
            downloads_dir = core.HOME / 'Downloads'
            base_dir = downloads_dir if downloads_dir.is_dir() else core.HOME
            chosen, _ = QFileDialog.getSaveFileName(win, 'Save File', str(base_dir / suggested))
            if chosen:
                target = Path(chosen)
                download.setDownloadDirectory(str(target.parent))
                download.setDownloadFileName(target.name)
                download.accept()
            else:
                download.cancel()

        view.page().profile().downloadRequested.connect(on_download)

    class ManagerMainWindow(QMainWindow):
        def closeEvent(self, event):
            if not quitting['value'] and tray_available and (
                state['mode'] == 'mini' or desktop_tools.settings()['closeToTray']
            ):
                event.ignore()
                self.hide()
                return
            super().closeEvent(event)

    win = ManagerMainWindow()
    win.setWindowTitle(f'Manager {core.APP_VERSION_LABEL}')
    if not app_icon.isNull():
        win.setWindowIcon(app_icon)
    screen = app.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        minimum, (w, h) = manager_preferences.window_size(avail.width(), avail.height())
    else:
        avail = None
        minimum, (w, h) = (manager_preferences.MIN_WIDTH, manager_preferences.MIN_HEIGHT), (1280, 840)

    view = QWebEngineView(win)
    configure_view(view)
    win.setCentralWidget(view)

    def apply_mode(mode, page=''):
        state['mode'] = mode
        if mode == 'mini':
            win.setWindowTitle('Bazzite Companion')
            win.showNormal()
            win.setMinimumSize(340, 440)
            win.resize(MINI_WIDTH, MINI_HEIGHT)
            if avail is not None:
                win.move(avail.x() + max(8, avail.width() - MINI_WIDTH - 12),
                         avail.y() + max(8, avail.height() - MINI_HEIGHT - 12))
            _load_mode(state,url,mode,page,lambda uri: view.load(QUrl(uri)),view.page().runJavaScript)
            win.show()
            win.raise_()
            win.activateWindow()
        else:
            win.setWindowTitle(f'Manager {core.APP_VERSION_LABEL}')
            win.setMinimumSize(*minimum)
            win.resize(w, h)
            _load_mode(state,url,mode,page,lambda uri: view.load(QUrl(uri)),view.page().runJavaScript)
            if manager_preferences.settings()['startMaximized']:
                win.showMaximized()
            else:
                win.show()
            win.raise_()
            win.activateWindow()

    def show_full(page=''):
        apply_mode('full', page)

    def toggle_mini():
        if win.isVisible() and state['mode'] == 'mini':
            win.hide()
        else:
            apply_mode('mini')

    def quit_app():
        quitting['value'] = True
        win.close()
        app.quit()

    tray = None
    if tray_available:
        app.setQuitOnLastWindowClosed(False)
        tray = QSystemTrayIcon(app_icon, app)
        tray.setToolTip('Bazzite Companion')
        menu = QMenu()
        for label, page in desktop_tools.MENU:
            action = menu.addAction(label)
            if page == 'exit':
                action.triggered.connect(quit_app)
            elif page == 'mini':
                action.triggered.connect(toggle_mini)
            else:
                action.triggered.connect(lambda _checked=False, target=page: show_full(target))
        tray.setContextMenu(menu)

        def on_tray_activated(reason):
            if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
                if desktop_tools.settings()['compactTray']:
                    toggle_mini()
                else:
                    show_full('')

        tray.activated.connect(on_tray_activated)
        tray.show()

    picker_request = queue.Queue()

    def choose_transfer_files(folder):
        result = queue.Queue(1)
        picker_request.put((folder, result))
        return result.get(timeout=300)

    http.choose_transfer_files = choose_transfer_files
    window_commands = getattr(http, 'window_commands', None)
    stop_timer = QTimer(win)

    def check_server_stopped():
        try:
            folder, result = picker_request.get_nowait()
        except queue.Empty:
            pass
        else:
            if folder:
                path = QFileDialog.getExistingDirectory(win, 'Choose a folder')
                paths = [path] if path else []
            else:
                paths, _ = QFileDialog.getOpenFileNames(win, 'Choose files')
            result.put(paths)
        if window_commands is not None:
            while True:
                try:
                    cmd, arg = window_commands.get_nowait()
                except queue.Empty:
                    break
                if cmd == 'expand':
                    apply_mode('full', arg)
                elif cmd == 'compact':
                    if state['mode'] == 'mini':
                        win.hide()
                    else:
                        apply_mode('mini')
        if getattr(http, 'stop_requested', False):
            stop_timer.stop()
            quit_app()

    stop_timer.timeout.connect(check_server_stopped)
    stop_timer.start(150)

    start_update_check(http)
    with _serve_desktop_window(http):
        if login_start and not url.partition('#')[2] and tray_available and desktop_tools.settings()['minimized']:
            # Keep the WebView unloaded until the user clicks the tray icon.
            pass
        else:
            apply_mode('full')
        app.exec()
    if tray is not None:
        tray.hide()
    return True


def _run_webkit_desktop_window(http, url):
    """Use GTK WebKit for native tray integration and application activation."""
    import gi

    gi.require_version('Gtk', '4.0')
    gi.require_version('WebKit', '6.0')
    gi.require_version('Gdk', '4.0')
    from gi.repository import GLib

    # GDK uses the program name as the Wayland app ID without a D-Bus ID.
    # Match the existing KDE desktop entry, including already pinned launchers.
    GLib.set_prgname(release_manager.WINDOW_CLASS)
    GLib.set_application_name('Manager')
    from gi.repository import Gdk, Gio, Gtk, WebKit

    if not Gtk.init_check():
        return False
    app = Gtk.Application(application_id=bcm_paths.APP_ID,flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    import desktop_tools
    desktop_session = desktop_tools.plasma_session()
    login_start = getattr(http,'login',False)
    # The user bus can outlive Plasma. Release the application ID when the
    # compositor or the graphical session that owns this window disappears.
    Gdk.Display.get_default().connect('closed',lambda *_: app.quit())
    if desktop_session:
        try:
            system_bus = Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
            system_bus.signal_subscribe('org.freedesktop.login1','org.freedesktop.login1.Manager',
                'SessionRemoved','/org/freedesktop/login1',desktop_session,Gio.DBusSignalFlags.NONE,
                lambda *_: app.quit())
        except GLib.Error:
            pass
    session = WebKit.NetworkSession.new_ephemeral()
    view = WebKit.WebView(network_session=session)
    view.get_settings().set_javascript_can_access_clipboard(True)

    def sync_gtk_color_scheme(scheme=None):
        effective = scheme if scheme in ('dark', 'light') else manager_preferences.detect_system_color_scheme()
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None:
            try:
                if hasattr(Gtk, 'InterfaceColorScheme'):
                    val = Gtk.InterfaceColorScheme.DARK if effective == 'dark' else Gtk.InterfaceColorScheme.LIGHT
                    gtk_settings.set_property('gtk-interface-color-scheme', val)
            except (TypeError, ValueError, AttributeError):
                pass
            try:
                gtk_settings.set_property('gtk-application-prefer-dark-theme', effective == 'dark')
            except (TypeError, ValueError):
                pass
        try:
            view.evaluate_javascript(f'window.setSystemColorScheme&&window.setSystemColorScheme({json.dumps(effective)})',
                                     -1, None, None, None, None)
        except Exception:
            pass

    sync_gtk_color_scheme()
    try:
        session_bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        def on_portal_setting(_conn, _sender, _path, _iface, _signal, params, _data=None):
            try:
                ns, key, val = params.unpack()
                if ns == 'org.freedesktop.appearance' and key == 'color-scheme':
                    if val == 1:
                        GLib.idle_add(lambda: (sync_gtk_color_scheme('dark'), GLib.SOURCE_REMOVE)[1])
                    elif val == 2:
                        GLib.idle_add(lambda: (sync_gtk_color_scheme('light'), GLib.SOURCE_REMOVE)[1])
                    else:
                        GLib.idle_add(lambda: (sync_gtk_color_scheme(), GLib.SOURCE_REMOVE)[1])
            except Exception:
                pass
        for iface_name in ('org.freedesktop.portal.Settings', 'org.freedesktop.impl.portal.Settings'):
            session_bus.signal_subscribe(
                None, iface_name, 'SettingChanged', '/org/freedesktop/portal/desktop',
                'org.freedesktop.appearance', Gio.DBusSignalFlags.NONE, on_portal_setting)
    except Exception:
        pass

    def choose_download_destination(download, suggested_name):
        downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        folder = Path(downloads) if downloads else core.HOME
        dialog = Gtk.FileChooserDialog(title='Save File', modal=True,
                                       transient_for=app.get_active_window(),
                                       destroy_with_parent=True,
                                       action=Gtk.FileChooserAction.SAVE)
        dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
        dialog.add_button('Save', Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        dialog.set_current_folder(Gio.File.new_for_path(str(folder if folder.is_dir() else core.HOME)))
        dialog.set_current_name(suggested_name)

        def finish_save(chooser, response):
            selected = chooser.get_file() if response == Gtk.ResponseType.ACCEPT else None
            destination = selected.get_path() if selected else None
            chooser.destroy()
            if destination:
                download.set_allow_overwrite(True)
                download.set_destination(destination)
            else:
                download.cancel()

        dialog.connect('response', finish_save)
        dialog.present()
        return True

    def on_download(_session, download):
        download.connect('decide-destination', choose_download_destination)

    session.connect('download-started', on_download)

    def choose_transfer_files(folder):
        paths = queue.Queue(1)

        def open_picker():
            dialog = Gtk.FileChooserDialog(
                title='Choose a folder' if folder else 'Choose files',
                modal=True, transient_for=app.get_active_window(), destroy_with_parent=True,
                action=Gtk.FileChooserAction.SELECT_FOLDER if folder else Gtk.FileChooserAction.OPEN)
            dialog.set_select_multiple(not folder)
            dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
            dialog.add_button('Choose', Gtk.ResponseType.ACCEPT)

            def finish(chooser, response):
                selected = []
                if response == Gtk.ResponseType.ACCEPT:
                    model = chooser.get_files()
                    selected = [model.get_item(i).get_path() for i in range(model.get_n_items())]
                chooser.destroy()
                paths.put([path for path in selected if path])

            dialog.connect('response', finish)
            dialog.present()
            return GLib.SOURCE_REMOVE

        GLib.idle_add(open_picker)
        return paths.get(timeout=300)

    http.choose_transfer_files = choose_transfer_files

    window_hooks = {'show': None, 'compact': None}

    def activate(application):
        # Only the primary GTK process owns the persistent server and the tray.
        start_update_check(http)
        if window_hooks['show'] is not None:
            window_hooks['show']('')
            return
        window = Gtk.ApplicationWindow(application=application,
                                       title=f'Manager {core.APP_VERSION_LABEL}')
        icon = Path(__file__).resolve().parent/'assets/bcm-icon.png'
        icon_name = None
        if icon.is_file():
            theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
            theme.add_search_path(str(icon.parent))
            installed = release_manager.installed_icon_identity()
            icon_name = installed[0] if installed and installed[1].is_file() else icon.stem
            window.set_icon_name(icon_name)
        # Keep the D-Bus singleton ID independent of KDE's desktop file basename.
        if 'Wayland' in type(window.get_display()).__name__:
            gi.require_version('GdkWayland','4.0')
            from gi.repository import GdkWayland
            window.connect_after('map',lambda win: GdkWayland.WaylandToplevel.set_application_id(
                win.get_surface(),release_manager.WINDOW_CLASS))
        monitor = Gdk.Display.get_default().get_monitors().get_item(0)
        workarea = getattr(monitor,'get_workarea',None)
        geometry = workarea() if workarea else monitor.get_geometry() if monitor else None
        minimum, initial = manager_preferences.window_size(
            geometry.width if geometry else 1440,geometry.height if geometry else 960)
        window.set_size_request(*minimum)
        window.set_default_size(*initial)
        window.set_child(view)
        state = {'mode': 'full', 'loaded': False, 'hidden': False}
        popup = _AnchoredPopup()

        def force_repaint():
            # Work around GTK 4.24 + WebKitGTK 2.54 Wayland blank/transparent
            # surface after hide() -> present() by reattaching the single view.
            if state['hidden']:
                state['hidden'] = False
                window.set_child(None)
                window.set_child(view)
                view.queue_draw()

        def apply_mode(mode, page=''):
            if mode == 'mini' and window.get_visible() and state['mode'] == 'mini' and not page:
                state['hidden'] = True
                window.hide()
                return
            state['mode'] = mode
            force_repaint()
            if mode == 'mini':
                window.unmaximize()
                window.set_title('Bazzite Companion')
                window.set_size_request(340, 440)
                window.set_default_size(MINI_WIDTH, MINI_HEIGHT)
            else:
                window.set_title(f'Manager {core.APP_VERSION_LABEL}')
                window.set_size_request(*minimum)
                window.set_default_size(*initial)
                if manager_preferences.settings()['startMaximized']:
                    window.maximize()
            _load_mode(state,url,mode,page,view.load_uri,
                       lambda code: view.evaluate_javascript(code,-1,None,None,None,None))
            window.unminimize()
            window.present()
            view.queue_draw()

        def toggle_mini():
            if popup.is_open():
                popup.close()
                return
            if popup.open(url):
                return
            apply_mode('mini')

        def show(page):
            if page == 'mini':
                toggle_mini()
                return
            popup.close()
            apply_mode('full', page)

        def compact():
            if popup.is_open():
                popup.close()
                return
            if state['mode'] == 'mini':
                state['hidden'] = True
                window.hide()
            else:
                state['hidden'] = True
                window.hide()
                if not popup.open(url):
                    apply_mode('mini')

        def quit_all():
            popup.close()
            application.quit()

        try:
            import desktop_tools
            tray = desktop_tools.Tray(application.get_dbus_connection(),show,quit_all,icon)
            def closing(*_):
                if state['mode'] == 'mini' or (tray.ready and desktop_tools.settings()['closeToTray']):
                    state['hidden'] = True
                    window.hide()
                    return True
                return False
            window.connect('close-request',closing)
        except Exception as error:
            bcm_log.record('manager','tray-unavailable',error)
        window_hooks['show'] = show
        window_hooks['compact'] = compact
        if login_start and not url.partition('#')[2] and desktop_tools.settings()['minimized']:
            # Plasma may register its StatusNotifier host after autostart.
            # Tray observes the host registration without loading WebViews.
            return
        apply_mode('full')

    window_commands = getattr(http, 'window_commands', None)

    def check_server_stopped():
        if window_commands is not None and window_hooks['show'] is not None:
            while True:
                try:
                    cmd, arg = window_commands.get_nowait()
                except queue.Empty:
                    break
                if cmd == 'expand':
                    window_hooks['show'](arg)
                elif cmd == 'compact':
                    window_hooks['compact']()
        if getattr(http, 'stop_requested', False):
            app.quit()
        return GLib.SOURCE_CONTINUE

    def command_line(application,command):
        import desktop_tools
        args = command.get_arguments()[1:]
        existing = bool(application.get_windows())
        if existing and args and args[0]=='login':
            return 0
        if existing and args and args[0] in desktop_tools.PAGES:
            window_hooks['show'](args[0])
        else:
            application.activate()
        return 0

    def show_page(_action, parameter):
        page = parameter.get_string()
        if page in desktop_tools.PAGES and window_hooks['show']:
            window_hooks['show'](page)

    action = Gio.SimpleAction.new('show-page',GLib.VariantType.new('s'))
    action.connect('activate',show_page)
    app.add_action(action)
    app.connect('command-line',command_line)
    app.connect('activate', activate)
    timer = GLib.timeout_add(150, check_server_stopped)
    try:
        with _serve_desktop_window(http):
            return app.run(['manager',url.partition('#')[2] or ('login' if login_start else '')]) == 0
    finally:
        GLib.source_remove(timer)


def _run_app_mode_browser_window(http, url):
    """Use a separate browser window when the embedded engines are unavailable."""
    profile_dir = bcm_paths.cache_dir(core.HOME)/'window-profile'
    profile_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    common_flags = [
        f'--app={http.browser_url(url)}',
        f'--class={release_manager.WINDOW_CLASS}',
        f'--user-data-dir={profile_dir}',
        '--no-first-run',
        '--no-default-browser-check',
        '--window-size=1320,860',
    ]
    if manager_preferences.settings()['startMaximized']:
        common_flags.append('--start-maximized')
    if os.environ.get('DISPLAY'):
        # Flatpak's Wayland identity may group this window under the browser.
        common_flags.append('--ozone-platform=x11')
    candidates = []
    for binary in ('chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable', 'brave-browser', 'microsoft-edge'):
        found = shutil.which(binary)
        if found:
            candidates.append([found, *common_flags])
    if shutil.which('flatpak'):
        for app_id in ('com.google.Chrome', 'com.brave.Browser', 'org.chromium.Chromium', 'com.microsoft.Edge'):
            chk = subprocess.run(['flatpak', 'info', app_id], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if chk.returncode == 0:
                candidates.append(['flatpak', 'run', app_id, *common_flags])
    if not candidates:
        return False
    start_update_check(http)
    with _serve_desktop_window(http):
        proc = subprocess.Popen(candidates[0], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            while proc.poll() is None and not getattr(http, 'stop_requested', False):
                time.sleep(0.25)
        finally:
            if proc.poll() is None:
                proc.terminate()
    return True


def start_update_check(http):
    if getattr(http, 'startup_check', None) is None:
        http.startup_check = threading.Thread(target=_tray_update_check, daemon=True)
        http.startup_check.start()


def _tray_update_check():
    import desktop_tools
    prefs = manager_preferences.settings()
    if prefs['updateCheck'] and prefs['startupCheck']:
        result = release_feed.status(True, force=True)
        if result['available'] and not result['failed'] and desktop_tools.settings()['notify']:
            desktop_tools.notify('Update available · '+result['latest'], 'overview')


def _launch_dedicated_window(http, url):
    if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        return False
    import desktop_tools
    minimized = getattr(http,'login',False) and not url.partition('#')[2] and desktop_tools.settings()['minimized']
    launchers = (_run_webkit_desktop_window, _run_qt_dedicated_window) if minimized else (
        _run_webkit_desktop_window, _run_qt_dedicated_window, _run_app_mode_browser_window)
    for launch_window in launchers:
        try:
            if launch_window(http, url):
                return True
            bcm_log.record('manager',launch_window.__name__.strip('_')+'-unavailable')
        except Exception as error:
            # Try the next window type, but keep the reason for Diagnostics.
            bcm_log.record('manager',launch_window.__name__.strip('_')+'-failed',error)
    return False


def _run_layer_shell_popup():
    """Display an undecorated Quick Panel anchored to the system tray corner."""
    import signal
    raw = sys.stdin.readline()
    if not raw:
        return 1
    payload = json.loads(raw)
    url = str(payload.get('url', ''))
    if not url.startswith('http://127.0.0.1:'):
        return 1
    edge = 'top' if payload.get('edge') == 'top' else 'bottom'
    width = max(320, min(480, int(payload.get('width', MINI_WIDTH))))
    height = max(400, min(720, int(payload.get('height', MINI_HEIGHT))))

    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    gi.require_version('WebKit2', '4.1')
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GLib, Gtk, GtkLayerShell, WebKit2

    Gtk.init([])
    if not GtkLayerShell.is_supported():
        return 2

    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_title('Bazzite Companion Quick Panel')
    win.set_decorated(False)
    win.set_resizable(False)
    win.set_default_size(width, height)
    win.set_size_request(width, height)

    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.TOP)
    GtkLayerShell.set_namespace(win, 'bazzite-companion-popup')
    GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.ON_DEMAND)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.RIGHT, True)
    GtkLayerShell.set_margin(win, GtkLayerShell.Edge.RIGHT, 12)
    if edge == 'top':
        GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_margin(win, GtkLayerShell.Edge.TOP, 8)
    else:
        GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_margin(win, GtkLayerShell.Edge.BOTTOM, 8)

    context = WebKit2.WebContext.new_ephemeral()
    view = WebKit2.WebView.new_with_context(context)
    view.get_settings().set_javascript_can_access_clipboard(True)
    gtk_settings = Gtk.Settings.get_default()
    def sync_popup_scheme(scheme=None):
        effective = scheme if scheme in ('dark', 'light') else manager_preferences.detect_system_color_scheme()
        if gtk_settings is not None:
            try:
                gtk_settings.set_property('gtk-application-prefer-dark-theme', effective == 'dark')
            except (TypeError, ValueError):
                pass
        try:
            view.run_javascript(f'window.setSystemColorScheme&&window.setSystemColorScheme({json.dumps(effective)})', None, None)
        except Exception:
            pass
    sync_popup_scheme()
    try:
        from gi.repository import Gio
        sbus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        def on_popup_portal(_c, _s, _p, _i, _sig, params, _d=None):
            try:
                ns, key, val = params.unpack()
                if ns == 'org.freedesktop.appearance' and key == 'color-scheme':
                    scheme = 'dark' if val == 1 else ('light' if val == 2 else None)
                    GLib.idle_add(lambda: (sync_popup_scheme(scheme), GLib.SOURCE_REMOVE)[1])
            except Exception:
                pass
        for iface_name in ('org.freedesktop.portal.Settings', 'org.freedesktop.impl.portal.Settings'):
            sbus.signal_subscribe(
                None, iface_name, 'SettingChanged', '/org/freedesktop/portal/desktop',
                'org.freedesktop.appearance', Gio.DBusSignalFlags.NONE, on_popup_portal)
    except Exception:
        pass
    win.add(view)

    shown_at = {'t': time.monotonic()}

    def close_popup(*_args):
        Gtk.main_quit()
        return False

    def on_focus_out(_win, event):
        # Ignore transient focus-out caused by native <select> popups or internal grab menus.
        if getattr(event, 'send_event', False):
            return False
        if (time.monotonic() - shown_at['t']) > 0.6 and not win.has_toplevel_focus():
            GLib.timeout_add(160, lambda: (Gtk.main_quit() if not win.has_toplevel_focus() else None, GLib.SOURCE_REMOVE)[1])
        return False

    win.connect('destroy', close_popup)
    win.connect('focus-out-event', on_focus_out)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, close_popup)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, close_popup)

    view.load_uri(url)
    win.show_all()
    view.grab_focus()
    shown_at['t'] = time.monotonic()
    GLib.idle_add(lambda: (os.write(1, b'1'), GLib.SOURCE_REMOVE)[1])
    Gtk.main()
    return 0


if __name__ == '__main__' and '--popup' in sys.argv:
    raise SystemExit(_run_layer_shell_popup())
