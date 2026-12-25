"""Anchored Wayland layer-shell Quick Panel popup (GTK3 + WebKit2 + GtkLayerShell)."""
from __future__ import annotations

import json
import signal
import sys
import time


def run_popup(url: str, edge: str = 'top', width: int = 380, height: int = 540) -> int:
    """Display an undecorated Quick Panel anchored to the system tray corner."""
    import gi

    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    gi.require_version('WebKit2', '4.1')
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell, WebKit2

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
    settings = view.get_settings()
    settings.set_javascript_can_access_clipboard(True)
    win.add(view)

    shown_at = {'t': time.monotonic()}

    def close_popup(*_args):
        Gtk.main_quit()
        return False

    def on_key(_win, event):
        if event.keyval == Gdk.KEY_Escape:
            Gtk.main_quit()
            return True
        return False

    def on_focus_out(_win, _event):
        if (time.monotonic() - shown_at['t']) > 0.45:
            Gtk.main_quit()
        return False

    win.connect('destroy', close_popup)
    win.connect('key-press-event', on_key)
    win.connect('focus-out-event', on_focus_out)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, close_popup)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, close_popup)

    view.load_uri(url)
    win.show_all()
    shown_at['t'] = time.monotonic()
    Gtk.main()
    return 0


def main() -> int:
    raw = sys.stdin.readline()
    if not raw:
        return 1
    payload = json.loads(raw)
    url = str(payload.get('url', ''))
    if not url.startswith('http://127.0.0.1:'):
        return 1
    edge = 'top' if payload.get('edge') == 'top' else 'bottom'
    width = max(320, min(480, int(payload.get('width', 380))))
    height = max(400, min(720, int(payload.get('height', 540))))
    return run_popup(url, edge=edge, width=width, height=height)


if __name__ == '__main__':
    raise SystemExit(main())
