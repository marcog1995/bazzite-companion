"""File Transfer queue operations for the desktop Manager."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import time
import uuid
from pathlib import Path

import manager_components
import manager_core as core


def file_transfer_state():
    import file_transfer as files
    import remote_access
    transfers = files.Transfers()
    folder = transfers.folder()
    warning = ''
    try:
        if folder.exists() or transfers.settings.exists():
            with transfers.receive_directory(folder):
                pass
    except (OSError, ValueError):
        warning = 'The receive folder is unavailable or not writable.'
    devices = remote_access.devices()
    names = {key:device['name'] for key,device in devices.items()}
    recipients = [{'id':key,'name':device['name'],'realm':device.get('realm','https')}
                  for key,device in devices.items() if files.SCOPE in device['scopes']]
    return {'available': manager_components.file_transfer_ready() and manager_components.component_enabled('file-transfer'), 'folder': str(folder), 'warning': warning,
            'recipients': recipients, 'names': names, 'retention': transfers.retention(), **transfers.activity()}


def manage_file_transfer(server, data):
    import file_transfer as files
    transfers = files.Transfers()
    if not manager_components.component_enabled('file-transfer'):
        raise ValueError('File Transfer is disabled in System Management → Settings.')
    operation = data.get('operation')
    if operation == 'discard':
        with server.transfer_lock:
            discard_transfer(server, files.identifier(data.get('id')))
        return {}
    if operation == 'retention':
        transfers.set_retention(data.get('seconds'))
        return {}
    if operation == 'clear-activity':
        transfers.clear_activity()
        return {}
    if operation == 'clear-staged' and data.get('confirmed') is True:
        transfers.clear_staged()
        return {}
    if operation == 'cancel':
        transfers.remove(data.get('id'))
        return {}
    if not manager_components.file_transfer_ready():
        raise ValueError('Install Clipboard & File Transfer and update the installed Remote backend first.')
    if operation == 'open':
        with transfers.receive_directory():
            subprocess.Popen(['xdg-open', str(transfers.folder())], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        return {}
    if operation in ('directory', 'choose'):
        if not server.transfer_picker.acquire(blocking=False):
            raise ValueError('Finish choosing files in the open dialog first.')
        try:
            paths = server.choose_transfer_files(operation == 'directory')
            if operation == 'directory':
                if paths:
                    transfers.set_folder(paths[0])
                return {}
            picked = {}
            rows = []
            for entry in dict.fromkeys(paths[:64]):
                path = Path(entry)
                try:
                    info = path.lstat()
                    if not stat.S_ISREG(info.st_mode):
                        continue
                    files.filename(path.name)
                except (OSError, ValueError):
                    continue
                key = uuid.uuid4().hex
                picked[key] = path
                rows.append({'id': key, 'name': path.name, 'size': info.st_size})
            with server.transfer_lock:
                if picked:
                    for key in list(server.transfer_paths):
                        discard_transfer(server,key)
                    server.transfer_paths = picked
            return {'files': rows}
        finally:
            server.transfer_picker.release()
    if operation != 'send':
        raise ValueError('Choose a file transfer action.')
    key = files.identifier(data.get('id'))
    recipient = files.identifier(data.get('device'))
    with server.transfer_lock:
        path = server.transfer_paths.get(key)
    if path is None:
        raise ValueError('Choose this file again.')
    if not files.authorized(recipient):
        raise ValueError('This device can no longer receive files.')
    if not server.transfer_send.acquire(blocking=False):
        raise ValueError('Other files are being prepared. Try again shortly.')
    upload_dir = None
    try:
        with files.maintenance_gate():
            if not manager_components.file_transfer_ready():
                raise ValueError('File Transfer is unavailable during maintenance.')
            transfers.enqueue(key, recipient, path)
        with server.transfer_lock:
            server.transfer_paths.pop(key, None)
            upload_dir = server.transfer_uploads.pop(key, None)
        if upload_dir is not None:
            remove_transfer_upload(path, upload_dir)
    except PermissionError:
        raise ValueError('This device or file is no longer available.') from None
    finally:
        server.transfer_send.release()
    return {}


def transfer_upload_storage(transfers):
    root = transfers.root / 'incoming'
    transfers.root.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = transfers.root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('Bazzite Companion transfer storage must be a private directory.')
    try:
        root.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = root.lstat()
    if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
            or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError('Bazzite Companion dropped-file storage must be a private directory.')
    return root


def prune_transfer_uploads(root, active):
    import file_transfer as files
    now = time.time()
    try:
        entries = list(root.iterdir())
    except OSError:
        return
    for entry in entries:
        if entry.name in active or len(entry.name)!=32 or any(c not in '0123456789abcdef' for c in entry.name):
            continue
        try:
            info = entry.lstat()
            if (not stat.S_ISDIR(info.st_mode) or entry.is_symlink()
                    or info.st_uid != os.getuid() or now - info.st_mtime < files.STALE):
                continue
            for child in entry.iterdir():
                child_info = child.lstat()
                if stat.S_ISREG(child_info.st_mode) or stat.S_ISLNK(child_info.st_mode):
                    child.unlink()
            entry.rmdir()
        except OSError:
            continue


def discard_transfer(server,key):
    path = server.transfer_paths.pop(key,None)
    directory = server.transfer_uploads.pop(key,None)
    if directory is not None and path is not None and path.parent == directory and directory.name == key:
        remove_transfer_upload(path,directory)


def remove_transfer_upload(path, directory):
    if directory.is_symlink() or path.parent != directory:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return
    try:
        directory.rmdir()
    except OSError:
        pass


def external_transfer_picker(folder):
    title = 'Choose a receive folder' if folder else 'Choose files to send'
    if shutil.which('kdialog'):
        mode = ['--getexistingdirectory'] if folder else ['--getopenfilename', '--multiple', '--separate-output']
        command = ['kdialog', '--title', title, *mode, str(core.HOME)]
    else:
        raise ValueError('Open the Manager in its desktop window to choose files.')
    result = subprocess.run(command, capture_output=True, text=True, timeout=300)
    return result.stdout.splitlines() if result.returncode == 0 else []
