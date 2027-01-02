"""Streaming WebKitGTK integration smoke test with real IndexedDB and Service Worker."""
from functools import partial
from base64 import urlsafe_b64encode
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
import sys
import ssl
import subprocess

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('WebKit', '6.0')
from gi.repository import Gio, GLib, Gtk, WebKit


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def reply(self, payload):
        body=json.dumps(payload).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data=self.rfile.read(int(self.headers['Content-Length']))
        if self.path.startswith('/bcm/v1/file-upload?') and data==b'test':
            return self.reply({'state':'completed','name':'two'})
        if self.path=='/bcm/v1/streaming-stop' and json.loads(data)=={'restoreInputId':'previous'}:
            self.server.waiting=None
            return self.reply({'active':False})
        if self.path=='/bcm/v1/streaming-start' and json.loads(data)=={'resumeInputId':'previous'}:
            self.server.waiting=None
            self.server.resume_requested=True
            time.sleep(1)
            return self.reply({})
        self.send_error(404)

    def do_GET(self):
        if hasattr(self.server,'waiting') and self.path in ('/bcm/v1/status','/bcm/v1/streaming-displays'):
            return self.reply(dict(protocol=1,streaming=True,session='wayland',scopes=['streaming'],
                displayRecovery='clear',waitingStream=self.server.waiting,displays=[],layouts={'profiles':[]}))
        if self.path == '/bcm-streaming/geometry-fixture.html':
            body = b'<!doctype html><div id="root"><video class="video-stream"></video><div id="input"></div></div>'
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def wait_for(predicate, seconds=17):
    deadline = time.monotonic() + seconds
    context = GLib.MainContext.default()
    while time.monotonic() < deadline:
        while context.pending():
            context.iteration(False)
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError('Timed out waiting for browser state')


def check_sequence_cards(page, run):
    for width,theme in ((390,'light'),(820,'dark')):
        page.set_default_size(width,760)
        wait_for(lambda:run('return String(innerWidth)')==str(width))
        assert run("""
          const host=document.createElement('section'),root=document.documentElement;
          const previous=root.dataset.theme;
          document.body.append(host);
          host.style.cssText='position:fixed;inset:0;padding:16px;overflow:auto;z-index:2000';
          root.dataset.theme='"""+theme+"""';
          try{
            const row={kind:'profile',event:'desktop',id:'a',local:true,enabled:true,
              name:'Prepare the living room TV and change the default audio device',
              steps:[{id:'one',name:'Mute',delay:2}],history:[{at:'Today',result:'Completed'}]};
            await bcmCompanion.actions(host,async()=>({items:[row],events:{desktop:'Desktop Mode entered'},
              actions:[{id:'one',name:'Mute'}],conditions:{desktop:'Desktop Mode is active'}}),'profile');
            const card=host.querySelector('.sequence-row'),copy=card.querySelector('.sequence-row-body'),
              buttons=card.querySelector('.automation-controls'),folds=card.querySelectorAll('details');
            if(folds.length!==2||card.scrollWidth>card.clientWidth+1)return false;
            if(innerWidth<500&&(copy.clientWidth<card.clientWidth*.9||
                buttons.getBoundingClientRect().bottom>copy.getBoundingClientRect().top+1))return false;
            for(const fold of folds){
              if(fold.open)return false;
              fold.firstChild.click();
              if(!fold.open||fold.firstChild.getBoundingClientRect().height>54)return false;
            }
            return card.scrollWidth<=card.clientWidth+1;
          }finally{host.remove();root.dataset.theme=previous;}
        """)=='true'
    page.set_default_size(390,760)
    wait_for(lambda:run('return String(innerWidth)')=='390')


def check_preference_transaction(run):
    assert run("""
      const version=document.querySelector('[name=bcm-remote-build]').content;
      const store=await import('./storage.js?b='+version);
      const {equal}=await import('./model.js?b='+version);
      const pc=await store.putPC({id:'prefs-fixture',device:'device',endpoint:'https://fixture.test',
        quickAccess:['settings'],draft:{value:1}});
      try {
        const updated=await store.putPC({...pc,draft:{value:2},pendingPush:{id:'pending'}});
        const saved=await store.patchPreferences(pc,{quickAccess:['microphone']},equal);
        const duplicate=await store.patchPreferences(pc,{quickAccess:['microphone']},equal);
        return saved.draft.value===2&&saved.pendingPush.id==='pending'&&
          saved.serial===updated.serial+1&&duplicate.serial===saved.serial;
      }finally{await store.removePC(pc.id);}
    """)=='true'


def check_game_art(run):
    assert run("""
      const root=document.createElement('div');
      root.id='game-art-fixture';
      document.querySelector('main').append(root);
      const canvas=document.createElement('canvas');
      canvas.width=24;canvas.height=12;
      canvas.getContext('2d').fillRect(0,0,24,12);
      const art=canvas.toDataURL('image/jpeg');
      bcmCompanion.monitor(root,async()=>({rows:[],game:{name:'Fixture game',minutes:1,art}}),
        ()=>({hidden:['status'],metrics:[]}),()=>{});
      return true;
    """)=='true'
    try:
        wait_for(lambda:run("""return document.querySelector('#game-art-fixture img')?.naturalWidth===24""")=='true')
        assert run("""return document.querySelector('#game-art-fixture img').src.startsWith('blob:')""")=='true'
    finally:
        run("document.getElementById('game-art-fixture').remove();return true;")


def check_context_guide(run, topic, phrase):
    assert run(f"""document.querySelector('#open-guide').click();
      const guide=document.querySelector('#bcm-guide');
      const correct=guide.querySelector('select').value==='{topic}' &&
        guide.querySelector('article').textContent.includes('{phrase}');
      guide.close();
      await new Promise(resolve=>guide.addEventListener('close',resolve,{{once:true}}));
      return correct;
    """) == 'true', topic


def check_display_scale(run):
    assert run("""
      const version=document.querySelector('[name=bcm-remote-build]').content;
      const {displaysPage,hdmiCecPanel}=await import('./ui.js?b='+version);
      const state={connection:'Online',hdmiCec:{status:'enabled',actionsAvailable:true,supportedOperations:['active-source']}};
      for (const scope of ['configuration','control']) {
        const panel=hdmiCecPanel({scopes:[scope]},state,{});
        if(panel.textContent.includes('Power On TV') || panel.textContent.includes('Select Input')!==(scope==='control') ||
           panel.textContent.includes('Disable HDMI-CEC')!==(scope==='configuration'))throw Error('Incorrect CEC controls');
      }
      const draft={displays:{Desk:{description:'',outputs:{
        'DP-1':{enabled:true,scale:1.333333},
        'DP-2':{enabled:true},
        'DP-3':{enabled:false},
      }}}};
      const inventory=[
        {name:'DP-1',currentMode:'1920x1080@60',scale:1.333333},
        {name:'DP-2',currentMode:'1920x1080@60',scale:1.25},
      ];
      const page=displaysPage({draft,scopes:['configuration']},
        {connection:'Offline',displays:inventory},{edit:async edit=>edit(draft)});
      const scale=page.querySelector('select[aria-label="Scale for DP-1"]');
      const omitted=page.querySelector('select[aria-label="Scale for DP-2"]');
      if(scale.selectedOptions[0].textContent!=='133.3333%'||
        omitted.selectedOptions[0].textContent!=='Unchanged')throw Error('Incorrect scale option');
      const live=[...page.querySelectorAll('h2')].find(heading=>heading.textContent==='Live layout inventory');
      if(!live.closest('.card').textContent.includes('133.3333%'))throw Error('Missing live scale');
      if(!page.querySelector('[data-layout-output="DP-1"]').getAttribute('aria-label').includes('133.3333%'))
        throw Error('Missing layout preview scale');
      const setting=label=>page.querySelector('select[aria-label="'+label+' for DP-1"],input[aria-label="'+label+' for DP-1"]');
      setting('HDR').value='false';
      setting('Replica of').value=':';
      setting('Replica of').dispatchEvent(new Event('input'));
      if(setting('Primary').disabled || !setting('Replica of').querySelector('[value="DP-3"]').disabled)
        throw Error('Incorrect mirror sources');
      const target=page.querySelector('[data-layout-output="DP-1"]');
      target.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));
      if(setting('Horizontal position').value!=='-10' || setting('Vertical position').value!=='0')
        throw Error('Position fields diverged from preview');
      [...page.querySelectorAll('button')].find(button=>button.textContent==='Save profile').click();
      const outputs=draft.displays.Desk.outputs;
      return outputs['DP-1'].hdr===false&&outputs['DP-1'].mirror===''&&outputs['DP-1'].position==='-10,0'&&
        outputs['DP-1'].scale===1.333333&&Object.keys(outputs['DP-2']).join(',')==='enabled'&&
        Object.keys(outputs['DP-3']).join(',')==='enabled'&&outputs['DP-3'].enabled===false;
    """) == 'true'


def main():
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from remote.build import site_files
    with tempfile.TemporaryDirectory() as site:
        directory = Path(site)
        for name, data in site_files().items():
            path = directory/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
        exercise_site(directory)


