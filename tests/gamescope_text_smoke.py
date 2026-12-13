"""Opt-in Gamescope test. Compare the edited GTK field with the original UTF-8."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

SAMPLE = ('abcdefghijklmnopqrstuvwxyz ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789 '
          '?!.,:;-_+=*/ @#€%&()[]{}<> àèéìòù "\'\\ ?? -- 日本語 Привет Αθήνα')


def receiver():
    import gi
    gi.require_version('Gtk','4.0')
    from gi.repository import GLib, Gtk

    app = Gtk.Application()
    root = Path(os.environ['BCM_TEST_ROOT'])

    def activate(application):
        window = Gtk.ApplicationWindow(application=application)
        field = Gtk.Entry()
        window.set_child(field)
        window.present()
        field.grab_focus()

        def report():
            if (root/'done').exists():
                application.quit()
                return False
            if window.is_active():
                (root/'value').write_text(field.get_text())
            return True

        GLib.timeout_add(50,report)
        GLib.timeout_add_seconds(25,application.quit)

    app.connect('activate',activate)
    app.run([])


def check(layout,root):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'sources/bcm-components/bcm-toolkit/bin'))
    import clipboard_bridge as bridge
    import gamescope_keyboard as keyboard
    sys.path.pop(0)
    env = {k:os.environ[k] for k in ('LANG','PATH','USER','LOGNAME') if k in os.environ}
    for key in ('HOME','XDG_CONFIG_HOME','XDG_CACHE_HOME','XDG_RUNTIME_DIR','XDG_DATA_HOME','XDG_STATE_HOME'):
        (root/key).mkdir(mode=0o700)
        env[key] = str(root/key)
    name,_,variant = layout.partition(':')
    env.update(BCM_TEST_ROOT=str(root),XKB_DEFAULT_LAYOUT=name,XKB_DEFAULT_VARIANT=variant,GDK_BACKEND='x11',
               GSK_RENDERER='cairo',GTK_A11Y='none',XDG_SESSION_TYPE='wayland')
    args = ['dbus-run-session','--','gamescope','--backend','headless','--expose-wayland',
            '-W','960','-H','540','-r','15','--',sys.executable,str(Path(__file__).resolve()),'--receiver']
    with (root/'test.log').open('w') as log:
        proc = subprocess.Popen(args,env=env,cwd=root,stdout=log,stderr=log)

    def verify_composition():
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'sources'))
        try:
            import remote_streaming as desktop
        finally:
            sys.path.pop(0)
        runtime = root/'XDG_RUNTIME_DIR'
        private = root/'HOME'/'capture'
        private.mkdir(mode=0o700)
        with (patch.object(desktop.bcm_paths,'runtime_dir',return_value=runtime),
              patch.object(Path,'home',return_value=root/'HOME'),
              patch.object(desktop.access,'ROOT',private),patch.object(desktop,'ROOT',private)):
            display = desktop.game_display()
            if not display or display.parent != runtime:
                raise AssertionError('Expected the isolated compositor')
            initial = desktop.composition_target(display)
            if not initial:
                raise AssertionError('No verified Game Mode Xwayland display')
            try:
                desktop.prepare_composition(display)
                if desktop.composition_target(display) != (initial[0],'1'):
                    raise AssertionError('Composition did not start')
            finally:
                desktop.restore_composition()
            if desktop.composition_target(display) != initial or desktop.composition_path().exists():
                raise AssertionError('Composition state was not restored')

    def verify(expected,seconds=2):
        deadline = time.monotonic()+seconds
        received = None
        while proc.poll() is None and time.monotonic() < deadline:
            if (root/'value').exists():
                received = (root/'value').read_text()
                if received == expected:
                    return
            time.sleep(.05)
        raise AssertionError(f'{layout} expected {expected!r}, got {received!r}')

    try:
        verify('',10)
        verify_composition()
        connect = keyboard.compositor
        with (patch.object(bridge,'mode',return_value='game'),
              patch.object(bridge,'session_environment',return_value=env),
              patch.object(bridge,'ydo',side_effect=AssertionError('Host input is forbidden')),
              patch.object(keyboard,'compositor',lambda display: connect(display,root/'XDG_RUNTIME_DIR'))):
            bridge.insert_live_edits([(0,SAMPLE.encode(),None)])
            verify(SAMPLE)
            for char in SAMPLE:
                bridge.insert_live_edits([(0,char.encode(),None)])
            verify(SAMPLE*2)
            bridge.insert_live_edits([(2,b'bc',None)])
            verify(SAMPLE+SAMPLE[:-2]+'bc')
            print(layout,'composition, GTK text, individual characters and replacement passed',flush=True)
    finally:
        (root/'done').touch()
        proc.wait(timeout=10)


if __name__ == '__main__':
    if sys.argv[1:] == ['--receiver']:
        receiver()
    else:
        for layout in sys.argv[1:] or ['it','us','gb','fr','de','es','ru']:
            with tempfile.TemporaryDirectory(prefix='bcm-gamescope-') as workspace:
                check(layout,Path(workspace))
