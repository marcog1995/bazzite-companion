"""Exercise a same-origin PWA upgrade in one isolated WebKitGTK profile."""
from collections import Counter
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from zipfile import ZipFile

from webkit_smoke import Gio, GLib, Gtk, WebKit, wait_for

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'sources')]
from remote.build import VERSION, site_files
from release_manager import REMOTE_ASSETS
from remote_access import authorize, digest
from remote_streaming import virtual_dimensions
import remote_access

# A release ending in .0 also needs a distinct, older worker.
def previous_fixture_version(version):
    base, _, revision = version.removesuffix('-experimental').partition('-experimental.')
    if revision and int(revision) > 1:
        return f'{base}-experimental.{int(revision)-1}'
    major, minor, patch = map(int, base.split('.'))
    if patch:
        return f'{major}.{minor}.{patch-1}'
    if minor:
        return f'{major}.{minor-1}.0'
    return f'{major-1}.0.0'


PREVIOUS = previous_fixture_version(VERSION)


class Fixture:
    def __init__(self, bundle):
        self.bundle = bundle
        self.manager = PREVIOUS
        self.counts = Counter()
        self.stopping = threading.Event()
        self.stopped = threading.Event()
        self.replacing = threading.Event()
        self.replaced = threading.Event()
        self.offline = False
        self.media = None
        self.input_enabled = True
        self.input_cursor = None
        self.input_changed = threading.Event()
        self.recovery = 'clear'
        self.session = 'wayland'
        self.capture_issue = ''
        self.virtual_realign = True
        self.stream_starts = []
        self.device = '1'*32
        self.token = 'a'*43
        self.keyboard_edits = []
        self.clipboard_requests = []
        self.layout_requests = []
        self.sync_order = []
        self.reject_sync = False
        self.config = None
        self.revision = 'pad'
        self.scopes = ['control','streaming','clipboard']
        self.record = {self.device:{'name':'Fixture browser','digest':digest(self.token),
                                    'scopes':self.scopes,'realm':'https'}}

    def publish(self, bundle):
        self.bundle = bundle
        self.manager = VERSION

    def handler(self):
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def reply(self, body, mime='application/json', code=200):
                if isinstance(body, dict):
                    body = json.dumps(body).encode()
                self.send_response(code)
                self.send_header('Content-Type', mime)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if fixture.offline:
                    return self.reply({'error':'Fixture host unavailable'}, code=503)
                path = urlsplit(self.path).path.removeprefix('/') or 'index.html'
                fixture.counts[path] += 1
                if path in fixture.bundle and path in REMOTE_ASSETS:
                    return self.reply(fixture.bundle[path], REMOTE_ASSETS[path])
                if path == 'bcm-streaming/stream.html':
                    return self.reply(b'<title>Viewer fixture</title><div id="modal-parent"></div><div id="root"><video class="video-stream"></video><div id="input" tabindex="0"></div></div>', 'text/html')
                self.api(path)

            def do_POST(self):
                path = self.path.removeprefix('/')
                fixture.counts[path] += 1
                raw = self.rfile.read(int(self.headers['Content-Length']))
                if path.startswith('bcm/v1/file-upload?'):
                    return self.api('bcm/v1/file-upload',raw)
                self.api(path, json.loads(raw))

            def api(self, path, body=None):
                try:
                    authorize(self.headers.get('Authorization',''))
                except PermissionError:
                    return self.reply({'error':'Denied'}, code=401)
                if path == 'bcm/v1/changes' and fixture.input_cursor is not None:
                    if f'since={fixture.input_cursor}' in self.path:
                        fixture.input_changed.wait(3)
                        fixture.input_changed.clear()
                    return self.reply({'protocol':1,'cursor':str(fixture.input_cursor)})
                if path == 'bcm/v1/changes' and fixture.media is not None:
                    if 'media=0' not in self.path:
                        fixture.media_event.wait(3)
                        fixture.media_event.clear()
                    try:
                        return self.reply({'protocol':1,'cursor':'55','media':fixture.media})
                    except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
                        return  # Navigation cancelled the previous long poll.
                if path == 'bcm/v1/media':
                    if body['action'] in ('SystemVolume','SystemMute'):
                        assert 'id' not in body
                        output = fixture.media['systemVolume']
                        if body['action']=='SystemMute':
                            output['muted'] = not output['muted']
                        else:
                            output['volume'] = body['value']
                        fixture.media['revision']=str(int(fixture.media['revision'])+1)
                        fixture.media_event.set()
                        return self.reply({'ok':True,'revision':fixture.media['revision']})
                    assert body['action']=='Pause' and body['id']=='test'
                    fixture.media['players'][0].update(status='Paused',actions=['Play'])
                    fixture.media['revision']='2'
                    fixture.media_event.set()
                    return self.reply({'ok':True})
                if path == 'bcm/v1/file-upload' and body==b'quick' and 'file-transfer' in fixture.scopes:
                    return self.reply({'state':'completed','name':'quick.txt'})
                if path == 'bcm/v1/pc-status' and 'steam-view' in fixture.scopes:
                    if body.get('op')=='quitGame':
                        raise AssertionError('Unexpected Steam quit route')
                    return self.reply({'rows':[], 'game':{'id':'42','name':'Puzzle','minutes':1},
                                       'items':[dict(id=i,name='Puzzle '+str(i)) for i in range(1,51)],
                                       'downloads':[], 'status':'Connected'})
                if path == 'bcm/v1/action' and 'steam-view' in fixture.scopes:
                    fixture.last_action=body
                    return self.reply({'message':'Action started.'})
                if path == 'bcm/v1/automation' and body.get('op') in ('list','apps'):
                    return self.reply({'items':[], 'apps':[], 'running':[]})
                if path == 'bcm/v1/files':
                    return self.reply({'files':[{'id':'a'*32,'name':'Download.txt','size':128,'created':1700000000}]})
                if path == 'bcm/v1/status':
                    return self.reply({'protocol':1,'manager':fixture.manager,'streaming':'streaming' in fixture.scopes,
                                       'components':{'remote-input':True,'clipboard':True,'audio':True},'revision':fixture.revision,
                                       'componentEnabled':{'remote-input':fixture.input_enabled},
                                       'fileTransfer':'file-transfer' in fixture.scopes,
                                       'gamepadReady':fixture.input_enabled,'remoteInputReady':fixture.input_enabled,
                                       'scopes':fixture.scopes,'session':fixture.session,'mode':'https',
                                       'catalog':{'groups':[{'id':'audio','title':'Audio','entries':[
                                           {'id':'vol','name':'Volume up','component':'audio'}]}]} if fixture.media else None,
                                       'nowPlaying':fixture.media is not None,
                                       'cursor':'55' if fixture.media is not None else str(fixture.input_cursor) if fixture.input_cursor is not None else None,
                                       'displayRecovery':fixture.recovery})
                if path == 'bcm/v1/snapshot' and fixture.config is not None:
                    return self.reply({
                        'protocol':1,'manager':fixture.manager,'revision':fixture.revision,'catalogStamp':'fixture',
                        'scopes':fixture.scopes,'configuration':fixture.config,
                        'catalog':{'groups':[],'targets':[],'selectable':[]},
                        'defaults':{},'components':{'remote-streaming':True},
                        'componentEnabled':{'remote-streaming':True},
                        'controllers':{k:{'buttons':[]} for k in ('steam','dualsense','dualshock4','xbox')},
                        'glyphs':{},
                        'displays':[dict(name='DP-1',connected=True,enabled=True,primary=True,position='0,0',
                                         scale=1,orientation='normal',currentMode='1920x1080@60',
                                         modes=[{'value':'1920x1080@60'}],monitorKey='a'*64)],
                    })
                if path == 'bcm/v1/sync' and fixture.config is not None:
                    fixture.sync_order.append('sync')
                    if fixture.reject_sync:
                        return self.reply({'error':'Test sync rejection'}, code=422)
                    fixture.config = body['configuration']
                    fixture.revision = 'rev-' + str(len(fixture.sync_order))
                    return self.reply({
                        'protocol':1,'manager':fixture.manager,'revision':fixture.revision,'catalogStamp':'fixture',
                        'scopes':fixture.scopes,'configuration':fixture.config,
                        'catalog':{'groups':[],'targets':[],'selectable':[]},
                        'defaults':{},'components':{'remote-streaming':True},
                        'componentEnabled':{'remote-streaming':True},
                        'controllers':{k:{'buttons':[]} for k in ('steam','dualsense','dualshock4','xbox')},
                        'glyphs':{},'receipt':body.get('transaction',''),
                    })
                if path == 'bcm/v1/streaming-displays':
                    sp = (fixture.config or {}).get('streamingProfiles', {}) if fixture.config is not None else {}
                    layouts = {'adaptive':True,'virtual':True,'profiles':['Fixture'],'streamingProfiles':sp,
                               'physical':[dict(name='DP-1',enabled=True,primary=True,position='0,0',
                                                currentMode='1920x1080@60',monitorKey='a'*64)]} if fixture.session == 'wayland' else {
                        'adaptive':False,'profiles':[]}
                    return self.reply({'displays':[],'layouts':layouts,'session':fixture.session,
                                       'captureIssue':fixture.capture_issue,
                                       'displayRecovery':fixture.recovery,'recoveryPending':fixture.recovery!='clear'})
                if path == 'bcm/v1/streaming-recover':
                    return self.reply({'error':'Fixture could not verify the display layout'},code=422)
                if path == 'bcm/v1/streaming-keep-layout':
                    if body.get('confirmed') is not True:
                        return self.reply({'error':'Expected confirmation'},code=422)
                    fixture.recovery = 'clear'
                    return self.reply({'displayRecovery':'clear','recoveryPending':False})
                if path == 'bcm/v1/streaming-start':
                    if getattr(fixture,'reject_capture_once',False):
                        fixture.reject_capture_once=False
                        return self.reply({'error':'Temporary capture failure'},code=422)
                    fixture.stream_starts.append(body)
                    if body.get('virtualDisplay'):
                        fixture.virtual_requests.append(body)
                        w,h=virtual_dimensions(body['virtualResolution'],body['automaticResolution'],
                                               body['viewport'],body['orientation'])
                        fixture.virtual_sizes.append((w,h))
                        return self.reply({'path':'/bcm-streaming/stream.html?fixture=1','lease':'fixture',
                            'inputId':str(len(fixture.virtual_requests)),'negotiated':{'width':w,'height':h},
                            'textAvailable':True,'textMode':'wayland','virtualSize':[w,h],
                            'display':{'id':'Virtual-fixture','virtual':True,'mode':f'{w}x{h}@60','scale':body.get('virtualScale',100)/100}})
                    if body.get('replaceLease'):
                        fixture.request = body
                        fixture.replacing.set()
                        if not fixture.replaced.wait(8):
                            return self.reply({'error':'Replacement timed out'},code=503)
                    return self.reply({'path':'/bcm-streaming/stream.html?fixture=1','lease':'fixture','inputId':'fixture-input','textAvailable':True,'textMode':'wayland'})
                if path == 'bcm/v1/clipboard':
                    fixture.clipboard_requests.append(body)
                    if body.get('operation')=='copy-selection-read':
                        return self.reply({'text':'NEW CONTENT'})
                    if body.get('operation')=='insert-plain':
                        return self.reply({'message':'Text sent to the focused field.'})
                    return self.reply({'text':'OLD CONTENT'})
                if path == 'bcm/v1/streaming-text':
                    fixture.keyboard_edits.extend(body['edits'])
                    return self.reply({'ok':True})
                if path == 'bcm/v1/streaming-layout':
                    fixture.sync_order.append('streaming-layout')
                    fixture.layout_requests.append(body)
                    if (body.get('physicalMode') == 'custom' and not body.get('temporary')
                            and body.get('streamingProfile') and fixture.config is not None):
                        saved = fixture.config.get('streamingProfiles', {})
                        if body['streamingProfile'] not in saved:
                            return self.reply({'error':'Streaming profile unavailable. Synchronize before applying.'}, code=422)
                    return self.reply({'ok':True,'realign':False,'physicalMode':body.get('physicalMode','keep'),
                                       'streamingProfile':body.get('streamingProfile',''),
                                       'temporary':bool(body.get('temporary'))})
                if path == 'bcm/v1/streaming-refresh':
                    if getattr(fixture,'virtual_requests',None):
                        if len(fixture.virtual_requests)==1:
                            return self.reply({'active':True,'exclusive':True,'realign':fixture.virtual_realign}) if body.get('video') else self.reply({'active':True})
                        return self.reply({'active':True,'exclusive':True})
                    return self.reply({'active':True})
                if path == 'bcm/v1/streaming-stop':
                    fixture.stopping.set()
                    if fixture.stopped.wait(8):
                        return self.reply({'active':False,'recoveryPending':False})
                    return self.reply({'error':'Stop timed out'},code=503)
                return self.reply({'error':'Not found'},code=404)

        return Handler

    @contextmanager
    def server(self, directory):
        cert, key = directory/'fixture.crt', directory/'fixture.key'
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=localhost.localdomain','-addext','subjectAltName=DNS:localhost.localdomain',
                        '-out',str(cert),'-keyout',str(key)],check=True,capture_output=True)
        with ThreadingHTTPServer(('127.0.0.1',0), self.handler()) as server:
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert,key)
            server.socket = tls.wrap_socket(server.socket,server_side=True)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            session = WebKit.NetworkSession.new(str(directory/'data'),str(directory/'cache'))
            session.allow_tls_certificate_for_host(Gio.TlsCertificate.new_from_file(str(cert)),'localhost.localdomain')
            try:
                yield f'https://localhost.localdomain:{server.server_port}/', session
            finally:
                self.stopped.set()
                self.replaced.set()
                server.shutdown()


