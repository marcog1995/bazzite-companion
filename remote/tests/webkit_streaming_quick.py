"""Paired Quick Access, overlay geometry and desktop/game transition checks."""
import json
from pathlib import Path
import tempfile
import time

from webkit_smoke import wait_for
from webkit_update_smoke import Browser, Fixture, VERSION, site_files, remote_access


def run():
    fixture=Fixture(site_files(VERSION))
    fixture.manager=VERSION
    fixture.scopes.extend(['automation','file-transfer','steam-view'])
    fixture.virtual_realign=False
    fixture.stopped.set()
    fixture.virtual_requests=[]
    fixture.virtual_sizes=[]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        remote_access.DEVICES=Path(work)/'remote-devices.json'
        remote_access.DEVICES.write_text(json.dumps(fixture.record))
        remote_access.DEVICES.chmod(0o600)
        with fixture.server(Path(work)) as (url,session):
            web=Browser(session,url)
            web.loaded()
            pc=dict(id='fixture',name='PC',device=fixture.device,token=fixture.token,
                    scopes=fixture.scopes,autoSync=False,quickAccess=['start-streaming','file-transfer-menu','streaming'])
            web.js('const pc='+json.dumps(pc)+""";
                const store=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                await store.putPC({...pc,endpoint:location.origin});await store.putSetting('selected',pc.id);
                await store.putSetting('theme','light');
                await store.putSetting('streaming-layout:fixture',{virtualDisplay:true,orientation:'landscape',virtualSize:'auto'});
                await store.putSetting('streaming-game-quality:fixture',{size:'720p',fps:'60',bitrate:'4000'});
                await store.putSetting('streaming-ui:fixture',{quick:['move','file-transfer','favorite-actions','app-launcher','steam-control'],
                  bar:['file-transfer','move','reset-view','steam-control','group:tools'],hold:'file-transfer'});return true""")
            web.reload()
            web.js("""window.RTCPeerConnection??=class {};bcmCompanion.ask=()=>true;
                window.viewport=new EventTarget();
                Object.assign(viewport,{width:390,height:760,scale:1,offsetTop:0,offsetLeft:0});
                Object.defineProperty(window,'visualViewport',{value:viewport});
                window.btn=id=>document.querySelector('#streaming-shortcuts [data-command="'+id+'"]');
                window.menu=()=>document.querySelector('#streaming-controls-toggle').click();
                window.start=()=>{const b=document.querySelector('.quick button');b.click();b.click();};
                return true;""")

            def ready():
                wait_for(lambda:web.js("return document.querySelector('.quick button:not(:disabled)')?.textContent==='Start Streaming'")=='true')

            def play(number):
                wait_for(lambda:len(fixture.stream_starts)>=number,35)
                assert web.js('''const live=document.querySelector('#streaming-live-status');
                    live.querySelector('button').click();
                    const d=document.querySelector('dialog.connection-logs[open]');
                    const ok=getComputedStyle(d).backgroundColor==='rgb(25, 28, 42)'&&
                      getComputedStyle(d.querySelector('pre')).color==='rgb(242, 241, 255)'&&
                      getComputedStyle(d.querySelector('button')).colorScheme==='dark';
                    d.querySelector('button').click();
                    return ok;''')=='true'
                dimensions=fixture.virtual_sizes[-1] if fixture.stream_starts[-1].get('virtualDisplay') else (1280,720)
                web.js('window.videoSize='+json.dumps(dimensions)+';return true')
                wait_for(lambda:web.js("""const f=document.querySelector('iframe.streaming-stream');
                    const v=f?.contentDocument?.querySelector('video');
                    if(!v||v.dataset.played)return false;
                    v.dataset.played='1';Object.defineProperties(v,{readyState:{value:2},videoWidth:{value:videoSize[0]},videoHeight:{value:videoSize[1]},
                      paused:{value:false},currentTime:{get:()=>Date.now()/1000}});
                    v.dispatchEvent(new Event('loadeddata'));return true""")=='true')
                wait_for(lambda:web.js("return !document.querySelector('#streaming-apply-quality')?.disabled")=='true')
                assert len(fixture.stream_starts)==number

            ready()
            assert web.js('''const ui=await import('./ui.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                const pc={id:'icons',name:'PC',endpoint:location.origin,scopes:['streaming','control'],quickAccess:['streaming','start-streaming','category:displays']};
                const groups=[{id:'displays',title:'Display Actions',entries:[{component:'displays',name:'Display'}]}];
                const home=ui.dashboard(pc,{connection:'Online',actionGroups:groups},{streaming:true});
                const find=(selector,text)=>[...home.querySelectorAll(selector)].find(b=>b.textContent===text);
                home.querySelector('button[aria-label="Edit Quick Access"]').click();
                const ok=['Streaming','Start Streaming','Display Actions'].every((name,i)=>{
                  const key=pc.quickAccess[i],path=bcmCompanion.paths[i===2?'display-actions':key];
                  return path&&find('.quick .quick-link',name).querySelector('path').getAttribute('d')===path&&
                    document.querySelector('[data-quick-choice="'+key+'"] path').getAttribute('d')===path;
                });
                document.querySelector('#quick-editor').close();
                return ok;''')=='true'
            print('All three Dashboard and editor symbols passed')
            web.js("""[...document.querySelectorAll('.quick a')].find(b=>b.textContent==='File Transfer Menu').click();return true""")
            wait_for(lambda:web.js("return !!document.querySelector('.file-transfer-page')&&!document.querySelector('dialog[open]')")=='true')
            web.page('#dashboard','Dashboard')
            ready()
            web.js("start();return true")
            play(1)
            assert web.js('''const root=document.documentElement;
                if(root.dataset.theme!=='dark')return false;
                const bar=getComputedStyle(document.body,'::before');
                return bar.backgroundColor==='rgb(9, 10, 15)'&&Number(bar.zIndex)>Math.max(35,Number(getComputedStyle(document.querySelector('#streaming-host')).zIndex))&&
                  [...document.querySelectorAll('[name=theme-color]')].every(m=>m.content==='#090a0f'&&m.media)&&
                  getComputedStyle(document.querySelector('#streaming-live-status')).color==='rgb(242, 241, 255)' ''')=='true'
            assert fixture.stream_starts[0]['virtualDisplay']
            assert fixture.virtual_sizes[0][0]>fixture.virtual_sizes[0][1]
            print('Quick start and duplicate guard passed')
            assert web.js("""const viewer=document.querySelector('iframe.streaming-stream');
                const bounds=()=>JSON.stringify(viewer.getBoundingClientRect()),before=bounds();
                const sleep=ms=>new Promise(r=>setTimeout(r,ms));
                menu();btn('move').click();
                for(const parent of ['#streaming-shortcuts','#streaming-function-bar']){
                  const b=document.querySelector(parent+' [data-command=move]');
                  if(b.nextElementSibling?.dataset.command!=='reset-view'||b.nextElementSibling.hidden||
                      document.querySelectorAll(parent+' [data-command=reset-view]').length!==1)throw Error('Reset '+parent);
                }
                menu();btn('reset-view').click();
                for(const key of ['favorite-actions','app-launcher','steam-control','favorite-actions','app-launcher','file-transfer']){
                  menu();btn(key).click();await sleep(180);
                  const d=document.querySelector('dialog[open]');
                  if(key==='steam-control'){
                    const host=d.querySelector('.tool-host');
                    if(!host||host.scrollHeight<=host.clientHeight)throw Error('Missing scrollable Steam list');
                    host.scrollTop=100;
                    if(!host.scrollTop)throw Error('Steam scroll');
                    host.scrollTop=0;
                    d.querySelectorAll('[role=tab]')[2].click();await sleep(250);
                    [...d.querySelectorAll('button')].find(b=>b.textContent==='Quit Game').click();
                    await sleep(250);
                  }else if(key==='file-transfer'){
                    const file=d.querySelector('input[type=file]'),selection=new DataTransfer();
                    selection.items.add(new File(['quick'],'quick.txt'));
                    file.files=selection.files;file.dispatchEvent(new Event('change'));
                    [...d.querySelectorAll('button')].find(b=>b.textContent==='Send Files').click();
                    for(let n=0;n<50&&!d.querySelector('output').textContent.includes('saved');n++)await sleep(20);
                    if(!d.querySelector('output').textContent.includes('saved'))throw Error('Missing upload confirmation');
                  }else{
                    const input=d.querySelector('input[type=search]');
                    if(!input)throw Error(key+' missing search');
                    input.focus();viewport.height=330;viewport.dispatchEvent(new Event('resize'));await sleep(750);
                    if(bounds()!==before)throw Error('Viewer moved under keyboard');
                  }
                  d.close();viewport.height=760;viewport.dispatchEvent(new Event('resize'));await sleep(150);
                  if(bounds()!==before)throw Error('Viewer moved after overlay');
                }
                const trigger=document.querySelector('#streaming-controls-toggle');
                const press=type=>trigger.dispatchEvent(new PointerEvent(type,{bubbles:true,button:0,pointerId:7,pointerType:'touch'}));
                press('pointerdown');await sleep(650);press('pointerup');
                document.querySelector('#quick-picker input[type=file]').closest('dialog').close();await sleep(100);
                menu();btn('bar').click();
                document.querySelector('#streaming-function-bar [data-command=file-transfer]').click();
                document.querySelector('#quick-picker input[type=file]').closest('dialog').close();
                for(const grouped of [false,true]){
                  await sleep(150);
                  if(grouped)document.querySelector('#streaming-function-bar [data-command="group:tools"]').click();
                  const parent=document.querySelector(grouped?'#streaming-secondary':'#streaming-function-bar');
                  const steam=parent.querySelector('[data-command="steam-control"]');
                  if(!steam?.getClientRects().length)throw Error('Missing Steam control '+grouped);
                  steam.click();await sleep(250);
                  const panel=document.querySelector('#quick-picker[open]');
                  if(!panel?.querySelector('[role=tab]'))throw Error('Missing Steam tabs '+grouped);
                  panel.close();
                }
                return viewer.isConnected&&bounds()===before;""")=='true'
            assert fixture.last_action=={'action':'steam-798ca80fb189','confirmation':'EXECUTE'},fixture.last_action
            for width,height in [(1024,1366),(1366,1024)]+[(760,390),(390,760)]*2:
                web.window.set_default_size(width,height)
                wait_for(lambda:web.js(f'return innerWidth==={width}')=='true')
                web.js("""Object.assign(viewport,{width:innerWidth,height:innerHeight});
                    window.dispatchEvent(new Event('orientationchange'));
                    await new Promise(r=>setTimeout(r,2100));
                    if(document.documentElement.dataset.theme!=='dark'||getComputedStyle(document.body).backgroundColor!=='rgb(9, 10, 15)')
                      throw Error('Playback background changed');
                    return true""")
                assert web.js("""const stage=document.getElementById('streaming-stage');
                    const build=document.querySelector('[name=bcm-remote-build]').content;
                    const {editFloatingPreferences}=await import('./streaming-controls.js?b='+build);
                    const wait=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
                    for(const kind of ['bar','quick']){
                      editFloatingPreferences(stage,kind,{},()=>{throw Error('Unexpected save')});
                      const dialog=stage.querySelector('dialog.floating-editor[open]');
                      for(const trigger of dialog.querySelectorAll('.bcm-combo-trigger[aria-label]')){
                        trigger.scrollIntoView({block:'center',behavior:'instant'});
                        await wait();trigger.click();await wait();
                        const panel=dialog.querySelector('.bcm-combo-panel');
                        const a=trigger.getBoundingClientRect(),b=panel.getBoundingClientRect();
                        const safe=stage.querySelector('#streaming-controls-area').getBoundingClientRect();
                        const d=dialog.getBoundingClientRect();
                        if(Math.abs(d.left+d.right-safe.left-safe.right)>3||Math.abs(d.top+d.bottom-safe.top-safe.bottom)>3||
                           b.left<safe.left-1||b.right>safe.right+1||b.bottom>safe.bottom+1||b.top<safe.top-1||
                           Math.min(Math.abs(b.bottom-a.top),Math.abs(b.top-a.bottom))>6||b.height<28||
                           !panel.contains(document.elementFromPoint(b.left+b.width/2,b.top+b.height/2)))
                          throw Error(JSON.stringify({kind,a,b,safe,d}));
                        dialog.querySelector('.bcm-combo-backdrop').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));
                        if(panel.isConnected||trigger.getAttribute('aria-expanded')!=='false')throw Error('Dismiss menu');
                        await new Promise(r=>setTimeout(r,450));
                      }
                      if(!dialog.querySelector('.bcm-combo-trigger[aria-label]'))throw Error('Missing selector');
                      dialog.close();await wait();
                    }
                    return true""")=='true'
                assert web.js("""const live=document.querySelector('#streaming-live-status'),toast=live.cloneNode(false);
                    toast.classList.add('stream-toast');
                    toast.innerHTML='<span></span><button class="btn icon-only">×</button>';
                    live.after(toast);
                    try {
                      for(const n of [1,50]){
                        toast.firstChild.textContent='Action started. '.repeat(n);
                        const box=toast.getBoundingClientRect(),close=toast.lastChild.getBoundingClientRect();
                        if(box.left<0||box.right>innerWidth||box.top<0||box.bottom>innerHeight||
                           close.width!==30||close.height!==30||close.right>box.right||
                           getComputedStyle(toast).pointerEvents!=='none'||box.height<30)throw Error(JSON.stringify([box,close,innerWidth,innerHeight,getComputedStyle(toast).display]));
                      }
                      return true;
                    } finally {toast.remove()}""")=='true'
            assert len(fixture.stream_starts)==1
            print('Search, file controls, contextual Reset and repeated fixed rotation passed')
            for n,mode in enumerate(('game','wayland'),2):
                started=time.monotonic()
                fixture.session=mode
                fixture.capture_issue='Temporary display initialization'
                fixture.reject_capture_once=mode=='game'
                fixture.recovery='pending'
                web.js("window.dispatchEvent(new Event('focus'));return true")
                wait_for(lambda:web.js('''return document.documentElement.dataset.theme==='dark'&&document.documentElement.classList.contains('streaming-waiting')&&
                    document.querySelector('#streaming-status').textContent.startsWith('Waiting for')&&
                    document.querySelector('#streaming-recovery').hidden''')=='true')
                assert len(fixture.stream_starts)==n-1
                fixture.capture_issue=''
                if mode=='wayland':
                    time.sleep(7)
                    assert len(fixture.stream_starts)==n-1
                    fixture.recovery='clear'
                play(n)
                assert time.monotonic()-started>=5 and fixture.stream_starts[-1]['expectedSession']==mode
                assert not fixture.reject_capture_once
                assert bool(fixture.stream_starts[-1].get('virtualDisplay'))==(mode=='wayland')
                if mode=='game':
                    assert fixture.stream_starts[-1]['fps']==60
                    assert web.js("""const fps=document.getElementById('streaming-fps');
                        return fps.closest('.bcm-combo').querySelector('.bcm-combo-value').textContent""")=='60 FPS'
            print('Desktop to Game and Game to Desktop passed')
            fixture.stopping.clear()
            fixture.stopped.clear()
            web.js("menu();btn('disconnect').click();return true")
            assert fixture.stopping.wait(4)
            assert web.js("return document.documentElement.dataset.theme")=='dark'
            fixture.stopped.set()
            wait_for(lambda:web.js("return !document.querySelector('#streaming-start').disabled")=='true')
            web.page('#dashboard','Dashboard')
            assert web.js('''return document.documentElement.dataset.theme==='light'&&
                [...document.querySelectorAll('[name=theme-color]')].every(m=>m.media&&m.content==='#f3f4fa')''')=='true'
            fixture.session='game'
            ready()
            web.js("start();return true")
            play(4)
            assert not fixture.stream_starts[-1].get('virtualDisplay') and fixture.stream_starts[-1]['fps']==60
            print('Game Mode quick start passed')
            fixture.session='wayland'
            fixture.recovery='pending'
            web.js("window.dispatchEvent(new Event('focus'));return true")
            wait_for(lambda:web.js("return !document.querySelector('#streaming-cancel-switch').hidden")=='true')
            web.js("document.querySelector('#streaming-cancel-switch').click();return true")
            fixture.recovery='clear'
            assert web.js('''await new Promise(r=>setTimeout(r,2000));
                return document.documentElement.dataset.theme==='light'&&
                  document.querySelector('#streaming-cancel-switch').hidden''')=='true'
            assert len(fixture.stream_starts)==4
            print('Cancellation and theme restoration passed')
            web.window.close()


if __name__=='__main__':
    run()
