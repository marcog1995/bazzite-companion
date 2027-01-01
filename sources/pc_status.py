"""On-demand desktop information. Share short-lived samples across local consumers."""
from user_errors import UserError
from pc_metrics import (
    METRICS as METRICS,
    text,
)
import pc_metrics
import base64
import json
import fcntl
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import shlex
import subprocess
import sys
import struct
import time

import bcm_paths

PROC = Path('/proc')
SYS = Path('/sys')


def hardware(previous):
    return pc_metrics.hardware(previous, PROC, SYS)


def steam_roots():
    return [p.resolve() for p in (Path.home()/'.steam/steam',
        Path.home()/'.local/share/Steam',Path.home()/'.var/app/com.valvesoftware.Steam/data/Steam') if p.is_dir()]


_UNRESOLVED_STEAM_NAME = re.compile(r'^(?:steam[-_\s]*)?(?:app(?:id)?[-_\s]*)?\d{1,20}$', re.IGNORECASE)
_STEAM_RUNTIME_PREFIXES = ('Proton ', 'Steam Linux Runtime', 'Steamworks Common', 'Steamworks SDK')


def _valid_steam_name(name):
    cleaned = (name or '').strip()
    if not cleaned or _UNRESOLVED_STEAM_NAME.fullmatch(cleaned) or cleaned.startswith(_STEAM_RUNTIME_PREFIXES):
        return ''
    return cleaned[:128]


def libraries():
    libraries = set(steam_roots())
    for root in list(libraries):
        for name in re.findall(r'"path"\s+"(/[^"\n]+)"',text(root/'steamapps/libraryfolders.vdf',262144)):
            libraries.add(Path(name))
    return sorted(libraries)[:32]


def games(app_ids=None):
    for root in libraries():
        directory = root/'steamapps'
        manifests = (directory.glob('appmanifest_*.acf') if app_ids is None else
                     (directory/('appmanifest_'+key+'.acf') for key in app_ids))
        for manifest in manifests:
            data = dict(re.findall(r'"(appid|name|installdir|StateFlags)"\s+"([^"\n]+)"',text(manifest,32768)))
            app = data.get('appid','')
            folder = data.get('installdir','')
            raw_name = data.get('name','').strip()
            if (not re.fullmatch('[1-9][0-9]{0,9}',app) or manifest.name!='appmanifest_'+app+'.acf'
                    or not folder or '/' in folder or folder in ('.','..')
                    or raw_name.startswith(_STEAM_RUNTIME_PREFIXES)
                    or not data.get('StateFlags','').isdigit() or not int(data['StateFlags'])&4):
                continue
            name = _valid_steam_name(raw_name) or _valid_steam_name(folder)
            if not name:
                continue
            installation = root/'steamapps/common'/folder
            if installation.is_dir():
                yield app,name,installation.resolve()


def steam_id(value):
    """Normalize native, signed shortcut and Steam shortcut game identifiers."""
    try:
        number = int(value)
    except (TypeError,ValueError):
        return None
    if -2**31 <= number < 0:
        number &= 0xffffffff
    if 2**32 <= number < 2**64 and number & 0xffffffff == 0x02000000:
        number >>= 32
    return str(number) if 0 < number < 2**32 else None


def steam_users(root):
    # Prefer the last signed-in Steam account. Account ids are local metadata.
    login = text(root/'config/loginusers.vdf',65536)
    active = [str(int(key)&0xffffffff) for key,body in re.findall(r'"(\d{17})"\s*\{([^{}]{1,4096})\}',login)
              if re.search(r'"MostRecent"\s+"1"',body)]
    users = [p for p in (root/'userdata').glob('[0-9]*') if p.name.isdecimal() and p.is_dir()]
    return sorted(users,key=lambda p:(p.name not in active,p.name))[:16]


def binary_vdf(raw):
    """Read bounded Steam shortcuts metadata, without invoking launch commands."""
    offset=0
    def take(count):
        nonlocal offset
        if offset+count>len(raw):
            raise ValueError('Truncated Steam shortcuts')
        value=raw[offset:offset+count]
        offset+=count
        return value
    def string():
        nonlocal offset
        end=raw.find(b'\0',offset)
        if end<0 or end-offset>32768:
            raise ValueError('Invalid Steam shortcut string')
        value=raw[offset:end].decode(errors='replace')
        offset=end+1
        return value
    def mapping(depth):
        if depth>8:
            raise ValueError('Steam shortcut nesting limit')
        data={}
        while offset<len(raw):
            kind=take(1)[0]
            if kind==8:
                return data
            key=string().casefold()
            if kind==0:
                value=mapping(depth+1)
            elif kind==1:
                value=string()
            elif kind in (2,3,4,6):
                value=int.from_bytes(take(4),'little')
            elif kind in (7,10):
                value=int.from_bytes(take(8),'little')
            else:
                raise ValueError('Unsupported Steam shortcut field')
            data[key]=value
        raise ValueError('Incomplete Steam shortcut document')
    return mapping(0)


