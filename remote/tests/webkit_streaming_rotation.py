"""Focused same-origin viewer rotation and streaming settings fixture."""
import json
from pathlib import Path
import tempfile
import time
import sys
from zipfile import ZipFile
import re

from webkit_smoke import wait_for
from webkit_update_smoke import Browser, Fixture, PREVIOUS, VERSION, site_files, remote_access


def packaged_site(path):
    with ZipFile(path) as package:
        return {name.removeprefix('BCM-Remote/'): package.read(name)
                for name in package.namelist() if name.startswith('BCM-Remote/')}


def run(previous=None, current=None):
    updated = packaged_site(current) if current else site_files(VERSION)
    initial = packaged_site(previous) if previous else site_files(PREVIOUS)
    fixture=Fixture(initial)
    fixture.manager=VERSION
    expected_build=re.search(rb'name="bcm-remote-build" content="([^"]+)"',updated['index.html'])[1].decode()
    assert expected_build.encode() not in initial['index.html']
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
            pc={'id':'fixture','name':'Private fixture PC','device':fixture.device,'token':fixture.token,
                'scopes':fixture.scopes,'autoSync':False,'draft':{'favorites':{}}}
            web.js('const pc='+json.dumps(pc)+''';
                const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                await storage.putPC({...pc,endpoint:location.origin});await storage.putSetting('selected',pc.id);await storage.putSetting('theme','light');
                await storage.putSetting('streaming-layout:fixture',{virtualDisplay:true});
                await storage.putSetting('streaming-ui:fixture',{positions:{portrait:{collapsed:{x:1,y:.97}},landscape:{collapsed:{x:.5,y:.03}}}});return true;
            ''')
            web.reload()
            fixture.publish(updated)
            web.view.reload()
            build='return document.querySelector("[name=bcm-remote-build]").content'
            wait_for(lambda:web.js(build)==expected_build or web.js('return !!(await navigator.serviceWorker.getRegistration())?.waiting')=='true')
            if web.js(build)!=expected_build:
                web.view.load_uri('about:blank')
                wait_for(lambda:not web.view.is_loading() and web.view.get_uri()=='about:blank')
                web.window.close()
                web=Browser(session,url)
            web.loaded()
            assert web.js(build)==expected_build and web.version()==VERSION
            assert web.js("""const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                return (await storage.pcs())[0].id==='fixture' && await storage.getSetting('selected')==='fixture';""")=='true'
            print(f'{VERSION} streaming build activated in the existing paired PWA profile.')
            web.js('globalThis.RTCPeerConnection ??= class {};return true')
            web.page('#streaming','Streaming')
            wait_for(lambda:web.js("return !document.getElementById('streaming-start').disabled")=='true')
            assert web.js("""const picker=document.getElementById('streaming-settings-section');
                return picker.tagName!=='SELECT'&&picker.getAttribute('role')==='tablist'&&
                    [...picker.querySelectorAll('[role=tab]')].map(option=>option.dataset.section).join(',')==='display,video,floating,mouse,gamepad'&&
                    !document.querySelector('[data-stream-section=diagnostics],[id^=streaming-geometry-]')&&
                    document.getElementById('streaming-show-stats').closest('[data-stream-section]').dataset.streamSection==='video'&&
                    document.getElementById('streaming-retry-video').closest('[data-stream-section]').dataset.streamSection==='video';
            """)=='true'
            assert web.js("return document.getElementById('streaming-isolate').value==='keep'") == 'true'
            assert web.js("""const panels=['display-settings','area-details','layout-preview'].map(id=>document.getElementById('streaming-'+id));
              if(panels.some(p=>p.open))return false;
              for(const p of panels)p.open=true;
              window.dispatchEvent(new Event('resize'));window.dispatchEvent(new Event('pageshow'));
              await new Promise(resolve=>requestAnimationFrame(resolve));
              const ok=panels.every(p=>p.isConnected&&p.open);
              for(const p of panels)p.open=false;
              const mode=document.getElementById('streaming-isolate');
              mode.value='custom';mode.dispatchEvent(new Event('change'));
              const blocked=document.getElementById('streaming-start').disabled&&!document.getElementById('streaming-custom').hidden;
              mode.value='off';mode.dispatchEvent(new Event('change'));
              const onlyVirtual=!panels[2].hidden&&panels[2].querySelector('summary').textContent.includes('0 physical + 1 virtual');
              mode.value='keep';mode.dispatchEvent(new Event('change'));
              return ok&&blocked&&onlyVirtual;""")=='true'
            def section_is(name):
                return web.js(f"""const picker=document.getElementById('streaming-settings-section');
                    const active=[...picker.querySelectorAll('[role=tab]')].filter(t=>t.getAttribute('aria-selected')==='true');
                    const sections=[...document.querySelectorAll('[data-stream-section]')].filter(s=>!s.hidden);
                    return picker.dataset.value==='{name}'&&active.length===1&&active[0].dataset.section==='{name}'&&sections.length===1&&sections[0].dataset.streamSection==='{name}';""")== 'true'

            def select_section(name):
                web.js(f"const tab=document.querySelector('#streaming-settings-section [role=tab][data-section=\"{name}\"]');tab.click();return true")

            assert section_is('display')
            select_section('video')
            web.js("window.dispatchEvent(new Event('pageshow'));return true")
            assert section_is('video')
            web.page('#dashboard','Dashboard')
            web.page('#streaming','Streaming')
            wait_for(lambda:web.js("return !document.getElementById('streaming-start').disabled")=='true')
            assert section_is('display')
            web.js("""
                const set=(id,value)=>{const field=document.getElementById('streaming-'+id);field.value=value;field.dispatchEvent(new Event('change'));};
                set('virtual','virtual');set('virtual-size','auto');set('orientation','auto');set('area-mode','safe');set('size','display');
                const isolate=document.getElementById('streaming-isolate');isolate.value='keep';isolate.dispatchEvent(new Event('change'));
                const stage=document.getElementById('streaming-stage');stage.requestFullscreen=stage.webkitRequestFullscreen=stage.webkitRequestFullScreen=undefined;
                bcmCompanion.ask=()=>true;
                window.testViewport=new EventTarget();
                Object.defineProperty(window,'visualViewport',{configurable:true,value:testViewport});
                return true;
            """)

            def orient(portrait,phone=False,displaced=False,signal=True):
                width,height=(402,812 if phone else 874) if portrait else (874,402)
                web.window.set_default_size(width,height)
                wait_for(lambda:web.js(f'return innerWidth==={width} && innerHeight==={height}')=='true')
                # Layout and CSS viewport stay larger than the portrait visual
                # viewport, reproducing the concrete 1.4.1 coordinate mismatch.
                web.js(f"""
                    Object.assign(testViewport,{{width:{width},height:{812 if portrait else height},offsetLeft:0,
                        offsetTop:{62 if portrait and (not phone or displaced) else 0},pageLeft:0,pageTop:{62 if portrait and (not phone or displaced) else 0},scale:1}});
                    const root=document.documentElement;
                    for(const [side,value] of [['top',{62 if portrait and not phone else 0}],['bottom',{34 if portrait else 20 if phone else 21}],['left',{62 if phone and not portrait else 0}],['right',{62 if phone and not portrait else 0}]])
                      root.style.setProperty('--streaming-safe-'+side,value+'px');
                    if({str(displaced).lower()}){{
                      // Replay the actual report: a full-size VisualViewport
                      // with a stale 62px document scroll, plus the same
                      // offset in the reported stage and CSS probe client rects.
                      const stage=document.getElementById('streaming-stage'),probe=document.getElementById('viewport-measure');
                      const scroller=document.scrollingElement,scrollDescriptor=Object.getOwnPropertyDescriptor(window,'scrollY');
                      let reportedScroll=62;window.scrollCorrections=0;
                      Object.defineProperty(window,'scrollY',{{configurable:true,get:()=>reportedScroll}});
                      Object.defineProperty(scroller,'scrollTop',{{configurable:true,get:()=>reportedScroll,
                        set:value=>{{reportedScroll=value;if(value===0)window.scrollCorrections++;}}}});
                      for(const element of [stage,probe])element.getBoundingClientRect=()=>{{
                        const r=Element.prototype.getBoundingClientRect.call(element);
                        return new DOMRect(r.left,r.top-62,r.width,r.height);
                      }};
                      window.restorePhoneGeometry=()=>{{
                        for(const element of [stage,probe])delete element.getBoundingClientRect;
                        delete scroller.scrollTop;
                        if(scrollDescriptor)Object.defineProperty(window,'scrollY',scrollDescriptor);else delete window.scrollY;
                      }};
                      stage.dispatchEvent(new Event('streaming-area-change'));
                    }}
                    if({str(signal).lower()})window.dispatchEvent(new Event('orientationchange'));
                    testViewport.dispatchEvent(new Event('resize'));return true;
                """)
                wait_for(lambda:web.js(f"""const stage=document.getElementById('streaming-stage');
                    const area=stage.hidden?stage.setupArea:stage.streamingArea;
                    return area?.orientation==='{ 'portrait' if portrait else 'landscape' }'&&area.bounds.height==={812 if portrait else height};""")=='true')

            def play(count):
                wait_for(lambda:len(fixture.virtual_requests)>=count)
                w,h=fixture.virtual_sizes[count-1]
                wait_for(lambda:web.js(f"""const v=document.querySelector('iframe.streaming-stream')?.contentDocument?.querySelector('video');
                    if(!v||v.dataset.played)return false;
                    const f=document.querySelector('iframe.streaming-stream');
                    const a=document.getElementById('streaming-stage').streamingArea.usable,r=f.getBoundingClientRect();
                    if(Math.abs(r.top-a.top)>1||Math.abs(r.bottom-a.bottom)>1)throw Error('Viewer before decoded video is displaced');
                    v.dataset.played='1';Object.defineProperties(v,{{readyState:{{value:2}},videoWidth:{{value:{w}}},videoHeight:{{value:{h}}},
                        paused:{{value:false}},currentTime:{{get:()=>Date.now()/1000}}}});
                    v.dispatchEvent(new Event('resize'));v.dispatchEvent(new Event('loadeddata'));return true""")=='true')
                wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled")=='true')

            def start(portrait,phone=False):
                orient(portrait,phone)
                wait_for(lambda:web.js("return !document.getElementById('streaming-start').disabled")=='true')
                count=len(fixture.virtual_requests)+1
                web.js("document.getElementById('streaming-start').click();return true")
                play(count)

            def rotate(portrait,phone=False,displaced=False):
                count=len(fixture.virtual_requests)+1
                started=time.monotonic()
                orient(portrait,phone,displaced)
                wait_for(lambda:len(fixture.virtual_requests)>=count)
                requested=time.monotonic()
                assert requested-started>=1.99
                play(count)
                assert len(fixture.virtual_requests)==count
                print('To', 'portrait' if portrait else 'landscape',
                      'request %.3fs, simulated playback +%.3fs' % (requested-started,time.monotonic()-requested),flush=True)

            def geometry(phone=False):
                return json.loads(web.js("""
                    const stage=document.getElementById('streaming-stage'),frame=stage.querySelector('iframe');
                    const rect=el=>{const r=Element.prototype.getBoundingClientRect.call(el);return [r.left,r.top,r.width,r.height];};
                    const trigger=document.getElementById('streaming-controls-toggle'),r=trigger.getBoundingClientRect();
                    if(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)!==trigger)throw Error('Floating button hit target differs');
                    const a=stage.streamingArea.usable;
                    if(a.top!==%d||a.bottom!==%d||a.height!==778)throw Error('Status bar area counted incorrectly');
                    return JSON.stringify({stage:rect(stage),viewer:rect(frame),video:rect(frame.contentDocument.querySelector('video')),
                        overlay:rect(document.getElementById('streaming-controls-area')),trigger:rect(trigger)});
                """ % (0 if phone else 62,778 if phone else 840)))

            def stop():
                assert web.js("""const trigger=document.getElementById('streaming-controls-toggle');
                    trigger.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerId:7,pointerType:'touch'}));
                    trigger.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,button:0,pointerId:7,pointerType:'touch'}));
                    trigger.click();const button=document.querySelector('#streaming-shortcuts [data-command=disconnect]');
                    if(!button||button.closest('[hidden]'))throw Error('Floating button did not open its menu');button.click();return true""")=='true'
                wait_for(lambda:web.js("return !document.querySelector('iframe.streaming-stream') && !document.getElementById('streaming-start').disabled")=='true')
                assert section_is('display') and web.js('return scrollY===0')=='true'

            assert web.js("""const mode=document.getElementById('streaming-touch-mode'),offset=document.getElementById('streaming-pointer-offset');
                if(mode.value!=='mouseRelative'||!document.getElementById('streaming-pointer-offset-settings').hidden)throw Error('Legacy mode changed');
                mode.value='directPointer';mode.dispatchEvent(new Event('change'));
                if(document.getElementById('streaming-pointer-offset-settings').hidden||offset.value!=='24')throw Error('Missing Direct Pointer offset');
                offset.value=0;offset.dispatchEvent(new Event('input'));
                if(document.getElementById('streaming-pointer-offset-value').textContent!=='0 CSS px')throw Error('Offset indicator');
                document.querySelector('[aria-label="Reset Pointer Offset"]').click();
                const scale=document.getElementById('streaming-virtual-scale');
                return offset.value==='24'&&scale.value==='100'&&scale.min==='50'&&scale.max==='300'&&scale.step==='5';
            """)=='true'
            start(True)
            assert web.js("""
                const frame=document.querySelector('iframe.streaming-stream'),win=frame.contentWindow;
                const previous=win.app;
                const events=[];
                const input={connected:true,controlStream:{},sendControllerAdd:()=>events.push('add'),
                  sendControllerRemove:()=>events.push('remove'),sendController:()=>{}};
                win.app={stream:{getInput:()=>input}};
                try{
                  const menu=document.querySelector('#streaming-shortcuts');
                  let pad;
                  for(const visible of [true,false,true,false]){
                    document.querySelector('#streaming-controls-toggle').click();
                    menu.querySelector('[data-command=gamepad]').click();
                    const current=document.querySelector('#streaming-stage .pad-overlay');
                    if(!menu.hidden||!document.querySelector('#streaming-function-bar').hidden||
                       !current||current.hidden===visible||(pad&&current!==pad))throw Error('Gamepad toggle');
                    pad=current;
                  }
                  if(events.join(',')!=='add')throw Error('Unexpected gamepad lifecycle '+events.join(','));
                  return true;
                }finally{win.app=previous;}
            """)=='true'
            # The Home Screen player uses the iframe alone until Mini Player opens.
            starts=fixture.counts['bcm/v1/streaming-start']
            # Exercise actual WebKit media sinks when canvas capture is available.
            # This tests the player, not Sunshine, the network or physical scanout.
            samples=web.js("""
                const frame=document.querySelector('iframe.streaming-stream');
                const video=frame.contentDocument.querySelector('video');
                const mirror=document.getElementById('streaming-pip-video');
                const canvas=frame.contentDocument.createElement('canvas');
                if(!canvas.captureStream||!video.requestVideoFrameCallback)return 'unsupported';
                Object.defineProperty(navigator,'standalone',{value:true,configurable:true});
                canvas.width=640;canvas.height=360;
                const ctx=canvas.getContext('2d'),source=canvas.captureStream(60);
                const views=[video,mirror],counts=[0,0],handles=[];
                let raf,x=0;
                const draw=()=>{
                    ctx.clearRect(0,0,640,360);
                    ctx.fillRect(x++*4%640,120,40,40);
                    raf=requestAnimationFrame(draw);
                };
                try{
                    video.muted=true;
                    video.srcObject=source;
                    draw();
                    views.forEach((v,i)=>{
                        const observe=()=>{counts[i]++;handles[i]=v.requestVideoFrameCallback(observe);};
                        handles[i]=v.requestVideoFrameCallback(observe);
                    });
                    await video.play();
                    await new Promise(resolve=>setTimeout(resolve,1300));
                    return JSON.stringify(counts);
                }finally{
                    cancelAnimationFrame(raf);
                    views.forEach((v,i)=>v.cancelVideoFrameCallback(handles[i]));
                    video.pause();video.srcObject=null;
                    for(const track of source.getTracks())track.stop();
                    delete navigator.standalone;
                }
            """)
            if samples!='unsupported':
                primary,secondary=json.loads(samples)
                assert primary>0 and secondary==0,samples
                print('Canvas track presentation callbacks on primary and mirror:',samples,flush=True)
            sinks=web.js("""
                Object.defineProperty(navigator,'standalone',{value:true,configurable:true});
                const frame=document.querySelector('iframe.streaming-stream');
                const video=frame.contentDocument.querySelector('video');
                const mirror=document.getElementById('streaming-pip-video');
                window.homeTest={frame,video,mirror,plays:0,callbacks:0};
                const t=homeTest;
                t.nativeStream=window.MediaStream;
                window.MediaStream=class {constructor(tracks){this.getVideoTracks=()=>tracks;}};
                Object.defineProperty(mirror,'srcObject',{value:null,writable:true,configurable:true});
                Object.defineProperty(video,'srcObject',{value:new MediaStream([{readyState:'live'}]),configurable:true});
                mirror.play=async()=>{t.plays++;mirror.dispatchEvent(new Event('playing'));};
                video.requestVideoFrameCallback=fn=>{
                    if(t.callback)throw Error('Duplicate frame sampler');
                    t.callback=fn;return ++t.callbacks;
                };
                video.cancelVideoFrameCallback=()=>{t.callback=null;};
                for(const type of ['loadedmetadata','loadeddata','resize','playing'])video.dispatchEvent(new Event(type));
                await new Promise(resolve=>setTimeout(resolve,2700));
                return [Number(!!mirror.srcObject),t.plays,t.callbacks].join(',');
            """)
            print('Home Screen mirror attached, play calls, idle frame callbacks:',sinks,flush=True)
            assert sinks=='0,0,0',sinks
            assert web.js("""
                const t=homeTest;
                let sample=0;
                t.frame.contentWindow.bcmStreamingPeer={connectionState:'connected',getStats:async()=>{
                    const n=++sample;
                    return [{id:'in',type:'inbound-rtp',kind:'video',timestamp:2500*n,framesReceived:150*n,
                        framesDecoded:150*n,bytesReceived:3750000*n,totalDecodeTime:.3*n,
                        jitterBufferDelay:1.5*n,jitterBufferEmittedCount:150*n,framesDropped:0}];
                }};
                const toggle=document.getElementById('streaming-show-stats');
                toggle.click();
                for(let i=0;i<60;i++){
                    const fn=t.callback;t.callback=null;
                    fn(i*17,{presentedFrames:i+1,expectedDisplayTime:i*1000/60+(i%2)*10,mediaTime:i/60});
                }
                return !!t.callback;
            """)=='true'
            wait_for(lambda:web.js("""const text=document.getElementById('streaming-statistics').textContent;
                return text.includes('P95 26.7')&&text.includes('media P95 16.7')&&text.includes('Freezes —')&&
                    text.includes('dropped frames 0')&&text.includes('ms RTT');""")=='true')
            wait_for(lambda:web.js("""const text=document.getElementById('streaming-statistics').textContent;
                return text.includes('received 60.0 · decoded 60.0')&&text.includes('12.0 Mbps received')&&
                    text.includes('Buffer 10.0 ms · decode 2.00 ms');""")=='true')
            assert web.js("""
                const t=homeTest;
                document.getElementById('streaming-show-stats').click();
                if(t.callback||t.mirror.srcObject||!t.mirror.hidden)throw Error('Statistics left a callback or mirror');
                document.getElementById('streaming-controls-toggle').click();
                document.querySelector('#streaming-shortcuts [data-command=minimize]').click();
                await new Promise(resolve=>setTimeout(resolve,100));
                if(t.mirror.hidden||!t.mirror.srcObject||!t.frame.inert||!t.mirror.dataset.ready)throw Error('Mini Player did not attach');
                const tuck=document.getElementById('streaming-mini-hide');
                tuck.click();
                if(!t.mirror.hidden||t.mirror.srcObject||!t.frame.isConnected||!t.video.srcObject)throw Error('Hide interrupted playback');
                const host=tuck.closest('#streaming-host'),before=host.getBoundingClientRect();
                if(before.right<innerWidth*.8||before.bottom<innerHeight*.8)throw Error('Tucked default away from edge '+JSON.stringify(before));
                for(const [type,x,y] of [['pointerdown',100,100],['pointermove',-900,-900],['pointerup',-900,-900]])
                  tuck.dispatchEvent(new PointerEvent(type,{bubbles:true,button:0,pointerId:22,clientX:x,clientY:y}));
                tuck.dispatchEvent(new MouseEvent('click',{bubbles:true,detail:1}));
                const after=host.getBoundingClientRect();
                if(!host.classList.contains('mini-hidden')||after.left<0||after.top<0||after.left===before.left)
                  throw Error('Tucked drag or tap suppression failed');
                tuck.click();
                if(t.mirror.hidden||!t.mirror.srcObject)throw Error('Mini Player did not return');
                document.getElementById('streaming-mini-expand').click();
                if(!t.mirror.hidden||t.mirror.srcObject||t.mirror.dataset.ready||!t.frame.isConnected||t.frame.inert||!t.video.srcObject)
                    throw Error('Expand did not return to a single live player');
                for(let cycle=0;cycle<2;cycle++){
                  const root=document.documentElement;
                  if(root.dataset.theme!=='dark'||getComputedStyle(document.body,'::before').backgroundColor!=='rgb(9, 10, 15)')
                    throw Error('Expansion missed dark inset');
                  document.getElementById('streaming-controls-toggle').click();
                  document.querySelector('#streaming-shortcuts [data-command=minimize]').click();
                  await new Promise(resolve=>setTimeout(resolve,100));
                  if(root.dataset.theme!=='dark'||getComputedStyle(document.body,'::before').backgroundColor!=='rgb(9, 10, 15)'||
                     [...document.querySelectorAll('[name=theme-color]')].some(meta=>meta.content!=='#090a0f'))
                    throw Error('Mini Player lost dark session colors');
                  document.getElementById('streaming-mini-expand').click();
                  await new Promise(resolve=>requestAnimationFrame(resolve));
                  if(!t.frame.isConnected||root.dataset.theme!=='dark')throw Error('Expansion changed viewer or theme');
                }
                delete navigator.standalone;window.MediaStream=t.nativeStream;
                delete t.mirror.srcObject;delete t.mirror.play;
                delete t.video.srcObject;delete t.frame.contentWindow.bcmStreamingPeer;
                delete window.homeTest;
                return true;
            """)=='true'
            assert fixture.counts['bcm/v1/streaming-start']==starts
            direct=geometry()
            # Exercise the actual iframe handler with a simulated pinned input engine.
            assert web.js("""const frame=document.querySelector('iframe.streaming-stream'),doc=frame.contentDocument,surface=doc.querySelector('.video-stream');
                const calls=[],rect=()=>new frame.contentWindow.DOMRect(0,0,frame.clientWidth,frame.clientHeight);
                const engine={connected:true,controlStream:{},sendMousePositionClientCoordinates:(x,y,r)=>calls.push(['move',x,y]),
                    sendMouseButton:(down,button)=>calls.push([down?'down':'up',button]),sendAccumulatedScroll:(x,y)=>calls.push(['scroll',x,y])};
                frame.contentWindow.app={stream:{getInput:()=>engine},getStreamRect:rect};
                const point=(id,x,y)=>({identifier:id,clientX:x,clientY:y});
                const touch=(type,changedTouches,touches=changedTouches)=>{
                    const e=new frame.contentWindow.Event(type,{bubbles:true,cancelable:true});
                    Object.defineProperties(e,{changedTouches:{value:changedTouches},touches:{value:touches}});
                    surface.dispatchEvent(e);if(!e.defaultPrevented)throw Error('Direct touch reached legacy handler');
                };
                const a=point(1,100,150),b=point(1,100,200);
                touch('touchstart',[a]);
                if(JSON.stringify(calls)!==JSON.stringify([['move',100,126]]))throw Error('Initial pointer offset');
                touch('touchmove',[b]);touch('touchend',[b],[]);
                if(calls.some(c=>c[0]!=='move'))throw Error('Slide produced a click');
                const bottom=point(1,100,frame.clientHeight);
                touch('touchstart',[bottom]);touch('touchend',[bottom],[]);
                if(calls.at(-3)[2]!==frame.clientHeight||calls.at(-2)[0]!=='down'||calls.at(-1)[0]!=='up')throw Error('Bottom edge unreachable');
                calls.length=0;touch('touchstart',[a]);touch('touchend',[a],[]);touch('touchstart',[a]);touch('touchend',[a],[]);
                if(calls.filter(c=>c[0]==='down'&&c[1]===0).length!==2)throw Error('Double tap');
                calls.length=0;const second=point(2,120,150);touch('touchstart',[a,second]);touch('touchend',[a,second],[]);
                if(!calls.some(c=>c[0]==='down'&&c[1]===2))throw Error('Two-finger click');
                calls.length=0;touch('touchstart',[a,second]);const other=point(2,120,200);touch('touchmove',[b,other]);touch('touchend',[b,other],[]);
                if(!calls.some(c=>c[0]==='scroll')||calls.some(c=>c[0]==='down'))throw Error('Two-finger scroll');
                calls.length=0;touch('touchstart',[a]);await new Promise(r=>setTimeout(r,400));
                touch('touchmove',[b]);doc.dispatchEvent(new frame.contentWindow.Event('pointercancel'));
                if(!calls.some(c=>c[0]==='down')||calls.at(-1)[0]!=='up')throw Error('Cancelled drag retained button');
                touch('touchend',[b],[]);
                delete frame.contentWindow.app;
                return true;
            """)=='true'
            # A change in the control rectangle's origin alone must cancel
            # the drag. Otherwise the next tap is interpreted in stale coordinates.
            assert web.js("""const stage=document.getElementById('streaming-stage'),trigger=document.getElementById('streaming-controls-toggle');
                const r=trigger.getBoundingClientRect(),old=stage.style.getPropertyValue('--streaming-overlay-top');
                const pointer=(type,id)=>trigger.dispatchEvent(new PointerEvent(type,{bubbles:true,button:0,pointerId:id,pointerType:'touch',clientX:r.left+22,clientY:r.top+22}));
                pointer('pointerdown',42);stage.style.setProperty('--streaming-overlay-top',(parseFloat(old)+10)+'px');
                stage.dispatchEvent(new Event('streaming-viewport'));
                await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
                stage.style.setProperty('--streaming-overlay-top',old);stage.dispatchEvent(new Event('streaming-viewport'));
                pointer('pointerdown',43);pointer('pointerup',43);trigger.click();
                const open=!document.getElementById('streaming-shortcuts').hidden;trigger.click();return open;
            """)== 'true'
            assert geometry()==direct
            stop()
            start(False)
            before=len(fixture.virtual_requests)
            # Resize only, with no orientation signal, for longer than the debounce.
            orient(True,signal=False)
            web.js("await new Promise(r=>setTimeout(r,2200));return true")
            assert len(fixture.virtual_requests)==before
            orient(True)
            web.js("await new Promise(r=>setTimeout(r,700));return true")
            orient(False)
            web.js("await new Promise(r=>setTimeout(r,2200));return true")
            assert len(fixture.virtual_requests)==before
            rotate(True)
            assert geometry()==direct
            rotate(False)
            stop()
            start(True)
            rotate(False)
            rotate(True)
            assert geometry()==direct
            stop()
            print('Three orientation histories converge with the smaller visual viewport and recreated iframe; floating hit tests agree.')

            start(True,phone=True)
            phone_direct=geometry(phone=True)
            phone_size=fixture.virtual_sizes[-1]
            assert web.js("""const root=document.documentElement,body=document.body,stage=document.getElementById('streaming-stage');
                return root.getBoundingClientRect().height===812&&body.getBoundingClientRect().height===812&&
                    getComputedStyle(body).position==='relative'&&getComputedStyle(stage).position==='absolute'&&
                    root.scrollHeight===root.clientHeight&&root.scrollWidth===root.clientWidth;
            """)=='true'
            rotate(False,phone=True)
            rotate(True,phone=True,displaced=True)
            assert geometry(phone=True)==phone_direct
            assert fixture.virtual_sizes[-1]==phone_size
            scroll_state=json.loads(web.js('return JSON.stringify({corrections:window.scrollCorrections,scroll:window.scrollY,keyboard:document.getElementById("streaming-stage").streamingArea.keyboard,focused:document.activeElement?.id,scale:visualViewport.scale})'))
            assert scroll_state['corrections']==1 and scroll_state['scroll']==0 and not scroll_state['keyboard'],scroll_state
            web.js("restorePhoneGeometry();testViewport.offsetTop=testViewport.pageTop=0;testViewport.dispatchEvent(new Event('scroll'));return true")
            # The real keyboard proxy can still focus while the viewer keeps
            # its unoccluded size and the floating overlay fits the keyboard.
            assert web.js("""const stage=document.getElementById('streaming-stage'),frame=stage.querySelector('iframe');
                document.getElementById('streaming-keyboard').click();
                return stage.classList.contains('streaming-keyboard-open')&&
                    frame.contentDocument.activeElement===frame.contentDocument.querySelector('.bcm-keyboard-proxy');
            """)=='true'
            web.js("testViewport.height=350;testViewport.dispatchEvent(new Event('resize'));return true")
            wait_for(lambda:web.js("""const stage=document.getElementById('streaming-stage'),area=stage.streamingArea;
                return area.keyboard&&area.usable.height===778&&document.getElementById('streaming-controls-area').getBoundingClientRect().bottom<=350""")=='true')
            web.js("testViewport.height=812;document.getElementById('streaming-keyboard').click();testViewport.dispatchEvent(new Event('resize'));return true")
            wait_for(lambda:web.js("return !document.getElementById('streaming-stage').streamingArea.keyboard")=='true')
            assert geometry(phone=True)==phone_direct
            assert web.js("""const picker=document.getElementById('streaming-settings-section');
                return picker.tagName!=='SELECT'&&picker.getAttribute('role')==='tablist'&&
                    [...picker.querySelectorAll('[role=tab]')].map(option=>option.dataset.section).join(',')==='display,video,floating,mouse,gamepad,view'&&
                    !document.getElementById('streaming-show-stats').hidden;
            """)=='true'
            # Verify theme background propagation and connecting overlay hiding.
            assert web.js("""
                const bg='#090a0f';
                const probe=document.createElement('div');probe.style.background=bg;probe.style.display='none';document.body.append(probe);
                const expected=getComputedStyle(probe).backgroundColor;probe.remove();
                const frame=document.querySelector('iframe.streaming-stream');
                const fdoc=frame?.contentDocument;
                const colors=[document.documentElement,document.body,document.getElementById('streaming-stage'),document.getElementById('streaming-viewer'),fdoc?.documentElement,fdoc?.body]
                    .filter(Boolean).map(el=>getComputedStyle(el).backgroundColor);
                const ok=expected && colors.length===6 && colors.every(c=>c===expected);
                if(!ok) throw Error('Theme background mismatch: '+JSON.stringify({expected,colors}));
                return true;
            """)=='true'
            assert web.js("""
                const stage=document.getElementById('streaming-stage');
                const trigger=document.getElementById('streaming-controls-toggle');
                const bar=document.getElementById('streaming-function-bar');
                const had=stage.classList.contains('streaming-connecting');
                stage.classList.add('streaming-connecting');
                const pad=document.createElement('div');pad.className='pad-overlay';stage.append(pad);
                const padStyle=getComputedStyle(pad),barStyle=getComputedStyle(bar);
                const hidden=padStyle.visibility==='hidden'&&padStyle.pointerEvents==='none'&&
                    barStyle.visibility==='hidden'&&barStyle.pointerEvents==='none'&&!trigger.hidden;
                pad.remove();if(!had)stage.classList.remove('streaming-connecting');
                return hidden;
            """)=='true'
            stop()
            print('Replayed the physical iPhone report: root scroll recovered, portrait viewport and capture size restored, floating button hit target agrees.')

            assert web.js("""const picker=document.getElementById('streaming-settings-section');
                return ![...picker.querySelectorAll('[role=tab]')].some(option=>option.dataset.section==='diagnostics')&&
                    !document.querySelector('[id^=streaming-geometry-]');
            """)=='true'
            # The editor and the active viewer must use different preferences.
            # Set up distinct applied margins before starting the next stream.
            def set_field(id,value):
                web.js(f"const field=document.getElementById('streaming-{id}');field.value={json.dumps(str(value))};field.dispatchEvent(new Event('change'));return true")

            def set_scale(value):
                web.js(f"const field=document.getElementById('streaming-virtual-scale');field.value='{value}';field.dispatchEvent(new Event('input'));return true")
                assert web.js(f"return document.getElementById('streaming-virtual-scale-value').textContent==='{value}%'")=='true'

            def saved_scale(value):
                wait_for(lambda:web.js(f"""const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                    return (await storage.getSetting('streaming-layout:fixture')).virtualScale==={value};""")=='true')

            def open_settings():
                web.js("document.getElementById('streaming-controls-toggle').click();document.querySelector('#streaming-shortcuts [data-command=settings]').click();return true")
                assert web.js("return !document.getElementById('streaming-controls').hidden")=='true'

            def applied_edges(left,bottom):
                assert web.js(f"""const stage=document.getElementById('streaming-stage'),area=stage.streamingArea;
                    const frame=stage.querySelector('iframe'),r=frame.getBoundingClientRect();
                    return area.usable.left-area.bounds.left==={left}&&area.bounds.bottom-area.usable.bottom==={bottom}&&
                        Math.abs(r.left-area.usable.left)<1&&Math.abs(r.bottom-area.usable.bottom)<1;""")== 'true'

            def saved_margins(portrait,landscape):
                wait_for(lambda:web.js(f"""const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                    const {{area}}=await storage.getSetting('streaming-layout:fixture');
                    return area.mode==='custom'&&area.portrait.bottom==={portrait}&&area.landscape.left==={landscape};""")== 'true')

            def no_replacement(count):
                web.js("await new Promise(resolve=>setTimeout(resolve,900));return true")
                assert len(fixture.virtual_requests)==count

            orient(True,phone=True)
            set_field('area-mode','custom')
            set_field('area-bottom-number',80)
            orient(False,phone=True)
            set_field('area-left-number',64)
            set_scale(125)
            saved_scale(125)
            start(True,phone=True)
            assert fixture.virtual_requests[-1]['virtualScale']==125
            applied_edges(0,80)
            saved_margins(80,64)
            open_settings()
            select_section('display')
            count=len(fixture.virtual_requests)
            for mode in ('full','safe','custom'):
                set_field('area-mode',mode)
                applied_edges(0,80)
            set_field('area-bottom-number',120)
            set_scale(175)
            assert web.js("return document.getElementById('streaming-logical-resolution').textContent.includes('Active ')")=='true'
            saved_scale(125)
            no_replacement(count)
            applied_edges(0,80)
            saved_margins(80,64)
            web.js("document.getElementById('streaming-settings-close').click();return true")
            open_settings()
            assert web.js("return document.getElementById('streaming-area-bottom-number').value==='120'")=='true'
            rotate(False,phone=True)
            assert fixture.virtual_requests[-1]['virtualScale']==125
            applied_edges(64,0)
            set_field('area-left-number',96)
            no_replacement(len(fixture.virtual_requests))
            applied_edges(64,0)
            rotate(True,phone=True)
            assert fixture.virtual_requests[-1]['virtualScale']==125
            assert web.js("return document.getElementById('streaming-virtual-scale').value==='175'")=='true'
            applied_edges(0,80)
            assert web.js("return document.getElementById('streaming-area-bottom-number').value==='120'")=='true'
            saved_margins(80,64)
            count=len(fixture.virtual_requests)+1
            web.js("document.getElementById('streaming-apply-display').click();return true")
            play(count)
            assert fixture.virtual_requests[-1]['virtualScale']==175
            saved_scale(175)
            applied_edges(0,120)
            saved_margins(120,96)
            rotate(False,phone=True)
            assert fixture.virtual_requests[-1]['virtualScale']==175
            applied_edges(96,0)
            open_settings()
            set_field('area-mode','full')
            set_scale(200)
            select_section('floating')
            web.js("window.dispatchEvent(new Event('pageshow'));return true")
            assert section_is('floating')
            assert web.js("return ['keyboard','send-keycode','paste-device','copy-device','audio'].every(id=>document.getElementById('streaming-'+id)?.closest('#streaming-live-commands')?.hidden===false)")== 'true'
            web.js("document.getElementById('streaming-settings-close').click();return true")
            applied_edges(96,0)
            stop()
            assert section_is('display')
            assert web.js("return document.getElementById('streaming-area-mode').value==='custom'")=='true'
            saved_margins(120,96)
            saved_scale(175)
            assert web.js("return document.getElementById('streaming-virtual-scale').value==='175'")=='true'
            # A fixed mode uses the same scale editor and scale-only restart.
            set_field('virtual-size','1080p')
            set_field('orientation','portrait')
            start(True,phone=True)
            assert fixture.virtual_sizes[-1]==(1080,1920) and fixture.virtual_requests[-1]['virtualScale']==175
            open_settings()
            set_scale(150)
            assert web.js("return document.getElementById('streaming-logical-resolution').textContent.startsWith('Estimated logical desktop · 720 × 1280')")=='true'
            count=len(fixture.virtual_requests)
            no_replacement(count)
            web.js("document.getElementById('streaming-apply-display').click();return true")
            play(count+1)
            assert fixture.virtual_sizes[-1]==(1080,1920) and fixture.virtual_requests[-1]['virtualScale']==150
            saved_scale(150)
            assert web.js("return document.getElementById('streaming-logical-resolution').textContent.includes('Active 720 × 1280 at 150%')")=='true'
            # Live Display tab: separate Display Settings (Apply and Restart) and Streaming Profile (Apply Layout).
            open_settings()
            assert web.js("""return document.getElementById('streaming-apply-display').textContent==='Apply and Restart' &&
                document.getElementById('streaming-apply-layout').textContent==='Apply Layout' &&
                !document.getElementById('streaming-reset-display') &&
                !document.getElementById('streaming-layout-group').hidden &&
                document.getElementById('streaming-apply-layout').disabled &&
                !document.getElementById('streaming-apply-display').disabled;""")=='true'
            start_count=len(fixture.virtual_requests)
            layout_count=len(fixture.layout_requests)
            # Changing isolate locally updates pending state without triggering any request or restart.
            set_field('isolate','off')
            assert web.js("""return !document.getElementById('streaming-apply-layout').disabled &&
                document.getElementById('streaming-live-layout-status').textContent.includes('Unapplied layout change');""")=='true'
            web.js("window.dispatchEvent(new Event('resize'));window.dispatchEvent(new Event('pageshow'));return true")
            assert len(fixture.layout_requests)==layout_count and len(fixture.virtual_requests)==start_count
            # Apply Layout sends POST /bcm/v1/streaming-layout hot without restarting capture.
            web.js("document.getElementById('streaming-apply-layout').click();return true")
            wait_for(lambda:len(fixture.layout_requests)==layout_count+1)
            assert fixture.layout_requests[-1]['physicalMode']=='off' and not fixture.layout_requests[-1]['temporary']
            assert len(fixture.virtual_requests)==start_count
            wait_for(lambda:web.js("""return document.getElementById('streaming-apply-layout').disabled &&
                document.getElementById('streaming-live-layout-status').textContent.includes('Layout applied');""")=='true')
            # Live Streaming Profile editor: no input autofocus on open; only Cancel, Apply temporarily, Save & Apply.
            set_field('isolate','custom')
            web.js("document.getElementById('streaming-create').click();return true")
            wait_for(lambda:web.js("return !!document.querySelector('.sp-dialog')?.open")=='true')
            assert web.js("""const dlg=document.querySelector('.sp-dialog');
                const buttons=[...dlg.querySelectorAll('.sp-footer button')].map(b=>b.textContent);
                const focused=document.activeElement;
                return JSON.stringify(buttons)==='["Cancel","Apply temporarily","Save & Apply"]' &&
                    (!focused || !['INPUT','TEXTAREA','SELECT'].includes(focused.tagName));""")=='true'
            # Background resize/pageshow while editor is open must NOT trigger resize or layout requests.
            web.js("window.dispatchEvent(new Event('resize'));window.dispatchEvent(new Event('pageshow'));return true")
            assert len(fixture.layout_requests)==layout_count+1 and len(fixture.virtual_requests)==start_count
            web.js("""const dlg=document.querySelector('.sp-dialog');
                [...dlg.querySelectorAll('.sp-footer button')].find(b=>b.textContent==='Apply temporarily').click();return true""")
            wait_for(lambda:len(fixture.layout_requests)==layout_count+2)
            wait_for(lambda:web.js("return !document.querySelector('.sp-dialog')")=='true')
            assert fixture.layout_requests[-1]['physicalMode']=='custom' and fixture.layout_requests[-1]['temporary'] is True
            assert len(fixture.virtual_requests)==start_count
            assert web.js("return document.getElementById('streaming-live-layout-status').textContent.includes('Temporary layout applied')")=='true'
            # Apply and Restart stays independent of a pending layout dropdown change.
            set_field('isolate','keep')
            assert web.js("return !document.getElementById('streaming-apply-layout').disabled")=='true'
            set_scale(125)
            web.js("document.getElementById('streaming-apply-display').click();return true")
            play(start_count+1)
            assert fixture.virtual_requests[-1]['virtualScale']==125
            assert len(fixture.layout_requests)==layout_count+2
            # Re-open settings, switch back from temporary custom layout to keep via Apply Layout.
            open_settings()
            set_field('isolate','keep')
            assert web.js("return !document.getElementById('streaming-apply-layout').disabled")=='true'
            web.js("document.getElementById('streaming-apply-layout').click();return true")
            wait_for(lambda:len(fixture.layout_requests)==layout_count+3)
            assert fixture.layout_requests[-1]['physicalMode']=='keep' and not fixture.layout_requests[-1]['temporary']
            assert len(fixture.virtual_requests)==start_count+1
            wait_for(lambda:web.js("return document.getElementById('streaming-apply-layout').disabled")=='true')
            # Expand all collapsible details, close and reopen -> all reset to collapsed.
            assert web.js("""const panels=['display-settings','area-details','layout-preview'].map(id=>document.getElementById('streaming-'+id));
                for(const p of panels)p.open=true;return panels.every(p=>p.open);""")=='true'
            web.js("document.getElementById('streaming-settings-close').click();return true")
            open_settings()
            assert web.js("""const panels=['display-settings','area-details','layout-preview'].map(id=>document.getElementById('streaming-'+id));
                return panels.every(p=>!p.open);""")=='true'
            # Live expansion does not leak into setup after stopping.
            web.js("document.getElementById('streaming-display-settings').open=true;document.getElementById('streaming-settings-close').click();return true")
            stop()
            assert web.js("return !document.getElementById('streaming-display-settings').open")=='true'
            # Regression suite with configuration scope: active profile visibility, pencil edit,
            # temporary layout sentinel preserving base profile, Save & Apply sync ordering,
            # Apply and Restart preserving active profile, and setup->live details reset.
            saved_id='1'*32
            saved_profile={
                'name':'Desk','virtualPrimary':False,
                'outputs':{'DP-1':{'enabled':True,'primary':True,'position':'0,0','scale':1,'orientation':'normal','mode':'1920x1080@60'}},
                'identities':{'DP-1':'a'*64},
                'anchor':{'reference':'DP-1','side':'right','align':'start','offset':0},
            }
            fixture.scopes=['control','streaming','clipboard','configuration']
            fixture.record[fixture.device]['scopes']=fixture.scopes
            fixture.config={
                'preferred':'steam',
                'controllerSync':False,
                'controllers':{'steam':{},'dualsense':{},'dualshock4':{},'xbox':{}},
                'keyboard':{},
                'displays':{},
                'streamingProfiles':{saved_id:saved_profile},
            }
            fixture.revision='rev-init'
            fixture.sync_order.clear()
            web.page('#dashboard','Dashboard')
            web.js("window.dispatchEvent(new Event('pageshow'));return true")
            wait_for(lambda:web.js("""const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                const [pc]=await storage.pcs();return !!(pc.draft?.streamingProfiles?.['"""+saved_id+"""']);""")=='true')
            web.page('#streaming','Streaming')
            wait_for(lambda:web.js("return !document.getElementById('streaming-start').disabled")=='true')
            web.js("""const set=(id,v)=>{const f=document.getElementById('streaming-'+id);f.value=v;f.dispatchEvent(new Event('change'));};
                set('virtual','virtual');set('isolate','custom');set('custom-profile','"""+saved_id+"""');
                document.getElementById('streaming-display-settings').open=true;
                const stage=document.getElementById('streaming-stage');stage.requestFullscreen=stage.webkitRequestFullscreen=stage.webkitRequestFullScreen=undefined;
                bcmCompanion.ask=()=>true;
                window.testViewport=new EventTarget();
                Object.defineProperty(window,'visualViewport',{configurable:true,value:testViewport});
                return true;""")
            start(True,phone=True)
            open_settings()
            # Setup expansion must not leak into live settings, and active saved profile is selected immediately.
            assert web.js("""return !document.getElementById('streaming-display-settings').open &&
                document.getElementById('streaming-isolate').value==='custom' &&
                document.getElementById('streaming-custom-profile').value==='"""+saved_id+"""' &&
                !document.getElementById('streaming-edit').disabled;""")=='true'
            # Close and reopen keeps active profile selected (never reverts to "Select a profile").
            web.js("document.getElementById('streaming-settings-close').click();return true")
            open_settings()
            assert web.js("""return document.getElementById('streaming-custom-profile').value==='"""+saved_id+"""' &&
                !document.getElementById('streaming-edit').disabled;""")=='true'
            # Apply and Restart preserves active profile reference.
            c=len(fixture.virtual_requests)
            set_scale(150)
            web.js("document.getElementById('streaming-apply-display').click();return true")
            play(c+1)
            open_settings()
            assert web.js(f"return document.getElementById('streaming-custom-profile').value==={json.dumps(saved_id)}")=='true'
            assert fixture.virtual_requests[-1]['streamingProfile']==saved_id
            starts=len(fixture.virtual_requests)
            layouts=len(fixture.layout_requests)
            # Catch transient focus during showModal, even if a later focus call hides it.
            assert web.js("""window.nameFocused=false;
                document.addEventListener('focusin',e=>{
                    if(e.target.matches('.sp-dialog input[aria-label="Profile name"]'))window.nameFocused=true;
                });
                document.getElementById('streaming-edit').click();
                const dlg=document.querySelector('.sp-dialog');
                const side=dlg.querySelector('[aria-label="Side"]');
                side.value='left';side.dispatchEvent(new Event('change'));
                return !nameFocused && dlg.querySelector('input').value==='Desk' &&
                    dlg.querySelector('[aria-label="Primary"]').value==='DP-1';""")=='true'
            web.js("""const dlg=document.querySelector('.sp-dialog');
                [...dlg.querySelectorAll('.sp-footer button')].find(b=>b.textContent==='Apply temporarily').click();return true""")
            wait_for(lambda:web.js("return !document.querySelector('.sp-dialog')")=='true')
            assert fixture.layout_requests[-1]['streamingSnapshot']['anchor']['side']=='left'
            assert fixture.config['streamingProfiles'][saved_id]['anchor']['side']=='right'
            set_field('custom-profile',saved_id)
            web.js("document.getElementById('streaming-settings-close').click();return true")
            open_settings()
            assert web.js("""const sel=document.getElementById('streaming-custom-profile');
                return sel.value==='__temporary__' && sel.selectedOptions[0].textContent.includes('Desk') &&
                    !document.getElementById('streaming-edit').disabled;""")=='true'
            assert web.js("""const panel=document.getElementById('streaming-layout-preview');
                panel.open=true;await new Promise(r=>setTimeout(r,100));
                document.getElementById('streaming-edit').click();
                const dlg=document.querySelector('.sp-dialog');
                const matches=panel.profile.anchor.side==='left' && dlg.querySelector('[aria-label="Side"]').value==='left';
                dlg.close();return matches && !nameFocused;""")=='true'
            wait_for(lambda:web.js("return !document.querySelector('.sp-dialog')")=='true')
            assert len(fixture.virtual_requests)==starts and len(fixture.layout_requests)==layouts+1
            # Create a NEW profile via Save & Apply: MUST sync BEFORE streaming-layout (no manual sync!).
            fixture.sync_order.clear()
            web.js("document.getElementById('streaming-create').click();return true")
            wait_for(lambda:web.js("return !!document.querySelector('.sp-dialog')?.open")=='true')
            assert web.js("return !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName)")=='true'
            web.js("""const dlg=document.querySelector('.sp-dialog');
                dlg.querySelector('input').value='Couch';
                [...dlg.querySelectorAll('.sp-footer button')].find(b=>b.textContent==='Save & Apply').click();return true""")
            wait_for(lambda:web.js("return !document.querySelector('.sp-dialog')")=='true', seconds=10)
            assert fixture.sync_order==['sync','streaming-layout'], fixture.sync_order
            new_id=fixture.layout_requests[-1]['streamingProfile']
            assert new_id and new_id!=saved_id and new_id in fixture.config['streamingProfiles']
            assert fixture.layout_requests[-1]['temporary'] is False
            assert fixture.layout_requests[-1]['streamingSnapshot']==fixture.config['streamingProfiles'][new_id]
            assert not fixture.config['streamingProfiles'][new_id]['virtualPrimary']
            assert len(fixture.virtual_requests)==starts and len(fixture.layout_requests)==layouts+2
            set_field('custom-profile',saved_id)
            web.js("document.getElementById('streaming-settings-close').click();return true")
            open_settings()
            assert web.js("""const sel=document.getElementById('streaming-custom-profile');
                return sel.value==='"""+new_id+"""' && sel.selectedOptions[0].textContent==='Couch';""")=='true'
            assert web.js("return !nameFocused && !document.getElementById('streaming-layout-preview').open")=='true'
            # A rejected sync must leave the session alone and allow a retry with the same ID.
            fixture.reject_sync=True
            fixture.sync_order.clear()
            web.js("""document.getElementById('streaming-edit').click();
                const dlg=document.querySelector('.sp-dialog');
                dlg.querySelector('input').value='Sofa';
                dlg.querySelector('.sp-footer .primary').click();return true""")
            wait_for(lambda:web.js("""return document.querySelector('.sp-dialog [role=alert]')?.textContent.includes('retry Save & Apply')""")=='true')
            assert fixture.sync_order==['sync'] and fixture.config['streamingProfiles'][new_id]['name']=='Couch'
            fixture.reject_sync=False
            web.js("document.querySelector('.sp-dialog .sp-footer .primary').click();return true")
            wait_for(lambda:web.js("return !document.querySelector('.sp-dialog')")=='true')
            assert fixture.sync_order==['sync','sync','streaming-layout']
            assert fixture.config['streamingProfiles'][new_id]['name']=='Sofa'
            assert len(fixture.virtual_requests)==starts and len(fixture.layout_requests)==layouts+3
            # A PC edit under the same ID cannot silently replace the applied snapshot.
            fixture.config['streamingProfiles'][new_id]['anchor']['side']='left'
            fixture.revision='rev-side'
            web.js("window.dispatchEvent(new Event('pageshow'));return true")
            wait_for(lambda:web.js("""const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                const [pc]=await storage.pcs();return pc.snapshot.revision==='rev-side';""")=='true')
            web.js("document.getElementById('streaming-settings-close').click();return true")
            open_settings()
            assert web.js("""const sel=document.getElementById('streaming-custom-profile');
                document.getElementById('streaming-edit').click();
                const dlg=document.querySelector('.sp-dialog');
                const matches=sel.selectedOptions[0].textContent==='Sofa (applied version)' &&
                    dlg.querySelector('[aria-label="Side"]').value==='right';
                dlg.close();return matches && !nameFocused;""")=='true'
            set_field('custom-profile',new_id)
            assert web.js("return !document.getElementById('streaming-apply-layout').disabled")=='true'
            assert len(fixture.virtual_requests)==starts and len(fixture.layout_requests)==layouts+3
            # Switch back to Desk via Apply Layout without restarting.
            prev_starts=len(fixture.virtual_requests)
            set_field('custom-profile',saved_id)
            web.js("document.getElementById('streaming-apply-layout').click();return true")
            wait_for(lambda:fixture.layout_requests[-1]['streamingProfile']==saved_id)
            assert len(fixture.virtual_requests)==prev_starts
            web.js("document.getElementById('streaming-settings-close').click();return true")
            stop()
            # Setup Save also confirms the PC copy without applying a live layout.
            fixture.sync_order.clear()
            web.js("""document.getElementById('streaming-edit').click();
                const dlg=document.querySelector('.sp-dialog');
                dlg.querySelector('input').value='Work';
                dlg.querySelector('.sp-footer .primary').click();return true""")
            wait_for(lambda:web.js("return !document.querySelector('.sp-dialog')")=='true')
            assert fixture.sync_order==['sync'] and fixture.config['streamingProfiles'][saved_id]['name']=='Work'
            print('Active selection, temporary edits, profile sync, failure retry and application order verified.')
            # Restore fixture scopes/config for remaining tests.
            fixture.scopes=['control','streaming','clipboard']
            fixture.record[fixture.device]['scopes']=fixture.scopes
            fixture.config=None
            web.page('#dashboard','Dashboard')
            web.js("window.dispatchEvent(new Event('pageshow'));return true")
            wait_for(lambda:web.js("""const storage=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
                return !(await storage.pcs())[0].scopes.includes('configuration');""")=='true')
            web.page('#streaming','Streaming')
            # Physical capture has no virtual mode change. An area-only edit
            # must nevertheless use Apply and Restart, including from Video & Quality.
            set_field('virtual','physical')
            set_field('size','720p')
            assert web.js("return document.getElementById('streaming-virtual-details').hidden")=='true'
            fixture.virtual_requests.clear()
            fixture.replaced.set()
            orient(True,phone=True)
            count=fixture.counts['bcm/v1/streaming-start']
            web.js("document.getElementById('streaming-start').click();return true")
            def play_physical(count):
                wait_for(lambda:fixture.counts['bcm/v1/streaming-start']>=count)
                wait_for(lambda:web.js("""const v=document.querySelector('iframe.streaming-stream')?.contentDocument?.querySelector('video');
                    if(!v||v.dataset.played)return false;
                    v.dataset.played='1';Object.defineProperties(v,{readyState:{value:2},videoWidth:{value:1280},videoHeight:{value:720},
                        paused:{value:false},currentTime:{get:()=>Date.now()/1000}});return true;""")=='true')
                wait_for(lambda:web.js("return !document.getElementById('streaming-apply-quality').disabled")=='true')
            play_physical(count+1)
            applied_edges(0,120)
            # Simulate the browser's PiP API without needing an OS compositor.
            # The persistent mirror must release the old viewer on replacement.
            assert web.js("""
                window.mirror=document.getElementById('streaming-pip-video');
                window.MediaStream=class {constructor(tracks){this.getVideoTracks=()=>tracks;}};
                Object.defineProperties(mirror,{srcObject:{value:null,writable:true},
                    readyState:{value:2},videoWidth:{value:1280},paused:{value:true}});
                mirror.play=async()=>mirror.dispatchEvent(new Event('playing'));
                window.attachMirror=()=>{
                    const v=document.querySelector('iframe.streaming-stream').contentDocument.querySelector('video');
                    const track={readyState:'live'};
                    Object.defineProperty(v,'srcObject',{value:new MediaStream([track])});
                    v.dispatchEvent(new Event('playing'));
                    return mirror.srcObject?.getVideoTracks()[0]===track && mirror.dataset.ready==='1' &&
                        ![v,mirror].some(video=>video.hasAttribute('data-bcm-pip-bound')||video.hasAttribute('data-bcm-pip-primed'));
                };
                return attachMirror();
            """)=='true'
            open_settings()
            set_field('area-bottom-number',60)
            web.js("await new Promise(resolve=>setTimeout(resolve,900));return true")
            assert fixture.counts['bcm/v1/streaming-start']==count+1
            applied_edges(0,120)
            select_section('video')
            web.js("document.getElementById('streaming-apply-quality').click();return true")
            play_physical(count+2)
            applied_edges(0,60)
            saved_margins(60,96)
            assert web.js("""
                if(mirror.srcObject||mirror.dataset.ready||!attachMirror())throw Error('Stale mirror');
                const frame=document.querySelector('iframe.streaming-stream'),video=frame.contentDocument.querySelector('video');
                const settings=document.getElementById('streaming-settings-content');
                const minimize=()=>{
                    document.getElementById('streaming-controls-toggle').click();
                    const button=document.querySelector('#streaming-shortcuts [data-command=minimize]');
                    if(!button||button.closest('[hidden]'))throw Error('Missing Picture-in-Picture command');
                    button.click();
                };
                const next=()=>new Promise(resolve=>setTimeout(resolve,0));
                let attempts=0,finish;
                video.webkitSupportsPresentationMode=mirror.webkitSupportsPresentationMode=()=>false;
                Object.defineProperty(frame.contentDocument,'pictureInPictureEnabled',{value:true});
                Object.defineProperty(document,'pictureInPictureEnabled',{value:true});
                video.requestPictureInPicture=()=>{attempts++;return new Promise(resolve=>{finish=resolve;});};
                minimize();minimize();
                if(attempts!==1)throw Error('PiP requests were not coalesced inside the gesture');
                video.dispatchEvent(new Event('enterpictureinpicture'));finish();await next();
                video.dispatchEvent(new Event('leavepictureinpicture'));
                video.requestPictureInPicture=mirror.requestPictureInPicture=async()=>{throw Error('Declined');};
                minimize();await next();
                if(document.documentElement.dataset.theme!=='dark'||location.hash!=='#dashboard'||!frame.inert||document.documentElement.classList.contains('streaming-active'))
                    throw Error('Mini Player did not release input and page controls');
                document.getElementById('streaming-mini-expand').click();
                if(location.hash!=='#streaming'||frame.inert||!frame.isConnected||
                    document.querySelectorAll('#streaming-settings-content').length!==1||
                    document.getElementById('streaming-settings-content')!==settings)throw Error('Expand lost viewer or settings');
                window.pipExits=0;
                Object.defineProperty(document,'pictureInPictureElement',{value:mirror,writable:true});
                document.exitPictureInPicture=async()=>{pipExits++;};
                mirror.dispatchEvent(new Event('enterpictureinpicture'));
                document.dispatchEvent(new Event('visibilitychange'));
                if(pipExits!==1)throw Error('Replacement mirror lost PiP events');
                document.pictureInPictureElement=document.createElement('video');
                return true;
            """)=='true'
            stop()
            assert web.js("return !mirror.srcObject && !mirror.dataset.ready && pipExits===1")=='true'
            print('Simulated PiP, denied requests, same-lease mirror replacement and Mini Player expand verified.')
            print('Virtual scale is applied only by explicit restart, retained across rotations, and saved separately from pending edits.')
            print('Display navigation resets on entry and exit. Pending area survives rotation and dismissal, applies only on explicit restart, and is discarded on exit. Physical and virtual capture checked.')
            web.window.close()


if __name__=='__main__':
    run(*(Path(path) for path in sys.argv[1:]))