def exercise_secure_tools(web):
    # Simulate the OS permission and delivery provider. WebKit renders the actual settings.
    web.page('#settings','Settings')
    assert web.js("""
      const build=document.querySelector('meta[name=bcm-remote-build]').content;
      const {secureSettings}=await import('./notifications.js?b='+build);
      const box=document.querySelector('#secure-settings');
      window.requests132=[];
      window.requestPermissionCount=0;
      const notify={permission:'default',requestPermission:async()=>{
        requestPermissionCount++;return notify.permission='granted';
      }};
      Object.defineProperty(window,'Notification',{value:notify,configurable:true});
      window.PushManager ||= class {};
      ServiceWorkerRegistration.prototype.showNotification ||= ()=>{};
      let sub=null;
      navigator.serviceWorker.getRegistration=async()=>({active:true,pushManager:{
        getSubscription:async()=>sub,subscribe:async()=>sub={toJSON:()=>({}),unsubscribe:async()=>{sub=null;return true;}}
      }});
      const tools=async(pc,route,data)=>{
        requests132.push(data.op);
        if (route==='notifications') return {publicKey:'A'.repeat(87),allowed:['battery','startup'],
          categories:['startup'],threshold:15,subscribed:!!sub && data.op!=='remove'};
        return {enabled:true,items:[],endpoints:[location.origin],choices:[
          {name:'Volume up',id:'volume',group:'Audio',risk:false}]};
      };
      secureSettings(box,{id:'fixture',endpoint:location.origin,scopes:['configuration','control','integrations']},
        {connection:'Online',secureTools:true},{tools},()=>{});
      box.querySelector('details').open=true;
      window.toolButton=text=>[...box.querySelectorAll('button')].find(el=>el.textContent===text);
      return requestPermissionCount===0;
    """)=='true'
    wait_for(lambda:web.js("return !!toolButton('Enable notifications')")=='true')
    assert web.js("toolButton('Enable notifications').click();return requestPermissionCount===1")=='true'
    wait_for(lambda:web.js("return !!toolButton('Send test')")=='true')
    web.js("toolButton('Send test').click();return true")
    wait_for(lambda:web.js("return requests132.includes('test')")=='true')
    web.js("toolButton('Disable and unsubscribe').click();return true")
    wait_for(lambda:web.js("return requests132.includes('remove') && !!toolButton('Enable notifications')")=='true')
    web.js("document.querySelector('[data-tool=\"External Integrations\"]').open=true;return true")
    wait_for(lambda:web.js("return !!toolButton('Add integration')")=='true')
    assert web.js("""
        toolButton('Add integration').click();
        const panel=document.querySelector('[data-tool="External Integrations"]');
        return !panel.querySelector('input[type=checkbox]').checked && panel.scrollWidth<=panel.clientWidth+1;
    """)=='true'
    web.page('#dashboard','Dashboard')


class Browser:
    def __init__(self, session, url):
        self.view = WebKit.WebView(network_session=session)
        self.window = Gtk.Window(default_width=390, default_height=760)
        self.window.set_child(self.view)
        self.window.present()
        self.loads = 0
        self.view.connect('load-changed', self._load_changed)
        self.view.load_uri(url)

    def _load_changed(self, _view, event):
        if event == WebKit.LoadEvent.FINISHED:
            self.loads += 1

    def reload(self):
        before = self.loads
        self.view.reload()
        wait_for(lambda: self.loads > before)
        self.loaded()

    def js(self, script):
        result = []
        def complete(widget, reply):
            try:
                result.append(widget.call_async_javascript_function_finish(reply).to_string())
            except GLib.Error as error:
                result.append(error)
        self.view.call_async_javascript_function(script,-1,None,None,None,None,complete)
        wait_for(lambda: result)
        if isinstance(result[0],Exception):
            raise result[0]
        return result[0]

    def loaded(self):
        wait_for(lambda: self.js('return !!navigator.serviceWorker?.controller && document.querySelector("#view h1")?.textContent === "Dashboard"') == 'true')

    def version(self):
        return self.js('return document.querySelector(\'meta[name="bcm-remote-version"]\')?.content')

    def page(self, route, heading):
        self.js(f'location.hash={json.dumps(route)}; return true')
        wait_for(lambda: self.js('return document.querySelector("#view h1")?.textContent') == heading)