def shortcuts():
    rows={}
    for root in sorted(set(steam_roots())):
        for user in steam_users(root):
            path=user/'config/shortcuts.vdf'
            try:
                with path.open('rb') as source:
                    raw=source.read(2*1024*1024+1)
                if len(raw)>2*1024*1024:
                    continue
                entries=binary_vdf(raw).get('shortcuts',{})
                if not isinstance(entries,dict):
                    continue
                for item in entries.values():
                    if not isinstance(item,dict):
                        continue
                    app=steam_id(item.get('appid'))
                    name=item.get('appname')
                    exe=item.get('exe')
                    if app and isinstance(name,str) and name and isinstance(exe,str) and exe:
                        rows.setdefault(app,(name[:128],exe))
            except (OSError,ValueError):
                continue
    return rows


def tracked():
    # Steam logs native app ids and 64-bit game ids for non-Steam shortcuts.
    processes = {}
    for root in set(steam_roots()):
        log = root/'logs/gameprocess_log.txt'
        if log.is_symlink() or not log.is_file():
            continue
        try:
            with log.open('rb') as src:
                src.seek(max(0,os.fstat(src.fileno()).st_size-262144))
                tail = src.read(262144).decode(errors='replace')
        except OSError:
            continue
        for raw,op,pid in re.findall(r'AppID (-?\d{1,20}) (adding|no longer tracking) PID (\d{1,8})\b',tail):
            app=steam_id(raw)
            if not app:
                continue
            group = processes.setdefault(app,set())
            if op=='adding':
                group.add(pid)
            else:
                group.discard(pid)
    for scope in (SYS/'fs/cgroup/user.slice'/('user-'+str(os.getuid())+'.slice')).glob('user@*.service/app.slice/*steam*app*scope'):
        found = re.search(r'app(?:id)?[-_]?(\d+)',scope.name,re.I)
        if found and (app:=steam_id(found[1])):
            processes.setdefault(app,set()).update(text(scope/'cgroup.procs',8192).split()[:128])
    return processes


def image_dimensions(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n') and data[12:16]==b'IHDR' and len(data)>=24:
        return 'png',*struct.unpack('>II',data[16:24])
    if len(data)>=30 and data[:4]==b'RIFF' and data[8:12]==b'WEBP':
        if data[12:16]==b'VP8X':
            return 'webp',*(1+int.from_bytes(data[i:i+3],'little') for i in (24,27))
        if data[12:16]==b'VP8 ' and data[23:26]==b'\x9d\x01\x2a':
            return 'webp',*(n&16383 for n in struct.unpack('<HH',data[26:30]))
        if data[12:16]==b'VP8L' and data[20]==47:
            size=int.from_bytes(data[21:25],'little')
            return 'webp',1+(size&16383),1+((size>>14)&16383)
    if data.startswith(b'\xff\xd8'):
        index=2
        while index+4<len(data) and data[index]==255:
            marker=data[index+1]
            length=int.from_bytes(data[index+2:index+4],'big')
            if length<2 or index+2+length>len(data):
                break
            if marker in (0xc0,0xc1,0xc2,0xc3) and length>=7:
                height,width=struct.unpack('>HH',data[index+5:index+9])
                return 'jpeg',width,height
            index+=2+length
    return None


def artwork(app, *, capsule=False):
    app=steam_id(app)
    if not app:
        return ''
    best=None
    for root in sorted(set(steam_roots())):
        cache=root/'appcache/librarycache'
        # Grid files can be keyed by either shortcut AppID or full GameID.
        keys=[app]
        if int(app)>=2**31:
            keys.extend([str(int(app)-2**32),str((int(app)<<32)|0x02000000)])
        custom=[user/'config/grid'/(key+suffix+'.'+ext) for user in steam_users(root)
                for key in keys for suffix in ('','p','_hero') for ext in ('jpg','jpeg','png','webp')]
        # Steam stores modern library art one level below the AppID in
        # content-hash directories. Never descend into another app or symlink.
        folder=cache/app
        folders=[folder]
        if not folder.is_symlink() and folder.resolve().is_relative_to(root):
            folders.extend(p for p in sorted(folder.glob('*'))[:64]
                           if re.fullmatch('[a-fA-F0-9]{32,64}',p.name) and not p.is_symlink())
        candidates=([] if capsule else custom)+[cache/(app+'_'+kind+'.'+ext)
            for kind in ('header','library_header','library_600x900','library_capsule','library_hero')
            for ext in ('jpg','jpeg','png','webp')]
        candidates.extend(path for sub in folders if not sub.is_symlink()
                          for path in sorted(sub.glob('*'))[:64]
                          if path.suffix.lower() in ('.jpg','.jpeg','.png','.webp')
                          and not re.search('logo|blur|icon',path.stem,re.I))
        for path in candidates:
            try:
                if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root) or path.stat().st_size>512*1024:
                    continue
                with path.open('rb') as src:
                    data=src.read(512*1024+1)
                info=image_dimensions(data)
                if len(data)>512*1024 or not info:
                    continue
                mime,w,h=info
                if not 100<=w<=4096 or not 64<=h<=4096:
                    continue
                ratio=w/h
                if capsule:
                    if path in custom or abs(ratio-2/3)>.02 or w<200:
                        continue
                    score=0 if 'library_600x900' in path.stem or 'library_capsule' in path.stem else 1
                elif path in custom:
                    score=0 if 1.5<=ratio<=3 else 1
                elif path.stem.lower().endswith('header'):
                    score=2
                elif 1.5<=ratio<=3:
                    score=3
                elif .35<=ratio<=.85 or 3<ratio<=4:
                    score=4
                else:
                    continue
                if best is None or score<best[0]:
                    best=(score,mime,data)
                if score==0:
                    break
            except OSError:
                continue
    if best:
        return 'data:image/'+best[1]+';base64,'+base64.b64encode(best[2]).decode()
    if capsule:
        return ''
    if int(app)>=2**31 and (shortcut:=shortcuts().get(app)):
        # Resolve the same dedicated game executable, never an arbitrary path
        # from shortcut metadata. Only the existing icon lookup may read art.
        try:
            target=Path(shlex.split(shortcut[1])[0]).resolve()
        except (IndexError,OSError,ValueError):
            return ''
        for _,item in applications(desktop_only=True):
            if desktop_game(item)==target and item.get_display_name()==shortcut[0]:
                return _launcher_icon(item,False)
    return _launcher_icon(app,True)


