"""Desktop window: GTK WebKit, Qt WebEngine or a browser in app mode."""
from __future__ import annotations

import json
import os
import queue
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


def _mini_url(url):
    base, sep, fragment = url.partition('#')
    joiner = '&' if '?' in base else '?'
    return f'{base}{joiner}mode=mini{sep}{fragment}'


def _run_qt_dedicated_window(http, url):
    """Open Bazzite Companion in a native Qt6 (PySide6 / PyQt6) desktop window."""
    try:
        from PySide6.QtCore import QEvent, Qt, QTimer, QUrl
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMenu, QSystemTrayIcon
        from PySide6.QtWebEngineCore import QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView
    except ImportError:
        from PyQt6.QtCore import QEvent, Qt, QTimer, QUrl  # type: ignore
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
    loaded = {'full': False, 'mini': False}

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
            if not quitting['value'] and tray_available and desktop_tools.settings()['closeToTray']:
                event.ignore()
                self.hide()
                return
            super().closeEvent(event)

    class MiniPopupWindow(QMainWindow):
        def changeEvent(self, event):
            if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
                self.hide()
            super().changeEvent(event)

        def keyPressEvent(self, event):
            if event.key() == Qt.Key.Key_Escape:
                self.hide()
                return
            super().keyPressEvent(event)

    win = ManagerMainWindow()
    win.setWindowTitle(f'Manager {core.APP_VERSION_LABEL}')
    if not app_icon.isNull():
        win.setWindowIcon(app_icon)
    screen = app.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        minimum, (w, h) = manager_preferences.window_size(avail.width(), avail.height())
        win.setMinimumSize(*minimum)
        win.resize(w, h)
        win.move(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2)
    else:
        win.setMinimumSize(manager_preferences.MIN_WIDTH, manager_preferences.MIN_HEIGHT)
        win.resize(1280, 840)

    view = QWebEngineView(win)
    configure_view(view)
    win.setCentralWidget(view)

    mini_win = MiniPopupWindow()
    mini_win.setWindowTitle('Bazzite Companion Quick Panel')
    mini_win.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
    mini_win.setMinimumSize(320, 420)
    mini_win.resize(MINI_WIDTH, MINI_HEIGHT)
    if not app_icon.isNull():
        mini_win.setWindowIcon(app_icon)
    mini_view = None

    def place_mini():
        target = app.primaryScreen()
        if target is not None:
            avail = target.availableGeometry()
            x = avail.x() + max(8, avail.width() - mini_win.width() - 12)
            y = avail.y() + max(8, avail.height() - mini_win.height() - 12)
            mini_win.move(x, y)

    def ensure_full_loaded():
        if not loaded['full']:
            loaded['full'] = True
            view.load(QUrl(url))

    def show_full(page=''):
        mini_win.hide()
        ensure_full_loaded()
        if manager_preferences.settings()['startMaximized'] and not win.isVisible():
            win.showMaximized()
        else:
            win.show()
        win.raise_()
        win.activateWindow()
        if page:
            js = f'if(typeof tab==="function")tab({json.dumps(page)});'
            if view.isVisible():
                QTimer.singleShot(120, lambda: view.page().runJavaScript(js))

    def toggle_mini():
        nonlocal mini_view
        if mini_win.isVisible():
            mini_win.hide()
            return
        if mini_view is None:
            mini_view = QWebEngineView(mini_win)
            configure_view(mini_view)
            mini_win.setCentralWidget(mini_view)
        if not loaded['mini']:
            loaded['mini'] = True
            mini_view.load(QUrl(_mini_url(url)))
        place_mini()
        mini_win.show()
        mini_win.raise_()
        mini_win.activateWindow()

    def quit_app():
        quitting['value'] = True
        mini_win.hide()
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
                path = QFileDialog.getExistingDirectory(win, 'Choose a receive folder')
                paths = [path] if path else []
            else:
                paths, _ = QFileDialog.getOpenFileNames(win, 'Choose files to send')
            result.put(paths)
        if window_commands is not None:
            while True:
                try:
                    cmd, arg = window_commands.get_nowait()
                except queue.Empty:
                    break
                if cmd == 'expand':
                    show_full(arg)
                elif cmd == 'compact':
                    mini_win.hide()
        if getattr(http, 'stop_requested', False):
            stop_timer.stop()
            quit_app()

    stop_timer.timeout.connect(check_server_stopped)
    stop_timer.start(150)

    with _serve_desktop_window(http):
        if login_start and tray_available and desktop_tools.settings()['minimized']:
            # Keep both WebViews unloaded until the user clicks the tray icon.
            pass
        else:
            ensure_full_loaded()
            win.showMaximized() if manager_preferences.settings()['startMaximized'] else win.show()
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
                title='Choose a receive folder' if folder else 'Choose files to send',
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

    window_hooks = {'show': None, 'hide_mini': None}

    def activate(application):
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
        wayland_toplevel = None
        if 'Wayland' in type(window.get_display()).__name__:
            gi.require_version('GdkWayland','4.0')
            from gi.repository import GdkWayland
            wayland_toplevel = GdkWayland.WaylandToplevel
            window.connect_after('map',lambda win: wayland_toplevel.set_application_id(
                win.get_surface(),release_manager.WINDOW_CLASS))
        monitor = Gdk.Display.get_default().get_monitors().get_item(0)
        workarea = getattr(monitor,'get_workarea',None)
        geometry = workarea() if workarea else monitor.get_geometry() if monitor else None
        minimum, initial = manager_preferences.window_size(
            geometry.width if geometry else 1440,geometry.height if geometry else 960)
        window.set_size_request(*minimum)
        window.set_default_size(*initial)
        window.set_child(view)
        mini_state = {'window': None, 'view': None, 'loaded': False, 'shown_at': 0.0}
        full_state = {'loaded': False}

        def ensure_full_loaded():
            if not full_state['loaded']:
                full_state['loaded'] = True
                view.load_uri(url)
                if manager_preferences.settings()['startMaximized']:
                    window.maximize()

        def hide_mini():
            mini_win = mini_state['window']
            if mini_win is not None and mini_win.get_visible():
                mini_win.hide()

        def show_mini():
            mini_win = mini_state['window']
            if mini_win is not None and mini_win.get_visible():
                mini_win.hide()
                return
            if mini_win is None:
                mini_win = Gtk.ApplicationWindow(application=application, title='Bazzite Companion Quick Panel')
                mini_win.set_default_size(MINI_WIDTH, MINI_HEIGHT)
                mini_win.set_resizable(False)
                mini_win.set_decorated(False)
                if icon_name:
                    mini_win.set_icon_name(icon_name)
                if wayland_toplevel is not None:
                    mini_win.connect_after('map', lambda win: wayland_toplevel.set_application_id(
                        win.get_surface(), release_manager.WINDOW_CLASS))
                mini_view = WebKit.WebView(network_session=session)
                mini_view.get_settings().set_javascript_can_access_clipboard(True)
                mini_win.set_child(mini_view)
                mini_win.connect('close-request', lambda w: (w.hide(), True)[1])
                def on_mini_active(win, _pspec):
                    if win.get_visible() and not win.is_active() and (time.monotonic() - mini_state['shown_at']) > 0.35:
                        win.hide()
                mini_win.connect('notify::is-active', on_mini_active)
                key_ctrl = Gtk.EventControllerKey()
                key_ctrl.connect('key-pressed', lambda _c, keyval, _code, _state: (mini_win.hide(), True)[1] if keyval == Gdk.KEY_Escape else False)
                mini_win.add_controller(key_ctrl)
                mini_state['window'] = mini_win
                mini_state['view'] = mini_view
            if not mini_state['loaded']:
                mini_state['loaded'] = True
                mini_state['view'].load_uri(_mini_url(url))
            mini_state['shown_at'] = time.monotonic()
            mini_win.present()

        def show(page):
            if page == 'mini':
                show_mini()
                return
            hide_mini()
            ensure_full_loaded()
            window.present()
            if page:
                GLib.timeout_add(120, lambda: (view.evaluate_javascript('tab('+json.dumps(page)+')',-1,None,None,None,None), False)[1])

        try:
            import desktop_tools
            tray = desktop_tools.Tray(application.get_dbus_connection(),show,application.quit,icon)
            def closing(*_):
                if tray.ready and desktop_tools.settings()['closeToTray']:
                    window.hide()
                    return True
                return False
            window.connect('close-request',closing)
        except Exception as error:
            bcm_log.record('manager','tray-unavailable',error)
        window_hooks['show'] = show
        window_hooks['hide_mini'] = hide_mini
        if login_start and desktop_tools.settings()['minimized']:
            # Plasma may register its StatusNotifier host after autostart.
            # Tray observes the host registration without loading WebViews.
            return
        ensure_full_loaded()
        window.present()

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
                    window_hooks['hide_mini']()
        if getattr(http, 'stop_requested', False):
            app.quit()
        return GLib.SOURCE_CONTINUE

    def command_line(application,command):
        import desktop_tools
        args = command.get_arguments()[1:]
        existing = bool(application.get_windows())
        if existing and args and args[0]=='login':
            return 0
        application.activate()
        if existing and args and args[0] in desktop_tools.PAGES:
            view.evaluate_javascript('tab('+json.dumps(args[0])+')',-1,None,None,None,None)
        return 0

    app.connect('command-line',command_line)
    app.connect('activate', activate)
    timer = GLib.timeout_add(150, check_server_stopped)
    try:
        with _serve_desktop_window(http):
            return app.run(['manager','login' if login_start else url.partition('#')[2]]) == 0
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
    with _serve_desktop_window(http):
        proc = subprocess.Popen(candidates[0], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            while proc.poll() is None and not getattr(http, 'stop_requested', False):
                time.sleep(0.25)
        finally:
            if proc.poll() is None:
                proc.terminate()
    return True


def _launch_dedicated_window(http, url):
    if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        return False
    import desktop_tools
    launchers = (_run_webkit_desktop_window, _run_qt_dedicated_window) if getattr(http,'login',False) and desktop_tools.settings()['minimized'] else (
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
