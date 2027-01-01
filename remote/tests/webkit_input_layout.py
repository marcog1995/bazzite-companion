"""Exercise the standalone input surface with real WebKit layout and a mock PC.

Native keyboard reports are simulated using VisualViewport measurements. No OS
keyboard or host input device is opened by this fixture.
"""
import json
from pathlib import Path
import sys
import tempfile

from webkit_update_smoke import Browser, Fixture, VERSION, site_files, remote_access
from webkit_smoke import Gtk, WebKit, wait_for


def run(screenshots=None):
    fixture = Fixture(site_files(VERSION))
    fixture.manager = VERSION
    fixture.scopes[:] = ['remote-input', 'clipboard']
    fixture.input_cursor = 1
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        remote_access.DEVICES = folder/'devices.json'
        remote_access.DEVICES.write_text(json.dumps(fixture.record))
        remote_access.DEVICES.chmod(0o600)
        with fixture.server(folder) as (url, session):
            web = Browser(session, url)
            web.loaded()
            pc = dict(id='fixture', name='Fixture PC', device=fixture.device, token=fixture.token,
                      scopes=fixture.scopes, autoSync=False)
            web.js('const pc='+json.dumps(pc)+''';
              const store=await import('./storage.js?b='+document.querySelector('[name=bcm-remote-build]').content);
              await store.putPC({...pc,endpoint:location.origin});await store.putSetting('selected',pc.id);
              return true;
            ''')
            web.reload()
            web.js('''
              Object.defineProperty(navigator,'getGamepads',{configurable:true,value:()=>[]});
              window.inputEvents=[];
              window.WebSocket=class extends EventTarget {
                static OPEN=1;static CLOSING=2;
                constructor(url,protocols){super();window.inputSocket=this;this.protocol=protocols[0];queueMicrotask(()=>{this.readyState=1;this.dispatchEvent(new Event('open'));
                  this.dispatchEvent(new MessageEvent('message',{data:JSON.stringify({type:'ready',buttonHold:true})}));});}
                send(value){inputEvents.push(JSON.parse(value))}
                close(){this.readyState=3}
              };
              return true;
            ''')
            web.page('#remote-input', 'Remote Input')
            wait_for(lambda: web.js("return document.querySelector('#remote-input-status').textContent") == 'Connected')

            def resize(width, height, visible=None, safe=(0, 0, 0, 0)):
                web.window.set_default_size(width, height)
                wait_for(lambda: web.js(f'return innerWidth==={width} && innerHeight==={height}') == 'true')
                top, right, bottom, left = safe
                visible = height if visible is None else visible
                web.js(f'''
                    Object.defineProperty(window,'visualViewport',{{configurable:true,value:{{width:{width},height:{visible},offsetTop:0,offsetLeft:0,scale:1}}}});
                    for(const [side,value] of Object.entries({json.dumps(dict(top=top,right=right,bottom=bottom,left=left))}))
                      document.documentElement.style.setProperty('--streaming-safe-'+side,value+'px');
                    window.dispatchEvent(new Event('resize'));return true;
                ''')
                wait_for(lambda: web.js(f"return document.querySelector('.remote-input-page').style.getPropertyValue('--input-height')==='{visible}px'") == 'true')
                web.js('await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));return true;')

            def check_pointer_settings(height):
                assert web.js(f'''const details=document.querySelector('.remote-pointer-settings');details.open=true;
                    const panel=details.querySelector('.remote-input-sensitivity'),r=panel.getBoundingClientRect();
                    const slider=panel.querySelector('input'),s=slider.getBoundingClientRect();
                    const hit=document.elementFromPoint(s.x+s.width/2,s.y+s.height/2)===slider;
                    details.open=false;return r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<={height}&&hit;''')=='true'

            def check(name, width, height, min_pad, bc=False, all_keys=False):
                result = json.loads(web.js('''
                  const page=document.querySelector('.remote-input-page'),pad=page.querySelector('#remote-touchpad');
                  const box=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom}};
                  const controls=[...page.querySelectorAll('button,summary,select:not(.bcm-combo-native)')].filter(e=>e.getClientRects().length&&!e.closest('.remote-keyboard-body'));
                  const keyboard=page.querySelector('.remote-keyboard-body');
                  return JSON.stringify({pad:box(pad),controls:controls.map(e=>({label:e.title||e.ariaLabel||e.textContent,...box(e),
                    hit:!!document.elementFromPoint(box(e).x+box(e).w/2,box(e).y+box(e).h/2)?.closest('button,summary,select')?.isSameNode(e)})),
                    keyboard:box(keyboard),keysHeight:keyboard.scrollHeight,keysWidth:keyboard.scrollWidth,
                    scrollWidth:document.documentElement.scrollWidth,scrollHeight:document.documentElement.scrollHeight,
                    layoutWidth:innerWidth,layoutHeight:innerHeight,documentScroll:scrollY,classes:page.className});
                '''))
                pad = result['pad']
                print(name, 'touchpad', round(pad['w']), 'x', round(pad['h']), result['classes'], flush=True)
                assert pad['w'] >= 100 and pad['h'] >= min_pad and pad['bottom'] <= height + 1, result
                assert result['scrollWidth'] <= width and result['scrollHeight'] <= result['layoutHeight'] and result['documentScroll'] == 0, result
                controls = result['controls']
                for i, control in enumerate(controls):
                    assert control['x'] >= -1 and control['y'] >= -1 and control['right'] <= width+1 and control['bottom'] <= height+1, (name, control)
                    assert control['hit'] and control['w'] >= 30 and control['h'] >= 32, (name, control)
                    for other in [pad, *controls[:i]]:
                        assert min(control['right'], other['right'])-max(control['x'],other['x']) <= 1 or min(control['bottom'],other['bottom'])-max(control['y'],other['y']) <= 1, (name,control,other)
                if bc:
                    assert result['keysWidth'] <= result['keyboard']['w']+1, result
                    if all_keys:
                        assert result['keysHeight'] <= result['keyboard']['h']+1, result
                if screenshots:
                    completed = []
                    def capture(widget, reply):
                        texture = widget.get_snapshot_finish(reply)
                        completed.append(texture.save_to_png(str(screenshots/(name+'.png'))))
                    web.view.get_snapshot(WebKit.SnapshotRegion.VISIBLE, WebKit.SnapshotOptions.NONE, None, capture)
                    wait_for(lambda: completed)
                    assert completed[0]

            web.js("document.documentElement.dataset.theme='dark';return true")
            resize(402,812,safe=(0,0,34,0))
            check('portrait',402,812,400)
            # Keep the existing touchpad and keyboard DOM alive as the
            # notification feed reports a genuine session transition.
            web.js("window.inputSurface=document.querySelector('.remote-input-page');window.originalInputSocket=inputSocket;document.getElementById('remote-touchpad').focus();return true")
            for session,visible in [('transition',False),('game',True),('transition',False),('wayland',True)]:
                fixture.session=session
                fixture.input_cursor+=1
                fixture.input_changed.set()
                wait_for(lambda:web.js("""return ['open-virtual-pad','edit-pad-layout'].every(id=>!document.getElementById(id).hidden)""")==str(visible).lower())
                assert web.js("return inputSurface===document.querySelector('.remote-input-page')&&inputSocket===originalInputSocket&&document.activeElement.id==='remote-touchpad'")=='true'
            # Reconnection refreshes capability state even without navigating.
            fixture.session='transition'
            fixture.input_cursor+=1
            fixture.input_changed.set()
            wait_for(lambda:web.js("return document.getElementById('open-virtual-pad').hidden")=='true')
            fixture.session='game'
            web.js("inputSocket.readyState=3;inputSocket.dispatchEvent(new CloseEvent('close',{code:1006}));return true")
            wait_for(lambda:web.js("return inputSocket!==originalInputSocket&&document.getElementById('remote-input-status').textContent==='Connected'&&!document.getElementById('open-virtual-pad').hidden&&!document.getElementById('edit-pad-layout').hidden")=='true')
            assert web.js("return inputSurface===document.querySelector('.remote-input-page')")=='true'
            fixture.session='wayland'
            fixture.input_cursor+=1
            fixture.input_changed.set()
            resize(874,402,safe=(0,62,20,62))
            check('landscape',874,402,200)
            # Native focus alone (e.g. a hardware keyboard) must retain the full layout.
            web.js("document.querySelector('#remote-input-device-toggle').click();return true")
            resize(874,402,safe=(0,62,20,62))
            assert web.js("return !document.querySelector('.input-native-compact') && document.activeElement.id==='remote-device-keyboard'") == 'true'
            resize(874,402,112,safe=(0,62,20,62))
            check('landscape-device',874,112,55)
            check_pointer_settings(112)
            assert web.js("return document.activeElement.id==='remote-device-keyboard'") == 'true'
            resize(874,402,143,safe=(0,62,20,62))
            resize(402,812,390,safe=(0,0,34,0))
            check('portrait-device',402,390,180)
            assert web.js("return document.activeElement.id==='remote-device-keyboard'") == 'true'
            web.js("const native=document.activeElement;native.value='hello';native.dispatchEvent(new Event('input'));return true")
            assert web.js("return inputEvents.some(e=>e.type==='text'&&e.text==='hello')") == 'true'
            resize(402,812,safe=(0,0,34,0))
            wait_for(lambda: web.js("return document.querySelector('#remote-device-keyboard').hidden") == 'true')
            check('portrait-restored',402,812,400)
            web.js("document.querySelector('#remote-input-keyboard-toggle').click();return true")
            check('portrait-bc',402,812,125,bc=True,all_keys=True)
            resize(874,402,safe=(0,62,20,62))
            check('landscape-bc',874,402,100,bc=True,all_keys=True)
            web.js('''const category=document.querySelector('.remote-keyboard-groups');
              if(category.options.length!==7)throw Error('Missing category');
              category.value='Symbols';category.dispatchEvent(new Event('change'));
              document.querySelector('[data-character="?"]').click();return true;''')
            assert web.js("return inputEvents.some(e=>e.type==='text'&&e.text==='?')") == 'true'
            resize(320,568)
            check('small-portrait-bc',320,568,60,bc=True)
            web.js("document.querySelector('#remote-input-device-toggle').click();return true")
            resize(320,568,270)
            check('small-device',320,270,120)
            web.js("document.querySelector('#remote-input-keyboard-toggle').click();return true")
            resize(320,568)
            assert web.js("return document.querySelector('.remote-keyboard-groups').value==='Symbols' && !document.querySelector('#remote-input-keyboard').hidden") == 'true'
            web.js("document.querySelector('[title=\"Close keyboard\"]').click();return true")
            resize(568,240,safe=(0,44,21,44))
            check('short-landscape',568,240,95)
            assert web.js("return !!document.querySelector('.masthead').getClientRects().length")=='true'
            check_pointer_settings(240)
            web.js("document.querySelector('#remote-input-keyboard-toggle').click();return true")
            check('short-landscape-bc',568,240,75,bc=True)
            web.js("document.querySelector('[title=\"Close keyboard\"]').click();return true")
            web.js("document.querySelector('#remote-input-disconnect').click();return true")
            check('short-landscape-disconnected',568,240,95)
            web.js("document.querySelector('#remote-input-connect').click();return true")
            wait_for(lambda:web.js("return document.querySelector('#remote-input-status').textContent")=='Connected')
            web.js("document.documentElement.dataset.theme='light';return true")
            resize(768,1024)
            check('tablet-portrait',768,1024,500)
            resize(1024,768)
            check('tablet-landscape',1024,768,400)
            resize(402,812,750)
            web.js("document.querySelector('#remote-input-device-toggle').click();return true")
            resize(402,812,390)
            resize(402,812,750)
            wait_for(lambda:web.js("return document.querySelector('#remote-device-keyboard').hidden")=='true')
            resize(402,812)
            web.js('''window.originalMatchMedia=window.matchMedia.bind(window);
                window.matchMedia=q=>q==='(any-pointer:coarse)'?{matches:true}:originalMatchMedia(q);
                document.querySelector('#remote-input-device-toggle').click();return true;''')
            resize(402,390)
            check('layout-resized-device',402,390,180)
            resize(874,402,112)
            check('layout-resized-rotation',874,112,55)
            assert web.js("return document.activeElement.id==='remote-device-keyboard'")=='true'
            web.js("document.querySelector('#dismiss-device-keyboard').click();return true")
            resize(874,402)
            assert web.js("return document.querySelector('#remote-device-keyboard').hidden && !document.querySelector('.input-native-compact')")=='true'
            web.js("window.matchMedia=originalMatchMedia;location.hash='#dashboard';return true")
            wait_for(lambda: web.js("return !document.documentElement.classList.contains('remote-input-active')") == 'true')
            web.window.close()
    print('WebKitGTK standalone layout and simulated native keyboard transitions passed.')


if __name__ == '__main__':
    Gtk.init()
    output = Path(sys.argv[1]) if len(sys.argv)>1 else None
    if output:
        output.mkdir(parents=True, exist_ok=True)
    run(output)