def _native_image(process, folder):
    """A bind mount may change the executable path but preserves device and inode."""
    try:
        image = process/'exe'
        name = image.readlink().name
        candidate = folder/name
        if name and not candidate.is_symlink() and candidate.is_file() and image.samefile(candidate):
            return candidate
    except OSError:
        pass
    return None


def _game_binary(process,exe,folder):
    if exe.is_relative_to(folder):
        return exe.name
    # Proton's Linux executable is Wine. Match the main PE image, not a loaded DLL.
    if not re.fullmatch(r'wine(?:64)?(?:-preloader)?',exe.name):
        return ''
    names = {arg.replace('\\','/').split('/')[-1].casefold()
             for arg in text(process/'cmdline',8192).split('\0')[:3]}
    for line in text(process/'maps',262144).splitlines():
        fields = line.split(None,5)
        if len(fields)!=6 or not fields[5].lower().endswith('.exe'):
            continue
        path = Path(fields[5])
        if path.name.casefold() in names and path.is_relative_to(folder) and '..' not in path.parts:
            return path.name
    return ''


def process_apps(process):
    try:
        if process.stat().st_uid!=os.getuid():
            return set()
    except OSError:
        return set()
    env=text(process/'environ',65536).split('\0')
    return {app for value in env if value.startswith(('SteamAppId=','SteamGameId=','STEAM_COMPAT_APP_ID='))
            if (app:=steam_id(value.split('=',1)[1])) and app not in ('769','7')}


def game_mode_apps():
    """Read the running-window app IDs from the verified Gamescope XWayland.

    Focusable apps survive Steam menu focus changes. An app still needs Steam
    catalog and live process evidence before it can become Currently Playing.
    """
    import remote_streaming
    try:
        display = remote_streaming.game_display()
        if not display or remote_streaming.session_kind() != 'game':
            return set(), None
        target = remote_streaming.composition_target(display)
        if not target:
            return set(), None
        output = remote_streaming.successful('env','LC_ALL=C','xprop','-display',target[0]['display'],'-root',
                                              'GAMESCOPE_FOCUSABLE_APPS','GAMESCOPE_FOCUSED_APP_GFX',timeout=2)
        apps = set()
        focus = None
        for line in output.splitlines():
            key,sep,values = line.partition('(CARDINAL) =')
            if not sep or not re.fullmatch(r'\s*(?:\d{1,10}(?:,\s*\d{1,10})*)?\s*',values):
                continue
            ids = [app for raw in values.split(',') if (app:=steam_id(raw)) and app not in ('7','769')]
            if key=='GAMESCOPE_FOCUSABLE_APPS':
                apps.update(ids[:128])
            elif key=='GAMESCOPE_FOCUSED_APP_GFX' and len(ids)==1:
                focus=ids[0]
        return apps, focus
    except (OSError,ValueError,subprocess.SubprocessError):
        return set(), None


_NON_GAME = re.compile(
    r'helper|launcher|crash[-_ ]?(?:handler|report|pad|dump|sender)|server|updater|unins|setup|anticheat|browser|media player|'
    r'^(?:firefox|chrome|chromium|brave|msedge|vlc|mpv|spotify|discord|kodi|steam|lutris|heroic|'
    r'bash|sh|flatpak|bwrap|env|python[.0-9]*|electron|wine(?:64)?(?:-preloader)?|'
    r'blender|obs(?:64)?|wallpaper engine|retroarch)(?:[ ._-]|$)',re.I)


def desktop_game(item):
    """Require a game category and a dedicated executable, never a shared runner."""
    categories = set((getattr(item,'get_categories',lambda:None)() or '').split(';'))
    if 'Game' not in categories or categories.intersection({'Emulator','AudioVideo','WebBrowser'}):
        return None
    target = shutil.which(item.get_executable())
    if target and not _NON_GAME.search(Path(target).name) and not _NON_GAME.search(item.get_display_name()):
        return Path(target).resolve()


