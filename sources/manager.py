#!/usr/bin/env python3
"""Manager entry point: command line, local server start and desktop window.

The behavior lives in the manager_* modules. See AGENTS.md, Module map.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser

import bcm_log
import bcm_paths
import desktop_tools
import manager_core as core
import manager_actions
import manager_catalog
import manager_components
import manager_controllers
import manager_diagnostics
import manager_displays
import manager_files
import manager_http
import manager_install
import manager_jobs
import manager_keyboard
import manager_profiles
import manager_reference
import manager_remote
import manager_routes
import manager_state
import manager_updates
import manager_wake
import manager_window
import release_manager
import update_install

# Decky and the test suite reach the shared modules through this entry point.
MODULES = (core, manager_actions, manager_catalog, manager_components, manager_controllers,
           manager_diagnostics, manager_displays, manager_files, manager_http, manager_install,
           manager_jobs, manager_keyboard, manager_profiles, manager_reference, manager_remote,
           manager_routes, manager_state, manager_updates, manager_wake, manager_window)


def serve(no_browser=False, port=0, restart_fd=-1, force_browser=False, page='',login=False):
    addr=('127.0.0.1', port)
    http=manager_http.LocalServer(addr,manager_http.Handler)
    http.login=login
    http.secret=secrets.token_urlsafe(32)
    if restart_fd >= 0:
        # The token is inherited through a one-time, private pipe rather than
        # exposed on the process command line or saved in a persistent file.
        try:
            inherited=os.read(restart_fd,128).decode('ascii')
        finally:
            os.close(restart_fd)
        if not re.fullmatch(r'[A-Za-z0-9_-]{24,80}',inherited):
            raise ValueError('Invalid Manager update handoff token')
        http.secret=inherited
    http.update_lock=threading.Lock()
    http.pending_update=None
    http.update_job_token=None
    http.update_report=manager_updates.inherit_update_report()
    http.restart_after_shutdown=False
    http.stop_requested=False
    try:
        with core.controller_config_lock():
            core.ALIASES.sync_aliases()
    except (OSError,ValueError) as error:
        bcm_log.record('manager','alias-sync-failed',error)
    try:
        manager_state.reconcile_after_reboot()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        bcm_log.record('manager','reboot-reconcile-failed',error)
    cache=bcm_paths.cache_dir(core.HOME)
    cache.mkdir(parents=True,exist_ok=True)
    http.update_dir=Path(tempfile.mkdtemp(prefix='staging-',dir=cache))
    http.update_dir.chmod(0o700)
    url=f'http://127.0.0.1:{http.server_port}/?token={http.secret}'
    if page:
        url += '#'+page
    if no_browser and restart_fd < 0 and sys.stdout.isatty():
        print('Manager - local interface: '+url,flush=True)
    else:
        print(f'Manager listening on 127.0.0.1:{http.server_port}',flush=True)
    dedicated_window=False
    try:
        if not no_browser and not force_browser:
            dedicated_window=manager_window._launch_dedicated_window(http,url)
        if not dedicated_window:
            if login:
                return
            manager_window.start_update_check(http)
            if not no_browser:
                threading.Timer(0.6,lambda:webbrowser.open(http.browser_url(url))).start()
            http.serve_forever(poll_interval=.2)
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()
        with http.invite_lock:
            http.closing=True
            if http.created_invite:
                import remote_access
                try:
                    remote_access.clear_invite('owner',http.secret)
                except (OSError,ValueError):
                    pass
        shutil.rmtree(http.update_dir,ignore_errors=True)
        if http.restart_after_shutdown and release_manager.APP_FILE.is_file():
            manager_updates.restart_installed_manager(http,dedicated_window)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description='Portable Manager')
    ap.add_argument('--set-preferred-controller',choices=core.CONTROLLER_KINDS,help=argparse.SUPPRESS)
    ap.add_argument('--page',choices=desktop_tools.PAGES,default=None,help=argparse.SUPPRESS)
    ap.add_argument('--login',action='store_true',help=argparse.SUPPRESS)
    ap.add_argument('--no-browser',action='store_true')
    ap.add_argument('--browser',action='store_true',help='Open in the system web browser instead of the dedicated desktop window')
    ap.add_argument('--update',action='store_true',help='Update the installed KDE application and all installed components from this package')
    ap.add_argument('--port',type=int,default=0)
    ap.add_argument('--restart-fd',type=int,default=-1,help=argparse.SUPPRESS)
    ap.add_argument('--setup-tailscale',action='store_true',help=argparse.SUPPRESS)
    ap.add_argument('--reconfigure-tailscale',action='store_true',help=argparse.SUPPRESS)
    ap.add_argument('--remote-connection',choices=['disable-http','disable-https','disable-tailscale','connection-http','connection-https'],help=argparse.SUPPRESS)
    ap.add_argument('--network-interface',default='',help=argparse.SUPPRESS)
    args=ap.parse_args()
    if args.setup_tailscale:
        try:
            manager_remote.configure_tailscale(reconfigure=args.reconfigure_tailscale)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(str(error),file=sys.stderr)
            raise SystemExit(1)
    elif args.remote_connection:
        try:
            manager_remote.select_remote_connection(args.remote_connection,args.network_interface,interactive=True)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            print(str(error),file=sys.stderr)
            raise SystemExit(1)
    elif args.set_preferred_controller:
        manager_controllers.set_preferred_controller(args.set_preferred_controller)
    elif args.update:
        source=os.environ.get('BCM_SOURCE_PYZ','')
        if not source or not Path(source).is_file():
            raise SystemExit('Run --update from the Bazzite Companion .pyz package.')
        raise SystemExit(update_install.apply(Path(source),'manager'))
    else:
        if args.login:
            prefs=desktop_tools.settings()
            if not prefs['autostart'] or not desktop_tools.plasma_session():
                raise SystemExit(0)
        if desktop_tools.settings()['autostart'] and release_manager.APP_FILE.is_file():
            try:
                desktop_tools.startup(True)
            except (OSError,ValueError):
                pass
        serve(no_browser=args.no_browser,port=args.port,restart_fd=args.restart_fd,force_browser=args.browser,page=args.page,login=args.login)
