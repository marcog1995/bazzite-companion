"""On-demand desktop information. Share short-lived samples across local consumers."""
import base64
import json
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import shlex
import subprocess
import time

import bcm_paths

METRICS = ('cpu','gpu','memory','storage','uptime')
PROC = Path('/proc')
SYS = Path('/sys')


def text(path, limit=256):
    try:
        with path.open('rb') as source:
            return source.read(limit).decode(errors='replace').strip()
    except OSError:
        return ''


def number(path):
    value = text(path)
    return int(value) if value.isdecimal() and len(value)<20 else None


def temperature(path):
    value = number(path)
    return round(value/1000,1) if value is not None and 0<value<150000 else None


def hardware(previous):
    rows = []
    def add(group,name,value,unit='',percent=None):
        if value is not None:
            rows.append(dict(group=group,name=name,value=str(value)+unit,percent=percent))
    def size(group,name,used,total):
        if total and 0<=used<=total:
            add(group,name,f'{used/2**30:.1f} / {total/2**30:.1f}',' GiB',round(100*used/total))
    line = text(PROC/'stat').splitlines()
    ticks = []
    if line and line[0].startswith('cpu '):
        fields = list(map(int,line[0].split()[1:9]))
        ticks = [sum(fields),sum(fields[3:5])]
        if previous and ticks[0]>previous[0]:
            pct = round(100*(1-(ticks[1]-previous[1])/(ticks[0]-previous[0])))
            if 0<=pct<=100:
                add('cpu','CPU',pct,'%',pct)
    mem = dict(re.findall(r'(MemTotal|MemAvailable):\s+(\d+)',text(PROC/'meminfo',2048)))
    if len(mem)==2:
        size('memory','RAM',(int(mem['MemTotal'])-int(mem['MemAvailable']))*1024,int(mem['MemTotal'])*1024)
    for chip in sorted((SYS/'class/hwmon').glob('hwmon*')):
        if text(chip/'name') in ('coretemp','k10temp','zenpower','cpu_thermal'):
            add('cpu','CPU temperature',temperature(chip/'temp1_input'),' °C')
    for card in sorted((SYS/'class/drm').glob('card*')):
        if not re.fullmatch('card[0-9]+',card.name):
            continue
        dev = card/'device'
        if text(dev/'power/runtime_status') not in ('active','unsupported'):
            continue
        prefix = 'GPU '+card.name[4:]
        busy = number(dev/'gpu_busy_percent')
        if busy is not None and busy<=100:
            add('gpu',prefix,busy,'%',busy)
        used = number(dev/'mem_info_vram_used')
        if used is not None:
            size('gpu',prefix+' VRAM',used,number(dev/'mem_info_vram_total'))
        for chip in (dev/'hwmon').glob('hwmon*'):
            for temp in sorted(chip.glob('temp*_input')):
                label = text(temp.with_name(temp.name.replace('input','label')))
                if label.lower() in ('edge','junction','hotspot','gpu core','gpu',''):
                    add('gpu',prefix+(' hotspot' if label.lower() in ('junction','hotspot') else ' temperature'),
                        temperature(temp),' °C')
            power = number(chip/'power1_average')
            if power is not None and power<5000000000:
                add('gpu',prefix+' power',round(power/1e6,1),' W')
    disks = set()
    sources = {}
    for entry in text(PROC/'self/mountinfo',262144).splitlines():
        fields = entry.split()
        if len(fields)>9 and 'btrfs' in fields:
            sources[fields[4]] = fields[-2]
    for path,label in ((Path.home(),'Home'),(Path('/var'),'System data'),(Path('/'),'System')):
        try:
            if os.statvfs(path).f_flag & os.ST_RDONLY:
                continue
            space = shutil.disk_usage(path)
            source = next((sources[str(p)] for p in (path,*path.parents) if str(p) in sources),None)
            key = (source or os.stat(path).st_dev,space.total)
            if key not in disks:
                size('storage',label,space.used,space.total)
                add('storage',label+' free',round(space.free/2**30,1),' GiB')
                disks.add(key)
        except OSError:
            pass
    uptime = text(PROC/'uptime').split()
    if uptime:
        hours,minutes = divmod(int(float(uptime[0]))//60,60)
        add('uptime','Uptime',f'{hours} h {minutes} min')
    return rows,ticks


def steam_roots():
    return [p.resolve() for p in (Path.home()/'.steam/steam',
        Path.home()/'.local/share/Steam',Path.home()/'.var/app/com.valvesoftware.Steam/data/Steam') if p.is_dir()]


def games(app_ids=None):
    libraries = set(steam_roots())
    for root in list(libraries):
        for name in re.findall(r'"path"\s+"(/[^"\n]+)"',text(root/'steamapps/libraryfolders.vdf',262144)):
            libraries.add(Path(name))
    for root in sorted(libraries)[:32]:
        directory = root/'steamapps'
        manifests = (directory.glob('appmanifest_*.acf') if app_ids is None else
                     (directory/('appmanifest_'+key+'.acf') for key in app_ids))
        for manifest in manifests:
            data = dict(re.findall(r'"(appid|name|installdir|StateFlags)"\s+"([^"\n]+)"',text(manifest,32768)))
            app = data.get('appid','')
            folder = data.get('installdir','')
            name = data.get('name','')
            if (not re.fullmatch('[1-9][0-9]{0,9}',app) or manifest.name!='appmanifest_'+app+'.acf'
                    or not folder or '/' in folder or folder in ('.','..') or not name
                    or name.startswith(('Proton ','Steam Linux Runtime','Steamworks Common','Steamworks SDK'))
                    or not data.get('StateFlags','').isdigit() or not int(data['StateFlags'])&4):
                continue
            directory = root/'steamapps/common'/folder
            if directory.is_dir():
                yield app,name[:128],directory.resolve()


def tracked():
    # Steam logs add/remove records across native and container launches.
    processes = {}
    for root in set(steam_roots()):
        log = root/'logs/gameprocess_log.txt'
        if log.is_symlink() or not log.is_file():
            continue
        try:
            with log.open('rb') as src:
                src.seek(max(0,os.fstat(src.fileno()).st_size-131072))
                tail = src.read(131072).decode(errors='replace')
        except OSError:
            continue
        for app,op,pid in re.findall(r'AppID (\d{1,10}) (adding|no longer tracking) PID (\d{1,8})\b',tail):
            group = processes.setdefault(app,set())
            if op=='adding':
                group.add(pid)
            else:
                group.discard(pid)
    for scope in (SYS/'fs/cgroup/user.slice'/('user-'+str(os.getuid())+'.slice')).glob('user@*.service/app.slice/*steam*app*scope'):
        found = re.search(r'app(?:id)?[-_]?(\d+)',scope.name,re.I)
        if not found:
            continue
        processes.setdefault(found[1],set()).update(text(scope/'cgroup.procs',8192).split()[:128])
    return processes


def artwork(app):
    for root in set(steam_roots()):
        cache = root/'appcache/librarycache'
        for path in (cache/(app+'_header.jpg'),cache/app/'header.jpg'):
            try:
                if path.is_file() and path.resolve()==path and path.stat().st_size<=100000:
                    with path.open('rb') as src:
                        raw = src.read(100001)
                    if len(raw)<=100000 and raw.startswith(b'\xff\xd8\xff') and raw.endswith(b'\xff\xd9'):
                        return 'data:image/jpeg;base64,'+base64.b64encode(raw).decode()
            except OSError:
                continue
    return ''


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


def playing():
    matches = {}
    live = {app:pids for app,pids in tracked().items() if any((PROC/pid).exists() for pid in pids)}
    if not live:
        return None
    library = {key:(name,folder) for key,name,folder in games(live)}
    for app,pids in live.items():
        if app not in library:
            continue
        name,folder = library[app]
        for pid in sorted(pids)[:128]:
            try:
                process = PROC/pid
                exe = (process/'exe').resolve(strict=True)
                if process.stat().st_uid!=os.getuid():
                    continue
                env = text(process/'environ',65536).split('\0')
                if 'SteamAppId='+app not in env:
                    continue
                binary = _game_binary(process,exe,folder)
                if not binary or re.search('helper|launcher|crash|server|updater|unins|setup|anticheat',binary,re.I):
                    continue
                start = int(text(process/'stat',2048).rsplit(')',1)[1].split()[19])/os.sysconf('SC_CLK_TCK')
                matches[app] = dict(id=app,name=name,minutes=max(matches.get(app,{}).get('minutes',0),int((time.clock_gettime(time.CLOCK_BOOTTIME)-start)/60)))
            except (OSError,ValueError,IndexError):
                continue
    if len(matches)>1:
        return {'ambiguous':True}
    game = next(iter(matches.values()),None)
    if game:
        game['art'] = artwork(game['id'])
    return game


def sample(metrics=True,game=False):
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
        if game and now-data.get('checked',-15)>=3.9:
            data.update(game=playing(),checked=now)
            changed = True
        if changed:
            lock.seek(0)
            json.dump(data,lock)
            lock.truncate()
        return {'rows':data.get('rows',[]) if metrics else [],'game':data.get('game') if game else None}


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


def applications():
    from gi.repository import Gio
    seen = set()
    steam = {app:(name,[]) for app,name,_ in games()}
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
            # Keep old desktop-entry hashes resolvable even after deduplication.
            steam.setdefault(app,(name[:128],[]))[1].append(key)
            continue
        if identifier.startswith('steam_app_'):
            continue
        yield dict(id=key,name=name[:128],kind='App'),item
    for app,(name,legacy) in steam.items():
        yield dict(id='steam-'+app,name=name,kind='Game',legacyIds=legacy),app


def launch(target):
    import remote_streaming
    from gi.repository import Gio
    mode = remote_streaming.session_kind()
    for row,item in applications():
        if target!=row['id'] and target not in row.get('legacyIds',[]):
            continue
        if row['kind']=='Game' and mode in ('game','wayland','x11'):
            return Gio.AppInfo.launch_default_for_uri('steam://rungameid/'+item,None)
        if row['kind']=='App' and mode in ('wayland','x11'):
            # Launch through the desktop user's service manager. Remote's
            # PrivateTmp, NoNewPrivileges and resource limits must not be inherited.
            filename = item.get_filename()
            if not filename or not Path(filename).is_file():
                raise ValueError('The desktop entry is no longer available.')
            result = subprocess.run(['systemd-run','--user','--quiet','--collect',
                '--property=Type=exec','--property=ExitType=cgroup',
                '/usr/bin/gio','launch',filename],capture_output=True,timeout=8)
            if result.returncode:
                raise ValueError('The desktop could not start the application.')
            return True
        raise ValueError('This app requires an active desktop session.')
    raise ValueError('The selected application is no longer available.')