def launched_app(proofs=None):
    # A launcher service lives exactly as long as its cgroup. Never infer a
    # foreground application from an arbitrary desktop process or interpreter.
    base = SYS/'fs/cgroup/user.slice'/f'user-{os.getuid()}.slice'
    launches = {}
    identities = {}
    for unit in base.glob(f'user@{os.getuid()}.service/app.slice/bcm-launch-app-*.service'):
        found = re.fullmatch(r'bcm-launch-(app-[0-9a-f]{24})-[0-9a-f]{16}\.service',unit.name)
        if not found:
            continue
        for pid in text(unit/'cgroup.procs',8192).split()[:128]:
            if not pid.isdecimal():
                continue
            process = PROC/pid
            try:
                fields = text(process/'stat',2048).rsplit(')',1)[1].split()
                if fields[0] in ('Z','X') or process.stat().st_uid!=os.getuid():
                    continue
                start = int(fields[19])/os.sysconf('SC_CLK_TCK')
                exe = (process/'exe').resolve(strict=True)
                if proof:=_identity(found[1],process):
                    identities.setdefault((found[1],exe),[]).append((*proof,unit.name,unit.stat().st_ino))
                launches[(found[1],exe)] = min(start,launches.get((found[1],exe),start))
            except (OSError,ValueError,IndexError):
                continue
    if launches:
        import remote_streaming
        if remote_streaming.session_kind() not in ('wayland','x11'):
            return None
        for row,item in applications(desktop_only=True):
            key = row['id']
            if row['kind']=='App' and any(app==key for app,_ in launches):
                start = launches.get((key,desktop_game(item)))
                if start is None:
                    continue
                minutes=max(0,int((time.clock_gettime(time.CLOCK_BOOTTIME)-start)/60))
                verified = identities.get((key,desktop_game(item)),[])
                if proofs is not None:
                    proofs.extend(verified)
                game = dict(id=key,name=row['name'],minutes=minutes,source='App Launcher',art=_launcher_icon(item,False))
                if len({proof[4:] for proof in verified})==1:
                    game['instance'] = instance(key,verified)
                return game


def _identity(app, process):
    if process.stat().st_uid != os.getuid():
        return None
    label, fields = text(process/'stat', 2048).rsplit(')', 1)
    fields = fields.split()
    if fields[0] in ('Z', 'X'):
        return None
    return app, process.name, int(fields[19]), label


# PrivateTmp in a user service can put Remote in a sibling user namespace
# to Steam's runtime. Only the user manager can then inspect both images.
_probe_cache = None


def _verified_games(candidates):
    global _probe_cache
    now = time.monotonic()
    if _probe_cache:
        previous, expires, verified = _probe_cache
        if candidates == previous and now < expires:
            return verified
    try:
        result = subprocess.run(
            ['systemd-run', '--user', '--pipe', '--wait', '--collect', '--quiet',
             '-p', 'NoNewPrivileges=true', '-p', 'RuntimeMaxSec=3s', '--',
             '/usr/bin/python3', '-EsB', str(Path(__file__).resolve()), '--verify-games'],
            stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=4)
        rows = json.loads(result.stdout)
        if not isinstance(rows, list):
            return set()
        verified = candidates.intersection(tuple(row) for row in rows)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return set()
    # Recheck on PID turnover, exec/name changes or expiry. Never retain a
    # failed invocation, and retry empty results sooner during startup.
    _probe_cache = candidates, now + (30 if verified else 5), verified
    return verified


