"""Private per-pairing Web Push state and demand-driven delivery."""
import base64
import http.client
import ipaddress
import json
from pathlib import Path
import re
import secrets
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit

import bcm_log
import remote_access as access
import desktop_tools
import steam_bridge

CATEGORIES = ('steam','battery','files','timer','startup','session','warnings')
PROVIDERS = {'fcm.googleapis.com':('/fcm/send/','/wp/'),
             'updates.push.services.mozilla.com':('/wpush/v2/','/wpush/v1/'),
             'web.push.apple.com':('/',)}
KEY = 'remote-push-key.json'


def available():
    import host_dependencies
    return host_dependencies.dependency_available('python3-cryptography')


def encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def decode(value, length):
    if not isinstance(value,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,128}',value):
        raise ValueError
    data = base64.urlsafe_b64decode(value+'='*(-len(value)%4))
    if len(data)!=length or encode(data)!=value:
        raise ValueError
    return data


def endpoint(value):
    if not isinstance(value,str) or len(value)>2048 or not re.fullmatch(
            r'https://[a-z0-9.-]+/[A-Za-z0-9_:/=-]{16,}',value):
        raise ValueError
    url = urlsplit(value)
    if not url.path.startswith(PROVIDERS.get(url.hostname,())):
        raise ValueError
    return url


def validate(sub):
    from cryptography.hazmat.primitives.asymmetric import ec
    if not isinstance(sub,dict) or not isinstance(sub.get('keys'),dict):
        raise ValueError
    endpoint(sub.get('endpoint'))
    keys = sub['keys']
    decode(keys.get('auth'),16)
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),decode(keys.get('p256dh'),65))
    return dict(endpoint=sub['endpoint'],keys=dict(auth=keys['auth'],p256dh=keys['p256dh']))


def public(key):
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return key.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)


def signing_key(create=False):
    from cryptography.hazmat.primitives.asymmetric import ec
    path = access.ROOT / KEY
    record = access.read(path,{})
    if not record and create:
        key = ec.generate_private_key(ec.SECP256R1())
        access.write(path,{'key':encode(key.private_numbers().private_value.to_bytes(32,'big'))})
        return key
    return ec.derive_private_key(int.from_bytes(decode(record.get('key'),32),'big'),ec.SECP256R1())