def exercise_site(directory, *, bootstrap_only=False):
    try:
        http = ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticHandler, directory=directory))
    except PermissionError as error:
        raise SystemExit('WebKitGTK smoke test requires permission to listen on loopback.') from error
    threading.Thread(target=http.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{http.server_port}/'
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        Gtk.init()
        session = WebKit.NetworkSession.new(str(Path(work)/'data'),str(Path(work)/'cache'))
        view = WebKit.WebView(network_session=session)
        page = Gtk.Window(default_width=390, default_height=760)
        page.set_child(view)
        page.present()

        def run(script, seconds=17):
            result = []
            def complete(widget, reply):
                try:
                    value = widget.call_async_javascript_function_finish(reply)
                    result.append(value.to_string())
                except GLib.Error as error:
                    result.append(error)
            view.call_async_javascript_function(script, -1, None, None, None, None, complete)
            wait_for(lambda: result, seconds=seconds)
            if isinstance(result[0], Exception):
                raise result[0]
            return result[0]

        def loaded():
            wait_for(lambda: not view.is_loading())
            wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Dashboard')

        if bootstrap_only:
            view.get_user_content_manager().add_script(WebKit.UserScript.new('''
              window.bootstrapFailures=[];
              addEventListener('error',e=>bootstrapFailures.push(e.message||e.target.tagName),true);
              addEventListener('unhandledrejection',()=>bootstrapFailures.push('unhandled rejection'));
            ''',WebKit.UserContentInjectedFrames.TOP_FRAME,WebKit.UserScriptInjectionTime.START,None,None))
        view.load_uri(url)
        loaded()
        if bootstrap_only:
            failures=run('await new Promise(r=>setTimeout(r,500));return JSON.stringify(bootstrapFailures)')
            assert failures=='[]',failures
            page.destroy()
            http.shutdown()
            http.server_close()
            return
        if os.getenv('BC_STREAM_REOPEN_TEST'):
            run("""
              const store=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
              await store.putPC({id:'reopen',name:'Test',endpoint:location.origin,device:'a'.repeat(32),
                scopes:['streaming'],token:'z'.repeat(43)});
              await store.putSetting('streaming:reopen',true);
              await store.putSetting('selected','reopen');
              return true;
            """)
            for theme in ('light','dark','auto'):
                http.waiting={'inputId':'previous','remainingMs':37000}
                run("""const store=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                  await store.putSetting('theme','"""+theme+"""');return true;""")
                view.load_uri(url+'?reopen='+theme+'#streaming')
                # The previous document can still show its own waiting panel.
                wait_for(lambda:not view.is_loading() and run("return location.search")==f'?reopen={theme}')
                wait_for(lambda:run("return !!document.querySelector('#streaming-waiting:not([hidden])')")=='true')
                assert run("return document.documentElement.dataset.theme")=='dark'
                assert run("return document.querySelector('#streaming-countdown').textContent.includes('37 s')")=='true'
                if theme=='light':
                    http.waiting={'owner':False,'restoreId':'previous','remainingMs':37000}
                    run("window.dispatchEvent(new Event('focus'));return true")
                    wait_for(lambda:run("return document.querySelector('#streaming-resume').hidden&&document.querySelector('#streaming-status').textContent.includes('another device')")=='true')
                    assert run("return document.documentElement.dataset.theme")=='light'
                    assert run("return !document.querySelector('#streaming-restore').disabled")=='true'
                    run("document.querySelector('#streaming-restore').click();return true;")
                    wait_for(lambda:run("return !!document.querySelector('#streaming-start:not([hidden])')")=='true')
                    assert http.waiting is None
                    http.waiting={'inputId':'previous','remainingMs':1200}
                    run("window.dispatchEvent(new Event('focus'));return true;")
                    wait_for(lambda:run("return !!document.querySelector('#streaming-waiting:not([hidden])')")=='true')
                    assert run("return document.documentElement.dataset.theme")=='dark'
                    http.waiting={'restoring':True}
                    wait_for(lambda:run("return document.querySelector('#streaming-status').textContent.includes('Restoring')")=='true')
                    assert run("return document.documentElement.dataset.theme")=='dark'
                    http.waiting=None
                    run("window.dispatchEvent(new Event('focus'));return true;")
                    wait_for(lambda:run("return !!document.querySelector('#streaming-start:not([hidden])')")=='true')
                    assert run("return document.documentElement.dataset.theme")=='light'
                    http.waiting={'inputId':'previous','remainingMs':37000}
                    run("window.dispatchEvent(new Event('focus'));return true;")
                    wait_for(lambda:run("return !!document.querySelector('#streaming-waiting:not([hidden])')")=='true')
                http.resume_requested=False
                run("""window.RTCPeerConnection??=function(){};
                   window.dispatchEvent(new Event('focus'));return true;""")
                wait_for(lambda:run("return !document.querySelector('#streaming-resume').disabled")=='true')
                run("document.querySelector('#streaming-resume').click();return true;")
                wait_for(lambda:http.resume_requested)
                assert run("""return [...document.querySelectorAll('[name=theme-color]')].every(m=>m.content==='#090a0f')&&
                  document.querySelector('[name=apple-mobile-web-app-status-bar-style]').content==='black-translucent'&&
                  getComputedStyle(document.body).backgroundColor==='rgb(9, 10, 15)'""")=='true'
                wait_for(lambda:run("return document.documentElement.classList.contains('streaming-active')")=='false')
                assert run("return document.documentElement.dataset.theme")==theme
                assert run("""const store=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                  return await store.getSetting('theme')""")==theme
            print('Reopen, restore, expiry, resume request and theme transition passed')
            return
        if os.getenv('BC_STREAM_IDLE_TEST'):
            assert run("""
              const build=document.querySelector('[name=bcm-remote-build]').content;
              const {streamingStage,icon}=await import('./ui.js?b='+build);
              const {trackStreamingControls}=await import('./streaming-controls.js?b='+build);
              const stage=streamingStage({}),life=new AbortController();
              document.body.append(stage);stage.hidden=false;
              const controls=trackStreamingControls(stage,life.signal,{icon});
              const closed=streamingStage({});document.body.append(closed);closed.hidden=false;
              const collapsed=trackStreamingControls(closed,life.signal,{icon});
              const area=stage.querySelector('#streaming-controls-area');
              controls.toggle();stage.querySelector('#streaming-shortcuts [data-command=bar]').click();
              await new Promise(resolve=>setTimeout(resolve,5300));
              for(let i=0;i<6;i++){
                await new Promise(resolve=>setTimeout(resolve,20000));
                controls.refresh();controls.update({});
                collapsed.refresh();collapsed.update({});
                closed.dispatchEvent(new Event('streaming-viewport'));
                if(collapsed.mode!=='collapsed'||!closed.querySelector('#streaming-function-bar').hidden)
                  throw Error('Collapsed Function Bar reopened');
                stage.dispatchEvent(new Event('streaming-viewport'));
                if(!area.hasAttribute('data-asleep')||controls.mode!=='bar')throw Error('Unexpected wake');
              }
              life.abort();stage.remove();closed.remove();return true;
            """,seconds=145)=='true'
            print('120 s idle passed')
            return
        assert run("""
          const build=document.querySelector('[name=bcm-remote-build]').content;
          const {actionSearch,dashboard,streamingPage,chrome}=await import('./ui.js?b='+build);
          const nav=()=>[...document.querySelectorAll('#navigation>*')].map(e=>e.hash||'|').join(',');
          chrome('dashboard',false,{scopes:['file-transfer','steam-view','automation']},{fileTransfer:true});
          if(nav()!=='#dashboard,|,#file-transfer,#steam-library,|,#launcher,|,#settings')throw Error('Steam placement '+nav());
          chrome('dashboard',false,{scopes:[]},{});
          if(nav()!=='#dashboard,|,#settings')throw Error('Empty groups '+nav());
          const pc={id:'fixture',endpoint:location.origin,scopes:['control','file-transfer'],favorites:[]};
          const state={connection:'Online',fileTransfer:true,actionGroups:[{id:'steam',entries:[
            {id:'steam-0123456789ab',name:'Open Library',component:'steam',runnable:true}]}]};
          let called;
          actionSearch(()=>pc,()=>state,{action:a=>called=a.name,toggleFavorite:(id,on)=>{
            pc.favorites=on?[{id}]:[];
            document.querySelector('#action-search-dialog').dispatchEvent(new Event('actions-update'));
          }},true);
          const dialog=document.querySelector('#action-search-dialog');
          const search=q=>{const el=dialog.querySelector('input');el.value=q;el.dispatchEvent(new Event('input'));};
          if(dialog.querySelector('[data-favorite]')||dialog.querySelector('h2').textContent!=='Actions')return false;
          search('library');dialog.querySelector('[data-favorite]').click();search('');
          if(!dialog.querySelector('[data-favorite][aria-pressed=true]'))return false;
          dialog.querySelector('[data-favorite]').click();
          if(dialog.querySelector('[data-favorite]'))return false;
          search('library');dialog.querySelector('.search-run').click();
          if(called!=='Open Library')return false;
          const page=streamingPage({});
          const labels=[...page.querySelectorAll('#streaming-long-press option')].map(o=>o.textContent);
          if(labels.join('|')!=='Open Quick Menu|Open Function Bar|Open Keyboard|Open Gamepad|Open App Launcher|Open Steam Controls|Open Actions|Open Select Audio|Open File Transfer|None')return false;
          const home=dashboard({...pc,quickAccess:['file-transfer','file-transfer-menu']},state,{});
          if(home.querySelector('.quick a[href="#file-transfer"]')?.textContent!=='File Transfer Menu')return false;
          const menu=home.querySelector('.quick a[href="#file-transfer"] path');
          if(menu?.getAttribute('d')!==bcmCompanion.paths['file-transfer'])return false;
          [...home.querySelectorAll('button')].find(b=>b.getAttribute('aria-label')==='Edit Quick Access').click();
          const editor=document.querySelector('#quick-editor');
          const file=editor.querySelector('[data-quick-choice="file-transfer"]');
          if(file.closest('section').querySelector('h3').textContent!=='Quick Controls')return false;
          editor.close();
          home.querySelector('.quick button').click();
          const picker=document.querySelector('#quick-picker'),files=picker.querySelector('input[type=file]');
          const selected=new DataTransfer();
          for(const name of ['one','two'])selected.items.add(new File(['test'],name));
          files.files=selected.files;files.dispatchEvent(new Event('change'));
          if(picker.querySelectorAll('.file-row').length!==2||picker.querySelector('#incoming-files'))return false;
          const panel=picker.querySelector('#file-transfer-panel'),card=panel.querySelector('.card');
          if(card.clientWidth<panel.clientWidth*.9||!card.querySelector('.file-row button[aria-label]'))return false;
          picker.querySelector('.file-row button').click();
          if(picker.querySelectorAll('.file-row').length!==1)return false;
          [...picker.querySelectorAll('button')].find(b=>b.textContent==='Send Files').click();
          for(let i=0;i<50&&!picker.querySelector('output').textContent.includes('saved');i++)
            await new Promise(resolve=>setTimeout(resolve,20));
          if(picker.querySelector('.file-row')||!picker.querySelector('output').textContent.includes('saved'))return false;
          picker.close();return true;
        """)=='true'
        assert run((Path(__file__).resolve().parents[2]/'tests/ui_interactions.js').read_text())=='true'
        check_sequence_cards(page,run)
        check_game_art(run)
        check_preference_transaction(run)
        check_display_scale(run)
        assert run('await navigator.serviceWorker.ready; return "ready"') == 'ready'
        wait_for(lambda: run('return !!navigator.serviceWorker.controller') == 'true')
        assert run("""
          const host=document.createElement('div');
          document.body.append(host);
          host.className='dash-panels';
          try {
            const row={name:'Memory',value:'50%',percent:50,group:'memory'};
            let missing=false;
            bcmCompanion.monitor(host,async()=>{
              if(missing)throw Error('offline');
              return {rows:[row],game:{name:'Example Game',minutes:24}};
            },()=>({hidden:[]}));
            await new Promise(resolve=>setTimeout(resolve,300));
            if(!host.querySelector('[data-panel=status] progress'))return 'missing first sample';
            if(!host.querySelector('[data-panel=game]')?.textContent.includes('Example Game'))return 'missing game';
            const meter=host.querySelector('[data-panel=status] progress');
            const height=host.offsetHeight;
            for(const offline of [true,false,true,false]){
              missing=offline;
              row.percent++;
              document.dispatchEvent(new Event('visibilitychange'));
              await new Promise(resolve=>setTimeout(resolve,80));
              if(meter!==host.querySelector('[data-panel=status] progress')||height!==host.offsetHeight||
                 meter.closest('[data-panel]').classList.contains('sample-missing')!==missing||
                 !missing&&meter.value!==row.percent)return 'unstable dashboard '+offline;
            }
            host.className='';
            const choices={items:[{id:'old-app',kind:'launch',name:'Saved Game',app:'legacy-game',enabled:true,registered:true,local:true,steps:[]}],
              events:{desktop:'Desktop Mode entered','stream+':'Streaming started','device+':'Device connected'},deviceTypes:{any:'Any device type',Controller:'Controller',Mouse:'Mouse'},
              zone:'UTC',actions:[{id:'one',group:'Audio',name:'Volume',safeAudio:true},{id:'two',group:'Apps',name:'Viewer'}]};
            const saved=[];
            const request=async data=>{
              if(['save','enable','disable'].includes(data.op)){saved.push(data);return {message:'Saved'};}
              if(data.op==='apps')return {apps:[{id:'steam-220',name:'Saved Game',kind:'Game',legacyIds:['legacy-game']},
                                               {id:'app-test',name:'KDE App',kind:'App'}]};
              if(data.op==='targets')return {targets:{pad:'DualSense'}};
              return choices;
            };
            const click=label=>[...host.querySelectorAll('button')].find(n=>n.textContent===label).click();
            const pick=(menu,key)=>{menu.value=key;menu.dispatchEvent(new Event('change'));};
            await bcmCompanion.actions(host,request,'launch');
            const savedSearch=host.querySelector('input[aria-label="Search apps and games"]');
            savedSearch.value='no match';savedSearch.dispatchEvent(new Event('input'));
            if(!host.querySelector('.saved-app-results .automation-entry').hidden)return 'saved search failed';
            if(host.querySelector('.app-results button')||savedSearch.spellcheck)return 'unified search failed';
            savedSearch.value='';savedSearch.dispatchEvent(new Event('input'));
            const type=host.querySelector('select[aria-label=Type]');
            pick(type,'App');
            if(!host.querySelector('.saved-app-results .automation-entry').hidden)return 'saved type';
            pick(type,'Game');
            if(host.querySelector('.saved-app-results .automation-entry').hidden)return 'saved game';
            pick(host.querySelector('select[aria-label=Applications]'),'all');
            pick(type,'');
            if(host.querySelectorAll('.app-results button').length!==3)return 'duplicate save offered';
            host.querySelector('[title="Save as action"]').click();
            await new Promise(resolve=>setTimeout(resolve,0));
            if(saved.length!==1||saved[0].app!=='app-test'||!saved[0].register)return 'launcher registration failed';
            saved.length=0;
            await bcmCompanion.actions(host,request,'launch',false,true);
            if(host.querySelector('[role=tab]')||host.textContent.includes('Save as action')||host.textContent.includes('Delete')||
               host.querySelectorAll('.app-results [data-launch]').length!==2)return 'quick launcher leaked tools';
            const originalConfirm=bcmCompanion.ask;
            try{
              bcmCompanion.ask=()=>true;
              const rejected=async data=>{
                if(data.op==='launch')throw Error('Launch refused');
                return request(data);
              };
              await bcmCompanion.actions(host,rejected,'launch',false,true);
              pick(host.querySelector('select[aria-label=Applications]'),'all');
              const row=host.querySelectorAll('.app-results .automation-entry')[1];
              row.querySelector('[data-launch]').click();
              await Promise.resolve();
              if(!row.textContent.includes('Launching'))return 'missing pending launch';
              await new Promise(resolve=>setTimeout(resolve,0));
              if(!row.textContent.includes('Failed')||row.querySelector('button').disabled)return 'launch retry unavailable';
              const noInput=bcmCompanion.deviceForm({output:[{id:'one',available:true,label:'Speaker'}],input:[]},()=>{});
              if(noInput.querySelectorAll('select').length!==1||!noInput.textContent.includes('No audio input'))return 'missing input fallback';
            }finally{bcmCompanion.ask=originalConfirm;}
            for(const kind of ['routine','schedule','profile']){
              await bcmCompanion.actions(host,request,kind);
              click('Add '+(kind==='profile'?'automation':kind));
              host.querySelector('input').value='Example';
              if(kind==='routine')click('Add step');
              if(kind==='schedule'){
                pick(host.querySelectorAll('select')[0],'daily');
                host.querySelector('input[placeholder="HH:MM"]').value='08:30';
              }
              if(kind==='profile'){
                pick(host.querySelectorAll('select')[0],'stream+');
                if(host.querySelector('option[value=two]'))return 'unsafe action offered';
              }
              const actions=[...host.querySelectorAll('select')].filter(s=>s.querySelector('option[value=one]'));
              actions.forEach((s,i)=>pick(s,i?'two':'one'));
              if(kind==='routine')click('↓');
              click(kind==='routine'?'Save as action':'Save');
              await new Promise(resolve=>setTimeout(resolve,0));
            }
            if(saved.length!==3||!saved[0].register||saved[0].steps[0].id!=='two'||saved[1].repeat!=='daily'||
              saved[2].event!=='stream+')return 'wrong editor payload';
            await bcmCompanion.actions(host,request,'profile');
            click('Add automation');
            host.querySelector('input').value='Controller profile';
            pick(host.querySelectorAll('select')[0],'device+');
            pick(host.querySelectorAll('select')[1],'selected');
            pick(host.querySelectorAll('select')[2],'Controller');
            await new Promise(resolve=>setTimeout(resolve,0));
            const source=host.querySelector('input[value=pad]');
            if(!source)return 'controller sources missing';
            source.click();
            pick(Array.from(host.querySelectorAll('select')).find(s=>s.querySelector('option[value=one]')),'one');
            click('Save');
            if(saved[3]?.targets[0]!=='pad'||saved[3].deviceType!=='Controller')return 'controller source lost';
            choices.events['wake-selected']='Selected device reconnects';
            choices.items=[{id:'wake-rule',name:'After wake',kind:'profile',event:'wake-selected',deviceType:'Controller',targets:['pad'],
              steps:[{id:'one',name:'Volume'}],enabled:false,risk:true}];
            await bcmCompanion.wakeAutomations(host,request);
            const previousConfirm=bcmCompanion.ask;
            try {
              bcmCompanion.ask=()=>false;
              host.querySelector('[role=switch][aria-label="Enable After wake"]').click();
              await Promise.resolve();
              if(saved.length!==4)return 'cancelled wake rule was enabled';
              bcmCompanion.ask=()=>true;
              await new Promise(resolve=>setTimeout(resolve,0));
              host.querySelector('[role=switch][aria-label="Enable After wake"]').click();
              await Promise.resolve();
              if(!saved[4]?.confirm || saved[4].op!=='enable'||saved[4].id!=='wake-rule')return 'wake review lost';
            } finally {bcmCompanion.ask=previousConfirm;}
            return 'ok';
          }finally{host.remove();}
        """) == 'ok'
        root = Path(__file__).resolve().parents[2]
        sys.path.insert(0,str(root/'sources'))
        from remote_access import qr_matrix

        cert, key = Path(work)/'fixture.crt', Path(work)/'fixture.key'
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=localhost.localdomain','-addext','subjectAltName=DNS:localhost.localdomain',
                        '-out',str(cert),'-keyout',str(key)],check=True,capture_output=True)
        https = ThreadingHTTPServer(('127.0.0.1',0),partial(StaticHandler,directory=directory))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert,key)
        https.socket = tls.wrap_socket(https.socket,server_side=True)
        worker = threading.Thread(target=https.serve_forever,daemon=True)
        worker.start()
        session.allow_tls_certificate_for_host(Gio.TlsCertificate.new_from_file(str(cert)),'localhost.localdomain')
        tls_url = f'https://localhost.localdomain:{https.server_port}/'
        view.load_uri(tls_url)
        loaded()
        payload = {'endpoint':tls_url.rstrip('/'),'name':'QR Fixture',
                   'mac':'','code':'a'*43}
        fragment = urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
        matrix = qr_matrix(tls_url + '#pair=' + fragment)
        assert matrix, 'libqrencode is required for the camera fixture'
        run("location.hash='#settings';return true;")
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Settings')
        assert run("""return document.querySelectorAll('#navigation a[href="#settings"]').length === 1 &&
          !document.querySelector('#navigation a[href="#tools"], #wake-on-lan-info') &&
          !document.querySelector('#settings-host').children.length""") == 'true'
        run('const matrix = ' + json.dumps(matrix) + '''
          const camera = document.createElement('canvas');
          camera.style.cssText = 'position:fixed;left:0;top:0;width:8px;height:8px;pointer-events:none';
          document.body.append(camera);
          const size = camera.width = camera.height = (matrix.length + 8) * 7;
          const draw = camera.getContext('2d');
          const frame = () => {
            draw.fillStyle = '#fff';
            draw.fillRect(0,0,size,size);
            draw.fillStyle = '#000';
            matrix.forEach((row,y) => row.forEach((bit,x) => {
              if (bit) draw.fillRect((x+4)*7,(y+4)*7,7,7);
            }));
          };
          frame();
          await new Promise(resolve=>requestAnimationFrame(resolve));
          const stream = camera.captureStream(12);
          const track = stream.getVideoTracks()[0];
          const timer = setInterval(() => {
            if (!stream.active) { clearInterval(timer); camera.remove(); return; }
            frame();
            track.requestFrame?.();
          },90);
          window.cameraFixture = stream;
          window.qrImageFixture = camera;
          Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async () => stream},configurable:true});
          [...document.querySelectorAll('button')].find(button => button.textContent === 'Scan QR code').click();
          return true;
        ''')
        try:
            wait_for(lambda: 'Pair with QR Fixture' in run('return document.querySelector("main").innerText'))
        except AssertionError as error:
            raise AssertionError(run("""const v=document.querySelector('.scanner video');
              return JSON.stringify({message:document.querySelector('.scanner [role=status]')?.textContent,
              ready:v?.readyState,width:v?.videoWidth,playing:!v?.paused,
              active:window.cameraFixture?.active,banner:document.querySelector('#banner').textContent});""")) from error
        assert run('return window.cameraFixture.active') == 'false'
        assert 'Pairing code' not in run('return document.querySelector("main").innerText')
        run("""
          const button = text => [...document.querySelectorAll('button')].find(item => item.textContent === text);
          button('Use another invitation').click();
          navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('Denied', 'NotAllowedError'); };
          button('Scan QR code').click();
          return true;
        """)
        wait_for(lambda: 'Camera access was denied.' in run('return document.querySelector(".scanner").innerText'))
        assert run('return document.querySelector("input[data-qr-image=photo]").getAttribute("capture")') == 'environment'
        run("""
          const blob = await new Promise(resolve => window.qrImageFixture.toBlob(resolve));
          const files = new DataTransfer();
          files.items.add(new File([blob],'pairing.png',{type:'image/png'}));
          const picker = document.querySelector('input[data-qr-image=file]');
          picker.files = files.files;
          picker.dispatchEvent(new Event('change'));
          return true;
        """)
        wait_for(lambda: 'Pair with QR Fixture' in run('return document.querySelector("main").innerText'))
        assert run('return !document.querySelector(".scanner")') == 'true'
        run("""
          const button = text => [...document.querySelectorAll('button')].find(item => item.textContent === text);
          button('Use another invitation').click();
          button('Scan QR code').click();
          const photo = document.createElement('canvas');
          photo.width = 4480; photo.height = 2900;
          const draw = photo.getContext('2d');
          draw.fillStyle = '#aaa'; draw.fillRect(0,0,4480,2900);
          draw.translate(4070,280); draw.rotate(Math.PI/2);
          draw.imageSmoothingEnabled = false;
          draw.drawImage(window.qrImageFixture,0,0,172,172);
          const blob = await new Promise(resolve => photo.toBlob(resolve,'image/jpeg',.84));
          const files = new DataTransfer();
          files.items.add(new File([blob],'photo.jpg',{type:'image/jpeg'}));
          const picker = document.querySelector('input[data-qr-image=photo]');
          picker.files = files.files;
          picker.dispatchEvent(new Event('change'));
          return true;
        """)
        wait_for(lambda: 'Pair with QR Fixture' in run('return document.querySelector("main").innerText'))
        view.load_uri(url)
        loaded()
        https.shutdown()
        worker.join(timeout=3)
        https.server_close()
        run("location.hash='#settings';return true;")
        wait_for(lambda: 'Scan the Manager QR with your device camera' in run('return document.querySelector("main").innerText'))
        assert run('return ![...document.querySelectorAll("button")].some(b=>b.textContent==="Scan QR code")') == 'true'
        payload['endpoint'] = url.rstrip('/')
        external = urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
        run(f"location.hash={json.dumps('pair=' + external)};return true;")
        wait_for(lambda: 'Pair with QR Fixture' in run('return document.querySelector("main").innerText'))
        assert 'Pairing code' not in run('return document.querySelector("main").innerText')
        del payload['code']
        manual = urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
        run(f"location.hash={json.dumps('pair=' + manual)};return true;")
        wait_for(lambda: 'Pairing code' in run('return document.querySelector("main").innerText'))
        assert run('return location.hash') == '#settings'
        run("location.hash='#dashboard';return true;")
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Dashboard')
        seeded = '''
          const store = await import('./storage.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
          const model = await import('./model.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
          const cfg = {preferred:'steam',controllerSync:false,
              controllers:Object.fromEntries(model.KINDS.map(kind => [kind,{}])), keyboard:{}, displays:{}};
          const snap = {manager:'fixture', glyphs:{}, defaults:cfg.controllers,
            catalog:{selectable:['target:builtin:AudioCycle','target:builtin:VolumeUp'],
              targets:[{target:'builtin:AudioCycle',label:'Cycle audio output',aliases:['Cycle']},
                {target:'builtin:VolumeUp',label:'Volume up'}],groups:[]},
            controllers:Object.fromEntries(model.KINDS.map(kind => [kind,{buttons:['VIEW','A']}]))};
          await store.putPC({id:'alpha',name:'Alpha',endpoint:'https://alpha.example.test:8766',
              base:cfg,draft:cfg,snapshot:snap,autoSync:false,favorites:[],scopes:['clipboard','control','configuration'],
              displayInventory:[
                {name:'DP-1',monitorKey:'1'.repeat(64),enabled:true,primary:true,position:'0,0',currentMode:'2560x1440@60',scale:1.5},
                {name:'DP-2',monitorKey:'2'.repeat(64),enabled:true,position:'1707,0',modes:[{value:'1920x1080@60'},{value:'1920x1080@75.5'}],currentMode:'1920x1080@60',scale:1,orientation:'left'},
                {name:'DP-3',monitorKey:'3'.repeat(64),enabled:false,position:'0,0',currentMode:'1920x1080@60'}]});
          await store.putPC({id:'beta',name:'Beta',endpoint:'https://beta.example.test:8766',
              base:cfg,draft:cfg,snapshot:snap,autoSync:false,favorites:[],scopes:[]});
          await store.putSetting('selected','alpha');
          return 'seeded';
        '''
        assert run(seeded) == 'seeded'
        # Stop the HTTP origin before opening the app again.
        http.shutdown()
        http.server_close()
        view.load_uri(url)
        loaded()
        page.set_default_size(320,740)
        wait_for(lambda: run("return innerWidth") == '320')
        assert run("""const control = document.querySelector('#open-guide');
          const search = document.querySelector('#search-actions');
          const wasHidden = search.hidden;
          search.hidden = false;
          const fits = document.querySelector('#mobile-menu').getBoundingClientRect().right <= innerWidth;
          search.hidden = wasHidden;
          control.click();
          const dialog = document.querySelector('#bcm-guide');
          const picker = dialog.querySelector('select');
          picker.value = 'remote-streaming';
          picker.dispatchEvent(new Event('change'));
          document.documentElement.dataset.theme = 'dark';
          const dark = getComputedStyle(dialog).backgroundColor;
          document.documentElement.dataset.theme = 'light';
          const light = getComputedStyle(dialog).backgroundColor;
          const works = fits && dialog.open && dark !== light && dialog.scrollWidth === dialog.clientWidth &&
            dialog.querySelector('article').textContent.includes('Start Streaming') && picker.options.length === 19 && [...picker.options].some(o=>o.value==='remote-microphone') &&
            ['steam','moving-between-pages','apps--automation','devices--wake','shortcuts','https-and-compatibility','notifications','android-launcher-shortcuts','external-integrations']
              .every(id=>[...picker.options].some(option=>option.value===id));
          if(!works)throw Error(JSON.stringify({fits,dark,light,w:dialog.scrollWidth,c:dialog.clientWidth,children:[...dialog.children].map(c=>[c.className,c.clientWidth,c.scrollWidth]),topics:picker.options.length}));
          dialog.close();
          document.documentElement.dataset.theme = 'auto';
          return works;
        """) == 'true'
        run("location.hash='#settings';return true;")
        wait_for(lambda: run("return document.querySelector('#saved-aliases input')?.value") == 'Cycle')
        assert run("""const alias=document.querySelector('#saved-aliases .alias-fields input');
          alias.closest('details').open=true;
          for(const theme of ['light','dark']){
            document.documentElement.dataset.theme=theme;
            alias.click();
            if(!alias.readOnly || alias.disabled || alias.selectionEnd!==5 ||
               alias.getBoundingClientRect().right>innerWidth || !alias.clientWidth) return false;
          }
          document.documentElement.dataset.theme='auto';
          location.hash='#dashboard';
          return true;""") == 'true'
        wait_for(lambda: run("return !!document.querySelector('.pc-summary')") == 'true')
        page.set_default_size(390,760)
        wait_for(lambda: run("return innerWidth") == '390')
        assert run("return document.querySelector('.pc-summary h2')?.textContent") == 'Alpha'
        assert run("return [...document.querySelectorAll('.quick a')].every(link=>link.querySelector('svg') && link.textContent.trim())") == 'true'
        run("""
          document.querySelector('.quick').closest('.card').querySelector('button').click();
          const quick = document.querySelector('dialog[aria-label="Edit Quick Access"]');
          quick.querySelector('button[aria-label="Move Devices & Wake up"]').click();
          const clipboard = quick.querySelector('[data-quick-choice="clipboard"] input');
          clipboard.click();
          const keys=()=>[...quick.querySelectorAll('[data-quick-order]')].map(row=>row.dataset.quickOrder);
          if(keys().includes('clipboard'))throw Error('Disabled entry remains in Dashboard order');
          const groups=[...quick.querySelectorAll('.quick-catalog-group h3')].map(row=>row.textContent);
          if(!groups.includes('Application Menus')||!groups.includes('Quick Controls'))throw Error('Missing Quick Access groups');
          quick.querySelector('[data-quick-choice="clipboard"] input').click();
          if(keys().at(-1)!=='clipboard') throw Error('Re-enabled shortcut was not appended');
          quick.querySelector('[data-quick-choice="clipboard"] input').click();
          [...quick.querySelectorAll('button')].find(button=>button.textContent==='Save').click();
          return true;
        """)
        wait_for(lambda: run("return document.querySelector('.quick a').textContent") == 'Devices & Wake')
        assert run("return !document.querySelector('.quick a[href=\"#clipboard\"]')") == 'true'
        assert run("""const store=await import('./storage.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
          return (await store.pcs()).find(pc=>pc.id==='alpha').quickAccess[0]""") == 'devices-wake'
        run("document.querySelector('#mobile-menu summary').click();return true;")
        assert run("return document.querySelector('#mobile-menu').open") == 'true'
        run("document.querySelector('#navigation a[href=\"#displays\"]').click();return true;")
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Displays')
        assert run("return !document.querySelector('#mobile-menu').open") == 'true'
        assert run("return document.querySelector('#navigation [aria-current=page]').textContent") == 'Displays'
        assert run("return document.documentElement.scrollWidth === innerWidth") == 'true'
        assert run("""window.spClick=label=>[...document.querySelectorAll('button')].find(b=>b.textContent===label&&b.getClientRects().length).click();
          spClick('Streaming');
          if(!document.querySelector('main').textContent.includes('Base layout'))throw Error('Missing Base layout label');
          spClick('New Profile');
          window.spSave=name=>{
            const dialog=document.querySelector('.sp-dialog');
            dialog.querySelector('input').value=name;
            dialog.querySelector('.sp-footer button:last-child').click();
          };
          const dialog=document.querySelector('.sp-dialog');
          if(document.activeElement && ['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName))throw Error('Unexpected input autofocus');
          const primarySel=dialog.querySelector('select[aria-label="Primary"]');
          if(!primarySel||primarySel.value==='Virtual Display')throw Error('Expected physical primary to be inherited');
          if(!dialog.querySelector('[data-layout-output="Virtual Display"] rect[stroke-dasharray]'))throw Error('Missing simulated output');
          spSave('Tablet');
          await new Promise(resolve=>setTimeout(resolve,200));
          if(dialog.open&&dialog.querySelector('[role=alert]').textContent)throw Error(dialog.querySelector('[role=alert]').textContent);
          return true;""")=='true'
        wait_for(lambda:run("return !document.querySelector('.sp-dialog')&&document.querySelector('main').textContent.includes('Tablet')")=='true')
        assert run("""const details=document.querySelector('main .sp-preview-details');
          if(!details||details.open)throw Error('Preview should start collapsed');
          details.open=true;details.dispatchEvent(new Event('toggle'));
          return !!details.querySelector('svg.sp-map-compact')&&document.documentElement.scrollWidth===innerWidth;""")=='true'
        for width,height in [(320,740),(740,360),(768,1024),(1024,768),(1280,800),(390,760)]:
            page.set_default_size(width,height)
            wait_for(lambda:run(f"return innerWidth==={width} && innerHeight==={height}")=='true')
            assert run("""const head=document.querySelector('.sp-header');
              const buttons=[...document.querySelectorAll('.sp-card-actions button')];
              const rect=e=>e.getBoundingClientRect();
              if(rect(head.querySelector('p')).top<rect(head.querySelector('h3')).bottom||
                buttons.some(b=>b.scrollWidth>b.clientWidth+1||rect(b).top!==rect(buttons[0]).top)||
                document.documentElement.scrollWidth>innerWidth)throw Error('Profile overflow at '+innerWidth);
              const preview=document.querySelector('.sp-preview-details');
              if(!preview.open||preview.textContent.includes('Drag a display')||preview.querySelector('[tabindex]'))
                throw Error('Read-only preview changed during resize');
              spClick('Edit');
              const dlg=document.querySelector('.sp-dialog');
              const ok=dlg.scrollWidth<=dlg.clientWidth+1 && rect(dlg.querySelector('svg')).height>=115 &&
                !document.activeElement.matches('input,textarea,select')&&
                [...dlg.querySelectorAll('.sp-footer button')].every(b=>b.scrollWidth<=b.clientWidth+1);
              dlg.close();return ok;""")=='true', (width,height)
            wait_for(lambda:run("return !document.querySelector('.sp-dialog')")=='true')
        run("location.hash='#dashboard';return true;")
        wait_for(lambda:run("return document.querySelector('main h1')?.textContent==='Dashboard'")=='true')
        run("location.hash='#displays';return true;")
        wait_for(lambda:run("return document.querySelector('.subtabs button')?.ariaPressed==='true'")=='true')
        assert run("spClick('Streaming');return !document.querySelector('.sp-preview-details').open")=='true'
        run("spClick('Edit');spSave('Notebook');return true;")
        wait_for(lambda:run("return !document.querySelector('.sp-dialog')&&document.querySelector('main').textContent.includes('Notebook')")=='true')
        run("spClick('Duplicate');spSave('Second');return true;")
        wait_for(lambda:run("return !document.querySelector('.sp-dialog')&&document.querySelector('main').textContent.includes('Second')")=='true')
        wait_for(lambda:run("return scrollY===0&&document.querySelector('#banner')?.textContent.includes('saved')")=='true')
        run("spClick('Delete');document.querySelector('.bcm-question .primary').click();return true;")
        wait_for(lambda:run("return document.querySelectorAll('main .sp-row strong').length===1")=='true')
        wait_for(lambda:run("return scrollY===0&&document.querySelector('#banner')?.textContent.includes('saved')")=='true')
        run("spClick('Standard');return true;")
        assert run("""spClick('New Profile');
          const dialog=document.querySelector('.display-question[open]');
          if(!dialog.querySelectorAll('input[type=radio]')[1].checked||dialog.scrollWidth>dialog.clientWidth+1||
             document.activeElement.matches('input'))return false;
          dialog.querySelector('input').value='Manual';
          dialog.querySelector('.primary').click();
          const editor=document.querySelector('[data-new-editor]');
          if(!editor.dataset.dirty||editor.querySelector('.layout-output')||!editor.querySelector('[data-apply-profile]').disabled)return false;
          for(const row of [...editor.querySelectorAll('.display-profile-output')].slice(0,2))row.querySelector('input[value=enabled]').click();
          return true;""")=='true'
        assert run("return document.querySelectorAll('.layout-output').length") == '2'
        assert run("""const outputs=[...document.querySelectorAll('.display-profile-output')],display=outputs.find(row=>row.querySelector('h3').textContent==='DP-2');
          const settings=display.querySelector('.display-state-settings'),mode=settings.querySelector('select[aria-label="Resolution and refresh rate for DP-2"]');
          const state=value=>display.querySelector('input[type=radio][value='+value+']').click();
          mode.value='unsupported';if(mode.value)throw Error('Arbitrary mode accepted');
          mode.value='1920x1080@75.5';mode.dispatchEvent(new Event('input'));
          state('disabled');if(!settings.hidden||!display.textContent.includes('Turn off'))throw Error('Disabled fields');
          state('unchanged');if(!settings.hidden||!display.textContent.includes('current state')||document.querySelector('[data-layout-output=DP-2]'))throw Error('Excluded display');
          state('enabled');if(settings.hidden||mode.value!=='1920x1080@75.5')throw Error('Remember custom mode');
          mode.value='1920x1080@60';mode.dispatchEvent(new Event('input'));
          return document.documentElement.scrollWidth===innerWidth;
        """)=='true'
        run("""
          const target = document.querySelector('[data-layout-output="DP-1"]');
          target.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));
          return true;
        """)
        assert run("return document.querySelector('[data-layout-output=DP-1]').getAttribute('aria-label').endsWith('-10, 0')") == 'true'
        run("""
          const target = document.querySelector('[data-layout-output="DP-1"]');
          const stage = target.ownerSVGElement;
          const before = target.getAttribute('aria-label');
          stage.style.maxWidth = '75%';
          if (target.getAttribute('aria-label') !== before) throw Error('Resizing changed the display position');
          stage.style.maxWidth = '';
          [...document.querySelectorAll('label.check')].find(label => label.textContent === 'Snap to edges')
            .querySelector('input').checked = false;
          const scale = target.querySelector('rect').getBoundingClientRect().width / 1707;
          target.setPointerCapture = () => {};
          const start = target.getBoundingClientRect();
          const point = {pointerId:5,pointerType:'touch',clientX:start.x + 5,clientY:start.y + 5,button:0};
          target.dispatchEvent(new PointerEvent('pointerdown',point));
          target.dispatchEvent(new PointerEvent('pointermove',{...point,clientX:point.clientX - 100*scale}));
          target.dispatchEvent(new PointerEvent('pointerup',point));
          return true;
        """)
        drag_position = run("return document.querySelector('[data-layout-output=DP-1]').getAttribute('aria-label')").split('position ')[-1]
        touch_x, touch_y = map(int,drag_position.split(','))
        assert abs(touch_x + 110) <= 8 and abs(touch_y) <= 8, drag_position
        run("""
          const store = await import('./storage.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
          const [pc] = await store.pcs();
          window.clipboardRequests = [];
          const original = window.fetch;
          window.fetch = (url, opts) => {
            if (url === pc.endpoint+'/bcm/v1/status') return Promise.resolve(Response.json({
              protocol:1,scopes:pc.scopes,clipboard:true,revision:'clipboard-fixture',catalogStamp:'clipboard-fixture',
            }));
            if (url === pc.endpoint+'/bcm/v1/snapshot') return Promise.resolve(Response.json({
              ...pc.snapshot,configuration:pc.base,protocol:1,scopes:pc.scopes,clipboard:true,
              revision:'clipboard-fixture',catalogStamp:'clipboard-fixture',
            }));
            if (url === pc.endpoint+'/bcm/v1/catalog') return Promise.resolve(Response.json(pc.snapshot.catalog));
            if (!url.endsWith('/bcm/v1/clipboard')) return original(url, opts);
            const body = JSON.parse(opts.body);
            window.clipboardRequests.push(body);
            return Promise.resolve(new Response(JSON.stringify(body.operation === 'read' ?
              {text:'PC text ✓'} : {message:'Text received.'})));
          };
          Object.defineProperty(navigator,'clipboard',{value:{
            readText:() => {
              window.clipboardReadStarted = true;
              return new Promise(resolve => { window.allowPhoneClipboard = resolve; });
            },
            writeText:async text => { window.phoneClipboard = text; },
          }});
          bcmCompanion.ask=message=>message==='Discard this unsaved editor?';
          location.hash = '#clipboard';
          window.dispatchEvent(new Event('online'));
          return true;
        """)
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Clipboard')
        wait_for(lambda: run('return !document.querySelector("#clipboard-read").disabled') == 'true')
        assert run("return !document.querySelector('#file-transfer-panel')") == 'true'
        assert run("return document.querySelector('#clipboard-text').value") == ''
        assert run("return parseFloat(getComputedStyle(document.querySelector('#clipboard-text')).fontSize) >= 16") == 'true'
        assert 'viewport-fit=cover' in run("return document.querySelector('meta[name=viewport]').content")
        assert 'user-scalable=no' in run("return document.querySelector('meta[name=viewport]').content")
        run("""
          const phone = [...document.querySelectorAll('button')].find(b => b.textContent === 'Send Phone Clipboard');
          phone.click();
          if (!window.clipboardReadStarted) throw Error('Clipboard API must start in the button gesture.');
          if (phone.disabled || window.clipboardRequests.length) throw Error('Wait for native clipboard permission.');
          window.allowPhoneClipboard('Phone text');
          return true;
        """)
        wait_for(lambda: run("return window.clipboardRequests.at(-1)?.text") == 'Phone text')
        assert run("return window.clipboardRequests.at(-1).operation") == 'insert'
        assert run("return document.querySelector('#clipboard-text').value") == ''
        run("[...document.querySelectorAll('button')].find(b => b.textContent === 'Read PC Clipboard').click();return true;")
        wait_for(lambda: run("return document.querySelector('#clipboard-text').value") == 'PC text ✓')
        run("""
          navigator.clipboard.readText = undefined;
          navigator.clipboard.read = () => Promise.resolve([{
            types:['text/plain'],
            getType:() => Promise.resolve(new Blob(['Second phone clipboard ✓']))
          }]);
          [...document.querySelectorAll('button')].find(b => b.textContent === 'Send Phone Clipboard').click();
          return true;
        """)
        wait_for(lambda: run("return window.clipboardRequests.at(-1)?.text") == 'Second phone clipboard ✓')
        assert run("return document.querySelector('#clipboard-text').value") == 'PC text ✓'
        run("[...document.querySelectorAll('button')].find(b => b.textContent === 'Send Text to PC').click();return true;")
        wait_for(lambda: run("return window.clipboardRequests.at(-1)?.text") == 'PC text ✓')
        assert run("return window.clipboardRequests.at(-1).operation") == 'insert'
        run("[...document.querySelectorAll('button')].find(b => b.textContent === 'Copy to Phone Clipboard').click();return true;")
        wait_for(lambda: run("return window.phoneClipboard") == 'PC text ✓')
        run("""
          navigator.clipboard.readText = () => Promise.reject(new DOMException('Denied','NotAllowedError'));
          [...document.querySelectorAll('button')].find(b => b.textContent === 'Send Phone Clipboard').click();
          return true;
        """)
        wait_for(lambda: 'Clipboard access was denied' in run('return document.querySelector("main output").textContent'))
        assert run("return window.clipboardRequests.length.toString()") == '4'
        assert 'Create iOS Shortcut' not in run('return document.querySelector("main").innerText')
        run("location.hash='#settings'; return true;")
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Settings')
        run("document.querySelector('#open-guide').click();return true;")
        wait_for(lambda: run("return document.querySelector('#bcm-guide h2')?.textContent") == 'Remote Guide')
        assert run("""const picker = document.querySelector('#bcm-guide select');
          picker.value='remote-input';
          picker.dispatchEvent(new Event('change'));
          const inputBody=document.querySelector('#bcm-guide article').textContent;
          if (!inputBody.includes('Open Virtual Pad') || !inputBody.includes('Edit Pad Layout') ||
              !inputBody.includes('Reset to Default') || !inputBody.includes('zero inertia'))
            throw Error('Missing updated Virtual Pad guide in remote-input');
          document.querySelector('#bcm-guide article a[data-anchor="gamepad"]').click();
          if (picker.value !== 'remote-streaming' || !document.querySelector('#bcm-guide #guide-gamepad'))
            throw Error('Remote guide did not open the linked section');
          picker.value='shortcuts';
          picker.dispatchEvent(new Event('change'));
          const shortcutsBody=document.querySelector('#bcm-guide article').textContent;
          if (!shortcutsBody.includes('Controller Mappings') || !shortcutsBody.includes('Remote Input') ||
              shortcutsBody.includes('Open Virtual Pad') || shortcutsBody.includes('Edit Pad Layout'))
            throw Error('Obsolete Virtual Pad instructions remained in shortcuts');
          picker.value='remote-streaming';
          picker.dispatchEvent(new Event('change'));
          const streamBody=document.querySelector('#bcm-guide article').textContent;
          for (const required of ['Functions (F1–F12)','Expandable group','Navigation','Clipboard','Shortcuts'])
            if (!streamBody.includes(required)) throw Error('Missing Function Bar group doc: '+required);
          for (const obsolete of ['Gamepad Pointer Mode','Toggle Pointer','Pointer: On','dynamic leash'])
            if (streamBody.includes(obsolete)) throw Error('Obsolete Pointer reference remained: '+obsolete);
          picker.value = 'clipboard';
          picker.dispatchEvent(new Event('change'));
          const text = document.querySelector('#bcm-guide article').textContent;
          return text.includes('Send Phone Clipboard') && !text.includes('Let’s Encrypt');
        """) == 'true'
        run("document.querySelector('#bcm-guide button').click();return true;")
        run("location.hash='#controllers'; return true;")
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Shortcuts')
        check_context_guide(run, 'shortcuts', 'Controller Mappings')
        assert run("""
          const build=document.querySelector('meta[name="bcm-remote-build"]').content;
          const {mappings}=await import('./ui.js?b='+build);
          const base={name:'Audio',action:'volume',buttons:['QAM','A'],hold_ms:1500};
          const draft={controllers:{steam:{a:base,b:{...base,name:'Other',buttons:['B','QAM','A']},
            c:{...base,name:'Muted',enabled:false}}}};
          const snapshot={controllers:{steam:{buttons:['A','B','QAM']}},glyphs:{},
            catalog:{selectable:['volume'],targets:[]}};
          const root=mappings({draft,base:draft,snapshot},{},{},'steam',true);
          const filter=root.querySelector('.mapping-filter select');
          filter.value='disabled';filter.dispatchEvent(new Event('change'));
          const visible=()=>[...root.querySelectorAll('details[data-editor-key]:not([hidden])')];
          if(visible().length!==1||!visible()[0].textContent.includes('Muted'))return false;
          filter.value='enabled';
          const query=root.querySelector('input[type=search]');
          query.value='Quick Access';query.dispatchEvent(new Event('input'));
          return visible().length===2 && root.textContent.includes('Overlapping shortcuts: Audio / Other');
        """) == 'true'
        assert run("""
          const fetchBefore=window.fetch,confirmBefore=bcmCompanion.ask;
          const anchor=HTMLAnchorElement.prototype.click,input=HTMLInputElement.prototype.click;
          const wait=async fn=>{for(let n=0;n<150;n++){if(fn())return;await new Promise(r=>setTimeout(r,20));}
            throw Error('Profile exchange timeout '+String(fn));};
          const button=label=>[...document.querySelectorAll('main button,dialog button')].find(b=>b.textContent===label&&!b.disabled);
          const create=URL.createObjectURL, downloads=new Map();
          let blob, imported, file;
          const assign=control=>{const dt=new DataTransfer();dt.items.add(file);control.files=dt.files;};
          try{
            bcmCompanion.ask=()=>true;
            window.fetch=async (url,options)=>{
              if(!String(url).endsWith('/profile-exchange'))return fetchBefore(url,options);
              const {section,document}=JSON.parse(options.body);
              if(document){imported=document;return Response.json({message:'Imported'});}
              const data=section==='keyboard'?{version:2,bindings:[{id:'audio',hold_ms:500}]}:
                {steam:[],xbox:[],dualsense:[],dualshock4:[]};
              return Response.json({format:'bazzite-companion-manager-profile',schema:1,section,data});
            };
            URL.createObjectURL=value=>{const url=create.call(URL,value);downloads.set(url,value);return url;};
            HTMLAnchorElement.prototype.click=function(){blob=downloads.get(this.href);};
            HTMLInputElement.prototype.click=function(){assign(this);this.dispatchEvent(new Event('change'));};
            for(const settings of [false,true])for(const section of ['controllers','keyboard']){
              blob=imported=null;
              location.hash=settings?'#settings':'#'+section;
              const open='Import / Export Configuration';
              if(settings){
                await wait(()=>document.querySelector('#profile-section')&&button('Export from PC'));
                document.querySelector('#profile-section').value=section;
                button('Export from PC').click();
              }else{
                await wait(()=>button(open)&&button(section==='keyboard'?'Keyboard Shortcuts':'Controller Mappings')?.getAttribute('aria-pressed')==='true');
                button(open).click();button('Export Configuration').click();
              }
              await wait(()=>blob);
              const parsed=JSON.parse(await blob.text());
              if(parsed.section!==section||!parsed.data)throw Error('Incorrect profile');
              file=new File([blob],'test.json',{type:'application/json'});
              if(settings){
                const control=document.querySelector('#profile-section').closest('details').querySelector('input[type=file]');
                assign(control);button('Import to PC').click();
              }else{button(open).click();button('Import Configuration').click();}
              await wait(()=>imported);
              if(JSON.stringify(imported)!==JSON.stringify(parsed))throw Error('Wrong imported document');
              await wait(()=>!document.querySelector('#shortcuts-json-dialog'));
              await new Promise(r=>setTimeout(r,150));
            }
          }finally{
            URL.createObjectURL=create;window.fetch=fetchBefore;bcmCompanion.ask=confirmBefore;
            HTMLAnchorElement.prototype.click=anchor;HTMLInputElement.prototype.click=input;
            location.hash='#controllers';
          }
          return true;
        """) == 'true'
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Shortcuts')
        assert run("""const version=document.querySelector('[name=bcm-remote-build]').content;
          const {openGuide}=await import('./ui.js?b='+version);
          for (const [alias,expected] of [['controllers-and-shortcuts','shortcuts'],['keyboard','shortcuts'],['virtual-pad','remote-input']]) {
            openGuide(alias);
            const guide=document.querySelector('#bcm-guide');
            if (guide.querySelector('select').value!==expected) throw Error('Wrong guide for '+alias);
            guide.close();
            await new Promise(resolve=>guide.addEventListener('close',resolve,{once:true}));
          }
          return true;
        """) == 'true'
        run('''
            [...document.querySelectorAll('button')].find(b => b.textContent === 'Add shortcut').click();
            const editor = document.querySelector('main details');
            const action = editor.querySelector('select');
            const name = editor.querySelector('input');
            if (name.value !== 'Cycle audio output') throw Error('Missing suggested name');
            action.selectedIndex = 1;
            action.dispatchEvent(new Event('change'));
            if (name.value !== 'Volume up') throw Error('Stale suggested name');
            name.value = 'Offline mapping';
            name.dispatchEvent(new Event('input'));
            action.selectedIndex = 0;
            action.dispatchEvent(new Event('change'));
            if (name.value !== 'Offline mapping') throw Error('Custom name was overwritten');
            const selects = editor.querySelectorAll('select');
            selects[1].value = 'VIEW'; selects[2].value = 'A';
            document.querySelector('#mobile-menu').open = true;
            window.scrollTo(0,document.body.scrollHeight);
            if (scrollY <= 0) throw Error('Expected to scroll down to the controller editor.');
            [...editor.querySelectorAll('button')].find(b => b.textContent === 'Save locally').click();
            return true;
        ''')
        wait_for(lambda: run("return document.querySelector('main summary')?.textContent") == 'Offline mappingEnabled')
        wait_for(lambda:run("return !document.querySelector('details[open]') && scrollY === 0")=='true')
        assert run("return document.querySelector('#banner').textContent") == 'Changes saved on this device.'
        run("location.hash='#keyboard'; return true;")
        wait_for(lambda: run('return document.querySelector("main h2")?.textContent') == 'Saved shortcuts')
        run("""
          [...document.querySelectorAll('button')].find(b => b.textContent === 'Add shortcut').click();
          const editor = document.querySelector('main details');
          editor.querySelector('input').value = 'Keyboard fixture';
          const hold=editor.querySelector('input[type=number]');
          if(!hold || hold.max!=='15000')throw Error('Keyboard hold editor unavailable');
          hold.value='875';
          window.scrollTo(0,document.body.scrollHeight);
          [...editor.querySelectorAll('button')].find(b => b.textContent === 'Save locally').click();
          return true;
        """)
        wait_for(lambda: run("return document.querySelector('main summary')?.textContent") == 'Keyboard fixtureEnabled')
        assert run("return document.querySelector('main details input[type=number]').value")=='875'
        wait_for(lambda:run("return !document.querySelector('details[open]') && scrollY === 0")=='true')
        run("""
          const editor = document.querySelector('main details');
          editor.open = true;
          window.scrollTo(0,document.body.scrollHeight);
          bcmCompanion.ask = () => true;
          [...editor.querySelectorAll('button')].find(b => b.getAttribute('aria-label') === 'Delete shortcut').click();
          return true;
        """)
        wait_for(lambda: run("return !document.querySelector('main details')") == 'true')
        assert run("return scrollY === 0 && document.querySelector('#banner').textContent === 'Changes saved on this device.'") == 'true'
        run("location.hash='#dashboard';return true;")
        view.load_uri(url)
        loaded()
        wait_for(lambda: 'Pending changes' in run("return document.body.innerText"))
        rows = run("""
            const store = await import('./storage.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
            return JSON.stringify((await store.pcs()).map(pc => [pc.name,Object.keys(pc.draft.controllers.steam).length]));
        """)
        assert json.loads(rows) == [['Alpha', 1], ['Beta', 0]]
        run("""
          const store = await import('./storage.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
          const [pc] = await store.pcs();
          let cfg = {...pc.base,favorites:{}}, rev = 'revision-before', cursor = 1;
          const waiters = new Set();
          const publish = () => {
            cursor++;
            for (const resolve of waiters) resolve(Response.json({cursor:String(cursor)}));
            waiters.clear();
          };
          window.publishRemoteChange = (favorite = true) => {
            cfg = {...cfg, preferred:cfg.preferred === 'xbox' ? 'steam' : 'xbox',
              favorites:favorite ? {...cfg.favorites,'power-0123456789ab':'Fixture power action'} : cfg.favorites};
            rev = 'manager-' + cursor;
            publish();
          };
          window.publishCapabilities = capabilities => {
            window.fixtureCapabilities = capabilities;
            publish();
          };
          window.controllerFixture = null;
          window.publishControllers = data => {
            window.controllerFixture = data;
            publish();
          };
          window.restartRemoteFixture = () => {
            for (const resolve of waiters) resolve(Response.json({error:'Restarting'},{status:503}));
            publish();
          };
          window.syncRequests = [];
          const outputs = [
            {id:'card0-DP-1',output:'DP-1',name:'DP-1',label:'Fixture monitor',enabled:true,primary:true,mode:'2560x1440@60'},
            {id:'card0-DP-2',output:'DP-2',name:'DP-2',label:'Fixture TV',enabled:false,mode:'1920x1080@60'}];
          const playback = {id:'fixture_sink',label:'Fixture speakers',available:true,
                            target:{sink_name:'fixture_sink',label:'Fixture speakers'}};
          const inventory = {available:true,outputs:[playback],current:playback,message:'Fixture output detected'};
          const power = {id:'power-0123456789ab',name:'Fixture power action',component:'power',runnable:true,confirm:'EXECUTE',shortCommand:'FixturePower'};
          const clipboard = {id:'clipboard-0123456789ab',name:'Send clipboard text',component:'clipboard',clipboard:'insert',shortCommand:'ClipboardSend'};
          const steam = {id:'steam-0123456789ab',name:'Fixture Steam action',component:'steam',runnable:true};
          const components = {audio:true,power:true,steam:true,keyboard:true,displays:true,clipboard:true};
          const catalog = {...pc.snapshot.catalog,groups:[
            {id:'audio',title:'Audio actions',entries:[{id:'audio-fixture',name:'Volume up',component:'audio'}]},
            {id:'displays',title:'Display profiles and HDR',entries:[{id:'displays-fixture',name:'Display status',component:'displays',runnable:true,shortCommand:'DisplayStatus'}]},
            {id:'steam',title:'Steam management',entries:[steam]},
            {id:'system',title:'System actions',entries:[{id:'system-fixture',name:'Screen Lock',component:'steam'}]},
            {id:'power',title:'Power management',entries:[power]},
            {id:'clipboard',title:'Clipboard / mobile text',entries:[clipboard]},
            {id:'aliases',title:'Action aliases',entries:[{...power,id:'alias-fixture',name:'FixtureLegacyAlias',shortCommand:'FixtureLegacyAlias'}]}]};
          const original = window.fetch;
          window.fetch = (url, opts) => {
            if (!url.startsWith(pc.endpoint + '/bcm/v1/')) return original(url, opts);
            const route = url.split('/').at(-1).split('?')[0];
            if (route === 'changes') {
              window.changeSubscriptions = (window.changeSubscriptions || 0) + 1;
              if (Number(new URL(url).searchParams.get('since')) !== cursor) return Promise.resolve(Response.json({cursor:String(cursor)}));
              return new Promise((resolve,reject) => {
                waiters.add(resolve);
                opts.signal.addEventListener('abort',() => { waiters.delete(resolve); reject(new DOMException('Aborted','AbortError')); },{once:true});
              });
            }
            if (route === 'wake-on-lan') return Promise.resolve(Response.json({observed:true,adapters:[
              {interface:'eno1',mac:'02:00:00:00:00:07',supported:true,enabled:true}
            ]}));
            if (route === 'aliases') return Promise.resolve(Response.json({revision:'fixture',
              targets:[{id:'builtin:AudioCycle',label:'Fixture alias',aliases:['Cycle'],defaultAlias:'AudioCycle'}]}));
            if (route === 'host-info') {
              window.hostChecks = (window.hostChecks || 0) + 1;
              return Promise.resolve(Response.json({controllers:true,components,componentEnabled:{'controller-input':true},
                services:{managed:[{unit:'bcm-controller-gamepads.service',scope:'user',state:'active'}],
                  dependencies:[{unit:'pipewire.service',scope:'user',state:'inactive'}]},
                controllerWake:{devices:[{name:'Fixture controller',state:'Unsupported',classification:'Controller'}]}}));
            }
            window.syncRequests.push(route);
            if (route === 'displays') return Promise.resolve(Response.json({available:!window.noLayout,
              displays:window.noLayout?[]:pc.displayInventory.map(d=>({...d,scale:window.captureScale||d.scale}))}));
            if (route === 'connected-displays') return Promise.resolve(Response.json({canSelect:true,connected:outputs}));
            if (route === 'select-display') {
              window.displaySelection = JSON.parse(opts.body).id;
              for (const display of outputs) display.enabled = display.primary = display.id === window.displaySelection;
              return Promise.resolve(Response.json({canSelect:true,connected:outputs}));
            }
            if(route==='sleep-timer'){
              if(opts.body){
                const payload=JSON.parse(opts.body);
                window.timerFixture=payload.cancel?{active:false}:{active:true,deadline:Date.now()/1000+900,action:payload.action};
              }
              return Promise.resolve(Response.json(window.timerFixture||{active:false}));
            }
            if (route === 'action') {
              window.lastAction = JSON.parse(opts.body);
              if(window.lastAction.action==='displays-fixture')
                return Promise.resolve(Response.json({message:'Action completed.',informational:true,output:'DP-1'+String.fromCharCode(10)+'Enabled'}));
              return Promise.resolve(Response.json({message:'Action accepted'}));
            }
            if (route === 'audio') return Promise.resolve(Response.json({inventory,
              selection:{output:[{...playback,current:true}],input:[{id:'fixture_mic',label:'Fixture microphone',available:true,current:true}]},
              microphone:'fixture_mic',microphones:[{id:'fixture_mic',label:'Fixture microphone'}]}));
            if (route === 'select-microphone') {window.microphoneSelection=JSON.parse(opts.body).id;return Promise.resolve(Response.json({message:'Microphone selected.'}));}
            if (route === 'audio-outputs') return Promise.resolve(Response.json(inventory));
            if (route === 'select-audio-output') {
              window.audioSelection = JSON.parse(opts.body).params;
              return Promise.resolve(Response.json({message:'Live audio switched.'}));
            }
            if (route === 'apply-display') {
              window.appliedDisplay = JSON.parse(opts.body);
              if (window.rejectDisplayApply) {
                return Promise.resolve(Response.json({error:'Fixture apply failed.'},{status:400}));
              }
              if (window.holdDisplayApply) {
                return new Promise(resolve => {
                  window.finishDisplayApply = () => resolve(Response.json({message:'Profile applied.'}));
                });
              }
              return Promise.resolve(Response.json({message:'Profile applied.'}));
            }
            if (route === 'sync') {
              const priorAudio = JSON.stringify(cfg.displays['Living Room']?.audio);
              cfg = JSON.parse(opts.body).configuration;
              rev = 'revision-after-' + cursor;
              window.savedFavorite = Object.hasOwn(cfg.favorites,'power-0123456789ab');
              publish();
              window.syncedAudio = cfg.displays['Living Room']?.audio;
              window.syncedOutputs = cfg.displays['Living Room']?.outputs;
              if (window.syncedAudio && priorAudio !== JSON.stringify(window.syncedAudio)) {
                window.profileSaves = (window.profileSaves || 0) + 1;
                return new Promise(resolve => {
                  window.finishProfileSync = () => resolve(Response.json({
                    ...pc.snapshot,configuration:cfg,catalog,protocol:1,revision:rev,catalogStamp:'catalog'}));
                });
              }
            }
            const info = route === 'status' ? {} : {...pc.snapshot,configuration:cfg,catalog};
            const controllerData = route === 'status' && window.controllerFixture ? window.controllerFixture : {};
            return Promise.resolve(new Response(JSON.stringify({...info,...controllerData,components,...window.fixtureCapabilities,
              ...(route === 'catalog' ? catalog : {}),protocol:1,revision:rev,catalogStamp:'catalog',
              mode:'https',session:'wayland',cursor:String(cursor)})));
          };
          const timer = window.setTimeout;
          window.setTimeout = (fn, delay) => timer(fn, delay === 45_000 ? 300 : delay === 4000 ? 500 : delay);
          location.hash = '#tools';
          return true;
        """)
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Settings')
        assert run("return location.hash") == '#settings'
        assert run("""const headings = [...document.querySelectorAll('main h2')].map(item => item.textContent);
          return ['Paired PCs','Appearance','Backup & reference','Host status','Action aliases','Individual profiles']
            .every(title => headings.includes(title));""") == 'true'
        assert run("""const version=document.querySelector('[name=bcm-remote-build]').content;
          const {settingsHaveDrafts}=await import('./ui.js?b='+version);
          const menu=document.querySelector('#navigation-settings');
          const toggle=menu.querySelector('[data-section="shortcuts"]');
          if (!toggle || settingsHaveDrafts(menu) || menu.querySelector('[data-section="settings"],[data-section="dashboard"]'))
            throw Error('Incorrect menu choices');
          toggle.click();
          if (!settingsHaveDrafts(menu)) throw Error('Missing unsaved menu change');
          toggle.click();
          return !settingsHaveDrafts(menu);""") == 'true'
        for width,height,theme in [(360,740,'light'),(740,360,'dark'),(820,1180,'dark'),(1180,820,'light'),(1366,800,'dark')]:
            page.set_default_size(width,height)
            wait_for(lambda:run(f"return innerWidth==={width} && innerHeight==={height}")=='true')
            assert run("""
              document.documentElement.dataset.theme="""+json.dumps(theme)+""";
              const typography=selector=>{
                const style=getComputedStyle(document.querySelector(selector+' > summary h2'));
                return [style.fontSize,style.fontWeight,style.lineHeight].join('/');
              };
              if(typography('#navigation-settings')!==typography('[data-group=appearance]'))throw Error('Navigation Menu typography');
              const groups=[...document.querySelectorAll('main .settings-group')];
              if (groups.length<7 || groups.some(g=>g.open)) throw Error('Settings groups');
              for (const group of groups) {
                group.querySelector('summary').click();
                if (!group.open || group.scrollWidth>group.clientWidth+1) throw Error('Settings overflow '+group.dataset.group+' '+innerWidth);
                group.querySelector('summary').click();
              }
              const pc=document.querySelector('[data-group="pc"]');
              pc.open=true;
              const name=pc.querySelector('input');
              const saved=name.value;
              name.value='Unsaved';
              pc.open=false;
              pc.open=true;
              if (name.value!=='Unsaved') throw Error('Lost draft');
              name.value=saved;
              pc.open=false;
              return true;
            """)=='true'
        page.set_default_size(390,760)
        wait_for(lambda:run('return innerWidth===390')=='true')
        run("""
          window.publishRemoteChange(false);
          for (const event of ['focus','pageshow','online']) window.dispatchEvent(new Event(event));
          return true;
        """)
        wait_for(lambda: run("""
          const store = await import('./storage.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
          const [pc] = await store.pcs();
          return pc.snapshot.revision?.startsWith('manager-') &&
            pc.snapshot.configuration.preferred === 'xbox' && pc.draft.preferred === 'xbox' &&
            Object.keys(pc.draft.controllers.steam).length === 1 && !pc.autoSync;
        """) == 'true')
        assert run("return !window.syncRequests.includes('sync')") == 'true'
        run("""
          [...document.querySelectorAll('label')].find(label => label.textContent.includes('Send saved edits automatically')).querySelector('input').checked = true;
          [...document.querySelectorAll('button')].find(button => button.textContent === 'Save PC settings').click();
          return true;
        """)
        wait_for(lambda: run('return window.changeSubscriptions > 0') == 'true')
        wait_for(lambda: run("return window.syncRequests.includes('sync')") == 'true')
        requests = json.loads(run('return JSON.stringify(window.syncRequests)'))
        assert requests.index('status') < requests.index('snapshot') < requests.index('sync'), requests
        wait_for(lambda: '02:00:00:00:00:07' in run('return document.querySelector("#wake-on-lan-info").textContent'))
        assert run("""const card = [...document.querySelectorAll('main h2')].find(h => h.textContent === 'Host status').parentElement;
          return !window.hostChecks && !document.querySelector('#host-status-report') &&
            !card.textContent.includes('Controller Input') && !card.querySelector('dl,pre');
        """) == 'true'
        run("[...document.querySelectorAll('button')].find(b => b.textContent === 'Check components and services').click();return true;")
        wait_for(lambda: run("return !!document.querySelector('#host-status-report[open]')") == 'true')
        assert run("""const report = document.querySelector('#host-status-report');
          const rows = [...report.querySelectorAll('dl > div')];
          return window.hostChecks === 1 &&
            [...report.querySelectorAll('h3')].map(h => h.textContent).join(',') === 'Components,Bazzite Companion services,System services,Wake on Controller' &&
            rows.find(r => r.querySelector('dt').textContent === 'Controller Input').querySelector('dd').textContent === 'Installed · Enabled' &&
            rows.find(r => r.querySelector('dt').textContent.startsWith('bcm-controller-gamepads.service')).querySelector('dd').textContent === 'Running' &&
            rows.find(r => r.querySelector('dt').textContent.startsWith('pipewire.service')).querySelector('dd').textContent === 'Stopped' &&
            rows.find(r => r.querySelector('dt').textContent === 'Fixture controller').querySelector('dd').textContent === 'Unsupported';
        """) == 'true'
        page.set_default_size(760,390)
        wait_for(lambda: run("return innerWidth > innerHeight") == 'true')
        assert run("""const report = document.querySelector('#host-status-report');
          const detail = report.querySelector('.host-status-details');
          return report.getBoundingClientRect().height <= innerHeight && detail.scrollHeight > detail.clientHeight &&
            detail.scrollWidth === detail.clientWidth;
        """) == 'true'
        page.set_default_size(390,760)
        wait_for(lambda: run("return innerWidth < innerHeight") == 'true')
        run("document.querySelector('#host-status-report button').click();return true;")
        wait_for(lambda: run("return !document.querySelector('#host-status-report')") == 'true')
        run("[...document.querySelectorAll('button')].find(button => button.textContent === 'Check aliases').click();return true;")
        wait_for(lambda: run("return document.querySelector('.alias-fields input')?.value") == 'Cycle')
        run("""
          const alias = document.querySelector('.alias-fields input');
          alias.value = 'Draft alias';
          alias.dispatchEvent(new Event('input',{bubbles:true}));
          [...document.querySelectorAll('button')].find(button => button.textContent === 'Save PC settings').click();
          return true;
        """)
        wait_for(lambda: run("return document.querySelector('#banner').textContent") == 'PC settings saved.')
        assert run("return document.querySelector('.alias-fields input')?.value") == 'Draft alias'
        assert run("return getComputedStyle(document.querySelector('.alias-fields')).gridTemplateColumns.split(' ').length") == '1'
        assert run("""const editor = document.querySelector('#alias-editor');
          const close = [...editor.querySelectorAll('button')].find(b => b.textContent === 'Close');
          const answer=async label=>{
            close.click();
            const dialog=document.querySelector('dialog.bcm-question[open]');
            [...dialog.querySelectorAll('button')].find(b=>b.textContent===label).click();
            await new Promise(resolve=>dialog.addEventListener('close',resolve,{once:true}));
          };
          await answer('Cancel');
          const preserved = !editor.hidden && editor.querySelector('input').value === 'Draft alias';
          await answer('Continue');
          return preserved && editor.hidden && !editor.firstChild && !document.querySelector('#host-status-report');
        """) == 'true'
        run("""
          window.publishControllers({
            controllerDevices:[{id:'usb-a',name:'DualSense Wireless Controller',originalName:'DualSense Wireless Controller',connection:'USB',present:true,classification:'Controller'}],
            controllerBatteries:[{name:'DualSense Wireless Controller',model:'Sony DualSense',deviceId:'usb-a',
              deviceName:'DualSense Wireless Controller',originalName:'DualSense Wireless Controller',capacity:85,status:'Charging'}]
          });
          location.hash='#wake';return true;
        """)
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Devices & Wake')
        wait_for(lambda: run('return document.querySelector("#devices-wake-page [aria-pressed=true]")?.textContent') == 'Wake Settings')
        assert run('return location.hash') == '#devices-wake'
        run("location.hash='#devices';return true;")
        wait_for(lambda: run('return document.querySelector("#devices-wake-page [aria-pressed=true]")?.textContent') == 'Devices')
        check_context_guide(run, 'devices--wake', 'Wake Settings')
        wait_for(lambda: run("""return document.querySelector('#controller-battery-card')?.textContent.includes('85%') &&
          document.querySelector('#controller-battery-card')?.textContent.includes('Charging')""") == 'true')
        assert run("""const card=document.querySelector('#controller-battery-card');
          const rows=[...card.querySelectorAll('.controller-battery-row')];
          return rows.length===1 && rows[0].dataset.batteryDevice==='usb-a' &&
            rows[0].textContent.includes('DualSense Wireless Controller') && !rows[0].textContent.includes('Low battery') &&
            !rows[0].textContent.includes('Unassociated') &&
            !card.textContent.includes('Wireless receiver');""") == 'true'
        run("""
          window.publishControllers({
            controllerDevices:[
              {id:'usb-a',name:'Bedroom Controller',originalName:'DualSense Wireless Controller',connection:'USB',present:true,classification:'Controller'},
              {id:'usb-b',name:'Living Room Controller',originalName:'DualSense Wireless Controller',connection:'USB',present:true,classification:'Controller'},
              {id:'usb-c',name:'Xbox Wireless Controller',originalName:'Xbox Wireless Controller',connection:'Bluetooth',present:true,classification:'Controller'}],
            controllerBatteries:[
              {name:'DualSense Wireless Controller',model:'Sony DualSense',deviceId:'usb-a',deviceName:'Bedroom Controller',
               originalName:'DualSense Wireless Controller',capacity:42,status:'Discharging'},
              {name:'DualSense Wireless Controller',model:'Sony DualSense',deviceId:'usb-b',deviceName:'Living Room Controller',
               originalName:'DualSense Wireless Controller',capacity:15,status:'Discharging'},
              {name:'Wireless receiver',model:'',deviceId:'receiver-1',deviceName:'Wireless receiver',
               originalName:'Wireless receiver',capacity:90,status:'Discharging'}]
          });
          return true;
        """)
        wait_for(lambda: run("""const rows=[...document.querySelectorAll('#controller-battery-card .controller-battery-row')];
          return rows.length===3 && rows[0].textContent.includes('Bedroom Controller') && rows[1].textContent.includes('Low battery');""") == 'true')
        assert run("""const card=document.querySelector('#controller-battery-card');
          const rows=[...card.querySelectorAll('.controller-battery-row')];
          return rows[0].querySelector('meter')?.value===42 && rows[0].textContent.includes('42%') && rows[0].textContent.includes('Discharging') &&
            rows[1].textContent.includes('Living Room Controller') && rows[1].textContent.includes('15%') &&
            rows[1].dataset.batteryLow === '1' &&
            rows[2].textContent.includes('Xbox Wireless Controller') && rows[2].textContent.includes('Battery level unavailable') &&
            !card.textContent.includes('Wireless receiver') && !card.textContent.includes('Unassociated');""") == 'true'
        run("""window.publishControllers({
            controllerDevices:[
              {id:'usb-a',name:'Bedroom Controller 2',originalName:'DualSense Wireless Controller',connection:'USB',present:true,classification:'Controller'},
              {id:'usb-b',name:'Living Room Controller',originalName:'DualSense Wireless Controller',connection:'USB',present:false,classification:'Controller'},
              {id:'usb-c',name:'Xbox Wireless Controller',originalName:'Xbox Wireless Controller',connection:'Bluetooth',present:true,classification:'Controller'}],
            controllerBatteries:[
              {name:'DualSense Wireless Controller',model:'Sony DualSense',deviceId:'usb-a',deviceName:'Bedroom Controller 2',
               originalName:'DualSense Wireless Controller',capacity:40,status:'Charging'},
              {name:'DualSense Wireless Controller',model:'Sony DualSense',deviceId:'usb-b',deviceName:'Living Room Controller',
               originalName:'DualSense Wireless Controller',capacity:15,status:'Discharging'},
              {name:'Orphan Controller',model:'',deviceId:null,deviceName:'',originalName:'',capacity:33,status:'Discharging'}]
          });return true;""")
        wait_for(lambda: run("""const card=document.querySelector('#controller-battery-card');
          return card?.textContent.includes('Bedroom Controller 2') && !card.textContent.includes('Living Room Controller');""") == 'true')
        assert run("""const card=document.querySelector('#controller-battery-card');
          const rows=[...card.querySelectorAll('.controller-battery-row')];
          const bedroom=rows.find(row=>row.textContent.includes('Bedroom Controller 2'));
          return rows.length===2 && bedroom.textContent.includes('40%') && bedroom.textContent.includes('Charging') &&
            !bedroom.textContent.includes('Low battery') && !card.textContent.includes('Living Room Controller') &&
            !card.textContent.includes('Orphan Controller') && !card.textContent.includes('Unassociated') &&
            rows.some(row=>row.textContent.includes('Xbox Wireless Controller') &&
              row.textContent.includes('Battery level unavailable'));""") == 'true'
        # Disconnected, non-controller and receiver rows never appear; names update live.
        run("""window.publishControllers({
            controllerDevices:[
              {id:'wireless-receiver',name:'Steam Controller Wireless Receiver',originalName:'Steam Controller Wireless Receiver',
               connection:'Wireless receiver',present:true,classification:'Controller'},
              {id:'generic-pad',name:'Generic keyboard',originalName:'Generic keyboard',connection:'USB',present:true,classification:'Generic Device'},
              {id:'bt-off',name:'Offline DualSense',originalName:'Offline DualSense',connection:'Bluetooth',present:true,connected:false,classification:'Controller'},
              {id:'usb-d',name:'Living Room Steam',originalName:'Wireless Steam Controller',connection:'Wireless',present:true,classification:'Controller'},
              {id:'usb-e',name:'Bedroom Steam',originalName:'Steam Controller',connection:'USB',present:true,classification:'Controller'},
            ],
            controllerBatteries:[
              {name:'Steam Controller',model:'',deviceId:'wireless-receiver',deviceName:'Steam Controller Wireless Receiver',
               originalName:'Steam Controller Wireless Receiver',capacity:90,status:'Discharging'},
              {name:'Generic keyboard',model:'',deviceId:'generic-pad',deviceName:'Generic keyboard',
               originalName:'Generic keyboard',capacity:65,status:'Discharging'},
              {name:'Offline DualSense',model:'',deviceId:'bt-off',deviceName:'Offline DualSense',
               originalName:'Offline DualSense',capacity:12,status:'Discharging'},
              {name:'Wireless Steam Controller',model:'',deviceId:'usb-d',deviceName:'Living Room Steam',
               originalName:'Wireless Steam Controller',capacity:74,status:'Charging'},
              {name:'Steam Controller',model:'',deviceId:'usb-e',deviceName:'Bedroom Steam',
               originalName:'Steam Controller',capacity:55,status:'Discharging'}]
          });return true;""")
        wait_for(lambda: run("""const card=document.querySelector('#controller-battery-card');
          return card?.textContent.includes('Living Room Steam') && card.textContent.includes('Bedroom Steam') &&
            card.textContent.includes('74%') && card.textContent.includes('Charging') &&
            card.textContent.includes('55%') && card.textContent.includes('Discharging') &&
            !card.textContent.includes('Steam Controller Wireless Receiver') &&
            !card.textContent.includes('Generic keyboard') && !card.textContent.includes('Offline DualSense');""") == 'true')
        assert run("""const card=document.querySelector('#controller-battery-card');
          const rows=[...card.querySelectorAll('.controller-battery-row')];
          return rows.length===2 && rows[0].dataset.batteryDevice==='usb-d' && rows[1].dataset.batteryDevice==='usb-e' &&
            !card.textContent.includes('Unassociated');""") == 'true'
        run("""window.publishControllers({
            controllerDevices:[
              {id:'usb-d',name:'Renamed Living Room Steam',originalName:'Wireless Steam Controller',connection:'Wireless',present:true,classification:'Controller'},
            ],
            controllerBatteries:[
              {name:'Wireless Steam Controller',model:'',deviceId:'usb-d',deviceName:'Renamed Living Room Steam',
               originalName:'Wireless Steam Controller',capacity:73,status:'Charging'}]
          });return true;""")
        wait_for(lambda: run("""const card=document.querySelector('#controller-battery-card');
          const rows=[...card.querySelectorAll('.controller-battery-row')];
          return rows.length===1 && rows[0].textContent.includes('Renamed Living Room Steam') &&
            rows[0].textContent.includes('73%') && rows[0].textContent.includes('Charging') &&
            !card.textContent.includes('Bedroom Steam');""") == 'true')
        # Losing the controller removes the row immediately; reconnect never shows stale data.
        run("""window.publishControllers({
            controllerDevices:[],
            controllerBatteries:[]
          });return true;""")
        wait_for(lambda: run("return !document.querySelector('#controller-battery-card')") == 'true')
        run("""window.publishControllers({
            controllerDevices:[
              {id:'usb-d',name:'Renamed Living Room Steam',originalName:'Wireless Steam Controller',connection:'Wireless',present:true,classification:'Controller'}],
            controllerBatteries:[
              {name:'Wireless Steam Controller',model:'',deviceId:'usb-d',deviceName:'Renamed Living Room Steam',
               originalName:'Wireless Steam Controller',capacity:72,status:'Charging'}]
          });return true;""")
        wait_for(lambda: run("""const card=document.querySelector('#controller-battery-card');
          return card?.textContent.includes('Renamed Living Room Steam') && card.textContent.includes('72%');""") == 'true')
        run("window.dispatchEvent(new Event('offline'));return true;")
        wait_for(lambda: run("return !document.querySelector('#controller-battery-card')") == 'true')
        run("window.dispatchEvent(new Event('online'));return true;")
        wait_for(lambda: run("return document.querySelector('#controller-battery-card')?.textContent.includes('Renamed Living Room Steam')") == 'true')
        run("""window.controllerFixture={
            controllerDevices:[
              {id:'usb-e',name:'Reconnected Bedroom Steam',originalName:'Steam Controller',connection:'USB',present:true,classification:'Controller'}],
            controllerBatteries:[
              {name:'Steam Controller',model:'',deviceId:'usb-e',deviceName:'Reconnected Bedroom Steam',
               originalName:'Steam Controller',capacity:54,status:'Discharging'}]
          };
          window.restartRemoteFixture();return true;""")
        wait_for(lambda: run("""const card=document.querySelector('#controller-battery-card');
          return card?.textContent.includes('Reconnected Bedroom Steam') && card.textContent.includes('54%') &&
            !card.textContent.includes('Renamed Living Room Steam') && !card.textContent.includes('72%');""") == 'true', seconds=8)
        page.set_default_size(390,760)
        wait_for(lambda: run('return innerWidth===390')=='true')
        assert run("""const card=document.querySelector('#controller-battery-card');
          return document.documentElement.scrollWidth <= innerWidth &&
            [...card.querySelectorAll('.controller-battery-row')].every(row=>row.scrollWidth <= row.clientWidth + 1) &&
            card.getBoundingClientRect().right <= innerWidth;""") == 'true'
        page.set_default_size(740,360)
        wait_for(lambda: run('return innerWidth===740 && innerHeight===360')=='true')
        assert run("""const card=document.querySelector('#controller-battery-card');
          return document.documentElement.scrollWidth <= innerWidth &&
            [...card.querySelectorAll('.controller-battery-row')].every(row=>row.scrollWidth <= row.clientWidth + 1);""") == 'true'
        page.set_default_size(390,760)
        wait_for(lambda: run('return innerWidth===390')=='true')
        run("window.controllerFixture=null;window.publishControllers=null;return true;")
        run("location.hash='#audio'; return true;")
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Actions')
        assert run("""const sections = [...document.querySelectorAll('details[data-action-category]')];
            return sections.map(section=>section.dataset.actionCategory).join(',') === 'audio,displays,steam,system,power,clipboard' &&
              sections.find(section=>section.dataset.actionCategory==='system').textContent.includes('Screen Lock') &&
              sections.find(section=>section.dataset.actionCategory==='displays').querySelector('summary').textContent === 'Display Actions' &&
              sections.find(section=>section.dataset.actionCategory==='displays').querySelector('button').textContent==='Select Display' &&
              sections.every(section=>!section.open) &&
              !!document.querySelector('.action-entry .action-primary [data-favorite]') &&
              [...document.querySelectorAll('.action-entry>details')].every(details=>!details.open) &&
              new Set(sections.map(section=>section.querySelector('summary svg path').getAttribute('d'))).size === sections.length &&
              !document.querySelector('#navigation a[href="#audio"],#navigation a[href="#system"],#navigation a[href="#steam"]');
        """) == 'true'
        run("""document.querySelector('#search-actions').click();
          const search = document.querySelector('#action-search-dialog input');
          if(document.activeElement!==search)throw Error('Header Search did not focus the field');
          for(const target of [document.body,document.querySelector('main'),search,search.closest('dialog')]){
            for(const type of ['gesturestart','gesturechange','touchstart','touchmove']){
              for(const count of [2,3,2,1]){
                const e=new Event(type,{bubbles:true,cancelable:true});
                if(type.startsWith('touch'))Object.defineProperty(e,'touches',{value:Array(count)});
                target.dispatchEvent(e);
                if(e.defaultPrevented!==(count>1||type.startsWith('gesture')))throw Error('Zoom guard '+type);
              }
            }
          }
          search.value='DisplayStatus';
          search.dispatchEvent(new Event('input'));
          document.querySelector('#action-search-dialog .search-run').click();
          return true;
        """)
        wait_for(lambda:run("return document.querySelector('dialog[open] .action-output')?.textContent.endsWith('DP-1'+String.fromCharCode(10)+'Enabled')")=='true')
        assert run("""const result=document.querySelector('dialog[open]');
          if(result.querySelector('h2').textContent!=='Display status'||!result.textContent.includes('Copy result'))return false;
          result.close();return true;""")=='true'
        run("""document.querySelector('#search-actions').click();
          const search = document.querySelector('#action-search-dialog input');
          search.value = 'FixtureLegacyAlias';
          search.dispatchEvent(new Event('input'));
          return true;
        """)
        wait_for(lambda: run("return document.querySelector('#action-search-dialog .search-alias')?.textContent") == 'FixtureLegacyAlias')
        run("document.querySelector('#action-search-dialog .search-close').click();return true;")
        wait_for(lambda: run("return !document.querySelector('#action-search-dialog')") == 'true')
        run("""document.querySelector('[data-action-category=audio] summary').click();
            document.querySelector('[data-action-category=steam] summary').click();
            [...document.querySelectorAll('button')].find(b=>b.textContent === 'Select Audio').click();
            return true;""")
        wait_for(lambda: run("return document.querySelectorAll('#quick-picker select').length") == '2')
        assert run("""const [output,input]=document.querySelectorAll('#quick-picker select');
            if(output.value||input.value||!document.querySelector('#quick-picker .primary').disabled)return false;
            output.value='fixture_sink';output.dispatchEvent(new Event('change'));
            document.querySelector('#quick-picker .primary').click();return true;""") == 'true'
        wait_for(lambda: run("return window.audioSelection?.output==='fixture_sink'&&!window.audioSelection.input&&!document.querySelector('#quick-picker')") == 'true')
        assert run("return document.querySelectorAll('.action-category[open]').length") == '2'
        run("publishCapabilities({componentEnabled:{steam:false}}); return true;")
        wait_for(lambda: run("return !document.querySelector('[data-action-category=steam]')") == 'true')
        assert run("return document.querySelector('[data-action-category=audio]').open") == 'true'
        run("publishCapabilities({componentEnabled:{steam:true}}); return true;")
        wait_for(lambda: run("return !!document.querySelector('[data-action-category=steam]:not([open])')") == 'true')
        run("""document.querySelector('#search-actions').click();
          const search=document.querySelector('#action-search-dialog input');
          search.value='Power Timer';
          search.dispatchEvent(new Event('input'));
          document.querySelector('#action-search-dialog [data-favorite]').click();
          return true;""")
        wait_for(lambda: run("return document.querySelector('#action-search-dialog [data-favorite]')?.getAttribute('aria-pressed')") == 'true')
        run("document.querySelector('#action-search-dialog .search-run').click();return true;")
        wait_for(lambda: run("return !!document.querySelector('details[open] #sleep-timer-card')") == 'true')
        run("""document.querySelector('#sleep-timer-action').value='shutdown';
          document.querySelector('[data-timer-minutes="15"]').click();
          document.querySelector('#sleep-timer-start').click();return true;""")
        wait_for(lambda:run("return document.querySelector('#timer-banner:not([hidden])')?.textContent.includes('Shut down')")=='true')
        run("window.timerFixture.action='suspend';document.querySelector('#timer-banner').click();return true;")
        wait_for(lambda:run("return document.querySelector('#quick-picker #sleep-timer-action')?.value")=='suspend')
        run("document.querySelector('#quick-picker #sleep-timer-cancel').click();return true;")
        wait_for(lambda:run("return document.querySelector('#timer-banner').hidden")=='true')
        run("document.querySelector('#quick-picker').close();return true;")
        run("location.hash='#dashboard';return true;")
        wait_for(lambda: run("return !!document.querySelector('.favorite-entry [aria-label*=\"Power Timer\"]')") == 'true')
        run("""const entry=document.querySelector('.favorite-entry [aria-label*="Power Timer"]').closest('.favorite-entry');
          entry.querySelector('button').click();return true;""")
        wait_for(lambda: run("return !!document.querySelector('details[open] #sleep-timer-card')") == 'true')
        run("location.hash='#dashboard';return true;")
        wait_for(lambda: run("return !!document.querySelector('.favorite-entry')") == 'true')
        run("""document.querySelector('.favorite-entry [aria-label*="Power Timer"]').click();return true;""")
        wait_for(lambda: run("return !document.querySelector('.favorite-entry [aria-label*=\"Power Timer\"]')") == 'true')
        run("window.syncRequests.length=0;location.hash='#displays'; return true;")
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Displays')
        wait_for(lambda: run("return ['connected-displays','gamemode-display','hdmi-cec'].every(key=>syncRequests.includes(key))")=='true')
        assert run("""return [...document.querySelectorAll('#view h2')].slice(0,2).map(heading=>heading.textContent)
            .join(',') === 'Display Profiles,Connected Displays';""") == 'true'
        assert run("""const panel=document.querySelector('#connected-displays').closest('details');
          const closed=!panel.open;panel.open=true;return closed;""")=='true'
        wait_for(lambda: 'Fixture TV' in run('return document.querySelector("#connected-displays")?.innerText'))
        run("""
          window.streamQuestion=bcmCompanion.ask;
          bcmCompanion.ask = window.prompt = window.alert = () => { throw Error('Actions must not open a confirmation'); };
          [...document.querySelectorAll('#connected-displays button')].at(-1).click();
          return true;
        """)
        wait_for(lambda: run('return window.displaySelection') == 'card0-DP-2')
        wait_for(lambda: run('return document.querySelector("#connected-displays .item:last-child")?.textContent.includes("Primary")') == 'true')
        assert run("""const panel=document.querySelector('#connected-displays').closest('details');
          return !panel.open;""")=='true'
        run("""
          [...document.querySelectorAll('button')].find(b => b.textContent === 'New Profile').click();
          const dialog=document.querySelector('.display-question[open]');
          if(!dialog.querySelector('input[type=radio]').checked||dialog.scrollWidth>dialog.clientWidth+1)throw Error('Capture default');
          dialog.querySelector('input').value='Living Room';
          dialog.querySelector('.primary').click();
          return true;
        """)
        wait_for(lambda:run("return !!document.querySelector('[data-new-editor][data-dirty]')")=='true')
        run("""
          const editor = document.querySelector('[data-new-editor]');
          if(window.profileSaves||window.appliedDisplay)throw Error('Created a saved or active profile');
          editor.querySelector('input').value='Living room description';
          const output=[...editor.querySelectorAll('.display-profile-output')].find(row=>row.querySelector('h3').textContent==='DP-2');
          output.querySelector('input[value=unchanged]').click();
          const sound = [...editor.querySelectorAll('details')].find(d => d.querySelector('summary').textContent === 'Audio output');
          sound.open = true;
          const [behavior,device] = sound.querySelectorAll('select');
          behavior.value = 'device';
          behavior.dispatchEvent(new Event('change'));
          device.value = 'fixture_sink';
          device.dispatchEvent(new Event('change'));
          window.scrollTo(0,document.body.scrollHeight);
          if (scrollY <= 0) throw Error('Expected to scroll down to the profile editor.');
          [...editor.querySelectorAll('button')].find(b => b.textContent === 'Save profile').click();
          return true;
        """)
        wait_for(lambda: run('return window.syncedAudio?.target.sink_name') == 'fixture_sink')
        assert run("return !Object.hasOwn(window.syncedOutputs,'DP-2')&&Object.values(window.syncedOutputs).some(output=>output.enabled)")=='true', run("return JSON.stringify(window.syncedOutputs)")
        assert run("return window.profileSaves.toString()") == '1'
        assert run("return !!document.querySelector('main details[data-new-editor][open]')") == 'true'
        assert run("return document.querySelector('#banner').textContent") == 'Synchronizing display profiles…'
        run("window.finishProfileSync();return true;")
        wait_for(lambda: run("return document.querySelector('[data-apply-profile]').disabled") == 'false')
        wait_for(lambda: run("return document.querySelector('#banner').textContent") == 'Display profile saved and synchronized with PC.')
        run("""
          window.profileEditor=()=>document.querySelector('[data-apply-profile]').closest('details');
          const editor=profileEditor();
          editor.open=true;
          editor.querySelector('[data-capture-layout]').click();
          const dlg=document.querySelector('.display-question[open]');
          if(!dlg.textContent.includes('Living Room'))throw Error('Missing capture target');
          dlg.querySelector('button').click();
          if(editor.dataset.dirty)throw Error('Cancel modified layout');
          window.noLayout=true;
          editor.querySelector('[data-capture-layout]').click();
          document.querySelector('.display-question[open] .primary').click();
          return true;
        """)
        wait_for(lambda:run("return !!document.querySelector('.display-question[open] [role=alert]')")=='true')
        assert run("""if(profileEditor().dataset.dirty)return false;
          window.captureScale=1.25;window.noLayout=false;
          document.querySelector('.display-question[open] .primary').click();return true;""")=='true'
        wait_for(lambda:run("return profileEditor().dataset.dirty==='1'")=='true')
        run("""bcmCompanion.ask=()=>true;
          profileEditor().querySelector('[data-apply-profile]').click();return true;""")
        wait_for(lambda:run("return window.appliedDisplay?.draft?.name")=='Living Room')
        assert run("""const {profile}=window.appliedDisplay.draft;
          return profile.outputs['DP-1'].scale===1.25&&profile.outputs['DP-2'].enabled&&
            profile.description==='Living room description'&&profile.audio.target.sink_name==='fixture_sink'&&
            profileEditor().dataset.dirty==='1'&&profileEditor().open&&window.profileSaves===1&&!window.syncedOutputs['DP-2'];""")=='true'
        run("""profileEditor().querySelector('.display-discard').click();return true;""")
        wait_for(lambda:run("return !profileEditor().dataset.dirty&&!profileEditor().querySelector('[data-layout-output=DP-2]')")=='true')
        run("""
          window.rejectDisplayApply = true;
          const apply = document.querySelector('[data-apply-profile]');
          const profile = apply.closest('details');
          profile.open = true;
          profile.querySelector('details').open = true;
          window.scrollTo(0,document.body.scrollHeight);
          apply.click();
          return true;
        """)
        wait_for(lambda: run("return document.querySelector('#banner').textContent") == 'Fixture apply failed.')
        assert run("return document.querySelectorAll('main details[open]').length === 2 && scrollY > 0") == 'true'
        run("window.rejectDisplayApply = false;return true;")
        run("document.querySelector('[data-apply-profile]').click();return true;")
        wait_for(lambda: run("return window.appliedDisplay?.name") == 'Living Room')
        wait_for(lambda: run("return document.querySelector('#banner').textContent") == 'Profile applied.')
        assert run("return !document.querySelector('main details[open]') && scrollY === 0") == 'true'
        wait_for(lambda: run("return document.querySelector('#banner').textContent") == '')
        run("""
          window.holdDisplayApply = true;
          const apply = document.querySelector('[data-apply-profile]');
          const profile = apply.closest('details');
          if (apply.parentElement.tagName !== 'SUMMARY' || apply.getAttribute('aria-label') !== 'Apply Living Room')
            throw Error('Apply must remain next to the saved profile name.');
          if (profile.open) throw Error('Expected the editor to be closed.');
          apply.click();
          if (profile.open) throw Error('Apply opened the profile editor.');
          return true;
        """)
        wait_for(lambda: run("return typeof window.finishDisplayApply === 'function'") == 'true')
        run("location.hash='#system'; return true;")
        wait_for(lambda: run('return !!document.querySelector("[data-action-category=power] summary")') == 'true')
        run("document.querySelector('[data-action-category=power] summary').click(); window.finishDisplayApply();return true;")
        assert run("return document.querySelector('#banner').textContent") == ''
        run("[...document.querySelectorAll('[data-action-category=power] button')].find(b => b.textContent === 'Run').click();return true;")
        wait_for(lambda: run('return window.lastAction?.action') == 'power-0123456789ab')
        run("window.lastAction=null;location.hash='#dashboard';return true;")
        wait_for(lambda:run("return !!document.querySelector('.quick')")=='true')
        run("""
          document.querySelector('.quick').closest('.card').querySelector('button').click();
          const quick=document.getElementById('quick-editor');
          quick.querySelector('[data-quick-choice="category:power"] input').click();
          if(quick.querySelector('[data-quick-choice="microphone"]'))throw Error('Legacy microphone pin');
          const audioChoice=quick.querySelector('[data-quick-choice="audio-output"] input');
          if(!audioChoice.checked)audioChoice.click();
          const displayChoice=quick.querySelector('[data-quick-choice="display-profile"] input');
          if(!displayChoice)throw Error('Missing Select Display quick control');
          if(!displayChoice.checked)displayChoice.click();
          const save=quick.querySelector('.primary');
          save.click();save.click();
          return true;
        """)
        wait_for(lambda:run("""return !!document.querySelector('.quick a[href="#actions/power"]')""")=='true')
        try:
            wait_for(lambda:run("""return !document.querySelector('#quick-editor[open]') &&
              [...document.querySelectorAll('.quick button')].some(button=>button.textContent==='Select Audio'&&!button.disabled)""")=='true',seconds=5)
        except AssertionError:
            raise AssertionError(run("""return JSON.stringify({editor:!!document.querySelector('#quick-editor[open]'),
              hero:document.querySelector('.pc-summary')?.innerText,banner:document.querySelector('#banner')?.innerText,
              buttons:[...document.querySelectorAll('.quick button')].map(b=>[b.textContent,b.disabled])})"""))
        run("""[...document.querySelectorAll('.quick button')].find(button=>button.textContent==='Select Audio').click();return true;""")
        try:
            wait_for(lambda:run("return !!document.querySelector('#quick-picker select')")=='true',seconds=5)
        except AssertionError:
            raise AssertionError(run("return document.querySelector('#quick-picker')?.innerText || 'Picker missing'"))
        assert run("const mic=document.querySelectorAll('#quick-picker select')[1];mic.value='fixture_mic';mic.dispatchEvent(new Event('change'));return mic.value")=='fixture_mic'
        if os.environ.get('BCM_TEST_SCREENSHOTS'):
            subprocess.run(['magick','import','-window',str(page.get_surface().get_xid()),
                            str(Path(os.environ['BCM_TEST_SCREENSHOTS'])/'quick-picker.png')],check=True)
        run("document.querySelector('#quick-picker .primary').click();return true;")
        wait_for(lambda:run("return window.audioSelection?.input==='fixture_mic'&&!document.querySelector('#quick-picker')")=='true')
        run("""[...document.querySelectorAll('.quick button')].find(button=>button.textContent==='Select Display').click();return true;""")
        wait_for(lambda:run("return !!document.querySelector('#quick-picker optgroup[label=\"Individual Displays\"]')")=='true')
        assert run("""return !!document.querySelector('#quick-picker optgroup[label="Display Profiles"]') &&
          !!document.querySelector('#quick-picker option[value="display:card0-DP-1"]');""")=='true'
        run("""bcmCompanion.ask=()=>true;
          const choice=document.querySelector('#quick-picker select');choice.value='display:card0-DP-1';
          choice.dispatchEvent(new Event('change'));document.querySelector('#quick-picker .primary').click();return true;""")
        wait_for(lambda:run("return window.displaySelection==='card0-DP-1'&&!document.querySelector('#quick-picker')")=='true')
        run("""document.querySelector('.quick a[href="#actions/power"]').click();return true;""")
        wait_for(lambda:run("return !!document.querySelector('[data-action-category=power][open]')")=='true')
        assert run("return !window.lastAction && document.querySelectorAll('[data-action-category]').length===1")=='true'
        run("""
          location.hash = '#actions';
          return true;
        """)
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Actions')
        run("""
          document.querySelector('.masthead #search-actions').click();
          const search = document.querySelector('dialog input[type=search]');
          search.value = 'fixture power';
          search.dispatchEvent(new Event('input'));
          return true;
        """)
        assert 'Fixture power action' in run('return document.querySelector("dialog").innerText')
        run("""
          window.lastAction = null;
          document.querySelector('dialog [data-favorite]').click();
          return true;
        """)
        wait_for(lambda: run("return document.querySelector('dialog [data-favorite]')?.getAttribute('aria-pressed')") == 'true')
        wait_for(lambda: run("return window.savedFavorite === true") == 'true')
        assert run("return window.lastAction === null && !!document.querySelector('dialog[open]')") == 'true'
        run("document.querySelector('dialog [data-favorite]').click();return true;")
        wait_for(lambda: run("return window.savedFavorite === false") == 'true')
        run("window.publishRemoteChange();return true;")
        wait_for(lambda: run("return document.querySelector('dialog [data-favorite]')?.getAttribute('aria-pressed')") == 'true')
        assert run("return document.querySelector('dialog input').value") == 'fixture power'
        page.set_default_size(760,390)
        wait_for(lambda: run("return innerWidth > innerHeight") == 'true')
        assert run("""
          const dialog = document.querySelector('#action-search-dialog');
          return dialog.clientWidth > innerWidth * .65 && dialog.scrollWidth === dialog.clientWidth;
        """) == 'true'
        page.set_default_size(390,760)
        wait_for(lambda: run("return innerWidth < innerHeight") == 'true')
        run("""
          window.restartRemoteFixture();
          window.dispatchEvent(new Event('online'));
          window.dispatchEvent(new Event('pageshow'));
          return true;
        """)
        run("""
          window.lastAction = null;
          [...document.querySelectorAll('dialog button')].find(button => button.textContent === 'Run').click();
          return true;
        """)
        wait_for(lambda: run('return window.lastAction?.action') == 'power-0123456789ab')
        run("""
          document.querySelector('#search-actions').click();
          const search = document.querySelector('dialog input[type=search]');
          search.value = 'clipboardsend';
          search.dispatchEvent(new Event('input'));
          [...document.querySelectorAll('dialog button')].find(button => button.textContent === 'Open Clipboard').click();
          return true;
        """)
        wait_for(lambda:run("return !!document.querySelector('#clipboard-text')")=='true')
        run("""
          const field = document.querySelector('#clipboard-text');
          field.value = 'Local draft';
          field.dispatchEvent(new Event('input'));
          document.querySelector('[aria-label="Clear text"]').click();
          return true;
        """)
        assert run("return document.querySelector('#clipboard-text').value") == ''
        assert run("return document.querySelector('[aria-label=\"Clear text\"]').disabled") == 'true'
        assert run("return !!document.querySelector('.masthead #pc-picker')") == 'false'
        run("location.hash='#dashboard';return true;")
        wait_for(lambda: 'Desktop Mode' in run("return document.querySelector('.pc-summary')?.innerText || ''"))
        assert 'Local HTTPS' in run("return document.querySelector('.pc-summary').innerText")
        assert run("return !document.querySelector('.metrics') && !!document.querySelector('.quick')") == 'true'
        assert run("""
          const version=document.querySelector('[name=bcm-remote-build]').content;
          const ui=await import('./ui.js?b='+version);
          const storage=await import('./storage.js?b='+version);
          const pc=(await storage.pcs())[0];
          const state={connection:'Online',checkedAt:1,components:{audio:true},mode:'https'};
          const hooks={action:()=>{},sync:()=>{},companion:async()=>({rows:[]})};
          const root=ui.dashboard(pc,state,hooks);
          document.querySelector('main').append(root);
          try{
            const hero=root.querySelector('.pc-summary'),quick=root.querySelector('.quick');
            for(const [connection,session,label] of [['Online','game','Game Mode'],['Online','wayland','Desktop Mode'],
              ['Connecting','game','Connecting'],['Unreachable','game','Disconnected'],['Online','','Connected']]){
              const view=ui.dashboard(pc,{...state,connection,session},hooks);
              if(view.querySelector('.pc-summary .pill').textContent!==label||view.querySelector('.pc-summary').innerText.includes('Session'))return false;
            }
            const devices=[true,false].map((enabled,id)=>({enabled,id:String(id),name:'Controller',canToggle:true}));
            devices.push({id:'2',enabled:true,hardwareEnabled:true,canToggle:true,name:'Keyboard',managerOnly:true});
            const calls=[];
            const wake=ui.devicesWakePage({...pc,scopes:[]},{...state,devicesWake:{devices}},{
              deviceAction:async data=>{calls.push(data);return data.id==='0'?undefined:{message:'Saved',enabled:true};}
            },'wake');
            root.append(wake);
            const boxes=wake.querySelectorAll('input[type=checkbox]');
            if(wake.querySelectorAll('.wake-item input[role=switch]').length!==2||wake.querySelectorAll('.wake-item')[2].querySelector('input')||!wake.textContent.includes('Manager only'))return false;
            boxes[0].click();boxes[1].click();
            if(!boxes[0].checked||boxes[1].checked||!boxes[0].disabled)return false;
            await Promise.resolve();
            if(!boxes[0].checked||!boxes[1].checked||calls.map(c=>c.action).join()!=='disable,enable')return false;
            wake.remove();
            const details=hero.querySelector('details');
            details.open=true;details.querySelector('summary').focus();
            const updated=ui.dashboard(pc,{...state,checkedAt:Date.now()},hooks,root);
            if(updated!==root||root.querySelector('.pc-summary')!==hero||root.querySelector('.quick')!==quick||
                !details.open||document.activeElement!==details.querySelector('summary'))throw Error('Dashboard replaced during sync');
            return true;
          }finally{root.remove();}
        """)=='true'
        for width,height in [(360,740),(740,360),(820,1180),(1180,820),(1366,800)]:
            page.set_default_size(width,height)
            wait_for(lambda:run(f"return innerWidth==={width} && innerHeight==={height}")=='true')
            assert run("""
              document.querySelector('.quick').closest('.card').querySelector('button').click();
              const editor=document.querySelector('#quick-editor');
              try {
                for (const theme of ['light','dark']) {
                  document.documentElement.dataset.theme=theme;
                  if (editor.scrollWidth>editor.clientWidth+1 || editor.getBoundingClientRect().right>innerWidth+1 ||
                      editor.getBoundingClientRect().bottom>innerHeight+1) throw Error('Quick Access editor overflow '+innerWidth);
                  const entries=[...editor.querySelectorAll('[data-quick-choice]')];
                  if (!entries.length || entries.some(row=>row.scrollWidth>row.clientWidth+1))
                    throw Error('Quick Access row overflow '+innerWidth);
                }
                if (innerWidth===740 && innerHeight===360) {
                  const orderEl=editor.querySelector('.quick-order');
                  if (orderEl && getComputedStyle(orderEl).gridTemplateColumns.split(' ').length!==2)
                    throw Error('Quick Access landscape 2-column order missing');
                  const footerRect=editor.querySelector(':scope > .toolbar').getBoundingClientRect();
                  if (footerRect.bottom>innerHeight+1)
                    throw Error('Quick Access Save/Cancel footer clipped in landscape');
                }
              } finally {
                document.documentElement.dataset.theme='auto';
                editor.close();
              }
              const version=document.querySelector('[name=bcm-remote-build]').content;
              const ui=await import('./ui.js?b='+version);
              const store=await import('./storage.js?b='+version);
              const pc=(await store.pcs())[0];
              pc.draft.favorites={'power-0123456789ab':'LongFavoriteName'.repeat(4)};
              pc.quickAccess=['settings','actions','controllers','clipboard','dashboard'];
              const fixture=document.createElement('div');
              document.querySelector('main').append(fixture);
              try {
                const onlinePC={...pc,scopes:[...pc.scopes,'automation'],quickAccess:['launcher','app-launcher']};
                const companion=async(_,route,payload)=>payload.op==='apps'
                  ?{apps:[{id:'steam-220',kind:'Game',name:'Fixture',running:true}]}:{items:[]};
                fixture.append(ui.dashboard(onlinePC,{connection:'Online'},{companion,sync:()=>{}}));
                if(fixture.querySelector('.quick a[href="#launcher"]')?.textContent.trim()!=='Apps & Automation')
                  throw Error('Apps link missing');
                const steamPC={...pc,scopes:['steam-view'],quickAccess:['steam-library','steam-control']};
                const steamDashboard=ui.dashboard(steamPC,{connection:'Online'},{sync:()=>{},
                  companion:async()=>({status:'Connected',items:[{id:42,name:'Example game'}],
                    caps:[],downloads:[],folders:[]})});
                fixture.append(steamDashboard);
                if(!steamDashboard.querySelector('.quick a[href="#steam-library"]'))throw Error('Missing Steam navigation');
                const steamButton=[...steamDashboard.querySelectorAll('.quick button')].find(b=>b.textContent.includes('Steam Controls'));
                if(!steamButton)throw Error('Missing Steam Controls');
                steamButton.click();
                await new Promise(resolve=>requestAnimationFrame(resolve));
                const steamDialog=document.querySelector('#quick-picker');
                if(!steamDialog?.open||!steamDialog.textContent.includes('Example game')||
                   steamDialog.scrollWidth>steamDialog.clientWidth+1||steamDialog.textContent.includes('Uninstall'))
                  throw Error('Read-only Steam Controls at '+innerWidth);
                steamDialog.close();steamDashboard.remove();
                await new Promise(resolve=>requestAnimationFrame(resolve));
                const empty=ui.dashboard(null,{connection:'Offline'},{});
                if(!empty.textContent.includes('No paired PCs')||!empty.querySelector('a[href="#settings"]'))
                  throw Error('Missing pairing link');
                const tools=ui.launcherPage(onlinePC,{connection:'Online'},{companion});
                fixture.append(tools);
                await new Promise(resolve=>requestAnimationFrame(resolve));
                if([...tools.querySelectorAll('[data-automation-tab]')].map(b=>b.textContent).join('|')!==
                   'App Launcher|Routines|Scheduled Actions|Automations'||tools.scrollWidth>tools.clientWidth+1)
                  throw Error('Apps navigation failed at '+innerWidth);
                tools.remove();
                fixture.querySelector('.quick button').click();
                await new Promise(resolve=>requestAnimationFrame(resolve));
                const launcher=document.querySelector('#quick-picker[open]');
                if(/\\b(null|undefined|NaN)\\b|\\[object Object\\]/.test(launcher?.innerText)||!launcher?.querySelector('[data-launch]')||launcher.querySelector('[role=tab]')||
                    !launcher.textContent.includes('Running')||launcher.scrollWidth>launcher.clientWidth+1||
                    launcher.querySelector('input')===document.activeElement||
                    getComputedStyle(document.documentElement).overflowY!=='hidden')throw Error('Quick launch dialog failed at '+innerWidth);
                launcher.close();
                await new Promise(resolve=>requestAnimationFrame(resolve));
                for (const split of ['stack','wide','narrow','equal']) for (const quickFirst of [true,false]) {
                  pc.dashboardLayout={split,quickFirst};
                  fixture.replaceChildren(ui.dashboard(pc,{connection:'Offline'},{action:()=>{},sync:()=>{}}));
                  const panels=fixture.querySelector('.dash-panels');
                  if (panels.querySelector('.now-playing')) throw Error('Offline player');
                  const player={app:'Browser',title:'LongTrack'.repeat(30),status:'Playing',id:'1',artist:'Artist',
                    actions:['Pause','Next','Volume','Seek'],duration:600,position:30,rate:1,volume:.7};
                  const live={connection:'Online',nowPlaying:true,media:{players:[player,{...player,id:'2'}],received:performance.now()}};
                  const calls=[];
                  const hooks={media:cmd=>calls.push(cmd)};
                  pc.scopes=['control'];
                  for (const pos of [0,1,2]) {
                    pc.dashboardLayout.mediaPosition=pos;
                    ui.updateMedia(panels,pc,live,hooks);
                    const panel=panels.children[pos];
                    if (!panel.matches('.now-playing') || !panel.querySelector('select') || panel.querySelector('img') ||
                        panel.querySelector('[aria-label=Previous]')) throw Error('Media capabilities or placement');
                    panel.querySelector('details').open=true;
                    for (const theme of ['light','dark']) {
                      document.documentElement.dataset.theme=theme;
                      if (panel.scrollWidth>panel.clientWidth+1) throw Error('Media overflow '+innerWidth+' '+split);
                    }
                  }
                  document.documentElement.dataset.theme='auto';
                  const picker=panels.querySelector('select');
                  const chosen=[];
                  hooks.choosePlayer=value=>{
                    chosen.push(value);
                    live.mediaChoice=value;
                    ui.updateMedia(panels,pc,live,hooks);
                  };
                  for (const id of ['2','','2']) {
                    picker.focus();
                    ui.updateMedia(panels,pc,live,hooks);
                    picker.value=id;
                    picker.dispatchEvent(new Event('change',{bubbles:true}));
                    ui.updateMedia(panels,pc,live,hooks);
                    if (!picker.isConnected || picker.value!==id || document.activeElement===picker)
                      throw Error('Selector replaced, refocused or reset');
                  }
                  if (chosen.join(',')!=='2,,2') throw Error('Duplicate selection');
                  ui.updateMedia(panels,pc,live,hooks);
                  panels.querySelector('[aria-label=Pause]').click();
                  const volume=panels.querySelector('[aria-label="Application volume"]');
                  volume.value=42;volume.dispatchEvent(new Event('input'));
                  ui.updateMedia(panels,pc,live,hooks);
                  if (!volume.isConnected || volume.value!=='42') throw Error('Slider overwritten');
                  volume.dispatchEvent(new Event('change'));
                  panels.querySelector('.now-playing details button').click();
                  if (calls[0].id!=='2' || calls[1].value!==.42 || calls[2].value!==0) throw Error('Incorrect player target');
                  live.media.players[1].actions=['Pause'];
                  live.media.systemVolume={volume:.32,muted:false};
                  ui.updateMedia(panels,pc,live,hooks);
                  if (panels.querySelector('[aria-label="System volume"]').value!=='32') throw Error('System volume');
                  panels.querySelector('.now-playing details button').click();
                  if (calls.at(-1).action!=='SystemMute') throw Error('Wrong mute target');
                  const testPC={...pc,quickAccess:['actions','system-volume','system-volume','settings']};
                  live.components={audio:true};
                  live.actionGroups=[{id:'audio',title:'Audio',entries:[{id:'vol',name:'Volume up',component:'audio'}]}];
                  const demo=ui.dashboard(testPC,live,hooks);
                  fixture.append(demo);
                  const quick=demo.querySelector('.quick');
                  const source=quick.querySelector('input');
                  const audio=ui.actionPage(testPC,live,hooks,new Set(['audio']));
                  demo.append(audio);
                  const first=audio.querySelector('[data-action-category=audio] .stack').firstElementChild;
                  if (!first.matches('.system-volume') || !audio.querySelector('.action-entry') ||
                      quick.querySelectorAll('.system-volume').length!==1 ||
                      quick.querySelector('.system-volume').clientWidth<quick.clientWidth-1) throw Error('Volume row');
                  if(demo.querySelector('.now-playing > .system-volume'))throw Error('Duplicate System volume');
                  source.value=63;
                  source.dispatchEvent(new Event('input'));
                  ui.refreshVolume(demo,{volume:.12,muted:true});
                  const sliders=()=>[...demo.querySelectorAll('.system-volume input')];
                  if (sliders().length!==2 || sliders().some(el=>el.value!=='63')) throw Error('Stale volume');
                  source.dispatchEvent(new Event('change'));
                  if (calls.at(-1).value!==.63 || calls.at(-1).id) throw Error('Incorrect output target');
                  ui.refreshVolume(demo,{volume:.21,muted:true});
                  if (sliders().some(el=>el.value!=='21') || first.querySelector('button').textContent!=='Unmute')
                    throw Error('External volume');
                  for (const theme of ['light','dark']) {
                    document.documentElement.dataset.theme=theme;
                    if ([...demo.querySelectorAll('.system-volume')].some(el=>el.scrollWidth>el.clientWidth+1))
                      throw Error('Volume overflow');
                  }
                  ui.refreshVolume(demo,null);
                  if (!quick.querySelector('.system-volume:not([hidden]) input:disabled')||demo.querySelector('.system-volume input:enabled')) throw Error('Offline volume');
                  demo.remove();
                  pc.dashboardLayout.nowPlaying=false;
                  ui.updateMedia(panels,pc,live,hooks);
                  if (panels.children.length!==2) throw Error('Disabled player left a gap');
                  const entry=fixture.querySelector('.favorite-entry');
                  if (!entry) throw Error('Missing fixture favorite');
                  for (let i=0;i<8;i++) entry.parentNode.append(entry.cloneNode(true));
                  for (const el of fixture.querySelectorAll('.dash-panels,.card,.favorite-entry,.quick-link,.btn'))
                    if (el.scrollWidth>el.clientWidth+1) throw Error('Overflow '+split+' '+el.className+' '+innerWidth);
                  const [action,star]=[...entry.children].map(el=>el.getBoundingClientRect());
                  if (action.right>star.left || star.bottom>action.bottom+1) throw Error('Detached star');
                }
              } finally {fixture.remove();}
              return true;
            """)=='true'
        page.set_default_size(390,760)
        wait_for(lambda:run('return innerWidth===390')=='true')
        run("location.hash='#displays'; return true;")
        wait_for(lambda: run('return document.querySelector("main h1")?.textContent') == 'Displays')
        run("""
          bcmCompanion.ask = () => true;
          const profile = document.querySelector('[data-apply-profile]').closest('details');
          profile.open = true;
          profile.querySelector('details').open = true;
          window.scrollTo(0,document.body.scrollHeight);
          [...profile.querySelectorAll('button')].find(b => b.textContent === 'Delete').click();
          return true;
        """)
        wait_for(lambda: run("return document.querySelector('#banner').textContent").startswith('Display profile saved'))
        assert run("return !document.querySelector('main details[open], [data-apply-profile]') && scrollY === 0") == 'true'
        keyboard_batches = json.loads(run(r"""
          const {StreamingKeyboard} = await import('./streaming-keyboard.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
          const batches = [], controller = new AbortController();
          const keyboard = new StreamingKeyboard(document,{
            send:async edits => batches.push(edits), state:()=>{}, forward:()=>{},
            error:message => {throw Error(message);}, signal:controller.signal,
          });
          if (!keyboard.toggle() || document.activeElement !== keyboard.input) throw Error('Proxy did not get focus');
          const type = (text,inputType='insertText',isComposing=false) => {
            keyboard.input.value = '\u200b'+text;
            keyboard.input.dispatchEvent(new InputEvent('input',{inputType,isComposing,bubbles:true}));
          };
          type('C');type('Ca');type('Caf');type('Cafe 42');
          await keyboard.flush();
          type('Café 42','insertReplacementText');
          await keyboard.flush();
          keyboard.input.dispatchEvent(new CompositionEvent('compositionstart'));
          type('Café 42 日','insertCompositionText',true);
          await keyboard.flush();
          if (batches.length !== 2) throw Error('Forwarded unfinished composition');
          keyboard.input.dispatchEvent(new CompositionEvent('compositionend'));
          type('Café 42 日本','insertCompositionText');
          await keyboard.flush();
          keyboard.input.dispatchEvent(new InputEvent('beforeinput',{inputType:'insertLineBreak',cancelable:true}));
          await keyboard.flush();
          type('x');type('','deleteContentBackward');
          await keyboard.flush();
          keyboard.input.dispatchEvent(new InputEvent('beforeinput',{inputType:'deleteContentBackward',cancelable:true}));
          await keyboard.flush();
          type('Voce: sì!','insertReplacementText');
          await keyboard.flush();
          keyboard.paste('\n--copy 😀');
          await keyboard.flush();
          keyboard.toggle();
          if (keyboard.active || document.activeElement === keyboard.input) throw Error('Proxy was not closed');
          controller.abort();
          return JSON.stringify(batches);
        """))
        assert keyboard_batches == [
            [{'erase':0,'text':'Cafe 42'}], [{'erase':4,'text':'é 42'}],
            [{'erase':0,'text':' 日本'}], [{'key':'Enter'}], [{'erase':1}],
            [{'erase':0,'text':'Voce: sì!'}], [{'erase':0,'text':'\n--copy 😀'}],
        ], keyboard_batches
        assert run("""
          const {playbackState} = await import('./streaming-audio.js?b=' + document.querySelector('meta[name="bcm-remote-build"]').content);
          return playbackState({packets:10,samples:480,time:1},{packets:30,samples:1440,time:2}) === 'playing' &&
            playbackState({packets:10,samples:480,time:1},{packets:30,samples:480,time:2}) === 'stalled' &&
            playbackState({packets:10,samples:480,time:1},{packets:10,samples:480,time:1}) === 'waiting';
        """) == 'true'
        # The offline shell tests stopped the original server. Reopen its
        # origin only for the same-origin viewer frame geometry fixture.
        geometry_http = ThreadingHTTPServer(('127.0.0.1', http.server_port),
                                            partial(StaticHandler, directory=directory))
        threading.Thread(target=geometry_http.serve_forever, daemon=True).start()
        try:
            assert run("""
          const build=document.querySelector('[name=bcm-remote-build]').content;
          const {streamingPage,streamingStage,icon}=await import('./ui.js?b='+build);
          const {trackStreamingViewport,trackStreamingControls,exitStreamingFullscreen,toggleStreamingFullscreen,attachStreamingViewer,streamingPan,virtualDisplayDimensions}=await import('./streaming-viewer.js?b='+build);
          const element=streamingPage({});element.append(streamingStage({}));document.body.append(element);
          const stage=element.querySelector('#streaming-stage'),viewer=stage.querySelector('#streaming-viewer');
          const area=stage.querySelector('#streaming-controls-area'),trigger=stage.querySelector('#streaming-controls-toggle');
          const bar=stage.querySelector('#streaming-function-bar');
          const life=new AbortController();stage.hidden=false;stage.classList.add('streaming-immersive');
          let preference={mode:'safe'};
          const root=document.documentElement,viewport=new EventTarget(),layout={width:390,height:844};
          const measure=document.getElementById('viewport-measure');
          const dynamic=(width,height)=>{measure.style.width=width+'px';measure.style.height=height+'px';};
          dynamic(390,824);
          const portrait={width:390,height:824,offsetTop:20,offsetLeft:0,scale:1};
          const landscape={width:844,height:390,offsetTop:0,offsetLeft:0,scale:1};
          Object.assign(viewport,portrait);
          const original=Object.getOwnPropertyDescriptor(window,'visualViewport');
          const fullscreen=Object.getOwnPropertyDescriptor(document,'fullscreenElement');
          Object.defineProperty(window,'visualViewport',{configurable:true,value:viewport});
          Object.defineProperties(root,{clientWidth:{configurable:true,get:()=>layout.width},clientHeight:{configurable:true,get:()=>layout.height}});
          const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
          const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
          const settle=async expected=>{
            await delay(220);await frame();await frame();
            if(!expected)return;
            const deadline=performance.now()+1500;
            while(!same(rect(viewer),expected)&&performance.now()<deadline){await delay(30);await frame();}
          };
          const close=(a,b)=>Math.abs(a-b)<1;
          const rect=element=>{const {top,left,width,height}=element.getBoundingClientRect();return [top,left,width,height];};
          const same=(a,b)=>a.every((value,i)=>close(value,b[i]));
          const fit=(expected,label)=>{
            const a=rect(stage),b=rect(viewer),bounds=area.getBoundingClientRect();
            if(!same(b,expected)||b[0]<a[0]-1||b[1]<a[1]-1||b[0]+b[3]>a[0]+a[3]+1||b[1]+b[2]>a[1]+a[2]+1)throw Error(label+': '+JSON.stringify({stage:a,viewer:b,expected}));
            const visible=bar.hidden?trigger:bar,r=visible.getBoundingClientRect();
            if(r.left<bounds.left-1||r.right>bounds.right+1||r.top<bounds.top-1||r.bottom>bounds.bottom+1||getComputedStyle(visible).visibility!=='visible')
              throw Error(label+': floating controls outside the usable viewport');
          };
          const orient=(width,height)=>{Object.assign(layout,{width,height});dynamic(width,height);window.dispatchEvent(new Event('orientationchange'));};
          try{
            const controls=trackStreamingControls(stage,life.signal,{icon,preferences:{positions:{portrait:{collapsed:{x:0,y:.8},bar:{x:0,y:.5}},landscape:{collapsed:{x:1,y:.2},bar:{x:1,y:.5}}}}});
            let dismissals=0;
            trackStreamingViewport(stage,life.signal,()=>dismissals++,()=>preference);fit([20,0,390,824],'Initial portrait');
            const first=rect(trigger);
            for(let cycle=0;cycle<2;cycle++){
              // Layout rotates before VisualViewport; the previous dimensions cannot fit.
              area.dataset.asleep='';orient(844,390);await settle([0,0,844,390]);fit([0,0,844,390],'Early landscape');
              Object.assign(viewport,landscape);viewport.dispatchEvent(new Event('resize'));await settle([0,0,844,390]);
              fit([0,0,844,390],'Settled landscape');
              if(trigger.getBoundingClientRect().right<area.getBoundingClientRect().right-60)throw Error('Landscape edge lost');
              area.dataset.asleep='';orient(390,844);await settle([0,0,390,844]);fit([0,0,390,844],'Early portrait');
              // A delayed update beyond the original 160 ms check may have no event.
              await delay(300);Object.assign(viewport,portrait,{offsetTop:120,offsetLeft:75});
              dynamic(390,824);await settle([20,0,390,824]);fit([20,0,390,824],'Late portrait');
              if(!same(first,rect(trigger)))throw Error('Portrait position changed after rotation');
            }
            const change=(mode,portrait={},landscape={})=>{
              preference={mode,portrait,landscape};stage.dispatchEvent(new Event('streaming-area-change'));
            };
            const expectViewer=(expected,label)=>{
              if(!same(rect(viewer),expected))throw Error(label+': '+JSON.stringify(rect(viewer)));
            };
            root.style.setProperty('--streaming-safe-top','20px');
            root.style.setProperty('--streaming-safe-bottom','34px');
            change('safe');expectViewer([20,0,390,790],'Safe Area excludes only remaining unsafe edges');
            change('full');expectViewer([20,0,390,824],'Full Screen');
            if(!same(rect(area),[20,0,390,790]))throw Error('Full Screen control protection');
            change('custom',{bottom:80},{left:60,right:20});
            expectViewer([20,0,390,744],'Bottom-only margin');
            const [w,h]=virtualDisplayDimensions({...stage.streamingArea.usable,dpr:3},[1280,720],'auto',true);
            if(w!==1128||h!==2160)throw Error('Match Device did not use the shortened rectangle');
            const iframe=document.createElement('iframe');iframe.className='streaming-stream';iframe.src='/bcm-streaming/geometry-fixture.html';
            await new Promise((resolve,reject)=>{
              const timeout=setTimeout(()=>reject(Error('Viewer geometry fixture did not load')),10000);
              iframe.addEventListener('load',()=>{clearTimeout(timeout);resolve();},{once:true});viewer.append(iframe);
            });
            const doc=iframe.contentDocument;
            const video=doc.querySelector('video');
            Object.defineProperties(video,{videoWidth:{value:w},videoHeight:{value:h}});
            const viewerLife=new AbortController();
            life.signal.addEventListener('abort',()=>viewerLife.abort(),{once:true});
            const overlay=doc.createElement('div');
            overlay.id='modal-overlay';
            overlay.innerHTML='<style>.modal-disabled{visibility:hidden;opacity:0}</style><div id="modal-parent"><div class="modal-video-connect">Connecting</div></div>';
            doc.body.append(overlay);
            attachStreamingViewer(iframe,{stage,controls,signal:viewerLife.signal,keyboardState:()=>{},
              touchPreferences:()=>({touchMode:'directPointer',pointerOffset:0})});
            expectViewer([0,0,390,844],'Visible connection dialog');
            overlay.classList.add('modal-disabled');await frame();
            expectViewer([20,0,390,744],'Hidden connection dialog restores custom margins');
            change('safe');
            overlay.classList.remove('modal-disabled');await frame();
            expectViewer([0,0,390,844],'Reopened connection dialog');
            overlay.classList.add('modal-disabled');await frame();
            expectViewer([20,0,390,790],'Hidden connection dialog restores safe area');
            change('custom',{bottom:80},{left:60,right:20});
            let leaked=0;
            doc.addEventListener('keydown',()=>leaked++,{signal:viewerLife.signal});
            controls.openSettings();
            doc.dispatchEvent(new iframe.contentWindow.KeyboardEvent('keydown',{key:'a',code:'KeyA',bubbles:true,cancelable:true}));
            if(leaked)throw Error('Overlay forwarded a key');
            controls.close();
            let pointer;
            const engine={connected:true,controlStream:{},sendMousePositionClientCoordinates(x,y,r){
              pointer=[(x-r.left)/r.width,(y-r.top)/r.height];
            }};
            iframe.contentWindow.app={stream:{getInput:()=>engine},getStreamRect(){
              const r=video.getBoundingClientRect(),scale=Math.min(r.width/w,r.height/h);
              return new DOMRect(r.left+(r.width-w*scale)/2,r.top+(r.height-h*scale)/2,w*scale,h*scale);
            }};
            const pan=streamingPan(stage,viewerLife.signal,controls);pan.attach(iframe,viewerLife.signal);
            // Same-origin input coordinates are local to the inset iframe.
            const testCoordinates=(zoom,x=0,y=0)=>{
              const frameBounds=iframe.getBoundingClientRect(),r=video.getBoundingClientRect();
              if(!same(rect(video),[y+744*(1-zoom)/2,x+390*(1-zoom)/2,390*zoom,744*zoom]))
                throw Error('Transformed media rectangle does not match the inset frame: '+JSON.stringify({zoom,video:rect(video),frame:rect(iframe),viewer:rect(viewer),style:doc.defaultView.getComputedStyle(video).cssText}));
              const scale=Math.min(r.width/w,r.height/h);
              const left=r.left+(r.width-w*scale)/2,top=r.top+(r.height-h*scale)/2;
              for(const [dx,dy] of [[-90,-160],[0,0],[90,160]]){
                const parentX=195+x+dx,parentY=20+372+y+dy;
                const mappedX=(parentX-frameBounds.left-left)/(w*scale),mappedY=(parentY-frameBounds.top-top)/(h*scale);
                const expectedScale=Math.min(390/w,744/h)*zoom;
                if(Math.abs(mappedX-(.5+dx/(w*expectedScale)))>1e-6||
                   Math.abs(mappedY-(.5+dy/(h*expectedScale)))>1e-6)throw Error('Inset/zoom input coordinates');
              }
              if(doc.defaultView.getComputedStyle(video).objectFit!=='contain'||!same(rect(iframe),rect(viewer)))throw Error('Video fit: '+JSON.stringify([rect(iframe),rect(viewer),rect(video)]));
            };
            const pad=stage.querySelector('#streaming-pan');
            const drag=(dx,dy)=>{
              for(const [type,x,y] of [['pointerdown',180,410],['pointermove',180+dx,410+dy],['pointerup',180+dx,410+dy]])
                pad.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,pointerId:9,pointerType:'touch',button:0,clientX:x,clientY:y}));
            };
            for(const zoom of [1,1.25]){
              if(zoom>1)pan.zoomIn();
              testCoordinates(zoom);
              stage.classList.add('streaming-keyboard-open');
              Object.assign(viewport,{width:320,height:400,offsetTop:80,offsetLeft:30});
              viewport.dispatchEvent(new Event('resize'));await settle();
              pan.toggle();
              const y=460-392-372*zoom;
              drag(35,-200);drag(0,y+200);
              pan.toggle();
              if(!pad.hidden||!pan.modified||!close(20+video.getBoundingClientRect().bottom,460))throw Error('Bottom edge above keyboard');
              testCoordinates(zoom,35,y);
              pointer=null;
              const touches=[{identifier:1,clientX:230,clientY:439}];
              for(const type of ['touchstart','touchend']){
                const event=new Event(type,{bubbles:true,cancelable:true});
                Object.assign(event,{touches:type==='touchstart'?touches:[],changedTouches:touches});
                video.dispatchEvent(event);
              }
              if(!pointer||Math.abs(pointer[0]-.5)>1e-5||Math.abs(pointer[1]-(1-1/(744*zoom)))>1e-5)
                throw Error('Direct Pointer near translated bottom edge: '+JSON.stringify(pointer));
              stage.classList.remove('streaming-keyboard-open');
              Object.assign(viewport,portrait);viewport.dispatchEvent(new Event('resize'));await settle();
              testCoordinates(zoom,35,y);
              pan.toggle();drag(0,900);pan.toggle();
              const chosen=rect(video);
              stage.classList.add('streaming-keyboard-open');
              Object.assign(viewport,{height:300});
              stage.dispatchEvent(new Event('streaming-area-change'));
              if(!close(video.getBoundingClientRect().top,252))throw Error('Keyboard hid the reachable strip');
              stage.classList.remove('streaming-keyboard-open');
              Object.assign(viewport,portrait);stage.dispatchEvent(new Event('streaming-area-change'));
              if(!same(chosen,rect(video)))throw Error('Transient clamp overwrote chosen view');
              pan.center();testCoordinates(1);
              if(pan.modified||!pad.hidden)throw Error('Reset after keyboard');
            }
            viewerLife.abort();iframe.remove();
            // Layout and cutout rotate independently. Custom margins ignore
            // the reported safe margins, while controls follow only the system edges.
            orient(844,390);Object.assign(viewport,landscape);
            root.style.setProperty('--streaming-safe-top','0px');
            root.style.setProperty('--streaming-safe-bottom','21px');
            root.style.setProperty('--streaming-safe-left','52px');
            root.style.setProperty('--streaming-safe-right','52px');
            viewport.dispatchEvent(new Event('resize'));await settle();
            expectViewer([0,60,764,390],'Independent landscape margins');
            if(!same(rect(area),[0,52,740,369]))throw Error('Landscape controls intersection');
            orient(390,844);Object.assign(viewport,portrait);dynamic(390,824);
            root.style.setProperty('--streaming-safe-top','20px');
            root.style.setProperty('--streaming-safe-bottom','34px');
            root.style.removeProperty('--streaming-safe-left');root.style.removeProperty('--streaming-safe-right');
            viewport.dispatchEvent(new Event('resize'));await settle();
            expectViewer([20,0,390,744],'Return to custom portrait');
            root.style.removeProperty('--streaming-safe-top');root.style.removeProperty('--streaming-safe-bottom');
            change('safe');fit([20,0,390,824],'Reset Safe Area');
            // Valid visual offsets and zoomed dimensions must still be respected.
            Object.assign(viewport,{width:320,height:680,offsetTop:70,offsetLeft:25,scale:1.2});
            viewport.dispatchEvent(new Event('resize'));await settle();fit([70,25,320,680],'Scaled viewport');
            Object.assign(viewport,portrait);viewport.dispatchEvent(new Event('resize'));await settle();
            const originalRect=rect(viewer);
            stage.classList.add('streaming-keyboard-open');Object.assign(viewport,{width:320,height:400,offsetTop:80,offsetLeft:30});
            viewport.dispatchEvent(new Event('resize'));await settle();
            if(!same(rect(viewer),originalRect)||!same(rect(area),[80,30,320,400]))throw Error('Keyboard moved video or clipped controls');
            // Android can resize the layout viewport itself without changing
            // the device orientation or the unoccluded media rectangle.
            layout.height=360;dynamic(390,360);Object.assign(viewport,{width:390,height:360,offsetTop:0,offsetLeft:0});
            viewport.dispatchEvent(new Event('resize'));await settle();
            if(!same(rect(viewer),originalRect)||!same(rect(area),[20,0,390,340]))throw Error('Content-resizing keyboard changed media');
            layout.height=844;dynamic(390,824);Object.assign(viewport,{width:320,height:400,offsetTop:80,offsetLeft:30});
            viewport.dispatchEvent(new Event('resize'));await settle();
            stage.classList.remove('streaming-keyboard-open');
            stage.dispatchEvent(new Event('keyboard-visibility'));await settle();
            if(!same(rect(viewer),originalRect)||!stage.streamingArea.keyboard)throw Error('Early keyboard dismissal resized media');
            Object.assign(viewport,portrait);
            stage.classList.add('streaming-keyboard-open');
            stage.dispatchEvent(new Event('keyboard-visibility'));await settle();
            if(dismissals||!same(rect(viewer),originalRect))throw Error('Previous dismissal closed reopened keyboard or moved video');
            viewport.height-=396;
            viewport.dispatchEvent(new Event('resize'));await settle();
            if(dismissals)throw Error('Keyboard closed while opening');
            Object.assign(viewport,portrait);
            viewport.dispatchEvent(new Event('resize'));await settle();
            if(dismissals!==1)throw Error('Expected one native keyboard dismissal');
            stage.classList.remove('streaming-keyboard-open');
            stage.dispatchEvent(new Event('keyboard-visibility'));await settle();fit([20,0,390,824],'Keyboard exit');
            controls.update({defaultInterface:'bar',positions:{portrait:{bar:{x:0,y:.5}},landscape:{bar:{x:1,y:.5}}}});
            trigger.click();
            for(const [width,height] of [[820,1180],[1180,820],[1366,768],[640,480],[390,824]]){
              Object.assign(viewport,{width,height,offsetTop:0,offsetLeft:0});orient(width,height);await settle();
              fit([0,0,width,height],'Tablet or desktop resize');
            }
            // Test competing transitions and native fullscreen exit in the same session.
            orient(824,390);orient(390,824);await delay(1050);fit([0,0,390,824],'Rapid reversal');
            Object.defineProperty(document,'fullscreenElement',{configurable:true,value:stage});
            document.dispatchEvent(new Event('fullscreenchange'));await settle();
            Object.defineProperty(document,'fullscreenElement',{configurable:true,value:null});
            document.dispatchEvent(new Event('fullscreenchange'));await settle();
            if(stage.classList.contains('streaming-immersive'))throw Error('Native fullscreen exit');
            stage.requestFullscreen=stage.webkitRequestFullscreen=stage.webkitRequestFullScreen=undefined;
            toggleStreamingFullscreen(stage);await settle();fit([0,0,390,824],'Immersive fallback');
            exitStreamingFullscreen(stage);life.abort();
            if(stage.classList.contains('streaming-immersive')||stage.style.getPropertyValue('--streaming-height')||stage.style.getPropertyValue('--streaming-overlay-left'))throw Error('Stale fullscreen geometry');
            // A browser without VisualViewport uses its layout viewport.
            Object.defineProperty(window,'visualViewport',{configurable:true,value:undefined});
            const fallback=new AbortController();stage.classList.add('streaming-immersive');
            try{
              trackStreamingControls(stage,fallback.signal,{icon});
              trackStreamingViewport(stage,fallback.signal,()=>{});fit([0,0,390,824],'Layout fallback');
            }
            finally{fallback.abort();}
            return true;
          }finally{
            life.abort();element.remove();delete root.clientWidth;delete root.clientHeight;measure.style.removeProperty('width');measure.style.removeProperty('height');
            for(const side of ['top','bottom','left','right'])root.style.removeProperty('--streaming-safe-'+side);
            if(original)Object.defineProperty(window,'visualViewport',original);else delete window.visualViewport;
            if(fullscreen)Object.defineProperty(document,'fullscreenElement',fullscreen);else delete document.fullscreenElement;
          }
            """, seconds=40) == 'true'
        finally:
            geometry_http.shutdown()
            geometry_http.server_close()
        assert run("""
          const build=document.querySelector('[name=bcm-remote-build]').content;
          const {streamingPage,streamingStage,streamingSettingsMode,icon}=await import('./ui.js?b='+build);
          const {trackStreamingControls,streamingPreferences,editFloatingPreferences}=await import('./streaming-controls.js?b='+build);
          const {streamingPan}=await import('./streaming-viewer.js?b='+build);
          const element=streamingPage({});element.append(streamingStage({}));
          document.body.append(element);
          const stage=element.querySelector('#streaming-stage');
          stage.hidden=false;stage.style.cssText='position:fixed;inset:0;height:100dvh;z-index:100';
          const area=stage.querySelector('#streaming-controls-area'),trigger=stage.querySelector('#streaming-controls-toggle');
          const menu=stage.querySelector('#streaming-shortcuts'),bar=stage.querySelector('#streaming-function-bar');
          const shield=stage.querySelector('#streaming-controls-shield'),panel=stage.querySelector('#streaming-controls');
          const settings=element.querySelector('#streaming-settings-content');
          const settingsPicker=element.querySelector('#streaming-settings-section');
          if(settings.querySelector('#streaming-size option[value=auto]')?.textContent!=='Automatic')
            throw Error('Automatic stream resolution label');
          if(settingsPicker.tagName==='SELECT'||settingsPicker.getAttribute('role')!=='tablist'||
              [...settingsPicker.querySelectorAll('[role=tab]')].map(e=>e.dataset.section).join(',')!=='display,video,floating,mouse,gamepad')
            throw Error('Runtime action exposed before streaming');
          if(!settings.querySelector('#streaming-gamepad').hidden||!settings.querySelector('#streaming-show-stats').hidden)
            throw Error('Runtime buttons exposed before streaming');
          for(const kind of ['bar','quick']){
            let saved=false;
            editFloatingPreferences(document.body,kind,streamingPreferences(),()=>saved=true,icon);
            const editor=document.body.querySelector('.floating-editor');
            if(!editor?.open||document.activeElement.tagName==='SELECT'||
                !getComputedStyle(editor).touchAction.includes('pan-y')||
                parseFloat(getComputedStyle(editor.querySelector('select')).fontSize)<16)
              throw Error('Pre-stream floating editor zoom protection or focus');
            [...editor.querySelectorAll('button')].find(b=>b.textContent==='Cancel').click();
            await new Promise(resolve=>setTimeout(resolve,30));
            if(saved||editor.isConnected)throw Error('Pre-stream editor cancellation');
          }
          streamingSettingsMode(settings,true);
          stage.querySelector('#streaming-active-quality').append(settings);
          const controller=new AbortController(),calls=[];
          let saved=streamingPreferences(),panControl;
          bcmCompanion.ask=window.streamQuestion;
          const control=trackStreamingControls(stage,controller.signal,{preferences:saved,
            save:value=>saved=value,command:id=>calls.push(id),available:()=>true,active:id=>id==='gamepad'&&calls.filter(key=>key==='gamepad').length%2===1||id==='reset-view'&&!!panControl?.modified,icon});
          const visible=()=>Number(!trigger.hidden&&!menu.hidden)+Number(!trigger.hidden&&menu.hidden)+Number(!bar.hidden);
          const click=()=>trigger.dispatchEvent(new MouseEvent('click',{bubbles:true,detail:1}));
          const emit=(type,x,y)=>trigger.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,
            isPrimary:true,pointerId:8,button:0,clientX:x,clientY:y,pointerType:'touch'}));
          try{
            if(visible()!==1||control.mode!=='collapsed')throw Error('Initial surface');
            control.update({...saved,hold:'keyboard'});
            for(let i=0;i<3;i++){
              emit('pointerdown',24,120);
              await new Promise(resolve=>setTimeout(resolve,620));
              if(calls.length!==i||!trigger.hasAttribute('data-keyboard-ready'))throw Error('Keyboard outside activation');
              emit('pointerup',24,120);click();
              if(calls.length!==i+1||calls.at(-1)!=='keyboard'||control.mode!=='collapsed')throw Error('Keyboard long press');
            }
            calls.length=0;
            for(const hold of ['app-launcher','favorite-actions','audio-output','file-transfer','gamepad']){
              control.update({...saved,hold});
              emit('pointerdown',24,120);
              await new Promise(resolve=>setTimeout(resolve,600));
              emit('pointerup',24,120);click();
              if(calls.length!==1||calls[0]!==hold||control.mode!=='collapsed')throw Error('Hold '+hold);
              calls.length=0;
            }
            control.update(saved);
            click();
            if(visible()!==1||trigger.hidden||menu.hidden||menu.querySelectorAll('[data-command]:not([hidden]) svg').length!==7)throw Error('Default circular Quick Menu');
            menu.querySelector('[data-command=disconnect]').click();
            const question=document.querySelector('dialog.bcm-question[open]');
            if(!question)throw Error('Missing stream confirmation');
            await new Promise(resolve=>setTimeout(resolve,30));
            if(!question.open||calls.includes('disconnect'))throw Error('Premature disconnect');
            question.close();
            await new Promise(resolve=>setTimeout(resolve,30));
            if(calls.includes('disconnect'))throw Error('Cancelled disconnect');
            menu.querySelector('[data-command=gamepad]').click();
            if(!menu.hidden||control.mode!=='collapsed')throw Error('Gamepad activation did not collapse controls');
            click();menu.querySelector('[data-command=gamepad]').click();
            if(calls.join(',')!=='gamepad,gamepad')throw Error('Gamepad single-tap toggle');
            if(control.mode==='collapsed')click();
            calls.length=0;
            shield.click();
            if(visible()!==1||trigger.hidden)throw Error('Dismissal');
            emit('pointerdown',360,350);emit('pointermove',24,120);emit('pointerup',24,120);click();
            if(control.mode!=='collapsed'||calls.length||saved.positions[innerWidth>innerHeight?'landscape':'portrait'].collapsed.x!==0)throw Error('Drag activation');
            emit('pointerdown',24,120);await new Promise(r=>setTimeout(r,620));emit('pointerup',24,120);click();
            if(visible()!==1||bar.hidden||control.mode!=='bar')throw Error('Long press also activated Quick Menu');
            bar.querySelector('[data-command=tab]').click();
            if(calls.at(-1)!=='tab'||bar.hidden)throw Error('Function Bar collapsed after command');
            bar.querySelector('[data-command=copy]').click();
            const secondary=stage.querySelector('#streaming-secondary');
            if(secondary.hidden||bar.hidden||!secondary.textContent.includes('Copy'))throw Error('Anchored clipboard options');
            secondary.querySelector('[aria-label="Copy to Device"]').click();
            await Promise.resolve();
            if(calls.at(-1)!=='copy-device'||!secondary.hidden)throw Error('Clipboard option failed');
            bar.querySelector('[aria-label="Quick Menu"]').click();
            menu.querySelector('[data-command=settings]').click();
            if(panel.hidden||shield.hidden||visible()!==0)throw Error('Settings overlay');
            if([...settings.querySelectorAll('[data-stream-section]')].map(e=>e.dataset.streamSection).join(',')!==
                'display,video,floating,mouse,gamepad,view')throw Error('Settings section order');
            control.close();
            for(const position of [{x:0,y:0},{x:1,y:0},{x:0,y:1},{x:1,y:1}]){
              const prefs=streamingPreferences(saved);
              prefs.positions[innerWidth>innerHeight?'landscape':'portrait'].collapsed=position;
              control.update(prefs);click();
              const bounds=menu.getBoundingClientRect(),safe=area.getBoundingClientRect();
              if(bounds.left<safe.left||bounds.right>safe.right+1||bounds.top<safe.top||bounds.bottom>safe.bottom+1)throw Error('Menu clipped at corner');
              shield.click();
            }
            click();menu.querySelector('[data-command=bar]').click();
            for(const axis of ['horizontal','vertical']){
              const prefs=streamingPreferences({...saved,orientation:axis,size:64,bar:['esc','ctrl','copy','paste','tab','keyboard','f1','f2','f3','f4','f5','f6','f7','f8','disconnect']});
              control.update(prefs);
              const bounds=bar.getBoundingClientRect(),safe=area.getBoundingClientRect();
              if(bounds.left<safe.left||bounds.right>safe.right+1||bounds.bottom>safe.bottom+1)throw Error('Bar clipped');
              const strip=bar.querySelector('.function-bar-items');
              if([...bar.querySelectorAll('button')].some(b=>!b.hidden&&(b.offsetWidth!==64||b.offsetHeight!==64))||
                  ((axis==='vertical'?strip.clientHeight:strip.clientWidth)+4)%68)throw Error('Uneven bar slots');
              strip.scrollLeft=strip.scrollWidth;
              strip.scrollTop=strip.scrollHeight;
              const stop=strip.querySelector('[data-command=disconnect]').getBoundingClientRect(),edge=strip.getBoundingClientRect();
              if(stop.left<edge.left-1||stop.right>edge.right+1||stop.top<edge.top-1||stop.bottom>edge.bottom+1)
                throw Error('Stop clipped at end of '+axis+' strip');
              for(const label of ['Drag Function Bar','Quick Menu','Collapse Function Bar']){
                const rect=bar.querySelector('[aria-label="'+label+'"]').getBoundingClientRect();
                if(rect.width<44||rect.height<44||rect.right>bounds.right+1||rect.bottom>bounds.bottom+1)throw Error('Structural control clipped');
              }
            }
            bar.querySelector('[aria-label="Collapse Function Bar"]').click();
            if(visible()!==1||trigger.hidden)throw Error('Collapse');
            let edited;
            editFloatingPreferences(stage,'bar',saved,value=>edited=value,icon);
            let dialog=stage.querySelector('.floating-editor');
            if(document.activeElement.tagName==='SELECT'||!dialog.querySelector('.floating-preview svg'))throw Error('Editor focus or preview');
            const orientationPicker=dialog.querySelector('select');
            orientationPicker.value='vertical';orientationPicker.dispatchEvent(new Event('change'));
            if(dialog.querySelector('.floating-preview').dataset.orientation!=='vertical')throw Error('Vertical preview');
            const singlePicker=dialog.querySelector('select[aria-label="Single command"]');
            const groupPicker=dialog.querySelector('select[aria-label="Command group"]');
            if(!singlePicker||!groupPicker)throw Error('Missing single/group pickers in Function Bar editor');
            groupPicker.value='group:functions';
            dialog.querySelector('button[aria-label="Add group"]').click();
            const functionKey=dialog.querySelector('.bar-preview button[data-command="group:functions"]');
            if(!functionKey||functionKey.scrollWidth>functionKey.clientWidth+1||functionKey.querySelector('svg'))throw Error('Function key spacing');
            if(!dialog.querySelector('.bar-preview [data-command="group:functions"][data-group="true"]')||
                !dialog.querySelector('.floating-group-badge'))throw Error('Group badge or preview missing');
            [...dialog.querySelectorAll('button')].find(b=>b.textContent==='Cancel').click();
            await new Promise(resolve=>setTimeout(resolve,30));
            if(edited)throw Error('Canceled editor wrote preferences');
            // Verify expandable groups on the live Function Bar popover.
            control.update(streamingPreferences({...saved,bar:['esc','keyboard','gamepad','group:functions','group:navigation','group:clipboard','group:shortcuts','group:keyboard','group:view','group:input']}));
            click();menu.querySelector('[data-command=bar]').click();
            const popover=stage.querySelector('#streaming-secondary');
            const safeRect=area.getBoundingClientRect();
            const kbPath=bar.querySelector('[data-command="keyboard"] svg path')?.getAttribute('d');
            const kbGroupPath=bar.querySelector('[data-command="group:keyboard"] svg path')?.getAttribute('d');
            const scGroupPath=bar.querySelector('[data-command="group:shortcuts"] svg path')?.getAttribute('d');
            const viewGroupPath=bar.querySelector('[data-command="group:view"] svg path')?.getAttribute('d');
            const padPath=bar.querySelector('[data-command="gamepad"] svg path')?.getAttribute('d');
            const inputGroupPath=bar.querySelector('[data-command="group:input"] svg path')?.getAttribute('d');
            if(!kbPath||kbGroupPath||bar.querySelector('[data-command="group:keyboard"]').textContent!=='Keys'||
                bar.querySelector('[data-command="group:navigation"]').textContent!=='Nav')
              throw Error('Special keys and navigation need distinct labels');
            if(scGroupPath!==icon('command').querySelector('path').getAttribute('d'))
              throw Error('Shortcuts group icon must use command symbol');
            if(viewGroupPath!==icon('view-controls').querySelector('path').getAttribute('d'))
              throw Error('View Controls needs a distinct symbol');
            if(!padPath||!inputGroupPath||padPath===inputGroupPath||inputGroupPath!==icon('pointer').querySelector('path').getAttribute('d'))
              throw Error('Input group icon must use pointer symbol distinct from Virtual Gamepad controller icon');
            calls.length=0;
            bar.querySelector('[data-command="group:functions"]').click();
            if(popover.hidden||popover.dataset.layout!=='grid'||popover.querySelectorAll('[data-command^="f"]').length!==12)
              throw Error('Functions group popover failed');
            const pRect=popover.getBoundingClientRect();
            if(pRect.left<safeRect.left||pRect.right>safeRect.right+1||pRect.top<safeRect.top||pRect.bottom>safeRect.bottom+1)
              throw Error('Functions group popover clipped');
            popover.querySelector('[data-command=f5]').click();
            await new Promise(resolve=>setTimeout(resolve,10));
            if(calls.at(-1)!=='f5'||!popover.hidden)throw Error('Functions group command or close failed');
            bar.querySelector('[data-command="group:navigation"]').click();
            if(popover.hidden||!popover.querySelector('[data-command=home]')||!popover.querySelector('[data-command=pagedown]'))
              throw Error('Navigation group popover failed');
            popover.querySelector('[data-command=up]').click();
            await new Promise(resolve=>setTimeout(resolve,10));
            if(calls.at(-1)!=='up'||popover.hidden)throw Error('Navigation keepOpen failed');
            bar.querySelector('[data-command="group:navigation"]').click();
            if(!popover.hidden)throw Error('Toggle group close failed');
            bar.querySelector('[data-command="group:clipboard"]').click();
            if(popover.hidden||!popover.querySelector('[data-command=paste-device]')||!popover.querySelector('[data-command=copy-device]'))
              throw Error('Clipboard group popover failed');
            popover.querySelector('[data-command=paste-device]').click();
            await new Promise(resolve=>setTimeout(resolve,10));
            if(calls.at(-1)!=='paste-device'||!popover.hidden)throw Error('Clipboard group action failed');
            bar.querySelector('[data-command="group:functions"]').click();
            bar.querySelector('[data-command="group:shortcuts"]').click();
            if(popover.hidden||!popover.querySelector('[data-command=alt-tab]'))throw Error('Group switch failed');
            const altF4=popover.querySelector('[data-command=alt-f4]');
            if(!altF4||altF4.textContent!=='Alt+F4'||altF4.querySelector('svg'))
              throw Error('Alt+F4 popover label duplicated or unexpected icon');
            const taskMgr=popover.querySelector('[data-command=task-manager]');
            if(!taskMgr||taskMgr.textContent!=='Ctrl+Shift+Esc'||taskMgr.querySelector('svg path')?.getAttribute('d')!==icon('activity').querySelector('path').getAttribute('d'))
              throw Error('Task Manager popover item should use activity icon');
            const scRect=popover.getBoundingClientRect();
            if(scRect.left<safeRect.left||scRect.right>safeRect.right+1||scRect.top<safeRect.top||scRect.bottom>safeRect.bottom+1)
              throw Error('Shortcuts group popover clipped');
            shield.click();
            if(!popover.hidden)throw Error('Shield did not close group popover');
            bar.querySelector('[aria-label="Collapse Function Bar"]').click();
            editFloatingPreferences(stage,'quick',saved,value=>edited=value,icon);
            dialog=stage.querySelector('.floating-editor');
            if(dialog.querySelectorAll('.quick-preview svg').length!==saved.quick.length+1)throw Error('Circular preview');
            const quickPicker=dialog.querySelector('select[aria-label="Available commands"]');
            const kbOpt=[...quickPicker.options].find(o=>o.value==='keyboard');
            const mvOpt=[...quickPicker.options].find(o=>o.value==='move');
            if(!kbOpt?.disabled||!kbOpt.textContent.includes('(Added)')||!mvOpt?.disabled||!mvOpt.textContent.includes('(Added)'))
              throw Error('Already-added Quick Menu items should be disabled with (Added)');
            quickPicker.value='keyboard';
            [...dialog.querySelectorAll('button')].find(b=>b.textContent==='Add').click();
            if(dialog.querySelectorAll('.floating-editor-row').length!==saved.quick.length)
              throw Error('Duplicate command added to Quick Menu');
            [...dialog.querySelectorAll('button')].find(b=>b.textContent==='Save').click();
            await new Promise(resolve=>setTimeout(resolve,30));
            if(!edited||edited.quick.join(',')!==saved.quick.join(','))throw Error('Saved editor lost commands');
            // Verify Remote App Launcher uses horizontal pill tabs and hides unresolved Steam names.
            const launcherHost=document.createElement('div');document.body.append(launcherHost);
            await globalThis.bcmCompanion.actions(launcherHost,async payload=>{
              if(payload.op==='list')return {items:[],actions:[],events:{},zone:'UTC'};
              if(payload.op==='apps')return {apps:[
                {id:'steam-123456',name:'appid_123456',kind:'Game'},
                {id:'steam-220',name:'Half-Life 2',kind:'Game'},
              ]};
              return {message:'ok'};
            },'launch',false);
            const toolTabs=[...launcherHost.querySelectorAll('.automation-subtabs [role=tab]')];
            const paths=['select-display','displays','display-actions','streaming','start-streaming','automation','view-controls','move']
              .map(key=>icon(key).querySelector('path').getAttribute('d'));
            if(paths.some(path=>!path||path==='undefined')||new Set(paths).size!==paths.length)throw Error('Ambiguous Quick Access icons');
            if(toolTabs.length!==4||toolTabs.map(t=>t.textContent).join('|')!=='App Launcher|Routines|Scheduled Actions|Automations'||
                launcherHost.querySelector('.automation-toolbar select'))
              throw Error('Remote App Launcher should use horizontal tabs instead of Tools dropdown');
            if(launcherHost.textContent.includes('appid_123456')||!launcherHost.textContent.includes('Half-Life 2'))
              throw Error('Unresolved Steam app name was not filtered');
            toolTabs[1].click();
            await new Promise(resolve=>setTimeout(resolve,20));
            if(toolTabs[1].getAttribute('aria-selected')!=='true')throw Error('Automation tab switch failed');
            launcherHost.remove();
            const iframe=document.createElement('iframe');stage.querySelector('#streaming-viewer').append(iframe);
            const move=panControl=streamingPan(stage,controller.signal,control);
            move.attach(iframe,controller.signal);
            move.zoomIn();move.toggle();
            const pan=stage.querySelector('#streaming-pan');
            pan.setPointerCapture=()=>{};
            for(const [type,x,y] of [['pointerdown',100,200],['pointermove',150,160],['pointerup',150,160]])
              pan.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,isPrimary:true,pointerId:9,button:0,clientX:x,clientY:y}));
            if(iframe.contentDocument.documentElement.style.getPropertyValue('--view-zoom')!=='1.25'||pan.hidden)throw Error('Zoom or move');
            if(!move.modified)throw Error('Modified view not detected');
            const prior=[...['--view-x','--view-y','--view-zoom'].map(key=>iframe.contentDocument.documentElement.style.getPropertyValue(key))];
            stage.classList.add('streaming-keyboard-open');
            stage.style.setProperty('--streaming-overlay-height','150px');
            stage.dispatchEvent(new Event('streaming-viewport'));
            if(prior.join(',')!==['--view-x','--view-y','--view-zoom'].map(key=>iframe.contentDocument.documentElement.style.getPropertyValue(key)).join(','))
              throw Error('Software keyboard changed the video transform');
            stage.classList.remove('streaming-keyboard-open');
            stage.style.removeProperty('--streaming-overlay-height');
            move.center();
            if(!pan.hidden||move.modified||iframe.contentDocument.documentElement.style.getPropertyValue('--view-zoom')!=='1')throw Error('Reset');
            control.update({...saved,defaultInterface:'bar',orientation:'auto',
              positions:{...saved.positions,[innerWidth>innerHeight?'landscape':'portrait']:{collapsed:{x:1,y:.5},bar:{x:0,y:.5}}}});
            control.collapse();click();
            if(control.mode!=='bar'||bar.dataset.orientation!=='vertical')throw Error('Default interface or automatic orientation');
            await new Promise(resolve=>setTimeout(resolve,5200));
            if(!area.hasAttribute('data-asleep'))throw Error('Function Bar did not auto-hide');
            stage.dispatchEvent(new Event('streaming-viewport'));
            control.setPending(true);control.setPending(false);control.refresh();
            if(!area.hasAttribute('data-asleep'))throw Error('Refresh woke Function Bar');
            const pad=document.createElement('div');pad.className='pad-overlay';stage.append(pad);
            pad.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,pointerType:'touch',pointerId:91}));
            if(!area.hasAttribute('data-asleep'))throw Error('Gamepad woke floating controls');
            stage.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,pointerType:'touch',pointerId:92}));
            if(area.hasAttribute('data-asleep')||control.mode!=='bar')throw Error('Normal touch did not restore the bar');
            pad.remove();
            return true;
          }finally{controller.abort();element.remove();}
        """) == 'true'
        assert run("""
          const {touchPad}=await import('./gamepad.js?b='+document.querySelector('[name=bcm-remote-build]').content);
          const root=document.createElement('div'),preview=document.createElement('div');
          for(const el of [root,preview]){el.style.cssText='position:fixed;inset:0;width:100vw;height:100dvh';document.body.append(el);}
          const life=new AbortController(),preferences={opacity:55};
          try{
            const first=touchPad(root,null,life.signal,false,preferences,true);
            if(!root.querySelector('.pad-k19 svg')||!first.elements.some(([id])=>id===19))throw Error('QAM missing from shared editor');
            if(!first.change(19,{hidden:true,scale:1.1}))throw Error('Cannot edit QAM');
            const second=touchPad(preview,null,life.signal,false,preferences,true);
            if(!second.box(19).hidden||second.box(19).scale!==1.1||preview.style.getPropertyValue('--pad-opacity')!=='0.55')
              throw Error('QAM layout or opacity not shared');
            const pad=document.createElement('div');pad.style.cssText=root.style.cssText;document.body.append(pad);
            const reports=[],taps=[];
            touchPad(pad,value=>reports.push(value),life.signal,false,{},true,()=>taps.push('qam'));
            const send=(type,key,id)=>{const b=pad.querySelector('.pad-k'+key);const r=b.getBoundingClientRect();
              b.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,pointerType:'touch',pointerId:id,button:0,clientX:r.left+r.width/2,clientY:r.top+r.height/2}));};
            send('pointerdown',19,50);send('pointerup',19,50);send('pointerdown',19,51);send('pointerup',19,51);
            send('pointerdown',19,52);send('pointercancel',19,52);
            if(taps.length!==2||reports.some(value=>value&&(value.buttons&65537)))throw Error('QAM emitted Guide/A or duplicate activation');
            send('pointerdown',0,53);send('pointerup',0,53);
            send('pointerdown',16,54);send('pointerup',16,54);
            if(!reports.some(value=>value?.buttons===1)||!reports.some(value=>value?.buttons===65536))throw Error('Ordinary A or Home was suppressed');
            return true;
          }finally{life.abort();root.remove();preview.remove();}
        """) == 'true'
        assert run("""
          const {touchPad}=await import('./gamepad.js?b='+document.querySelector('[name=bcm-remote-build]').content);
          const root=document.createElement('div'),life=new AbortController(),reports=[];
          root.style.cssText='position:fixed;inset:0;width:100vw;height:100dvh;transform:scale(.85,.9)';
          document.body.append(root);
          const orientation=innerWidth>innerHeight?'landscape':'portrait';
          const prefs={[orientation]:{17:{scale:.75},18:{scale:1.35}},
            sticks:{0:{curve:'linear',sensitivity:100,dead:3},1:{curve:'progressive',sensitivity:175,dead:3}}};
          try{
            touchPad(root,value=>reports.push(value),life.signal,false,prefs);
            await new Promise(resolve=>requestAnimationFrame(resolve));
            const left=root.querySelector('.pad-k17'),right=root.querySelector('.pad-k18');
            if(root.querySelector('.pad-pointer-toggle'))throw Error('Unexpected Pointer button on Virtual Pad');
            if(left.getBoundingClientRect().width>=right.getBoundingClientRect().width)throw Error('Custom sizes');
            const sample=async(el,id,type,x,y)=>{
              const rect=el.getBoundingClientRect();
              el.dispatchEvent(new PointerEvent(type,{bubbles:true,button:0,pointerId:id,
                clientX:rect.left+rect.width*(1+x)/2,clientY:rect.top+rect.height*(1+y)/2}));
              await new Promise(resolve=>requestAnimationFrame(resolve));
              return reports.at(-1).axes;
            };
            await sample(left,71,'pointerdown',0,0);
            const mid=await sample(left,71,'pointermove',.65,0);
            if(mid[0]<=0||mid[0]>=32767)throw Error('Linear midrange');
            if((await sample(left,71,'pointermove',1,0))[0]!==32767)throw Error('Small stick boundary');
            if((await sample(left,71,'pointermove',2.5,0))[0]!==32767)throw Error('Out-of-bounds clamp');
            if((await sample(left,71,'pointermove',0,0))[0]!==0)throw Error('Origin drifted after clamp');
            // Verify relative touch origin when pressing off-center near the rim.
            const isCentered=el=>/^translate\\(0px(?:,\\s*0px)?\\)$/.test(el.firstChild.style.transform);
            await sample(left,71,'pointerup',0,0);
            if(!isCentered(left))throw Error('Knob did not return to center: '+left.firstChild.style.transform);
            const downEdge=await sample(left,72,'pointerdown',.75,0);
            if(downEdge[0]!==0||downEdge[1]!==0)throw Error('Off-center touch-down must emit neutral 0,0');
            if(isCentered(left))throw Error('Visual knob did not move to touch origin');
            const rel5=await sample(left,72,'pointermove',.80,0);
            const rel10=await sample(left,72,'pointermove',.85,0);
            if(rel5[0]<=0||rel10[0]<=rel5[0])throw Error('Relative 5-10% drag must immediately increase output');
            const released=await sample(left,72,'pointerup',.85,0);
            if(released[0]!==0||released[1]!==0||!isCentered(left))
              throw Error('Release must immediately zero output and center knob: '+left.firstChild.style.transform);
            await sample(left,71,'pointerdown',0,0);
            await sample(left,71,'pointermove',.9,0);
            left.dispatchEvent(new Event('touchcancel',{bubbles:true}));
            await new Promise(resolve=>requestAnimationFrame(resolve));
            if(reports.at(-1).axes[0]!==0)throw Error('Stick did not zero immediately on touchcancel');
            await sample(right,72,'pointerdown',0,0);
            if((await sample(right,72,'pointermove',.65,0))[2]!==32767)throw Error('High sensitivity saturation');
            const diagonal=await sample(right,72,'pointermove',Math.SQRT1_2,-Math.SQRT1_2);
            if(Math.abs(diagonal[2]+diagonal[3])>1||Math.abs(Math.hypot(diagonal[2],diagonal[3])-32767)>2||diagonal[0]!==0)throw Error('Independent diagonal output');
            await sample(right,72,'pointerup',0,0);
            return reports.at(-1).axes.every(axis=>axis===0);
          }finally{life.abort();root.remove();}
        """)=='true'
        assert run("""
          const {viewerInput}=await import('./streaming-input.js?b='+document.querySelector('[name=bcm-remote-build]').content);
          const frame=document.createElement('iframe');document.body.append(frame);
          const calls=[];
          const engine={connected:true,controlStream:{},onKeyDown:e=>calls.push(['down',e.code,e.ctrlKey]),
            onKeyUp:e=>calls.push(['up',e.code,e.ctrlKey]),raiseAllKeys:()=>calls.push(['release'])};
          frame.contentWindow.app={stream:{getInput:()=>engine}};
          const life=new AbortController();const input=viewerInput(frame,life.signal);
          try{
            input.toggle('Ctrl');
            if(input.physical({type:'keydown',key:'é',code:'Unidentified'})||input.states.get('Ctrl')!=='armed')throw Error('IME swallowed by modifier');
            input.combination('KeyC','c');
            if(input.states.size||calls.map(c=>c[1]).join(',')!=='ControlLeft,KeyC,KeyC,ControlLeft')throw Error('Armed modifier');
            input.toggle('Ctrl');input.toggle('Ctrl',true);input.combination('KeyA','a');
            if(input.states.get('Ctrl')!=='locked')throw Error('Locked modifier');
            input.toggle('Ctrl');if(input.states.size)throw Error('Unlock');
            input.toggle('Shift',true);input.combination('KeyV','v',['Ctrl'],true);
            if(input.states.get('Shift')!=='locked'||calls.slice(-4).some(c=>c[1]==='ShiftLeft'))throw Error('Clipboard shortcut changed modifiers');
            input.release();
            if(input.states.size||calls.at(-1)[0]!=='release')throw Error('Release');
            return true;
          }finally{life.abort();frame.remove();}
        """) == 'true'
        assert run("""
          const build = document.querySelector('meta[name="bcm-remote-build"]').content;
          const {fileTransferPage} = await import('./ui.js?b=' + build);
          const endpoint = location.origin;
          const pc = {endpoint,device:'a'.repeat(32),token:'z'.repeat(43),scopes:['clipboard','file-transfer']};
          const file = {id:'b'.repeat(32), name:'Résumé.pdf', size:4, created:1700000000};
          let declined = false, holds = 0, uploaded = '';
          const originalFetch = window.fetch;
          const originalXHR = window.XMLHttpRequest;
          window.fetch = (url, opts) => {
            if (url === endpoint+'/bcm/v1/file-decline') {
              declined = JSON.parse(opts.body).id === file.id;
              return Promise.resolve(Response.json({state:'declined'}));
            }
            return originalFetch(url,opts);
          };
          window.XMLHttpRequest = class extends EventTarget {
            upload = new EventTarget();
            open(method,url) { this.url = url; }
            setRequestHeader() {}
            async send(file) {
              uploaded = await file.text();
              this.response = {state:'completed',name:file.name};
              this.status = 200;
              this.dispatchEvent(new Event('load'));
            }
          };
          const element = fileTransferPage(pc,{connection:'Online',fileTransfer:true,incomingFiles:[file]},{
            holdUpdate:()=>{holds++; return ()=>holds--;},
            filesChanged:()=>element.querySelector('#file-transfer-panel').dispatchEvent(
              new CustomEvent('filechange',{detail:{connection:'Online',fileTransfer:true,incomingFiles:[]}})),
          });
          document.body.append(element);
          try {
            const panel = element.querySelector('#file-transfer-panel');
            if (!panel.querySelector('#incoming-files').textContent.includes('Résumé.pdf')) return false;
            const button = name => [...panel.querySelectorAll('button')].find(item => item.textContent === name);
            button('Decline').click();
            await Promise.resolve();
            await Promise.resolve();
            const files = new DataTransfer();
            files.items.add(new File(['sample'],'selected.txt'));
            const chooser = panel.querySelector('#transfer-files');
            chooser.files = files.files;
            chooser.dispatchEvent(new Event('change'));
            if (!panel.hasSelectedFiles || button('Send Files').disabled) return false;
            button('Send Files').click();
            for (let tries = 0; holds && tries < 15; tries++) await new Promise(resolve=>setTimeout(resolve,20));
            return declined && uploaded === 'sample' && !panel.hasSelectedFiles && holds === 0;
          } finally {
            element.remove();
            window.fetch = originalFetch;
            window.XMLHttpRequest = originalXHR;
          }
        """) == 'true'
        assert run("""
          const build = document.querySelector('meta[name="bcm-remote-build"]').content;
          const {fileTransferPage,permittedSection} = await import('./ui.js?b=' + build);
          const endpoint = location.origin;
          const original = window.fetch;
          const nativeClick = HTMLAnchorElement.prototype.click;
          const bytes = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aHs8AAAAASUVORK5CYII='), c=>c.charCodeAt(0));
          const id = 'c'.repeat(32);
          const path = '/bcm/v1/file-download/'+id;
          const url = location.href;
          let attachment,removed=false,refreshed=false;
          HTMLAnchorElement.prototype.click = function() { attachment = [this.pathname,this.target,this.download]; };
          window.fetch = async (target,options) => {
            if (target === endpoint+'/bcm/v1/file-decline') {
              const data=JSON.parse(options.body);
              removed=data.id===id&&data.saved===true;
              return Response.json({state:'completed'});
            }
            if (target === endpoint+'/bcm/v1/file-ticket') return Response.json({path});
            if (target === path) return new Response(bytes);
            return original(target,options);
          };
          const element = fileTransferPage({endpoint,scopes:['file-transfer'],device:'a'.repeat(32),token:'z'.repeat(43)},
            {connection:'Online',fileTransfer:true,incomingFiles:[{id,name:'Photo.png',size:bytes.length,created:1700000000}]},{filesChanged:()=>{refreshed=true;}});
          document.body.append(element);
          try {
            const paired = {scopes:['clipboard','remote-input']};
            if (permittedSection('file-transfer',paired,{clipboard:false,fileTransfer:false},false)) return false;
            if (!permittedSection('clipboard',paired,{clipboard:true},false)) return false;
            if (element.querySelector('h1').textContent !== 'File Transfer' || element.querySelector('#clipboard-text')) return false;
            const download = [...element.querySelectorAll('button')].find(item=>item.textContent==='Download');
            download.click();
            const dialog = document.querySelector('.file-preview[open]');
            if (!dialog || location.href!==url) return false;
            for(let attempt=0;attempt<15&&!dialog.querySelector('img');attempt++)
              await new Promise(resolve=>setTimeout(resolve,20));
            if (!dialog.querySelector('img[src^="blob:"]')) return false;
            const buttons = [...dialog.querySelectorAll('button')];
            const save = buttons.find(item=>item.textContent==='Share or Save File');
            if (buttons.length !== 2 || !save) return false;
            save.click();
            for(let attempt=0;attempt<15&&!attachment;attempt++)
              await new Promise(resolve=>setTimeout(resolve,20));
            if (attachment?.join('|') !== path+'|bcm-file-download-frame|Photo.png' || dialog.querySelector('a')) return false;
            if(removed||dialog.querySelector('.remove-download'))return false;
            dialog.querySelector('.confirm-download').click();
            const choice=text=>[...dialog.querySelectorAll('button')].find(item=>item.textContent===text);
            choice('No').click();
            if(removed||!dialog.open)return false;
            save.click();
            dialog.querySelector('.confirm-download').click();
            choice('Yes').click();
            for(let attempt=0;attempt<15&&!refreshed;attempt++)await new Promise(r=>setTimeout(r,20));
            if(!removed||!refreshed)return false;
            await new Promise(resolve=>setTimeout(resolve,50));
            return location.href===url&&!document.querySelector('.file-preview')&&document.activeElement===download;
          } finally {
            element.remove();
            window.fetch=original;
            HTMLAnchorElement.prototype.click=nativeClick;
          }
        """) == 'true'
        run("""
          publishCapabilities({clipboard:false,fileTransfer:true,incomingCount:0,scopes:['configuration','clipboard','control','file-transfer']});
          return true;
        """)
        wait_for(lambda: run("""return !!document.querySelector('#navigation a[href="#file-transfer"]');""") == 'true')
        run("location.hash = '#file-transfer';return true;")
        wait_for(lambda: run("""return document.querySelector('#view h1')?.textContent === 'File Transfer' &&
          !!document.querySelector('#file-transfer-panel') && !document.querySelector('#clipboard-text');""") == 'true')
        run("publishCapabilities({clipboard:false,fileTransfer:false});return true;")
        wait_for(lambda: run("""return document.querySelector('#view h1')?.textContent === 'Dashboard' &&
          !document.querySelector('#navigation a[href="#file-transfer"]');""") == 'true')
        run("publishCapabilities({clipboard:true,fileTransfer:false});return true;")
        wait_for(lambda: run("""return document.querySelector('#navigation a[href="#clipboard"]')?.textContent""") == 'Clipboard')
        assert run("""
          const build=document.querySelector('meta[name="bcm-remote-build"]').content;
          const {clipboardPage,remoteInputPage}=await import('./ui.js?b='+build);
          const pc={endpoint:location.origin,device:'a'.repeat(32),token:'z'.repeat(43),scopes:['clipboard','remote-input']};
          const requests=[];
          const page=clipboardPage(pc,{connection:'Online',clipboard:true,
            components:{clipboard:true,'remote-input':true},remoteInputReady:true},
            {connect:()=>{},disconnect:()=>{},send:()=>true,
              clipboard:async(_pc,operation,text)=>(requests.push({operation,text}),{message:'sent'}),
              holdUpdate:()=>()=>{},editorChanged:()=>{}});
          document.body.append(page);
          page.querySelector('#clipboard-text').value='Keep Clipboard working';
          page.querySelector('#clipboard-text').dispatchEvent(new Event('input',{bubbles:true}));
          [...page.querySelectorAll('button')].find(button=>button.textContent==='Send Text to PC').click();
          for(let attempt=0;attempt<10&&!requests.length;attempt++) await Promise.resolve();
          const input=remoteInputPage(pc,{connection:'Online',components:{'remote-input':true},remoteInputReady:true},{});
          const okay=page.querySelector('#clipboard-text')&&!page.querySelector('#remote-touchpad')&&
            input.querySelector('#remote-touchpad')&&!input.querySelector('#clipboard-text')&&
            requests[0]?.operation==='insert'&&
            requests[0]?.text==='Keep Clipboard working'&&
            page.querySelector('h1').textContent==='Clipboard';
          page.remove();
          return okay;
        """) == 'true'
        assert run("""
          const build=document.querySelector('meta[name="bcm-remote-build"]').content;
          const {remoteInputPage}=await import('./ui.js?b='+build);
          const sent=[];
          const preferences=[];
          const pc={endpoint:location.origin,device:'a'.repeat(32),token:'z'.repeat(43),scopes:['remote-input']};
          const page=remoteInputPage(pc,{connection:'Online',components:{'remote-input':true},remoteInputReady:true},
            {connect:()=>{},disconnect:()=>{},send:event=>(sent.push(event),true),
              pointerSensitivity:(_pc,value,commit)=>preferences.push([value,commit])});
          document.body.append(page);
          const pad=page.querySelector('#remote-touchpad');
          pad.setPointerCapture=()=>{};pad.releasePointerCapture=()=>{};
          const pointer=(type,id,x,y)=>pad.dispatchEvent(new PointerEvent(type,{pointerId:id,pointerType:'touch',
            clientX:x,clientY:y,button:0,bubbles:true,cancelable:true}));
          pointer('pointerdown',1,20,20);pointer('pointermove',1,34,25);pointer('pointerup',1,34,25);
          const mouse=(name,type,id)=>page.querySelector('[data-mouse='+name+']').dispatchEvent(
            new PointerEvent(type,{pointerId:id,pointerType:'touch',button:0,bubbles:true,cancelable:true}));
          const before=sent.length;
          mouse('left','pointerdown',10);
          pointer('pointerdown',11,30,30);pointer('pointermove',11,34,32);
          mouse('right','pointerdown',12);
          pointer('pointerup',11,34,32);
          mouse('left','pointercancel',10);mouse('right','lostpointercapture',12);
          if(JSON.stringify(sent.slice(before))!==JSON.stringify([
            {type:'buttons',held:['left']},{type:'move',dx:4,dy:2},{type:'buttons',held:['left','right']},
            {type:'buttons',held:['right']},{type:'buttons',held:[]}]))throw Error('Drag sequence');
          const slider=page.querySelector('#remote-input-sensitivity');
          const setSensitivity=value=>{
            slider.value=value;
            slider.dispatchEvent(new Event('input'));
            slider.dispatchEvent(new Event('change'));
          };
          setSensitivity(3);
          pointer('pointerdown',5,20,20);pointer('pointermove',5,34,25);pointer('pointerup',5,34,25);
          if (getComputedStyle(slider).paddingInlineStart!=='0px' ||
              slider.style.getPropertyValue('--range-position')!=='1' ||
              page.querySelector('output').value!=='3×')return false;
          setSensitivity(.5);
          pointer('pointerdown',6,20,20);pointer('pointermove',6,34,26);pointer('pointerup',6,34,26);
          if (slider.style.getPropertyValue('--range-position')!=='0' ||
              slider.getAttribute('aria-valuetext')!=='0.5 times' ||
              JSON.stringify(preferences.filter(([,commit])=>commit))!=='[[3,true],[0.5,true]]')return false;
          pointer('pointerdown',2,45,45);pointer('pointerup',2,45,45);
          pointer('pointerdown',3,20,80);pointer('pointerdown',4,50,80);
          pointer('pointermove',4,50,20);pointer('pointerup',4,50,20);pointer('pointerup',3,20,80);
          page.querySelector('#remote-input-keyboard-toggle').click();
          if (page.querySelector('[data-key-group="Windows"]') ||
              page.querySelectorAll('[data-key-group="Function"] [data-key^="F"]').length!==12)return false;
          for (const key of ['A','1','MINUS','SLASH']) page.querySelector('[data-key="'+key+'"]').click();
          const printable = sent.splice(-4);
          if (printable.some(event=>event.type!=='text'||event.erase!==0) ||
              printable.map(event=>event.text).join('')!=='a1-/') return false;
          page.querySelector('[aria-label="Ctrl"]').click();page.querySelector('[aria-label="C"]').click();
          page.querySelector('[aria-label="Super"]').click();page.querySelector('[aria-label="E"]').click();
          page.querySelector('[aria-label="AltGr"]').click();page.querySelector('[aria-label="E"]').click();
          const category=page.querySelector('.remote-keyboard-groups');
          category.value='Symbols';category.dispatchEvent(new Event('change'));
          page.querySelector('[data-character="?"]').click();
          page.querySelector('[aria-label="Ctrl"]').click();
          page.querySelector('[data-mode="device"]').click();
          if (page.querySelector('[aria-label="Ctrl"]').getAttribute('aria-pressed')!=='false')return false;
          const native=page.querySelector('#remote-device-keyboard');
          if(document.activeElement!==native || !page.querySelector('#remote-input-keyboard').hidden ||
            getComputedStyle(native).opacity!=='0' || native.getBoundingClientRect().height>22)
            throw Error('Native keyboard capture field');
          native.dispatchEvent(new CompositionEvent('compositionstart'));
          native.value='Éé';
          native.dispatchEvent(new InputEvent('input',{isComposing:true}));
          if (sent.filter(event=>event.type==='text').length !== 1) return false;
          native.dispatchEvent(new CompositionEvent('compositionend'));
          native.value='É';
          native.dispatchEvent(new InputEvent('input'));
          page.querySelector('[data-mode="system"]').click();
          const right=page.querySelector('[aria-label="Right click"]');right.click();
          const gestureOK=sent.some(event=>event.type==='move'&&event.dx===14&&event.dy===5)&&
            sent.some(event=>event.type==='move'&&event.dx===42&&event.dy===15)&&
            sent.some(event=>event.type==='move'&&event.dx===7&&event.dy===3)&&
            sent.some(event=>event.type==='click'&&event.button==='left')&&
            sent.some(event=>event.type==='scroll'&&event.delta===-1)&&
            sent.some(event=>event.type==='key'&&event.keys.join(',')==='LEFTCTRL,C')&&
            sent.some(event=>event.type==='key'&&event.keys.join(',')==='LEFTMETA,E')&&
            sent.some(event=>event.type==='key'&&event.keys.join(',')==='RIGHTALT,E')&&
            sent.some(event=>event.type==='text'&&event.text==='?'&&event.erase===0)&&
            sent.some(event=>event.type==='click'&&event.button==='right')&&
            sent.some(event=>event.type==='text'&&event.text==='Éé'&&event.erase===0)&&
            sent.some(event=>event.type==='text'&&event.text===''&&event.erase===1);
          page.remove();
          if(!gestureOK)return false;

          const {RemoteInputSession}=await import('./remote-input.js?b='+build);
          const nativeFetch=window.fetch,nativeWebSocket=window.WebSocket;
          let session;
          class FakeSocket extends EventTarget {
            static OPEN=1;static CLOSING=2;
            constructor(url,protocols){super();this.url=url;this.protocols=protocols;this.protocol=protocols[0];this.readyState=0;this.sent=[];
              queueMicrotask(()=>{this.readyState=1;this.dispatchEvent(new Event('open'));
                this.dispatchEvent(new MessageEvent('message',{data:'{\"type\":\"ready\"}'}));});}
            send(value){this.sent.push(value)}
            close(code=1000){
              if(code!==1000 && (code<3000 || code>4999))throw new DOMException('Invalid close code','InvalidAccessError');
              this.readyState=3;this.dispatchEvent(new CloseEvent('close',{code}));
            }
          }
          window.fetch=(url,options)=>url===pc.endpoint+'/bcm/v1/status' ?
            Promise.resolve(Response.json({protocol:1,components:{'remote-input':true},remoteInputReady:true,scopes:['remote-input']})) :
            nativeFetch(url,options);
          window.WebSocket=FakeSocket;
          try {
            session=new RemoteInputSession(pc,()=>{});
            await session.connect();
            if(session.state!=='Connected'||session.socket.protocols[0]!=='bcm-remote-input-v1'||
              !session.socket.protocols[1].startsWith('bcm-auth.')||session.socket.url.includes(pc.token))return false;
            if(!session.send({type:'click',button:'left'})||JSON.parse(session.socket.sent[0]).button!=='left')return false;
            const first=session.socket;
            first.close();
            if(session.state!=='Reconnecting'||session.send({type:'key',keys:['A']}))return false;
            for(let attempt=0;attempt<30&&session.state!=='Connected';attempt++)
              await new Promise(resolve=>setTimeout(resolve,35));
            if(session.state!=='Connected'||session.socket===first||session.socket.sent.length)return false;
            const paused=session.socket;
            session.suspend();
            if(paused.readyState!==3||session.socket||JSON.parse(paused.sent.at(-1)).type!=='release')return false;
            await Promise.all([session.resume(),session.resume()]);
            if(session.state!=='Connected'||session.socket.sent.length)return false;
            session.disconnect();
            return session.state==='Disconnected';
          } finally {session?.disconnect();window.fetch=nativeFetch;window.WebSocket=nativeWebSocket;}
        """) == 'true'
        run("""
          const storage=await import('./storage.js?b='+document.querySelector('meta[name="bcm-remote-build"]').content);
          const [pc]=await storage.pcs();
          const components={...pc.snapshot.components,'remote-input':true,clipboard:true};
          const scopes=[...new Set([...pc.scopes,'remote-input'])];
          await storage.putPC({...pc,scopes,snapshot:{...pc.snapshot,components}});
          publishCapabilities({components,scopes,remoteInputReady:true,clipboard:true});
          return true;
        """)
        wait_for(lambda: run("""return !!document.querySelector('#navigation a[href="#remote-input"]')""") == 'true')
        run("location.hash='#remote-input';return true;")
        wait_for(lambda: run("return document.querySelector('#remote-input-sensitivity')?.value") == '1')
        run("""
          const slider=document.querySelector('#remote-input-sensitivity');
          slider.value='2.25';slider.dispatchEvent(new Event('input'));slider.dispatchEvent(new Event('change'));
          return true;
        """)
        wait_for(lambda: run("""
          const storage=await import('./storage.js?b='+document.querySelector('meta[name="bcm-remote-build"]').content);
          return await storage.getSetting('pointer-sensitivity:'+(await storage.pcs())[0].id);
        """) == '2.25')
        for width,height,theme in [(390,760,'light'),(760,390,'dark'),(568,320,'light'),(844,280,'dark'),(960,720,'light')]:
            page.set_default_size(width,height)
            # WebKit can expose the new window dimensions one frame before the
            # visualViewport resize event updates the input surface.
            wait_for(lambda: run(f"""
              return innerWidth==={width} && innerHeight==={height} &&
                document.querySelector('.remote-input-page').style.getPropertyValue('--input-height')==='{height}px';
            """) == 'true')
            bounds = json.loads(run(f"""
              document.documentElement.dataset.theme={json.dumps(theme)};
              document.querySelector('.remote-pointer-settings').open=true;
              await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
              const slider=document.querySelector('#remote-input-sensitivity');
              const controls=['remote-touchpad','remote-input-keyboard-toggle','remote-input-device-toggle'];
              for(const button of document.querySelectorAll('.remote-input-page button:not([hidden])')){{
                if(!button.getClientRects().length)continue;
                const r=button.getBoundingClientRect();
                if(!button.closest('.remote-input-sensitivity')&&(r.left<-1||r.top<-1||r.right>innerWidth+1||r.bottom>innerHeight+1))
                  throw Error('Input control clipped: '+(button.ariaLabel||button.textContent));
              }}
              return JSON.stringify({{width:innerWidth,height:innerHeight,value:slider.value,
                sliderWidth:slider.offsetWidth,scrollWidth:document.documentElement.scrollWidth,
                scrollHeight:document.documentElement.scrollHeight,padWidth:document.getElementById('remote-touchpad').offsetWidth,
                padHeight:document.getElementById('remote-touchpad').offsetHeight,
                bottom:controls.map(id=>document.getElementById(id).getBoundingClientRect().bottom)}});
            """))
            assert bounds['value']=='2.25' and bounds['sliderWidth']>150, bounds
            assert bounds['scrollWidth']<=width and bounds['scrollHeight']<=height and max(bounds['bottom'])<=height, bounds
            assert bounds['padWidth']>100 and bounds['padHeight']>60, bounds
        if os.name == 'posix' and os.environ.get('GDK_BACKEND') == 'x11' and shutil.which('xdotool'):
            wait_for(lambda: run('return innerWidth >= 940 && innerHeight >= 690') == 'true')
            gi.require_version('GdkX11','4.0')
            from gi.repository import GdkX11
            surface = page.get_surface()
            if isinstance(surface,GdkX11.X11Surface):
                view.grab_focus()
                left,right,y = json.loads(run("""
                  const slider=document.querySelector('#remote-input-sensitivity');
                  slider.scrollIntoView({block:'center',behavior:'instant'});
                  await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
                  const {left,right,top,height}=slider.getBoundingClientRect();
                  const inset = parseFloat(getComputedStyle(slider).getPropertyValue('--thumb-size')) / 4;
                  const y = Math.round(top+height/2);
                  const ends = [Math.ceil(left+inset), Math.floor(right-inset)];
                  if(ends.some(x=>document.elementFromPoint(x,y)!==slider)) throw Error('Slider covered');
                  return JSON.stringify([...ends,y]);
                """))
                for position,value in [(left,'0.5'),(right,'3')]:
                    # Let GTK dispatch the native motion before pressing the button.
                    run("""
                      window.trackX = null;
                      document.querySelector('#remote-input-sensitivity').addEventListener('pointermove',
                        event=>{window.trackX=event.clientX}, {once:true});
                    """)
                    subprocess.run(['xdotool','mousemove','--window',str(surface.get_xid()),
                                    str(position),str(y)],check=True,timeout=5)
                    wait_for(lambda: run(f"return window.trackX === {position}") == 'true')
                    subprocess.run(['xdotool','click','1'],check=True,timeout=5)
                    wait_for(lambda: run("return document.querySelector('#remote-input-sensitivity')?.value") == value)
                run("""
                  const slider=document.querySelector('#remote-input-sensitivity');
                  slider.value='2.25';slider.dispatchEvent(new Event('input'));
                  slider.dispatchEvent(new Event('change'));
                  return true;
                """)
                print('WebKitGTK accepted native X11 pointer clicks at both ends of the sensitivity track.')
        run("location.hash='#dashboard';return true;")
        wait_for(lambda: run("return document.querySelector('#view h1')?.textContent") == 'Dashboard')
        run("location.hash='#remote-input';return true;")
        wait_for(lambda: run("return document.querySelector('#remote-input-sensitivity')?.value") == '2.25')
        view.reload()
        wait_for(lambda: run("return document.querySelector('#remote-input-sensitivity')?.value") == '2.25')
        print('WebKitGTK verified pointer sensitivity at both ends, real movement scaling and IndexedDB persistence.')
        print('WebKitGTK verified Remote Input touch gestures, modifier keyboard events and authenticated session lifecycle.')
        print('WebKitGTK verified live File Transfer and Clipboard availability, selection, upload state, incoming decline and the single save action.')
        print('WebKitGTK verified display profile confirmations, in-app QR scanning, clipboard controls, direct display, action and audio selection, offline launch and independent drafts.')
        print('WebKitGTK verified native keyboard editing, audio progress diagnostics, HTTPS QR photo recovery, floating streaming controls and local view panning.')
        page.destroy()


if __name__ == '__main__':
    main()