def exercise_pads(web,fixture):
    # A host without streaming permission. Retain the same authenticated PC.
    fixture.scopes = ['remote-input','configuration','clipboard']
    count = fixture.counts['bcm/v1/streaming-start']
    web.js("""
        const build = document.querySelector('meta[name="bcm-remote-build"]').content;
        const storage = await import('./storage.js?b='+build);
        const [pc] = await storage.pcs();
        const scopes = ['remote-input','configuration','clipboard'];
        await storage.putPC({...pc,scopes,draft:null,base:null,snapshot:{revision:'pad',scopes}});
        return true;
    """)
    web.reload()
    wait_for(lambda:web.js('''return !!document.querySelector('#navigation [href="#remote-input"]')''')=='true')
    web.js("""
        document.querySelector('.quick').closest('.card').querySelector('button').click();
        document.querySelector('[data-quick-choice="remote-input"] input').click();
        return true;
    """)
    for enabled in (False,True):
        fixture.input_enabled = enabled
        web.js("window.dispatchEvent(new Event('pageshow'));return true")
        wait_for(lambda:web.js("""return !!document.querySelector('[data-quick-choice="remote-input"]')""")==str(enabled).lower())
    assert web.js("""
        const active=document.querySelector('[data-quick-choice="remote-input"] input').checked;
        document.getElementById('quick-editor').close();
        return active;
    """)=='true'
    web.js("""
        // Isolate the fixture from controllers attached to the test PC.
        Object.defineProperty(navigator,'getGamepads',{configurable:true,value:()=>[]});
        window.padEvents=[];window.padConnections=0;
        window.haptics=[];
        Object.defineProperty(navigator,'vibrate',{configurable:true,value:ms=>haptics.push(ms)});
        window.WebSocket=class extends EventTarget {
          static OPEN=1;static CLOSING=2;
          constructor(url,protocols){
            super();padConnections++;this.protocol=protocols[0];window.padSocket=this;
            if(!url.endsWith('/remote-input-socket')) throw Error('Wrong transport');
            queueMicrotask(()=>{this.readyState=1;
              this.dispatchEvent(new Event('open'));
              this.dispatchEvent(new MessageEvent('message',{data:JSON.stringify({type:'ready',buttonHold:true})}));});
          }
          send(value){padEvents.push(JSON.parse(value))}
          close(){this.readyState=3}
        };
        return true;
    """)
    web.page('#launch/remote-input','Remote Input')
    assert web.js('return padConnections===0 && location.hash==="#remote-input"')=='true'
    web.page('#dashboard','Dashboard')
    web.page('#controllers','Shortcuts')
    assert web.js("return !document.querySelector('#open-virtual-pad')")=='true'
    for route,title,width,height,landscape in [('remote-input','Remote Input',390,760,False),('remote-input','Remote Input',844,390,True)]:
        web.window.set_default_size(width,height)
        wait_for(lambda:int(web.js('return innerWidth'))==width)
        web.page('#'+route,title)
        if not landscape:
            wait_for(lambda:web.js("return document.querySelector('#remote-input-status').textContent")=='Connected')
            assert web.js("return padConnections")=='1'
            for w,h in [(390,760),(320,568),(568,320),(844,280),(568,240),(390,760)]:
                web.window.set_default_size(w,h)
                wait_for(lambda:web.js(f"return innerWidth==={w} && innerHeight==={h}")=='true')
                web.js(f"""const root=document.documentElement;const cutout={str(h==240).lower()};
                    for(const [side,value] of [['left',44],['right',44],['bottom',21]]){{
                      if(cutout)root.style.setProperty('--streaming-safe-'+side,value+'px');
                      else root.style.removeProperty('--streaming-safe-'+side);
                    }}
                    window.dispatchEvent(new Event('resize'));return true""")
                assert web.js("""
                    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                    const page=document.querySelector('.remote-input-page'),pad=page.querySelector('#remote-touchpad');
                    const buttons=[...page.querySelectorAll('button')].filter(b=>b.getClientRects().length);
                    if(!buttons.every(b=>{const r=b.getBoundingClientRect();return r.left>=0&&r.top>=0&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1}))throw Error('Clipped primary control');
                    if(document.documentElement.scrollWidth>innerWidth||document.documentElement.scrollHeight>innerHeight)throw Error('Input page scrolls');
                    if(pad.offsetWidth<100||pad.offsetHeight<60)throw Error('Touchpad too small');
                    if(page.querySelector('#remote-input-keyboard-toggle').textContent!=='BC Keyboard'||page.querySelector('#remote-input-device-toggle').textContent!=='Device Keyboard')return false;
                    for(const kind of ['copy','paste']){
                      const before=pad.getBoundingClientRect();
                      page.querySelector('.remote-clipboard-tools [data-input-clipboard='+kind+']').click();
                      const menu=page.querySelector('.input-clipboard-menu[open]'),r=menu.getBoundingClientRect();
                      const safe=getComputedStyle(document.documentElement);
                      const edge=side=>parseFloat(safe.getPropertyValue('--input-safe-'+side))||0;
                      if(r.left<edge('left')||r.top<edge('top')||r.right>innerWidth-edge('right')||r.bottom>innerHeight-edge('bottom')||menu.querySelectorAll('button').length!==2)throw Error('Clipboard menu clipped');
                      if(!['left','top','width','height'].every(key=>pad.getBoundingClientRect()[key]===before[key]))throw Error('Clipboard menu shifted touchpad');
                      const {icon}=await import('./ui.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                      const [local,device]=menu.querySelectorAll('button');
                      if(local.textContent!==(kind==='copy'?'Copy':'Paste')||device.textContent!==(kind==='copy'?'Copy to Device':'Paste from Device')||
                         local.querySelector('svg').outerHTML!==icon(kind==='copy'?'copy':'clipboard').outerHTML||device.querySelector('svg').outerHTML!==icon(kind+'-device').outerHTML)
                        throw Error('Clipboard labels or icons changed');
                      menu.querySelector('button').click();
                      if(menu.open)throw Error('Clipboard menu remained open');
                    }
                    return padEvents.some(e=>e.type==='key'&&e.keys.join(',')==='LEFTCTRL,C')&&padEvents.some(e=>e.type==='key'&&e.keys.join(',')==='LEFTCTRL,V');
                """)=='true'
            assert web.js("""
                window.deviceClipboard='local text';
                Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
                  write:async items=>{deviceClipboard=await (await items[0].getType('text/plain')).text();},
                  writeText:async text=>{deviceClipboard=text;},readText:async()=>deviceClipboard}});
                document.querySelector('.remote-clipboard-tools [data-input-clipboard=copy]').click();
                document.querySelector('.input-clipboard-menu[open] button:last-child').click();return true;
            """)=='true'
            wait_for(lambda:web.js("return deviceClipboard==='NEW CONTENT'")=='true')
            assert fixture.clipboard_requests[-1]['operation']=='copy-selection-read'
            web.js("""deviceClipboard='device paste';
                document.querySelector('.remote-clipboard-tools [data-input-clipboard=paste]').click();
                document.querySelector('.input-clipboard-menu[open] button:last-child').click();return true""")
            wait_for(lambda:fixture.clipboard_requests[-1].get('operation')=='insert-plain')
            assert fixture.clipboard_requests[-1]['text']=='device paste'
            web.js("""navigator.clipboard.readText=async()=>{throw Error('Denied')};
                document.querySelector('.remote-clipboard-tools [data-input-clipboard=paste]').click();
                document.querySelector('.input-clipboard-menu[open] button:last-child').click();return true""")
            wait_for(lambda:web.js("return !!document.querySelector('.streaming-clipboard-dialog[open]')")=='true')
            web.js("document.querySelector('.streaming-clipboard-dialog button:last-child').click();delete navigator.clipboard;return true")
            assert web.js("""
                const open=document.querySelector('#open-virtual-pad');
                const edit=document.querySelector('#edit-pad-layout');
                const rect=edit.getBoundingClientRect(), left=open.getBoundingClientRect();
                if (rect.left<left.right || Math.abs(rect.top-left.top)>1 || rect.right>innerWidth) return false;
                const count=padEvents.length;
                edit.click();
                const editor=document.querySelector('.pad-editor');
                const key=editor.querySelector('.pad-k0');
                key.dispatchEvent(new PointerEvent('pointerdown',{button:0,pointerId:22}));
                key.dispatchEvent(new PointerEvent('pointerup',{button:0,pointerId:22}));
                window.dispatchEvent(new Event('pageshow'));
                await new Promise(resolve=>setTimeout(resolve,300));
                editor.querySelector('.pad-head button').click();
                return padEvents.length===count && padConnections===1 &&
                  document.querySelector('#remote-input-status').textContent==='Connected';
            """)=='true'
            wait_for(lambda:web.js("return !history.state?.virtualPad")=='true')
            web.js("document.querySelector('#remote-input-disconnect').click();window.dispatchEvent(new Event('pageshow'));return true")
            assert web.js("""
                document.querySelector('#edit-pad-layout').click();
                document.querySelector('.pad-editor .primary').click();
                await new Promise(resolve=>setTimeout(resolve,750));
                return !document.querySelector('.pad-editor') && !history.state?.virtualPad && padConnections===1 && document.querySelector('#remote-input-status').textContent==='Disconnected';
            """)=='true'
            web.js("document.querySelector('#remote-input-connect').click();return true")
            wait_for(lambda:web.js("return document.querySelector('#remote-input-status').textContent")=='Connected')
        else:
            assert web.js("""
                const open=document.querySelector('#edit-pad-layout');
                const count=padEvents.length;
                open.click();
                const editor=document.querySelector('.pad-editor'), stick=editor.querySelector('.pad-k17');
                editor.querySelector('.pad-head [aria-expanded=false]').click();
                editor.querySelector('[data-multiple]').click();
                const group=[0,1,2,3].map(i=>editor.querySelector('.pad-k'+i));
                const point=(key,type,dx=0)=>key.dispatchEvent(new PointerEvent(type,{bubbles:true,
                  button:0,pointerId:77,clientX:240+dx,clientY:120}));
                const before=group.map(el=>el.getBoundingClientRect());
                for(const key of group){point(key,'pointerdown');point(key,'pointerup');}
                if(group.some(el=>!el.classList.contains('selected'))) throw Error('Selection lost');
                point(group[0],'pointerdown');point(group[0],'pointermove',-15);point(group[0],'pointerup',-15);
                group.forEach((key,i)=>{
                  const box=key.getBoundingClientRect();
                  if(Math.abs(box.x-before[i].x+15)>1 || Math.abs(box.y-before[i].y)>1) throw Error('Group drift');
                });
                editor.querySelector('[data-clear]').click();
                editor.querySelector('[data-multiple]').click();
                [...editor.querySelectorAll('button')].find(el=>el.textContent==='Analog sticks').click();
                const tester=editor.querySelector('dialog[open]');
                const which=tester.querySelector('select');
                which.value='1';which.dispatchEvent(new Event('change'));
                const slider=tester.querySelector('[data-setting=dead]');
                slider.value='8';slider.dispatchEvent(new Event('input'));
                const test=tester.querySelector('[data-stick-test]');
                const bounds=test.getBoundingClientRect(),rx=bounds.width/2,ry=bounds.height/2;
                const sample=(type,fraction)=>test.dispatchEvent(new PointerEvent(type,{bubbles:true,
                  button:0,pointerId:77,clientX:bounds.left+rx*(1+fraction),clientY:bounds.top+ry}));
                sample('pointerdown',0);sample('pointermove',1);
                if(!tester.querySelector('output').textContent.includes('X 32767')) throw Error('Local calibration');
                sample('pointerup',1);
                if(!tester.querySelector('output').textContent.includes('X 0')) throw Error('Test did not center');
                tester.querySelector('button.primary').click();
                const start=stick.getBoundingClientRect();
                const choose=editor.querySelector('select');
                choose.value='12';choose.dispatchEvent(new Event('change'));
                editor.querySelector('[data-hide]').click();
                if(!editor.querySelector('.pad-cross').hidden) return false;
                for(const [type,dx] of [['pointerdown',0],['pointermove',140],['pointerup',140]]){
                  stick.dispatchEvent(new PointerEvent(type,{bubbles:true,button:0,pointerId:66,clientX:start.x+dx,clientY:start.y}));
                }
                const range=editor.querySelector('input[type=range]');
                range.value='0.8';range.dispatchEvent(new Event('input'));
                const end=stick.getBoundingClientRect();
                if(end.width>=start.width || end.x<start.x+80 || padEvents.length!==count) throw Error('Pad edit');
                editor.querySelector('input[type=checkbox]').click();
                editor.querySelector('.primary').click();
                return padConnections===2;
            """)=='true'
            wait_for(lambda:web.js("return !document.querySelector('.pad-editor') && !history.state?.virtualPad")=='true')
            assert web.js("""
                document.querySelector('#edit-pad-layout').click();
                const e=document.querySelector('.pad-editor');
                if(!e.querySelector('.pad-cross').hidden) return false;
                const sel=e.querySelector('select');
                sel.value='12';sel.dispatchEvent(new Event('change'));
                e.querySelector('[data-hide]').click();
                if(e.querySelector('.pad-cross').hidden) return false;
                e.querySelector('[data-default]').click();
                const scale=e.querySelector('input[type=range]').value;
                e.querySelector('.pad-head button').click();
                const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                const config=await storage.getSetting('pad-layout:fixture');
                return padConnections===2 && config.sticks[1].dead===8 && !config.sticks[0] && config.landscape[12].hidden && config.landscape[17].scale===.8 && scale==='1';
            """)=='true'
            wait_for(lambda:web.js("return !history.state?.virtualPad")=='true')
        web.js("document.querySelector('#open-virtual-pad').click();return true;")
        wait_for(lambda:web.js("return padEvents.at(-1)?.type")== 'gamepad')
        # A transient session probe must neutralize the existing controller
        # without sending gamepad-close or replacing the input transport.
        web.js("window.padTransitionStart=padEvents.length;window.padTransitionConnections=padConnections;return true")
        fixture.session='transition'
        web.js("window.dispatchEvent(new Event('pageshow'));return true")
        wait_for(lambda:web.js("return document.querySelector('.pad-head').textContent.includes('Waiting for the PC session')")=='true')
        fixture.session='wayland'
        web.js("window.dispatchEvent(new Event('pageshow'));return true")
        wait_for(lambda:web.js("return !document.querySelector('.pad-head').textContent.includes('Waiting for the PC session')")=='true')
        assert web.js("return padConnections===padTransitionConnections && !padEvents.slice(padTransitionStart).some(e=>e.type==='gamepad-close'||e.type==='release')")=='true'
        fixture.session='game'
        web.js("window.dispatchEvent(new Event('pageshow'));return true")
        wait_for(lambda:web.js("return !!document.querySelector('.pad-screen .pad-k19').getClientRects().length")=='true')
        fixture.session='wayland'
        web.js("window.dispatchEvent(new Event('pageshow'));return true")
        wait_for(lambda:web.js("return !document.querySelector('.pad-screen .pad-k19').getClientRects().length")=='true')
        assert web.js("return padConnections===padTransitionConnections && !padEvents.slice(padTransitionStart).some(e=>e.type==='gamepad-close'||e.type==='release')")=='true'
        events = web.js("""
          const keys=Array.from({length:19},(_,i)=>document.querySelector(".pad-screen .pad-k"+i));
          const box=el=>el.getBoundingClientRect();
          const close=document.querySelector('.pad-head button');
          if (innerWidth>innerHeight) {
            if(!document.querySelector('.pad-cross').hidden || box(keys[1]).right>box(keys[18]).left)
              throw Error('Incorrect saved layout');
            keys.splice(12,4);
          }
          if ([...document.querySelectorAll('.pad-key svg')].filter(el=>el.getClientRects().length).length!==3) throw Error('Pad icons');
          const boxes=[...keys,close].map(box);
          if(keys.length!==(innerWidth>innerHeight?15:19) || !document.querySelector('.pad-screen[open]')) throw Error('Missing controls');
          for(const [i,b] of boxes.entries()){
            if(b.width<24 || b.height<24 || b.left<0 || b.top<0 || b.right>innerWidth || b.bottom>innerHeight)
              throw Error('Clipped key '+i+' '+JSON.stringify(b));
            if(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)?.closest('button')!==[...keys,close][i])
              throw Error('Covered key '+i);
            if(boxes.slice(0,i).some(c=>b.left<c.right-1 && b.right>c.left+1 && b.top<c.bottom-1 && b.bottom>c.top+1))
              throw Error('Overlapping key '+i);
          }
          if(document.querySelector('.pad-pointer-toggle')) throw Error('Unexpected Pointer button on standalone Virtual Pad');
          for(const [i,type] of [[0,'pointerdown'],[1,'pointerdown'],[0,'pointercancel'],[1,'pointerup']]){
            const b=boxes[i];
            keys[i].dispatchEvent(new PointerEvent(type,{bubbles:true,button:0,pointerId:i+1,clientX:b.x+b.width/2,clientY:b.y+b.height/2}));
          }
          return padEvents.slice(-4).map(e=>e.buttons).join(',');
        """)
        assert events == "1,3,2,0", events
        if landscape:
            assert web.js("""
                const stick=document.querySelector('.pad-k18');
                const rect=stick.getBoundingClientRect(),radius=rect.width/2;
                const move=async(type,x)=>{
                  stick.dispatchEvent(new PointerEvent(type,{bubbles:true,button:0,pointerId:100,
                    clientX:rect.left+radius+radius*x/100,clientY:rect.top+rect.height/2}));
                  await new Promise(resolve=>requestAnimationFrame(resolve));
                  return padEvents.at(-1).axes[2];
                };
                if(await move('pointerdown',0)!==0 || await move('pointermove',5)!==0 ||
                  await move('pointermove',10)<=0 || await move('pointermove',100)!==32767 ||
                  await move('pointerup',95)!==0) throw Error('Saved right stick calibration');
                await move('pointerdown',0);
                await move('pointermove',30);
                const count=padEvents.length;
                padSocket.bufferedAmount=300;
                await move('pointermove',55);
                await move('pointermove',65);
                if (padEvents.length!==count) throw Error('Queued intermediate stick state');
                if (await move('pointermove',-65)>=0) throw Error('Delayed reversal');
                if (await move('pointerup',-65)!==0) throw Error('Delayed neutral');
                padSocket.bufferedAmount=0;
                await new Promise(resolve=>requestAnimationFrame(resolve));
                if (padEvents.at(-1).axes[2]!==0) throw Error('Stale axis after release');
                const fire=(i,type)=>document.querySelector('.pad-k'+i).dispatchEvent(
                  new PointerEvent(type,{bubbles:true,button:0,pointerId:i+1,pointerType:'touch'}));
                fire(0,'pointerdown');fire(0,'pointerup');
                fire(18,'pointerdown');fire(18,'pointermove');fire(18,'pointerup');
                return haptics.length===1 && haptics[0]>0 && haptics[0]<20;
            """)=='true'
            web.js('''
              const buttons=Array.from({length:17},()=>({pressed:false,value:0}));
              buttons[0].pressed=true;
              buttons[7].value=.5;
              const pad={id:'fixture',index:0,connected:true,mapping:'standard',buttons,axes:[-1,1,0,0]};
              Object.defineProperty(navigator,'getGamepads',{configurable:true,value:()=>[pad]});
              window.dispatchEvent(new Event('gamepadconnected'));
              return true;
            ''')
            wait_for(lambda:web.js("return padEvents.at(-1)?.buttons")=='1')
            assert web.js('''
              const a=document.querySelector('.pad-k0');
              for(const type of ['pointerdown','pointerup'])
                a.dispatchEvent(new PointerEvent(type,{bubbles:true,button:0,pointerId:7}));
              const held=padEvents.at(-1);
              Object.defineProperty(navigator,'getGamepads',{configurable:true,value:()=>[]});
              window.dispatchEvent(new Event('gamepaddisconnected'));
              return held.buttons===1 && held.axes.join(',')==='-32767,32767,0,0' && held.triggers[1]===128;
            ''')=='true'
            wait_for(lambda:web.js("return padEvents.at(-1)?.buttons")=='0')
            web.js("history.back();return true")
        else:
            assert web.js("""
              const close=document.querySelector('.pad-exit');
              const fire=type=>close.dispatchEvent(new PointerEvent(type,{pointerId:72,button:0,clientX:-5}));
              close.click();
              for (const end of ['pointerup','pointercancel','pointermove','lostpointercapture']) {
                fire('pointerdown'); fire(end);
                if (close.classList.contains('holding') || !close.isConnected) return false;
              }
              const schedule=window.setTimeout;
              let delay;
              window.setTimeout=(fn,ms,...args)=>{delay=ms;return schedule(fn,ms,...args);};
              try{fire('pointerdown');}finally{window.setTimeout=schedule;}
              return delay===2000 && close.classList.contains('holding');
            """)=='true'
            started=time.monotonic()
        wait_for(lambda:web.js("return !document.querySelector('.pad-screen') && !history.state?.virtualPad")=='true')
        if not landscape:
            assert time.monotonic()-started >= 1.85
        assert web.js('return location.hash')=='#'+route
        assert web.js("return padConnections===2 && padEvents.at(-1).type==='gamepad-close' && document.querySelector('#remote-input-status').textContent==='Connected'")=='true'
    web.page('#dashboard','Dashboard')
    assert web.js("""
        document.querySelector('.quick').closest('.card').querySelector('button').click();
        const dialog=document.querySelector('#quick-editor');
        if (dialog.scrollWidth>dialog.clientWidth) throw Error('Clipped shortcuts');
        dialog.querySelector('[data-quick-choice="virtual-pad"] input').click();
        dialog.querySelector('.primary').click();
        return true;
    """)=='true'
    wait_for(lambda:web.js("return !!document.querySelector('.quick button')")=='true')
    web.js("document.querySelector('.quick button').click();return true")
    wait_for(lambda:web.js("return padConnections===3 && !!document.querySelector('.pad-screen')")=='true')
    web.js('history.back();return true')
    wait_for(lambda:web.js("return !document.querySelector('.pad-screen') && location.hash==='#dashboard' && padEvents.at(-1).type==='release'")=='true')
    assert web.js("""
        document.querySelector('.page-title button').click();
        const editor=document.querySelector('dialog.preferences');
        const split=editor.querySelector('select');
        split.value='wide';split.dispatchEvent(new Event('change'));
        editor.querySelector('[aria-label="Move Quick Access up"]').click();
        editor.querySelector('.primary').click();
        return true;
    """)=='true'
    wait_for(lambda:web.js("return !!document.querySelector('.dash-panels[data-split=wide]>[data-panel=quick]:first-child')")=='true')
    web.js("location.hash='#launch/virtual-pad';return true")
    wait_for(lambda:web.js("return padConnections===4 && !!document.querySelector('.pad-screen')")=='true')
    web.js('history.back();return true')
    wait_for(lambda:web.js("return !document.querySelector('.pad-screen')")=='true')
    web.page('#settings','Settings')
    assert web.js("""
        const build=document.querySelector('meta[name="bcm-remote-build"]').content;
        const storage=await import('./storage.js?b='+build);
        const [pc]=await storage.pcs();
        // Simulate a different window updating an unrelated field before Save.
        await storage.putPC({...pc,name:'Concurrent PC name'});
        const panel=document.querySelector('#navigation-settings');
        panel.open=true;
        const toggle=panel.querySelector('[data-section="remote-input"]');
        if(!toggle.checked) throw Error('Remote Input should initially be visible');
        toggle.click();
        panel.querySelector('button').click();
        return !toggle.checked;
    """)=='true'
    wait_for(lambda:web.js("""return !document.querySelector('#navigation a[href="#remote-input"]') ||
        document.querySelector('#banner')?.textContent.includes('another window')""")=='true')
    assert web.js("""
        const build=document.querySelector('meta[name="bcm-remote-build"]').content;
        const storage=await import('./storage.js?b='+build);
        const [pc]=await storage.pcs();
        return pc.name==='Concurrent PC name' && pc.hiddenSections?.includes('remote-input') &&
          !document.querySelector('#navigation a[href="#remote-input"]');
    """)=='true', 'The navigation save lost a concurrent preference change'
    web.page('#dashboard','Dashboard')
    web.reload()
    wait_for(lambda:web.js("return !!document.querySelector('.quick button')")=='true')
    assert web.js("""return !document.querySelector('#navigation a[href="#remote-input"]') &&
        !!document.querySelector('.dash-panels[data-split=wide]>[data-panel=quick]:first-child .quick button')""")=='true'
    assert fixture.counts['bcm/v1/streaming-start']==count
    print('All three Virtual Pad routes verified with a simulated input socket, multitouch and no streaming lease.')