def playing(include_art=True, *, _proofs=None, _instances=None, _running=None):
    identities=[]
    matches={}
    denied={}
    def record(identity, name):
        identities.append(identity)
        app, _, ticks, _ = identity
        if _proofs is not None:
            _proofs.append(identity)
        start=ticks/os.sysconf('SC_CLK_TCK')
        minutes=max(0,int((time.clock_gettime(time.CLOCK_BOOTTIME)-start)/60))
        matches[app]=dict(id=app,name=name,minutes=max(matches.get(app,{}).get('minutes',0),minutes))

    live={app:{pid for pid in pids if str(pid).isdecimal() and (PROC/pid).exists()} for app,pids in tracked().items()}
    live={app:pids for app,pids in live.items() if pids}
    shortcut_catalog=None
    desktop_games=None
    window_apps, graphics_focus=game_mode_apps() if _proofs is None else (set(), None)
    focused=None
    def match(candidates):
        nonlocal shortcut_catalog,desktop_games
        library={key:(name,folder) for key,name,folder in games(candidates)}
        if set(candidates)-library.keys() and shortcut_catalog is None:
            shortcut_catalog=shortcuts()
        for app,pids in candidates.items():
            shortcut=(shortcut_catalog or {}).get(app)
            if app not in library and not shortcut:
                continue
            name=library[app][0] if app in library else shortcut[0]
            for pid in sorted(pids)[:128]:
                try:
                    process=PROC/pid
                    if process.stat().st_uid!=os.getuid():
                        continue
                    tracked_pid=pid in live.get(app,())
                    if not tracked_pid and app not in process_apps(process):
                        continue
                    # Steam runtime mounts can hide /proc/PID/exe from the
                    # host. Restore the tracked Gamescope window evidence in
                    # that case, while still excluding named helper processes.
                    try:
                        exe=(process/'exe').resolve(strict=True)
                    except OSError as error:
                        if (isinstance(error, PermissionError) and tracked_pid and not window_apps
                                and _proofs is None and not _NON_GAME.search(name)):
                            identity = _identity(app, process)
                            if identity:
                                denied[identity] = name
                        if app not in library:
                            continue
                        if tracked_pid and app in window_apps:
                            comm=text(process/'comm')
                            if not comm:
                                continue
                            exe=Path(comm)
                        else:
                            exe=_native_image(process,library[app][1])
                            if not exe:
                                continue
                    if _NON_GAME.search(name):
                        continue
                    if app in library:
                        binary=_game_binary(process,exe,library[app][1])
                        if not binary and app not in window_apps:
                            image=_native_image(process,library[app][1])
                            if image:
                                binary=image.name
                        # Runtime containers remap native paths and Proton images.
                        # Require both a live Steam PID and a verified Gamescope window.
                        if not binary and tracked_pid and app in window_apps:
                            binary=exe.name
                            if re.fullmatch(r'wine(?:64)?(?:-preloader)?',binary):
                                binary=next((Path(arg.replace('\\','/')).name for arg in
                                             text(process/'cmdline',8192).split('\0')[:3]
                                             if arg.lower().endswith('.exe')), '')
                    else:
                        target=shlex.split(shortcut[1])[0]
                        if Path(target).resolve()!=exe:
                            continue
                        if desktop_games is None:
                            desktop_games={}
                            for _,item in applications(desktop_only=True):
                                path=shutil.which(item.get_executable())
                                if path:
                                    desktop_games[Path(path).resolve()]=desktop_game(item)
                        if exe in desktop_games:
                            if not desktop_games[exe]:
                                continue
                        elif not (tracked_pid and app in window_apps):
                            continue
                        binary=exe.name
                    if not binary or _NON_GAME.search(binary):
                        continue
                    identity = _identity(app, process)
                    if identity:
                        record(identity, name)
                except (OSError,ValueError,IndexError):
                    continue
    match(live)
    if _proofs is not None:
        return None
    if denied:
        import remote_streaming
        if not remote_streaming.game_display():
            for identity in _verified_games(frozenset(denied)):
                app, pid, _, _ = identity
                try:
                    if _identity(app, PROC/pid) == identity:
                        record(identity, denied[identity])
                except (OSError, ValueError, IndexError):
                    continue
    if not matches and steam_roots():
        # Logs can rotate while a game is already running. A bounded fallback
        # on demand uses inherited Steam identity plus the same executable checks.
        candidates={}
        for process in list(PROC.glob('[0-9]*'))[:2048]:
            if not process.name.isdecimal():
                continue
            for app in process_apps(process):
                candidates.setdefault(app,set()).add(process.name)
        if candidates:
            match(candidates)
    if _running is not None:
        _running.extend(matches)
    if _instances is not None:
        _instances.extend(identities)
    if len(matches)>1:
        if graphics_focus in matches:
            matches={graphics_focus:matches[graphics_focus]}
        elif focused is None:
            import remote_streaming
            focused=remote_streaming.focused_game_app() or 0
        if len(matches)>1:
            if str(focused) in matches:
                matches={str(focused):matches[str(focused)]}
            else:
                return {'ambiguous':True}
    game=next(iter(matches.values()),None)
    if game:
        game['instance']=instance(game['id'],identities)
    if game and include_art:
        game['art']=artwork(game['id'])
    return game


