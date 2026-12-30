"""On-demand Linux hardware telemetry."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil

METRICS = ('cpu','gpu','memory','storage','uptime')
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


def hardware(previous, PROC, SYS):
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