def run(legacy=None):
    first, second = site_files(PREVIOUS), site_files(VERSION)
    if legacy:
        with ZipFile(legacy) as package:
            pyz = next(name for name in package.namelist() if name.endswith('.pyz'))
            with ZipFile(io.BytesIO(package.read(pyz))) as release:
                first = {name.removeprefix('BCM-Remote/'):release.read(name)
                         for name in release.namelist() if name.startswith('BCM-Remote/')}
    identity = {'id':'./bcm-remote','start_url':'./','scope':'./'}
    for bundle in (first,second):
        manifest = json.loads(bundle['manifest.webmanifest'])
        assert {key:manifest[key] for key in identity} == identity
    fixture = Fixture(first)
    if legacy:
        fixture.manager = re.search(rb'name="bcm-remote-version" content="([^"]+)"',first['index.html'])[1].decode()
    previous_version = fixture.manager
    expected_build = re.search(rb'name="bcm-remote-build" content="([^"]+)"',second['index.html'])[1].decode()
    read_build = 'return document.querySelector(\'meta[name="bcm-remote-build"]\')?.content'
    # WebKit's network process can still close cache files as the views exit.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        remote_access.DEVICES = Path(work)/'remote-devices.json'
        remote_access.DEVICES.write_text(json.dumps(fixture.record))
        remote_access.DEVICES.chmod(0o600)
        with fixture.server(Path(work)) as (url, session):
            web = Browser(session,url)
            web.loaded()
            settings = {'name':'Paired fixture','device':fixture.device,'token':fixture.token,
                        'scopes':fixture.scopes,'autoSync':False,'quickAccess':['clipboard','desktop' if legacy else 'streaming'],
                        'draft':{'favorites':{'action:test':True}}}
            web.js('const pc = '+json.dumps(settings)+''';
                const build = document.querySelector('meta[name="bcm-remote-build"]')?.content;
                const storage = await import('./storage.js' + (build ? '?b=' + build : ''));
                await storage.putPC({...pc,id:'fixture',endpoint:location.origin});
                await storage.putSetting('theme','dark');
                await storage.putSetting('selected','fixture');
                await storage.putSetting('pointer-sensitivity:fixture',2.75);
                await storage.putSetting('pad-layout:fixture',{portrait:{18:{scale:0.9}}});
                await storage.putSetting('desktop-layout:fixture',{configuration:'adaptive',profile:'Office'});
                localStorage.setItem('bcm-stream-tools-position','fixture');
                await caches.open('another-application');
                return true;
            ''')
            web.view.reload()
            wait_for(lambda: fixture.counts['bcm/v1/status'] >= 1)
            if legacy:
                fixture.publish(second)
                web.view.reload()
                wait_for(lambda: web.js(read_build) == expected_build or web.js(
                    'return !!(await navigator.serviceWorker?.getRegistration())?.waiting') == 'true')
                if web.js(read_build) != expected_build:
                    web.view.load_uri('about:blank')
                    wait_for(lambda: not web.view.is_loading() and web.view.get_uri() == 'about:blank')
                    web.window.close()
                    web = Browser(session,url)
            else:
                editor = Browser(session,url)
                editor.loaded()
                editor.page('#clipboard','Clipboard')
                editor.js("""const input = document.getElementById('clipboard-text');
                    input.value = 'draft survives the update';
                    input.dispatchEvent(new Event('input',{bubbles:true}));
                    return true;""")
                web.js('globalThis.RTCPeerConnection ??= class {}; return true')
                web.page('#streaming','Streaming')
                wait_for(lambda: web.js('return document.getElementById("streaming-start").disabled') == 'false')
                web.js('document.getElementById("streaming-start").click(); return true')
                video = 'document.querySelector("iframe.streaming-stream")?.contentDocument?.querySelector("video")'
                wait_for(lambda: web.js(f'return !!({video})') == 'true')
                web.js(f'Object.defineProperties({video},{{readyState:{{value:2}},videoWidth:{{value:1280}},paused:{{value:false}},currentTime:{{get:()=>Date.now()/1000}}}}); return true')
                wait_for(lambda: web.js('return !document.getElementById("streaming-apply-quality").disabled') == 'true')
                assert web.js("""
                    const stage=document.getElementById('streaming-stage');
                    const frame=stage.querySelector('iframe');
                    window.reports=[];
                    let samples=0;
                    frame.contentWindow.bcmStreamingPeer={connectionState:'connected',getStats:async()=>{
                      samples++;
                      return [{id:'inbound',type:'inbound-rtp',kind:'video',timestamp:samples*2500,
                        packetsReceived:samples*100,packetsLost:0,jitter:samples<=3 ? .11 : .01}];
                    }};
                    window.keysSent=[];
                    const input={connected:true,controlStream:{},onKeyDown:e=>keysSent.push(['down',e.code]),
                        onKeyUp:e=>keysSent.push(['up',e.code]),raiseAllKeys:()=>{},sendControllerAdd:()=>reports.push('add'),
                        sendController:(_,state)=>reports.push(state.buttonFlags.a),
                        sendControllerRemove:()=>reports.push('remove')};
                    frame.contentWindow.app={stream:{getInput:()=>input}};
                    for (const theme of ['light','dark']) {
                      document.documentElement.dataset.theme=theme;
                      const bg='#090a0f';
                      const probe=document.createElement('div');probe.style.background=bg;probe.style.display='none';document.body.append(probe);
                      const expected=getComputedStyle(probe).backgroundColor;probe.remove();
                      for(const selector of ['html','body','#streaming-screen','#streaming-stage','#streaming-viewer','iframe.streaming-stream']){
                        if(getComputedStyle(document.querySelector(selector)).backgroundColor!==expected) throw Error(selector+' '+theme);
                      }
                    }
                    document.getElementById('streaming-gamepad').click();
                    if(document.querySelector('.pad-pointer-toggle')) throw Error('Unexpected Pointer button on streaming Virtual Pad');
                    window.pressPad=(type)=>document.querySelector('.pad-overlay .pad-k0').dispatchEvent(
                        new PointerEvent(type,{bubbles:true,button:0,pointerId:6}));
                    pressPad('pointerdown');
                    return reports.join(',')==='add,false,true';
                """)=='true'
                assert web.js("""
                    const frame=document.querySelector('iframe.streaming-stream');
                    const geometry=root=>[...root.querySelectorAll('.pad-key')].map(key=>{
                      const r=key.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round);
                    });
                    const before=geometry(document.querySelector('.pad-overlay'));
                    document.getElementById('streaming-edit-pad').click();
                    const editor=document.querySelector('.pad-editor');
                    if(JSON.stringify(before)!==JSON.stringify(geometry(editor)))throw Error('Pad preview geometry mismatch');
                    const tools=editor.querySelector('.pad-head [aria-expanded=false]');
                    if(!tools||editor.querySelector('select').offsetWidth)throw Error('Editor tools open on entry');
                    tools.click();
                    if(!editor.querySelector('select').offsetWidth)throw Error('Editor tools did not expand');
                    editor.querySelector('details').open=true;
                    if(JSON.stringify(before)!==JSON.stringify(geometry(editor)))throw Error('Pad tools displaced keys');
                    if(!frame.inert || reports.at(-1)!==false || reports.includes('remove')) throw Error('Editor release');
                    const e=document.querySelector('.pad-editor');
                    const count=reports.length;
                    e.querySelector('.pad-k0').dispatchEvent(new PointerEvent('pointerdown',{button:0,pointerId:70}));
                    if(reports.length!==count) throw Error('Editor sent input');
                    e.querySelector('.pad-head button').click();
                    return !frame.inert && frame.isConnected && !reports.includes('remove');
                """)=='true'
                wait_for(lambda:web.js("return !history.state?.virtualPad")=='true')
                assert web.js("""
                    const trigger=document.getElementById('streaming-controls-toggle');
                    for(let n=0;n<3;n++){
                      pressPad('pointerdown');
                      trigger.click();
                      await new Promise(resolve=>requestAnimationFrame(resolve));
                      if(reports.at(-1)!==false)throw Error('Quick Menu left a held button');
                      trigger.click();
                      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                      pressPad('pointerup');
                    }
                    return !reports.includes('remove')&&reports.filter(x=>x==='add').length===1;
                """)=='true'
                web.js("pressPad('pointerdown');return true")

                assert web.js("""
                    pressPad('pointerup');pressPad('pointerdown');pressPad('pointercancel');window.released=performance.now();
                    return !document.querySelector('.pad-asleep') && reports.at(-1)===false &&
                      !document.getElementById('streaming-controls-toggle').hidden;
                """)=='true'
                wait_for(lambda:web.js("return !document.getElementById('streaming-poor').hidden")=='true')
                assert web.js("return !document.getElementById('streaming-controls-toggle').hidden")=='true'
                wait_for(lambda:web.js("return document.getElementById('streaming-controls-area').hasAttribute('data-asleep')")=='true')
                assert web.js("""
                    pressPad('pointerdown');pressPad('pointerup');window.released=performance.now();
                    return document.getElementById('streaming-controls-area').hasAttribute('data-asleep');
                """)=='true'
                wait_for(lambda:web.js("return !!document.querySelector('.pad-overlay.pad-asleep')")=='true')
                wait_for(lambda:web.js("return document.getElementById('streaming-poor').hidden")=='true')
                assert web.js("""
                    if(performance.now()-window.released<9999) throw Error('Early hide');
                    const overlay=document.querySelector('.pad-overlay');
                    const count=reports.length,area=document.getElementById('streaming-controls-area');
                    if (!area.hasAttribute('data-asleep'))throw Error('Gamepad woke floating controls');
                    const f=document.querySelector('iframe.streaming-stream');
                    const blank=new f.contentWindow.PointerEvent('pointerdown',{bubbles:true,cancelable:true,pointerType:'touch',pointerId:96});
                    f.contentDocument.body.dispatchEvent(blank);
                    if(area.hasAttribute('data-asleep')||!blank.defaultPrevented||overlay.classList.contains('pad-asleep')||reports.length!==count)throw Error('Blank-video touch must reveal controls without moving the mouse under the active pad');
                    document.getElementById('streaming-gamepad').click();
                    if(document.querySelector('.pad-pointer-toggle')) throw Error('Unexpected Pointer button on streaming Virtual Pad');
                    if (reports.at(-1)!==false || reports.includes('remove')) throw Error('Hidden pad must remain neutral and attached');
                    if (!overlay.isConnected || !overlay.hidden || overlay.getClientRects().length) throw Error('Virtual Pad must stay mounted and hidden');
                    const stage=document.getElementById('streaming-stage');
                    stage.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,pointerType:'touch',pointerId:90}));
                    if(area.hasAttribute('data-asleep'))throw Error('Normal streaming touch did not reveal controls');
                    const stats=document.getElementById('streaming-statistics');
                    document.getElementById('streaming-show-stats').click();
                    if(stats.hidden)throw Error('Statistics failed to toggle on');
                    const viewer=document.querySelector('iframe.streaming-stream').contentDocument;
                    const upstream=viewer.createElement('div');upstream.className='video-stats';upstream.hidden=true;
                    viewer.body.append(upstream);
                    await new Promise(resolve=>requestAnimationFrame(resolve));
                    if(stats.hidden)throw Error('Upstream statistics visibility overrode Remote');
                    document.getElementById('streaming-show-stats').click();
                    if(!stats.hidden)throw Error('Statistics failed to toggle off');
                    upstream.remove();
                    return true;
                """)=='true'
                # The native textarea remains focused through a real desktop
                # pointer interaction with non-editable Function Bar buttons.
                web.window.present()
                assert web.js("""
                    document.getElementById('streaming-keyboard').click();
                    const frame=document.querySelector('iframe.streaming-stream');
                    const proxy=frame.contentDocument.querySelector('.bcm-keyboard-proxy');
                    if(frame.contentDocument.activeElement!==proxy)throw Error('Keyboard proxy not focused');
                    document.getElementById('streaming-controls-toggle').click();
                    document.querySelector('#streaming-shortcuts [data-command=bar]').click();
                    return true;
                """)=='true'
                web.js("""const f=document.querySelector('iframe.streaming-stream');
                    const proxy=f.contentDocument.querySelector('.bcm-keyboard-proxy');
                    proxy.value+='first';proxy.dispatchEvent(new f.contentWindow.InputEvent('input',{bubbles:true,inputType:'insertText'}));
                    return true""")
                wait_for(lambda:'first' in ''.join(edit.get('text','') for edit in fixture.keyboard_edits))
                for command in ['ctrl','tab','esc','copy','paste']:
                    bounds=json.loads(web.js(f"""
                        const b=document.querySelector('#streaming-function-bar [data-command={command}]');
                        b.scrollIntoView({{block:'nearest',inline:'nearest',behavior:'instant'}});
                        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                        const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
                        if(document.elementFromPoint(x,y)?.closest('button')!==b)throw Error('Function Bar command is clipped: {command}');
                        return JSON.stringify([x,y]);
                    """))
                    subprocess.run(['xdotool','mousemove','--window',str(web.window.get_surface().get_xid()),
                                    str(round(bounds[0])),str(round(bounds[1])),'click','1'],check=True,capture_output=True)
                    # X11 delivery is asynchronous. Wait for the click's own
                    # observable result before testing retained proxy focus.
                    if command in ('copy','paste'):
                        wait_for(lambda:web.js("return !document.querySelector('#streaming-secondary').hidden")=='true')
                    elif command=='ctrl':
                        wait_for(lambda:web.js("return document.querySelector('#streaming-function-bar [data-command=ctrl]').getAttribute('aria-pressed')==='true'")=='true')
                    else:
                        code='Tab' if command=='tab' else 'Escape'
                        wait_for(lambda:web.js(f"return keysSent.some(k=>k[1]==='{code}')")=='true')
                    assert web.js("const f=document.querySelector('iframe.streaming-stream');return f.contentDocument.activeElement===f.contentDocument.querySelector('.bcm-keyboard-proxy')")=='true'
                    if command in ('copy','paste'):
                        web.js("document.querySelector('#streaming-secondary button').click();return true")
                        wait_for(lambda:web.js("return document.querySelector('#streaming-secondary').hidden")=='true')
                web.js("""const f=document.querySelector('iframe.streaming-stream');
                    const proxy=f.contentDocument.querySelector('.bcm-keyboard-proxy');
                    proxy.value+='after';proxy.dispatchEvent(new f.contentWindow.InputEvent('input',{bubbles:true,inputType:'insertText'}));
                    return true""")
                wait_for(lambda:'after' in ''.join(edit.get('text','') for edit in fixture.keyboard_edits))
                assert web.js("return keysSent.some(k=>k[1]==='ControlLeft') && keysSent.some(k=>k[1]==='Tab')")=='true'
                assert web.js("""
                    const stage=document.getElementById('streaming-stage'),f=stage.querySelector('iframe');
                    for(const target of [stage,f.contentDocument.querySelector('video')]){
                      const e=new Event('contextmenu',{bubbles:true,cancelable:true});
                      target.dispatchEvent(e);if(!e.defaultPrevented)throw Error('Native context menu escaped streaming');
                    }
                    const e=new Event('selectstart',{bubbles:true,cancelable:true});
                    f.contentDocument.querySelector('.bcm-keyboard-proxy').dispatchEvent(e);
                    if(e.defaultPrevented)throw Error('Editable keyboard selection was blocked');
                    window.deviceClipboard='OLD CONTENT';
                    Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
                      write:async items=>{deviceClipboard=await (await items[0].getType('text/plain')).text();},
                      writeText:async text=>{deviceClipboard=text;},readText:async()=>deviceClipboard}});
                    document.querySelector('#streaming-function-bar [data-command=copy]').click();
                    document.querySelector('#streaming-secondary [aria-label="Copy to Device"]').click();
                    return true;
                """)=='true'
                wait_for(lambda:web.js("return deviceClipboard==='NEW CONTENT' && document.querySelector('#streaming-secondary').hidden")=='true')
                assert fixture.clipboard_requests[-1]['operation']=='copy-selection-read'
                web.js("""
                    deviceClipboard='DEVICE TEXT';
                    document.querySelector('#streaming-function-bar [data-command=paste]').click();
                    document.querySelector('#streaming-secondary [aria-label="Paste from Device"]').click();
                    return true;
                """)
                wait_for(lambda:fixture.clipboard_requests[-1].get('operation')=='insert-plain')
                assert fixture.clipboard_requests[-1]['text']=='DEVICE TEXT'
                wait_for(lambda:web.js("return document.querySelector('#streaming-secondary').hidden")=='true')
                assert web.js("const f=document.querySelector('iframe.streaming-stream');return f.contentDocument.activeElement===f.contentDocument.querySelector('.bcm-keyboard-proxy')")=='true'
                assert web.js("document.getElementById('streaming-keyboard').click();return !document.querySelector('#streaming-stage').classList.contains('streaming-keyboard-open')")=='true'
                count=len(fixture.clipboard_requests)
                web.js("""
                    navigator.clipboard.readText=async()=>{throw Error('Denied')};
                    document.querySelector('#streaming-function-bar [data-command=paste]').click();
                    document.querySelector('#streaming-secondary [aria-label="Paste from Device"]').click();return true;
                """)
                wait_for(lambda:web.js("return !!document.querySelector('.streaming-clipboard-dialog[open]')")=='true')
                assert len(fixture.clipboard_requests)==count
                web.js("document.querySelector('.streaming-clipboard-dialog button:last-child').click();delete navigator.clipboard;document.querySelector('#streaming-function-bar [aria-label=\"Collapse Function Bar\"]').click();return true")
                assert web.js("return document.querySelector('#streaming-secondary').hidden")=='true'
                web.js("""
                  const set=(key,value)=>{
                    const field=document.getElementById('streaming-'+key);
                    field.value=value;field.dispatchEvent(new Event('change'));
                  };
                  for (const key of ['size','fps','bitrate']) set(key,'custom');
                  set('width',2560);set('height',1440);set('rate',120);set('mbps',72.125);
                  document.getElementById('streaming-apply-quality').click();
                  return true;
                """)
                wait_for(fixture.replacing.is_set)
                assert [fixture.request[key] for key in ('resolution','fps','bitrate')]==['2560x1440',120,72125]
                fixture.publish(second)
                web.js("""Object.defineProperty(document,'visibilityState',{configurable:true,value:'hidden'});
                    document.dispatchEvent(new Event('visibilitychange'));
                    delete document.visibilityState;
                    document.dispatchEvent(new Event('visibilitychange'));
                    window.dispatchEvent(new Event('online'));
                    // The preceding native focus interactions can coalesce a
                    // foreground check. Explicitly request the browser check
                    // so this fixture measures the held activation itself.
                    await (await navigator.serviceWorker.getRegistration()).update();
                    return true;""")
                wait_for(lambda: web.js('return !!(await navigator.serviceWorker.getRegistration()).waiting') == 'true')
                assert web.version() == editor.version() == PREVIOUS
                assert editor.js('return document.getElementById("clipboard-text").value') == 'draft survives the update'
                assert fixture.counts['bcm/v1/streaming-stop'] == 0
                web.js('bcmCompanion.ask=()=>true;document.getElementById("streaming-controls-toggle").click();document.querySelector("[data-command=disconnect]").click(); return true')
                assert not fixture.stopping.is_set()
                assert web.js('return document.getElementById("streaming-start").disabled') == 'true'
                fixture.replaced.set()
                wait_for(fixture.stopping.is_set)
                assert web.version() == PREVIOUS
                fixture.stopped.set()
                wait_for(lambda: web.js('return document.getElementById("streaming-start").disabled') == 'false')
                assert web.version() == editor.version() == PREVIOUS
                assert fixture.counts['bcm/v1/streaming-stop'] == 1
                assert web.js("return reports.filter(value=>value==='remove').length") == '1'
                # Clear is a programmatic edit, so the app must reevaluate when it completes.
                editor.js('document.querySelector(\'[aria-label="Clear text"]\').click(); return true')
                wait_for(lambda: editor.version() == VERSION)
                editor.window.close()
            wait_for(lambda: web.version() == VERSION)
            wait_for(lambda: web.js(read_build) == expected_build)
            wait_for(lambda: web.js('return !!document.querySelector("#view h1")') == 'true')
            state = json.loads(web.js("""const build = document.querySelector('meta[name="bcm-remote-build"]').content;
                const storage = await import('./storage.js?b=' + build);
                const [pc] = await storage.pcs();
                const response = await fetch('/bcm/v1/status',{headers:{Authorization:'Bearer '+pc.device+'.'+pc.token}});
                return JSON.stringify({authenticated:response.ok, pc, selected:await storage.getSetting('selected'),
                    theme:await storage.getSetting('theme'), sensitivity:await storage.getSetting('pointer-sensitivity:fixture'),
                    pad:await storage.getSetting('pad-layout:fixture'),
                    layout:await storage.getSetting('streaming-layout:fixture'),
                    stale:await storage.getSetting('desktop-layout:fixture'),
                    dock:localStorage.getItem('bcm-stream-tools-position'),
                    caches:await caches.keys()});"""))
            assert state['authenticated'], state
            assert {key:state['pc'][key] for key in settings} == settings
            assert (state['selected'],state['theme'],state['dock']) == ('fixture','dark','fixture')
            assert state['sensitivity'] == 2.75
            assert state['pad']['portrait']['18']['scale']==.9
            assert 'stale' not in state
            if legacy:
                assert state['layout']['profile']=='Office'
            web.page("#dashboard","Dashboard")
            assert web.js('''return !!document.querySelector('.quick a[href="#streaming"]')''')=='true'
            assert 'another-application' in state['caches'], state['caches']
            assert 'bcm-shell-version:/' in state['caches'], state['caches']
            assert len([name for name in state['caches'] if name.startswith('bcm-remote:/:')]) <= 2
            assert any(cache.startswith(f'bcm-remote:/:{VERSION}-') for cache in state['caches'])
            assert fixture.counts['bcm/v1/pair'] == 0
            assert fixture.counts['sw.js'] < 14, fixture.counts
            starts=fixture.counts['bcm/v1/streaming-start']
            web.page('#launch/streaming','Streaming')
            assert fixture.counts['bcm/v1/streaming-start']==starts
            fixture.recovery = 'pending'
            web.js("for (const event of ['focus','pageshow','online']) window.dispatchEvent(new Event(event)); return true;")
            wait_for(lambda: web.js('return !document.getElementById("streaming-recovery").hidden') == 'true')
            web.js('document.getElementById("streaming-recover").click(); return true;')
            wait_for(lambda: 'could not verify' in web.js('return document.getElementById("streaming-recovery-message").textContent'))
            assert web.js('return !document.getElementById("streaming-recover").disabled') == 'true'
            fixture.recovery = 'clear'
            web.js("window.dispatchEvent(new Event('focus')); return true;")
            wait_for(lambda: web.js('return document.getElementById("streaming-recovery").hidden') == 'true')
            fixture.recovery = 'pending'
            web.js("window.dispatchEvent(new Event('pageshow')); return true;")
            wait_for(lambda: web.js('return !document.getElementById("streaming-recovery").hidden') == 'true')
            web.js('bcmCompanion.ask=()=>true; document.getElementById("streaming-keep-layout").click(); return true;')
            wait_for(lambda: web.js('return document.getElementById("streaming-recovery").hidden') == 'true')
            fixture.session = 'game'
            fixture.capture_issue = 'Game Mode needs an active native Sunshine service.'
            web.js("window.dispatchEvent(new Event('focus')); return true;")
            wait_for(lambda: 'active native Sunshine' in web.js('return document.querySelector("#streaming-status").textContent'))
            assert web.js("""const layout = document.querySelector('#streaming-configuration');
                return layout.disabled && layout.value === 'adaptive' && layout.querySelector('[value=profile]').hidden &&
                    layout.querySelector('[value=current]').hidden && document.querySelector('#streaming-start').disabled;
            """) == 'true'
            fixture.session = 'wayland'
            fixture.capture_issue = ''
            web.js("window.dispatchEvent(new Event('pageshow')); return true;")
            wait_for(lambda: web.js("""const layout = document.querySelector('#streaming-configuration');
                return !layout.disabled && !layout.querySelector('[value=profile]').hidden;
            """) == 'true')

            wait_for(lambda:web.js("return !document.querySelector('#streaming-virtual option[value=virtual]').disabled")=='true')
            assert web.js("""const v=document.querySelector('#streaming-virtual');
                if(v.value!=='physical')return false;
                v.value='virtual';v.dispatchEvent(new Event('change'));
                if(v.value!=='virtual')return false;
                v.value='physical';v.dispatchEvent(new Event('change'));
                return v.value==='physical';
            """) == 'true'

            # The host accepts the lease but the peer later closes permanently.
            fixture.stopped.set()
            stops=fixture.counts['bcm/v1/streaming-stop']
            starts=fixture.counts['bcm/v1/streaming-start']
            fixture.replaced.set()
            web.js("globalThis.RTCPeerConnection ??= class {};window.dispatchEvent(new Event('pageshow'));return true")
            wait_for(lambda:web.js('return !document.getElementById("streaming-start").disabled')=='true')
            web.js('document.getElementById("streaming-start").click();return true')
            wait_for(lambda:web.js("""return !!document.querySelector('iframe.streaming-stream')?.contentDocument?.querySelector('video')""")=='true')
            web.js("""
                const frame=document.querySelector('iframe.streaming-stream');
                frame.contentWindow.bcmStreamingPeer={connectionState:'closed'};
                return true;
            """)
            wait_for(lambda:fixture.counts['bcm/v1/streaming-start']>=starts+2)
            web.js("""bcmCompanion.ask=()=>true;document.getElementById('streaming-controls-toggle').click();
                document.querySelector('[data-command=disconnect]').click();return true""")
            wait_for(lambda:fixture.counts['bcm/v1/streaming-stop']==stops+1)
            assert web.js("""return !document.querySelector('iframe.streaming-stream') &&
                !document.documentElement.classList.contains('streaming-active') &&
                !document.getElementById('streaming-setup').hidden && location.hash==='#streaming'""")=='true'

            def reopen(loaded=True):
                web.view.load_uri('about:blank')
                wait_for(lambda: not web.view.is_loading() and web.view.get_uri() == 'about:blank')
                web.window.close()
                fresh = Browser(session,url)
                if loaded:
                    fresh.loaded()
                return fresh

            exercise_pads(web,fixture)
            fixture.scopes = ['control','streaming','clipboard']
            fixture.media_event = threading.Event()
            fixture.media = {'revision':'1','systemVolume':{'volume':.36,'muted':False},'players':[dict(id='test',app='Test player',title='Live track',
                                                            token='fixture',actions=['Pause'],status='Playing')]}
            web = reopen()
            wait_for(lambda:web.js("return !!document.querySelector('.now-playing [aria-label=Pause]')")=='true')
            assert web.js("""
                document.querySelector('.quick').closest('.card').querySelector('button').click();
                const dialog=document.querySelector('#quick-editor');
                const entry=()=>dialog.querySelector('[data-quick-choice="system-volume"]');
                if (entry().querySelector('input').checked) throw Error('New pin added automatically');
                for (let i=0;i<3;i++) entry().querySelector('input').click();
                dialog.querySelector('[data-quick-order="system-volume"] button[aria-label="Move System Volume up"]').click();
                dialog.querySelector('summary').click();
                const preview=dialog.querySelector('.quick');
                if (preview.children[preview.children.length-2].dataset.span!=='full' ||
                    preview.querySelector('[data-span]').clientWidth<preview.clientWidth-3)
                  throw Error('Full row preview');
                dialog.querySelector('.primary').click();
                return true;
            """)=='true'
            wait_for(lambda:web.js("return document.querySelector('.quick .system-volume input')?.value")=='36')
            def toggle_media():
                web.js("""document.querySelector('.page-title button').click();
                    const dialog=document.querySelector('dialog.preferences');
                    dialog.querySelector('[data-layout=media] input').click();
                    dialog.querySelector('.primary').click();return true""")
                wait_for(lambda:web.js("return !document.querySelector('dialog.preferences')")=='true')
            toggle_media()
            assert web.js("return !document.querySelector('.now-playing') && !!document.querySelector('.quick')")=='true'
            toggle_media()
            wait_for(lambda:web.js("return !!document.querySelector('.now-playing [aria-label=Pause]')")=='true')
            web.js("document.querySelector('.now-playing [aria-label=Pause]').click();return true")
            wait_for(lambda:web.js("return !!document.querySelector('.now-playing [aria-label=Play]')")=='true')
            fixture.media = {'revision':'3','players':[],'systemVolume':{'volume':.52,'muted':True}}
            fixture.media_event.set()
            wait_for(lambda:web.js("return !document.querySelector('.now-playing')")=='true')
            wait_for(lambda:web.js("return document.querySelector('.quick .system-volume input')?.value")=='52')
            fixture.offline = True
            web = reopen()
            wait_for(lambda: 'unreachable' in web.js('return document.getElementById("connection-note").textContent').lower())
            assert web.js("return !document.querySelector('.now-playing')")=='true'
            assert web.js("""const build = document.querySelector('meta[name="bcm-remote-build"]').content;
                const name = (await caches.keys()).find(key => key.endsWith(build));
                const cache = await caches.open(name);
                return await cache.delete(new URL('./app.js?b='+build,location.href));""") == 'true'
            web = reopen(loaded=False)
            wait_for(lambda: 'installed app files are unavailable' in web.js('return document.body?.textContent || ""'))
            assert web.version() not in (previous_version,VERSION)
            fixture.offline = False
            fixture.media = {'revision':'4','systemVolume':{'volume':.27,'muted':False},'players':[dict(id='new',app='Test player',title='After reconnect',
                                                            token='fixture',actions=['Play'],status='Paused')]}
            web = reopen()
            wait_for(lambda:'After reconnect' in web.js("return document.querySelector('.now-playing')?.textContent || ''"))
            wait_for(lambda:web.js("return document.querySelector('.quick .system-volume input')?.value")=='27')
            before=fixture.counts['bcm/v1/media']
            assert web.js("""
                const input=document.querySelector('.quick .system-volume input');
                input.value=44;
                input.dispatchEvent(new Event('input'));
                input.dispatchEvent(new Event('change'));
                return !document.querySelector('.now-playing .system-volume') && input.value;
            """)=='44'
            wait_for(lambda:fixture.media['systemVolume']['volume']==.44)
            web.js("location.hash='#actions/audio';return true")
            wait_for(lambda:web.js("return document.querySelector('[data-action-category=audio] .system-volume input')?.value")=='44')
            web.js("document.querySelector('.system-volume button').click();return true")
            wait_for(lambda:web.js("return document.querySelector('.system-volume button')?.textContent")=='Unmute')
            assert fixture.counts['bcm/v1/media']==before+2
            web.js("location.hash='#dashboard';return true")
            wait_for(lambda:web.js("return document.querySelector('.quick .system-volume button')?.textContent")=='Unmute')
            assert web.version() == VERSION
            assert web.js('return document.getElementById("view").innerText.includes("Concurrent PC name")') == 'true'
            web.page('#launch/actions','Actions')
            web.page('#dashboard','Dashboard')
            web.view.load_uri('about:blank')
            wait_for(lambda:not web.view.is_loading() and web.view.get_uri()=='about:blank')
            before=web.loads
            web.view.load_uri(url+'#launch/clipboard')
            wait_for(lambda:web.loads>before and not web.view.is_loading())
            wait_for(lambda:web.js("return location.hash==='#clipboard' && !!document.querySelector('#clipboard-text')")=='true')
            web.page('#dashboard','Dashboard')
            fixture.scopes.append('file-transfer')
            web.view.load_uri('about:blank')
            wait_for(lambda:not web.view.is_loading() and web.view.get_uri()=='about:blank')
            before=web.loads
            web.view.load_uri(url+'#launch/file-transfer')
            wait_for(lambda:web.loads>before and not web.view.is_loading())
            files="return location.hash==='#file-transfer' && !!document.querySelector('#incoming-files')?.textContent.includes('Download.txt')"
            wait_for(lambda:web.js(files)=='true')
            web.page('#dashboard','Dashboard')
            web.page('#launch/file-transfer','File Transfer')
            wait_for(lambda:web.js(files)=='true')
            web.page('#dashboard','Dashboard')
            exercise_secure_tools(web)
            web.page('#streaming','Streaming')
            web.js("globalThis.RTCPeerConnection ??= class {};window.dispatchEvent(new Event('pageshow'));return true")
            wait_for(lambda:web.js("return !document.querySelector('#streaming-virtual option[value=virtual]').disabled && !document.getElementById('streaming-start').disabled")=='true')
            # Real browser resize and quality controls, simulated video and host.
            fixture.virtual_requests = []
            fixture.virtual_sizes = []
            web.window.set_default_size(390,844)
            wait_for(lambda:web.js("return innerWidth")=='390')
            assert web.js("""const mode=document.getElementById('streaming-area-mode');
                return mode.value==='safe' && document.getElementById('streaming-area-custom').hidden""")=='true'
            web.js("""const source=document.getElementById('streaming-virtual');source.value='virtual';source.dispatchEvent(new Event('change'));
                const isolate=document.getElementById('streaming-isolate');isolate.value='off';isolate.dispatchEvent(new Event('change'));
                const size=document.getElementById('streaming-virtual-size');
                size.value='auto';size.dispatchEvent(new Event('change'));
                const streamSize=document.getElementById('streaming-size');streamSize.value='display';streamSize.dispatchEvent(new Event('change'));
                const mode=document.getElementById('streaming-area-mode');mode.value='custom';mode.dispatchEvent(new Event('change'));
                const margin=document.getElementById('streaming-area-bottom-number');margin.value='80';margin.dispatchEvent(new Event('change'));
                return true""")
            estimate = "const m=/Estimated display resolution · (\\d+) × (\\d+)/.exec(document.getElementById('streaming-virtual-resolution').textContent);return m?JSON.stringify(m.slice(1).map(Number)):'[]'"
            portrait=json.loads(web.js(estimate))
            assert portrait[0]<portrait[1]
            web.window.set_default_size(844,390)
            wait_for(lambda: (size:=json.loads(web.js(estimate))) and size[0]>size[1])
            web.window.set_default_size(390,844)
            wait_for(lambda:json.loads(web.js(estimate))==portrait)
            web.js("document.getElementById('streaming-start').click();return true")
            def play(count,wrong=False):
                wait_for(lambda:len(fixture.virtual_requests)>=count)
                w,h=fixture.virtual_sizes[count-1]
                if wrong:
                    w,h=h,w
                wait_for(lambda:web.js("""const v=document.querySelector('iframe.streaming-stream')?.contentDocument?.querySelector('video');
                    if(!v || v.dataset.played)return false;
                    v.dataset.played='1';
                    Object.defineProperties(v,{readyState:{value:2},videoWidth:{value:"""+str(w)+"""},videoHeight:{value:"""+str(h)+"""},
                        paused:{value:false},currentTime:{get:()=>Date.now()/1000}});
                    v.dispatchEvent(new Event('timeupdate'));return true""")=='true')
            play(1)
            play(2)
            assert web.js("""const stage=document.getElementById('streaming-stage'),video=document.getElementById('streaming-viewer');
                const a=stage.getBoundingClientRect(),b=video.getBoundingClientRect();
                return Math.abs(a.top-b.top)<1 && Math.abs(a.bottom-b.bottom-80)<1""")=='true'
            dimensions=json.loads(web.js("""const {width,height}=document.getElementById('streaming-viewer').getBoundingClientRect();
                return JSON.stringify([width,height])"""))
            assert [fixture.virtual_requests[-1]['viewport'][key] for key in ('width','height')]==dimensions
            assert web.js("""const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                const layout=await storage.getSetting('streaming-layout:fixture');
                return layout.area.mode==='custom' && layout.area.portrait.bottom===80 && layout.area.landscape.bottom===0""")=='true'
            wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled")=='true')
            web.js("document.getElementById('streaming-controls-toggle').click();document.querySelector('#streaming-shortcuts [data-command=settings]').click();return true")
            # WebKitGTK window resizing alone does not signal a device turn.
            def rotate(width,height):
                web.window.set_default_size(width,height)
                wait_for(lambda:web.js(f"return innerWidth==={width} && innerHeight==={height}")=='true')
                web.js("window.dispatchEvent(new Event('orientationchange'));return true")
            rotate(844,390)
            play(3)
            assert web.js("return !document.getElementById('streaming-controls').hidden")=='true'
            rotated=fixture.virtual_requests[-1]
            assert rotated['automaticResolution'] and rotated['viewport']['width']>rotated['viewport']['height'],rotated
            wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled")=='true')
            web.js("""const margin=document.getElementById('streaming-area-left');margin.value='64';
                margin.dispatchEvent(new Event('input'));margin.dispatchEvent(new Event('change'));return true""")
            assert web.js("""await new Promise(resolve=>setTimeout(resolve,900));
                const a=document.getElementById('streaming-stage').getBoundingClientRect(),b=document.getElementById('streaming-viewer').getBoundingClientRect();
                return Math.abs(b.left-a.left)<1 && document.getElementById('streaming-area-left').value==='64'""")== 'true'
            assert len(fixture.virtual_requests)==3, 'Unapplied Display Area changed the virtual output'
            web.js("document.getElementById('streaming-apply-display').click();return true")
            play(4)
            assert web.js("""const a=document.getElementById('streaming-stage').getBoundingClientRect(),b=document.getElementById('streaming-viewer').getBoundingClientRect();
                return Math.abs(b.left-a.left-64)<1 && Math.abs(b.right-a.right)<1""")=='true'
            wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled")=='true')
            web.js("""const size=document.getElementById('streaming-virtual-size');size.value='1080p';
                size.dispatchEvent(new Event('change'));document.getElementById('streaming-apply-quality').click();return true""")
            play(5)
            assert not fixture.virtual_requests[-1]['automaticResolution'] and fixture.virtual_requests[-1]['virtualResolution']=='1080p'
            wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled")=='true')
            # A margin can make the usable area portrait-shaped while the
            # device is landscape. It cannot change a fixed output mode.
            web.js("""const margin=document.getElementById('streaming-area-left-number');margin.value='480';margin.dispatchEvent(new Event('change'));return true""")
            web.js("await new Promise(resolve=>setTimeout(resolve,1000));return true")
            assert len(fixture.virtual_requests)==5, 'Fixed display mode renegotiated for a margin change'
            web.js("""const margin=document.getElementById('streaming-area-left-number');margin.value='40';margin.dispatchEvent(new Event('change'));return true""")
            web.js("""const size=document.getElementById('streaming-virtual-size');size.value='1440p';
                size.dispatchEvent(new Event('change'));document.getElementById('streaming-apply-quality').click();return true""")
            play(6,wrong=True)
            assert web.js("return document.getElementById('streaming-apply-quality').disabled")=='true'
            wait_for(lambda:web.js("return !document.getElementById('streaming-retry-video').disabled")=='true')
            web.js("document.getElementById('streaming-retry-video').click();return true")
            play(7)
            assert fixture.virtual_requests[-1]['virtualResolution']=='1080p'
            wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled")=='true')
            assert web.js("""const a=document.getElementById('streaming-stage').getBoundingClientRect(),b=document.getElementById('streaming-viewer').getBoundingClientRect();
                const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                return Math.abs(b.left-a.left-64)<1 && (await storage.getSetting('streaming-layout:fixture')).area.landscape.left===64;""")=='true'
            web.js("bcmCompanion.ask=()=>true;document.getElementById('streaming-settings-close').click();document.getElementById('streaming-controls-toggle').click();document.querySelector('[data-command=disconnect]').click();return true")
            wait_for(lambda:web.js("return !document.querySelector('iframe.streaming-stream')")=='true')
            fixture.virtual_requests.clear()
            fixture.virtual_sizes.clear()
            fixture.virtual_realign=False
            # A host whose capture geometry survives isolation should keep the
            # first transport. Start landscape, rotate to portrait, then compare
            # the setup estimate with that settled portrait geometry.
            web.js("""const size=document.getElementById('streaming-virtual-size');size.value='auto';size.dispatchEvent(new Event('change'));
                document.getElementById('streaming-start').click();return true""")
            play(1)
            wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled && !document.querySelector('iframe.streaming-stream').inert")=='true')
            assert len(fixture.virtual_requests)==1
            rotate(390,844)
            play(2)
            wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled")=='true')
            assert fixture.virtual_sizes[-1][0]<fixture.virtual_sizes[-1][1]
            assert len(fixture.virtual_requests)==2
            web.js("""const trigger=document.getElementById('streaming-controls-toggle');
                const r=trigger.getBoundingClientRect();
                if(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)!==trigger)throw Error('Floating button is blocked after rotation');
                trigger.click();document.querySelector('[data-command=disconnect]').click();return true""")
            wait_for(lambda:web.js("return !document.querySelector('iframe.streaming-stream') && !document.getElementById('streaming-start').disabled")=='true')
            assert web.js("return /Estimated display resolution · (\\d+) × (\\d+)/.exec(document.getElementById('streaming-virtual-resolution').textContent).slice(1).map(Number).reduce((a,b)=>a<b)")=='true'
            fixture.virtual_requests.clear()
            fixture.virtual_sizes.clear()
            fixture.virtual_realign=True

            # A final transport failure is reported by the pinned viewer's
            # sibling modal, even while the viewer is inert waiting for video.
            wait_for(lambda:web.js("return !document.getElementById('streaming-start').disabled")=='true')
            web.js("document.getElementById('streaming-start').click();return true")
            wait_for(lambda:web.js("return !!document.querySelector('iframe.streaming-stream')?.contentDocument?.getElementById('modal-parent')")=='true')
            web.js("""const doc=document.querySelector('iframe.streaming-stream').contentDocument;
                const modal=doc.createElement('div');modal.className='modal-video-connect';
                const p=doc.createElement('p');p.textContent='received data channel with label: moonlight.control';
                const log=doc.createElement('div');log.className='modal-video-connect-debug';log.textContent=p.textContent;
                const options=doc.createElement('div');options.className='modal-video-connect-options';
                const show=doc.createElement('button');show.textContent='Show Logs';show.onclick=()=>modal.append(log);
                options.append(show);modal.append(p,options);doc.getElementById('modal-parent').append(modal);
                await new Promise(resolve=>setTimeout(resolve,50));
                const stage=document.getElementById('streaming-stage');
                p.textContent='ice gathering finished';
                const cover=getComputedStyle(stage,'::before');
                if(!stage.classList.contains('streaming-connecting')||cover.position!=='absolute'||cover.backgroundColor==='rgba(0, 0, 0, 0)')
                  throw Error('Missing connection cover');
                stage.querySelector('#streaming-live-status button').click();
                const logs=stage.querySelector('dialog[open]');
                if(!logs?.textContent.includes('moonlight.control'))throw Error('Logs unavailable');
                logs.close();
                p.textContent=log.textContent;
                await new Promise(resolve=>setTimeout(resolve,50));
                if(doc.defaultView.getComputedStyle(p).display!=='none'||!log.innerText.includes('moonlight.control')||
                    doc.defaultView.getComputedStyle(log).display==='none')throw Error('Viewer diagnostics visibility');
                p.textContent='Tried all configured transport options but no connection was possible';return true""")
            wait_for(lambda:web.js("""return !document.querySelector('iframe.streaming-stream') &&
                document.getElementById('streaming-status').textContent.includes('WebRTC could not establish a connection') &&
                !document.getElementById('streaming-start').disabled""")=='true')

            # A serving PC reverting to an old package cannot roll the
            # browser registration back to the legacy worker.
            fixture.bundle = {key:value for key,value in first.items() if key != 'remote-worker.js'}
            fixture.manager = previous_version
            web.js('try { await (await navigator.serviceWorker.getRegistration()).update(); } catch {} return true;')
            web = reopen()
            assert web.version() == VERSION
            assert web.js('return navigator.serviceWorker.controller.scriptURL.endsWith("/remote-worker.js")') == 'true'
            web.window.close()


if __name__ == '__main__':
    Gtk.init()
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    print(f'Remote → {VERSION} preserved pairing, configuration and the browser profile.')
