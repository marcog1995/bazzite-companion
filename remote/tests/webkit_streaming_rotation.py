"""Focused same-origin viewer rotation and streaming settings fixture."""
import json
from pathlib import Path
import tempfile
import sys
from zipfile import ZipFile
import re

from webkit_smoke import wait_for
from webkit_update_smoke import Browser, Fixture, VERSION, site_files, remote_access


def run(previous=None):
    updated=site_files(VERSION)
    previous=previous or Path(__file__).resolve().parents[2]/f'bazzite-companion-{VERSION}.pyz'
    with ZipFile(previous) as package:
        initial={name.removeprefix('BCM-Remote/'):package.read(name) for name in package.namelist() if name.startswith('BCM-Remote/')}
    fixture=Fixture(initial)
    fixture.manager=VERSION
    expected_build=re.search(rb'name="bcm-remote-build" content="([^"]+)"',updated['index.html'])[1].decode()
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
                await storage.putPC({...pc,endpoint:location.origin});await storage.putSetting('selected',pc.id);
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
            web.page('#streaming','Remote Streaming')
            wait_for(lambda:web.js("return !document.getElementById('streaming-start').disabled")=='true')
            assert web.js("""const picker=document.getElementById('streaming-settings-section');
                return [...picker.options].map(option=>option.value).join(',')==='display,video,mouse,gamepad,floating'&&
                    !document.querySelector('[data-stream-section=diagnostics],[id^=streaming-geometry-]')&&
                    document.getElementById('streaming-show-stats').closest('[data-stream-section]').dataset.streamSection==='video'&&
                    document.getElementById('streaming-retry-video').closest('[data-stream-section]').dataset.streamSection==='video';
            """)=='true'
            web.js("""
                const set=(id,value)=>{const field=document.getElementById('streaming-'+id);field.value=value;field.dispatchEvent(new Event('change'));};
                set('virtual','virtual');set('virtual-size','auto');set('orientation','auto');set('area-mode','safe');set('size','display');
                const isolate=document.getElementById('streaming-isolate');isolate.checked=false;isolate.dispatchEvent(new Event('change'));
                const stage=document.getElementById('streaming-stage');stage.requestFullscreen=stage.webkitRequestFullscreen=stage.webkitRequestFullScreen=undefined;
                window.confirm=()=>true;
                window.testViewport=new EventTarget();
                Object.defineProperty(window,'visualViewport',{configurable:true,value:testViewport});
                return true;
            """)

            def orient(portrait,phone=False,displaced=False):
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
                    window.dispatchEvent(new Event('orientationchange'));testViewport.dispatchEvent(new Event('resize'));return true;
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
                orient(portrait,phone,displaced)
                play(count)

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

            start(True)
            direct=geometry()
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
            start(False);rotate(True)
            assert geometry()==direct
            rotate(False)
            stop()
            start(True);rotate(False);rotate(True)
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
                return [...picker.options].map(option=>option.value).join(',')==='display,video,mouse,keyboard,gamepad,floating,view,audio'&&
                    !document.getElementById('streaming-show-stats').hidden;
            """)=='true'
            stop()
            print('Replayed the physical iPhone report: root scroll recovered, portrait viewport and capture size restored, floating button hit target agrees.')

            assert web.js("""const picker=document.getElementById('streaming-settings-section');
                return ![...picker.options].some(option=>option.value==='diagnostics')&&
                    !document.querySelector('[id^=streaming-geometry-]');
            """)=='true'
            web.window.close()


if __name__=='__main__':
    run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