def payload(sub, message, contact):
    """RFC 8291 single record and RFC 8292 ES256 authorization using PyCA."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    url = endpoint(sub['endpoint'])
    key = signing_key()
    def part(value):
        return encode(json.dumps(value,separators=(',',':')).encode())
    claims = dict(aud='https://'+url.hostname,exp=int(time.time())+3600,sub=contact+'/')
    jwt = part(dict(typ='JWT',alg='ES256'))+'.'+part(claims)
    signature = key.sign(jwt.encode(),ec.ECDSA(hashes.SHA256()))
    raw = b''.join(n.to_bytes(32,'big') for n in utils.decode_dss_signature(signature))
    authorization = 'vapid t='+jwt+'.'+encode(raw)+', k='+encode(public(key))
    sender = ec.generate_private_key(ec.SECP256R1())
    receiver = decode(sub['keys']['p256dh'],65)
    point = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),receiver)
    shared = sender.exchange(ec.ECDH(),point)
    info = b'WebPush: info\0'+receiver+public(sender)
    ikm = HKDF(hashes.SHA256(),32,decode(sub['keys']['auth'],16),info).derive(shared)
    salt = secrets.token_bytes(16)
    def derive(length,label):
        return HKDF(hashes.SHA256(),length,salt,b'Content-Encoding: '+label+b'\0').derive(ikm)
    content = json.dumps(message,ensure_ascii=False).encode()+b'\x02'
    if len(content)>3900:
        raise ValueError
    record = AESGCM(derive(16,b'aes128gcm')).encrypt(derive(12,b'nonce'),content,None)
    return salt+(4096).to_bytes(4,'big')+bytes([65])+public(sender)+record,authorization


def deliver(sub, message, contact):
    url = endpoint(sub['endpoint'])
    category = message.get('category')
    ttl = '60' if category=='timer' else '300' if category in ('battery','session') else '900'
    body,token = payload(sub,message,contact)
    # Pin a public address while retaining the provider name for SNI and verification.
    connection = http.client.HTTPSConnection(url.hostname,timeout=6,context=ssl.create_default_context())
    def connect(address,timeout,*args):
        deadline = time.monotonic()+timeout
        for family,kind,proto,_,addr in socket.getaddrinfo(url.hostname,443,type=socket.SOCK_STREAM):
            ip = ipaddress.ip_address(addr[0])
            if ip.is_global and not ip.is_multicast and not ip.is_reserved:
                sock = socket.socket(family,kind,proto)
                try:
                    sock.settimeout(max(0.1,deadline-time.monotonic()))
                    sock.connect(addr)
                    return sock
                except OSError:
                    sock.close()
                    if time.monotonic()>=deadline:
                        raise
        raise ValueError
    connection._create_connection = connect
    try:
        connection.request('POST',url.path,body,{'Authorization':token,'TTL':ttl,
                           'Urgency':'high' if category in ('timer','test') else 'normal',
                           'Content-Encoding':'aes128gcm','Content-Type':'application/octet-stream'})
        response = connection.getresponse()
        return response.status
    finally:
        connection.close()


def boot():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def categories(scopes):
    return [c for c in CATEGORIES if
            (c in ('startup','session') or c=='battery' and {'configuration','control'}.intersection(scopes)
             or c=='steam' and 'steam-view' in scopes
             or c=='files' and 'file-transfer' in scopes or c=='timer' and 'control' in scopes
             or c=='warnings' and 'configuration' in scopes)]


def manage(device, data, origin):
    op = data.get('op','status')
    with access.pairing_lock():
        devices = access.devices()
        row = devices.get(device)
        if not row or row.get('realm','https')!='https':
            raise PermissionError
        allowed = categories(row['scopes'])
        old = row.get('push',{})
        if old and old['origin']!=origin and op!='status':
            raise PermissionError
        if op=='prepare' and not available():
            row['pushRequested'] = True
            access.write(access.DEVICES,devices)
            return {'required':True,'requested':True}
        if op=='status' and not available():
            return {'required':True,'requested':bool(row.get('pushRequested') or old)}
        if op=='remove':
            row.pop('pushRequested',None)
            row.pop('push',None)
            access.write(access.DEVICES,devices)
        elif op=='save':
            sub = validate(data.get('subscription'))
            selected = data.get('categories')
            level = data.get('threshold')
            if (not isinstance(selected,list) or any(c not in allowed for c in selected)
                    or type(level) is not int or not 1<=level<=50):
                raise ValueError
            signing_key()
            if any(k!=device and d.get('push',{}).get('sub',{}).get('endpoint')==sub['endpoint']
                   for k,d in devices.items()):
                raise ValueError
            row.pop('pushRequested',None)
            row['push'] = dict(origin=origin,sub=sub,categories=sorted(set(selected)),threshold=level,
                               since=old.get('since',time.time()),state=old.get('state',{'boot':boot()}),
                               **{key:old[key] for key in ('lastDelivery','retryAfter') if key in old and old.get('sub')==sub})
            if 'steam' in selected and 'steam' not in old.get('categories',[]):
                row['push']['state']['steamSince'] = time.time()
            access.write(access.DEVICES,devices)
        elif op not in ('status','test'):
            raise ValueError
        current = row.get('push',{})
        if op=='test' and not current:
            raise ValueError
        key = encode(public(signing_key(True))) if op!='remove' else ''
    if op=='test':
        code = send(device,current,('test','Test notification','settings','test'))
        if not 200<=code<300:
            raise ValueError
    return dict(publicKey=key,allowed=allowed,subscribed=bool(current),
                endpointHash=access.digest(current['sub']['endpoint']) if current else '',
                categories=current.get('categories',allowed),threshold=current.get('threshold',15),
                lastDelivery=current.get('lastDelivery'))


def send(device, subscription, event):
    category,body,page,tag = event
    row = access.devices().get(device,{})
    active = row.get('push')
    if not active or active['sub']!=subscription['sub'] or category!='test' and (
            category not in active['categories'] or category not in categories(row['scopes'])):
        return 410
    if active.get('retryAfter',0)>time.time():
        return 429
    try:
        code = deliver(active['sub'],dict(body=body,page=page,tag=access.digest(tag)[:24],
                                          category=category),active['origin'])
    except (http.client.HTTPException,OSError,ValueError):
        code = 0  # The provider may have accepted the request. Avoid duplicate alerts.
    with access.pairing_lock():
        devices = access.devices()
        row = devices.get(device,{})
        if row.get('push',{}).get('sub')==active['sub']:
            if code in (404,410):
                row.pop('push')
            else:
                row['push']['lastDelivery'] = {'time':int(time.time()),'code':code}
                if code==429:
                    row['push']['retryAfter'] = time.time()+300
            access.write(access.DEVICES,devices)
    return code


def events(device, push, enabled, now, facts):
    state = push['state']
    previous = state.get('boot')
    state['boot'] = facts['boot']
    steam = facts.get('steam',{})
    if 'steam' in enabled and 'epoch' in steam:
        seen = state.setdefault('steamSeen',[])
        for key,created,title,queue in steam.get('notices',[]):
            if key in seen or created<max(push['since'],state.get('steamSince',0),now-180):
                continue
            seen.append(key)
            body = title+(' downloaded. Steam queue complete.' if queue else ' downloaded.')
            yield 'steam',body,'steam-library',key
        state['steamSeen'] = seen[-32:]
        wizard = steam.get('awaiting')
        if wizard:
            game = wizard.get('id')
            if game and state.get('steamLicense')!=game:
                state['steamLicense'] = game
                yield 'steam',str(wizard.get('name') or 'Steam installation')[:120]+' needs license acceptance in Steam.','steam-library','license'+str(game)
        elif steam.get('downloads') is not None and steam.get('status')=='Connected':
            state.pop('steamLicense',None)
    if 'startup' in enabled and previous and previous!=state['boot']:
        yield 'startup','The PC started and Remote is available.','dashboard','startup'
    if 'session' in enabled and facts.get('session'):
        old = state.get('session')
        state['session'] = facts['session']
        if previous==state['boot'] and old and old!=facts['session']:
            yield 'session','Switched to '+facts['session']+'.','dashboard','session'
    if 'battery' in enabled and 'batteries' in facts:
        low = set(state.get('low',[]))
        for row in facts['batteries']:
            capacity = row.get('capacity')
            if (not row.get('deviceId') or type(capacity) is not int or not 0<=capacity<=100
                    or row.get('connected') is False or row.get('receiver') or row.get('stale')):
                continue
            key = access.digest(ascii(row['deviceId']))
            if capacity>push['threshold'] or row['status'] in ('Charging','Full'):
                low.discard(key)
            elif key not in low:
                low.add(key)
                yield 'battery',row['deviceName'][:64]+' · '+str(capacity)+'% battery','controllers','low'+key
        state['low'] = sorted(low)[:64]
    if 'timer' in enabled and not facts.get('timerUnknown'):
        deadline = facts.get('deadline')
        old = state.get('deadline')
        identity = facts.get('timerId',deadline) if deadline else None
        changed = identity!=state.get('timerId',old)
        state['deadline'] = deadline
        state['timerId'] = identity
        if changed:
            state['warned'] = False
            if old and old>now and not deadline:
                yield 'timer','Power Timer is no longer scheduled.','actions/power','timer'
            elif deadline and deadline-now>65:
                yield 'timer','Power Timer scheduled.','actions/power','timer'
        if deadline and 0<deadline-now<=65 and not state.get('warned'):
            state['warned'] = True
            yield 'timer','Power Timer · less than two minutes remaining.','actions/power','timer'
    if 'warnings' in enabled:
        if facts.get('warning') and not state.get('warning'):
            yield 'warnings','A Remote connection failed. Check Connections in Manager.','settings','warning'
        state['warning'] = bool(facts.get('warning'))
    if 'files' in enabled:
        seen = state.get('files',[])
        for row in facts.get('files',[]):
            if row['device']!=device or row['updated']<max(push['since'],now-180):
                continue
            key = row['id']+row['state']
            if key in seen:
                continue
            if row['state']=='failed':
                body = 'File transfer failed.'
            elif row['state']=='ready' and row['direction']=='sent':
                body = 'A file is ready to save.'
            elif row['state']=='completed' and row['direction']=='received':
                body = 'The PC received your file.'
            else:
                continue
            seen.append(key)
            yield 'files',body,'file-transfer',key
        state['files'] = seen[-300:]


class Notifications:
    """Driven by the existing listener loop and configuration cursor. No idle worker."""
    def __init__(self):
        self.stamp = self.cursor = self.worker = None
        self.active = False
        self.closed = threading.Event()
        self.next_check = self.last = 0
        self.desktop = {}
        self.session_check = 0
        self.retry = {}
        self.limits = {}

    def tick(self, runtime):
        if self.worker and self.worker.is_alive():
            return
        def modified(path):
            return path.stat().st_mtime_ns if path.is_file() else 0
        stamp = modified(access.DEVICES),modified(access.ROOT/desktop_tools.FILE)
        if not any(stamp):
            self.active = False
            return
        now = time.monotonic()
        changes = runtime.application.changes
        cursor = changes.cursor if changes else None
        if stamp==self.stamp and (not self.active or now-self.last<5 or
                                 cursor==self.cursor and now<self.next_check):
            return
        self.stamp,self.cursor,self.last = stamp,cursor,now
        self.next_check = now+(10 if self.retry else 30)
        self.desktop = desktop_tools.settings()
        self.active = (self.desktop['notify'] and self.desktop['categories'] or
                       any(d.get('push',{}).get('categories') for d in access.devices().values()) and available())
        if self.active:
            origins = {s.config['endpoint'] for k,s in runtime.listeners.items() if k!='http'}
            self.worker = threading.Thread(target=self.process,daemon=True,name='Remote notifications',
                args=(origins, bool(runtime.errors),runtime.application.transfers))
            self.worker.start()

    def process(self, origins, warning, transfers):
        try:
            self.collect(origins,warning,transfers)
        except Exception as error:
            # Never include endpoint URLs or subscription data. The log keeps only the type.
            bcm_log.record('remote','notifications-failed',error)
            self.next_check = time.monotonic()+30

    def collect(self, origins, warning, transfers):
        import manager_components
        import manager_core as core
        import manager_wake
        import remote_streaming
        import wake_on_controller
        now = time.time()
        jobs = {}
        for device,row in access.devices().items():
            push = row.get('push')
            if push and push['origin'] in origins:
                enabled = set(push['categories']).intersection(categories(row['scopes']))
                if enabled:
                    jobs[device] = (push,enabled)
        self.limits = {k:v for k,v in self.limits.items() if k in jobs}
        needed = set().union(*(enabled for _,enabled in jobs.values()))
        native = set(self.desktop.get('categories',[])) if self.desktop.get('notify') else set()
        needed.update(native)
        if not needed:
            return
        installed = {'bcm-remote':access.addon_installed(),'power':core.has_scripts(core.BIN,'power')}
        if not manager_components.component_enabled('bcm-remote',installed):
            return
        facts = dict(boot=boot(),warning=warning)
        if 'steam' in needed:
            try:
                facts['steam'] = steam_bridge.request()
            except ValueError:
                pass  # An unavailable worker provides no evidence of completion.
        if 'session' in needed and now>=self.session_check:
            self.session_check = now+30
            facts['session'] = {'game':'Game Mode','wayland':'Desktop Mode','x11':'Desktop Mode'}.get(
                remote_streaming.session_kind())
        if 'files' in needed and manager_components.component_enabled('file-transfer',installed):
            facts['files'] = transfers.rows()
        if 'battery' in needed and manager_components.component_enabled('controller-input',installed):
            facts['batteries'] = wake_on_controller.controller_status(home=core.HOME)['batteries']
        if 'timer' in needed and manager_components.component_enabled('power',installed) and manager_wake._sleep_timer_path().exists():
            timer = manager_wake.sleep_timer_status()
            facts['timerUnknown'] = timer.get('unknown',False)
            facts['deadline'] = timer['deadline']
            facts['timerId'] = timer.get('timerId',timer['deadline'])
            if facts['deadline']:
                self.next_check = min(self.next_check,time.monotonic()+max(5,facts['deadline']-now-60))
        if native:
            self.deliver_desktop(native,facts,now)
        pending,self.retry = self.retry,{}
        for device,(push,enabled) in jobs.items():
            previous = json.dumps(push['state'])
            notices = list(events(device,push,enabled,now,facts))
            if previous!=json.dumps(push['state']):
                with access.pairing_lock():
                    devices = access.devices()
                    current = devices.get(device,{}).get('push')
                    if not current or current['sub']!=push['sub']:
                        continue
                    current['state'] = push['state']
                    access.write(access.DEVICES,devices)
            recent = self.limits[device] = [t for t in self.limits.get(device,[]) if now-t<300]
            retry = pending.get(device)
            if retry and retry[0]==push['since'] and now-retry[1]<120 and retry[2][0] in enabled:
                notices.append(retry[2])
            for event in notices[:max(0,8-len(recent))]:
                if self.closed.is_set():
                    return
                recent.append(now)
                try:
                    code = send(device,push,event)
                except (http.client.HTTPException,OSError,ValueError):
                    continue  # Delivery is uncertain. Avoid duplicate alerts.
                if code in (502,503,504) and not retry and event[0] not in ('timer','battery'):
                    self.retry[device] = (push['since'],now,event)
                    self.next_check = min(self.next_check,time.monotonic()+10)
                if code in (404,410,429):
                    break

    def deliver_desktop(self,enabled,facts,now):
        path = access.ROOT/'desktop-notification-state.json'
        devices = access.devices()
        state = access.read(path,{'since':now,'state':{},'paired':list(devices)})
        previous = json.dumps(state)
        alerts = []
        if 'pair' in enabled:
            alerts.extend(('New pairing · '+row['name'],'remote-paired') for key,row in devices.items() if key not in state['paired'])
        state['paired'] = list(devices)
        state['threshold'] = 15
        destinations = {'steam':'steam-library','battery':'controller-devices','warnings':'remote-connections','timer':'steam'}
        alerts.extend((body,destinations.get(kind,'overview')) for kind,body,_,_ in events('',state,enabled-{'files'},now,facts))
        if 'files' in enabled:
            seen = state.setdefault('files',[])
            for row in facts.get('files',[]):
                key = row['id']+row['state']
                if key in seen or row['updated']<max(state['since'],now-180):
                    continue
                device = devices.get(row['device'],{}).get('name','Remote')
                if row['state']=='completed' and row['direction']=='received':
                    alerts.append(('Received from '+device+' · '+row['name'],'clipboard'))
                elif row['state']=='failed':
                    alerts.append(('Transfer failed · '+device,'clipboard'))
                else:
                    continue
                seen.append(key)
            state['files'] = seen[-300:]
        if json.dumps(state)!=previous:
            access.write(path,state)
        for notice,page in alerts[:4]:
            desktop_tools.notify(notice,page)