def sample(metrics=True,game=False,art_key=None,*,include_apps=False):
    runtime = bcm_paths.runtime_dir()
    with os.fdopen(os.open(runtime/'bcm-pc-status.json',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600),'r+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            data = json.loads(lock.read(1_048_576))
            if not isinstance(data,dict):
                data = {}
        except ValueError:
            data = {}
        now = time.monotonic()
        changed = False
        if metrics and now-data.get('sampled',-10)>=1.9:
            data['rows'],data['ticks'] = hardware(data.get('ticks'))
            data['sampled'] = now
            changed = True
        if game and now-data.get('checked',-15)>=1.9:
            running=[]
            current=playing(False,_running=running)
            if current and len(running)>1:
                current['runningIds']=running
            if current and current.get('id'):
                previous=data.get('game') or {}
                art_age=now-data.get('artChecked',-600)
                if previous.get('id')==current['id'] and art_age<(300 if previous.get('art') else 60):
                    current['art']=previous.get('art','')
                    current['artKey']=previous.get('artKey','')
                else:
                    current['art']=artwork(current['id'])
                    current['artKey']=hashlib.sha256(current['art'].encode()).hexdigest() if current['art'] else ''
                    data['artChecked']=now
            data.update(game=current,checked=now)
            changed = True
        # Only dashboard consumers include verified desktop games.
        if game and include_apps and not data.get('game') and now-data.get('appChecked',-15)>=1.9:
            app=launched_app()
            if app:
                app['artKey']=hashlib.sha256(app['art'].encode()).hexdigest() if app['art'] else ''
            data.update(app=app,appChecked=now)
            changed=True
        if changed:
            lock.seek(0)
            json.dump(data,lock)
            lock.truncate()
        current=data.get('game') if game else None
        if game and include_apps and not current:
            current=data.get('app')
        if current and art_key and current.get('artKey')==art_key:
            current={key:value for key,value in current.items() if key!='art'}
        return {'rows':data.get('rows',[]) if metrics else [],'game':current}


def _steam_shortcut(item):
    """Recognize Steam launchers by their command, independent of their filename."""
    try:
        words = shlex.split(item.get_commandline() or '')
    except ValueError:
        return None
    if not words:
        return None
    steam = Path(words[0]).name in ('steam', 'bazzite-steam')
    flatpak = Path(words[0]).name == 'flatpak' and 'com.valvesoftware.Steam' in words
    if not (steam or flatpak):
        return None
    for index, word in enumerate(words):
        match = re.fullmatch(r'steam://(?:rungameid|run)/(\d{1,20})/?', word)
        if match:
            return match[1]
        if word == '-applaunch' and index+1<len(words) and re.fullmatch(r'\d{1,20}',words[index+1]):
            return words[index+1]
    return None


def applications(*,desktop_only=False):
    from gi.repository import Gio
    seen = set()
    steam = {} if desktop_only else {app:(name,[]) for app,name,_ in games() if _valid_steam_name(name)}
    shortcut_names = {} if desktop_only else {app:valid for app,(raw,_) in shortcuts().items() if (valid := _valid_steam_name(raw))}
    for item in Gio.AppInfo.get_all():
        identifier = item.get_id()
        name = item.get_display_name()
        if (not identifier or not name or not item.should_show() or '/' in identifier
                or identifier in seen or not item.get_executable() or not shutil.which(item.get_executable())):
            continue
        seen.add(identifier)
        key = 'app-'+hashlib.sha256(json.dumps([identifier,item.get_commandline()]).encode()).hexdigest()[:24]
        app = _steam_shortcut(item)
        if app:
            if desktop_only:
                continue
            # Keep old desktop-entry hashes resolvable even after deduplication.
            if app in steam:
                steam[app][1].append(key)
            else:
                resolved = _valid_steam_name(name) or shortcut_names.get(app,'')
                if resolved:
                    steam[app] = (resolved,[key])
            continue
        if identifier.startswith('steam_app_'):
            continue
        yield dict(id=key,name=name[:128],kind='App'),item
    for app,(name,legacy) in steam.items():
        yield dict(id='steam-'+app,name=name,kind='Game',legacyIds=legacy),app


@lru_cache(maxsize=512)
def _thumbnail(path, modified):
    """Decode bounded local raster art and return only a re-encoded thumbnail."""
    try:
        import gi
        gi.require_version('GdkPixbuf','2.0')
        from gi.repository import GdkPixbuf, GLib
    except (ImportError, ValueError):
        return ''
    try:
        with path.open('rb') as source:
            data = source.read(512*1024+1)
        dimensions = image_dimensions(data)
        if not dimensions or len(data)>512*1024 or not all(1<=n<=2048 for n in dimensions[1:]):
            return ''
        loader = GdkPixbuf.PixbufLoader.new_with_type(dimensions[0])
        scale = 32/max(dimensions[1:])
        loader.set_size(*(max(1, round(n*scale)) for n in dimensions[1:]))
        loader.write(data)
        loader.close()
        pixels = loader.get_pixbuf()
        if pixels:
            ok, png = pixels.save_to_bufferv('png',[],[])
            if ok:
                return 'data:image/png;base64,'+base64.b64encode(png).decode()
    except (OSError, GLib.Error, ValueError):
        pass
    return ''


def _launcher_icon(item, game):
    # Only use icon namespaces. Never follow arbitrary desktop entry file paths.
    roots = [Path.home()/'.local/share',Path('/usr/share'),Path('/usr/local/share'),
             Path.home()/'.local/share/flatpak/exports/share',Path('/var/lib/flatpak/exports/share')]
    if game:
        if steam_id(item)!=item:
            return ''
        names = ['steam_icon_'+item]
    else:
        icon = item.get_icon() if hasattr(item,'get_icon') else None
        names = icon.get_names() if hasattr(icon,'get_names') else []
        if not isinstance(names,(list,tuple)):
            return ''
        if not names and hasattr(icon,'get_file'):
            # Treat a FileIcon as a lookup hint, never a path to expose.
            filename = icon.get_file().get_basename()
            if isinstance(filename,str):
                names = [Path(filename).stem]
    def candidates():
        for name in names[:3]:
            if not isinstance(name,str) or not re.fullmatch(r'[\w.+-]{1,160}',name):
                continue
            filename = name.removesuffix('.png')+'.png'
            for root in roots:
                for size in (32,48,64,128,256):
                    yield root/'icons', root/f'icons/hicolor/{size}x{size}/apps'/filename
                yield root/'pixmaps', root/'pixmaps'/filename
        if game:
            for root in steam_roots():
                cache = root/'appcache/librarycache'
                yield cache, cache/(item+'_icon.jpg')
                for file in sorted((cache/item).glob('*.jpg'))[:32]:
                    if file.name=='icon.jpg' or re.fullmatch(r'[a-f0-9]{40}\.jpg',file.name):
                        yield cache, file
                yield cache, cache/item/'header.jpg'
                yield cache, cache/(item+'_header.jpg')
    for root,path in candidates():
        try:
            if not path.is_file():
                continue
            resolved = path.resolve()
            # Flatpak exports point into the installed application's export tree.
            flatpak = root.parent.parent
            exported = (flatpak.name=='exports' and flatpak.parent.name=='flatpak'
                        and resolved.is_relative_to(flatpak.parent/'app')
                        and '/export/share/icons/' in str(resolved))
            if exported or resolved.is_relative_to(root.resolve()):
                image = _thumbnail(resolved,resolved.stat().st_mtime_ns)
                if image:
                    return image
        except (OSError,RuntimeError):
            continue
    return ''


def live_executables():
    executables,unreadable = set(),set()
    for process in list(PROC.glob('[0-9]*'))[:4096]:
        try:
            if process.stat().st_uid == os.getuid():
                executables.add((process/'exe').readlink())
        except PermissionError:
            unreadable.add(text(process/'comm').strip())
        except FileNotFoundError:
            continue
    return executables,unreadable


def launcher_inventory():
    """Return catalog identities and bounded thumbnails without exposing local paths."""
    import remote_streaming
    desktop = remote_streaming.session_kind() in ('wayland','x11')
    game = sample(False,True).get('game') or {}
    executables,_ = live_executables()
    remaining = 1024*1024
    for row,item in applications():
        if remaining>0:
            icon = _launcher_icon(item,row['kind']=='Game')
            if icon and len(icon)<=remaining:
                row['icon'] = icon
                remaining -= len(icon)
        if row['kind']=='Game':
            row['running'] = game.get('id')==item
            if row['running']:
                row['art'] = game.get('art','')
        else:
            binary = shutil.which(item.get_executable())
            row['desktopOnly'] = not desktop
            # A common interpreter or launcher cannot identify an application.
            row['running'] = bool(binary and Path(binary).name not in
                ('env','flatpak','sh','bash','python','python3','java','gio','xdg-open')
                and Path(binary).resolve() in executables)
        yield row


def launch(target):
    import remote_streaming
    mode = remote_streaming.session_kind()
    for row,item in applications():
        if target!=row['id'] and target not in row.get('legacyIds',[]):
            continue
        if row['kind']=='Game' and mode in ('game','wayland','x11'):
            result = subprocess.run(['systemd-run','--user','--quiet','--collect',
                '--slice=app.slice','--property=Type=exec','--property=ExitType=cgroup',
                '/usr/bin/gio','open','steam://rungameid/'+item],capture_output=True,timeout=8)
            if result.returncode:
                raise UserError('Steam launch request failed.')
            return True
        if row['kind']=='App' and mode in ('wayland','x11'):
            # Launch through the desktop user's service manager. Remote's
            # PrivateTmp, NoNewPrivileges and resource limits must not be inherited.
            filename = item.get_filename()
            if not filename or not Path(filename).is_file():
                raise UserError('The desktop entry is no longer available.')
            result = subprocess.run(['systemd-run','--user','--quiet','--collect',
                '--slice=app.slice',f"--unit=bcm-launch-{row['id']}-{secrets.token_hex(8)}.service",
                '--property=Type=exec','--property=ExitType=cgroup',
                '/usr/bin/gio','launch',filename],capture_output=True,timeout=8)
            if result.returncode:
                raise UserError('The desktop could not start the application.')
            return True
        raise UserError('This app requires an active desktop session.')
    raise UserError('The selected application is no longer available.')


def quit_active_game(key,proofs):
    command = bcm_paths.data_dir()/'bin/steam-ssh'
    return subprocess.run([str(command),'force-quit-game','--selected'],timeout=7,
                          stderr=subprocess.DEVNULL,env={**os.environ,'BCM_EXPECTED_GAME':key,
                               'BCM_GAME_PROOFS':json.dumps(proofs)}).returncode == 0


def quit_game(data):
    key,token = data.get('id'),data.get('instance')
    if (set(data)!={'op','id','instance','confirm'} or data.get('confirm') is not True
            or not isinstance(key,str) or not re.fullmatch(r'(?:[0-9]{1,10}|app-[0-9a-f]{24})',key)
            or not isinstance(token,str) or not re.fullmatch('[a-f0-9]{64}',token)):
        raise UserError('Confirm a running game.')
    try:
        result = subprocess.run(
            ['systemd-run','--user','--quiet','--wait','--collect','-p','NoNewPrivileges=true',
             '-p','RuntimeMaxSec=8s','--','/usr/bin/python3','-EsB',str(Path(__file__).resolve()),
             '--close-game',key,token],capture_output=True,timeout=10)
        if result.returncode==0:
            return {'message':'Game closed.'}
    except (OSError,subprocess.SubprocessError):
        pass
    raise UserError('Could not verify or quit the active game. Refresh Currently Playing.')


def request_close(key,token):
    proofs = []
    current = launched_app(proofs) if key.startswith('app-') else playing(False,_instances=proofs)
    if not current or current.get('id')!=key or current.get('instance')!=token:
        return False
    selected = [p for p in proofs if p[0]==key]
    if not selected or instance(key,selected)!=token:
        return False
    if key.startswith('app-'):
        units = {p[4:] for p in selected}
        if len(units)!=1:
            return False
        (unit,inode), = units
        if not re.fullmatch(r'bcm-launch-'+key+r'-[0-9a-f]{16}\.service',unit):
            return False
        uid = os.getuid()
        group = f'/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{unit}'
        path = SYS/'fs/cgroup'/group.lstrip('/')
        info = subprocess.run(['systemctl','--user','show','-p','Transient,ActiveState,ControlGroup',unit],
                              capture_output=True,text=True,timeout=2)
        if info.returncode or not {'Transient=yes','ActiveState=active','ControlGroup='+group}.issubset(info.stdout.splitlines()):
            return False
        members = set(text(path/'cgroup.procs',8192).split())
        if path.stat().st_ino!=inode or not all(p[1] in members and _identity(key,PROC/p[1])==p[:4] for p in selected):
            return False
        if subprocess.run(['systemctl','--user','stop',unit],timeout=5).returncode:
            return False
        if path.exists() and 'populated 0' not in text(path/'cgroup.events').splitlines():
            return False
        return all(not same_process(p) for p in selected)
    return quit_active_game(key,selected)


def same_process(proof):
    process = PROC/proof[1]
    try:
        fields = (process/'stat').read_bytes().rsplit(b')',1)[1].split()
        return int(fields[19])==proof[2] and fields[0] not in (b'Z',b'X')
    except FileNotFoundError:
        return False


def instance(key,proofs):
    return hashlib.sha256(repr(sorted(set(p for p in proofs if p[0]==key))).encode()).hexdigest()


if __name__=='__main__' and len(sys.argv)==4 and sys.argv[1]=='--close-game':
    sys.exit(0 if request_close(*sys.argv[2:]) else 1)


if __name__ == '__main__' and sys.argv[1:] == ['--verify-games']:
    proofs = []
    playing(False, _proofs=proofs)
    print(json.dumps(proofs))


def steam_running():
    pid = text(Path.home()/'.steam/steam.pid',20)
    if not re.fullmatch('[1-9][0-9]{0,9}',pid):
        return False
    process = PROC/pid
    try:
        return process.stat().st_uid==os.getuid() and text(process/'comm')=='steam'
    except OSError:
        return False


def steam_starting():
    try:
        stamp = (bcm_paths.runtime_dir()/'bcm-steam-launch').stat()
        return stamp.st_size > 0 and 0 <= time.time()-stamp.st_mtime < 30
    except OSError:
        return False


def launch_steam():
    import remote_streaming
    import component_state
    if not component_state.enabled('steam-controls'):
        raise UserError('Enable Steam Controls first.')
    if steam_running():
        return {'message':'Steam is already running.'}
    if remote_streaming.session_kind() not in ('game','wayland','x11'):
        raise UserError('Wait for a local session before starting Steam.')
    # Serialize across Manager, Remote and shortcuts during Steam bootstrap.
    path = bcm_paths.runtime_dir()/'bcm-steam-launch'
    with os.fdopen(os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'r+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if steam_running():
            return {'message':'Steam is already running.'}
        if not (lock.read() and steam_starting()):
            result = subprocess.run(['systemd-run','--user','--quiet','--collect',
                '--slice=app.slice','--unit=bcm-launch-steam.service','--property=Type=exec',
                '--property=ExitType=cgroup','/usr/bin/steam'],capture_output=True,timeout=8)
            if result.returncode:
                raise UserError('Steam launch request failed.')
            lock.seek(0)
            lock.write('1')
            lock.flush()
    return {'pending':True,'message':'Starting Steam…'}


if __name__=='__main__' and sys.argv[1:]==['--launch-steam']:
    print(launch_steam()['message'])


_last_steam_sync = 0


def steam_view(data, scopes=None):
    import manager_components
    import steam_bridge
    op = data.get('op')
    if scopes is not None and 'steam-view' not in scopes:
        raise PermissionError
    global _last_steam_sync
    if op=='launchSteam':
        if scopes is not None and 'control' not in scopes:
            raise PermissionError
        return launch_steam()
    installed = manager_components.decky_plugin_installed()
    if op=='steamCommand':
        cmd = steam_bridge.validate(data.get('command'),scopes)
        if not installed or not steam_running():
            raise UserError('Steam integration is unavailable. Check Steam and try again.')
        if cmd['action'] in steam_bridge.DESTRUCTIVE:
            running = []
            game = playing(False,_running=running)
            if str(cmd['id']) in running or game and (not game.get('id') or str(cmd['id'])==game['id']):
                raise UserError('Close the running game first.')
        return steam_bridge.request(cmd)
    if not steam_running():
        _last_steam_sync = 0
        starting = steam_starting()
        state = {'status':'Starting Steam…' if starting else 'Steam is closed',
                 'connection':'starting' if starting else 'closed'}
    elif not installed:
        state = {'status':'Steam integration unavailable','connection':'unavailable',
                 'detail':'Check the BC Decky plugin in Install & Updates.'}
    else:
        try:
            state = steam_bridge.request(full=op!='downloads')
        except UserError:
            state = {'status':'Reconnecting to Steam'}
        if state.get('status')=='Connected':
            _last_steam_sync = time.monotonic()
            state['connection']='connected'
        else:
            starting = steam_starting()
            reconnect = bool(_last_steam_sync and time.monotonic()-_last_steam_sync<30)
            state.update(detail=state.get('status'),connection='starting' if starting else
                         'reconnecting' if reconnect else 'unavailable',
                         status='Starting Steam…' if starting else 'Reconnecting to Steam…' if reconnect
                         else 'Steam integration unavailable')
    state.pop('events',None)
    state.pop('epoch',None)
    allowed = set(scopes) if scopes is not None else set(steam_bridge.SCOPES.values())|{'steam-downloads'}
    state['caps'] = [k for k in state.get('caps',[]) if steam_bridge.SCOPES.get(k,'steam-downloads') in allowed
                     and (k!='cancel' or 'steam-downloads' in allowed)]
    if op=='downloads':
        return state
    items = state.setdefault('items',[])
    if op=='steamArt':
        ids = data.get('ids')
        if not isinstance(ids,list) or len(ids)>8 or not all(isinstance(k,str) for k in ids):
            raise UserError('Select up to eight games.')
        return {str(r['id']):artwork(str(r['id']),capsule=True) for r in items if str(r['id']) in ids}
    if state['connection']!='connected':
        return state
    game = sample(False,True).get('game')
    if game:
        state['game'] = {k:v for k,v in game.items() if k not in ('art','artKey')}
    items.sort(key=lambda r:r['name'].casefold())
    return state
